from datetime import datetime, timedelta, timezone

import jwt
from sqlalchemy import update

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.user import User
from tests.helpers import PASSWORD, bearer, cookie_header, login, refresh_cookie, register


def test_register_hides_password_hash_and_rejects_duplicates(client):
    response = register(client)
    assert response.status_code == 201
    body = response.json()
    assert body["role"] == "analyst"
    assert "password" not in body and "password_hash" not in body

    # Same email in different letter case is still a duplicate.
    assert register(client, email="ANA@example.com").status_code == 409


def test_wrong_password_and_unknown_email_look_the_same(client):
    register(client)
    wrong = login(client, password="not-the-password")
    unknown = login(client, email="nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_me_requires_a_valid_token(client):
    register(client)
    token = login(client).json()["access_token"]

    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers=bearer("garbage")).status_code == 401
    ok = client.get("/auth/me", headers=bearer(token))
    assert ok.status_code == 200
    assert ok.json()["email"] == "ana@example.com"


def test_expired_and_forged_tokens_are_rejected(client):
    register(client)
    user_id = login(client).json()["user"]["id"]
    settings = get_settings()
    now = datetime.now(timezone.utc)

    expired = jwt.encode(
        {"sub": user_id, "type": "access", "exp": now - timedelta(minutes=1)},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    forged = jwt.encode(
        {"sub": user_id, "type": "access", "exp": now + timedelta(minutes=5)},
        "a-completely-different-secret-key-for-testing-only",
        algorithm=settings.jwt_algorithm,
    )
    assert client.get("/auth/me", headers=bearer(expired)).status_code == 401
    assert client.get("/auth/me", headers=bearer(forged)).status_code == 401


def test_refresh_rotation_and_reuse_detection(client):
    register(client)
    first = refresh_cookie(login(client))

    rotated = client.post("/auth/refresh", headers=cookie_header(first))
    assert rotated.status_code == 200
    second = refresh_cookie(rotated)
    assert second != first

    # Reusing the old token fails and revokes the newer one too.
    assert client.post("/auth/refresh", headers=cookie_header(first)).status_code == 401
    assert client.post("/auth/refresh", headers=cookie_header(second)).status_code == 401


def test_logout_revokes_the_refresh_token(client):
    register(client)
    token = refresh_cookie(login(client))

    assert client.post("/auth/logout", headers=cookie_header(token)).status_code == 204
    assert client.post("/auth/refresh", headers=cookie_header(token)).status_code == 401


def test_deactivated_user_loses_access_immediately(client):
    register(client)
    token = login(client).json()["access_token"]

    with SessionLocal() as db:
        db.execute(update(User).values(is_active=False))
        db.commit()

    assert client.get("/auth/me", headers=bearer(token)).status_code == 401
    assert login(client).status_code == 401