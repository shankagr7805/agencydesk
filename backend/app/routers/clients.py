import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_context, require_staff, require_admin, Context
from app.models import Client
from app.schemas import ClientCreate, ClientOut

router = APIRouter(prefix="/clients", tags=["clients"])


@router.get("", response_model=list[ClientOut])
def list_clients(ctx: Context = Depends(get_context), db: Session = Depends(get_db)):
    # No manual agency_id filter needed: RLS already restricts this to the
    # caller's tenant (and, for a client_user, to their own single client).
    return db.query(Client).order_by(Client.created_at.desc()).all()


@router.post("", response_model=ClientOut, status_code=status.HTTP_201_CREATED)
def create_client(payload: ClientCreate, ctx: Context = Depends(require_admin), db: Session = Depends(get_db)):
    client = Client(agency_id=ctx.agency_id, name=payload.name)
    db.add(client)
    db.flush()
    return client


@router.get("/{client_id}", response_model=ClientOut)
def get_client(client_id: uuid.UUID, ctx: Context = Depends(get_context), db: Session = Depends(get_db)):
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return client
