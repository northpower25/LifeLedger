# Slice Contract: Patient

## Geltungsbereich

Dieser Contract beschreibt ausschließlich den First Offline Slice.

## Pflichtfelder

Die Implementierung muss liefern:

- `resourceType = Patient`
- logische `id`
- `active = true`
- `name` mit mindestens einem HumanName-Text
- Synthetic-Markierung
- Patient-Referenz für verbundene Dokumente und MedicationStatements
- Consent/Capability
- encrypted payload

## Nicht verpflichtend im Slice

- Geburtsdatum
- Geschlecht
- Identifier
- Adresse
- Telekommunikation
- Family-/Connector-/Coverage-Daten
- Update und Delete

## Akzeptierte Abweichung

Der reine Textname ist kein Ersatz für ein vollständiges platformfähiges
`HumanName.given/family`-Mapping. Eine spätere Migration muss bestehende
Namen in strukturierte Namen übernehmen können.
