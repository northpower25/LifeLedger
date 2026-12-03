# Storage Specifications

Authoritative storage, data lifecycle, and persistence design requirements
belong here.

Part of the LifeLedger Platform Architecture: LifeLedger, VitaFabric, and LifeWeaver.

Platform storage is not the source of truth. VitaFabric owns health-data
logic and conflict resolution; authorized decrypt-capable clients are equal
data authors. Storage adapters receive encrypted objects and minimized
synchronization/version metadata only, never decryption keys. See [RFC-0013](../../rfc/0013-vitafabric-data-contracts-and-fhir-governance.md),
[RFC-0010](../../rfc/0010-zero-knowledge-sync-and-recovery-framework.md),
the [Security Contract](../contracts/contract_security_v1.md), and
[Sprint 02.5](../../docs/roadmap/sprints/sprint_02_5_client_owned_encrypted_storage.md)
for governing decisions and implementation gates.

Normative Sprint 02.5 contracts:

- [Client-Owned Encrypted Storage](client_owned_encrypted_storage_v1.md)
- [SQLite Database Encryption Gate](sqlite_database_encryption_gate_v1.md)
- [Client Migration Contract](client_migration_contract_v1.md)
