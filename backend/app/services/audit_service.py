import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.audit_event import AuditEvent

GENESIS_HASH = "0" * 64
_CHAIN_LOCK_KEY = 727_001  # arbitrary number identifying the audit-chain lock


def _compute_hash(
    prev_hash: str,
    user_id: uuid.UUID | None,
    action: str,
    target_type: str | None,
    target_id: uuid.UUID | None,
    detail: dict[str, Any],
    created_at: datetime,
) -> str:
    content = json.dumps(
        {
            "prev": prev_hash,
            "user_id": str(user_id) if user_id else None,
            "action": action,
            "target_type": target_type,
            "target_id": str(target_id) if target_id else None,
            "detail": detail,
            "created_at": created_at.astimezone(timezone.utc).isoformat(),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(content.encode()).hexdigest()


def record_event(
    db: Session,
    action: str,
    *,
    user_id: uuid.UUID | None = None,
    target_type: str | None = None,
    target_id: uuid.UUID | None = None,
    detail: dict[str, Any] | None = None,
    commit: bool = True,
) -> AuditEvent:
    """Append one event to the chain. Never put passwords or tokens in detail."""
    detail = detail or {}
    # One writer at a time, so two requests cannot extend the chain from the same row.
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _CHAIN_LOCK_KEY})
    prev_hash = (
        db.scalar(select(AuditEvent.row_hash).order_by(AuditEvent.id.desc()).limit(1))
        or GENESIS_HASH
    )
    created_at = datetime.now(timezone.utc)
    event = AuditEvent(
        user_id=user_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        detail=detail,
        prev_hash=prev_hash,
        row_hash=_compute_hash(prev_hash, user_id, action, target_type, target_id, detail, created_at),
        created_at=created_at,
    )
    db.add(event)
    if commit:
        db.commit()
    else:
        db.flush()
    return event


def verify_chain(db: Session) -> tuple[bool, int | None]:
    """Recompute every hash. Returns (True, None) or (False, id of first bad row)."""
    expected_prev = GENESIS_HASH
    rows = db.scalars(
        select(AuditEvent).order_by(AuditEvent.id).execution_options(populate_existing=True)
    )
    for event in rows:
        recomputed = _compute_hash(
            expected_prev,
            event.user_id,
            event.action,
            event.target_type,
            event.target_id,
            event.detail,
            event.created_at,
        )
        if event.prev_hash != expected_prev or event.row_hash != recomputed:
            return False, event.id
        expected_prev = event.row_hash
    return True, None