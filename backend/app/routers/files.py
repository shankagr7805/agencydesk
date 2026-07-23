import os
import uuid

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File as FastAPIFile, Form
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.deps import get_context, require_staff, Context
from app.models import FileAttachment, Task
from app.schemas import FileOut, FileReviewRequest

router = APIRouter(prefix="/tasks/{task_id}/files", tags=["files"])


@router.get("", response_model=list[FileOut])
def list_files(task_id: uuid.UUID, ctx: Context = Depends(get_context), db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    return db.query(FileAttachment).filter(FileAttachment.task_id == task_id) \
        .order_by(FileAttachment.created_at.desc()).all()


@router.post("", response_model=FileOut, status_code=status.HTTP_201_CREATED)
async def upload_file(
    task_id: uuid.UUID,
    upload: UploadFile = FastAPIFile(...),
    visibility: str = Form("internal"),
    ctx: Context = Depends(require_staff),
    db: Session = Depends(get_db),
):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")

    os.makedirs(settings.upload_dir, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}_{upload.filename}"
    storage_path = os.path.join(settings.upload_dir, stored_name)
    contents = await upload.read()
    with open(storage_path, "wb") as f:
        f.write(contents)

    record = FileAttachment(
        agency_id=ctx.agency_id, task_id=task_id, uploaded_by_user_id=ctx.user_id,
        uploaded_by_type="staff", filename=upload.filename, storage_path=storage_path,
        visibility=visibility if visibility in ("internal", "client_visible") else "internal",
    )
    db.add(record)
    db.flush()
    return record


@router.get("/{file_id}/download")
def download_file(task_id: uuid.UUID, file_id: uuid.UUID,
                   ctx: Context = Depends(get_context), db: Session = Depends(get_db)):
    record = db.query(FileAttachment).filter(FileAttachment.id == file_id, FileAttachment.task_id == task_id).first()
    if not record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    if not os.path.exists(record.storage_path):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File missing from storage")
    return FileResponse(record.storage_path, filename=record.filename)


@router.post("/{file_id}/review", response_model=FileOut)
def review_file(task_id: uuid.UUID, file_id: uuid.UUID, payload: FileReviewRequest,
                 ctx: Context = Depends(get_context), db: Session = Depends(get_db)):
    if ctx.context_type != "client":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only a client can approve or request changes on a file")
    record = db.query(FileAttachment).filter(FileAttachment.id == file_id, FileAttachment.task_id == task_id).first()
    if not record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    if record.visibility != "client_visible":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    record.status = payload.status
    record.reviewed_by_user_id = ctx.user_id
    db.flush()
    return record
