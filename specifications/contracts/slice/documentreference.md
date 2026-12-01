# Slice Contract: DocumentReference

## Pflichtfelder

- `resourceType = DocumentReference`
- logische `id`
- `status = current`
- `subject.reference = Patient/{id}`
- `date`
- ein `content[].attachment`
- `contentType`
- `title`
- `size`
- `hash`
- `data`
- Synthetic-Markierung

## Dateiformate

- PDF
- UTF-8 Plain Text
- PNG

Maximum: 10 MiB vor Base64-Encoding.

## Nicht verpflichtend

- JPEG
- 100-MB-Grenze
- externe Blob-Storage-Adapter
- Dateiname als eigenes FHIR-Element
- OCR
- AI-Extraktion
- Connector Import
- Update/Delete

## Integrität

Für die historische First-Slice-Konformitätsplanung war eine Migration von
`Attachment.hash` auf FHIR SHA-1 vorgesehen. Sprint 02 ersetzt dies durch die
bewusste Entscheidung, bestehende und neue SHA-256-Hashes unverändert in
`Attachment.hash` zu belassen und zu exportieren. Diese Abweichung verhindert
eine vollständige FHIR-R4-Konformitätsbehauptung für das Feld; siehe
[Validator-Konfiguration](../../fhir/validators/validator_configuration.md).
