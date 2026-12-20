# Platform Readiness Checklist und Traceability

- Version: 1.0
- Stand: 2026-12-19
- Status: vorgeschlagene Abnahme; Plattform ist zum Zeitpunkt dieses Reviews
  nicht als produktionsbereit belegt

## 1. Platform Readiness Gates

Status in der Spalte „Ist“ ist nur für den bewerteten Repo-Commit gültig.
Alle Tests verwenden synthetische Daten. Ein Dokumentstatus `SPECIFIED` oder
`DRAFT` ist kein Testergebnis.

| Gate ID | Messbares Kriterium / erforderlicher Nachweis | Testform / negatives Verhalten | Ist |
| --- | --- | --- | --- |
| PR-01 App registration | Eine neue signierte synthetische App wird offline per versioniertem Manifest registriert, ohne Änderung an Shell/Core-Code. | Valid manifest succeeds; tampered digest, unknown major API, missing dependency fail closed. | `MISSING` |
| PR-02 Navigation/settings | Aktivierte App ergänzt namespaced route/settings; Deaktivierung entfernt UI/Subscribers, nicht stillschweigend ihre Nutzerdaten. | Route collision, invalid schema, locale missing and migration failure tested. | `MISSING`; current burger menu only |
| PR-03 Capability enforcement | Host checks the exact operation on every foreground and background request; UI/manifest cannot grant. | Missing/revoked/expired/wrong-scope capability denies; policy service unavailable denies. | Partial Slice implementation; general app contract `MISSING` |
| PR-04 Consent | Health request requires current identity, consent, capability and VitaFabric authorization. | Revoke while request queued/running; new read/write denied and old token/event cannot bypass. | Slice-specific implemented/tested; future app APIs not proven |
| PR-05 Step-up | Sensitive operations consume one-use, purpose/resource/session-bound grant within approved maximum age. | Expired/replayed/wrong-session/wrong-purpose grant denied. | Not platform-wide |
| PR-06 Key-domain separation | Health, Vault, Messenger, Office and Connect encryption keys differ; compromise/recovery/rotation of one domain does not decrypt others. | Cross-domain ciphertext/key substitution fails; rotate one domain and restore others. | `BLOCKED` by current shared Slice DEK contract |
| PR-07 Secure Storage | App persists opaque/encrypted objects through its scoped contract; no direct path to host DB/files. | Attempted DB/filesystem/path traversal, untrusted app import denied; tamper fails closed. | Slice storage exists; app-scoped storage `MISSING` |
| PR-08 Offline operation | Installed app core lifecycle and protected local data functions offline. | Network denied; no cloud/registry dependency; pending operation state is explicit. | Current Windows Health slice and test prototype only |
| PR-09 Module lifecycle | Install/enable/disable/update/remove affects process, routes, subscriptions, capabilities and data according to reviewed contract. | Interrupted migration/upgrade rolls back; disabled module cannot access host. | `MISSING` |
| PR-10 Plugin isolation | WASM host enforces allowed imports and bounded CPU/fuel/memory/time/disk/network on every supported platform. | Escape, resource exhaustion, malformed module and direct socket/files denied. | `MISSING` |
| PR-11 Event/notification privacy | Events are versioned/minimized; notifications dedupe and expose no private content while locked. | Inspect persisted/outbound payloads; locked OS shows generic or nothing. | `MISSING` platform-wide |
| PR-12 Transport policy | Adapter switch respects endpoint and minimum security requirements. | `TOR_REQUIRED` + Tor/DNS/cert failure never attempts Direct; endpoint/DNS rebinding rejected. | `MISSING` |
| PR-13 Connect service | Installation alone changes no system routes/DNS/firewall/proxy; GUI closed service receives ciphertext only when OS permits. | Snapshot network config before/after install, upgrade, crash and uninstall; verify no content key in service. | `MISSING` |
| PR-14 VPN privacy | System/selected-app VPN has explicit OS consent and leak controls per platform. | IPv4, IPv6, DNS, LAN, sleep, switch, tunnel loss, process crash, reboot, kill switch and uninstall matrix. | `MISSING` |
| PR-15 Messaging interoperability | Exact pinned NIP/MIP/SDK versions pass independent implementation vectors for group lifecycle and transport. | Join/leave/rotation/replay/duplicate/gap/recovery + relay loss/metadata inspection. | Synthetic S-024 path; independent/productive gates open |
| PR-16 Secure backup/restore | Versioned encrypted backup restores every in-scope domain and refuses tamper/wrong key without replacing active state. | Empty/existing db, interrupted restore/rotation, stale revocation/tombstone, disk full. | Slice backup v3 implemented, full gates open |
| PR-17 Updates/rollback | Package signature/digest/SBOM validated; failed update restores last verified runnable version. | Invalid signer, missing dependencies, crash at each publication step, offline rollback. | Windows test installer partial; universal app/service update `MISSING` |
| PR-18 Accessibility/i18n | WCAG 2.2 AA acceptance evidence for target desktop/web surfaces; platform equivalents on mobile; DE/EN complete. | Manual keyboard/screen-reader/zoom/contrast plus automated checks; locale/timezone/DST/error tests. | Desktop DE/EN code exists; conformance `MISSING` |
| PR-19 Audit/diagnostics | Security events are tamper-evident per contract, data-minimized, bounded; diagnostic opt-in and redaction. | Audit outage behavior, no secret/health marker in all logs, rotation/retention. | Slice-specific audit exists; independent proof open |
| PR-20 Performance/resource budgets | Reference hardware and synthetic dataset documented; p95/p99 targets met for login, import, lock, backup, restore, sync and denial. | Benchmark warm/cold start, memory pressure, 100MiB/10GiB paths, disk-full and contention. | `MISSING` evidence; current known latency risks |
| PR-21 Independent review | Threat model, dependency/license/SBOM, security review and restore drill independently signed and unresolved CRITICAL gaps none. | Record exact scope, date, reviewer, command/results, findings and explicit owner decision. | `MISSING` / not run in this task |

Readiness conclusion: PR-01–21 are not all satisfied. Current synthetic
Windows and Marmot functionality is development/test evidence only; it does
not permit real health data, a public release or a general platform-readiness
claim.

## 2. Requirement-to-acceptance Traceability

| Req ID | Requirement | Component | RFC / ADR | Specification / Constraint | Sprint | Test ID / acceptance criterion |
| --- | --- | --- | --- | --- | --- | --- |
| RQ-01 | Unified shell, app/navigation/settings registry, responsive accessible UI, DE/EN | Shell / Application Host | RFC-0007/0016; ADR-0005 | PR-01/02/18; TR-16 | S-030/S-031/S-039 | PR-01, PR-02, PR-18: independent app registers route/settings offline, with no shell edit; WCAG and locale evidence. |
| RQ-02 | Apps have isolated lifecycle, dependencies, capabilities and app-owned data | App Registry / Plugin Host / Domain services | RFC-0004/0006/0014/0019; ADR-0005 | PR-03/07/09/10; TR-01 | S-029/S-031/S-032/S-033 | manifest/permission negative suite; disable revokes API/subscriptions; no direct DB/FS/key. |
| RQ-03 | AuthN/AuthZ/Consent/Crypto/Key/Recovery are distinct | Identity / Policy / Key Broker | RFC-0003/0004/0010/0018; ADR-0007 | PR-03–06/16; TR-02/03 | S-027/S-028/S-033 | wrong purpose/expired/replay denied; decrypt does not create session; auth recovery cannot decrypt data. |
| RQ-04 | Separate Health, Messenger, Vault, Office and Connect key domains | Key Broker / domain stores | RFC-0010/0013/0014; ADR-0007 Proposed | PR-06/16; GAP-06 | S-028/S-033 | cross-domain key substitution fails; independent rotate/restore; blocked until updated contract. |
| RQ-05 | Optional background Connect; no default system-wide network changes | Connect Service / Installer | RFC-0022; ADR-0006 | PR-13/17; TR-05/06 | S-036/S-038 | network configuration snapshot unchanged through install/uninstall absent explicit consent. |
| RQ-06 | Policy-based transport adapters; no privacy downgrade | Transport Manager | RFC-0022 | PR-12/14; TR-06/07/12 | S-035/S-036 | adapter conformance; Tor-required failure yields deny/no direct route; DNS and redirects validated. |
| RQ-07 | Nostr protocol, Marmot/MLS, transport, application, identity remain separate | Messenger/Sync/VitaFabric | RFC-0010/0010A/0017/0021; RFC-0022 dependency | PR-15; TR-08/09/11/14 | S-037 | pinned vector tests; group change/replay/dedupe/recovery; no NIP-44 downgrade for Health. |
| RQ-08 | Optional local relay stores/forwards ciphertext with separate keys | Relay / Connect | RFC-0010A + RFC-0022 | PR-13/15; TR-08/09/14 | S-037 | relay never holds MLS private state or decrypts; quota/auth/restore and metadata tests. |
| RQ-09 | Privacy-safe cross-app notifications, locked state, APNs/FCM best-effort | Notification Host | RFC-0005/0017/0022; RFC-0016 | PR-11/18; TR-05/10 | S-034/S-039 | lock-screen payload scan; duplicate/out-of-order and permission-denial tests. |
| RQ-10 | Health, Vault, Calendar, Contacts, Tasks, Messenger validate platform completeness | Reference app fixtures | RFC-0007/0013/0019; ADR-0005/0007 | PR-01–18; TR-02–16 | S-039 | every sample meets own data/key/capability/auth/storage/background/sync matrix; Health only through VitaFabric. |
| RQ-11 | No productive health data; measurable readiness and release gates | All | RFC-0012/0016; ADRs Proposed | PR-01–21; all constraints | S-040 | security/recovery review, exact commands and human approval; no CRITICAL gap. |
| RQ-12 | External provider/relay/VPN and standards claims are verified, versioned and vendor neutral | Connect / Protocol adapters | RFC-0009/0011/0012/0022 | TR-08/09/12/13 | S-026/S-035–038 | API/contract source recorded, terms verified, alternatives and last verification date; no claim based on public config files alone. |

## 3. Cross-reference index

- Requirements and components: [Architecture Concept](architecture-concept.md)
- Gaps and owners: [Gap Analysis](gap-analysis.md)
- Platform limitations: [Technical Constraints](technical-constraints.md)
- RFC/ADR lifecycle: [RFC/ADR Matrix](rfc-adr-matrix.md)
- Sprint and release gates: [Sprint Roadmap](sprint-roadmap.md)
- Current implementation truth: [Repository Assessment](repository-assessment.md)

## 4. Final consistency findings

- All new architectural changes are `PROPOSED`; no RFC/ADR is marked accepted.
- Existing Health, Security, Storage and S-024/S-025 constraints remain
  unchanged unless a future reviewed contract explicitly supersedes them.
- VitaFabric is required for health data; it is not prescribed for unrelated
  personal domains.
- Tor-required and other mandatory transport profiles fail closed; no weaker
  route is silently selected.
- Relay transport and local event bus are distinct from the Health-domain
  event store and MLS.
- Notifications and logs carry no Health payload, secret, token, or key.
- No local, system or cloud network service is mandatory for the local core.
- The current Status does not meet full platform readiness or release gates.
- Internal Markdown link validation remains a required final check.

## 5. Platform 2.0 requirement traceability additions

| Req ID | Requirement | Component | Reference | Security/privacy boundary | Proposed phase | Acceptance | Status | Open decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `RQ-P2-01` | Contacts/Calendar/Tasks are independent services; Office is UI | PIM | ADR-0008/DEL-001 | domain owner | A/E | Office cannot create schema/store/key policy | `PROPOSED` | Owner acceptance |
| `RQ-P2-02` | field/object capability and cross-domain dereference | PIM | three draft contracts | target-domain reauthorization | E/F | denied field/count/reference escalation tests | `DRAFT` | capability vocabulary |
| `RQ-P2-03` | invite/accept/revoke state machine | Collaboration | collaboration model | recipient/epoch | E/J | relation-only/replay/stale epoch denied | `PROPOSED` | key envelope |
| `RQ-P2-04` | internal Sync/Messenger/Relay separated | Sync/Communication | role separation | key/account/service | H/L | cross-role key/store test fails closed | `PROPOSED` | protocol profile |
| `RQ-P2-05` | external stores receive ciphertext only | Storage adapters | storage model | provider metadata | G | forbidden metadata scan and provider-loss test | `PROPOSED` | provider contract |
| `RQ-P2-06` | Key domains selected without silent contract change | Key broker | identity/key package | domain AAD/recovery | D | cross-domain and old backup tests | `BLOCKED` | OAD-PLAT-007 |
| `RQ-P2-07` | TCB/IPC/OS/service boundaries reviewed | Platform Host | threat model/boundary docs | TB-01..08 | C | every TM threat mapped to test/control | `PROPOSED` | Security owner |
| `RQ-P2-08` | module/plugin interfaces are capability-bound | Module Host | module framework | untrusted execution | M | escape/DoS/unknown major denied | `PROPOSED` | WASM proof |
| `RQ-P2-09` | API/schema/event/backup compatibility | API/clients | compatibility proposal | stale/old versions | E/K | generated breaking-diff and old/new matrix | `PROPOSED` | EOL/downgrade |
| `RQ-P2-10` | function-preserving transition and synthetic fixtures | all | preservation matrix | active state/credentials | B-O | all PRES-001..020 mapped and runnable | `PROPOSED` | baseline/CI |

## 6. PR validation record

For this architecture proposal, validation is documentation-only. It must
record:

- all changed paths are Markdown documentation or specifications;
- relative links resolve;
- `Draft`, `Proposed` and `OPEN_DECISION` labels remain present;
- no accepted contract or historical review is modified silently;
- RFC-0020 remains an explicit unresolved collision;
- handoff and preflight commit references are unchanged;
- the Git diff contains no application, schema, crypto, sync or test code.
