from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, InternalError

from app.routers import auth, clients, projects, tasks, comments, time_entries, files, invites, team, dashboard

app = FastAPI(title="AgencyDesk API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(IntegrityError)
@app.exception_handler(InternalError)
async def db_constraint_violation_handler(request: Request, exc):
    # Reached only when a request gets past every app-layer check (role
    # guards, RLS-scoped lookups) and still tries to write something that
    # violates a database-level integrity trigger or constraint -- e.g. the
    # agency_id-consistency triggers in rls.sql. This is the last line of
    # defense, not the primary one, so seeing this fire in practice would
    # itself be worth investigating. Either way, the caller gets a clean
    # 400 instead of a raw 500 with a stack trace.
    return JSONResponse(status_code=400, content={"detail": "This operation violates a data integrity rule."})

app.include_router(auth.router)
app.include_router(clients.router)
app.include_router(projects.router)
app.include_router(tasks.router)
app.include_router(comments.router)
app.include_router(time_entries.router)
app.include_router(files.router)
app.include_router(invites.router)
app.include_router(team.router)
app.include_router(dashboard.router)


@app.get("/health")
def health():
    return {"status": "ok"}
