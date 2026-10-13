import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.candidate_link import CandidateLink
from app.models.entity import Entity
from app.models.entity_mention import EntityMention
from app.models.evidence import Evidence

EntityLookup = dict[uuid.UUID, tuple[Entity, int]]


def entity_lookup(db: Session, links: list[CandidateLink]) -> EntityLookup:
    """The entities behind a set of links, with how many times each one was mentioned."""
    ids = {link.entity_a_id for link in links} | {link.entity_b_id for link in links}
    if not ids:
        return {}
    entities = {entity.id: entity for entity in db.scalars(select(Entity).where(Entity.id.in_(ids)))}
    counts = dict(
        db.execute(
            select(EntityMention.entity_id, func.count())
            .where(EntityMention.entity_id.in_(ids))
            .group_by(EntityMention.entity_id)
        ).all()
    )
    return {entity_id: (entity, counts.get(entity_id, 0)) for entity_id, entity in entities.items()}


def list_candidates(
    db: Session,
    case_id: uuid.UUID,
    status: str | None,
    entity_type: str | None,
    limit: int,
    offset: int,
) -> tuple[list[CandidateLink], int, EntityLookup]:
    conditions = [CandidateLink.case_id == case_id]
    if status:
        conditions.append(CandidateLink.status == status)
    if entity_type:
        conditions.append(
            CandidateLink.entity_a_id.in_(
                select(Entity.id).where(Entity.case_id == case_id, Entity.entity_type == entity_type)
            )
        )
    total = db.scalar(select(func.count()).select_from(CandidateLink).where(*conditions)) or 0
    links = list(
        db.scalars(
            select(CandidateLink)
            .where(*conditions)
            .order_by(CandidateLink.similarity_score.desc(), CandidateLink.id)
            .limit(limit)
            .offset(offset)
        )
    )
    return links, total, entity_lookup(db, links)


def get_candidate(db: Session, case_id: uuid.UUID, candidate_id: uuid.UUID) -> CandidateLink | None:
    """The case id is part of the lookup, so a link from another case is never returned."""
    return db.scalar(
        select(CandidateLink).where(CandidateLink.id == candidate_id, CandidateLink.case_id == case_id)
    )


def source_mentions(
    db: Session, entity_id: uuid.UUID, limit: int = 20
) -> list[tuple[EntityMention, str]]:
    """Where an entity appears: the mention and the title of the evidence it came from."""
    rows = db.execute(
        select(EntityMention, Evidence.title)
        .join(Evidence, Evidence.id == EntityMention.evidence_id)
        .where(EntityMention.entity_id == entity_id)
        .order_by(EntityMention.created_at)
        .limit(limit)
    ).all()
    return [(mention, title) for mention, title in rows]