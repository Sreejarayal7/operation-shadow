"""Measure the app's spaCy extractor (people, places, organisations) on Few-NERD test sentences.
Reads data/raw/fewnerd only. The model is pretrained; nothing is trained or tuned here.
Usage: python -m scripts.evaluate_fewnerd [--limit N]"""
import argparse
import json
from collections import Counter
from pathlib import Path

import spacy

from app.nlp.spacy_extractor import MODEL_NAME, find_spacy_mentions, get_nlp

RAW = Path("data/raw/fewnerd")
OUT = Path("data/evaluation")
TYPES = ["PERSON", "LOCATION", "ORG"]
EXAMPLES_SAVED = 15
EXAMPLES_PRINTED = 2

# Few-NERD coarse label -> our type. Labels not listed are kinds of entity we do not extract.
MAPPINGS = {
    "strict": {"person": "PERSON", "location": "LOCATION", "organization": "ORG"},
    "broad": {"person": "PERSON", "location": "LOCATION", "building": "LOCATION", "organization": "ORG"},
}


def gold_spans(tags: list[int], names: list[str]) -> list[tuple[int, int, str]]:
    """Maximal runs of the same non-'O' label, as (start, end, label) over token positions."""
    spans: list[tuple[int, int, str]] = []
    sentinel = names.index("O")
    start, current = 0, None
    for index, tag in enumerate(list(tags) + [sentinel]):
        label = names[tag]
        if label != current:
            if current not in (None, "O"):
                spans.append((start, index, current))
            start, current = index, label
    return spans


def token_offsets(tokens: list[str]) -> tuple[str, list[tuple[int, int]]]:
    text = ""
    offsets: list[tuple[int, int]] = []
    for token in tokens:
        if text:
            text += " "
        start = len(text)
        text += token
        offsets.append((start, len(text)))
    return text, offsets


def to_token_span(offsets: list[tuple[int, int]], start_char: int, end_char: int) -> tuple[int, int] | None:
    first = last = None
    for index, (begin, end) in enumerate(offsets):
        if end > start_char and begin < end_char:
            if first is None:
                first = index
            last = index
    return None if first is None or last is None else (first, last + 1)


def rates(tp: int, fp: int, fn: int) -> dict:
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4)}


def evaluate(sentences: list[dict], mapping: dict[str, str]) -> dict:
    counts = {name: Counter() for name in TYPES}
    examples = {name: {"false_positives": [], "false_negatives": []} for name in TYPES}

    for sentence in sentences:
        tokens = sentence["tokens"]
        gold = {(start, end): label for start, end, label in sentence["gold"]}
        predicted = {span: our_type for span, our_type in sentence["preds"]}

        for span, our_type in sentence["preds"]:
            label = gold.get(span)
            if label is not None and mapping.get(label) == our_type:
                counts[our_type]["tp"] += 1
                continue
            counts[our_type]["fp"] += 1
            if label is not None:
                counts[our_type]["fp_exact_span_other_label"] += 1
            if len(examples[our_type]["false_positives"]) < EXAMPLES_SAVED:
                examples[our_type]["false_positives"].append(
                    {"text": " ".join(tokens[span[0] : span[1]]), "gold_label_at_same_span": label,
                     "sentence": " ".join(tokens)[:200]}
                )
        for span, label in gold.items():
            our_type = mapping.get(label)
            if our_type is None:
                continue
            if predicted.get(span) != our_type:
                counts[our_type]["fn"] += 1
                if len(examples[our_type]["false_negatives"]) < EXAMPLES_SAVED:
                    examples[our_type]["false_negatives"].append(
                        {"text": " ".join(tokens[span[0] : span[1]]), "gold_label": label,
                         "predicted_type_at_same_span": predicted.get(span), "sentence": " ".join(tokens)[:200]}
                    )

    per_type = {}
    for name in TYPES:
        c = counts[name]
        per_type[name] = {
            "gold": c["tp"] + c["fn"], "predicted": c["tp"] + c["fp"],
            "tp": c["tp"], "fp": c["fp"], "fn": c["fn"],
            "fp_exact_span_other_label": c["fp_exact_span_other_label"],
            **rates(c["tp"], c["fp"], c["fn"]),
        }
    total_tp = sum(item["tp"] for item in per_type.values())
    total_fp = sum(item["fp"] for item in per_type.values())
    total_fn = sum(item["fn"] for item in per_type.values())
    overall = {"gold": total_tp + total_fn, "predicted": total_tp + total_fp,
               "tp": total_tp, "fp": total_fp, "fn": total_fn, **rates(total_tp, total_fp, total_fn)}
    return {"per_type": per_type, "overall_micro": overall, "examples": examples}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="only use the first N test sentences")
    args = parser.parse_args()

    labels_path, test_path = RAW / "labels.json", RAW / "test.jsonl"
    if not labels_path.exists() or not test_path.exists():
        print("Few-NERD is not downloaded yet. Run: python -m scripts.inspect_fewnerd")
        raise SystemExit(1)
    labels = json.loads(labels_path.read_text(encoding="utf-8"))
    names = labels.get("coarse")
    if not names or "O" not in names:
        print("The coarse label names were not saved correctly. labels.json contains:")
        print(json.dumps(labels, indent=2)[:600])
        raise SystemExit(1)
    print("coarse labels found:", names)
    for mapping_name, mapping in MAPPINGS.items():
        missing = [label for label in mapping if label not in names]
        if missing:
            print(f"The '{mapping_name}' mapping needs labels that are not in the dataset: {missing}")
            print("Stopping, so nothing is guessed. Paste the line above to me.")
            raise SystemExit(1)

    rows = []
    with test_path.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row.get("tokens"):
                rows.append(row)
            if args.limit and len(rows) >= args.limit:
                break
    print(f"sentences: {len(rows):,} | model: {MODEL_NAME} {get_nlp().meta.get('version')} | spaCy {spacy.__version__}")
    print("running the app's own extractor on every sentence (this can take several minutes)...")

    sentences, boundary_cuts = [], 0
    for number, row in enumerate(rows, start=1):
        text, offsets = token_offsets(row["tokens"])
        predictions = []
        for mention in find_spacy_mentions(text):
            span = to_token_span(offsets, mention.start_char or 0, mention.end_char or 0)
            if span is None:
                continue
            if offsets[span[0]][0] != mention.start_char or offsets[span[1] - 1][1] != mention.end_char:
                boundary_cuts += 1
            predictions.append((span, mention.entity_type))
        sentences.append({"tokens": row["tokens"], "gold": gold_spans(row["ner_tags"], names), "preds": predictions})
        if number % 5000 == 0:
            print(f"  {number:,} sentences done")

    results = {name: evaluate(sentences, mapping) for name, mapping in MAPPINGS.items()}

    header = f"{'type':9} {'gold':>7} {'pred':>7} {'TP':>7} {'FP':>7} {'FN':>7} {'precision':>9} {'recall':>7} {'F1':>7}"
    for mapping_name, result in results.items():
        print(f"\nmapping: {mapping_name}   ({MAPPINGS[mapping_name]})")
        print(header)
        for name in TYPES:
            item = result["per_type"][name]
            print(f"{name:9} {item['gold']:>7} {item['predicted']:>7} {item['tp']:>7} {item['fp']:>7} {item['fn']:>7} "
                  f"{item['precision']:>9.4f} {item['recall']:>7.4f} {item['f1']:>7.4f}")
        item = result["overall_micro"]
        print(f"{'ALL':9} {item['gold']:>7} {item['predicted']:>7} {item['tp']:>7} {item['fp']:>7} {item['fn']:>7} "
              f"{item['precision']:>9.4f} {item['recall']:>7.4f} {item['f1']:>7.4f}")
        print("false positives that sit exactly on a gold entity with another label:",
              {name: result["per_type"][name]["fp_exact_span_other_label"] for name in TYPES})

    print(f"\npredictions that cut through a Few-NERD token: {boundary_cuts}")
    print("\nExamples (broad mapping):")
    for name in TYPES:
        for kind in ("false_positives", "false_negatives"):
            for item in results["broad"]["examples"][name][kind][:EXAMPLES_PRINTED]:
                print(f"  {name} {kind[:-1].replace('_', ' ')}: {item['text']!r}  <- {item['sentence'][:110]!r}")

    OUT.mkdir(parents=True, exist_ok=True)
    report_path = OUT / ("fewnerd_test_eval_sample.json" if args.limit else "fewnerd_test_eval.json")
    report = {
        "dataset": "Few-NERD (supervised), test split",
        "sentences_evaluated": len(rows),
        "is_sample": bool(args.limit),
        "model": {"name": MODEL_NAME, "version": get_nlp().meta.get("version"), "spacy": spacy.__version__},
        "label_names": names,
        "mappings": MAPPINGS,
        "predictions_cutting_a_token": boundary_cuts,
        "results": results,
        "notes": [
            "The model is pretrained; it was not trained or tuned on Few-NERD here.",
            "A prediction is correct only if its span and type both match exactly.",
            "Gold spans are runs of identical labels (Few-NERD has no begin/inside markers), so two adjacent "
            "entities of the same type count as one.",
            "Few-NERD is Wikipedia text, not witness statements or incident reports.",
            "Phones and plates come from our own rules and are not measured here (no labels exist).",
        ],
    }
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nSaved", report_path.resolve())


if __name__ == "__main__":
    main()