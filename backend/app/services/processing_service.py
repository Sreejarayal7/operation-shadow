import logging
import uuid

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models.candidate_link import CandidateLink
from app.models.entity import Entity
from app.models.entity_mention import EntityMention
from app.models.evidence import Evidence
from app.nlp.extract import extract_mentions
from app.nlp.normalize import LOCATION, VEHICLE, clean_for_extraction, normalize_value
from app.nlp.types import ExtractedMention
from app.services.audit_service import record_event

logger = logging.getLogger("operation_shadow.processing")

MAX_VALUE_LENGTH = 500


def _set_state(db: Session, evidence_id: uuid.UUID, status: str, error: str | None = None) -> None:
    """Change only the processing state. updated_at stays as it is: it means 'content last changed'."""
    db.execute(
        update(Evidence)
        .where(Evidence.id == evidence_id)
        .values(status=status, processing_error=error, updated_at=Evidence.updated_at)
    )
    db.commit()


def _claim(db: Session, evidence_id: uuid.UUID) -> bool:
    """Atomically move an item to 'processing'. False if it is missing or already being processed."""
    claimed = db.execute(
        update(Evidence)
        .where(Evidence.id == evidence_id, Evidence.status != "processing")
        .values(status="processing", processing_error=None, updated_at=Evidence.updated_at)
        .returning(Evidence.id)
    ).scalar_one_or_none()
    db.commit()
    return claimed is not None


def _structured_mentions(evidence: Evidence, found: list[ExtractedMention]) -> list[ExtractedMention]:
    """Entities the analyst typed into form fields, if the text did not already produce them."""
    seen = {(m.entity_type, normalize_value(m.entity_type, m.surface_text)) for m in found}
    extra: list[ExtractedMention] = []

    def add(entity_type: str, value: object) -> None:
        text_value = str(value or "").strip()
        if not text_value:
            return
        key = (entity_type, normalize_value(entity_type, text_value))
        if not key[1] or key in seen:
            return
        seen.add(key)
        start = evidence.raw_text.find(text_value)
        start_char, end_char = (start, start + len(text_value)) if start >= 0 else (None, None)
        extra.append(ExtractedMention(entity_type, text_value, start_char, end_char, "structured"))

    add(LOCATION, evidence.location_text)
    add(VEHICLE, evidence.meta.get("vehicle_plate"))
    return extra


def _get_or_create_entity(
    db: Session, case_id: uuid.UUID, entity_type: str, surface_text: str, normalized: str
) -> uuid.UUID:
    """One entity record per (case, type, normalized value). The first spelling is kept for display."""
    db.execute(
        pg_insert(Entity)
        .values(
            id=uuid.uuid4(),
            case_id=case_id,
            entity_type=entity_type,
            canonical_value=surface_text,
            normalized_value=normalized,
        )
        .on_conflict_do_nothing(constraint="uq_entities_case_type_value")
    )
    entity_id = db.scalar(
        select(Entity.id).where(
            Entity.case_id == case_id,
            Entity.entity_type == entity_type,
            Entity.normalized_value == normalized,
        )
    )
    if entity_id is None:
        raise RuntimeError("Entity could not be created")
    return entity_id


def _remove_orphan_entities(db: Session, case_id: uuid.UUID) -> int:
    """Delete entities that no longer have any mention, except those in a candidate link
    (a link may carry an analyst's decision, so it must never be deleted by re-processing)."""
    result = db.execute(
        delete(Entity).where(
            Entity.case_id == case_id,
            Entity.id.not_in(select(EntityMention.entity_id)),
            Entity.id.not_in(select(CandidateLink.entity_a_id)),
            Entity.id.not_in(select(CandidateLink.entity_b_id)),
        )
    )
    return result.rowcount or 0


def _extract_and_store(db: Session, evidence: Evidence) -> dict[str, int]:
    mentions = extract_mentions(evidence.raw_text)
    mentions += _structured_mentions(evidence, mentions)

    # Re-processing replaces this item's earlier results.
    db.execute(delete(EntityMention).where(EntityMention.evidence_id == evidence.id))

    entity_ids: dict[tuple[str, str], uuid.UUID] = {}
    saved = 0
    for mention in mentions:
        normalized = normalize_value(mention.entity_type, mention.surface_text)
        if not normalized or len(mention.surface_text) > MAX_VALUE_LENGTH or len(normalized) > MAX_VALUE_LENGTH:
            continue
        key = (mention.entity_type, normalized)
        if key not in entity_ids:
            entity_ids[key] = _get_or_create_entity(
                db, evidence.case_id, mention.entity_type, mention.surface_text, normalized
            )
        db.add(
            EntityMention(
                evidence_id=evidence.id,
                entity_id=entity_ids[key],
                entity_type=mention.entity_type,
                surface_text=mention.surface_text,
                start_char=mention.start_char,
                end_char=mention.end_char,
                extractor=mention.extractor,
                extractor_confidence=None,  # the small spaCy model gives none; we do not invent one
            )
        )
        saved += 1
    db.flush()

    removed = _remove_orphan_entities(db, evidence.case_id)
    db.execute(
        update(Evidence)
        .where(Evidence.id == evidence.id)
        .values(
            status="processed",
            processing_error=None,
            normalized_text=clean_for_extraction(evidence.raw_text),
            updated_at=Evidence.updated_at,
        )
    )
    record_event(
        db,
        "evidence.process",
        target_type="evidence",
        target_id=evidence.id,
        detail={
            "case_id": str(evidence.case_id),
            "mentions": saved,
            "entities": len(entity_ids),
            "orphan_entities_removed": removed,
        },
        commit=False,
    )
    db.commit()
    return {"mentions": saved, "entities": len(entity_ids)}


def process_evidence(db: Session, evidence_id: uuid.UUID) -> bool:
    """Extract entities from one evidence item. Returns True only if it ended as 'processed'."""
    if not _claim(db, evidence_id):
        return False
    try:
        evidence = db.get(Evidence, evidence_id, populate_existing=True)
        if evidence is None:
            return False
        _extract_and_store(db, evidence)
        return True
    except Exception as error:
        db.rollback()
        # Full details stay in the server log; the user sees a short, safe message.
        logger.exception("Processing failed for evidence %s", evidence_id)
        _set_state(db, evidence_id, "failed", f"Extraction failed ({type(error).__name__}). See the server log.")
        record_event(
            db,
            "evidence.process_failed",
            target_type="evidence",
            target_id=evidence_id,
            detail={"error_type": type(error).__name__},
        )
        return False


def queued_evidence_ids(db: Session) -> list[uuid.UUID]:
    return list(
        db.scalars(select(Evidence.id).where(Evidence.status == "queued").order_by(Evidence.created_at))
    )


def requeue_stuck(db: Session) -> int:
    """After a crash or restart, items left in 'processing' are put back in the queue."""
    result = db.execute(
        update(Evidence)
        .where(Evidence.status == "processing")
        .values(status="queued", updated_at=Evidence.updated_at)
    )
    db.commit()
    return result.rowcount or 0