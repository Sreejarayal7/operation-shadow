from tests.helpers import auth_headers
from tests.test_candidates import generated_case
from tests.test_cases import make_case


def test_requires_login(client):
    assert client.get("/dashboard/stats").status_code == 401


def test_new_user_sees_zeros(client):
    headers = auth_headers(client, "new@example.com")
    data = client.get("/dashboard/stats", headers=headers).json()

    assert data["active_cases"] == 0
    assert data["archived_cases"] == 0
    assert data["evidence_total"] == 0
    assert data["entities_total"] == 0
    assert data["links_by_status"] == {"pending": 0, "accepted": 0, "rejected": 0}
    assert data["recent_evidence"] == []
    assert data["recent_decisions"] == []


def test_counts_after_matching(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = generated_case(client, owner)

    data = client.get("/dashboard/stats", headers=owner).json()
    assert data["active_cases"] == 1
    assert data["evidence_total"] == 2
    assert sum(data["evidence_by_status"].values()) == data["evidence_total"]
    assert data["entities_by_type"]["VEHICLE"] == 2
    assert data["links_by_status"]["pending"] == 1
    assert data["links_by_status"]["accepted"] == 0
    assert len(data["recent_evidence"]) == 2
    assert data["recent_evidence"][0]["case_id"] == case_id
    assert data["recent_decisions"] == []


def test_archived_case_is_counted_separately(client):
    owner = auth_headers(client, "owner@example.com")
    make_case(client, owner, title="Active one")
    second = make_case(client, owner, title="Archived one")
    client.patch(f"/cases/{second['id']}", json={"status": "archived"}, headers=owner)

    data = client.get("/dashboard/stats", headers=owner).json()
    assert data["active_cases"] == 1
    assert data["archived_cases"] == 1


def test_other_users_data_is_not_counted(client):
    owner = auth_headers(client, "owner@example.com")
    outsider = auth_headers(client, "outsider@example.com")
    generated_case(client, owner)

    data = client.get("/dashboard/stats", headers=outsider).json()
    assert data["active_cases"] == 0
    assert data["evidence_total"] == 0
    assert data["entities_total"] == 0
    assert data["links_by_status"]["pending"] == 0
    assert data["recent_evidence"] == []