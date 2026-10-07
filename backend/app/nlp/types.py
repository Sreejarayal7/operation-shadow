from dataclasses import dataclass


@dataclass(frozen=True)
class ExtractedMention:
    """One place where an entity appears in an evidence text."""

    entity_type: str  # PERSON, LOCATION, ORG, PHONE or VEHICLE
    surface_text: str  # exactly as written in the evidence
    start_char: int | None  # offsets into the original raw_text (None if not found in the text)
    end_char: int | None
    extractor: str  # 'spacy', 'rule' or 'structured'


def resolve_overlaps(mentions: list[ExtractedMention]) -> list[ExtractedMention]:
    """If two mentions overlap in the text, keep the longer one (the earlier one on a tie).
    Mentions without offsets are kept as they are, after the others."""
    with_offsets = sorted(
        (m for m in mentions if m.start_char is not None and m.end_char is not None),
        key=lambda m: (m.start_char, -(m.end_char - m.start_char)),
    )
    kept: list[ExtractedMention] = []
    for mention in with_offsets:
        if kept and mention.start_char < kept[-1].end_char:  # type: ignore[operator]
            previous = kept[-1]
            if (mention.end_char - mention.start_char) > (previous.end_char - previous.start_char):  # type: ignore[operator]
                kept[-1] = mention
            continue
        kept.append(mention)
    without_offsets = [m for m in mentions if m.start_char is None or m.end_char is None]
    return kept + without_offsets