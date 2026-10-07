from app.nlp.extract import extract_mentions

text = (
    "On 1 September 2026 at about ten at night, John Smith told Officer Maria Garcia "
    "that a grey van, KA01AB1234, was parked near the North Dock in Mumbai. "
    "He said it belonged to Acme Logistics Pvt Ltd. Call 98765 43210 for details."
)

mentions = extract_mentions(text)
for m in mentions:
    print(f"{m.entity_type:9} | {m.surface_text:25} | {m.extractor:5} | {m.start_char}-{m.end_char}")
print("offsets ok:", all(text[m.start_char : m.end_char] == m.surface_text for m in mentions))