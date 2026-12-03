# SQLite Database Encryption Gate

Version: 1.0

Status: SQLCipher 4.17.0 Community Edition is the approved Sprint-02.5
reference engine. Product DB-API integration, an external password-wrapped
bootstrap record, separate document blobs, and desktop backup v3 are
implemented. Windows CI run 47200510941 passed, including the packaged
sidecar, MSI smoke test and an integrity check beyond 4 GiB. On 03.12.2026
the owner reported a successful Windows test and requested conditional sprint
closure. Complete Windows artifact inspection, reference-hardware performance,
maintainer security review and independent security review remain open; this
is not a release or real-data approval.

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

The selected and owner-approved Sprint-02.5 reference engine is SQLCipher
4.17.0 Community Edition, to be built from pinned upstream source. Do not rely
on an unverified third-party binary wheel for release packaging. SQLite3
Multiple Ciphers 2.7.1 remains a documented alternative, not a second
implementation target. Proprietary SQLite SEE remains excluded and
unpurchased.

The selected page construction is AES-256-CBC with per-page HMAC-SHA512.
This is permitted by the security contract: AES-256-GCM remains mandatory
for data and backup objects, not for SQLite pages. The application supplies
the random 256-bit DEK as key material; password/recovery/TPM credential
wrappers and authentication remain separate Sprint 03 responsibilities.

The selection is based on the closest fit to the existing CPython SQLite
DB-API code and a mature, documented page-encryption model. Passing Windows
CI packaging and sidecar tests does not establish release readiness.

## 2. Candidate Evidence Matrix

| Criterion | SQLCipher 4.17.0 (selected) | SQLite3 Multiple Ciphers 2.7.1 (alternative) |
|---|---|---|
| Page encryption/integrity | AES-256-CBC + HMAC-SHA512 per page; documented tamper detection | Version 2.7.1 does not contain the newer `aes256gcm` cipher; its exact supported cipher must be evaluated if the alternative is reconsidered |
| License | Community Edition BSD-style notice and attribution requirements | MIT, with transitive dependency review |
| Python integration | DB-API wrapper close to current `sqlite3` interface; Windows build and PyInstaller bundle passed CI | `apsw-sqlite3mc` is self-contained and configures secure-delete/in-memory temp, but APSW requires adapting current DB-API call sites |
| Windows | Upstream MSVC build instructions exist; this project must produce and test its own pinned artifact | Windows build/support exists; exact wheel, cipher and app packaging combination still requires verification |
| WAL/journal/temp | WAL and rollback-journal page content encrypted; temp files must be kept in memory; SHM/index and header metadata require local proof | WAL and journals handled through VFS; temp storage must be in memory; first-page header bytes 16–23 are plaintext by default |
| Wrong-key/tamper | Per-page HMAC and `cipher_status` are available; negative tests passed in Windows CI | Key failure is detected on populated database access; test required |
| Operational confidence | Selected for the smaller migration from current Python API; Windows and performance gates remain | Viable fallback if SQLCipher packaging or licensing fails; greater API/maintenance uncertainty |

Selection references: [SQLCipher design](https://www.zetetic.net/sqlcipher/design/),
[SQLCipher 4.17.0 release](https://github.com/sqlcipher/sqlcipher/releases/tag/v4.17.0),
[Windows build instructions](https://github.com/sqlcipher/sqlcipher/blob/master/doc/compile-for-windows.md),
[Community Edition license](https://www.zetetic.net/sqlcipher/community/),
[SQLite3 Multiple Ciphers GCM page scheme](https://utelle.github.io/SQLite3MultipleCiphers/docs/ciphers/cipher_aes256gcm/),
[SQLite3 Multiple Ciphers VFS notes](https://utelle.github.io/SQLite3MultipleCiphers/docs/architecture/arch_vfs/),
and [APSW bundled with SQLite3 Multiple Ciphers](https://github.com/utelle/apsw-sqlite3mc).
The GCM page scheme documentation describes a newer source revision and is
not evidence that this scheme exists in [version 2.7.1](https://github.com/utelle/SQLite3MultipleCiphers/tree/v2.7.1/src).

**Required regression test:** upstream [issue 604](https://github.com/sqlcipher/sqlcipher/issues/604)
reports false `cipher_integrity_check` failures beyond 4 GiB. The reported
32-bit offset expression is present in
[SQLCipher 4.12.0](https://github.com/sqlcipher/sqlcipher/blob/v4.12.0/src/sqlcipher.c).
Upstream reported the reproduction working on 4.17.0; the source for that
release casts the multiplication to 64 bits. The owner selected 4.17.0 instead
of 4.12.0. Windows CI run 47180115808 verified the pinned build on a
4,392,632,320-byte synthetic database and rejected a modified page. It did not
reproduce the old version's failure. Do not silently disable the check or
misidentify user data as corrupt.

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

For SQLCipher, the build must set `SQLITE_TEMP_STORE=2` or `3` and the
application must set `PRAGMA temp_store=MEMORY` on every connection. Startup
must verify the effective compile/runtime settings; a missing or unexpected
setting fails closed. Inspect the WAL frame payloads, WAL frame headers,
SHM/WAL-index, rollback-journal headers and payloads separately. SQLCipher
documents encrypted database pages in WAL and rollback journals, but that is
not evidence that SHM/index and all transient files are safe.

Desktop backup v3 streams a SQLCipher-encrypted snapshot and referenced
AES-256-GCM document blobs into an authenticated AES-256-GCM container;
an Argon2id-derived backup-passphrase key wraps the database DEK.
Recovery and replacement validate the container and its database/blob
references before publishing encrypted staged files and a matching
bootstrap record. The container is limited to 10 GiB; that limit has not
yet been validated with a real 10-GiB backup. Restore requires temporary
disk space and reads the backup twice for authentication. Unreferenced blobs
may remain after interruption and are not automatically deleted.
The older memory-buffered backup v2 remains limited to 64 MiB and cannot
back up blob references. Linux and Windows CI replacement process-kill tests
pass for v3; power-loss tests and Windows durability/ACL validation remain
open. Setup publication also needs
interruption testing.

## 4. Key Bootstrap Gate

The DB key is supplied after a local bootstrap decision. A database key or
DEK unwrap must not be sent to storage or used as login evidence.

The current `identity_owner.wrapped_key` remains inside SQLite, so an
additional minimal bootstrap JSON record stores the same Argon2id/AES-256-GCM
password wrapper for pre-open DEK retrieval. The record is local and is not
sent to remote storage. DEK unwrap is followed by SQLCipher and SQLite
integrity checks and independent password/TOTP verification; it does not
create a session. The format is implemented but has not received maintainer
security review. Windows ACLs, atomic durability, tamper/replay behavior and
setup crash recovery remain open gates.

If the key is unavailable or integrity validation fails, the client fails
closed and no health-data migration or API read occurs.

The following signals are separate:

```text
read bootstrap wrapper
DEK unwrap
DB open + integrity validation
authentication factor validation
authorized session
```

DEK unwrap does not authenticate a user. A successful unwrap creates no
session and grants no consent/capability. The wrapper must be designed so its
availability is not interpreted as successful factor verification.

For Sprint 03, the DEK may derive from credential wrappers, but there must be
no remote key escrow. Exact password, recovery and TPM/Hello wrapper formats
remain blocked/owned by the dependent Sprint 03 design.

### Implemented bootstrap and backup behavior — review and verification required

- New installations generate a random 256-bit DEK and wrap it with an
  Argon2id-derived key and AES-256-GCM. The external record is written after a
  staged SQLCipher database is created. Password and TOTP are validated
  independently after opening the database.
- Backup v2 includes an Argon2id/AES-256-GCM-wrapped DEK and an AES-256-GCM
  payload containing a SQLCipher-encrypted snapshot. No plaintext DEK,
  password, TOTP secret or recovery secret is exported.
- Backup-passphrase recovery into an empty database and fresh-factor
  replacement of an existing database are implemented. They use encrypted
  staging files and bootstrap records. Replacement interruption tests pass on
  Linux and Windows CI; recovery and power-loss behavior require further tests.
  Recovery Secret wrapping is not implemented and remains required for full
  policy compliance.
- Legacy/plaintext database files and inconsistent bootstrap pairs are never
  opened as new databases. The desktop client offers a separately confirmed
  reset for disposable synthetic data; do not use it on data that needs to be
  retained. Old backup envelopes are rejected; there is no legacy DB migration.

The Python DB-API binding is built from pinned `sqlcipher3` source against
the pinned SQLCipher amalgamation and OpenSSL. The Linux build and smoke test
passed locally; Windows CI built the wheel and PyInstaller bundle, exercised
the packaged sidecar without the build DLL path, and smoke-tested the MSI.
The owner's offline test remains outstanding.

The database, rollback journal, WAL, SHM and in-memory temporary-table marker
tests run in the backend test suite. A process-shared lock now serializes
database access and generation changes, including startup recovery; it does
not coordinate with older LifeLedger versions or other programs that do not
take that lock. Separate processes are tested to prevent startup recovery
from removing an in-progress replacement. Power-loss durability, Windows crash
dumps and operating-system artifacts still require additional evidence.
On Linux, process-termination tests cover all four database/bootstrap rename
steps during replacement and verify recovery by an already running second
instance. These tests also passed in the Windows backend suite in run
47180115808. Process termination does not prove power-loss durability.

The Windows workflow supports an opt-in `extended_storage` dispatch input.
After uploading the installers, it creates a synthetic encrypted database
larger than 4 GiB, times the integrity check and verifies that a modified page
is rejected. Its log records the engine, file size and elapsed times; this
does not replace measurements on the owner's reference hardware. The test
requires more than 5 GiB of free temporary disk space. A small version of the
harness runs in every Windows build.

Run 47180115808 measured 68.73 seconds for the integrity check of a
4,392,632,320-byte database on the hosted Windows runner. Full integrity
checks are also performed at login, so large databases may noticeably delay
login. This is not a reference-hardware performance measurement.

The design must also define nonce allocation and per-key usage limits, key
separation across database/object/backup/wrapper purposes, error handling,
memory lifetime, Windows file permissions and durability, concurrency, device
loss, rollback/replay limitations, and what is verified before a session
exists. Windows Hello, TOTP-recovery codes and authentication-method changes
remain Sprint 03 work.

## 5. Performance Gate

The Windows reference system is 16 GB RAM, 4 CPU cores, SSD, Windows 10
22H2+ or Windows 11.

The test measures cold start, login, backup/restore and representative local
operations with synthetic data. Encryption and integrity protection are not
to be weakened to meet latency. A result is recorded with engine version,
release checksum, build flags, OS build and hardware.

## 6. Release Gate

The engine decision is made. The implementation and acceptance gate closes
only after all evidence in this document is collected for the pinned
SQLCipher source, build, wrapper and Windows application. If a required
property cannot be met, stop the Sprint 03 database-dependent path and reopen
the engine decision; do not silently substitute SQLite3 Multiple Ciphers or
SQLite SEE.

## 7. Isolated Linux engine verification

On 2026-12-03, the upstream SQLCipher v4.17.0 source at commit
`810db22f575ee7cf94ea96a3e91622b5fcece3dc` was built on Linux x86-64
with OpenSSL 3.0.13, `SQLITE_TEMP_STORE=2` and SQLCipher test support.
The upstream `test/sqlcipher.test` run reported 0 errors in 211 tests.
With that CLI, `backend/tests/test_sqlcipher_engine.py` checked the engine
version and temp-store build option, encrypted a synthetic marker, and
confirmed that a wrong key and a modified first page fail.

To rerun the project smoke test against an already-built CLI:

```sh
LIFELEDGER_SQLCIPHER_CLI=/absolute/path/to/sqlite3 \
  PYTHONPATH=backend python -m pytest backend/tests/test_sqlcipher_engine.py -q
```

Without `LIFELEDGER_SQLCIPHER_CLI`, these CLI tests are skipped; a nonexistent
explicit executable fails. They do not prove WAL, SHM, restore, 4-GiB,
interruption, performance or crash-artifact properties.

## 8. Isolated Windows diagnostic path

The desktop client exposes an authenticated SQLCipher diagnostic after the
Owner unlocks. It creates a disposable synthetic database in the system
temporary directory, passes a random test key to the pinned SQLCipher CLI over
stdin, and checks encryption, in-memory temp storage, correct-key access,
wrong-key rejection and page-tamper rejection. The temporary directory is
removed after the check. No product database, login state or existing test
database is migrated or modified by this diagnostic.

The Windows workflow is configured to build SQLCipher from the selected
upstream commit with OpenSSL 3.0.13 (commit
`85cf92f55d9e2ac5aacf92bedd33fb890b9f8b4c`), `SQLITE_TEMP_STORE=2`, and package
the CLI and OpenSSL runtime inside the API sidecar. The API route is protected
by the desktop IPC secret and an authenticated Owner session. This does not
implement SQLCipher as the product database engine; the existing database
remains unchanged.

GitHub Actions run 47151795337 completed successfully and produced unsigned
MSI and NSIS installers. The workflow built the pinned SQLCipher CLI, ran the
Windows backend tests, packaged the sidecar, built the desktop installers and
passed the MSI startup/shutdown smoke test. The owner reported the following
synthetic diagnostic results from the Windows client: SQLCipher 4.17.0
community; encrypted temporary database; in-memory temporary database
storage; correct key accepted; wrong key rejected; tampering rejected; and
temporary files removed. This is evidence for the isolated diagnostic only.
It does not establish product-database integration, an end-to-end offline
acceptance, WAL/SHM/journal/crash handling, backup/restore, >4-GiB integrity
behavior or performance.

Subsequent product integration and Windows CI run 47200510941 passed the
packaged sidecar, installer smoke and >4-GiB integrity tests. The owner
reported a successful Windows test and requested conditional sprint closure.
Remaining gates include the recovery-secret wrapper, complete persistent and
OS artifact analysis, power-loss and further interruption tests, a real
10-GiB backup/restore test, reference-hardware performance, detailed Windows
test results and documented Maintainer Security Review. Independent Security
Review remains required before beta, production use or real health data.
