# Validator Foundation

## Vorgaben

- FHIR-Version: R4 (4.0.1)
- Profil-Paketversion: noch festzulegen
- HL7-FHIR-Validator-Version: noch festzulegen
- Offline-Terminologiedaten: noch lizensieren und versionieren
- Unknown Code: bei required binding nicht still akzeptieren

## Exit Policy

- `REJECT`: fehlendes Pflichtfeld, falscher Referenztyp, ungültiger R4-Code
- `WARN`: nur explizit profilregistrierte Warnung
- `QUARANTINE`: nur mit separatem Vertrag

Der erste Slice darf eine reine Reject-Policy verwenden. Warnung und
Quarantäne dürfen nicht als implementiert behauptet werden.
