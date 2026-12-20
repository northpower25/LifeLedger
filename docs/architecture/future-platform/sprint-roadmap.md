# Sprint Roadmap – Architekturvorbereitung zur Readiness

- Version: 1.0
- Stand: 2026-12-19
- Status: Vorschlag, nicht terminiert und keine Umsetzungsfreigabe
- Reihenfolge: vorgeschlagene Fortsetzung nach S-025; S-024 bleibt historischer
  Sprint und S-025 ist Implementierungsabhängigkeit des S-024-Testpfads.

## 1. Planung und Annahmen

**Sprintlänge:** 2 Wochen empfohlen. So entstehen häufige Architektur-,
Security- und Nutzerabnahmen; ein Sprint wird nicht überladen, um eine
komplexe Native-/Security-Gate-Abnahme „hineinzudrücken“. Wenn ein Sprint sein
Gate verfehlt, wird er verlängert/gesplittet oder blockiert; Sicherheits- und
Interoperabilitätskriterien werden nicht abgesenkt.

**Kapazitätsannahme (nur Schätzung):** 4 Kern-FTE (Plattform/Client,
Security/Krypto, QA/Automation, Produkt/Architektur) mit durchschnittlich
60 % nutzbarer Sprint-Kapazität = etwa 4,8 Personenwochen je
Zweiwochen-Sprint. Fachjuristische, Accessibility-, OS- und unabhängige
Security-Reviews werden als externe Abhängigkeit zusätzlich terminiert.
Geschätzte Gesamtarbeit für S-026–S-040: **ca. 82–125 Personenwochen**;
bei angenommener Kapazität entspricht das etwa 18–27 Zweiwochen-Sprints.
Die fünfzehn Einträge sind Themen-/Abnahmepakete und können sich in zusätzliche
Kalendersprints aufteilen. Der
nachstehende 15-Sprint-Katalog ist ein Backlograhmen, kein realistischer
fixer 30-Wochen-Zusageplan. Parallelisierung hängt von Fachreview,
Domain-Key-Entscheidung und Plattformzugriff ab.

## 2. Epics und Abhängigkeiten

| Epic | Sprints | Ergebnis / Gate |
| --- | --- | --- |
| E-01 Governance und Verträge | S-026–028 | Aktualisierte Assessment-/Threat-Model-/Identity-/Key-/Consent-/Capability-Verträge; keine widersprüchliche Entscheidung. |
| E-02 Trusted Host und Shell | S-029–033 | Sichere Prozessgrenzen, registrierbare Apps, Einstellungen, Lifecycle, isolierte Erweiterungen und Domain Storage. |
| E-03 Local Events und UX | S-034 | Event/Notification API mit Datenschutz, dedupe, offline/replay semantics. |
| E-04 Privacy Network | S-035–037 | Transport Profiles, optionaler Connect, Nostr/Marmot/Relay contract, no downgrade. |
| E-05 Delivery and conformance | S-038–040 | Installer/update, sample apps, measurable readiness and independent review. |

**Dependency Matrix:** S-026 precedes all; S-027 precedes implementation
architecture; S-028 prerequisites secure storage/auth; S-029 prerequisites
untrusted runtime; S-030 and S-031 can progress after S-027 in parallel with
S-028 policy details; S-032 depends on S-028/029/031; S-033 on S-028/030/031;
S-034 on S-028/030; S-035 on S-027/028; S-036 on S-035; S-037 on S-035/036
plus S-024/S-025 evidence; S-038 on supported contracts; S-039 on all chosen
platform implementations; S-040 on all blocking gates and external reviews.

**Critical path:** S-026 → S-027 → S-028 → S-029 → S-031 → S-032/S-033 →
S-035 → S-036 → S-037 → S-038 → S-039 → S-040. Shell UX / locale work
(S-030) and API contract drafting (part of S-031/S-033/S-034) can run in
parallel but cannot bypass identity, trust or data boundaries.

## 3. Sprints

### S-026 – Repository Review und Architektur-Konsolidierung

- **Ziel:** aktuellen Implementierungsstand, historische Reports, RFC-Kollision
  und source-of-truth auflösen.
- **Voraussetzungen:** keine; arbeitet ausschließlich mit synthetischen
  Nachweisen/Dokumenten.
- **Komponenten/Tasks:** Core/VitaFabric/Apps/RFC/ADR/CI inventarisieren;
  RFC-0020 doppelte ID klären; RFC-0021 und S-024/025 Status synchronisieren;
  Datenschutz- und Scope-Annahmen rückverfolgen.
- **Deliverables:** aktualisierte Assessment, RFC/ADR Matrix, Dokumentenindex,
  bestätigte offene Fragen und Entscheidungseigner.
- **Docs:** RFC-0001–0022, ADR-0001–0007, Source-of-Truth Matrix,
  Implementation Contract.
- **Tests/DoD/Abnahme:** Links und Nummern prüfen; alle Statusangaben haben
  Datei-/Testbeleg oder sind klar `DRAFT/MISSING`; Maintainer bestätigt
  Zuständigkeiten. **Aufwand:** 3–5 PW.
- **Risiken/Blocker/Folge:** kein technischer Architekturentscheid ohne
  Owner-/Maintainerreview; blockiert alle Scope-ändernden Umsetzungen.

### S-027 – Security Baseline und Threat Modeling

- **Ziel:** Threat actors, assets, TCB, trust boundaries und security
  acceptance gates für Health, Vault, mobile, desktop, network and plugins.
- **Voraussetzungen:** S-026.
- **Komponenten/Tasks:** STRIDE/abuse-case model; same-user/local-admin/kernel
  limits; memory/log/clipboard/screenshot/process/IPC; offline and stale
  revocation; recovery abuse; DNS and relay metadata; privacy/data inventory.
- **Deliverables:** threat model, security baseline, residual-risk register,
  data-flow/attacker diagrams, tests for each threat.
- **Docs:** `contract_security_v1`, Security Specs, RFC-0002/0003/0004/0006/0014.
- **Tests/DoD/Abnahme:** independent security reviewer walks each trust
  boundary; every threat is mitigated, accepted explicitly, or blocks feature;
  synthetic fixtures only. **Aufwand:** 5–7 PW.
- **Risiken/Blocker/Folge:** lack of independent review blocks S-040; no
  security control is inferred from OS marketing or GUI behavior.

### S-028 – Identity, AuthN, AuthZ und Key-Management-Vertrag

- **Ziel:** portable policy semantics and resolve single-DEK/domain-key
  conflict without implementation.
- **Voraussetzungen:** S-026/S-027; architecture owner decision on key-domain
  scope.
- **Komponenten/Tasks:** MFA independence/passkey offline semantics; session
  expiry and revoke; purpose-bound step-up; local factor recovery vs data
  recovery; key hierarchy/rotation/domain isolation; failure modes and audit.
- **Deliverables:** versioned identity/step-up/key-management spec and proposed
  Security/Storage Contract changes; ADR-0007 review outcome documented.
- **Tests/DoD/Abnahme:** negative vectors cover expired/replayed/wrong-purpose
  grants, no network, factor loss and key loss; no unwrap-as-login. **Aufwand:**
  6–9 PW.
- **Risiken/Blocker/Folge:** direct conflict with existing single-Slice-DEK;
  S-032 cannot implement domain split until contract/migration accepted.

### S-029 – Secure Workspace und Process/IPC Boundary

- **Ziel:** choose and prove host/process boundary for supported desktop and
  mobile targets.
- **Voraussetzungen:** S-027, initial S-028 API semantics.
- **Komponenten/Tasks:** Tauri/WebView authority reduction; Host/FastAPI
  sidecar role, local IPC peer validation, per-launch tokens/certificates,
  privilege minimization; sandbox/runtime feasibility; clipboard and
  redacted diagnostics; resource budgets and crash behavior.
- **Deliverables:** process/deployment ADR input, IPC threat model and
  architecture proof-of-concept plan; no security demo claims.
- **Tests/DoD/Abnahme:** untrusted local client cannot call protected routes
  without host-authenticated context; stale/replay/oversized IPC denied;
  TCB/restrictions explicitly documented. **Aufwand:** 5–8 PW.
- **Risiken/Blocker/Folge:** same-user OS threat may remain unsolved by design;
  blocks third-party extension execution and production readiness.

### S-030 – Unified Application Shell

- **Ziel:** declarative navigation, shell states, accessibility and localization
  contract.
- **Voraussetzungen:** S-026/S-027; no requirement that app framework be
  executable plugins.
- **Komponenten/Tasks:** shell layout per Desktop/Mobile/Web; navigation
  namespaces; focus/accessibility; responsive breakpoints; app lifecycle UI;
  locale/zone catalog and error states.
- **Deliverables:** proposed ADR-0005, UX/API spec and synthetic demo fixture
  contract (not a product app implementation).
- **Tests/DoD/Abnahme:** keyboard route access, screen-reader semantics,
  responsive content, DE/EN string coverage; manual WCAG 2.2 AA review plan.
  **Aufwand:** 4–6 PW.
- **Risiken/Blocker/Folge:** same widgets across OS may reduce accessibility or
  native ergonomics; S-031 registry builds on this contract.

### S-031 – Application Registry und Settings Framework

- **Ziel:** offline registry, manifest, route/settings metadata, dependencies
  and lifecycle contracts.
- **Voraussetzungen:** S-027/S-030; S-028 capability names and key API draft.
- **Komponenten/Tasks:** app identity/version/digest manifest; local registry
  state; route/settings schema and migrations; dependency lockfile; enabled /
  disabled / broken states; update and rollback semantics; localized resources.
- **Deliverables:** `application_manifest_v1`, Navigation/Settings spec,
  dependency and compatibility matrix.
- **Tests/DoD/Abnahme:** synthetic app registers a route and isolated setting
  without source edit to shell; missing dependency fails offline with clear
  error; unknown major schema denied. **Aufwand:** 5–7 PW.
- **Risiken/Blocker/Folge:** registry metadata is not authorization; S-032
  consumes the host imports and lifecycle.

### S-032 – Plugin Runtime und Capability Enforcement

- **Ziel:** determine if WASM/Wasmtime safely supports the intended target
  matrix and publish enforceable plugin API.
- **Voraussetzungen:** S-027/S-028/S-029/S-031.
- **Komponenten/Tasks:** WIT interfaces, module/package signature, capability
  mediation, quotas (CPU/fuel/time/RAM/disk/network), cancellation, host
  imports, plugin failure isolation, UI/non-UI split.
- **Deliverables:** RFC-0006/0019 changes, supported-host matrix, conformance
  test vector package and no-run fallback policy.
- **Tests/DoD/Abnahme:** deny direct FS/network/key/DB access; resource-limit
  exhaustion is bounded, no partial write, host remains responsive; each OS
  has independent isolation evidence. **Aufwand:** 6–10 PW.
- **Risiken/Blocker/Folge:** Wasmtime mobile support / API surface unverified;
  if a host lacks evidence, WASM extensions stay unsupported there.

### S-033 – Secure Storage und Domain Isolation

- **Ziel:** versioned Health and non-Health persistence contracts, backup,
  domain key isolation plan.
- **Voraussetzungen:** S-028 key decision, S-029 host boundary; VitaFabric
  contract owners.
- **Komponenten/Tasks:** health objects via VitaFabric only; app namespace for
  Vault/Office; ciphertext-only persistence, storage metadata minimization,
  key wrapper/rotation/recovery, blob and backup versioning, migration
  rollback, retention/tombstone harmonization.
- **Deliverables:** updated Storage/Backup/Security contracts and migration
  plan; if no accepted domain-key decision, document exact block and preserve
  current model.
- **Tests/DoD/Abnahme:** cross-domain key/use attempts denied; wrong domain
  AAD/tamper fails closed; backup restores each namespace; no live data. **Aufwand:** 6–9 PW.
- **Risiken/Blocker/Folge:** no claim of domain isolation until actual wrappers,
  encryption and recovery tests pass; S-038 sample apps depend on this.

### S-034 – Event Bus und Notification Contracts

- **Ziel:** separate platform event bus, audit, application notification intent
  and domain sync transport.
- **Voraussetzungen:** S-028/S-030/S-031.
- **Komponenten/Tasks:** owner/version/schema registry, payload minimization,
  idempotence, retry/DLQ bounds, event expiry and retention, notification
  dedupe, permission/lock screen privacy, local queue, APNs/FCM boundaries.
- **Deliverables:** normative local Event and Notification APIs; RFC-0005/0017
  change set; accessibility/localization notification requirements.
- **Tests/DoD/Abnahme:** no sensitive payload in bus/push/locked OS; duplicate
  notification collapsed; audit and event failures reported explicitly;
  background delivery marked best-effort. **Aufwand:** 5–7 PW.
- **Risiken/Blocker/Folge:** platform push availability cannot be guaranteed;
  S-037 messenger notifications must not decrypt messages.

### S-035 – Privacy Transport Framework

- **Ziel:** transport-neutral request, endpoint identity, policy, adapter and
  error contracts.
- **Voraussetzungen:** S-027/S-028; proposed RFC-0022 review.
- **Komponenten/Tasks:** capabilities/profiles; `REQUIRED/PREFERRED/ALLOWED`;
  selection/fallback; DNS/IPv4/IPv6; endpoint validation; proxy interface;
  connection lifecycle, audit, diagnostics and network switch states.
- **Deliverables:** RFC-0022 base accepted or returned for revision; versioned
  transport API and synthetic conformance tests.
- **Tests/DoD/Abnahme:** adapter substitution without app protocol change;
  `TOR_REQUIRED` denial never attempts Direct; redirect/rebinding/private IP
  denied unless explicitly authorized. **Aufwand:** 6–9 PW.
- **Risiken/Blocker/Folge:** Tor excludes many UDP/QUIC flows; transport
  availability and metadata leak must be explicit; precedes Connect.

### S-036 – Connect Service Architecture

- **Ziel:** installed/optional per-user service contract; native system VPN
  later and consent-gated.
- **Voraussetzungen:** S-027/S-029/S-035; ADR-0006 review.
- **Komponenten/Tasks:** Windows/systemd/launchd agents; Mobile VPN extension
  boundaries; service identity/IPC; least privilege; uninstall/upgrade;
  explicit user approval; selected-app/system-wide modes; firewall/DNS/
  leak/kill-switch policy and support matrix.
- **Deliverables:** RFC-0022 Connect chapters, service threat model, installer/
  consent interaction and platform feature matrix.
- **Tests/DoD/Abnahme:** installer creates no routes/DNS/firewall/proxy changes;
  no system-wide VPN without explicit OS grant; service locked-UI path stores
  only ciphertext; fail-closed network tests before any kill-switch claim.
  **Aufwand:** 6–10 PW.
- **Risiken/Blocker/Folge:** iOS has no universal background daemon; system
  networking highly privileged; no all-platform deployment guarantee.

### S-037 – Nostr Relay und Marmot Contracts

- **Ziel:** versioned split among Nostr, Marmot/MLS, transport, app semantics
  and authorization; decide integrate/operate local relay.
- **Voraussetzungen:** S-028/S-034/S-035; use current S-024/S-025 test path
  only as evidence.
- **Komponenten/Tasks:** pin NIPs/MIPs/SDK/license; message compatibility
  matrix; device/group lifecycle; replay/dedupe/gaps; ciphertext at rest;
  relay authentication/quotas/retention; external dependency and API review.
- **Deliverables:** revised RFC-0010A/0017 and relay deployment spec; local
  relay selection assessment with no unreviewed own implementation.
- **Tests/DoD/Abnahme:** independent-client interop for join/leave/rotation/
  restore; relay has no user/MLS keys or plaintext; offline/stale relay
  events never bypass authorization. **Aufwand:** 7–10 PW.
- **Risiken/Blocker/Folge:** Marmot active development, relay availability,
  metadata and nondeterministic delivery; S-039 production review scope.

### S-038 – Installer, Update und Service Lifecycle

- **Ziel:** secure distribution and recoverable update/rollback for installed
  apps, WASM packages, Connect service and optional adapters.
- **Voraussetzungen:** S-029/S-031/S-032/S-036; signing, release and OS
  maintainers identified.
- **Komponenten/Tasks:** package signature/hash/SBOM, reproducible artifact,
  least-privilege install, offline install, staged update, migration backup,
  interruption recovery, uninstall and route cleanup.
- **Deliverables:** per-platform deployment contracts and tested release
  checklists.
- **Tests/DoD/Abnahme:** invalid signature/digest rejected; interrupted
  upgrade rolls back to prior verified artifact; uninstall preserves or
  explicitly removes encrypted app data; network settings restored. **Aufwand:** 5–8 PW.
- **Risiken/Blocker/Folge:** App Store entitlements, certificate/driver
  signing and license review; blocks broad distribution.

### S-039 – Referenzanwendungen und Conformance Tests

- **Ziel:** validate platform contracts with synthetic app scenarios, not
  deliver full product apps.
- **Voraussetzungen:** S-030–038 relevant contracts; health tests remain on
  VitaFabric.
- **Komponenten/Tasks:** minimal synthetic manifests/capabilities for Health,
  Vault, Calendar, Contacts, Tasks, Messenger; run lifecycle, step-up,
  namespace, privacy, localization, offline, storage and transport contracts.
- **Deliverables:** application readiness matrix, API compatibility suite,
  platform support evidence and prioritized residual gaps.
- **Tests/DoD/Abnahme:** each sample app registers, enforces permission,
  locks/revokes, restores safely, localizes and runs offline for its declared
  use; Health is only accessed through VitaFabric. **Aufwand:** 7–10 PW.
- **Risiken/Blocker/Folge:** contract-only tests can hide real UI/runtime
  limits; at least one vertical test per supported client is required.

### S-040 – Security Review und Platform Readiness

- **Ziel:** independent assess implementation evidence and decide readiness
  gates for next applications; no self-approval.
- **Voraussetzungen:** S-027–039 completed as applicable; maintainer and
  independent reviewers; synthetic-only test environment.
- **Komponenten/Tasks:** test matrix and threat coverage; code/dependency/
  license/SBOM review; restore drill; recovery, privacy/accessibility and
  performance evidence; unresolved risk acceptance; approval record.
- **Deliverables:** signed/dated readiness report, release decision matrix,
  accepted residual risks, blocked/unblocked app profiles.
- **Tests/DoD/Abnahme:** all P0/critical gates passed and negative tests
  recorded; exact commands/results and supported platform versions listed;
  explicit human decision; no unresolved `CRITICAL` gap. **Aufwand:** 6–10 PW.
- **Risiken/Blocker/Folge:** documentation cannot substitute for test/review;
  any failed critical gate returns the owning sprint to active work.

## 4. Milestones and release gates

| Milestone | Includes | Gate / authorization |
| --- | --- | --- |
| M-ARCH – Architekturvorbereitung | S-026–028 | RFC/ADR/contracts reviewed; no implementation authorisation implied beyond existing slice. |
| M-CORE – Plattformimplementierung | S-029–036 | Host, shell, domains, capabilities, storage, notifications/transport pass per-sprint tests. |
| M-REF – Referenzanwendungen | S-037–039 | Synthetic scenario matrix and supported clients complete; no full applications required. |
| M-READY – Platform Readiness | S-040 | Independent security/architecture review and documented human approval. |
| M-PROD – Produktive Freigabe | Subsequent, separately scoped work | Real health data/product release only after all privacy/legal/security/recovery/operational gates; this roadmap does not grant it. |

## 5. Definition of Done shared by all sprints

Scope, dependency and owner named; RFC/ADR/contract links updated; positive,
negative and regression test requirements mapped; synthetic fixtures only;
access-control and failure cases explicit; measurements use named hardware;
all internal links valid; status facts separated from assumptions/proposals;
no security policy is downgraded for timing/performance; changes are reviewed
by the responsible human owner; no release approval is implied.

## 6. Platform 2.0 consolidation adjustment

This documentation-only proposal refines, but does not cancel, S-026–S-040:

| Consolidation work | Existing sprint | New dependency/gate |
| --- | --- | --- |
| ADR-0008 and PIM contract review | S-026/S-028/S-031 | Owner/Security/Privacy review; no PIM implementation before acceptance |
| Threat model and process boundaries | S-027/S-029 | independent Security review before plugin/privileged/service code |
| key/backup decision package | S-028/S-033 | resolves Contract conflict before any store migration |
| PIM implementation facades | S-031/S-033/S-038 | depends on contracts, baseline and version policy |
| collaboration and sharing | S-028/S-033/S-037 | depends on key epoch, invitation and offline merge decisions |
| Nostr role separation | S-037 | device sync and account Messenger are independent products |
| storage/cloud adapter | S-033/S-037 | ciphertext-only metadata and provider-loss proof |
| API compatibility | S-031/S-033/S-039 | generated diff and old/new client matrix |
| release evidence (`DEL-012`) | S-040 | human security/restore/platform approvals |

The preferred PIM implementation sequence is Contacts -> Calendar -> Tasks,
with a domain-only facade before UI changes. This order is a proposal and may
be changed by Owner review without changing the service ownership decision
documented in ADR-0008.
