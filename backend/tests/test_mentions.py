from app.db.session import SessionLocal
from app.services.processing_service import process_evidence
from tests.helpers import auth_headers
from tests.test_cases import add_member, make_case
from tests.test_processing import TEXT, add_statement


def mentions_url(case_id, evidence_id) -> str:
    return f"/cases/{case_id}/evidence/{evidence_id}/mentions"


def test_mentions_are_listed_in_text_order_with_valid_offsets(client):
    owner = auth_headers(client, "owner@example.com")
    case_id = make_case(client, owner)["id"]
    evidence_id = add_statement(client, owner, case_id, TEXT)
    with SessionLocal() as db:
        assert process_evidence(db, evidence_id) is True

    response = client.get(mentions_url(case_id, evidence_id), headers=owner)
    assert response.status_code == 200
    body = response.json()
    assert body["evidence_status"] == "processed"

    raw_text = client.get(f"/cases/{case_id}/evidence/{evidence_id}", headers=owner).json()["raw_text"]
    items = body["items"]
    assert ("VEHICLE", "KA01AB1234") in {(i["entity_type"], i["surface_text"]) for i in items}
    for item in items:
        assert item["extractor_confidence"] is None
        if item["start_char"] is not None:
            assert raw_text[item["start_char"] : item["end_char"]] == item["surface_text"]
    starts = [i["start_char"] for i in items if i["start_char"] is not None]
    assert starts == sorted(starts)


def test_unprocessed_evidence_has_no_mentions_yet(client):
    owner = auth_headers(client, "owner@example.com")
    case_id = make_case(client, owner)["id"]
    evidence_id = add_statement(client, owner, case_id, TEXT)

    body = client.get(mentions_url(case_id, evidence_id), headers=owner).json()
    assert body["evidence_status"] == "queued"
    assert body["items"] == []


def test_mentions_access_and_scoping(client):
    owner = auth_headers(client, "owner@example.com")
    viewer = auth_headers(client, "viewer@example.com")
    outsider = auth_headers(client, "outsider@example.com")
    case_a = make_case(client, owner, title="Case A")["id"]
    case_b = make_case(client, owner, title="Case B")["id"]
    add_member(client, owner, case_a, "viewer@example.com", "viewer")
    evidence_id = add_statement(client, owner, case_a, TEXT)

    assert client.get(mentions_url(case_a, evidence_id), headers=viewer).status_code == 200
    assert client.get(mentions_url(case_a, evidence_id), headers=outsider).status_code == 404
    assert client.get(mentions_url(case_a, evidence_id)).status_code == 401
    # The right user and the right evidence, but the wrong case.
    assert client.get(mentions_url(case_b, evidence_id), headers=owner).status_code == 404