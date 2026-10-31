from app.core.config import get_settings
from tests.helpers import auth_headers


def test_headers_on_normal_responses(client):
    response = client.get("/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "permissions-policy" in response.headers


def test_api_responses_are_not_cached(client):
    headers = auth_headers(client, "ana@example.com")
    response = client.get("/cases", headers=headers)
    assert response.headers["cache-control"] == "no-store"
    assert "cache-control" not in client.get("/health").headers


def test_headers_also_on_error_responses(client):
    response = client.get("/cases")
    assert response.status_code == 401
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"


def test_hsts_only_in_production(client, monkeypatch):
    assert "strict-transport-security" not in client.get("/health").headers

    monkeypatch.setattr(get_settings(), "environment", "production")
    response = client.get("/health")
    assert "max-age" in response.headers["strict-transport-security"]