from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.audit import AuditListOut, ChainStatus
from app.services.audit_query_service import chain_status, list_events

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("/events", response_model=AuditListOut)
def events(
    action: str | None = Query(default=None, max_length=50),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items, total = list_events(db, current_user.id, action, limit, offset)
    return AuditListOut(items=items, total=total, limit=limit, offset=offset)


@router.get("/verify", response_model=ChainStatus)
def verify(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return chain_status(db)