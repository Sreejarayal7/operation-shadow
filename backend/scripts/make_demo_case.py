"""Build a demo case from Febrl4 development records, then run the matching engine on it.
Usage: python -m scripts.make_demo_case your@email [--people 25] [--new]"""
import argparse
import random
from collections import defaultdict

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.candidate_link import CandidateLink
from app.models.case import Case
from app.models.dataset import Dataset, DatasetRecord
from app.models.entity import Entity
from app.models.entity_mention import EntityMention
from app.models.evidence import Evidence
from app.models.user import User
from app.nlp.normalize import clean_for_extraction, normalize_value
from app.services.audit_service import record_event
from app.services.case_service import create_case
from app.services.resolution_service import generate_candidates

DATASET_NAME = "Febrl4"
CASE_TITLE = "Febrl4 demo (synthetic data)"
CASE_DESCRIPTION = (
    "Synthetic demonstration case built from the Febrl4 benchmark (development split). "
    "The people are not real. Each evidence item is one registry record."
)
SEED = 42


def display_name(payload: dict) -> str:
    return f"{payload['given_name']} {payload['surname']}".title()


def render_text(record: DatasetRecord) -> str:
    payload = record.payload
    street = " ".join(part for part in (payload.get("street_number"), payload.get("address_1")) if part)
    place = ", ".join(part for part in (street, payload.get("address_2"), payload.get("suburb")) if part).title()
    region = " ".join(part for part in (payload.get("state"), payload.get("postcode")) if part).upper()
    address = " ".join(part for part in (place, region) if part)

    if payload.get("date_of_birth"):
        birth = payload["date_of_birth"]
    elif payload.get("date_of_birth_raw"):
        birth = f"{payload['date_of_birth_raw']} (not a valid date)"
    else:
        birth = "not recorded"

    return "\n".join(
        [
            f"Synthetic registry entry from the Febrl4 benchmark (record {record.record_key}).",
            f"Name: {display_name(payload)}",
            f"Date of birth: {birth}",
            f"Address: {address or 'not recorded'}",
        ]
    )


def choose_people(db, dataset_id, count: int) -> list[list[DatasetRecord]]:
    records = db.scalars(
        select(DatasetRecord).where(DatasetRecord.dataset_id == dataset_id, DatasetRecord.split == "development")
    ).all()
    by_person: dict[str, list[DatasetRecord]] = defaultdict(list)
    for record in records:
        if record.truth_person_id:
            by_person[record.truth_person_id].append(record)

    eligible: list[list[DatasetRecord]] = []
    for _, pair in sorted(by_person.items()):
        if len(pair) != 2:
            continue
        pair = sorted(pair, key=lambda record: record.source_file)
        names = []
        for record in pair:
            if not record.payload.get("given_name") or not record.payload.get("surname"):
                break
            names.append(normalize_value("PERSON", display_name(record.payload)))
        else:
            if names[0] != names[1]:  # identical names would collapse into one entity
                eligible.append(pair)
    return random.Random(SEED).sample(eligible, min(count, len(eligible)))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("email", help="the email of the account that will own the demo case")
    parser.add_argument("--people", type=int, default=25)
    parser.add_argument("--new", action="store_true", help="create another demo case even if one exists")
    args = parser.parse_args()
    if not 2 <= args.people <= 100:
        parser.error("--people must be between 2 and 100")

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == args.email.strip().lower()))
        if user is None:
            print("No account has that email. Use the email you sign in with.")
            raise SystemExit(1)
        dataset = db.scalar(select(Dataset).where(Dataset.name == DATASET_NAME))
        if dataset is None:
            print("The dataset is not imported yet. Run: python -m scripts.import_febrl4")
            raise SystemExit(1)
        existing = db.scalar(select(Case).where(Case.created_by == user.id, Case.title == CASE_TITLE))
        if existing is not None and not args.new:
            print(f"A demo case already exists for this account ({existing.case_code}).")
            print("Add --new to create another one.")
            raise SystemExit(0)

        people = choose_people(db, dataset.id, args.people)
        if not people:
            print("No records found. Run: python -m scripts.import_febrl4")
            raise SystemExit(1)
        if len(people) < args.people:
            print(f"Only {len(people)} suitable people were found.")

        case = create_case(db, user.id, CASE_TITLE, CASE_DESCRIPTION)
        try:
            entities: dict[str, Entity] = {}
            for pair in people:
                for record in pair:
                    payload = record.payload
                    name = display_name(payload)
                    raw_text = render_text(record)
                    start = raw_text.index(name)
                    evidence = Evidence(
                        case_id=case.id,
                        evidence_type="incident_report",
                        title=f"Registry entry {record.record_key}",
                        raw_text=raw_text,
                        normalized_text=clean_for_extraction(raw_text),
                        time_certainty="unknown",
                        meta={
                            "dataset": DATASET_NAME,
                            "record_key": record.record_key,
                            "split": record.split,
                            "synthetic": True,
                        },
                        source="dataset",
                        dataset_record_id=record.id,
                        status="processed",
                        created_by=user.id,
                    )
                    db.add(evidence)
                    db.flush()

                    normalized = normalize_value("PERSON", name)
                    entity = entities.get(normalized)
                    if entity is None:
                        attributes = {
                            key: value
                            for key, value in {
                                "date_of_birth": payload.get("date_of_birth"),
                                "postcode": payload.get("postcode"),
                                "suburb": payload.get("suburb"),
                            }.items()
                            if value
                        }
                        entity = Entity(
                            case_id=case.id,
                            entity_type="PERSON",
                            canonical_value=name,
                            normalized_value=normalized,
                            attributes=attributes,
                        )
                        db.add(entity)
                        db.flush()
                        entities[normalized] = entity
                    db.add(
                        EntityMention(
                            evidence_id=evidence.id,
                            entity_id=entity.id,
                            entity_type="PERSON",
                            surface_text=name,
                            start_char=start,
                            end_char=start + len(name),
                            extractor="structured",
                            extractor_confidence=None,
                        )
                    )
            record_event(
                db,
                "dataset.demo_case_created",
                user_id=user.id,
                target_type="case",
                target_id=case.id,
                detail={"dataset": DATASET_NAME, "people": len(people), "records": 2 * len(people)},
                commit=False,
            )
            db.commit()
        except Exception:
            db.rollback()
            db.delete(case)  # remove the half-built case
            db.commit()
            raise

        summary = generate_candidates(db, case.id, user.id)

        links = list(db.scalars(select(CandidateLink).where(CandidateLink.case_id == case.id)))
        persons_of: dict = defaultdict(set)
        rows = db.execute(
            select(EntityMention.entity_id, DatasetRecord.truth_person_id)
            .join(Evidence, Evidence.id == EntityMention.evidence_id)
            .join(DatasetRecord, DatasetRecord.id == Evidence.dataset_record_id)
            .where(Evidence.case_id == case.id)
        ).all()
        for entity_id, person_id in rows:
            persons_of[entity_id].add(person_id)
        true_links = [link for link in links if persons_of[link.entity_a_id] & persons_of[link.entity_b_id]]
        people_found = {
            person for link in true_links for person in (persons_of[link.entity_a_id] & persons_of[link.entity_b_id])
        }

        print(f"demo case: {case.case_code} ({CASE_TITLE})")
        print(f"people: {len(people)} | evidence items: {2 * len(people)} | entities: {len(entities)}")
        print(f"pairs compared: {summary.compared_pairs} | suggestions created: {summary.created}")
        print("\nQuick check against the hidden ground truth (this is never shown in the app):")
        print(f"  suggestions that join two records of the same person: {len(true_links)} of {len(links)}")
        print(f"  people whose two records were suggested together: {len(people_found)} of {len(people)}")
        print("\nOpen the app, go to Cases, and open the demo case.")


if __name__ == "__main__":
    main()