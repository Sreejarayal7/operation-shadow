import uuid

from sqlalchemy import select, update

from app.db.session import SessionLocal
from app.models.audit_event import AuditEvent
from app.models.candidate_link import CandidateLink
from app.models.entity import Entity
from app.models.entity_mention import EntityMention
from app.models.evidence import Evidence
from app.services import processing_service
from app.services.audit_service import verify_chain
from app.services.processing_service import (
    process_evidence,
    queued_evidence_ids,
    requeue_stuck,
)
from tests.helpers import auth_headers
from tests.test_cases import add_member, make_case

TEXT = "John Smith saw a van KA01AB1234 near the North Dock in Mumbai. Call 98765 43210."
NO_ENTITIES_TEXT = "It was a quiet afternoon and nothing else was noticed at all."


def add_statement(client, headers, case_id, text=TEXT, title="Statement one") -> uuid.UUID:
    response = client.post(
        f"/cases/{case_id}/evidence",
        json={"evidence_type": "witness_statement", "title": title, "raw_text": text},
        headers=headers,
    )
    assert response.status_code == 201
    return uuid.UUID(response.json()["id"])


def set_status(evidence_id: uuid.UUID, status: str) -> None:
    with SessionLocal() as db:
        db.execute(update(Evidence).where(Evidence.id == evidence_id).values(status=status))
        db.commit()


def load(db, evidence_id: uuid.UUID) -> Evidence:
    evidence = db.get(Evidence, evidence_id, populate_existing=True)
    assert evidence is not None
    return evidence


def mentions_for(db, evidence_id: uuid.UUID) -> list[EntityMention]:
    return list(db.scalars(select(EntityMention).where(EntityMention.evidence_id == evidence_id)))


def test_processing_stores_mentions_and_marks_processed(client):
    owner = auth_headers(client, "owner@example.com")
    case_id = make_case(client, owner)["id"]
    evidence_id = add_statement(client, owner, case_id)

    with SessionLocal() as db:
        updated_before = load(db, evidence_id).updated_at
        assert process_evidence(db, evidence_id) is True

        evidence = load(db, evidence_id)
        assert evidence.status == "processed"
        assert evidence.processing_error is None
        assert evidence.normalized_text is not None
        assert len(evidence.normalized_text) == len(evidence.raw_text)
        # A status change is not a content change.
        assert evidence.updated_at == updated_before

        mentions = mentions_for(db, evidence_id)
        found = {(m.entity_type, m.surface_text) for m in mentions}
        assert ("VEHICLE", "KA01AB1234") in found
        assert ("PHONE", "98765 43210") in found
        for mention in mentions:
            assert mention.extractor_confidence is None  # we never invent a confidence
            if mention.start_char is not None:
                assert evidence.raw_text[mention.start_char : mention.end_char] == mention.surface_text


def test_same_value_shares_one_entity_within_a_case_only(client):
    owner = auth_headers(client, "owner@example.com")
    case_a = make_case(client, owner, title="Case A")["id"]
    case_b = make_case(client, owner, title="Case B")["id"]
    first = add_statement(client, owner, case_a, "John Smith saw a van KA01AB1234 near the dock.")
    second = add_statement(
        client, owner, case_a, "Another witness noted plate KA 01 AB 1234 again.", title="Statement two"
    )
    third = add_statement(client, owner, case_b, "A van KA01AB1234 was seen elsewhere.", title="Statement three")

    with SessionLocal() as db:
        for evidence_id in (first, second, third):
            assert process_evidence(db, evidence_id) is True

        vehicles = list(db.scalars(select(Entity).where(Entity.entity_type == "VEHICLE")))
        per_case: dict[str, list[Entity]] = {}
        for entity in vehicles:
            per_case.setdefault(str(entity.case_id), []).append(entity)

        assert len(per_case[case_a]) == 1
        assert len(per_case[case_b]) == 1
        assert per_case[case_a][0].id != per_case[case_b][0].id

        in_case_a = list(
            db.scalars(select(EntityMention).where(EntityMention.entity_id == per_case[case_a][0].id))
        )
        assert len(in_case_a) == 2  # the two different spellings share one entity


def test_reprocessing_replaces_results_and_removes_orphans(client):
    owner = auth_headers(client, "owner@example.com")
    case_id = make_case(client, owner)["id"]
    evidence_id = add_statement(client, owner, case_id)

    with SessionLocal() as db:
        assert process_evidence(db, evidence_id) is True
        first_count = len(mentions_for(db, evidence_id))
        assert first_count > 0
        assert process_evidence(db, evidence_id) is True
        assert len(mentions_for(db, evidence_id)) == first_count  # replaced, not duplicated

    edited = client.patch(
        f"/cases/{case_id}/evidence/{evidence_id}", json={"raw_text": NO_ENTITIES_TEXT}, headers=owner
    )
    assert edited.status_code == 200
    assert edited.json()["status"] == "queued"

    with SessionLocal() as db:
        assert process_evidence(db, evidence_id) is True
        assert not [m for m in mentions_for(db, evidence_id) if m.entity_type == "VEHICLE"]
        left = db.scalars(select(Entity).where(Entity.entity_type == "VEHICLE")).all()
        assert left == []  # the plate no longer appears anywhere in the case


def test_entities_in_a_candidate_link_survive_reprocessing(client):
    owner = auth_headers(client, "owner@example.com")
    case_id = make_case(client, owner)["id"]
    evidence_id = add_statement(client, owner, case_id, "Plates KA01AB1234 and KA01AB1243 were noted.")

    with SessionLocal() as db:
        assert process_evidence(db, evidence_id) is True
        vehicles = list(db.scalars(select(Entity).where(Entity.entity_type == "VEHICLE")))
        assert len(vehicles) == 2
        first_id, second_id = sorted(entity.id for entity in vehicles)
        db.add(
            CandidateLink(
                case_id=uuid.UUID(case_id),
                entity_a_id=first_id,
                entity_b_id=second_id,
                similarity_score=0.9,
                explanation={},
                config_version="test",
            )
        )
        db.commit()

    client.patch(
        f"/cases/{case_id}/evidence/{evidence_id}", json={"raw_text": NO_ENTITIES_TEXT}, headers=owner
    )
    with SessionLocal() as db:
        assert process_evidence(db, evidence_id) is True
        assert mentions_for(db, evidence_id) == []
        survivors = {entity.id for entity in db.scalars(select(Entity).where(Entity.entity_type == "VEHICLE"))}
        assert survivors == {first_id, second_id}  # kept, because a link refers to them


def test_an_item_that_is_already_processing_is_not_claimed_twice(client):
    owner = auth_headers(client, "owner@example.com")
    case_id = make_case(client, owner)["id"]
    evidence_id = add_statement(client, owner, case_id)
    set_status(evidence_id, "processing")

    with SessionLocal() as db:
        assert process_evidence(db, evidence_id) is False
        assert load(db, evidence_id).status == "processing"
        assert mentions_for(db, evidence_id) == []


def test_failure_is_recorded_safely_and_can_be_retried(client, monkeypatch):
    owner = auth_headers(client, "owner@example.com")
    case_id = make_case(client, owner)["id"]
    evidence_id = add_statement(client, owner, case_id)

    def boom(_text):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(processing_service, "extract_mentions", boom)
    with SessionLocal() as db:
        assert process_evidence(db, evidence_id) is False
        evidence = load(db, evidence_id)
        assert evidence.status == "failed"
        assert "RuntimeError" in (evidence.processing_error or "")
        assert "secret detail" not in (evidence.processing_error or "")
        assert mentions_for(db, evidence_id) == []
        actions = list(db.scalars(select(AuditEvent.action)))
        assert "evidence.process_failed" in actions
    monkeypatch.undo()

    retry = client.post(f"/cases/{case_id}/evidence/{evidence_id}/process", headers=owner)
    assert retry.status_code == 202
    assert retry.json()["status"] == "queued"
    with SessionLocal() as db:
        assert process_evidence(db, evidence_id) is True
        assert load(db, evidence_id).status == "processed"


def test_process_again_route_rules(client):
    owner = auth_headers(client, "owner@example.com")
    viewer = auth_headers(client, "viewer@example.com")
    outsider = auth_headers(client, "outsider@example.com")
    case_id = make_case(client, owner)["id"]
    add_member(client, owner, case_id, "viewer@example.com", "viewer")
    evidence_id = add_statement(client, owner, case_id)
    url = f"/cases/{case_id}/evidence/{evidence_id}/process"

    assert client.post(url, headers=viewer).status_code == 403
    assert client.post(url, headers=outsider).status_code == 404
    unknown = f"/cases/{case_id}/evidence/{uuid.uuid4()}/process"
    assert client.post(unknown, headers=owner).status_code == 404

    set_status(evidence_id, "processing")
    assert client.post(url, headers=owner).status_code == 409
    with SessionLocal() as db:
        assert load(db, evidence_id).status == "processing"

    set_status(evidence_id, "processed")
    assert client.post(url, headers=owner).status_code == 202

    client.patch(f"/cases/{case_id}", json={"status": "archived"}, headers=owner)
    assert client.post(url, headers=owner).status_code == 409


def test_processing_is_audited_and_the_chain_stays_valid(client):
    owner = auth_headers(client, "owner@example.com")
    case_id = make_case(client, owner)["id"]
    evidence_id = add_statement(client, owner, case_id)

    with SessionLocal() as db:
        assert process_evidence(db, evidence_id) is True
        assert "evidence.process" in list(db.scalars(select(AuditEvent.action)))
        assert verify_chain(db) == (True, None)


def test_items_left_processing_by_a_restart_are_requeued(client):
    owner = auth_headers(client, "owner@example.com")
    case_id = make_case(client, owner)["id"]
    evidence_id = add_statement(client, owner, case_id)
    set_status(evidence_id, "processing")

    with SessionLocal() as db:
        assert requeue_stuck(db) == 1
        assert load(db, evidence_id).status == "queued"
        assert evidence_id in queued_evidence_ids(db)