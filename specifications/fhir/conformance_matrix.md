# FHIR R4 Conformance Matrix

**Scope:** Erste Ressourcen des Offline-Slices

**Statusregeln:** `PASS` = FHIR- und Projektanforderung erfüllt,
`PARTIAL` = strukturell oder technisch vorhanden, aber Profil-/Terminologie-
Nachweis fehlt, `FAIL` = bekannte Abweichung.

## Patient

| Field | FHIR Requirement | Platform Requirement | Slice Requirement | Implementation Status |
|---|---|---|---|---|
| `resourceType` | `Patient` | Pflicht | Pflicht | PASS |
| `id` | optional in R4-Ressource, required bei gespeichertem/ausgetauschtem Profil ggf. profiliert | UUID-Strategie festlegen | UUID intern; keine v4/v7-Festlegung | PARTIAL |
| `identifier` | 0..* | Nach Identifier-Profil | Nicht erforderlich | PARTIAL |
| `name` | 0..* | mindestens ein strukturiertes Name-Element nach Profil | Textname | PARTIAL |
| `name.given/family` | 0..* HumanName-Unterfelder | Plattform verlangt Mapping | Nicht erforderlich | FAIL |
| `birthDate` | 0..1 date | Profilentscheidung offen | Nicht erforderlich | PARTIAL |
| `gender` | 0..1 code | Profilentscheidung offen | Nicht erforderlich | PARTIAL |
| `active` | 0..1 | optional nach Profil | true | PASS |
| Synthetic-Markierung | keine FHIR-Basisanforderung | explizite Projektregel | Pflicht | PASS |

## DocumentReference

| Field | FHIR Requirement | Platform Requirement | Slice Requirement | Implementation Status |
|---|---|---|---|---|
| `resourceType` | `DocumentReference` | Pflicht | Pflicht | PASS |
| `id` | logisch/bei Persistierung erforderlich | UUID-Profil | UUID intern | PARTIAL |
| `status` | 1..1 required binding | Profil-Coding | `current` | PASS |
| `subject` | 0..1 Reference | Patient-Referenz Pflicht | Pflicht | PARTIAL |
| `date` | 0..1 dateTime | Pflichtprofil offen | Pflicht | PASS |
| `content` | 1..* | Pflicht | Pflicht | PASS |
| `content.attachment` | 1..1 je content | Pflicht | Pflicht | PASS |
| `contentType` | 0..1 code | MIME-Binding | Unterstützte MIME-Typen | PASS |
| `Attachment.data` | 0..1 base64Binary | Intern zulässig | Pflicht | PARTIAL |
| `Attachment.hash` | SHA-1 base64Binary laut R4 | Sprint 02 verlangt SHA-256 unverändert | SHA-256 | FAIL (akzeptierte Sprint-02-Abweichung) |
| `Attachment.size` | 0..1 unsignedInt | Pflichtgröße | Pflicht | PASS |
| `Attachment.title` | 0..1 string | Pflicht nach Profil | Pflicht | PASS |
| Original-ID/Provenienz | außerhalb der FHIR-Basis | Pflicht | separater Eintrag | PARTIAL |

## MedicationStatement

| Field | FHIR Requirement | Platform Requirement | Slice Requirement | Implementation Status |
|---|---|---|---|---|
| `resourceType` | `MedicationStatement` | Pflicht | Pflicht | PASS |
| `id` | logisch/bei Persistierung | UUID-Profil | UUID intern | PARTIAL |
| `status` | 1..1 required status ValueSet | R4 Codes | R4 Codes | PARTIAL |
| `medication[x]` | 1..1 | Coding oder text nach Profil | text | PARTIAL |
| `subject` | 1..1 | Patient Reference | Pflicht | PASS |
| `effective[x]` | 0..1 | Profilentscheidung | effectiveDateTime | PARTIAL |
| `dateAsserted` | 0..1 | Profilentscheidung | Pflicht | PASS |
| `dosage` | 0..* | Profil optional | Nicht erforderlich | PASS |
| `status=on-hold` | R4 Code `on-hold` | Pflicht-Schreibweise | Neuzuweisung erforderlich | FAIL |
| `status=entered-in-error` | R4 Code `entered-in-error` | Pflicht-Schreibweise | Neuzuweisung erforderlich | FAIL |
| `status=not-taken` | R4 Code `not-taken` | Gültiger R4-Code | Unterstützt | PASS |

## Gesamtbefund

- Kein vollständiger `PASS` für HL7 Validator-Konformität.
- Es gibt echte bekannte FHIR-Abweichungen: UUID bleibt ein Projekt-ID-Thema,
  Patient-Mapping ist im ersten Slice unvollständig. Sprint 02 ergänzt DTO-
  Mapping; `Attachment.hash` bleibt auf ausdrückliche Entscheidung SHA-256 und
  wird weder migriert noch umgerechnet.
- RFC-0015 und die fehlenden Profile verhindern eine echte FHIR-Gate-Aussage.

**Sprint-02-Entscheidung:** Die SHA-256-Werte bleiben für Alt- und Neudokumente
unverändert und werden so exportiert. Dies weicht von FHIR R4 ab. Das ist eine
bewusste MVP-Ausnahme, kein PASS und kein Nachweis vollständiger FHIR-
Konformität. Die zugehörigen Validator-Tests müssen die Ausnahme kenntlich
machen.
