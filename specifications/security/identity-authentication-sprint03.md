# Sprint 03 Identity & Authentication Requirements

Version: 0.4

Status: Product and architecture decisions consolidated; implementation
designs, contract updates, and verification remain as engineering work.

Decision date: 2026-12-02

Scope: First Offline Slice identity and authentication extensions for Sprint
03A/03B. This specification records approved product and architecture
requirements. It does not preselect cryptographic providers or implementation
APIs; those must be selected and verified against these requirements.

## 1. Scope and invariants

- Remain within the local, offline-capable First Offline Slice. No cloud
  component, external identity provider, Microsoft Account, Google Account,
  or mandatory network connection.
- Extend identity and authentication only. Health-data features and formats
  are unchanged. Use synthetic data for all development and acceptance tests.
- Continue the existing slice's single local Primary Owner per database; a
  multi-user or family expansion is not introduced by these decisions.
- Identity, authentication, consent, capability enforcement, and resource
  access remain separate. Every health-data operation continues through the
  existing authorized VitaFabric boundary.
- A user has exactly one stable internal LifeLedger User ID independent of
  authentication method. Registering or switching a method must not create a
  profile, database, health-data set, or new internal User ID.
- Switching authentication method is an authentication migration only; it
  does not migrate health data, database formats, or product versions.
- No migration or legacy compatibility path is developed for synthetic
  installations during Sprint 03. An incompatible test installation or
  backup may be explicitly discarded and initialized again.
- Prepare version markers named `schema_version`, `identity_version`,
  `crypto_version`, and `backup_format_version`. They are groundwork for
  future production migrations; no production migration path is implemented.
- Same-OS-user process isolation is explicitly out of scope. Do not claim
  protection against a fully compromised process running as the same
  operating-system user.

## 2. Authentication methods

Both methods are supported for the same internal user:

| Method | Required authentication |
| --- | --- |
| LifeLedger user | LifeLedger username, password, and TOTP authenticator |
| Windows user | Current Windows user, Windows Hello (PIN, biometrics, or supported passkey), and TOTP authenticator |

Target platforms are Windows 11 and Windows 10 version 22H2 or newer, using
local Windows accounts only. Microsoft Accounts, Entra ID, Active Directory,
domain accounts, and hybrid accounts are out of scope.
Windows Hello PIN, fingerprint and facial recognition are in scope; passkeys
are to use native Windows Hello providers. Availability, offline behavior,
and security properties of the actual provider, API and hardware combinations
must be verified; do not assume Windows Hello and a passkey are identical.
Microsoft documents [Windows WebAuthn APIs](https://learn.microsoft.com/en-us/windows/security/identity-protection/hello-for-business/webauthn-apis)
for Windows 10 and 11, with some features varying by Windows version; this
does not prove the selected LifeLedger integration meets the offline and
local-account requirements.
The Identity Service owns the internal user identity; a Windows user is an
alternative authenticator, not another LifeLedger identity.

Neither a Windows login alone nor Windows Hello alone is sufficient.
Password-only access is prohibited. TOTP remains mandatory in both methods.
Core authentication must work offline.

The LifeLedger password must contain at least 14 Unicode code points after
Unicode NFC normalization. Do not trim it. Client and API must apply the same
normalization and length semantics. This does not change backup passphrase
rules. Sprint 03 does not develop compatibility or migration for synthetic
accounts with shorter passwords: existing synthetic installations may be
discarded and initialized again when an incompatible change requires it.
Never silently delete data or represent that reset as a production migration.
The current working branch implements NFC normalization and 14-to-256
code-point validation in client and API. NFC is applied before password
hashing and key derivation; existing synthetic credentials created with an
incompatible representation may require an explicitly confirmed reset.
Backup passphrases have a separate, unified minimum of 14 characters for
Sprint 03, implemented in the current working branch. Incompatible synthetic
backups need not be migrated.
The owner's NFC and codepoint rule above applies to LifeLedger passwords; no
additional backup-passphrase normalization semantics are implied.

The Windows method binds the current Windows identity to the existing
LifeLedger User ID; it does not create another LifeLedger identity or rely on
a Microsoft Account. Windows Hello protects access on the local device; it
must not make the health data unrecoverable after loss or replacement of that
device. Windows Hello is only a local authenticator for the existing
LifeLedger User ID, never an independent identity.

## 3. Authentication-method change

Supported directions:

- LifeLedger user to Windows user
- Windows user to LifeLedger user

The user initiates a change from Settings → Authentication. The current method
must be re-authenticated. The new method is registered and tested against the
same LifeLedger User ID before activation. On successful registration and
verification, the new method is atomically saved and the old method revoked.
The current session is ended, the user is logged out, and the next login
accepts only the newly selected method. There is no health-data migration.
The ordered lifecycle is Register → Verify → Commit → Revoke → Logout.

If registration, new-method verification, or storage fails, the old method
remains active. Failure and interruption handling must not leave an unintended
combination of methods. The technical design must specify crash-safe commit,
native-registration cleanup, wrapper revocation, and session invalidation.

## 4. Recovery domains

### Authentication Recovery

- Ten recovery codes support access recovery after loss of a TOTP device.
- Store code verifiers as hashes, not plaintext. The technical design must
  specify generation, sufficient entropy, verification, and secure handling.
- Codes are single-use, revocable, rotatable, and auditable.
- Authentication recovery must not disable all security factors or permit
  access without proof of ownership.
- Recovery codes do not recover or decrypt health data.
- A recovery code permits only the designed TOTP-replacement recovery flow; it
  does not directly grant access to health data or unwrap the DEK.
- The implementation design must specify code format, hash construction,
  enrollment/replacement flow, ownership proof, and audit events.

### Data Recovery

- A Backup Recovery Secret supports encrypted-data recovery after device loss
  or application reinstallation.
- Both the existing Backup Passphrase and the Backup Recovery Secret may be
  used to decrypt backups. They are Data Recovery credentials, not
  Authentication Recovery credentials.
- The Backup Recovery Secret is never a login method and must never directly
  create a session, authenticate an identity, or grant application access.
- Recovery imports the backup, uses a Data Recovery credential to decrypt it,
  then requires new authentication credentials and TOTP enrollment bound to
  the recovered internal LifeLedger User ID; Windows Hello may be enrolled
  afterward. Only a subsequent normal login creates a session.
- Device-loss recovery depends on an intact, accessible backup and the
  corresponding recovery secret. Changes made after the last backup cannot
  be recovered from that backup; recovery from missing or corrupt backups is
  not guaranteed.
- Data recovery and Authentication Recovery are separate systems, credentials,
  procedures, and audit events. Neither secret may silently act as the other.
- Recovery must work without cloud services and must survive device/TPM loss.
- The Backup Passphrase remains supported; the Backup Recovery Secret is an
  additional recovery credential, not a replacement. Both must be capable of
  decrypting a backup without requiring the lost device key. The cryptographic
  envelope design must define how the backup supports both credentials.

## 5. Data Encryption Key

An installation creates one Data Encryption Key (DEK) for all protected
data, including the database, documents, attachments and backups. It must have
independent recovery after device loss and is protected through:

- password-derived protection;
- Backup Recovery Secret protection; and
- TPM / Windows Hello protection when available.

The Backup Passphrase also remains a valid way to decrypt backups. A successful
DEK unwrap is never proof of login or ownership of an authenticated session.
Windows Hello or one TPM must not be the only way to recover data. The
cryptographic envelope format, independent wrapper construction, wrapper
KDF/parameters, rotation, revocation, backup representation, and crash-safe
update behavior are implementation design tasks. The design must explain how
the native Windows Hello authenticator protects the wrapper: a signing
challenge alone does not establish a key-unwrapping primitive.

The Sprint 03 target is full at-rest encryption for all local data stores:
database, WAL, SHM, temporary files, backups and document storage. The existing
slice encrypts resource payloads but exposes SQLite schema and operational
metadata, and therefore does not meet that target. The chosen design must
cover these artifacts, journals, snapshots and interrupted writes, and
demonstrate that no sensitive plaintext is persisted, including by components
outside the application's direct file writes. In particular, verify how the
chosen SQLite encryption implementation handles SHM and temporary files;
do not assume that encryption of the main database automatically covers them.
The in-scope threat boundary is stolen backups, lost devices, other local
users, and offline access to storage media. Protection is not claimed against
Same-User-Isolation attacks, compromised processes of the same OS user, local
administrators, kernel drivers, memory dumps, or a fully compromised OS.
Document these exclusions and assess OS swap, crash dumps, installer and
platform-created artifacts against them. Any uncovered in-scope persistent
artifact is a gap, not a completed encryption claim.

Argon2id is required for password-based key derivation. AES-256-GCM is
required for health-data objects and backup objects. SQLite remains the local
reference database; its at-rest encryption may use an established method with
cryptographic integrity protection and is not required to use AES-256-GCM for
database pages. SQLite SEE is not approved for purchase. Open-source options,
including SQLCipher, must be evaluated before any purchase decision. The
selected database engine's algorithm, integrity properties, license,
Windows packaging, offline operation, key bootstrap, and treatment of DB,
WAL, SHM, temporary files and crash paths must be verified in Sprint 02.5.
Selecting an engine alone does not establish protection of every persistent
artifact.

## 6. Audit, sessions, and local operation

Required controls include MFA, TOTP, audit logging, session management,
re-authentication for security-setting changes, encrypted backups, Argon2id,
and AES-256-GCM. The local flow must work offline and through application and
system restarts. Security-sensitive authentication, method-change, recovery,
and key-management outcomes must be auditable without recording passwords,
TOTP values, recovery codes/secrets, DEKs, bearer tokens, or health content.

An audit-storage failure must not by itself block an otherwise successful
authentication. It must be reported as a security event without secrets or
health content, using a failure-reporting path that does not depend solely on
the failed audit store. This exception is limited to authentication audit
failure: failed factor verification, inability to securely persist replay
protection or credential state, and failed authorization are not bypassed.
Existing health-data mutation/audit transaction guarantees remain unchanged.
The technical design must specify event delivery, persistence and visibility,
including what happens when the fallback also fails; a failed event sink must
never be reported as a successfully recorded security event.

The current password/TOTP login and setup-confirmation paths isolate the audit
insert with a savepoint. If that insert fails but replay-state commit succeeds,
the session response includes `security_warning` and the desktop displays a
warning. A secret-free security event is attempted through the application
logger; it is not guaranteed to be durably stored, including when that sink
also fails. If replay-state persistence or the enclosing transaction fails,
no session is issued. This does not yet implement or cover Windows Hello,
authentication recovery, or authentication-method changes.

## 7. Acceptance scenarios

Use synthetic accounts and records only. At minimum verify:

- valid and invalid LifeLedger username/password/TOTP authentication;
- passwords shorter than 14 characters are rejected for new LifeLedger
  credentials; passwords meeting the minimum follow the applicable remaining
  password rules;
- invalid TOTP and password are denied without exposing which credential
  component was correct;
- recovery code after TOTP-device loss, including reuse/revocation behavior;
- ten generated recovery codes are hash-stored and single-use; rotation and
  revocation invalidate the intended codes without exposing them in logs;
- Windows current-user + Hello + TOTP success and negative cases; Windows
  login or Hello without TOTP is denied;
- both authentication-method changes, current-method re-authentication, same
  User ID/data preservation, old-method rejection, and interrupted change;
- data recovery after reinstall and onto a replacement device without the
  original TPM/Hello device, using each supported Data Recovery credential
  independently, followed by new credential/TOTP enrollment and normal login;
- 13-character backup passphrases are rejected and those meeting the
  14-character minimum follow the applicable remaining rules;
- encrypted and integrity-protected local database and sensitive side
  artifacts using the engine approved in Sprint 02.5; AES-256-GCM-encrypted
  data objects, backups and document objects, including crash/interruption
  scenarios;
- offline use and system/application restart;
- audit coverage, session invalidation, and no secret leakage in logs;
- a valid authentication succeeds when only audit storage fails and the
  failure is surfaced through the security-event path; failed factors and
  failure to persist required replay protection still prevent authentication;
- exercise failure of both audit and fallback-event stores, report the degraded
  state honestly, and do not claim that an event was recorded when it was not.

Tests must state that Same-User-Isolation is not assessed or claimed.

### Performance acceptance targets

- Cold start: ≤ 5 seconds.
- Login: ≤ 2 seconds.
- Authentication-method change: ≤ 10 seconds.
- Backup restore: ≤ 30 seconds with a synthetic test dataset.

Reference system: Windows 10 22H2 or newer / Windows 11, 16 GB RAM, 4 CPU
cores, SSD. Use the existing synthetic standard dataset and standard backup
fixture. Record exact system, dataset, timing boundaries, measurement method,
human Hello/TOTP interaction, and repeatability in the test evidence. The
numbers are targets, not measured results. Do not weaken Argon2id/MFA or omit
encryption to meet them.

## 8. Remaining technical design and evidence

The authentication and recovery product decisions are settled. Sprint 03
implementation remains blocked until Sprint 02.5 has aligned the
client-owned-storage architecture and produced the database, object-envelope,
key-bootstrap and migration contracts. The remaining items below are
engineering deliverables after that prerequisite; a conflict with the
requirements must be escalated rather than silently decided.

1. **Identity/API design:** Bind the existing single Owner to the stable
   internal ID and define the username field, uniqueness/normalization, API
   schemas, credential records, and audit/session behavior. Do not conflate
   display name, username, and internal identity.
2. **Windows factor proof:** Select and verify native APIs/providers that
   support local accounts, the listed Hello methods, passkeys, offline use,
   and Windows 10 22H2+/11. Bind the proof to the LifeLedger user and establish
   that the unlocked OS session alone has no LifeLedger authority.
3. **DEK wrapping:** Specify the concrete key hierarchy and wrappers for
   password, Backup Recovery Secret, Backup Passphrase, and TPM/Hello,
   including entropy/KDF parameters, key rotation, revocation, zeroization,
   backup representation, and what each successful operation proves.
4. **Database-at-rest design:** Use only the database engine and artifact
   handling approved in Sprint 02.5. Verify DB, WAL, SHM, journal, temp files,
   snapshots, metadata, crash recovery and relevant OS artifacts. Protect
   sensitive contents; any uncovered in-scope persistent artifact is a gap.
5. **Recovery implementation:** Specify recovery-code format, entropy, hash
   construction, one-time consumption, rotation, ownership proof and
   audit. Specify Backup Recovery Secret entropy, generation, offline
   presentation, rotation/revocation and backup envelope support. Enforce the
   recovery sequence without creating a session during DEK unwrap.
6. **Method-change transaction:** Implement re-authentication, new-method
   registration and test, atomic activation, old-method revocation, session
   invalidation, crash-safe rollback, native-registration cleanup, wrapper
   updates, and behavior when a newly selected method becomes unavailable.
7. **Version markers and reset:** Add `schema_version`, `identity_version`,
   `crypto_version`, and `backup_format_version`; do not implement
   production-data migrations. Incompatible synthetic installations may be
   discarded and initialized again, with no silent deletion.
8. **Password contract:** Implement identical Unicode NFC/no-trim/14-codepoint
   validation in client and API. No legacy path is required for synthetic
   accounts.
9. **Threat model and review:** Document the stated in-scope threats and
   exclusions. Security-sensitive changes require maintainer security review;
   independent review is a prerequisite before production/beta/public release.
   Record actual review evidence.
10. **Performance measurement:** Measure cold start, login, method change, and
    restore on the specified reference system with the standard synthetic
    dataset. Document exact timing boundaries, interactions, and repeatability.

## 9. Contract status

This specification captures the consolidated product-owner decisions dated
2026-12-02. Security, Backup/Restore, API, and First Offline Slice contracts
must be updated consistently for each affected work item. Technical designs
must be reviewed before implementation. Production-data migration and
health-data migration are not Sprint 03 work; incompatible synthetic data may
be discarded and recreated, with the four version markers prepared for future
migration support.
