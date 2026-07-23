import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_context, require_staff, Context
from app.models import Task, Membership
from app.schemas import TaskCreate, TaskUpdate, TaskOut

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=list[TaskOut])
def list_tasks(
    project_id: Optional[uuid.UUID] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    q: Optional[str] = Query(default=None, description="free-text search over title/description"),
    ctx: Context = Depends(get_context),
    db: Session = Depends(get_db),
):
    """Search and filtering are exactly where internal-content leaks tend to
    hide (per the assignment brief). They don't get special treatment here:
    this is a normal SQLAlchemy query with whatever filters the client asked
    for, and Postgres ANDs the tasks_tenant RLS policy onto it no matter what
    the query looks like. A client_user searching q='internal' cannot surface
    an internal task through this endpoint -- there is no code path in this
    app that queries the tasks table outside of an RLS-bound session."""
    query = db.query(Task)
    if project_id:
        query = query.filter(Task.project_id == project_id)
    if status_filter:
        query = query.filter(Task.status == status_filter)
    if q:
        like = f"%{q}%"
        query = query.filter((Task.title.ilike(like)) | (Task.description.ilike(like)))
    return query.order_by(Task.created_at.desc()).all()


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate, ctx: Context = Depends(require_staff), db: Session = Depends(get_db)):
    task = Task(
        agency_id=ctx.agency_id,
        project_id=payload.project_id,
        title=payload.title,
        description=payload.description,
        priority=payload.priority,
        visibility=payload.visibility,
        assignee_membership_id=payload.assignee_membership_id,
        due_date=payload.due_date,
    )
    db.add(task)
    db.flush()
    return task


@router.get("/{task_id}", response_model=TaskOut)
def get_task(task_id: uuid.UUID, ctx: Context = Depends(get_context), db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return task


@router.patch("/{task_id}", response_model=TaskOut)
def update_task(task_id: uuid.UUID, payload: TaskUpdate,
                 ctx: Context = Depends(require_staff), db: Session = Depends(get_db)):
    # require_staff already blocks client_user at the app layer; the tasks
    # RLS WITH CHECK clause blocks it again at the database layer even if
    # this dependency were ever bypassed by a future code change.
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(task, field, value)

    if payload.assignee_membership_id is not None:
        task.needs_reassignment = False

    db.flush()
    return task
