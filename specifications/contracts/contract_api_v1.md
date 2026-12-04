# API Contract

Version: 1.0

Status: Approved For First Offline Slice

Owner: Platform Core

Contributors:

- VitaFabric
- Identity & Consent
- LifeLedger Client Team

---

# Purpose

This contract defines:

- API architecture
- endpoint structure
- authentication model
- authorization requirements
- request/response formats
- error handling
- versioning strategy
- compatibility requirements

The API exists to provide a stable interface between:

```text
Desktop Client
Mobile Client
Web Client
Plugins
Integrations
VitaFabric
LifeWeaver
```

The API Contract is authoritative.

Implementations must conform.

---

# Design Principles

## Contract First

Contracts are authoritative.

Implementation follows contract.

Never the reverse.

---

## API Stability

Stable interfaces have higher priority than feature velocity.

Breaking changes require:

```text
new version
migration strategy
release note
```

---

## Local First

All mandatory APIs must function locally.

No cloud dependency allowed.

---

## FHIR First

Health resources exposed by APIs must map to:

```text
FHIR R4
```

through VitaFabric. 

---

## Zero Trust

Every API call requires verification.

---

# Architecture

Client

```text
Desktop
Mobile
Web
Plugin
```

↓

API Layer

↓

Identity

↓

Consent

↓

Capability

↓

VitaFabric

↓

Storage

This path is mandatory. 

---

# API Versioning

Current Version

```text
/api/v1
```

Required.

All endpoints must be versioned.

---

# URL Structure

Pattern

```text
/api/v1/{resource}
```

Examples

```text
/api/v1/patients

/api/v1/documents

/api/v1/medications
```

---

# Content Types

Allowed

```text
application/json
```

Document downloads

```text
application/pdf
image/png
image/jpeg
```

---

# Standard Response Envelope

Success

```json
{
  "success": true,
  "data": {},
  "metadata": {},
  "timestamp": ""
}
```

---

Error

```json
{
  "success": false,
  "error": {
    "code": "",
    "message": ""
  },
  "timestamp": ""
}
```

---

# Authentication API

## Login

```http
POST /api/v1/auth/login
```

Request

```json
{
  "username": "",
  "password": "",
  "totp_code": ""
}
```

Response

```json
{
  "session_id": ""
}
```

This example documents only the LifeLedger username/password login shape; it
does not specify the Sprint 03 Windows Hello flow, authentication-method
registration/change, recovery codes, or Backup Recovery Secret. The
`totp_code` field records the owner-decided required factor, but this request
is not yet the versioned Sprint 03 API schema. Before implementing either
method, update and version the API schemas, routes, errors, audit behavior,
and session invalidation rules against
[`identity-authentication-sprint03.md`](../security/identity-authentication-sprint03.md).
The owner selects an initial method and may add other methods to the same
identity. Adding requires re-authentication, registration, testing and atomic
activation. Existing methods remain active on success or failure; no
unverified method becomes active. Both Windows Hello with the bound local
Windows user and the LifeLedger password method require TOTP. API
request/response shapes, crash-safe rollback and
native-provider cleanup are implementation design tasks.

TOTP seeds and replay state belong to a protected Identity Store separate from
the health-data database. TOTP must be verified before opening the health
DEK. The Windows flow opens its local wrapper after Hello and before TOTP;
the wrapper may protect a separate key-encryption key rather than the DEK
directly. A session requires all configured factor checks, replay persistence,
and successful DEK opening. These flows are not yet exposed by the current API.

Sprint 03 supports only local Windows accounts on Windows 10 22H2+ and
Windows 11; Microsoft Accounts, Entra ID, Active Directory, domain and hybrid
accounts are excluded. LifeLedger password validation is Unicode NFC, no
trimming, minimum 14 Unicode codepoints, identically enforced by client and
API. Backup passphrase rules remain separate.

The Backup Passphrase minimum is separately set to 14 characters and is
implemented in the current Sprint 03 working branch.
The authentication audit-store failure policy in the
[Sprint 03 specification](../security/identity-authentication-sprint03.md)
requires successful authentication not to be blocked solely by audit failure,
but requires a separate security-event report; factor and authorization checks
and replay protection remain mandatory.

Ten Recovery Codes are single-use, hash-stored, revocable and rotatable
Authentication Recovery credentials. They permit only the TOTP-replacement
recovery flow and do not directly grant health-data access or unwrap the DEK.
The Backup Passphrase and
Backup Recovery Secret are separate Data Recovery credentials that can decrypt
backups. The Backup Recovery Secret must not create an authenticated session;
restore requires new credentials and TOTP enrollment bound to the recovered
internal User ID, followed by a normal
login.

---

## Logout

```http
POST /api/v1/auth/logout
```

---

## Session Validation

```http
GET /api/v1/auth/session
```

---

# Patient API

## Create Patient

```http
POST /api/v1/patients
```

Required Capability

```text
WRITE_PATIENT
```

Required Consent

```text
Yes
```

---

## Get Patient

```http
GET /api/v1/patients/{id}
```

Required Capability

```text
READ_PATIENT
```

---

## Update Patient

```http
PUT /api/v1/patients/{id}
```

Required Capability

```text
WRITE_PATIENT
```

---

# Document API

## Create Document

```http
POST /api/v1/documents
```

Required Capability

```text
WRITE_DOCUMENT
```

---

## Get Document Metadata

```http
GET /api/v1/documents/{id}
```

Required Capability

```text
READ_DOCUMENT
```

---

## Download Document

```http
GET /api/v1/documents/{id}/file
```

Required Capability

```text
READ_DOCUMENT
```

---

# Medication API

## Create Medication

```http
POST /api/v1/medications
```

Capability

```text
WRITE_MEDICATION
```

---

## Get Medication

```http
GET /api/v1/medications/{id}
```

Capability

```text
READ_MEDICATION
```

---

## Update Medication

```http
PUT /api/v1/medications/{id}
```

Capability

```text
WRITE_MEDICATION
```

---

# Backup API

## Create Backup

```http
POST /api/v1/backup/create
```

Capability

```text
EXPORT_DATA
```

---

## Validate Backup

```http
POST /api/v1/backup/validate
```

---

## Restore Backup

```http
POST /api/v1/backup/restore
```

Administrative Capability required.

---

# Consent API

## Grant Consent

```http
POST /api/v1/consent
```

---

## Revoke Consent

```http
DELETE /api/v1/consent/{id}
```

---

## Check Consent

```http
GET /api/v1/consent/check
```

Consent APIs derive from the platform Identity & Consent model. 

---

# Audit API

## Query Audit Events

```http
GET /api/v1/audit
```

Capability

```text
AUDIT_VIEW
```

---

# Event API

## Subscribe

```http
GET /api/v1/events/subscribe
```

---

## Replay

```http
POST /api/v1/events/replay
```

Event APIs must follow Event Bus contracts. 

---

# Capability Enforcement

All endpoints require capability checks.

Example

```text
READ_PATIENT

READ_DOCUMENT

READ_MEDICATION

WRITE_DOCUMENT
```

Capabilities enforced by platform host.

Never by client. 

---

# Consent Enforcement

Health-data endpoints require:

```text
Identity

Consent

Capability
```

All three.

---

# Error Codes

## Authentication

```text
AUTH_INVALID_CREDENTIALS

AUTH_SESSION_EXPIRED

AUTH_ACCOUNT_DISABLED
```

---

## Consent

```text
CONSENT_REQUIRED

CONSENT_REVOKED
```

---

## Authorization

```text
CAPABILITY_REQUIRED

ACCESS_DENIED
```

---

## Resources

```text
PATIENT_NOT_FOUND

DOCUMENT_NOT_FOUND

MEDICATION_NOT_FOUND
```

---

## Backup

```text
BACKUP_CORRUPT

BACKUP_DECRYPTION_FAILED

BACKUP_VERSION_UNSUPPORTED
```

---

# HTTP Status Codes

Success

```text
200
201
204
```

Client Errors

```text
400
401
403
404
409
422
```

Server Errors

```text
500
503
```

---

# API Security

Required

```text
Session Validation

Consent Enforcement

Capability Enforcement

Audit Logging
```

---

Forbidden

```text
Anonymous Health Data Access

Capability Bypass

Consent Bypass
```

---

# API Audit Requirements

Audit must record:

```text
User

Action

Endpoint

Resource

Timestamp

Result
```

Sensitive content must not be written to audit logs. 

---

# Plugin API Rules

Plugins access data only via APIs.

Forbidden

```text
Plugin → Database

Plugin → Storage

Plugin → Direct FHIR Store
```

Required

```text
Plugin
↓
API
↓
VitaFabric
```



---

# API Compatibility Rules

Minor Version

```text
Backward Compatible
```

Required.

---

Major Version

```text
May Break Compatibility
```

Migration required.

---

# Synthetic Test Dataset

Required Fixtures

```text
10 Patients

20 Documents

20 Medications
```

Synthetic only.

---

# Required Contract Tests

Positive

```text
Create Patient

Read Patient

Create Document

Read Document

Create Medication

Create Backup
```

---

Negative

```text
Invalid Session

Missing Consent

Missing Capability

Missing Resource

Corrupt Request
```

---

# Performance Targets

Patient Read

```text
<200 ms
```

Patient Create

```text
<500 ms
```

Document Metadata

```text
<500 ms
```

Medication Read

```text
<200 ms
```

Local environment only.

---

# Forbidden

Forbidden

```text
Unversioned Endpoints

Direct Database Access

Health Data Without Consent

Silent API Breaking Changes

Undocumented Responses

Undocumented Error Codes
```

---

# Definition Of Done

API implementation is compliant when:

- Endpoints are versioned
- Authentication works
- Consent enforcement works
- Capability enforcement works
- Audit logging works
- Error contract works
- Response schema validated
- Contract tests pass
- Negative tests pass
- No API bypasses VitaFabric
