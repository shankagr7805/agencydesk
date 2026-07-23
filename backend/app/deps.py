import uuid
from dataclasses import dataclass
from typing import Optional

from fastapi import Depends, HTTPException, Header, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import decode_access_token
from app.database import get_db


@dataclass
class Context:
    user_id: uuid.UUID
    context_type: str          # "staff" | "client"
    role: str                  # agency_admin | agency_member | client_user
    agency_id: Optional[uuid.UUID]
    membership_id: Optional[uuid.UUID]
    client_id: Optional[uuid.UUID]


def get_context(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> Context:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    try:
        payload = decode_access_token(token)
    except Exception:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")

    ctx = Context(
        user_id=uuid.UUID(payload["sub"]),
        context_type=payload["context_type"],
        role=payload["role"],
        agency_id=uuid.UUID(payload["agency_id"]) if payload.get("agency_id") else None,
        membership_id=uuid.UUID(payload["membership_id"]) if payload.get("membership_id") else None,
        client_id=uuid.UUID(payload["client_id"]) if payload.get("client_id") else None,
    )

    # This is the load-bearing line: every query issued by this request, no
    # matter which endpoint or which code path, is now bound by Postgres RLS
    # to this exact tenant context. SET LOCAL is transaction-scoped, and the
    # `get_db` dependency wraps the whole request in one transaction, so this
    # can never leak into another request even on a pooled connection.
    db.execute(text("SET LOCAL app.user_id = :v"), {"v": str(ctx.user_id)})
    db.execute(text("SET LOCAL app.role = :v"), {"v": ctx.role})
    db.execute(text("SET LOCAL app.agency_id = :v"), {"v": str(ctx.agency_id) if ctx.agency_id else ""})
    db.execute(text("SET LOCAL app.membership_id = :v"), {"v": str(ctx.membership_id) if ctx.membership_id else ""})
    db.execute(text("SET LOCAL app.client_id = :v"), {"v": str(ctx.client_id) if ctx.client_id else ""})

    # Defense in depth on top of RLS: re-verify the membership/contact this
    # token claims is still active. A removed staff member or client contact
    # whose old JWT hasn't expired yet gets rejected here even though RLS
    # would also block most of their reads.
    if ctx.context_type == "staff":
        row = db.execute(
            text("SELECT status FROM memberships WHERE id = :id AND user_id = :uid"),
            {"id": str(ctx.membership_id), "uid": str(ctx.user_id)},
        ).fetchone()
        if not row or row[0] != "active":
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Membership no longer active")
    else:
        row = db.execute(
            text("""SELECT cc.status FROM client_contacts cc
                     WHERE cc.client_id = :cid AND cc.user_id = :uid"""),
            {"cid": str(ctx.client_id), "uid": str(ctx.user_id)},
        ).fetchone()
        if not row or row[0] != "active":
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Client access no longer active")

    return ctx


def require_staff(ctx: Context = Depends(get_context)) -> Context:
    if ctx.context_type != "staff":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Agency staff only")
    return ctx


def require_admin(ctx: Context = Depends(get_context)) -> Context:
    if ctx.role != "agency_admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Agency admin only")
    return ctx


def require_client(ctx: Context = Depends(get_context)) -> Context:
    if ctx.context_type != "client":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Client access only")
    return ctx
