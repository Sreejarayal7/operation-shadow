from typing import Any

from rapidfuzz.distance import OSA, Levenshtein

from app.resolution.config import MatchConfig

# Characters that look alike on a plate or a handwritten note.
_CONFUSABLE = {frozenset(pair) for pair in [("0", "O"), ("1", "I"), ("8", "B"), ("5", "S"), ("2", "Z")]}


def pct(value: float) -> int:
    return round(value * 100)


def edit_similarity(a: str, b: str) -> float:
    """1 minus (edits / length of the longer text). Neighbouring swaps count as one edit."""
    if not a or not b:
        return 0.0
    return float(OSA.normalized_similarity(a, b))


def edit_detail(a: str, b: str) -> str:
    plain = Levenshtein.distance(a, b)
    with_swaps = OSA.distance(a, b)
    text = f"{with_swaps} edit(s) needed"
    if with_swaps < plain:
        text += " (swapping two neighbouring characters counts as one edit)"
    return text


def diff_segments(a: str, b: str) -> list[dict[str, str]]:
    """Piece-by-piece differences, so the screen can highlight what changed."""
    return [
        {"op": op.tag, "a": a[op.src_start : op.src_end], "b": b[op.dest_start : op.dest_end]}
        for op in Levenshtein.opcodes(a, b)
    ]


def _measure(name: str, label: str, similarity: float, scored: bool, detail: str) -> dict[str, Any]:
    return {
        "name": name,
        "label": label,
        "similarity": round(similarity, 4),
        "scored": scored,
        "used": False,
        "detail": detail,
    }


def _choose(measures: list[dict[str, Any]]) -> float:
    """The best scored measure is the one used (the first one if there is a tie)."""
    scored = [m for m in measures if m["scored"]]
    best = max(scored, key=lambda m: m["similarity"])
    best["used"] = True
    return best["similarity"]


def _is_initial_of(short: str, full: str) -> bool:
    return len(short) == 1 and len(full) > 1 and full.startswith(short)


def _split_titles(value: str, titles: set[str]) -> tuple[list[str], list[str]]:
    tokens = value.split()
    ignored: list[str] = []
    while len(tokens) > 1 and tokens[0] in titles:
        ignored.append(tokens.pop(0))
    return tokens, ignored


def compare_name(a: str, b: str, config: MatchConfig, person: bool) -> dict[str, Any]:
    titles = set(config.titles) if person else set()
    tokens_a, ignored_a = _split_titles(a, titles)
    tokens_b, ignored_b = _split_titles(b, titles)
    text_a, text_b = " ".join(tokens_a), " ".join(tokens_b)

    measures = [_measure("edit", "Character edits", edit_similarity(text_a, text_b), True, edit_detail(text_a, text_b))]

    sorted_a, sorted_b = " ".join(sorted(tokens_a)), " ".join(sorted(tokens_b))
    order = edit_similarity(sorted_a, sorted_b)
    if order >= 1.0 and text_a != text_b:
        order = min(order, config.reordered_score_cap)
        order_detail = "the same words in a different order (capped, so that 100% always means identical text)"
    else:
        order_detail = "words sorted alphabetically first; " + edit_detail(sorted_a, sorted_b)
    measures.append(_measure("word_order", "Word order ignored", order, True, order_detail))

    if person:
        score, detail = 0.0, "needs a first name or initial and a surname on both sides"
        if len(tokens_a) >= 2 and len(tokens_b) >= 2:
            surname = edit_similarity(tokens_a[-1], tokens_b[-1])
            initial = _is_initial_of(tokens_a[0], tokens_b[0]) or _is_initial_of(tokens_b[0], tokens_a[0])
            if surname >= 0.85 and initial:
                score = config.initial_match_score
                detail = (
                    f"one first name is only an initial of the other and the surnames are "
                    f"{pct(surname)}% similar; a fixed {pct(score)}% because an initial is weaker evidence"
                )
            else:
                detail = "no initial-plus-surname match"
        measures.append(_measure("initials", "Initial plus surname", score, True, detail))
    else:
        shared = set(tokens_a) & set(tokens_b)
        union = set(tokens_a) | set(tokens_b)
        measures.append(
            _measure(
                "shared_words",
                "Shared words",
                len(shared) / len(union) if union else 0.0,
                False,
                f"{len(shared)} of {len(union)} distinct words are shared (for information, not scored)",
            )
        )

    similarity = _choose(measures)
    ignored = ignored_a + ignored_b
    return {
        "a_value": text_a,
        "b_value": text_b,
        "similarity": similarity,
        "measures": measures,
        "diff": diff_segments(text_a, text_b),
        "note": f"Ignored titles: {', '.join(ignored)}." if ignored else None,
    }


def compare_phone(a: str, b: str, config: MatchConfig) -> dict[str, Any]:
    digits_a, digits_b = a.lstrip("+"), b.lstrip("+")
    same = digits_a == digits_b
    national = 0.0
    if not same and len(digits_a) >= 10 and len(digits_b) >= 10 and digits_a[-10:] == digits_b[-10:]:
        national = config.same_national_number_score

    measures = [
        _measure("exact", "Identical digits", 1.0 if same else 0.0, True, "identical" if same else "not identical"),
        _measure(
            "national_number",
            "Same national number",
            national,
            True,
            "the last 10 digits are equal but the country prefix differs or is missing" if national else "not applicable",
        ),
        _measure("edit", "Character edits", edit_similarity(digits_a, digits_b), True, edit_detail(digits_a, digits_b)),
    ]
    return {
        "a_value": a,
        "b_value": b,
        "similarity": _choose(measures),
        "measures": measures,
        "diff": diff_segments(a, b),
        "note": None,
    }


def compare_plate(a: str, b: str) -> dict[str, Any]:
    same = a == b
    measures = [
        _measure("exact", "Identical plate", 1.0 if same else 0.0, True, "identical" if same else "not identical"),
        _measure("edit", "Character edits", edit_similarity(a, b), True, edit_detail(a, b)),
    ]

    note = None
    swaps = [
        op
        for op in Levenshtein.opcodes(a, b)
        if op.tag == "replace" and (op.src_end - op.src_start) == 1 and (op.dest_end - op.dest_start) == 1
    ]
    if swaps and all(frozenset((a[op.src_start], b[op.dest_start])) in _CONFUSABLE for op in swaps):
        note = "The only differences are look-alike characters (for example 0 and O), which are easy to misread."
    return {
        "a_value": a,
        "b_value": b,
        "similarity": _choose(measures),
        "measures": measures,
        "diff": diff_segments(a, b),
        "note": note,
    }


def compare_simple(a: str, b: str) -> dict[str, Any]:
    """Date of birth and postcode: identical, or a character-edit similarity."""
    measures = [_measure("edit", "Character edits", edit_similarity(a, b), True, "identical" if a == b else edit_detail(a, b))]
    return {
        "a_value": a,
        "b_value": b,
        "similarity": _choose(measures),
        "measures": measures,
        "diff": diff_segments(a, b),
        "note": None,
    }