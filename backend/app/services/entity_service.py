import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.candidate_link import CandidateLink
from app.models.entity import Entity
from app.models.entity_mention import EntityMention


def _escape_like(text_value: str) -> str:
    return text_value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_entities(
    db: Session,
    case_id: uuid.UUID,
    q: str | None,
    entity_type: str | None,
    limit: int,
    offset: int,
) -> tuple[list[tuple[Entity, int, int]], int]:
    """Entities that appear in at least one evidence item, most mentioned first."""
    conditions = [Entity.case_id == case_id]
    if entity_type:
        conditions.append(Entity.entity_type == entity_type)
    if q:
        pattern = f"%{_escape_like(q.strip())}%"
        conditions.append(
            or_(
                Entity.canonical_value.ilike(pattern, escape="\\"),
                Entity.normalized_value.ilike(pattern, escape="\\"),
            )
        )

    mentions = func.count(EntityMention.id)
    evidence_items = func.count(func.distinct(EntityMention.evidence_id))
    base = (
        select(Entity, mentions.label("mentions"), evidence_items.label("evidence_items"))
        .join(EntityMention, EntityMention.entity_id == Entity.id)
        .where(*conditions)
        .group_by(Entity.id)
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(
        base.order_by(mentions.desc(), Entity.canonical_value, Entity.id).limit(limit).offset(offset)
    ).all()
    return [(entity, count, evidence_count) for entity, count, evidence_count in rows], total


def get_entity(db: Session, case_id: uuid.UUID, entity_id: uuid.UUID) -> Entity | None:
    """The case id is part of the lookup, so an entity from another case is never returned."""
    return db.scalar(select(Entity).where(Entity.id == entity_id, Entity.case_id == case_id))


def entity_counts(db: Session, entity_id: uuid.UUID) -> tuple[int, int]:
    mentions, evidence_items = db.execute(
        select(func.count(EntityMention.id), func.count(func.distinct(EntityMention.evidence_id))).where(
            EntityMention.entity_id == entity_id
        )
    ).one()
    return mentions, evidence_items


def links_of_entity(db: Session, case_id: uuid.UUID, entity_id: uuid.UUID) -> list[CandidateLink]:
    return list(
        db.scalars(
            select(CandidateLink)
            .where(
                CandidateLink.case_id == case_id,
                or_(CandidateLink.entity_a_id == entity_id, CandidateLink.entity_b_id == entity_id),
            )
            .order_by(CandidateLink.similarity_score.desc(), CandidateLink.id)
        )
    )