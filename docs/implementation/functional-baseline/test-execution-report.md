# Test Execution Report

Ausgangs-HEAD: `bf4086d1c3cd9570668aa58a4320cc204887c356`
Plattform: Linux, Python 3.12.3, Node 26.13.1, npm 11.20.0, Rust 1.100.1.

| Kommando | Ergebnis | Tatsächlicher Umfang |
| --- | --- | --- |
| `PYTHONPATH=backend python backend/scripts/check_functional_baseline.py` | `PASS` | 21 Contract-Pfade mit 27 Operationen, JSON/YAML, statische Frontendpfade/-methoden, 33 Requirements, 5 Golden-Fixtures; dynamische Client-Hilfsaufrufe werden als Warnungen ausgewiesen |
| `PYTHONPATH=backend python -m pytest backend/tests/test_functional_baseline.py -q` | `PASS` | 7 neue Contract-/Fixture-/Negativtests |
| `cd frontend-desktop && npm ci --no-audit --no-fund && npm test && npm run build` | `PASS` | 12 Node-Tests, 62 Vitest-Tests, TypeScript und Vite-Build |
| reine Backend-Subset-Suite (neun Dateien, siehe unten) | `PASS`/`SKIP` | 58 `PASS`, 2 Windows-DPAPI-`SKIP`, 17 bekannte fido2-Warnings |
| `PYTHONPATH=backend python -m pytest backend/tests -q` | `BLOCKED` | Acht Collection-Errors wegen fehlendem `sqlcipher3`; keine vollständige Suite ausgeführt |
| `cargo test --manifest-path frontend-desktop/src-tauri/Cargo.toml --quiet` | `BLOCKED` | Build stoppt vor Tests, weil `glib-2.0`/pkg-config fehlt |
| Marmot `backend/marmot-host/build.sh <mdk> test` | `BLOCKED` | kein gepinnter externer MDK-Workspace verfügbar |
| PR #35 `windows-build-nostr / build` | `CANCELLED` | vorhandener GitHub Actions-Lauf; kein aktueller erfolgreicher Windows-Nachweis |

## Erfolgreiches Backend-Subset

```sh
PYTHONPATH=backend python -m pytest -q \
  backend/tests/test_crypto.py \
  backend/tests/test_passkey_verification.py \
  backend/tests/test_passkey_challenge.py \
  backend/tests/test_hello_challenge.py \
  backend/tests/test_document_blobs.py \
  backend/tests/test_windows_key_wrapper.py \
  backend/tests/test_causal_patient_event.py \
  backend/tests/test_causal_graph.py \
  backend/tests/test_causal_device_identity.py
```

Ergebnis: `58 passed, 2 skipped`. Die beiden Skips sind ausschließlich:

- `test_windows_key_wrapper.py`: Requires Windows DPAPI.
- `test_causal_device_identity.py`: requires real Windows DPAPI.

## Vollständiger Backend-Blocker

```text
ModuleNotFoundError: No module named 'sqlcipher3'
```

Betroffen sind die Collection-Importe von API, Causal Store, Identity Store,
Nostr Sync, SQLCipher Storage, Backup und Windows Login. Dieser Befund wird
DEL-004 zugeordnet. Testdateien wurden nicht entfernt, übersprungen oder als
Expected Failure markiert.

## CI-Status von PR #35

Zum Ausgangszeitpunkt war PR #35 gemergt. Die Jobs `bootstrap` liefen erfolgreich.
`windows-build-nostr / build` endete `CANCELLED` und liefert daher keinen
Windows-Baseline-Nachweis.
