# DEL-004 Test Execution Report

## Laufidentität

| Feld | Wert |
| --- | --- |
| Zeitpunkt | 2026-12-20 |
| Repository | `northpower25/LifeLedger` |
| Basis-Commit | `bf4086d1c3cd9570668aa58a4320cc204887c356` |
| Geprüfter Implementierungs-Commit | `8c2d4edb847ed4750e8726ca22e6379a375fc532` |
| Plattform | Linux x86-64, Kernel 6.12 |
| Python | 3.12.3 |
| Compiler | GCC 13.3.0 |
| SQLCipher | 4.17.0 community |
| SQLite | 3.53.3 |
| Python-Binding | `sqlcipher3` 0.6.3 |
| Crypto-Provider | OpenSSL 3.0.13 |
| Python-Lock | `backend/requirements-test.lock.txt`, `--require-hashes` |

## Ausgangsbefund

Eine saubere Umgebung mit dem bestehenden Test-Extra reproduzierte am
Basis-Commit acht Collection-Errors (`ModuleNotFoundError: sqlcipher3`).
Dies ist kein aktueller grün deklarierter historischer Lauf, sondern der vor
den Änderungen ausgeführte Baseline-Nachweis.

## Pinned Clean-Build-Lauf

Der finale Ablauf baut OpenSSL, SQLCipher, CLI und Binding ausschließlich aus
den in `backend/toolchain/sqlcipher.json` gepinnten Quellen. Der Linux-Binding
war statisch gegen OpenSSL gelinkt; `ldd` enthielt keine `libcrypto.so`- oder
`libsqlcipher`-Abhängigkeit.

Preflight-Schlüsselwerte:

- `cipher_status=1`;
- `TEMP_STORE=2` im Binding;
- `PRAGMA temp_store=2`;
- `crypto_provider=openssl`;
- `crypto_provider_version=OpenSSL 3.0.13 30 Jan 2024`;
- native Binding-/Artefakthashes wurden berechnet.

Finale Linux-Artefakthashes:

- CLI `sqlite3`:
  `404d3858f83ffa20b788f214df079454ba68786e1f5e243883a516fe9afb2892`
- `sqlcipher3`-Wheel:
  `bb529aff4f8775641d1c775b3089c6f6ef7a246058394617bdf8a00abccbe47a`
- native Binding im venv:
  `a4f9e997229d0bcadf6fda33f3c89f3c85b77b1e892eac97a7909fd4e37bbd1d`

## Testergebnis

| Metrik | Ergebnis |
| --- | --- |
| Gesamtzahl | 306 |
| Passed | 301 |
| Failed | 0 |
| Errors | 0 |
| Skipped | 5 |
| Blocked (Plattform) | Windows-CI/Hardware ausstehend |
| Builddauer | 124 s |
| Testdauer | 333,43 s |

Die fünf Linux-Skips sind:

- zwei Sidecar-TLS-Fälle, die reale Windows-DPAPI benötigen;
- Windows Device Identity mit realer DPAPI;
- Windows Identity Store Protection;
- Windows Key Wrapper Roundtrip.

Sie werden nicht als Linux-Funktionserfolg interpretiert.

Der fokussierte SQLCipher-/Backup-/Preflight-Lauf bestand mit 31/31 Tests.
Die komplette Python-Lockinstallation mit `--require-hashes` bestand
zusätzlich `pip check`.

## Reproduzierbarkeit und Supply Chain

Quellarchive und Commits wurden vor Ausführung mit den im Toolchain-Manifest
gepinnten SHA-256-Werten geprüft. Der Linux-Build erzeugt eine Inventory aus
CLI-, Wheel-, Lizenz- und Quellhashes. Python-Abhängigkeiten enthalten exakte
Versionen sowie die tatsächlich auf Linux x86-64 und Windows x64 verfügbaren
Wheel-Hashes.

Zwischenläufe hatten verschiedene Byteidentitäten gezeigt. Die Ursachen
waren ein OpenSSL-Compilerstring mit zufälligem Quellpfad und ein zufälliger
`sqlcipher3`-Quellpfad. Beide Pfade wurden entfernt oder normalisiert und die
Wheel-Timestamps wurden festgesetzt. Zwei SQLCipher-CLI-Builds waren danach
bytegleich; zwei `sqlcipher3`-Wheel-Builds waren ebenfalls bytegleich.

## Fehlerklassifikation

Es wurden im finalen Linux-Lauf keine Failed- oder Error-Fälle gefunden.
Damit gibt es für diesen Lauf keine `Environment Defect`, `Dependency/Build
Defect`, `Product Defect` oder `Test Defect`.

Offene Blocker sind Plattformbefunde, nicht abgeschwächte Assertions:

| ID | Klassifikation | Befund |
| --- | --- | --- |
| B-001 | Platform-Specific Blocker | Windows Hosted CI für den finalen PR-Commit noch ausstehend |
| B-002 | Platform-Specific Blocker | Windows Hello und Referenzhardware nicht in Hosted CI ausführbar |
| B-003 | Platform-Specific Blocker | Stromausfall, Crash Dumps, Swap/Pagefile und kompromittierter Kernel bleiben separater Threat-/Hardware-Nachweis |
| B-004 | Dependency/Build Defect | Marmot/MDK ist ein unabhängiger externer Build; nicht in SQLCipher-Evidenz subsumiert |

## Verdikt

`ENVIRONMENT_PARTIALLY_VERIFIED`

`ENVIRONMENT_VERIFIED` ist erst zulässig, wenn der commitbezogene Linux- und
Windows-Workflow erfolgreich ist und die Inventories/Preflightberichte
bewertet wurden. Historische Windows-Läufe werden dafür nicht wiederverwendet.

## Security-Review-Nachlauf

Der unabhängige Review behob zwei bestätigte HIGH/P0-Findings im bestehenden
PR: Buildtools/Packaging wurden vollständig hash-gepinnt und
`--no-build-isolation` verdrahtet; Runtime-Identity wird nun gegen die konkrete
Build-Inventory inklusive tatsächlich geladener Windows-DLL geprüft. Der
Windows-Build verwendet zudem die hashverifizierten Archive statt Git-Clones.

Am aktuellen Review-Arbeitsstand wurden zwei vollständig getrennte Clean
Builds in jeweils eigener venv ausgeführt:

- Build A: 124 s
- Build B: 124 s
- CLI und `sqlcipher3`-Wheel: jeweils bytegleich
- Preflight: `ENVIRONMENT_VERIFIED`
- vollständige Suite: 307 passed, 5 skipped, 0 failed, 0 errors, 333,43 s
- fokussierte SQLCipher-/Security-/Backup-Suite: 37 passed

Die erhöhte Gesamtzahl entspricht sechs neuen Negativtests für Inventory-,
Compiler-, Package-Lock-, DLL- und Binding-Identitätsbindung. Diese fünf
Linux-Skips bleiben unverändert Windows-DPAPI-/packaged-Sidecar-Fälle. Der
Arbeitsstand muss nach Commit als neuer PR-HEAD erneut durch den freigegebenen
GitHub-Actions-Lauf nachgewiesen werden.
