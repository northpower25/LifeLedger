**Gültigkeitsvermerk:** Sprint 02 erweitert den früheren Offline-Slice um
`Coverage`, weitere Patientendaten und einen FHIR-Import. Der historische
[Implementation Contract](../../implementation/first-offline-slice.md)
beschreibt den vorherigen Drei-Ressourcen-Slice. Für Sprint 02 gelten die
unten verlinkten Erweiterungsverträge. Die Implementierung beansprucht keine
vollständige HL7-Validator-/Profilkonformität; siehe auch
[Sprint 07](sprint_07_vitafabric_contracts.md).

# Sprint 02 - FHIR Foundation

## Ziel

Erweiterung der bestehenden FHIR-R4-Datenstrukturen um das freigegebene
Patient DTO, Coverage und den Offline-Export. Für `Attachment.hash` gilt die
im Profil dokumentierte SHA-256-Ausnahme; sie ist keine vollständige
FHIR-R4-Konformitätsbehauptung.

## Sprint Outcome

Folgende Ressourcen existieren:

- Patient
- DocumentReference
- MedicationStatement
- Coverage

---

# Epic 2.1 FHIR Patient

## Felder

- Aktueller Name als ein Textfeld (keine getrennte Erfassung von Vor- und Nachname)
- Geburtsdatum
- Geschlecht

## Intern speichern

FHIR Patient

Der aktuelle Name wird in `Patient.name.text` gespeichert.

## Tests

- Validierung
- Speicherung
- Export

---

# Epic 2.2 Erweiterte Identität

## Felder

- Frühere Namen
- Adresse
- Telefon
- E-Mail

## Anforderungen

Lokale Eingabeform

Patient und Versicherungen gemeinsam einklappbar; die Auswahl eines
Patienten lädt seine vorhandenen Daten zur Bearbeitung. Straße, Hausnummer,
PLZ und Ort sind offline eingebbar. Länder können über deutsche oder englische
Namen bzw. ISO-Codes gewählt werden. Eine Online-Adressvervollständigung und
-prüfung ist später nach Dienst- und Datenschutzentscheidung vorgesehen.

Intern:

- ISO Datum
- Telefonnummer gemäß Sprint-02-MVP-Regex
- FHIR-konforme Felder

---

# Epic 2.3 Coverage

## Felder

- KV Name
- Land
- Versicherungsnummer
- Anlagedatum und, soweit nachvollziehbar, Stornodatum

## Speicherung

FHIR Coverage

Stammdaten-Zeitpunkte werden getrennt von der FHIR-Ressource angezeigt;
unbekannte historische Stornodaten bleiben unbekannt.

## FHIR-Import

Ein erster erweiterbarer Importpfad ist umgesetzt: JSON-Einzelressourcen und
R4-Bundles mit `Patient`, `Coverage`, `MedicationStatement` und
`DocumentReference`; andere Ressourcentypen werden gezählt, protokolliert und
übersprungen. Die Desktop-App zeigt eine Vorschau und verlangt bei möglichen
Treffern eine ausdrückliche Aktion. Für jedes abweichende Feld wird zwischen
vorhandenem Wert und Importwert entschieden; ohne vollständige Auswahl ist
der Commit gesperrt. Nach erfolgreichem Import wird die Patientenauswahl
aktualisiert und das Formular des ausgewählten Patienten neu befüllt. Dabei
können ungespeicherte Formulareingaben überschrieben werden; vor einem Import
sollten sie gespeichert werden. Ein Aktualisierungsfehler wird angezeigt,
ohne den bereits erfolgreichen Import rückgängig zu machen.
Wiederholte Einträge werden nicht nach Array-Position zugeordnet. Schreib-
Autorisierung, Patientreferenzen, Vorschauablauf, Dokumenthash-Deduplizierung
und atomare Commit-/Rollback-Grenzen werden serverseitig geprüft.

Der Import bleibt offline: remote Attachment-URLs werden nicht geladen,
sondern erhalten und als offline nicht verfügbar angezeigt. Inline-Dokumente
sind auf 10 MiB begrenzt; Eingabedateien auf 20 MiB und 500 Ressourcen.
Provenienz liegt als verschlüsselter LifeLedger-Umschlag vor, nicht als
FHIR-`Provenance`-Ressource. Der Parser/Normalisierer ersetzt keine vollständige
FHIR-R4-Struktur- oder Profilvalidierung; die Validierung mit dem gepinnten
HL7-Validator und der nachgewiesene Offline-Lauf bleiben Release-Gates. Details
und die verbleibenden Grenzen stehen im
[Sprint-02-API-Vertrag](../../../specifications/contracts/sprint02_api_contract.md).

---

# Epic 2.4 Lokalisierung

## Beispiele

11.04.1977
→
1977-04-11

männlich
→
male

weiblich
→
female

divers
→
other

---

# Tests

- FHIR Validation
- Internationalisierung
- Datumsformate
- Telefonnummern

---

# Freigabekriterien nach Umsetzung

Die Umsetzung darf erst freigegeben werden, wenn alle folgenden Kriterien
erfüllt und mit synthetischen Testdaten nachgewiesen sind:

## Fachliche Abnahme

- [ ] Die vereinbarten Patientendaten werden vollständig erfasst, angezeigt,
      gespeichert und exportiert.
- [ ] Lokale Eingaben werden korrekt in die vereinbarten FHIR-R4-Felder
      überführt; Anzeigeformat und gespeichertes Format bleiben getrennt.
- [ ] Patient DTO umfasst aktuellen/frühere Namen, Geburtsdatum, Geschlecht,
      Telekommunikation und Adressen gemäß Patient-Profil.
- [ ] `Coverage`-CRUD speichert Payor-Anzeigenamen, Versicherungsnummer und
      -land gemäß Coverage-Profil.
- [ ] Patient, Coverage und DocumentReference werden per Soft Delete statt
      physischem Löschen behandelt.
- [ ] FHIR-Import einschließlich feldweiser Konfliktentscheidung und
      fehlgeschlagenem atomarem Import ist mit synthetischen Daten geprüft.
- [x] Nach erfolgreichem Import oder Zusammenführen werden die Patientendaten
      in der geöffneten Sitzung ohne erneute Anmeldung aktualisiert und
      angezeigt. Vom Projekteigentümer am 2026-12-02 im Windows-Test bestätigt.

## Technische und FHIR-Abnahme

- [ ] Die erlaubten Ressourcentypen und Profile sind versioniert dokumentiert;
      die Implementierung behauptet keine weitergehende HL7-Validator-
      Konformität als tatsächlich geprüft.
- [ ] Struktur-, Pflichtfeld-, Referenz-, Datums-, Geschlechts- und
      Telefonnummernvalidierung weist ungültige Eingaben reproduzierbar zurück.
- [ ] Für jede unterstützte Ressource existieren synthetische gültige und
      ungültige Fixtures sowie automatisierte Vertragstests.
- [ ] Speicherung, Lesen, Export und Backup/Restore bewahren die
      vereinbarte FHIR-Struktur, Provenienz und Verschlüsselungsgrenze.
- [ ] Frische Schema-v2-Einrichtung ist wiederholbar; vorhandene v1-Daten
      werden nicht stillschweigend weiterverwendet.
- [ ] Bestehende Patient-, DocumentReference- und MedicationStatement-
      Abläufe funktionieren im neuen Schema; ungültige Ressourcen werden
      fail-closed abgewiesen.
- [ ] `Attachment.hash` bleibt SHA-256 und wird unverändert exportiert; die
      dokumentierte Sprint-02-Abweichung von FHIR R4 SHA-1 wird nicht als
      vollständige FHIR-Konformität ausgegeben.

## Offline-, Sicherheits- und Regressionsprüfung

- [ ] Die Tests laufen offline mit HL7 FHIR Validator 6.5.17 und den
      gehashten Paketen R4 Core 4.0.1 und Extensions R4 5.2.0; fehlende Assets
      führen sichtbar zum Fehler. Ein Terminologieserver oder Internetzugriff
      ist nicht erforderlich.
- [ ] Consent-, Capability-, Audit- und Outbox-Prüfungen gelten unverändert
      auch für Coverage, Soft Deletes und Exporte.
- [ ] Backup/Restore, Datenbankmigration und Wiederanlauf wurden mit der
      Schema-Version 2 geprüft; v1-Backups werden sichtbar abgewiesen und ein
      fehlgeschlagener Import hinterlässt keine Teiländerung.
- [ ] API-, Schema-, Frontend- und Dokumentationstests sind erfolgreich; der
      Windows-Clean-Environment-Test steht vor finaler Freigabe aus.

## Freigabeentscheidung

- [ ] FHIR-Vertrag und Profile durch die zuständigen Maintainer reviewed
- [ ] Implementierung und Testprotokoll entsprechen exakt dem freigegebenen
      Umfang
- [ ] Keine offenen P0/P1-Fehler, keine unbelegte Konformitätsbehauptung
- [ ] Dokumentation, API-Spezifikation und Roadmap sind aktualisiert

## Umsetzungsprüfung vor Sprintstart

**Stand 2026-12-02:** Der Projekteigentümer hat Sprint 02 im ursprünglichen
Abnahmeabschnitt als freigegeben gekennzeichnet und die unmittelbare Anzeige
importierter Änderungen im Windows-Test bestätigt. Die nachstehend
beschriebenen technischen Nachweise für eine vollständige Sprint- bzw.
Release-Abnahme sind weiterhin offen. Der
Projekteigentümer hat die offenen Entscheidungen zu Testdaten, Schema v2,
Patient DTO, Coverage-Payor, Versicherungsnummer und -land, Soft Delete,
Retention, Validatorreihe, Telefonformat, Dokument-Hash und Windows-Abnahme
getroffen. Diese Zielverträge erweitern den
bereits abgenommenen Drei-Ressourcen-Offline-Slice für Sprint 02; sie ändern
dessen historische Abnahme nicht. Echte Gesundheitsdaten bleiben
ausgeschlossen.

Die Zielverträge liegen unter:

- [Patient-Profil](../../../specifications/fhir/profiles/core_patient_profile.md)
- [Coverage-Profil](../../../specifications/fhir/profiles/core_coverage_profile.md)
- [Validator-Konfiguration](../../../specifications/fhir/validators/validator_configuration.md)
- [Sprint-02-API](../../../specifications/contracts/sprint02_api_contract.md)

Der API-/Datenbank-/Frontend-Implementierungsstart ist freigegeben. Die
Ausführung der gepinnten HL7-Validator-Pakete und die Sprint-Freigabe bleiben
gesperrt, bis alle nachfolgend genannten Validator-Artefakte und Nachweise
vorliegen:

- Die Validator-Version `6.5.17`, Core `4.0.1` und Extensions R4 `5.2.0` sind
  festgelegt. Die Validator-JAR-Prüfsumme ist in
  [validator-lock.md](../../../specifications/fhir/validator-lock.md)
  festgehalten; das R4-Extensionsarchiv liegt vor und wurde lokal gehasht,
  seine Herkunft und die Core-Archivprüfsumme sind nicht verifiziert.
  Ein netzwerkisolierter Validatorstart verlangt zusätzlich Cross-Version-
  und R4-Terminologiepakete, die noch nicht ausgeliefert und vollständig
  geprüft sind; nach deren temporärer Bereitstellung versucht der Validator
  weiterhin `hl7.terminology#null` online aufzulösen.
  Der Java-Runtime-Pin und
  reproduzierbare offline Validator-Läufe stehen ebenfalls noch aus.
- Maschinenlesbare Patient-/Coverage-`StructureDefinition`-, ValueSet- und
  Länder-Extension-Dateien sowie positive/negative Fixture-Paare sind
  angelegt. Ihre Struktur muss noch mit dem gepinnten HL7-Validator und
  Paketsets validiert werden. Sprint-02-OpenAPI JSON/YAML, Migration und
  automatisierte API-/Projektstrukturtests sind vorhanden; diese belegen noch
  keine HL7-Profilkonformität.
- Die Entscheidung, SHA-256 in `Attachment.hash` unverändert zu behalten,
  weicht von FHIR R4 SHA-1 ab. Für diese Attachments darf daher keine
  vollständige FHIR-R4-Konformität behauptet werden; siehe
  [Konformitätsmatrix](../../../specifications/fhir/conformance_matrix.md).
- Der Windows-Clean-Environment-Test ist eine finale Freigabevoraussetzung,
  aber kein Implementierungsstart-Blocker. Offene Sprint-05-Sicherheits- und
  Release-Nachweise bleiben unberührt.

---

# Sprint-Abnahme

## Ursprüngliche Freigabe des Projekteigentümers

Die folgenden Häkchen wurden vom Projekteigentümer auf `main` gesetzt
(Commit `a0a849b`); sie bleiben unverändert dokumentiert:

- [x] Patient FHIR-konform
- [x] Coverage vorhanden
- [x] Validierung aktiv
- [x] Internationale Speicherung

Diese Freigabe und der erfolgreiche Funktionstest sind keine technischen
Nachweise für eine vollständige HL7-FHIR- oder Profilkonformität: die
Implementierung validiert derzeit begrenzt lokal, nicht mit dem gepinnten
HL7-Validator. Insbesondere bleiben die SHA-256-Abweichung für
`Attachment.hash` und die unten aufgeführten Nachweise zu beachten.

## Erweiterte technische Abnahmekriterien

- [ ] Patient und Coverage entsprechen den reviewed Sprint-02-Profilen
- [ ] Coverage CRUD, Patient DTO und FHIR-Bundle-Export sind abgenommen
- [ ] Die vereinbarte Validierung ist aktiv und durch Fixtures belegt
- [ ] Schema-v2-Backup/Restore, Soft Delete und Retention-Verhalten sind geprüft
- [ ] Windows-Clean-Environment-Test bestanden
