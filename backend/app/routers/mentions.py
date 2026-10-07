import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.entity import MentionListOut, MentionOut
from app.services.access_service import require_case_role
from app.services.evidence_service import get_evidence
from app.services.mention_service import list_mentions

router = APIRouter(prefix="/cases/{case_id}/evidence/{evidence_id}/mentions", tags=["mentions"])


@router.get("", response_model=MentionListOut)
def read_mentions(
    case_id: uuid.UUID,
    evidence_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_case_role(db, current_user, case_id, "viewer")
    evidence = get_evidence(db, case_id, evidence_id)
    if evidence is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence not found")
    items = [
        MentionOut(
            id=mention.id,
            entity_id=mention.entity_id,
            entity_type=mention.entity_type,
            surface_text=mention.surface_text,
            normalized_value=normalized,
            start_char=mention.start_char,
            end_char=mention.end_char,
            extractor=mention.extractor,
            extractor_confidence=mention.extractor_confidence,
        )
        for mention, normalized in list_mentions(db, evidence.id)
    ]
    return MentionListOut(evidence_status=evidence.status, items=items)