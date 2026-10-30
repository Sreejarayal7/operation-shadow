import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.candidate_link import CandidateLink
from app.models.case import Case
from app.models.case_member import CaseMember
from app.models.entity import Entity
from app.models.evidence import Evidence
from app.schemas.dashboard import DashboardStats, RecentDecision, RecentEvidence

EVIDENCE_STATUSES = ("queued", "processing", "processed", "failed")
ENTITY_TYPES = ("PERSON", "LOCATION", "ORG", "PHONE", "VEHICLE")
LINK_STATUSES = ("pending", "accepted", "rejected")


def _grouped(db: Session, group_column, case_column, case_ids, keys) -> dict[str, int]:
    rows = db.execute(
        select(group_column, func.count()).where(case_column.in_(case_ids)).group_by(group_column)
    ).all()
    result = {key: 0 for key in keys}
    for key, count in rows:
        result[key] = count
    return result


def get_dashboard_stats(db: Session, user_id: uuid.UUID) -> DashboardStats:
    case_ids = select(CaseMember.case_id).where(CaseMember.user_id == user_id)

    case_rows = db.execute(
        select(Case.status, func.count()).where(Case.id.in_(case_ids)).group_by(Case.status)
    ).all()
    case_counts = {status: count for status, count in case_rows}

    evidence_by_status = _grouped(db, Evidence.status, Evidence.case_id, case_ids, EVIDENCE_STATUSES)
    entities_by_type = _grouped(db, Entity.entity_type, Entity.case_id, case_ids, ENTITY_TYPES)
    links_by_status = _grouped(db, CandidateLink.status, CandidateLink.case_id, case_ids, LINK_STATUSES)

    recent_evidence = db.execute(
        select(
            Evidence.id,
            Evidence.case_id,
            Case.case_code,
            Evidence.title,
            Evidence.evidence_type,
            Evidence.status,
            Evidence.created_at,
        )
        .join(Case, Case.id == Evidence.case_id)
        .where(Evidence.case_id.in_(case_ids))
        .order_by(Evidence.created_at.desc())
        .limit(5)
    ).all()

    recent_decisions = db.execute(
        select(
            CandidateLink.id,
            CandidateLink.case_id,
            Case.case_code,
            CandidateLink.status,
            CandidateLink.decided_at,
        )
        .join(Case, Case.id == CandidateLink.case_id)
        .where(CandidateLink.case_id.in_(case_ids), CandidateLink.status != "pending")
        .order_by(CandidateLink.decided_at.desc())
        .limit(5)
    ).all()

    return DashboardStats(
        active_cases=case_counts.get("active", 0),
        archived_cases=case_counts.get("archived", 0),
        evidence_total=sum(evidence_by_status.values()),
        evidence_by_status=evidence_by_status,
        entities_total=sum(entities_by_type.values()),
        entities_by_type=entities_by_type,
        links_by_status=links_by_status,
        recent_evidence=[
            RecentEvidence(
                id=r[0],
                case_id=r[1],
                case_code=r[2],
                title=r[3],
                evidence_type=r[4],
                status=r[5],
                created_at=r[6],
            )
            for r in recent_evidence
        ],
        recent_decisions=[
            RecentDecision(
                link_id=r[0], case_id=r[1], case_code=r[2], status=r[3], decided_at=r[4]
            )
            for r in recent_decisions
        ],
    )