# DESIGN.md

## How the schema enforces tenant isolation

Every tenant-scoped table carries its own `agency_id` column, even where it could be derived
through a join (e.g. `tasks.agency_id` duplicates `tasks.project.agency_id`). This isn't just a
filter column — it's enforced two ways simultaneously:

1. **Row-Level Security.** Every tenant table has RLS enabled and `FORCE`d, with a policy that
   requires `agency_id = current_setting('app.agency_id')`. The API connects to Postgres as
   `agencydesk_app`, a role that **owns none of the tables and has no BYPASSRLS** — table owners
   bypass RLS by default in Postgres, so the app deliberately runs as a weaker role than the one
   that ran the migrations. Every authenticated request sets `app.agency_id`, `app.role`,
   `app.membership_id`/`app.client_id` via `SET LOCAL` at the very start of its DB transaction
   (`app/deps.py::get_context`), scoped to that one transaction only. If a handler forgets a
   `WHERE` clause, or a bug lets an ID from another tenant slip into a query, Postgres itself
   refuses the rows — not just the application code. If those session variables are never set at
   all (e.g. a stray `psql` session), every policy evaluates to `NULL`/false, so the system
   **fails closed**, not open.
2. **Consistency triggers.** `BEFORE INSERT/UPDATE` triggers on `projects`, `tasks`, `comments`,
   `file_attachments`, and `time_entries` re-derive the expected `agency_id` from the parent row
   and reject any mismatch. These are `SECURITY DEFINER`, which matters: without it, the
   trigger's own internal `SELECT` would itself be RLS-filtered by the *calling* session, so a
   cross-tenant write attempt could hide the very row the trigger needs to see in order to catch
   it (see "edge case" below).

Cross-tenant `GET`s by guessing an ID return **404, not 403** — RLS makes the row simply not
exist from that session's point of view, so the response doesn't confirm anything exists at all.

## How a client is blocked from internal content

`client_user` sessions carry `app.role = 'client_user'` and `app.client_id`. RLS policies on
`tasks`, `comments`, and `file_attachments` require `visibility = 'client_visible'` **and** that
the row's task belongs to a project owned by that session's own client — evaluated inside the
policy itself, not in application code. This means search, filters, and any future query shape
inherit the restriction automatically: `GET /tasks?q=AWS` runs an ordinary `ILIKE` query, and
Postgres ANDs the RLS predicate onto it regardless of what the free-text filter looks like. A
client-authored comment is also forced `visibility = 'client_visible'` by a trigger, even if the
request body says otherwise, and `time_entries` has no client-accessible policy branch at all —
clients get zero rows, full stop, enforced identically whether they hit the list endpoint or try
to guess a specific ID.

## How the identity model supports one person, two agencies

`users` is a single global table keyed by email — one row per human, never duplicated per
tenant. Tenant relationships live in two separate join tables: `memberships` (staff, one row per
user+agency, with a role) and `client_contacts` (client-portal access, one row per user+client —
and a client belongs to exactly one agency). A person can hold a `membership` at Agency A and a
`client_contact` at Agency B simultaneously; nothing in the schema assumes one user maps to one
tenant. At login, `/auth/login` returns every context that email has access to; the person then
picks one via `/auth/login-as`, which mints a JWT pinned to exactly that single context (one
`agency_id`, one role, optionally one `client_id`). A session is never ambiguous about its
tenant, and a token minted for one context grants zero access under any other — verified in
`test_identity.py` by having the same seeded person (`bob@nova.test`) act as staff at one agency
and a client at another in the same test.

## The edge case I'm proudest of

While writing the automated tests I deliberately tried to attack my own design: log in as Bright
Studio's admin and `POST /tasks` with a `project_id` belonging to Nova Digital. The RLS `WITH
CHECK` on `tasks` passed (the new row's own `agency_id` matched the caller's session), so it fell
to the consistency trigger to catch the mismatch between the task's `agency_id` and its parent
project's real owner. First attempt, it didn't — because the trigger ran as the same RLS-bound
`agencydesk_app` role as the request that triggered it, so its internal lookup of "what agency
does this project actually belong to" was itself filtered down to zero rows by the *same* RLS
policy meant to stop this attack. `NEW.agency_id <> NULL` evaluates to `NULL` in Postgres, which
`IF` treats as false, so the exception silently never fired and the mismatched row would have
inserted. Making the trigger functions `SECURITY DEFINER` (owned by the migration role, which is
also the only role I grant BYPASSRLS-equivalent trust) fixes it: the trigger now sees ground
truth regardless of who's asking, closing the gap. It's the kind of bug that only shows up when
you write a test that actively tries to break your own boundary rather than just checking the
happy path — which is exactly why `test_cannot_create_task_under_another_tenants_project` exists
and is now green.

(The other four required edge cases — internal-content leaks via search, one person/two
agencies, invite races, and mid-task member removal — are each covered by their own test file
under `backend/tests/`, with the invite/accept races exercised using real concurrent threads
against a live Postgres connection rather than sequential calls, matching how the race would
actually occur in production.)
