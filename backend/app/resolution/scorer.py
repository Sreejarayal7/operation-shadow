import re
from dataclasses import dataclass, field
from typing import Any

from app.nlp.normalize import normalize_value
from app.resolution import comparators as cmp
from app.resolution.config import DEFAULT_CONFIG, MatchConfig

SCORE_MEANING = (
    "String similarity between two records. It is not a probability that they refer to the "
    "same person, thing or place, and it is not evidence of identity or wrongdoing."
)
DISCLAIMER = (
    "This is a suggestion for human review. Similar text can describe different people or "
    "objects, and different text can describe the same one."
)

TYPE_WORDS = {
    "PERSON": "person",
    "LOCATION": "location",
    "ORG": "organisation",
    "PHONE": "phone number",
    "VEHICLE": "vehicle plate",
}
ATTRIBUTE_LABELS = {
    "name": "name",
    "number": "number",
    "plate": "plate",
    "date_of_birth": "date of birth",
    "postcode": "postcode",
    "suburb": "suburb",
}


@dataclass(frozen=True)
class EntityView:
    """The few facts about an entity that matching needs (no database objects)."""

    entity_type: str
    canonical_value: str
    normalized_value: str
    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass
class Comparison:
    entity_type: str
    score: float
    is_candidate: bool
    explanation: dict[str, Any]


def _value(entity: EntityView, attribute: str) -> str | None:
    if attribute in ("name", "number", "plate"):
        return entity.normalized_value or None
    raw = entity.attributes.get(attribute)
    if raw is None or not str(raw).strip():
        return None
    text = str(raw)
    if attribute == "date_of_birth":
        return re.sub(r"\D", "", text) or None
    if attribute == "postcode":
        return re.sub(r"\s", "", text).upper() or None
    if attribute == "suburb":
        return normalize_value("LOCATION", text) or None
    return None


def _compare(entity_type: str, attribute: str, a: str, b: str, config: MatchConfig) -> dict[str, Any]:
    if attribute == "name":
        return cmp.compare_name(a, b, config, person=entity_type == "PERSON")
    if attribute == "suburb":
        return cmp.compare_name(a, b, config, person=False)
    if attribute == "number":
        return cmp.compare_phone(a, b, config)
    if attribute == "plate":
        return cmp.compare_plate(a, b)
    return cmp.compare_simple(a, b)


def _sentence(item: dict[str, Any]) -> str:
    label = ATTRIBUTE_LABELS.get(item["name"], item["name"])
    used = next(measure for measure in item["measures"] if measure["used"])
    return (
        f'The {label} "{item["a_value"]}" and "{item["b_value"]}" are '
        f'{cmp.pct(item["similarity"])}% similar ({used["label"].lower()}: {used["detail"]}).'
    )


def compare_entities(a: EntityView, b: EntityView, config: MatchConfig = DEFAULT_CONFIG) -> Comparison:
    if a.entity_type != b.entity_type:
        raise ValueError("Only entities of the same type are compared")
    entity_type = a.entity_type
    weights = config.weights[entity_type]

    compared: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    for attribute, weight in weights.items():
        value_a, value_b = _value(a, attribute), _value(b, attribute)
        if value_a is None or value_b is None:
            missing.append({"name": attribute, "weight": weight, "reason": "not available on both records"})
            continue
        result = _compare(entity_type, attribute, value_a, value_b, config)
        compared.append({"name": attribute, "weight": weight, **result})

    total_weight = sum(item["weight"] for item in compared)
    for item in compared:
        item["effective_weight"] = round(item["weight"] / total_weight, 4)
    score = (
        round(sum(item["weight"] * item["similarity"] for item in compared) / total_weight, 6)
        if total_weight
        else 0.0
    )
    threshold = config.thresholds[entity_type]

    sentences = [f"Both records are {TYPE_WORDS[entity_type]} entities in the same case."]
    sentences += [_sentence(item) for item in compared]
    sentences.append(
        f"Overall string similarity is {cmp.pct(score)}% (review threshold {cmp.pct(threshold)}%). "
        f"{len(compared)} of {len(weights)} attributes could be compared."
    )
    if missing:
        names = ", ".join(ATTRIBUTE_LABELS.get(item["name"], item["name"]) for item in missing)
        sentences.append(
            f"Not compared (missing on one or both records): {names}. "
            "They did not raise or lower the score."
        )
    for item in compared:
        if item["note"]:
            sentences.append(item["note"])
    sentences.append(DISCLAIMER)

    explanation = {
        "entity_type": entity_type,
        "config_version": config.version,
        "score": score,
        "score_meaning": SCORE_MEANING,
        "threshold": threshold,
        "original": {"a": a.canonical_value, "b": b.canonical_value},
        "normalized": {"a": a.normalized_value, "b": b.normalized_value},
        "attributes": compared,
        "missing": missing,
        "coverage": round(total_weight / sum(weights.values()), 4),
        "summary": " ".join(sentences),
        "settings": config.to_dict(),
    }
    return Comparison(entity_type, score, score >= threshold, explanation)