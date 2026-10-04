import secrets
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.case import Case
from app.models.case_member import CaseMember
from app.services.audit_service import record_event

# No 0/O or 1/I, so codes are easy to read aloud.
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class CaseArchived(Exception):
    """An archived case can only be un-archived, not edited."""


def new_case_code() -> str:
    year = datetime.now(timezone.utc).year
    suffix = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(5))
    return f"CASE-{year}-{suffix}"


def create_case(db: Session, user_id: uuid.UUID, title: str, description: str | None) -> Case:
    """Create a case; the creator becomes its owner. Everything is saved in one transaction."""
    for _ in range(5):  # retry in the very unlikely event of a code collision
        case = Case(
            case_code=new_case_code(),
            title=title,
            description=description,
            created_by=user_id,
        )
        db.add(case)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            continue

        db.add(CaseMember(case_id=case.id, user_id=user_id, case_role="owner"))
        record_event(
            db,
            "case.create",
            user_id=user_id,
            target_type="case",
            target_id=case.id,
            detail={"case_code": case.case_code},
            commit=False,
        )
        db.commit()
        db.refresh(case)
        return case
    raise RuntimeError("Could not generate a unique case code")


def _escape_like(text_value: str) -> str:
    return text_value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_cases(
    db: Session,
    user_id: uuid.UUID,
    q: str | None,
    status: str | None,
    limit: int,
    offset: int,
) -> tuple[list[tuple[Case, str]], int]:
    """Cases the user is a member of, newest activity first. Returns (rows, total)."""
    conditions = [CaseMember.user_id == user_id]
    if status:
        conditions.append(Case.status == status)
    if q:
        pattern = f"%{_escape_like(q.strip())}%"
        conditions.append(
            or_(
                Case.title.ilike(pattern, escape="\\"),
                Case.case_code.ilike(pattern, escape="\\"),
                Case.description.ilike(pattern, escape="\\"),
            )
        )

    total = db.scalar(
        select(func.count())
        .select_from(Case)
        .join(CaseMember, CaseMember.case_id == Case.id)
        .where(*conditions)
    )
    rows = db.execute(
        select(Case, CaseMember.case_role)
        .join(CaseMember, CaseMember.case_id == Case.id)
        .where(*conditions)
        .order_by(Case.updated_at.desc(), Case.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return [(case, role) for case, role in rows], total or 0


def get_case(db: Session, case_id: uuid.UUID) -> Case | None:
    return db.get(Case, case_id)


def update_case(db: Session, user_id: uuid.UUID, case: Case, changes: dict[str, Any]) -> Case:
    """Apply the fields the client sent. Title and status cannot be set to null."""
    changes = {
        key: value
        for key, value in changes.items()
        if not (key in ("title", "status") and value is None)
    }
    if not changes:
        return case
    if case.status == "archived" and set(changes) - {"status"}:
        raise CaseArchived

    action = "case.update"
    detail: dict[str, Any] = {"fields": sorted(changes)}
    if "status" in changes and changes["status"] != case.status:
        action = "case.archive" if changes["status"] == "archived" else "case.unarchive"
        detail["status_from"] = case.status
        detail["status_to"] = changes["status"]

    for field, value in changes.items():
        setattr(case, field, value)

    record_event(
        db,
        action,
        user_id=user_id,
        target_type="case",
        target_id=case.id,
        detail=detail,
        commit=False,
    )
    db.commit()
    db.refresh(case)
    return case