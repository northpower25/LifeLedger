# ADR 0008: Shared Personal Information Services for Contacts, Calendar and Tasks

- Status: proposed
- Date: 2026-12-20
- Decision makers: Platform Owner, Architecture Owner, Security Owner, Privacy Owner
- Related issues or RFCs: `DEC-004`, `DEL-001`, `SHARED-001..044`,
  `COLLAB-001..006`, `GAP-P2-001..003`
- Related contracts:
  [Security Contract](../specifications/contracts/contract_security_v1.md),
  [Client-Owned Encrypted Storage](../specifications/storage/client_owned_encrypted_storage_v1.md),
  [Event Bus Contract](../specifications/contracts/contract_event_bus_v1.md)

## Context

LifeLedger is being expanded from the first medical offline slice into a
local-first personal-data platform. `Office` is the primary user interface for
contacts, calendar entries and tasks, but UI ownership must not become data or
authorization ownership.

The Architecture Preflight makes **Model A** an explicit sponsor direction:
Contacts, Calendar and Tasks are independent Shared Personal Information
Services. No accepted RFC, ADR or contract yet formalizes that direction. This
record therefore proposes the ownership and boundary decision without claiming
implementation or acceptance. Existing accepted and approved-for-slice
contracts continue to apply.

Medical semantics and FHIR R4 data remain owned by VitaFabric. A reference to a
health resource from a contact, appointment or task is not access to the
resource. The shared services must not programmatically import, dereference or
copy a medical payload into a generic personal-information object. Arbitrary
user-authored free text cannot be semantically classified by schema alone;
medical-content DLP remains a separately reviewable decision.

## Decision

### 1. Service ownership

The platform registers the following stable logical service IDs:

| Service ID | Domain owner | Primary UI |
| --- | --- | --- |
| `contacts` | Contacts Service | Office |
| `calendar` | Calendar Service | Office |
| `tasks` | Tasks Service | Office |

The service owner, not the UI module, owns:

- object identity and schema major version;
- validation and domain invariants;
- persistence namespace;
- field and object capabilities;
- retention, tombstones, export, backup and delete behavior;
- domain events and cross-domain reference resolution;
- domain-specific merge and conflict policy;
- service API compatibility and deprecation.

### 2. API and storage boundary

Medical, Messenger, Document Safe and other modules consume only versioned
service APIs. Direct database, blob or key access is forbidden. A shared
physical database does **not** imply shared visibility or authorization.
Logical separation and domain-bound AAD are required in all deployment
alternatives.

The proposed initial API namespaces are:

- `/platform/contacts/v1`
- `/platform/calendar/v1`
- `/platform/tasks/v1`

These are proposal names, not an accepted route or OpenAPI release.

### 3. Authorization

Every protected operation follows:

```text
request -> identity -> applicable consent/purpose
        -> capability -> object/field access
```

Capabilities are scoped by service, operation, object, optional field, purpose,
and audience. Search and list responses must be filtered before results are
returned; denied records, counts and metadata must not leak through indexes,
caches, notifications or audits.

### 4. Cross-domain references

References contain only:

```text
domain_id, object_id, relation_type, revision, optional purpose,
local_visibility_class
```

No health, vault, messenger, attachment or private-key payload is embedded.
Only the owning domain API may dereference the target. A separate identity,
purpose and capability check is required.

### 5. Identity and key separation

Private `nsec` keys do not belong in a Contact. Contacts may store public
`npub` identities and verification metadata. Messenger owns private keys and
account state. Password Safe and Document Safe retain separate domains.

This ADR does not choose the platform key hierarchy. `ADR-0007` remains
`proposed / conflicting`, and the existing owner-approved single-Slice-DEK
contract remains in force until a separate, reviewed contract change decides
otherwise.

### 6. Collaboration and offline semantics

Invitations require explicit acceptance, signed or authenticated transitions,
expiry, scope, recipient and replay protection. Revocation affects future key
epochs and the next authenticated synchronization. Already decrypted or
exported copies cannot be recalled. Revocation is locally monotonic where a
current authoritative state is available. During restore without an
independent revocation/tombstone source, uncertain collaborative and PIM state
is quarantined rather than activated.

Each service classifies concurrent changes as `auto-mergeable`, `manual`,
`rejected` or `quarantined`. Last-writer-wins is not a universal default.
Tombstones and revocations must be monotonic and replay-safe after their
authoritative state is established.

### 7. Contract lifecycle

Each service gets an independently versioned:

- data contract;
- capability vocabulary;
- event contract;
- OpenAPI document;
- backup manifest entry;
- retention/delete policy;
- compatibility and migration policy.

No existing accepted contract is changed by this proposal. Detailed drafts are
linked from the
[Shared Personal Information Services specification](../docs/architecture/future-platform/shared-personal-information-services.md).

## Alternatives considered

### Office-owned models

Rejected for the target architecture. It couples domain data to a UI module,
prevents Medical or Messenger reuse without UI dependency, and makes UI
replacement or disablement a data-ownership risk.

### One generic personal-information store

Rejected as a domain model. A generic object may be physically efficient but
does not provide independently governed validation, key, capability, deletion,
event or retention boundaries. Physical storage may still be shared after a
separate topology decision if logical isolation is enforceable.

### FHIR profiles for all personal information

Rejected. VitaFabric owns FHIR R4 health semantics. Contacts, Calendar and Tasks
are not health resources merely because they may reference one. FHIR misuse
would weaken validation, consent and lifecycle clarity.

### App-specific duplicated services

Rejected. Duplication creates inconsistent authorization, search, identity,
sharing and conflict semantics. Applications should be consumers of the shared
services, not owners of private copies.

## Consequences

### Positive

- stable ownership independent of Office;
- reusable, versioned APIs for Medical, Messenger, Document Safe and future
  modules;
- explicit field privacy and cross-domain boundaries;
- smaller domain-specific policy and recovery surfaces;
- testable invitation, offline merge and revocation behavior.

### Costs and risks

- additional contracts, registries and IPC boundaries;
- compatibility and deployment complexity across services;
- cross-domain search must avoid metadata and count leakage;
- key, storage and backup topology remain unresolved;
- synchronization and collaboration require difficult epoch and tombstone
  semantics.

### Security and privacy boundary

This proposal is required but not sufficient for a security decision. Threat
modeling, contract review and negative fixtures remain P0 gates. It does not
authorize Domain-Key separation, implementation, production data, or
platform-wide API release.

## Acceptance criteria for a future decision

A later Owner decision may move this ADR beyond `proposed` only when:

1. service owners and decision makers are recorded;
2. all three contracts and OpenAPI drafts are reviewed;
3. field/object capability and cross-domain reference negative tests pass;
4. invite/revoke/offline/tombstone fixtures are approved;
5. backup, recovery, export and deletion boundaries are decided;
6. compatibility with the current Slice contracts is documented;
7. the Key/Store topology conflict has an explicit disposition;
8. Security and Privacy approve the residual risks.

Until then, every dependent item remains `PROPOSED` or
`BLOCKED_FOR_IMPLEMENTATION`.
