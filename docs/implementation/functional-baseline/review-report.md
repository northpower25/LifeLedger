# DEL-003 Independent Review Report

## Review identity

| Feld | Wert |
| --- | --- |
| Pull Request | `#36` |
| Ursprünglicher PR-HEAD | `2982b16468d91287fc01010d7ea6fec069131715` |
| Ausgangsbase | `bf4086d1c3cd9570668aa58a4320cc204887c356` |
| Historische Baseline | `09c65c3a88a30924a990571317997f622f5be816` |
| Architecture Proposal Review | `d2ac8e2e1699906a930e34274cd147b8f3b5ad92` |
| Review-Status | Test-/Dokumentationskorrekturen auf demselben Branch |
| Geprüfter DEL-004-Branch | PR `#37`, HEAD `cb7daa3b1416b136fc015a8bc601bed7d5b9abf7` |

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
| R-004 | P1 | Session-Expiry war nur über frische Token beschrieben, nicht über einen tatsächlich abgelaufenen Bearer. | **FIXED FOR TESTING**: `test_expired_session_is_rejected_and_removed_from_protected_routes`; Ausführung bleibt DEL-004-Gate. |
| R-005 | P2 | Golden-Hashes schützten Identität, aber nicht die fachliche Gültigkeit der Fixture. | **FIXED**: deterministische IDs/Zeiten, MIME/Base64/UUID/Datum sowie Produktvalidator für `causal_patient_event` geprüft; Negativmutationstests. |
| R-006 | P2 | Dynamische Frontend-Clientaufrufe konnten statisch nicht vollständig aufgelöst werden; ein wahrer API-Pfad wurde durch Warnungen nicht behauptet. | **DOCUMENTED CONDITION**: Vollfingerabdruck schützt die eingefrorene API, dynamische Aufrufe bleiben als 31 manuelle/Runtime-Gates sichtbar; Test fordert Warnungen nicht mehr als Erfolg. |
| R-007 | P2 / Security | Tauri akzeptiert `%2e%2e` vor `reqwest`-URL-Normalisierung; ein Prefix-Ausstieg ist in der Validator-/URL-Boundary möglich. Kein Zugriff auf geschützte Health-Daten und keine Host-/Header-Injection wurde nachgewiesen. | **DOCUMENTED FINDING; PRODUCT FIX OUT OF SCOPE**: SF-DEL003-001 und Reproduktions-/Fix-Gate dokumentiert; keine bekannte Schwäche wird als erwünscht festgeschrieben. |
| R-008 | P2 | Testreports waren noch auf 7 DEL-003-Tests und 21 „Operationen“ formuliert. | **FIXED**: 15 Baseline-Testfälle, 21 Pfade und 27 repräsentative Operationen; Vollcontract separat als 108 Pfade/121 Operationen benannt. |
| R-009 | P2 | PR #37 könnte DB-Tests ermöglichen, war aber weder gemergt noch konfliktfrei. | **DOCUMENTED CONDITION**: kontrollierter gemeinsamer Integrationscommit erforderlich; keine Cherry-Pick-/Merge-Aktion. |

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
- **Integration BLOCKED im PR-HEAD:** DB-backed Identity, Consent/Capability,
  Medical, Backup, Causal Store und Nostr benötigen den gepinnten
  SQLCipher-Treiber aus DEL-004.
- **Native BLOCKED:** Windows DPAPI, Hello, Tauri-Installer/Lifecycle.
- **Rust/MDK BLOCKED:** externer MDK-Workspace fehlt.
- **Device E2E BLOCKED:** kein reales Zwei-Windows-Geräte-Szenario.

## Security-Negativtestbewertung

Vorhandene Backendtests umfassen konkrete Fail-Closed-Fälle für Consent,
Capability, TOTP-Replay, Auditfehler, Transaktionsrollback, falsche Owner,
Wrong-Key, Blob-Tamper, Backup-Truncation/Tamper und stale/revoked Devices.
Der neue Expiry-Test schließt die zuvor fehlende tatsächliche Sessionablauf-
Charakterisierung. Seine Ausführung bleibt bis DEL-004 blockiert und wird nicht
als Linux-/Unit-PASS umetikettiert.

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

PR #37 liefert SQLCipher 4.17.0, `sqlcipher3` 0.6.3, hash-gepinnten Build/Locks,
Preflight und CI. `git merge-tree` zeigt Konflikte in `backend/README.md` und
`backend/pyproject.toml`. Daher:

1. PR #36 wird als eigenständiger Test-/Dokumentationsbaseline-PR bewertet.
2. PR #37 ist kein Teil des geprüften Heads.
3. Nach Freigabe von #37 ist ein kontrollierter gemeinsamer Integrationscommit
   erforderlich.
4. Auf diesem Commit sind DEL-003-Baselinecheck und vollständige SQLCipher-
   Suite erneut auszuführen.
5. Windows und Marmot bleiben getrennte Jobs/Gates.

Ein kontrollierter temporärer Overlay-Lauf am PR-37-HEAD mit ausschließlich
DEL-003-Testdateien, Fixtures, Checker und Expiry-Test ergab:

- SQLCipher-Preflight `ENVIRONMENT_VERIFIED`;
- 16 fokussierte Baseline-/Expiry-Tests bestanden;
- vollständige Backend-Suite `323 passed, 5 Windows skips, 0 failed`;
- nur die wegen bewusst nicht zusammengeführter `pyproject.toml`-Änderung
  erwarteten UnknownMarkWarnings.

Dies ist kein gemeinsamer Git-Commit und ersetzt nicht den späteren Lauf nach
Auflösung der README-/pyproject-Konflikte.

## Merge-Verdikt

**`READY_WITH_DOCUMENTED_CONDITIONS`**

Der PR verbessert die Regressionbaseline und führt keine Produktsemantik
ein. Keine P0- oder unbehandelte P1-Testmängel bleiben. Offene Bedingungen
sind transparent: DEL-004-Integration, Windows/DPAPI/Installer, MDK/Rust und
realer Zwei-Geräte-Lauf. Die P2-Tauri-IPC-URL-Normalisierung erfordert einen
separaten Produktfix-PR, ist aber nicht als Schutzlücke mit belegtem
Health-Data-Zugriff oder als Regression aus #36 nachgewiesen. Keine
automatische Zusammenführung wird durchgeführt.
