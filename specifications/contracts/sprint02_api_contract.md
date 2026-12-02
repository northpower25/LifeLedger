# Sprint 02 API Contract

Version: 1.0.0 (Zielversion)  
Status: Projekteigentümer-Freigabe dokumentiert; technische Release-Nachweise offen

Owner: VitaFabric / Platform API

Dieser Vertrag erweitert die bestehenden Slice-API-Endpunkte. Das generierte
[OpenAPI-Artefakt](../../docs/implementation/openapi.json) enthält bereits
die Sprint-02-Routen; HL7-Validator-Integration und technische Release-Abnahme
sind offen. Er ersetzt nicht
[RFC-0016](../../rfc/0016-platform-api-contract-standards.md). FHIR-R4-Profile:
[Patient](../fhir/profiles/core_patient_profile.md) und
[Coverage](../fhir/profiles/core_coverage_profile.md). Nur synthetische Daten.

## 1. Zieloperationen

Alle Operationen sind lokal über `/api/v1` vorgesehen. Die angefragten
Coverage-Operationen sind:

| Methode und Pfad | Ziel | Capability |
| --- | --- | --- |
| `POST /api/v1/patients` | Patient DTO anlegen | `WRITE_PATIENT` |
| `GET /api/v1/patients` | Patient DTOs auflisten | `READ_PATIENT` |
| `GET /api/v1/coverages/{id}` | einzelne Coverage lesen: `200`, `404` | `READ_COVERAGE` |
| `GET /api/v1/coverages?beneficiary_id={id}` | Coverage für einen Patienten auflisten | `READ_COVERAGE` |
| `GET /api/v1/patients/{id}/coverage-dates` | lokale Anlage- und Stornozeitpunkte der Versicherungen | `READ_COVERAGE` |
| `POST /api/v1/coverages` | Coverage anlegen | `WRITE_COVERAGE` |
| `PUT /api/v1/coverages/{id}` | Coverage vollständig ersetzen | `WRITE_COVERAGE` |
| `DELETE /api/v1/coverages/{id}` | Coverage soft-deaktivieren | `WRITE_COVERAGE` |
| `DELETE /api/v1/documents/{id}` | DocumentReference als fehlerhaft markieren | `WRITE_DOCUMENT` |
| `GET /api/v1/patients/{id}` | Patient DTO lesen | `READ_PATIENT` |
| `PUT /api/v1/patients/{id}` | Patient DTO vollständig ersetzen | `WRITE_PATIENT` |
| `DELETE /api/v1/patients/{id}` | Patient soft-deaktivieren | `WRITE_PATIENT` |
| `GET /api/v1/export/fhir` | FHIR-Collection-Bundle exportieren | Leserechte und Consent für alle enthaltenen Typen |

FHIR bleibt das kanonische interne Modell. Die Patient-API gibt ein DTO zurück:
`id`, `active`, `current_name`, `previous_names`, `birth_date`, `gender`,
`telecom` und `addresses`. `current_name` und frühere Namen werden ohne
verlustbehaftete Aufteilung als FHIR HumanName.text abgebildet. `telecom`-Einträge
enthalten `system`, `value` und optional `use`; Address-Einträge enthalten
optionale `line` (String-Array), `city`, `postalCode` und `country`.
DTO-Schreiboperationen verlangen `synthetic: true`. `PUT` ist vollständiger
Ersatz; nicht angegebene optionale Listen werden leer. `DELETE` bedeutet in
Sprint 02 Soft Delete. Die bisherigen Entwicklungsdaten können verworfen
werden; es wird keine Abwärtskompatibilität für API-Clients zugesichert.

Coverage-CRUD verwendet FHIR-R4-Coverage als Request-/Response-Modell. Die
Anfrage ist `{ "resource": <Coverage>, "synthetic": true }`; die Antwort ist
die FHIR-Ressource. Der `payor` wird mit mindestens einem `Reference.display` übermittelt, ohne
Organization-Referenz. Schreiboperationen erfordern `synthetic: true` als
Transportfeld außerhalb der FHIR-Ressource und mappen es auf die bestehende
synthetische Kennzeichnung. Die Versicherungsnummer wird in
`Coverage.identifier` mit
`system=urn:lifeledger:coverage:insurance-number` abgebildet. Das
Versicherungsland wird über die profilierte Extension
`urn:lifeledger:fhir:StructureDefinition:coverage-country` (Version 1.0.0,
`valueString`, ISO-3166-1-alpha-2) übertragen. `PUT` ist vollständiger Ersatz.
Der separate Metadaten-Endpunkt liefert je Versicherung `id`, `created_at`
und `cancelled_at` (UTC-Zeitstempel bzw. `null`, wenn nicht sicher bekannt).
Er ermittelt den Zeitpunkt des aktuellen Stornozustands aus dem Audit; alte
Audit-Einträge ohne ausreichende Statusinformation führen zu `null`, nicht zu
einem geschätzten Datum. `PUT`-Statuswechsel und `DELETE` sind berücksichtigt.
API-Fehler folgen dem RFC-0016-Fehlermodell: `400` Validierungsfehler, `401`
nicht authentifiziert, `403` Consent/Capability verweigert, `404` nicht
verfügbar, `409` Konflikt, `500` interner Fehler. Fehlerkörper enthalten
stabilen Code, lokalisierbaren Schlüssel und opake Korrelations-ID. Feldschemas
und Response-Details werden im OpenAPI-Artefakt präzisiert.

Patient-Delete setzt `Patient.active=false`; Coverage-Delete setzt
`Coverage.status=cancelled`; DocumentReference-Delete setzt
`DocumentReference.status=entered-in-error`. Physisches Löschen und
automatische Retention sind ausgeschlossen. Jeder Soft Delete erzeugt Audit
und `FHIR_DELETED` (Outbox-Name `fhir.deleted.v1`). MedicationStatement-Delete
ist nicht Teil dieses API-Vertrags. Verknüpfte Ressourcen bleiben erhalten;
erweiterte Cascade-Regeln sind nicht Teil des Sprints.
Wiederholte DELETE-Anfragen bleiben idempotent und emittieren kein zweites
Zustandsänderungsereignis. GET- und Exportoperationen enthalten auch
deaktivierte/abgebrochene Ressourcen, damit ihr Zustand nachvollziehbar bleibt.

## 2. FHIR-Export

Die Ausgabe ist ein FHIR-R4-`Bundle` vom Typ `collection` mit `Patient`,
`Coverage`, `DocumentReference` und `MedicationStatement`. Sprint 02 exportiert
alle Ressourcen des lokalen Owners ohne Filter, einschließlich soft-gelöschter
Ressourcen. `entry.fullUrl` wird als
`urn:uuid:<resource-id>` gesetzt, interne Referenzen bleiben FHIR-Referenzen.
Coverage Payors enthalten nur `Reference.display`, keine Organization-
Ressource. Der Export ist atomar hinsichtlich Autorisierung: fehlt Consent
oder Lesefähigkeit für einen enthaltenen Ressourcentyp, wird der gesamte
Export verweigert und kein partielles Bundle geliefert.
Im Export enthält `DocumentReference.content.attachment.hash`
SHA-256. Der Hash wird beim Export unverändert übernommen. Dies ist die
ausdrückliche Sprint-02-Ausnahme von FHIR R4 Attachment.hash (SHA-1), ohne
Rekalkulation oder Migration; siehe
[Validator-Konfiguration](../fhir/validators/validator_configuration.md).

## 2a. FHIR-Import

`POST /api/v1/import/fhir/preview` nimmt `{"content": "<FHIR-JSON>"}` an;
`POST /api/v1/import/fhir/commit` nimmt eine Vorschau-ID und für jeden
unterstützten Ressourcen-Kandidaten eine explizite Aktion (`new`, `merge` oder
`skip`) an. Die Desktop-App stellt Dateiauswahl, Vorschau, Konfliktfelder und
Ergebnisübersicht bereit. Einzelressourcen und FHIR-R4-Bundles sind erlaubt.
Der Import ist auf 20 MiB und 500 Ressourcen begrenzt; ein eingebetteter
Dokumentanhang darf höchstens 10 MiB groß sein.

Unterstützt werden `Patient`, `Coverage`, `MedicationStatement` und
`DocumentReference`. Andere Ressourcentypen werden gezählt, übersprungen und
als Warnung angezeigt. Nicht abgebildete Felder erzeugen ebenfalls Warnungen;
sie werden nicht automatisch in das lokale DTO übernommen. Fehlendes JSON,
ungültige Pflichtwerte der unterstützten Ressourcen und nicht auflösbare
Patientenreferenzen weisen die Vorschau zurück. Ein Patient in einem Bundle
kann über `entry.fullUrl` referenziert werden; ansonsten muss die Referenz auf
einen vorhandenen lokalen Patientendatensatz zeigen. Externe Organisationen
werden nicht nachgeladen. Bei einer Coverage ohne lokale Länder-Extension oder
lokale Versicherungsnummer wird kein VitaFabric-Coverage-Profil behauptet.

Patienten werden anhand von Name und Geburtsdatum als mögliche Konflikte
angezeigt; es gibt keine automatische Zusammenführung. Der Benutzer muss bei
jedem Treffer ausdrücklich Neu, Zusammenführen oder Überspringen wählen.
Bei einer Zusammenführung werden alle abweichenden Feldwerte mit lokalem und
importiertem Wert angezeigt. Für jedes abweichende Feld muss der Benutzer
ausdrücklich „Vorhandenen Wert beibehalten“ oder „Importwert übernehmen“
wählen; ohne vollständige Feldentscheidungen ist der Commit gesperrt.
Zusammenführungen übernehmen ausschließlich Felder, für die der Importwert
gewählt wurde. Nach erfolgreichem Commit lädt die Desktop-App die
Patientenliste und die Daten des ausgewählten Patienten erneut; das
Patientenformular wird ohne erneute Anmeldung aktualisiert. Dabei können
ungespeicherte Formulareingaben überschrieben werden. Scheitert die
Aktualisierung, bleibt der erfolgreiche Import gespeichert und die App zeigt
einen Fehler an. Coverage-Konflikte werden über Identifier,
MedicationStatement-Konflikte über
Ressourcen-ID oder Identifier und DocumentReference-Konflikte über
Ressourcen-ID oder Attachment-Hash gefunden. Ein identischer Dokument-Hash
wird zur Vermeidung eines Duplikats zwingend übersprungen. Wiederholte
Feldeinträge werden nicht nach Array-Position zusammengeführt: eine eindeutige
fachliche Zuordnung wird verwendet, bei Mehrdeutigkeit bleibt der Eintrag
separat.

Mehrere Coverage-Ressourcen in derselben Datei dürfen trotz gleicher
Versicherungsnummer eigenständige Datensätze sein, etwa bei unterschiedlichen
Statuswerten. Sie werden mit einer Warnung getrennt vorgeschlagen. Vorhandene
Coverage-Treffer erscheinen jeweils zur ausdrücklichen Auswahl; „Neu anlegen“
bleibt auch bei bereits angezeigten Treffern möglich. Bei „Neu anlegen“ wird
eine neue Vorschau verlangt, wenn sich die Treffermenge oder ein angezeigter
Treffer geändert hat; bei „Zusammenführen“ wird das gewählte Ziel geprüft.
Ein vorhandener Datensatz darf beim Zusammenführen nicht unbemerkt einem
anderen Patienten zugeordnet werden; bei unterschiedlicher Zuordnung wird der
gesamte Import mit `import_patient_mismatch` abgebrochen.

Eingebettete Attachments werden lokal dekodiert und auf 10 MiB begrenzt.
Remote-URLs werden weder abgerufen noch validiert; sie bleiben als URL erhalten
und werden in der UI als offline nicht verfügbar markiert. Nicht unterstützte
Viewer-MIME-Typen werden aufbewahrt, aber nicht geöffnet. Hashes für importierte
Inline-Dokumente werden lokal als SHA-256 berechnet; abweichende Quellhashes
werden als Warnung gemeldet.

Vorschauen sind pro Owner höchstens zehn Minuten im Prozessspeicher gültig,
werden bei Neustart verworfen und beim Commit einmalig verbraucht. Fehler im
Commit rollen alle Ressourcen-, Audit- und Outbox-Änderungen zurück; danach ist
eine neue Vorschau erforderlich. Consent und Capability werden für Lesen,
Referenzauflösung und Schreiben serverseitig geprüft. Jeder Importversuch
erzeugt ein Audit; erfolgreiche Ressourcen folgen zusätzlich dem bestehenden
`FHIR_CREATED`-/`FHIR_UPDATED`-Audit und Outbox-Vertrag. Importquelle,
Zeitstempel, Original-ID und Import-ID liegen im verschlüsselten
LifeLedger-Provenienzumschlag. Es wird keine FHIR-`Provenance`-Ressource
erzeugt.

Die aktuelle Implementierung verwendet einen begrenzten lokalen Parser und
Normalisierer, **nicht** den gepinnten HL7 FHIR Validator. Die Vorschau ist
daher keine vollständige FHIR-R4- oder Profilvalidierung. Der Validator-
Offline-Nachweis bleibt vor Sprintfreigabe erforderlich; SHA-256 in
`Attachment.hash` bleibt die dokumentierte FHIR-R4-Abweichung.

## 3. Consent, Capability und Audit

Der Pfad lautet Identität → Consent → Capability → VitaFabric-Ressource.
Jeder Schritt muss erfolgreich sein; andernfalls wird Zugriff verweigert.
VitaFabric prüft dies serverseitig für jeden betroffenen Ressourcentyp und
jede Operation. Consent und Capability gelten auch für Export und Delete.

Alle Zielendpunkte erzeugen ein Audit mit Actor, Zeitstempel, Operation,
Ressourcenkategorie und Ergebnis; keine Patientendaten oder Secrets in Audit-
Metadaten. Erfolgreiche Mutationen, Audit und Outbox werden atomar gespeichert.
Für nicht authentifizierte Ablehnungen wird ein anonymer Actor-Identifier
verwendet; es werden keine Gesundheitsdaten protokolliert.

## 4. Fehler und Ereignisse

Verbindlich sind `400` Validierungsfehler, `401` nicht authentifiziert,
`403` Consent/Capability verweigert, `404` nicht gefunden, `409` Konflikt und
`500` interner Fehler. RFC-0016 verlangt stabile Codes, lokalisierbare
Schlüssel und opake Korrelations-IDs. Die Sprint-02-OpenAPI 3.1-Spezifikation
definiert diese Antworten; unbefugten Clients wird die Existenz fremder
Ressourcen nicht offengelegt.

Fachlich sind `FHIR_CREATED`, `FHIR_UPDATED`, `FHIR_DELETED` vorgesehen.
VitaFabric verantwortet die FHIR-Ereignisse; der bestehende Event-Vertrag
verwendet versionierte Namen `fhir.created.v1`, `fhir.updated.v1`,
`fhir.deleted.v1`. Der Event-Envelope und die atomare Outbox-Persistenz folgen
dem [Event-Vertrag](contract_event_bus_v1.md). Die bestehende Outbox ist kein
Nachweis eines vollständigen Event Bus mit Replay; Replay ist nicht Teil dieses
Sprints.

## 5. Datenbank, Backups und Abnahme

Es existieren keine produktiven Daten. Alle bisherigen Datenbestände und
Backups sind synthetische Entwicklungs-/Testdaten und dürfen verworfen werden.
Schema Version 2 benötigt keine Transformation älterer Daten oder Backups.
`002_sprint02_migration.sql` fügt ausschließlich neue Tabellen/Strukturen
hinzu und enthält keine Payload-Transformation. Bei einer Neuinstallation
wird das leere Basisschema 001 angelegt und anschließend Migration 002
angewandt. Ein vorhandenes v1-Datenverzeichnis wird nicht automatisch
migriert oder gelöscht; es muss vor der v2-Nutzung explizit verworfen und
frisch angelegt werden. Neu eingerichtete Owner erhalten die Coverage-Consent-
und Capability-Grants.

Neue Ressourcen bleiben in verschlüsselten FHIR-Payloads, und Backup/Restore
umfasst die neuen Tabellen. Backup- und Restore-Tests gelten für Schema v2;
alte Schema-v1-Backups werden explizit als nicht unterstützt abgelehnt.

## 6. Abnahme und verbleibende Validator-Arbeit

Pflicht: Coverage-CRUD, Patienten-Erweiterung und deren CRUD-Scope,
Bundle-Export, Profilvalidierung, Migration, Backup, Restore, Offline-
Validierung und Test auf sauberem Windows-System. Positive und negative Autorisierungs-, Referenz- und
Validierungsfälle sind einzubeziehen. Der Windows Clean Environment Test ist
Freigabekriterium, aber kein Blocker für Implementierung und lokale Tests.

Gepinnt sind HL7 Validator `6.5.17`, `hl7.fhir.r4.core#4.0.1` und
`hl7.fhir.uv.extensions.r4#5.2.0`; der Validator-JAR-Hash ist in der
[Lockdatei](../fhir/validator-lock.md) eingetragen. Entpackte Pakete liegen vor;
die Core-Archivprüfsumme und Herkunft sind nicht verifiziert. Die freigegebene
R4-Variante wurde bereitgestellt und lokal gehasht; ein Registerabgleich fehlt.
Der Validator benötigt zudem Cross-Version- und R4-Terminologiepakete. Das
R4-Terminologiearchiv liegt im Repository, ist aber ebenso wie die temporär
bereitgestellten Cross-Version-Dateien noch nicht für die Anwendung
bereitgestellt und vollständig lizenzgeprüft. Nach temporärer Bereitstellung versucht er weiterhin
`hl7.terminology#null` online aufzulösen. Die
Java-Runtime und ein erfolgreicher Offline-Lauf der
vorhandenen Profile und positiven/negativen Fixtures fehlen noch. Diese Lücken
blockieren nicht die Datenmodell-, API-, Frontend- und Migrationsarbeit,
blockieren aber den Nachweis der Offline-Profilvalidierung und die Sprint-
Freigabe.
