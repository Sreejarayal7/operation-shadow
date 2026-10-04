import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.case_member import CaseMember
from app.models.user import User
from app.schemas.member import MemberAdd, MemberOut
from app.services.access_service import require_case_role
from app.services.member_service import (
    AlreadyMember,
    CannotRemoveOwner,
    MemberNotFound,
    UserNotFound,
    add_member,
    list_members,
    remove_member,
)

router = APIRouter(prefix="/cases/{case_id}/members", tags=["members"])


def _out(member: CaseMember, user: User) -> MemberOut:
    return MemberOut(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        case_role=member.case_role,
        added_at=member.added_at,
    )


@router.get("", response_model=list[MemberOut])
def list_all(
    case_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_case_role(db, current_user, case_id, "viewer")
    return [_out(member, user) for member, user in list_members(db, case_id)]


@router.post("", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
def add(
    case_id: uuid.UUID,
    body: MemberAdd,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_case_role(db, current_user, case_id, "owner")
    try:
        member, user = add_member(db, current_user.id, case_id, body.email, body.case_role)
    except UserNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No active user with that email")
    except AlreadyMember:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User is already on this case")
    return _out(member, user)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove(
    case_id: uuid.UUID,
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_case_role(db, current_user, case_id, "owner")
    try:
        remove_member(db, current_user.id, case_id, user_id)
    except MemberNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    except CannotRemoveOwner:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The case owner cannot be removed")
    return Response(status_code=status.HTTP_204_NO_CONTENT)