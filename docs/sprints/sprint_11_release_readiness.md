# Sprint 11 – Freigabe- und Betriebsbereitschaft

## Ziel

Für eine mögliche interne oder spätere Produktfreigabe belastbare Nachweise,
Verantwortlichkeiten und Restrisiken zusammenstellen. Ein erfolgreicher
Build oder ein einzelner Offline-Test ist keine Produktionsfreigabe.

## Abhängigkeiten

Windows-Slice-Abnahme aus Sprint 05 und alle für den jeweiligen Release-Scope
relevanten lokalen, Daten- und Sicherheits-Gates abgeschlossen. Nicht
freigegebene Plattformfunktionen bleiben deaktiviert und außerhalb des
Release-Scope.

## Sprint Outcome

Ein explizit abgegrenzter Release-Kandidat hat reproduzierbare Builds, geprüfte
Abhängigkeiten, Installations-/Update-/Recovery-Nachweise, Sicherheits- und
Datenschutzreview, Support-/Incident-Prozess und dokumentierte Restrisiken.
Echte Gesundheitsdaten bleiben bis zur gesonderten Freigabe ausgeschlossen.

## Epic 11.1 Build, Signatur und Update

### Aufgaben

- Reproduzierbaren Build, Artefaktintegrität, Lizenzinventar und
  Abhängigkeitsprüfung dokumentieren.
- Signierung und Schlüsselverwaltung für die Zielplattform entscheiden und
  testen; Schlüsselrotation/Incident-Fall festlegen.
- Upgrade, fehlgeschlagenes Update, Rollback und Erhalt verschlüsselter
  Nutzdaten in isolierter Testumgebung prüfen.

### Abnahme

- Installationsartefakte sind eindeutig versioniert und authentisch prüfbar.
- Upgrade-/Rollback-Tests verändern oder verlieren keine synthetischen Daten.
- Kein Update benötigt unbemerkt Netzwerkzugriff für Kernfunktionen.

## Epic 11.2 Sicherheit, Datenschutz und Betrieb

### Aufgaben

- Bedrohungsmodell, Datenschutz- und externe Sicherheitsprüfung nach
  vereinbartem Umfang abschließen.
- Incident-Response, Security-Disclosure, Supportumfang und
  Verantwortlichkeiten veröffentlichungsreif dokumentieren.
- Recovery-Übung sowie Barrierefreiheits- und Lokalisierungsprüfung durchführen.
- Same-User-Isolation, sichtbare Metadaten, Backup-/Restore-Grenzen und
  verbleibende Risiken explizit festhalten.

### Abnahme

- Freigabeblocker sind behoben oder die Freigabe wird verweigert.
- Security-/Architekturverantwortliche erteilen dokumentierte Zustimmung für
  genau den geprüften Scope.
- Produktstatus und Nutzerhinweise versprechen keine ungeprüfte Sicherheit,
  FHIR-Konformität oder Eignung für echte Daten.

## Nichtziele

Keine automatische Freigabe durch diesen Plan; keine Ausweitung auf Cloud,
weitere Clients, Plugins oder echte Gesundheitsdaten ohne eigenes Gate.

## Sprint-Abnahme

- [ ] Release-Scope und unterstützte Konfiguration festgelegt
- [ ] Signatur, Upgrade, Rollback und Recovery geprüft
- [ ] Externe Reviews und Incident-/Support-Prozess dokumentiert
- [ ] Restrisiken und Freigabeentscheidung veröffentlicht
