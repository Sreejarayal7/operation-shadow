"""How well do simple blocking passes find the true pairs? DEVELOPMENT split only."""
import json
from pathlib import Path

import pandas as pd

PROCESSED = Path("data/processed")
OUT = Path("data/evaluation")


def text(value) -> str | None:
    return value if isinstance(value, str) else None


def prefix(value, length: int) -> str | None:
    value = text(value)
    return value.lower()[:length] if value is not None and len(value) >= length else None


PASSES = {
    "same date of birth": lambda row: text(row["date_of_birth"]),
    "same postcode": lambda row: text(row["postcode"]),
    "same first 3 letters of surname": lambda row: prefix(row["surname"], 3),
    "same first 3 letters of given name": lambda row: prefix(row["given_name"], 3),
}


def candidate_pairs(side_a: pd.DataFrame, side_b: pd.DataFrame, key) -> set[tuple[str, str]]:
    index: dict[str, list[str]] = {}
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


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    records = pd.read_csv(PROCESSED / "febrl4_records.csv", dtype=str)
    truth = pd.read_csv(PROCESSED / "febrl4_truth.csv", dtype=str)
    split = pd.read_csv(PROCESSED / "febrl4_split.csv", dtype=str)

    development_ids = set(split.loc[split["split"] == "development", "record_id"])
    development = records[records["record_id"].isin(development_ids)]
    side_a = development[development["source_file"] == "febrl4_A.csv"]
    side_b = development[development["source_file"] == "febrl4_B.csv"]
    true_pairs = set(
        zip(
            truth.loc[truth["split"] == "development", "record_id_a"],
            truth.loc[truth["split"] == "development", "record_id_b"],
        )
    )
    assert len(side_a) == len(side_b) == len(true_pairs), "the development split is not one-to-one"

    possible = len(side_a) * len(side_b)
    print(f"development split: {len(side_a)} records in A, {len(side_b)} in B, {len(true_pairs)} true pairs")
    print(f"possible pairs: {possible:,}\n")

    results = {}
    union: set[tuple[str, str]] = set()
    for name, key in PASSES.items():
        pairs = candidate_pairs(side_a, side_b, key)
        union |= pairs
        results[name] = {
            "pairs": len(pairs),
            "true_pairs_found": len(pairs & true_pairs),
            "pair_completeness": round(len(pairs & true_pairs) / len(true_pairs), 4),
            "reduction_ratio": round(1 - len(pairs) / possible, 4),
        }
        item = results[name]
        print(
            f"{name:38} pairs {item['pairs']:>9,}  "
            f"completeness {item['pair_completeness']:.4f}  reduction {item['reduction_ratio']:.4f}"
        )

    missed = true_pairs - union
    by_id = development.set_index("record_id")
    reasons = {"date of birth missing or invalid on either side": 0,
               "given name missing on either side": 0,
               "surname missing on either side": 0}
    for first, second in missed:
        rows = (by_id.loc[first], by_id.loc[second])
        reasons["date of birth missing or invalid on either side"] += int(any(text(r["date_of_birth"]) is None for r in rows))
        reasons["given name missing on either side"] += int(any(text(r["given_name"]) is None for r in rows))
        reasons["surname missing on either side"] += int(any(text(r["surname"]) is None for r in rows))

    combined = {
        "pairs": len(union),
        "pairs_per_record_in_A": round(len(union) / len(side_a), 1),
        "true_pairs_found": len(union & true_pairs),
        "true_pairs_missed": len(missed),
        "pair_completeness": round(len(union & true_pairs) / len(true_pairs), 4),
        "reduction_ratio": round(1 - len(union) / possible, 4),
        "missed_pairs_with_a_missing_field": reasons,
    }
    print("\nAll four passes together:")
    for key, value in combined.items():
        print(f"  {key}: {value}")

    report = {
        "split": "development",
        "passes": list(PASSES),
        "possible_pairs": possible,
        "true_pairs": len(true_pairs),
        "each_pass": results,
        "combined": combined,
    }
    (OUT / "blocking_development.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\nSaved", (OUT / "blocking_development.json").resolve())


if __name__ == "__main__":
    main()