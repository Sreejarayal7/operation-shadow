from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.audit_event import AuditEvent
from app.services.audit_service import verify_chain
from tests.helpers import auth_headers


def make_case(client, headers, title="Harbour warehouse incident", description="Fictional demo case"):
    response = client.post(
        "/cases", json={"title": title, "description": description}, headers=headers
    )
    assert response.status_code == 201
    return response.json()


def add_member(client, headers, case_id, email, role):
    return client.post(
        f"/cases/{case_id}/members", json={"email": email, "case_role": role}, headers=headers
    )


def test_create_and_list_case(client):
    owner = auth_headers(client, "owner@example.com")
    case = make_case(client, owner)

    assert case["my_role"] == "owner"
    assert case["case_code"].startswith("CASE-")

    listing = client.get("/cases", headers=owner).json()
    assert listing["total"] == 1
    assert listing["items"][0]["id"] == case["id"]
    assert client.get("/cases").status_code == 401


def test_non_member_cannot_see_or_change_a_case(client):
    owner = auth_headers(client, "owner@example.com")
    outsider = auth_headers(client, "outsider@example.com")
    case = make_case(client, owner)

    assert client.get(f"/cases/{case['id']}", headers=outsider).status_code == 404
    patch = client.patch(f"/cases/{case['id']}", json={"title": "Hacked title"}, headers=outsider)
    assert patch.status_code == 404
    assert client.get("/cases", headers=outsider).json()["total"] == 0


def test_viewer_can_read_but_not_edit_or_manage_members(client):
    owner = auth_headers(client, "owner@example.com")
    viewer = auth_headers(client, "viewer@example.com")
    case_id = make_case(client, owner)["id"]
    assert add_member(client, owner, case_id, "viewer@example.com", "viewer").status_code == 201

    assert client.get(f"/cases/{case_id}", headers=viewer).json()["my_role"] == "viewer"
    assert client.get(f"/cases/{case_id}/members", headers=viewer).status_code == 200
    edit = client.patch(f"/cases/{case_id}", json={"title": "New title"}, headers=viewer)
    assert edit.status_code == 403
    assert add_member(client, viewer, case_id, "x@example.com", "viewer").status_code == 403


def test_archive_rules(client):
    owner = auth_headers(client, "owner@example.com")
    analyst = auth_headers(client, "analyst@example.com")
    case_id = make_case(client, owner)["id"]
    add_member(client, owner, case_id, "analyst@example.com", "analyst")

    # An analyst can edit but cannot archive.
    edit = client.patch(f"/cases/{case_id}", json={"title": "Edited by analyst"}, headers=analyst)
    assert edit.status_code == 200
    archive = client.patch(f"/cases/{case_id}", json={"status": "archived"}, headers=analyst)
    assert archive.status_code == 403

    # The owner can archive; an archived case is read-only until restored.
    archive = client.patch(f"/cases/{case_id}", json={"status": "archived"}, headers=owner)
    assert archive.status_code == 200
    blocked = client.patch(f"/cases/{case_id}", json={"title": "Edit while archived"}, headers=owner)
    assert blocked.status_code == 409
    restored = client.patch(f"/cases/{case_id}", json={"status": "active"}, headers=owner)
    assert restored.status_code == 200
    assert restored.json()["status"] == "active"


def test_search_status_filter_and_paging(client):
    owner = auth_headers(client, "owner@example.com")
    make_case(client, owner, title="Harbour warehouse incident")
    second = make_case(client, owner, title="Market street sightings", description=None)
    client.patch(f"/cases/{second['id']}", json={"status": "archived"}, headers=owner)

    assert client.get("/cases", params={"q": "harbour"}, headers=owner).json()["total"] == 1
    # A percent sign is plain text, not a wildcard.
    assert client.get("/cases", params={"q": "%"}, headers=owner).json()["total"] == 0
    assert client.get("/cases", params={"status": "archived"}, headers=owner).json()["total"] == 1

    page = client.get("/cases", params={"limit": 1}, headers=owner).json()
    assert page["total"] == 2
    assert len(page["items"]) == 1


def test_member_removal_rules(client):
    owner = auth_headers(client, "owner@example.com")
    viewer = auth_headers(client, "viewer@example.com")
    case_id = make_case(client, owner)["id"]
    owner_id = client.get("/auth/me", headers=owner).json()["id"]
    viewer_id = client.get("/auth/me", headers=viewer).json()["id"]

    assert add_member(client, owner, case_id, "viewer@example.com", "viewer").status_code == 201
    assert add_member(client, owner, case_id, "viewer@example.com", "viewer").status_code == 409
    assert add_member(client, owner, case_id, "nobody@example.com", "viewer").status_code == 404

    # The owner cannot be removed; a viewer can, and then loses access.
    assert client.delete(f"/cases/{case_id}/members/{owner_id}", headers=owner).status_code == 409
    assert client.delete(f"/cases/{case_id}/members/{viewer_id}", headers=owner).status_code == 204
    assert client.get(f"/cases/{case_id}", headers=viewer).status_code == 404


def test_case_actions_are_audited(client):
    owner = auth_headers(client, "owner@example.com")
    auth_headers(client, "viewer@example.com")
    case_id = make_case(client, owner)["id"]
    add_member(client, owner, case_id, "viewer@example.com", "viewer")
    client.patch(f"/cases/{case_id}", json={"status": "archived"}, headers=owner)

    with SessionLocal() as db:
        actions = db.scalars(select(AuditEvent.action).order_by(AuditEvent.id)).all()
        assert verify_chain(db) == (True, None)

    for expected in ("case.create", "case.member_add", "case.archive"):
        assert expected in actions