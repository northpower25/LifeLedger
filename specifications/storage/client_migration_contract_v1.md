# Client Migration Contract

Version: 1.0

Status: Engineering contract

Owner: VitaFabric

## 1. Scope

Migration applies only to local client data after successful decryption and
VitaFabric validation. Server, storage and sync software upgrades never
perform or trigger health-data content migration.

## 2. Version Markers

The following values are separate:

```text
schema_version
identity_version
crypto_version
backup_format_version
object_envelope_version
contract_version
```

Unknown or newer versions fail closed. The marker belongs to the client state,
not to untrusted storage metadata.

Sprint 03 currently writes these client versions:

```text
schema_version = 2
identity_version = 3
crypto_version = 1
backup_format_version = 3
```

`backup_format_version = 3` is the currently emitted backup format. The
experimental v4 recovery wrapper remains an explicitly supported extension;
enabling it as the default requires a deliberate format-version change and
acceptance update.

Older synthetic Sprint-03 databases and bootstrap files without the three
new named markers remain readable only while their implicit current formats
are otherwise exactly validated. They are **not** declared migrated. The
next atomic client-state write adds the explicit markers. A missing marker
must never suppress or reinterpret an unknown schema or format.

## 3. Migration Preconditions

A migration begins only after:

1. the database integrity check succeeds;
2. the DEK unwrap succeeds;
3. Identity has established the correct local user context;
4. VitaFabric validates the source contracts;
5. an atomic backup or recovery snapshot of the old state exists.

DEK unwrap alone is not authentication or authorization.

## 4. Atomic Execution

The client writes a local migration staging database or journal. It validates
all transformed resources before replacing the active database.

The sequence is:

```text
lock writes
copy/verify old state
decrypt into client memory
validate and transform via VitaFabric
write staging state
verify staged state
atomic swap
activate new version
retain old snapshot for rollback
```

Application start or storage/sync notification never starts migration
implicitly.

## 5. Failure and Rollback

Rollback is required for:

- interrupted process;
- crash or power loss;
- validation failure;
- staging write failure;
- atomic replacement failure;
- post-swap consistency failure.

The active database is preserved or transactionally restored. Partial writes
and partial resource adoption are prohibited. The old snapshot is retained
until a verified post-migration consistency check succeeds.

If rollback is not verifiable, the client reports `MIGRATION_BLOCKED` and
does not silently discard or overwrite the state.

## 6. Synthetic and Productive Boundaries

The Sprint 02.5 gate does not authorize migration of real or productive health
data. Sprint 03 synthetic data can be explicitly discarded and reinitialized
only after an explicit destructive-action confirmation. Silent reset,
overwrite or legacy migration is prohibited.

No server-side migration endpoint or storage-adapter migration behavior is
created by this contract.
