**Gültigkeitsvermerk:** Dieses frühe Sprintdokument ist vor dem aktuellen
[Implementation Contract](../../implementation/first-offline-slice.md) entstanden.
Für den Windows-Slice gelten dessen eingefrorener Umfang, Annahmen und Tests;
die Funktionen unten sind im Repository implementiert bzw. zur Windows-
Prüfung vorbereitet. Die vom Projekteigentümer gemeldete Funktionsabnahme
ist abgeschlossen; weitergehende Sicherheits- und Release-Gates bleiben dem
[Sprint 05](sprint_05_windows_acceptance.md) und dem
[Testprotokoll](../../implementation/windows-testprotokoll.md) vorbehalten.

# Sprint 01 - Vertical Slice Stabilisierung

## Ziel

Herstellung eines vollständig funktionsfähigen lokalen Windows-Vertical-Slices.

Zielworkflow:

Benutzer
↓
Patient
↓
Dokument
↓
Medikation
↓
Timeline
↓
Backup
↓
Restore

## Sprint Outcome

Nach Abschluss dieses Sprints muss ein neuer Benutzer ohne Neustart der Anwendung:

- einen Patienten anlegen
- ein Dokument importieren
- das Dokument anzeigen
- eine Medikation erfassen
- die Timeline nutzen
- ein Backup erstellen
- ein Backup wiederherstellen

können.

---

# Epic 1.1 Patientenverwaltung

## User Story

Als Benutzer möchte ich einen Patienten anlegen können,
damit Gesundheitsdaten erfasst werden können.

## Akzeptanzkriterien

- Patient wird gespeichert
- Patient erscheint sofort in UI
- Kein Neustart erforderlich
- Patient kann ausgewählt werden

## Technische Aufgaben

- Analyse Patient Create Workflow
- Repository Refresh
- UI State Refresh
- Event Trigger erzeugen

## Tests

- Patient erstellen
- UI neu laden
- Patient sichtbar
- Neustart nicht erforderlich

## Status

- [ ] Offen
- [ ] In Arbeit
- [x] Fertig

---

# Epic 1.2 Dokumentenimport

## User Story

Als Benutzer möchte ich Dokumente einem Patienten zuordnen.

## Akzeptanzkriterien

- PDF auswählbar
- PDF importierbar
- Patientenzuordnung funktioniert
- Kein Neustart erforderlich
- Dokument direkt aus der Timeline öffnen

## Technische Aufgaben

- Patient Context und Timeline nach Import aktualisieren

## Tests

- Neues PDF importieren
- Direkt sichtbar
- Direkt in Timeline verfügbar
- Ohne Neustart aus der Timeline öffnen

## Status

- [ ] Offen
- [ ] In Arbeit
- [x] Fertig

---

# Epic 1.3 Dokumentviewer

## User Story

Als Benutzer möchte ich importierte Dokumente erneut öffnen.

## Akzeptanzkriterien

- Dokument aus Timeline auswählbar
- Viewer öffnet
- PDF lesbar, mehrseitig navigierbar, zoombar und scrollbar
- PNG und UTF-8-Klartext anzeigen

## Technische Aufgaben

- Viewer-Komponente und Timeline-Integration
- Lokale PDF-, PNG- und Klartextanzeige

## Tests

- PDF aus Timeline öffnen und mehrseitig navigieren
- PDF-Zoom und Scrollen prüfen
- PNG und Klartext öffnen

## Status

- [ ] Offen
- [ ] In Arbeit
- [x] Fertig

---

# Epic 1.4 Medikation

## User Story

Als Benutzer möchte ich Medikamente erfassen.

## Akzeptanzkriterien

- Medikation sofort nach Patientenanlage möglich
- Kein Neustart notwendig

## Technische Aufgaben

- Analyse Bug
- State Management korrigieren

## Tests

- Patient
- Medikation
- Timeline

## Status

- [ ] Offen
- [ ] In Arbeit
- [x] Fertig

---

# Epic 1.5 Backup & Restore

## Akzeptanzkriterien

- Backup erstellen
- Backup verschlüsseln
- Wiederherstellung möglich

## Tests

- Restore auf leerer Installation
- Daten vollständig vorhanden

## Status

- [ ] Offen
- [ ] In Arbeit
- [x] Fertig

---

# Sprint-Abnahme

- [x] Alle Epics abgeschlossen
- [x] Manuelle Funktionstests erfolgreich
- [x] Keine bekannten Blocker im Sprintumfang
- [x] Dokumentation aktualisiert

# Sprint Retrospektive

Was lief gut?

- Der lokale Patientenkontext bleibt nach der Anlage ohne Neustart aktiv.
- Dokumentimport, Medikation und Viewer sind direkt aus dem Ablauf nutzbar.
- Verzögerte Antworten werden nicht mehr auf veraltete UI-Auswahl angewendet.

Was lief schlecht?

- Die Windows-Abnahme der erweiterten Sicherheits- und Fehlerpfade war nicht
  Bestandteil dieser Funktionsabnahme.

Welche technischen Schulden entstehen?

- W11–W17, Lizenzprüfung, Signierung und Same-User-Bedrohungsmodell bleiben
  Folgearbeiten außerhalb des Sprint-01-Funktionsumfangs.
