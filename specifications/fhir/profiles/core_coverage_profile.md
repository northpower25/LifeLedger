# Core Coverage Profile

Version: 1.0.0 (Zielversion)  
Status: Sprint-02-Profil; HL7-Validatorprüfung ausstehend  
FHIR: R4 4.0.1  
Owner: VitaFabric / FHIR Governance

Dieses Dokument hält den Sprint-02-Zielumfang einschließlich `Coverage` fest
und erweitert damit den historischen
[Offline-Slice](../../../docs/implementation/first-offline-slice.md).
RFC-0013 bleibt als übergeordneter MVP-Katalog zur formellen Governance-
Aktualisierung vorgemerkt. Die ausführbare Profildefinition ist
[`core_coverage_profile.json`](core_coverage_profile.json); Länder-Extension
und ValueSet-Definitionen liegen in
[`../extensions/coverage-country.json`](../extensions/coverage-country.json)
und den benachbarten ValueSet-Dateien. Die Profile sind noch nicht gegen die
gepinnten HL7-Validator-Pakete geprüft.

## 1. Zweck und Kardinalitäten

`Coverage` beschreibt Versicherungsdeckung; pro Patient sind `0..*` Ressourcen
vorgesehen. Die gespeicherte Ressource besitzt eine `id`. Folgende Elemente
sind erforderlich:

| FHIR-Pfad | Kardinalität | Zielregel |
| --- | --- | --- |
| `Coverage.status` | `1..1` | `active`, `cancelled`, `draft`, `entered-in-error` |
| `Coverage.beneficiary` | `1..1` | Referenz auf den zugeordneten `Patient` |
| `Coverage.payor` | `1..*` | Mindestens ein `Reference.display` mit Versicherernamen |
| `Coverage.identifier` | `1..1` | Versicherungsnummer mit festem `system` |
| Coverage-Länder-Extension | `1..1` | ISO-3166-1-alpha-2-Ländercode |

`relationship`, `type`, `class` und `period` sind optional. Mindestens ein
Payor ist erforderlich; ein fehlender Beneficiary, Payor, Identifier oder
Ländercode und ein ungültiger Status werden abgewiesen. Der Beneficiary muss im
freigegebenen lokalen Datenbestand existieren und dem Owner zugänglich sein.

Der Versicherer wird ausschließlich als eingebetteter `Reference.display`
gespeichert. Ein `Reference.reference` und eine referenzierte `Organization`
sind nicht erforderlich; für Versicherer gibt es keine Tabelle, API oder
Referential Integrity. Dies ist absichtlich display-only und für eine spätere
Migration auf Organization-Ressourcen offen. Es werden keine
Organization-Ressourcen implementiert.

## 2. Beziehung und Versicherungsinformationen

`relationship`, `type`, `class` und `period` bleiben optionale FHIR-Elemente.
`relationship` verwendet das FHIR-R4-CodeSystem
`http://terminology.hl7.org/CodeSystem/subscriber-relationship`; im Sprint
unterstützte Codes sind `self`, `spouse`, `child`, `parent` und `other`.
Unbekannte Codes werden im strikten Profil abgewiesen. Das CodeSystem muss als
FHIR-R4-Paket offline mitgeliefert und durch Fixtures geprüft werden.

Die Versicherungsnummer wird in `Coverage.identifier` gespeichert. Im
Sprint-02-Profil ist `system` fest auf
`urn:lifeledger:coverage:insurance-number` gesetzt; `value` enthält die
Versicherungsnummer. Sie wird als sensibles Gesundheitsdatum verschlüsselt
und darf nicht in Logs oder Audit-Payloads erscheinen.

Das Versicherungsland wird als FHIR-Extension mit der kanonischen URL
`urn:lifeledger:fhir:StructureDefinition:coverage-country`, Version `1.0.0`,
und `valueString` gespeichert. Der Wert muss ein ISO-3166-1-alpha-2-Code in
Großschreibung sein. Die Extension-Definition ist als maschinenlesbare
`StructureDefinition` vorhanden; sie wird offline mit dem Profil ausgeliefert
und benötigt keinen Terminologieserver.

Die bestehende Projekt-Extension
`urn:lifeledger:synthetic-data` mit `valueBoolean: true` kennzeichnet jede
synthetische Coverage. Inbound-API-Anfragen transportieren dieses Flag
außerhalb der FHIR-Ressource und mappen es auf diese Extension.

## 3. Datenschutz und Zugriff

Versicherungsdaten sind sensible Gesundheits-/Versicherungsdaten, Risikostufe
hoch. Lesen benötigt aktiven Consent und `READ_COVERAGE`; für die angefragten
Create-, Update- und Delete-Operationen ist zusätzlich `WRITE_COVERAGE`
erforderlich. Neue Owner erhalten die vereinbarten Grants; eine Migration
bestehender Owner entfällt, da es keine produktiven Daten gibt und v1-Daten
verworfen werden dürfen. Widerruf, Audit, Provenienz und Outbox folgen dem
API-/Migrationsvertrag. Payloads werden wie andere Gesundheitsressourcen
verschlüsselt.

## 4. Export und Validierung

FHIR JSON als Einzelressource und im `Bundle` vom Typ `collection` ist
vorgesehen. Struktur, Kardinalitäten, Codes, Typ und Auflösbarkeit der
Referenzen sind nach dem freigegebenen Profil zu prüfen. Validator-Paket-
Prüfsummen und der HL7-Validatorlauf fehlen noch.

## 5. Synthetisches Beispiel

```json
{
  "resourceType": "Coverage",
  "id": "coverage-001",
  "status": "active",
  "identifier": [
    {
      "system": "urn:lifeledger:coverage:insurance-number",
      "value": "SYNTHETIC-123"
    }
  ],
  "beneficiary": { "reference": "Patient/patient-001" },
  "payor": [{ "display": "Synthetischer Versicherer" }],
  "extension": [
    {
      "url": "urn:lifeledger:fhir:StructureDefinition:coverage-country",
      "valueString": "DE"
    },
    {
      "url": "urn:lifeledger:synthetic-data",
      "valueBoolean": true
    }
  ]
}
```

Der Anzeigename ist die vollständige lokale Payor-Repräsentation. Er ist keine
Referenz auf eine Organization und wird nicht automatisch verknüpft.
Versicherungsnummer und Land sind eigenständige FHIR-Werte und werden nicht
daraus abgeleitet. Ausführbare positive und negative Fixtures sind Teil der
Sprint-Abnahme.

Die Desktopanzeige zeigt Versicherer und Versicherungsnummer sowie das lokale
Anlagedatum und bei stornierten Versicherungen das Stornodatum. Diese
Zeitangaben sind lokale Metadaten, keine nachträglich erfundenen FHIR-
Coverage-Felder: das Anlagedatum stammt aus der Datenbank, der Beginn des
aktuellen Stornozustands aus dem verschlüsselten Audit. Ist dieser für einen
Bestandsdatensatz nicht sicher bestimmbar, erscheint „Unbekannt“. Die Audit-
und Datenbankdaten sind Bestandteil von Backup/Restore.

FHIR-R4-Referenz: [Coverage](https://hl7.org/fhir/R4/coverage.html).
