# Sprint 12 – Entscheidung zu weiteren Clients

## Ziel

Nach Nachweis des stabilen lokalen Kerns eine einzelne nächste Zielplattform
priorisieren. Web, Mobile, Linux und macOS werden nicht parallel oder allein
aufgrund der Roadmap begonnen.

## Abhängigkeiten

Sprints 05–07 abgeschlossen; API-/Datenverträge stabil und versioniert.
Für den gewählten Client sind lokale Laufzeit, Identität/Consent, sichere
Schlüsselablage, Updates, Offline-Grenzen und Barrierefreiheit konkret zu
bewerten. Plattform- und Technologieentscheidungen benötigen akzeptiertes
ADR.

## Sprint Outcome

Eine begründete Plattformentscheidung mit Nutzerbedarf, Bedrohungsmodell,
Betriebsaufwand, Datenhaltung und Testmatrix ist reviewed. Nur wenn die
Entscheidung akzeptiert ist, entsteht daraus ein separater Implementierungs-
Sprint mit einer Client-Plattform und messbaren Abnahmekriterien.

## Epic 12.1 Vergleich und Architekturentscheidung

### Aufgaben

- Linux, macOS, Web und Mobile anhand tatsächlicher Nutzerbedürfnisse und
  vorhandener Verträge vergleichen.
- Web-Speicher-/Servergrenzen; Mobile-Keychain und Hintergrundausführung;
  Desktop-Update-/Schlüsselprozesse analysieren.
- Technologieauswahl, Offlineverhalten, unterstützte Versionen und
  Migrationspfad durch RFC/ADR reviewen.
- Für Accessibility, Deutsch/Englisch, Locale, Zeitzone und ggf. RTL eine
  gemeinsame Mindestanforderung festlegen.

### Tests und Abnahme

- Entscheidung dokumentiert Vor-/Nachteile, Sicherheitsgrenzen, Kosten und
  offene Risiken.
- Für den nächsten Client existiert eine contract-testbare Architektur,
  Installations-/Update-Strategie und eine minimale Offline-Testmatrix.
- Nicht ausgewählte Plattformen bleiben ausdrücklich nicht unterstützt.

## Epic 12.2 Implementierungsvorbereitung

- Ausgewählten Client als eigenen Sprint planen; Scope auf eine Plattform
  begrenzen.
- API-Verträge, Negativberechtigungen, Consent-Widerruf, Locale,
  Barrierefreiheit, Installation und Offline-Neustart als Abnahmekriterien
  aufnehmen.
- Keine direkte Gesundheitsdatenbank oder Mapping-Logik im Client zulassen.

## Risiken und Nichtziele

Mehr Clients erhöhen Abhängigkeiten, Wartungs- und Testmatrix, Plattform-
spezifische Angriffsfläche und Supportaufwand. Dieser Sprint baut weder alle
Clients noch Sync, Relay, Managed Cloud oder Family-Funktionen.

## Sprint-Abnahme

- [ ] Eine Zielplattform anhand belegten Bedarfs priorisiert oder bewusst
      zurückgestellt
- [ ] Erforderliches ADR reviewed/akzeptiert
- [ ] Sicherheits-, Offline-, Locale- und Accessibility-Anforderungen
      dokumentiert
- [ ] Separate Implementierungsplanung nur für die gewählte Plattform erstellt
