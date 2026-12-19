# Sprintplanung

Die Sprintnummern beschreiben eine mögliche Reihenfolge von Arbeitspaketen, keine
Termine, Releasezusagen oder Aussage über bereits erledigte Arbeit. Der
[Implementation Contract](../../implementation/first-offline-slice.md) ist für den
ersten Windows-Offline-Slice maßgeblich; freigegebene Erweiterungen haben
eigene Verträge. Die Roadmaps bleiben Vorschläge und erteilen allein keine
Umsetzungsfreigabe.

## Bestand und Prüfung

- [Sprint 01 – Vertical Slice Stabilisierung](sprint_01_vertical_slice.md)
- [Sprint 02 – FHIR Foundation](sprint_02_fhir_foundation.md)
- [Sprint 02.5 – Client-Owned Encrypted Storage](sprint_02_5_client_owned_encrypted_storage.md):
  nach erfolgreichem Windows-Test auf Owner-Wunsch unter Vorbehalt abgeschlossen;
  SQLCipher, separate Dokument-Blobs und Backup v3 implementiert, Restarbeiten
  und Security-Gates dokumentiert
- [Sprint 03 – Security & Identity](sprint_03_security_identity.md):
  03A Foundation und 03B Native Platform Identity – Produktscope entschieden,
  teilweise implementiert; Fortsetzung auf der freigegebenen Architektur
- [Sprint 04 – Document Intelligence](sprint_04_document_intelligence.md)
- [Prüfung der Sprints 01–04](review_sprints_01-04.md)

Die ersten vier Dokumente stammen aus einer früheren, breiteren Planung.
Sprint 02 wurde inzwischen erweitert und Sprint 03 durch den Projekteigentümer
inhaltlich entschieden und in 03A/03B aufgeteilt. Eine neue
Storage-/Client-Architekturentscheidung vom 03.12.2026 erfordert Sprint 02.5
vor den abhängigen Implementierungen in Sprint 03. Der Review ist eine
historische Bewertung, keine aktuelle Umsetzungsvorgabe. Die Sprint-03-
Produkterfordernisse sind festgelegt; technische Recovery-, Schlüssel- und
Windows-Designs sowie die in Sprint 02.5 aufgeführten offenen Storage-Gates
müssen für die jeweils betroffenen Arbeiten und Releases erfüllt werden.

## Abgeleitete Folge-Sprints

| Sprint | Schwerpunkt | Voraussetzung / Grenze |
| --- | --- | --- |
| [05](sprint_05_windows_acceptance.md) | Installierte Windows-App und Offline-Abnahme | Für weitere Sprints bedingt abgeschlossen; offene Prüfungen bleiben bestehen |
| [06](sprint_06_local_lifecycle.md) | Lokale Datenqualität, Fehlerpfade und Schema-Upgrades | Bedingter Abschluss von Sprint 05 genügt; keine Löschsemantik ohne Entscheidung |
| [07](sprint_07_vitafabric_contracts.md) | Versionierte VitaFabric-/FHIR-Verträge | Ressourcenumfang und Profile vor Implementierung entscheiden |
| [08](sprint_08_extensions_foundation.md) | Erweiterungsgrenzen und synthetischer Konformitätsnachweis | Freigegebene Verträge, Isolation und Capability Enforcement |
| [09](sprint_09_nextcloud_integration.md) | Optionale Integration, Nextcloud vor Home Assistant | Sprint 08 und eigene Consent-/Datenflussfreigabe |
| [10](sprint_10_lifeweaver_ai_mcp.md) | Optionale LifeWeaver-/MCP-Vorbereitung | Eigene Risiko-, Zweckbestimmungs- und Datenfreigabeprüfung |
| [11](sprint_11_release_readiness.md) | Freigabe- und Betriebsbereitschaft | Abgeschlossene Kern-Gates; keine echte Datenfreigabe ohne explizite Entscheidung |
| [12](sprint_12_client_expansion.md) | Entscheidung und Ausbau weiterer Clients | Stabiler lokaler Kern; pro Schritt nur eine Zielplattform |
| [S-024](Sprint-S024-NOSTR-ZERO-KNOWLEDGE-POC.md) | Marmot-/Nostr-Testclient | Synthetischer End-to-End-Zwei-Geräte-Sync implementiert; produktive Security-/Betriebsgates offen |
| [S-025](Sprint-S025-KAUSALE-VERSIONIERUNG-ZEITNACHWEISE.md) | Kausale Versionierung und Zeitqualität | In den Anwendungs- und Marmot/Nostr-Sync integriert; reale Daten und Zeitbelege nicht freigegeben |

Sprints 08–10 sind ausdrücklich spätere Vorschläge, keine Implementierungsfreigabe.
Sync/Relay, Zero-Knowledge-Sync, Managed Cloud, Familienfunktionen,
Marketplace und weitere FHIR-Ressourcen benötigen eigene Entscheidungen und
kleinere Folge-Backlogs. Keine optionale Funktion darf den lokalen Kern
voraussetzen oder ersetzen.

Für den ersten Durchlauf aller Sprints und die anschließende Härtung gelten
ausschließlich synthetische Daten. Offene Windows-, IPC-, Integritäts- und
Lizenzprüfungen aus Sprint 05 werden im weiteren Verlauf oder spätestens in
der Härtungsphase bearbeitet; eine Freigabe für echte Gesundheitsdaten
erfordert danach eine eigene Entscheidung.
