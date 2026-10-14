import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.graph import GraphOut
from app.services.access_service import require_case_role
from app.services.graph_service import build_graph

router = APIRouter(prefix="/cases/{case_id}/graph", tags=["graph"])

ENTITY_TYPES = {"PERSON", "LOCATION", "ORG", "PHONE", "VEHICLE"}


@router.get("", response_model=GraphOut)
def read_graph(
    case_id: uuid.UUID,
    types: str | None = Query(default=None, max_length=100, description="Comma-separated entity types"),
    include_suggestions: bool = Query(default=True),
    include_cooccurrence: bool = Query(default=True),
    max_nodes: int = Query(default=300, ge=10, le=1000),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_case_role(db, current_user, case_id, "viewer")

    selected: set[str] | None = None
    if types:
        selected = {value.strip().upper() for value in types.split(",") if value.strip()}
        unknown = selected - ENTITY_TYPES
        if unknown:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Unknown entity type(s): {', '.join(sorted(unknown))}",
            )
    return build_graph(db, case_id, selected, include_suggestions, include_cooccurrence, max_nodes)