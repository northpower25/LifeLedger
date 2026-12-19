# Roadmap: VitaFabric

VitaFabric verantwortet den Zugang zu Gesundheitsdaten, FHIR-R4-Modellierung,
Connectoren, Synchronisierung, Provenienz, Datenqualität und
Speicherabstraktion. Es gibt noch keine allgemeine VitaFabric-Implementierung
oder verifizierte FHIR-Konformität. Der synthetische Testclient ist kein
Nachweis einer VitaFabric-Komponente oder Produktreife; siehe die
[aktuelle Repository-Bewertung](../architecture/future-platform/repository-assessment.md)
und [Gesamt-Roadmap](project.md).
VitaFabric ist das verbindliche Gesundheitsdaten-Gateway für Anwendungen,
Integrationen, Plugins und LifeWeaver. Vorgeschlagene Connector- und
Storage-Plugins sind kontrollierte interne Erweiterungspunkte, kein direkter
Datenbankzugriff für Drittcode. Draft
[RFC-0002](../../rfc/0002-platform-core-architecture.md) schlägt
VitaFabric als verpflichtenden Plattformbestandteil vor und legt nahe, dass
Storage-Adapter nur verschlüsselte Daten und niemals Klartext oder Schlüssel
erhalten; diese Anforderungen sind noch nicht implementiert.

## Stufen

| Stufe | Ergebnis und Abhängigkeiten | Tests und Abnahme |
| --- | --- | --- |
| V0 – Daten- und Vertrauensverträge | RFC/ADRs für lokale Datenflüsse, FHIR-R4-Ressourcen und Profile, VitaFabric-API, Identitäts-/Consent-Durchsetzung, Speicher, Schlüssel, Audit und Provenienz; Schnittstelle zu LifeLedger, LifeWeaver und den sechs Plugin-Typen spezifizieren. | Review mit synthetischen Beispielen, Fehlerfällen und nachvollziehbarem Mapping; Quelle, Connector, Importzeitpunkt und Original-ID für jeden Import nachweisbar vorsehen; keinen Datenbankpfad außerhalb VitaFabric definieren. |
| V1 – Minimaler FHIR-Pfad | Ersten ausgewählten Datentyp validieren und über versionierten Vertrag bereitstellen; auch manuelle Eingaben passieren VitaFabric. Verschlüsselte Persistenz und Zugriffsschutz entsprechend freigegebenen Vorgaben. | Unit- und Vertragstests für gültiges/ungültiges FHIR, fehlende Herkunft, doppelte IDs, verweigerten Zugriff und Speicherfehler. |
| V2 – Vertikaler Offline-Pfad | Zusammen mit LifeLedger den synthetischen End-to-End-Durchstich aus Gesamtstufe 2 liefern. | Offline-, FHIR-Profil-, Consent-, Audit-, Schlüssel- und Neustarttests; ungeprüfte oder unzulässige Datensätze gelangen nicht in den lesbaren Bestand. |
| V3 – Lebenszyklus und Qualität | Nach Spezifikation Korrektur, Löschung, Versionierung, verschlüsselte Sicherung/Recovery und Datenqualitätsmeldungen ergänzen. | Migration, Integrität, Fehler beim Wiederherstellen, Rechteentzug und Datenqualitätsfälle testen; keine provider-spezifischen Rohdaten direkt speichern. |
| V4 – Connector- und Sync-Verträge | Sichere VitaFabric-eigene Connector- und Storage-Erweiterungspunkte, synthetischen Referenz-Connector und später optionale externe Integration entwickeln; Abhängigkeit: freigegebene [Plugin-Verträge](plugins.md). Hybrid-Sync und Konfliktlösung gemäß RFC-0010 konkretisieren. | Konformitätssuite für Mapping, Validierung, Herkunft, idempotenten Import, Abbruch, Konflikte, Consent-Widerruf und Ausfälle; nachweisen, dass Erweiterungen Datenbank und Consent-Prüfungen nicht umgehen. Offline-Verhalten testen. |
| V5 – Interoperabilität erweitern | Weitere Ressourcen/Profile und standardisierte Exporte auf Grundlage konkreter Nutzerfälle und Kompatibilitätsregeln. | FHIR-Validierung gegen dokumentierte Profile, Roundtrip- und Regressionstests sowie unabhängige Interoperabilitätsprüfung vor entsprechenden Aussagen. |

Für den synthetischen Zwei-Geräte-Sync ist
[S-025](sprints/Sprint-S025-KAUSALE-VERSIONIERUNG-ZEITNACHWEISE.md) zur
kausalen Versionierung und Zeitqualität inzwischen an den
[S-024](sprints/Sprint-S024-NOSTR-ZERO-KNOWLEDGE-POC.md)-Marmot/Nostr-Transport
angeschlossen. Der Testclient unterstützt signierte Geräteepochen,
Kausalgraph, Konfliktvarianten, Dokumenttransfer und Importentscheidungen,
belegt aber weder produktive VitaFabric-Reife noch Vollständigkeit für
echte klinische Ressourcen oder Langzeitnachweise.

## Offene Fragen und Vorschläge

- Für die sechs Ressourcen gemäß RFC-0013 ist der HL7 FHIR Validator
  vorgesehen. Welche Profile, Terminologien und Versionen gelten
  für den ersten Anwendungsfall? Wie werden fehlende bzw. unzulässige Werte
  behandelt, ohne sie stillschweigend zu verändern?
- Wie wird Provenienz bei manueller Eingabe, Korrektur, Zusammenführung und
  Löschung modelliert? Die Pflichtfelder gemäß RFC-0013 umfassen Quelle,
  Connector, Zeitstempel, Original-ID, Version und Transformationsschritte;
  ihre konkrete Repräsentation benötigt Spezifikation.
- Welche lokalen Speicher- und Schlüsselmodelle erfüllen AES-256-GCM, Argon2,
  RBAC, Audit und sichere Wiederherstellung auf den gewählten Geräten?
- Wo und wie werden Einwilligung, Rollen und Widerruf durchgesetzt, auch bei
  Caches, Exporten und bereits synchronisierten Kopien?
- Wie werden Synchronisierungskonflikte, Schema-Upgrades und unvollständige
  Importe nachvollziehbar und ohne Datenverlust behandelt?
- Wie bleiben FHIR, Provenienz und Consent bei lokalem Betrieb und optionaler
  Synchronisierung durchgesetzt? Zero-Knowledge-Sync benötigt zusätzlich
  überprüfte Schlüssel-, Metadaten-, Konflikt- und Wiederherstellungskonzepte;
  eine mögliche Cloud-Verarbeitung erfordert ein separates Review.
- Welche versionsstabilen VitaFabric-Verträge erhalten Connectoren,
  Integrationen, UI- und App-Plugins, ohne ihnen direkte Datenbankzugriffe
  oder provider-spezifische Rohdatenablage zu gestatten?
- Vorschlag: Ein FHIR-Beispieldatensatz mit vollständiger Herkunft als
  gemeinsames Vertragsfixture für Clients, Connectoren und LifeWeaver.
