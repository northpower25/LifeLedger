# Backend

The offline API has a FastAPI development service under `lifeledger/`. It
uses SQLite behind the VitaFabric access path and supports only synthetic
`Patient`, `Coverage`, `DocumentReference`, and `MedicationStatement` data.
See the [implementation contract](../docs/implementation/first-offline-slice.md)
for fixed assumptions and security limitations.

## Pinned test environment

The backend test suite requires the repository-owned SQLCipher 4.17.0 build.
It must not use an unverified wheel or fall back to standard SQLite. From the
repository root:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install \
  --require-hashes --requirement backend/requirements-build.lock.txt
python backend/scripts/build_sqlcipher_linux.py \
  --output "$PWD/.sqlcipher"
python -m pip install --require-hashes \
  --requirement backend/requirements-test.lock.txt
python -m pip install --no-deps --editable "./backend[test]"
export LIFELEDGER_SQLCIPHER_CLI="$PWD/.sqlcipher/sqlite3"
export LIFELEDGER_SQLCIPHER_BUILD_INVENTORY="$PWD/.sqlcipher/build-inventory.json"
python backend/scripts/sqlcipher_preflight.py
```

The Linux build downloads and SHA-256-verifies the pinned SQLCipher, OpenSSL
and `sqlcipher3` source archives. It statically links OpenSSL 3.0.13 into the
CLI and Python extension. The generated `build-inventory.json` records source
revisions and artifact hashes.

On Windows PowerShell, use `.venv\Scripts\Activate.ps1`, run
`backend/scripts/build_sqlcipher_windows.ps1`, then set:

```powershell
$env:LIFELEDGER_SQLCIPHER_CLI = "$env:RUNNER_TEMP\lifeledger-sqlcipher\sqlite3.exe"
$env:LIFELEDGER_SQLCIPHER_CRYPTO_DLL = "$env:RUNNER_TEMP\lifeledger-sqlcipher\libcrypto-3-x64.dll"
$env:LIFELEDGER_SQLCIPHER_BUILD_INVENTORY = "$env:RUNNER_TEMP\lifeledger-sqlcipher\build-inventory.json"
python backend/scripts/sqlcipher_preflight.py
```

The Windows builder is CI-oriented and requires the pinned Visual Studio 2022
C++ tools and Strawberry Perl on `windows-2022`. It writes the same inventory.

Run all backend tests only after preflight succeeds:

```sh
python -m pytest backend/tests
```

Missing `sqlcipher3`, the CLI or the exact runtime metadata is a test
environment error with a non-zero exit. It is not a skipped test and must not
be replaced with standard SQLite. The preflight also requires a build
inventory and rejects a CLI, binding or Windows crypto DLL whose hash differs
from that inventory. On Windows it enumerates the Python process's loaded
modules with typed Win32 signatures and retries if the module list grows.
Failures identify the platform and machine and include a Win32 error code when
the operating system provides one; the output path still receives a rejected
environment report for CI diagnostics.

For local API development, set `LIFELEDGER_DEV_MODE=1` after the pinned build
and run `uvicorn lifeledger.app:app --host 127.0.0.1 --port 8765` from
`backend/`. Without the explicit development flag the API rejects requests
unless started by its Tauri host with the private IPC secret. The development
API binds only to loopback. Do not expose it to a network or use real health
data.

The database-independent DEL-003 artifact and deterministic fixture checks
can be run separately, after installing the backend test extra:

```sh
PYTHONPATH=backend python backend/scripts/check_functional_baseline.py
PYTHONPATH=backend python -m pytest backend/tests/test_functional_baseline.py -q
```

These static checks do not replace SQLCipher preflight or the complete backend
suite.

Regenerate the checked-in OpenAPI contract after changing routes or schemas:

```sh
PYTHONPATH=backend python backend/scripts/export_openapi.py
```

This refreshes both `docs/implementation/openapi.json` and
`docs/implementation/openapi.yaml`.
