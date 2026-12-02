# Sprint 03 Identity & Authentication Requirements

Version: 0.2

Status: Product-owner decisions recorded; technical details and contract
alignment remain to be completed for each affected implementation work item.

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
- Same-OS-user process isolation is explicitly out of scope. Do not claim
  protection against a fully compromised process running as the same
  operating-system user.

## 2. Authentication methods

Both methods are supported for the same internal user:

| Method | Required authentication |
| --- | --- |
| LifeLedger user | LifeLedger username, password, and TOTP authenticator |
| Windows user | Current Windows user, Windows Hello (PIN, biometrics, or supported passkey), and TOTP authenticator |

Target platforms are Windows 11 and Windows 10 version 22H2 or newer.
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

The LifeLedger password has a minimum length of 14 characters. This decision
does not change the separate backup passphrase rules. The current slice
accepts 12-character passwords; implementation now rejects shorter passwords
at the API boundary. Existing synthetic installations with shorter credentials
must not be silently erased or migrated. The project owner permits discarding
synthetic test data only after explicit confirmation; until a reset flow is
provided, operators may use a new synthetic test profile or manually reset
only a confirmed synthetic test installation. Backup passphrase behavior
remains separate from the LifeLedger-password minimum; the current Slice
accepts 12 characters while the generic Backup & Restore contract states 14.
Sprint 03 preserves the current Slice behavior and does not resolve that
separate contract discrepancy.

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

Registration followed by saving the new active method must be atomic from the
user's perspective. If registration or storage fails, the old method remains
active. On successful commit, the old session ends, logout follows, and only
the new method may authenticate. Failure and interruption handling must not
leave an unintended combination of methods; crash-safe commit, rollback of
native registration and cross-process session behavior need technical design.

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
- Device-loss recovery depends on an intact, accessible backup and the
  corresponding recovery secret. Changes made after the last backup cannot
  be recovered from that backup; recovery from missing or corrupt backups is
  not guaranteed.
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

The Sprint 03 target is full at-rest encryption for all local data stores:
database, WAL, SHM, temporary files, backups and document storage. The existing
slice encrypts resource payloads but exposes SQLite schema and operational
metadata, and therefore does not meet that target. The chosen design must
cover these artifacts, journals, snapshots and interrupted writes, and
demonstrate that no sensitive plaintext is persisted, including by components
outside the application's direct file writes. In particular, verify how the
chosen SQLite encryption implementation handles SHM and temporary files;
do not assume that encryption of the main database automatically covers them.
OS swap, crash dumps, installer and platform-created artifacts need an explicit
threat/boundary assessment. Any uncovered persistent artifact is a gap, not a
completed encryption claim.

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
- passwords shorter than 14 characters are rejected for new LifeLedger
  credentials; passwords meeting the minimum follow the applicable remaining
  password rules;
- invalid TOTP and password are denied without exposing which credential
  component was correct;
- recovery code after TOTP-device loss, including reuse/revocation behavior;
- Windows current-user + Hello + TOTP success and negative cases; Windows
  login or Hello without TOTP is denied;
- both authentication-method changes, current-method re-authentication, same
  User ID/data preservation, old-method rejection, and interrupted change;
- data recovery after reinstall and onto a replacement device without the
  original TPM/Hello device, using only the defined Data Recovery procedure;
- encrypted local database, WAL, SHM, temporary files, backups and document
  storage at rest, including crash/interruption scenarios;
- offline use and system/application restart;
- audit coverage, session invalidation, and no secret leakage in logs.

Tests must state that Same-User-Isolation is not assessed or claimed.

### Performance acceptance targets

- Cold start: ≤ 5 seconds.
- Login: ≤ 2 seconds.
- Backup restore: ≤ 30 seconds with a synthetic test dataset.

The test hardware, dataset size/content, timing start/end points, measurement
method, treatment of human Windows Hello/TOTP interaction, and repeatability
must be documented before acceptance. The numbers are targets, not measured
results. Do not silently reinterpret the limits or weaken Argon2id/MFA to
meet them.

## 8. Remaining technical design and evidence

The product decisions above permit the start of 03A preparation and
contract-compatible work. The following details are technical work items,
not a blanket block on the whole sprint. Affected implementation must not
proceed until its relevant design and contracts are resolved; an actual
product tradeoff must be escalated rather than silently decided.

1. **Identity model and username:** Bind the existing single local Owner/User
   to one stable internal ID. Define username normalization/case rules,
   authentication-method binding, and recovery/change behavior. The current
   slice exposes `display_name`, not a login username.
2. **Factor composition:** How Windows identity, Hello cryptographic proof,
   and TOTP are verified and bound together. Specify supported Windows
   local account types, native provider/API capabilities, PIN/biometric/passkey
   semantics, offline behavior, and confirmation that an unlocked OS session
   alone has no LifeLedger access authority. Verify the supported Windows
   versions and hardware in the decided platform matrix.
3. **DEK wrapping:** Specify exact key hierarchy and wrappers for password,
   recovery secret, and TPM/Hello, including entropy/KDF parameters, key
   rotation, revocation, zeroization, and what each successful login proves.
4. **Database-at-rest design:** Implement the decided full-encryption target
   without silently narrowing it; identify and verify DB, WAL, SHM, journal,
   temp files, snapshots, metadata, crash recovery and relevant OS artifacts.
   Reconcile the current slice contract before coding; an infeasible boundary
   requires explicit product escalation.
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
7. **Method-change transaction:** Implement the decided re-authentication,
   new-method registration and atomic rollback requirements; specify new-method
   proof, native-registration cleanup on interruption, session
   invalidation, old-wrapper removal, and behavior if the new method becomes
   unavailable mid-change.
8. **Password compatibility:** The 14-character minimum is implemented for
   API input validation. Define length semantics (including Unicode) and
   provide a safe explicit handling path for existing 12–13 character
   synthetic accounts before claiming a complete account transition. Do not
   alter the separate backup-passphrase rule without a decision.
9. **Threat model and review:** Define the protected attacker/platform boundary
   beyond the explicit Same-User-Isolation exclusion. The product decision
   does not require an independent security reviewer for synthetic Sprint 03
   work; independent review remains a prerequisite for production/beta/public
   release. Repository governance still requires security-sensitive changes
   to receive a security review by the applicable maintainer; if no specialist
   is assigned, repository maintainers provide interim review. Record the
   actual review and evidence, not an assumed approval.
10. **Performance measurement:** Apply the decided cold-start, login and
    restore targets above. Define and document hardware, dataset and timing
    methodology; report measurements. Whole-database encryption, repeated key
    derivation and Windows Hello prompts may affect responsiveness, memory,
    import time and restore time.

## 9. Contract status

This specification captures the product-owner decisions dated 2026-12-02.
The Security, Backup/Restore, API, and First Offline Slice contracts must be
kept consistent and reviewed for each affected work item. Technical choices
require an appropriate design and reviewed transition plan for authentication
credentials and DEK wrappers. Database-format migration and health-data
migration from earlier product versions are not part of Sprint 03; whether
existing synthetic data are reset or retained for the new encrypted storage
must still be handled explicitly.
