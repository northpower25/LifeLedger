# SQLite Database Encryption Gate

Version: 1.0

Status: Blocked; no engine or SEE purchase is approved.

Owner: Platform Security

## 1. Engine Requirements

SQLite remains the local reference database. The selected open-source engine
must provide:

- cryptographic integrity protection for stored pages;
- fail-closed behavior on wrong keys and tampering;
- license terms suitable for an open-source desktop release;
- maintained Windows build support;
- correct key handoff from the client process;
- WAL, rollback journal and shared-memory behavior that does not expose
  sensitive plaintext;
- temporary database and OS crash/snapshot behavior compatible with offline
  recovery;
- backup, restore and repeatable upgrade support;
- performance acceptable on the Windows reference system.

SQLCipher is an evaluated candidate, not selected. SQLite3 Multiple Ciphers
is also a candidate. Proprietary SQLite SEE remains excluded and unpurchased.

## 2. Candidate Evidence Matrix

| Criterion | SQLCipher community | SQLite3 Multiple Ciphers | Other open-source engine |
|---|---|---|---|
| Documented page cipher and integrity | Required evidence for exact release | Required evidence for exact release | Required evidence |
| License review | Required | MIT release terms plus transitive dependencies | Required |
| Windows build/package reproducibility | Required | Required | Required |
| WAL/SHM/Journals/Temp coverage | Required | Required | Required |
| Wrong-key/tamper fail-closed test | Required | Required | Required |
| Performance on reference system | Required | Required | Required |
| Backup/restore/upgrade test | Required | Required | Required |

A table entry that is unsupported or not locally proved is a blocker, not a
passing result.

## 3. Persistent Artifact Treatment

The implementation and Windows test must enumerate:

- main database file;
- WAL;
- rollback journal;
- SHM/WAL index;
- in-memory and disk temporary databases;
- automatic, crash or recovery journals;
- backup snapshots;
- restore replacement files;
- operating-system, application and crash dump artifacts;
- staged migration files.

Every artifact must be (a) encrypted/authenticated, (b) kept only in
memory, or (c) proved to contain no sensitive plaintext. Proving only that
the main database file is encrypted is insufficient.

## 4. Key Bootstrap Gate

The DB key is supplied after a local bootstrap decision. A database key or
DEK unwrap must not be sent to storage or used as login evidence.

Before final authentication, the engine may use an in-process ephemeral
bootstrap key solely to open and validate the encrypted database shell. If
the key is unavailable or the integrity check fails, the client fails closed
and no health-data migration or API read occurs.

The following signals are separate:

```text
DB open + integrity validation
DEK unwrap
authentication factor validation
authorized session
```

DEK unwrap does not authenticate a user. A successful unwrap creates no
session and grants no consent/capability.

For Sprint 03, the DEK may derive from credential wrappers, but there must be
no remote key escrow. Exact password, recovery and TPM/Hello wrapper formats
remain blocked/owned by the dependent Sprint 03 design.

## 5. Performance Gate

The Windows reference system is 16 GB RAM, 4 CPU cores, SSD, Windows 10
22H2+ or Windows 11.

The test measures cold start, login, backup/restore and representative local
operations with synthetic data. Encryption and integrity protection are not
to be weakened to meet latency. A result is recorded with engine version,
release checksum, build flags, OS build and hardware.

## 6. Release Result

The gate may close with one of:

1. a selected open-source engine with evidence for every section above;
2. a precise blocker because no option satisfies the gate.

Neither a SQLCipher assumption nor a SEE license purchase is an accepted
release result.
