# Sprint 08 – Erweiterungsgrenzen und Konformitätsnachweis

## Ziel

Vorschläge für Plugin-Typen und Vertrauensmodell in prüfbare Verträge
überführen. Keine Drittanbieter-Erweiterung ausführen, solange Isolation und
Berechtigungsdurchsetzung nicht nachgewiesen sind.

## Abhängigkeiten

Sprints 05–07 abgeschlossen; RFC-/ADR-Review der Plattform- und Datenverträge.
Sicherheitsanforderungen, Rollen, Consent, Capability Enforcement, Signaturen,
Versionierung und Bedrohungsmodell müssen für den konkreten Erweiterungstyp
feststehen.

## Sprint Outcome

Ein begrenzter VitaFabric-Connector-Testvertrag und eine synthetische
Konformitätssuite erlauben eine unabhängige Implementierung ohne direkten
Datenbankzugriff. Die Suite weist Ablehnung, Widerruf, Herkunft und Fehlerpfade
nach. Ist Isolation nicht technisch erzwingbar, bleibt die Ausführung gesperrt.

## Epic 8.1 Verträge und Ownership

### Aufgaben

- Connector, Integration, Provider, Storage, UI und Application als Vorschläge
  mit jeweiliger Zuständigkeit abgrenzen.
- Versionierte API-/Manifest-/Capability- und Fehlermodelle spezifizieren.
- VitaFabric bleibt einziger Pfad für Gesundheitsdaten; Storage-Erweiterungen
  erhalten weder Klartext noch Schlüssel.
- Signatur/Provenienz nicht als Sicherheitszertifizierung oder Consent-Ersatz
  behandeln.

### Abnahme

- Unbekannte API-/Manifest-Versionen und nicht erteilte Rechte werden
  fail-closed abgelehnt.
- Installation, Widerruf, Deinstallation und Offline-Verhalten sind spezifiziert.

## Epic 8.2 Synthetische Referenz und Konformität

### Aufgaben

- Minimalen Test-Connector mit synthetischen Fixtures gegen versionierten
  Vertrag bauen.
- Unabhängigen Testlauf ohne Kernänderung dokumentieren.
- Fehlverhalten, bösartige Eingaben, Zeit-/Ressourcenlimits und fehlende
  Netzwerk-/Dateirechte testen.

### Abnahme

- Kein direkter Zugriff auf SQLite oder Umgehung von Consent/VitaFabric.
- Capability-Verweigerung und Widerruf stoppen Datenzugriff.
- Isolation wird auf tatsächlich unterstützten Plattformen nachgewiesen;
  andernfalls keine Drittanbieter-Ausführung.

## Ausgeschlossen und Risiken

Kein Marketplace, keine Community-/Verified-/Official-Badges, keine echten
Connectoren und keine Cloud-Abhängigkeit. Signaturprüfung, Sandbox und
Ressourcenlimits verursachen zusätzlichen Wartungs- und Laufzeitaufwand; die
Sicherheitsgrenze ist unabhängig zu prüfen. Vorschläge in RFC-0002 sind nicht
automatisch angenommene Architektur.

## Sprint-Abnahme

- [ ] Erweiterungsverträge reviewed und versioniert
- [ ] Synthetische Referenz-Konformitätssuite dokumentiert
- [ ] Isolation und Capability Enforcement mit Negativtests belegt
- [ ] Offene Plattform-/Runtime-Lücken blockieren Ausführung klar
- [ ] Keine Marketplace- oder Sicherheitszertifizierungsbehauptung
