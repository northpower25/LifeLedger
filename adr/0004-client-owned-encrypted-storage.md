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
- SQLite SEE is not approved for purchase.
- SQLCipher 4.17.0 Community Edition is selected for SQLite page encryption;
  its Windows build, wrapper, artifact handling, and performance gates remain
  unverified.
- Health-data and backup objects use AES-256-GCM with versioned envelopes.
- The SQLite page cipher may use an established integrity-protected method;
  AES-256-GCM is not required for SQLite pages.
- Storage receives encrypted objects and minimized synchronization metadata
  only. Keys and plaintext health data never leave the client trust boundary.
- Every authorized decrypt-capable client is an equal peer; VitaFabric resolves
  conflicts.
- Migrations run only in a successfully authenticated/decrypted client after
  VitaFabric validation. Storage/server upgrades do not migrate content.
- Documents remain encrypted objects referenced by FHIR `DocumentReference`.

## Consequences

The implementation is not releasable until Windows packaging,
integrity/fail-closed behavior, WAL/SHM/journal/temp/crash handling,
performance and key bootstrap are proved. The selected engine must not weaken
object- or backup-level GCM.

The owner initially selected 4.12.0 on 2026-12-03, then selected 4.17.0 on
the same day after an upstream integrity-check issue beyond 4 GiB was found
in 4.12.0. The fix and the selected build still require LifeLedger validation.
