from dataclasses import replace

from app.nlp.normalize import clean_for_extraction
from app.nlp.rules import find_rule_mentions
from app.nlp.spacy_extractor import find_spacy_mentions
from app.nlp.types import ExtractedMention, resolve_overlaps


def _overlap(a: ExtractedMention, b: ExtractedMention) -> bool:
    assert a.start_char is not None and a.end_char is not None
    assert b.start_char is not None and b.end_char is not None
    return a.start_char < b.end_char and b.start_char < a.end_char


def extract_mentions(text: str) -> list[ExtractedMention]:
    """Find all mentions in an evidence text. Offsets always refer to the ORIGINAL text.

    Rule-based mentions (phones, plates) win over spaCy when they overlap."""
    cleaned = clean_for_extraction(text)  # same length as text, so offsets carry over
    rule_mentions = find_rule_mentions(cleaned)
    spacy_mentions = [
        mention
        for mention in find_spacy_mentions(cleaned)
        if not any(_overlap(mention, rule) for rule in rule_mentions)
    ]
    merged = resolve_overlaps(rule_mentions + spacy_mentions)
    # The saved text is taken from the original, exactly as written.
    return [
        replace(mention, surface_text=text[mention.start_char : mention.end_char])
        for mention in merged
        if mention.start_char is not None and mention.end_char is not None
    ]