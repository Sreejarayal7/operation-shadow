import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.case_member import CaseMember
from app.models.user import User
from app.services.audit_service import record_event


class UserNotFound(Exception):
    """No active account has that email."""


class AlreadyMember(Exception):
    """The user is already on this case."""


class MemberNotFound(Exception):
    """The user is not on this case."""


class CannotRemoveOwner(Exception):
    """The owner of a case cannot be removed."""


def list_members(db: Session, case_id: uuid.UUID) -> list[tuple[CaseMember, User]]:
    rows = db.execute(
        select(CaseMember, User)
        .join(User, User.id == CaseMember.user_id)
        .where(CaseMember.case_id == case_id)
        .order_by(CaseMember.added_at)
    ).all()
    return [(member, user) for member, user in rows]


def add_member(
    db: Session, actor_id: uuid.UUID, case_id: uuid.UUID, email: str, role: str
) -> tuple[CaseMember, User]:
    user = db.scalar(select(User).where(User.email == email.lower()))
    if user is None or not user.is_active:
        raise UserNotFound

    member = CaseMember(case_id=case_id, user_id=user.id, case_role=role)
    db.add(member)
    try:
        db.flush()
    except IntegrityError:
        # The primary key (case_id, user_id) caught a duplicate.
        db.rollback()
        raise AlreadyMember from None

    record_event(
        db,
        "case.member_add",
        user_id=actor_id,
        target_type="case",
        target_id=case_id,
        detail={"member_user_id": str(user.id), "role": role},
        commit=False,
    )
    db.commit()
    db.refresh(member)
    return member, user


def remove_member(
    db: Session, actor_id: uuid.UUID, case_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    member = db.get(CaseMember, (case_id, user_id))
    if member is None:
        raise MemberNotFound
    if member.case_role == "owner":
        raise CannotRemoveOwner

    db.delete(member)
    record_event(
        db,
        "case.member_remove",
        user_id=actor_id,
        target_type="case",
        target_id=case_id,
        detail={"member_user_id": str(user_id)},
        commit=False,
    )
    db.commit()