from app.nlp.normalize import clean_for_extraction, normalize_value

sample = "Seen at\u00a0the\u200bdock"
print("same length:", len(clean_for_extraction(sample)) == len(sample))
print(normalize_value("PERSON", "Dr. José O'Neil-Smith"))
print("devanagari kept:", normalize_value("PERSON", "सुनील") == "सुनील")
print(normalize_value("LOCATION", "North Dock, Mumbai."))
print(normalize_value("ORG", "ACME Pvt. Ltd."))
print(normalize_value("PHONE", "+91 98765-43210"))
print(normalize_value("PHONE", "0091 98765 43210"))
print(normalize_value("VEHICLE", "ka 01-ab 1234"))