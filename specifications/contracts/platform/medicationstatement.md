# Platform Contract: MedicationStatement

## Scope

Ziel-Contract für vollständige Patienten-Medikationshistorie.

Authoritative Quellen:

- RFC-0013
- RFC-0015
- `../contract_medicationstatement_v1.md`

## FHIR-Basis

- Resource: `MedicationStatement`
- FHIR: R4
- Pflichtstatus aus dem R4-Medication-Statement-Status ValueSet
- `subject` muss auf einen Patienten verweisen
- `medication[x]` wird durch das Profil festgelegt

## Platform-Pflichtfelder

- logische ID
- Status
- Medication-Representation
- Patient-Referenz
- recorded/asserted date nach Profil
- Effective-Zeit, Dosierung oder begründete Abwesenheit nach Profil
- Terminologie-Codierung reserviert für SNOMED CT/RxNorm/ATC
- Provenienz, Version, Update und Soft Delete

## Verschobene/noch offene Elemente

- Prescriptions und MedicationOrders
- Dosage/Route-Codierung
- Prescribing Organization
- Family Access
- AI-generierte Vorschläge

## Akzeptierte Unterschiede

Keine `_`-Schreibweise für FHIR-Codes. Statuscodes werden ausschließlich in
R4-Code-Systemschreibweise gemappt.
