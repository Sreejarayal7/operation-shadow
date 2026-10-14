import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.routers.candidates import _fields
from app.schemas.candidate import CandidateOut, SourceMention
from app.schemas.entity_views import EntityDetailOut, EntityListItem, EntityListOut
from app.services.access_service import require_case_role
from app.services.candidate_service import entity_lookup, source_mentions
from app.services.entity_service import entity_counts, get_entity, links_of_entity, list_entities

router = APIRouter(prefix="/cases/{case_id}/entities", tags=["entities"])

MAX_SOURCES = 50


@router.get("", response_model=EntityListOut)
def list_all(
    case_id: uuid.UUID,
    q: str | None = Query(default=None, max_length=100),
    entity_type: Literal["PERSON", "LOCATION", "ORG", "PHONE", "VEHICLE"] | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_case_role(db, current_user, case_id, "viewer")
    rows, total = list_entities(db, case_id, q, entity_type, limit, offset)
    items = [
        EntityListItem(
            id=entity.id,
            entity_type=entity.entity_type,
            canonical_value=entity.canonical_value,
            normalized_value=entity.normalized_value,
            mention_count=mentions,
            evidence_count=evidence_items,
        )
        for entity, mentions, evidence_items in rows
    ]
    return EntityListOut(items=items, total=total, limit=limit, offset=offset)


@router.get("/{entity_id}", response_model=EntityDetailOut)
def read(
    case_id: uuid.UUID,
    entity_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_case_role(db, current_user, case_id, "viewer")
    entity = get_entity(db, case_id, entity_id)
    if entity is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entity not found")

    mentions, evidence_items = entity_counts(db, entity.id)
    sources = [
        SourceMention(
            evidence_id=mention.evidence_id,
            evidence_title=title,
            surface_text=mention.surface_text,
            start_char=mention.start_char,
            end_char=mention.end_char,
            extractor=mention.extractor,
        )
        for mention, title in source_mentions(db, entity.id, limit=MAX_SOURCES)
    ]
    links = links_of_entity(db, case_id, entity.id)
    lookup = entity_lookup(db, links)
    return EntityDetailOut(
        id=entity.id,
        entity_type=entity.entity_type,
        canonical_value=entity.canonical_value,
        normalized_value=entity.normalized_value,
        mention_count=mentions,
        evidence_count=evidence_items,
        sources=sources,
        sources_truncated=mentions > len(sources),
        candidates=[CandidateOut(**_fields(link, lookup)) for link in links],
    )