"""One-time evaluation on the TEST split, with settings frozen on the development split.
Refuses to run twice unless --rerun is given, so the test numbers cannot be tuned by repetition."""
import json
import sys
from dataclasses import replace
from pathlib import Path

import pandas as pd

from app.resolution.config import DEFAULT_CONFIG
from app.resolution.scorer import compare_entities
from scripts.analyze_blocking import PASSES, candidate_pairs
from scripts.evaluate_febrl4_dev import describe, exact_pairs, make_view, metrics

PROCESSED = Path("data/processed")
OUT = Path("data/evaluation")
REPORT = OUT / "febrl4_test_eval.json"

# Frozen before looking at the test split.
FROZEN = {
    "full weighted engine @ 0.80 (app default)": ("full", 0.80),
    "full weighted engine @ 0.65 (best F1 on development)": ("full", 0.65),
    "fuzzy name only @ 0.85 (best F1 on development)": ("name", 0.85),
}
CURVE = [0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95]
EXAMPLES_SAVED = 20


def main() -> None:
    if REPORT.exists() and "--rerun" not in sys.argv:
        print(f"{REPORT.name} already exists. The test split is used once.")
        print("Run again with --rerun only if the data or the code changed, and say so in the report.")
        raise SystemExit(1)
    OUT.mkdir(parents=True, exist_ok=True)

    records = pd.read_csv(PROCESSED / "febrl4_records.csv", dtype=str)
    truth = pd.read_csv(PROCESSED / "febrl4_truth.csv", dtype=str)
    split = pd.read_csv(PROCESSED / "febrl4_split.csv", dtype=str)

    test_ids = set(split.loc[split["split"] == "test", "record_id"])
    development_ids = set(split.loc[split["split"] == "development", "record_id"])
    assert not (test_ids & development_ids), "development and test overlap"
    test = records[records["record_id"].isin(test_ids)]
    side_a = test[test["source_file"] == "febrl4_A.csv"]
    side_b = test[test["source_file"] == "febrl4_B.csv"]
    test_truth = truth[truth["split"] == "test"]
    true_pairs = set(zip(test_truth["record_id_a"], test_truth["record_id_b"]))
    assert len(side_a) == len(side_b) == len(true_pairs), "the test split is not one-to-one"
    possible = len(side_a) * len(side_b)

    rows = {row["record_id"]: row for row in test.to_dict("records")}
    views = {record_id: make_view(row) for record_id, row in rows.items()}

    blocked: set = set()
    for key in PASSES.values():
        blocked |= candidate_pairs(side_a, side_b, key)
    pairs = sorted(blocked)
    found_by_blocking = len(blocked & true_pairs)
    print(f"test: {len(side_a)} x {len(side_b)} records, {len(true_pairs)} true pairs, {possible:,} possible pairs")
    print(f"blocking: {len(pairs):,} pairs, true pairs found {found_by_blocking} of {len(true_pairs)} "
          f"({found_by_blocking / len(true_pairs):.4f}), reduction {1 - len(pairs) / possible:.4f}")
    print("scoring with the real matching engine (this takes several minutes)...\n")

    name_only = replace(DEFAULT_CONFIG, weights={**DEFAULT_CONFIG.weights, "PERSON": {"name": 1.0}})
    scores = {
        "full": {pair: compare_entities(views[pair[0]], views[pair[1]], DEFAULT_CONFIG).score for pair in pairs},
        "name": {pair: compare_entities(views[pair[0]], views[pair[1]], name_only).score for pair in pairs},
    }

    def predicted(kind: str, threshold: float) -> set:
        return {pair for pair, score in scores[kind].items() if score >= threshold - 1e-9}

    exact = {
        "exact full name": metrics(exact_pairs(side_a, side_b, False), true_pairs, possible),
        "exact full name + date of birth": metrics(exact_pairs(side_a, side_b, True), true_pairs, possible),
    }
    frozen = {name: {"threshold": threshold, **metrics(predicted(kind, threshold), true_pairs, possible)}
              for name, (kind, threshold) in FROZEN.items()}
    curve = {
        label: [{"threshold": threshold, **metrics(predicted(kind, threshold), true_pairs, possible)}
                for threshold in CURVE]
        for label, kind in (("full weighted engine", "full"), ("fuzzy name only", "name"))
    }

    header = f"{'method':56} {'TP':>5} {'FP':>5} {'FN':>5} {'precision':>9} {'recall':>7} {'F1':>7}"
    print("Results on the TEST split (settings frozen on the development split):")
    print(header)
    print("-" * len(header))
    for name, item in exact.items():
        print(f"{name:56} {item['tp']:>5} {item['fp']:>5} {item['fn']:>5} "
              f"{item['precision']:>9.4f} {item['recall']:>7.4f} {item['f1']:>7.4f}")
    for name, item in frozen.items():
        print(f"{name:56} {item['tp']:>5} {item['fp']:>5} {item['fn']:>5} "
              f"{item['precision']:>9.4f} {item['recall']:>7.4f} {item['f1']:>7.4f}")
    default = frozen["full weighted engine @ 0.80 (app default)"]
    print(f"\nConfusion matrix, engine at 0.80: TP {default['tp']}, FP {default['fp']}, "
          f"FN {default['fn']}, TN {default['tn']:,}")
    chosen = frozen["full weighted engine @ 0.65 (best F1 on development)"]
    print(f"Confusion matrix, engine at 0.65: TP {chosen['tp']}, FP {chosen['fp']}, "
          f"FN {chosen['fn']}, TN {chosen['tn']:,}")

    final = predicted("full", 0.65)
    false_positives = sorted(final - true_pairs, key=lambda pair: -scores["full"][pair])
    false_negatives = sorted(true_pairs - final, key=lambda pair: scores["full"].get(pair, -1.0))

    def example(pair: tuple[str, str]) -> dict:
        return {
            "score": round(scores["full"][pair], 4) if pair in scores["full"] else None,
            "blocked": pair in blocked,
            "a": describe(rows[pair[0]]),
            "b": describe(rows[pair[1]]),
        }

    missed_by_blocking = [pair for pair in false_negatives if pair not in blocked]
    print(f"\nMisses at 0.65: {len(false_negatives)} "
          f"(of which {len(missed_by_blocking)} were never compared because of blocking)")

    report = {
        "split": "test",
        "records_per_file": len(side_a),
        "true_pairs": len(true_pairs),
        "possible_pairs": possible,
        "blocked_pairs": len(pairs),
        "blocking_pair_completeness": round(found_by_blocking / len(true_pairs), 4),
        "blocking_passes": list(PASSES),
        "frozen_before_testing": {name: {"method": kind, "threshold": threshold} for name, (kind, threshold) in FROZEN.items()},
        "exact": exact,
        "frozen_results": frozen,
        "curve_descriptive_only": curve,
        "examples_at_0.65": {
            "false_positives": [example(pair) for pair in false_positives[:EXAMPLES_SAVED]],
            "false_negatives": [example(pair) for pair in false_negatives[:EXAMPLES_SAVED]],
        },
        "false_negatives_not_blocked_at_0.65": len(missed_by_blocking),
        "engine_config_version": DEFAULT_CONFIG.version,
        "notes": [
            "Settings were chosen on the development split only; the test split was scored once.",
            "The curve is for charts and was not used to choose anything.",
            "Each pair is scored on its own (no one-to-one assignment).",
            "True pairs that blocking did not produce count as false negatives.",
            "soc_sec_id is not used.",
            "Febrl4 is synthetic, so these numbers describe a benchmark, not real casework.",
        ],
    }
    REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\nSaved", REPORT.resolve())


if __name__ == "__main__":
    main()