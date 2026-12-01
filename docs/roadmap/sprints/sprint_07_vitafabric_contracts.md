# Sprint 07 – VitaFabric- und FHIR-Verträge

## Ziel

Die aktuell begrenzten VitaFabric-Datenverträge nachvollziehbar und versioniert
festlegen. Dieser Sprint klärt Profile und Validierung, bevor zusätzliche
FHIR-Ressourcen oder externe Datenpfade implementiert werden.

## Abhängigkeit

Sprint 05 wurde funktional bedingt abgenommen; offene Sicherheits- und
Release-Nachweise bleiben bestehen. Sprint 06 behandelt Fehler- und
Upgrade-Pfade. Die Sprint-02-Entscheidung hat `Coverage` und die
Patientenerweiterung als Scope festgelegt; die historischen Grenzen des ersten
Slices bleiben davon unberührt.

## Sprint Outcome

Für den freigegebenen Umfang existieren versionierte Ressourcen-, Fehler- und
Provenienzverträge, synthetische gültige/ungültige Fixtures und reproduzierbare
Vertragstests. Es wird keine vollständige HL7-FHIR-Konformität behauptet, bevor
ein Validator gegen festgelegte Profile tatsächlich ausgeführt und geprüft ist.

## Epic 7.1 Ressourcen- und Profilentscheidung

### Technische Aufgaben

- Die verbindlichen Sprint-02-Zielverträge für `Patient`, `Coverage`,
  `DocumentReference` und `MedicationStatement` als versionierte Profile,
  Validator-Konfiguration und synthetische Fixtures veröffentlichen.
- Die in `project.md` aufgeführten zusätzlichen Ressourcen `Observation`,
  `Condition` und `AllergyIntolerance` weiterhin als separate
  Scope-Entscheidung behandeln.
- FHIR-R4-Profile, Terminologien, Validator-Version und Fehlerstrategie
  (`reject`, ggf. begründetes `warn`/`quarantine`) per Review festlegen.
- Keine Ressource stillschweigend normalisieren oder automatisch ergänzen.

### Tests

- Synthetische valide und invalide Beispiele pro freigegebener Ressource.
- Fehlende Referenzen, unbekannte Profile/Versionen und Grenzwerte werden
  reproduzierbar behandelt.
- Vertragstests schlagen bei unbeabsichtigter API-/Schemaänderung fehl.

## Epic 7.2 Provenienz und Importgrenze

### Technische Aufgaben

- Repräsentation und Lebenszyklus von Quelle, Connector, Importzeitpunkt,
  Original-ID, Version und Transformationsschritten mit RFC-/Spezifikations-
  Vorgaben abgleichen.
- Manuelle Eingaben, Dokumentoriginale und spätere Connector-Importe als
  getrennte Herkunftsfälle modellieren.
- VitaFabric als einzigen Gesundheitsdatenpfad für Anwendungen und Erweiterungen
  dokumentieren.

### Tests

- Provenienz bleibt bei Lesen, Export/Import und unterstützten Upgrades erhalten.
- Fehlende Herkunft wird sichtbar abgewiesen oder als definierter manueller
  Ursprung erfasst; keine erfundene Connector-Herkunft.

## Risiken und Nichtziele

Ein externer FHIR-Validator kann Buildzeit, Paketgröße und Offline-Setup
beeinflussen; Validator-Version, Assets und Lizenzen müssen reproduzierbar
gepinnt werden. Umfangserweiterung erzeugt zusätzliche Test- und
Interoperabilitätslast. Kein Import echter Gesundheitsdaten, Connector oder
zusätzliche Ressource ohne genehmigten Vertrag.

## Sprint-Abnahme

- [ ] Ressourcenentscheidung und FHIR-Profile reviewed/versioniert
- [ ] Validierungstiefe und Fehlerverhalten dokumentiert
- [ ] Synthetische Test-Fixtures und Vertragstests vorhanden
- [ ] Provenienzverträge und Importgrenze beschrieben
- [ ] Keine unbelegte FHIR-Konformitätsbehauptung
