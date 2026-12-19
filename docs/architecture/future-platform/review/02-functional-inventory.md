# Functional Inventory

## Purpose

Inventar aller erkennbaren aktuellen Fähigkeiten mit Eigentümer,
Schnittstellen, Persistenz, Tests, Kompatibilitätsanforderungen und
Migrationsrisiken. „Code vorhanden“ ist nicht mit „funktioniert“ gleichgesetzt.

## Scope

Bestand am Commit `9801411167ca81f22144567b83f784433b7a98bc`. Historische
Owner-/Windows-Abnahmen werden nur als historisch bezeichnet. Capabilities mit
reiner Dokumentevidenz sind `SPECIFIED`, `PROPOSED` oder `PLACEHOLDER`.

## Evidence

Primärquellen sind die jeweils verlinkten Code-, Test-, Schema- und
Workflow-Dateien. Ein Cross-Check der aktuellen Umgebung ist in
[01-repository-baseline.md](01-repository-baseline.md) dokumentiert.

## Findings

| ID | Beschreibung und Status | Eigentümer / Implementierung | Öffentliche Interfaces | Persistenz | Tests / Verifikation | Kompatibilität / Migrationsrisiko |
| --- | --- | --- | --- | --- | --- | --- |
| CAP-01 | Lokaler Desktop-/API-Start. `IMPLEMENTED`; aktuelle Linux-/Web-Basisverifikation, native Windows-Verifikation offen. | `frontend-desktop` hostet [Tauri Main](../../../../frontend-desktop/src-tauri/src/main.rs); `backend/lifeledger` enthält [CLI/API](../../../../backend/lifeledger/app.py). | Tauri-Shell, lokale HTTPS-Kommunikation, Port-/Pfad-/Dev-Mode-Umgebungsvariablen. | API-/DB-Pfade, temporäre Prozessinformationen, lokale Log-/Buildartefakte. | Desktop 74 Tests und Build im Review erfolgreich; Windows Installer/Sidecar `UNVERIFIED`. | TLS-/IPC-/Prozessvertrag, Windows 10/11, lokale Ports, Tauri-API; Adapter erforderlich bei Service- oder Hostwechsel. |
| CAP-02 | Owner-Setup, Unlock, Lock, Session. `IMPLEMENTED`; aktuelle Backend-Ausführung blockiert. | [app.py](../../../../backend/lifeledger/app.py), [identity_store.py](../../../../backend/lifeledger/identity_store.py), [crypto.py](../../../../backend/lifeledger/crypto.py). | `GET/POST /api/v1/owner/*`, Bearer Token. | `identity_owner`, `metadata`; Bootstrap-Wrapper; ephemeral 30-Min.-Session. | `test_api.py`, `test_identity_store.py`, `test_crypto.py`; `UNVERIFIED` wegen Treiber. | KDF-, Identitäts-, Sitzungs- und Bootstrapformat; Änderungen benötigen parallele Login-/Recovery-Pfade. |
| CAP-03 | Passwort, TOTP, Passkey und Windows Hello. `IMPLEMENTED` als mehrere eng gekoppelte Pfade; Plattformverifikation offen. | `totp.py`, `passkey_*.py`, `windows_login.py`, `windows_key_wrapper.py`; Tauri-Rust-Kommandos. | Owner-/MFA-Routen, Windows-spezifische Host-APIs, TOTP/Passkey-Daten. | Identity-, Recovery-/Credential-State, lokale Keywrapper. | Spezialisierte Backend-Tests vorhanden; `UNVERIFIED`; Web/Auth-UI-Tests teilweise in Desktop-Suite. | Credential- und Recovery-Formate; OS-Bindung; Verlust-/Rollbackrisiko bei Wrapper- oder KDF-Wechsel. |
| CAP-04 | Lokaler Health Record: Patient, Dokument, Medikament, Timeline. `IMPLEMENTED`; begrenzt auf synthetische drei FHIR-Ressourcen. | VitaFabric-nahe Gatewaylogik in [app.py](../../../../backend/lifeledger/app.py), FHIR in [fhir_import.py](../../../../backend/lifeledger/fhir_import.py). | `/patients`, `/documents`, `/medication-statements`, `/timeline`, GET/POST `/api/v1`. | Verschlüsselte Ressourcen, FHIR-IDs, Dokumentreferenzen, Zeitstempel. | API- und Desktop-Journey-Tests vorhanden; Desktop-Journey aktuell bestanden, Backend `UNVERIFIED`. | FHIR-Profile, IDs, Endpunkte, Fehlerobjekte und Such-/Sortiersemantik. Migration bei Erweiterung auf weitere FHIR-Typen. |
| CAP-05 | Dokumentimport und lokaler Viewer. `IMPLEMENTED`; aktuelle 12 Node-Tests bestanden. | [document_blobs.py](../../../../backend/lifeledger/document_blobs.py), [Frontend-Dokumentlogik](../../../../frontend-desktop/src/documents.ts). | Import, Blobabruf, MIME-/Encoding-Nachweis, lokale Preview-URL. | Separat AES-GCM-verschlüsselte Blobs, verschlüsselte Metadaten. | PDF/PNG/Text- und Dateityptests aktuell bestanden; Backend-Importtest offen. | Blobformat/AAD, Größenlimits, temporäre URLs und Base64-IPC; Speicher-/Timing-Risiko. |
| CAP-06 | Consent und Capability Enforcement. `IMPLEMENTED`, enger Slice; aktuelle Backend-Ausführung offen. | Gateway-Checks in `app.py`; Tabellen in [schema.sql](../../../../backend/lifeledger/schema.sql). | `/consent/revoke`; implizit vor jeder geschützten API-Operation. | `consent`, `capability_grants`, Auditdaten. | Backend-API-Tests; `UNVERIFIED`. | Reihenfolge Identity/Consent/Capability; widerrufene Zustände und vorhandene Sessions müssen fail-closed migriert werden. |
| CAP-07 | Verschlüsselte lokale SQLCipher-Speicherung. `IMPLEMENTED`; Standard-Testinstallation nicht reproduzierbar. | [database.py](../../../../backend/lifeledger/database.py), [schema.sql](../../../../backend/lifeledger/schema.sql), [sqlcipher_driver.py](../../../../backend/lifeledger/sqlcipher_driver.py). | Interne Repository-/Transaktionsschnittstellen; keine direkte DB-API für UI/Plugins. | SQLCipher-DB, WAL/SHM/Journal/Temp je Laufzeit, Bootstrap und Blobs. | Storage-/Engine-Tests vorhanden; `UNVERIFIED` wegen fehlender Dependency. | Schema-, Cipher-, Key-/Bootstrap- und SQLCipher-Versionsrisiko; Backup und Restore hart gekoppelt. |
| CAP-08 | Schema-Metadaten und Migration 002. `PARTIALLY_IMPLEMENTED`. | [database.py](../../../../backend/lifeledger/database.py), [002_sprint02_migration.sql](../../../../backend/lifeledger/migrations/002_sprint02_migration.sql). | Interne Initialisierung/Versionsprüfung. | `metadata`, `coverages`, Schemaindex. | Keine ausgeführte Upgrade-/Downgrade-Suite nachgewiesen. | Generischer Migrationsrunner, atomare Unterbrechung, Downgrade, Restore und Rollback fehlen. |
| CAP-09 | Verschlüsseltes Backup/Restore/Recovery. `IMPLEMENTED`; Plattform-/Großdateiverifikation offen. | [streaming_backup.py](../../../../backend/lifeledger/streaming_backup.py), Backend-Routen und Frontend-Backupmodul. | Datei sichern, gespeicherte Backups, Validate, Restore, Replace, Recover. | Backupformat, DB-Snapshot, Blobmanifest, Backup-Passphrase, Audit-History. | 3 Backup-Node-Tests und Backend-Tests vorhanden; Desktop-Backup-Tests bestanden, Backend `UNVERIFIED`. | Formatversion, Owner-/Key-Bindung, Recovery, freie Diskfläche, atomare Publication, Unterbrechung und Altformat-Restore. |
| CAP-10 | Audit und Outbox. `IMPLEMENTED` innerhalb des Slice. | Tabellen/Transaktionen in `schema.sql` und `app.py`. | Keine eigenständige öffentliche Admin-API; Audit wird als Nebenwirkung erzeugt. | Verschlüsselte Audit-/Outbox-Payloads. | API-/Security-Negativtests vorhanden; `UNVERIFIED`. | Auditsemantik, Retention, Delivery, Löschung und Fehlerverhalten trennen. |
| CAP-11 | Causaler Patient-Eventgraph und Projektion. `PARTIALLY_IMPLEMENTED`. | `causal_patient_event.py`, `causal_graph.py`, `causal_patient_projection.py`, `causal_patient_store.py`. | Bibliotheks-/Store-Methoden; nicht gleichbedeutend mit allgemeiner Produkt-API. | Event-/Graph-/Projektions-/Quarantäne-/Outbox-State. | Spezialisierte Python-Tests vorhanden; `UNVERIFIED`. | Eventformat, Signatur, Replay, Konfliktregeln, Schlüsselrotation und Projektionseindeutigkeit. |
| CAP-12 | Nostr/Marmot-Zwei-Geräte-Sync. `PARTIALLY_IMPLEMENTED`, experimentell. | [nostr_sync.py](../../../../backend/lifeledger/nostr_sync.py), Marmot-Host, `SyncWorker.tsx`, `CausalDevices.tsx`. | Lokale Sync-/Device-Endpunkte und relaybezogene UI-Konfiguration. | Geräte-/Revocation-/Sync-/Eventzustand; externe Relays. | Backend-, React- und Rust-Tests vorhanden; Desktop-Tests aktuell bestanden; Rust/Backend `UNVERIFIED`. | Protokollversion, Relayverfügbarkeit, Quoten, Anti-Entropy, Offline/Replay, Revocation und Datenschutz. |
| CAP-13 | FHIR-Export/Strukturvalidierung. `PARTIALLY_IMPLEMENTED`. | `app.py`, `fhir_import.py`, Profile/Fixtures. | FHIR-nahe API-Payloads und Exportroute. | FHIR-Payloads innerhalb verschlüsselter Ressourcen. | Fixture-Validator aktuell bestanden; keine ausgeführte HL7-Profilkonformitätsprüfung. | FHIR-R4-Canonicalität, Extensions, Terminologie, Profil-/Paket-Pinning, Validatorversion. |
| CAP-14 | Plugin-/App-Runtime. `PLACEHOLDER`. | [plugins/README](../../../../plugins/README.md), Draft-RFCs. | RFC-Entwürfe, kein belastbarer Manifest-/WIT-/SDK-Vertrag im Code. | Keine. | Keine. | Plug-in-Isolation, Lifecycle, Versionierung, Signatur, Sandbox, Limits, UI und DB-Schutz fehlen. |
| CAP-15 | LifeWeaver/AI/MCP. `PLACEHOLDER`. | [lifeweaver](../../../../platform/lifeweaver/). | Nur Konzepte/Draft-RFCs. | Keine. | Keine. | Optionalität muss vertraglich durchgesetzt sein; Datenfluss darf nicht in einen Pflicht-Cloudpfad umschlagen. |
| CAP-16 | Mobile/Web/Home Assistant. `PLACEHOLDER`. | jeweilige README-/Integrationspfade. | Keine ausführbaren Interfaces. | Keine. | Keine. | Neue Clients müssen bestehende API-, Consent-, Offline- und Security-Verträge übernehmen, nicht direkt auf Storage zugreifen. |

## Risks

- Keine Aussage `functional` ersetzt eine aktuelle Plattformabnahme.
- Fehlende SQLCipher-Installation blockiert einen Teil der Backend-Regressions.
- Testnamen können vorhandene Implementierungsabsicht belegen, aber nicht die
  erfolgreiche, aktuelle Ausführung.
- Backup, Schlüssel und Schema sind stark gekoppelt: additive Erweiterung ist
  möglich, Umbau von Key-Domänen ist potenziell brechend.
- Der synthetische Syncpfad kann durch externe Relays und MCP-/Pluginideen
  leicht in eine nicht optionale Cloud-Abhängigkeit übergehen.

## Recommendations

1. Für jede Capability einen eigenen Contract-/Characterization-Test-Owner
   eintragen.
2. Öffentliche API und Backupformat mit Version, Golden Fixtures und
   Kompatibilitätsadapter absichern.
3. Allokation, Timing und Abbruchverhalten für 100-MiB-Dokumente und 10-GiB-
   Backups als messbare Gates definieren.
4. `UNVERIFIED` erst nach erfolgreicher, aktueller Ausführung auf
   Referenzplattformen herabstufen.

## Open questions

- Welche Capabilities des synthetischen Syncpfads gehören dauerhaft zum
  Produkt, und welche sind nur Experimente?
- Welche Legacy-Backups/Synthetic-DBs müssen tatsächlich unterstützt werden?
- Ist `coverages` eine produktive Capability oder ein Sprint-02-Vorläufer?
- Welche Desktop-Funktionen gelten als verpflichtende Kompatibilität zur
  Migration auf eine Platform Shell?

## Acceptance criteria

- Jede Capability hat Eigentümer, Implementierung, Interface, Persistenz,
  Teststatus, Kompatibilitätsanforderung und Risiko.
- Kein Platzhalter wird als implementiert geführt.
- Aktuelle Testausführung und historische Abnahme sind getrennt.
- Fehlgeschlagene Erfassung ist als Dependency-/Setup-Problem, nicht als
  Funktionsregression, bezeichnet.
