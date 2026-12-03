# Sprint 02.5 - Client-Owned Encrypted Storage

**Status: SQLCipher 4.17.0 ausgewählt; Bootstrap-/Recovery-Design,
Windows-Nachweise und formelle Abnahme stehen aus. Sprint nicht abgeschlossen.**
Dieser vorgeschaltete Sprint schließt die Storage-, Kryptografie- und
Migrationsverträge, die durch die Architekturentscheidung vom 03.12.2026
geändert wurden. Er enthält keine Implementierungsfreigabe. Sprint 03 bleibt
bis zum Abschluss der unten genannten Gates pausiert.

## Ziel

Eine getestete und überprüfte Grundlage schaffen, auf der LifeLedger Daten
lokal und optional synchronisiert speichert, ohne Storage zur Quelle der
Wahrheit oder Storage-Administratoren zu Datenlesern zu machen. VitaFabric
bleibt Eigentümer der Gesundheitsdatenlogik; nur ein entschlüsselungsfähiger
Client kann Gesundheitsdaten im Klartext lesen und migrieren.

## Verbindliche Entscheidungen

- SQLite bleibt die Referenzdatenbank des lokalen Slices.
- SQLite SEE wird aktuell nicht beschafft.
- Vor einer Kaufentscheidung werden SQLCipher und andere praktikable
  Open-Source-Lösungen evaluiert.
- Datenobjekte und Backupobjekte verwenden AES-256-GCM.
- Die Datenbank darf ein etabliertes Verschlüsselungsverfahren mit
  kryptografischem Integritätsschutz verwenden; AES-256-GCM ist für
  Datenbankseiten nicht vorgeschrieben.
- Storage-Backends speichern ausschließlich verschlüsselte Datenobjekte und
  minimale Metadaten für Synchronisierung und Versionierung. Schlüssel werden
  niemals an Storage übergeben; Cloud-Administratoren können Inhalte nicht
  entschlüsseln.
- Zeitstempel und Objektgrößen dürfen offengelegt werden, wenn sie für
  Synchronisierung oder Versionierung notwendig sind. Geräte-IDs müssen opak
  und pseudonym sein; Klartextinhalte, Dokumententitel, Dateinamen,
  Patienten-/Medikationsnamen und Schlüssel bleiben verborgen.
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

## Noch zu klärende Engineering-Gates

- Exaktes Backend-Metadatenschema und Nachweis, welche Zeitstempel und
  Objektgrößen für Sync/Versionierung erforderlich sind. Die erlaubte
  Kategorie ist entschieden; die Feldliste und Datenminimierung bleiben
  Engineering-Arbeit.
- Konkrete SQLite-Engine, Schlüsselübergabe/Bootstrap und Behandlung jedes
  persistenten SQLite-Nebenartefakts.
- Exaktes Objekt-/Envelope- und Backupformat einschließlich Nonce, AAD,
  Versionierung und Rotation.
- Nachweis-/Testansatz, dass nur der Client migriert und dass Fehler oder
  Unterbrechungen keine Daten verlieren.

Diese Punkte sind technische Gates, soweit sie innerhalb der oben genannten
Entscheidungen spezifiziert werden können. Eine Änderung der vereinbarten
Verschlüsselungsalgorithmen oder Cloud-Vertrauensgrenze wäre eine neue
Architekturentscheidung und muss erneut freigegeben werden.
