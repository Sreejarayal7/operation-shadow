import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entity import Entity
from app.models.entity_mention import EntityMention


def list_mentions(db: Session, evidence_id: uuid.UUID) -> list[tuple[EntityMention, str]]:
    """Mentions of one evidence item in text order, with the entity's normalized value."""
    rows = db.execute(
        select(EntityMention, Entity.normalized_value)
        .join(Entity, Entity.id == EntityMention.entity_id)
        .where(EntityMention.evidence_id == evidence_id)
        .order_by(EntityMention.start_char.asc().nulls_last(), EntityMention.created_at)
    ).all()
    return [(mention, normalized) for mention, normalized in rows]