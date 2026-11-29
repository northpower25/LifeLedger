# Source-of-Truth-Matrix

**Stand:** 29.11.2026, Repository-Commit `ce46e40`

Diese Matrix gilt für die Architekturarbeit und löst Mehrdeutigkeiten vor
Implementierungsänderungen. Sie setzt keine bestehende RFC-Entscheidung außer
Kraft. RFCs bleiben Drafts; der eingefrorene First Offline Slice ist für diesen
Durchstich verbindlicher als ein zukünftiges Plattformziel.

## Grundsätze

1. VitaFabric ist der einzige Gesundheitsdatenpfad.
2. Consent und Capability werden bei jeder Operation geprüft.
3. Der aktuelle Slice erweitert den Featureumfang nicht.
4. OpenAPI ist künftig die technische Contract-Quelle für HTTP.
5. FHIR R4 ist die fachliche Datenbasis; lokale Slice-Profile begrenzen die
   gültige Teilmenge.
6. RFCs definieren Zielarchitektur und offene Governance. Bei Konflikten mit
   einem eingefrorenen Slice gilt der Slice für das jeweilige Release, muss
   aber als ausdrücklich begrenzte Abweichung dokumentiert werden.

| Bereich | Authoritative Source | Secondary Sources | Konflikt | Beschlussvorschlag |
|---|---|---|---|---|
| Scope des Offline-Slices | `docs/implementation/first-offline-slice.md` | RFC-0001 bis RFC-0014, `docs/review/offene-informationen-erste-testversion.md` | Ältere Verträge nennen Features außerhalb des Slice | Verbindliche Slice-Grenze; Plattformfunktionen in Plattform-Contracts trennen |
| Plattformarchitektur | Vermachte RFC-Entscheidungen; für Lebenszyklus und Grenzen RFC-0013/0014 | ADR-0002/0003, Architecture Docs | RFCs sind Drafts, einige Verträge sind als approved markiert | RFC-Konsolidierung vor Statusänderung; Slice niemals als Plattformvollabdeckung lesen |
| VitaFabric/FHIR-Datenmodell | RFC-0013 | `specifications/contracts/platform/*`, `specifications/fhir/`, RFC-0015 | Keine ausführbaren Profile/ValueSets vorhanden | Profile je Ressource vor realen Daten veröffentlichen |
| FHIR R4 Ressourcendaten | HL7 FHIR R4; projektinterne Profile in `specifications/fhir/` | Ressource-Contracts, Implementierung, OpenAPI | Implementierung ist nur strukturell geprüft | Nach Profile-Mapping korrigieren; kein nicht freigegebenes Profil als konform erklären |
| Slice-Ressourcen | `specifications/contracts/slice/*` | Slice-Spezifikation, OpenAPI, Implementierung | Die bestehenden generalisierten Contracts mischen Platform/Slice | Neue Slice-Contracts als Teilmenge mit expliziter Limitation |
| API-Technik | OpenAPI 3.1 (`docs/implementation/openapi.json`) | FastAPI, `contract_api_v1.md`, RFC-0016 | Fehlerformat, Endpunkte und Response-Modelle widersprechen sich | OpenAPI wird generiert und technisch prüfbar; Contract-Dokumente verweisen darauf |
| API-Fachsemantik | RFC-0016 plus Slice/API-Contract | OpenAPI, FastAPI | Consent/Capability/Audit in Prosa, nicht vollständig in OpenAPI | Policy-Matrix und Endpoint-Mappings ergänzen |
| Identität/Consent/Capability | RFC-0003/0004/0018, Security Contract | Slice-Spezifikation, Implementierung | Anforderungen für lokale und externe Identität vermischen sich | Für V1 lokale Owner-Sicht; externe Identität als out of scope kennzeichnen |
| Event-Schemas | RFC-0017 | RFC-0005, Event Contract, Outbox-Schema | Ausführliche Eventziele vs. reine Outbox | Maturity-Level festlegen; Outbox ist Level 1, kein Full Event Bus |
| Backup-/Restore-Format | Slice-Backup-Spezifikation | Backup Contract, Implementierung | Struktur, Passphrase und Versionierung widersprechen sich | Für V1 Slice-Format als Releaseformat einfrieren; Plattformformat erst mit Migration definieren |
| Audit und Retention | Security Contract plus Slice-Spezifikation | RFC-0004/0012/0013 | Ziel-Retention, Soft Delete und Purge fehlen | Keine Lösch-/Retention-Garantie für V1 behaupten |
| Dokumente/Attachments | Slice-Spezifikation plus neues Slice-Dokumentprofil | DocumentReference Contract, FHIR R4, Implementierung | Originalablage und 100-MB-Vertrag vs. 10-MiB-Inline-Slice | Inline-Bytes für FHIR R4 in V1 akzeptieren; separaten Storage-/Connector-Pfad roadmapen |
| Implementierung | Ausführbarer Code | OpenAPI und Tests | Code darf Contract nicht still erweitern | Nach Aktualisierung eines führenden Vertrags synchronisieren |

## Nicht-Ziele dieser Matrix

Die Matrix erzeugt keine FHIR-Konformität und keine Release-Freigabe. Sie legt
fest, welches Dokument für einen Entscheidungsbereich zuerst gelesen werden
muss. Fehlende Profile oder Validatoren bleiben P0-Blocker für reale Daten.
