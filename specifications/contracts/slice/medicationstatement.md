# Slice Contract: MedicationStatement

## Pflichtfelder

- `resourceType = MedicationStatement`
- logische `id`
- R4-konformer `status`
- `medicationCodeableConcept.text`
- `subject.reference = Patient/{id}`
- `effectiveDateTime`
- `dateAsserted`
- Synthetic-Markierung

## Unterstützte Statuswerte

- `active`
- `completed`
- `stopped`
- `on-hold`
- `not-taken`
- `unknown`
- `entered-in-error`
- `intended`

Der Status `not-taken` ist FHIR R4 konform und zusätzlich erlaubt.

## Nicht verpflichtend

- Terminologie-Coding
- Dosierung
- Route
- Reason
- Note
- Organization
- Update/Delete
- Family-/AI-Funktionen
