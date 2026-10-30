import uuid

from app.db.session import SessionLocal
from app.services.audit_service import record_event
from tests.helpers import auth_headers
from tests.test_cases import add_member, make_case


def get_events(client, headers, **params):
    response = client.get("/audit/events", params=params, headers=headers)
    assert response.status_code == 200
    return response.json()


def test_requires_login(client):
    assert client.get("/audit/events").status_code == 401
    assert client.get("/audit/verify").status_code == 401


def test_user_sees_own_events_newest_first(client):
    headers = auth_headers(client, "ana@example.com")
    data = get_events(client, headers)

    actions = [item["action"] for item in data["items"]]
    assert "auth.register" in actions
    assert "auth.login" in actions
    assert all(item["actor_email"] == "ana@example.com" for item in data["items"])
    ids = [item["id"] for item in data["items"]]
    assert ids == sorted(ids, reverse=True)


def test_other_users_events_are_hidden(client):
    owner = auth_headers(client, "owner@example.com")
    outsider = auth_headers(client, "outsider@example.com")
    make_case(client, owner)

    outsider_items = get_events(client, outsider)["items"]
    assert outsider_items
    assert all(item["actor_email"] == "outsider@example.com" for item in outsider_items)
    assert not any(item["action"].startswith("case.") for item in outsider_items)

    owner_items = get_events(client, owner)["items"]
    assert not any(item["actor_email"] == "outsider@example.com" for item in owner_items)


def test_case_owner_sees_events_on_own_case_only(client):
    owner = auth_headers(client, "owner@example.com")
    analyst = auth_headers(client, "analyst@example.com")
    case_id = make_case(client, owner)["id"]
    add_member(client, owner, case_id, "analyst@example.com", "analyst")
    analyst_id = client.get("/auth/me", headers=analyst).json()["id"]

    with SessionLocal() as db:
        record_event(
            db,
            "evidence.create",
            user_id=uuid.UUID(analyst_id),
            target_type="evidence",
            target_id=uuid.uuid4(),
            detail={"case_id": case_id},
        )
        record_event(
            db,
            "evidence.create",
            user_id=uuid.UUID(analyst_id),
            target_type="evidence",
            target_id=uuid.uuid4(),
            detail={"case_id": str(uuid.uuid4())},
        )

    owner_items = get_events(client, owner, action="evidence")["items"]
    assert len(owner_items) == 1
    assert owner_items[0]["actor_email"] == "analyst@example.com"

    analyst_items = get_events(client, analyst, action="evidence")["items"]
    assert len(analyst_items) == 2


def test_action_filter_and_paging(client):
    owner = auth_headers(client, "owner@example.com")
    make_case(client, owner)

    filtered = get_events(client, owner, action="case")
    assert filtered["total"] >= 1
    assert all(item["action"].startswith("case") for item in filtered["items"])

    page = get_events(client, owner, limit=1)
    assert len(page["items"]) == 1
    assert page["total"] >= 2


def test_verify_reports_intact_chain(client):
    headers = auth_headers(client, "ana@example.com")
    response = client.get("/audit/verify", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["intact"] is True
    assert data["events_checked"] >= 2
    assert set(data) == {"intact", "events_checked"}