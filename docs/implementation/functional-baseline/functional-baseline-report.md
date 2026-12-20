# Functional Baseline Report

## Abschluss

**Verdikt: `BASELINE_PARTIALLY_VERIFIED`**

Der aktuelle Branch ist `DEL-003-Functional-Baseline-Freeze`. Quell-HEAD zu
Beginn der Arbeit war
`bf4086d1c3cd9570668aa58a4320cc204887c356`, gleichzeitig Merge-Commit von
PR #35. PR #35 war bereits gemergt; ihre Repository-Checks waren erfolgreich,
der Windows-Build lief nicht erfolgreich durch und wurde als `CANCELLED`
beendet.

## Referenzkette

| Rolle | Commit | Befund |
| --- | --- | --- |
| Historische Baseline | `09c65c3a88a30924a990571317997f622f5be816` | Lokal verifiziert; enthält den ursprünglichen Architektur-Review. |
| Architecture Preflight | `a5e75ccb317d50dfdf7ffd9f2e2df41dc0405868` | Lokal verifiziert; direkter Nachfolger der Baseline. |
| Architecture Proposal Review | `d2ac8e2e1699906a930e34274cd147b8f3b5ad92` | Lokal verifiziert. |
| Aktueller Ausgangs-HEAD | `bf4086d1c3cd9570668aa58a4320cc204887c356` | PR #35 gemergt; zugehörige Referenzdokumente sind vorhanden. |

Der Diff von der historischen Baseline bis zum Ausgangs-HEAD enthält nur
Dokumentation und keine Änderung unter `backend/`, `frontend-desktop/` oder an
den OpenAPI-Artefakten. Dadurch bleibt die funktionale Produktbasis gegenüber
dem Referenzstand unverändert.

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
- 58 datenbankunabhängige Backend-Tests: `PASS`.
- 2 Windows-DPAPI-Tests: `SKIP` mit explizitem Grund.
- 15 neue DEL-003-Contract-/Fixture-/Mutationstestfälle: `PASS`.
- Ein neuer DB-abhängiger Security-Regressionstest erzwingt die Ablehnung und
  Entfernung eines abgelaufenen Bearer-Tokens; Ausführung verbleibt bei DEL-004.
- Statische OpenAPI-Vollfingerabdruck-, JSON/YAML- und
  Frontend-Client-Pfad-/Methodenprüfung: `PASS`.

## Offen und blockierend

- Die vollständige Backend-Suite sammelt ohne `sqlcipher3` nicht; dies ist ein
  DEL-004-Umgebungsblocker, kein erwiesener Produktfehler.
- Windows Hello, DPAPI, Tauri-IPC, Installer und reale Windows-Produktläufe
  wurden lokal nicht ausgeführt.
- Der gepinnte externe MDK-Workspace ist nicht vorhanden. Der reale Rust/MLS
  Hosttest bleibt `BLOCKED`; ein Python-Fake-Host-Test ist kein Ersatz.
- PRES-015 bis PRES-018 enthalten Plattform-Sollziele ohne vollständige
  Implementierung oder ausreichenden plattformweiten Test.
- Der lokale Tauri-Cargo-Lauf scheiterte vor den Tests an fehlendem
  `glib-2.0`/`pkg-config`; selbst nach Einrichtung wären Windows-Pfade darauf
  nicht nachgewiesen.

Ein kontrollierter Testoverlay mit PR #37 erreichte für den kombinierten
Backend-Stand `323 passed, 5 skipped, 0 failed`. Das ist kein gemeinsamer
Git-Integrationscommit; der commitbezogene gemeinsame Lauf bleibt ein
nachgelagertes Gate.

Die vollständige Ergebnislage und die exakten Befehle stehen in
`test-execution-report.md`.
