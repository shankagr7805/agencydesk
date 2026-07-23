import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_context, Context
from app.models import Comment, Task, User
from app.schemas import CommentCreate, CommentOut

router = APIRouter(prefix="/tasks/{task_id}/comments", tags=["comments"])


@router.get("", response_model=list[CommentOut])
def list_comments(task_id: uuid.UUID, ctx: Context = Depends(get_context), db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    comments = db.query(Comment).filter(Comment.task_id == task_id).order_by(Comment.created_at.asc()).all()
    out = []
    for c in comments:
        author = db.query(User).filter(User.id == c.author_user_id).first()
        out.append(CommentOut(
            id=c.id, task_id=c.task_id, author_user_id=c.author_user_id,
            author_name=author.name if author else None, author_type=c.author_type,
            body=c.body, visibility=c.visibility, created_at=c.created_at,
        ))
    return out


@router.post("", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def create_comment(task_id: uuid.UUID, payload: CommentCreate,
                    ctx: Context = Depends(get_context), db: Session = Depends(get_db)):
    # A client_user can only ever reach this point for a task that RLS
    # already allowed them to see (client_visible, own client) -- the
    # `task` lookup below re-uses that same RLS-scoped query, so a client
    # trying to comment on someone else's or an internal task gets 404,
    # not a comment silently attached to a task they can't read.
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    if ctx.context_type == "client" and task.visibility != "client_visible":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Cannot comment on this task")

    author_type = "client" if ctx.context_type == "client" else "staff"
    # visibility is forced client_visible for client authors both here and,
    # redundantly, by a database trigger -- see rls.sql.
    visibility = "client_visible" if author_type == "client" else payload.visibility

    comment = Comment(agency_id=ctx.agency_id, task_id=task_id, author_user_id=ctx.user_id,
                       author_type=author_type, body=payload.body, visibility=visibility)
    db.add(comment)
    db.flush()
    author = db.query(User).filter(User.id == ctx.user_id).first()
    return CommentOut(id=comment.id, task_id=task_id, author_user_id=ctx.user_id,
                       author_name=author.name if author else None, author_type=author_type,
                       body=comment.body, visibility=comment.visibility, created_at=comment.created_at)
