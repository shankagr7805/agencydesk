import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_context, require_staff, Context
from app.models import TimeEntry, Task
from app.schemas import TimeEntryCreate, TimeEntryOut

router = APIRouter(prefix="/tasks/{task_id}/time-entries", tags=["time"])


@router.get("", response_model=list[TimeEntryOut])
def list_time_entries(task_id: uuid.UUID, ctx: Context = Depends(require_staff), db: Session = Depends(get_db)):
    # require_staff blocks clients at the app layer; time_entries_staff_only
    # RLS policy blocks them again at the DB layer -- clients get zero rows
    # even if this dependency were ever accidentally swapped for get_context.
    return db.query(TimeEntry).filter(TimeEntry.task_id == task_id).order_by(TimeEntry.entry_date.desc()).all()


@router.post("", response_model=TimeEntryOut, status_code=status.HTTP_201_CREATED)
def log_time(task_id: uuid.UUID, payload: TimeEntryCreate,
             ctx: Context = Depends(require_staff), db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")

    entry = TimeEntry(agency_id=ctx.agency_id, task_id=task_id, membership_id=ctx.membership_id,
                       duration_minutes=payload.duration_minutes, note=payload.note,
                       entry_date=payload.entry_date)
    db.add(entry)
    db.flush()
    return entry
