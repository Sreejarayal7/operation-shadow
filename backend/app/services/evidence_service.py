import uuid
from datetime import timezone
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.evidence import Evidence
from app.schemas.evidence import TEXT_TYPES, EvidenceCreate
from app.services.audit_service import record_event


class InvalidEvidenceChange(Exception):
    """A requested edit breaks an evidence rule. The message is safe to show to the user."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _compose_sighting_text(evidence_type: str, meta: dict[str, Any], location_text: str | None) -> str:
    """Readable text for sightings, so the NLP step can read them like a report."""
    parts: list[str] = []
    if evidence_type == "vehicle_sighting":
        parts.append("Vehicle sighting.")
        if meta.get("vehicle_plate"):
            parts.append(f"Plate: {meta['vehicle_plate']}.")
        if meta.get("vehicle_description"):
            parts.append(f"Vehicle: {meta['vehicle_description']}.")
    else:
        parts.append("Location sighting.")
    if location_text:
        parts.append(f"Location: {location_text}.")
    if meta.get("notes"):
        parts.append(f"Notes: {meta['notes']}")
    return " ".join(parts)


def create_evidence(
    db: Session, user_id: uuid.UUID, case_id: uuid.UUID, body: EvidenceCreate
) -> Evidence:
    meta: dict[str, Any] = {}
    if body.evidence_type in TEXT_TYPES:
        raw_text = body.raw_text or ""
    else:
        if body.vehicle_plate:
            meta["vehicle_plate"] = body.vehicle_plate
        if body.vehicle_description:
            meta["vehicle_description"] = body.vehicle_description
        if body.raw_text:
            meta["notes"] = body.raw_text
        raw_text = _compose_sighting_text(body.evidence_type, meta, body.location_text)

    evidence = Evidence(
        case_id=case_id,
        evidence_type=body.evidence_type,
        title=body.title,
        raw_text=raw_text,
        event_time=body.event_time,
        time_certainty=body.time_certainty or "unknown",
        location_text=body.location_text,
        meta=meta,
        source="manual",
        status="queued",
        created_by=user_id,
    )
    db.add(evidence)
    db.flush()
    record_event(
        db,
        "evidence.create",
        user_id=user_id,
        target_type="evidence",
        target_id=evidence.id,
        detail={"case_id": str(case_id), "evidence_type": body.evidence_type, "source": "manual"},
        commit=False,
    )
    db.commit()
    db.refresh(evidence)
    return evidence


def _escape_like(text_value: str) -> str:
    return text_value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_evidence(
    db: Session,
    case_id: uuid.UUID,
    q: str | None,
    evidence_type: str | None,
    status: str | None,
    limit: int,
    offset: int,
) -> tuple[list[Evidence], int]:
    conditions = [Evidence.case_id == case_id]
    if evidence_type:
        conditions.append(Evidence.evidence_type == evidence_type)
    if status:
        conditions.append(Evidence.status == status)
    if q:
        pattern = f"%{_escape_like(q.strip())}%"
        conditions.append(
            or_(
                Evidence.title.ilike(pattern, escape="\\"),
                Evidence.raw_text.ilike(pattern, escape="\\"),
            )
        )

    total = db.scalar(select(func.count()).select_from(Evidence).where(*conditions))
    items = db.scalars(
        select(Evidence)
        .where(*conditions)
        .order_by(Evidence.created_at.desc(), Evidence.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return list(items), total or 0


def get_evidence(db: Session, case_id: uuid.UUID, evidence_id: uuid.UUID) -> Evidence | None:
    """The case id is part of the lookup, so evidence from another case is never returned."""
    return db.scalar(
        select(Evidence).where(Evidence.id == evidence_id, Evidence.case_id == case_id)
    )


def update_evidence(
    db: Session, user_id: uuid.UUID, evidence: Evidence, changes: dict[str, Any]
) -> Evidence:
    changes = {
        key: value
        for key, value in changes.items()
        if not (key in ("title", "raw_text") and value is None)
    }
    if not changes:
        return evidence

    if "raw_text" in changes and evidence.evidence_type not in TEXT_TYPES:
        raise InvalidEvidenceChange(
            "Sighting text is built from its details and cannot be edited directly."
        )
    if (
        "location_text" in changes
        and evidence.evidence_type == "location_sighting"
        and not changes["location_text"]
    ):
        raise InvalidEvidenceChange("A location is required for a location sighting.")

    # Time rules: no time means "unknown"; a given time must say how sure it is.
    if "event_time" in changes or "time_certainty" in changes:
        new_time = changes["event_time"] if "event_time" in changes else evidence.event_time
        new_certainty = changes.get("time_certainty") or evidence.time_certainty
        if new_time is None:
            new_certainty = "unknown"
        else:
            if new_certainty == "unknown":
                raise InvalidEvidenceChange("Say whether the time is exact or approximate.")
            if new_time.tzinfo is None:
                new_time = new_time.replace(tzinfo=timezone.utc)
        changes["event_time"] = new_time
        changes["time_certainty"] = new_certainty

    for field, value in changes.items():
        setattr(evidence, field, value)

    content_changed = "raw_text" in changes or "location_text" in changes
    if content_changed and evidence.evidence_type != "incident_report" and evidence.evidence_type != "witness_statement":
        evidence.raw_text = _compose_sighting_text(
            evidence.evidence_type, evidence.meta, evidence.location_text
        )
    if content_changed:
        # Earlier extraction results are out of date; process this item again.
        evidence.status = "queued"
        evidence.processing_error = None
        evidence.normalized_text = None

    record_event(
        db,
        "evidence.update",
        user_id=user_id,
        target_type="evidence",
        target_id=evidence.id,
        detail={"case_id": str(evidence.case_id), "fields": sorted(changes)},
        commit=False,
    )
    db.commit()
    db.refresh(evidence)
    return evidence


def delete_evidence(db: Session, user_id: uuid.UUID, evidence: Evidence) -> None:
    # The audit row records what was deleted, but not the evidence text itself.
    record_event(
        db,
        "evidence.delete",
        user_id=user_id,
        target_type="evidence",
        target_id=evidence.id,
        detail={
            "case_id": str(evidence.case_id),
            "evidence_type": evidence.evidence_type,
            "source": evidence.source,
        },
        commit=False,
    )
    db.delete(evidence)
    db.commit()