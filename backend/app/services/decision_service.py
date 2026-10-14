import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.candidate_link import CandidateLink
from app.models.relationship import Relationship
from app.services.audit_service import record_event


class CandidateNotFound(Exception):
    """No such suggestion in this case."""


class NotPending(Exception):
    """The suggestion has already been decided."""


class NotDecided(Exception):
    """The suggestion is still pending, so there is nothing to reconsider."""


class DecisionConflict(Exception):
    """The decision would contradict an earlier one. The message is safe to show."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _lock(db: Session, case_id: uuid.UUID) -> None:
    """One decision at a time per case, so two analysts cannot create contradictory records."""
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"decisions:{case_id}"}
    )


def _load(db: Session, case_id: uuid.UUID, candidate_id: uuid.UUID) -> CandidateLink:
    link = db.scalar(
        select(CandidateLink)
        .where(CandidateLink.id == candidate_id, CandidateLink.case_id == case_id)
        .with_for_update()
    )
    if link is None:
        raise CandidateNotFound
    return link


def _component(db: Session, case_id: uuid.UUID, start: uuid.UUID) -> set[uuid.UUID]:
    """All entities connected to 'start' through accepted (not revoked) relationships."""
    rows = db.execute(
        select(Relationship.entity_a_id, Relationship.entity_b_id).where(
            Relationship.case_id == case_id, Relationship.revoked_at.is_(None)
        )
    ).all()
    adjacency: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for first, second in rows:
        adjacency[first].add(second)
        adjacency[second].add(first)

    seen = {start}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for neighbour in adjacency[current]:
            if neighbour not in seen:
                seen.add(neighbour)
                queue.append(neighbour)
    return seen


def decide(
    db: Session,
    actor_id: uuid.UUID,
    case_id: uuid.UUID,
    candidate_id: uuid.UUID,
    decision: str,
    note: str | None,
) -> CandidateLink:
    _lock(db, case_id)
    link = _load(db, case_id, candidate_id)
    if link.status != "pending":
        raise NotPending
    now = datetime.now(timezone.utc)

    if decision == "accept":
        merged = _component(db, case_id, link.entity_a_id) | _component(db, case_id, link.entity_b_id)
        contradicted = db.scalar(
            select(CandidateLink.id)
            .where(
                CandidateLink.case_id == case_id,
                CandidateLink.status == "rejected",
                CandidateLink.entity_a_id.in_(merged),
                CandidateLink.entity_b_id.in_(merged),
            )
            .limit(1)
        )
        if contradicted is not None:
            raise DecisionConflict(
                "Accepting this would link records that were already rejected as a match "
                "(directly or through other accepted links). Reconsider that earlier decision first."
            )

        relationship = db.scalar(
            select(Relationship).where(Relationship.candidate_link_id == link.id)
        )
        if relationship is None:
            db.add(
                Relationship(
                    case_id=case_id,
                    candidate_link_id=link.id,
                    relation_type="SAME_AS",
                    entity_a_id=link.entity_a_id,
                    entity_b_id=link.entity_b_id,
                    created_by=actor_id,
                    created_at=now,
                )
            )
        else:
            # Accepted again after being reconsidered: the earlier history stays in the audit log.
            relationship.created_by = actor_id
            relationship.created_at = now
            relationship.revoked_by = None
            relationship.revoked_at = None
        link.status = "accepted"
    else:
        if link.entity_a_id in _component(db, case_id, link.entity_b_id):
            raise DecisionConflict(
                "These two records are already connected through other accepted links. "
                "Reconsider one of those first."
            )
        link.status = "rejected"

    link.decided_by = actor_id
    link.decided_at = now
    link.decision_note = note
    record_event(
        db,
        f"candidate.{decision}",
        user_id=actor_id,
        target_type="candidate_link",
        target_id=link.id,
        detail={
            "case_id": str(case_id),
            "score": link.similarity_score,
            "config_version": link.config_version,
            "has_note": note is not None,
        },
        commit=False,
    )
    db.commit()
    db.refresh(link)
    return link


def reconsider(
    db: Session,
    actor_id: uuid.UUID,
    case_id: uuid.UUID,
    candidate_id: uuid.UUID,
    note: str,
) -> CandidateLink:
    """Send a decided suggestion back to 'pending'. An accepted relationship is revoked."""
    _lock(db, case_id)
    link = _load(db, case_id, candidate_id)
    if link.status == "pending":
        raise NotDecided
    previous = link.status
    now = datetime.now(timezone.utc)

    if previous == "accepted":
        relationship = db.scalar(
            select(Relationship).where(
                Relationship.candidate_link_id == link.id, Relationship.revoked_at.is_(None)
            )
        )
        if relationship is not None:
            relationship.revoked_by = actor_id
            relationship.revoked_at = now

    link.status = "pending"
    link.decided_by = None
    link.decided_at = None
    link.decision_note = None
    record_event(
        db,
        "candidate.reconsider",
        user_id=actor_id,
        target_type="candidate_link",
        target_id=link.id,
        detail={"case_id": str(case_id), "previous_status": previous, "reason": note},
        commit=False,
    )
    db.commit()
    db.refresh(link)
    return link