# Requirement-to-Test Coverage Matrix

Die maschinenlesbare Quelle ist
`backend/tests/fixtures/functional-baseline/v1/requirements.json`. Ergebnisse
beziehen sich auf die tatsächlichen Läufe in `test-execution-report.md`; ein
vorhandener Test ist nicht automatisch ein `PASS`.

| ID | Funktion | Implementierung | Bestehender Nachweis | Neuer/erweiterter Nachweis | Laufzeit | Ergebnis | Fehler/Blocker | Preservation-Gate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BASE-001 | React/Tauri Shell und Journeys | `frontend-desktop/src/App.tsx` | `frontend-desktop/tests/journey.test.tsx` | DEL-003-Ausführung | Node/Vitest; Windows native separat | PASS | Windows-IPC offen | teilweise |
| BASE-002 | FastAPI `/api/v1` | `backend/lifeledger/app.py` | `test_api.py::test_packaged_api_requires_the_private_host_channel` | – | Python + SQLCipher | BLOCKED | `sqlcipher3` fehlt | offen |
| BASE-003 | SQLCipher/Krypto/Blobs | `database.py`, `crypto.py`, `document_blobs.py` | Crypto-, Blob-, SQLCipher-Tests | – | Python + SQLCipher 4.17.0 | BLOCKED | gepinnter Driver/CLI fehlt; reine Krypto/Blob-Teile PASS | offen |
| BASE-004 | Owner/Session | `identity_store.py`, `app.py` | API Owner-/Sessiontests | – | Python + SQLCipher | BLOCKED | DB-Import scheitert | offen |
| BASE-005 | MFA/Passkey/Hello | `passkey_verification.py`, `windows_login.py`, `windows_hello.rs` | Passkey-/Windows-Tests | – | Python + Windows DPAPI | BLOCKED | native Windows-Grenze fehlt | offen |
| BASE-006 | Medical/FHIR/Timeline | `app.py`, `fhir_import.py`, `schema.sql` | CRUD/FHIR-/Timeline-Tests | Golden `patient`, `coverage`, `medication`, `document` Fixtures | Python + SQLCipher | BLOCKED | Runtime CRUD nicht ausführbar | offen |
| BASE-007 | Consent/Capability/Audit/Outbox | `app.py`, `schema.sql`, `nostr_sync.py` | Auth-/Revocationstests | Security-Negativ-Matrix | Python + SQLCipher | BLOCKED | DB-Suite nicht gesammelt | offen |
| BASE-008 | Backup/Restore/Replace/Recovery | `streaming_backup.py`, `app.py`, `backup.ts` | Streaming-/API-/Desktoptests | – | Python SQLCipher + Node | BLOCKED | Backend-Teil blockiert; Desktop PASS | offen |
| BASE-009 | Causal Events/Projection | `causal_patient_event.py`, `causal_patient_store.py` | Event-/Storetests | – | Python + SQLCipher | BLOCKED | Eventtests PASS, Store blockiert | offen |
| BASE-010 | Pairing/Marmot/Sync | `nostr_sync.py`, Marmot host, SyncWorker | Backend-/Frontend-/Rusttests | Nostr/Marmot-Stufenmatrix | Python/Node/MDK | BLOCKED | SQLCipher und externer MDK fehlen | offen |
| BASE-011 | FULL/NEW_ONLY | `nostr_sync.py`, Device Events | Importtests in `test_nostr_sync.py` | – | Python + SQLCipher | BLOCKED | DB-Suite nicht gesammelt | offen |
| BASE-012 | OpenAPI | OpenAPI JSON/YAML, Exporter | `test_api.py::test_checked_in_openapi_contract_matches_fastapi` | statischer Contract-Checker/Test | Python | BLOCKED | statisch PASS, Runtime-Generierung blockiert | offen |
| BASE-013 | Windows Packaging | Windows Workflows, Tauri Config | Workflow und Journey-/IPC-Tests | – | Windows Actions | BLOCKED | PR #35 Windows-Job CANCELLED | offen |
| PRES-001 | Owner/MFA/Session Preserve | Identity/App | API-, Identity-, Passkeytests | – | SQLCipher + Windows | BLOCKED | DB/nativ offen | offen |
| PRES-002 | Consent/Capability/Audit Fail-Closed | App/Nostr | Security Negative Tests | Matrix | SQLCipher | BLOCKED | nicht laufend ausgeführt | offen |
| PRES-003 | Medical v1 Semantik | App/OpenAPI | CRUD/OpenAPI-Tests | statischer Clientpfad-Check | SQLCipher/static | BLOCKED | Runtime blockiert | offen |
| PRES-004 | MIME/Größe/Integrität/Viewer | `document_blobs.py`, `documents.ts` | Backend Blob, Frontend Document | – | Python + Node | PASS | – | erfüllt in verfügbarer Umgebung |
| PRES-005 | Atomare Verify/Restore/Replace | Backup/App | Streaming-/Killpoint-/Desktoptests | – | Python SQLCipher + Node | BLOCKED | Backend-Killpoints offen | offen |
| PRES-006 | SQLCipher/Temp/Wrapper | SQLCipher Driver, Windows Wrapper | Engine-/Storage-/Wrappertests | – | SQLCipher 4.17 + Windows | BLOCKED | DEL-004 + DPAPI | offen |
| PRES-007 | Opt-in/device-bound sync | Nostr Sync | Consent-/FULL-Importtests | – | Python SQLCipher | BLOCKED | DB-Suite nicht gesammelt | offen |
| PRES-008 | Replay/Dedupe/Gap/Collision | Causal Store/Event | Causal Tests | Sync Event Fixture | Python SQLCipher | BLOCKED | Store nicht gesammelt | offen |
| PRES-009 | Pair/Revoke/Epoch/Recovery | Nostr Sync | Pairing-/Revocationstests | Nostr-Marmot-Matrix | Python/MDK | BLOCKED | SQLCipher/MDK | offen |
| PRES-010 | Offline Core | App/Shell | Offline Journey Test | – | DB + Desktop offline | BLOCKED | Integration nicht ausführbar | offen |
| PRES-011 | Reproduzierbare synthetische Fixtures | `functional-baseline/v1` | – | Fixture-Determinismus/Tampertest | Python | PASS | – | erfüllt |
| PRES-012 | Windows Lifecycle | Tauri/Workflow | Packaged sidecar, Journey | – | Windows | BLOCKED | kein Windows-Lauf | offen |
| PRES-013 | API/Client Breaking Gate | OpenAPI/API Client | OpenAPI Runtime-Test | Static checker | Python/static + SQLCipher | BLOCKED | Runtime/Old-New-Matrix offen | offen |
| PRES-014 | i18n/DST/A11y/Responsive | Frontend | Journey Fixtures | – | Browser/OS | BLOCKED | keine vollständige Abnahmesuite | offen |
| PRES-015 | Cross-Account/Role Isolation | Nostr/Identity | begrenzter Targeted-Recipient-Test | – | Multi-account | BLOCKED | vollständige Isolation fehlt | offen |
| PRES-016 | Document Safe Boundary | zukünftige Architecture | – | – | future implementation | BLOCKED | nicht implementiert | Future gate |
| PRES-017 | Hostile Module Isolation | zukünftiger Module Host | – | – | future WASM runtime | BLOCKED | nicht implementiert | Future gate |
| PRES-018 | Secret/Health Canary Scans | App/Nostr | Diagnostics Redaction | – | platform-wide | BLOCKED | plattformweite Senken fehlen | offen |
| PRES-019 | Restore Killpoints preserve active state | App/Backup | Interrupted Replace/Recovery | – | SQLCipher | BLOCKED | Killpoints nicht ausgeführt | offen |
| PRES-020 | P0 Trace + positive/negative/replay | Requirement Manifest | vorhandene P0 suites | Matrix-Existenz-/Pfadtest | Python/static | PASS | keine Produkt-P0-Änderung in DEL-003 | erfüllt für diesen PR |
