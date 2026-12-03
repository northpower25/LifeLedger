# SQLite Database Encryption Gate

Version: 1.0

Status: SQLCipher 4.17.0 Community Edition selected on 2026-12-03; the isolated
Windows diagnostic path is implemented, but the release gate remains open.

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

The selected engine is SQLCipher 4.17.0 Community Edition, to be built from pinned
upstream source. Do not rely on an unverified third-party binary wheel for
release packaging. SQLite3 Multiple Ciphers 2.7.1 remains a documented
alternative, not a second implementation target. Proprietary SQLite SEE
remains excluded and unpurchased.

The selected page construction is AES-256-CBC with per-page HMAC-SHA512.
This is permitted by the security contract: AES-256-GCM remains mandatory
for data and backup objects, not for SQLite pages. The application supplies
the random 256-bit DEK as key material; password/recovery/TPM credential
wrappers and authentication remain separate Sprint 03 responsibilities.

The selection is based on the closest fit to the existing CPython SQLite
DB-API code and a mature, documented page-encryption model. It is not a claim
that Windows packaging, sidecar behavior or release readiness have already
passed.

## 2. Candidate Evidence Matrix

| Criterion | SQLCipher 4.17.0 (selected) | SQLite3 Multiple Ciphers 2.7.1 (alternative) |
|---|---|---|
| Page encryption/integrity | AES-256-CBC + HMAC-SHA512 per page; documented tamper detection | Version 2.7.1 does not contain the newer `aes256gcm` cipher; its exact supported cipher must be evaluated if the alternative is reconsidered |
| License | Community Edition BSD-style notice and attribution requirements | MIT, with transitive dependency review |
| Python integration | DB-API wrapper close to current `sqlite3` interface; build and PyInstaller bundle still to prove | `apsw-sqlite3mc` is self-contained and configures secure-delete/in-memory temp, but APSW requires adapting current DB-API call sites |
| Windows | Upstream MSVC build instructions exist; this project must produce and test its own pinned artifact | Windows build/support exists; exact wheel, cipher and app packaging combination still requires verification |
| WAL/journal/temp | WAL and rollback-journal page content encrypted; temp files must be kept in memory; SHM/index and header metadata require local proof | WAL and journals handled through VFS; temp storage must be in memory; first-page header bytes 16–23 are plaintext by default |
| Wrong-key/tamper | Per-page HMAC and `cipher_status` are available; test required | Key failure is detected on populated database access; test required |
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
release casts the multiplication to 64 bits. LifeLedger has not reproduced or
verified either version. The owner selected 4.17.0 instead of 4.12.0. Verify
the fix on the actual pinned Windows build with a database beyond 4 GiB; do
not silently disable the check or misidentify user data as corrupt.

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

The current backup path serializes a database snapshot in memory, wraps it
with AES-256-GCM, then restores by writing the decrypted snapshot to disk.
When SQLCipher is introduced, restore must instead produce a correctly keyed
SQLCipher database before the active database is replaced. Keep the
backup-object AES-256-GCM envelope unchanged. Prove interruption-safe restore
and inspect temporary/replacement files. Any plaintext snapshot that exists
in process memory is subject to the project's declared Windows pagefile,
hibernation and crash-dump threat boundary.

## 4. Key Bootstrap Gate

The DB key is supplied after a local bootstrap decision. A database key or
DEK unwrap must not be sent to storage or used as login evidence.

The current `identity_owner.wrapped_key` is stored inside SQLite and therefore
cannot bootstrap that same encrypted database. A reviewed Sprint 03 design
must place the credential-protected DEK wrapper in a separate, minimal local
bootstrap record (or an equivalent mechanism that is readable before opening
SQLite). That record must be authenticated, atomically updated with the
database, excluded from remote storage, and must not itself grant a session.
The exact format and wrapper policy remain a Sprint 03 design gate.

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

### Proposed bootstrap and recovery design — review required

The following is a proposal, not an accepted implementation contract. It
requires maintainer security review before the database, login, credential
change or restore paths use it.

- New synthetic installations generate a random 256-bit DEK. Derive a
  password wrapping key with Argon2id and a random salt. Authenticate the
  wrapper and its format, KDF parameters, key version and opaque identity
  using AES-256-GCM. Bound and validate untrusted parameters before KDF work.
- The wrapper lives outside SQLite; no plaintext key, TOTP secret or password
  verifier is written there. It grants no session. Use the unwrapped DEK to
  open SQLCipher; validate the database and independently verify the password,
  TOTP and replay state before creating an authorized session.
- Avoid SQL tracing, URI parameters, process arguments, log output and
  environment variables for key material. Prefer an explicitly reviewed
  native key API; if a Python wrapper lacks it, its alternative and secret
  handling must be reviewed before adoption.
- Installation and credential changes need a documented crash-safe generation
  protocol covering both the database and wrapper. Keep the prior complete
  generation until the new generation is durably published and verified.
  Startup rejects incomplete or ambiguous generations; it must never silently
  create a new database or discard an old one.
- An encrypted backup requires independently protected DEK wrappers for the
  backup passphrase and recovery secret, plus an authenticated versioned
  AES-256-GCM backup payload. Specify whether credential-wrapped keys may be
  included in the exported encrypted backup under the no-keys-to-storage
  policy before implementing it. A recovery credential does not authenticate
  or create a session.
- Restore validates the entire envelope and content, stages only an encrypted
  SQLCipher database and its compatible bootstrap generation, and publishes
  them using a tested interruption-safe protocol. Test interruptions before
  and after each durable publication step. Do not delete the previous
  generation until a verified commit; retain it if rollback is uncertain.
- Old synthetic databases and backup formats are rejected explicitly; no
  migration or implicit deletion is added. Explicit user confirmation remains
  necessary before discarding a synthetic installation.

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

The workflow has not yet produced a Windows artifact: the repository's recent
GitHub Actions runs were marked `action_required` without jobs. Windows build,
installer startup, runtime behavior and downloadable artifact therefore
remain unverified until the workflow is allowed to run. The bootstrap,
recovery, WAL/SHM, backup/restore, performance and 4-GiB gates above also remain
open.
