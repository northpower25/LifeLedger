# Core Patient Profile

Version: 1.0.0 (Zielversion)  
Status: Sprint-02-Profil; HL7-Validatorprüfung ausstehend  
FHIR: R4 4.0.1  
Owner: VitaFabric / FHIR Governance

Die ausführbare Profildefinition ist
[`core_patient_profile.json`](core_patient_profile.json), mit referenzierten
ValueSets im selben Verzeichnis. Sie ist noch nicht gegen die gepinnten
HL7-Validator-Pakete geprüft und belegt daher keine Konformität. Der derzeit
gültige Implementierungsstand bleibt im
[Slice-Contract](../../contracts/slice/patient.md) beschrieben.

## 1. Zweck und Geltungsbereich

Ein `Patient` repräsentiert eine Person. Alle Gesundheitsdatenzugriffe erfolgen
über VitaFabric, mit Consent und den Capabilities `READ_PATIENT` beziehungsweise
`WRITE_PATIENT`. Die Offline-Testversion verarbeitet ausschließlich explizit
als synthetisch gekennzeichnete Daten. Patientendaten sind Gesundheitsdaten;
FHIR-Payload und personenbezogene Inhalte werden verschlüsselt gespeichert.

## 2. Ressourcenidentität und Name

`resourceType` ist `Patient`; eine gespeicherte Ressource hat eine unveränderliche
logische `id`. Die externe Schnittstelle verwendet ein Patient DTO, nicht
FHIR-JSON. `current_name` wird ohne verlustbehaftete Zerlegung als
`HumanName.text` mit `use: official` gespeichert; jeder Eintrag aus
`previous_names` wird als `HumanName.text` mit `use: old` gespeichert. Damit
bleibt die Eingabe unverändert und es werden keine Vor-/Nachnamen aus einem
Anzeige-String erraten.

Für neue Patienten ist genau ein aktueller Name erforderlich; frühere Namen
sind optional und wiederholbar. Identifier werden in Sprint 02 nicht erfasst.
Dies ist eine projektbezogene Einschränkung des FHIR-Modells.

## 3. Geschlecht und Geburtsdatum

`Patient.gender` ist erforderlich und verwendet ausschließlich `male`,
`female`, `other` oder `unknown`; andere oder fehlende Werte sind
Validierungsfehler.

`Patient.birthDate` ist für neue Ressourcen erforderlich: ein gültiges
Kalenderdatum als `YYYY-MM-DD`; zukünftige Daten sind nicht zulässig.
Unvollständige FHIR-Datumsangaben sind im Profil ausgeschlossen. Der Vergleich
mit zukünftigen Daten verwendet das aktuelle UTC-Kalenderdatum. Für neue
Patienten sind Name, Geburtsdatum und Geschlecht erforderlich. Es gibt keine
Legacy-Datenmigration: vorhandene Entwicklungsdaten dürfen verworfen werden.

## 4. Telekommunikation und Adresse

`Patient.telecom` hat Kardinalität `0..*`. Unterstützte
`ContactPoint.system`-Werte sind `phone` und `email`. Für Telefonnummern gilt
die MVP-Regex `^\+?[0-9 ()\-]{3,30}$`; nationale Nummern sind erlaubt und eine
E.164-Normalisierung ist nicht erforderlich. `ContactPoint.use` ist optional
und darf `home`, `work` oder `mobile` sein (`mobile` ist kein `system`-Wert).
Für E-Mail-Adressen gelten mindestens ein nichtleerer Wert und das
FHIR-Datentyp-/Validatorverhalten; ein gesondertes internationales
Normalisierungsverfahren ist nicht Teil dieses MVP.

`Patient.address` hat Kardinalität `0..*`; unterstützt werden `line` (FHIR
String-Array), `city`, `postalCode` und `country`. Diese Elemente sind optional
und werden als FHIR-Strings gespeichert. Länderwerte werden nicht aus anderen
Adressbestandteilen abgeleitet.

Die Desktopmaske erfasst Straße, Hausnummer, PLZ und Ort offline. Neue
Straßen- und Hausnummerneingaben werden als separate Einträge von `line`
gespeichert; bestehende weitere Adresszeilen bleiben erhalten. Vorhandene
Zeilen werden nicht automatisch in Straße und Hausnummer aufgeteilt. Die
Länderauswahl unterstützt deutsche und englische Namen sowie ISO-3166-1-
Alpha-2-Codes und speichert bei neuen/geänderten Werten den ISO-Code.
Adressbestandteile werden nicht online ergänzt oder gegen eine Datenquelle
geprüft; die Auswahl eines Dienstes und dessen Datenschutz sind später zu
entscheiden. Bestehende unveränderte Länderwerte bleiben erhalten.

## 5. Export und Validierung

Vorgesehen sind FHIR-JSON als einzelne Ressource und als Bestandteil eines
`Bundle` vom Typ `collection`. Vor Persistierung müssen Struktur,
Kardinalitäten, Datentypen, Geschlechtscode und Geburtsdatum validiert werden.
Eine syntaktisch zulässige Ressource ist nicht automatisch gegen ein
veröffentlichtes Profil validiert. Validator, Offline-Pakete und
Fehlerbehandlung: [Validator-Konfiguration](../validators/validator_configuration.md).

## 6. Externes DTO und internes FHIR

```json
{
  "id": "patient-001",
  "active": true,
  "current_name": "Max Mustermann",
  "previous_names": [],
  "birth_date": "1985-03-10",
  "gender": "male",
  "telecom": [],
  "addresses": []
}
```

Das DTO ist die externe API-Form. Intern wird es auf FHIR `Patient` abgebildet;
`birth_date` wird zu `birthDate`, `current_name`/`previous_names` zu den oben
definierten `HumanName`-Elementen und `addresses` zu `Patient.address`.
Schreiboperationen müssen weiterhin `synthetic: true` verlangen. Die
kanonische Profil-URL und ausführbare positive/negative Validator-Fixtures
müssen vor dem Konformitätsnachweis veröffentlicht werden.

FHIR-R4-Referenzen: [Patient](https://hl7.org/fhir/R4/patient.html),
[ContactPoint](https://hl7.org/fhir/R4/datatypes.html#ContactPoint).
