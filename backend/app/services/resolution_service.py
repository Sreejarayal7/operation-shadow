import json
import uuid
from dataclasses import asdict, dataclass, field
from itertools import combinations

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.candidate_link import CandidateLink
from app.models.entity import Entity
from app.models.entity_mention import EntityMention
from app.resolution.config import DEFAULT_CONFIG, MatchConfig
from app.resolution.scorer import EntityView, compare_entities
from app.services.audit_service import record_event


@dataclass
class GenerationSummary:
    compared_pairs: int = 0
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    removed_stale: int = 0
    kept_decided: int = 0  # pairs an analyst already decided; never touched
    skipped_types: dict[str, int] = field(default_factory=dict)  # type -> number of entities


def _view(entity: Entity) -> EntityView:
    return EntityView(
        entity_type=entity.entity_type,
        canonical_value=entity.canonical_value,
        normalized_value=entity.normalized_value,
        attributes=dict(entity.attributes or {}),
    )


def generate_candidates(
    db: Session,
    case_id: uuid.UUID,
    actor_id: uuid.UUID | None,
    config: MatchConfig = DEFAULT_CONFIG,
) -> GenerationSummary:
    """Suggest pairs of similar entities inside one case. Suggestions are always 'pending'."""
    # One run per case at a time. The lock is released when this transaction ends.
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"candidates:{case_id}"})

    summary = GenerationSummary()
    all_entities = {
        entity.id: entity for entity in db.scalars(select(Entity).where(Entity.case_id == case_id))
    }
    with_mentions = set(
        db.scalars(
            select(EntityMention.entity_id).where(
                EntityMention.entity_id.in_(list(all_entities)) if all_entities else False
            )
        )
    )
    existing = {
        (link.entity_a_id, link.entity_b_id): link
        for link in db.scalars(select(CandidateLink).where(CandidateLink.case_id == case_id))
    }

    by_type: dict[str, list[Entity]] = {}
    for entity_id in with_mentions:
        entity = all_entities[entity_id]
        by_type.setdefault(entity.entity_type, []).append(entity)

    wanted: set[tuple[uuid.UUID, uuid.UUID]] = set()
    evaluated_types: set[str] = set()

    for entity_type, items in sorted(by_type.items()):
        if len(items) > config.max_entities_per_type:
            summary.skipped_types[entity_type] = len(items)
            continue
        evaluated_types.add(entity_type)

        items.sort(key=lambda entity: entity.id)  # so that entity_a_id < entity_b_id always holds
        views = {entity.id: _view(entity) for entity in items}
        for first, second in combinations(items, 2):
            summary.compared_pairs += 1
            result = compare_entities(views[first.id], views[second.id], config)
            if not result.is_candidate:
                continue

            key = (first.id, second.id)
            wanted.add(key)
            # Round-trip through JSON so that what we compare is exactly what the database stores.
            explanation = json.loads(json.dumps(result.explanation))
            link = existing.get(key)
            if link is None:
                db.add(
                    CandidateLink(
                        case_id=case_id,
                        entity_a_id=first.id,
                        entity_b_id=second.id,
                        similarity_score=result.score,
                        explanation=explanation,
                        config_version=config.version,
                        status="pending",
                    )
                )
                summary.created += 1
            elif link.status != "pending":
                summary.kept_decided += 1  # an analyst already decided this pair
            elif (
                link.similarity_score != result.score
                or link.explanation != explanation
                or link.config_version != config.version
            ):
                link.similarity_score = result.score
                link.explanation = explanation
                link.config_version = config.version
                summary.updated += 1
            else:
                summary.unchanged += 1

    # Pending suggestions that no longer qualify are removed. Decided ones are never removed.
    for key, link in existing.items():
        if link.status != "pending" or key in wanted:
            continue
        entity_a, entity_b = all_entities.get(key[0]), all_entities.get(key[1])
        if entity_a is None or entity_b is None:
            continue
        evaluated = entity_a.entity_type in evaluated_types
        orphaned = key[0] not in with_mentions or key[1] not in with_mentions
        if evaluated or orphaned:
            db.delete(link)
            summary.removed_stale += 1

    record_event(
        db,
        "candidates.generate",
        user_id=actor_id,
        target_type="case",
        target_id=case_id,
        detail={**asdict(summary), "config_version": config.version},
        commit=False,
    )
    db.commit()
    return summary