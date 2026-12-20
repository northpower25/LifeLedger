# Functional Baseline Report

## Abschluss

**Verdikt: `BASELINE_PARTIALLY_VERIFIED`**

Der aktuelle Branch ist `DEL-003-Functional-Baseline-Freeze`. Ursprünglicher
Review-HEAD war `73a1f5d66d0a94b31e12d2a1c87d7c29ed04b603`. `main` wurde
anschließend per Merge integriert; aktueller Integrationscommit ist
`1a8aac4d308825a5a4153f52bd530c44328832fc`.

## Referenzkette

| Rolle | Commit | Befund |
| --- | --- | --- |
| Historische Baseline | `09c65c3a88a30924a990571317997f622f5be816` | Lokal verifiziert; enthält den ursprünglichen Architektur-Review. |
| Architecture Preflight | `a5e75ccb317d50dfdf7ffd9f2e2df41dc0405868` | Lokal verifiziert; direkter Nachfolger der Baseline. |
| Architecture Proposal Review | `d2ac8e2e1699906a930e34274cd147b8f3b5ad92` | Lokal verifiziert. |
| DEL-004 in `main` | `5cde22bdc8d232f6ac73a587a55d196ac42f5a4c` | PR #37 gemergt; gepinnte SQLCipher-/CI-Umgebung übernommen. |
| Integrierter PR-#36-Stand | `1a8aac4d308825a5a4153f52bd530c44328832fc` | Kontrollierter Merge; nur zwei Test-/Doku-Konflikte gelöst. |

Der Diff gegen den integrierten `main`-Stand enthält nur Baseline-Tests,
Testkonfiguration, Fixtures, Dokumentation und CI-Testanbindung. DEL-004-Pins,
Preflight, Driver, Buildscripts und Sicherheitsworkflows bleiben unverändert.

## Scope und Grenzen

Alle Änderungen dieses PRs sind Tests, Fixtures, Test-Helper,
Testkonfiguration oder Nachweisdokumentation. Es gibt keine Änderung an:

- Business-Logik oder Routen,
- Datenbankschema oder Schlüsselhierarchie,
- Backupformat,
- Nostr-, Marmot-, MLS-, Pairing- oder Sync-Protokollen,
- akzeptierten RFCs, ADRs oder Verträgen.

Historische synthetische Daten werden nicht als wertvoller Bestand konserviert.
Die neue Fixture-Version `v1` erzeugt reproduzierbare Zustände. Reale Patienten-,
Versicherungs-, Dokument- oder Schlüsselwerte sind ausgeschlossen.

## Nachgewiesen in der verfügbaren Umgebung

- 74 Desktop-Tests: 12 Node- und 62 Vitest-Tests, `PASS`.
- Vite/TypeScript-Build: `PASS`, mit bestehender Bundle-Größenwarnung.
- 323 Backend-Tests: `PASS`; 5 Windows-DPAPI-/Sidecar-Tests: `SKIP`.
- 46 fokussierte SQLCipher-/Security-/Backup-Testfälle: `PASS`.
- 100 fokussierte Nostr-/Causal-Testfälle: `PASS`.
- 15 neue DEL-003-Contract-/Fixture-/Mutationstestfälle: `PASS`.
- Der neue DB-abhängige Security-Regressionstest weist die Ablehnung und
  Entfernung eines abgelaufenen Bearer-Tokens tatsächlich nach.
- Statische OpenAPI-Vollfingerabdruck-, JSON/YAML- und
  Frontend-Client-Pfad-/Methodenprüfung: `PASS`.

## Offen und blockierend

- DEL-004-Linux-Gates sind geschlossen: Preflight `ENVIRONMENT_VERIFIED` und
  vollständige Backend-Suite grün. Windows bleibt separat.
- Windows Hello, DPAPI, Tauri-IPC, Installer und reale Windows-Produktläufe
  wurden lokal nicht ausgeführt.
- Der gepinnte externe MDK-Workspace ist nicht vorhanden. Der reale Rust/MLS
  Hosttest bleibt `BLOCKED`; ein Python-Fake-Host-Test ist kein Ersatz.
- PRES-015 bis PRES-018 enthalten Plattform-Sollziele ohne vollständige
  Implementierung oder ausreichenden plattformweiten Test.
- Der lokale Tauri-Cargo-Lauf scheiterte vor den Tests an fehlendem
  `glib-2.0`/`pkg-config`; selbst nach Einrichtung wären Windows-Pfade darauf
  nicht nachgewiesen.

Der Lauf erfolgte am realen Integrationscommit, nicht an einem historischen
Overlay. Die fünf Skips sind ausschließlich Windows-DPAPI-/Sidecar-Fälle.

Die vollständige Ergebnislage und die exakten Befehle stehen in
`test-execution-report.md`.
