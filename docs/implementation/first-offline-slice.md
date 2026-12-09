# First Offline Vertical Slice

Status: implementation contract and backlog; synthetic test data only.
This document implements the frozen scope in RFC-0001 through RFC-0014. It
does not create or propose another RFC and does not reopen frozen architecture.
The machine-readable API contract is
[`openapi.json`](openapi.json); the executable database schema is
[`backend/lifeledger/schema.sql`](../../backend/lifeledger/schema.sql).
The Windows build and acceptance procedure, including a results form, is in
[`windows-testprotokoll.md`](windows-testprotokoll.md).

**Later planning:** Sprint 02 has separate owner-approved extension contracts
with technical acceptance still open; this document retains the original slice
baseline. The owner has now decided the Sprint 03 product scope in the
[Identity & Authentication Specification](../../specifications/security/identity-authentication-sprint03.md)
and [Sprint 03 plan](../roadmap/sprints/sprint_03_security_identity.md).
Those decisions require reviewed technical contracts before implementation.
The authentication, recovery, DEK-wrapping, and SQLite-at-rest assumptions
below describe the original slice and do not claim that the Sprint 03
requirements are implemented. Sprint 03A preparation and work compatible with
existing contracts may begin; the relevant technical design and contract
changes must be resolved before implementing each affected feature.

**Acceptance update, 2026-12-01:** Sprint-01 functional acceptance was
reported successful by the project owner with synthetic data. The immediate
Patient → document → medication → timeline → viewer flow was tested without
restarting the client. Commit `e903ed8` passed Windows CI run
[46666196135](https://github.com/northpower25/LifeLedger/actions/runs/46666196135),
including backend tests, packaged sidecar TLS/process identity, desktop tests,
Windows installer build and MSI startup/shutdown smoke test. The unsigned
internal MSI/NSIS artifact is
[15496918711](https://github.com/northpower25/LifeLedger/actions/artifacts/15496918711).
W11–W17, interruption/integrity, license, signing and release gates remain
open; this functional acceptance does not establish full security or release
acceptance. Real health data remain prohibited until separate approval after
hardening.

## Frozen scope

Windows desktop, Tauri, local FastAPI, SQLite behind VitaFabric, and the
integrated Health Record. The journey is local Owner setup/unlock, Patient
creation, DocumentReference import, MedicationStatement creation, timeline,
encrypted backup and restore. Only FHIR R4 `Patient`, `DocumentReference` and
`MedicationStatement` are accepted. All data, including documents, fixtures,
logs and backups, must be synthetic.

Plugins, marketplace, AI, synchronization, family, Home Assistant,
connectors, external integrations, other FHIR resource types, cloud services
and real health data are excluded. The Health Record is integrated in the
desktop distribution, not implemented as a plugin.

## Original First-Slice implementation assumptions

The following assumptions describe the original First Offline Slice only.
Where they conflict with the owner-decided Sprint 03 product requirements,
they are historical implementation details that must be reconciled in the
reviewed contracts before the extended requirements are implemented.

These are bounded choices for this test slice, not questions or changes to
architecture:

| Area | Assumption |
| --- | --- |
| Owner | Exactly one local Primary Owner per database. Owner setup is one-time; setup can be resumed with the chosen password if the process exits before MFA confirmation. |
| MFA | Offline TOTP (RFC 6238), 6 digits, 30-second period; accept current step plus/minus one step for clock skew and reject reuse of an already accepted TOTP step. Password plus TOTP is required for every unlock. |
| Recovery | A backup can be recovered from the start screen only into an empty local database, using the separate backup passphrase. The restored Owner password and TOTP are still required to unlock; no password or TOTP reset/recovery is implemented. A populated database is never overwritten by this recovery path. |
| Password KDF | Argon2id, time cost 3, memory 65,536 KiB, parallelism 1, 32-byte derived key, random 16-byte salt. |
| Data encryption | AES-256-GCM; random 96-bit nonce per encrypted value; table and opaque row ID are authenticated associated data. A random 256-bit data key is wrapped by the Argon2id-derived password key. |
| Storage encryption boundary | SQLCipher encrypts the database, including schema and operational metadata. FHIR resources, consent, capability grants, audit and outbox payloads are additionally encrypted at the application layer; document bodies are separate authenticated AES-256-GCM blobs. The external bootstrap contains an Argon2id password wrapper. Protection against a process running as the same Windows user is not claimed. |
| Session | Random bearer token held in process memory for 30 minutes. Lock, process exit, restore, or expiry invalidates it. |
| Consent and capabilities | Owner setup grants active, self-owned `health_record` consent for read/write on exactly the three allowed resource types, plus create/restore of backups. Explicit capabilities cover those operations. Both are checked at VitaFabric on each operation. Consent revoke is synchronous and fail-closed. |
| FHIR | FHIR R4 JSON with structural checks for these three resource types and local required-field/reference checks. The current slice does not claim full HL7 validator/profile conformance. |
| Documents | Direct import accepts PDF, UTF-8 plain text, or PNG up to 100 MiB, with MIME signature/encoding checks. Bytes are stored in separate encrypted blobs; encrypted DocumentReference metadata holds opaque blob references. FHIR imports retain their own 20 MiB file and 10 MiB embedded-document limits. Timeline attachments open locally in a viewer. The original file is not modified. |
| Synthetic data | Create/import requests require `synthetic: true`; this is an explicit caller assertion, not an automated detector. Never use real records or upload user documents during development/testing. |
| Timeline | Descending local record-creation timestamp; timestamps are stored as UTC ISO-8601 metadata. Medication effective time remains inside its encrypted FHIR resource. |
| Backup | Desktop backup v3 streams a SQLCipher snapshot and referenced encrypted blobs into an AES-256-GCM container of at most 10 GiB with an Argon2id-protected DEK wrapper. The backup passphrase has at least 14 characters. Restore validates the archive and referenced blobs before publication; replacing a populated database requires the current Owner password and fresh TOTP. Start-screen recovery requires an empty database and restored Owner credentials to unlock. Old test installations and backups are not migrated. |
| Retention | No automatic purge/retention job in the test slice. User can remove the local test database only after closing the application. Do not rely on this prototype for records requiring retention or deletion guarantees. |
| Network | Packaged API binds to a random loopback port and uses per-launch TLS. The Tauri host generates an ephemeral self-signed certificate, pins it for every HTTPS request, and pipes the certificate, private key and IPC secret to the child over stdin. The API secret and request data are sent only inside the pinned TLS channel. Direct browser API access is allowed only with the explicit `LIFELEDGER_DEV_MODE=1` development flag. Basic Windows startup and shutdown were reported successful; W12, loopback verification and same-user-process isolation remain unverified. |

these assumptions keep the implementation bounded but have consequences:
a same-user process
may interfere with loopback service startup; the session token is a bearer
secret; TOTP depends on a reasonably correct local clock; and restore
overwrites the current local state. A document up to 100 MiB is Base64 encoded and
copied through the WebView, Tauri IPC and FastAPI request before blob
encryption; this increases peak memory and import latency. Backup/restore require
free disk space for encrypted staging, and long operations hold a database
state lock; concurrent clients may time out. Aborted operations can leave
unreferenced encrypted blobs which are not automatically removed. The 10-GiB
limit and power-loss durability have not been proven by a full-size test.
These limitations
must remain visible in the test UI and must not be represented as production
security clearance. Opening a document creates a temporary WebView preview
URL (and decodes text into a UI string); the URL is revoked when the viewer
closes. This adds transient memory use up to the document-size limit.

## Sprint 03 decision overlay

The consolidated owner decisions in the
[Sprint 03 Identity & Authentication Specification](../../specifications/security/identity-authentication-sprint03.md)
supersede the relevant original-slice assumptions above for Sprint 03 work.
They require local Windows accounts only (Windows 10 22H2+ / Windows 11),
LifeLedger password validation using Unicode NFC without trimming and a
14-codepoint minimum, two distinct Data Recovery credentials (Backup
Passphrase and Backup Recovery Secret), separate single-use Authentication
Recovery codes, and full at-rest encryption. The existing table remains a
description of current implementation, not evidence that these new
requirements are implemented.

Sprint 03 does not build migrations or legacy compatibility for synthetic
installations or backups. Incompatible synthetic test state may be explicitly
discarded and initialized again; never delete it silently. The implementation
now writes and validates
`schema_version`, `identity_version`, `crypto_version`, and
`backup_format_version` for future product migrations, but does not implement
production migration paths. The current Sprint 03 working branch validates
backup passphrases at the newly unified minimum of 14 characters; the
previously documented 12-character requirement is superseded. No compatibility
or migration path is required for incompatible synthetic backups.

The agreed threat boundary covers stolen backups, lost devices, other local
users, and offline access to storage media. Protection against compromised
same-user processes, local administrators, kernel drivers, memory dumps, and
a fully compromised OS is not claimed. Document the boundary and verify
full-encryption coverage for all in-scope persistent artifacts before claiming
the Sprint 03 target.

The host allows 120 seconds for API requests, while readiness probes retain
their 500 ms limit. A timed-out write may still have committed; check the
current state before retrying instead of assuming it failed.

## Deliverable 1: implementation backlog

Effort is relative engineering effort, not a calendar estimate:
S = 1–2 days, M = 3–5 days, L = 6–10 days. Tasks with unmet technical or
platform prerequisites are not complete.

| ID | Priority | Task | Status | Effort | Dependencies | Acceptance |
| --- | --- | --- | --- | --- | --- | --- |
| B1 | P0 | Implement encrypted local identity, Argon2id key derivation, TOTP setup/unlock, in-memory sessions | Implemented; basic Windows flow reported successful | M | None | First Owner setup is atomic/resumable; incorrect password/code denied; database contains no plaintext FHIR/document payload. |
| B2 | P0 | Implement SQLite schema, VitaFabric repository boundary, consent/capability enforcement, encrypted audit/outbox | Implemented in API; Windows authority boundary pending | M | B1 | Every data operation is checked at the gateway; writes/audit/outbox commit atomically; revoked consent immediately denies. |
| B3 | P0 | Implement Patient and MedicationStatement create/read plus Patient-linked document import and validation | Implemented with bounded local validation | M | B2 | Only the three allowed resource types can persist; invalid references, MIME/content mismatch and direct imports over 100 MiB are rejected. |
| B4 | P0 | Implement timeline API/view, document retrieval and local document viewer | Implemented and functionally tested; extended Windows acceptance remains separate | S | B3 | Timeline shows allowed records for the selected Patient, newest first; attachments open locally in the appropriate viewer; access is audited. |
| B5 | P0 | Implement encrypted backup/restore and recovery tests | Implemented; W04–W07 reported successful; recovery cases not individually reported | M | B2 | Wrong passphrase, modified ciphertext, unsupported schema and corrupt SQLite are rejected without replacing the active database; valid restore reinstates the synthetic fixture set. |
| B6 | P0 | Build Tauri Windows shell and integrated Health Record journey | Implemented; Windows CI and functional journey passed | L | B1–B5 | Windows app starts the local service, completes Owner → Patient → document → medication → timeline → backup/restore without network. |
| B7 | P0 | Verify/package the Windows IPC and service lifecycle | Basic lifecycle reported successful; W12 and security verification remain open | L | B6 | Untrusted loopback listeners cannot receive API requests or credentials; no unauthenticated local HTTP fallback; safe startup/shutdown, packaged offline dependencies, and Windows-specific negative tests pass. Same-user process isolation is not claimed. |
| B8 | P0 | Run integration/offline/negative tests and dependency/license review | Conditionally accepted for further sprints; additional checks and license review remain open | M | B1–B7 | Acceptance suite passes on a clean Windows reference machine with networking disabled; only synthetic fixtures used. |
| B9 | P1 | Add signed release packaging and future production migration verification | Not started; future release gate, not Sprint 03 | M | B8 | Signed installer and future approved production migrations do not expose, reset or corrupt local data. Sprint 03 does not build synthetic-data or production migration paths. Not required for the first internal test build. |

## Deliverable 2: repository structure

```text
backend/
  pyproject.toml
  lifeledger/
    app.py                 # FastAPI routes and local composition root
    crypto.py              # Argon2id, AES-256-GCM, encrypted payloads
    database.py            # SQLite connections and transactions
    schema.sql             # versioned local schema
  tests/                   # API and backend tests
frontend-desktop/
  package.json
  src/
    App.tsx                 # localized Health Record screens
    api.ts                  # typed API client
    i18n.ts                 # German/English message catalog
  src-tauri/
    Cargo.toml
    tauri.conf.json
    src/main.rs             # Windows host, service lifecycle and IPC boundary
platform/
  core/
    README.md               # identity, session, consent, capability, audit ownership
  vitafabric/
    README.md               # FHIR validation, provenance, repository gateway
tests/
  integration/              # API, storage, lifecycle, backup/restore
  offline/                  # network-disabled end-to-end checks
  fixtures/synthetic/       # synthetic JSON and document fixtures only
backend/scripts/
  build_windows_sidecar.ps1 # offline API executable build
  export_openapi.py         # static OpenAPI contract generator
```

Core and VitaFabric may share one local process in this slice but retain
separate modules and authority boundaries. Only VitaFabric code may call the
health-resource repository methods.

## Deliverable 3: API definitions

All paths are under `/api/v1`; request/response fields and error responses are
specified in OpenAPI. Authorization is `Authorization: Bearer <session>`.

| Operation | Endpoint | Purpose |
| --- | --- | --- |
| Owner status | `GET /owner/status` | Report whether setup exists and is confirmed; no profile data. |
| Owner setup | `POST /owner/setup` | Create the single local Owner and initial self-consent/capabilities; return the TOTP secret once. |
| Resume setup | `POST /owner/setup/resume` | Recover pending TOTP secret after interrupted setup, after password verification. |
| Confirm MFA | `POST /owner/setup/confirm` | Confirm TOTP and issue the first in-memory session. |
| Unlock | `POST /owner/unlock` | Verify password and TOTP; issue a 30-minute session. |
| Lock | `POST /owner/lock` | Audit and invalidate the current session. |
| Patient | `POST /patients`, `GET /patients` | Create/list synthetic FHIR Patient resources. |
| DocumentReference | `POST /patients/{patient_id}/documents`, `GET /patients/{patient_id}/documents`, `GET /documents/{document_id}` | Import/list patient-linked resources and load an individual document body. |
| MedicationStatement | `POST /patients/{patient_id}/medication-statements`, `GET /patients/{patient_id}/medication-statements` | Create/list synthetic patient-linked medication resources. |
| Timeline | `GET /patients/{patient_id}/timeline` | Return Patient, documents and medications, newest first. |
| Consent | `POST /consent/revoke` | Revoke the local Owner's active health-record consent synchronously. |
| Backup | `POST /backup/file` | Create a passphrase-protected encrypted streaming backup of the database and referenced blobs. |
| Backup history | `POST /backup/saved`, `GET /backup/history` | Record a client-confirmed desktop save and list up to 100 most recent entries; paths are encrypted in audit payloads. Both require backup-create consent and capability. |
| Restore | `POST /backup/file/restore` | Restore a same-Owner backup; expires all sessions. |
| Recovery | `POST /backup/file/recover` | Recover into an empty local database using the backup passphrase; unlock afterwards with the restored Owner credentials. Protected by the local IPC channel, not an Owner session. |
| Validate | `POST /backup/file/validate` | Validate the backup and its schema before the replacement confirmation, with an authorized Owner session. |
| Replace | `POST /backup/file/replace` | Require an authorized session, backup passphrase, current Owner password and fresh TOTP; replace the local database and invalidate local sessions. |
| Readiness | `GET /health` | Report local service readiness without exposing health data. |

Start-screen recovery and cross-Owner replacement cannot write an encrypted `BACKUP_RESTORED` audit event:
the Owner data key is unavailable until a subsequent unlock. The restored
database retains the audit records included in the backup; the later unlock
is audited normally. Recovery authenticates the streamed archive and stages
encrypted database and blob files on disk.

Replacement stages and checks the new generation before publication. Backup
validation and replacement each read and check the backup, adding latency and
requiring temporary disk space. A backup saved before replacement is a snapshot: changes
made afterward are not included. Close other application instances before
replacement; cross-process session invalidation and same-user isolation are
not guaranteed. The desktop requires a new destination filename for every
backup and never overwrites an existing file.

The suggested backup filename uses the local client clock (`YYYYMMDD_HHmm`);
backups in the same minute require distinct filenames. Only after a successful
desktop file write is a `BACKUP_SAVED` audit entry recorded, with the path
encrypted under the Owner data key and the timestamp in database metadata.
The app warns when no save is recorded or more than 14 days have elapsed,
and flags future or invalid timestamps. The clock must be correct. History
does not prove a file is still present or restorable, and browser downloads
are not recorded. The save entry is created after the snapshot, so restoring
that file restores only earlier history. A failure to record after writing is
reported separately and does not mean the file was lost. This is a client
assertion, not a tamper-proof proof of a save against a malicious local user.

## Deliverable 4: SQLite schema

The canonical executable schema is `backend/lifeledger/schema.sql`:

| Table | Contents | At-rest treatment |
| --- | --- | --- |
| `identity_owner` | Owner ID, Argon2 password verifier/salt, wrapped data key, encrypted TOTP secret, setup state | SQLCipher-encrypted; TOTP and data key additionally wrapped. |
| `patients` | Opaque resource/owner IDs, created-at index, encrypted FHIR JSON | FHIR payload AES-256-GCM. |
| `document_references` | Opaque resource/owner/Patient IDs, created-at index, encrypted FHIR JSON with blob reference | DocumentReference payload AES-256-GCM; original bytes in separate AES-256-GCM blob. |
| `medication_statements` | Opaque resource/owner/Patient IDs, created-at index, encrypted FHIR JSON | FHIR payload AES-256-GCM. |
| `consent` | Opaque consent/owner IDs, active/revoked status, encrypted scope and purpose | Scope/purpose AES-256-GCM; status visible for synchronous checks. |
| `capability_grants` | Opaque grant/owner IDs, active/revoked status, encrypted capability set | Capability set AES-256-GCM. |
| `audit` | Opaque event/owner IDs, event type and timestamp, encrypted details | Details AES-256-GCM; event type and timestamp visible. |
| `event_outbox` | Opaque event/owner IDs, event type/timestamp, encrypted envelope, delivery bit | Envelope AES-256-GCM; routing metadata visible. |
| `metadata` | Schema version | Non-sensitive. |

The database has no plaintext column for names, medication labels, document
content or FHIR JSON. SQLCipher encrypts the database file, including its
schema and metadata; external bootstrap and filesystem metadata remain visible.

## Deliverable 6: test plan

### Unit

- Argon2id derives a stable key only for identical password/salt/parameters;
  distinct salts differ; password verification rejects wrong passwords.
- AES-GCM encrypt/decrypt round-trip; wrong key, changed nonce/ciphertext or
  changed associated-data ID fails authentication.
- FHIR resource builders enforce only the three allowed types, required
  references and synthetic marker.
- Document parser rejects invalid Base64, unsupported MIME, bad PDF/PNG
  signatures, invalid UTF-8 and direct-import files over 100 MiB.
- Timeline sorts by UTC creation timestamp and never mixes Patient IDs.

### Integration

- Owner bootstrap → MFA confirmation → unlock → create Patient → import
  document → create MedicationStatement → timeline read.
- Verify database transactions atomically include resource, audit and outbox.
- Revoke consent, then prove all resource, timeline and backup operations fail
  closed; verify no change is committed.
- Backup/restore to the same Owner and verify all synthetic resources,
  originals, consent, capability, audit and schema version are present.
- Recover into an empty database without a session; verify wrong passphrases
  and populated databases are rejected and original Owner MFA is still required.
- Inject failure during restore and prove original DB remains readable.

### Offline

- On a clean Windows VM, disable network adapters before launching the
  packaged app; complete setup, CRUD, timeline, backup and restore.
- Verify packaged Python/runtime dependencies and validator assets need no
  network access.
- Confirm service binds only to loopback and stops with the Tauri host.
- Repeat restart, interrupted setup, process termination during a write and
  process termination during backup.

### Negative and security

- Missing/expired token, wrong password, wrong TOTP, revoked consent and
  missing capability are denied.
- Foreign/unknown Patient reference, unsupported resource, malformed FHIR,
  MIME mismatch and oversized document are rejected.
- Modified backup, wrong passphrase, unsupported version, invalid SQLite and
  another Owner's backup are rejected without replacing current data.
- Ensure plaintext markers from all synthetic records/documents are absent
  from SQLite and backup files; ensure logs contain no payload, password,
  TOTP secret, bearer token or encryption key.
- Test repeated concurrent Owner setup, concurrent revoke/write, duplicate
  requests and SQLite busy/error paths.

Windows IPC and service lifecycle remain acceptance gates: the packaged
Tauri-to-service channel pins a per-launch TLS certificate before sending
the IPC secret or API requests. This prevents a different local process from
impersonating the sidecar merely by winning the loopback-port race. Windows
verification is still required, and this design does not claim isolation from
another process running as the same Windows user. The loopback-only
development API is not a substitute for the packaged channel.
