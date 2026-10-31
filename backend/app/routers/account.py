from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.rate_limit import password_limiter
from app.db.session import get_db
from app.models.user import User
from app.routers.auth import COOKIE_NAME, _set_refresh_cookie
from app.schemas.account import (
    PasswordChange,
    ProfileUpdate,
    RevokedOut,
    SessionListOut,
)
from app.schemas.auth import UserOut
from app.services.account_service import (
    WrongPassword,
    change_password,
    list_sessions,
    revoke_other_sessions,
    update_profile,
)
from app.services.token_service import issue_refresh_token

router = APIRouter(tags=["account"])


@router.patch("/account/profile", response_model=UserOut)
def profile(
    body: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return update_profile(db, current_user, body.full_name)


@router.post(
    "/account/password",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(password_limiter)],
)
def password(
    body: PasswordChange,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        change_password(db, current_user, body.current_password, body.new_password)
    except WrongPassword:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )
    # All sessions were signed out; give this browser a fresh one so the user stays logged in.
    _set_refresh_cookie(response, issue_refresh_token(db, current_user.id))


# These two live under /auth because the refresh cookie is only sent to /auth/... URLs.
@router.get("/auth/sessions", response_model=SessionListOut)
def sessions(
    refresh_token: str | None = Cookie(default=None, alias=COOKIE_NAME),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return SessionListOut(items=list_sessions(db, current_user.id, refresh_token))


@router.post("/auth/sessions/revoke-others", response_model=RevokedOut)
def revoke_others(
    refresh_token: str | None = Cookie(default=None, alias=COOKIE_NAME),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No current session found. Log in again first.",
        )
    return RevokedOut(revoked=revoke_other_sessions(db, current_user.id, refresh_token))