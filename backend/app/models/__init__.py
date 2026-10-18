# Importing every model here registers it with Base.metadata,
# which is what Alembic reads when it generates migrations.
from app.models.audit_event import AuditEvent
from app.models.candidate_link import CandidateLink
from app.models.case import Case
from app.models.case_member import CaseMember
from app.models.dataset import Dataset, DatasetRecord, EvaluationRun, ImportRun
from app.models.entity import Entity
from app.models.entity_mention import EntityMention
from app.models.evidence import Evidence
from app.models.refresh_token import RefreshToken
from app.models.relationship import Relationship
from app.models.user import User

__all__ = [
    "AuditEvent",
    "CandidateLink",
    "Case",
    "CaseMember",
    "Dataset",
    "DatasetRecord",
    "Entity",
    "EntityMention",
    "EvaluationRun",
    "Evidence",
    "ImportRun",
    "RefreshToken",
    "Relationship",
    "User",
]