import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.case_member import CaseMember
from app.models.user import User

_RANK = {"viewer": 1, "analyst": 2, "owner": 3}


def get_case_role(db: Session, user_id: uuid.UUID, case_id: uuid.UUID) -> str | None:
    return db.scalar(
        select(CaseMember.case_role).where(
            CaseMember.case_id == case_id, CaseMember.user_id == user_id
        )
    )


def require_case_role(db: Session, user: User, case_id: uuid.UUID, minimum: str = "viewer") -> str:
    """Call this at the start of every case-related route.

    Non-members get 404 (so case ids cannot be probed); members with too low
    a role get 403.
    """
    role = get_case_role(db, user.id, case_id)
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    if _RANK[role] < _RANK[minimum]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to do this in this case",
        )
    return role