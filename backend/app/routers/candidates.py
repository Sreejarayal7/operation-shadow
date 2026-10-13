import uuid
from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.candidate_link import CandidateLink
from app.models.entity import Entity
from app.models.user import User
from app.resolution.scorer import SCORE_MEANING
from app.schemas.candidate import (
    CandidateDetailOut,
    CandidateListOut,
    CandidateOut,
    EntitySummary,
    GenerationOut,
    SourceMention,
)
from app.services.access_service import require_case_role
from app.services.candidate_service import (
    EntityLookup,
    entity_lookup,
    get_candidate,
    list_candidates,
    source_mentions,
)
from app.services.case_service import get_case
from app.services.resolution_service import generate_candidates

router = APIRouter(prefix="/cases/{case_id}/candidates", tags=["candidates"])


def _summary(entity: Entity, mention_count: int) -> EntitySummary:
    return EntitySummary(
        id=entity.id,
        entity_type=entity.entity_type,
        canonical_value=entity.canonical_value,
        normalized_value=entity.normalized_value,
        mention_count=mention_count,
    )


def _fields(link: CandidateLink, lookup: EntityLookup) -> dict:
    entity_a, count_a = lookup[link.entity_a_id]
    entity_b, count_b = lookup[link.entity_b_id]
    return {
        "id": link.id,
        "case_id": link.case_id,
        "entity_type": entity_a.entity_type,
        "status": link.status,
        "similarity_score": link.similarity_score,
        "config_version": link.config_version,
        "created_at": link.created_at,
        "decided_by": link.decided_by,
        "decided_at": link.decided_at,
        "decision_note": link.decision_note,
        "entity_a": _summary(entity_a, count_a),
        "entity_b": _summary(entity_b, count_b),
    }


def _sources(db: Session, entity_id: uuid.UUID) -> list[SourceMention]:
    return [
        SourceMention(
            evidence_id=mention.evidence_id,
            evidence_title=title,
            surface_text=mention.surface_text,
            start_char=mention.start_char,
            end_char=mention.end_char,
            extractor=mention.extractor,
        )
        for mention, title in source_mentions(db, entity_id)
    ]


@router.get("", response_model=CandidateListOut)
def list_all(
    case_id: uuid.UUID,
    status_filter: Literal["pending", "accepted", "rejected"] | None = Query(default=None, alias="status"),
    entity_type: Literal["PERSON", "LOCATION", "ORG", "PHONE", "VEHICLE"] | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_case_role(db, current_user, case_id, "viewer")
    links, total, lookup = list_candidates(db, case_id, status_filter, entity_type, limit, offset)
    return CandidateListOut(
        items=[CandidateOut(**_fields(link, lookup)) for link in links],
        total=total,
        limit=limit,
        offset=offset,
        score_meaning=SCORE_MEANING,
    )


@router.get("/{candidate_id}", response_model=CandidateDetailOut)
def read(
    case_id: uuid.UUID,
    candidate_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_case_role(db, current_user, case_id, "viewer")
    link = get_candidate(db, case_id, candidate_id)
    if link is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found")
    lookup = entity_lookup(db, [link])
    return CandidateDetailOut(
        **_fields(link, lookup),
        explanation=link.explanation,
        sources_a=_sources(db, link.entity_a_id),
        sources_b=_sources(db, link.entity_b_id),
    )


@router.post("/generate", response_model=GenerationOut)
def generate(
    case_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Run the matching engine for this case. It only ever creates 'pending' suggestions."""
    require_case_role(db, current_user, case_id, "analyst")
    case = get_case(db, case_id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    if case.status == "archived":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Archived cases are read-only. Restore the case first.",
        )
    summary = generate_candidates(db, case_id, current_user.id)
    return GenerationOut(**asdict(summary))