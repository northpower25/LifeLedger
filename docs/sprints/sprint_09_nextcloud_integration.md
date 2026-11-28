# Sprint 09 – Optionale Integration: Nextcloud

## Ziel

Nach freigegebenen Daten- und Erweiterungsverträgen eine einzige optionale
Nextcloud-Integration eng begrenzt evaluieren. Nextcloud ist laut
Integrations-Roadmap vor Home Assistant vorgesehen; das ist keine Zusage, beide
Systeme in einem Sprint anzubinden.

## Abhängigkeiten

Sprints 05–08 abgeschlossen; eigener RFC-/Architektur- und Security-Review für
Datenrichtung, Identität, Consent, lokale Verbindung, Authentifizierung,
Widerruf, Dateiformate und externe Weitergabe. Der lokale Kern muss ohne
Nextcloud vollständig funktionieren.

## Sprint Outcome

Ein genehmigter, minimaler Datenfluss lässt sich gegen ein lokales synthetisches
Testsystem Ende-zu-Ende prüfen. Es gibt keine Übertragung echter Gesundheitsdaten
und keine verpflichtende Cloud- oder Nextcloud-Abhängigkeit.

## Epic 9.1 Datenfluss und Bedrohungsmodell

### Aufgaben

- Konkreten Nutzen, Richtung (Import, Export oder begrenzter Ablagepfad) und
  minimal nötige Daten festlegen; bidirektionale Synchronisierung nicht
  voraussetzen.
- VitaFabric-Ownership, FHIR-Abbildung, Provenienz, Consent, Schlüssel und
  Authentifizierung definieren.
- Nutzerfreigabe, widerrufene Rechte, Offline-Betrieb und externe
  Weiterverwendung sichtbar machen.

### Abnahme

- Jeder Datenfluss ist dokumentiert und wird durch Consent/Capabilities
  begrenzt.
- Keine direkte Verbindung einer Integration zur Gesundheitsdatenbank.

## Epic 9.2 Synthetischer Ende-zu-Ende-Test

### Aufgaben

- Lokalen Testdienst und ausschließlich synthetische Daten verwenden.
- Fehler, Dubletten, ungültige Daten, Netzwerkunterbrechung, Widerruf und
  Neustart testen.
- Installieren, deaktivieren und deinstallieren, ohne den lokalen Kern zu
  beschädigen.

### Abnahme

- Ablehnung/Widerruf verhindert weitere Übertragung fail-closed.
- Fehler und Teilergebnisse sind sichtbar und wiederholbar; kein stiller
  Cloud-Fallback.
- Offline-Kernfunktionen bleiben nutzbar.

## Nichtziele und Risiken

Home Assistant, Relay, Sync, Marketplace und Managed Cloud sind ausgeschlossen.
Datei- und Metadatenweitergabe kann Datenschutz- und Verfügbarkeitsrisiken
schaffen; Umfang erst nach Review festlegen. Home Assistant wird separat
geplant, nachdem Nutzen, Richtung und Vertrauensgrenzen konkretisiert sind.

## Sprint-Abnahme

- [ ] Datenfluss und Scope schriftlich freigegeben
- [ ] Synthetische Integrationstests einschließlich Widerruf bestanden
- [ ] Fehler-, Offline- und Deinstallationsverhalten geprüft
- [ ] Kein Datenbank-Bypass und keine Cloud-Pflicht
