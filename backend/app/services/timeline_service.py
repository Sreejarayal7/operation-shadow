import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.entity import Entity
from app.models.entity_mention import EntityMention
from app.models.evidence import Evidence
from app.services.decision_service import _component

MAX_ENTITIES_PER_ITEM = 8


def _escape_like(text_value: str) -> str:
    return text_value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def entity_filter_ids(
    db: Session, case_id: uuid.UUID, entity_id: uuid.UUID, include_confirmed_group: bool
) -> set[uuid.UUID]:
    """The records to filter by: just this one, or everything an analyst joined to it."""
    if include_confirmed_group:
        return _component(db, case_id, entity_id)
    return {entity_id}


def list_timeline(
    db: Session,
    case_id: uuid.UUID,
    q: str | None,
    evidence_types: set[str] | None,
    entity_ids: set[uuid.UUID] | None,
    date_from: datetime | None,
    date_to: datetime | None,
    include_undated: bool,
    order: str,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int, int]:
    conditions = [Evidence.case_id == case_id]
    if evidence_types:
        conditions.append(Evidence.evidence_type.in_(evidence_types))
    if q:
        pattern = f"%{_escape_like(q.strip())}%"
        conditions.append(
            or_(
                Evidence.title.ilike(pattern, escape="\\"),
                Evidence.raw_text.ilike(pattern, escape="\\"),
            )
        )
    if entity_ids:
        conditions.append(
            Evidence.id.in_(
                select(EntityMention.evidence_id).where(EntityMention.entity_id.in_(entity_ids))
            )
        )

    # A date range can only match items that have a time, so undated items drop out.
    if date_from is not None:
        conditions.append(Evidence.event_time >= date_from)
    if date_to is not None:
        conditions.append(Evidence.event_time <= date_to)
    if date_from is None and date_to is None and not include_undated:
        conditions.append(Evidence.event_time.is_not(None))

    total = db.scalar(select(func.count()).select_from(Evidence).where(*conditions)) or 0
    undated_total = (
        db.scalar(
            select(func.count()).select_from(Evidence).where(*conditions, Evidence.event_time.is_(None))
        )
        or 0
    )

    if order == "desc":
        ordering = (Evidence.event_time.desc().nulls_last(), Evidence.created_at.desc(), Evidence.id)
    else:
        ordering = (Evidence.event_time.asc().nulls_last(), Evidence.created_at.asc(), Evidence.id)
    evidence_rows = list(
        db.scalars(select(Evidence).where(*conditions).order_by(*ordering).limit(limit).offset(offset))
    )

    ids = [evidence.id for evidence in evidence_rows]
    entities_by_evidence: dict[uuid.UUID, list[Entity]] = {}
    mention_counts: dict[uuid.UUID, int] = {}
    if ids:
        mention_rows = db.execute(
            select(EntityMention.evidence_id, Entity)
            .join(Entity, Entity.id == EntityMention.entity_id)
            .where(EntityMention.evidence_id.in_(ids))
            .order_by(
                EntityMention.evidence_id,
                EntityMention.start_char.asc().nulls_last(),
                EntityMention.created_at,
            )
        ).all()
        seen: dict[uuid.UUID, set[uuid.UUID]] = {}
        for evidence_id, entity in mention_rows:
            mention_counts[evidence_id] = mention_counts.get(evidence_id, 0) + 1
            if entity.id not in seen.setdefault(evidence_id, set()):
                seen[evidence_id].add(entity.id)
                entities_by_evidence.setdefault(evidence_id, []).append(entity)

    now = datetime.now(timezone.utc)
    items: list[dict[str, Any]] = []
    for evidence in evidence_rows:
        distinct = entities_by_evidence.get(evidence.id, [])
        warning = None
        if evidence.event_time is not None and evidence.event_time > now:
            warning = "This date is in the future."
        items.append(
            {
                "id": evidence.id,
                "title": evidence.title,
                "evidence_type": evidence.evidence_type,
                "event_time": evidence.event_time,
                "time_certainty": evidence.time_certainty,
                "time_warning": warning,
                "location_text": evidence.location_text,
                "source": evidence.source,
                "status": evidence.status,
                "mention_count": mention_counts.get(evidence.id, 0),
                "entities": [
                    {"id": entity.id, "entity_type": entity.entity_type, "label": entity.canonical_value}
                    for entity in distinct[:MAX_ENTITIES_PER_ITEM]
                ],
                "entities_truncated": len(distinct) > MAX_ENTITIES_PER_ITEM,
            }
        )
    return items, total, undated_total