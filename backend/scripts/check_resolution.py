from app.resolution.scorer import EntityView, compare_entities


def view(entity_type, written, normalized, **attributes):
    return EntityView(entity_type, written, normalized, attributes)


def show(label, a, b):
    result = compare_entities(a, b)
    print(f"{label}: {round(result.score * 100)}% candidate={result.is_candidate}")
    return result


first = show("typo in first name", view("PERSON", "John Smith", "john smith"), view("PERSON", "Jon Smith", "jon smith"))
show("initial instead of first name", view("PERSON", "J. Smith", "j smith"), view("PERSON", "John Smith", "john smith"))
show("words in a different order", view("PERSON", "Smith John", "smith john"), view("PERSON", "John Smith", "john smith"))
show("different people", view("PERSON", "John Smith", "john smith"), view("PERSON", "Maria Garcia", "maria garcia"))
show("plate with swapped digits", view("VEHICLE", "KA01AB1234", "KA01AB1234"), view("VEHICLE", "KA01AB1243", "KA01AB1243"))
show("phone with and without +91", view("PHONE", "+91 98765 43210", "+919876543210"), view("PHONE", "98765 43210", "9876543210"))
show("partial place name", view("LOCATION", "North Dock", "north dock"), view("LOCATION", "North Dock, Mumbai", "north dock mumbai"))
show(
    "name + date of birth typo",
    view("PERSON", "John Smith", "john smith", date_of_birth="1985-03-21"),
    view("PERSON", "Jon Smith", "jon smith", date_of_birth="1985-03-12"),
)

print()
print(first.explanation["summary"])