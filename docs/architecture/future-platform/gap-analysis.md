# Gap Analysis – Plattformanforderungen

- Version: 1.0
- Stand: 2026-12-19
- Status: Maßnahmenvorschlag; keine Freigabe
- Priorität: `CRITICAL` / `HIGH` / `MEDIUM` / `LOW`

| Gap ID / Komponente | Ist-Zustand → Soll-Zustand; Abweichung und Ursache | Risiko / Priorität / Typ | Maßnahme; RFC/ADR/Spec | Sprintabhängigkeit / messbares Abnahmekriterium |
| --- | --- | --- | --- | --- |
| GAP-01 Platform Core | `IMPLEMENTED`-Teile liegen im FastAPI Slice; shared service contracts, Host-Deployment und API-Versionen fehlen → schlanker plattformweiter Trusted Host ohne Health-Modelle. Ownership nicht abschließend entschieden. | Zu breite TCB, inkonsistente enforcement points. `CRITICAL`, Architekturblocker. | Ownership/Prozesse festlegen; RFC-0002/0014/0016 ergänzen; [ADR-0005](../../../adr/0005-proposed-unified-application-shell.md). | S-026→S-029; jede Protected API hat einen benannten Owner und genau einen getesteten enforcement point. |
| GAP-02 Secure Workspace | Lokale Session und UI-Sperren existieren, aber kein isolierter App-/Plugin-Workspace oder messbare TCB-Grenze → Host-/Prozess-/OS-Risiko getrennt dokumentieren. | Falsche Enklaven-/Isolationsbehauptung. `CRITICAL`, Security-Blocker. | STRIDE/abuse-case Threat Model; process, memory, IPC, clipboard, capture und logging controls; Security Spec. | S-027/S-029; negative Tests zeigen, dass Plugin nicht aus privilegiertem WebView auf Tauri commands, token/key APIs oder Host-Dateien zugreift; OS admin/kernel ausdrücklich als Rest-Risiko. |
| GAP-03 Identity / AuthN / Step-up | Lokale Passwort/TOTP/Passkey/Hello im Slice, aber kein portables Policy-Schema über zukünftige Apps/OS. | UI-only reauth or credential fallback could expose vault/export. `HIGH`, security. | RFC-0003/0018 und `identity-authentication-sprint03.md` erweitern; purpose-bound one-use step-up API samt expiry/revocation. | S-028/S-030; negative tests: expired, reused, wrong purpose, revoked session all deny. |
| GAP-04 Authorization / Consent / Capability | Lokale Health-Checks implementiert; generische non-health domain grants und interprocess enforcement fehlen. | Plugins or apps could bypass platform authorization. `CRITICAL`, security. | RFC-0004/0014/0018, `contract_security_v1`; require identity → consent (when applicable) → capability → access; deny if policy unavailable. | S-028/S-031; each API call, including background jobs and retries, has a negative denial test; UI state alone is insufficient. |
| GAP-05 Cryptography / Key Broker | AES-GCM/Argon2id/SQLCipher used in slice; no versioned centralized scoped Key Broker for domains/apps/relay/MLS. | Key reuse/exposure, wrong assumptions about passkeys. `CRITICAL`, security. | RFC-0010, RFC-0016/0019; revise encryption/key spec and wrapper/recovery contract. | S-028/S-033; API returns operation-scoped opaque handle; module cannot export key; tamper/wrong domain/version rejects without plaintext. |
| GAP-06 Domain key separation | Current Sprint-03 specification calls for a single DEK across protected slice data/backups; new product target needs separate Health, Messenger, Vault, Office and Connect key domains. | **Explicit conflict; no silent change.** Cross-domain compromise/recovery scope. `CRITICAL`, architecture/security blocker. | Owner/security review; proposed [ADR-0007](../../../adr/0007-proposed-domain-key-separation.md); update Security and Storage Contracts, backup format, migration/rollback. | S-028, then S-033; independent random domain keys are cryptographically distinct in fixtures; rotate/recover one domain without changing another; legacy object restore supported or documented reset. |
| GAP-07 Applications / Shell | Burger-Menü existiert im Slice, aber keine Registry, namespaced Routes, versionierte Manifeste oder dynamische Aktivierung/Deaktivierung. | Core-Änderungen für jede App nötig; nicht vertrauenswürdige UI könnte im Host ausgeführt werden. `HIGH`, Architektur. | RFC-0007/0019; [ADR-0005](../../../adr/0005-proposed-unified-application-shell.md); Manifest-, UI-, Navigations- und Einstellungsverträge. | S-030/S-031; eine synthetische App registriert offline Route/Einstellung ohne Host-Codeänderung; Deaktivierung entfernt Route/Abos und erhält verschlüsselte Daten. |
| GAP-08 App domain data | No Calendar/Vault/Contacts/Tasks/Notes data model; current VitaFabric is Health-specific. | FHIR incorrectly reused or direct DB bypass introduced. `HIGH`, architecture blocker. | Extend RFC-0014/0016 with non-health ownership and secure object namespace; Health remains VitaFabric-only. | S-033/S-038; synthetic sample app accesses only its domain namespace; attempt to access Health or another app domain is denied. |
| GAP-09 Plugin runtime / isolation | RFC-0006 schlägt Wasmtime/WASI 0.2 als Draft vor; Runtime/Host fehlen, plattformübergreifende Isolation und UI-Grenze sind unbelegt. | Sandbox-Ausbruch/DoS oder unsicherer Fallback; Plattformabweichung. `HIGH`, Implementierungsblocker. | RFC-0006/0019 plus veröffentlichte WIT-/Limit-/Nachweisverträge; kein unisolierter Fallback. | S-032; Ressourcen-/Fuel-/Zeit-/Importlimits und Ablehnung auf jeder benannten Plattform getestet; ohne Nachweis bleibt die Plattform unsupported. |
| GAP-10 Settings / Dependency / Lifecycle | RFC-0007 beschreibt den Ablauf allgemein, aber kein ausführbares Schema, Lockfile, App-Datenmigration oder Rollback-Vertrag. | Fehlerhafte Updates, veraltete Rechte, Nutzerdatenverlust. `HIGH`, Implementierungsblocker. | RFC-0007/0016/0019; versioniertes Einstellungs-Schema, Digest-Lock, gestufte/atomare Migration und Wiederherstellung. | S-031/S-038; Installations-/Update-/Fehler-/Rollback-/Offline-Abhängigkeitstests erhalten vorheriges Paket und App-Daten. |
| GAP-11 Event Bus / Audit | RFC-0005/0017 sind Drafts; lokale Outbox und kausaler S-025-Event-Store haben unterschiedliche Semantik. | Verwechslung von Fachereignis, Notification, Sync und Audit; Replay-Seiteneffekte. `HIGH`, Sicherheit/Architektur. | RFC-0005/0017 mit S-025 abgleichen; Plattformbus, FHIR-Event-Store, Audit und Message Transport trennen. | S-034; Event-Schema-/Versionsprüfungen; Replay bleibt idempotent und erzeugt keine externen Seiteneffekte; kein Health-Inhalt im lokalen Bus. |
| GAP-12 Notification Service | Keine einheitliche API oder Privacy-/Zustellverträge; Clients besitzen keinen appübergreifenden Notification Service. | Lock-Screen-Datenleck; falsche Zustellgarantien. `HIGH`, Plattformbeschränkung. | Notification-Vertrag vorschlagen: Host API, Privacy-Klassen, Dedupe, lokale Queue, Zustellung best effort. | S-034; gesperrte Benachrichtigungs-Fixtures enthalten keine privaten Inhalte; Duplikate werden zusammengeführt; Zustellung wird nie garantiert genannt. |
| GAP-13 Privacy Transport / Policy | Keine transportneutrale API oder Policy Engine; vorhandene App-/Relay-Adapter decken nur ihren engen Umfang ab. | Unerwünschte Direct-Route, Privacy-Downgrade, SSRF-/DNS-Leak. `CRITICAL`, Architektur/Sicherheit. | [RFC-0022](../../../rfc/0022-privacy-transport-connect-service.md); Endpoint-Identität, Profile, Routing-Policy, DNS und Fallback spezifizieren. | S-035; Adaptertausch über versionierte Schnittstelle; `TOR_REQUIRED` scheitert geschlossen bei Adapter-/DNS-/TLS-Fehler ohne Direct-Versuch. |
| GAP-14 Connect Service | Kein Hintergrunddienst, keine Installer-Integration und kein Dienst-IPC. | Überraschende Netzänderung, privilegierter Dienst kompromittiert, Prozessannahmen je OS. `HIGH`, Plattform-/Implementierungsblocker. | RFC-0022; [ADR-0006](../../../adr/0006-proposed-connect-service-scope.md); Dienstidentität, Privilegtrennung, Consent und Lifecycle. | S-036/S-038; Installation/Start/Stopp/Deinstallation lässt Routen/DNS/Firewall ohne explizite OS-Zustimmung unverändert; geschlossene GUI erhält nur Ciphertext. |
| GAP-15 VPN routing / leak control | Keine App-Proxy-, Selected-App- oder System-VPN-Kontrollen; keine DNS-/IPv6-/Kill-Switch-Nachweise. | Verkehr kann Policy umgehen und dennoch als geschützt erscheinen. `CRITICAL` für VPN, optionaler Umfang. | RFC-0022; native Verträge pro Plattform, explizite Zustimmung und fail-closed Tests. | S-036; IPv4/IPv6/DNS/Netzwechsel/Crash/Neustart-Leakmatrix besteht vor jeder Kill-Switch-Behauptung. |
| GAP-16 Nostr/Marmot semantics | S-024-Testclient vorhanden; Protokoll-/Spezifikationsversionen, Relay-Verfügbarkeit, Recovery und unabhängige Interoperabilität sind offen. | Versionsdrift, verlorener Gruppenstatus, Metadatenleck oder Nachrichtenverlust. `HIGH`, externe Abhängigkeit. | RFC-0010A/0017/0021; NIPs, MIPs, SDK-Lizenz/-Version und Wire-Fixtures pinnen; kein NIP-44-Fallback für MLS-Daten. | S-037; zwei unabhängige Testteilnehmer bestehen Join/Leave/Epoch/Recovery/Replay/Duplikat/Gaps; andernfalls bleibt Funktion experimentell. |
| GAP-17 Local Relay | No relay server implementation; no decision whether to integrate. | New crypto/storage/abuse surface; service key confusion. `MEDIUM`, optional external/deployment dependency. | Existing relay due diligence; separate service/storage keys, quota and no-Mls-key contract; extension RFC-0010A if needed. | S-038; a chosen existing relay stores opaque ciphertext with quota/auth/restart/backup tests; no decrypted payload/MLS secret in relay process. |
| GAP-18 Backup / Recovery / Sync | Backup v3 and S-024/S-025 paths exist; domain key wrapping, retention/tombstone semantics, offline revocation and full power-failure recovery remain open. | Permanent data loss or false revocation/deletion claim. `CRITICAL`, security. | RFC-0010; Storage/Backup/Recovery specs; key-domain decision. | S-033/S-038/S-040; restore/rollback, interrupted rotation, revoked offline device and stale backup tests preserve confidentiality and explicit user choice. |
| GAP-19 Installer / Updates | Windows-Testinstaller-Workflows existieren; Installations-/Update-/Rollbackmodell für Dienst/Extensions und alle OS fehlt. | Privilegienausweitung, unvollständige Deinstallation, unsicheres Update. `HIGH`, Plattformblocker. | RFC-0014/0016/0022; signierte Manifeste, SBOM, gestuftes Update, Rollback. | S-038; Update prüft Signatur und Digest; unterbrochenes Update stellt vorige geprüfte Version wieder her; Deinstallation lässt keine privilegierten Netzänderungen zurück. |
| GAP-20 CI / Test / Security Quality | CI covers existing implementation subset; no universal architecture, multi-OS, plugin/notification/transport suites or release readiness evidence. | Regressions evade tests and documentation overclaims. `HIGH`, process blocker. | RFC-0016/0019, readiness criteria; synthetic-only evidence and manual review approvals. | S-040; CI runs build, unit, integration, negative, FHIR, offline, link and package checks for supported matrix; human approvals recorded. |
| GAP-21 Privacy / Accessibility / Localization | German/English strings exist in desktop slice; no full WCAG 2.2 AA matrix or cross-app locale/timezone contract. | Exclusion, sensitive notification/UI exposure, locale data errors. `MEDIUM`, product quality. | RFC-0007 + UI/accessibility spec; notifications and date/time semantics. | S-032/S-040; automated accessibility checks plus manual keyboard/screen-reader review in DE/EN, timezone/DST and screen-size matrix. |
| GAP-22 Governance / RFC index / Docs | Old assessment stale, RFC-0020 duplicate, RFC-0021 status stale vs S-025; no central traceability/readiness. | Wrong source of truth; implementers infer acceptance. `HIGH`, governance blocker. | This package; update indexes and status accurately; maintain RFC/ADR history and decision owners. | S-026; duplicate RFC IDs resolved; all internal links resolve; no Proposed ADR/RFC is marked accepted without recorded decision. |
| GAP-23 Performance / Limits | Existing >4GiB CI integrity test takes 66.50 seconds; 100MiB files buffered and 10GiB backup staging; plugin/transport budgets undefined. | Login/import latency, RAM pressure, missed background/network deadlines. `HIGH`, implementation blocker. | RFC-0006/0022; define reference hardware and p95/p99 thresholds before optimizing. | S-029/S-034/S-037; benchmark startup, login, import, backup, restore, sync and denial path against agreed budgets; never bypass security checks. |

## GAP-06 Domain key separation

Der First-Slice-Vertrag verlangt aktuell einen unabhängigen DEK für die
geschützten Slice-Daten einschließlich Backups; die neue Plattformanforderung
verlangt voneinander getrennte Schlüsselbereiche für mehrere Apps. Diese
Vorgaben sind nicht gleichzeitig erfüllt, wenn derselbe DEK weiterverwendet
wird. Vor einer Umsetzung sind Eigentümer, Wrapper, Wiederherstellung,
Schlüsselrotation, Datenmigration und Backup-Kompatibilität zu entscheiden.
Bis dahin gilt der bestehende Slice-Vertrag; eine einzelne
App-Domain-Schlüsselstruktur darf nicht als bereits umgesetzt dokumentiert
werden.

## GAP-22 Dokumentations- und Governance-Konsistenz

Das frühere Implementierungs-Assessment bleibt als historische Momentaufnahme
erhalten. RFC-0020-Kollision, veralteter RFC-0021-Reifegrad und zentrale
Querverweise müssen von Maintainers bestätigt und im RFC-/ADR-Index
nachvollziehbar aufgelöst werden. Ein Dokumentstatus `Proposed` oder `Draft`
ist weder Sicherheitsnachweis noch Annahme. Der CI-Check muss später
Nummern-/Link-Konsistenz automatisiert prüfen.

## Prerequisite chain

`GAP-22` governance/source-of-truth → `GAP-02` threat model/TCB →
`GAP-03/04/05/06` identity, policy, keys/contracts → `GAP-01/07/08`
host/domain/app APIs → `GAP-09/10/11/12` runtime/events/lifecycle →
`GAP-13/14/15` transport/service/VPN → `GAP-16/17/18` communication/
relay/recovery → `GAP-19/20/21/23` update/test/quality/performance gates.

This is not a strict serial plan: independent spec review, accessibility
research and performance baselines may proceed in parallel, but implementation
of a dependent protected flow must wait for its own contract and gate.

## Platform 2.0 consolidation mapping

The Platform 2.0 handoff introduces the stable `GAP-P2-*` register without
replacing the historical `GAP-*` rows above.

| Gap-P2 ID | Consolidation evidence | Remaining status |
| --- | --- | --- |
| `GAP-P2-001` | proposed [ADR-0008](../../../adr/0008-proposed-shared-personal-information-services.md) | Owner/Security/Privacy acceptance open |
| `GAP-P2-002` | three PIM draft contracts and capability matrices | no accepted schema/OpenAPI |
| `GAP-P2-003` | [Collaboration and Sharing Model](collaboration-and-sharing-model.md) | key-envelope/protocol/profile open |
| `GAP-P2-004` | `DEL-004` plan in [Transition Roadmap](architecture-transition-roadmap.md) | reproducible SQLCipher baseline still missing |
| `GAP-P2-005` | [Threat Model Proposal](threat-model-proposal.md) | independent Security review open |
| `GAP-P2-006` | [Identity and Cryptographic Domains](identity-and-cryptographic-domains.md) | Single-DEK conflict remains P0 |
| `GAP-P2-007/008` | [Nostr/Marmot Role Separation](nostr-marmot-role-separation.md) | multi-account/MLS/interop/relay proof missing |
| `GAP-P2-009` | [API Compatibility Proposal](api-compatibility-proposal.md) | tooling/EOL and Owner approval open |
| `GAP-P2-010` | DEL-003 plan and [Preservation Matrix](slice-functional-preservation-matrix.md) | baseline artifacts not frozen in this PR |
| `GAP-P2-011` | [Module Framework](app-and-service-module-framework.md) | WASM spike and runtime proof absent |
| `GAP-P2-013/014` | [Storage/Cloud/NAS Model](storage-and-cloud-adapter-model.md) | Document and provider-owner decisions open |

All rows above remain proposed documentation. They do not close an
implementation or security gap merely by adding a file.
