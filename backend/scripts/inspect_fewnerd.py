"""Download Few-NERD (supervised) and save a raw copy. Prints what it finds; changes nothing else."""
import json
from pathlib import Path

from datasets import load_dataset

REPO = "DFKI-SLT/few-nerd"
CONFIG = "supervised"
OUT = Path("data/raw/fewnerd")


def load():
    try:
        return load_dataset(REPO, CONFIG), "default"
    except Exception as error:
        print("The normal load failed:", type(error).__name__, str(error)[:300])
        print("Trying the converted copy (refs/convert/parquet)...\n")
    return load_dataset(REPO, CONFIG, revision="refs/convert/parquet"), "refs/convert/parquet"


def label_names(dataset, column: str) -> list[str] | None:
    try:
        return list(dataset["train"].features[column].feature.names)
    except Exception:
        return None


def main() -> None:
    dataset, source = load()
    print(f"loaded from: {source}")
    print("splits:", {name: len(split) for name, split in dataset.items()})
    print("columns:", dataset["train"].column_names)

    coarse = label_names(dataset, "ner_tags")
    fine = label_names(dataset, "fine_ner_tags")
    print("\ncoarse labels:", coarse)
    print("fine labels:", len(fine) if fine else None, "of them; first 12:", fine[:12] if fine else None)

    OUT.mkdir(parents=True, exist_ok=True)
    for name, split in dataset.items():
        with (OUT / f"{name}.jsonl").open("w", encoding="utf-8") as handle:
            for row in split:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    (OUT / "labels.json").write_text(
        json.dumps({"coarse": coarse, "fine": fine, "loaded_from": source}, indent=2), encoding="utf-8"
    )

    row = dataset["test"][0]
    print("\nfirst test sentence:", " ".join(row["tokens"]))
    if coarse:
        print("its labels:", [coarse[tag] for tag in row["ner_tags"]])

    try:
        from huggingface_hub import HfApi

        info = HfApi().dataset_info(REPO)
        card = info.card_data
        print("\nlicence on the dataset page:", getattr(card, "license", None) if card else None)
    except Exception as error:
        print("\nlicence: could not be read automatically:", type(error).__name__)

    print("\nSaved a raw copy to", OUT.resolve())


if __name__ == "__main__":
    main()
    