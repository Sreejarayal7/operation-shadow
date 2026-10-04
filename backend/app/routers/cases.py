import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.case import Case
from app.models.user import User
from app.schemas.case import CaseCreate, CaseListOut, CaseOut, CaseUpdate
from app.services.access_service import require_case_role
from app.services.case_service import CaseArchived, create_case, get_case, list_cases, update_case

router = APIRouter(prefix="/cases", tags=["cases"])


def _out(case: Case, role: str) -> CaseOut:
    return CaseOut(
        id=case.id,
        case_code=case.case_code,
        title=case.title,
        description=case.description,
        status=case.status,
        created_by=case.created_by,
        created_at=case.created_at,
        updated_at=case.updated_at,
        my_role=role,
    )


@router.post("", response_model=CaseOut, status_code=status.HTTP_201_CREATED)
def create(
    body: CaseCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot create cases")
    case = create_case(db, current_user.id, body.title, body.description)
    return _out(case, "owner")


@router.get("", response_model=CaseListOut)
def list_all(
    q: str | None = Query(default=None, max_length=100),
    status_filter: Literal["active", "archived"] | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows, total = list_cases(db, current_user.id, q, status_filter, limit, offset)
    return CaseListOut(
        items=[_out(case, role) for case, role in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{case_id}", response_model=CaseOut)
def read(
    case_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role = require_case_role(db, current_user, case_id, "viewer")
    case = get_case(db, case_id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return _out(case, role)


@router.patch("/{case_id}", response_model=CaseOut)
def update(
    case_id: uuid.UUID,
    body: CaseUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    changes = body.model_dump(exclude_unset=True)
    # Archiving or un-archiving is an owner action; other edits need analyst or higher.
    minimum = "owner" if changes.get("status") is not None else "analyst"
    role = require_case_role(db, current_user, case_id, minimum)

    case = get_case(db, case_id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    try:
        case = update_case(db, current_user.id, case, changes)
    except CaseArchived:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Archived cases are read-only. Un-archive the case first.",
        )
    return _out(case, role)