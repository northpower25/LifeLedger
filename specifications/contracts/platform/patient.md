# Platform Contract: Patient

## Scope

Verbindlicher Ziel-Contract für VitaFabric außerhalb der Einschränkungen des
First Offline Slice.

Authoritative Quellen:

- RFC-0013
- RFC-0015
- `../contract_patient_v1.md`

## FHIR-Basis

- Resource: `Patient`
- FHIR: R4
- Logical Resource ID: FHIR `Patient.id`
- Lokale externe Identifikatoren: `Patient.identifier`

## Platform-Pflichtfelder

Ein echtes Core-Profil muss mindestens festlegen:

- Ressourcentyp und logische ID
- Identifikatoren nach Profil
- mindesten einen strukturierten Namen, soweit vom Profil gefordert
- Geburtsdatum, sofern vom Profil gefordert
- Geschlecht/administratives Geschlecht, sofern vom Profil gefordert
- Consent-/Capability-Policys auf Ressourcentyp und Operation
- Provenienzreferenzen nach VitaFabric-Model
- Version/Migrationsinformation
- Soft-Delete-/Purge-Semantik

Die Pflichtfelder aus `contract_patient_v1.md` sind fachliche Zielanforderungen
und dürfen nicht mit den Kardinalitäten des FHIR-R4-Basismodells gleichgesetzt
werden.

## Verschobene/noch offene Elemente

- Juristische oder nationale Identifier
- `Coverage`-Bezug
- Mehrere Namen und former names
- Telekommunikation und Adresse
- Terminologieerweiterungen
- Cloud-/Sync- und Family-/Delegation-Zugriffe

## Akzeptierte Unterschiede zum Basis-FHIR

Keine Ausnahmen vom FHIR-Datentyp oder von required Bindings dürfen still
akzeptiert werden. Ungeklärte Profilanforderungen müssen einen validierbaren
Reifegrad erhalten.
