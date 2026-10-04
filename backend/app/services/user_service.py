import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.user import User


class EmailAlreadyRegistered(Exception):
    """Raised when someone registers with an email that already exists."""


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.lower()))


def get_user_by_id(db: Session, user_id: uuid.UUID) -> User | None:
    return db.get(User, user_id)


def create_user(db: Session, email: str, full_name: str, password: str) -> User:
    """Create an analyst account. The role is fixed here; callers cannot choose it."""
    user = User(
        email=email.lower(),
        full_name=full_name,
        password_hash=hash_password(password),
        role="analyst",
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        # The unique index on users.email caught a duplicate, even if two
        # registrations arrived at the same moment.
        db.rollback()
        raise EmailAlreadyRegistered from None
    db.refresh(user)
    return user