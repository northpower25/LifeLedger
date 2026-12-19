# ADR 0007: Proposed Application-Domain Key Separation

- Status: proposed; conflicting with current Slice Security Contract
- Date: 2026-12-19
- Decision makers: pending project owner, Security and VitaFabric review
- Related RFCs: [RFC-0010](../rfc/0010-zero-knowledge-sync-and-recovery-framework.md),
  [RFC-0013](../rfc/0013-vitafabric-data-contracts-and-fhir-governance.md),
  [RFC-0014](../rfc/0014-core-runtime-platform-boundaries.md)
- Related contracts:
  [Security Contract](../specifications/contracts/contract_security_v1.md),
  [Client-Owned Storage](../specifications/storage/client_owned_encrypted_storage_v1.md)
- Review package: [Gap Analysis GAP-06](../docs/architecture/future-platform/gap-analysis.md#gap-06-domain-key-separation)

## Context

Future applications include Health, Messenger, Password Vault, Office and
Connect. Cross-domain key reuse increases compromise impact and makes per-app
disable/backup/recovery semantics ambiguous. The requested target requires
separate key areas. However, the current Sprint-03 specification documents a
single independently generated DEK for protected first-slice data and backups.
The Storage Contract also defines a single random 256-bit DEK. This proposal
must not silently override that accepted slice contract or its object format.

## Decision

**Proposed:** For future platform domains, use independently generated
domain-scoped data-encryption keys and key-wrapping context for Health,
Messenger, Password Vault, Office and Connect. Keys, authentication
credentials, Nostr identity keys, MLS state and relay-storage keys are
separate roles. A host Key Broker exposes scoped operations/opaque handles;
an app never receives unrelated domain keys. Existing Health Slice behavior
does not change until the Security/Storage contracts, object envelope,
backup/recovery and migration strategy are reviewed and updated.

The data-layer target is AES-256-GCM as required for health-data and backup
objects; password-derived key material uses Argon2id under reviewed parameters.
HKDF may derive purpose-separated keys from high-entropy root material only;
it is not a password KDF. Key wrapping and derivation labels/versions,
nonce strategy, account recovery and rotation details remain to be specified
and tested before implementation.

## Alternatives considered

- **One DEK for every app:** simplest backup and local store, but one
  compromise crosses domains and violates the desired isolation goal. It
  remains the current Slice contract until formally changed.
- **Independent unrelated DEKs with no recovery wrapper:** strong separation,
  but raises permanent data-loss probability and backup complexity.
- **Password as the encryption key:** rejected; authentication/password
  rotation must not become an unsafe data migration, and password derivation
  is not domain lifecycle.
- **One app key shared with Relay/MLS/Connect:** rejected because transport,
  identity, service, and user-data trust boundaries differ.

## Consequences

- A change increases wrapper metadata, backup size/complexity, recovery and
  rotation work, migration risk and testing needs.
- Independent domain compromise/recovery becomes possible only after key
  namespace and host-enforcement proof.
- Old backups may require migration or an explicit user-confirmed
  incompatibility/reset path; no silent key transformation is permitted.
- The proposal conflicts with current Security/Storage language; it cannot be
  implemented until the authorized decision owner approves the contract
  change and an interruption-safe migration strategy.
- Key separation does not protect data from a fully compromised process that
  is currently authorized to access it.

## Open questions

- Is domain isolation per application, per domain family, per user profile or
  per dataset?
- Should each domain have a separate recovery credential or a common
  recovery root that wraps independent keys?
- How are offline devices, revoked devices, old backups, tombstones and
  rotation reconciled?
- What cryptographic wrapper profile and parameter/version management are
  accepted?
- Who owns backup/export/restore authorization for each domain?

## Outcome

Pending review. No security contract, key format or implementation is changed
by this proposed ADR.
