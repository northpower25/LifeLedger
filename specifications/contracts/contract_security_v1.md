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
Sprint 03 product-owner decision dated 2026-12-02 adds two required local
authentication methods for the same LifeLedger User ID:

```text
LifeLedger username + password + TOTP
Current Windows user + Windows Hello + TOTP
```

TOTP is mandatory for both methods. Neither Windows login nor Windows Hello
alone is sufficient. Authentication and method changes work offline. Cloud
components, Microsoft Accounts, Google Accounts, and external identity
providers are outside Sprint 03 scope. Windows Hello is a local-device factor;
recovery must not depend exclusively on one device or TPM.

The detailed product requirements are in
[`identity-authentication-sprint03.md`](../security/identity-authentication-sprint03.md).
The Windows protocol, DEK wrapping, recovery, and API schemas require a
reviewed technical specification before implementation. Target platforms are
Windows 11 and Windows 10 22H2 or newer. Windows Hello PIN, fingerprint and
facial recognition are in scope; passkeys use native Windows Hello providers
subject to verified offline support and compatible APIs. This scope decision
does not assert that these methods are implemented.

---

# Password Rules

Minimum Length

```text
14 characters
```

The Sprint 03 owner decision confirms this minimum for LifeLedger passwords.
The current First Offline Slice accepts 12 characters; handling existing
synthetic accounts and password-length measurement requires a transition
specification. This password decision does not change backup-passphrase rules.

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

MFA is mandatory in the Sprint 03 authentication workflows, not merely an
architectural capability. TOTP is required for both normal login methods. A
reviewed Authentication Recovery flow may replace a lost TOTP factor only
after its specified ownership proof; it must not disable every factor or
recover/decrypt health data.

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
Database
Backups
Files
Documents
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

For Sprint 03 the DEK must remain recoverable after loss/replacement of the
Windows device. The owner-approved product model requires password-derived,
Backup Recovery Secret, and optional TPM/Windows Hello protection. Exact
wrapping, composition, rotation, and recovery procedures are not yet
specified. Authentication Recovery codes and the Backup Recovery Secret are
separate systems; neither may be silently substituted for the other.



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
Passphrase
Integrity Verification
```

The Sprint 03 Data Recovery flow adds a Backup Recovery Secret for recovery
after device loss or reinstallation. Its relationship to the existing backup
passphrase and the backup envelope/DEK wrappers must be defined in the
reviewed Backup & Restore contract before implementation. This secret is not
an Authentication Recovery code.

---

# Audit Security

Every security-sensitive operation must be audited.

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
