# DEL-003 Independent Review Report

## Review identity

| Feld | Wert |
| --- | --- |
| Pull Request | `#36` |
| Ursprünglicher Review-HEAD | `73a1f5d66d0a94b31e12d2a1c87d7c29ed04b603` |
| Ausgangsbase | `bf4086d1c3cd9570668aa58a4320cc204887c356` |
| Historische Baseline | `09c65c3a88a30924a990571317997f622f5be816` |
| Architecture Proposal Review | `d2ac8e2e1699906a930e34274cd147b8f3b5ad92` |
| Review-Status | Finaler Main-Integrationsreview |
| DEL-004-Merge | `5cde22bdc8d232f6ac73a587a55d196ac42f5a4c` |
| Integrationscommit | `1a8aac4d308825a5a4153f52bd530c44328832fc` |

## Diff-Scope

Der ursprüngliche PR umfasst 20 Dateien: eine CI-Erweiterung, Backend-Test-
Konfiguration, deterministische Golden-Fixtures, einen Contract-/Baseline-
Checker, 7 zunächst hinzugefügte Baseline-Testfunktionen und den vollständigen
Dokumentationssatz unter `docs/implementation/functional-baseline/`.

Die Review-Korrekturen erweitern ausschließlich:

- Backend-Testabhängigkeiten und pytest-Marker;
- `backend/tests/test_functional_baseline.py`;
- `backend/tests/test_api.py` um einen DB-abhängigen Expiry-Negativtest;
- die Requirements-, Contract- und Fixture-Prüflogik;
- Baseline-Reports und Findings.

Kein Produktcode, API-Route, Datenbankschema, Schlüsselmaterial, Backupformat,
Crypto-, Nostr-, Marmot-, MLS-, Pairing- oder Sync-Protokoll wurde geändert.

## Befunde

| ID | Priorität | Befund | Status |
| --- | --- | --- | --- |
| R-001 | P1 | PyYAML wurde vom neuen Checker importiert, aber nicht im PR-eigenen Test-Extra deklariert. | **FIXED**: `PyYAML>=6,<7` ergänzt; Clean-venv-Lauf erfolgreich. |
| R-002 | P1 | Contract-Check prüfte nur 21 repräsentative Pfade/Methoden und hätte koordinierte Request-/Response-/Model-/Status-Änderungen übersehen. | **FIXED**: vollständiger kanonischer OpenAPI-SHA-256, OpenAPI-API-Version und eindeutige `operationId`-Prüfung; Mutationstests. |
| R-003 | P1 | Matrix prüfte Pfadexistenz, aber nicht Domain Owner, Testebene, `new_test_or_gap` oder pytest-Selektor. `PRES-020` konnte dadurch überbeansprucht wirken. | **FIXED**: Schema-, Owner-, Level-, Selector- und Nonempty-Prüfung für alle 33 IDs; Mutationstests. |
| R-004 | P1 | Session-Expiry war nur über frische Token beschrieben, nicht über einen tatsächlich abgelaufenen Bearer. | **FIXED AND EXECUTED**: Expiry-Test in gepinnter Vollsuite grün. |
| R-005 | P2 | Golden-Hashes schützten Identität, aber nicht die fachliche Gültigkeit der Fixture. | **FIXED**: deterministische IDs/Zeiten, MIME/Base64/UUID/Datum sowie Produktvalidator für `causal_patient_event` geprüft; Negativmutationstests. |
| R-006 | P2 | Dynamische Frontend-Clientaufrufe konnten statisch nicht vollständig aufgelöst werden; ein wahrer API-Pfad wurde durch Warnungen nicht behauptet. | **DOCUMENTED CONDITION**: Vollfingerabdruck schützt die eingefrorene API, dynamische Aufrufe bleiben als 31 manuelle/Runtime-Gates sichtbar; Test fordert Warnungen nicht mehr als Erfolg. |
| R-007 | P2 / Security | Tauri akzeptiert `%2e%2e` vor `reqwest`-URL-Normalisierung; ein Prefix-Ausstieg ist in der Validator-/URL-Boundary möglich. Kein Zugriff auf geschützte Health-Daten und keine Host-/Header-Injection wurde nachgewiesen. | **DOCUMENTED FINDING; PRODUCT FIX OUT OF SCOPE**: SF-DEL003-001 und Reproduktions-/Fix-Gate dokumentiert; keine bekannte Schwäche wird als erwünscht festgeschrieben. |
| R-008 | P2 | Testreports waren noch auf 7 DEL-003-Tests und 21 „Operationen“ formuliert. | **FIXED**: 15 Baseline-Testfälle, 21 Pfade und 27 repräsentative Operationen; Vollcontract separat als 108 Pfade/121 Operationen benannt. |
| R-009 | P2 | PR #37 war vor dem Review noch nicht mit #36 integriert. | **FIXED**: `main` per kontrolliertem Merge integriert; nur README/pyproject-Konflikte gelöst, DEL-004-Dateien unverändert. |

## Requirement-to-Test-Coverage

Alle 33 IDs `BASE-001..013` und `PRES-001..020` enthalten:

- Funktionsbeschreibung;
- Implementierungspfade;
- vorhandene Testselektoren;
- neuen Test oder expliziten Gap;
- Testebenen;
- Laufzeit;
- Ergebnis und konkreten Blocker;
- Preservation-Gate;
- zukünftigen Domain Owner.

Die Testebenen werden strikt als `documented`, `static`, `unit`, `contract`,
`integration`, `native` oder `device_e2e` benannt. Das Vorhandensein einer
Ebene ist kein PASS. Erst `result` und `preservation_gate` bestimmen den
nachgewiesenen Stand.

## Statische und ausführbare Abdeckung

- **Dokumentiert/statistisch gefroren:** vollständiges OpenAPI JSON und YAML,
  108 Pfade/121 Operationen, 33 Requirements, 5 Fixtures.
- **Static PASS:** Vollfingerabdruck, Request-/Response-/Component-Änderungen,
  JSON/YAML-Parität, Security-Scheme, repräsentative Clientpfade/-methoden.
- **Unit PASS:** neue Fixture-/Contract-/Mutationstests, bestehende Crypto-,
  Blob-, Passkey-, Challenge- und Causal-Event-Tests.
- **Integration PASS:** DB-backed Identity, Consent/Capability, Medical, Backup,
  Causal Store und Nostr liefen mit `323 passed, 5 Windows skips`.
- **Native BLOCKED:** Windows DPAPI, Hello, Tauri-Installer/Lifecycle.
- **Rust/MDK BLOCKED:** externer MDK-Workspace fehlt.
- **Device E2E BLOCKED:** kein reales Zwei-Windows-Geräte-Szenario.

## Security-Negativtestbewertung

Vorhandene Backendtests umfassen konkrete Fail-Closed-Fälle für Consent,
Capability, TOTP-Replay, Auditfehler, Transaktionsrollback, falsche Owner,
Wrong-Key, Blob-Tamper, Backup-Truncation/Tamper und stale/revoked Devices.
Der neue Expiry-Test schließt die zuvor fehlende tatsächliche Sessionablauf-
Charakterisierung. Der Test wurde in der aktuellen gepinnten Vollsuite
ausgeführt und als PASS nachgewiesen.

Für Tauri ist kein Host- oder Scheme-Switch und keine Header-Injection
nachgewiesen: Zielhost ist intern auf den gepinnten Loopback-HTTPS-Sidecar
fixiert, Authorization akzeptiert nur `Bearer ` und lehnt ASCII-Steuerzeichen
ab. Der nachgewiesene `%2e%2e`-Validator-/URL-Normalisierungs-Bypass ist P2,
weil derzeit kein belegter Zugriff auf geschützte Daten daraus folgt; er ist
ein separates Produktfix-Gate.

## Nostr/Marmot-Bewertung

Backend-Fake, Frontend-Mock, Rust/MDK-Host und realer Zwei-Windows-Geräte-Test
sind getrennt. Vorhandene Backendtests charakterisieren Pairing, Epoch,
Revocation, FULL/NEW_ONLY, Consent-Rechecks, Replay, Dedupe, Causal Gap,
Collision und targeted Import. Der einzelne Rust-/LocalRelay-Test ist ein
Marmot/MLS-Integrationsnachweis im gepinnten MDK-Workspace, nicht produktive
Interoperabilität. Windows, MDK und reales Geräte-E2E bleiben offen.

## DEL-004-Integrationsstatus

PR #37 ist in `main`. Der PR-#36-Branch wurde per
`git merge --no-ff origin/main` integriert. Konflikte bestanden nur in
`backend/README.md` und `backend/pyproject.toml`. Dabei blieben
`setuptools==80.9.0`, Lockfiles, SQLCipher-/OpenSSL-Pins, Preflight, Driver,
Buildscripts und Windows-/Linux-Workflows unverändert.

Am echten Integrationscommit:

- Preflight `ENVIRONMENT_VERIFIED`;
- vollständige Backend-Suite `323 passed, 5 Windows skips, 0 failed`;
- fokussierte Security/Storage/Backup-Suite `46 passed`;
- fokussierte Nostr/Causal-Suite `100 passed`;
- DEL-003-Tests `15 passed`;
- 12 Node- und 62 Vitest-Tests sowie Vite-Build grün.

Windows und Marmot bleiben getrennte Plattformjobs; ein Rust-Lauf blockierte
lokal bereits vor Tests wegen fehlendem `glib-2.0/pkg-config`.

## Merge-Verdikt

**`READY_WITH_DOCUMENTED_CONDITIONS`**

Der PR verbessert die Regressionbaseline und führt keine Produktsemantik
ein. Keine P0- oder unbehandelte P1-Testmängel bleiben. Offene Bedingungen
sind transparent: Windows/DPAPI/Installer, MDK/Rust und
realer Zwei-Geräte-Lauf. Die P2-Tauri-IPC-URL-Normalisierung erfordert einen
separaten Produktfix-PR, ist aber nicht als Schutzlücke mit belegtem
Health-Data-Zugriff oder als Regression aus #36 nachgewiesen. Keine
automatische Zusammenführung wird durchgeführt.
