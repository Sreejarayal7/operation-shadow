import uuid

from pydantic import BaseModel

from app.schemas.candidate import CandidateOut, SourceMention


class EntityListItem(BaseModel):
    id: uuid.UUID
    entity_type: str
    canonical_value: str  # the first spelling seen
    normalized_value: str
    mention_count: int
    evidence_count: int


class EntityListOut(BaseModel):
    items: list[EntityListItem]
    total: int
    limit: int
    offset: int


class EntityDetailOut(EntityListItem):
    sources: list[SourceMention]
    sources_truncated: bool
    # Suggestions involving this entity (pending, accepted and rejected).
    candidates: list[CandidateOut]