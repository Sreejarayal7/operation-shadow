import pytest

from app.core.config import get_settings
from app.core.rate_limit import (
    login_limiter,
    password_limiter,
    refresh_limiter,
    register_limiter,
)
from tests.helpers import PASSWORD, auth_headers, login, register

_LIMITERS = (login_limiter, register_limiter, password_limiter, refresh_limiter)


@pytest.fixture
def limits_on(monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    for limiter in _LIMITERS:
        limiter.reset()
    yield
    for limiter in _LIMITERS:
        limiter.reset()


def test_limits_are_off_in_the_normal_test_run(client):
    for _ in range(12):
        assert login(client, password="wrong-password-1").status_code == 401


def test_login_is_limited(client, limits_on):
    assert register(client).status_code == 201
    for _ in range(10):
        assert login(client, password="wrong-password-1").status_code == 401

    blocked = login(client, password=PASSWORD)
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0


def test_register_is_limited(client, limits_on):
    for index in range(5):
        assert register(client, email=f"user{index}@example.com").status_code == 201

    blocked = register(client, email="user5@example.com")
    assert blocked.status_code == 429
    assert "retry-after" in blocked.headers


def test_password_change_is_limited(client, limits_on):
    headers = auth_headers(client, "ana@example.com")
    body = {"current_password": "not-the-password", "new_password": "Brand-new-pass-98765"}
    for _ in range(5):
        assert client.post("/account/password", json=body, headers=headers).status_code == 400

    assert client.post("/account/password", json=body, headers=headers).status_code == 429


def test_refresh_is_limited(client, limits_on):
    for _ in range(30):
        assert client.post("/auth/refresh").status_code == 401

    blocked = client.post("/auth/refresh")
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0