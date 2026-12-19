# Recommended Implementation Sequence

## Purpose

Risikominimierte, testbare Reihenfolge für weitere Architektur- und
Implementierungsarbeit. Der Plan priorisiert Reife, Kompatibilität und
Regressionsevidenz statt Umfang.

## Scope

Vorgeschlagene nächste Phasen nach Abschluss der Phase-1-Baseline. Keine Phase
genehmigt allein durch dieses Dokument produktive Nutzung oder eine Breaking
Migration.

## Evidence

- [Repository Baseline](01-repository-baseline.md)
- [Functional Inventory](02-functional-inventory.md)
- [Architecture Gaps](03-architecture-gap-analysis.md)
- [Compatibility Matrix](04-compatibility-matrix.md)
- [Migration Impact](05-migration-impact-assessment.md)
- [Regression Plan](06-regression-protection-plan.md)
- [Open Decisions](07-open-architecture-decisions.md)

## Findings

### Phase 1a – Baseline schließen

Ziel: Reproduzierbarkeit und Evidenz des aktuellen Slice.

1. SQLCipher-Dependency und Clean-Setup dokumentieren/deklarieren.
2. Backend-Suite vollständig und auf Referenzplattform ausführen.
3. Marmot-Host über den tatsächlich vorgesehenen gepinnten Workspace-Build
   verifizieren.
4. Windows-Workflow auf diesem Commit ausführen und Ergebnis artefaktieren.
5. Doku- und Statuskonflikte RFC-0020/RFC-0021/Bewertungscommit bereinigen.

Akzeptanz: Alle verwendeten Testbefehle reproduzierbar; keine ungeklärte
Source-of-Truth-Kollision; Pre-existing failures separat dokumentiert.

### Phase 2 – Governance, Threat Model, Contracts

Ziel: Architekturentscheidungen erst entscheidbar und prüfbar machen.

1. OAD-01 bis OAD-06 entscheiden: Governance, Prozessgrenze, Threat Model,
   VitaFabric/TCB und Single-/Domain-Key.
2. Versionierte Contracts für API, IPC, Config, Schema, Backup, Event, Plugin
   und Datenownership erstellen.
3. Glossar für Core/Host/App/Plugin/VitaFabric/Capability/Consent/Event/Audit
   festschreiben.
4. Security-Negativtests und Default-Deny-Kriterien normativ machen.

Akzeptanz: Annahmestatus ist explizit; jede Security-Invariante hat Positiv-
und Negativtest; Key- und Datenmigration hat einen genehmigten Pfad.

### Phase 3 – Characterization, Compatibility und Test Gates

Ziel: Aktuellen Slice ohne Functional Regression einfrieren.

1. Golden API/OpenAPI/DB/Backup/Config/IPC-Fixtures.
2. Charakterisierungstests des Owner→Timeline→Backup→Restore-Flows.
3. Backend- und Windows-Matrix verbindlich machen.
4. Migrations-Harness mit alten v2/v3-Daten, Abbruch, Disk Full und Restore.
5. FHIR-/API-/Security-/Migration-Report an CI koppeln.

Akzeptanz: Ein migrationsähnlicher Adapter darf eingeführt werden, solange
alle Baseline-Capabilities identisch verifiziert bleiben.

### Phase 4 – Additive Plattformbasis

Ziel: Host-/Registryfähigkeiten ohne Data- oder Key-Migration.

1. Versionierte App-/Navigation-/Settings-Registry hinter Feature Flag.
2. VitaFabric-API als stabile Grenze aus dem monolithischen Modul extrahieren.
3. Telemetrie nur lokal/redacted; keine neue Cloudpflicht.
4. Health- und Sync-Audit-/Outboxverantwortung trennen.

Akzeptanz: Vorhandener Direct Flow funktioniert über denselben Adapter;
Offline-Negativtests bleiben erfolgreich; Rollback auf aktuellen Pfad ist
konfigurierbar.

### Phase 5 – Plugin/App Reference Implementation

Ziel: Minimaler, isolierter, default-deny Plugin-Slice.

1. Nur nach OAD-08/OAD-09: Manifest, WIT/API v1, Signatur, Lifecycle, quotas.
2. Referenzplugin ohne Health-Daten zuerst.
3. Kein DB-/FS-/Netz-Zugriff implizit; explicit capabilities.
4. Sandbox-/Timeout-/Malformed-/Unknown-version-Negativtests.
5. Integrated Health Record und Third-party Plugin explizit unterschiedlich
   privilegieren.

Akzeptanz: Direct Storage/IPC bypass und Privilege escalation getestet
fehlend; plugin can be disabled without Core impact.

### Phase 6 – Domain- und Key-Migration

Ziel: Nicht-Health-Datenräume bzw. Key-Domains kontrolliert ergänzen.

Nur nach OAD-06/OAD-07/OAD-14.

1. Neue, unabhängige Key-/Store-Instanzen ohne ältere Datenänderung erzeugen.
2. Double-read und Rewrap/Lazy-Migration mit Preflight-Backup.
3. v2/v3 und alle Alt-Backupfixtures vor finalem single-write testen.
4. Recovery und Rollback separat üben; keine stillschweigende Reinitialisierung.
5. Erst nach Freigabe neue Writemodelle verbindlich machen.

Akzeptanz: `BREAKING_CHANGE`-Approval, Restore aller unterstützten Backups,
Cross-Owner- und Wrong-key-deny, keine unverschlüsselte Zwischenpersistenz.

### Phase 7 – Sync, LifeWeaver und Connect als optionale Erweiterungen

1. Marmot/Nostr weiterhin Feature-gated und synthetisch.
2. Protokoll-, Security-, Relay-, Anti-Entropy- und Interop-Gates schließen.
3. LifeWeaver nur mit Purpose-bound Consent, Data-Minimierung und No-provider
   degradation.
4. Connect separat, opt-in, mit OS-Rechten, Leak- und Uninstalltests.
5. Mobile/Web erst mit stabilen Cross-platform API-/Auth-/Capability-Verträgen.

Akzeptanz: Jeder Dienst kann fehlen/timeouten/abgelehnt werden, ohne Login,
Health Record, Viewer oder lokale Backup-/Restorefunktion zu blockieren.

### Phase 8 – Production Readiness

1. Signierte Installer und Update/Rollback.
2. Unabhängige Security-, Recovery-, FHIR-, Migration- und License-Reviews.
3. SBOM, Dependency/Secret/SAST/Code Scanning, Support- und Deprecationpolicy.
4. Performance-/Speicherbudgets auf Referenzhardware.
5. Explizite Owner-Freigabe für reale Gesundheitsdaten.

## Risks

- Vorziehen von Plugin-, Key- oder Syncarbeit erhöht Daten- und
  Security-Risiko, obwohl die Baseline-Reproduzierbarkeit noch offen ist.
- Eine monolithische Extraktion kann Nebenwirkungen und Transaktionsgrenzen
  verändern, obwohl Interfaces gleich aussehen.
- Product-Scope-Erweiterung ohne FHIR-/Domain-/Ownershipentscheidung erzeugt
  inkonsistente Datenmodelle.
- Zu lange Parallelpfade erhöhen Maintenanceaufwand, sind jedoch während
  Migration sicherer als stummes Brechen.

## Recommendations

**Unmittelbar:** Phase 1a und Phase 2.
**Nicht starten:** Domain-Key-Trennung, produktiver Sync, Plugin-Host,
LifeWeaver-Exposition oder Connect/VPN.
**Parallel möglich, nur additiv:** API-Dokumentations-/Contract-Work,
Charakterisierungstests, Build-/CI-Reproduzierbarkeit und nicht-sicherheits-
kritische UI-Verbesserungen hinter Feature Gate.

## Open questions

- Wird Phase 1a als separate Wartungs-/Baseline-Phase freigegeben?
- Welcher Scope gilt als „Next implementation phase“: nur Contract/Tests oder
  erste additive Shell-Extraktion?
- Welche reale oder synthetische Datenmenge ist für Migrationstests verfügbar?
- Welcher Owner genehmigt ein Breaking oder Key-/Recovery-Änderungsfenster?

## Acceptance criteria

- Phasen haben messbare Eintritts-/Austrittskriterien und keine automatische
  Weitergabe nach Dokumentabschluss.
- Bestehende Funktionen bleiben vor jedem Phasenabschluss nachgewiesen.
- Breaking-/Key-/Sync-/Pluginphasen sind durch explizite Decision Records und
  Regressionsevidenz geschützt.
- Offline-Kern, VitaFabric-Gateway, FHIR und Default Deny bleiben Invarianten.
- Rollback und Altformat-Restore sind vor irreversiblem Writerwechsel belegt.
