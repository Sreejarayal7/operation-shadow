from tests.helpers import auth_headers
from tests.test_cases import add_member, make_case
from tests.test_resolution import PLATE_1, PLATE_2, case_with_statements


def candidates_url(case_id, suffix="") -> str:
    return f"/cases/{case_id}/candidates{suffix}"


def generated_case(client, owner):
    """A case with two similar plates, already processed and matched."""
    case_id, _ = case_with_statements(client, owner, [PLATE_1, PLATE_2])
    response = client.post(candidates_url(case_id, "/generate"), headers=owner)
    assert response.status_code == 200
    return case_id, response.json()


def test_generate_then_list_and_filter(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, summary = generated_case(client, owner)
    assert summary["created"] >= 1

    listing = client.get(candidates_url(case_id), params={"entity_type": "VEHICLE"}, headers=owner).json()
    assert listing["total"] == 1
    assert "not a probability" in listing["score_meaning"]
    item = listing["items"][0]
    assert item["status"] == "pending"
    assert item["entity_type"] == "VEHICLE"
    assert 0.89 < item["similarity_score"] < 0.91
    assert {item["entity_a"]["canonical_value"], item["entity_b"]["canonical_value"]} == {
        "KA01AB1234",
        "KA01AB1243",
    }
    assert item["entity_a"]["mention_count"] == 1

    pending = client.get(candidates_url(case_id), params={"status": "pending", "entity_type": "VEHICLE"}, headers=owner)
    accepted = client.get(candidates_url(case_id), params={"status": "accepted"}, headers=owner)
    persons = client.get(candidates_url(case_id), params={"entity_type": "PERSON"}, headers=owner)
    assert pending.json()["total"] == 1
    assert accepted.json()["total"] == 0
    assert persons.json()["total"] == 0

    # Running again must not create a second suggestion.
    again = client.post(candidates_url(case_id, "/generate"), headers=owner).json()
    assert again["created"] == 0
    assert client.get(candidates_url(case_id), params={"entity_type": "VEHICLE"}, headers=owner).json()["total"] == 1


def test_detail_has_explanation_and_sources(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = generated_case(client, owner)
    item = client.get(candidates_url(case_id), params={"entity_type": "VEHICLE"}, headers=owner).json()["items"][0]

    response = client.get(candidates_url(case_id, f"/{item['id']}"), headers=owner)
    assert response.status_code == 200
    detail = response.json()

    explanation = detail["explanation"]
    assert explanation["config_version"] == detail["config_version"]
    assert explanation["original"].keys() == {"a", "b"}
    assert "suggestion for human review" in explanation["summary"]

    sources = detail["sources_a"] + detail["sources_b"]
    assert {source["surface_text"] for source in sources} == {"KA01AB1234", "KA01AB1243"}
    assert {source["evidence_title"] for source in sources} == {"Note 0", "Note 1"}
    assert all(source["extractor"] == "rule" for source in sources)


def test_viewer_can_read_but_not_generate(client):
    owner = auth_headers(client, "owner@example.com")
    viewer = auth_headers(client, "viewer@example.com")
    case_id, _ = generated_case(client, owner)
    add_member(client, owner, case_id, "viewer@example.com", "viewer")

    listing = client.get(candidates_url(case_id), headers=viewer)
    assert listing.status_code == 200
    candidate_id = listing.json()["items"][0]["id"]
    assert client.get(candidates_url(case_id, f"/{candidate_id}"), headers=viewer).status_code == 200
    assert client.post(candidates_url(case_id, "/generate"), headers=viewer).status_code == 403


def test_outsiders_and_wrong_case_get_404(client):
    owner = auth_headers(client, "owner@example.com")
    outsider = auth_headers(client, "outsider@example.com")
    case_id, _ = generated_case(client, owner)
    other_case_id = make_case(client, owner, title="Another case")["id"]
    candidate_id = client.get(candidates_url(case_id), headers=owner).json()["items"][0]["id"]

    assert client.get(candidates_url(case_id), headers=outsider).status_code == 404
    assert client.get(candidates_url(case_id, f"/{candidate_id}"), headers=outsider).status_code == 404
    assert client.post(candidates_url(case_id, "/generate"), headers=outsider).status_code == 404
    assert client.get(candidates_url(case_id)).status_code == 401
    # The right user and the right candidate, but the wrong case.
    assert client.get(candidates_url(other_case_id, f"/{candidate_id}"), headers=owner).status_code == 404
    assert client.get(candidates_url(other_case_id), headers=owner).json()["total"] == 0


def test_archived_case_cannot_generate(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = generated_case(client, owner)
    client.patch(f"/cases/{case_id}", json={"status": "archived"}, headers=owner)

    assert client.post(candidates_url(case_id, "/generate"), headers=owner).status_code == 409
    assert client.get(candidates_url(case_id), headers=owner).status_code == 200  # reading still works