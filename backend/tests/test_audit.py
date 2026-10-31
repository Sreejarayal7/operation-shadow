from sqlalchemy import select, text

from app.db.session import SessionLocal
from app.models.audit_event import AuditEvent
from app.services.audit_service import verify_chain
from tests.helpers import login, register


def test_audit_chain_is_valid_and_tampering_is_detected(client):
    register(client)
    login(client)
    login(client, password="wrong-password")

    with SessionLocal() as db:
        actions = db.scalars(select(AuditEvent.action).order_by(AuditEvent.id)).all()
        assert actions == ["auth.register", "auth.login", "auth.login_failed"]
        assert verify_chain(db) == (True, None)

        # Tamper with the first row inside a transaction, then roll it back.
        db.execute(text("ALTER TABLE audit_events DISABLE TRIGGER audit_events_append_only"))
        db.execute(text("UPDATE audit_events SET action = 'auth.nothing' WHERE id = 1"))
        ok, bad_id = verify_chain(db)
        db.rollback()

    assert ok is False
    assert bad_id == 1