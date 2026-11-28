# Sprint 02 - FHIR Foundation

## Ziel

Migration der Kernobjekte auf FHIR-konforme Strukturen.

## Sprint Outcome

Folgende Ressourcen existieren:

- Patient
- DocumentReference
- MedicationStatement
- Coverage

---

# Epic 2.1 FHIR Patient

## Felder

- Vorname
- Nachname
- Geburtsdatum
- Geschlecht

## Intern speichern

FHIR Patient

## Tests

- Validierung
- Speicherung
- Export

---

# Epic 2.2 Erweiterte Identität

## Felder

- Frühere Namen
- Adresse
- Telefon
- E-Mail

## Anforderungen

Lokale Eingabeform

Intern:

- ISO Datum
- Internationale Telefonnummer
- FHIR-konforme Felder

---

# Epic 2.3 Coverage

## Felder

- KV Name
- Land
- Versicherungsnummer

## Speicherung

FHIR Coverage

---

# Epic 2.4 Lokalisierung

## Beispiele

11.04.1977
→
1977-04-11

männlich
→
male

weiblich
→
female

divers
→
other

---

# Tests

- FHIR Validation
- Internationalisierung
- Datumsformate
- Telefonnummern

---

# Sprint-Abnahme

- [ ] Patient FHIR-konform
- [ ] Coverage vorhanden
- [ ] Validierung aktiv
- [ ] Internationale Speicherung
