# Repository Baseline

## Purpose

Diese Bestandsaufnahme verankert den Architecture Review auf dem tatsächlich
geprüften Repository-Stand. Sie unterscheidet ausführbaren Code, Spezifikation,
Vorschlag, Platzhalter und ungeprüfte Absichten. Die bestehende Dokumentation
bleibt unverändert.

## Scope

- Quellen-Baseline: `main` (Arbeitsbranch für diesen Review:
  `docs/phase1-architecture-baseline`)
- Commit: `9801411167ca81f22144567b83f784433b7a98bc`
- Bewertungsdatum: 2026-12-19
- Vorheriger sauberer Zustand des Arbeitsbaums: bestätigt
- Fokus: gesamtes getracktes Repository, einschließlich Implementierung,
  Tests, CI/CD, Deployments, Verträge, RFCs, ADRs und Roadmaps

Die Bewertung ist keine Produktions-, Sicherheits- oder FHIR-Freigabe.

## Evidence

**Repositoryfacts**

```text
6815 getrackte Dateien
187 Markdown-Dateien
57 Python-Dateien
9 Rust-Dateien
8 TypeScript-Dateien
9 TSX-Dateien
```

| Bereich | Evidenz |
| --- | --- |
| Backend und lokale API | [Backend-Manifest](../../../../backend/pyproject.toml), [API-Kompositionswurzel](../../../../backend/lifeledger/app.py), [Launcher](../../../../backend/lifeledger/launcher.py) |
| Windows-/Tauri-Client | [Desktop-Manifest](../../../../frontend-desktop/package.json), [Tauri-Einstieg](../../../../frontend-desktop/src-tauri/src/main.rs), [Tauri-Konfiguration](../../../../frontend-desktop/src-tauri/tauri.conf.json) |
| Speicher | [Datenbankinitialisierung](../../../../backend/lifeledger/database.py), [SQL-Schema](../../../../backend/lifeledger/schema.sql), [Migration 002](../../../../backend/lifeledger/migrations/002_sprint02_migration.sql) |
| API-Vertrag | [OpenAPI](../../../../docs/implementation/openapi.yaml), [API-Implementierung](../../../../backend/lifeledger/app.py) |
| FHIR | [FHIR-Import](../../../../backend/lifeledger/fhir_import.py), [FHIR-Profile und Fixtures](../../../../specifications/fhir/) |
| Security | [Security Contract](../../../../specifications/contracts/contract_security_v1.md), [Krypto](../../../../backend/lifeledger/crypto.py), [Identity-Store](../../../../backend/lifeledger/identity_store.py) |
| Sync | [Nostr-Sync](../../../../backend/lifeledger/nostr_sync.py), [Marmot-Bridge](../../../../backend/lifeledger/marmot_bridge.py), [Marmot-Host](../../../../backend/marmot-host/) |
| Tests | [Backend-Tests](../../../../backend/tests/), [Desktop-Tests](../../../../frontend-desktop/tests/), [FHIR-Tests](../../../../specifications/fhir/tests/), [Marmot-Tests](../../../../backend/marmot-host/tests/) |
| CI/CD | [Repository-Workflow](../../../../.github/workflows/repository.yml), [Windows-Workflow](../../../../.github/workflows/windows-installer.yml), [Slice-Trigger](../../../../.github/workflows/windows-slice.yml) |
| Architektur | [Future-Platform-README](../README.md), [vorhandenes Assessment](../repository-assessment.md), [RFC-Index](../../../../rfc/README.md), [ADR-Index](../../../../adr/README.md) |

Statusvokabular:

- `IMPLEMENTED`: ausführbarer Code ist im aktuellen Checkout vorhanden; Funktion
  wird nicht automatisch als verifiziert.
- `PARTIALLY_IMPLEMENTED`: ein abgegrenzter Teilpfad oder Bibliotheksbaustein
  existiert, aber kein vollständiger Architektur- oder Produktumfang.
- `SPECIFIED`: normativer oder verbindlicher Dokumentvertrag.
- `PROPOSED`: Vorschlag, Draft, Roadmap oder Zielarchitektur.
- `PLACEHOLDER`: Verzeichnis oder Dokument ohne nachweisbare Implementierung.
- `DEPRECATED`: ausdrücklich als ersetzt oder nicht mehr zu verwenden markiert.
- `UNKNOWN`: Evidenz reicht für eine belastbare Zuordnung nicht aus.

## Findings

### Aktuelle Repository-Struktur

| Pfad | Status | Befund |
| --- | --- | --- |
| `backend/` | `IMPLEMENTED` | Python-3.12-/FastAPI-Laufzeit mit lokalem SQLCipher-Speicher, Identity/MFA, FHIR-Slice, Backup/Restore und experimentellem Sync. |
| `frontend-desktop/` | `IMPLEMENTED` | React-/TypeScript-/Tauri-2-Client für den Windows-Slice. Desktop-Quelltests und Vite-Build wurden in diesem Review ausgeführt. |
| `backend/marmot-host/` | `PARTIALLY_IMPLEMENTED` | Rust-Host, der laut Manifest in einen externen, gepinnten Marmot-Workspace kopiert wird; Standalone-Testlauf im Checkout scheiterte am fehlenden Workspace. |
| `frontend-mobile/`, `frontend-web/` | `PLACEHOLDER` | README-/Planungsorte, keine ausführbare Anwendung. |
| `platform/core/`, `platform/vitafabric/`, `platform/lifeweaver/` | `PARTIALLY_IMPLEMENTED` / `PLACEHOLDER` | Verantwortlichkeiten sind beschrieben; Core-/VitaFabric-Funktionen liegen eng gekoppelt im Slice-Backend, LifeWeaver ohne produktiven Dienst. |
| `plugins/`, `integrations/homeassistant/` | `PLACEHOLDER` | Keine allgemeine Plugin-Runtime, kein Home-Assistant-Connector. |
| `docker/`, `kubernetes/`, `infrastructure/` | `PROPOSED` / `PLACEHOLDER` | Reservierte oder dokumentierte Betriebsziele; kein vollständiger produktiver Plattform-Stack. |
| `tools/` | `PLACEHOLDER` | Kein allgemeines Entwickler- oder Migrationsframework nachgewiesen. |

### Implementierungsreife

**Aktuelle Reife: begrenzter, funktional getesteter Prototyp/Slice, keine
produktreife Plattform.**

Der [First Offline Slice](../../../../docs/implementation/first-offline-slice.md)
begrenzt den Funktionsumfang auf synthetische Daten, Windows Desktop, einen
lokalen Owner und `Patient`, `DocumentReference` sowie `MedicationStatement`.
Quellcode belegt mehr als ein bloßes Architektur-Gerüst. Das [README](../../../../README.md)
ist mit seiner pauschalen Aussage „not a working product“ jedoch weiterhin als
Produktwarnung korrekt: Aus dem Slice folgt keine Plattform- oder
Produktionsfreigabe.

### Laufzeit und Build

- Python `>=3.12`, Paket `lifeledger-offline-api` `0.1.2`.
- Laufzeitbibliotheken: FastAPI, Uvicorn, Argon2, Cryptography, FIDO2 und PyOTP.
- SQLCipher wird zur Laufzeit über `sqlcipher3.dbapi2` geladen. Diese
  Abhängigkeit fehlt im Python-Manifest; der vollständige Backend-Testlauf
  brach daher in der isolierten Standardinstallation bereits bei der Erfassung
  der Tests ab.
- Desktop: React 19, TypeScript 5.8, Vite 6, Vitest 5, Tauri 2.
- Rust-Host: Tauri plus Windows-spezifische Schlüssel-/IPC-Pfade.
- Marmot-Host: bewusst nur als in einen externen Workspace kopierbares Crate
  gepackt.

### Persistenz und Migrationsstand

- Hauptdatenbank: lokale SQLCipher-Datei; Pfad aus
  `LIFELEDGER_DATABASE` oder plattformspezifischem Standard.
- Separater Bootstrap-Schlüsselwrapper (`.bootstrap.json`).
- Application-layer-verschlüsselte FHIR-/Consent-/Capability-/Audit-/Outbox-
  Payloads.
- Separat verschlüsselte Dokument-Blobs.
- Versionen für Schema, Identity, Crypto und Backupformat sind vorhanden.
- Das Schema startet bei Version 2; gefunden wurde nur die nummerierte
  Migration 002 für `coverages`.
- Kein generischer, getesteter Upgrade-/Downgrade-/Rollback-Pfad für produktive
  Daten wurde nachgewiesen.

### APIs und Integrationen

- Öffentliche Schnittstelle: lokale HTTPS-API unter `/api/v1` mit Bearer
  Session; maschinenlesbarer OpenAPI-Vertrag.
- Domänen: Owner/Auth, Passkey/TOTP/Windows Login, Patienten, Dokumente,
  Medikation, FHIR-Export, Timeline, Consent, Backup/Restore und Readiness.
- Interne Schnittstellen: Tauri-Commands/IPC, SQLCipher-Repository,
  Dokument-Blob-Store, Crypto-/Identity-Module, optionaler Nostr/Marmot-Pfad.
- Home Assistant, allgemeine Cloud-/AI-Integrationen und Drittanbieter-Plugins
  sind nicht implementiert.

### Verifikation des aktuellen Commits

| Befehl | Ergebnis |
| --- | --- |
| `npm ci && npm test -- --run && npm run build` im Desktop | `12/12` Node-Tests und `62/62` Vitest-Tests bestanden; TypeScript/Vite-Build bestanden. Vite meldete einen Chunk größer als 500 kB als Build-Warnung. |
| Python-Fixture-Validator | 30 Legacy-Vektoren und 4 Sprint-02 Valid/Invalid-Paare validiert. |
| Backend `pytest` in isolierter Installation | `UNVERIFIED/FEHLGESCHLAGEN`: 8 Collection-Fehler, weil `sqlcipher3` fehlt. Das ist kein Nachweis eines funktionalen Backend-Fehlers, aber ein reproduzierbarer Baseline-/Dependency-Defekt. |
| `cargo test --locked` im Marmot-Host | `UNVERIFIED/FEHLGESCHLAGEN`: Manifest erbt Workspace-Abhängigkeiten, aber das Repository enthält den erwarteten externen Workspace-Root nicht. |
| Windows-Installer, Tauri-Sidecar, MSI-Smoke, >4-GiB-Speichertest | In dieser Linux-Umgebung nicht ausgeführt. Historische CI-/Owner-Ergebnisse sind Dokumentevidenz, nicht Re-Execution auf diesem Commit. |

## Risks

1. Der Future-Platform-Bericht nennt `29fb2ee...`, nicht den aktuellen Commit.
2. Python-Testinstallation ist nicht aus dem Manifest reproduzierbar.
3. Marmot-Tests sind nur über den dokumentierten Workspace-Kopierpfad
   reproduzierbar.
4. Build-Erfolg des Web-/React-Frontend-Bündels beweist keine native
   Tauri-/Windows-/Installer-Funktion.
5. SQLCipher, Backupformat und Schlüsselwrapper bilden ohne getestete
   Migrationskette ein hohes Kompatibilitäts- und Datenverlustrisiko.
6. Das Backup-/Dokumentmodell hat bekannte Speicher- und Time-out-Effekte;
   Vollgrößen- und Stromausfallnachweise fehlen.

## Recommendations

1. Commit-, Branch- und Ausführungsdatum in jedem zukünftigen Review als
   maschinenlesbare Metadaten führen.
2. `sqlcipher3` bzw. den plattformabhängigen Treiber als reproduzierbare
   Dependency/Setup-Stufe deklarieren.
3. Marmot-Workspace-Build als expliziten CI-Einstieg statt Standalone-Manifest
   dokumentieren.
4. Für jede Produktionsfähigkeit mindestens Charakterisierungs-, Negativ-,
   Migrations- und Plattformtests verlangen.
5. Die bestehende Plattformdokumentation nicht als Implementierungsbeweis
   verwenden.

## Open questions

- Welche Python-Distribution und welches SQLCipher-Paket sind für Windows
  offiziell unterstützt?
- Welche branchbasierte und vom Commit abhängige CI-Evidenz gilt für Phase 1?
- Sind alle getrackten, extern beigesteuerten FHIR-Paketdateien lizenz- und
  versionsmäßig freigegeben?
- Darf der synthetische Slice in absehbarer Zeit vollständig abwärtskompatibel
  oder nur durch explizite Reinitialisierung entwickelt werden?

## Acceptance criteria

- Baseline enthält Commit, Branch, Dateipfade und reproduzierbare Befehle.
- Jeder Funktionsanspruch ist als Code-, Test-, Konfigurations- oder
  Dokumentevidenz markiert.
- Historische Reviews und CI-Abnahmen sind nicht als aktuelle Ausführung
  dargestellt.
- Platzhalter sind von Teilimplementierungen getrennt.
- Diese Dokumentation ist die einzige Änderung des Phase-1-Reviews.
