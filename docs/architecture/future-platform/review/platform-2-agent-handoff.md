# Platform 2.0: Architecture Preflight & Agent Handoff

## 1. Document Control: Version, Datum, Branch, Commit, Status

| Feld | Wert |
| --- | --- |
| Dokument | LifeLedger Platform 2.0 Architecture Preflight & Agent Handoff |
| Version | 1.0 |
| Datum | 2026-12-20 |
| Branch | `main` |
| Aktueller Commit | `a5e75ccb317d50dfdf7ffd9f2e2df41dc0405868` |
| Historische Funktionsreferenz | `09c65c3a88a30924a990571317997f622f5be816` |
| Historische Referenz / Datum | `docs: add phase 1 architecture assessment`, 2026-12-19T23:34:05Z |
| Dokumentstatus | `REVIEWED / PROPOSED / NOT AN ACCEPTED ADR` |
| Agent-Readiness | `READY_WITH_CONDITIONS` |
| Scope | Architekturvorprüfung, Verhaltensbaseline, Funktionserhalt, Governance- und Handoff-Anforderungen |
| Geändertes Artefakt | ausschließlich diese Datei |

### Quellen- und Statusmodell

| Status | Bedeutung in diesem Dokument |
| --- | --- |
| `VERIFIED_WORKING` | Implementierung und mindestens ein relevanter Lauf wurden am aktuellen Commit tatsächlich erfolgreich ausgeführt. |
| `IMPLEMENTED_UNVERIFIED` | Ausführbarer Quellcode und Tests sind vorhanden; der relevante aktuelle Lauf konnte wegen Umgebung, Treiber, Plattform oder externem Workspace nicht nachgewiesen werden. |
| `PARTIALLY_IMPLEMENTED` | Nur ein begrenzter Teil der behaupteten Fähigkeit ist implementiert oder nachgewiesen. |
| `EXPERIMENTAL` | Ein Test-/Prototyppfad besteht, ist aber ausdrücklich nicht freigegeben oder nicht produktionsreif. |
| `DOCUMENTED_ONLY` | Nur Spezifikation, RFC, ADR-Vorschlag oder Platzhalter ist vorhanden. |
| `MISSING` | Weder belastbarer Code noch belastbarer Vertrag nachgewiesen. |
| `BLOCKED` | Umsetzung oder Verifikation ist ohne eine explizite Entscheidung, Abhängigkeit oder Sicherheitsgrenze nicht zulässig. |

Vorhandene Tests zählen nicht automatisch als bestandene Tests. Historische Abnahmen,
aktuelle lokale Läufe, Windows-CI-Definitionen und Dokumentstatus werden getrennt
behandelt. Alle vorhandenen funktionalen und technischen Daten sind als
synthetisch zu behandeln; echte Gesundheitsdaten sind nicht freigegeben.

### Dokumentenhierarchie und Scope

Verbindlich ist die Repository-Governance aus `.github/copilot-instructions.md`:
Contracts, akzeptierte ADRs, akzeptierte RFCs, Spezifikationen, aktive Sprints,
Roadmaps, bestehender Code und zuletzt Annahmen. `docs/architecture/future-platform/`
ist laut `README.md` ein vorgeschlagenes Ergänzungspaket und überschreibt
bestehende Contracts nicht. RFC- und ADR-Drafts sind weder Annahme noch
Implementierungsnachweis. Die vorhandenen Contracts behalten ihren Scope „First
Offline Slice“ oder „owner-approved engineering contract“.

## 2. Executive Summary

LifeLedger besitzt am aktuellen Commit einen ausführbaren, aber eng begrenzten
Windows-Health-Slice mit React/TypeScript, Tauri 2, FastAPI, gepinnter
SQLCipher-Speicherung, FHIR-nahem Gateway, Authentifizierung, Backup/Restore und
einem experimentellen Nostr/Marmot-Zwei-Gerätepfad. Der Desktop- und
FHIR-Fixture-Baseline-Nachweis ist am aktuellen HEAD reproduzierbar. Der
Backend-, Native-Windows- und Rust/Marmot-Nachweis ist nicht vollständig
reproduziert; insbesondere verlangt `backend/lifeledger/database.py` exakt den
gepinnnten SQLCipher-Build 4.17.0 und sichere Temp-Optionen. Ein nicht passender
Treiber darf deshalb nicht als grüne Backend-Baseline interpretiert werden.

Die Zielvision erweitert LifeLedger von einer medizinischen Anwendung zu einer
modularen Security-, Privacy- und Self-Sovereignty-Plattform. Diese Erweiterung
ist nur zulässig, wenn Health-Daten weiterhin ausschließlich durch VitaFabric
und FHIR-R4-Verträge laufen, während nicht-medizinische Domänen eigene Owner,
Schemas, Key-Domänen und APIs erhalten. Contacts, Calendar und Tasks müssen
nach der verbindlichen Auftraggebervorgabe als unabhängige Shared Personal
Information Services modelliert werden; Office ist ausschließlich die primäre
Benutzeroberfläche. Diese Vorgabe ist in diesem Dokument formalisiert, aber
bewusst nicht als angenommener RFC/ADR markiert.

**Gesamturteil:** `READY_WITH_CONDITIONS`. Das Dokument ist als alleinstehender
Kontext an einen nachfolgenden Agent übergebbar. Feature- oder Security-Code ist
jedoch erst nach den P0-Beschlüssen und reproduzierbaren Baseline-Gates zulässig.
Ein Agent darf in der ersten Phase nur Spezifikationen, Charakterisierungstests,
Threat Model, Contract-Deltas und nicht-destruktive Infrastruktur vorbereiten.

Die wichtigsten P0-Blocker sind:

1. formale Governance-Überführung von Modell A;
2. eindeutige Domain-Owner und Verträge für Contacts, Calendar und Tasks;
3. reproduzierbare Backend-/Windows-Baseline mit dem gepinnten SQLCipher-Build;
4. Threat Model und Prozess-/IPC-/TCB-Grenzen;
5. konfliktfreie Schlüsselhierarchie und Vault-Isolation;
6. getrennte Nostr-/Marmot-Rollen, Identitäten, Berechtigungen und Protokollprofile;
7. Collaboration-, Invitation-, Offline-Konflikt- und Revocation-Verträge.

## 3. Confirmed Product Vision

`PLAT-001` **Plattform statt Medical-only-App.** LifeLedger wird eine
Local-First-, Privacy- und Self-Sovereignty-Plattform für persönliche Daten,
Identitäten, Kommunikation und Zusammenarbeit. Kein lokaler Kernpfad darf von
Cloud, Relay, VPN, AI oder externem Dienst abhängen.

`PLAT-002` **LifeLedger App.** Die App bündelt Medical, Office, Messenger,
Password Safe und Document Safe als Benutzeroberflächen bzw. domänenspezifische
Module. Die UI-Struktur darf keine Datenhoheit erzeugen.

`PLAT-003` **Medical-Boundary.** Patient, MedicationStatement,
DocumentReference, Coverage, Timeline und weitere Gesundheitsintegrationen
bleiben unter VitaFabric-/FHIR-R4-Verträgen. LifeLedger, Office, Document Safe
oder Plugins dürfen VitaFabric nicht umgehen.
Belege: `rfc/0013-vitafabric-data-contracts-and-fhir-governance.md`,
`rfc/0014-core-runtime-platform-boundaries.md`,
`specifications/contracts/platform/patient.md`,
`specifications/contracts/platform/documentreference.md`,
`specifications/contracts/platform/medicationstatement.md`.

`PLAT-004` **LifeLedger Service.** VPN/Tor/Netzwerk-Privacy, Notification,
optionaler Relay, Hintergrundjobs und Connector-Lifecycle sind optionale,
betriebssystemgebundene Service-Module. Systemprivilegien erfordern gesonderte
OS-Zustimmung, separate Identität und Fail-Closed-Verhalten.

`PLAT-005` **Erweiterbarkeit.** Eigene und fremde Module nutzen versionierte,
capability- und consent-gesteuerte APIs. Ein Manifest deklariert, gewährt aber
nicht. Untrusted UI/Logik erhält keine Rohschlüssel, direkten Datenbank- oder
beliebigen Netzwerkzugriff.

`PLAT-006` **Self-Sovereignty.** Nutzer kontrollieren Daten, Identitäten,
Schlüssel, externe Kopien, Transportprofile und Export/Restore. Ein extern
gespeichertes Ciphertext-Objekt, Relay-Event oder NAS-Backup ist weder
Freigabe noch Datenzugriff.

`PLAT-007` **Keine funktionale Regression.** Vorhandene Owner-, MFA-, Session-,
Health-, Dokument-, Backup-, Audit-, Outbox- und experimentelle
Sync-Fähigkeiten dürfen nicht entfernt werden, bevor Charakterisierung,
Adapter und Ersatz nachgewiesen sind. Synthetische Datenbestände, Testschlüssel,
Testkopplungen und nicht freigegebene Formate dürfen bei nachvollziehbarer
Neuinitialisierung ersetzt werden.

## 4. Confirmed Architecture Decisions

Die folgenden Einträge unterscheiden verbindliche Scope-Vorgaben, bestehende
Akzeptanz und noch offene Plattformentscheidungen.

| ID | Entscheidung / Vorgabe | Status und Governance |
| --- | --- | --- |
| `DEC-001` | Health-Daten gehören VitaFabric und verwenden FHIR R4, wo Health-Semantik gefordert ist. | Bestehender architektonischer Vertrag; Vertrags- und RFC-Kontext in `rfc/0013-*`, `rfc/0014-*`, `specifications/contracts/*`. |
| `DEC-002` | Client owns encrypted storage; kein Direktzugriff auf Host-/Health-DB durch Apps/Plugins. | `ADR-0004` ist Accepted; `specifications/storage/client_owned_encrypted_storage_v1.md` ist owner-approved, jedoch mit offenen Implementierungs-/Abnahmegates. |
| `DEC-003` | Bestehender First Offline Slice bleibt gegen die genehmigten Contracts kompatibel. | Security, API, Patient, DocumentReference, MedicationStatement und Event Bus sind „Approved For First Offline Slice“, nicht plattformweit akzeptiert. |
| `DEC-004` | Contacts, Calendar und Tasks sind eigenständige Shared Personal Information Services. Office ist primäre UI, kein Datenowner. | Verbindliche Auftraggebervorgabe für die Zielvision. Im Repository noch kein akzeptierter RFC/ADR oder Contract. Formalisierung erforderlich; siehe `SHARED-*` und `OAD-PLAT-003`. |
| `DEC-005` | Gemeinsame Speicherung impliziert keine gemeinsame Freigabe. Zugriff erfordert mindestens Identity, anwendbaren Consent/Purpose und Capability. | Zielvorgabe; bestehende Health-Checks: `backend/lifeledger/app.py`, Tests `backend/tests/test_api.py`, `backend/tests/test_nostr_sync.py`; generische Plattformdurchsetzung fehlt. |
| `DEC-006` | Nostr/Marmot ist kein einziger Sicherheits-/Identitätsbereich. Geräte-Sync, persönlicher Messenger und Relay sind getrennte Rollen. | Sicherheitsvorgabe dieses Handoffs; noch kein akzeptiertes Rollen-/Identitätscontract. Bestehender Code ist experimentell. |
| `DEC-007` | Domain-Schlüsseltrennung ist erforderlich, aber noch nicht mit dem aktuellen Single-Slice-DEK-Vertrag vereinbar. | `BLOCKED`. `adr/0007-proposed-domain-key-separation.md` ist `proposed; conflicting`; bestehender Storage/Security Contract darf nicht still überschrieben werden. |
| `DEC-008` | Local Event Bus, Audit, Nostr-Transport, Domain-Sync und Notifications sind getrennte Semantiken. | Zielsicherheit aus `contract_event_bus_v1.md` und `docs/architecture/future-platform/gap-analysis.md`; produktive Plattformcontracts fehlen. |
| `DEC-009` | Cloud, NAS, Relay, Tor/VPN, Push und LifeWeaver bleiben optional. | Zielvorgabe; `RFC-0011`/`RFC-0022`, ADR-0006 und Architecture Concept sind Draft/Proposed. |
| `DEC-010` | Keine neue Funktion wird durch eine vorgeschlagene RFC/ADR allein als akzeptiert oder implementiert angesehen. | Governance-Regel; `rfc/README.md`, `adr/README.md`, Future-Platform-README. |

### Formale Überführung von Modell A

Der nächste Architecture Change Proposal muss mindestens enthalten:

1. `SHARED-001` Stable Service IDs `contacts`, `calendar`, `tasks`;
2. Ownership: Shared Service statt Office;
3. Datenmodelle und Schema-Versionen;
4. Consent/Purpose, Feld- und Objekt-Capabilities;
5. domain-aware Visibility und Cross-Domain-Links;
6. Collaboration-, Invitation- und Revocation-Zustände;
7. Offline-Konflikt- und Tombstone-Semantik;
8. Key-, Backup-, Restore- und Delete-Grenzen;
9. Contract- und OpenAPI-/API-Kompatibilität;
10. Migration aus „nicht vorhanden“ ohne Umdeutung vorhandener Health-Daten;
11. explicit Conflict Record gegen medizinzentrierte Annahmen;
12. Owner-/Security-/Privacy-Approval.

Der Proposal-Inhalt kann als RFC/ADR erstellt werden, aber dieses Dokument setzt
weder Status `Accepted` noch eine Entscheidung über Prozesssprache oder
Speicher-/Key-Topologie.

## 5. Repository Evidence and Functional Baseline

### Commitabgleich

- HEAD: `a5e75ccb317d50dfdf7ffd9f2e2df41dc0405868`, Branch `main`.
- Historische Referenz: `09c65c3a88a30924a990571317997f622f5be816`.
- `git diff --name-only 09c65.....HEAD` zeigt ausschließlich Änderungen in
  `README.md` und vier Dateien unter `docs/implementation/`.
- Es gibt keinen implementierungsseitigen Unterschied in `backend/`,
  `frontend-desktop/`, Rust-/Tauri-Komponenten, Tests oder OpenAPI zwischen der
  historischen Referenz und HEAD. Die Referenz ist deshalb als funktionale
  Implementierungsbaseline verwendbar; der aktuelle Teststatus bleibt dennoch
  separat.

### Aktuelle Verifikationsläufe

| Lauf | Ergebnis | Bedeutung |
| --- | --- | --- |
| `npm --prefix frontend-desktop ci --no-audit --no-fund` | Erfolg; 100 Pakete installiert. | Reproduzierbare Lockfile-Installation. |
| `npm --prefix frontend-desktop test -- --run` | `12/12` Node-Tests und `62/62` Vitest-Tests bestanden. | `VERIFIED_WORKING` für getestete Backup-, Dokument-, Journey-, Nostr-UI- und SyncWorker-Pfade. Keine Backend-/Windows-Aussage. |
| `npm --prefix frontend-desktop run build` | Erfolg; Vite-Chunks 584,58 kB, Warnung über 500 kB. | `VERIFIED_WORKING` TypeScript/Vite-Build; Performance-/Bundle-Risiko bleibt. |
| `python specifications/fhir/tests/validate_fhir_fixtures.py` | 30 Legacy-Vektoren und 4 Sprint-02 Valid/Invalid-Paare validiert. | `VERIFIED_WORKING` für lokale Fixture-Struktur, nicht HL7-Konformität. |
| Backend ohne SQLCipher-Treiber | Collection endet mit 8 Importfehlern, `sqlcipher3` fehlt. | Reproduzierbarkeitsproblem des Test-Extra in `backend/pyproject.toml`. |
| Backend mit isoliertem `sqlcipher3-binary` | 111 Tests bestanden, 7 übersprungen; 158 fehlgeschlagen, 17 Fehler. | Kein grüner Backend-Lauf. Die dominierende Ursache ist `Pinned SQLCipher build or secure temp settings are unavailable`. Siehe `database.py:307-350`. |
| Rust/Marmot-Test | `BLOCKED` ohne gepinnten externen MDK-Workspace. | `backend/marmot-host/build.sh` und Workflow `windows-installer.yml` verwenden diesen Workspace. |
| Windows CI / Sidecar / MSI | Nicht in der aktuellen Linux-Umgebung ausgeführt. | Workflow ist Implementierungsbeleg, kein aktueller Lauf: `.github/workflows/windows-installer.yml`. |

Der 111er-Subset des Backend-Laufs wird nicht aufwendig als Featurefreigabe
interpretiert, weil DB-abhängige API-, Sync-, Restore-, Identity- und
Storage-Pfade überwiegend am gepinnten Driver-Gate scheiterten.

### Baseline-Inventar

| ID / Fähigkeit | Status | Evidenz und Testreferenzen | Preservation |
| --- | --- | --- | --- |
| `BASE-001` React/TypeScript + Tauri 2 Shell | `VERIFIED_WORKING` für Build/Testebene | `frontend-desktop/package.json`, `src/main.tsx`, `src/App.tsx`, `src-tauri/Cargo.toml`, `src-tauri/src/main.rs`; 74 aktuelle Desktop-Tests und Build. | `REUSE_AS_IS` für Shell-Prototyp, `REUSE_WITH_ADAPTER` für Modulhost. |
| `BASE-002` FastAPI `/api/v1` Sidecar | `IMPLEMENTED_UNVERIFIED` | `backend/lifeledger/app.py`, 111 API-Routen; OpenAPI `docs/implementation/openapi.yaml/.json`; `backend/tests/test_api.py`; lokaler Start in `frontend-desktop/src-tauri/src/main.rs`. Aktueller DB-abhängiger Lauf blockiert. | `REUSE_WITH_ADAPTER`; nicht als privilegierter Universal-Daemon festschreiben. |
| `BASE-003` SQLCipher + AES-GCM-Objekte/Blobs | `IMPLEMENTED_UNVERIFIED` | `backend/lifeledger/database.py:307-423`, `crypto.py`, `document_blobs.py`, `sqlcipher_driver.py`; Tests `test_sqlcipher_engine.py`, `test_sqlcipher_storage.py`, `test_crypto.py`, `test_document_blobs.py`. | `REUSE_WITH_ADAPTER`; Driver, Temp-Security, Artefakte und Key-Domänen müssen nachgewiesen werden. |
| `BASE-004` Owner Setup, Lock/Unlock, Sessions | `IMPLEMENTED_UNVERIFIED` | Routes `app.py:3830-4415`; `identity_store.py`; Tests `test_api.py`, `test_windows_login.py`. | `REUSE_WITH_ADAPTER`; Service-/Sessionvertrag generalisieren, nicht UI als Authority. |
| `BASE-005` Password/TOTP/Passkey/Windows Hello/MFA | `IMPLEMENTED_UNVERIFIED` | `backend/lifeledger/totp.py`, `passkey_challenge.py`, `passkey_verification.py`, `windows_login.py`, `windows_key_wrapper.py`; Tauri `windows_hello.rs`, `windows_passkey.rs`; zugehörige Backend-Tests. Windows-Lauf offen. | `REUSE_WITH_ADAPTER`; Login, Recovery und DEK-Unwrap getrennt halten. |
| `BASE-006` Patient, Coverage, DocumentReference, MedicationStatement, Timeline | `IMPLEMENTED_UNVERIFIED` | `app.py:4423-5625`, `fhir_import.py`, `schema.sql`; API- und Journey-Tests; Checked-in OpenAPI. | `REUSE_WITH_ADAPTER`; nicht als allgemeines Personal-Data-Modell. |
| `BASE-007` Consent/Capability/Audit/Outbox | `IMPLEMENTED_UNVERIFIED` | `app.py:1387-1500`, `app.py:5625-5648`, `schema.sql`; Tests `test_api.py`, `test_nostr_sync.py`. Aktuell DB-abhängige Tests blockiert. | `REUSE_WITH_ADAPTER`; Health-spezifische Checks auf versionierte Plattform-Policy erweitern. |
| `BASE-008` Backup/Restore/Replace/Recovery | `PARTIALLY_IMPLEMENTED` | `streaming_backup.py`, `app.py:5649-6487`, `frontend-desktop/src/backup.ts`; Desktop Backup-Tests bestanden; Backend Storage/Restore-Tests ungrün. | `REUSE_WITH_ADAPTER`; Legacy/Power-Failure/Domain-Key-Formate vor Änderungen sichern. |
| `BASE-009` Causal Eventstore/Projection | `PARTIALLY_IMPLEMENTED` | `causal_patient_event.py`, `causal_graph.py`, `causal_patient_projection.py`, `causal_patient_store.py`; Tests gleichen Namens. Nicht als generisches Event Sourcing verbunden. | `REFACTOR`; getrennt von lokalem Platform Event Bus und Audit. |
| `BASE-010` Nostr/Marmot Pairing und Sync | `EXPERIMENTAL` | `nostr_sync.py`, `marmot_bridge.py`, `backend/marmot-host/src/*`, `SyncWorker.tsx`, `CausalDevices.tsx`; `backend/tests/test_nostr_sync.py`, `frontend-desktop/tests/nostr.test.tsx`, Rust `tests/two_devices.rs`. | `REFACTOR`; Protokoll-/Identity-/Role-Separation zwingend. |
| `BASE-011` FULL/NEW_ONLY Import | `IMPLEMENTED_UNVERIFIED` für Geräte-Sync | `device_management_event.py`, `nostr_sync.py:783-...`, Tests `test_new_only_does_not_queue_preexisting_state_and_confirmation_is_idempotent`, `test_full_import_includes_historical_documents`. | `REUSE_WITH_ADAPTER`; nicht mit allgemeinem FHIR-Import verwechseln. |
| `BASE-012` OpenAPI | `PARTIALLY_IMPLEMENTED` | `docs/implementation/openapi.yaml/.json`, `backend/scripts/export_openapi.py`, Route-/Schemaquellen in `app.py`. Kein aktueller Runtime-Diff-Lauf. | `REUSE_AS_IS` als Ausgang, dann Breaking-Diff-Gate. |
| `BASE-013` Windows Installer / Tauri Packaging | `IMPLEMENTED_UNVERIFIED` | `.github/workflows/windows-installer.yml`, `windows-slice.yml`, Tauri-Bundle-Konfiguration. Kein Linux-/aktueller Windows-Lauf. | `REUSE_WITH_ADAPTER`; signing/update/rollback/service lifecycle fehlen. |
| `BASE-014` Platform App Registry / Plugin / WASM | `MISSING` / `DOCUMENTED_ONLY` | `plugins/README.md`, `rfc/0006-*`, `rfc/0019-*`, ADR-0005 Proposed. Keine Host-/WIT-Ausführung. | `REIMPLEMENT_WITH_JUSTIFICATION` nach Sandboxing- und ABI-Beschluss. |
| `BASE-015` Office, Contacts, Calendar, Tasks, Password Safe, Document Safe, Relay | `MISSING` | Keine Referenzanwendungen, Domain-Contracts oder Relay-Serverimplementierung in `frontend-desktop/`, `backend/` oder `platform/`; Future-Platform-Dokumente sind Proposal. | `REIMPLEMENT_WITH_JUSTIFICATION`; nur technische Bibliotheken, nicht Datenmodelle, aus dem Health-Slice übernehmen. |
| `BASE-016` Mobile/Web | `DOCUMENTED_ONLY` | `frontend-mobile/README.md`, `frontend-web/README.md`; keine vollständige Laufzeitimplementierung. | `NOT_APPLICABLE` zur bestehenden Shell; neue Clients via Contracts. |

### Preservation-Bewertung

Eine Neuimplementierung ist nur zulässig, wenn mindestens eines gilt:

- der bestehende Code verletzt eine akzeptierte Security-/Privacy-/Domain-Grenze;
- der Code ist nur experimentell und seine Semantik für den Zielanwendungsfall
  nicht kompatibel;
- kein stabiler Contract, keine Owner- oder Migrationsgrenze ist nachweisbar;
- das Ziel erfordert einen unabhängigen Schlüssel-, Identitäts-, Prozess- oder
  Deploymentbereich.

Eine neue UI, Bibliothek oder Mikroservice-Grenze allein ist keine ausreichende
Begründung für Reimplementierung. Ggf. ist ein Adapter, Facade, Feature Flag oder
Strangler-Migrationspfad vorzuziehen.

## 6. Current-to-Target Capability Mapping

| ID | Ist | Ziel | Lücke / Status | Wiederverwendung |
| --- | --- | --- | --- | --- |
| `MAP-001` Health Record | Funktionsreicher synthetischer Health-Slice. | Referenz-App auf VitaFabric mit medizinischem Ownership. | `PARTIAL`; keine Produkt-/FHIR-Konformitätsfreigabe. | `REUSE_WITH_ADAPTER`. |
| `MAP-002` Platform Shell | Burger-Menü und feste Screens. | Registrierbare Apps, Navigation, Settings, Lifecycle. | `MISSING`; ADR-0005/RFC-0007 Draft/Proposed. | Tauri/React `REUSE_WITH_ADAPTER`; Hostmodelle neu spezifizieren. |
| `MAP-003` Contacts | Keine Domäne. | Shared Personal Information Service. | `BLOCKED` ohne Owner/Contract/ACL-Modell. | `REIMPLEMENT_WITH_JUSTIFICATION`: kein Bestand. |
| `MAP-004` Calendar | Keine Domäne. | Shared Personal Information Service. | `BLOCKED` ohne Time/Invitation/Conflict Model. | `REIMPLEMENT_WITH_JUSTIFICATION`: kein Bestand. |
| `MAP-005` Tasks | Keine Domäne. | Shared Personal Information Service. | `BLOCKED` ohne Origin, Assignment und Conflict Model. | `REIMPLEMENT_WITH_JUSTIFICATION`: kein Bestand. |
| `MAP-006` Office | Kein Modul. | Primäre UI über Contacts/Calendar/Tasks APIs. | `MISSING`; darf kein Storage-Owner werden. | Neue UI; bestehende App-/i18n-Strukturen adaptieren. |
| `MAP-007` Messenger | Synthetischer Chat im Nostr-Sync-Pfad. | Mehrkonten-Messenger mit eigenständigen Nostr-Identitäten und MLS. | `PARTIALLY_IMPLEMENTED`/`EXPERIMENTAL`; bestehendes Accountmodell ungeeignet für Multi-Identity. | Protokolladapter `REUSE_WITH_ADAPTER`, Messenger-Domäne `REIMPLEMENT_WITH_JUSTIFICATION`. |
| `MAP-008` Password Safe | Nicht vorhanden. | Isolierter Vault. | `BLOCKED` durch Key-/Workspace-/MFA-Entscheidung. | Crypto-Helfer `REUSE_WITH_ADAPTER`; Vault-Domäne neu. |
| `MAP-009` Document Safe | Health-Dokumentblob/-referenz vorhanden, allgemeiner Safe fehlt. | Allgemeine Dokumente + Verträge, getrennte Medical-References. | `MISSING`; keine Cross-Domain-Kopplung ohne Vertrag. | Blob/Crypto transportnah adaptieren; Metadaten-/Owner neu. |
| `MAP-010` Notifications | Lokale UI; kein Plattformdienst. | Minimalisierte lokale Queue + optionale Wake Hints. | `MISSING`. | Event-Outbox nur als Pattern, nicht als Plattformbus. |
| `MAP-011` Connect/VPN/Tor | Kein Service. | Optionales per-user Policy-/Transport-Modul. | `MISSING`; RFC-0022/ADR-0006 Proposed. | Rust/Tauri Prozesscode nur partiell wiederverwendbar. |
| `MAP-012` Relay | Client-/Testrelay-Nutzung, kein Serverprodukt. | Separater optionaler Dienst, ggf. für Dritte. | `MISSING`. | `REIMPLEMENT_WITH_JUSTIFICATION` oder vorhandene Lösung nach Due Diligence; nicht Client-Host. |
| `MAP-013` Plugins | RFCs und README. | WASM-First, sandboxed, capability-limited. | `MISSING`/`DOCUMENTED_ONLY`. | Runtimeentscheid nach Proof; kein unsicherer Fallback. |
| `MAP-014` Cloud/NAS | Kein allgemeiner Adapter. | Optionale, ciphertext-only Adapter mit Metadatenminimierung. | `MISSING`. | Storage-Abstraktion als Pattern, Adapterverträge neu. |
| `MAP-015` Multi-Client API | Tauri-spezifischer Client-Pfad. | Versionierte, transport-/plattformneutrale Contracts. | `PARTIAL`; OpenAPI vorhanden, Compatibility Policy fehlt. | `/api/v1` und DTOs `REUSE_WITH_ADAPTER`. |

## 7. Shared Services Architecture Requirements

### Service- und Ownership-Invarianten

`SHARED-001`: Contacts, Calendar und Tasks sind voneinander unabhängige
Plattformdienste. Keiner wird durch Office, Medical, Messenger oder Document
Safe besessen.

`SHARED-002`: Jede Domäne hat eine stabile Domain-ID, einen benannten
Service-Owner, eigene API- und Schema-Majorversion, eigene Retention-, Export-,
Backup- und Delete-Policy.

`SHARED-003`: Kein Shared Service darf Health-Daten in ein proprietäres
Generic-Model duplizieren. Kalender-/Aufgaben-/Kontakt-Verweise auf Health-Objekte
sind opaque, domain-authorisierte Referenzen; Health-Inhalte werden nur über
VitaFabric nach separatem Consent/Capability-Lookup geladen.

`SHARED-004`: Gemeinsame physische Speicherung ist kein Authorization-Modell.
Alle Reads, Writes, Feldlisten, Suchtreffer, Subscriptions und Exports werden
am Enforcement Point mit Identity, Purpose/Consent und Capability geprüft.

`SHARED-005`: Capability-Scopes sind mindestens nach Dienst, Aktion, Objekt,
optionalem Feld und Geltungsbereich versioniert. Suche darf keine verdeckten
Treffer, Anzahl oder Metadaten offenlegen, für die der Aufrufer kein Recht hat.

`SHARED-006`: Jede Cross-Domain-Referenz enthält eine opaque Domain-/Object-ID,
Relationstyp, Version/ETag, optionalen Purpose, lokale Sichtbarkeitsklasse und
keine eingebettete Health-/Vault-/Messenger-Payload.

### Contacts

`SHARED-010`: Ein Kontakt besitzt stabile interne ID, versionierte Felder,
Sichtbarkeits-/Provenienzmetadaten und keinen impliziten Nostr-Account.

`SHARED-011`: Ein Kontakt darf null bis mehrere Nostr-Identitäten haben. Jede
Identität trägt `npub`, optionales Alias/Label, Trust-/Verification-State,
Relay-Profil, Messenger-Account-Bindung, gültig-ab/von, Widerruf und Herkunft.
Private `nsec`-Schlüssel gehören nicht in Contacts; sie bleiben
Messenger/Identity-Key-Domäne.

`SHARED-012`: Feldberechtigungen müssen einzelne Kommunikationsadressen,
Medizin-/Notfallkontakte, private Notizen und öffentliche/teilbare Profile
getrennt schützen. Die Antwort auf eine globale Liste muss je Aufrufer gefiltert
sein.

`SHARED-013`: Löschen eines Kontakts darf keine medizinische Referenz still
auflösen. Tombstone und gesetzte Referenzen müssen nachvollziehbare, aber
minimierte Fehlerrückgabe erzeugen.

### Calendar

`SHARED-020`: Terminzeit wird mit Zeitzone/Offset, lokaler Anzeige, Dauer,
Wiederholung und DST-Regeln modelliert; Causal/Event-Order ist nicht
gleich kalendarischer Uhrzeit.

`SHARED-021`: Ein Termin kann allgemeine Teilnehmer, Medical- und
External-Referenzen haben, ohne dass die Referenz selbst Zugriff auf den
verknüpften Health-/Dokumentinhalt gewährt.

`SHARED-022`: Einladung ist ein expliziter Zustandsautomat
`created → invited → accepted|declined|cancelled → revoked|expired`. Annahme,
Ablehnung und Widerruf sind signierte oder auditierbare Zustandsübergänge mit
Zeit, Actor, Scope und Invite-Version.

`SHARED-023`: Privatsphäreklassen (`busy/free`, Titel, Detail, Anhänge,
Referenzen) müssen separat freigebbar sein; Teilnehmer dürfen nicht implizit
alle Beziehungen und Nostr-/Medical-Identitäten sehen.

`SHARED-024`: Wiederholungsserien, Ausnahmen und Zeitzonenänderungen benötigen
Versionierung und konfliktbewusste Offline-Merges; Last-Write-Wins ist allein
keine ausreichende Default-Policy.

### Tasks

`SHARED-030`: Aufgabe trägt Origin-Domäne (`general`, `medical`, `messenger`,
`document`, `service`, `plugin`), Origin-ID, Ersteller, Verantwortliche,
Fälligkeits-/Zeitzonenmodell, Status, Sichtbarkeit und Audit.

`SHARED-031`: Ein Medical-Origin darf keine Medical-Payload im Task-Service
kopieren. Nur VitaFabric kann die referenzierte Ressource interpretieren.

`SHARED-032`: Assignment, Delegation, Completion und Wiedervorlage werden als
versionierte Operationen mit Revisionsprüfung behandelt. Gleichzeitige
Bearbeitungen liefern differenzierte Konflikte, nicht stilles Überschreiben.

`SHARED-033`: Tasks können mit Kontakten, Kalenderterminen, Dokumentreferenzen,
Messenger-Threads und Health-Ressourcen verknüpft werden, aber jede
Verknüpfung wird unabhängig autorisiert und widerrufbar.

### Kollaboration und Offline

`SHARED-040`: Kollaboratives Objekt besitzt Owner/Creator, Teilnehmerliste,
Capability-Epoch, Invite-State, Tombstone-/Revocation-Semantik und
verschlüsselten Payload- oder Referenzinhalt.

`SHARED-041`: Relays/Cloud/NAS transportieren ausschließlich die minimale
opaque Hülle. Sie kennen weder Field ACL noch Private Keys und sind keine
Authoritative Source.

`SHARED-042`: Ein Konflikt wird als `auto-mergeable`, `manual`, `rejected` oder
`quarantined` klassifiziert. Domänenspezifische Merge-Regeln und
Benutzerauflösung sind zu spezifizieren und testbar.

`SHARED-043`: Offline-Widerruf wird auf nächste authentisierte Synchronisierung
wirksam; vorhandene entschlüsselte/gekoppelte lokale Kopien können nicht
zurückgerufen werden. Dieses Rest-Risiko muss sichtbar sein.

`SHARED-044`: Replay, Deduplizierung und Tombstones bleiben idempotent.
Ein altes Backup oder delay event darf eine spätere Revocation nicht
überschreiben.

## 8. App and Service Module Requirements

### App-Module

| ID | Modul | Anforderungen |
| --- | --- | --- |
| `APP-001` | Medical | Nutzt VitaFabric-API, keine direkte DB; erhält vorhandene Patient/Document/Medication/Coverage/Timeline-Flows; externe AI/Connectoren bleiben optional. |
| `APP-002` | Office | Primäre UI für Contacts, Calendar, Tasks; nur APIs, kein Schema-/Key-/Sync-Owner; offline und ohne Cloud nutzbar. |
| `APP-003` | Messenger | Mehrere unabhängig verwaltete Identitäten; klassisches Nostr und Marmot/MLS; Identity-Vault, Chat-Domäne, Relay-Profil, Gruppenstatus und Sync pro Account getrennt. |
| `APP-004` | Password Safe | Isolierter Workspace/Prozess, strenge Key-Domäne, step-up, Clipboard-Lifetime, Autotype-Zugriff, redigierte Logs und unabhängige Export-/Restore-Grenze. |
| `APP-005` | Document Safe | Allgemeine Dokument-Metadaten/Blobs getrennt von VitaFabric; FHIR `DocumentReference` bleibt VitaFabric-Owner und referenziert durch opaque Authorization-Hülle. |
| `APP-006` | Weitere Module | Manifest, Signatur/Digest, API-/Schema-/WIT-Version, deklarierte Capabilities, Domain-ID, Lifecycle, Migrations- und Deinstallationsregeln. |
| `APP-007` | Module Lifecycle | Install → verify → resolve offline → authorize → migrate staged → activate → health-check → atomic switch. Disable entzieht Rechte/Subskriptionen, bewahrt Daten nach Policy. |

### Service-Module

| ID | Service | Anforderungen |
| --- | --- | --- |
| `SERVICE-001` | Notification | App-Schnittstelle trägt nur Intent/Privacy-Klasse; Host dedupliziert, lokalisiert und verhindert Lock-Screen-Payload; Push ist optionaler opaque Wake Hint. |
| `SERVICE-002` | Connect/VPN/Tor | Separate per-user Identität/IPC, Policy-Engine, Endpoint Identity, kein Stillfallback von `TOR_REQUIRED`, systemweites VPN nur per Native-OS-Zustimmung. |
| `SERVICE-003` | Background Jobs | Capability je Job/Operation, retry-/deadline-/quota-basiert; gesperrte UI ist keine implizite Freigabe. Mobile-Ausführung ist Best Effort. |
| `SERVICE-004` | Relay | Eigener Dienstprozess/Deployment, keine MLS-/Nostr-Privatekeys des Nutzers, keine Decryption, Quotas, Abuse Controls, Retention, Backup und operationales Monitoring. |
| `SERVICE-005` | Systemprivilegierter Agent | Getrennt von normaler Service-/App-IPC, minimaler API-Satz, signierte Installation/Updates, native Berechtigungs- und Uninstall-Grenzen. |
| `SERVICE-006` | Connectoren | Nur über VitaFabric/Domain-Service APIs, Provenienz, Consent/Capability, Rate-/Quota-/Failure-Vertrag; keine direkte DB. |

## 9. Identity, Crypto and Trust Boundaries

`SEC-001` **Vier Prüfungen:** Jeder geschützte Pfad folgt Request → Identity →
anwendbarer Consent/Purpose → Capability → Resource Access. Policy-Ausfall oder
Unbekanntes führt zu Deny. Bestehende Health-Pfade sind in `app.py:1460-1500`
und Tests `backend/tests/test_api.py`, `test_nostr_sync.py` sichtbar.

`SEC-002` **Identitäten:** Owner-/User-Identity, Geräte-/Sync-Identity,
Messenger-Nostr-Identity und Service-Identity sind getrennte Typen. Ein Login
oder Device-Pairing erzeugt keine Messenger- oder Relay-Berechtigung.

`SEC-003` **Messenger Multi-Identity:** Jeder Account hat eigene `nsec/npub`,
relays, MLS-Gruppen, Account Store, Sessions, Backup-/Exportpolicy, UI-Label und
Capability-Audience. Account-Switching ist nicht globales Namespace-Swapping.

`SEC-004` **Key Broker:** Apps erhalten opaque, operationsgebundene Key Handles,
keine exportierbaren Rohschlüssel. Handles sind Domain, Version, Purpose, Actor
und Session gebunden; falsche Domänen-AAD und Replay scheitern geschlossen.

`SEC-005` **Key-Hierarchie:** Kandidat ist Hardware-/OS-Wrapper oder
passwort-/recovery-bound KEK → unabhängige Domain-KEKs → unabhängig zufällige
Health, Messenger, Vault, Office-Shared und Connect-Domainkeys → Objekt-/Epoch-
Keys. Als endgültige Hierarchie erst nach `ADR-0007`-Entscheid akzeptierbar.

`SEC-006` **Password Safe:** Eigene Key-Domain, isolierter Speicher und
strict step-up. Authentifizierung/Passkey allein entschlüsselt keine Vaultdaten.
Kompromittierung eines anderen Domainkeys darf keinen Klartext im Vault ergeben.

`SEC-007` **Trust Boundary:** WebView/Tauri-UI, FastAPI, Rust-Host, Key Broker,
Storage, Plugin/Third-Party Process, Netzwerkadapter, Relay und systemprivilegierter
Service sind getrennte Bedrohungshorizonte. Same-user, Admin, Kernel, Swap,
Crash Dumps, Screenshots und Accessibility sind explizit im Threat Model zu
begrenzen, nicht wegzudiskutieren.

`SEC-008` **IPC:** Per-Launch-Secret/TLS/Port allein ist kein vollständiger
Peer-Authentisierungsnachweis. Native Commands und lokale API müssen Audience,
Nonce/Challenge, Replay, Oversize, Capability, Session, Origin/Path und Lifecycle
validieren.

`SEC-009` **Crypto- und Backupformate:** AES-256-GCM, Argon2id, Version,
randomisierte Nonce/Usage-Limit, AAD/Identity Binding, Wrong-Key/Tamper/Replay
und atomare Publication bleiben zwingend. Vor Domain-Key-Wechsel sind
Altbackup, Rewrap, Rotation und Rollback-Fixtures erforderlich.

`SEC-010` **Audit:** Security Events, Capability-Grants, Invites, Key-Operationen,
Revocations, Restore, Service-Privilegien und externe Exporte werden
minimiert/auditierbar protokolliert. Audit darf nicht als Event-Bus- oder
Messenger-Payload wiederverwendet werden.

`SEC-011` **Logs/Notifications/Telemetry:** Keine Passwörter, TOTP, `nsec`,
Recovery-Secrets, Tokens, Rohschlüssel, Health-/Messenger-Inhalte oder
Dokumentmetadaten. Diagnostik ist opt-in und lokal-first.

## 10. Nostr/Marmot Preservation and Role Separation

### Getrennte Rollen

| Rolle | Vorhandener Bestand | Zielgrenze | Entscheidung |
| --- | --- | --- | --- |
| Interner Geräte-/Datensync | `nostr_sync.py`, device events, causal graph, FULL/NEW_ONLY, revocation, encrypted blobs; `backend/tests/test_nostr_sync.py` | Eigene Device-Identity, VitaFabric-Health-Policy, internes Event-/Manifestformat; kein Messenger-Accountsharing. | `REUSE_WITH_ADAPTER` bis Security/Interop-Entscheid. |
| Persönlicher Messenger | Aktueller synthetischer Testchat und installationaler Accountkontext. | Pro Account eigener Nostr-Key Store, Chat-Domäne, Relayprofil, MLS-Gruppen/Invites, Permission; mehrere Accounts. | `REIMPLEMENT_WITH_JUSTIFICATION` für Domain/Identity/UI; Marmot transport adapter kann wiederverwendet werden. |
| Relay-Dienst | Client-konfigurierbare Relays; LocalRelay nur als Rust-Test. | Separater Deployment-/Betriebsdienst, keine Nutzer/MLS-Privatekeys, Quota/Auth/Retention/Abuse Controls. | `NOT_APPLICABLE` für Client-Host als Server; bestehende Relaylösung nach Due Diligence. |

### Komponentenzerlegung

`SYNC-001`: Lokaler Platform Event Bus bleibt lokal und payload-minimiert;
`specifications/contracts/contract_event_bus_v1.md` verbietet eine allgemeine
Distributed-Event-Fabric im V1-Scope.

`SYNC-002`: VitaFabric-/Health-Sync ist Domain-Envelopes über `nostr_sync.py`
und Causal Store; nicht identisch mit Bus, Audit oder Messenger.

`SYNC-003`: Nostr ist Transport-/Relayschicht. Nostr-Outer-Metadaten,
Relayverfügbarkeit, event IDs und Retention können keine fachliche
Authorisierung ersetzen.

`SYNC-004`: Marmot/MLS ist ein optionaler Gruppen-/Verschlüsselungsadapter.
S-024- und Rust-Evidenz in `backend/marmot-host/tests/two_devices.rs` zeigt
identity create/export/import, linking und eine lokale Nachricht, aber keinen
produktiven Interop- oder Multi-Identity-Nachweis.

`SYNC-005`: Messenger-Nachrichten gehören einer Chat-Domäne und Account-ID, nicht
dem VitaFabric-Syncformat.

`SYNC-006`: Relay-Service speichert/forwarded opake Events, besitzt keine
Klartext-, User-`nsec`- oder MLS-State-Berechtigung.

`SYNC-007`: `nsec`-Export/-Import ist ein expliziter, reauthentisierter Recovery-
Pfad, nie implizites Device-Pairing oder Sync-Material.

`SYNC-008`: Internes Pairing verwendet Device-Authorization/Epoch-Mechanismen;
Marmot Group Membership ist davon getrennt. Revocation, Restore und neue Epoch
müssen in beiden Schichten konsistent, aber unabhängig abgebildet werden.

`SYNC-009`: `FULL`/`NEW_ONLY` bleibt explizit entschieden, gerichtet und
idempotent; bestehende Tests sind
`backend/tests/test_nostr_sync.py::test_full_import_includes_historical_documents`,
`...::test_new_only_does_not_queue_preexisting_state_and_confirmation_is_idempotent`.
Aktueller DB-Lauf ist nicht grün.

`SYNC-010`: Production-Nachweise fehlen für genaue NIP/MIP/SDK-Pins,
Independent-Client-Interop, Forward Secrecy/Post-Compromise Security,
malicious-relay, Quota, Anti-Entropy, Langzeitrecovery, Backup von privatem
MLS-State, CRL/offline epoch und Lizenzprüfung.

### Wiederzuverwendende Bausteine

- cryptographic/protocol transport helpers des Marmot-Hosts: `REUSE_WITH_ADAPTER`;
- Causal event, parent/sequence, dedupe und quarantine concepts:
  `REFACTOR` in versioniertes Envelope/Store-Contract;
- UI `SyncWorker`/Device Pairing: `REUSE_WITH_ADAPTER` nur als internal-sync UX;
- current single-account Nostr state: nicht als globaler Messenger- oder
  Multi-Identity-State übernehmen;
- LocalRelay-Test: nur Testfixture, kein Relay-Produkt.

## 11. Storage, Cloud and Collaboration Requirements

### Storage und Backup

`STORE-001`: Bestehende Health-Speicherung bleibt unter VitaFabric. Der
aktuelle Slice nutzt SQLCipher + verschlüsselte Payloads/Blobs/Backup;
`client_owned_encrypted_storage_v1.md` und `backup_restore_v1.md` bleiben
maßgeblich, bis ein Contract-Change genehmigt ist.

`STORE-002`: Nicht-Health-Domänen erhalten getrennte logical namespaces und,
vorbehaltlich der Key-Entscheidung, unabhängige Verschlüsselungsbereiche. Direct
DB/FS für Apps/Plugins ist verboten.

`STORE-003`: Cloud/NAS-Adapter erhalten ausschließlich Ciphertext und minimale
Routing-/Version-/Integrity-Metadaten. Patient, Titel, Filename, Klartext-Hash,
Health-Typ, Kontakt, Termintitel, Nachrichtentext oder Vault-Kontext sind nicht
zulässige Remote-Metadaten.

`STORE-004`: Cloud/NAS ist optional. Offline create/read/update/delete,
unlock und backup bleiben ohne Adapter möglich. Doppelte, verzögerte, zensierte
oder zurückgespielte Remoteobjekte dürfen lokale Authority nicht verändern.

`STORE-005`: `ciphertext_sha256`, Objekt-ID, Version, Größe, Zeit und optional
pseudonyme Geräte-ID unterliegen Purpose/Retention. Timing-/Size-Korrelation
ist ein dokumentiertes Rest-Risiko; ggf. Padding/Bucket/Rotation.

`STORE-006`: Backup umfasst jede freigegebene Domain, separates Version-/Key-
Manifest, Prüfsummen und Legacy-Lesepfad. Restore ersetzt aktive Daten nie vor
vollständiger Validierung; Wrong owner/key, truncation, tamper, disk full,
interrupted replacement und stale revocation müssen negative tests haben.

`STORE-007`: Erasure/Deletion trennt lokale Payload-Beseitigung von minimalem
Tombstone/Deduplication Proof. Kein Claim, dass externe Relays/NAS/Backups
physisch sicher gelöscht wurden; Retention und Restore-Filter sind explizit.

### Collaboration

`COLLAB-001`: Einladung ist domain-/object-/operationgebunden und kennt
Creator, Empfänger, Scope, Capabilities, Encryption Recipient, Expiry,
Invite-Version und Revocation.

`COLLAB-002`: Annahme erfordert eine explizite Aktion und aktualisiert local
authority/keys. Readable Kontakt-/Termin-/Task-Vorschau bleibt minimale
Disclosure und darf nicht automatisch importieren.

`COLLAB-003`: Widerruf betrifft zukünftige Epoch/Keys und die nächste
authentisierte Synchronisierung. Bereits exportierte Inhalte sind nicht
zurückholbar.

`COLLAB-004`: Gleichzeitige Feldänderungen nutzen Domain-Merge-Regeln:
Contacts kann z. B. unabhängige Felder mergen; Calendar-Serie/Instanz und Task-
Status benötigen explizite Konfliktsemantik. No silent last-writer-wins ohne
ausgewiesene Eigenschaft.

`COLLAB-005`: Shared Editing darf keine unautorisierte Feld-/Objektauflistung
über Suchindex, Cache, Notification, Backup-Katalog oder Audit erzeugen.

`COLLAB-006`: Causal ordering, Hash, Parent/Revision, Idempotency und
Signature/Recipient binding sind zu versionieren. Replays dürfen keine externe
Nebenwirkung erneut auslösen.

## 12. RFC/ADR Conflict Matrix

| Konflikt-ID | Repository-Ist | Plattform-2.0-Anforderung | Behandlung |
| --- | --- | --- | --- |
| `CONF-001` | Current contracts sind Medical-/First-Slice-zentriert. | Allgemeine Personal-Data-Plattform mit Non-Health Domains. | Health-Contracts unverändert; neue Domain Contracts statt FHIR-Missbrauch. |
| `CONF-002` | Office/Contacts/Calendar/Tasks nicht modelliert. | Modell A Shared Services. | P0 Architecture Change Proposal + Contract + ADR Review; kein Sourcecode vor Ownerentscheidung. |
| `CONF-003` | Ein Slice-DEK in Security/Storage-Vorgabe. | Separate Health/Messenger/Vault/Office/Connect Keys. | Direkter Konflikt; ADR-0007 Proposed. Contract, Backupformat, Rewrap, Restore und Migration formal ändern. |
| `CONF-004` | ADR-0002/0003, ADR-0005/0006/0007 Proposed oder scoped. | Unified modules/services. | Keine Annahme ableiten. ADR-0005/6/7 remain Proposed. |
| `CONF-005` | RFC-0005 local Event Bus; S-025 causal store; Outbox/Audit in Slice. | Platform Bus, Domain Sync, Audit und Notification getrennt. | RFC-0005/0017 Vertragstrennung; keine Semantikfusion. |
| `CONF-006` | RFC-0010A S-024 own-device synthetic sync. | Messenger + Internal Sync + Relay als getrennte Rollen. | Bestehenden RFC nicht still erweitern; neue/ergänzte Contracts je Rolle. |
| `CONF-007` | RFC-0021 Topmatter unvollständig gegenüber implementiertem S-025-Pfad. | Accurate maturity claims. | Status-/Indexkorrektur durch Governance; keine Produktfreigabe daraus. |
| `CONF-008` | Zwei RFCs beanspruchen `0020`. | Eindeutige, stabile Decision-Routing. | Keine stille Renummerierung; Owner entscheidet Alias/ID/Index. |
| `CONF-009` | ADR-0004 akzeptiert client-owned encrypted storage. | Domain stores + shared collaboration. | ADR nicht als Health-only umdeuten; Domain-/Migrationserweiterung mit Kompatibilitätsplan. |
| `CONF-010` | FastAPI bündelt app/platform/VitaFabric-like behavior. | Explizite Host-/Domain-/Gateway-Grenzen. | Facades/Adapters vor Extraktion; Charakterisierungstests. |
| `CONF-011` | Kein Plugin-Host; RFC-0006 Draft. | WASM-First für Drittanbieter. | Performance/Isolation- und UI-Grenzen pro OS; kein Native-Fallback ohne Securityentscheid. |
| `CONF-012` | Current Nostr identity is installation/account scoped. | Mehrere unabhängige Messengeridentitäten. | Per-Account Stores/Keys/MLS state; Migration/Reauth-Entscheid. |
| `CONF-013` | OpenAPI v1 dokumentiert Health-Slice. | Mehrere versionierte Domain APIs/Clients. | Version-/Deprecation-/Consumer-Policy und Breaking-Diff-Gate. |

## 13. Open Architecture Decisions

Keine Zeile in dieser Tabelle ist angenommen. Empfehlungen sind Beschlussvorlagen,
keine Implementierungserlaubnis.

| ID / Prio | Problem | Alternativen | Empfehlung | Security-/Privacy-Auswirkung | RFC/ADR, Abhängigkeit, Owner |
| --- | --- | --- | --- | --- | --- |
| `OAD-PLAT-001` / P0 | Minimal Platform Core versus optionale Shared Services. | A: monolithischer Core enthält Domainlogik; B: Core Policy/Registry + unabhängige Services; C: alles app-owned. | B. Core liefert Identity/Policy/Key/Registry/Lifecycle; Contacts/Calendar/Tasks besitzen Domänenlogik und Datenowner. | Kleinere TCB, klare Revocation; mehr IPC/Versionierungsaufwand. | RFC-0002/0014/0016/0019; DEC-004; OAD-PLAT-003; Owner + Architect + Security. |
| `OAD-PLAT-002` / P0 | Shared physical storage versus domänenspezifische Owner. | A: gemeinsame DB/verschachtelte Schemas; B: getrennte Stores; C: gemischtes Logical Namespace. | Domänenspezifischer Owner verpflichtend; physische Store-Topologie nach Perf/Recovery, mit Key/AAD/Capability-Isolation. | Gemeinsame Speicherung kann Disclosure/Korrelation/Compromise vergrößern. | ADR-0004/0007, Storage/Security Contracts, RFC-0014; Threat Model + SEC-005. |
| `OAD-PLAT-003` / P0 | Contacts/Calendar/Tasks Datenmodelle. | FHIR-Missbrauch; Office-owned models; independent platform service models. | Unabhängige versionierte Modelle, minimaler Health-By-Reference. | Verhindert Medical-Semantik-/Consent-Missbrauch und Blast Radius. | RFC-0013/0014/0016; new Domain Contracts; Privacy + Domain Owners. |
| `OAD-PLAT-004` / P0 | Collaboration/Invitation. | Owner-controlled grants; federated invite events; relay/messaging-only sharing. | Domain-native signed invite state + explicit acceptance + local key/capability materialization; relay neutral. | Replay, stale revocation, metadata und scope widening kritisch. | RFC-0010A/0017/0018/0020; OAD-identity; Sync Owner + Security. |
| `OAD-PLAT-005` / P0 | Nostr/Marmot-Wiederverwendung. | One account/group store; adapters per role; full reimplementation. | Shared protocol libraries only; separate account, relay, crypto, authorization and state stores per role. | Vermeidet Key/Permission-Coupling; erhöht Migration/Interop-Aufwand. | RFC-0010A/0021; `SYNC-*`; Security + Sync Owner. |
| `OAD-PLAT-006` / P0 | App, per-user service, privileged service. | All in Tauri/FastAPI; service agents; native broker split. | App bleibt unprivileged; service APIs je OS; only explicit privileged broker. | Small TCB, consent gates, stronger uninstall/kill-switch assurance; OS-Komplexität. | RFC-0014/0022, ADR-0006; Threat Model; Platform + Security. |
| `OAD-PLAT-007` / P0 | Schlüsselhierarchie und Vault-Isolation. | Shared Slice-DEK; domain KEKs + keys; per-object keys only. | Domain keys wrapped by platform/user recovery hierarchy; Password Safe gets strongest isolation and independent rotation. | Direkter Konflikt zu bestehendem DEK-Vertrag; blast radius versus recovery complexity. | ADR-0007, RFC-0010/0018, Security/Storage/Backup; owner approval required. |
| `OAD-PLAT-008` / P1 | Document Safe und VitaFabric-Referenzen. | Duplicate medical blob; VitaFabric owns all docs; general Document Safe owns bytes plus references. | VitaFabric owns medical FHIR payload/reference/authorization; Document Safe owns general docs and may reference without data delegation; no silent duplicate. | Ungenehmigte Kopien/Export und medical provenance risk. | RFC-0013, DocumentReference Contract, Backup Spec; Health + Document Owners. |
| `OAD-PLAT-009` / P1 | Cloud/NAS Adapter und Metadaten. | plaintext/sync metadata rich; ciphertext opaque; provider-specific. | Provider-neutral ciphertext envelopes, minimal metadata, explicit adapter capabilities, optional presence. | Provider timing/size/correlation, retention and deletion remain; local state authoritative. | Storage Contract, RFC-0010/0016; Privacy + Storage Owner. |
| `OAD-PLAT-010` / P1 | Plugin runtime. | WASM/Wasmtime; native process sandbox; container; no third-party runtime. | WASM-First only on platforms with proven WASI/WIT/limits/signature/UI split; otherwise unsupported, no weaker fallback. | WASM is not OS-equivalent isolation and no UI sandbox. | RFC-0006/0019, ADR-0005; Host matrix + security proof. |
| `OAD-PLAT-011` / P1 | Mobile Notifications/Background. | APNs/FCM plaintext/content; opaque wake hint; local/foreground only. | Generic/opaque wake hint, decrypt after unlock; document best-effort per OS. | Provider sees token/timing; locked device leak avoided; cannot guarantee delivery. | RFC-0017/0022; TR-05/TR-10; Product + Mobile + Privacy. |
| `OAD-PLAT-012` / P0 | Versionierung und Client-Kompatibilität. | strict simultaneous upgrades; additive/semver windows; client adapters. | Semantic/major versioning for API/schema/plugin/backup/config; negotiated capability; explicit EOL and downgrade policy. | Old client/cache/event may bypass current policy unless server revalidates; stale secrets. | RFC-0016/0017/0018/0019; Backup/Config specs; Maintainer + Domain Owners. |

Zusätzlich bleiben OAD-01 bis OAD-20 aus
`docs/architecture/future-platform/review/07-open-architecture-decisions.md`
gültig. Governance/OAD-01–06 und P0-Elemente dieser Tabelle müssen vor
betroffenem Code beschlossen werden.

## 14. P0/P1/P2 Gap Register

| Gap-ID | Priorität | Gap / Risiko | Closed-by / Messbarer Nachweis | Abhängigkeit |
| --- | --- | --- | --- | --- |
| `GAP-P2-001` | P0 | Modell A fehlt als formaler, statusklarer Decision/Contract. | Proposal, Owner-/Security-/Privacy-Review, IDs/Scope/Tests und registrierter Status. | OAD-001–003, OAD-PLAT-001/003. |
| `GAP-P2-002` | P0 | PIM-Datenmodelle, ACL, Field Scopes und Cross-Domain-Reference fehlen. | Contracts/OpenAPI/negative field-access fixtures für alle Services. | GAP-P2-001. |
| `GAP-P2-003` | P0 | Collaboration, Invitation, Revocation und Offline-Konflikt fehlen. | State machine, wire/schema fixtures, concurrent/offline/tombstone tests. | GAP-P2-002, OAD-PLAT-004. |
| `GAP-P2-004` | P0 | Backend-Baseline nicht reproduzierbar ohne externen gepinnten Build. | Clean environment installs/baut SQLCipher 4.17.0, backend suite grün oder explizite Baseline der bekannten Fehler, CI evidence. | `BASE-002/003/004/007/008/010`. |
| `GAP-P2-005` | P0 | Same-user/IPC/OS/Admin/Kernel/Memory/Crash Threat Model fehlt. | Reviewed threat model, control matrix, negative tests und Residual-Risk acceptance. | OAD-PLAT-006, SEC-007/008. |
| `GAP-P2-006` | P0 | Single-DEK vs Domain-Key-Hierarchie ist Vertragskonflikt. | ADR/Contract/Migration/Recovery/Altbackup decision; cross-domain tests. | OAD-PLAT-007. |
| `GAP-P2-007` | P0 | Multi-Identity Nostr/Messenger ist mit aktuellem Accountmodell ungeklärt. | Per-account key/relay/group/store fixtures und no-cross-account leakage tests. | OAD-PLAT-005. |
| `GAP-P2-008` | P0 | Nostr/Marmot Production-/Interop-/MLS-/Relay-Gates fehlen. | Pinned versions, independent vectors, malicious relay, recovery, quota, revocation and license evidence. | S-037 equivalent, `SYNC-010`. |
| `GAP-P2-009` | P0 | API/Schema/Backup/Config-Versionierung fehlt plattformweit. | Compatibility policy, OpenAPI Diff, legacy fixtures, EOL/downgrade decision. | OAD-PLAT-012. |
| `GAP-P2-010` | P0 | Characterization Baseline für Regressionen ist nicht vollständig eingefroren. | Golden API/DB/Backup/IPC/UI fixtures + CI run at known commit. | GAP-P2-004; `PRES-*`. |
| `GAP-P2-011` | P1 | Platform Host/Registry/Lifecycle/Plugin Runtime fehlen. | Signed manifest, offline registration, lifecycle, sandbox and API negative suite. | GAP-P2-005, GAP-P2-006. |
| `GAP-P2-012` | P1 | Notification Service und mobile background boundary fehlen. | Lock-screen, duplicate/out-of-order, permission, sleep/wake, force-quit matrix. | SEC/Privacy, mobile platform decision. |
| `GAP-P2-013` | P1 | Document Safe / Medical Reference ownership ungeklärt. | Reference-only, duplicate-deny, export, delete, restore tests. | OAD-PLAT-008. |
| `GAP-P2-014` | P1 | Cloud/NAS privacy metadata und retention fehlen. | Adapter contract, metadata inventory, encryption, restore, retention/deletion and provider loss tests. | OAD-PLAT-009. |
| `GAP-P2-015` | P1 | Connect/VPN/Tor/System privilege ist nicht implementiert/freigegeben. | No-default-network-change, DNS/IPv6/kill-switch, crash/reboot/uninstall matrix. | RFC-0022/ADR-0006; GAP-P2-005. |
| `GAP-P2-016` | P1 | Accessibility/i18n/Timezone cross-client ist unbewiesen. | WCAG 2.2 AA automated/manual matrix, DE/EN, locale/DST/RTL expansion tests. | Shell/Calendar/Notification contracts. |
| `GAP-P2-017` | P1 | Performance- und Resourcebudgets fehlen. | Reference hardware, p95/p99, 100MiB/10GiB, low memory/disk full, queue/quota. | Services/Plugin/Backup design. |
| `GAP-P2-018` | P2 | Relay service build-vs-buy decision und Betriebskosten offen. | Chosen existing relay evidence or explicit build RFC; abuse/backup/upgrade monitoring. | GAP-P2-008, ADR Owner. |
| `GAP-P2-019` | P2 | Marketplace-/Commercial-Service-Governance bleibt offen. | Signing/verification/license/support/withdrawal model; explicitly non-blocking offline install. | Plugin/lifecycle decision. |

## 15. Required Agent Deliverables

Ein nachfolgender Agent muss die Reihenfolge und Stop-Gates einhalten.
Deliverable-IDs verknüpfen Anforderungen, Evidence und Freigabe.

| ID | Deliverable | Requirements / Inputs | Tests / Acceptance | Stop Gate |
| --- | --- | --- | --- | --- |
| `DEL-001` Governance Proposal für Modell A | `DEC-004`, `SHARED-001..006`, `GAP-P2-001` | RFC/ADR Template, Source-of-Truth Matrix, Owner/Decision Forum. | Status bleibt Proposed; Konflikte/Owner/Dependencies verlinkt. | Keine Statusänderung ohne Owner. |
| `DEL-002` Shared PIM Contracts | `SHARED-010..044`, `COLLAB-*`, OpenAPI | Domain models, field visibility, invites, merge policy, API error/version. | Positive, negative, replay, offline, revoke und cross-domain fixtures. | P0 if Owner semantics absent. |
| `DEL-003` Baseline Freeze | `PRES-001..020`, `BASE-*` | Current APIs/routes/schema/backup/IPC/UI flows at fixed commit. | Golden fixtures; exact command/environment/result. | No refactor before baseline. |
| `DEL-004` SQLCipher/CI Reproducibility Plan | `GAP-P2-004` | Pinned 4.17.0 build, test extra/install path, Windows + Linux evidence. | clean install and backend suite passes or has reviewed, explicit pre-existing failure inventory. | DB-backed implementation blocked otherwise. |
| `DEL-005` Threat Model + Trust Boundary | `SEC-001..011`, `GAP-P2-005` | data flows, same-user/admin/kernel, IPC, memory/log/swap, plugin/network/system service. | Every threat linked to control/test or explicit accepted residual risk. | Blocks privileged/third-party implementation. |
| `DEL-006` Identity/Key/Backup Decision Package | `SEC-002..009`, OAD-PLAT-007, GAP-P2-006 | Current DEK, ADR-0007, Recovery, Rotation, Domain AAD, Backup v3. | Cross-domain substitution fails; old v3 restore/rollback/recovery plan. | No key/data migration until accepted. |
| `DEL-007` Internal Sync/Messenger/Relay Contracts | `SYNC-001..010`, MAP-007/012 | distinct accounts, protocols, NIP/MIP pins, role state, relay threat model. | multi-account isolation, role key separation, interop, replay and revoked device. | no productive sync/messaging before Security Review. |
| `DEL-008` Service Process/Connect Architecture | SERVICE-002/005, OAD-PLAT-006/011 | OS matrices, least-privilege IPC, lifecycle, opt-in, no-network-change. | crash/reboot/uninstall/leak/background tests. | no system VPN/privilege implementation. |
| `DEL-009` Storage/Cloud/NAS Contract | STORE-001..007, OAD-PLAT-009 | metadata inventory, provider-neutral adapter, retention, restore, deletion. | Metadata scan, provider loss, stale replay, no plaintext, offline. | no cloud/NAS feature default. |
| `DEL-010` API Compatibility & Client Plan | OAD-PLAT-012, BASE-012, MAP-015 | OpenAPI diff, schema/event/backup/config versions, EOL/downgrade. | old/new client matrix and default-deny unknown version. | Breaking implementation blocked. |
| `DEL-011` Plugin/Manifest Spike Plan | OAD-PLAT-010, GAP-P2-011 | WIT, signatures, quotas, host imports, UI separation, supported OS. | escape/DoS/malformed/unknown version/no silent fallback. | no third-party executable before proof. |
| `DEL-012` Readiness & Release Evidence | PR-01..PR-21, `GAP-P2-010..018` | exact CI, security/restore/license/SBOM/independent review. | all P0 closed, required P1 accepted/mitigated, owner sign-off. | blocks real data/release. |

### Empfohlene Agent-Passfolgen

1. nur Lesen/Analysieren/Proposal;
2. Baseline- und Negative Fixtures, ohne Formatänderung;
3. additive Contract-/Facade/Feature-Flag-Arbeit nach Decision;
4. additive PIM Domain Services ohne Health-/DB-Bypass;
5. Migration/Key-/Identity-Anpassung nur mit accepted Contract, Backup, Restore,
   Rollback und Killpoint;
6. produktive Nostr/Messenger/Relay/Service-Ausbau erst nach unabhängiger
   Security-/Interop-Abnahme.

## 16. Functional Regression Acceptance Criteria

`PRES-001`: Aktuelle Owner-Setup-, TOTP-, Passkey-, Windows-Hello-, Lock/Unlock-
und Session-Abläufe bleiben characterisiert. Relevante Tests:
`backend/tests/test_api.py`, `test_identity_store.py`,
`test_passkey_challenge.py`, `test_passkey_verification.py`,
`test_windows_login.py`, UI `frontend-desktop/tests/journey.test.tsx`.

`PRES-002`: Consent-Revoke, Capability-Denial und Audit-Rollback bleiben
fail-closed. Negative Tests aus `test_api.py` und `test_nostr_sync.py` müssen
laufend und nicht nur vorhanden sein.

`PRES-003`: Patient, DocumentReference, MedicationStatement, Coverage und
Timeline behalten bestehende V1 Routes, Fehlerformat, IDs, lokale Sortierung und
synthetischen Import/Export. OpenAPI Breaking Diff darf nicht unreviewed erfolgen.

`PRES-004`: PDF/PNG/UTF-8-MIME- und Größenvalidierung, Viewer und Blob-AAD bleiben
bestanden. Desktop `tests/documents.test.ts` aktuell 12er Node-Suite; Backend
Blob/Payload-Suite muss im Referenz-SQLCipher-Build grün sein.

`PRES-005`: Backup-Datei wird nie in-place auf ein bestehendes Ziel schreiben,
Aktion kann abgebrochen werden, Verify/Validate/Restore/Replace/Recover bleiben
getrennt. Desktop `tests/backup.test.ts` ist aktuell grün; DB-/Blob-Integrität,
Power Failure und Legacy Restore bleiben P0.

`PRES-006`: SQLCipher, Temp, Journal/WAL, SHM, Bootstrap, Key Wrapper und
Blobmarker erfüllen aktuelle Cipher-/Artifact-Tests in
`test_sqlcipher_engine.py`, `test_sqlcipher_storage.py`,
`test_streaming_backup.py`, `test_windows_key_wrapper.py`.

`PRES-007`: Health sync bleibt opt-in, owner/device-authorization-bound,
synthetic-only und mit consent/capability recheck. FULL/NEW_ONLY und targeted
import dürfen nicht still history broaden.

`PRES-008`: Kausale Events behalten signatur-, sequence-, parent-, duplicate-,
gap-, collision-, quarantine- und conflict-evidence aus
`test_causal_*` und `test_nostr_sync.py`. Local Platform Event Bus darf keine
fachliche Replay-Nebenwirkung erzeugen.

`PRES-009`: Pairing, Revocation, Recovery, Epoch Rotation und stale invite
werden negativ getestet, bevor Role Separation oder Key Migration. Codepfade:
`backend/lifeledger/nostr_sync.py`, Rust host, Tests `test_nostr_sync.py`.

`PRES-010`: Lokaler Kern funktioniert ohne Network, Relay, Connect, Cloud,
Push oder LifeWeaver. Offline denial/tests sind Releasegate, nicht UI-Annahme.

`PRES-011`: Bestehende synthetische Daten dürfen neu erzeugt werden; bestehende
Capabilities und Security-Garantien dürfen nicht entfernt werden. Ein
Migrationstest darf nicht nur „Delete/reset and works“ belegen.

`PRES-012`: Tauri WebView, local HTTPS/IPC, Backupdialog, Tauri Commands und
Sidecar Start/Stop werden auf Windows referenzverifiziert. Erfolgreicher
Vite-Build ersetzt keine Installer-/OS-/Hello-Abnahme.

`PRES-013`: OpenAPI, Client-Datenmodelle und Backend-Response bleiben
kompatibel oder erhalten bewusste Adapter/Version. Unknown major/API/schema is
fail-closed.

`PRES-014`: Dokumentierte i18n DE/EN, Zeitzone, DST, Screenreader/Keyboard und
responsive behavior werden beim neuen Shell-/Calendar-/Notification-Code nicht
regrediert.

`PRES-015`: Nostr/Marmot Library reuse darf kein internal-sync `nsec` in einen
Messenger Account oder Relay Service verschieben. Cross-account/role key-,
group-, storage- und relay-isolation tests sind Pflicht.

`PRES-016`: Document Safe darf keine medical `DocumentReference` oder Blob als
unautorisierte Kopie übernehmen; Opaque Reference, separate Consent und
VitaFabric read bleiben nachweisbar.

`PRES-017`: Neue Module dürfen keine direkte DB/FS/Key/Network capability
erhalten. Manifest request allein ist keine Authorization.

`PRES-018`: Lock-Screen, Logs, Diagnostic Export, Audit, Outbox, Relay Envelope
und Remote-Storage-Metadaten dürfen keine Secrets/Health-/Messenger-/Vaultdaten
enthalten.

`PRES-019`: Restore und Rotation dürfen eine bestehende aktive DB nicht vor
vollständiger Integritäts-/Owner-/Factor-/Version-/Blobprüfung ersetzen.
Interruption-Killpoints müssen den letzten validen State bewahren.

`PRES-020`: Jede P0-Sicherheits- oder Contractänderung besitzt positive,
negative, replay/tamper/wrong-scope und Regressionfixtures; fehlende Tests
blockieren den Merge.

## 17. Execution Restrictions

1. Keine Änderungen am Anwendungscode vor Abschluss der jeweils benötigten
   P0-Entscheidung und Baseline.
2. Keine Datenbankmigration, Schemaänderung, Rewrap oder automatische
   Neuinitialisierung bestehender Daten.
3. Keine Schlüsselrotation, DEK-Domänenteilung oder Recovery-Formatänderung.
4. Keine Änderung an Pairing, Nostr, Marmot, MLS, Sync Protocol, FULL/NEW_ONLY,
   Revocation oder Eventformat ohne freigegebenen Contract.
5. Keine Änderung vorhandener RFC-/ADR-Status. `Draft`, `Proposed` und
   `Accepted` dürfen nur durch expliziten Governanceentscheid geändert werden.
6. Keine echten Gesundheitsdaten, realen Patienten, Versicherungsnummern,
   medizinischen Berichte, personenbezogenen Identifikatoren oder realen
   Messenger-Schlüssel in Fixtures.
7. Keine automatische Architekturfreigabe. Recommendations und OADs bleiben
   offen, bis der benannte Owner entscheidet.
8. Keine Cloud-, Relay-, Push-, VPN-, NAS- oder AI-Abhängigkeit für Kernmodule.
9. Keine direkte App-/Plugin-/Integration-/Connector-Datenbankverbindung und kein
   VitaFabric-Bypass für Health-Daten.
10. Keine Privilegienerhöhung, systemweite Netzkonfiguration oder Hintergrund-
    daemon als unsichtbare Nebenwirkung.
11. Keine heimliche Reuse/Coalescing von Nostr-/Marmot-/Vault-/Health-Keys.
12. Keine Neuimplementierung, die die Funktionsbaseline nicht als
    Characterization fixtures oder Adapter erhält.
13. Keine Release-, Produktionsdaten- oder Interoperabilitätsclaim aus
    Dokumentstatus, Testnamen, Buildconfig oder CI-Definition allein.
14. Änderungen bleiben auf das jeweilige genehmigte Deliverable beschränkt;
    dieses Handoff-Dokument darf nicht rückwirkend so interpretiert werden, dass
    offene Entscheidungen als angenommen gelten.

## 18. Agent Readiness Verdict

### Verdict: `READY_WITH_CONDITIONS`

Das Dokument ist vollständig genug, um ohne Chat-Konversation an einen Coding
Agent übergeben zu werden. Es enthält Branch/Commit, Vergleich zur historischen
Referenz, tatsächliche Testläufe, relevante Pfade, Vertrauensgrenzen, offene
Entscheidungen, IDs, Gap Register, Deliverables und Regression-Gates.

Die Übergabe ist **nicht** als Freigabe für beliebige Plattformimplementierung zu
verstehen. Für Implementierungsaufträge gilt:

- **Ready:** Dokument-/Governance-Proposals, Baseline-Freeze, Testinfrastruktur,
  Threat-Model, Contract- und OpenAPI-Arbeit ohne Semantik-/Status-/Datenänderung.
- **Conditionally Ready:** additive Facade/App/Shared-Service-Stubs oder
  Feature-Flag-only Vorarbeit nach Entscheidung und P0-Baseline.
- **Blocked:** Schlüssel-/Datenmigration, Pairing/Sync-Änderung, produktive
  Messengerfunktion, Relay-Betrieb, systemprivilegierter Connect/VPN, Plugins mit
  ausführbarem Code, Release und reale Daten.

Ein Code Agent muss vor jedem Work Item die IDs der betroffenen Anforderung,
des OAD, des Gap, des Deliverables, der Regression Tests und des
Owner-Approval-Status im Task selbst wiederholen. Fehlt einer davon, stoppt er
für Architekturreview, statt eine Entscheidung zu erraten.
