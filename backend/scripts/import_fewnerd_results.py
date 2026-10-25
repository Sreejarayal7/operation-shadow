"""Store the Few-NERD NER evaluation results in the database, with the result file's SHA-256.
No sentences are imported. Safe to run again: results already stored are skipped."""
import hashlib
import json
import uuid
from pathlib import Path

from sqlalchemy import func, inspect, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.db.session import SessionLocal, engine
from app.models.dataset import Dataset, EvaluationRun

REPORT = Path("data/evaluation/fewnerd_test_eval.json")
DATASET_NAME = "Few-NERD (supervised)"
TYPES = ["PERSON", "LOCATION", "ORG"]


def main() -> None:
    if not inspect(engine).has_table("evaluation_runs"):
        print("The dataset tables do not exist yet. Run 'alembic upgrade head' first.")
        raise SystemExit(1)
    if not REPORT.exists():
        print(f"{REPORT} was not found. Run: python -m scripts.evaluate_fewnerd")
        raise SystemExit(1)

    data = REPORT.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    report = json.loads(data)
    if report.get("is_sample"):
        print("This result file is from a sample run (--limit). Run the full evaluation first.")
        raise SystemExit(1)
    model = f"{report['model']['name']} {report['model']['version']}"

    with SessionLocal() as db:
        dataset = db.scalar(select(Dataset).where(Dataset.name == DATASET_NAME))
        if dataset is None:
            dataset = Dataset(
                name=DATASET_NAME,
                description=(
                    "Few-NERD: Wikipedia sentences with human-labelled entities. The supervised test split "
                    f"({report['sentences_evaluated']:,} sentences) is used to measure how well the pretrained "
                    "spaCy model finds people, places and organisations. Only the results are stored here; the "
                    "sentences stay in data/raw and are not imported into the database."
                ),
                source_name="Few-NERD (supervised), via Hugging Face DFKI-SLT/few-nerd",
                source_url="https://huggingface.co/datasets/DFKI-SLT/few-nerd",
                license_note=(
                    "CC BY-SA 4.0 according to the dataset's repository when this project was set up. Confirm it "
                    "on the dataset page before redistributing anything. The data is not committed to Git."
                ),
                is_synthetic=False,
            )
            db.add(dataset)
            db.commit()

        entries: list[dict] = []

        def add(method: str, entity_type: str, mapping: str, item: dict) -> None:
            entries.append(
                {
                    "id": uuid.uuid4(),
                    "dataset_id": dataset.id,
                    "split": "test",
                    "method": method,
                    "threshold": None,
                    "metrics": item,
                    "result_file": REPORT.name,
                    "result_sha256": sha,
                    "details": {
                        "kind": "ner",
                        "mapping": mapping,
                        "label_mapping": report["mappings"][mapping],
                        "entity_type": entity_type,
                        "model": model,
                        "sentences": report["sentences_evaluated"],
                        "span_match": "exact",
                    },
                }
            )

        for mapping, result in report["results"].items():
            for name in TYPES:
                add(f"{model}: {name} ({mapping} mapping)", name, mapping, result["per_type"][name])
            add(f"{model}: all three types, micro-average ({mapping} mapping)", "ALL", mapping, result["overall_micro"])

        result = db.execute(
            pg_insert(EvaluationRun).values(entries).on_conflict_do_nothing(constraint="uq_evaluation_runs_result")
        )
        db.commit()
        inserted = result.rowcount or 0

        stored = db.scalar(select(func.count()).select_from(EvaluationRun).where(EvaluationRun.dataset_id == dataset.id))
        print(f"dataset: {DATASET_NAME} ({dataset.id})")
        print(f"result file: {REPORT.name}  sha256 {sha[:16]}...")
        print(f"rows prepared: {len(entries)} | inserted now: {inserted} | stored in total: {stored}")
        print("\nRun it again at any time: nothing is duplicated.")


if __name__ == "__main__":
    main()