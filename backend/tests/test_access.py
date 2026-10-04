import uuid

import pytest
from fastapi import HTTPException

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.case import Case
from app.models.case_member import CaseMember
from app.models.user import User
from app.services.access_service import require_case_role


def _make_user(db, email: str) -> User:
    user = User(email=email, full_name="Test", password_hash=hash_password("x"), role="analyst")
    db.add(user)
    db.flush()
    return user


def test_viewer_can_view_but_not_act_as_analyst():
    with SessionLocal() as db:
        member = _make_user(db, "member@example.com")
        case = Case(case_code="CASE-T-1", title="Test", created_by=member.id)
        db.add(case)
        db.flush()
        db.add(CaseMember(case_id=case.id, user_id=member.id, case_role="viewer"))
        db.flush()

        assert require_case_role(db, member, case.id, "viewer") == "viewer"
        with pytest.raises(HTTPException) as denied:
            require_case_role(db, member, case.id, "analyst")
        assert denied.value.status_code == 403
        db.rollback()


def test_non_member_and_unknown_case_both_get_404():
    with SessionLocal() as db:
        owner = _make_user(db, "owner@example.com")
        outsider = _make_user(db, "outsider@example.com")
        case = Case(case_code="CASE-T-2", title="Test", created_by=owner.id)
        db.add(case)
        db.flush()
        db.add(CaseMember(case_id=case.id, user_id=owner.id, case_role="owner"))
        db.flush()

        with pytest.raises(HTTPException) as hidden:
            require_case_role(db, outsider, case.id)
        assert hidden.value.status_code == 404

        with pytest.raises(HTTPException) as missing:
            require_case_role(db, owner, uuid.uuid4())
        assert missing.value.status_code == 404
        db.rollback()