import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel


class EntitySummary(BaseModel):
    id: uuid.UUID
    entity_type: str
    canonical_value: str  # first spelling seen
    normalized_value: str
    mention_count: int


class CandidateOut(BaseModel):
    id: uuid.UUID
    case_id: uuid.UUID
    entity_type: str
    status: str  # pending, accepted or rejected
    similarity_score: float  # string similarity from 0 to 1, NOT a probability
    config_version: str
    created_at: datetime
    decided_by: uuid.UUID | None
    decided_at: datetime | None
    decision_note: str | None
    entity_a: EntitySummary
    entity_b: EntitySummary


class SourceMention(BaseModel):
    evidence_id: uuid.UUID
    evidence_title: str
    surface_text: str
    start_char: int | None
    end_char: int | None
    extractor: str


class CandidateDetailOut(CandidateOut):
    explanation: dict[str, Any]
    sources_a: list[SourceMention]
    sources_b: list[SourceMention]


class CandidateListOut(BaseModel):
    items: list[CandidateOut]
    total: int
    limit: int
    offset: int
    score_meaning: str


class GenerationOut(BaseModel):
    compared_pairs: int
    created: int
    updated: int
    unchanged: int
    removed_stale: int
    kept_decided: int
    skipped_types: dict[str, int]