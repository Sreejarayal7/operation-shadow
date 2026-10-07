import re
import unicodedata

PERSON = "PERSON"
LOCATION = "LOCATION"
ORG = "ORG"
PHONE = "PHONE"
VEHICLE = "VEHICLE"

# Invisible characters that sometimes sneak into copied text.
_ZERO_WIDTH = {"\u200b", "\u200c", "\u200d", "\u2060", "\ufeff", "\u00ad"}


def clean_for_extraction(text: str) -> str:
    """Return text of EXACTLY the same length, with odd spaces and control characters
    replaced by a plain space. Because the length never changes, character offsets found
    in the cleaned text are also valid in the original text."""
    out: list[str] = []
    for char in text:
        if char in ("\n", "\t"):
            out.append(char)
        elif char in _ZERO_WIDTH or unicodedata.category(char) in ("Cc", "Cf", "Zs", "Zl", "Zp"):
            out.append(" ")
        else:
            out.append(char)
    cleaned = "".join(out)
    assert len(cleaned) == len(text)
    return cleaned


def _fold(value: str) -> str:
    """Lower-case, remove accents on Latin letters, turn punctuation into spaces."""
    decomposed = unicodedata.normalize("NFKD", value)
    kept: list[str] = []
    for char in decomposed:
        # Only strip accents that sit on a plain Latin letter, so scripts such as
        # Devanagari or Telugu keep their vowel signs.
        if unicodedata.combining(char) and kept and kept[-1].isascii():
            continue
        kept.append(char)
    folded = unicodedata.normalize("NFC", "".join(kept)).casefold()
    folded = folded.replace("\u2019", "'")

    # Keep letters, digits, spaces, apostrophes, hyphens and combining marks (the vowel
    # signs of many scripts). Everything else counts as punctuation and becomes a space.
    cleaned: list[str] = []
    for char in folded:
        if (
            char.isalnum()
            or char.isspace()
            or char in "'-"
            or unicodedata.category(char).startswith("M")
        ):
            cleaned.append(char)
        else:
            cleaned.append(" ")
    return re.sub(r"\s+", " ", "".join(cleaned)).strip()


def _normalize_phone(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    stripped = value.strip()
    if stripped.startswith("+"):
        return "+" + digits
    if digits.startswith("00"):  # 0091... means +91...
        return "+" + digits[2:]
    return digits


def _normalize_vehicle(value: str) -> str:
    return re.sub(r"[\s\-.]", "", value).upper()


def normalize_value(entity_type: str, value: str) -> str:
    """The comparable form of an entity. The original text is always kept separately."""
    if entity_type == PHONE:
        return _normalize_phone(value)
    if entity_type == VEHICLE:
        return _normalize_vehicle(value)
    if entity_type in (PERSON, LOCATION, ORG):
        return _fold(value)
    raise ValueError(f"Unknown entity type: {entity_type}")