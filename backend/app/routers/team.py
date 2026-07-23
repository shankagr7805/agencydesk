import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_staff, require_admin, Context
from app.models import Membership, Task, ProjectMember, AuditLog
from app.schemas import MembershipOut

router = APIRouter(prefix="/team", tags=["team"])


@router.get("", response_model=list[MembershipOut])
def list_team(ctx: Context = Depends(require_staff), db: Session = Depends(get_db)):
    rows = db.execute(text("""
        SELECT m.id, m.user_id, u.name, u.email, m.role, m.status
        FROM memberships m JOIN users u ON u.id = m.user_id
        WHERE m.agency_id::text = current_setting('app.agency_id', true)
        ORDER BY m.created_at
    """)).mappings().all()
    return [MembershipOut(**r) for r in rows]


@router.post("/{membership_id}/remove", status_code=status.HTTP_200_OK)
def remove_team_member(membership_id: uuid.UUID, ctx: Context = Depends(require_admin), db: Session = Depends(get_db)):
    """Edge case: removing a team member mid-task.

    Decision (documented in DESIGN.md): the membership is soft-deleted
    (status='removed', so RLS/login immediately stop granting them access --
    they cannot be reasoned about as "still assigned" from that instant on),
    every task still assigned to them is unassigned and flagged
    needs_reassignment=true so an admin sees exactly what needs a new
    owner, and their project_members rows are dropped since an inactive
    membership shouldn't keep showing up as "on" a project. Nothing is
    silently deleted or hidden -- the audit_log row records what happened
    and how many tasks were affected, and every unassigned task is still
    fully intact (title, history, comments, time already logged)."""
    membership = db.query(Membership).filter(Membership.id == membership_id).first()
    if not membership:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    if membership.role == "agency_admin":
        remaining_admins = db.query(Membership).filter(
            Membership.agency_id == ctx.agency_id, Membership.role == "agency_admin",
            Membership.status == "active", Membership.id != membership_id,
        ).count()
        if remaining_admins == 0:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cannot remove the last agency_admin")

    membership.status = "removed"

    affected_tasks = db.query(Task).filter(Task.assignee_membership_id == membership_id).all()
    for task in affected_tasks:
        task.assignee_membership_id = None
        task.needs_reassignment = True

    db.query(ProjectMember).filter(ProjectMember.membership_id == membership_id).delete()

    db.add(AuditLog(
        agency_id=ctx.agency_id, actor_user_id=ctx.user_id, action="member_removed",
        target_type="membership", target_id=membership_id,
        details=f"{len(affected_tasks)} task(s) unassigned and flagged needs_reassignment",
    ))
    db.flush()

    return {"removed_membership_id": str(membership_id), "tasks_flagged_for_reassignment": len(affected_tasks)}
