import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt

from app.config import settings


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


def create_access_token(*, user_id: uuid.UUID, context_type: str, agency_id: Optional[uuid.UUID],
                         role: str, membership_id: Optional[uuid.UUID] = None,
                         client_id: Optional[uuid.UUID] = None) -> str:
    """context_type is 'staff' or 'client'. The token pins down exactly one
    tenant context -- a user with two agency relationships gets two
    different tokens for two different sessions, never a token that spans
    both. See DESIGN.md, "one person, two agencies"."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "context_type": context_type,
        "agency_id": str(agency_id) if agency_id else None,
        "role": role,
        "membership_id": str(membership_id) if membership_id else None,
        "client_id": str(client_id) if client_id else None,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_expires_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


def new_invite_token() -> str:
    return uuid.uuid4().hex + uuid.uuid4().hex
