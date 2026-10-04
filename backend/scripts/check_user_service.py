"""Manual check for user_service. Creates a test user, then always deletes it."""
from app.db.session import SessionLocal
from app.services.user_service import (
    EmailAlreadyRegistered,
    create_user,
    get_user_by_email,
)

EMAIL = "test.user@example.com"

db = SessionLocal()
try:
    user = create_user(db, "Test.User@Example.com", "Test User", "longenough1")
    print("created:", user.email, user.role, user.password_hash.startswith("$argon2id$"))

    try:
        create_user(db, EMAIL, "Again", "longenough1")
        print("ERROR: duplicate was accepted")
    except EmailAlreadyRegistered:
        print("duplicate rejected")
finally:
    leftover = get_user_by_email(db, EMAIL)
    if leftover is not None:
        db.delete(leftover)
        db.commit()
        print("cleaned up")
    db.close()