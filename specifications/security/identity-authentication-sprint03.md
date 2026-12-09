# Sprint 03 Identity & Authentication Requirements

Version: 0.7

Status (2026-12-09): bounded local Sprint 03 Identity/MFA and Backup
implementation is conditionally accepted for synthetic data. Windows 11
hardware testing reported successful completion of 2FA/3FA, TOTP/Passkey
credential backup and restoration, removal without identity-store loss and
normal reauthentication. Windows CI run
[48374820501](https://github.com/northpower25/LifeLedger/actions/runs/48374820501)
successfully built the sidecar/installers and passed backend, frontend, TLS,
MSI startup/shutdown and large-database smoke checks at commit
`aee3e673c781ea992006f8e838dc0cd3089ee524`. Its unsigned
[`LifeLedger-windows-internal-test`](https://github.com/northpower25/LifeLedger/actions/runs/48374820501/artifacts/16323252963)
artifact is for synthetic data only. The Sprint 03 local functional closure
does not waive the remaining security/release gates: Recovery Codes, a
separate Backup Recovery Secret, complete version/migration markers,
reference-hardware performance, full persistent-artifact and crash evidence,
and maintainer plus independent security review.

The latest owner clarification supersedes earlier conflicting decisions.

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
- The owner chooses an initial method and may subsequently add other methods.
  Multiple methods can remain active on the same identity; the new owner
  decision supersedes the earlier requirement to revoke the old method when
  adding a new one.
- Switching authentication method is an authentication migration only; it
  does not migrate health data, database formats, or product versions.
- No migration or legacy compatibility path is developed for synthetic
  installations during Sprint 03. An incompatible test installation or
  backup may be explicitly discarded and initialized again.
- Explicit version markers named `schema_version`, `identity_version`,
  `crypto_version`, and `backup_format_version` are written to the client
  state and validated on reads. They are groundwork for future production
  migrations; no production migration path is implemented.
- Same-OS-user process isolation is explicitly out of scope. Do not claim
  protection against a fully compromised process running as the same
  operating-system user.

## 2. Authentication methods

The Windows test client supports selecting TOTP, passkey, passkey OR TOTP, or
passkey AND TOTP during owner setup. The OR policy requires the chosen primary
login method plus exactly one selectable second factor. The AND policy requires
both MFA methods. The choice is fixed for the identity's lifetime in the test
slice. Registration and login use short-lived, single-use
WebAuthn challenges verified in the backend and invoke the native Windows
WebAuthn APIs with `localhost` / `https://localhost`. Device-bound and
synchronized passkeys are accepted. The UI warns that synchronized providers
may require connectivity and that a passkey protected by the same Windows
Hello gesture as the primary Windows login is not an independent factor.
Interactive verification on one Windows 11 hardware path was reported
successful on 2026-12-09; broader provider-, device- and offline-matrix
verification remains open.
The desired backup design keeps the backup passphrase independent, stores the
selected MFA policy and authenticator metadata in the authenticated backup,
and restores the same policy; obsolete test backups need not be supported.
Both backup formats now include encrypted portable identity state when an
identity store is present. Empty-database recovery stages and restores that
state with the database; an interrupted recovery rolls both back. Passkey
backups carry an encrypted database policy marker that prevents a missing
identity store from falling back to TOTP. Restore into an existing identity
requires matching owner, data key and authenticator metadata, and merges replay
counters without reducing them. Backups created with the current implementation
also contain the DPAPI-protected Windows Hello wrapper. It is usable only when restored under
the same Windows user account; otherwise status and login discard that binding
and require password/recovery-secret login followed by new Windows-Hello
registration. The native Passport key itself is never copied by LifeLedger.
Older backups without identity state still use the legacy TOTP fallback.
On a recovery-only owner without an additional local password, creating a backup
requires explicit confirmation that the current Recovery Secret remains
available. This is enforced by the API as well as the UI.
Passkey setup, password login, Windows-Hello login, Windows-Hello registration,
adding a local password, and backup overwrite/restore reauthentication enforce
the selected policy. A passkey policy never falls back to TOTP. Device
re-enrollment after recovery of a Windows Hello binding is not automatic and
must be tested separately.
Identity Store version 3 retains separately labelled Passkey and TOTP
credentials with independent IDs and replay counters. For `OR` policies either
registered factor can be selected. `AND` policies require one of each.
Authenticated management requires a fresh primary-login proof and the configured
2FA/3FA before adding or removing a credential. The server rejects removal of
the final factor needed to satisfy the policy. Successful management and
password rotation invalidate the active session.

Additional credential dialogs can also reconnect an existing factor. A TOTP
restore uses the previously displayed base32 recovery secret and verifies a
fresh code before storing it again. A Passkey recovery key is an
owner-bound portable blob containing only the public credential verification
record and label. Reconnecting it requires a fresh assertion
from the still-available provider key plus the currently configured
reauthentication factors. It cannot recreate a lost hardware-bound private
Passkey. A newly added or reconnected Passkey returns a recovery key for
secure offline storage, and an existing Passkey exposes its key only after
fresh 2FA/3FA reauthentication. During a completely fresh owner setup the
same TOTP secret and Passkey recovery key can be selected, so recovery does not
require a prior local Identity Store.

Password rotation replaces only the password-derived DEK wrapper and, for a
normal LifeLedger password account, the password hash and owner wrapper in the
encrypted database. The DEK, health data, Recovery Secret, Passkeys and TOTP
credentials are unchanged. Bootstrap publication is rolled back if database
commit fails. A password change is never accepted from a session without the
fresh configured reauthentication.
Backup file creation is completed only after the desktop receives a verified
open/decrypt result and digest from the local API. Backup deletion is an
authenticated operation: the backend accepts only a currently recorded path,
reauthenticates the configured primary and 2FA/3FA policy, stages the file
rename, commits the audit event, and then permanently removes the staged file.
After recovery, only backups in the source directory that open with the entered
passphrase, match the Owner and DEK, and pass schema validation are added to the
restored backup history.

All current authenticated restore and replacement endpoints require the
session's primary login method (password/recovery secret or Windows Hello)
and fresh TOTP before overwriting data. The Hello restore challenge is
purpose- and session-bound and is consumed once. When an identity store exists,
TOTP replay state is checked and consumed there before the overwrite. Passkey
policy uses a fresh native assertion, and combined policy additionally consumes
fresh TOTP. A failed operation after TOTP consumption may require
waiting for a new code. Legacy accounts without an identity store still use
the database TOTP replay state.
Synchronised providers can be unavailable offline, and signature counters
that fail to increase are currently rejected when either counter is nonzero.

Both methods are supported for the same internal user:

| Method | Required authentication |
| --- | --- |
| LifeLedger user | LifeLedger username, password, and selected TOTP/passkey policy |
| Windows user | Current local Windows user, Windows Hello, and selected TOTP/passkey policy |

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

Windows login or Windows Hello alone is insufficient. TOTP must be verified
and replay-protected for both methods. This supersedes the earlier optional
Windows TOTP decision. Password-only LifeLedger access remains prohibited.
Core authentication must work offline.

The Identity Service stores TOTP seeds, recovery-code verifiers and
authenticator metadata separately from VitaFabric health data, protected by
DPAPI, TPM or an equivalent local mechanism. TOTP verification and its replay
state must be available without opening the health-data store. The test-client
implementation stores the TOTP seed and shared replay state in a separate
DPAPI-protected Identity Store. Owner confirmation initializes it, and both
password and Windows login verify and consume codes through it. Legacy
synthetic accounts without the store retain a password-login fallback to the
database replay state; recovery and replacement synchronization remain outside
the test-client milestone.

The target sequence is:

- LifeLedger: verify password → verify TOTP → open DEK → issue session.
- Windows: verify Hello → open the Windows wrapper → verify TOTP → open DEK →
  issue session.

For the Windows sequence, the Windows wrapper can protect an independent
key-encryption key; only after TOTP is verified does that key open the DEK
envelope. A key becoming available is not itself authentication. Failure to
persist TOTP replay state prevents a session. Neither the identity store nor
its rollback or restoration may silently re-enable a consumed TOTP code.

The LifeLedger password must contain at least 14 Unicode code points after
Unicode NFC normalization. Do not trim it. Client and API must apply the same
normalization and length semantics. This does not change backup passphrase
rules. Beim Neuanlegen (Owner-Setup, Backup-Erstellung) gilt zusätzlich eine
Komplexitätsregel für Passwort und Backup-Passphrase: mindestens drei von vier
Zeichenklassen (Klein-, Großbuchstaben, Ziffern, Sonderzeichen), mindestens
sechs verschiedene Zeichen, keine Folgen von sechs aufeinanderfolgenden Ziffern/Buchstaben
(z. B. `123456`, `abcdef`). Anmeldung und Restore prüfen nur die Länge, damit
bestehende Geheimnisse nutzbar bleiben. Sprint 03 does not develop compatibility or migration for synthetic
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

## 3. Adding authentication methods

Supported directions:

- LifeLedger user to Windows user
- Windows user to LifeLedger user

The user chooses the initial method during setup. After login, Settings →
Authentication allows adding a method to the same LifeLedger User ID. The
current method must be re-authenticated. Register and test the new method
before its atomic activation; the previously active method remains active.
Each method that can be used to log in must provide a protected way to open
the same DEK, without treating DEK unwrapping alone as authentication.
There is no health-data migration.

**Synthetic test client status:** A Windows-first setup currently creates an
Owner with a generated Recovery-Secret wrapper and TOTP, then explicitly asks
the user to register Windows Hello with a fresh TOTP code. It does not claim
Hello registration until the identity store confirms it. If registration is
interrupted, the Recovery-Secret and TOTP can currently open a test session so
registration can be resumed. This temporary login fallback is not the Backup
Recovery Secret workflow specified below and is not production recovery.
For Windows-first Owners with a known recovery wrapper, a separate LifeLedger
password can be added after a fresh Windows Hello proof and TOTP. It wraps the
same DEK and leaves the recovery wrapper and Windows binding unchanged.
The existing, reauthenticated session remains active; this client supports
only one active session. New backups contain the extra encrypted wrapper;
restoring an older backup restores only credentials present in that snapshot.
Older bootstrap records and restored backups may lack credential-type metadata;
the client labels the fallback “password or recovery secret” rather than
guessing the type.

If registration, new-method verification, or storage fails, the existing
methods remain active and no unverified method may become usable. The
technical design must specify crash-safe commit, native-registration cleanup,
wrapper management, re-authentication and session invalidation. Do not revoke
an existing method merely because another one was added.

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
  then requires new authentication credentials bound to the recovered
  internal LifeLedger User ID, including TOTP enrollment. Only a subsequent
  normal login creates a session.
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

An installation generates one random Data Encryption Key (DEK) independently
of all authentication methods for all protected data, including the database,
documents, attachments and backups. Windows Hello does not generate the DEK
and is never a prerequisite for its recovery. The DEK must have independent
recovery after device loss and is protected through:

- password-derived protection;
- Backup Recovery Secret protection; and
- an additional Windows-device wrapper when the Windows method is registered.

The Backup Passphrase also remains a valid way to decrypt backups. A successful
DEK unwrap is never proof of login or ownership of an authenticated session.
Windows Hello or one TPM must not be the only way to recover data. The
cryptographic envelope format, independent wrapper construction, wrapper
KDF/parameters, rotation, revocation, backup representation, and crash-safe
update behavior are implementation design tasks. An available WebAuthn PRF
may protect the additional wrapper, but PRF is not required: a separately
protected local wrapper, for example TPM-backed, is an allowed alternative.
The design must identify and verify the actual wrapper's protection and its
threat boundary; do not describe an independently opened wrapper as
cryptographically Hello-gated. A Hello signature alone does not unwrap the DEK.

Authentication and key opening are separate operations. The trusted local
authentication path must verify the bound local Windows identity and an
authenticator proof, require and replay-protect TOTP, and persist required
state before issuing any session. Unwrapping the DEK or a UI-reported success
alone is never sufficient. Bind the registered authenticator, wrapper and
challenge to the same LifeLedger user; reject stale, substituted or replayed
proofs. The wrapper must protect against the documented offline and
other-user threats; explicitly document what it does not protect against.
No fallback may silently bypass an unavailable wrapper or factor.

### Windows integration boundary

The native host and local Identity Service must agree on a versioned protocol
before an implementation is enabled:

- Register a native authenticator for the verified local Windows account and
  bind its public verification material, account SID, wrapper and unique
  credential identifier to the existing LifeLedger User ID. Reject non-local
  accounts and verify the binding on each login.
- For each attempt, create an unpredictable, short-lived, single-use
  challenge bound to that user, credential and operation. Verify the
  registered authenticator's proof in the trusted service; a frontend-supplied
  boolean or a successful OS login is not a proof. Provider cancellation,
  failure, missing capability or a repeated challenge must fail closed.
- Independently open the registered, locally protected Windows wrapper using the
  native provider. A wrapper not cryptographically gated by Hello may be
  opened independently by the same OS user; this is a different security
  property than a Hello-protected wrapper and must be documented. Verify
  integrity and owner binding before use.
- Verify TOTP from the separate identity store and persist its replay state
  before opening the DEK envelope and issuing a session.
  Neither the proof nor a successful unwrap alone authorizes health-data
  access. Do not expose the unwrapped DEK to the webview or logs.
- Register, test and atomically activate a new binding without removing
  existing methods; failures leave the previous bindings usable. Setup,
  recovery and interrupted operations must not silently destroy data.
- Select and test the actual provider, its local-account behavior, offline
  availability and device-bound security on Windows 10 22H2+ and Windows 11.
  PRF absence alone does not reject the Windows method, but a provider's
  advertised capabilities alone are not proof that it meets these invariants.

The Sprint 03 target is full at-rest encryption for all local data stores:
database, WAL, SHM, temporary files, backups and document storage. The current
slice uses SQLCipher for the database and encrypts resource payloads; the
complete Windows-side artifact coverage has not yet been demonstrated. The
design must cover these artifacts, journals, snapshots and interrupted writes, and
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

Required controls include the factors specified for each login method, audit
logging, session management, re-authentication for security-setting changes,
encrypted backups, Argon2id, and AES-256-GCM. The local flow must work offline
and through application and system restarts. Security-sensitive authentication, method-change, recovery,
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

The password/TOTP setup-confirmation and login paths isolate the audit insert
with a savepoint. If that insert fails but replay-state commit succeeds, the
session response includes `security_warning` and the desktop displays a
warning. A secret-free security event is attempted through the application
logger; it is not guaranteed to be durably stored, including when that sink
also fails. The Windows test-client route uses the same audit reporting after
the Hello proof, TOTP replay check, wrapper opening, and database integrity
check. If a required replay-state write or enclosing transaction fails, no
session is issued. Recovery and complete credential migration remain
unimplemented.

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
- Windows current-user + Hello + TOTP, including rejection of missing or wrong
  TOTP, missing or invalid Hello proof, and a different Windows user;
- independently generated DEK, PRF and supported non-PRF wrapper paths where
  available, wrapper tampering and missing-device cases; neither successful
  unwrap nor Hello proof alone creates a session;
- both initial setup choices and both directions of adding a method, current-
  method re-authentication, same User ID/data preservation, successful login
  using each registered method, and interrupted registration;
- data recovery after reinstall and onto a replacement device without the
  original TPM/Hello device, using each supported Data Recovery credential
  independently, followed by new credential and TOTP enrollment and normal
  login;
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

Sprint 02.5 was conditionally closed; its outstanding engineering and
security gates still apply. The owner decision requires Windows TOTP and
allows non-PRF local wrappers. The bounded client path is implemented as
described below; full-sprint evidence and Windows hardware verification remain
outstanding. A conflict with requirements must be escalated rather than
silently decided.

1. **Identity/API design:** The current client binds the single Owner ID to
   the DPAPI-protected Identity Store and exposes Windows enrollment/login
   challenges. Username support, recovery, backup/reset synchronization, and
   complete interrupted-transaction handling remain open. Do not conflate
   display name, username, and internal identity.
2. **Windows factor proof:** The test client uses the Microsoft Passport Key
   Storage Provider with a 2048-bit RSA challenge signature and high-
   protection UI policy. The core PIN/biometric flow was manually verified on
   Windows 11. Continue verification on supported Windows 10 22H2+/11 devices,
   other Hello methods and offline/provider variants. Broader availability and
   provider compatibility remain open. This does not claim
   protection from a compromised process running as the same Windows user.
3. **DEK wrapping:** Specify the concrete key hierarchy and wrappers for
   password, Backup Recovery Secret, Backup Passphrase, and TPM/Hello,
   including entropy/KDF parameters, key rotation, revocation, zeroization,
   backup representation, and what each successful operation proves. A
   non-PRF wrapper is allowed; its presence does not itself prove Hello.
4. **Database-at-rest design:** Use only the database engine and artifact
   handling approved in Sprint 02.5. Verify DB, WAL, SHM, journal, temp files,
   snapshots, metadata, crash recovery and relevant OS artifacts. Protect
   sensitive contents; any uncovered in-scope persistent artifact is a gap.
5. **Recovery implementation:** Specify recovery-code format, entropy, hash
   construction, one-time consumption, rotation, ownership proof and
   audit. Specify Backup Recovery Secret entropy, generation, offline
   presentation, rotation/revocation and backup envelope support. Enforce the
   recovery sequence without creating a session during DEK unwrap.
6. **Method registration transaction:** The test client requires an existing
   session and a TOTP confirmation, verifies a native Hello signature before
   atomically storing the binding, and keeps password login active. Full
   re-authentication policy, crash-safe rollback across native key creation,
   native-registration cleanup, method revocation, and unavailable-device
   recovery remain open.
7. **Version markers and reset:** The implementation writes
   `schema_version`, `identity_version`, `crypto_version`, and
   `backup_format_version` and fails closed on unknown values. Define the later
   production migration rollout separately; do not implement production-data
   migrations in Sprint 03. Incompatible synthetic installations may be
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
