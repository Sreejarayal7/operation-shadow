import hashlib
import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.schemas.account import SessionOut
from app.services.audit_service import record_event


class WrongPassword(Exception):
    """The current password given by the user is incorrect."""


def _hash(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode()).hexdigest()


def update_profile(db: Session, user: User, full_name: str) -> User:
    user.full_name = full_name
    record_event(
        db,
        "account.profile_update",
        user_id=user.id,
        target_type="user",
        target_id=user.id,
        detail={"fields": ["full_name"]},
        commit=False,
    )
    db.commit()
    db.refresh(user)
    return user


def change_password(db: Session, user: User, current_password: str, new_password: str) -> None:
    """Change the password and sign out every session. Raises WrongPassword."""
    if not verify_password(current_password, user.password_hash):
        record_event(
            db,
            "account.password_change_failed",
            user_id=user.id,
            target_type="user",
            target_id=user.id,
            detail={"reason": "wrong_current_password"},
        )
        raise WrongPassword

    user.password_hash = hash_password(new_password)
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(timezone.utc))
    )
    record_event(
        db,
        "account.password_change",
        user_id=user.id,
        target_type="user",
        target_id=user.id,
        commit=False,
    )
    db.commit()


def list_sessions(db: Session, user_id: uuid.UUID, current_raw: str | None) -> list[SessionOut]:
    now = datetime.now(timezone.utc)
    current_hash = _hash(current_raw) if current_raw else None
    rows = db.scalars(
        select(RefreshToken)
        .where(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > now,
        )
        .order_by(RefreshToken.created_at.desc())
    ).all()
    return [
        SessionOut(
            id=row.id,
            created_at=row.created_at,
            expires_at=row.expires_at,
            current=row.token_hash == current_hash,
        )
        for row in rows
    ]


def revoke_other_sessions(db: Session, user_id: uuid.UUID, current_raw: str | None) -> int:
    """Revoke every active session except the one making the request."""
    conditions = [RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None)]
    if current_raw:
        conditions.append(RefreshToken.token_hash != _hash(current_raw))
    result = db.execute(
        update(RefreshToken).where(*conditions).values(revoked_at=datetime.now(timezone.utc))
    )
    count = result.rowcount or 0
    record_event(
        db,
        "account.sessions_revoke",
        user_id=user_id,
        target_type="user",
        target_id=user_id,
        detail={"count": count},
        commit=False,
    )
    db.commit()
    return count