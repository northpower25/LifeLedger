# Final Alignment Plan

## P0 – Architekturkonflikte

| Maßnahme | Aufwand | Risiko | Breaking Changes | Migration | Teststrategie |
|---|---|---|---|---|---|
| Source-of-Truth-Matrix verabschieden | S | Niedrig | Nein | Keine | Documentation/Link checks |
| Slice-/Platform-Contracts trennen | M | Mittel | Ja, sofern bestehende Contracts statuslos waren | Alte Contracts als Ziel/Slice annotieren | Contract review |
| FHIR-Profile und Validator-Setup festlegen | L | Hoch | Möglich | Profile versionieren | HL7-Validator, 10+10 Fixtures je Ressource |
| Consent-/Capability-/Audit-Policy-Matrix | M | Hoch | Bei Zusatzendpunkten nein | Policy in OpenAPI aufnehmen | Negative Auth-/Consent-/Capability-Tests |

## P1 – FHIR-Korrekturen

| Maßnahme | Aufwand | Risiko | Breaking Changes | Migration | Teststrategie |
|---|---|---|---|---|---|
| UUID-Strategie festlegen | M | Mittel | Ja bei Vertragsdurchsetzung | UUIDv4 bestehender Daten unverändert lassen | Resource-ID-, Sortierungs-, Restore-Tests |
| Patient-Name-Mapping korrigieren | M | Mittel bis hoch | Ja bei strukturiertem Mapping | Name.text erhalten; Nutzer-/Migration-Mapping | Namen in gültigen/ungültigen Fixtures |
| Medication-Statuscodes migrieren | S | Mittel | Ja bei `_`-Codes | `_`-Codes beim Import einmalig ablehnen/mappen | Negative Status-Fixtures |
| Attachment.hash und SHA-256 trennen | M | Mittel | Ja auf FHIR-Feld | SHA-256 intern berechnen; SHA-1 in FHIR-Hash ergänzen | Hash-/Tamper-/Restore-Tests |

## P2 – API-Konsolidierung

| Maßnahme | Aufwand | Risiko | Breaking Changes | Migration | Teststrategie |
|---|---|---|---|---|---|
| OpenAPI als technische Source of Truth | M | Mittel | Nein, wenn stufenweise | Generierung aus FastAPI als CI Gate | OpenAPI-Diff, schema validation |
| Einheitliches Fehlerformat und correlation ID | M | Mittel | Ja bei externem Consumer | v1 Migrationsvertrag oder additive Felder | 400/401/403/404/422/500-Tests |
| Policy-Matrix pro Endpoint | M | Hoch | Keine Datenwirkung | Jede Operation dokumentieren | Consent-/Capability-/Audit-Matrix |
| Unimplemented Vertragspunkte kennzeichnen | S | Niedrig | Nein | OpenAPI-only oder RFC-Migrationsstatus | Documentation check |

## P3 – Event-Bus-Ausbau

| Maßnahme | Aufwand | Risiko | Breaking Changes | Migration | Teststrategie |
|---|---|---|---|---|---|
| Level 2: vollständiges Outbox-Envelope | M | Mittel | Ja bei Payload-Format | Neue Event-Version | Schema-/Fixture-Tests |
| Level 2: Replay | L | Mittel bis hoch | Nein | Read-only Replay | 100/1000-Event-Fixtures |
| Level 3: Retry/DLQ/Subscriptions | L | Hoch | Ja auf Zustellung | Delivery State-Versionierung | Retry, duplicate, corrupt, unauthorized |
| Level 4: Full Bus | XL | Sehr hoch | Ja | Neu entkoppelte Runtime | Integrations-/stress-/recovery-tests |

## P4 – Optionale Erweiterungen

- Cloud/Sync
- Family
- Plugin Marketplace
- AI/MCP
- external integrations

Diese Punkte bleiben außerhalb des Offline-Slice und dürfen ohne separate
RFC-/Security-/Consent-Entscheidung nicht implementiert werden.

## Teststrategie

1. JSON-Fixtures müssen syntaktisch valid und nach Resource-Typ gruppiert sein.
2. Gültige und ungültige Fixtures werden gegen den künftig versionierten
   HL7-Validator ausgeführt.
3. API-Contract-Test: OpenAPI vs. FastAPI, Request/Response und Error Taxonomy.
4. Consent-/Capability-/Audit-Negativtests bei jeder protected operation.
5. Backup: wrong passphrase, wrong KDF/cipher, modified ciphertext,
   foreign key, schema mismatch, interrupted restore.
6. Event: duplicate delivery, corrupted payload, unknown version, replay,
   DLQ and authorization.
7. Windows: nur synthetische Daten, Offline-Journey und IPC-Abnahme.

## Produktionsgate

Keine Freigabe für echte Gesundheitsdaten, bis P0 und P1 abgeschlossen sind:

- Profile/versionierte ValueSets
- HL7-Validator-Konfiguration
- Terminologie-Lizenzen
- UUID-/Name-/Hash-Entscheidung
- Consent-/Capability-/Audit- und Security-Nachweise
