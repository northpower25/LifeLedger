# FHIR Validator Artifact Lock

Status: R4 extensions archive recorded; offline validation and runtime pending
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
| `hl7.fhir.r4.core` | `4.0.1` | <https://packages.fhir.org/hl7.fhir.r4.core/4.0.1> | Archive unavailable, not verified | `CC0-1.0` per supplied package metadata |
| `hl7.fhir.uv.extensions.r4` | `5.2.0` | <https://packages.fhir.org/hl7.fhir.uv.extensions.r4/5.2.0> | `b406e75575f05676559d0759770c5939d023ee72fb2ef38e0b3259328487720a` | `CC0-1.0` per supplied archive metadata |

The user supplied extracted files under
`profiles/hl7.fhir.r4.core-4.0.1/package/` and
`profiles/hl7.fhir.uv.extensions-5.2.0/package/`. Their `package.json` files
declare `CC0-1.0`, but the second package is the R5 variant, not the
approved R4 variant. The original Core archive was not supplied; its archive
hash and provenance have not been verified.

The extensions package metadata declares `fhirVersions: ["5.0.0"]` and
`hl7.terminology.r5#6.2.0`, whereas this project targets R4 `4.0.1`. Its
compatibility with the R4 validator pipeline and its offline dependencies
are not established. The owner has approved the separately named
`hl7.fhir.uv.extensions.r4#5.2.0` instead. The
[FHIR package registry](https://registry.fhir.org/package/hl7.fhir.uv.extensions.r4%7C5.2.0)
lists it as R4 with license `CC0-1.0` and dependency `hl7.fhir.r4.core#4.0.1`.
The owner supplied the R4 archive as
[`profiles/hl7.fhir.uv.extensions.r4.tgz`](profiles/hl7.fhir.uv.extensions.r4.tgz)
in repository commit `b91a07f`. On 2026-12-01 its SHA-256 was computed locally
and its package metadata checked: version `5.2.0`, FHIR `4.0.1`, license
`CC0-1.0`, dependency `hl7.fhir.r4.core#4.0.1`. The official registry was not
reachable for a byte-for-byte comparison, so the upstream download date and
archive provenance are not independently confirmed.

A network-isolated CLI run (`unshare -n`, `-tx n/a`, Validator 6.5.17) showed
that validator startup additionally requires `hl7.fhir.xver-extensions#0.1.0`
and `hl7.terminology.r4#6.2.0`. The owner supplied
[`hl7.terminology.r4.tgz`](profiles/hl7.terminology.r4.tgz) in repository
commit `87b8fc6`; its local SHA-256 is
`79404c9cc95491fc0155627cd039c401a6eb4748175328131e91b709a41300e2`.
Its manifest declares FHIR R4 `4.0.1`, version `6.2.0`, `CC0-1.0` and
dependency `hl7.fhir.r4.core#4.0.1`. The SNOMED CT, LOINC and UCUM CodeSystem
entries declare `content: not-present` and contain no concepts; this check is
not a full third-party license review or provenance verification.

After staging the cross-version package's `CC0-1.0` source files from
[FHIR/packages commit 4e04253](https://github.com/FHIR/packages/tree/4e04253ef0fcb9b5f4465f8239365be8091c8341/packages/hl7.fhir.xver-extensions/package)
and the R4 terminology archive in a temporary cache, the validator loaded
both and the R4 extensions, but then attempted to resolve the different,
unversioned `hl7.terminology#null` online and stopped. The same occurred
without explicit `-ig` arguments. No profile validation completed; neither
dependency is packaged for application use or approved merely by this
experiment. The terminology package's contents and licenses must be reviewed
against the project's exclusion of restricted terminology before use.
`-tx n/a` disables the terminology server, but does not prevent attempted
package downloads.
The local Temurin `27.0.1.1` starts the validator CLI, but no Java runtime is
pinned for CI and Windows. Package-integrated offline validation and release
acceptance remain blocked until Core provenance, dependency packages and
licenses, runtime and actual offline profile validation are resolved. Never
enable runtime network resolution as a workaround.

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
