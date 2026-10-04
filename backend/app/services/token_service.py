import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.refresh_token import RefreshToken
from app.models.user import User


class InvalidRefreshToken(Exception):
    """The token is unknown, expired, revoked, or belongs to a disabled user."""


def _hash(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode()).hexdigest()


def _new_token_row(user_id: uuid.UUID, now: datetime) -> tuple[str, RefreshToken]:
    raw = secrets.token_urlsafe(48)
    days = get_settings().refresh_token_days
    row = RefreshToken(
        user_id=user_id,
        token_hash=_hash(raw),
        expires_at=now + timedelta(days=days),
    )
    return raw, row


def issue_refresh_token(db: Session, user_id: uuid.UUID) -> str:
    """Create a refresh token. Only its hash is stored; the raw value goes to the cookie."""
    raw, row = _new_token_row(user_id, datetime.now(timezone.utc))
    db.add(row)
    db.commit()
    return raw


def rotate_refresh_token(db: Session, raw_token: str) -> tuple[User, str]:
    """Swap a valid refresh token for a new one. The old token stops working."""
    now = datetime.now(timezone.utc)
    row = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == _hash(raw_token))
        .with_for_update()  # two simultaneous refreshes cannot both succeed
    )
    if row is None:
        raise InvalidRefreshToken

    if row.revoked_at is not None:
        # An already-used token came back: it may have been stolen.
        # Revoke every active token of this user so all sessions must log in again.
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == row.user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()
        raise InvalidRefreshToken

    user = db.get(User, row.user_id)
    if row.expires_at <= now or user is None or not user.is_active:
        raise InvalidRefreshToken

    row.revoked_at = now
    new_raw, new_row = _new_token_row(row.user_id, now)
    db.add(new_row)
    db.commit()
    return user, new_raw


def revoke_refresh_token(db: Session, raw_token: str) -> uuid.UUID | None:
    """Logout. Returns the user id if a live token was revoked, else None. Safe to repeat."""
    row = db.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == _hash(raw_token), RefreshToken.revoked_at.is_(None)
        )
    )
    if row is None:
        return None
    row.revoked_at = datetime.now(timezone.utc)
    db.commit()
    return row.user_id