# Sprint 06 – Lokale Datenqualität und Upgrade-Pfade

## Ziel

Die Zuverlässigkeit des lokalen Kerns nach dem bedingten Windows-Slice-Abschluss
verbessern, ohne die Daten- oder Sicherheitsgrenzen des ersten Slices zu erweitern.

## Abhängigkeit

Der vom Projekteigentümer erklärte bedingte Abschluss von Sprint 05 genügt
für den Beginn; seine offenen Prüfungen bleiben bestehen. Änderungen an
Datenformat, Migration, Aufbewahrung oder Löschung benötigen vor Umsetzung
einen versionierten Vertrag und Review. Nur synthetische Daten verwenden.

## Sprint Outcome

Ein reproduzierbarer Upgrade- und Fehlerpfad für das lokale SQLite-Schema ist
dokumentiert und automatisiert geprüft. Validierungs- und Speicherfehler
bleiben sichtbar; sie führen weder zu stiller Korrektur noch zu Erfolgsmeldungen
bei fehlgeschriebenen Daten.

## Epic 6.1 Schema-Upgrades

### Technische Aufgaben

- Unterstützte Schema-Versionen und Upgrade-Reihenfolge festlegen.
- Upgrade mit synthetischen Datenbank-Fixtures vom vorherigen Schema ausführen.
- Fehler während eines Upgrades simulieren und atomare Rücknahme prüfen.
- Verhalten bei unbekannter neuerer Version festlegen; nie stillschweigend
  öffnen oder überschreiben.

### Tests

- Leere und bekannte ältere Datenbank erfolgreich migrieren.
- Beschädigte/inkompatible Datenbank explizit ablehnen und Original erhalten.
- Wiederholter Start nach erfolgreicher Migration bleibt stabil.
- Backup- und Restore-Verhalten über unterstützte Schema-Versionen testen.

## Epic 6.2 Fehlerbehandlung und Datenqualität

### Technische Aufgaben

- API- und UI-Fehler für ungültige Ressourcen, ungültige Referenzen,
  Speicherausfall und abgelehnte Zugriffe konsistent darstellen.
- Sicherstellen, dass fehlgeschlagene Transaktionen Ressource, Audit und Outbox
  nicht teilweise committen.
- Lokalisierte Meldungen und verständliche nächste Schritte prüfen, ohne
  interne Geheimnisse oder Gesundheitsinhalte zu protokollieren.

### Tests

- Negativtests für ungültige/fehlende Felder, Datenbankfehler und Berechtigungs-
  verweigerung.
- Logs enthalten weder FHIR-/Dokumentinhalte noch Passwort, TOTP, Token oder
  Schlüssel.

## Grenzen und Risiken

Keine Lösch-, Aufbewahrungs- oder Korrekturfunktion ohne geklärte Provenienz-,
Audit-, Recovery- und Retention-Semantik hinzufügen. Migrationen können bei
verschlüsselten Daten Laufzeit und Speicherbedarf erhöhen; diese Effekte an
synthetischen Fixtures messen und dokumentieren. Datenbankdatei- und Metadaten-
Verschlüsselung bleiben entsprechend dem Contract begrenzt.

## Sprint-Abnahme

- [ ] Schema-Versionierung und Upgrade-Pfad dokumentiert
- [ ] Erfolgreiche, fehlgeschlagene und wiederholte Migration automatisiert
      getestet
- [ ] Fehler bleiben sichtbar; kein stiller Datenverlust oder Erfolg-Fallback
- [ ] Backup-/Restore-Kompatibilität für unterstützte Versionen nachgewiesen
- [ ] Datenschutz- und Performancegrenzen aktualisiert
