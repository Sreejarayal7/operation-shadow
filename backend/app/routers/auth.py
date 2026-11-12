from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user
from app.core.rate_limit import login_limiter, refresh_limiter, register_limiter
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenOut, UserOut
from app.services.audit_service import record_event
from app.services.token_service import (
    InvalidRefreshToken,
    issue_refresh_token,
    revoke_refresh_token,
    rotate_refresh_token,
)
from app.services.user_service import (
    EmailAlreadyRegistered,
    create_user,
    get_user_by_email,
)

router = APIRouter(prefix="/auth", tags=["auth"])

COOKIE_NAME = "refresh_token"
COOKIE_PATH = "/auth"  # the browser only sends this cookie to /auth/... URLs

# Used when the email is unknown, so the response time looks the same
# as for a known email with a wrong password.
_DUMMY_HASH = hash_password("not-a-real-password")


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=COOKIE_NAME,
        value=raw_token,
        max_age=settings.refresh_token_days * 24 * 3600,
        httponly=True,  # JavaScript cannot read it, which limits the damage of an XSS bug
        secure=settings.cookie_secure,
        samesite="lax",
        path=COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(key=COOKIE_NAME, path=COOKIE_PATH)


@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(register_limiter)],
)
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    try:
        user = create_user(db, body.email, body.full_name, body.password)
    except EmailAlreadyRegistered:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")
    record_event(db, "auth.register", user_id=user.id, target_type="user", target_id=user.id)
    return user


@router.post("/login", response_model=TokenOut, dependencies=[Depends(login_limiter)])
def login(body: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user = get_user_by_email(db, body.email)
    password_ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)

    if user is None or not password_ok or not user.is_active:
        # The email is not stored for failed attempts; only the user id if the account exists.
        record_event(
            db,
            "auth.login_failed",
            user_id=user.id if user else None,
            detail={"reason": "inactive_account" if (user and password_ok) else "bad_credentials"},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )
    _set_refresh_cookie(response, issue_refresh_token(db, user.id))
    record_event(db, "auth.login", user_id=user.id, target_type="user", target_id=user.id)
    return TokenOut(access_token=create_access_token(str(user.id)), user=user)


@router.post("/refresh", response_model=TokenOut, dependencies=[Depends(refresh_limiter)])
def refresh(
    response: Response,
    refresh_token: str | None = Cookie(default=None, alias=COOKIE_NAME),
    db: Session = Depends(get_db),
):
    if not refresh_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    try:
        user, new_raw = rotate_refresh_token(db, refresh_token)
    except InvalidRefreshToken:
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    _set_refresh_cookie(response, new_raw)
    return TokenOut(access_token=create_access_token(str(user.id)), user=user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    refresh_token: str | None = Cookie(default=None, alias=COOKIE_NAME),
    db: Session = Depends(get_db),
):
    if refresh_token:
        user_id = revoke_refresh_token(db, refresh_token)
        if user_id:
            record_event(db, "auth.logout", user_id=user_id, target_type="user", target_id=user_id)
    _clear_refresh_cookie(response)


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user