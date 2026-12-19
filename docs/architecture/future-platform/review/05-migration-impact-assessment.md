# Migration Impact Assessment

## Purpose

Bewertung der Auswirkungen vorgeschlagener Architekturänderungen. Die Analyse
ist ein Gate vor Implementierung und keine Entscheidung zugunsten einer
Änderung.

## Scope

Alle Zieländerungen aus [Future Platform](../), bewertet gegen den Slice am
Commit `9801411167ca81f22144567b83f784433b7a98bc`. Keine Produktionsmigration
wird in Phase 1 ausgeführt.

## Evidence

- Baseline und Capabilities:
  [01-repository-baseline.md](01-repository-baseline.md),
  [02-functional-inventory.md](02-functional-inventory.md)
- Architekturkonflikte:
  [03-architecture-gap-analysis.md](03-architecture-gap-analysis.md)
- Kompatibilitätsregeln:
  [04-compatibility-matrix.md](04-compatibility-matrix.md)
- Persistenz-/Backup-/Securityverträge im aktuellen Slice:
  [Schema](../../../../backend/lifeledger/schema.sql),
  [Database](../../../../backend/lifeledger/database.py),
  [Streaming Backup](../../../../backend/lifeledger/streaming_backup.py),
  [Security Contract](../../../../specifications/contracts/contract_security_v1.md)

## Findings

### Klassifikationsschema

| Klasse | Bedeutung |
| --- | --- |
| `NO_MIGRATION_REQUIRED` | Reine Dokument-/Governanceänderung ohne Laufzeit- oder Datenänderung. |
| `ADDITIVE_CHANGE` | Neuer, optionaler Pfad ohne Änderung bestehender Garantien. |
| `BACKWARD_COMPATIBLE_MIGRATION` | Reader/Adapter oder kontrollierte Lazy-Migration erhält alten Betrieb. |
| `BREAKING_CHANGE` | Bestehende Clients, Daten oder Konfiguration werden inkompatibel. Explizite Genehmigung erforderlich. |
| `REQUIRES_ARCHITECTURE_DECISION` | Ziel oder Konflikt ist vor Planung nicht entscheidbar. |

### Bewertete Änderungen

| Änderung | Aktuell → Ziel | Betroffene Flächen | Migration / Daten | Tests und Rollback | Klassifikation |
| --- | --- | --- | --- | --- | --- |
| MA-01 Commit-/Status-Baseline aktualisieren | Historisches `29fb2ee...` → aktuelles Review | Nur Dokumente | Keine Laufzeitdaten | Link-/Statuscheck; Git-Revert nur Doku | `NO_MIGRATION_REQUIRED` |
| MA-02 RFC-0020-Nummern/Governance bereinigen | Doppelte Nummer → eindeutige Identität | `rfc/`, Index, Referenzen, ggf. externe Links | Keine Schemaänderung; Redirect/Alias für Links | Referenzscanner; alte relative Links erhalten | `ADDITIVE_CHANGE`, Governanceentscheidung |
| MA-03 Reproduzierbare SQLCipher-Dependency | Fehlen im Standardmanifest → deklarierter Plattformpfad | `pyproject.toml`, Build-/CI-Skripte, Developer Doku | Keine Datenänderung | Clean install, Storage-/Engine-Suite; Dependency-Revert | `ADDITIVE_CHANGE` |
| MA-04 API-Vertrag versionieren | `/api/v1` + OpenAPI → explizite Version-/Deprecation-Policy | `app.py`, `openapi`, Frontend-Client | Keine Datenänderung bei `v1`-Erhalt | Consumer Contract, `/v1` Golden; Adapter abschalten und alte Route behalten | `ADDITIVE_CHANGE` |
| MA-05 VitaFabric-Modul-/Prozessgrenze | Gatewaylogik im FastAPI-Prozess → kontrollierter Gateway/optional eigener Prozess | `app.py`, Repositorymodule, Tauri/IPC, Deployment | Keine DB-Verlagerung ohne weiteres; Connection/Keys/Transactions betroffen | Characterization vor Extraktion, Fault injection, Offline; Route zurück auf In-Process-Adapter | `REQUIRES_ARCHITECTURE_DECISION` |
| MA-06 Platform Shell/Registry | Tauri-Screens/Menü → versionierte App Registry und Shell | `frontend-desktop/src/`, Tauri Commands | Settings-/Navigationstate; Datenmodelle nicht zwingend | UI-Journey, alte Direktnavigation, App without cloud; Feature Flag zurück | `BACKWARD_COMPATIBLE_MIGRATION` |
| MA-07 Plugin-WASM/WIT-Host | Kein Host → isolierter Default-deny-Host | Neue Host-, Manifest-, Signature-, Lifecyclekomponenten | Neue Capability-/Registry-/Auditdaten; keine Health-DB-Freigabe | Sandbox escape negative, timeout, quota, unknown version; Host deaktivieren | `ADDITIVE_CHANGE`, Architekturentscheidungen zu ABI/WASM |
| MA-08 Domain-Key-Trennung | Ein Slice-DEK → Health/Messenger/Vault/Office/Connect Keys | Crypto, Identity, Bootstrap, Backup, alle persistierten Payloads | Rewrap/Migration aller Datendomänen; Backupformat, Recovery, Rotation und Tombstones betroffen | Known-answer, old v3 restore, partial migration, wrong owner; Rollback nur vor finalem single-write | `BREAKING_CHANGE` und `REQUIRES_ARCHITECTURE_DECISION` |
| MA-09 Health/Nicht-Health-Domain-Storage | Health in VitaFabric; andere Apps leer → getrennte Domain Stores | neue Domainmodule, Registry, APIs, Shell | Neue Schemas oder DBs; keine automatische Verschiebung bestehender Health-Daten | Direct-DB-deny, cross-domain, backup/restore, migration fixtures | `REQUIRES_ARCHITECTURE_DECISION`; später additiv |
| MA-10 Identity/Consent-Delegation | Ein Owner/Self-Consent → Geräte/Familie/Delegation | Identity, Grant Store, API, Audit, Sync | Versionierte Identity-/Grantmodelle; bestehende Grants materialisieren | Revoke, expiry, purpose binding, offline stale device; Feature-Flag/Rollback | `BACKWARD_COMPATIBLE_MIGRATION` bei klarer Abbildung, sonst `BREAKING_CHANGE` |
| MA-11 FHIR-Erweiterung | 3 R4-Ressourcen → weitere Profile/Types | FHIR Parser/Validator, OpenAPI, UI, Export | Bestehende Ressourcen bleiben byte-/semantikkompatibel soweit möglich | Roundtrip, Terminologie, unknown extension, old client; Profilgate deaktivierbar | `ADDITIVE_CHANGE`; Unerwartete Ressourcen fail-closed |
| MA-12 Causal Event Platform | enger Patient-Eventstore → generischer Eventcontract | Eventstore, Outbox, Audit, Sync, Apps | Event-Envelopes, Checkpoints, Tombstones, Rebuild-Projektion | Replay, fork, duplicate, crash, version skew; Projektion wieder aus altem Store bauen | `REQUIRES_ARCHITECTURE_DECISION` |
| MA-13 Marmot/Nostr produktiv | experimenteller synthetischer Pfad → produktiver Sync | Nostr, Marmot-Host, Device UI, Security, Relaydeployment | Eventrevision, Device/Revocation, Relaystate, Queue | Zwei-/Mehrgerät, offline, replay, malicious relay, backup/restore; externen Sync deaktiviert lassen | `BREAKING_CHANGE` bis Interop/Protocol/Fallback-Vertrag |
| MA-14 Mobile/Web-Clients | Platzhalter → neue Clients | neue Repos/Pfade, API Negotiation, OS Security | lokale Clientstores, Keys/Cache pro Plattform | Offline, credential, consent, API-old/new, logout | `ADDITIVE_CHANGE` für bestehendes API; keine Plattform darf health DB direkt öffnen |
| MA-15 Optional LifeWeaver | Konzept → optionaler AI/MCP/Agent-Layer | Provideradapter, Capability Contracts, Audit, Consent | Zulässige Datenexportraten/Telemetry; keine Kernmigration | no-provider, denied consent, timeout, leakage, degraded mode | `ADDITIVE_CHANGE`; Pflichtabhängigkeit verboten |
| MA-16 Connect/VPN | Konzept → OS-native Opt-in-Komponente | Native Daemons/Provider, Firewall/DNS, Billing/Policy | Config und Systemstate außerhalb App-DB | uninstall, rollback, DNS/IPv6 leaks, denial, privilege revocation | `REQUIRES_ARCHITECTURE_DECISION`; potenziell `BREAKING_CHANGE` |
| MA-17 Signed Release/Update | Unsigned interner MSI/NSIS-Test → signierter Updatepfad | CI, Installer, Version, Trust Store | Updatecache und Konfigurationsmigration | install/upgrade/downgrade/offline rollback/signature failure | `ADDITIVE_CHANGE`, bei Installer-/Datenpfadwechsel möglicherweise brechend |

### Generische Migrationsfolge

1. Architektur-/Contractentscheidung und Threat-Model-Delta dokumentieren.
2. Aktuelle Charakterisierungs- und Kompatibilitätsfixtures einfrieren.
3. Altformat/Altinterface lesbar behalten; Adapter oder Proxy einführen.
4. Neuen Writer additiv oder feature-gated aktivieren.
5. Migrations-Backup und Preflight-Prüfung erzwingen.
6. Transaktional oder resume-fähig migrieren, Fortschritt auditieren.
7. Schatten-/Dualread ohne Nebenwirkung vergleichen.
8. Controlled rollout, Monitoring und Owner-Rollback.
9. Altpfad erst nach expliziter Daten-/Client-Rückkehrentscheidung abtragen.

### Datenverlust- und Security-Klassen

**Höchstes Risiko:** Domain-Key-Trennung, Schema-Rewrap, Backupformat, Identity
Recovery, Restore über verschiedene Owner, Event-Rebuild und OS-Routing.

**Verboten:** automatisches Löschen inkompatibler Daten, stummes Reinitialisieren,
Fallback auf unverschlüsselte SQLite-/HTTP-Pfade, implizite Capability-Erweiterung
oder Migration über Klartext-Export ohne genehmigte Threat-Bewertung.

## Risks

- Ein „schneller“ Single-Writer-Wechsel kann alte Backups unlesbar machen.
- Rollback ist nach Schlüsselabwurf oder Altdatenmutation nicht garantiert.
- Config-Alias kann vermeintlich additive Migration zum unerkannten Security-Bypass
  machen, etwa beim Dev Mode.
- API-Adapter schützen nicht automatisch Event- oder Semantikkompatibilität.

## Recommendations

1. MA-08, MA-09, MA-10, MA-12, MA-13 und MA-16 bis zu expliziten
   Architekturentscheidungen blockieren.
2. MA-03, dokumentarische RFC-Klarheit und Contract-/Baseline-Tests zuerst
   umsetzen.
3. Für jede Datenmigration ein gehashter, synthetischer Alt-Fixture-Satz,
   Backup/Restore und integrierten Killpoint-Test fordern.
4. Production Migration von „synthetische Testdaten dürfen neu initialisiert
   werden“ strikt trennen.
5. Keine Breaking Change ohne Freigaberecord, Support-/Deprecationfenster,
   Restore und Rollback-Nachweis.

## Open questions

- Welche aktuellen synthetischen Backups sind längerfristig unterstützte
  Fixtures?
- Wann ist Downgrade verpflichtend, und wann genügt Forward Recovery?
- Welche Altformate dürfen nach erfolgreicher Migration beibehalten werden?
- Welche Daten dürfen nur lokal und niemals zur Migration über externe Tools
  ausgegeben werden?

## Acceptance criteria

- Jede vorgeschlagene Änderung enthält Ist, Ziel, Dateien/Komponenten,
  Interfaces, Daten, Schema/Config, Adapter, Tests, Rollback, Datenverlust und
  Security.
- Breaking Changes sind markiert und blockiert.
- Jede Migration hat eine nicht-destruktive Vorprüfung und sichere Rückkehr.
- Keine bestehende Fähigkeit wird entfernt, bevor Ersatz und
  Charakterisierungstest nachgewiesen sind.
