# ADR 0004: Client-Owned Encrypted Storage

- Status: Accepted architecture decision
- Date: 2026-12-03
- Decision makers: Project owner
- Related documents:
  [Sprint 02.5](../docs/roadmap/sprints/sprint_02_5_client_owned_encrypted_storage.md),
  [RFC-0010](../rfc/0010-zero-knowledge-sync-and-recovery-framework.md),
  [RFC-0013](../rfc/0013-vitafabric-data-contracts-and-fhir-governance.md)

## Context

LifeLedger local data and optional synchronization require storage that
does not become the source of truth or expose health data to storage
administrators. A device must not own the only authority, and VitaFabric must
continue to own FHIR semantics and conflict contracts.

## Decision

- SQLite remains the local reference database.
- SQLCipher 4.17.0 Community Edition is the owner-approved Sprint-02.5
  reference solution. Its product integration and technical acceptance remain
  open. The pinned Windows diagnostic build and installer have been verified
  in CI; the owner's synthetic diagnostic test passed. This does not verify
  product database behavior or close the remaining gates.
- SQLite SEE is not approved for purchase.
- Health-data and backup objects use AES-256-GCM with versioned envelopes.
- Document, backup and synchronization objects use AES-256-GCM; SQLite pages
  may use another established integrity-protected encryption method.
- Backups may contain encrypted DEK wrappers for the Backup Passphrase and
  Backup Recovery Secret, but no plaintext DEK or credential/secret values.
- The SQLite page cipher may use an established integrity-protected method;
  AES-256-GCM is not required for SQLite pages.
- Storage receives encrypted objects and minimized synchronization metadata
  only. Keys and plaintext health data never leave the client trust boundary.
- Storage is interchangeable infrastructure without health logic; FHIR,
  consent, provenance and access decisions remain with VitaFabric. Only
  minimum opaque protocol fields may be exposed and must be justified.
- Every authorized decrypt-capable client is an equal peer; VitaFabric resolves
  conflicts.
- Migrations run only in a successfully authenticated/decrypted client after
  VitaFabric validation. Storage/server upgrades do not migrate content.
- Documents remain encrypted objects referenced by FHIR `DocumentReference`.

## Consequences

The implementation is not releasable until Windows product integration,
integrity/fail-closed behavior, WAL/SHM/journal/temp/crash handling,
performance, key bootstrap, backup-wrapper and restore behavior are proved.
The selected engine must not weaken object- or backup-level GCM. After
Sprint-02.5 acceptance, Sprint 03 proceeds under the settled architecture
without reopening these decisions unless evidence requires a change.

The owner initially selected 4.12.0 on 2026-12-03, then selected 4.17.0 on
the same day after an upstream integrity-check issue beyond 4 GiB was found
in 4.12.0. The fix and the selected build still require LifeLedger validation.
