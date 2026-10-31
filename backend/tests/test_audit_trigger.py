import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.db.session import SessionLocal
from app.models.audit_event import AuditEvent
from tests.helpers import login, register


def test_update_is_blocked(client):
    register(client)
    with SessionLocal() as db:
        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(text("UPDATE audit_events SET action = 'x' WHERE id = 1"))
        db.rollback()


def test_delete_is_blocked(client):
    register(client)
    with SessionLocal() as db:
        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(text("DELETE FROM audit_events WHERE id = 1"))
        db.rollback()


def test_new_events_can_still_be_added(client):
    register(client)
    login(client)
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(AuditEvent)) >= 2