# Slice Profiles

Die Profile in diesem Verzeichnis beschreiben begrenzte, projektspezifische
FHIR-R4-Profile. Sie ersetzen nicht HL7 FHIR R4 und sind nicht als
Konformitätsnachweis anzusehen, solange sie nicht erfolgreich mit den
gepinnten Validator-Artefakten ausgeführt wurden.

- `Patient`: synthetischer Testpatient mit ID und Name.
- `DocumentReference`: synthetisches Dokument inline als Attachment.
- `MedicationStatement`: synthetische Medikation mit R4 Statuscode.

Bis zu einer canonical publication dürfen die Profile nicht als
implementierte Zertifizierung referenziert werden.

## Sprint-02-Profile

- [Core Patient Profile](core_patient_profile.md)
- [Core Coverage Profile](core_coverage_profile.md)

Die jeweiligen maschinenlesbaren `StructureDefinition`-Dateien und
ValueSets liegen neben den Markdown-Verträgen. Der HL7-Validatorlauf und die
Paketprüfsummen sind noch ausstehend. Der bereits abgenommene First Slice
bleibt unverändert; Sprint 02 implementiert die Erweiterung separat.
