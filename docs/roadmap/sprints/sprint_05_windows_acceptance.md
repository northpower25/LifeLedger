# Sprint 05 – Windows-Offline-Abnahme

**Status, 01.12.2026:** Der Sprint-01-Funktionsumfang wurde vom
Projekteigentümer erfolgreich geprüft und für abgeschlossen erklärt.
Windows-CI, Installer-Smoke-Test und die geforderte Offline-Funktionsreise
sind nachgewiesen bzw. gemeldet. W12 und weitere Prüfungen bleiben offen; für
W11 und W13–W17 liegen keine vollständigen Einzelresultate vor. Details und Nachträge im
[Windows-Testprotokoll](../../implementation/windows-testprotokoll.md).
Der Abschluss ist weder eine vollständige technische Abnahme noch eine
Freigabe für echte Gesundheitsdaten.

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
- Der aktuelle [Implementation Contract](../../implementation/first-offline-slice.md)
  und das [Windows-Testprotokoll](../../implementation/windows-testprotokoll.md)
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

- [x] Sprint-01-Funktionsumfang durch Projekteigentümer abgeschlossen
- [x] W01–W10 laut Projekteigentümer offline erfolgreich
- [x] Getesteten Commit und CI-Artefakt nachgetragen
- [ ] Windows-Version, Testumgebung und vollständige manuelle Einzelresultate nachtragen
- [ ] W11–W17 einzeln nachweisen; W12 ist nicht durchgeführt
- [ ] Prozessabbruch, Integrität, Loopback und Offline-Abhängigkeiten nachweisen
- [ ] Abhängigkeits- und Lizenzprüfung dokumentieren
- [ ] IPC-/Same-User-Risiken und weitere offene Befunde in der Härtung bewerten

Die offenen Punkte werden im weiteren Sprintverlauf oder spätestens in der
Härtungsphase nach dem ersten Durchlauf aller Sprints bearbeitet. Bis dahin
und bis zu einer danach gesondert erteilten Freigabe bleiben echte
Gesundheitsdaten ausgeschlossen. Offene Sicherheits- und Release-Gates werden
durch den bedingten Sprintabschluss nicht aufgehoben.
