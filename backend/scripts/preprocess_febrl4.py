"""Preprocess the raw Febrl4 files. Reads data/raw and writes data/processed.
The raw files are never changed."""
import json
import re
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

RAW = Path("data/raw")
OUT = Path("data/processed")
SEED = 42
DEVELOPMENT_FRACTION = 0.30
COLUMNS = [
    "given_name", "surname", "street_number", "address_1", "address_2",
    "suburb", "postcode", "state", "date_of_birth", "soc_sec_id",
]
# soc_sec_id is left out of the processed records: it is not used for matching.
KEPT = [column for column in COLUMNS if column != "soc_sec_id"]


def read_raw(name: str, index: str | None) -> pd.DataFrame:
    # Everything is read as text, so nothing such as a postcode loses a leading zero.
    return pd.read_csv(RAW / name, dtype=str, keep_default_na=False, na_values=[""], index_col=index)


def clean_cells(values: list) -> list:
    """Trim, collapse repeated spaces, and turn empty cells into None."""
    cleaned = []
    for value in values:
        if isinstance(value, str):
            cleaned.append(re.sub(r"\s+", " ", value).strip() or None)
        else:
            cleaned.append(None)
    return cleaned


def parse_dob(value: str | None) -> tuple[str | None, str]:
    if value is None:
        return None, "missing"
    if re.fullmatch(r"\d{8}", value):
        try:
            return date(int(value[:4]), int(value[4:6]), int(value[6:])).isoformat(), "valid"
        except ValueError:
            pass
    return None, "invalid"


def postcode_status(value: str | None) -> str:
    if value is None:
        return "missing"
    return "valid" if re.fullmatch(r"\d{4}", value) else "invalid"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)

    raw = {"A": read_raw("febrl4_A.csv", "rec_id"), "B": read_raw("febrl4_B.csv", "rec_id")}
    links = read_raw("febrl4_links.csv", None)

    # 1. The true links must be one-to-one and point at real records.
    problems = {
        "links_not_found_in_A": int((~links["rec_id_a"].isin(raw["A"].index)).sum()),
        "links_not_found_in_B": int((~links["rec_id_b"].isin(raw["B"].index)).sum()),
        "A_records_used_twice": int(links["rec_id_a"].duplicated().sum()),
        "B_records_used_twice": int(links["rec_id_b"].duplicated().sum()),
        "ids_shared_between_files": len(set(raw["A"].index) & set(raw["B"].index)),
    }
    if any(problems.values()):
        print("The true links are not clean:", problems)
        raise SystemExit(1)

    # 2. Clean each file.
    cleaned: dict[str, pd.DataFrame] = {}
    quality: dict[str, dict] = {}
    for label, frame_raw in raw.items():
        frame = pd.DataFrame(index=frame_raw.index)
        cells_changed = {}
        for column in COLUMNS:
            before = frame_raw[column].tolist()
            after = clean_cells(before)
            cells_changed[column] = sum(1 for old, new in zip(before, after) if isinstance(old, str) and old != new)
            frame[column] = pd.Series(after, index=frame_raw.index, dtype=object)

        parsed = [parse_dob(value) for value in frame["date_of_birth"]]
        frame["date_of_birth_raw"] = frame["date_of_birth"]
        frame["date_of_birth"] = pd.Series([iso for iso, _ in parsed], index=frame.index, dtype=object)
        frame["dob_status"] = [status for _, status in parsed]
        frame["postcode_status"] = [postcode_status(value) for value in frame["postcode"]]
        cleaned[label] = frame

        years = [int(value[:4]) for value in frame["date_of_birth"] if isinstance(value, str)]
        text_columns = [column for column in COLUMNS if column != "soc_sec_id"]
        quality[label] = {
            "records": len(frame),
            "missing": {column: int(frame[column].isna().sum()) for column in COLUMNS if column != "date_of_birth"}
            | {"date_of_birth": int((frame["dob_status"] == "missing").sum())},
            "cells_changed_by_cleaning": cells_changed,
            "dob_invalid": int((frame["dob_status"] == "invalid").sum()),
            "postcode_invalid": int((frame["postcode_status"] == "invalid").sum()),
            "valid_birth_years": {"min": min(years), "max": max(years)} if years else None,
            "exact_duplicate_rows": int(frame.duplicated(subset=text_columns, keep="first").sum()),
            "no_given_name_and_no_surname": int((frame["given_name"].isna() & frame["surname"].isna()).sum()),
            "soc_sec_id_distinct": int(frame["soc_sec_id"].nunique()),
        }

    # 3. How noisy are the true pairs? (How often does each field agree?)
    a_rows = cleaned["A"].loc[links["rec_id_a"].tolist()].reset_index(drop=True)
    b_rows = cleaned["B"].loc[links["rec_id_b"].tolist()].reset_index(drop=True)
    agreement = {}
    for column in COLUMNS:
        both = a_rows[column].notna() & b_rows[column].notna()
        same = both & (a_rows[column].str.lower() == b_rows[column].str.lower())
        agreement[column] = {
            "both_present": int(both.sum()),
            "identical": int(same.sum()),
            "identical_share": round(float(same.sum()) / float(both.sum()), 4) if both.sum() else None,
        }

    # 4. Neutral, shuffled record ids. The source ids give the answer away, so they are kept
    #    only in a separate file for traceability.
    combined = pd.concat(
        [cleaned["A"].assign(source_file="febrl4_A.csv"), cleaned["B"].assign(source_file="febrl4_B.csv")]
    )
    combined.index.name = "source_rec_id"
    combined = combined.reset_index()
    combined = combined.iloc[rng.permutation(len(combined))].reset_index(drop=True)
    combined.insert(0, "record_id", [f"R{number:05d}" for number in range(1, len(combined) + 1)])

    records_columns = ["record_id", "source_file", *KEPT, "date_of_birth_raw", "dob_status", "postcode_status"]
    combined[records_columns].to_csv(OUT / "febrl4_records.csv", index=False)
    combined[["record_id", "source_file", "source_rec_id"]].to_csv(OUT / "febrl4_id_map.csv", index=False)

    # 5. The ground truth, with neutral ids, and a split by person (both records of a person
    #    always land in the same split, so nothing leaks between development and test).
    new_id = dict(zip(combined["source_rec_id"], combined["record_id"]))
    truth = pd.DataFrame(
        {"record_id_a": links["rec_id_a"].map(new_id), "record_id_b": links["rec_id_b"].map(new_id)}
    )
    truth = truth.iloc[rng.permutation(len(truth))].reset_index(drop=True)
    truth.insert(0, "person_id", [f"P{number:05d}" for number in range(1, len(truth) + 1)])
    development_people = round(len(truth) * DEVELOPMENT_FRACTION)
    truth["split"] = ["development"] * development_people + ["test"] * (len(truth) - development_people)
    truth.to_csv(OUT / "febrl4_truth.csv", index=False)
    pd.concat(
        [
            truth[["record_id_a", "split"]].rename(columns={"record_id_a": "record_id"}),
            truth[["record_id_b", "split"]].rename(columns={"record_id_b": "record_id"}),
        ]
    ).to_csv(OUT / "febrl4_split.csv", index=False)

    # 6. The report.
    report = {
        "dataset": "Febrl4 (loaded with the recordlinkage package)",
        "seed": SEED,
        "development_fraction": DEVELOPMENT_FRACTION,
        "records_written": len(combined),
        "true_pairs": len(truth),
        "possible_pairs_A_x_B": len(raw["A"]) * len(raw["B"]),
        "split_people": truth["split"].value_counts().to_dict(),
        "link_checks": problems,
        "files": quality,
        "true_pair_field_agreement": agreement,
        "note": "soc_sec_id is excluded from the processed records and from matching.",
    }
    (OUT / "febrl4_quality_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("records written:", report["records_written"], "| true pairs:", report["true_pairs"])
    print("split (people):", report["split_people"])
    for label in ("A", "B"):
        item = quality[label]
        print(
            f"file {label}: dob invalid {item['dob_invalid']}, postcode invalid {item['postcode_invalid']}, "
            f"exact duplicate rows {item['exact_duplicate_rows']}, no name at all {item['no_given_name_and_no_surname']}"
        )
    print("\nShare of true pairs where a field is identical (when present on both):")
    for column, item in agreement.items():
        print(f"  {column:14} {item['identical_share']}")
    print("\nFiles in", OUT.resolve())
    for path in sorted(OUT.iterdir()):
        print(" ", path.name)


if __name__ == "__main__":
    main()