# FHIR Test Foundation

Die Fixtures befinden sich unter `../fixtures/`.

Die Root-Dateien sind historische Strukturvektoren mit jeweils zehn
synthetischen gültigen und ungültigen Beispielen für Patient,
DocumentReference und MedicationStatement. Die Ordner `valid/` und `invalid/`
enthalten je ein Sprint-02-Beispiel für Patient, Coverage, DocumentReference
und MedicationStatement.

`python specifications/fhir/tests/validate_fhir_fixtures.py` prüft die
projektlokalen Regeln einschließlich der akzeptierten SHA-256-
Attachment-Abweichung. Das ist kein HL7-Validatorlauf. Die ausführbare
HL7-Validierung wartet auf Paketprüfsummen und Runtime-Pinning in
[`validator-lock.md`](../validator-lock.md).
