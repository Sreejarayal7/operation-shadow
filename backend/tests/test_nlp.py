import pytest

from app.nlp.extract import extract_mentions
from app.nlp.normalize import clean_for_extraction, normalize_value
from app.nlp.rules import find_phones, find_plates


def test_cleaning_keeps_the_length_so_offsets_stay_valid():
    text = "Seen at\u00a0the\u200bdock\tKA01AB1234"
    cleaned = clean_for_extraction(text)
    assert len(cleaned) == len(text)
    assert "\u00a0" not in cleaned and "\u200b" not in cleaned
    assert cleaned.count("\t") == 1


def test_normalization_rules():
    assert normalize_value("PERSON", "Dr. Jos\u00e9 O'Neil-Smith") == "dr jose o'neil-smith"
    # Letters of other scripts keep their vowel signs.
    devanagari = "\u0938\u0941\u0928\u0940\u0932"
    assert normalize_value("PERSON", devanagari) == devanagari
    assert normalize_value("LOCATION", "North Dock, Mumbai.") == "north dock mumbai"
    assert normalize_value("ORG", "ACME Pvt. Ltd.") == "acme pvt ltd"
    assert normalize_value("PHONE", "+91 98765-43210") == "+919876543210"
    assert normalize_value("PHONE", "0091 98765 43210") == "+919876543210"
    assert normalize_value("PHONE", "98765 43210") == "9876543210"
    assert normalize_value("VEHICLE", "ka 01-ab 1234") == "KA01AB1234"
    with pytest.raises(ValueError):
        normalize_value("DATE", "1 September")


def test_phone_rule_finds_numbers_and_ignores_dates_and_ips():
    text = (
        "Call 98765 43210 or +91 98765-43210. "
        "Date 2026-09-01 22 30. IP 192.168.100.200. Order 12345."
    )
    assert [m.surface_text for m in find_phones(text)] == ["98765 43210", "+91 98765-43210"]


def test_plate_rule_finds_plates_and_ignores_lookalikes():
    text = "KA01AB1234, DL 3C AB 1234, ka01ab1234, ka 01 ab 1234, ABC-1234, AB-12."
    assert [m.surface_text for m in find_plates(text)] == [
        "KA01AB1234",
        "DL 3C AB 1234",
        "ka01ab1234",
        "ABC-1234",
    ]


def test_extract_combines_rules_and_model_with_valid_offsets():
    text = "John Smith saw a van KA01AB1234 near the North Dock in Mumbai. Call 98765 43210."
    mentions = extract_mentions(text)

    # Every mention points at exactly its own text, and none overlap.
    assert all(text[m.start_char : m.end_char] == m.surface_text for m in mentions)
    spans = sorted((m.start_char, m.end_char) for m in mentions)
    assert all(end <= next_start for (_, end), (next_start, _) in zip(spans, spans[1:]))

    found = {(m.entity_type, m.surface_text, m.extractor) for m in mentions}
    assert ("VEHICLE", "KA01AB1234", "rule") in found
    assert ("PHONE", "98765 43210", "rule") in found
    # This one depends on the pretrained model. A different model version may behave differently.
    assert ("PERSON", "John Smith", "spacy") in found