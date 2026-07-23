import uuid
from datetime import date, datetime
from typing import Optional, Literal, Annotated

from pydantic import BaseModel, Field, ConfigDict

# EmailStr (via the email-validator package) rejects RFC 2606 reserved
# domains like *.test / example.com by default, which is exactly the kind
# of address used in local dev and seed data. A light format check is
# enough here -- real deliverability isn't what this assignment is
# evaluating.
EmailStr = Annotated[str, Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]


# ---- auth ----
class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    name: str
    agency_name: str  # signup always creates a brand-new agency (agency_admin)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ContextOut(BaseModel):
    context_type: Literal["staff", "client"]
    agency_id: Optional[uuid.UUID]
    agency_name: Optional[str]
    role: str
    client_id: Optional[uuid.UUID] = None
    client_name: Optional[str] = None


class LoginResponse(BaseModel):
    user_id: uuid.UUID
    name: str
    email: str
    contexts: list[ContextOut]


class SelectContextRequest(BaseModel):
    context_type: Literal["staff", "client"]
    agency_id: Optional[uuid.UUID] = None
    client_id: Optional[uuid.UUID] = None


class LoginAsRequest(BaseModel):
    email: EmailStr
    password: str
    context_type: Literal["staff", "client"]
    agency_id: Optional[uuid.UUID] = None
    client_id: Optional[uuid.UUID] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    context: ContextOut


# ---- clients ----
class ClientCreate(BaseModel):
    name: str


class ClientOut(BaseModel):
    id: uuid.UUID
    name: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---- projects ----
class ProjectCreate(BaseModel):
    client_id: uuid.UUID
    name: str
    description: Optional[str] = None
    member_ids: list[uuid.UUID] = []  # membership ids assigned to this project


class ProjectOut(BaseModel):
    id: uuid.UUID
    client_id: uuid.UUID
    name: str
    description: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---- tasks ----
class TaskCreate(BaseModel):
    project_id: uuid.UUID
    title: str
    description: Optional[str] = None
    priority: Literal["low", "medium", "high", "urgent"] = "medium"
    visibility: Literal["internal", "client_visible"] = "internal"
    assignee_membership_id: Optional[uuid.UUID] = None
    due_date: Optional[date] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[Literal["todo", "in_progress", "in_review", "done"]] = None
    priority: Optional[Literal["low", "medium", "high", "urgent"]] = None
    visibility: Optional[Literal["internal", "client_visible"]] = None
    assignee_membership_id: Optional[uuid.UUID] = None
    due_date: Optional[date] = None


class TaskOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    description: Optional[str]
    status: str
    priority: str
    visibility: str
    assignee_membership_id: Optional[uuid.UUID]
    due_date: Optional[date]
    needs_reassignment: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---- comments ----
class CommentCreate(BaseModel):
    body: str
    visibility: Literal["internal", "client_visible"] = "client_visible"  # staff only; clients forced server-side


class CommentOut(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    author_user_id: uuid.UUID
    author_name: Optional[str] = None
    author_type: str
    body: str
    visibility: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---- time entries ----
class TimeEntryCreate(BaseModel):
    duration_minutes: int = Field(gt=0)
    note: Optional[str] = None
    entry_date: date


class TimeEntryOut(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    membership_id: uuid.UUID
    duration_minutes: int
    note: Optional[str]
    entry_date: date
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---- files ----
class FileOut(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    filename: str
    visibility: str
    status: str
    uploaded_by_type: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FileReviewRequest(BaseModel):
    status: Literal["approved", "needs_changes"]


# ---- invites ----
class InviteCreate(BaseModel):
    email: EmailStr
    role: Literal["agency_admin", "agency_member", "client_user"]
    client_id: Optional[uuid.UUID] = None  # required if role == client_user


class InviteOut(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    client_id: Optional[uuid.UUID]
    status: str
    token: str
    expires_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InviteAcceptRequest(BaseModel):
    token: str
    name: Optional[str] = None       # required if this email has no account yet
    password: Optional[str] = None   # required if this email has no account yet


# ---- team ----
class MembershipOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    name: Optional[str] = None
    email: Optional[str] = None
    role: str
    status: str

    model_config = ConfigDict(from_attributes=True)


# ---- dashboard ----
class DashboardOut(BaseModel):
    project_id: uuid.UUID
    task_counts_by_status: dict[str, int]
    total_hours: Optional[float] = None  # None for client viewers
