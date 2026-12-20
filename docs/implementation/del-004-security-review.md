# DEL-004 Security, Supply-Chain und CI Review

## Reviewumfang und Identität

- PR: `#37`
- Ursprünglicher PR-HEAD: `0efd3c5649567e9653b98a46e51485bbb0bc5022`
- Base-Commit: `bf4086d1c3cd9570668aa58a4320cc204887c356`
- Diff: Build-/Lock-/Preflight-/CI-/Testinfrastruktur und zugehörige
  Dokumentation
- Verträge: SQLCipher 4.17.0, Secure Temp, kein SQLite-Fallback,
  fail-closed-WAL-/Journal-/Backup-Verhalten
- Keine Änderungen an Produkt-API, Schema, KDF, Cipher, Schlüsselhierarchie,
  FHIR- oder Pairing-/Sync-Semantik

Historische Runs wurden nicht als aktuelle Evidenz verwendet. Der Review
hat nur lokale Ergebnisse am angegebenen Commit und den damaligen
GitHub-Actions-Status bewertet.

## Findings Register

| ID | Severity | Betroffen | Ursache / Risiko | Status | Nachweis |
| --- | --- | --- | --- | --- | --- |
| SC-001 | P0 / HIGH | `backend/lifeledger/sqlcipher_preflight.py` | Native Hashes waren nur 64-Zeichen-Werte, wurden aber nicht mit einer Build-Inventory verglichen. Ein ausgetauschtes Binding konnte erwartete PRAGMAs fälschen und dennoch als identifiziert gelten. | **FIXED** | Preflight bindet Binding, CLI und geladene Windows-DLL an `build-inventory.json`; Negativtests für abweichende Binding-, CLI- und DLL-Hashes. |
| SC-002 | P0 / HIGH | Linux-/Windows-CI, `backend/pyproject.toml`, Sidecar-Builder | pip/setuptools/wheel und PEP-517-Buildisolation waren nicht vollständig hash-gepinnt; PyInstaller und transitive Packaging-Abhängigkeiten waren beweglich. | **FIXED** | `requirements-build.lock.txt` und `requirements-package.lock.txt`, `--require-hashes`, `--no-cache-dir`, `--no-build-isolation`; `pip check`. |
| SC-003 | P1 | `backend/scripts/build_sqlcipher_windows.ps1` | Windows behauptete SQLCipher-/OpenSSL-Archive-Hashes, verwendete aber Git-Clones und prüfte die Archive nicht. Inventory und tatsächlicher Inputpfad waren inkonsistent. | **FIXED** | Windows lädt dieselben Manifest-Archive, prüft SHA-256 vor Extraktion und baut daraus. Strawberry Perl MSI ist ebenfalls versioniert und gehasht. |
| SC-004 | P1 | `backend/lifeledger/sqlcipher_driver.py` | Windows wählte ein beliebiges DLL-Verzeichnis anhand eines Glob-Patterns und konnte bei fehlender Paket-DLL indirekt auf System-/Suchpfad-Ladung ausweichen. | **FIXED** | Konfigurierte DLL muss existieren und korrekt benannt sein; mehrere Paket-DLLs oder fehlende Paket-DLL werden abgewiesen. Preflight prüft die tatsächlich geladene Windows-Moduldatei gegen die Inventory. |
| SC-005 | P1 | Linux-CI | Ein einzelner lokaler Build und identischer lokaler Pip-Cache waren als Reproduzierbarkeitsnachweis noch zu schwach. | **FIXED** | Workflow baut in einem zweiten, getrennten venv mit deaktiviertem Pip-Cache und vergleicht CLI und Wheel byteweise. |
| SC-006 | P2 | genehmigter OpenSSL-Pin | OpenSSL 3.0 erreichte nach offiziellen Lifecycle-Angaben am 7. September 2026 End-of-Life. Eine Version 3.0.13 ist kein behaupteter aktueller Security-Patchstand. Das genehmigte Contract fordert aktuell diesen Pin. | **BLOCKED_FOR_SECURITY_DECISION** | Folgeauftrag: Security Owner bewertet Patchstand/Extended-LTS oder Contract-Change. Kein eigenmächtiger Versionswechsel in DEL-004. |
| SC-007 | P2 | Repository-CI | Die PR-Workflows warten auf eine explizite Maintainer-Freigabe und haben noch keine Jobs gestartet. `action_required` ist weder PASS noch FAIL. | **OPEN / MAINTAINER ACTION** | Runs 50662467027, 50662467087 und 50662467059 nach Freigabe neu bewerten. |
| SC-008 | P2 | Windows/OS Gates | Windows Hello, Referenzhardware, Crash Dumps, Swap/Pagefile und Power-Loss sind nicht im Hosted-CI-Scope vollständig nachweisbar. | **DOCUMENTED CONDITION** | Spätere Release-/Platform-Gates, keine Abschwächung und kein Linux-PASS-Overclaim. |
| SC-009 | P1 | Windows Binding-Import | Preflight und Inventory-Probe importierten `_sqlite3` vor `os.add_dll_directory`; damit konnte `libcrypto-3-x64.dll` trotz gepacktem Pfad nicht geladen werden. | **FIXED** | Preflight importiert zuerst den DLL-registrierenden Driver; Windows Build-Probe verwendet denselben expliziten DLL-Pfad. |
| SC-010 | P2 | Inventory-Inputprüfung | Der Windows Packaging-Lock wurde inventarisiert, aber nicht mit dem aktuellen Repository-Lock verglichen. | **FIXED** | Windows-Inventory erfordert den passenden Package-Lock-Hash; Negativtest weist eine alte/mutierte Lockdatei ab. |
| SC-011 | P1 | Windows Build-Inventory-Probe | Der `os.add_dll_directory()`-Handle wurde nicht referenziert und konnte vor dem `sqlcipher3`-Import freigegeben werden. | **FIXED** | Die Build-Probe hält den DLL-Directory-Handle bis nach dem Import; derselbe Lifetime-Mechanismus wird im Produktdriver beibehalten. |

## Runtime- und Security-Gates

Der Preflight schlägt fail-closed fehl bei:

- fehlendem Binding, CLI, Crypto-DLL oder Build-Inventory;
- falscher Python-, Binding-, SQLCipher-, SQLite- oder OpenSSL-Version;
- `cipher_status != 1`;
- fehlenden Secure-Temp-/Codec-/Thread-/Extra-Hook-Optionen;
- effektivem `temp_store != MEMORY`;
- nicht gepinntem dynamischem Linux-`libcrypto`/SQLCipher;
- Binding-, CLI- oder Windows-DLL-Hash, der nicht zur Inventory passt;
- tatsächlich geladener Windows-DLL, die vom konfigurierten Pfad abweicht;
- Inventory aus anderen Manifest-, Lock- oder Source-Pins.

Diagnosen enthalten nur Versions-, Plattform-, Pfad- und Hashmetadaten. Keine
Datenbankschlüssel, Testnutzdaten, Tokens oder Secrets werden ausgegeben.

## Supply-Chain-Bewertung

Die Korrektur erreicht reproduzierbare Erzeugung und lokale Integritätsbindung,
aber keine kryptografische Signatur oder externe Provenienz-Attestierung der
Build-Inventory. Ein SHA-256-Nachweis allein authentifiziert keine Herkunft;
die Trust-Grenzen bleiben:

1. HTTPS-/Quellhost der Manifest-URLs;
2. im Repository reviewbare Commit-/Archivpins;
3. aus dem Build erzeugte Inventory;
4. externe Artefaktspeicherung/Signatur als spätere Release-Anforderung.

Der PR implementiert kein Standard-SQLite- oder Binary-Wheel-Fallback.

## Tests und bekannte Grenzen

- Hash-Lockinstallationen werden mit `--require-hashes` und `pip check`
  geprüft.
- Preflight-Negativtests decken Version, Compile-Option, Temp, Inventory,
  CLI-, Binding- und Windows-DLL-Abweichungen ab.
- Storage-Tests prüfen Marker in DB, Journal, WAL/SHM und Cleanup nach
  Rollback/Close; falscher Schlüssel und Page-Tamper bleiben negative
  Assertions.
- Die fünf Linux-Skips sind einzeln Windows-DPAPI-/packaged-Sidecar-Fälle
  und keine erwarteten Backend-Fehler.

## DEL-003

DEL-003 wurde nicht übernommen. Der Characterization-/Golden-Testlauf ist ein
nachgelagertes Gate und muss denselben Commit, Toolchain- und Inventorypfad
verwenden. Keine Änderungen aus PR #36 wurden eingeführt.

## Merge-Verdikt

`NOT_READY_TO_MERGE`, bis die Korrekturen am neuen PR-HEAD wieder vollständig
ausgeführt und die Maintainer-Freigabe für GitHub Actions erteilt wurde.
Danach ist ein `READY_WITH_DOCUMENTED_CONDITIONS` zulässig, wenn Linux und
Windows grün sind; SC-006 und SC-008 bleiben dokumentierte Security-/Release-
Bedingungen. Falls der Security Owner SC-006 als unverträglich mit dem
aktuellen Test-/Release-Scope bewertet, gilt
`BLOCKED_FOR_SECURITY_DECISION`.
