import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import hash_password, verify_password, create_access_token, new_invite_token
from app.database import get_admin_db, get_db
from app.schemas import (
    SignupRequest, LoginRequest, LoginResponse, ContextOut, LoginAsRequest,
    TokenResponse, InviteAcceptRequest,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/signup", response_model=TokenResponse)
def signup(payload: SignupRequest, db: Session = Depends(get_admin_db)):
    """Creates a brand-new agency with the caller as its first agency_admin.
    Joining an *existing* agency always happens through an invite, never
    through signup -- this keeps tenant boundaries intentional."""
    email = payload.email.lower()
    existing = db.execute(text("SELECT id FROM users WHERE email = :e"), {"e": email}).fetchone()
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists. Log in instead.")

    user_id = uuid.uuid4()
    agency_id = uuid.uuid4()
    membership_id = uuid.uuid4()
    slug = payload.agency_name.lower().replace(" ", "-")[:40] + "-" + uuid.uuid4().hex[:6]

    db.execute(text("INSERT INTO users (id, email, password_hash, name) VALUES (:id,:e,:p,:n)"),
               {"id": str(user_id), "e": email, "p": hash_password(payload.password), "n": payload.name})
    db.execute(text("INSERT INTO agencies (id, name, slug) VALUES (:id,:n,:s)"),
               {"id": str(agency_id), "n": payload.agency_name, "s": slug})
    db.execute(text("""INSERT INTO memberships (id, user_id, agency_id, role, status)
                        VALUES (:id,:u,:a,'agency_admin','active')"""),
               {"id": str(membership_id), "u": str(user_id), "a": str(agency_id)})

    token = create_access_token(user_id=user_id, context_type="staff", agency_id=agency_id,
                                 role="agency_admin", membership_id=membership_id)
    ctx = ContextOut(context_type="staff", agency_id=agency_id, agency_name=payload.agency_name,
                      role="agency_admin")
    return TokenResponse(access_token=token, context=ctx)


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_admin_db)):
    email = payload.email.lower()
    user = db.execute(text("SELECT id, name, password_hash FROM users WHERE email = :e"),
                       {"e": email}).fetchone()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")

    staff_rows = db.execute(text("""
        SELECT m.agency_id, a.name, m.role FROM memberships m
        JOIN agencies a ON a.id = m.agency_id
        WHERE m.user_id = :uid AND m.status = 'active'
    """), {"uid": str(user.id)}).fetchall()

    client_rows = db.execute(text("""
        SELECT c.id as client_id, c.name as client_name, c.agency_id, a.name as agency_name
        FROM client_contacts cc
        JOIN clients c ON c.id = cc.client_id
        JOIN agencies a ON a.id = c.agency_id
        WHERE cc.user_id = :uid AND cc.status = 'active'
    """), {"uid": str(user.id)}).fetchall()

    contexts = [
        ContextOut(context_type="staff", agency_id=r.agency_id, agency_name=r.name, role=r.role)
        for r in staff_rows
    ] + [
        ContextOut(context_type="client", agency_id=r.agency_id, agency_name=r.agency_name,
                    role="client_user", client_id=r.client_id, client_name=r.client_name)
        for r in client_rows
    ]

    if not contexts:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has no active access to any agency")

    return LoginResponse(user_id=user.id, name=user.name, email=email, contexts=contexts)


@router.post("/login-as", response_model=TokenResponse)
def login_as(ctx: LoginAsRequest, db: Session = Depends(get_admin_db)):
    email = ctx.email.lower()
    user = db.execute(text("SELECT id, password_hash FROM users WHERE email = :e"), {"e": email}).fetchone()
    if not user or not verify_password(ctx.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")

    if ctx.context_type == "staff":
        row = db.execute(text("""
            SELECT m.id as membership_id, m.role, a.name as agency_name FROM memberships m
            JOIN agencies a ON a.id = m.agency_id
            WHERE m.user_id = :uid AND m.agency_id = :aid AND m.status = 'active'
        """), {"uid": str(user.id), "aid": str(ctx.agency_id)}).fetchone()
        if not row:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "No active membership at that agency")
        token = create_access_token(user_id=user.id, context_type="staff", agency_id=ctx.agency_id,
                                     role=row.role, membership_id=row.membership_id)
        out_ctx = ContextOut(context_type="staff", agency_id=ctx.agency_id, agency_name=row.agency_name,
                              role=row.role)
    else:
        row = db.execute(text("""
            SELECT cc.status, c.agency_id, c.name as client_name, a.name as agency_name
            FROM client_contacts cc JOIN clients c ON c.id = cc.client_id
            JOIN agencies a ON a.id = c.agency_id
            WHERE cc.user_id = :uid AND cc.client_id = :cid
        """), {"uid": str(user.id), "cid": str(ctx.client_id)}).fetchone()
        if not row or row.status != "active":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "No active client access for that client")
        token = create_access_token(user_id=user.id, context_type="client", agency_id=row.agency_id,
                                     role="client_user", client_id=ctx.client_id)
        out_ctx = ContextOut(context_type="client", agency_id=row.agency_id, agency_name=row.agency_name,
                              role="client_user", client_id=ctx.client_id, client_name=row.client_name)

    return TokenResponse(access_token=token, context=out_ctx)


@router.post("/accept-invite", response_model=TokenResponse)
def accept_invite(payload: InviteAcceptRequest, db: Session = Depends(get_admin_db)):
    """Idempotent under a race: two concurrent accepts of the same token.
    We lock the invite row FOR UPDATE, so the second concurrent request
    blocks until the first commits, then sees status != 'pending' and is
    rejected -- no duplicate membership/account is ever created."""
    invite = db.execute(
        text("SELECT * FROM invites WHERE token = :t FOR UPDATE"),
        {"t": payload.token},
    ).mappings().fetchone()

    if not invite:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invite not found")
    if invite["status"] != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "This invite has already been used or revoked")
    if invite["expires_at"].replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        db.execute(text("UPDATE invites SET status='expired' WHERE id=:id"), {"id": str(invite["id"])})
        raise HTTPException(status.HTTP_410_GONE, "This invite has expired")

    email = invite["email"]
    user = db.execute(text("SELECT id, name FROM users WHERE email=:e"), {"e": email}).fetchone()
    if not user:
        if not payload.name or not payload.password:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "name and password are required for a new account")
        user_id = uuid.uuid4()
        # Unique constraint on users.email is the final backstop if two
        # different invites for the same brand-new email are accepted at
        # the exact same instant. A plain db.rollback() here would release
        # the FOR UPDATE lock we're holding on the invite row above before
        # we've flipped its status to 'accepted' -- reopening the exact
        # race this lock exists to close. A SAVEPOINT rolls back only the
        # failed insert and keeps that lock held for the rest of the
        # transaction.
        try:
            with db.begin_nested():
                db.execute(text("INSERT INTO users (id, email, password_hash, name) VALUES (:id,:e,:p,:n)"),
                           {"id": str(user_id), "e": email, "p": hash_password(payload.password), "n": payload.name})
        except Exception:
            user = db.execute(text("SELECT id, name FROM users WHERE email=:e"), {"e": email}).fetchone()
            user_id = user.id
    else:
        user_id = user.id

    if invite["role"] == "client_user":
        contact_id = uuid.uuid4()
        db.execute(text("""INSERT INTO client_contacts (id, user_id, client_id, status)
                            VALUES (:id,:u,:c,'active')
                            ON CONFLICT (user_id, client_id) DO UPDATE SET status='active'"""),
                   {"id": str(contact_id), "u": str(user_id), "c": str(invite["client_id"])})
        client_row = db.execute(text("SELECT name, agency_id FROM clients WHERE id=:c"),
                                 {"c": str(invite["client_id"])}).fetchone()
        agency_row = db.execute(text("SELECT name FROM agencies WHERE id=:a"),
                                 {"a": str(client_row.agency_id)}).fetchone()
        token = create_access_token(user_id=user_id, context_type="client", agency_id=client_row.agency_id,
                                     role="client_user", client_id=invite["client_id"])
        out_ctx = ContextOut(context_type="client", agency_id=client_row.agency_id, agency_name=agency_row.name,
                              role="client_user", client_id=invite["client_id"], client_name=client_row.name)
    else:
        membership_id = uuid.uuid4()
        db.execute(text("""INSERT INTO memberships (id, user_id, agency_id, role, status)
                            VALUES (:id,:u,:a,:r,'active')
                            ON CONFLICT (user_id, agency_id) DO UPDATE SET status='active', role=:r"""),
                   {"id": str(membership_id), "u": str(user_id), "a": str(invite["agency_id"]), "r": invite["role"]})
        agency_row = db.execute(text("SELECT name FROM agencies WHERE id=:a"),
                                 {"a": str(invite["agency_id"])}).fetchone()
        mem = db.execute(text("SELECT id, role FROM memberships WHERE user_id=:u AND agency_id=:a"),
                          {"u": str(user_id), "a": str(invite["agency_id"])}).fetchone()
        token = create_access_token(user_id=user_id, context_type="staff", agency_id=invite["agency_id"],
                                     role=mem.role, membership_id=mem.id)
        out_ctx = ContextOut(context_type="staff", agency_id=invite["agency_id"], agency_name=agency_row.name,
                              role=mem.role)

    db.execute(text("UPDATE invites SET status='accepted', accepted_at=now() WHERE id=:id"),
               {"id": str(invite["id"])})

    return TokenResponse(access_token=token, context=out_ctx)
