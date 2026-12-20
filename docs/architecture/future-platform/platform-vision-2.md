# LifeLedger Platform 2.0: Product and Architecture Vision

- Version: 0.1
- Status: `DRAFT / PROPOSED`
- Deliverables: `DEL-001`, `DEL-008`
- Handoff: version `1.0`, preflight `a5e75ccb317d50dfdf7ffd9f2e2df41dc0405868`
- Scope: architecture and governance only; no implementation authorization

## 1. Outcome

LifeLedger 2.0 is a general local-first, privacy-first platform for personal
data, identities, communication and collaboration. Medical is the first
reference application, not the definition of the platform.

Every core path must work without cloud, relay, VPN, AI or marketplace
availability. Optional services may improve reachability or convenience but
cannot become a hidden dependency of local create, read, update, delete,
unlock, backup, restore or policy enforcement.

## 2. Product areas

| Area | Responsibility | Boundary |
| --- | --- | --- |
| Medical | Patient, medication, coverage, timeline, medical documents and future health integrations | VitaFabric owns FHIR R4 semantics, validation and health data ingress |
| Office | Contacts, calendar and task user experience | Primary UI only; no domain storage or ownership |
| Messenger | Classic Nostr and Marmot/MLS messaging | Separate account, key, relay and chat domains per identity |
| Password Safe | Passwords, external-credential TOTP seeds and access credentials | Strongly isolated key and storage domain; step-up required. LifeLedger authentication TOTP remains owned by the Identity Service |
| Document Safe | General documents and contracts | May reference medical `DocumentReference`, but cannot duplicate or dereference medical content without VitaFabric |
| Other modules | First- and third-party applications | Versioned manifest, capabilities, consent and lifecycle |
| LifeLedger Service | Notifications, VPN/Tor, relay, connectors and background work | Optional or OS-specific service modules with separate identities |

## 3. Shared platform capabilities

The minimal logical platform core is:

- identity and profile registry;
- authentication and session enforcement;
- consent and purpose evaluation;
- capability evaluation;
- key-broker interface;
- encrypted storage policy and backup registry;
- local event contract registry;
- audit and diagnostics controls;
- module registry and lifecycle;
- service and IPC registry.

Contacts, Calendar, Tasks and all domain-specific logic remain outside this
core. A logical component does not imply an independent daemon or microservice.
Process deployment is a separate review decision.

## 4. Ownership invariants

1. **Medical:** VitaFabric owns FHIR R4 health objects and validation.
2. **PIM:** `contacts`, `calendar` and `tasks` own their data and APIs; Office
   is the primary UI.
3. **Messenger:** private `nsec`, MLS state, messages and relay profiles are
   account-scoped and are not held by Contacts.
4. **Internal sync:** own-device identity and epochs are not Messenger
   identities.
5. **Relay:** an optional relay has no user private key or MLS state.
6. **Vault:** Password Safe uses a distinct security and recovery boundary.
7. **External storage:** cloud and NAS receive ciphertext and minimal
   operational metadata only.
8. **Plugins:** untrusted modules do not directly access databases, keys,
   arbitrary files or network.
9. **AI:** LifeWeaver is optional and never required for core operation.

## 5. Protected access pipeline

Every protected API, IPC command, subscription, background job and sync
operation follows:

```text
Request
  -> identity verification
  -> consent/purpose applicability
  -> capability evaluation
  -> domain owner
  -> resource/field policy
  -> operation
  -> minimized audit/event
```

Failure or unavailability of a required check denies access. UI state, manifest
declaration, a family relation, a contact relation or prior relay delivery is
never an authorization grant.

## 6. Deployment principles

The target uses logical boundaries first and minimizes process proliferation:

| Boundary | Preferred deployment model |
| --- | --- |
| Trusted core | privileged-enough but minimal host process or existing secure host facade |
| Domain services | logical modules in a host process until isolation evidence requires extraction |
| Untrusted plugin | WASM/WASI sandbox where platform evidence exists; otherwise unsupported |
| Password Safe | separate sensitive workspace and key boundary |
| Nostr Relay | separate service/deployment |
| VPN/OS broker | native, explicitly consented, OS-specific privileged component |
| Messenger account | separate logical store; process split remains implementation decision |

No new process is justified by framework choice alone. Extraction requires a
boundary threat, OS capability, compatibility or fault-isolation need.

## 7. Optional infrastructure

| Infrastructure | Local behavior if absent |
| --- | --- |
| Cloud/NAS | local create/read/update/delete and backup continue |
| Nostr relay | local Messenger and data remain available; queued send is explicit |
| VPN/Tor | only operations that are policy-eligible for direct access proceed; `TOR_REQUIRED` never downgrades |
| Push | local notification queue remains authoritative; delivery is best-effort |
| LifeWeaver | no loss of non-AI core behavior |
| Marketplace | signed offline installation remains possible after a future policy decision |

## 8. Requirement traceability

| Requirement ID | Description | Source | Component | Security/privacy boundary | Reference | Phase | Acceptance test | Status | Open decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `PLAT-001` | Platform, not Medical-only | Handoff §3 | Shell/core/apps | platform TCB | RFC-0001/0014 | Architecture | all non-medical domains have owners and offline paths | `PROPOSED` | Owner vision review |
| `PLAT-003` | VitaFabric remains health owner | Handoff §3 | Medical/VitaFabric | health domain | RFC-0013 | Contract review | no medical model bypass in PIM or UI | `PRESERVE` | none |
| `PLAT-004` | Service modules are optional | Handoff §3 | LifeLedger Service | OS/network boundary | RFC-0022 | P1 | uninstall/absence leaves local core usable | `PROPOSED` | OS matrices |
| `PLAT-005` | Modules use versioned protected APIs | Handoff §3 | module host | untrusted boundary | RFC-0016/0019 | P1 | DB/key/network direct access denied | `PROPOSED` | plugin proof |
| `DEC-004` | PIM services own data | Sponsor direction | shared services | domain authorization | proposed ADR-0008 | P0 proposal | no Office-owned schema/key/API | `DIRECTED` | formal Owner acceptance |
| `DEC-009` | External infrastructure optional | Handoff §4 | adapters/services | network boundary | RFC-0011/0022 | P1 | network-off regression fixture succeeds | `PROPOSED` | none for principle |

## 9. Non-goals

This document does not:

- approve a database topology;
- select the final key hierarchy;
- make Nostr/Marmot production ready;
- approve a privileged VPN process;
- define a release date;
- authorize real personal or medical data;
- change accepted RFCs, ADRs or contracts.
