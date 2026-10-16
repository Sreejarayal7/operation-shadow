
import uuid

from tests.helpers import auth_headers
from tests.test_cases import add_member, make_case
from tests.test_decisions import decide, first_candidate_id
from tests.test_graph import plates_text
from tests.test_resolution import case_with_statements

TEXT = "A grey van was seen near the north dock at about ten at night."


def timeline_url(case_id) -> str:
    return f"/cases/{case_id}/timeline"


def add_timed(client, headers, case_id, title, event_time=None, certainty=None, **extra) -> str:
    body = {"evidence_type": "witness_statement", "title": title, "raw_text": TEXT, **extra}
    if event_time:
        body["event_time"] = event_time
        body["time_certainty"] = certainty
    response = client.post(f"/cases/{case_id}/evidence", json=body, headers=headers)
    assert response.status_code == 201
    return response.json()["id"]


def get_timeline(client, headers, case_id, **params) -> dict:
    response = client.get(timeline_url(case_id), params=params, headers=headers)
    assert response.status_code == 200
    return response.json()


def titles(timeline: dict) -> list[str]:
    return [item["title"] for item in timeline["items"]]


def three_timed_items(client, owner):
    case_id = make_case(client, owner)["id"]
    add_timed(client, owner, case_id, "Later event", "2026-09-01T10:00:00+00:00", "exact")
    add_timed(client, owner, case_id, "Earlier event", "2026-08-31T09:00:00+00:00", "approximate")
    add_timed(client, owner, case_id, "No time given")
    return case_id


def test_dated_items_are_in_order_and_undated_items_come_last(client):
    owner = auth_headers(client, "owner@example.com")
    case_id = three_timed_items(client, owner)

    oldest_first = get_timeline(client, owner, case_id)
    assert titles(oldest_first) == ["Earlier event", "Later event", "No time given"]
    assert (oldest_first["total"], oldest_first["undated_total"]) == (3, 1)

    earlier, later, undated = oldest_first["items"]
    assert earlier["time_certainty"] == "approximate"
    assert later["time_certainty"] == "exact"
    assert undated["event_time"] is None and undated["time_certainty"] == "unknown"
    assert undated["time_warning"] is None

    newest_first = get_timeline(client, owner, case_id, order="desc")
    assert titles(newest_first) == ["Later event", "Earlier event", "No time given"]


def test_date_filters_leave_out_undated_items(client):
    owner = auth_headers(client, "owner@example.com")
    case_id = three_timed_items(client, owner)

    from_september = get_timeline(client, owner, case_id, date_from="2026-09-01T00:00:00Z")
    assert titles(from_september) == ["Later event"]
    assert from_september["undated_total"] == 0

    until_august = get_timeline(client, owner, case_id, date_to="2026-08-31T23:59:59Z")
    assert titles(until_august) == ["Earlier event"]

    both = get_timeline(client, owner, case_id, date_from="2026-08-01T00:00:00Z", date_to="2026-09-30T00:00:00Z")
    assert titles(both) == ["Earlier event", "Later event"]

    backwards = client.get(
        timeline_url(case_id),
        params={"date_from": "2026-09-30T00:00:00Z", "date_to": "2026-08-01T00:00:00Z"},
        headers=owner,
    )
    assert backwards.status_code == 422

    dated_only = get_timeline(client, owner, case_id, include_undated=False)
    assert titles(dated_only) == ["Earlier event", "Later event"]


def test_search_type_filter_and_paging(client):
    owner = auth_headers(client, "owner@example.com")
    case_id = three_timed_items(client, owner)
    sighting = client.post(
        f"/cases/{case_id}/evidence",
        json={"evidence_type": "vehicle_sighting", "title": "Van at the dock", "vehicle_plate": "KA01AB1234"},
        headers=owner,
    )
    assert sighting.status_code == 201

    assert titles(get_timeline(client, owner, case_id, types="vehicle_sighting")) == ["Van at the dock"]
    assert get_timeline(client, owner, case_id, types="witness_statement")["total"] == 3
    assert titles(get_timeline(client, owner, case_id, q="earlier")) == ["Earlier event"]
    assert get_timeline(client, owner, case_id, q="%")["total"] == 0
    assert client.get(timeline_url(case_id), params={"types": "rumour"}, headers=owner).status_code == 422

    page = get_timeline(client, owner, case_id, limit=2, offset=0)
    rest = get_timeline(client, owner, case_id, limit=2, offset=2)
    assert len(page["items"]) == 2 and len(rest["items"]) == 2
    assert page["total"] == 4
    assert set(titles(page)).isdisjoint(titles(rest))


def test_a_date_in_the_future_gets_a_warning(client):
    owner = auth_headers(client, "owner@example.com")
    case_id = make_case(client, owner)["id"]
    add_timed(client, owner, case_id, "Far future", "2999-01-01T00:00:00+00:00", "exact")
    add_timed(client, owner, case_id, "In the past", "2026-08-31T09:00:00+00:00", "exact")

    by_title = {item["title"]: item for item in get_timeline(client, owner, case_id)["items"]}
    assert by_title["Far future"]["time_warning"] == "This date is in the future."
    assert by_title["In the past"]["time_warning"] is None


def test_each_item_lists_its_entities(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = case_with_statements(client, owner, [plates_text(10)])

    (item,) = get_timeline(client, owner, case_id)["items"]
    assert item["status"] == "processed"
    assert item["mention_count"] >= 10
    assert len(item["entities"]) == 8
    assert item["entities_truncated"] is True
    assert all({"id", "entity_type", "label"} <= set(entity) for entity in item["entities"])


def test_filtering_by_a_record_and_by_its_confirmed_group(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, evidence_ids = case_with_statements(
        client,
        owner,
        [
            "Plate KA01AB1234 was noted at the gate.",
            "Plate KA01AB1243 was noted near the market.",
            "Plate MH12XY9999 was noted by the river.",
        ],
    )
    assert client.post(f"/cases/{case_id}/candidates/generate", headers=owner).status_code == 200
    plates = client.get(f"/cases/{case_id}/entities", params={"entity_type": "VEHICLE"}, headers=owner).json()["items"]
    first = next(item for item in plates if item["canonical_value"] == "KA01AB1234")
    second = next(item for item in plates if item["canonical_value"] == "KA01AB1243")

    alone = get_timeline(client, owner, case_id, entity_id=first["id"])
    assert titles(alone) == ["Note 0"]
    assert alone["filter_entity_ids"] == [first["id"]]

    # A pending suggestion does not widen the filter.
    still_alone = get_timeline(client, owner, case_id, entity_id=first["id"], include_confirmed_group=True)
    assert titles(still_alone) == ["Note 0"]

    candidate_id = first_candidate_id(client, owner, case_id)
    assert decide(client, owner, case_id, candidate_id, "accept").status_code == 200

    widened = get_timeline(client, owner, case_id, entity_id=first["id"], include_confirmed_group=True)
    assert titles(widened) == ["Note 0", "Note 1"]
    assert set(widened["filter_entity_ids"]) == {first["id"], second["id"]}
    default_filter = get_timeline(client, owner, case_id, entity_id=first["id"])
    assert titles(default_filter) == ["Note 0"]


def test_timeline_access_and_case_scoping(client):
    owner = auth_headers(client, "owner@example.com")
    viewer = auth_headers(client, "viewer@example.com")
    outsider = auth_headers(client, "outsider@example.com")
    case_a, _ = case_with_statements(client, owner, ["Plate KA01AB1234 was noted at the gate."])
    case_b = make_case(client, owner, title="Another case")["id"]
    add_member(client, owner, case_a, "viewer@example.com", "viewer")
    entity_id = client.get(f"/cases/{case_a}/entities", params={"entity_type": "VEHICLE"}, headers=owner).json()["items"][0]["id"]

    assert client.get(timeline_url(case_a), headers=viewer).status_code == 200
    assert client.get(timeline_url(case_a), headers=outsider).status_code == 404
    assert client.get(timeline_url(case_a)).status_code == 401
    assert get_timeline(client, owner, case_b)["items"] == []
    # An entity of another case cannot be used as a filter.
    assert client.get(timeline_url(case_b), params={"entity_id": entity_id}, headers=owner).status_code == 404
    assert client.get(timeline_url(case_a), params={"entity_id": str(uuid.uuid4())}, headers=owner).status_code == 404