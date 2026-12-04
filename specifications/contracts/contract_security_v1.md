# Security Contract

Version: 1.0

Status: Approved For First Offline Slice

Owner: Platform Core

Security Authority:

Identity & Consent
Capability Enforcement
Audit Service
VitaFabric

---

# Purpose

This contract defines the minimum security requirements
for LifeLedger.

The purpose is to ensure:

- Confidentiality
- Integrity
- Availability
- Auditability
- Recoverability

for all health data.

Security is not optional.

No component may bypass this contract.

Security requirements apply equally to:

- LifeLedger
- VitaFabric
- LifeWeaver
- Plugins
- Integrations
- Backup & Restore

The platform follows a Zero Trust model. 

---

# Security Principles

## Zero Trust

No component is automatically trusted.

Including:

```text
Applications
Plugins
Integrations
Users
Devices
AI Providers
```

Every operation requires verification.

---

## Local First

Security must work completely offline.

Never require:

```text
Cloud Login
Remote Validation
External Security Service
```

for core functionality. 

---

## Consent First

Health data access always requires:

```text
Identity
Consent
Capability
```

Order is mandatory.

---

## Least Privilege

Every actor receives:

```text
minimum required permissions
```

Only.

---

## Default Deny

Unknown access requests:

```text
DENIED
```

Unknown permissions:

```text
DENIED
```

Unknown plugins:

```text
DENIED
```

Unknown capabilities:

```text
DENIED
```

---

# Security Domains

The platform protects:

```text
Identity

Patient Data

Documents

Medication Data

Audit Data

Backups

Encryption Keys

Sessions

Plugin Runtime

AI Integrations
```

---

# Identity Security

Identity is platform-owned.

Must never be delegated to plugins.

Identity services include:

```text
Authentication

Session Management

Credential Management
```

Plugins may consume identity results.

Plugins may never own identity.



---

# Authentication Requirements

The First Offline Slice currently implements local Owner credentials. The
latest Sprint 03 owner clarification defines two local
authentication methods for the same LifeLedger User ID:

```text
LifeLedger username + password + TOTP
Current local Windows user + Windows Hello + TOTP
```

TOTP is mandatory for both methods. Windows login or Hello alone is
insufficient. TOTP and Hello verification cannot be bypassed.
The owner chooses an initial method and may add other simultaneously active
methods to the same ID. Authentication and registration work offline. Cloud
components, Microsoft Accounts, Google Accounts, and external identity
providers are outside Sprint 03 scope. Windows Hello is a local-device factor;
recovery must not depend exclusively on one device or TPM.

TOTP seeds, recovery-code verifiers and authenticator metadata are owned by
the Identity Service and stored separately from health data. The protected
identity state must be accessible before opening the health-data store. Login
order is password → TOTP → DEK → session for LifeLedger and Hello → Windows
wrapper → TOTP → DEK → session for Windows. These are target flows, not a
claim that the current implementation supports them.

The detailed product requirements are in
[`identity-authentication-sprint03.md`](../security/identity-authentication-sprint03.md).
The Windows protocol, DEK wrapping, recovery, and API schemas require a
reviewed implementation design before coding. Target platforms are Windows 11
and Windows 10 22H2 or newer, local Windows accounts only; Microsoft Accounts,
Entra ID, Active Directory, domain and hybrid accounts are excluded. Windows
Hello PIN, fingerprint and facial recognition are in scope; passkeys use
native Windows Hello providers subject to verified offline support and
compatible APIs. This scope decision does not assert that these methods are
implemented.

---

# Password Rules

Minimum Length

```text
14 characters
```

The Sprint 03 owner decision confirms this minimum for LifeLedger passwords.
Validation is Unicode NFC normalization, no trimming, and at least 14 Unicode
codepoints, applied identically by client and API. No migration or legacy
compatibility is developed for synthetic installations; incompatible test
data may be explicitly discarded and recreated. This password decision does
not define backup-passphrase normalization semantics. A separate Sprint 03
decision sets the backup-passphrase minimum to 14 characters.

Recommended

```text
20+ characters
```

---

Forbidden

```text
123456
password
qwertz
username
email
```

---

# Password Storage

Passwords must never be stored.

Only password hashes.

Required

```text
Argon2id
```

Forbidden

```text
MD5
SHA1
SHA256 alone
Plaintext
```



---

# Multi Factor Authentication

The LifeLedger password method requires TOTP. The Windows method requires a
bound local Windows account, Windows Hello and TOTP.
Enrolled factors must never be silently bypassed. A
reviewed Authentication Recovery flow may replace a lost TOTP factor only
after its specified ownership proof; it must not disable every factor or
recover/decrypt health data. Ten single-use recovery codes are stored as
hashes; they must be revocable, rotatable and auditable.

---

# Session Security

Every session requires:

```text
session_id
created_at
last_activity
user_id
```

---

Session invalidation required after:

```text
logout
password change
consent revocation
security incident
```

---

# Authorization Model

Authorization follows:

```text
Identity
↓
Consent
↓
Capability
↓
Resource Access
```

Bypassing any layer is prohibited. 

---

# Data Encryption

All health data must be encrypted at rest.

Required Algorithm

```text
AES-256-GCM
```

Required For

```text
Health-data objects
Backup objects
Synchronization objects
Files and documents
Exports
```

Sprint 03 requires full encryption at rest of local data stores, including the
database, WAL, SHM, temporary files, backups and document storage. The current
Slice encrypts resource payloads but leaves SQLite operational metadata
visible and does not meet the new target. The concrete implementation,
including journal, snapshots, OS-created artifacts, crash recovery and proof
that sensitive plaintext is not persisted, must be specified and verified.
Do not assume main-database encryption automatically covers WAL, SHM or
temporary files.

Health-data objects and backup objects MUST use AES-256-GCM with authenticated
integrity. This requirement applies to their encrypted object envelopes, not
to the underlying SQLite page cipher.
The owner explicitly confirmed on 2026-12-03 that AES-256-GCM remains
mandatory for document, backup and synchronization objects. Local SQLite page
encryption may use an established authenticated/integrity-protected method.

### Database encryption

The local reference database remains SQLite. Database at-rest encryption may
use an established method with cryptographic integrity protection; AES-256-GCM
is not mandatory for the SQLite page cipher. The selected engine and its
cryptographic design must be reviewed and verified, including correct
authentication of stored pages and failure on tampering or wrong keys.

SQLite SEE is not approved for purchase. The owner selected SQLCipher 4.17.0
Community Edition on 2026-12-03 for SQLite page encryption. Its Community
Edition license requires attribution and reproduction of its license terms.
This is an engine decision, not an implementation or release approval:
confidentiality, integrity, key handling, licensing, Windows packaging,
performance and recovery requirements remain acceptance gates. See the
[SQLite Database Encryption Gate](../storage/sqlite_database_encryption_gate_v1.md).

The implementation must account for the database, WAL, rollback journals,
SHM, temporary files, snapshots, crash recovery and OS-created artifacts.
Each artifact must either be encrypted/authenticated, kept in memory, or
demonstrably contain no sensitive content. Merely encrypting the main database
file is insufficient.

Data-object and backup-object envelopes continue to use AES-256-GCM even if
the database engine uses a different integrity-protected page-encryption
scheme. Database encryption must not weaken those object-level requirements.

Sprint 02.5 closes the database choice and object format through the
[SQLite Database Encryption Gate](../storage/sqlite_database_encryption_gate_v1.md)
and
[Client-Owned Encrypted Storage Contract](../storage/client_owned_encrypted_storage_v1.md).
SQLCipher 4.17.0 Community Edition is the approved Sprint-02.5 reference
engine; this does not imply product integration or release approval. The gate
remains open until Windows product integration, WAL/SHM/journal/temp/crash,
bootstrap, backup/restore, greater-than-4-GiB integrity and performance
evidence is complete. No SQLite SEE purchase is authorized.

Storage is an interchangeable infrastructure component and owns no health
semantics. VitaFabric retains FHIR, consent, provenance, validation and access
decisions. Storage receives encrypted objects and encrypted semantic metadata;
only the minimum opaque routing/version fields needed by the protocol may be
exposed, with each field justified and documented. No plaintext health
content, document title/name, patient/medication name or key material may be
exposed. The owner confirmed this limited metadata visibility on 2026-12-03;
the exact fields and retention remain implementation evidence to document.

---

# Key Management

Encryption keys must never be:

```text
Hardcoded
Stored in Source Code
Stored in Git
Stored in Logs
```

---

Encryption Keys

Managed by:

```text
Platform Core
```

Not by:

```text
Plugin
Integration
Storage Adapter
```

For Sprint 03 a single independently generated DEK protects all protected
data including backups, and must remain recoverable after loss/replacement of
the Windows device. Windows Hello neither generates the DEK nor is required
for recovery. An additional Windows-device wrapper may use WebAuthn PRF when
available or a separately protected local mechanism, such as a TPM-backed
wrapper. PRF is not mandatory. A non-PRF wrapper must not be described as
cryptographically Hello-gated without evidence; wrapper opening does not
replace Hello and TOTP verification.
The owner-approved model requires a password-derived wrapper when the
LifeLedger password method is registered, a Backup Recovery Secret wrapper,
and a local Windows wrapper when the Windows method is registered. A
successful unwrap is not proof of authentication. Windows Hello authenticates
the existing LifeLedger User ID and does not create another identity. Exact
wrapping, composition, rotation, and recovery procedures are not yet specified.
Authentication Recovery codes and the Backup Recovery Secret are separate
systems; neither may be silently substituted for the other.

Owner decision on 2026-12-03: an encrypted backup may contain a wrapped DEK
for the Backup Passphrase and a wrapped DEK for the Backup Recovery Secret.
It must not contain a plaintext DEK, password, Recovery Secret, TOTP secret or
Windows Hello secret. Wrapper construction, cryptographic binding, usage
limits, rotation and interruption-safe update behavior remain engineering
design and verification work.



---

# Backup Security

All backups:

```text
Encrypted
Integrity Protected
Versioned
```

Restore requires:

```text
Backup Passphrase or Backup Recovery Secret
Integrity Verification
```

The Sprint 03 Data Recovery flow adds a Backup Recovery Secret for recovery
after device loss or reinstallation. The existing Backup Passphrase remains
supported; both can decrypt backups. The Backup Recovery Secret is not an
Authentication Recovery code and must never establish an authenticated
session. After data decryption, new authentication credentials and TOTP are
registered, followed by a normal
login. Envelope and DEK-wrapper details
remain implementation design work.

---

# Audit Security

Every security-sensitive operation must be audited.

Sprint 03 exception for authentication availability: failure of the audit
store alone must not block an otherwise successful authentication. Such
failures must be surfaced as security events via a failure-reporting path
independent of the failed audit store. Do not claim successful recording if
that path also fails; define and test degraded reporting. This does not bypass
factor verification, secure persistence of replay/credential state, or
authorization, and does not change atomic audit requirements for health-data
mutations. Never include secrets or health data in fallback events.

Required Events

```text
LOGIN_SUCCESS
LOGIN_FAILURE
PASSWORD_CHANGE
CONSENT_GRANTED
CONSENT_REVOKED
BACKUP_CREATED
RESTORE_COMPLETED
```

Audit records must never contain:

```text
Passwords
Encryption Keys
Private Keys
Health Contents
```



---

# Plugin Security

Plugins are untrusted.

Mandatory Controls

```text
Sandbox
Isolation
Capabilities
Consent
Audit
```

---

Forbidden

```text
Direct Database Access
Direct Filesystem Access
Direct Network Access
Direct Key Access
```

Plugins may access health data only through VitaFabric. 

---

# Capability Enforcement

Capabilities are enforced by:

```text
Platform Host
```

Never by:

```text
Plugin Code
Frontend Code
Client Logic
```



---

# Consent Enforcement

Consent decisions are authoritative.

Lost consent means:

```text
Access Ends
```

Immediately for new requests.

No plugin may cache consent decisions indefinitely.

---

# Event Security

Events must never contain:

```text
Passwords
Secrets
Health Documents
Private Keys
Recovery Keys
```

Events contain only:

```text
Opaque IDs
Metadata
References
```



---

# AI Security

LifeWeaver is optional.

AI may access health information only through:

```text
Consent
Capability
VitaFabric
```

AI Providers must never receive:

```text
data without consent
```

AI functionality must never block the local core. 

---

# Security Logging

Required Severity Levels

```text
INFO
WARN
ERROR
SECURITY
CRITICAL
```

---

Forbidden

```text
Sensitive Data Logging
Password Logging
Token Logging
Key Logging
```

---

# Incident Response

Security events require:

```text
Detection
Audit
Notification
Containment
Recovery
```

Minimum incident categories

```text
Unauthorized Access
Corrupt Backup
Consent Violation
Capability Bypass
Plugin Escape Attempt
```

---

# Threat Model Categories

Minimum threats considered:

```text
Lost Device
Stolen Device
Malicious Plugin
Corrupt Backup
Privilege Escalation
Data Tampering
Replay Attack
Unauthorized Export
```

The review requires explicit threat modeling before production use. 

Sprint 03 protects against stolen backups, lost devices, other local users, and
offline access to storage media. It does not claim protection against
Same-User-Isolation attacks, compromised processes of the same OS user, local
administrators, kernel drivers, memory dumps, or a fully compromised OS.
These boundaries and residual risks must be documented and tested where
applicable.

---

# Synthetic Test Data Requirement

Security testing must use:

```text
Synthetic Patients
Synthetic Documents
Synthetic Medications
```

No real health data.

---

# Security Tests

Required Unit Tests

```text
Password Hashing

Consent Enforcement

Capability Enforcement

Encryption
```

---

Required Integration Tests

```text
Backup Encryption

Restore Validation

Permission Revocation

Session Invalidation
```

---

Required Negative Tests

```text
Missing Consent

Missing Capability

Corrupt Backup

Tampered Data

Tampered Hash

Plugin Database Access Attempt

Unauthorized API Access
```

---

# Compliance Gates

Before real health data:

```text
Threat Model Completed

Security Review Completed

Backup/Restore Verified

Audit Verified

Consent Verified

Capability Verified
```

The implementation review explicitly requires these gates before moving beyond synthetic data. 

---

# Forbidden

Forbidden

```text
Plaintext Health Data

Plaintext Backups

Hardcoded Secrets

Hardcoded Keys

Consent Bypass

Capability Bypass

Direct Plugin Database Access

Mandatory Cloud Dependency

Telemetry Without Consent
```

---

# Definition Of Done

Security implementation is compliant when:

- AES-256-GCM works
- Argon2id works
- Consent enforcement works
- Capability enforcement works
- Audit enforcement works
- Backup encryption works
- Restore validation works
- Plugin isolation works
- Negative tests pass
- Threat model documented
- Security review completed
