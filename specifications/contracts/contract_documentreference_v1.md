# DocumentReference Contract

Version: 1.0

Status: Approved For First Offline Slice

Owner: VitaFabric

Last Updated: YYYY-MM-DD

---

# Purpose

This contract defines the canonical document model inside LifeLedger.

Documents represent medical files that belong to a patient.

Examples:

- Arztbrief
- Laborbefund
- Entlassbericht
- Röntgenbefund
- Impfpass
- Rezept
- Überweisung

All medical documents must be represented through:

FHIR R4 DocumentReference

The original document file must always be preserved.

---

# Scope

Applies to:

- LifeLedger
- VitaFabric
- Backup
- Restore
- Timeline
- Document Viewer
- Future OCR Pipelines
- Future AI Workflows

---

# Canonical Resource

FHIR Version:

FHIR R4

FHIR Resource:

DocumentReference

Reference:

https://hl7.org/fhir/R4/documentreference.html

---

# Ownership

Business Owner

Patient Profile Owner

Technical Owner

VitaFabric

---

# Resource Identity

## document_id

Type:

UUIDv7

Required:

Yes

Immutable:

Yes

Example:

```text
018f4df0-e584-7c5c-91dc-f68bc4d6d901
```

---

## patient_id

Type:

UUIDv7

Required:

Yes

References:

Patient Contract

Relationship:

Many Documents → One Patient

---

# Required Metadata

## title

Type:

String

Required:

Yes

Max Length:

400

Example:

```text
Kardiologischer Arztbrief
```

---

## document_type

Type:

Code

Required:

Yes

---

## import_timestamp

Type:

DateTime

Required:

Yes

Storage Format:

ISO 8601 UTC

Example:

```text
2027-01-01T14:42:00Z
```

---

## mime_type

Required

Examples:

```text
application/pdf

image/jpeg

image/png

text/plain
```

---

## original_filename

Required

Example

```text
arztbrief_2027.pdf
```

---

# Document Categories

Allowed Categories V1

```text
medical_report
laboratory_result
prescription
imaging_report
vaccination_record
hospital_discharge
insurance_document
other
```

---

# Original File Preservation

Mandatory Rule:

The imported original file must always be retained.

Forbidden:

```text
OCR replacement
AI replacement
Text-only persistence
```

Required:

```text
Original file
+
Metadata
```

---

# Storage Model

DocumentReference

contains metadata only.

Original file stored separately.

Relationship:

```text
DocumentReference
↓
Encrypted Blob Storage
```

For platform storage and synchronization, the binary is an encrypted object
and `DocumentReference` refers to that object. The resource and sensitive
metadata (including title, original filename, provenance, patient linkage and
content hash) must themselves remain inside client-protected data; they must
not be exposed as plaintext storage metadata. Backends receive only
AES-256-GCM-encrypted objects and the minimum opaque metadata needed for
object retrieval, synchronization and versioning. The local first-slice
representation is governed by its slice contract and does not establish that
remote object storage is implemented.

---

# File Size Limits

V1 Default

Maximum:

```text
100 MB
```

Configurable later.

---

# Provenance Requirements

Every document MUST contain:

```text
source
connector
import_timestamp
original_identifier
import_method
```

---

# Import Methods

Allowed

```text
manual_upload
connector_import
restore
```

---

# Data Integrity

Required:

SHA256 hash

Stored:

```text
document_hash
```

Purpose:

- integrity verification
- backup verification
- restore verification

---

# Encryption

All stored files:

AES-256-GCM

Encryption performed by:

VitaFabric

Storage plugins must never receive:

```text
plaintext content
decrypt keys
```

This applies to all future storage adapters. 

Encrypted file objects use AES-256-GCM. Storage adapters and cloud
administrators never receive object keys or plaintext. FHIR `DocumentReference`
is the logical reference, not permission to expose the resource or its
sensitive metadata to a storage backend.

The Sprint 02.5 object envelope is authoritative for remote document objects:
its fields, versioning, nonce, AAD and integrity failure behavior are defined
in
[`client_owned_encrypted_storage_v1.md`](../storage/client_owned_encrypted_storage_v1.md).
The backend must not store title, patient linkage, provenance, original
filename or resource hash as plaintext remote metadata.

---

# Timeline Integration

Documents must appear in timeline.

Required timeline fields:

```text
Date
Title
Category
Source
```

---

# Viewer Requirements

The user must be able to:

```text
open
read
scroll
zoom
```

the original document.

The timeline entry must link to the viewer.

---

# OCR Rules

OCR is NOT part of V1.

Future OCR systems:

must not modify original documents.

Allowed:

```text
original
+
ocr text
```

Forbidden:

```text
original replaced by ocr output
```

Future OCR requires explicit user verification before storing extracted medical content. 

---

# AI Rules

LifeWeaver may consume document content only through approved contracts and explicit consent. 

AI must never:

```text
modify source document
overwrite metadata
change provenance
```

---

# Consent Requirements

Required:

```text
Identity
Consent
Capability
```

---

Required capability:

```text
READ_DOCUMENT
```

For upload:

```text
WRITE_DOCUMENT
```

---

# Audit Requirements

Mandatory audit events:

```text
DOCUMENT_CREATED
DOCUMENT_UPDATED
DOCUMENT_OPENED
DOCUMENT_EXPORTED
DOCUMENT_DELETED
```

---

# Event Bus Integration

Publish:

```text
FHIR_CREATED
FHIR_UPDATED
FHIR_DELETED
```

Document events must follow the event model defined for VitaFabric and the platform event bus. 

---

# Backup Requirements

Backup must include:

```text
DocumentReference metadata
Encrypted file
Hash
Provenance
```

---

# Restore Requirements

Restore must verify:

```text
integrity hash
file presence
metadata consistency
patient relationship
```

Failed verification:

Restore rejected.

---

# Versioning

Document metadata support:

```text
created_at
updated_at
version
```

---

# Soft Delete

Lifecycle:

```text
Active
↓
Deleted
↓
Purged
```

---

# Validation Rules

## Title

Required

---

## File Exists

Required

---

## Hash Exists

Required

---

## Patient Exists

Required

---

## MIME Type Valid

Required

---

# Synthetic Test Dataset

Minimum:

```text
20 Documents
```

Examples:

```text
Laborbericht.pdf
Arztbrief.pdf
Impfpass.pdf
Rezept.pdf
```

All synthetic.

No real patient documents.

---

# Mandatory Tests

## Positive

Document Import

Document Open

Timeline Display

Backup

Restore

Hash Verification

---

## Negative

Missing File

Invalid MIME

Missing Patient

Corrupt Hash

Corrupt Backup

Missing Consent

Missing Capability

---

# Performance Requirements

Document load:

Target:

```text
<2 seconds
```

for normal local documents.

---

# Forbidden

Forbidden:

```text
Direct database access

Unencrypted document storage

Document storage outside VitaFabric

OCR replacing originals

AI modifying source documents

Real medical files in automated tests
```

---

# Definition Of Done

Document implementation is compliant when:

- FHIR mapping works
- Timeline works
- Viewer works
- Encryption works
- Provenance works
- Backup works
- Restore works
- Integrity verification works
- Consent enforcement works
- Capability enforcement works
- Tests pass
