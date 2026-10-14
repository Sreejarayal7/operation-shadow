import uuid

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.audit_event import AuditEvent
from app.models.relationship import Relationship
from app.services.audit_service import verify_chain
from tests.helpers import auth_headers
from tests.test_candidates import candidates_url, generated_case
from tests.test_cases import add_member, make_case
from tests.test_resolution import case_with_statements

PLATES = [
    "Plate KA01AB1234 was noted at the gate.",
    "Plate KA01AB1235 was noted near the market.",
    "Plate KA01AB1236 was noted by the river.",
]


def decision_url(case_id, candidate_id) -> str:
    return candidates_url(case_id, f"/{candidate_id}/decision")


def reconsider_url(case_id, candidate_id) -> str:
    return candidates_url(case_id, f"/{candidate_id}/reconsider")


def decide(client, headers, case_id, candidate_id, decision="accept", **extra):
    body = {"decision": decision, "confirm": True, "note": None, **extra}
    return client.post(decision_url(case_id, candidate_id), json=body, headers=headers)


def reconsider(client, headers, case_id, candidate_id, note="Checked the evidence again", **extra):
    body = {"confirm": True, "note": note, **extra}
    return client.post(reconsider_url(case_id, candidate_id), json=body, headers=headers)


def first_candidate_id(client, headers, case_id) -> str:
    listing = client.get(candidates_url(case_id), params={"entity_type": "VEHICLE"}, headers=headers)
    return listing.json()["items"][0]["id"]


def candidate_status(client, headers, case_id, candidate_id) -> str:
    return client.get(candidates_url(case_id, f"/{candidate_id}"), headers=headers).json()["status"]


def relationships() -> list[Relationship]:
    with SessionLocal() as db:
        return list(db.scalars(select(Relationship)))


def three_plate_case(client, owner):
    """Three plates that differ only in the last digit: every pair is suggested.
    Returns the case id and the candidate ids keyed by their last digits, e.g. frozenset('45')."""
    case_id, _ = case_with_statements(client, owner, PLATES)
    assert client.post(candidates_url(case_id, "/generate"), headers=owner).status_code == 200
    items = client.get(candidates_url(case_id), params={"entity_type": "VEHICLE"}, headers=owner).json()["items"]
    ids = {
        frozenset((item["entity_a"]["canonical_value"][-1], item["entity_b"]["canonical_value"][-1])): item["id"]
        for item in items
    }
    assert set(ids) == {frozenset("45"), frozenset("46"), frozenset("56")}
    return case_id, ids


def test_accepting_creates_a_confirmed_relationship(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = generated_case(client, owner)
    candidate_id = first_candidate_id(client, owner, case_id)
    assert relationships() == []

    response = decide(client, owner, case_id, candidate_id, "accept", note="Same plate, one digit swapped")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "accepted"
    assert body["decided_by"] is not None and body["decided_at"] is not None
    assert body["decision_note"] == "Same plate, one digit swapped"

    (relationship,) = relationships()
    assert relationship.relation_type == "SAME_AS"
    assert relationship.revoked_at is None
    assert str(relationship.candidate_link_id) == candidate_id
    assert relationship.entity_a_id < relationship.entity_b_id

    # Running the matching engine again must not touch the decision.
    again = client.post(candidates_url(case_id, "/generate"), headers=owner).json()
    assert again["kept_decided"] == 1
    assert candidate_status(client, owner, case_id, candidate_id) == "accepted"
    assert len(relationships()) == 1


def test_rejecting_records_the_decision_without_a_relationship(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = generated_case(client, owner)
    candidate_id = first_candidate_id(client, owner, case_id)

    response = decide(client, owner, case_id, candidate_id, "reject", note="Different vehicles")
    assert response.status_code == 200
    assert response.json()["status"] == "rejected"
    assert relationships() == []


def test_an_explicit_confirmation_is_required(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = generated_case(client, owner)
    candidate_id = first_candidate_id(client, owner, case_id)
    url = decision_url(case_id, candidate_id)

    assert client.post(url, json={"decision": "accept"}, headers=owner).status_code == 422
    assert client.post(url, json={"decision": "accept", "confirm": False}, headers=owner).status_code == 422
    assert client.post(url, json={"decision": "maybe", "confirm": True}, headers=owner).status_code == 422
    assert candidate_status(client, owner, case_id, candidate_id) == "pending"
    assert relationships() == []


def test_a_decided_suggestion_cannot_be_decided_again(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = generated_case(client, owner)
    candidate_id = first_candidate_id(client, owner, case_id)

    assert decide(client, owner, case_id, candidate_id, "reject").status_code == 200
    assert decide(client, owner, case_id, candidate_id, "accept").status_code == 409
    assert decide(client, owner, case_id, candidate_id, "reject").status_code == 409
    assert candidate_status(client, owner, case_id, candidate_id) == "rejected"
    assert relationships() == []


def test_roles_and_scoping(client):
    owner = auth_headers(client, "owner@example.com")
    viewer = auth_headers(client, "viewer@example.com")
    outsider = auth_headers(client, "outsider@example.com")
    case_id, _ = generated_case(client, owner)
    candidate_id = first_candidate_id(client, owner, case_id)
    add_member(client, owner, case_id, "viewer@example.com", "viewer")
    other_case_id = make_case(client, owner, title="Another case")["id"]

    assert decide(client, viewer, case_id, candidate_id).status_code == 403
    assert decide(client, outsider, case_id, candidate_id).status_code == 404
    unauthenticated = client.post(
        decision_url(case_id, candidate_id), json={"decision": "accept", "confirm": True}
    )
    assert unauthenticated.status_code == 401
    assert decide(client, owner, case_id, uuid.uuid4()).status_code == 404
    # The right user and the right candidate, but the wrong case.
    assert decide(client, owner, other_case_id, candidate_id).status_code == 404
    assert candidate_status(client, owner, case_id, candidate_id) == "pending"
    assert relationships() == []

    # A viewer cannot reconsider an owner's decision either.
    assert decide(client, owner, case_id, candidate_id).status_code == 200
    assert reconsider(client, viewer, case_id, candidate_id).status_code == 403
    assert reconsider(client, outsider, case_id, candidate_id).status_code == 404
    assert candidate_status(client, owner, case_id, candidate_id) == "accepted"


def test_archived_case_is_read_only_for_decisions(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = generated_case(client, owner)
    candidate_id = first_candidate_id(client, owner, case_id)
    client.patch(f"/cases/{case_id}", json={"status": "archived"}, headers=owner)

    assert decide(client, owner, case_id, candidate_id).status_code == 409
    assert reconsider(client, owner, case_id, candidate_id).status_code == 409
    assert candidate_status(client, owner, case_id, candidate_id) == "pending"
    assert relationships() == []


def test_accepting_is_refused_when_it_would_contradict_a_rejection(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, ids = three_plate_case(client, owner)

    assert decide(client, owner, case_id, ids[frozenset("46")], "reject").status_code == 200
    assert decide(client, owner, case_id, ids[frozenset("45")], "accept").status_code == 200

    # Accepting 5=6 would connect 4 and 6 through 5, but 4 and 6 were rejected as a match.
    blocked = decide(client, owner, case_id, ids[frozenset("56")], "accept")
    assert blocked.status_code == 409
    assert "Reconsider" in blocked.json()["detail"]
    assert candidate_status(client, owner, case_id, ids[frozenset("56")]) == "pending"
    assert len(relationships()) == 1


def test_rejecting_is_refused_when_the_records_are_already_connected(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, ids = three_plate_case(client, owner)

    assert decide(client, owner, case_id, ids[frozenset("45")], "accept").status_code == 200
    assert decide(client, owner, case_id, ids[frozenset("56")], "accept").status_code == 200

    # 4 and 6 are connected through 5, so rejecting 4-6 would contradict the accepted links.
    blocked = decide(client, owner, case_id, ids[frozenset("46")], "reject")
    assert blocked.status_code == 409
    assert candidate_status(client, owner, case_id, ids[frozenset("46")]) == "pending"

    # After reconsidering one accepted link, the rejection is no longer a contradiction.
    assert reconsider(client, owner, case_id, ids[frozenset("45")]).status_code == 200
    assert decide(client, owner, case_id, ids[frozenset("46")], "reject").status_code == 200


def test_reconsidering_revokes_and_accepting_again_revives_the_same_relationship(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = generated_case(client, owner)
    candidate_id = first_candidate_id(client, owner, case_id)

    assert reconsider(client, owner, case_id, candidate_id).status_code == 409  # still pending
    assert decide(client, owner, case_id, candidate_id, "accept").status_code == 200

    assert reconsider(client, owner, case_id, candidate_id, note="ab").status_code == 422
    assert reconsider(client, owner, case_id, candidate_id, confirm=False).status_code == 422

    response = reconsider(client, owner, case_id, candidate_id, note="Reviewed the sources again")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "pending"
    assert body["decided_by"] is None and body["decided_at"] is None and body["decision_note"] is None
    (revoked,) = relationships()
    assert revoked.revoked_at is not None and revoked.revoked_by is not None

    assert decide(client, owner, case_id, candidate_id, "accept").status_code == 200
    (revived,) = relationships()  # still exactly one record
    assert revived.id == revoked.id
    assert revived.revoked_at is None and revived.revoked_by is None


def test_decisions_are_audited_and_the_chain_stays_valid(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, ids = three_plate_case(client, owner)

    decide(client, owner, case_id, ids[frozenset("45")], "accept")
    decide(client, owner, case_id, ids[frozenset("46")], "reject")
    reconsider(client, owner, case_id, ids[frozenset("45")])

    with SessionLocal() as db:
        actions = list(db.scalars(select(AuditEvent.action)))
        for expected in ("candidate.accept", "candidate.reject", "candidate.reconsider"):
            assert expected in actions
        assert verify_chain(db) == (True, None)