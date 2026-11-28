# Patient Contract

Version: 1.0

Status: Approved For First Offline Slice

Owner: VitaFabric

Last Updated: YYYY-MM-DD

---

# Purpose

This contract defines the canonical patient representation
inside the LifeLedger platform.

The patient represents a real human being.

All patient-related data MUST pass through VitaFabric.

No component may directly modify patient records.

---

# Scope

This contract applies to:

- LifeLedger
- VitaFabric
- LifeWeaver
- Plugins
- Applications
- Integrations
- Backup & Restore

---

# Canonical Resource

FHIR Version:

FHIR R4

FHIR Resource:

Patient

Reference:

https://hl7.org/fhir/R4/patient.html

---

# Resource Ownership

Owner:

Patient Profile Owner

System Owner:

VitaFabric

---

# Resource Identity

## Internal Identifier

Field:

patient_id

Type:

UUIDv7

Requirements:

- globally unique
- immutable
- never reused

Example:

```text
018f4df0-e584-7c5c-91dc-f68bc4d6d900
```

---

## External Identifiers

Supported

Examples:

```text
Insurance ID
National ID
Hospital MRN
```

Requirements:

- stored separately
- provenance required

---

# Required Fields

## patient_id

Type:

UUIDv7

Required:

Yes

Mutable:

No

---

## first_name

Type:

String

Required:

Yes

Max Length:

200

---

## last_name

Type:

String

Required:

Yes

Max Length:

200

---

## birth_date

Type:

Date

Required:

Yes

Storage Format:

ISO 8601

Example:

```text
1977-04-11
```

---

## gender

Type:

Code

Required:

Yes

Allowed Values:

```text
male
female
other
unknown
```

---

# Optional Fields

## middle_name

String

---

## former_names

Array<String>

---

## email

String

RFC5322 compliant

---

## phone

String

E164 compliant

Example:

```text
+494121123456
```

---

## address

Structured Address

Contains:

- street
- house_number
- city
- postal_code
- state
- country

---

## insurance

Reference

FHIR Coverage

Not required in Offline Slice V1.

---

# Localized Input Rules

The user may enter values in local formats.

Examples

Date:

```text
11.04.1977
```

Stored as:

```text
1977-04-11
```

Gender:

```text
männlich
```

Stored as:

```text
male
```

---

# FHIR Mapping

## Patient.id

← patient_id

## Patient.name.given

← first_name

## Patient.name.family

← last_name

## Patient.birthDate

← birth_date

## Patient.gender

← gender

---

# Consent Requirements

Patient access requires:

1 Identity

2 Consent

3 Capability

4 Resource Access

Required Capabilities:

```text
READ_PATIENT
WRITE_PATIENT
```

---

# Audit Requirements

Every operation creates an audit event.

Minimum fields:

```text
user
timestamp
action
patient_id
result
```

---

# Provenance Requirements

Every patient record contains:

```text
source
created_timestamp
updated_timestamp
creator
```

---

# Encryption

Patient data must be encrypted at rest.

Required:

AES-256-GCM

Encryption handled by:

VitaFabric

Never by:

- Plugins
- Applications
- Integrations

---

# Backup Requirements

Patient data must be included in:

- encrypted backup
- encrypted restore

Restore must preserve:

- patient_id
- provenance
- audit relationships

---

# Versioning

Patient records support:

```text
created_at
updated_at
version
```

Version increment required on update.

---

# Soft Delete Rules

Deletion must never immediately remove data.

Lifecycle:

```text
active
↓

deleted
↓

purged
```

---

# Validation Rules

## first_name

Not empty

---

## last_name

Not empty

---

## birth_date

Must be in the past

---

## email

Valid RFC5322 format

---

## phone

Valid E164 format

---

# Test Fixtures

Required synthetic fixtures:

10 Patients minimum

Examples:

```text
Max Mustermann
Anna Weber
John Doe
Jane Example
```

No real patients allowed.

---

# Mandatory Test Cases

## Positive

Patient Create

Patient Read

Patient Update

Patient Backup

Patient Restore

---

## Negative

Missing First Name

Missing Last Name

Future Birth Date

Invalid Email

Invalid Phone

Missing Consent

Missing Capability

---

# Forbidden

Forbidden:

- Custom patient models
- Direct database access
- Hardcoded patient identifiers
- Real patient data
- Bypassing VitaFabric

---

# Definition Of Done

Implementation is compliant when:

- FHIR mapping works
- Validation works
- Consent enforcement works
- Capability enforcement works
- Audit logging works
- Backup works
- Restore works
- All tests pass
