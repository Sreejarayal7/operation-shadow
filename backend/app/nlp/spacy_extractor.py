from functools import lru_cache

import spacy
from spacy.language import Language

from app.nlp.normalize import LOCATION, ORG, PERSON
from app.nlp.types import ExtractedMention

MODEL_NAME = "en_core_web_sm"

# spaCy label -> our entity type. Every other spaCy label (DATE, MONEY, CARDINAL...) is ignored.
LABEL_MAP = {
    "PERSON": PERSON,
    "GPE": LOCATION,  # countries, cities, states
    "LOC": LOCATION,  # other places (mountains, rivers)
    "FAC": LOCATION,  # buildings, airports, highways
    "ORG": ORG,
}


class ModelNotInstalled(RuntimeError):
    """The spaCy language model is missing."""


@lru_cache(maxsize=1)
def get_nlp() -> Language:
    """Load the model once and reuse it. Loading takes a few seconds."""
    try:
        return spacy.load(MODEL_NAME, disable=["lemmatizer"])
    except OSError as error:
        raise ModelNotInstalled(
            f"The spaCy model '{MODEL_NAME}' is not installed. "
            f"Run: python -m spacy download {MODEL_NAME}"
        ) from error


def find_spacy_mentions(text: str) -> list[ExtractedMention]:
    """People, places and organisations found by the pretrained model.

    The small model gives no confidence score, so we do not invent one."""
    found: list[ExtractedMention] = []
    for ent in get_nlp()(text).ents:
        entity_type = LABEL_MAP.get(ent.label_)
        if entity_type is None:
            continue

        start, end = ent.start_char, ent.end_char
        surface = text[start:end]
        if surface.lower().startswith("the "):  # "the North Dock" -> "North Dock"
            start += 4
            surface = text[start:end]

        stripped = surface.strip()
        start += len(surface) - len(surface.lstrip())
        end = start + len(stripped)
        if len(stripped) < 2 or not any(char.isalpha() for char in stripped):
            continue
        found.append(ExtractedMention(entity_type, stripped, start, end, "spacy"))
    return found