# Open Architecture Decisions

## Purpose

Liste blockierender oder risikoreicher Architekturentscheidungen, die vor einer
entsprechenden Implementierung ausdrücklich getroffen und versioniert werden
müssen.

## Scope

Future-Platform-Ziel, aktuelle Implementierung, Security, Persistence,
Compatibility, Plugin- und Integrationsgrenzen.

## Evidence

Die Ausgangsevidenz und Konflikte stehen in
[03-architecture-gap-analysis.md](03-architecture-gap-analysis.md) sowie
[05-migration-impact-assessment.md](05-migration-impact-assessment.md).
Kein Eintrag gilt allein deshalb als beschlossen, weil er in einem RFC
formuliert ist.

## Findings

| ID | Entscheidung / Optionen | Blockiert | Notwendige Evidenz / akzeptierendes Forum |
| --- | --- | --- | --- |
| OAD-01 | Normativer Source-of-Truth-Prozess, benannte Owner und RFC-ID-Zuständigkeit | Alle Governance-/Statusänderungen | Rollen, Entscheidungsprozess, Sign-off-Regel, versionierte Indexpflege; Maintainer/Owner |
| OAD-02 | RFC-0020-Zuordnung und Umgang mit veröffentlichten Verweisen | RFC-Reihenfolge, Referenzierung, neue RFCs | Eindeutige Nummer, Redirect-/Aliasregel, Index-/Backlink-Scan; Maintainer |
| OAD-03 | Geltungsbereich der Future-Platform-Dokumente gegenüber Slice-Verträgen | Architekturannahme | ADR/Decision Record, Konfliktauflösung, unveränderte Slice-Grenzen; Owner + Architect |
| OAD-04 | VitaFabric als Modul im Host, eigener lokaler Prozess oder separates Service | Gateway-/TCB-/Deploymententwurf | Threat Model, Fehler-/Performance-/IPC-/Offline-Messung, Migration; Security Authority + Owner |
| OAD-05 | Trust Boundary für Same-user, Admin, Kernel, WebView, IPC, Crash/Swap | Security-Claims, Release | Explizites Angreifermodell und verifizierbare Controls; Security Review |
| OAD-06 | Single-DEK versus Domain-Keys; genaue Datendomänen | Key-/Backup-/Recovery-/Domainänderung | ADR, Key Hierarchy, Recovery/Rotation, v3-Altbackup, atomare Migration/Rollback; Security Authority |
| OAD-07 | Scope von FHIR R4, Nicht-Health-Domainmodellen und Domain Ownership | Vault/Calendar/Contacts/Office, FHIR-Erweiterung | Domainmodelle, API-Owner, Cross-domain policy, no-FHIR-for-non-health; Architect/Domain Owner |
| OAD-08 | Integrated privileged Health Record versus Application-as-Plugin | Shell/Registry/Plugin-Host | UI-/Capability-/Signing-/Lifecyclemodell; Owner + Security |
| OAD-09 | Plugin/WASM/WASI-WIT-Support pro Desktop/Android/iOS/Web | Plugin-Implementierung | Referenzplattformmatrix, Sandbox-/Resource-/Update-/Signature-Nachweise; Architect + Security |
| OAD-10 | Identity-Modell für Geräte, Delegation, Familien, Zweck und Offline-Revocation | Multi-Identity/Family/Sync | Datenmodell, Grant Semantics, Revocation TTL, stale cache behavior; Identity + Security Owner |
| OAD-11 | Audit und Causal Event Semantik trennen oder verbinden | Outbox/Event Platform/Audit | Reihenfolge, Delivery, Retention, tamper model, retry, side effects; Data + Security Owner |
| OAD-12 | Causal/Sync Production Readiness und Marmot-Protokollversion | Produktivierung Nostr/Marmot | Interop, Quota, Anti-Entropy, malicious relay, MLS/Crypto-Review, Lizenz; Security + Sync Owner |
| OAD-13 | API-/Schema-/Plugin-/Backup-/Config-Supportfenster | Alle Migrationsfreigaben | Version policy, Minimum supported versions, EOL, downgrade; Owner + Maintainers |
| OAD-14 | Recovery und Downgrade: Rewrap, Altbackup, destructive reset | Identity/Key/Backupmigration | User UX, loss model, backup-before, forward recovery, killpoint test; Security + Product Owner |
| OAD-15 | Optionale LifeWeaver-Provideren, Datenfreigabe und Core-Failover | AI/MCP/Cloud | No-provider mode, consent purpose, data minimization, audit, timeout; Security + Privacy Owner |
| OAD-16 | Connect/VPN Scope, OS Privilege, Provider und Lifecycle | Connect | Explicit OS opt-in, DNS/IPv6 leak tests, update/uninstall, billing/provider contract; Security + Legal/Platform |
| OAD-17 | Plattform-Supportmatrix und mobile background behavior | Mobile/Web/Cross-platform | Supported OS list, keychain, background limits, update/security policy; Product Owner |
| OAD-18 | Performance-/Speicherbudgets und Referenzhardware | 100-MiB-Dokument, 10-GiB-Backup, Startup/Unlock | p95/p99, peak memory/disk, 4/8/10 GiB tests; Product + Performance Owner |
| OAD-19 | Observability/Telemetry/Logs im Local-first-Modell | Ops/Diagnostics | Kein unkontrollierter health export, redaction, local-only retention, opt-in; Security + Privacy |
| OAD-20 | Produktionsdatenfreigabe und interne synthetic-first Trennung | Jede Releaseentscheidung | Independent review, signing, SBOM, restore, recovery, threat/residual risk sign-off; Owner |

## Risks

- Eine Implementierung vor OAD-06 kann Schlüssel und Backups irreversibel
  aufteilen, bevor Recovery und Kompatibilität entschieden sind.
- Eine Plugin-/Shell-Implementierung vor OAD-08/OAD-09 kann privilegierte
  Integrated Applications und Drittanbieter-Plugins undifferenziert behandeln.
- Connect oder Cloudprovider vor OAD-15/OAD-16 kann die Local-first- und
  Offline-Invariante verwässern.
- Fehlende Governance nach OAD-01/OAD-02 macht Annahmen und RFC-Status
  uneindeutig.

## Recommendations

1. OAD-01 bis OAD-06 als Phase-2-Blocker behandeln.
2. Für jede Entscheidung ein ADR mit Alternativen, Konsequenzen,
  Security-Grenze, Migration und Acceptance Criteria anlegen.
3. RFC-/Spec-Texte nach Annahme explizit referenzieren, nicht umgekehrt als
   Annahme bewerten.
4. Decision Records mit Commit/Test-/Fixture-Evidenz und Deprecationdatum
   verknüpfen.
5. Nicht blockierte additive Änderungen nur hinter Feature Flag und ohne
   Security-/Data-Formatänderung erlauben.

## Open questions

- Wer darf eine Plattformentscheidung annehmen, und wer muss Security,
  Data Migration oder API Compatibility mitzeichnen?
- Welche Entscheidungen verlangen unabhängiges Review?
- Welche Mindestdauer muss eine alte Schnittstelle oder ein Backupformat
  unterstützt werden?
- Ist die nächste Phase nur Spezifikations-/Prototype-Ready oder
  Implementierungs-Ready?

## Acceptance criteria

- Jede Entscheidung hat Optionen, Owner, Blocker, Evidenz und Akzeptanzforum.
- Keine blockierte Migration startet mit offenen Entscheidungen.
- Status `ACCEPTED` wird nur in einem Decision Record dokumentiert.
- Konflikte zwischen bestehendem Contract und Zielarchitektur sind sichtbar und
  nicht implizit überschrieben.
