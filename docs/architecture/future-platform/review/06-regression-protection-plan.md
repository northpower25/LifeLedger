# Regression Protection Plan

## Purpose

Regressionsschutz vor, während und nach einer möglichen Migration. Der Plan
trennt aktuellen Testzustand, Umgebungsfehler und künftige Gates.

## Scope

Backend, Desktop/Tauri, Windows Packaging, SQLCipher, Backup/Restore, FHIR,
konfiguration, experimenteller Sync, spätere Plugins und Offline-Kern.

## Evidence

### Aktuelle Testbaseline am Review-Commit

| Lauf | Status | Evidenz / Ergebnis |
| --- | --- | --- |
| Desktop Node + Vitest | `VERIFIED` | `12/12` Node- und `62/62` Vitest-Tests; Befehl aus [package.json](../../../../frontend-desktop/package.json). |
| Desktop TypeScript/Vite-Build | `VERIFIED` | Build erfolgreich; Warnung eines JS-Chunks über 500 kB. |
| FHIR-Fixture-Validator | `VERIFIED` | 30 Legacy-Vektoren und 4 Sprint-02 Valid/Invalid-Paare validiert. |
| Backend-Pytest | `FEHLGESCHLAGEN / SETUP` | Nach `pip install -e 'backend[test]'` acht Collection-Fehler, da `sqlcipher3` nicht deklariert/installiert ist. Kein Backend-Test wurde evaluiert. |
| Marmot Rust | `FEHLGESCHLAGEN / SETUP` | Standalone-Crate kann `workspace.dependencies` nicht ohne den gepinnten externen Workspace-Root laden. |
| Windows CI/Installer/Tauri/MSI | `UNVERIFIED` | Nicht in Linux ausgeführt. Historische Abnahme bleibt separat dokumentiert. |

Ausgeführte aktuelle Befehle:

```bash
cd frontend-desktop
npm ci --no-audit --no-fund
npm test -- --run
npm run build

/tmp/lifeledger-phase1-venv/bin/python specifications/fhir/tests/validate_fhir_fixtures.py

python -m venv /tmp/lifeledger-phase1-venv
/tmp/lifeledger-phase1-venv/bin/python -m pip install --quiet -e 'backend[test]'
PYTHONDONTWRITEBYTECODE=1 /tmp/lifeledger-phase1-venv/bin/python \
  -m pytest -p no:cacheprovider backend/tests -q

cd backend/marmot-host
cargo test --locked
```

Historische Windows-CI- oder Owner-Ergebnisse aus dem
[Slice-Vertrag](../../../../docs/implementation/first-offline-slice.md) sind
keine Testausführung dieses Reviews.

## Findings

### Vorhandene Testebenen

- Python-Komponenten-/API-Tests unter [backend/tests](../../../../backend/tests/)
- Desktop Node-/React-Tests unter [frontend-desktop/tests](../../../../frontend-desktop/tests/)
- Rust-/Marmot-Testlayout unter [backend/marmot-host/tests](../../../../backend/marmot-host/tests/)
- FHIR-Fixtures/Validator unter [specifications/fhir/tests](../../../../specifications/fhir/tests/)
- Reservierte Cross-Component-/Offline-Layouts unter [tests](../../../../tests/)
- Windows-Workflow für Sidecar, MSI/NSIS, Smoke, Tests und optional >4-GiB
  Integritätscheck

### Fehlende oder unvollständig nachgewiesene Gates

1. **Characterization Tests**
   - Golden Request/Response, API-Fehler, Audit-Nebenwirkung, DB-Zustand,
     Backup-Manifest, IPC-Command.
   - Aktuelle Alt-Fixtures vor jeder Refaktorierung einfrieren.
2. **API Contracts**
   - OpenAPI Diff/Breaking Detector und Consumer Contract für Tauri/Web/Mobile.
   - Fehlerstatus, Idempotenz, Timeout und Authz-Negativfälle.
3. **Database Migration**
   - v2→n, unknown n, Zwischenabbruch, Disk Full, Lock, Corrupt DB,
     Restore alter Formate, Downgrade-/Forward Recovery.
4. **Configuration Compatibility**
   - Alte/neue/unknown Keys, deprecated aliases, safe defaults, Dev Mode,
     Pfad-/Portkonflikt, fehlende externe Abhängigkeit.
5. **Plugin Compatibility**
   - Manifest v1, Signature, unknown capability/version, sandbox escape, timeout,
     memory/quota, lifecycle, upgrade/downgrade.
6. **Offline Operation**
   - Clean boot, disabled DNS/network/relay/provider, timeout isolation,
     Login, Patient/Journey, viewer, backup/restore und Update ohne Service.
7. **Backup and Restore**
   - v3 forward, corrupt/truncated/wrong owner/wrong passphrase, 0/Small/10-GiB,
     symlink, Disk Full, power-loss markers, Reopen und Altformat.
8. **Security Regression**
   - Same-user/process, local HTTP fallback, unauthenticated IPC, default deny,
     capability escalation, consent revocation, audit failure, key zeroization,
     temp/cache/swap artifacts, dependency/SAST/license scans.
9. **End-to-End**
   - Setup → unlock → Patient → document → medication → timeline → viewer →
     backup → restore → unlock.
   - Optionaler Sync- und LifeWeaver-Flow darf den lokalen Core-Flow nicht
     blockieren.

### Testpyramide

| Ebene | Zweck | Pflichtzustand |
| --- | --- | --- |
| Unit/property/Known-answer | Crypto, Parser, Policy, Events, Limits | In jeder PR |
| Contract/integration | API, OpenAPI, DB, IPC, Backup, FHIR | In PRs, die betroffene Grenze ändern |
| Platform | Tauri, Windows, OS Keys, file/installer | Windows-CI |
| E2E/offline | Kernnutzerreise ohne Netzwerk | Releasekandidat |
| Migration/resilience | Legacy Fixtures, interrupts, rollback, restore | Vor Daten-/Formatänderung |
| Security | Threat-gates und Negativpfade | Vor Exposure/Release |

### CI-Gates

1. Pull Request blockiert bei Backend-/Desktop-Testfehlern, Buildfehlern oder
   API-/Schema-/Backup-Diff ohne genehmigten Compatibility Record.
2. Daten-/Crypto-/Identity-Änderung startet verpflichtende Migrations- und
   Restore-Legacy-Suite.
3. Plugin-/IPC-/Connect-Änderung startet Sandbox-/Privilege-/Network-Negativtests.
4. Main/Release startet Windows Installer, MSI/NSIS Smoke, Offline E2E,
   Security-/Dependency-/License-Scans.
5. Historische, manuell berichtete Tests werden nicht als automatisches Gate
   gezählt.

## Risks

- Testgrün bedeutet nicht risikofrei: Security, Same-user-IPC, Recovery und
  echte Windows-Hardware bleiben begrenzt.
- Dependencyinstallationsfehler können funktionale Regressionen maskieren.
- Nur neue Daten zu testen lässt Legacy-Breaks unentdeckt.
- Große Dokument-/Backupoperationen können Zeit- und Speichergrenzen noch vor
  funktionalem Fehlversagen verletzen.
- Plugin- und Cloud-Optionen können Offline-Gates erst bei Zeitüberschreitung
  auffällig machen.

## Recommendations

1. Zuerst Dependency-Reproduzierbarkeit des Backend-Tests beheben und die
   aktuelle Suite erneut ausführen; Ergebnis als neue Baseline speichern.
2. Windows-Workflow auf dem Phase-1-Commit mindestens einmal manuell
   ausführen und Artefakte/Ergebnisse versioniert referenzieren.
3. Golden Current-Slice-Fixtures vor Refactoring erstellen.
4. Forensische Persistenzprüfung für DB/WAL/SHM/Temp/Bootstrap/Blob/Preview
   dokumentieren.
5. Vorbestehende Fehlschläge in einer eigenen Baseline-Liste festhalten;
   neue Fehlschläge dagegen mit Diff zum Baseline-Artefakt blockieren.

## Open questions

- Welche Windows-/Python-/SQLCipher-Version ist Referenzplattform?
- Wer bestätigt Security-, FHIR- und Migrationstests unabhängig?
- Welche maximalen p95/p99 und Speicherbudgets gelten für 100 MiB bzw. 10 GiB?
- Wie lange werden Legacy-Backups und Schemaformate unterstützt?

## Acceptance criteria

- Jeder aktuelle Lauf wird mit Commit, Befehl, Umgebung und Ergebnis
  wiederholbar gespeichert.
- Setupprobleme, vorbestehende Fehlschläge und neue Regressionen sind getrennt.
- Architekturänderungen ohne passenden Charakterisierungs-/Negativtest gelten
  als nicht migrationsreif.
- Restore und Rollback sind an realen Version-fixtures belegt.
- Offline-Kern funktioniert ohne optionalen Cloud-/Relay-/AI-/Connect-Dienst.
