"""Import the processed Febrl4 records and the real evaluation results into the database.
Safe to run again: rows that are already there are skipped."""
import hashlib
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from sqlalchemy import func, inspect, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.db.session import SessionLocal, engine
from app.models.dataset import Dataset, DatasetRecord, EvaluationRun, ImportRun

RAW = Path("data/raw")
PROCESSED = Path("data/processed")
EVALUATION = Path("data/evaluation")

DATASET_NAME = "Febrl4"
BATCH = 1000
MAX_ERRORS_KEPT = 20
CLEAN_COLUMNS = [
    "given_name", "surname", "street_number", "address_1", "address_2", "suburb",
    "postcode", "state", "date_of_birth", "date_of_birth_raw", "dob_status", "postcode_status",
]


def read(path: Path) -> pd.DataFrame:
    # Everything is read as text. Empty cells become missing values.
    return pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""])


def clean(value):
    return value if isinstance(value, str) else None


def build_record_rows(dataset_id: uuid.UUID) -> tuple[list[dict], list[dict]]:
    records = read(PROCESSED / "febrl4_records.csv")
    id_map = read(PROCESSED / "febrl4_id_map.csv").set_index("record_id")["source_rec_id"]
    split = read(PROCESSED / "febrl4_split.csv").set_index("record_id")["split"]
    truth = read(PROCESSED / "febrl4_truth.csv")
    raw_rows = {
        name: read(RAW / name).set_index("rec_id").to_dict("index")
        for name in ("febrl4_A.csv", "febrl4_B.csv")
    }

    person_of: dict[str, str] = {}
    for row in truth.to_dict("records"):
        person_of[row["record_id_a"]] = row["person_id"]
        person_of[row["record_id_b"]] = row["person_id"]

    rows: list[dict] = []
    failed: list[dict] = []
    for row in records.to_dict("records"):
        key = row["record_id"]
        try:
            source_id = id_map[key]
            raw_row = raw_rows[row["source_file"]][source_id]
            rows.append(
                {
                    "id": uuid.uuid4(),
                    "dataset_id": dataset_id,
                    "record_key": key,
                    "source_file": row["source_file"],
                    "source_record_id": source_id,
                    "split": split[key],
                    "truth_person_id": person_of.get(key),
                    "raw_payload": {name: clean(value) for name, value in raw_row.items()},
                    "payload": {name: clean(row.get(name)) for name in CLEAN_COLUMNS},
                }
            )
        except KeyError as error:
            failed.append({"record": key, "error": f"missing value for {error}"})
    return rows, failed


def evaluation_rows(dataset_id: uuid.UUID, split_name: str, path: Path) -> list[dict]:
    report = json.loads(path.read_text(encoding="utf-8"))
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    entries: list[dict] = []

    def add(method: str, item: dict, kind: str, descriptive: bool = False) -> None:
        entries.append(
            {
                "id": uuid.uuid4(),
                "dataset_id": dataset_id,
                "split": split_name,
                "method": method,
                "threshold": item.get("threshold"),
                "metrics": {key: value for key, value in item.items() if key != "threshold"},
                "result_file": path.name,
                "result_sha256": sha,
                "details": {
                    "kind": kind,
                    "descriptive_only": descriptive,
                    "engine_config_version": report.get("engine_config_version"),
                },
            }
        )

    for name, item in report["exact"].items():
        add(name, item, "exact")
    if split_name == "development":
        for method, table in report["sweeps"].items():
            for item in table:
                add(f"{method} @ {item['threshold']:.2f}", item, "sweep")
    else:
        for name, item in report["frozen_results"].items():
            add(name, item, "frozen")
        for label, table in report["curve_descriptive_only"].items():
            for item in table:
                add(f"{label} @ {item['threshold']:.2f}", item, "curve", descriptive=True)
    return entries


def main() -> None:
    if not inspect(engine).has_table("dataset_records"):
        print("The dataset tables do not exist yet. Run 'alembic upgrade head' first.")
        raise SystemExit(1)

    with SessionLocal() as db:
        dataset = db.scalar(select(Dataset).where(Dataset.name == DATASET_NAME))
        if dataset is None:
            dataset = Dataset(
                name=DATASET_NAME,
                description=(
                    "Febrl4: two files of 5,000 synthetic person records each, where every record in "
                    "file A has exactly one noisy duplicate in file B. Used for evaluating matching."
                ),
                source_name="Febrl (via the Python recordlinkage package)",
                source_url="https://recordlinkage.readthedocs.io/en/latest/ref-datasets.html",
                license_note=(
                    "Licence not verified yet; confirm it before publishing the data. The records are "
                    "synthetic and describe no real people. The original files are not committed to Git."
                ),
                is_synthetic=True,
            )
            db.add(dataset)
            db.commit()
        dataset_id = dataset.id

        run = ImportRun(dataset_id=dataset_id, status="running")
        db.add(run)
        db.commit()

        try:
            rows, failed = build_record_rows(dataset_id)
            total = len(rows) + len(failed)
            inserted = 0
            for start in range(0, len(rows), BATCH):
                batch = rows[start : start + BATCH]
                result = db.execute(
                    pg_insert(DatasetRecord)
                    .values(batch)
                    .on_conflict_do_nothing(constraint="uq_dataset_records_key")
                )
                inserted += result.rowcount or 0
                db.commit()

            evaluation_inserted = 0
            evaluation_files = {}
            for split_name, file_name in (
                ("development", "febrl4_development_eval.json"),
                ("test", "febrl4_test_eval.json"),
            ):
                path = EVALUATION / file_name
                if not path.exists():
                    evaluation_files[file_name] = "not found, skipped"
                    continue
                entries = evaluation_rows(dataset_id, split_name, path)
                result = db.execute(
                    pg_insert(EvaluationRun)
                    .values(entries)
                    .on_conflict_do_nothing(constraint="uq_evaluation_runs_result")
                )
                evaluation_inserted += result.rowcount or 0
                evaluation_files[file_name] = f"{len(entries)} rows read"
            db.commit()

            run.status = "completed"
            run.total_records = total
            run.imported_records = inserted
            run.failed_records = len(failed)
            run.errors = failed[:MAX_ERRORS_KEPT]
            run.details = {
                "already_present": len(rows) - inserted,
                "evaluation_rows_inserted": evaluation_inserted,
                "evaluation_files": evaluation_files,
            }
            run.finished_at = datetime.now(timezone.utc)
            db.commit()
        except Exception as error:
            db.rollback()
            run = db.get(ImportRun, run.id)
            run.status = "failed"
            run.errors = [{"error": type(error).__name__}]
            run.finished_at = datetime.now(timezone.utc)
            db.commit()
            print("Import failed:", type(error).__name__, error)
            raise SystemExit(1)

        print(f"dataset: {DATASET_NAME} ({dataset_id})")
        print(f"records: read {total}, inserted {inserted}, already present {len(rows) - inserted}, failed {len(failed)}")
        for item in failed[:5]:
            print("  failed:", item)
        print(f"evaluation rows inserted: {evaluation_inserted} {evaluation_files}")

        condition = DatasetRecord.dataset_id == dataset_id
        print("\nrecords by file and split:")
        counts = db.execute(
            select(DatasetRecord.source_file, DatasetRecord.split, func.count())
            .where(condition)
            .group_by(DatasetRecord.source_file, DatasetRecord.split)
            .order_by(DatasetRecord.source_file, DatasetRecord.split)
        ).all()
        for source_file, split_name, count in counts:
            print(f"  {source_file:14} {split_name:12} {count}")

        odd_people = db.execute(
            select(DatasetRecord.truth_person_id)
            .where(condition)
            .group_by(DatasetRecord.truth_person_id)
            .having(func.count() != 2)
        ).all()
        no_person = db.scalar(select(func.count()).where(condition, DatasetRecord.truth_person_id.is_(None))) or 0
        print(f"\npeople without exactly 2 records: {len(odd_people)}")
        print(f"records without a person id: {no_person}")
        print("\nImport finished. Run it again at any time: nothing is duplicated.")


if __name__ == "__main__":
    main()