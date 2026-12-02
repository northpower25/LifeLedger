# Validator Foundation

## Vorgaben

- FHIR-Version: R4 (4.0.1)
- HL7-FHIR-Validator-Version: 6.5.17 (JAR-Hash in `../validator-lock.md`)
- Offline-Pakete: `hl7.fhir.r4.core#4.0.1`,
  `hl7.fhir.uv.extensions.r4#5.2.0`
- Core-Archiv-Hash, Prüfung zusätzlicher Validatorpakete und Java-Runtime-Pin:
  noch ausstehend; der bereitgestellte R4-Extensions-Archivhash ist gelockt
- Kein Terminologieserver; der HL7-Lauf muss mit `-tx n/a` erfolgen
- Unknown Code: bei required binding nicht still akzeptieren

Die Versionen sind verbindlich. Der Hash des R4-Extensionsarchivs ist erfasst;
ein Core-Originalarchiv sowie zusätzliche vom Validator verlangte Pakete
fehlen für den reproduzierbaren Betrieb. Die Validatorausführung und
Release-Abnahme bleiben bis zu vollständigem Hash-/Lizenz-Check und einem
erfolgreichen Offline-Lauf offen.

## Exit Policy

- `REJECT`: fehlendes Pflichtfeld, falscher Referenztyp, ungültiger R4-Code
- `WARN`: nur explizit profilregistrierte Warnung
- `QUARANTINE`: nur mit separatem Vertrag

Der erste Slice darf eine reine Reject-Policy verwenden. Warnung und
Quarantäne dürfen nicht als implementiert behauptet werden.

Die [Sprint-02-Konfiguration](validator_configuration.md) legt für die
Erweiterung Warnungs-Audit und einen ausgewiesenen Warnstatus fest. Die API-
Implementierung ist in Arbeit; eine HL7-Validator-Integration ist noch nicht
nachgewiesen. Der bestehende First Slice verwendet weiterhin seine
Reject-only-Policy.
