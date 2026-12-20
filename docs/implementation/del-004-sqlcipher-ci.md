# DEL-004: Reproduzierbare gepinnte SQLCipher-Backend-CI

- Status: `IMPLEMENTED / PARTIALLY VERIFIED`
- Verknüpft: `DEL-004`, `GAP-P2-004`, `BASE-002..008`,
  `PRES-002..006`, `PRES-019..020`
- Vertragsgrundlage:
  `specifications/storage/sqlite_database_encryption_gate_v1.md` und
  `specifications/contracts/contract_security_v1.md`
- Ziel: die Tests in einer eindeutig identifizierten SQLCipher-4.17.0-Umgebung
  ausführen, ohne Standard-SQLite, einen anderen Build oder ein stilles Skip
  zuzulassen

## 1. Versions- und Toolchainvertrag

`backend/toolchain/sqlcipher.json` ist die einzige Quelle für die Versions-
und Quellpins der SQLCipher-Umgebung:

| Schicht | Wert | Nachweis |
| --- | --- | --- |
| Python | 3.12.3 | `actions/setup-python`, Preflight |
| Binding | `sqlcipher3` 0.6.3 | Quellarchiv-SHA-256 `fcbb7846...a1ae` |
| SQLCipher | 4.17.0 Community, SQLite 3.53.3 | Commit `810db22f...3dc`, Archiv-SHA-256 `0263d97b...a65` |
| Crypto-Backend | OpenSSL 3.0.13 | Commit `85cf92f...b4c`, Archiv-SHA-256 `a09b7445...59e4` |
| Temp-Speicher | Compile `TEMP_STORE=2` oder `3`, effektiv `MEMORY`/2 | Buildoption und `PRAGMA temp_store` |
| Python-Abhängigkeiten | exakte Versionen und Linux-/Windows-x64-Wheel-Hashes | `backend/requirements-test.lock.txt` |

Python-Paketversion, SQLite-Version und SQLCipher-Version sind absichtlich
separate Prüffelder. `0.6.3` ist ausschließlich die Version des
Python-Bindings; `3.53.3` ist die enthaltene SQLite-Version; `4.17.0 community`
ist die freigegebene SQLCipher-Runtime-Version.

Abhängigkeitsgraph:

```text
CPython 3.12.3
  -> sqlcipher3 0.6.3
     -> SQLCipher-Amalgamation
        -> SQLCipher 4.17.0 (SHA/Commit gepinnt)
           -> OpenSSL 3.0.13 (SHA/Commit gepinnt)
           -> compile options (HAS_CODEC, THREADSAFE, EXTRA_INIT/SHUTDOWN, TEMP_STORE)
           -> runtime preflight (Version, Provider, Option, native identity)
```

## 2. Linux Build und Installation

`backend/scripts/build_sqlcipher_linux.py`:

1. lädt ausschließlich die im Toolchain-Manifest genannten Archive;
2. prüft deren SHA-256 vor der Extraktion;
3. baut OpenSSL 3.0.13 ohne Shared Library und mit festem
   `SOURCE_DATE_EPOCH`;
4. baut SQLCipher 4.17.0 sowie die CLI mit `TEMP_STORE=3`;
5. baut `sqlcipher3` aus der gepinnten Amalgamation mit `TEMP_STORE=2` und
   statischer OpenSSL-Verlinkung;
6. normalisiert Quellpfade und Wheel-Zeitstempel;
7. erzeugt `build-inventory.json` mit Commit-/Quell-/Artefakthashes.

Der Linux-Pfad verwendet keine systemweite SQLCipher- oder `libcrypto`-Runtime.
`ldd` des Bindings darf weder `libcrypto.so` noch `libsqlcipher` enthalten.
Ein dynamischer OpenSSL-Import ist ein Preflight-Fehler.

Reproduktion:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install --no-cache-dir --require-hashes \
  --requirement backend/requirements-build.lock.txt
python backend/scripts/build_sqlcipher_linux.py --output "$PWD/.sqlcipher"
python -m pip install --require-hashes \
  --requirement backend/requirements-test.lock.txt
python -m pip install --no-deps --editable "./backend[test]"
export LIFELEDGER_SQLCIPHER_CLI="$PWD/.sqlcipher/sqlite3"
export LIFELEDGER_SQLCIPHER_BUILD_INVENTORY="$PWD/.sqlcipher/build-inventory.json"
python backend/scripts/sqlcipher_preflight.py
python -m pytest backend/tests -q
```

Die CLI und das Binding werden byteweise getrennt gemessen. Die Inventory ist
ein Nachweis des konkreten Jobs, kein Anspruch, native Binärdateien anderer
Compiler-, Betriebssystem- oder Python-ABIs bitidentisch zu erzeugen.

## 3. Windows Build und Paketierung

`backend/scripts/build_sqlcipher_windows.ps1` verwendet dieselben Commits wie
der Linux-Build, OpenSSL 3.0.13 und `sqlcipher3` 0.6.3. Abweichend von Linux
setzt Windows `libcrypto-3-x64.dll` ein, weil der vorhandene PyInstaller-/
Sidecar-Pfad diese Runtime erwartet. Der Build:

- prüft die ausgecheckten Git-Commits;
- verifiziert Version, `cipher_status`, `cipher_provider` und Compile-Optionen;
- erzeugt CLI, Binding, DLL, Lizenzen und SHA-256-Inventory;
- übergibt CLI/DLL ausschließlich über explizite Umgebungsvariablen.

Windows bindet die DLL nicht durch einen Systemfallback. Das Preflight
verlangt die konfigurierte DLL-Datei und ihre SHA-256-Identität. `dumpbin`
oder äquivalente PE-Abhängigkeitsprüfung ist als nachgelagerte Härtung
dokumentiert; die aktuelle Runtime-Evidenz stammt aus Import, Provider-Version
und paketierter DLL-Identität.

Marmot/MDK ist ein separates Gate. Der Windows-Offline-/SQLCipher-Job läuft
ohne Marmot. Der bestehende Marmot-Job bleibt unabhängig; sein Erfolg oder
Fehler ersetzt keinen SQLCipher-Nachweis.

## 4. Fail-Closed Runtime Preflight

`backend/scripts/sqlcipher_preflight.py` beendet den Prozess mit Code 2, wenn
eines der folgenden Merkmale fehlt oder abweicht:

- Python 3.12.3;
- `sqlcipher3` 0.6.3;
- SQLCipher `4.17.0 community`;
- SQLite `3.53.3`;
- `cipher_status=1`;
- `cipher_provider=openssl` und OpenSSL 3.0.13;
- `HAS_CODEC`, Thread-Safety und SQLCipher Extra-Hooks;
- sichere Temp-Compile-Option `TEMP_STORE=2|3`;
- effektiver `PRAGMA temp_store=MEMORY`/2;
- native Dateiexistenz und SHA-256-Identität;
- Linux: keine ungepinnte dynamische Crypto-/SQLCipher-Library;
- Windows: explizite Crypto-DLL mit Hash.

Preflight-Ausgaben enthalten nur Metadaten, Pfade, Hashes und Versionswerte,
nicht Datenbankschlüssel, Testdateninhalte, Credentials oder Secrets. Die
synthetische `PRAGMA key`-Probe verwendet ausschließlich feste Testbytes im
In-Memory-Datensatz und wird nicht in einer Produktdatenbank gespeichert.

Negative Tests decken falsche Python-, Binding-, SQLCipher-, SQLite-,
Provider-, Temp- und dynamische-Link-Metadaten ab. Ein fehlender CLI-Pfad ist
im Test `test_sqlcipher_engine.py` ein Fehler, kein `pytest.skip`.

## 5. CI-Matrix

| Job | Plattform | SQLCipher | Backend | Hinweise |
| --- | --- | --- | --- | --- |
| `Backend pinned SQLCipher / linux` | Ubuntu 24.04 | eigener Quellbuild, OpenSSL statisch | gesamte Suite + fokussierte Security-Marker | artefaktierte Inventory, Preflight, JUnit |
| `Windows / SQLCipher` | `windows-2025` | eigener MSVC/OpenSSL-Build | gesamte Suite, Sidecar, Installer | no-Marmot-Gate |
| `Windows / Marmot` | `windows-2025` | gleiche Engine | Marmot/Sidecar zusätzlich | getrennt; kein SQLCipher-Ersatz |
| `extended_storage` | Windows, manuell | bestehender Build | >4-GiB-Integritätsprobe | opt-in wegen Zeit/Speicher |
| Windows Hello | Referenzhardware | n. a. | interaktive Hardwarejourney | nicht hosted-CI-fähig |

## 6. Temp, Journal, WAL, SHM und Recovery

Die Backend-Tests prüfen synthetische Marker in:

- Hauptdatenbank;
- temporärer In-Memory-Tabelle;
- Rollback-Journal;
- WAL und SHM;
- Dateien nach Fehler-/Rollbackpfad;
- Bereinigung nach Schließen der Verbindung.

Falscher Schlüssel und manipulierte Seiten werden fail-closed abgewiesen.
Backup-/Restore- und Unterbrechungs-/Replace-Tests laufen unverändert in der
vollständigen Suite. Diese Nachweise widerlegen weder OS-Swap-, Pagefile-,
Crash-Dump-, Kernel-, Stromausfall- noch Hardwareangriffe. Diese Grenzen
bleiben offene, separate Referenz- oder Sicherheitsgates.

## 7. DEL-003 und Baseline

DEL-003 ist am Basisstand dieses PRs nicht als eigener gemergter PR vorhanden.
DEL-004 verändert daher keine Characterization-Assertion und erzeugt keine
Goldendaten. Die gemeinsame Ausführung wird erst nach Zusammenführung von
DEL-003 sinnvoll:

```sh
python -m pytest backend/tests \
  -m "sqlcipher or security_negative or backup_restore"
```

Danach muss ein DEL-003-Gesamtlauf dieselbe Toolchain-Datei, denselben Build-
Commit, JUnit-Ausgabe und Build-Inventory referenzieren. Bis dahin ist DEL-003
ein explizites nachgelagertes Integrationsgate, kein stilles Skip.

## 8. Environment-Verdikt

Aktuell: `ENVIRONMENT_PARTIALLY_VERIFIED`.

Linux ist lokal aus den gepinnten Quellen gebaut und die vollständige Suite ist
grün. Der aktuelle Windows-PR-Lauf und Referenzhardware sind noch nicht als
neue DEL-004-Evidenz verfügbar. `ENVIRONMENT_VERIFIED` darf erst nach einem
grünen, commitbezogenen Windows-CI-/Linux-CI-Lauf mit den Inventories vergeben
werden. Windows-Hello-, Stromausfall- und OS-Artefaktgates bleiben separat
sichtbar.
