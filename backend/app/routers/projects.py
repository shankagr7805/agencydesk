import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_context, require_admin, Context
from app.models import Project, ProjectMember, Client
from app.schemas import ProjectCreate, ProjectOut

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=list[ProjectOut])
def list_projects(ctx: Context = Depends(get_context), db: Session = Depends(get_db)):
    # RLS narrows this automatically:
    #   agency_admin  -> every project in the agency
    #   agency_member -> only projects they're assigned to via project_members
    #   client_user   -> only projects belonging to their own client
    return db.query(Project).order_by(Project.created_at.desc()).all()


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, ctx: Context = Depends(require_admin), db: Session = Depends(get_db)):
    client = db.query(Client).filter(Client.id == payload.client_id).first()
    if not client:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Client not found")

    project = Project(agency_id=ctx.agency_id, client_id=payload.client_id,
                       name=payload.name, description=payload.description)
    db.add(project)
    db.flush()

    for membership_id in payload.member_ids:
        db.add(ProjectMember(agency_id=ctx.agency_id, project_id=project.id, membership_id=membership_id))

    return project


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: uuid.UUID, ctx: Context = Depends(get_context), db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return project


@router.post("/{project_id}/members/{membership_id}", status_code=status.HTTP_204_NO_CONTENT)
def add_project_member(project_id: uuid.UUID, membership_id: uuid.UUID,
                        ctx: Context = Depends(require_admin), db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    exists = db.query(ProjectMember).filter(ProjectMember.project_id == project_id,
                                             ProjectMember.membership_id == membership_id).first()
    if not exists:
        db.add(ProjectMember(agency_id=ctx.agency_id, project_id=project_id, membership_id=membership_id))
