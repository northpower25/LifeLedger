# Final Integration Test Execution Report

## Commit- und Laufidentität

| Feld | Wert |
| --- | --- |
| Ursprünglicher PR-#36-HEAD | `73a1f5d66d0a94b31e12d2a1c87d7c29ed04b603` |
| Ausgangsbase | `bf4086d1c3cd9570668aa58a4320cc204887c356` |
| Aktueller `main`-HEAD / DEL-004-Merge | `5cde22bdc8d232f6ac73a587a55d196ac42f5a4c` |
| PR-#37-HEAD im Merge | `cb7daa3b1416b136fc015a8bc601bed7d5b9abf7` |
| Integrationsmethode | `git merge --no-ff origin/main` |
| Integrationscommit | `1a8aac4d308825a5a4153f52bd530c44328832fc` |
| Plattform | Linux x86-64, Python 3.12.3, Node 26.13.1, npm 11.20.0, Rust 1.100.1 |
| SQLCipher | 4.17.0 community / SQLite 3.53.3 / `sqlcipher3` 0.6.3 |
| Crypto | OpenSSL 3.0.13, statisch im Linux-Binding |

Nur `backend/README.md` und `backend/pyproject.toml` hatten Textüberschneidungen.
Aufgelöst wurden ausschließlich die DEL-003-Dokumentation und zusätzlichen
Testabhängigkeiten/-marker. `setuptools==80.9.0`, Lockfiles, SQLCipher-/OpenSSL-
Pins, Driver, Preflight, Buildscripts und DEL-004-Workflows blieben unverändert.

## SQLCipher-Umgebung

```sh
python -m venv /tmp/lifeledger-final-integration-venv
.../python -m pip install --require-hashes \
  --requirement backend/requirements-build.lock.txt
.../python backend/scripts/build_sqlcipher_linux.py \
  --output /tmp/lifeledger-final-integration-sqlcipher
.../python -m pip install --require-hashes \
  --requirement backend/requirements-test.lock.txt
.../python -m pip install --no-deps --no-build-isolation \
  --editable "./backend[test]"
```

Preflight:

```sh
LIFELEDGER_SQLCIPHER_CLI=/tmp/lifeledger-final-integration-sqlcipher/sqlite3 \
LIFELEDGER_SQLCIPHER_BUILD_INVENTORY=/tmp/lifeledger-final-integration-sqlcipher/build-inventory.json \
PYTHONPATH=backend \
.../python backend/scripts/sqlcipher_preflight.py \
  --output /tmp/lifeledger-final-preflight.json
```

Ergebnis: `ENVIRONMENT_VERIFIED`, `cipher_status=1`, `TEMP_STORE=2`,
SQLCipher 4.17.0, SQLite 3.53.3, Binding 0.6.3, OpenSSL 3.0.13. Binding und
CLI stimmen mit der Build-Inventory überein; es gibt keinen Standard-SQLite-
Fallback.

## Backend- und Baseline-Läufe

| Kommando/Gruppierung | Ergebnis | Dauer |
| --- | --- | --- |
| vollständige Suite: `python -m pytest backend/tests -q` | `323 passed, 5 skipped, 0 failed, 0 errors` | 329,12 s |
| SQLCipher/Security/Backup Marker | `46 passed, 282 deselected, 0 failed` | 9,27 s |
| Nostr/Causal fokussiert | `100 passed, 0 failed` | 177,90 s |
| `pytest backend/tests/test_functional_baseline.py -q` | `15 passed` | 8,66 s |
| `PYTHONPATH=backend python backend/scripts/check_functional_baseline.py` | PASS: 21 Pfade, 27 repräsentative Operationen, 33 Requirements, Vollcontract-Fingerprint | 0,00 s im CI-Timing nicht separat gemessen |

Die fünf Linux-Skips sind ausschließlich:

- Python- und packaged-Sidecar-TLS-Tests: Windows DPAPI;
- reale Windows Device Identity: Windows DPAPI;
- Windows Identity Store Protection: Windows DPAPI;
- Windows Key Wrapper Roundtrip: Windows DPAPI.

Sie werden nicht als Linux-Funktionserfolg bewertet. Im Integrationslauf gab
es keine Collection Errors und keine ungeklärten Skips.

## Frontend und Rust

```sh
cd frontend-desktop
npm ci --no-audit --no-fund
npm test
npm run build
```

Ergebnis:

- Node: `12 passed, 0 failed`;
- Vitest: `62 passed, 0 failed`;
- TypeScript/Vite: PASS, bestehende Bundle-Größenwarnung.

Der Rust-Lauf
`cargo test --manifest-path frontend-desktop/src-tauri/Cargo.toml --quiet`
blieb vor Teststart wegen fehlendem Linux-Systempaket `glib-2.0/pkg-config`
`BLOCKED`. Er belegt weder Windows Hello/DPAPI noch Installer-/Sidecar-E2E.

## Fehlende Plattformgates

- Windows-DPAPI/Hello und Hardware: `BLOCKED`;
- Windows Tauri/Sidecar/Installer: `BLOCKED` lokal;
- Rust/Marmot mit gepinntem MDK: `BLOCKED` lokal;
- reales Zwei-Windows-Geräte-E2E: `BLOCKED`;
- Swap/Pagefile/Power-Loss/Crash Dump: separater OS-/Hardware-Nachweis;
- PRES-015/PRES-016/PRES-017/PRES-018: zukünftige Plattformgates oder
  unvollständige plattformweite Evidenz.

## Vergleiche

Der frühere Kontrolloverlay meldete `323/5`; dieser aktuelle Integrationslauf
bestätigt dieselbe Testmenge am echten gemeinsamen Commit. `action_required`,
`not_run`, `cancelled`, `skipped` und `pending` werden nicht als erfolgreiche
CI-Ausführung gezählt. GitHub-Run-IDs des finalen Integrations-HEADs werden im
PR-Review-Kommentar nach dessen Push festgehalten.
