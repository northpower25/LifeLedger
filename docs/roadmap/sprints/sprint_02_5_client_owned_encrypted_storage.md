# Sprint 02.5 - Client-Owned Encrypted Storage

**Status: SQLCipher-Produktintegration, Bootstrap und Backup-v2 sind im
aktuellen Worktree implementiert; Sprint 02.5 ist nicht abgeschlossen.** Die
Linux-Backend- und Frontendtests bestehen. Der geänderte Windows-Build,
Installer und Offline-Test sind noch nicht ausgeführt. Storage-Artefakt-,
4-GiB-, Performance-, Recovery-Secret- und Security-Review-Gates bleiben
offen. Sprint 03 bleibt bis zur technischen Abnahme und zum dokumentierten
Maintainer Security Review pausiert.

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
  Datenbankzugriff integriert; Windows-Paketierung und Abnahme sind noch nicht
  nachgewiesen und dies ist keine Releasefreigabe.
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
  unzulässig. Der Backup-Passphrase-Wrapper und AES-256-GCM-Payload sind in
  Format v2 umgesetzt; der Recovery-Secret-Wrapper sowie Windows- und
  Ausfalltests fehlen noch.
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

Sprint 03 beginnt mit der Implementierung seiner Authentifizierungsfunktionen
erst nach Abnahme dieses Sprints. Der technische Entwurf für den DEK,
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
  Linux-End-to-End- und Prozessabbruchtests wurden ausgeführt; Windows und ein
  echter 10-GiB-Lauf müssen noch für diesen Stand nachgewiesen werden.
  Backup und Restore benötigen ausreichend freien Speicher für Staging; der
  Restore liest das Backup zur Authentifizierung zweimal.
- Produktive Backend-DB-Verbindungen verwenden das gebaute `sqlcipher3`
  DB-API-Modul, SQLCipher 4.17.0, 256-Bit-DEK, `temp_store=MEMORY` sowie
  SQLCipher-/SQLite-Integritätsprüfungen. Linux und der Windows-CI-Lauf
  47180115808 haben Backendtests und die Windows-Sidecar-Paketierung bestanden.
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
- Windows-CI 47180115808 erzeugte und startete den MSI-Installer und testete
  den gepackten Sidecar mit Setup, Dokument, Backup und Restore. Die
  synthetische 4.392.632.320-Byte-Datenbank bestand den Integritätscheck;
  eine manipulierte Seite wurde abgelehnt. Der Check benötigte 68,73 Sekunden
  auf dem CI-Runner, nicht auf der Referenzhardware. Da der Login vollständige
  Integritätsprüfungen ausführt, können große Datenbanken entsprechend lange
  Anmeldezeiten verursachen.
- Der neue Testclient ist als Version 0.1.2 vorgesehen. Testdatenbank und
  Backups aus 0.1.1 werden nicht migriert; ein Reset löscht nach ausdrücklicher
  Bestätigung auch die Blobs. Der bisherige JSON-Backup-v2-Pfad ist für
  Blob-Dokumente gesperrt. Dokumentimport und Vorschau puffern Dateien im
  Arbeitsspeicher; insbesondere bei 100 MiB ist mit erhöhtem Bedarf zu rechnen.
- Der durchgeführte technische Security Review identifizierte zwei
  hochpriorisierte Konkurrenzsituationen: Startup-Recovery während eines
  laufenden Replace sowie Bootstrap-Aktualisierung nach einem parallelen
  Replace. Beide Pfade werden nun prozessübergreifend serialisiert und sind
  unter Linux gezielt getestet. Das ersetzt keine dokumentierte
  Maintainer-Abnahme und keine Windows-Validierung.

## Noch zu klärende Engineering-Gates

- Windows-Offline-Test des gebauten Bundles auf der Referenzhardware und
  vollständige Lizenz-, ACL- und Fail-Closed-Prüfung abschließen.
- Recovery-Secret-Wrapper und Backup-Envelope ergänzen; Bootstrap-,
  Setup-, Recovery- und Replace-Publikation mit Prozessabbrüchen und
  Stromausfall testen. Ein DEK-Unwrap erzeugt keine Sitzung.
- DB, WAL, SHM, Rollback-Journal, temporäre Dateien, Snapshots und relevante
  Crash-/OS-Artefakte unter Windows untersuchen; nicht geschützte sensitive
  Persistenz ausschließen.
- Den bestandenen >4-GiB-CI-Integritätstest bei Änderungen am Engine-Build
  erneut ausführen und die Performance auf Referenzhardware beurteilen.
- Fachliche Metadaten verschlüsseln und alle unvermeidbaren Transport- und
  Versionsfelder samt Zweck, Sichtbarkeit und Datenminimierung festhalten.
- Restore und Verhalten bei Prozessabbruch/Stromausfall mit synthetischen
  Backups testen; Performance auf dem festgelegten Windows-Referenzsystem
  messen.
- Windows-Offline-Test des aktuellen Clients, Hardwaredaten und Resultate
  dokumentieren; danach Maintainer Security Review und formelle Sprint-Abnahme
  protokollieren.

Diese Punkte sind technische Liefergegenstände innerhalb der freigegebenen
Entscheidungen, keine erneute Grundsatzdiskussion. Eine Änderung der
vereinbarten Verschlüsselungsalgorithmen oder Cloud-Vertrauensgrenze benötigt
weiterhin eine neue Architekturentscheidung. Die Sprint-03-Entscheidungen
gelten nach erfolgreicher Sprint-02.5-Abnahme ohne erneute
Architekturdiskussion; ihre jeweiligen technischen Designs und Tests bleiben
Sprint-03-Arbeit.
