import re

from app.nlp.normalize import PHONE, VEHICLE
from app.nlp.types import ExtractedMention, resolve_overlaps

# ---- Phone numbers ----------------------------------------------------------------
# A run of digits that may contain spaces, hyphens, dots and brackets. It must start and
# end with a digit and must not begin in the middle of a word (so plates are not matched).
_PHONE_CANDIDATE = re.compile(r"(?<![\w+])(?:\+|00)?\(?\d[\d ().\-]{6,18}\d(?!\w)")
_IPV4 = re.compile(r"\d{1,3}(?:\.\d{1,3}){3}")
_DATE_START = re.compile(r"^\(?(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{4})")
MIN_PHONE_DIGITS = 10
MAX_PHONE_DIGITS = 15


def find_phones(text: str) -> list[ExtractedMention]:
    found: list[ExtractedMention] = []
    for match in _PHONE_CANDIDATE.finditer(text):
        surface = match.group()
        digits = re.sub(r"\D", "", surface)
        if not (MIN_PHONE_DIGITS <= len(digits) <= MAX_PHONE_DIGITS):
            continue
        if _IPV4.fullmatch(surface) or _DATE_START.match(surface):
            continue
        found.append(ExtractedMention(PHONE, surface, match.start(), match.end(), "rule"))
    return found


# ---- Vehicle plates ---------------------------------------------------------------
# Indian state and union-territory codes. Plates from other countries are only found
# by the generic ABC-1234 rule below.
_STATE_CODES = (
    "AN|AP|AR|AS|BR|CG|CH|DD|DL|DN|GA|GJ|HP|HR|JH|JK|KA|KL|LA|LD|MH|ML|MN|MP|MZ|NL|"
    "OD|OR|PB|PY|RJ|SK|TG|TN|TR|TS|UA|UK|UP|WB"
)
_INDIAN_PLATE = re.compile(
    rf"(?<![A-Za-z0-9])(?:{_STATE_CODES})[ -]?\d{{1,2}}[A-Z]?[ -]?[A-Z]{{1,3}}[ -]?\d{{4}}(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_GENERIC_PLATE = re.compile(r"(?<![A-Za-z0-9])[A-Z]{3}-\d{3,4}(?![A-Za-z0-9])")


def find_plates(text: str) -> list[ExtractedMention]:
    found: list[ExtractedMention] = []
    for match in _INDIAN_PLATE.finditer(text):
        surface = match.group()
        # Lower- or mixed-case text with spaces could be ordinary words ("as 12 ab 1234").
        if surface != surface.upper() and re.search(r"[ -]", surface):
            continue
        found.append(ExtractedMention(VEHICLE, surface, match.start(), match.end(), "rule"))
    for match in _GENERIC_PLATE.finditer(text):
        found.append(ExtractedMention(VEHICLE, match.group(), match.start(), match.end(), "rule"))
    return found


def find_rule_mentions(text: str) -> list[ExtractedMention]:
    """All phone and plate mentions found by our own rules, without overlaps."""
    return resolve_overlaps(find_phones(text) + find_plates(text))