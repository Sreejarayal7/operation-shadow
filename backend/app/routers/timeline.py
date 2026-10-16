import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.timeline import TimelineOut
from app.services.access_service import require_case_role
from app.services.entity_service import get_entity
from app.services.timeline_service import entity_filter_ids, list_timeline

router = APIRouter(prefix="/cases/{case_id}/timeline", tags=["timeline"])

EVIDENCE_TYPES = {"incident_report", "witness_statement", "vehicle_sighting", "location_sighting"}


def _aware(value: datetime | None) -> datetime | None:
    """A time without a timezone is treated as UTC, the same rule as for evidence."""
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


@router.get("", response_model=TimelineOut)
def read_timeline(
    case_id: uuid.UUID,
    q: str | None = Query(default=None, max_length=100),
    types: str | None = Query(default=None, max_length=200, description="Comma-separated evidence types"),
    entity_id: uuid.UUID | None = Query(default=None),
    include_confirmed_group: bool = Query(default=False),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    include_undated: bool = Query(default=True),
    order: Literal["asc", "desc"] = Query(default="asc"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_case_role(db, current_user, case_id, "viewer")

    selected_types: set[str] | None = None
    if types:
        selected_types = {value.strip().lower() for value in types.split(",") if value.strip()}
        unknown = selected_types - EVIDENCE_TYPES
        if unknown:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Unknown evidence type(s): {', '.join(sorted(unknown))}",
            )

    start, end = _aware(date_from), _aware(date_to)
    if start is not None and end is not None and start > end:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="The start date is after the end date."
        )

    filter_ids: set[uuid.UUID] | None = None
    if entity_id is not None:
        if get_entity(db, case_id, entity_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entity not found")
        filter_ids = entity_filter_ids(db, case_id, entity_id, include_confirmed_group)

    items, total, undated_total = list_timeline(
        db, case_id, q, selected_types, filter_ids, start, end, include_undated, order, limit, offset
    )
    return TimelineOut(
        items=items,
        total=total,
        undated_total=undated_total,
        limit=limit,
        offset=offset,
        filter_entity_ids=sorted(filter_ids) if filter_ids else [],
    )