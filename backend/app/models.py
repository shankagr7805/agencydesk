import uuid
from datetime import datetime, date

from sqlalchemy import (
    Column, String, Text, Boolean, Integer, Date, DateTime, ForeignKey,
    UniqueConstraint, CheckConstraint, Index, text
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


def uuid_col(primary_key=True):
    return Column(UUID(as_uuid=True), primary_key=primary_key, default=uuid.uuid4)


class Agency(Base):
    __tablename__ = "agencies"
    id = uuid_col()
    name = Column(String, nullable=False)
    slug = Column(String, nullable=False, unique=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))


class User(Base):
    """Global identity, intentionally NOT tenant-scoped.

    One row per human email address across the whole deployment. A person
    can hold an agency Membership at one agency and a ClientContact at a
    different agency simultaneously -- see DESIGN.md.
    """
    __tablename__ = "users"
    id = uuid_col()
    email = Column(String, nullable=False, unique=True)  # always stored lowercased
    password_hash = Column(String, nullable=False)
    name = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))


class Membership(Base):
    """Agency-side staff membership: ties a User to an Agency with a role."""
    __tablename__ = "memberships"
    id = uuid_col()
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    agency_id = Column(UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False)
    role = Column(String, nullable=False)
    status = Column(String, nullable=False, server_default="active")
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("user_id", "agency_id", name="uq_membership_user_agency"),
        CheckConstraint("role in ('agency_admin','agency_member')", name="ck_membership_role"),
        CheckConstraint("status in ('active','removed')", name="ck_membership_status"),
    )


class Client(Base):
    """A client company that belongs to exactly one agency."""
    __tablename__ = "clients"
    id = uuid_col()
    agency_id = Column(UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False)
    name = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))


class ClientContact(Base):
    """A client-side user's access to a specific Client's portal.

    Scoped to a Client (not directly to an Agency) -- since Client already
    belongs to one Agency, this is how the same email can be a client
    contact for two different agencies with two different rows.
    """
    __tablename__ = "client_contacts"
    id = uuid_col()
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    status = Column(String, nullable=False, server_default="active")
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("user_id", "client_id", name="uq_contact_user_client"),
        CheckConstraint("status in ('active','removed')", name="ck_contact_status"),
    )


class Project(Base):
    __tablename__ = "projects"
    id = uuid_col()
    agency_id = Column(UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))


class ProjectMember(Base):
    """Which agency_member/admin memberships are assigned to a project.

    Denormalizes agency_id onto this row too (see DESIGN.md: every
    tenant-scoped table carries its own agency_id so RLS policies never
    need multi-hop joins to establish tenancy).
    """
    __tablename__ = "project_members"
    id = uuid_col()
    agency_id = Column(UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    membership_id = Column(UUID(as_uuid=True), ForeignKey("memberships.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        UniqueConstraint("project_id", "membership_id", name="uq_project_member"),
    )


class Task(Base):
    __tablename__ = "tasks"
    id = uuid_col()
    agency_id = Column(UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String, nullable=False, server_default="todo")
    priority = Column(String, nullable=False, server_default="medium")
    visibility = Column(String, nullable=False, server_default="internal")
    assignee_membership_id = Column(UUID(as_uuid=True), ForeignKey("memberships.id", ondelete="SET NULL"), nullable=True)
    due_date = Column(Date, nullable=True)
    needs_reassignment = Column(Boolean, nullable=False, server_default="false")
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        CheckConstraint("status in ('todo','in_progress','in_review','done')", name="ck_task_status"),
        CheckConstraint("priority in ('low','medium','high','urgent')", name="ck_task_priority"),
        CheckConstraint("visibility in ('internal','client_visible')", name="ck_task_visibility"),
        Index("ix_tasks_project", "project_id"),
        Index("ix_tasks_agency", "agency_id"),
    )


class Comment(Base):
    __tablename__ = "comments"
    id = uuid_col()
    agency_id = Column(UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False)
    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    author_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    author_type = Column(String, nullable=False)
    body = Column(Text, nullable=False)
    visibility = Column(String, nullable=False, server_default="client_visible")
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        CheckConstraint("author_type in ('staff','client')", name="ck_comment_author_type"),
        CheckConstraint("visibility in ('internal','client_visible')", name="ck_comment_visibility"),
        Index("ix_comments_task", "task_id"),
    )


class FileAttachment(Base):
    __tablename__ = "file_attachments"
    id = uuid_col()
    agency_id = Column(UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False)
    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    uploaded_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    uploaded_by_type = Column(String, nullable=False)
    filename = Column(String, nullable=False)
    storage_path = Column(String, nullable=False)
    visibility = Column(String, nullable=False, server_default="internal")
    status = Column(String, nullable=False, server_default="pending")
    reviewed_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        CheckConstraint("uploaded_by_type in ('staff','client')", name="ck_file_uploader_type"),
        CheckConstraint("visibility in ('internal','client_visible')", name="ck_file_visibility"),
        CheckConstraint("status in ('pending','approved','needs_changes')", name="ck_file_status"),
        Index("ix_files_task", "task_id"),
    )


class TimeEntry(Base):
    __tablename__ = "time_entries"
    id = uuid_col()
    agency_id = Column(UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False)
    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    membership_id = Column(UUID(as_uuid=True), ForeignKey("memberships.id", ondelete="CASCADE"), nullable=False)
    duration_minutes = Column(Integer, nullable=False)
    note = Column(Text, nullable=True)
    entry_date = Column(Date, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (
        CheckConstraint("duration_minutes > 0", name="ck_time_positive"),
        Index("ix_time_entries_task", "task_id"),
    )


class Invite(Base):
    __tablename__ = "invites"
    id = uuid_col()
    agency_id = Column(UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False)
    email = Column(String, nullable=False)  # always stored lowercased
    role = Column(String, nullable=False)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id", ondelete="CASCADE"), nullable=True)
    token = Column(String, nullable=False, unique=True)
    status = Column(String, nullable=False, server_default="pending")
    invited_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    expires_at = Column(DateTime(timezone=True), nullable=False)
    accepted_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint("role in ('agency_admin','agency_member','client_user')", name="ck_invite_role"),
        CheckConstraint("status in ('pending','accepted','revoked','expired')", name="ck_invite_status"),
        CheckConstraint(
            "(role = 'client_user' and client_id is not null) or (role != 'client_user' and client_id is null)",
            name="ck_invite_client_id_matches_role",
        ),
    )


class AuditLog(Base):
    __tablename__ = "audit_log"
    id = uuid_col()
    agency_id = Column(UUID(as_uuid=True), ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False)
    actor_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    action = Column(String, nullable=False)
    target_type = Column(String, nullable=False)
    target_id = Column(UUID(as_uuid=True), nullable=True)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
