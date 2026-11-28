# Sprint 05 – Windows-Offline-Abnahme

## Ziel

Den vorhandenen Windows-Build als installierte Anwendung und den eingefrorenen
ersten Offline-Slice nachvollziehbar abnehmen. Dieser Sprint implementiert
keine neuen Produktfunktionen.

## Sprint Outcome

Auf einer sauberen Windows-Referenzumgebung wird mit ausgeschaltetem Netzwerk
die komplette synthetische Nutzerreise erfolgreich durchlaufen:

Owner-Einrichtung → Patient → Dokument → Medikation → Timeline → Backup → Restore

CI-Buildstatus allein gilt nicht als Abnahme.

## Voraussetzungen

- Buildartefakt und Commit-SHA sind eindeutig festgehalten.
- Installation und Test erfolgen in isolierter Windows-Umgebung.
- Ausschließlich synthetische Daten, Dokumente und Zugangsdaten verwenden.
- Der aktuelle [Implementation Contract](../implementation/first-offline-slice.md)
  und das [Windows-Testprotokoll](../implementation/windows-testprotokoll.md)
  sind verbindlich.

## Epic 5.1 Installations- und Offline-Journey

### Aufgaben

- MSI- oder NSIS-Artefakt installieren und Version/Commit dokumentieren.
- Protokolltests W01–W10 offline durchführen: Start, Setup, CRUD, Timeline,
  Backup, falsche Zugangsdaten, Restore, Sperren und Neustart.
- Prozessstart und -ende des API-Sidecars beobachten.

### Abnahme

- Jeder Schritt endet mit dokumentiertem Ergebnis; keine Schritte als bestanden
  markieren, wenn sie nicht ausgeführt wurden.
- Backup/Restore stellt den geprüften synthetischen Zustand wieder her.
- Nach Schließen endet der Sidecar; ein erneuter Offline-Start funktioniert.

## Epic 5.2 Sicherheits- und Fehlerpfade

### Aufgaben

- W11–W17 aus dem Protokoll ausführen, sofern die isolierte Umgebung und
  kontrollierte Uhrumstellung verfügbar sind.
- Insbesondere TLS-Zertifikat-Pinning, HTTP-Ablehnung, fehlenden IPC-Header,
  Negativ-Restore, Recovery und Mehrfachstart protokollieren.
- Geheimnisse, Tokens und echte Gesundheitsdaten aus Formularen, Screenshots
  und Logs heraushalten.

### Abnahme

- W11/W12 sind separat als Laufzeitnachweis bewertet; ein positives Ergebnis
  behauptet keine Isolation gegen Prozesse desselben Windows-Benutzers.
- Fehlgeschlagene oder nicht durchführbare Fälle bleiben offene Befunde und
  werden nicht als bestanden umgedeutet.
- Fehlerbehebung erhält gezielte automatisierte Regressionstests und eine
  erneute Abnahme des betroffenen Protokollbereichs.

## Ausgeschlossen

FHIR-Ressourcen außerhalb von `Patient`, `DocumentReference` und
`MedicationStatement`, OCR, Coverage, Plugins, Sync, Familie, AI, externe
Integrationen, Cloud und reale Gesundheitsdaten.

## Sprint-Abnahme

- [ ] Commit, Artefakt, Windows-Umgebung und Testformular dokumentiert
- [ ] Offline-Tests W01–W10 vollständig bestanden
- [ ] W11–W17 mit Ergebnis oder begründetem „nicht durchgeführt“ dokumentiert
- [ ] Bekannte Einschränkungen, insbesondere Same-User-Isolation, sichtbar
- [ ] Keine Freigabe für echte Daten aus Build- oder Funktionstest abgeleitet
- [ ] Implementierungs- und Testdokumentation bei Abweichungen aktualisiert
