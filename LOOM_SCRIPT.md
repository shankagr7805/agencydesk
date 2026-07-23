# Loom walkthrough script (~4 minutes)

Record your screen with this open in one window and the app + `psql` in others. Read loosely --
this is a script to keep you on time and on-topic, not a word-for-word teleprompter.

---

**[0:00-0:30] Intro**

"This is AgencyDesk, a multi-tenant client and project platform for agency-client work. React
frontend, FastAPI backend, Postgres -- and the thing I want to spend most of this video on is how
tenant isolation is enforced, because that's the actual hard part of this assignment.

The headline design decision: isolation isn't just application code remembering to filter by
agency_id. It's enforced by Postgres Row-Level Security, so even a bug in my endpoint code can't
leak data across tenants."

*(Show `backend/app/rls.sql` briefly, scroll to the `tasks_tenant` policy.)*

**[0:30-1:15] Schema + RLS**

"Every tenant table -- clients, projects, tasks, comments, files, time entries -- has RLS enabled
and forced. The API connects as a low-privilege `agencydesk_app` role that doesn't own the
tables, which matters because table owners bypass RLS by default in Postgres. Every request sets
session variables -- agency_id, role, membership_id or client_id -- via `SET LOCAL` right after
the JWT is verified, in `deps.py`. From that point on, every query in that request is bound by
these policies. There's no code path anywhere that queries these tables outside an RLS-bound
session."

**[1:15-2:00] Live isolation demo**

"Let me show cross-tenant isolation live. I'm logged in as Alice, admin at Nova Digital." *(Open
a task, copy its ID.)* "Now I'm logged in as Carol, admin at a completely different agency,
Bright Studio. I'll paste Nova's real task ID directly into a URL." *(Hit the API or paste into
the app.)* "404 -- not 403. Postgres doesn't even let me find out the row exists. Same thing
holds for search: if I search as a client for a word that only appears in an internal task's
description..." *(demo)* "...nothing. The RLS policy filters the row out before the search
predicate is even evaluated against it, so there's no separate 'don't leak in search' logic to
forget."

**[2:00-2:45] Identity model -- one person, two agencies**

"Here's the identity edge case. Bob is an agency_member at Nova Digital, and *also* a client
contact for Bright Studio's client Globex -- same email, two completely different roles at two
completely different agencies." *(Log in as bob@nova.test, show the context picker.)* "Logging in
shows both contexts. Each one gets its own JWT pinned to exactly one agency -- picking 'staff at
Nova' and picking 'client at Bright Studio' are two totally separate sessions. Users are a single
global table keyed by email; the relationships live in separate membership and client_contact
join tables, so this falls out of the schema naturally instead of needing special-casing."

**[2:45-3:20] Member removal mid-task**

*(Go to Team & invites, remove a member who has assigned tasks.)* "This is Ivy -- already removed
in the seed data, with a task that shows 'needs reassignment'. When an admin removes a team
member, every task still assigned to them gets unassigned and flagged, not silently deleted or
left pointing at a ghost membership. Time already logged stays intact -- removal affects future
work, not history." *(Click 'Remove' on an active member live, show the task update in real
time.)*

**[3:20-3:50] Invite races + tests**

"Two more edge cases: resending an invite refreshes the same row instead of creating a duplicate
-- there's a partial unique index enforcing that at the database level, not just app logic. And
accepting the same invite twice: the second one gets a clean rejection, verified with actual
concurrent threads in the test suite, not just sequential calls." *(Show `pytest -q` output, 32
passed.)* "All of this runs against a real Postgres instance, including the RLS policies -- these
aren't mocked out for testing."

**[3:50-4:00] Close**

"That's the core of it -- schema-enforced isolation, an identity model that doesn't assume one
person belongs to one tenant, and the five edge cases each covered by their own test file.
Details are in DESIGN.md. Happy to go deeper on any of it."
