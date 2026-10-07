import logging
import threading
import uuid

from fastapi import BackgroundTasks

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services.processing_service import (
    process_evidence,
    queued_evidence_ids,
    requeue_stuck,
)

logger = logging.getLogger("operation_shadow.jobs")

# One item at a time inside this process: spaCy is not guaranteed to be thread-safe.
# (With several server processes, each has its own lock; we run a single process.)
_PROCESS_LOCK = threading.Lock()


def run_processing(evidence_id: uuid.UUID) -> None:
    """Runs in the background. It opens its own database session, because the
    request's session is closed once the response has been sent."""
    with _PROCESS_LOCK:
        with SessionLocal() as db:
            process_evidence(db, evidence_id)


def schedule_processing(background_tasks: BackgroundTasks, evidence_id: uuid.UUID) -> None:
    if get_settings().auto_process:
        background_tasks.add_task(run_processing, evidence_id)


def process_all_queued() -> None:
    """On startup: recover items left half-done by a restart, then process everything queued."""
    try:
        with SessionLocal() as db:
            requeued = requeue_stuck(db)
            ids = queued_evidence_ids(db)
        if requeued:
            logger.info("Re-queued %s item(s) left in 'processing' by a restart", requeued)
        for evidence_id in ids:
            run_processing(evidence_id)
    except Exception:
        logger.exception("Startup processing failed")