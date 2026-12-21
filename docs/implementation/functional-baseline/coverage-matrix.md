# Requirement-to-Test Coverage Matrix

Die maschinenlesbare Quelle ist
`backend/tests/fixtures/functional-baseline/v1/requirements.json`. Ergebnisse
beziehen sich auf die tatsächlichen Läufe in `test-execution-report.md`; ein
vorhandener Test ist nicht automatisch ein `PASS`.

`test_levels` nennt die vorhandenen oder geforderten Nachweisebenen. Die
zulässigen Ebenen sind `documented`, `static`, `unit`, `contract`,
`integration`, `native` und `device_e2e`; ihr Auftreten ist kein
Erfolgsclaim. Der `result`, `blocker` und `preservation_gate` derselben Zeile
bestimmen den tatsächlichen Freigabestand. `new_test_or_gap` benennt immer
entweder eine DEL-003-Erweiterung oder die verbleibende Lücke; `domain_owner`
verankert die spätere Verantwortung.

| ID | Funktion | Implementierung | Bestehender Nachweis | Neuer/erweiterter Nachweis | Laufzeit | Ergebnis | Fehler/Blocker | Preservation-Gate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BASE-001 | React/Tauri Shell und Journeys | `frontend-desktop/src/App.tsx` | `frontend-desktop/tests/journey.test.tsx` | DEL-003-Ausführung | Node/Vitest; Windows native separat | PASS | Windows-IPC offen | teilweise |
| BASE-002 | FastAPI `/api/v1` | `backend/lifeledger/app.py` | `test_api.py::test_packaged_api_requires_the_private_host_channel` | – | Python + SQLCipher | PASS | 323er Suite grün; Windows packaged IPC bleibt separat | Linux erfüllt |
| BASE-003 | SQLCipher/Krypto/Blobs | `database.py`, `crypto.py`, `document_blobs.py` | Crypto-, Blob-, SQLCipher-Tests | – | Python + SQLCipher 4.17.0 | PASS | Preflight, Temp/Wrong-Key/Tamper grün; DPAPI separat | Linux erfüllt |
| BASE-004 | Owner/Session | `identity_store.py`, `app.py` | API Owner-/Sessiontests | – | Python + SQLCipher | PASS | Owner, Lock/Unlock, Expiry und Reauth grün | erfüllt |
| BASE-005 | MFA/Passkey/Hello | `passkey_verification.py`, `windows_login.py`, `windows_hello.rs` | Passkey-/Windows-Tests | – | Python + Windows DPAPI | BLOCKED | native Windows-Grenze fehlt | offen |
| BASE-006 | Medical/FHIR/Timeline | `app.py`, `fhir_import.py`, `schema.sql` | CRUD/FHIR-/Timeline-Tests | Golden `patient`, `coverage`, `medication`, `document` Fixtures | Python + SQLCipher | PASS | Runtime CRUD, FHIR, Referenz und Timeline grün | erfüllt |
| BASE-007 | Consent/Capability/Audit/Outbox | `app.py`, `schema.sql`, `nostr_sync.py` | Auth-/Revocationstests | Security-Negativ-Matrix | Python + SQLCipher | PASS | Fail-Closed-/Rollback-/Outbox-Suite grün | erfüllt |
| BASE-008 | Backup/Restore/Replace/Recovery | `streaming_backup.py`, `app.py`, `backup.ts` | Streaming-/API-/Desktoptests | – | Python SQLCipher + Node | PASS | Backend-Killpoints und Desktop-Backup grün | Software erfüllt |
| BASE-009 | Causal Events/Projection | `causal_patient_event.py`, `causal_patient_store.py` | Event-/Storetests | – | Python + SQLCipher | PASS | Replay, Gap, Collision, Quarantäne grün | erfüllt |
| BASE-010 | Pairing/Marmot/Sync | `nostr_sync.py`, Marmot host, SyncWorker | Backend-/Frontend-/Rusttests | Nostr/Marmot-Stufenmatrix | Python/Node/MDK | BLOCKED | Backend 100/100, MDK und reales Geräte-E2E offen | Backend erfüllt |
| BASE-011 | FULL/NEW_ONLY | `nostr_sync.py`, Device Events | Importtests in `test_nostr_sync.py` | – | Python + SQLCipher | PASS | Persistenz, Targeting und Idempotenz grün | Backend erfüllt |
| BASE-012 | OpenAPI | OpenAPI JSON/YAML, Exporter | `test_api.py::test_checked_in_openapi_contract_matches_fastapi` | statischer Contract-Checker/Test | Python + SQLCipher | PASS | Runtime- und statischer Contractcheck grün | v1 erfüllt |
| BASE-013 | Windows Packaging | Windows Workflows, Tauri Config | Workflow und Journey-/IPC-Tests | – | Windows Actions | BLOCKED | PR #35 Windows-Job CANCELLED | offen |
| PRES-001 | Owner/MFA/Session Preserve | Identity/App | API-, Identity-, Passkeytests | – | SQLCipher + Windows | BLOCKED | DB/nativ offen | offen |
| PRES-002 | Consent/Capability/Audit Fail-Closed | App/Nostr | Security Negative Tests | Matrix | SQLCipher | PASS | 46er fokussierte Security-/Storage-/Backup-Suite grün | erfüllt |
| PRES-003 | Medical v1 Semantik | App/OpenAPI | CRUD/OpenAPI-Tests | statischer Clientpfad-Check | SQLCipher/static | PASS | Vollsuite und Contract-Runtime grün | v1 erfüllt |
| PRES-004 | MIME/Größe/Integrität/Viewer | `document_blobs.py`, `documents.ts` | Backend Blob, Frontend Document | – | Python + Node | PASS | – | erfüllt in verfügbarer Umgebung |
| PRES-005 | Atomare Verify/Restore/Replace | Backup/App | Streaming-/Killpoint-/Desktoptests | – | Python SQLCipher + Node | PASS | Software-Killpoints und No-Overwrite grün | Software erfüllt |
| PRES-006 | SQLCipher/Temp/Wrapper | SQLCipher Driver, Windows Wrapper | Engine-/Storage-/Wrappertests | – | SQLCipher 4.17 + Windows | BLOCKED | DEL-004 + DPAPI | offen |
| PRES-007 | Opt-in/device-bound sync | Nostr Sync | Consent-/FULL-Importtests | – | Python SQLCipher | PASS | 100 Nostr/Causal-Tests grün | Backend erfüllt |
| PRES-008 | Replay/Dedupe/Gap/Collision | Causal Store/Event | Causal Tests | Sync Event Fixture | Python SQLCipher | PASS | 100 Nostr/Causal-Tests grün | Backend erfüllt |
| PRES-009 | Pair/Revoke/Epoch/Recovery | Nostr Sync | Pairing-/Revocationstests | Nostr-Marmot-Matrix | Python/MDK | BLOCKED | SQLCipher/MDK | offen |
| PRES-010 | Offline Core | App/Shell | Offline Journey Test | – | DB + Desktop offline | PASS | Backend-Offline-Journey und 74 Desktop-Tests grün | Software erfüllt |
| PRES-011 | Reproduzierbare synthetische Fixtures | `functional-baseline/v1` | – | Fixture-Determinismus/Tampertest | Python | PASS | – | erfüllt |
| PRES-012 | Windows Lifecycle | Tauri/Workflow | Packaged sidecar, Journey | – | Windows | BLOCKED | kein Windows-Lauf | offen |
| PRES-013 | API/Client Breaking Gate | OpenAPI/API Client | OpenAPI Runtime-Test | Static checker | Python/static + SQLCipher | BLOCKED | Runtime/Old-New-Matrix offen | offen |
| PRES-014 | i18n/DST/A11y/Responsive | Frontend | Journey Fixtures | – | Browser/OS | BLOCKED | keine vollständige Abnahmesuite | offen |
| PRES-015 | Cross-Account/Role Isolation | Nostr/Identity | begrenzter Targeted-Recipient-Test | – | Multi-account | BLOCKED | vollständige Isolation fehlt | offen |
| PRES-016 | Document Safe Boundary | zukünftige Architecture | – | – | future implementation | BLOCKED | nicht implementiert | Future gate |
| PRES-017 | Hostile Module Isolation | zukünftiger Module Host | – | – | future WASM runtime | BLOCKED | nicht implementiert | Future gate |
| PRES-018 | Secret/Health Canary Scans | App/Nostr | Diagnostics Redaction | – | platform-wide | BLOCKED | plattformweite Senken fehlen | offen |
| PRES-019 | Restore Killpoints preserve active state | App/Backup | Interrupted Replace/Recovery | – | SQLCipher | BLOCKED | Software-Killpoints grün; Domain-Rotation/Power-Loss bleibt offen | Software erfüllt, Gesamtgate offen |
| PRES-020 | P0 Trace + positive/negative/replay | Requirement Manifest | vorhandene P0 suites | Matrix-Existenz-/Pfadtest | Python/static | PASS | keine Produkt-P0-Änderung in DEL-003 | erfüllt für diesen PR |

## Owner- und Nachweisstufen

| ID | Zukünftiger Domain Owner | Erfasste Testebenen | Neuer Test / expliziter Gap |
| --- | --- | --- | --- |
| BASE-001 | App Host / module registry UI | documented, unit, integration | Desktop-Journeys ausgeführt; Windows-IPC bleibt Gap. |
| BASE-002 | Platform API | documented, static, contract | Statischer und Linux-Runtime-Check grün; packaged Windows IPC bleibt Gap. |
| BASE-003 | Storage / Key Broker | documented, unit, integration | Gepinnter SQLCipher-/Crypto-/Blob-Lauf grün; Windows-Wrapper bleibt Gap. |
| BASE-004 | Identity Service | documented, integration | Owner-/Session-/Expiry-Runtime grün; Windows-nativ bleibt separat. |
| BASE-005 | Identity / Step-up | documented, unit, integration, native | Passkey-Unit ausgeführt; Hello/DPAPI Gap. |
| BASE-006 | VitaFabric | documented, static, integration | Medizin-Fixtures sowie CRUD/FHIR/Timeline-Runtime grün. |
| BASE-007 | Policy / Identity / Platform Audit | documented, integration | Fail-Closed-/Audit-/Outbox-Runtime grün. |
| BASE-008 | Storage / Backup | documented, unit, integration | Desktop und Backend-Integrity/Killpoints grün; Power-Loss separat. |
| BASE-009 | Domain Sync | documented, unit, integration | Event und persistierter Store/Replay grün. |
| BASE-010 | Internal Device Sync / Messenger adapters | documented, unit, integration, native, device_e2e | Ebenen strikt getrennt; MDK/Windows/2-Geräte Gap. |
| BASE-011 | Internal Device Sync | documented, integration | FULL/NEW_ONLY-Targeting und Idempotenz ausgeführt. |
| BASE-012 | API Owner | documented, static, contract, integration | Vollfingerprint, Clientcheck und FastAPI-Runtime grün. |
| BASE-013 | Release / Service Lifecycle | documented, native | Aktueller Windows-/Installer-Nachweis Gap. |
| PRES-001 | Identity / Step-up | documented, unit, integration, native | Linux-Session/MFA grün; Windows Hello/DPAPI Gap. |
| PRES-002 | Policy / Platform Audit | documented, integration | Fail-Closed-Matrix und fokussierte Runtime ausgeführt. |
| PRES-003 | VitaFabric / API Owner | documented, static, contract, integration | Statischer und medizinischer Runtime-Contract grün. |
| PRES-004 | VitaFabric / Document owner | documented, unit, integration | MIME/Viewer/Blob PASS im verfügbaren Umfang. |
| PRES-005 | Storage / Backup | documented, unit, integration, native | Software-Killpoints grün; Windows/Power-Loss Gap. |
| PRES-006 | Storage / Key Broker | documented, integration, native | Linux-SQLCipher grün; Windows-DPAPI Gap. |
| PRES-007 | Internal Device Sync | documented, integration | Device-bound/FULL-Tests im Backend grün. |
| PRES-008 | Domain Sync | documented, unit, integration | Causal Unit und persistierter Replay grün. |
| PRES-009 | Internal Device Sync | documented, integration, native, device_e2e | Backend-Pairing grün; MDK/Windows/2-Geräte Gap. |
| PRES-010 | LifeLedger / Local Runtime | documented, integration | Backend-Offline-Journey und 74 Desktop-Tests grün. |
| PRES-011 | Test Architecture / Quality | documented, unit, contract | Versionierte Hash-Fixtures und Mutationstests. |
| PRES-012 | Desktop / Release Lifecycle | documented, unit, native | Frontend von Windows-Lifecycle strikt getrennt. |
| PRES-013 | API Owner / Client owners | documented, static, contract | Vollfingerprint und v1-Runtime grün; Alt-/Neu-Client-Matrix Gap. |
| PRES-014 | Client owners / UX | documented, unit, integration | DST/A11y/Responsive Gap. |
| PRES-015 | Internal Device Sync / Messenger / Relay | documented | Vollständige Cross-Account-/Role-Isolation Gap. |
| PRES-016 | Document Safe / VitaFabric | documented | Document Safe nicht implementiert; Gap. |
| PRES-017 | Module Host / Plugin Runtime | documented | Feindlicher WASM-Host nicht implementiert; Gap. |
| PRES-018 | Platform Security / Observability | documented, integration | Fokussierte Redaction; plattformweiter Canary-Scan Gap. |
| PRES-019 | Storage / Backup / Security | documented, integration, native | Software-Killpoints grün; Rotation/Power-Loss Gap. |
| PRES-020 | Test Architecture / Quality | documented, static, contract | Vollständige 33-ID-Trace und Selektor-/Metadatenprüfung. |
