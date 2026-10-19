import uuid

import pytest

from app.db.session import SessionLocal
from app.models.dataset import Dataset, DatasetRecord, EvaluationRun, ImportRun
from app.models.evidence import Evidence
from tests.helpers import auth_headers
from tests.test_cases import make_case

RECORDS = [
    ("R00001", "febrl4_A.csv", "rec-1-org", "development", "P00001", "john", "smith", "2000", "sydney"),
    ("R00002", "febrl4_B.csv", "rec-1-dup-0", "development", "P00001", "jon", "smith", "2000", "sydney"),
    ("R00003", "febrl4_A.csv", "rec-2-org", "test", "P00002", "maria", "garcia", "3000", "melbourne"),
    ("R00004", "febrl4_B.csv", "rec-2-dup-0", "test", "P00002", "maria", "garcia", "3000", "melbourne"),
]


@pytest.fixture
def dataset() -> dict:
    with SessionLocal() as db:
        item = Dataset(name="Test set", source_name="Unit test", is_synthetic=True)
        db.add(item)
        db.flush()
        for key, source_file, source_id, split, person, given, surname, postcode, suburb in RECORDS:
            db.add(
                DatasetRecord(
                    dataset_id=item.id,
                    record_key=key,
                    source_file=source_file,
                    source_record_id=source_id,
                    split=split,
                    truth_person_id=person,
                    raw_payload={"given_name": given, "surname": surname, "postcode": postcode, "soc_sec_id": "1234567"},
                    payload={"given_name": given, "surname": surname, "postcode": postcode, "suburb": suburb},
                )
            )
        db.add(ImportRun(dataset_id=item.id, status="completed", total_records=4, imported_records=4))
        db.add(
            EvaluationRun(
                dataset_id=item.id, split="development", method="full weighted engine @ 0.65",
                threshold=0.65, metrics={"tp": 1, "fp": 0, "fn": 0, "precision": 1.0, "recall": 1.0, "f1": 1.0},
                result_file="dev.json", result_sha256="a" * 64,
            )
        )
        db.add(
            EvaluationRun(
                dataset_id=item.id, split="test", method="exact full name",
                threshold=None, metrics={"tp": 2, "fp": 1, "fn": 3, "precision": 0.67, "recall": 0.4, "f1": 0.5},
                result_file="test.json", result_sha256="b" * 64,
            )
        )
        db.commit()
        return {"id": str(item.id)}


def link_evidence(case_id: str, user_id: str, record_key: str) -> None:
    with SessionLocal() as db:
        record = db.query(DatasetRecord).filter_by(record_key=record_key).one()
        db.add(
            Evidence(
                case_id=uuid.UUID(case_id),
                evidence_type="incident_report",
                title=f"Registry entry {record_key}",
                raw_text="Synthetic registry entry used in a test.",
                source="dataset",
                dataset_record_id=record.id,
                status="processed",
                created_by=uuid.UUID(user_id),
            )
        )
        db.commit()


def test_a_login_is_required(client, dataset):
    assert client.get("/datasets").status_code == 401
    assert client.get(f"/datasets/{dataset['id']}").status_code == 401
    assert client.get(f"/datasets/{dataset['id']}/records").status_code == 401
    assert client.get(f"/datasets/{dataset['id']}/evaluations").status_code == 401


def test_list_and_detail_show_counts(client, dataset):
    user = auth_headers(client, "user@example.com")

    (listed,) = client.get("/datasets", headers=user).json()
    assert listed["name"] == "Test set"
    assert listed["total_records"] == 4
    assert listed["splits"] == {"development": 2, "test": 2}
    assert listed["last_import"]["status"] == "completed"

    detail = client.get(f"/datasets/{dataset['id']}", headers=user).json()
    assert {(row["source_file"], row["split"], row["count"]) for row in detail["by_file_and_split"]} == {
        ("febrl4_A.csv", "development", 1),
        ("febrl4_B.csv", "development", 1),
        ("febrl4_A.csv", "test", 1),
        ("febrl4_B.csv", "test", 1),
    }
    assert detail["usage"] == {
        "cases": 0, "evidence_items": 0, "evidence_by_status": {},
        "mentions_by_type": {}, "candidate_links_by_status": {},
    }


def test_records_search_filter_paging_and_privacy(client, dataset):
    user = auth_headers(client, "user@example.com")
    url = f"/datasets/{dataset['id']}/records"

    everything = client.get(url, headers=user).json()
    assert everything["total"] == 4
    for item in everything["items"]:
        assert "truth_person_id" not in item  # the answer key is never sent
        assert "soc_sec_id" not in item["raw_payload"]  # a column the benchmark does not use
        assert item["raw_payload"]["given_name"] == item["payload"]["given_name"]

    assert {i["record_key"] for i in client.get(url, params={"q": "smith"}, headers=user).json()["items"]} == {
        "R00001", "R00002",
    }
    assert client.get(url, params={"q": "melb"}, headers=user).json()["total"] == 2
    assert client.get(url, params={"q": "R00003"}, headers=user).json()["total"] == 1
    assert client.get(url, params={"q": "%"}, headers=user).json()["total"] == 0
    assert client.get(url, params={"split": "test"}, headers=user).json()["total"] == 2
    assert client.get(url, params={"source_file": "febrl4_B.csv"}, headers=user).json()["total"] == 2
    assert client.get(url, params={"split": "other"}, headers=user).status_code == 422
    page = client.get(url, params={"limit": 3, "offset": 3}, headers=user).json()
    assert len(page["items"]) == 1 and page["total"] == 4


def test_record_detail_and_usage_are_limited_to_your_own_cases(client, dataset):
    owner = auth_headers(client, "owner@example.com")
    outsider = auth_headers(client, "outsider@example.com")
    owner_id = client.get("/auth/me", headers=owner).json()["id"]
    case_id = make_case(client, owner, title="Demo case")["id"]
    link_evidence(case_id, owner_id, "R00001")
    base = f"/datasets/{dataset['id']}"

    detail = client.get(f"{base}/records/R00001", headers=owner).json()
    assert [use["case_title"] for use in detail["used_in"]] == ["Demo case"]
    assert detail["used_in"][0]["evidence_title"] == "Registry entry R00001"
    assert client.get(f"{base}/records/R00002", headers=owner).json()["used_in"] == []

    usage = client.get(base, headers=owner).json()["usage"]
    assert (usage["cases"], usage["evidence_items"]) == (1, 1)
    assert usage["evidence_by_status"] == {"processed": 1}

    # Someone who is not a member of the case sees nothing about it.
    assert client.get(f"{base}/records/R00001", headers=outsider).json()["used_in"] == []
    assert client.get(base, headers=outsider).json()["usage"]["evidence_items"] == 0


def test_imports_and_evaluations(client, dataset):
    user = auth_headers(client, "user@example.com")
    base = f"/datasets/{dataset['id']}"

    (run,) = client.get(f"{base}/imports", headers=user).json()
    assert (run["status"], run["total_records"], run["imported_records"], run["failed_records"]) == (
        "completed", 4, 4, 0,
    )

    everything = client.get(f"{base}/evaluations", headers=user).json()
    assert len(everything["items"]) == 2
    assert "benchmark" in everything["note"]
    assert all(len(row["result_sha256"]) == 64 and row["result_file"] for row in everything["items"])

    test_only = client.get(f"{base}/evaluations", params={"split": "test"}, headers=user).json()["items"]
    assert [row["method"] for row in test_only] == ["exact full name"]
    assert test_only[0]["metrics"]["precision"] == 0.67
    assert client.get(f"{base}/evaluations", params={"split": "other"}, headers=user).status_code == 422


def test_unknown_dataset_and_record_return_404(client, dataset):
    user = auth_headers(client, "user@example.com")
    missing = uuid.uuid4()
    assert client.get(f"/datasets/{missing}", headers=user).status_code == 404
    assert client.get(f"/datasets/{missing}/records", headers=user).status_code == 404
    assert client.get(f"/datasets/{missing}/imports", headers=user).status_code == 404
    assert client.get(f"/datasets/{missing}/evaluations", headers=user).status_code == 404
    assert client.get(f"/datasets/{dataset['id']}/records/R99999", headers=user).status_code == 404