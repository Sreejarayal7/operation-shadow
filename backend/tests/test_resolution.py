import uuid
from dataclasses import replace
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.audit_event import AuditEvent
from app.models.candidate_link import CandidateLink
from app.models.entity import Entity
from app.resolution.config import DEFAULT_CONFIG
from app.resolution.scorer import EntityView, compare_entities
from app.services.audit_service import verify_chain
from app.services.processing_service import process_evidence
from app.services.resolution_service import generate_candidates
from tests.helpers import auth_headers
from tests.test_cases import make_case
from tests.test_processing import NO_ENTITIES_TEXT, add_statement


def view(entity_type, written, normalized, **attributes):
    return EntityView(entity_type, written, normalized, attributes)


def person(name, **attributes):
    return view("PERSON", name, name.lower(), **attributes)


# ---- scoring rules (no database) ----------------------------------------------------


def test_typo_in_a_name_is_a_candidate():
    result = compare_entities(person("John Smith"), person("Jon Smith"))
    assert result.score == pytest.approx(0.9)
    assert result.is_candidate is True


def test_different_people_are_not_a_candidate():
    result = compare_entities(person("John Smith"), person("Maria Garcia"))
    assert result.score < 0.5
    assert result.is_candidate is False


def test_identical_text_scores_one_hundred_percent():
    assert compare_entities(person("John Smith"), person("John Smith")).score == 1.0


def test_reordered_name_never_reaches_one_hundred_percent():
    result = compare_entities(person("Smith John"), person("John Smith"))
    assert result.score == pytest.approx(DEFAULT_CONFIG.reordered_score_cap)
    assert result.score < 1.0


def test_initial_plus_surname_gets_the_fixed_score():
    result = compare_entities(person("J Smith"), person("John Smith"))
    assert result.score == pytest.approx(DEFAULT_CONFIG.initial_match_score)
    assert result.is_candidate is True


def test_titles_are_ignored_and_reported():
    result = compare_entities(person("Dr John Smith"), person("John Smith"))
    assert result.score == 1.0
    assert "Ignored titles" in result.explanation["summary"]


def test_missing_attributes_do_not_change_the_score():
    only_name = compare_entities(person("John Smith"), person("Jon Smith"))
    one_side_only = compare_entities(
        person("John Smith"), person("Jon Smith", date_of_birth="1985-03-12")
    )
    assert one_side_only.score == pytest.approx(only_name.score)
    assert one_side_only.explanation["coverage"] == pytest.approx(0.6)
    assert [item["name"] for item in one_side_only.explanation["missing"]] == [
        "date_of_birth",
        "postcode",
        "suburb",
    ]


def test_weights_are_rescaled_over_the_attributes_compared():
    result = compare_entities(
        person("John Smith", date_of_birth="1985-03-21"),
        person("Jon Smith", date_of_birth="1985-03-12"),
    )
    name, dob = result.explanation["attributes"]
    assert name["effective_weight"] == pytest.approx(0.75)
    assert dob["effective_weight"] == pytest.approx(0.25)
    assert result.score == pytest.approx(0.75 * name["similarity"] + 0.25 * dob["similarity"])


def test_entities_of_different_types_cannot_be_compared():
    with pytest.raises(ValueError):
        compare_entities(person("John Smith"), view("ORG", "John Smith", "john smith"))


def test_plate_with_lookalike_characters_is_explained():
    result = compare_entities(
        view("VEHICLE", "KA01AB1234", "KA01AB1234"), view("VEHICLE", "KA0IAB1234", "KA0IAB1234")
    )
    assert result.is_candidate is True
    assert "look-alike" in result.explanation["summary"]


def test_same_phone_with_and_without_country_code_is_a_candidate():
    result = compare_entities(
        view("PHONE", "+91 98765 43210", "+919876543210"),
        view("PHONE", "98765 43210", "9876543210"),
    )
    assert result.score == pytest.approx(DEFAULT_CONFIG.same_national_number_score)
    assert result.is_candidate is True


def test_explanation_contains_what_the_analyst_needs():
    result = compare_entities(person("John Smith"), person("Jon Smith"))
    explanation = result.explanation
    assert explanation["original"] == {"a": "John Smith", "b": "Jon Smith"}
    assert explanation["normalized"] == {"a": "john smith", "b": "jon smith"}
    assert "not a probability" in explanation["score_meaning"]
    assert explanation["config_version"] == DEFAULT_CONFIG.version
    assert explanation["settings"]["thresholds"]["PERSON"] == 0.8
    assert "suggestion for human review" in explanation["summary"]
    assert any(measure["used"] for measure in explanation["attributes"][0]["measures"])


# ---- candidate generation (database) ------------------------------------------------

PLATE_1 = "Plate KA01AB1234 was noted at the gate."
PLATE_2 = "Plate KA01AB1243 was noted near the market."
PLATE_3 = "Plate MH12XY9999 was noted somewhere else."


def case_with_statements(client, owner, texts):
    case_id = make_case(client, owner)["id"]
    evidence_ids = [
        add_statement(client, owner, case_id, text, title=f"Note {index}")
        for index, text in enumerate(texts)
    ]
    with SessionLocal() as db:
        for evidence_id in evidence_ids:
            assert process_evidence(db, evidence_id) is True
    return case_id, evidence_ids


def test_similar_plates_become_one_pending_candidate(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = case_with_statements(client, owner, [PLATE_1, PLATE_2, PLATE_3])

    with SessionLocal() as db:
        summary = generate_candidates(db, uuid.UUID(case_id), None)
        links = list(db.scalars(select(CandidateLink)))
        assert summary.created == 1
        assert len(links) == 1

        link = links[0]
        assert link.status == "pending"
        assert link.decided_by is None and link.decided_at is None
        assert link.entity_a_id < link.entity_b_id
        assert link.similarity_score == pytest.approx(0.9)
        assert link.config_version == DEFAULT_CONFIG.version
        assert link.explanation["entity_type"] == "VEHICLE"

        written = {db.get(Entity, link.entity_a_id).canonical_value, db.get(Entity, link.entity_b_id).canonical_value}
        assert written == {"KA01AB1234", "KA01AB1243"}


def test_running_again_creates_no_duplicates(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = case_with_statements(client, owner, [PLATE_1, PLATE_2])

    with SessionLocal() as db:
        generate_candidates(db, uuid.UUID(case_id), None)
        first_id = db.scalars(select(CandidateLink.id)).one()
        summary = generate_candidates(db, uuid.UUID(case_id), None)
        assert (summary.created, summary.updated, summary.unchanged) == (0, 0, 1)
        assert db.scalars(select(CandidateLink.id)).one() == first_id


def test_a_decided_pair_is_never_changed_by_a_new_run(client):
    owner = auth_headers(client, "owner@example.com")
    user_id = uuid.UUID(client.get("/auth/me", headers=owner).json()["id"])
    case_id, _ = case_with_statements(client, owner, [PLATE_1, PLATE_2])

    with SessionLocal() as db:
        generate_candidates(db, uuid.UUID(case_id), None)
        link = db.scalars(select(CandidateLink)).one()
        link.status = "accepted"
        link.decided_by = user_id
        link.decided_at = datetime.now(timezone.utc)
        db.commit()

        summary = generate_candidates(db, uuid.UUID(case_id), None)
        assert summary.kept_decided == 1 and summary.created == 0 and summary.removed_stale == 0
        assert db.get(CandidateLink, link.id, populate_existing=True).status == "accepted"


def test_a_pending_suggestion_is_removed_when_it_no_longer_applies(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, evidence_ids = case_with_statements(client, owner, [PLATE_1, PLATE_2])

    with SessionLocal() as db:
        generate_candidates(db, uuid.UUID(case_id), None)
        assert len(list(db.scalars(select(CandidateLink)))) == 1

    edited = client.patch(
        f"/cases/{case_id}/evidence/{evidence_ids[1]}", json={"raw_text": NO_ENTITIES_TEXT}, headers=owner
    )
    assert edited.status_code == 200
    with SessionLocal() as db:
        assert process_evidence(db, evidence_ids[1]) is True
        summary = generate_candidates(db, uuid.UUID(case_id), None)
        assert summary.removed_stale == 1
        assert list(db.scalars(select(CandidateLink))) == []


def test_other_cases_and_other_types_are_never_compared(client):
    owner = auth_headers(client, "owner@example.com")
    case_a, _ = case_with_statements(
        client, owner, ["Plate KA01AB1234 and the phone 98765 43210 were noted."]
    )
    case_b, _ = case_with_statements(client, owner, ["Plate KA01AB1243 was noted."])

    with SessionLocal() as db:
        generate_candidates(db, uuid.UUID(case_a), None)
        generate_candidates(db, uuid.UUID(case_b), None)
        assert list(db.scalars(select(CandidateLink))) == []


def test_oversized_groups_are_skipped_and_reported(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = case_with_statements(client, owner, [PLATE_1, PLATE_2])

    with SessionLocal() as db:
        summary = generate_candidates(
            db, uuid.UUID(case_id), None, replace(DEFAULT_CONFIG, max_entities_per_type=1)
        )
        assert summary.skipped_types.get("VEHICLE") == 2
        assert list(db.scalars(select(CandidateLink))) == []


def test_generation_is_audited_and_the_chain_stays_valid(client):
    owner = auth_headers(client, "owner@example.com")
    case_id, _ = case_with_statements(client, owner, [PLATE_1, PLATE_2])

    with SessionLocal() as db:
        generate_candidates(db, uuid.UUID(case_id), None)
        assert "candidates.generate" in list(db.scalars(select(AuditEvent.action)))
        assert verify_chain(db) == (True, None)