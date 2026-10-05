import pytest
from sqlalchemy import update

from app.db.session import SessionLocal
from app.models.evidence import Evidence
from app.services import upload_service
from tests.helpers import auth_headers
from tests.test_cases import add_member, make_case

STATEMENT = {
    "evidence_type": "witness_statement",
    "title": "Dock worker statement",
    "raw_text": "I saw a grey van near the north dock at about ten at night.",
}
REPORT_TEXT = b"Fictional incident report. A grey van was seen near the north dock."


@pytest.fixture
def upload_dir(tmp_path, monkeypatch):
    """Send uploaded files to a temporary folder instead of backend/uploads."""
    monkeypatch.setattr(upload_service, "UPLOAD_ROOT", tmp_path)
    return tmp_path


def stored_files(folder):
    return [path for path in folder.rglob("*") if path.is_file()]


def post_evidence(client, headers, case_id, **fields):
    return client.post(f"/cases/{case_id}/evidence", json=fields, headers=headers)


def upload(client, headers, case_id, filename, content, evidence_type="incident_report"):
    return client.post(
        f"/cases/{case_id}/evidence/upload",
        data={"evidence_type": evidence_type},
        files={"file": (filename, content, "application/octet-stream")},
        headers=headers,
    )


def test_create_report_and_sighting(client):
    owner = auth_headers(client, "owner@example.com")
    case_id = make_case(client, owner)["id"]

    report = post_evidence(client, owner, case_id, **STATEMENT)
    assert report.status_code == 201
    assert report.json()["status"] == "queued"
    assert report.json()["time_certainty"] == "unknown"

    sighting = post_evidence(
        client,
        owner,
        case_id,
        evidence_type="vehicle_sighting",
        title="Grey van at north dock",
        vehicle_plate="KA01AB1234",
        location_text="North Dock",
        event_time="2026-09-01T22:00:00+05:30",
        time_certainty="approximate",
    )
    assert sighting.status_code == 201
    body = sighting.json()
    assert body["raw_text"].startswith("Vehicle sighting.")
    assert body["meta"]["vehicle_plate"] == "KA01AB1234"
    assert body["time_certainty"] == "approximate"

    url = f"/cases/{case_id}/evidence"
    assert client.get(url, headers=owner).json()["total"] == 2
    assert client.get(url, params={"q": "van"}, headers=owner).json()["total"] == 2
    assert (
        client.get(url, params={"evidence_type": "vehicle_sighting"}, headers=owner).json()["total"]
        == 1
    )


def test_time_rules(client):
    owner = auth_headers(client, "owner@example.com")
    case_id = make_case(client, owner)["id"]
    time_fields = {"event_time": "2026-09-01T22:00:00+05:30"}

    assert post_evidence(client, owner, case_id, **STATEMENT, **time_fields).status_code == 422
    unknown = post_evidence(
        client, owner, case_id, **STATEMENT, **time_fields, time_certainty="unknown"
    )
    assert unknown.status_code == 422
    exact = post_evidence(
        client, owner, case_id, **STATEMENT, **time_fields, time_certainty="exact"
    )
    assert exact.status_code == 201
    # A time without a timezone is accepted and treated as UTC.
    naive = post_evidence(
        client, owner, case_id, **STATEMENT, event_time="2026-09-01T22:00:00", time_certainty="exact"
    )
    assert naive.status_code == 201


def test_validation_rules(client):
    owner = auth_headers(client, "owner@example.com")
    case_id = make_case(client, owner)["id"]

    short = post_evidence(
        client, owner, case_id, evidence_type="incident_report", title="Short one", raw_text="too short"
    )
    assert short.status_code == 422
    no_vehicle = post_evidence(
        client, owner, case_id, evidence_type="vehicle_sighting", title="Van somewhere"
    )
    assert no_vehicle.status_code == 422
    no_location = post_evidence(
        client, owner, case_id, evidence_type="location_sighting", title="Somebody seen"
    )
    assert no_location.status_code == 422
    plate_on_report = post_evidence(client, owner, case_id, **STATEMENT, vehicle_plate="KA01AB1234")
    assert plate_on_report.status_code == 422
    bad_type = post_evidence(client, owner, case_id, **{**STATEMENT, "evidence_type": "rumour"})
    assert bad_type.status_code == 422


def test_roles_and_access(client):
    owner = auth_headers(client, "owner@example.com")
    analyst = auth_headers(client, "analyst@example.com")
    viewer = auth_headers(client, "viewer@example.com")
    outsider = auth_headers(client, "outsider@example.com")
    case_id = make_case(client, owner)["id"]
    add_member(client, owner, case_id, "analyst@example.com", "analyst")
    add_member(client, owner, case_id, "viewer@example.com", "viewer")

    created = post_evidence(client, analyst, case_id, **STATEMENT)
    assert created.status_code == 201
    url = f"/cases/{case_id}/evidence/{created.json()['id']}"

    assert post_evidence(client, viewer, case_id, **STATEMENT).status_code == 403
    assert post_evidence(client, outsider, case_id, **STATEMENT).status_code == 404
    assert client.get(f"/cases/{case_id}/evidence", headers=viewer).status_code == 200
    assert client.get(f"/cases/{case_id}/evidence", headers=outsider).status_code == 404

    # Only the owner can delete.
    assert client.delete(url, headers=analyst).status_code == 403
    assert client.delete(url, headers=viewer).status_code == 403
    assert client.delete(url, headers=owner).status_code == 204
    assert client.get(url, headers=owner).status_code == 404


def test_archived_case_is_read_only(client):
    owner = auth_headers(client, "owner@example.com")
    case_id = make_case(client, owner)["id"]
    created = post_evidence(client, owner, case_id, **STATEMENT)
    url = f"/cases/{case_id}/evidence/{created.json()['id']}"

    client.patch(f"/cases/{case_id}", json={"status": "archived"}, headers=owner)

    assert post_evidence(client, owner, case_id, **STATEMENT).status_code == 409
    assert client.patch(url, json={"title": "New title"}, headers=owner).status_code == 409
    assert client.delete(url, headers=owner).status_code == 409
    assert client.get(url, headers=owner).status_code == 200  # reading still works


def test_evidence_is_scoped_to_its_case(client):
    owner = auth_headers(client, "owner@example.com")
    case_a = make_case(client, owner, title="Case A")["id"]
    case_b = make_case(client, owner, title="Case B")["id"]
    evidence_id = post_evidence(client, owner, case_a, **STATEMENT).json()["id"]

    # Same user, same evidence id, but the wrong case.
    wrong_url = f"/cases/{case_b}/evidence/{evidence_id}"
    assert client.get(wrong_url, headers=owner).status_code == 404
    assert client.patch(wrong_url, json={"title": "Moved"}, headers=owner).status_code == 404
    assert client.delete(wrong_url, headers=owner).status_code == 404
    assert client.get(f"/cases/{case_b}/evidence", headers=owner).json()["total"] == 0


def test_editing_text_requeues_evidence(client):
    owner = auth_headers(client, "owner@example.com")
    case_id = make_case(client, owner)["id"]
    evidence_id = post_evidence(client, owner, case_id, **STATEMENT).json()["id"]
    url = f"/cases/{case_id}/evidence/{evidence_id}"

    with SessionLocal() as db:
        db.execute(update(Evidence).values(status="processed"))
        db.commit()

    # A title change does not need re-processing; a text change does.
    renamed = client.patch(url, json={"title": "Renamed statement"}, headers=owner)
    assert renamed.json()["status"] == "processed"
    edited = client.patch(
        url, json={"raw_text": "A different account of what happened at the dock."}, headers=owner
    )
    assert edited.json()["status"] == "queued"

    sighting = post_evidence(
        client, owner, case_id, evidence_type="vehicle_sighting", title="Van sighting", vehicle_plate="KA01AB1234"
    ).json()
    bad_edit = client.patch(
        f"/cases/{case_id}/evidence/{sighting['id']}",
        json={"raw_text": "Rewritten sighting text"},
        headers=owner,
    )
    assert bad_edit.status_code == 422


def test_upload_accepts_text_and_stores_random_name(client, upload_dir):
    owner = auth_headers(client, "owner@example.com")
    case_id = make_case(client, owner)["id"]

    # A path-traversal filename must not influence where the file is stored.
    response = upload(client, owner, case_id, "../../report.txt", REPORT_TEXT)
    assert response.status_code == 201
    body = response.json()
    assert body["source"] == "upload"
    assert body["original_filename"] == "report.txt"
    assert body["title"] == "report"
    assert body["status"] == "queued"
    assert body["raw_text"].startswith("Fictional incident report")

    files = stored_files(upload_dir)
    assert len(files) == 1
    assert files[0].name != "report.txt"
    assert len(files[0].stem) == 32
    assert upload_dir in files[0].parents


def test_upload_rejects_bad_files(client, upload_dir):
    owner = auth_headers(client, "owner@example.com")
    viewer = auth_headers(client, "viewer@example.com")
    case_id = make_case(client, owner)["id"]
    add_member(client, owner, case_id, "viewer@example.com", "viewer")

    assert upload(client, owner, case_id, "program.exe", b"not a program").status_code == 415
    assert upload(client, owner, case_id, "empty.txt", b"").status_code == 422
    assert upload(client, owner, case_id, "tiny.txt", b"hi").status_code == 422
    assert upload(client, owner, case_id, "fake.pdf", b"this is plain text").status_code == 422
    assert upload(client, owner, case_id, "fake.docx", b"this is plain text").status_code == 422
    too_big = b"a" * (upload_service.MAX_UPLOAD_BYTES + 1)
    assert upload(client, owner, case_id, "huge.txt", too_big).status_code == 413
    assert upload(client, viewer, case_id, "report.txt", REPORT_TEXT).status_code == 403

    # Nothing rejected may leave a file behind.
    assert stored_files(upload_dir) == []
    assert client.get(f"/cases/{case_id}/evidence", headers=owner).json()["total"] == 0


def test_delete_removes_stored_file(client, upload_dir):
    owner = auth_headers(client, "owner@example.com")
    case_id = make_case(client, owner)["id"]
    evidence_id = upload(client, owner, case_id, "report.txt", REPORT_TEXT).json()["id"]
    assert len(stored_files(upload_dir)) == 1

    deleted = client.delete(f"/cases/{case_id}/evidence/{evidence_id}", headers=owner)
    assert deleted.status_code == 204
    assert stored_files(upload_dir) == []