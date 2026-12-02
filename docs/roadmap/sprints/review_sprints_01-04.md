# Prüfung der Sprints 01–04

## Ergebnis

**Einordnung, 02.12.2026:** Diese Bewertung ist historisch. Sprint 02
hat inzwischen [eigene Erweiterungsverträge](sprint_02_fhir_foundation.md);
Sprint 03 wurde als [03A Foundation und 03B Native Platform Identity](sprint_03_security_identity.md)
neu geplant. Dessen optionale Erweiterungen sind Ziele und bedürfen vor
Implementierung weiterhin eigener Entscheidungen und Vertragsfreigaben.

**Statusaktualisierung, 30.11.2026:** Der Projekteigentümer meldet die
Windows-Offline-Journey W01–W10 als erfolgreich und hat Sprint 05 für die
weitere synthetische Sprintarbeit bedingt abgeschlossen. Die nachstehende
Bewertung entstand zuvor; offene Sicherheits- und weitere Prüfnachweise
bleiben gemäß [Testprotokoll](../../implementation/windows-testprotokoll.md)
bestehen und werden später bzw. in der Härtung bearbeitet.

Die vier vorhandenen Sprintdokumente sind als Ideensammlung verständlich, aber
nicht gemeinsam als ausführbarer Sprintplan geeignet. Sie enthalten keine
Kapazitätsannahmen oder Zeitplanung, jedoch auch keine durchgängigen
Abhängigkeiten, messbaren Qualitätsgrenzen und verbindlichen Quellen für
Akzeptanzkriterien. Die technische Grundlage hat sich seit ihrer Erstellung
konkretisiert: Für den ersten Windows-Slice gilt ausschließlich der
[Implementation Contract](../../implementation/first-offline-slice.md) mit
synthetischen Daten und den drei FHIR-R4-Ressourcen `Patient`,
`DocumentReference` und `MedicationStatement`.

Der aktuelle Statusbericht vom 27.11.2026 meldet Backend-Funktionen und
Windows-CI-Builds, aber noch keine interaktive Windows-Abnahme. Ein Build ist
kein Nachweis für Installations-, Offline-, Restore- oder IPC-Laufzeitverhalten.
Für diese Nachweise ist das
[Windows-Testprotokoll](../../implementation/windows-testprotokoll.md) maßgeblich.
Es wurden in der Anfrage keine Laufzeitlogs oder seriellen Ausgaben mitgegeben;
diese Prüfung bewertet daher Dokumente und keine Geräte-/Laufzeitbeobachtung.

## Einzelbewertung

| Sprint | Vollständigkeit | Umsetzbarkeit und Befund | Konsequenz |
| --- | --- | --- | --- |
| 01 – Vertical Slice | Gute Nutzerreise und grobe Epics. Es fehlen aber genaue Daten-/Fehlergrenzen, Abhängigkeiten, Offline-, Sicherheits- und Restore-Negativtests sowie die Unterscheidung zwischen Build und installierter Laufzeit. | Ziel grundsätzlich umsetzbar, aber nur nach aktuellem Contract. Dort sind Backlog, API, Schema, Grenzen und Testfälle präzisiert. Statuskästchen im alten Dokument bilden den dokumentierten Implementierungsstand nicht ab. | Für die offene Abnahme Sprint 05 und das Windows-Protokoll verwenden; keine parallele zweite Definition of Done pflegen. |
| 02 – FHIR Foundation | Felder, Coverage, Internationalisierung und Export sind nur stichwortartig beschrieben. Profile, FHIR-Version/Validierungstiefe, Fehlerverhalten, Provenienz und Migration fehlen. | In der vorliegenden Form widerspricht der Sprint dem eingefrorenen Slice: `Coverage` ist ausgeschlossen; der Slice erlaubt genau drei Ressourcen und behauptet keine vollständige HL7-Validator-/Profilkonformität. Die Gesamt-Roadmap nennt an anderer Stelle sechs Ressourcen, was vor einer Erweiterung mit dem Slice-Contract abgeglichen werden muss. | Umfang nicht in den Slice hinein erweitern. Zuerst Ressourcenentscheidung, Profile, Terminologien und Validator-Vertrag in Sprint 07 klären. |
| 03 – Security & Identity | Konkrete Passwortregeln, Backup-Passphrase, Betriebssystem-Schlüsselablagen und Passkeys werden vermischt; Bedrohungsmodell, Rollen-/Consent-Grenze, Recovery, Sperrverhalten und Fehler-/Angriffstests fehlen. | Teilweise überholt: Der Slice definiert bereits Argon2id, AES-256-GCM, Passwort plus TOTP, Session-Laufzeit, Consent-/Capability-Prüfung und eine separate Backup-Passphrase. Die alte Komplexitätsregel (Groß-/Kleinbuchstaben, Zahl, Sonderzeichen) ist nicht durch den Contract begründet; Keychain-/Credential-Manager- und Passkey-Implementierung sind kein Slice-Ziel. Windows-Laufzeitprüfung und Same-User-Isolation bleiben offene bzw. ausdrücklich nicht zugesicherte Grenzen. | Keine zusätzlichen Passwortregeln oder plattformübergreifende Credential-Integration daraus ableiten. Sprint 05 prüft die vorhandene Implementierung am Contract; spätere Sicherheitsanforderungen brauchen eigene Spezifikation und Review. |
| 04 – Document Intelligence | OCR-Workflow, Klassifikation, Titel und Extraktionsfelder sind Vorschläge ohne Daten-/Sprachkorpus, Qualitätsgrenzwerte, Ressourcenbudgets, Fehlermodell oder konkreten Nutzernutzen. | Für den ersten Slice nicht umsetzbar innerhalb des vereinbarten Umfangs: OCR und automatische Extraktion sind nicht spezifiziert und können Datenschutz, falsche Zuordnung, Importlatenz und Speicherbedarf erhöhen. „Benutzer bestätigt“ allein ersetzt keine Prüfung von Herkunft, Korrektheit und Auswirkung. | Aus dem aktuellen Slice herausnehmen. Erst nach Produkt-, Sicherheits-, Zweckbestimmungs- und Datenverarbeitungsreview separat planen; niemals automatische medizinische Übernahme voraussetzen. |

## Übergreifende Lücken

- Sprintziele haben keine priorisierte Kapazität, Dauer oder Teamverfügbarkeit.
  Daher sind dies Reihenfolge und Abhängigkeiten, keine kalendarische Zusage.
- Akzeptanzkriterien müssen messbar sein und positive sowie negative Pfade
  enthalten. Automatisierte Tests, manuelle Abnahme, zuständige Rolle und
  Nachweisartefakte sind zu unterscheiden.
- Gesundheitsdaten bleiben bis zum ausdrücklichen Freigabe-Gate ausgeschlossen;
  alle Fixtures, Dokumente, Logs und Backups müssen synthetisch sein.
- Consent, Autorisierung, Capabilities und Datenzugriff sind getrennte
  Verantwortlichkeiten. Erweiterungen dürfen VitaFabric nicht umgehen.
- Roadmap-Vorschläge, RFC-Drafts und Prototypen sind keine Implementierungs-
  oder Sicherheitsfreigabe. Ungeklärte Architekturänderungen erfordern
  RFC/ADR-Review; normative Verträge gehören in `specifications/`.
- OCR, Synchronisierung, Familie, Marketplace, Cloud und zusätzliche Clients
  dürfen die Windows-Slice-Abnahme nicht blockieren oder stillschweigend in sie
  einfließen.

## Empfohlene Reihenfolge

1. Sprint 05: unter Vorbehalt für weitere Sprints abgeschlossen; fehlende
   Nachweise im weiteren Verlauf oder in der Härtung nachholen.
2. Sprint 06: lokale Fehler-, Datenqualitäts- und Upgrade-Pfade belastbar machen.
3. Sprint 07: FHIR-/VitaFabric-Verträge und Ressourcenentscheidung versionieren.
4. Erst danach Erweiterungen, optionale Integrationen und LifeWeaver separat
   anhand ihrer Roadmap-Gates prüfen.

Die [Sprintübersicht](README.md) verknüpft diese Bewertung mit den Folgeplänen.
