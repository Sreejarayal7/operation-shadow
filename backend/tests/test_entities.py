import uuid

from tests.helpers import auth_headers
from tests.test_candidates import candidates_url, generated_case
from tests.test_cases import add_member, make_case
from tests.test_resolution import case_with_statements


def entities_url(case_id, suffix="") -> str:
    return f"/cases/{case_id}/entities{suffix}"


def test_list_search_filter_and_paging(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = case_with_statements(
        client,
        owner,
        [
            "Plate KA01AB1234 and the phone 98765 43210 were noted.",
            "Again plate KA01AB1234 near the gate.",
        ],
    )

    vehicles = client.get(entities_url(case_id), params={"entity_type": "VEHICLE"}, headers=owner).json()
    assert vehicles["total"] == 1
    plate = vehicles["items"][0]
    assert plate["canonical_value"] == "KA01AB1234"
    assert (plate["mention_count"], plate["evidence_count"]) == (2, 2)

    found = client.get(entities_url(case_id), params={"q": "98765"}, headers=owner).json()
    assert [item["entity_type"] for item in found["items"]] == ["PHONE"]
    assert client.get(entities_url(case_id), params={"q": "ka01"}, headers=owner).json()["total"] >= 1
    # A percent sign is plain text, not a wildcard.
    assert client.get(entities_url(case_id), params={"q": "%"}, headers=owner).json()["total"] == 0

    everything = client.get(entities_url(case_id), headers=owner).json()
    assert everything["total"] >= 2
    assert everything["items"][0]["mention_count"] >= everything["items"][-1]["mention_count"]
    page = client.get(entities_url(case_id), params={"limit": 1}, headers=owner).json()
    assert len(page["items"]) == 1 and page["total"] == everything["total"]


def test_detail_shows_sources_and_related_suggestions(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = generated_case(client, owner)
    vehicles = client.get(entities_url(case_id), params={"entity_type": "VEHICLE"}, headers=owner).json()
    assert vehicles["total"] == 2

    entity_id = vehicles["items"][0]["id"]
    response = client.get(entities_url(case_id, f"/{entity_id}"), headers=owner)
    assert response.status_code == 200
    detail = response.json()

    assert detail["entity_type"] == "VEHICLE"
    assert detail["sources_truncated"] is False
    (source,) = detail["sources"]
    assert source["surface_text"] == detail["canonical_value"]
    assert source["evidence_title"] in {"Note 0", "Note 1"}
    (suggestion,) = detail["candidates"]
    assert suggestion["status"] == "pending"
    assert entity_id in {suggestion["entity_a"]["id"], suggestion["entity_b"]["id"]}
    # The same suggestion is the one in the candidates list.
    listed = client.get(candidates_url(case_id), headers=owner).json()["items"]
    assert suggestion["id"] in {item["id"] for item in listed}


def test_entities_access_and_case_scoping(client):
    owner = auth_headers(client, "owner@example.com")
    viewer = auth_headers(client, "viewer@example.com")
    outsider = auth_headers(client, "outsider@example.com")
    case_a, _ = case_with_statements(client, owner, ["Plate KA01AB1234 was noted at the gate."])
    case_b = make_case(client, owner, title="Another case")["id"]
    add_member(client, owner, case_a, "viewer@example.com", "viewer")

    entity_id = client.get(entities_url(case_a), params={"entity_type": "VEHICLE"}, headers=owner).json()["items"][0]["id"]

    assert client.get(entities_url(case_a), headers=viewer).status_code == 200
    assert client.get(entities_url(case_a, f"/{entity_id}"), headers=viewer).status_code == 200
    assert client.get(entities_url(case_a), headers=outsider).status_code == 404
    assert client.get(entities_url(case_a, f"/{entity_id}"), headers=outsider).status_code == 404
    assert client.get(entities_url(case_a)).status_code == 401
    # The right user and the right entity, but the wrong case.
    assert client.get(entities_url(case_b, f"/{entity_id}"), headers=owner).status_code == 404
    assert client.get(entities_url(case_b), headers=owner).json()["total"] == 0
    assert client.get(entities_url(case_a, f"/{uuid.uuid4()}"), headers=owner).status_code == 404