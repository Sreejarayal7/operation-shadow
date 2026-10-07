from app.nlp.rules import find_rule_mentions

text = (
    "Call 98765 43210 or +91 98765-43210. Van KA01AB1234 and DL 3C AB 1234 seen; "
    "also ka 01 ab 1234, ka01ab1234 and ABC-1234. Date 2026-09-01 22 30 and "
    "IP 192.168.100.200 ignored."
)
mentions = find_rule_mentions(text)
for m in mentions:
    print(m.entity_type, "|", m.surface_text)
print("offsets ok:", all(text[m.start_char : m.end_char] == m.surface_text for m in mentions))