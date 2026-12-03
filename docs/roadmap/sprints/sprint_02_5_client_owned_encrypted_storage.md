# Sprint 02.5 - Client-Owned Encrypted Storage

**Status: am 03.12.2026 auf Wunsch des Owners nach erfolgreichem Windows-Test
unter Vorbehalt abgeschlossen.** Die ursprünglichen Abnahmekriterien sind
nicht sämtlich erfüllt; die unten aufgeführten Restarbeiten und Sicherheits-
Gates bleiben verbindlich offen. Sprint 03 kann auf der freigegebenen
Architektur fortgesetzt werden. Dies ist weder ein Maintainer Security Review
noch eine Freigabe für Beta, Produktivbetrieb oder echte Gesundheitsdaten.

## Ziel

Eine getestete und überprüfte Grundlage schaffen, auf der LifeLedger Daten
lokal und optional synchronisiert speichert, ohne Storage zur Quelle der
Wahrheit oder Storage-Administratoren zu Datenlesern zu machen. VitaFabric
bleibt Eigentümer der Gesundheitsdatenlogik; nur ein entschlüsselungsfähiger
Client kann Gesundheitsdaten im Klartext lesen und migrieren.

## Verbindliche Entscheidungen

- SQLite bleibt die Referenzdatenbank des lokalen Slices.
- SQLite mit SQLCipher 4.17.0 Community Edition ist die ausgewählte und für
  Sprint 02.5 freigegebene Referenzlösung. SQLCipher ist im lokalen
  Datenbankzugriff und Windows-Testclient integriert; dies ist keine
  Releasefreigabe.
- SQLite SEE wird aktuell nicht beschafft.
- Datenobjekte und Backupobjekte verwenden AES-256-GCM.
- Dokument-, Backup- und Synchronisationsobjekte verwenden AES-256-GCM.
- Die Datenbank darf ein etabliertes Verschlüsselungsverfahren mit
  kryptografischem Integritätsschutz verwenden; AES-256-GCM ist für
  Datenbankseiten nicht vorgeschrieben.
- Storage ist eine austauschbare Infrastrukturkomponente ohne
  Gesundheitslogik. Storage-Adapter speichern verschlüsselte Datenobjekte,
  verschlüsselte fachliche Metadaten und die für Routing/Versionierung
  notwendigen Versionsmarker. FHIR, Consent, Provenienz und
  Zugriffsentscheidungen verbleiben bei VitaFabric.
- Unvermeidbare Transportfelder (z. B. opake Objekt-ID/-Kategorie,
  Versionskennung und begründete Größen-/Zeitangaben) sind auf das Minimum zu
  beschränken, einzeln zu begründen und dürfen keine Gesundheitssemantik
  offenlegen. Der Owner hat diese begrenzte Sichtbarkeit am 03.12.2026
  bestätigt. Klartextinhalte, Dokumententitel, Dateinamen,
  Patienten-/Medikationsnamen und Schlüssel bleiben verborgen.
- Backups dürfen ausschließlich verschlüsselte DEK-Wrapper für
  Backup-Passphrase und Backup Recovery Secret enthalten. Klartext-DEKs,
  Passwörter, Recovery Secrets, TOTP-Secrets und Windows Hello-Secrets sind
  unzulässig. Der Backup-Passphrase-Wrapper und AES-256-GCM-Payload sind im
  Desktop-Backupformat v3 umgesetzt; der Recovery-Secret-Wrapper und weitere
  Windows- und Ausfalltests fehlen noch.
- Alle autorisierten, entschlüsselungsfähigen Clients sind gleichberechtigte
  Datenautoren; kein einzelnes Primärgerät ist maßgeblich. VitaFabric löst
  Konflikte nach dem versionierten Konfliktvertrag.
- Migrationen erfolgen ausschließlich clientseitig nach erfolgreicher
  Entschlüsselung. Server-/Storage-Upgrades migrieren keine Inhalte implizit.
- Dokumente, PDFs, Bilder und spätere DICOM-Dateien werden als verschlüsselte
  Objekte gespeichert und über FHIR `DocumentReference` referenziert.
- VitaFabric bleibt der einzige Gesundheitsdatenpfad und besitzt FHIR-
  Verträge, Validierung, Provenienz, Autorisierung und Konfliktbehandlung.

## Umfang

1. Das bereits entschiedene Multi-Device-Peermodell im Sync- und Konflikt-
   Vertrag durchgängig abbilden: kein Primärgerät, Konfliktentscheidung durch
   VitaFabric nach dem versionierten Konfliktvertrag.
2. SQLite-Optionen anhand dokumentierter Kryptografie, Integritätsschutz,
   Lizenz, Build-/Packaging-Eignung auf Windows, Performance, Backup/Restore
   und Upgrade-Unterstützung vergleichen. SQLCipher 4.17.0 wurde ausgewählt;
   die Korrektur des in 4.12.0 gemeldeten Integritätsprüfungsproblems ab
   4 GiB muss im konkreten Build nachgewiesen werden.
3. Für die ausgewählte Engine nachweisen, welche Inhalte in DB, WAL,
   Rollback-Journalen, SHM, temporären Dateien, Snapshots und Crashartefakten
   liegen. Sensitive Daten müssen geschützt sein; nicht verschlüsselte
   Artefakte sind zu verhindern oder nachweislich frei von sensiblen Inhalten.
4. Clientseitige Schlüsselbereitstellung und Bootstrapping spezifizieren,
   damit die verschlüsselte Datenbank vor erfolgreicher Authentifizierung
   geöffnet werden kann, ohne einen DEK-Unwrap als Login-Nachweis zu werten.
5. Versionierte AES-256-GCM-Envelope-Verträge für Daten- und Backupobjekte,
   Nonce-/Tag-Verwendung, AAD, Integritätsfehler, Schlüsselhüllen, Rotation
   und Offline-Recovery festlegen.
6. Sync-Metadaten minimieren und für jedes sichtbare Feld den Zweck
   dokumentieren. Zeitstempel/Objektgrößen nur aufnehmen, wenn nötig;
   Gerätekennungen opak/pseudonym halten. Keine Klartext-Gesundheitsdaten,
   Schlüssel, Dateinamen oder Dokumententitel an Storage übergeben.
7. Objektmodell für Dokumente sowie FHIR `DocumentReference` so festlegen,
   dass auch Resource, Titel, Patientenzuordnung, Provenienz und Hash nicht
   unverschlüsselt im Remote-Storage offengelegt werden.
8. Clientseitige Datenmigration, Versionierung, Rollback/Abbruch und Verhalten
   bei Server-/Storage-Upgrades spezifizieren. Dies hebt die Sprint-03-
   Entscheidung gegen Legacy-Migrationen synthetischer Testinstallationen
   nicht auf.

## Abnahmekriterien

- Security-, Backup-, DocumentReference-, VitaFabric-, Zero-Knowledge- und
  Deployment-Verträge sind widerspruchsfrei und versioniert.
- Die konkrete Open-Source-DB-Engine ist aufgrund eines dokumentierten
  Vergleichs ausgewählt oder mit präziser Begründung blockiert; es wird keine
  SEE-Lizenz gekauft.
- Windows-Build und Offline-Tests belegen DB-Integritätsschutz, Verschlüsselung
  sensibler DB-Artefakte, Fail-Closed-Verhalten bei Manipulation/falschem
  Schlüssel und unveränderte Objekt-/Backup-GCM-Anforderungen.
- Ein Storage-/Server-Upgrade erzeugt keine Datenmigration. Eine Migration
  läuft nur clientseitig, nach erfolgreicher Entschlüsselung, und bleibt bei
  Abbruch wiederherstellbar.
- Tests belegen, dass Storage-Backend und Administrator kein Objekt
  entschlüsseln können und keine Schlüssel oder Klartext-Gesundheitsdaten
  erhalten.
- Dokumentenobjekte sind verschlüsselt; `DocumentReference` bleibt fachlich
  VitaFabric-eigen und ist nicht als Klartext-Backend-Metadatum exponiert.
- Performance wird auf dem bereits festgelegten Windows-Referenzsystem
  gemessen; kein Kryptografie- oder Integritätsschutz wird zur Erfüllung der
  Budgets abgeschwächt.

## Nicht im Umfang

- Keine Umsetzung von Windows Hello, Recovery-Codes oder
  Authentifizierungswechseln (Sprint 03).
- Keine Cloud-/Sync-Produktimplementierung und kein Serverzugriff auf
  Gesundheitsdaten im Klartext.
- Keine Migration produktiver Daten oder Legacy-Migration synthetischer
  Testdaten.
- Keine Beschaffung von SQLite SEE.

## Abhängigkeit zu Sprint 03

Der Owner hat den Sprint nach dem Windows-Test unter Vorbehalt abgeschlossen;
Sprint 03 kann fortgesetzt werden. Offene Sicherheits- und Engineering-Gates
gelten für die jeweils betroffenen Arbeiten und Releases weiter. Der
technische Entwurf für den DEK,
Credential-Wrapper, Bootstrapping und Recovery muss die hier freigegebenen
Objekt-, Datenbank- und Client-Migrationsverträge einhalten. Sprint 03 darf
seine synthetischen Testinstallationen weiterhin nur nach ausdrücklicher
Bestätigung neu initialisieren.

## Aktueller Implementierungsstand

- Der aktuelle Entwicklungsstand speichert importierte Dokumente als
  separate AES-256-GCM-Blobs; die Datenbank enthält verschlüsselte
  `DocumentReference`-Metadaten und opake Blob-IDs. Soft Delete behält die
  Blobs. Das Original am Importort bleibt unverändert. Direkter Dokumentimport
  erlaubt bis 100 MiB; FHIR-Import behält seine eigenen kleineren Grenzen.
- Desktop-Backup v3 schreibt Datenbank und zugehörige Blobs dateibasiert,
  verschlüsselt und auf bis zu 10 GiB begrenzt. Es prüft Referenzen, Größe und
  Hash und lehnt fehlende oder manipulierte Blobs ab. Beim Restore werden
  authentifizierte verschlüsselte Dateien zwischengespeichert und alle
  Referenzen vor Veröffentlichung geprüft. Nicht referenzierte ältere Blobs
  bleiben für Abbruch- und Rollback-Sicherheit erhalten; sie belegen Speicher.
  Linux-End-to-End- und Prozessabbruchtests sowie Windows-CI-Tests wurden
  ausgeführt; ein echter 10-GiB-Lauf steht noch aus.
  Backup und Restore benötigen ausreichend freien Speicher für Staging; der
  Restore liest das Backup zur Authentifizierung zweimal.
- Produktive Backend-DB-Verbindungen verwenden das gebaute `sqlcipher3`
  DB-API-Modul, SQLCipher 4.17.0, 256-Bit-DEK, `temp_store=MEMORY` sowie
  SQLCipher-/SQLite-Integritätsprüfungen. Linux und der Windows-CI-Lauf
  47200510941 haben Backendtests und die Windows-Sidecar-Paketierung bestanden.
- Ein separates lokales Bootstrap-JSON enthält einen
  Argon2id/AES-256-GCM-DEK-Wrapper. Es öffnet die DB, erzeugt aber keine
  Sitzung. Passwort, TOTP und Replay-Schutz werden unabhängig geprüft.
- Backup v3 verpackt einen SQLCipher-verschlüsselten Snapshot und Blobs
  zusätzlich mit AES-256-GCM und einem Argon2id-geschützten DEK-Wrapper.
  Wiederherstellung und Austausch der lokalen DB sind umgesetzt; der Recovery-Secret-Wrapper
  fehlt. Der Owner hat ein dauerhaftes Secret pro Profil gewählt, nicht
  separate Secrets pro Backup. Erzeugung, sichere Anzeige, Rotation und
  Recovery mit neuer Passwort- und TOTP-Registrierung bleiben offen.
- Veraltete Klartextdatenbanken und inkonsistente Bootstrap-Zustände werden
  nicht automatisch migriert oder überschrieben. Die Desktop-App bietet
  einen ausdrücklich bestätigten Reset für entbehrliche synthetische
  Testdaten.
- Backup-/Restore-/Replace- und Frontendpfade sind durch Backend-/Frontend-
  Tests abgedeckt. Unter Linux und in Windows-CI wurden DB/WAL/SHM/Journal
  auf synthetische Klartextmarker geprüft und Prozessabbrüche an allen vier
  Replace-Publikationsschritten getestet. Dies beweist weder Stromausfall-
  noch vollständige OS-Artefakt-Sicherheit.
- Windows-CI 47200510941 für Commit `7867c9e` erzeugte und startete den
  MSI-Installer und testete
  den gepackten Sidecar mit Setup, Dokument, Backup und Restore. Die
  synthetische 4.392.632.320-Byte-Datenbank bestand den Integritätscheck;
  eine manipulierte Seite wurde abgelehnt. Der Check benötigte 66,50 Sekunden
  auf dem CI-Runner, nicht auf der Referenzhardware. Da der Login vollständige
  Integritätsprüfungen ausführt, können große Datenbanken entsprechend lange
  Anmeldezeiten verursachen.
- Der Testclient ist Version 0.1.2. Testdatenbank und
  Backups aus 0.1.1 werden nicht migriert; ein Reset löscht nach ausdrücklicher
  Bestätigung auch die Blobs. Der bisherige JSON-Backup-v2-Pfad ist für
  Blob-Dokumente gesperrt. Dokumentimport und Vorschau puffern Dateien im
  Arbeitsspeicher; insbesondere bei 100 MiB ist mit erhöhtem Bedarf zu rechnen.
- Der durchgeführte technische Security Review identifizierte zwei
  hochpriorisierte Konkurrenzsituationen: Startup-Recovery während eines
  laufenden Replace sowie Bootstrap-Aktualisierung nach einem parallelen
  Replace. Beide Pfade werden nun prozessübergreifend serialisiert und sind
  unter Linux gezielt getestet. Das ersetzt keine dokumentierte
  Maintainer-Sicherheitsprüfung.

## Windows-Test und bedingter Abschluss

- Am 03.12.2026 meldete der Owner zum bereitgestellten Windows-Testclient
  0.1.2: „Der Test war erfolgreich“. Einzelne Testschritte, Hardwaredaten,
  Zeiten und Messwerte wurden mit dieser Rückmeldung nicht übermittelt und
  werden daher nicht als nachgewiesen angenommen.
- Der Owner beauftragte den Sprintabschluss mit Dokumentation der offenen
  Punkte. Dies ist ein Abschluss unter Vorbehalt, keine Bestätigung der
  ursprünglich geforderten vollständigen technischen und Sicherheitsabnahme.
- Windows-CI-Lauf [47200510941](https://github.com/northpower25/LifeLedger/actions/runs/47200510941)
  bestand Backend- und Frontendtests, den gepackten Sidecar mit Dokument,
  Backup und Restore, den MSI-Starttest sowie den SQLCipher-Integritätstest
  über 4 GiB. Lokal wurde ein 100-MiB-Dokument mit Backup und Recovery
  durchgängig getestet. Diese Nachweise ersetzen keinen 10-GiB-Backuptest
  und keine dokumentierten Messungen auf dem Windows-Referenzsystem.

## Offene Restarbeiten und Gates

- **Recovery / Sprint 03:** dauerhaftes Backup Recovery Secret pro Profil,
  Wrapper, sichere Ausgabe und Rotation sowie Recovery mit Registrierung
  neuer Passwort-/TOTP-Faktoren implementieren und prüfen. Bis dahin benötigt
  Recovery Backup-Passphrase und ursprüngliche Owner-Anmeldedaten.
- **Sicherheit / vor Beta, Produktivbetrieb oder echten Daten:** Maintainer
  Security Review mit dokumentierter Abnahme nachholen; unabhängigen Security
  Review durchführen. Vollständige Windows-Artefakt-, Crashdump-/Pagefile-,
  ACL-, Lizenz- und Fail-Closed-Prüfungen durchführen.
- **Ausfallsicherheit:** Bootstrap-, Setup-, Recovery- und Replace-Publikation
  unter Prozessabbruch und Stromausfall auf Windows prüfen. Bestehende
  Prozess-Killtests belegen keine Stromausfallfestigkeit.
- **Größe und Leistung:** tatsächliches 10-GiB-Backup und Restore prüfen;
  Referenzhardware, Testschritte, Messwerte und Performance dokumentieren.
  Den >4-GiB-Integritätscheck bei Engine-Build-Änderungen wiederholen. Große
  Dokumente benötigen viel RAM, Restore benötigt temporären Speicher; lange
  Sicherungen können andere Prozesse bis zum Sperr-Timeout blockieren.
- **Speicherpflege:** sichere Bereinigung verwaister verschlüsselter Blobs
  konzipieren und testen; derzeit bleiben sie nach Abbrüchen und Restore
  liegen. Originaldateien am Importort bleiben unverschlüsselt und unverändert.
- **Storage-/Sync-Vertrag:** Umsetzung und Nachweise für verschlüsselte
  fachliche Metadaten, minimal sichtbare Transport-/Versionsfelder sowie
  Zero-Knowledge-Verhalten von Backend und Administrator stehen aus; es
  existiert noch keine Cloud-/Sync-Produktimplementierung.

Diese Punkte sind technische Liefergegenstände innerhalb der freigegebenen
Entscheidungen, keine erneute Grundsatzdiskussion. Eine Änderung der
vereinbarten Verschlüsselungsalgorithmen oder Cloud-Vertrauensgrenze benötigt
weiterhin eine neue Architekturentscheidung. Die Sprint-03-Entscheidungen
gelten nach dem bedingten Sprintabschluss ohne erneute Architekturdiskussion;
ihre jeweiligen technischen Designs und Tests bleiben Sprint-03-Arbeit.
