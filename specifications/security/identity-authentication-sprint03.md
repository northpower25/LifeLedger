# Sprint 03 Identity & Authentication Requirements

Version: 0.1

Status: Product-owner decisions recorded; technical contract and security
review required before implementation.

Decision date: 2026-12-02

Scope: First Offline Slice identity and authentication extensions for Sprint
03A/03B. This specification records approved product requirements; it does not
select cryptographic key-wrapping, Windows APIs, or recovery protocol details.

## 1. Scope and invariants

- Remain within the local, offline-capable First Offline Slice. No cloud
  component, external identity provider, Microsoft Account, Google Account,
  or mandatory network connection.
- Extend identity and authentication only. Health-data features and formats
  are unchanged. Use synthetic data for all development and acceptance tests.
- Identity, authentication, consent, capability enforcement, and resource
  access remain separate. Every health-data operation continues through the
  existing authorized VitaFabric boundary.
- A user has exactly one stable internal LifeLedger User ID independent of
  authentication method. Registering or switching a method must not create a
  profile, database, health-data set, or new internal User ID.
- Switching authentication method is an authentication migration only; it
  does not migrate health data, database formats, or product versions.
- Same-OS-user process isolation is explicitly out of scope. Do not claim
  protection against a fully compromised process running as the same
  operating-system user.

## 2. Authentication methods

Both methods are supported for the same internal user:

| Method | Required authentication |
| --- | --- |
| LifeLedger user | LifeLedger username, password, and TOTP authenticator |
| Windows user | Current Windows user, Windows Hello (PIN, biometrics, or supported passkey), and TOTP authenticator |

Neither a Windows login alone nor Windows Hello alone is sufficient.
Password-only access is prohibited. TOTP remains mandatory in both methods.
Core authentication must work offline.

The Windows method binds the current Windows identity to the existing
LifeLedger User ID; it does not create another LifeLedger identity or rely on
a Microsoft Account. Windows Hello protects access on the local device; it
must not make the health data unrecoverable after loss or replacement of that
device.

## 3. Authentication-method change

Supported directions:

- LifeLedger user to Windows user
- Windows user to LifeLedger user

The user initiates a change from Settings → Authentication. The current method
must be re-authenticated. The new method is registered to the same LifeLedger
User ID. On successful registration, the current session is ended, the user
is logged out, and the next login accepts only the newly selected method.
There is no health-data migration.

The registration/change operation must not leave the account with an
unintended combination of old and new methods after interruption. Exact
atomicity, rollback, and recovery behavior are technical contract decisions
that must be settled before implementation.

## 4. Recovery domains

### Authentication Recovery

- Recovery codes support access recovery after loss of a TOTP device.
- Authentication recovery must not disable all security factors or permit
  access without proof of ownership.
- Recovery codes do not recover or decrypt health data.
- Exact factor combinations, enrollment/replacement flow, code format,
  quantity, storage, one-time use, rotation, revocation, and audit behavior
  remain to be specified.

### Data Recovery

- A Backup Recovery Secret supports encrypted-data recovery after device loss
  or application reinstallation.
- Data recovery and Authentication Recovery are separate systems, credentials,
  procedures, and audit events. Neither secret may silently act as the other.
- Recovery must work without cloud services and must survive device/TPM loss.
- The existing backup passphrase is already used to encrypt backup envelopes.
  Whether it remains separate from, or is replaced by, the Backup Recovery
  Secret is not decided here.

## 5. Data Encryption Key

An installation creates a Data Encryption Key (DEK). The DEK protects the
local database, documents, attachments, and local data. It must have
independent recovery after device loss and is protected through:

- password-derived protection;
- Backup Recovery Secret protection; and
- TPM / Windows Hello protection when available.

Windows Hello or one TPM must not be the only way to recover data. The
cryptographic envelope format, whether each wrapper independently wraps the
DEK or combines factors, wrapper KDF/parameters, rotation, revocation,
backup representation, and crash-safe update behavior are intentionally not
specified yet.

The acceptance requirement says the database is encrypted at rest. The
existing slice instead encrypts resource payloads while exposing SQLite schema
and operational metadata. The required at-rest boundary—including SQLite
metadata, WAL/journal/temp files, and crash recovery—must be decided and
verified; payload encryption alone must not be reported as satisfying full
database-file encryption.

Required algorithms include Argon2id and AES-256-GCM. This does not by itself
define a complete key hierarchy or establish that a database implementation
uses authenticated encryption correctly.

## 6. Audit, sessions, and local operation

Required controls include MFA, TOTP, audit logging, session management,
re-authentication for security-setting changes, encrypted backups, Argon2id,
and AES-256-GCM. The local flow must work offline and through application and
system restarts. Security-sensitive authentication, method-change, recovery,
and key-management outcomes must be auditable without recording passwords,
TOTP values, recovery codes/secrets, DEKs, bearer tokens, or health content.

Audit behavior for unauthenticated failures and for audit-storage failure
must be defined without weakening fail-closed data access.

## 7. Acceptance scenarios

Use synthetic accounts and records only. At minimum verify:

- valid and invalid LifeLedger username/password/TOTP authentication;
- invalid TOTP and password are denied without exposing which credential
  component was correct;
- recovery code after TOTP-device loss, including reuse/revocation behavior;
- Windows current-user + Hello + TOTP success and negative cases; Windows
  login or Hello without TOTP is denied;
- both authentication-method changes, current-method re-authentication, same
  User ID/data preservation, old-method rejection, and interrupted change;
- data recovery after reinstall and onto a replacement device without the
  original TPM/Hello device, using only the defined Data Recovery procedure;
- encrypted database and backup at rest, including any temporary database
  artifacts within the agreed boundary;
- offline use and system/application restart;
- audit coverage, session invalidation, and no secret leakage in logs.

Tests must state that Same-User-Isolation is not assessed or claimed.

## 8. Decisions and evidence required before implementation

The product scope above is decided. The following technical details are not:

1. **Identity model and username:** Whether the existing single local
   Owner/User maps one-to-one to a LifeLedger username or whether Sprint 03
   introduces multiple local users; define username normalization/case rules,
   uniqueness, authentication-method binding, and recovery/change behavior.
   The current slice exposes `display_name`, not a login username.
2. **Factor composition:** How Windows identity, Hello cryptographic proof,
   and TOTP are verified and bound together. Specify supported Windows
   versions, local account types, PIN/biometric/passkey semantics, offline
   behavior, and whether an unlocked OS session alone has any authority.
3. **DEK wrapping:** Specify exact key hierarchy and wrappers for password,
   recovery secret, and TPM/Hello, including entropy/KDF parameters, key
   rotation, revocation, zeroization, and what each successful login proves.
4. **Database-at-rest boundary:** Decide full database-file encryption versus
   a narrower explicitly accepted boundary; cover WAL, journal, temporary
   files, crash recovery, backup snapshots, metadata leakage, and verification
   method. This must reconcile with the current slice contract before coding.
5. **Recovery semantics:** Define authentication-code generation and
   ownership proof; define Backup Recovery Secret generation, entropy,
   confirmation, safe offline handoff, number of uses, storage, rotation,
   revocation, and how a recovered database enrolls new authentication
   methods without turning Data Recovery into an authentication bypass. In
   particular, decide how a user rebinds Windows Hello or changes login method
   after device loss when the former Windows method cannot be re-authenticated;
   decrypting the DEK must not silently create an authenticated session.
6. **Backup relationship:** Decide how Backup Recovery Secret relates to the
   current backup passphrase, whether backups contain the DEK wrapper set, and
   how a recovery secret can recover data without restoring a lost device key.
7. **Method-change transaction:** Define re-authentication requirements,
   new-method proof, atomic commit/rollback on interruption, session
   invalidation, old-wrapper removal, and behavior if the new method becomes
   unavailable mid-change.
8. **Current security-contract discrepancies:** The approved security
   contract says a 14-character minimum and disallows usernames in passwords;
   the running slice accepts passwords from 12 characters. Decide whether
   Sprint 03 preserves the 14-character rule and how existing test accounts
   are handled. Resolve the legacy username-only API example and the older
   statement that MFA is not mandatory.
9. **Threat model and review:** Define the protected attacker/platform boundary
   beyond the explicit Same-User-Isolation exclusion; name architecture,
   Windows-platform, and independent security reviewers; specify test hardware
   and evidence artifacts. No real-health-data or production-security
   approval is implied.
10. **Performance and resource budgets:** Set measurable login/setup latency,
    Argon2id memory/CPU, database read/write overhead, backup/restore duration,
    and recovery limits on supported hardware. Whole-database encryption,
    repeated key derivation, and Windows Hello prompts may affect responsiveness,
    memory use, import time, and restore time; no target or benchmark hardware
    has been selected.

## 9. Contract status

This specification captures the product-owner decisions dated 2026-12-02.
Before implementation it must be reviewed and cross-linked from the
Security, Backup/Restore, API, and First Offline Slice contracts. Technical
choices above require explicit decisions and a reviewed migration plan for
authentication credentials and DEK wrappers. Database-format migration and
health-data migration are not part of Sprint 03.
