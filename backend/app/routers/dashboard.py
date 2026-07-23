import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_context, Context
from app.models import Project, Task, TimeEntry
from app.schemas import DashboardOut

router = APIRouter(prefix="/projects/{project_id}/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardOut)
def project_dashboard(project_id: uuid.UUID, ctx: Context = Depends(get_context), db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")

    # Task counts: the tasks query is intentionally not filtered by
    # visibility here -- RLS already restricts which task rows a
    # client_user's session can see at all (client_visible + own client),
    # and an agency_member's session to their assigned projects. The
    # dashboard math is identical code for every role; only the row set
    # underneath it differs.
    rows = db.query(Task.status, func.count(Task.id)).filter(Task.project_id == project_id).group_by(Task.status).all()
    counts = {status_: 0 for status_ in ("todo", "in_progress", "in_review", "done")}
    for status_, count in rows:
        counts[status_] = count

    total_hours = None
    if ctx.context_type == "staff":
        total_minutes = db.query(func.coalesce(func.sum(TimeEntry.duration_minutes), 0)) \
            .filter(TimeEntry.task_id.in_(db.query(Task.id).filter(Task.project_id == project_id))).scalar()
        total_hours = round(total_minutes / 60, 2)

    return DashboardOut(project_id=project_id, task_counts_by_status=counts, total_hours=total_hours)
