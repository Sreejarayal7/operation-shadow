import uuid
from datetime import datetime

from pydantic import BaseModel


class RecentEvidence(BaseModel):
    id: uuid.UUID
    case_id: uuid.UUID
    case_code: str
    title: str
    evidence_type: str
    status: str
    created_at: datetime


class RecentDecision(BaseModel):
    link_id: uuid.UUID
    case_id: uuid.UUID
    case_code: str
    status: str
    decided_at: datetime


class DashboardStats(BaseModel):
    active_cases: int
    archived_cases: int
    evidence_total: int
    evidence_by_status: dict[str, int]
    entities_total: int
    entities_by_type: dict[str, int]
    links_by_status: dict[str, int]
    recent_evidence: list[RecentEvidence]
    recent_decisions: list[RecentDecision]