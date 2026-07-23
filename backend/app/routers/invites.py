import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import new_invite_token
from app.config import settings
from app.database import get_db
from app.deps import require_admin, Context
from app.models import Invite
from app.schemas import InviteCreate, InviteOut

router = APIRouter(prefix="/invites", tags=["invites"])


@router.get("", response_model=list[InviteOut])
def list_invites(ctx: Context = Depends(require_admin), db: Session = Depends(get_db)):
    return db.query(Invite).order_by(Invite.created_at.desc()).all()


@router.post("", response_model=InviteOut, status_code=status.HTTP_201_CREATED)
def create_or_resend_invite(payload: InviteCreate, ctx: Context = Depends(require_admin),
                             db: Session = Depends(get_db)):
    """Creating an invite for an (agency, email, role, client) tuple that
    already has a pending invite does NOT create a second row -- the
    partial unique index `uq_invites_pending` (see rls.sql) makes that a
    constraint violation, and we catch it and refresh the existing invite's
    token/expiry instead. Resending an invite is always an update, never an
    insert, so there is no way to end up with two live invites for the same
    person."""
    if payload.role == "client_user" and not payload.client_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "client_id is required for a client_user invite")
    if payload.role != "client_user" and payload.client_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "client_id must be omitted for a staff invite")

    email = payload.email.lower()
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.invite_expires_hours)

    invite = Invite(
        agency_id=ctx.agency_id, email=email, role=payload.role, client_id=payload.client_id,
        token=new_invite_token(), status="pending", invited_by_user_id=ctx.user_id, expires_at=expires_at,
    )
    try:
        # A plain db.rollback() here would roll back the WHOLE request
        # transaction, including the `SET LOCAL app.agency_id = ...` that
        # get_context set earlier -- Postgres resets session-local GUCs on
        # rollback. That would silently blind the fallback SELECT below to
        # RLS (current_setting would come back NULL), even though this
        # session is still very much an authenticated admin. A SAVEPOINT
        # (begin_nested) rolls back only the failed insert and keeps the
        # rest of the transaction, GUCs included, intact.
        with db.begin_nested():
            db.add(invite)
            db.flush()
        return invite
    except IntegrityError:
        existing = db.query(Invite).filter(
            Invite.agency_id == ctx.agency_id, Invite.email == email, Invite.role == payload.role,
            Invite.client_id == payload.client_id, Invite.status == "pending",
        ).with_for_update().first()
        if not existing:
            raise HTTPException(status.HTTP_409_CONFLICT, "Could not create or refresh invite")
        existing.token = new_invite_token()
        existing.expires_at = expires_at
        db.flush()
        return existing


@router.post("/{invite_id}/revoke", status_code=status.HTTP_204_NO_CONTENT)
def revoke_invite(invite_id: uuid.UUID, ctx: Context = Depends(require_admin), db: Session = Depends(get_db)):
    invite = db.query(Invite).filter(Invite.id == invite_id).first()
    if not invite:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    if invite.status == "pending":
        invite.status = "revoked"
        db.flush()
