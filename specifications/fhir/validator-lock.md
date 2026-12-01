# FHIR Validator Artifact Lock

Status: versions pinned; package hashes and Java runtime pending  
Lock date: 2026-12-01  
Execution policy: offline only; never resolve missing packages from a server

## Validator

| Artifact | Version | Download URL | SHA-256 | License |
| --- | --- | --- | --- | --- |
| HL7 FHIR Validator CLI | 6.5.17 | <https://github.com/hapifhir/org.hl7.fhir.core/releases/download/6.5.17/validator_cli.jar> | `c5b8d61dea8543dc080a9fdee13b1ae04b1359c7a4747e3913655ed9ae49adbc` | HL7 FHIR License |

The checksum was computed from the downloaded official release artifact on
2026-12-01 with `sha256sum`.

## FHIR Packages

| Package | Version | Download URL | SHA-256 | License |
| --- | --- | --- | --- | --- |
| `hl7.fhir.r4.core` | `4.0.1` | <https://packages.fhir.org/hl7.fhir.r4.core/4.0.1> | Pending first successful download | HL7 FHIR License |
| `hl7.fhir.uv.extensions` | `5.2.0` | <https://packages.fhir.org/hl7.fhir.uv.extensions/5.2.0> | Pending first successful download | HL7 FHIR License |

The package registry could not be resolved from the current development
environment on the lock date (DNS lookup failed). The local Java runtime is
Temurin `27.0.1.1`, which successfully starts the validator CLI, but no Java
runtime version has been pinned for CI and Windows. Until each package is
downloaded, its license metadata and dependency licenses are verified, its
hash is recorded here, and a Java runtime is pinned, package-integrated offline
validation and release acceptance remain blocked. Do not substitute an
unpinned package or enable runtime network resolution.

## License Gate

Only artifacts that are free to use, usable offline and redistributable may
be added to the MVP. SNOMED CT, national terminology servers and proprietary
FHIR extensions are excluded. There is no terminology-server dependency.

## Validation Claim

`Attachment.hash` intentionally remains SHA-256, including on export. This is
an accepted deviation from strict FHIR R4 SHA-1 semantics. LifeLedger may be
described as **"FHIR-compatible but not strict FHIR-conformance claim."** It
must not be described as fully HL7-certified or fully FHIR-conformant.

The Windows Clean Environment test is a release gate, not an implementation
start gate.
