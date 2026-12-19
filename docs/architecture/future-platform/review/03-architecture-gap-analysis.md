# Architecture Gap Analysis

## Purpose

Bewertung des Future-Platform-Konzepts gegen das aktuelle Repository ohne
Änderung bestehender Entscheidungen. Die Analyse trennt angenommene
Entscheidungen von Drafts, Spezifikationen und Vorschlägen.

## Scope

[Future Platform](../), RFCs, ADRs, Verträge, Spezifikationen, Roadmaps,
Governance und implementierter Code am Commit
`9801411167ca81f22144567b83f784433b7a98bc`.

## Evidence

- [Future-Platform-Konzept](../architecture-concept.md)
- [Gap Analysis](../gap-analysis.md)
- [Readiness Traceability](../readiness-traceability.md)
- [RFC/ADR Matrix](../rfc-adr-matrix.md)
- [Security Contract](../../../../specifications/contracts/contract_security_v1.md)
- [RFC-Index](../../../../rfc/README.md)
- [ADR-Index](../../../../adr/README.md)
- [Source of Truth Matrix](../../../../docs/architecture/source_of_truth_matrix.md)
- [First Offline Slice](../../../../docs/implementation/first-offline-slice.md)

## Findings

### Entscheidungsstatus

Nur ausdrücklich angenommene Entscheidungen dürfen als `ACCEPTED` geführt
werden. RFCs sind laut Index Vorschläge/Drafts. Das Future-Platform-Paket ist
selbst eine vorgeschlagene Readiness-/Zielarchitektur, keine Annahme.

| Entscheidungsebene | Status |
| --- | --- |
| ADR-0001 Project Principles | `ACCEPTED` |
| ADR-0004 Client-Owned Storage | `ACCEPTED` |
| ADR-0002, ADR-0003, ADR-0005 bis ADR-0007 | `PROPOSED` |
| RFC-0001 bis RFC-0022 | `PROPOSED` / Draft, auch wenn Teilinhalte implementiert sind |
| Security Contract v1 | `APPROVED FOR FIRST OFFLINE SLICE`, nicht Plattformfreigabe |
| Future Platform | `PROPOSED`; Bewertung auf älterem Commit |

### Architektur-Invarianten

| Invariante | Status | Ist-/Gap-Befund |
| --- | --- | --- |
| Local-first | `SPECIFIED` und im Slice umgesetzt | Lokaler Desktop-/API-/DB-Pfad; kein Nachweis, dass alle zukünftigen Funktionen lokal bleiben. |
| Keine Pflicht-Cloud | `SPECIFIED` | Optionaler Relay/AI darf keinen Core-Start oder Datenzugriff blockieren. LifeWeaver/Connect unimplementiert. |
| VitaFabric als kontrollierter Gateway | `PARTIALLY_IMPLEMENTED` | Gatewaylogik liegt im lokalen FastAPI-Backend; keine eigenständige externe Prozessgrenze. UI greift über API zu, nicht über DB. |
| FHIR R4 als kanonisches Health-Modell | `SPECIFIED`, `PARTIALLY_IMPLEMENTED` | Drei Ressourcen und strukturelle Validierung; kein Full-Conformance-Nachweis. Nicht-Gesundheitsdomänen dürfen nicht erzwungen in FHIR landen. |
| Explizite Identity/Authorization/Consent | `IMPLEMENTED` im Slice, Plattformvertrag offen | Aktuelle Owner-/Capability-/Consent-Checks vorhanden; Hintergrund-/Multi-Client-/Delegationssemantik fehlt. |
| Capability Access / Default Deny | `IMPLEMENTED` im Slice, `PROPOSED` Plattformweite | Keine Drittanbieter-Capabilities, Plugin-Manifeste oder Delegationsketten implementiert. |
| Auditierbarkeit | `PARTIALLY_IMPLEMENTED` | Audit-Tabelle und Events vorhanden; Retention, Lösch-/Ausfallsemantik, externe Delivery und Tamper-Beweis fehlen. |
| Keine direkte Health-DB durch Plugins | `SPECIFIED`, Pluginhost `PLACEHOLDER` | Kein Plugin-Host existiert; die Zielgrenze muss deshalb vor Exposure gebaut werden. |
| Optional LifeWeaver | `SPECIFIED`, `PLACEHOLDER` | Kein produktiver AI-/MCP-Dienst; Kern darf nicht davon abhängen. |
| Plugin-Isolation | `PROPOSED`, `PLACEHOLDER` | Kein WASM/WIT-Host, kein Sandbox-/Lifecycle-/Resource-Limit-Nachweis. |
| Versionierte Interfaces | `PROPOSED` / teilweise | OpenAPI und Formatversionen existieren; universelle Manifest-, Plugin-, Event-, DB- und Config-Verträge fehlen. |
| Offline-Kern | `IMPLEMENTED` im Slice, nicht vollständig verifiziert | Desktop baut lokal; historischer Windows-Journey-Erfolg, keine aktuelle Linux/Windows E2E. |
| Rückwärtskompatible Entwicklung | `PROPOSED`, nicht systematisch | Schnittstellenversionen vorhanden, aber keine Kompatibilitätsmatrix oder automatische Regressionstests über Versionen. |

### Kritische Widersprüche

1. **Bewertungs-Commit-Konflikt.** Das vorhandene Future-Platform-Assessment
   bewertet `29fb2ee5...`; diese Phase bewertet `9801411...`. Alte Istbefunde
   dürfen nicht unqualifiziert übernommen werden.
2. **RFC-0020-Kollision.** Health Data Sharing und OCR Provider nutzen dieselbe
   Nummer. RFC-Abhängigkeiten und externe Referenzen sind nicht eindeutig.
3. **Single-DEK gegen Domain-Keys.** Der aktuelle Security Contract beschreibt
   einen gemeinsamen Slice-DEK. Das Zielkonzept plant getrennte
   Health/Messenger/Vault/Office/Connect-Domänen. Das ist ein echter
   Key-/Backup-/Recovery-/ADR-Konflikt.
4. **VitaFabric-Gateway gegen Prozessgrenze.** Der Health-Gateway ist im
   aktuellen Code real, aber im selben lokalen Prozess. Zielarchitektur muss
   zwischen Modulgrenze, Prozessgrenze und Sandboxgrenze entscheiden.
5. **Application als Plugin gegen integrierter Health Record.** RFC-/Pluginmodel
   und integrierte Slice-Application sind nicht identisch. Shell/UI darf keine
   implizite Privilegierung erzeugen.
6. **Core, Host, VitaFabric, Event Store, Outbox und Sync-Terminologie.**
   Begriffe überlappen; Audit-, Sync-, Event- und Projektionsemantik ist
   uneinheitlich.
7. **RFC-0021 Status.** Aktueller Kopftext und vorhandene Matrix enthalten
   unterschiedliche Aussagen zur Implementierung.
8. **README versus Ist.** „No working product“ bleibt als
   Production-Warnung richtig, beschreibt aber nicht präzise den vorhandenen
   synthetischen Windows-Slice.

### Fehlende Verträge

- Trust Boundaries/Threat Model: Tauri-WebView, IPC, Sidecar, gleiche
  Nutzerprozesse, Logs, Crash Dumps, Swap, OS-Admin, Kernel und Relaissystem.
- Governance: benannte Owner, Security Authority, Annahmeverfahren,
  Ausnahmeprozess, RFC-ID-Vergabe und Konfliktauflösung.
- Identity/AuthZ/Consent: Delegation, Zweckbindung, Ressourcen- und
  Sessionbindung, Ablauf, Offline-Widerruf, idempotente Wiederholung und
  Verhalten bei Audit-/Policy-Ausfall.
- Versionierung: HTTP/API, Tauri-IPC, Event, Plugin/WIT, Manifest, Schema,
  Backup, Keywrapper, Config und Transport.
- Plugin/App-Host: Signatur, Manifest, Sandbox, Permissions, Timeout,
  Ressourcenquoten, Lifecycle, UI, Netzzugriff, Update und Abhängigkeiten.
- Nicht-Health-Daten: Domain Owner und Speichergrenzen für Vault, Kalender,
  Kontakte, Notizen, Aufgaben und Office.
- Data Lifecycle: Retention, Export, Löschung/Tombstones, Backups, Restore,
  Replikation, Quarantäne und Recovery.
- Operations: Update/Rollback, Telemetrie, Offline-Logs, Signierung, SBOM,
  Dependency-/Lizenzprüfung und Plattform-Supportmatrix.

### Architecture-versus-Implementation-Differenzen

| Zielarchitektur | Aktueller Stand | Abstand |
| --- | --- | --- |
| Platform Shell / Registry | Burger-Menü und Tauri-Screens | Kein Manifest, Registry, App-Lifecycle. |
| Modul-/WASM-Plugins | Keine Plugin-Runtime | Kritisches Plattform-Gap. |
| VitaFabric als Gateway | API-Modul/Gatewaylogik | Keine plattformweite Service-/Trust-Boundary. |
| LifeWeaver optional | Konzept | Kein Provider/MCP/Agent-Layer. |
| Causal Event Platform | enger Patient-Eventpfad | Kein universeller Event-Contract oder Producer-Lifecycle. |
| Notification Framework | lokale UI und Audit/Outbox | Keine plattformweite Delivery-/Push-Abstraktion. |
| Core Connect/VPN | keine Implementierung | Security-/OS-/Rechte-/Providerverträge fehlen. |
| Cross-platform Clients | Windows-Slice | Mobile/Web sind Platzhalter. |

## Risks

- Normative Texte können irrtümlich als akzeptierte Entscheidungen gelesen
  werden.
- Dokument-/Commitdrift erzeugt unzutreffende Implementierungs- oder
  Migrationsaussagen.
- Frühe Key-Domain-Trennung kann bestehende Backups, Recovery und Audit
  irreversibel inkompatibel machen.
- Ein Pluginhost ohne klare Security Boundary kann VitaFabric, TCB und
  Default-Deny unterlaufen.
- FHIR-Ausweitung ohne Profil-/Terminologie-/Validatorvertrag kann
  Interoperabilität verschlechtern.

## Recommendations

1. Phase 1 als dokumentierte Baseline und nicht als Architekturannahme
   abschließen.
2. Kritische Status- und Nummernkonflikte vor jeder Implementierung lösen.
3. Security/Storage/Identity/Consent-Contract zuerst in versionierte,
   maschinenprüfbare Kriterien zerlegen.
4. Abwärtskompatibilität über Adapter, Double-Read/Single-Write,
   versionierte Formate und feature-gated Übergänge erreichen.
5. Optionalität von LifeWeaver, Relays und Connect als Negativtests abbilden.

## Open questions

- Muss VitaFabric mittel-/langfristig ein separater Prozess oder nur ein
  kontrolliertes Modul mit stabiler API sein?
- Welche Datenräume benötigen harte Key-Domains, und wann?
- Bleibt die Health Record Application integriert, oder wird sie später ein
  separater, explizit privilegierter App-Typ?
- Welche Plattformen werden in Phase 2 verbindlich unterstützt?

## Acceptance criteria

- Jede Ziel-Invariante enthält Iststand, Evidenz, Gap und Entscheidungstatus.
- Kein Draft wird stillschweigend akzeptiert.
- Jeder kritische Konflikt hat eine explizite Architekturentscheidung oder
  Migrationsbehandlung.
- Erlaubte und verbotene Datenpfade sind testbar formuliert.
- Keine bestehende Entscheidung wird ohne Konfliktvermerk überschrieben.
