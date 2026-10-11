from dataclasses import asdict, dataclass, field
from typing import Any

CONFIG_VERSION = "v1"


def _default_thresholds() -> dict[str, float]:
    # Starting values. They are NOT tuned; Phase 14 measures their effect.
    return {"PERSON": 0.80, "LOCATION": 0.85, "ORG": 0.85, "PHONE": 0.85, "VEHICLE": 0.85}


def _default_weights() -> dict[str, dict[str, float]]:
    return {
        "PERSON": {"name": 0.60, "date_of_birth": 0.20, "postcode": 0.10, "suburb": 0.10},
        "LOCATION": {"name": 1.0},
        "ORG": {"name": 1.0},
        "PHONE": {"number": 1.0},
        "VEHICLE": {"plate": 1.0},
    }


@dataclass(frozen=True)
class MatchConfig:
    """Every number that influences a match lives here, so results can be reproduced."""

    version: str = CONFIG_VERSION
    # A pair becomes a candidate when its score is at or above the threshold of its type.
    thresholds: dict[str, float] = field(default_factory=_default_thresholds)
    # Weights are rescaled over the attributes present on both records.
    weights: dict[str, dict[str, float]] = field(default_factory=_default_weights)
    # Titles at the start of a person's name are ignored when comparing.
    titles: tuple[str, ...] = ("mr", "mrs", "ms", "miss", "mx", "dr", "prof", "shri", "smt", "sri")
    # "J Smith" against "John Smith": a fixed score, because an initial is weak evidence.
    initial_match_score: float = 0.85
    # Same last 10 digits but a different country prefix, or no prefix.
    same_national_number_score: float = 0.95
    # The same words in a different order never reach 100%: 100% means identical text.
    reordered_score_cap: float = 0.95
    # Safety limit: comparing a huge number of entities needs blocking (a later step).
    max_entities_per_type: int = 3000

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


DEFAULT_CONFIG = MatchConfig()