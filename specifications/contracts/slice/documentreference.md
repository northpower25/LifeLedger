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

`Attachment.hash` wird auf FHIR-Vorgaben migriert; die öffentliche
Slice-Integrität kann parallel einen SHA-256-Wert führen.
