import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class GraphNode(BaseModel):
    id: uuid.UUID
    entity_type: str
    label: str  # the first spelling seen
    normalized_value: str
    mention_count: int
    evidence_count: int
    confirmed_links: int  # number of confirmed links to other records
    group: int | None  # records joined by confirmed links share a number; None if alone


class GraphEdge(BaseModel):
    id: str
    source: uuid.UUID
    target: uuid.UUID
    # confirmed: accepted by an analyst. suggested: pending, NOT a fact.
    # rejected: an analyst decided against it. co_mention: appear in the same evidence.
    kind: Literal["confirmed", "suggested", "rejected", "co_mention"]
    status: str | None
    candidate_id: uuid.UUID | None
    relationship_id: uuid.UUID | None
    score: float | None  # string similarity, not a probability
    weight: int | None  # for co_mention: how many evidence items
    evidence_ids: list[uuid.UUID]
    decided_at: datetime | None
    note: str | None


class GraphOut(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    total_nodes: int
    shown_nodes: int
    truncated: bool
    groups: int
    skipped_evidence: int  # evidence items with too many entities for co_mention edges