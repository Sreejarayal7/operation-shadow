"""Evaluate matching on the DEVELOPMENT split only: exact, fuzzy name only, and the full engine."""
import json
from dataclasses import replace
from pathlib import Path

import pandas as pd

from app.nlp.normalize import normalize_value
from app.resolution.config import DEFAULT_CONFIG
from app.resolution.scorer import EntityView, compare_entities
from scripts.analyze_blocking import PASSES, candidate_pairs

PROCESSED = Path("data/processed")
OUT = Path("data/evaluation")
THRESHOLDS = [0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95]
ENGINE_DEFAULT = DEFAULT_CONFIG.thresholds["PERSON"]
EXAMPLES_SAVED = 15
EXAMPLES_PRINTED = 3


def text(value) -> str | None:
    return value if isinstance(value, str) else None


def make_view(row: dict) -> EntityView:
    given, surname = text(row["given_name"]), text(row["surname"])
    written = " ".join(part for part in (given, surname) if part)
    attributes = {}
    for column in ("date_of_birth", "postcode", "suburb"):
        value = text(row[column])
        if value is not None:
            attributes[column] = value
    return EntityView("PERSON", written, normalize_value("PERSON", written), attributes)


def metrics(predicted: set, true_pairs: set, possible: int) -> dict:
    tp = len(predicted & true_pairs)
    fp = len(predicted) - tp
    fn = len(true_pairs) - tp
    tn = possible - tp - fp - fn
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / len(true_pairs)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4),
    }


def exact_pairs(side_a: pd.DataFrame, side_b: pd.DataFrame, with_dob: bool) -> set:
    def key(row: dict):
        given, surname = text(row["given_name"]), text(row["surname"])
        if given is None or surname is None:
            return None
        name = normalize_value("PERSON", f"{given} {surname}")
        if not with_dob:
            return name
        dob = text(row["date_of_birth"])
        return None if dob is None else (name, dob)

    index: dict = {}
    for row in side_b.to_dict("records"):
        value = key(row)
        if value is not None:
            index.setdefault(value, []).append(row["record_id"])
    pairs = set()
    for row in side_a.to_dict("records"):
        value = key(row)
        if value is not None:
            pairs.update((row["record_id"], other) for other in index.get(value, []))
    return pairs


def describe(row: dict) -> str:
    parts = [text(row[column]) or "-" for column in ("given_name", "surname", "date_of_birth", "postcode", "suburb")]
    return " | ".join(parts)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    records = pd.read_csv(PROCESSED / "febrl4_records.csv", dtype=str)
    truth = pd.read_csv(PROCESSED / "febrl4_truth.csv", dtype=str)
    split = pd.read_csv(PROCESSED / "febrl4_split.csv", dtype=str)

    development_ids = set(split.loc[split["split"] == "development", "record_id"])
    development = records[records["record_id"].isin(development_ids)]
    side_a = development[development["source_file"] == "febrl4_A.csv"]
    side_b = development[development["source_file"] == "febrl4_B.csv"]
    dev_truth = truth[truth["split"] == "development"]
    true_pairs = set(zip(dev_truth["record_id_a"], dev_truth["record_id_b"]))
    test_ids = set(split.loc[split["split"] == "test", "record_id"])
    assert not (development_ids & test_ids), "development and test overlap"
    possible = len(side_a) * len(side_b)

    rows = {row["record_id"]: row for row in development.to_dict("records")}
    views = {record_id: make_view(row) for record_id, row in rows.items()}

    blocked: set = set()
    for key in PASSES.values():
        blocked |= candidate_pairs(side_a, side_b, key)
    pairs = sorted(blocked)
    print(f"development: {len(side_a)} x {len(side_b)} records, {len(true_pairs)} true pairs")
    print(f"scoring {len(pairs):,} blocked pairs with the real matching engine (this takes a minute)...\n")

    name_only = replace(DEFAULT_CONFIG, weights={**DEFAULT_CONFIG.weights, "PERSON": {"name": 1.0}})
    scores_full = {pair: compare_entities(views[pair[0]], views[pair[1]], DEFAULT_CONFIG).score for pair in pairs}
    scores_name = {pair: compare_entities(views[pair[0]], views[pair[1]], name_only).score for pair in pairs}

    results = {
        "exact full name": metrics(exact_pairs(side_a, side_b, False), true_pairs, possible),
        "exact full name + date of birth": metrics(exact_pairs(side_a, side_b, True), true_pairs, possible),
    }
    sweeps = {"fuzzy name only": scores_name, "full weighted engine": scores_full}
    sweep_results: dict[str, list[dict]] = {}
    for method, scores in sweeps.items():
        sweep_results[method] = []
        for threshold in THRESHOLDS:
            predicted = {pair for pair, score in scores.items() if score >= threshold - 1e-9}
            sweep_results[method].append({"threshold": threshold, **metrics(predicted, true_pairs, possible)})

    header = f"{'method':34} {'thr':>5} {'TP':>5} {'FP':>6} {'FN':>5} {'precision':>9} {'recall':>7} {'F1':>7}"
    print(header)
    print("-" * len(header))
    for method, item in results.items():
        print(f"{method:34} {'-':>5} {item['tp']:>5} {item['fp']:>6} {item['fn']:>5} "
              f"{item['precision']:>9.4f} {item['recall']:>7.4f} {item['f1']:>7.4f}")
    best: dict[str, dict] = {}
    for method, table in sweep_results.items():
        for item in table:
            print(f"{method:34} {item['threshold']:>5.2f} {item['tp']:>5} {item['fp']:>6} {item['fn']:>5} "
                  f"{item['precision']:>9.4f} {item['recall']:>7.4f} {item['f1']:>7.4f}")
        best[method] = max(table, key=lambda item: (item["f1"], item["threshold"]))
        print()

    print("Best F1 on the development split (the threshold is chosen here, never on the test split):")
    for method, item in best.items():
        print(f"  {method}: threshold {item['threshold']:.2f} -> precision {item['precision']}, "
              f"recall {item['recall']}, F1 {item['f1']}")
    default_row = next(item for item in sweep_results["full weighted engine"] if abs(item["threshold"] - 0.80) < 1e-9)
    print(f"  engine default (PERSON {ENGINE_DEFAULT:.2f}): precision {default_row['precision']}, "
          f"recall {default_row['recall']}, F1 {default_row['f1']}")
    print(f"  confusion matrix at the default: TP {default_row['tp']}, FP {default_row['fp']}, "
          f"FN {default_row['fn']}, TN {default_row['tn']:,}")

    # Examples of mistakes at the engine's default threshold.
    predicted = {pair for pair, score in scores_full.items() if score >= ENGINE_DEFAULT - 1e-9}
    false_positives = sorted(predicted - true_pairs, key=lambda pair: -scores_full[pair])
    false_negatives = sorted(true_pairs - predicted, key=lambda pair: scores_full.get(pair, -1.0))

    def example(pair: tuple[str, str]) -> dict:
        return {
            "score": round(scores_full[pair], 4) if pair in scores_full else None,
            "blocked": pair in blocked,
            "a": describe(rows[pair[0]]),
            "b": describe(rows[pair[1]]),
        }

    examples = {
        "false_positives": [example(pair) for pair in false_positives[:EXAMPLES_SAVED]],
        "false_negatives": [example(pair) for pair in false_negatives[:EXAMPLES_SAVED]],
    }
    print("\nFields: given name | surname | date of birth | postcode | suburb")
    for label in ("false_positives", "false_negatives"):
        print(f"\nExamples of {label.replace('_', ' ')} at the default threshold (showing {EXAMPLES_PRINTED}):")
        for item in examples[label][:EXAMPLES_PRINTED]:
            shown = "not scored (not blocked)" if item["score"] is None else f"score {item['score']:.2f}"
            print(f"  {shown}\n    A: {item['a']}\n    B: {item['b']}")

    report = {
        "split": "development",
        "records_per_file": len(side_a),
        "true_pairs": len(true_pairs),
        "possible_pairs": possible,
        "blocked_pairs": len(pairs),
        "blocking_passes": list(PASSES),
        "engine_config_version": DEFAULT_CONFIG.version,
        "engine_default_threshold": ENGINE_DEFAULT,
        "exact": results,
        "sweeps": sweep_results,
        "best_by_f1": best,
        "examples": examples,
        "notes": [
            "Each pair is scored on its own (not a one-to-one assignment).",
            "True pairs that blocking did not produce count as false negatives.",
            "soc_sec_id is not used.",
            "Febrl4 is synthetic, so these numbers describe a benchmark, not real casework.",
        ],
    }
    (OUT / "febrl4_development_eval.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\nSaved", (OUT / "febrl4_development_eval.json").resolve())


if __name__ == "__main__":
    main()