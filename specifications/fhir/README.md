# FHIR Specifications

Authoritative FHIR standards selections, profiles, and design requirements
belong here. Explanatory material belongs in `docs/fhir/`.

Part of the LifeLedger Platform Architecture: LifeLedger, VitaFabric, and LifeWeaver.

Dieses Verzeichnis enthält die projektinternen FHIR-R4-Fixpunkte für den
First Offline Slice und dessen geplante Expansion.

Strukturdateien, Fixtures und Validator-Konfiguration hier sind erst dann ein
Nachweis einer HL7-Konformität, wenn sie mit den gepinnten Offline-Artefakten
ausgeführt wurden. Die Sprint-02-StructureDefinitions und ValueSets liegen
vor; Paketprüfsummen und der reproduzierbare HL7-Validatorlauf fehlen noch.
Reale Daten bleiben außerhalb des Sprints.

Für Sprint 02 liegen Verträge und maschinenlesbare Profile für
[Patient](profiles/core_patient_profile.md),
[Coverage](profiles/core_coverage_profile.md) und die
[Validator-Konfiguration](validators/validator_configuration.md) vor.
Sie definieren den Sprint-02-Zielumfang, sind aber noch nicht durch den
gepinnten HL7-Validator geprüft. Sprint-02-API-Artefakte, Schema-v2-Migration und erste
`valid/`-/`invalid/`-Fixtures sind ergänzt. Die Paketprüfsummen und der
HL7-Validatorlauf bleiben offen; Details stehen in
der [Sprint-02-Umsetzungsprüfung](../../docs/roadmap/sprints/sprint_02_fhir_foundation.md#umsetzungsprüfung-vor-sprintstart).
