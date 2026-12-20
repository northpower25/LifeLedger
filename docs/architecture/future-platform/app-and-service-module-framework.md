# Application and Service Module Framework

- Version: 0.1
- Status: `DRAFT / PROPOSED`
- Deliverable: `DEL-011`
- Trace: `OAD-PLAT-010`, `GAP-P2-011/012/015/019`, `APP-001..007`, `SERVICE-001..006`

## 1. Module classes

| Class | Trust | Execution | Examples |
| --- | --- | --- | --- |
| First-party app module | trusted package | host/native client module | Medical, Office, Messenger, Safes |
| Domain service | trusted platform service | host process or separately isolated service | Contacts, Calendar, Tasks |
| Untrusted third-party plugin | untrusted | WASM candidate in bounded host | app/UI/data extension |
| Native service module | trusted, signed, OS-specific | separate per-user service | relay, connector, background worker |
| System-privileged component | narrowly trusted | native OS broker only | VPN/notification/network broker |

A native service is not the fallback for a WASM plugin. A plugin remains
unsupported on hosts without validated isolation.

## 2. Manifest draft

```json
{
  "manifest_version": 1,
  "module_id": "example.synthetic.contacts-viewer",
  "module_type": "application",
  "package_version": "0.1.0",
  "provenance": {
    "publisher": "synthetic",
    "signature": "opaque",
    "digest": "sha256:opaque"
  },
  "api_requirements": {
    "contacts": ">=1 <2"
  },
  "capability_requests": [
    "contacts:read:object"
  ],
  "host_imports": [
    "notification.intent",
    "navigation.route"
  ],
  "lifecycle": {
    "offline_install": true,
    "migration": "none"
  },
  "resources": {
    "memory_mib": 64,
    "cpu_time_ms": 200,
    "disk_mib": 16,
    "network": false
  },
  "ui": {
    "mode": "declared-route",
    "permissions": []
  }
}
```

The manifest requests; the user/host policy grants. Unknown manifest major,
unsigned package, digest mismatch and unsupported host runtime fail closed.

## 3. Host interfaces

Proposed WIT/native equivalents expose:

- domain operation calls with an injected capability context;
- event subscription with opaque IDs;
- notification intent with privacy class;
- module settings and local key-value state;
- bounded, domain-safe blob operations;
- logging with structured redaction;
- lifecycle and health callbacks;
- optional transport adapter calls with explicit network capability.

Host interfaces do not expose:

- SQL connection or filesystem root;
- arbitrary TCP/UDP socket;
- raw key, `nsec`, recovery secret or key wrapper;
- consent grant mutation;
- capability issuance;
- Tauri command escape hatch;
- arbitrary accessibility, screenshot or OS command.

## 4. WASM evaluation plan

Wasmtime/WASI is the default candidate for untrusted computation, but no claim
of sufficient isolation exists until each supported OS passes:

1. malformed/unrecognized module rejection;
2. fuel/time/memory/disk exhaustion containment;
3. no direct file, socket, DB, key or IPC escape;
4. cancellation and crash isolation;
5. versioned WIT compatibility;
6. UI separation and injection tests;
7. package signature/digest/replay rejection;
8. update/rollback and stale capability tests.

A host without proof reports unsupported. There is no native or container
fallback for untrusted code.

## 5. Lifecycle

```text
acquire -> verify provenance/signature/digest
-> resolve offline dependencies
-> request/approve capabilities
-> stage data migration
-> activate atomically
-> health/compatibility check
-> update | disable | rollback | uninstall
```

Update preserves the last verified package and data snapshot. Data migration is
versioned, bounded, recoverable and never committed before full verification.
Disablement removes routes/subscriptions/jobs/capabilities and preserves data
according to the domain policy.

## 6. First-party apps

| App | Service dependency | Cannot own |
| --- | --- | --- |
| Medical | VitaFabric, identity, policy, document/reference APIs | generic PIM store |
| Office | Contacts, Calendar, Tasks | PIM schemas or keys |
| Messenger | account/chat domain, Contacts reference API | Contacts private keys or internal sync |
| Password Safe | Vault domain/key broker | general document or core secret store |
| Document Safe | document/blob domain, VitaFabric references | medical FHIR data |

## 7. Service classes

### Notification Service

Accepts only module intent, opaque object reference, priority and privacy
class. It deduplicates, localizes and prevents lock-screen secrets. Push is an
opaque wake hint and not guaranteed delivery.

### Connect/VPN/Tor

Uses per-user service identity and a separate OS broker where needed.
Installation causes no network configuration change. `TOR_REQUIRED` or a
required route profile never silently falls back.

### Relay

Separate deployment, service storage and quotas; no user private keys or MLS
state.

### Background Jobs

Carry module/service identity, exact capability, deadline, retry/quota policy
and privacy class. A locked UI is not an authorization grant.

## 8. OS matrix

| Capability | Windows | Linux | macOS | iOS/Android |
| --- | --- | --- | --- | --- |
| WASM untrusted plugin | proof required | proof required | proof required | proof required; unsupported if absent |
| Per-user service | candidate | candidate | launch agent candidate | OS-specific/limited |
| System VPN | OS consent required | broker/superuser boundary | extension/OS approval | VPN extension policy |
| Notification | supported platform API after contract | supported platform API after contract | supported platform API after contract | opaque/locked payload restrictions |

This is a decision matrix, not a support claim.

## 9. Requirement traceability

| Requirement ID | Description | Source | Component | Security/privacy boundary | Reference | Phase | Acceptance test | Status | Open decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `APP-006` | manifest/declarations | Handoff §8 | Module Host | untrusted package | RFC-0019 | P1 | tamper/unknown major denied | `PROPOSED` | WIT |
| `APP-007` | atomic lifecycle | Handoff §8 | Registry | migration/rollback | RFC-0007 | P1 | failed update restores prior state | `PROPOSED` | transaction shape |
| `SERVICE-002` | Connect isolation | Handoff §8 | Connect/OS | network privilege | RFC-0022 | P1 | no config changed by install | `BLOCKED_FOR_IMPLEMENTATION` | OS brokers |
| `SERVICE-004` | Relay separation | Handoff §8 | Relay | service keys/retention | DEL-007 | P2 | relay has no private user state | `BLOCKED_FOR_IMPLEMENTATION` | adopt/build |
| `SERVICE-005` | privileged agent | Handoff §8 | OS broker | privilege | threat model | P0 | stale/unprivileged IPC denied | `BLOCKED_FOR_IMPLEMENTATION` | APIs |
| `OAD-PLAT-010` | WASM runtime | Handoff §13 | Plugin Host | untrusted code | RFC-0006 | P1 | escape/DoS suite | `OPEN_DECISION` | platform proof |

## 10. Deliverable plan for a future spike

The `DEL-011` spike may only create isolated design fixtures in a later
approved PR. It must define a host import allowlist, supported OS matrix,
resource budgets, package verification, rollback, hostile modules and the
unsupported-host behavior before executable third-party code is allowed.
