import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.routers.candidates import _fields
from app.schemas.candidate import CandidateOut
from app.schemas.decision import DecisionRequest, ReconsiderRequest
from app.services.access_service import require_case_role
from app.services.candidate_service import entity_lookup
from app.services.case_service import get_case
from app.services.decision_service import (
    CandidateNotFound,
    DecisionConflict,
    NotDecided,
    NotPending,
    decide,
    reconsider,
)

router = APIRouter(prefix="/cases/{case_id}/candidates", tags=["decisions"])


def _ensure_case_writable(db: Session, case_id: uuid.UUID) -> None:
    case = get_case(db, case_id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    if case.status == "archived":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Archived cases are read-only. Restore the case first.",
        )


@router.post("/{candidate_id}/decision", response_model=CandidateOut)
def decide_candidate(
    case_id: uuid.UUID,
    candidate_id: uuid.UUID,
    body: DecisionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Accept or reject a pending suggestion. Only a person can do this."""
    require_case_role(db, current_user, case_id, "analyst")
    _ensure_case_writable(db, case_id)
    try:
        link = decide(db, current_user.id, case_id, candidate_id, body.decision, body.note)
    except CandidateNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found")
    except NotPending:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This suggestion has already been decided.")
    except DecisionConflict as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=error.message)
    return CandidateOut(**_fields(link, entity_lookup(db, [link])))


@router.post("/{candidate_id}/reconsider", response_model=CandidateOut)
def reconsider_candidate(
    case_id: uuid.UUID,
    candidate_id: uuid.UUID,
    body: ReconsiderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Send a decided suggestion back to pending. A written reason is required."""
    require_case_role(db, current_user, case_id, "analyst")
    _ensure_case_writable(db, case_id)
    try:
        link = reconsider(db, current_user.id, case_id, candidate_id, body.note)
    except CandidateNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found")
    except NotDecided:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This suggestion is still pending.")
    return CandidateOut(**_fields(link, entity_lookup(db, [link])))