# Platform Contract: DocumentReference

## Scope

Ziel-Contract für die vollständige VitaFabric-Dokumentverwaltung.

Authoritative Quellen:

- RFC-0013
- RFC-0015
- `../contract_documentreference_v1.md`

## FHIR-Basis

- Resource: `DocumentReference`
- FHIR: R4
- Original: `Attachment.data` oder `Attachment.url`
- Dokumentstatus: R4-bindings
- Integritätsprüfung über VitaFabric und Storage

## Platform-Pflichtfelder

- `status`
- mindestens ein `content`-Eintrag
- Attachment mit `contentType`
- sichere Referenz auf Patient
- MIME und Dateigröße
- SHA-1 in `Attachment.hash`, sofern Datei-Hash als FHIR-Hash genutzt wird;
  Sprint 02 akzeptiert ausdrücklich SHA-256 als profilspezifische Abweichung
- interne SHA-256-Integritätsmetadaten für Backup/Restore
- Originaldateiname und dokumenttypisches Coding als profiliertes Zusatzfeld
- Provenienz: Quelle, Connector, Importzeitpunkt, Original-ID und Methode
- Import, Update, Soft Delete und Purge
- explizite OCR-/AI-Trennung

## Verschobene/noch offene Elemente

- Connector Import
- OCR-Textablage
- externe Objektablage
- Bild-/JPEG-Support
- 100-MB-Grenze
- externe Document Viewer Contracts

## Akzeptierte Unterschiede

Inline-Dateien gelten als Zielablage für den aktuellen Slice, nicht als
langfristige Speicherarchitektur. Keine Datei darf ohne Provenienz, synthetische
kennzeichnung im Slice oder Consent/Capability persistiert werden. Für die
Sprint-02-Ausnahme und den eingeschränkten Konformitätsanspruch siehe
[`validator_configuration.md`](../../fhir/validators/validator_configuration.md).
