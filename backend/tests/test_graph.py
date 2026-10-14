from tests.helpers import auth_headers
from tests.test_candidates import generated_case
from tests.test_cases import add_member, make_case
from tests.test_decisions import decide, first_candidate_id, reconsider, three_plate_case
from tests.test_resolution import case_with_statements


def graph_url(case_id) -> str:
    return f"/cases/{case_id}/graph"


def get_graph(client, headers, case_id, **params) -> dict:
    response = client.get(graph_url(case_id), params=params, headers=headers)
    assert response.status_code == 200
    return response.json()


def edges_of(graph: dict, kind: str) -> list[dict]:
    return [edge for edge in graph["edges"] if edge["kind"] == kind]


def vehicles_by_last_digit(graph: dict) -> dict[str, dict]:
    return {node["label"][-1]: node for node in graph["nodes"] if node["entity_type"] == "VEHICLE"}


def plates_text(count: int) -> str:
    plates = ", ".join(f"KA01AB{number:04d}" for number in range(1, count + 1))
    return f"Plates {plates} were noted."


def test_a_pending_suggestion_is_never_a_confirmed_edge(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = generated_case(client, owner)

    graph = get_graph(client, owner, case_id, types="VEHICLE")
    assert len(graph["nodes"]) == 2
    assert edges_of(graph, "confirmed") == []
    (suggested,) = edges_of(graph, "suggested")
    assert suggested["status"] == "pending"
    assert suggested["candidate_id"] == first_candidate_id(client, owner, case_id)
    assert 0.89 < suggested["score"] < 0.91
    assert all(node["group"] is None and node["confirmed_links"] == 0 for node in graph["nodes"])

    # Without suggestions, the graph shows no link at all.
    quiet = get_graph(client, owner, case_id, types="VEHICLE", include_suggestions=False)
    assert quiet["edges"] == []


def test_accepting_creates_one_confirmed_edge_and_a_group(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, ids = three_plate_case(client, owner)
    assert decide(client, owner, case_id, ids[frozenset("45")], "accept").status_code == 200

    graph = get_graph(client, owner, case_id, types="VEHICLE")
    (confirmed,) = edges_of(graph, "confirmed")
    assert confirmed["status"] == "accepted"
    assert confirmed["candidate_id"] == ids[frozenset("45")]
    assert confirmed["relationship_id"] is not None

    nodes = vehicles_by_last_digit(graph)
    assert {confirmed["source"], confirmed["target"]} == {nodes["4"]["id"], nodes["5"]["id"]}
    assert nodes["4"]["group"] == nodes["5"]["group"] == 1
    assert nodes["6"]["group"] is None
    assert (nodes["4"]["confirmed_links"], nodes["5"]["confirmed_links"], nodes["6"]["confirmed_links"]) == (1, 1, 0)
    assert graph["groups"] == 1
    assert len(edges_of(graph, "suggested")) == 2

    # A rejected suggestion is shown as rejected, and hidden together with the suggestions.
    assert decide(client, owner, case_id, ids[frozenset("46")], "reject").status_code == 200
    graph = get_graph(client, owner, case_id, types="VEHICLE")
    assert len(edges_of(graph, "rejected")) == 1
    assert len(edges_of(graph, "suggested")) == 1
    only_confirmed = get_graph(client, owner, case_id, types="VEHICLE", include_suggestions=False)
    assert [edge["kind"] for edge in only_confirmed["edges"]] == ["confirmed"]


def test_reconsidering_removes_the_confirmed_edge(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = generated_case(client, owner)
    candidate_id = first_candidate_id(client, owner, case_id)
    assert decide(client, owner, case_id, candidate_id, "accept").status_code == 200
    assert len(edges_of(get_graph(client, owner, case_id, types="VEHICLE"), "confirmed")) == 1

    assert reconsider(client, owner, case_id, candidate_id).status_code == 200
    graph = get_graph(client, owner, case_id, types="VEHICLE")
    assert edges_of(graph, "confirmed") == []
    assert len(edges_of(graph, "suggested")) == 1
    assert all(node["group"] is None for node in graph["nodes"])


def test_co_mention_edges_count_shared_evidence(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, evidence_ids = case_with_statements(
        client,
        owner,
        [
            "Plate KA01AB1234 and the phone 98765 43210 were noted.",
            "Again plate KA01AB1234 with phone 98765 43210 near the gate.",
        ],
    )

    graph = get_graph(client, owner, case_id, types="VEHICLE,PHONE")
    assert {node["entity_type"] for node in graph["nodes"]} == {"VEHICLE", "PHONE"}
    assert all(node["evidence_count"] == 2 for node in graph["nodes"])
    (together,) = edges_of(graph, "co_mention")
    assert together["weight"] == 2
    assert {str(evidence_id) for evidence_id in evidence_ids} == set(together["evidence_ids"])
    assert together["score"] is None and together["candidate_id"] is None

    quiet = get_graph(client, owner, case_id, types="VEHICLE,PHONE", include_cooccurrence=False)
    assert edges_of(quiet, "co_mention") == []


def test_filters_and_validation(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = case_with_statements(
        client, owner, ["Plate KA01AB1234 and the phone 98765 43210 were noted."]
    )

    phones = get_graph(client, owner, case_id, types="phone")
    assert phones["nodes"] and all(node["entity_type"] == "PHONE" for node in phones["nodes"])
    assert client.get(graph_url(case_id), params={"types": "BANANA"}, headers=owner).status_code == 422
    assert client.get(graph_url(case_id), params={"max_nodes": 5}, headers=owner).status_code == 422
    assert client.get(graph_url(case_id), params={"max_nodes": 5000}, headers=owner).status_code == 422


def test_too_many_nodes_are_cut_and_reported(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = case_with_statements(client, owner, [plates_text(11)])

    full = get_graph(client, owner, case_id, types="VEHICLE")
    assert (full["total_nodes"], full["shown_nodes"], full["truncated"]) == (11, 11, False)

    cut = get_graph(client, owner, case_id, types="VEHICLE", max_nodes=10)
    assert (cut["total_nodes"], cut["shown_nodes"], cut["truncated"]) == (11, 10, True)
    shown = {node["id"] for node in cut["nodes"]}
    assert len(shown) == 10
    assert all(edge["source"] in shown and edge["target"] in shown for edge in cut["edges"])


def test_an_evidence_item_with_too_many_entities_makes_no_co_mention_edges(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = case_with_statements(client, owner, [plates_text(13)])

    graph = get_graph(client, owner, case_id, types="VEHICLE")
    assert len(graph["nodes"]) == 13
    assert edges_of(graph, "co_mention") == []
    assert graph["skipped_evidence"] == 1


def test_access_and_case_scoping(client):
    owner = auth_headers(client, "owner@example.com")
    viewer = auth_headers(client, "viewer@example.com")
    outsider = auth_headers(client, "outsider@example.com")
    case_a, _ = case_with_statements(client, owner, ["Plate KA01AB1234 was noted at the gate."])
    case_b, _ = case_with_statements(client, owner, ["Plate MH12XY9999 was noted by the river."])
    add_member(client, owner, case_a, "viewer@example.com", "viewer")

    assert client.get(graph_url(case_a), headers=viewer).status_code == 200
    assert client.get(graph_url(case_a), headers=outsider).status_code == 404
    assert client.get(graph_url(case_a)).status_code == 401

    labels = {node["label"] for node in get_graph(client, owner, case_a, types="VEHICLE")["nodes"]}
    assert labels == {"KA01AB1234"}
    other = {node["label"] for node in get_graph(client, owner, case_b, types="VEHICLE")["nodes"]}
    assert other == {"MH12XY9999"}