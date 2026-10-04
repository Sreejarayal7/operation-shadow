"""Manual check for token_service. Creates a test user, then always deletes it."""
from app.db.session import SessionLocal
from app.services.token_service import (
    InvalidRefreshToken,
    issue_refresh_token,
    rotate_refresh_token,
)
from app.services.user_service import create_user, get_user_by_email

EMAIL = "test.refresh@example.com"


def rejected(db, token: str) -> bool:
    try:
        rotate_refresh_token(db, token)
    except InvalidRefreshToken:
        return True
    return False


db = SessionLocal()
try:
    user = create_user(db, EMAIL, "Refresh Test", "longenough1")
    first = issue_refresh_token(db, user.id)

    same_user, second = rotate_refresh_token(db, first)
    print("rotated:", same_user.id == user.id, second != first)

    print("old token rejected:", rejected(db, first))
    print("new token also revoked after reuse:", rejected(db, second))
    print("garbage token rejected:", rejected(db, "not-a-real-token"))
finally:
    leftover = get_user_by_email(db, EMAIL)
    if leftover is not None:
        db.delete(leftover)
        db.commit()
        print("cleaned up")
    db.close()