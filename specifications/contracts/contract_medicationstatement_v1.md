# MedicationStatement Contract

Version: 1.0

Status: Approved For First Offline Slice

Owner: VitaFabric

Last Updated: YYYY-MM-DD

---

# Purpose

This contract defines the canonical medication model
inside the LifeLedger platform.

The purpose is to document medications that a patient:

- currently takes
- previously took
- pauses temporarily
- has discontinued

This contract does NOT represent:

- prescriptions
- medication orders
- clinical treatment plans
- physician recommendations

The contract represents patient medication history.

---

# Scope

Applies to:

- LifeLedger
- VitaFabric
- Timeline
- Backup
- Restore
- Future Family Features
- Future AI Features

---

# Canonical Resource

FHIR Version

FHIR R4

FHIR Resource

MedicationStatement

Reference

https://hl7.org/fhir/R4/medicationstatement.html

MedicationStatement is the canonical medication model. 

---

# Ownership

Business Owner

Patient Profile Owner

Technical Owner

VitaFabric

---

# Resource Identity

## medication_id

Type

UUIDv7

Required

Yes

Immutable

Yes

Example

```text
018f4df0-e584-7c5c-91dc-f68bc4d6d950
```

---

## patient_id

Type

UUIDv7

Required

Yes

Reference

Patient Contract

Relationship

Many Medication Statements
→
One Patient

---

# Required Fields

## medication_id

UUIDv7

Required

Yes

---

## patient_id

UUIDv7

Required

Yes

---

## medication_name

String

Required

Yes

Example

```text
Ibuprofen 400 mg
```

---

## status

Code

Required

Yes

Allowed Values

```text
active
completed
stopped
on_hold
entered_in_error
```

---

## recorded_date

DateTime

Required

Yes

Stored as

```text
ISO 8601 UTC
```

---

# Optional Fields

## dosage

String

Example

```text
1 tablet twice daily
```

---

## route

String

Example

```text
oral
intravenous
topical
```

---

## reason

String

Optional

Example

```text
Pain management
```

---

## note

String

Optional

User note.

---

## prescribing_organization

String

Optional

Not required for Offline Slice.

---

## medication_code

String

Optional

Future terminology support.

---

# Medication Status Lifecycle

Active

```text
active
```

Currently taken.

---

Suspended

```text
on_hold
```

Temporarily paused.

---

Finished

```text
completed
```

Treatment completed.

---

Stopped

```text
stopped
```

Permanently discontinued.

---

Invalid

```text
entered_in_error
```

Wrongly entered.

---

# FHIR Mapping

MedicationStatement.id

← medication_id

MedicationStatement.subject

← patient_id

MedicationStatement.status

← status

MedicationStatement.dateAsserted

← recorded_date

MedicationStatement.medicationCodeableConcept

← medication_name

---

# Timeline Integration

All medication events must appear in timeline.

Visible information:

```text
Date
Medication
Status
```

Timeline ordering follows event date. 

---

# Provenance Requirements

Every MedicationStatement requires:

```text
source
creator
created_timestamp
updated_timestamp
```

---

# Data Entry Sources

Allowed

```text
manual_entry
import
restore
```

---

# Consent Requirements

Required Access Chain

```text
Identity
↓
Consent
↓
Capability
↓
Medication Access
```

Required capability for read:

```text
READ_MEDICATION
```

Required capability for write:

```text
WRITE_MEDICATION
```

Consent and capability enforcement are mandatory. 

---

# Audit Requirements

Required Events

```text
MEDICATION_CREATED
MEDICATION_UPDATED
MEDICATION_STATUS_CHANGED
MEDICATION_DELETED
```

Audit entry must contain:

```text
user
timestamp
resource
action
result
```

---

# Event Bus Integration

Publish Events

```text
FHIR_CREATED
FHIR_UPDATED
FHIR_DELETED
```

Medication changes must generate corresponding VitaFabric events. 

---

# Encryption

Stored medication data must be encrypted.

Algorithm

AES-256-GCM

Encryption Owner

VitaFabric

Storage adapters must never receive plaintext medication records. 

---

# Backup Requirements

Backup must include:

```text
MedicationStatement
Audit References
Provenance
Version History
```

---

# Restore Requirements

Restore must verify:

```text
patient relationship
structure validity
resource integrity
```

Corrupted medication records must be rejected.

---

# Versioning

Every medication record contains:

```text
created_at
updated_at
version
```

Version increases on modification.

---

# Localization Rules

User input may be localized.

Example

German

```text
1 Tablette morgens
```

Stored

```text
1 tablet every morning
```

if standardized processing is available.

No localization information may be lost.

---

# Future Terminology Support

Reserved for future:

```text
SNOMED CT
ATC
RxNorm
```

V1 does not require terminology validation. The review explicitly warns against claiming more interoperability than is currently specified. 

---

# Validation Rules

## medication_name

Required

Not empty

Maximum length

500

---

## status

Must be one of:

```text
active
completed
stopped
on_hold
entered_in_error
```

---

## patient_id

Must exist

---

## recorded_date

Cannot be empty

---

# Soft Delete

Medication records follow lifecycle:

```text
active
↓
deleted
↓
purged
```

Immediate physical deletion not allowed.

---

# Family Access Rules

Future Family Model support must respect:

```text
Consent
Capability
Delegation
```

Family relationships alone do not grant access. 

---

# AI Rules

LifeWeaver may consume medication information only through:

```text
VitaFabric
Consent
Capability
```

AI systems must never:

```text
change medication status
create medications automatically
delete medications automatically
```

AI-generated medication suggestions require separate future approval. 

---

# Synthetic Test Dataset

Minimum Dataset

```text
20 Medication Statements
```

Examples

```text
Ibuprofen 400 mg
Paracetamol 500 mg
Metformin 500 mg
Vitamin D
```

All synthetic.

No real patient medication data.

---

# Mandatory Positive Tests

Create Medication

Read Medication

Update Medication

Status Change

Timeline Display

Backup

Restore

---

# Mandatory Negative Tests

Missing Patient

Missing Medication Name

Invalid Status

Missing Consent

Missing Capability

Corrupted Backup

Invalid Resource Structure

---

# Performance Targets

Medication Create

```text
<500 ms
```

Medication Read

```text
<200 ms
```

Timeline Update

```text
<1 second
```

for local operation.

---

# Forbidden

Forbidden

```text
Direct database access

Custom medication model

Plaintext storage

Capability bypass

Consent bypass

Automatic AI medication creation

Real medication datasets in automated tests
```

---

# Definition Of Done

Implementation is compliant when:

- FHIR mapping works
- Timeline integration works
- Consent enforcement works
- Capability enforcement works
- Audit logging works
- Encryption works
- Backup works
- Restore works
- Provenance works
- All mandatory tests pass
