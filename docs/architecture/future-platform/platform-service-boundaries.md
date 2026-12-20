# Platform, Domain and Service Boundaries

- Version: 0.1
- Status: `DRAFT / PROPOSED`
- Deliverables: `DEL-001`, `DEL-005`, `DEL-008`
- Trace: `OAD-PLAT-001/002/006`, `SEC-001..011`, `GAP-P2-005`

## 1. Design rule

Logical boundaries are required. Process boundaries are selected only where
they reduce a documented trust, lifecycle or failure risk. This architecture
therefore avoids a premature microservice decomposition while preserving explicit
owners, APIs and policy checks.

## 2. Layers

```text
+------------------------------------------------------------------+
| LifeLedger App UI: Medical | Office | Messenger | Safes | Others  |
+------------------------------------------------------------------+
       | versioned APIs / event intents / capability-bound IPC
+------------------------------------------------------------------+
| Application Host: routing, module lifecycle, accessibility, queues |
+------------------------------------------------------------------+
       |
+--------------------+---------------------+-------------------------+
| Platform Core      | Shared Domain      | Domain Applications      |
| identity/session   | Contacts           | Medical -> VitaFabric    |
| policy/capability  | Calendar           | Messenger -> chat state  |
| key broker facade  | Tasks              | Password Safe            |
| audit/registry     | Collaboration      | Document Safe            |
| notification host  | encrypted storage  | future modules           |
+--------------------+---------------------+-------------------------+
       |                  |                            |
+------------------------------------------------------------------+
| Infrastructure adapters: OS, sync transport, cloud/NAS, relay     |
+------------------------------------------------------------------+
```

## 3. Boundary catalog

### 3.1 Minimal Platform Core

The core:

- authenticates the active owner/session and session audience;
- evaluates applicable consent/purpose and capabilities;
- brokers operation-scoped key handles;
- registers APIs, events and module/service lifecycle;
- persists minimal audit records;
- mediates notification intent;
- performs no FHIR mapping, domain workflows or AI processing.

The core does not own contacts, appointments, tasks, health records, documents,
messages, vault entries or connector data.

### 3.2 Shared Domain Services

`contacts`, `calendar` and `tasks` own domain validation, schema, persistence
namespace, merge rules, field authorization, events, lifecycle and backup
manifest. They may depend on core policy/key APIs but not on Office.

### 3.3 Domain App Modules

Medical, Office, Messenger, Password Safe and Document Safe provide user
experiences and command workflows. They cannot:

- access a database directly;
- obtain raw domain or private account keys;
- grant their own capabilities;
- access another module's namespace;
- perform arbitrary network I/O without a separately granted adapter.

### 3.4 System and background services

Notifications, VPN/Tor, relay, scheduled jobs and connectors are separately
owned services. A service identity is not a user identity and must be granted
only the operations it requires. Service installation, privilege and uninstall
rules are OS-specific.

### 3.5 Untrusted third-party extensions

Third-party plugins enter through a signed manifest, verified package digest,
API major version and least-privilege host imports. WASM/Wasmtime is the
preferred candidate for untrusted computation. A host without validated
isolation does not silently fall back to native execution; it marks plugins
unsupported.

### 3.6 External adapters

Relay, cloud, NAS, push, AI and network adapters receive only capability-bound,
minimized operations. They are not authoritative. Cryptographic material and
plaintext domain data remain behind the owning boundary unless an explicit,
reviewed consumer flow says otherwise.

## 4. Trust boundaries

| ID | Boundary | Required controls | Explicit residual assumption |
| --- | --- | --- | --- |
| `TB-01` | WebView/UI -> Tauri host | command allowlist, origin/session/audience binding, input and size limits | same-user native debugger/memory access may not be fully contained |
| `TB-02` | Tauri/Rust -> FastAPI sidecar | authenticated local peer, lifecycle binding, nonce/challenge, replay protection | loopback and filesystem permissions alone do not prove a peer |
| `TB-03` | FastAPI/domain -> SQLCipher/key broker | scoped API, AAD/domain binding, transaction ownership | compromise of the trusted process remains in TCB |
| `TB-04` | domain -> plugin | WASM capability imports, quotas, no raw file/network/key access | WASM is not a substitute for OS-level isolation on every platform |
| `TB-05` | local host -> sync/network adapter | opaque envelope, endpoint identity, rate limits, fail-closed policy | remote metadata, timing and availability remain exposed |
| `TB-06` | unprivileged app/service -> OS broker | separate IPC channel, exact operation, native consent, signed install | OS admin/kernel compromise is not defended |
| `TB-07` | owner -> Password Safe | independent vault key/workspace, step-up, redacted audit | already unlocked memory or captured content cannot be recalled |
| `TB-08` | domain -> cloud/NAS | ciphertext, checksum, version, minimal routing metadata | provider can observe timing, size and retention |

## 5. IPC contract requirements

Every local API or command includes:

- caller/module identity and authenticated peer;
- session and launch audience;
- operation/capability version;
- nonce or idempotency key where replay matters;
- object/field and purpose scope;
- maximum request, response and queue size;
- deadline and cancellation;
- schema and unknown-field behavior;
- redacted diagnostics;
- lifecycle epoch so stale process handles fail.

A port or per-launch secret alone is not sufficient peer authentication.

## 6. Service lifecycle

```text
installed -> verified -> dependency-resolved -> authorized
          -> migration-staged -> activated -> healthy
          -> disabled -> uninstalled
```

The failed path restores the previous package and data state. Disablement
withdraws routes, subscriptions, capabilities and jobs; it does not silently
delete encrypted data. Every service owner defines restart, stale queue,
deadline, retry, crash and uninstall behavior.

## 7. Dependency rules

- App modules may depend on domain API versions, never another app's database.
- Domain services may depend on core policy/key/registry interfaces, not UI.
- Connectors depend on VitaFabric or a domain service API, never storage.
- Native system services use a smaller, separately authenticated IPC surface.
- AI, relay, cloud and VPN dependencies are optional and declared by feature.
- Messenger transport and internal sync share protocol libraries only if
  account, key and state stores remain separate.

## 8. Requirement traceability

| Requirement ID | Description | Source | Component | Security/privacy boundary | Reference | Phase | Acceptance test | Status | Open decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `OAD-PLAT-001` | Core vs domains | Handoff §13 | core/domain | TCB | RFC-0002/0014 | P0 | no domain model in core | `OPEN_DECISION` | process placement |
| `OAD-PLAT-002` | physical vs logical store | Handoff §13 | storage | DB/key AAD | ADR-0004/0007 | P0 | wrong-domain AAD fails | `OPEN_DECISION` | topology |
| `OAD-PLAT-006` | app/service/privileged split | Handoff §13 | services/OS | IPC/OS | RFC-0022 | P0 | stale/unprivileged IPC denied | `OPEN_DECISION` | per-OS broker |
| `SEC-001` | four-stage enforcement | Handoff §9 | all protected APIs | policy | security contract | all | missing policy denies | `PRESERVE` | generic contract |
| `SEC-007` | explicit threat boundaries | Handoff §9 | Tauri/sidecar/host | process/memory | threat model | P0 | negative boundary matrix | `PROPOSED` | residual-risk review |
| `SEC-008` | peer/authenticated IPC | Handoff §9 | local API | replay/oversize | RFC-0016/0018 | P0 | spoof/replay/oversize denied | `PROPOSED` | transport detail |

## 9. Implementation gate

No implementation starts until the affected process, IPC, key and authorization
contracts are reviewed. The process diagram is not evidence that a current
monolith, sidecar or Tauri command already satisfies these controls.
