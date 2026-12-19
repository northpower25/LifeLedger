# Compatibility Matrix

## Purpose

Explizite Kompatibilitätsanforderungen für Schnittstellen, Formate, Clients,
Plugins und Persistenz vor jeder Future-Platform-Migration.

## Scope

Der aktuelle Slice und die vorgeschlagene Zielplattform. Alle Matrixeinträge
beziehen sich auf Commit `9801411167ca81f22144567b83f784433b7a98bc`.

## Evidence

Implementierung, Verträge und Inventory: [01-repository-baseline.md](01-repository-baseline.md),
[02-functional-inventory.md](02-functional-inventory.md) und
[03-architecture-gap-analysis.md](03-architecture-gap-analysis.md).

## Findings

| Fläche | Aktueller Vertrag | Zielkompatibilität | Erlaubte Migration | Regressionstest | Risiko |
| --- | --- | --- | --- | --- | --- |
| HTTP API | `/api/v1`, Bearer Session, OpenAPI | Bestehende Pfade/Payloads müssen stabil bleiben oder parallel versioniert werden. | Additiv: neue Felder optional; neue Pfade. Breaking nur mit `/api/v2`-Fassade und Adapter. | Golden OpenAPI, Consumer Tests, Fehler-/Auth-Negativtests. | Client-Break, falsche Authz-Prüfung. |
| Tauri IPC | Ephemeres TLS-/Secret-/Commandmodell | Dialog, File, Key/Host Commands kompatibel über Wrapper. | Additive Commands und Capability-Gates. | Mocked Tauri + native Windows Tests. | Secret-/Privilege-Bypass, Time-out-Retry. |
| Owner/Identity | Ein Owner, Password + TOTP, Session | Bestehende Unlock-/Setup-Flows bleiben möglich. | Versionierte Identity-Records, parallele Verify-Pfade, Lazy Upgrade nach erfolgreicher Authentifizierung. | KDF-/Version-/Recovery-/Downgrade-Tests. | Kontosperre oder Schlüsselverlust. |
| Passkeys/TOTP/Windows Login | OS-/Credential-spezifische Pfade | Bestehende Auth-Methode bleibt bis ausdrückliche Abschaltung nutzbar. | Neue Faktoren additiv; Entroll-/Fallback-Vertrag nötig. | Geräteamt, Uhrskew, widerrufene Credentials, Recovery. | Lockout, Replay, Plattformbindung. |
| Consent/Capabilities | Owner-Self-Consent, drei Ressourcen, Backup-Capabilities | Bestehende Grants bleiben gleichbedeutend; neue Scopes explizit. | Scope-Versionierung und sichere Default-Erweiterung; keine implizite Rechteausweitung. | Revoke, expiry, mismatch, downgrade, delegierte Session. | Privilegieneskalation. |
| FHIR | R4, drei Ressourcentypen | Bestehende Ressourcen validieren weiterhin; neue Typen über opt-in Profile. | Profil-/Paket-Version plus Strict/Lenient-Konvertierung mit Audit. | Roundtrip, Terminologie, Bundle/Export, unbekannte Extension. | Verlust/Falschaussage klinischer Semantik. |
| Schema | `schema_version=2`, Migration 002 | Alte v2-Daten lesbar; v-neu darf old-Code nicht ohne Gate beschädigen. | Additive Spalten/Tabellen; Backup vor Migration; atomare Versionstransaktion. | Upgrade, Power Loss, Disk Full, Corrupt State, Reopen, Rollback. | Permanente Dateninkompatibilität. |
| Crypto/Keywrapper | Ein DEK, Argon2/AES-GCM, Bootstrap | Altformat muss entschlüsseln, solange unterstützte Daten existieren. | Double-read, rewrap single-write, Schlüsselgeneration isoliert, Reversibilität solange alt. | Known-answer, Wrong AAD, wrong passphrase, rotation, old backup. | Irreversibler Datenverlust. |
| Backup | Desktop Backup v3 | v3 bleibt restorebar; neue Formate haben Reader/Writer-Versionen. | Neuer Writer + v3 Reader; keine erzwungene Konvertierung ohne bestätigtes Restore. | Corrupt, truncated, wrong owner, old version, power loss, 10 GiB. | Datenverlust, Cross-Owner-Restore. |
| Dokument-Blobs | MIME/Limit/AES-GCM/opaquer Reference | Existierende Blobs bleiben offen; neue Metadaten optional. | Old reader + new writer; File-AAD unverändert oder explizit migriert. | 0/Small/100 MiB, Unicode, symlink, MIME mismatch. | Verweisbruch, Speicherpeak. |
| Events/Outbox | Lokale Tabellen und enger Causal-Slice | Audit und Sync nicht vermischen; Consumer-Versionen explizit. | Additive Envelopeversion, Adapter, Replay-Checkpoint. | Duplicate, reordered, partial, unknown version. | Doppelte Nebenwirkung, inkonsistente Projektion. |
| Causal Patient Sync | Experimentelles Eventmodell | Keine kompatible Production-Compat-Garantie bis Contract acceptance. | Nicht mit Stable-API/Storage mischen; Feature Flag. | Fork, convergence, revoke, anti-entropy. | Split brain oder unbeabsichtigte Datenfreigabe. |
| Plugin Manifest | Nicht vorhanden | Erster Exportvertrag muss versioniert, signiert und default-deny sein. | Nur additive Felder in `v1`; unknown version wird abgelehnt. | Signatur, capability mismatch, malformed, timeout, deny. | Arbiträrer Zugriff, Upstream-Break. |
| Config | Env, JSON/TOML, Tauri-Config | Vorhandene Keys und Defaults bleiben stabil. | Alias mit Warnung, nicht stilles Ändern; Schema-Version. | Config matrix, missing/unknown/old format. | Versehentlicher Cloud-/Dev-Mode. |
| Offline Core | Lokaler Betrieb dokumentiert | Kein Pflichtnetz für Login, Health Record, Backup, Restore, Viewer. | Feature-gate Relays/AI, Timeout/Circuit Breaker. | Network disabled, DNS failure, relay blocked, cold start. | Core wird vom optionalen Dienst blockiert. |
| Platform Clients | Windows Tauri | API-Vertrag wird nicht an WebView oder Windows Keys gebunden. | Versionierte Client Capabilities; serverseitig optionale Features. | Win10/11, Linux, Web, Mobile Negotiation-Matrix. | Geografisch/OS-spezifische Daten-/Auth-Differenz. |

## Compatibility principles

1. Additiv vor brechend; bestehende Syntax lesen und gültig halten.
2. Neue Writer dürfen alte Reader nur nach Abwärtskompatibilitätsprüfung
   erzeugen.
3. Double-read/single-write für Persistenz- und Config-Migration.
4. Feature Flags dürfen Security Checks nicht deaktivieren; unbekannte oder
   ungültige Capabilities sind deny.
5. Adapter gehören in die neue Grenze, nicht als versteckte Logik in Clients.
6. Alte Backups und Schlüssel werden erst nach erfolgreichem Roundtrip/Restore
   und explizitem Owner-Entscheid abgelöst.
7. Keine automatische Destruktion synthetischer oder produktiver Daten.

## Risks

- API- und DB-Versionen allein bewahren keine Semantik.
- Versionierte Container können nicht retten, wenn Keys nicht mehr
  wiederherstellbar sind.
- Testen nur gegen neu erzeugte Daten verfehlt Legacy-Migrationen.
- „Optional“ ist ohne Offline-/Timeout-Negativtest nur eine Absicht.

## Recommendations

1. Kompatibilitäts-Schema pro Interface mit Mindest-/Maximalversion festlegen.
2. Golden Fixtures aus dem aktuellen Checkout einfrieren, nicht nur erzeugte
   aktuelle Daten testen.
3. Support-/Deprecation-Policy für API, Plugin, Schema, Backup und Config
   architektonisch entscheiden.
4. Migration stets mit parallelem Altpfad und nachgewiesenem Rollback beginnen.

## Open questions

- Wie viele Versionen von API, Schema, Keywrapper und Backup werden gleichzeitig
  unterstützt?
- Gibt es eine verpflichtende Mindestlaufzeit für alte Plugin-/Clientverträge?
- Soll Legacy-Support für produktive Daten generell stärker sein als für
  synthetische Testinstallationen?
- Wer entscheidet über eine Downgrade- oder Datenkonvertierungsfreigabe?

## Acceptance criteria

- Für jedes Interface sind aktuelle Version, Ziel, Adapter, Migrationstest und
  Rollback benannt.
- Bestehende Fähigkeiten bleiben über mindestens einen explizit getesteten Pfad
  verfügbar.
- `BREAKING_CHANGE` wird nicht als Routineentwicklung freigegeben.
- Unknown Version, unknown capability und unverträgliche Migration sind
  fail-closed.
