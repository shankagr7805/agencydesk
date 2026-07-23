# AgencyDesk

A multi-tenant client & project management platform for agency-client work, built for the Sapyon
take-home assignment. Stack: **React (Vite)**, **FastAPI (Python)**, **PostgreSQL** (with
Row-Level Security doing the heavy lifting on tenant isolation).

See [`DESIGN.md`](./DESIGN.md) for the write-up on schema/isolation/identity design decisions.

## Quick start (under 10 minutes)

You'll need: Docker, Python 3.11+, Node 18+.

### 1. Start Postgres

```bash
docker compose up -d
```

This starts a plain Postgres 16 container on `localhost:5432` (user `postgres` / password
`postgres`). Everything else -- the app's own low-privilege database role, the schema, and RLS
policies -- is created by the migration in the next step, not by Docker.

### 2. Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt

# create the two databases (dev + test)
PGPASSWORD=postgres psql -h localhost -U postgres -c "CREATE DATABASE agencydesk;"
PGPASSWORD=postgres psql -h localhost -U postgres -c "CREATE DATABASE agencydesk_test;"

# apply schema + RLS policies + roles/grants (dev db)
DATABASE_URL="postgresql+psycopg2://postgres:postgres@localhost:5432/agencydesk" alembic upgrade head

# same for the test db, used by pytest
DATABASE_URL="postgresql+psycopg2://postgres:postgres@localhost:5432/agencydesk_test" alembic upgrade head

# seed realistic demo data (2 agencies, cross-tenant identity examples, mixed task visibility)
DATABASE_URL="postgresql+psycopg2://postgres:postgres@localhost:5432/agencydesk" python seed.py

# run the API
DATABASE_URL="postgresql+psycopg2://postgres:postgres@localhost:5432/agencydesk" \
APP_DATABASE_URL="postgresql+psycopg2://agencydesk_app:agencydesk_app_pw@localhost:5432/agencydesk" \
uvicorn app.main:app --reload --port 8000
```

The seed script prints login credentials when it finishes (also listed below). Leave this
running -- the API is now at `http://localhost:8000` (interactive docs at `/docs`).

### 3. Frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. The dev server proxies `/api/*` to the backend on port 8000 (see
`vite.config.js`), so no extra configuration is needed.

### 4. Run the tests

In a third terminal (with the backend venv active):

```bash
cd backend
source venv/bin/activate
pytest -q
```

This applies migrations to `agencydesk_test`, re-seeds it before every test for isolation, and
runs 32 tests covering cross-tenant isolation, client-visibility rules (including via search),
the identity model, invite races (using real concurrent threads), and mid-task member removal.
All 32 pass against a real Postgres instance -- this isn't mocked.

## Login credentials (after seeding)

Password for everyone: `Passw0rd!`

| Email | Context |
|---|---|
| `alice@nova.test` | `agency_admin` @ Nova Digital |
| `bob@nova.test` | `agency_member` @ Nova Digital **and** `client_user` @ Bright Studio / Globex Inc |
| `ivy@nova.test` | **removed** `agency_member` @ Nova Digital -- see the pre-flagged `needs_reassignment` task |
| `frank@freelance.test` | `client_user` @ Nova Digital / Acme Corp **and** `client_user` @ Bright Studio / Initech |
| `carol@bright.test` | `agency_admin` @ Bright Studio |
| `dave@bright.test` | `agency_member` @ Bright Studio |

`bob@nova.test` and `frank@freelance.test` are the "one person, two agencies" edge case made
concrete -- log in as either and you'll see a context picker instead of going straight in.

Two pending invites are also seeded (`grace@nova.test`, `heidi@initech.test`) -- visible under
**Team & invites** when logged in as an admin, so you can see the invite/accept flow without
creating one from scratch.

## Project layout

```
backend/
  app/
    models.py       SQLAlchemy models (schema)
    rls.sql          Row-Level Security policies, roles/grants, integrity triggers -- the core
                      of the tenant-isolation design, applied by the initial migration
    deps.py          Auth dependency: decodes the JWT, sets the Postgres session GUCs RLS reads
    auth.py          Password hashing / JWT
    routers/         One file per resource
  alembic/versions/  Single initial migration (schema + rls.sql + roles)
  seed.py            Demo data, reusable by both `python seed.py` and the pytest fixtures
  tests/             pytest suite -- see below
frontend/
  src/
    pages/           LoginFlow, StaffShell, ClientShell, ClientsPage, TeamPage, AcceptInvite
    components/      ProjectBoard (kanban), TaskDrawer (comments/time/files), Dashboard, Pills
    lib/api.js       fetch wrapper + session storage
DESIGN.md            Required design write-up
LOOM_SCRIPT.md        Script for the required walkthrough video (see note below)
```

## A note on the video

The assignment requires a 3-5 minute Loom walkthrough. I don't have the ability to record video
or screen-share myself, so I've written [`LOOM_SCRIPT.md`](./LOOM_SCRIPT.md) as a tight,
timed script you can read while screen-recording -- it covers the same ground an evaluator would
want: the schema, an isolation demo, the identity model, and the edge cases, in about 4 minutes.

## Known simplifications (things I'd flag rather than hide)

- The frontend calls a same-origin `/api` path and relies on the Vite dev proxy to reach the
  backend. That's fine for local grading; a real deployment would put both behind a reverse
  proxy or configure an API base URL per environment.
- File storage is local disk (`backend/uploads/`), not S3/blob storage -- fine for the assignment
  scope, would need to change for a real multi-instance deployment.
- Invite emails aren't actually sent -- the invite link is surfaced directly in the Team & invites
  UI (and printed by `seed.py`) instead of going through an email provider.
- `agency_member` project scoping, comment/file visibility, and time-entry access all encode one
  reasonable set of product decisions (e.g. "any staff member assigned to a project can see all
  logged hours on it, not just their own entries") where the brief didn't fully pin down the
  rule. These are called out inline in `rls.sql` where the ambiguity was more than trivial.
