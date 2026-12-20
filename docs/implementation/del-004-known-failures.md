# DEL-004 Known Failures Register

| ID | Status | Klassifikation | Befund und Reproduktion | Abhilfe / Gate |
| --- | --- | --- | --- | --- |
| KF-001 | CLOSED | Environment Defect | Am Basis-Commit endet `pytest backend/tests` mit acht Collection-Errors wegen fehlendem `sqlcipher3`. Reproduktion: saubere `pip install -e "./backend[test]"`-Umgebung. | Pinned source build, Preflight und Hash-Lock hinzugefügt; finale Linux-Suite grün. |
| KF-002 | CLOSED | Dependency/Build Defect | Ungepinntes Binary kann Version oder `TEMP_STORE` verletzen. | Binding 0.6.3, SQLCipher 4.17.0 und OpenSSL 3.0.13 aus gehashten Quellen; Runtime- und Negativtests. |
| KF-003 | CLOSED | Dependency/Build Defect | SQLite-CLI fehlte bisher als `pytest.skip`, wodurch Teststatus irreführend sein konnte. | Fehlender `LIFELEDGER_SQLCIPHER_CLI` beendet den relevanten Test als Fehler. |
| KF-004 | OPEN | Platform-Specific Blocker | Fünf Windows-DPAPI-/Sidecar-Pfade laufen unter Linux nicht. | Commitbezogenen Windows-Job auswerten; hosted CI und Linux-Skips getrennt dokumentieren. |
| KF-005 | OPEN | Platform-Specific Blocker | Windows Hello, PIN/Biometrie, Referenzhardware und manuelle Windows-ACL-/Crash-Pfade sind nicht hosted-CI-fähig. | Manuelles Referenzhardware-Gate mit Hardware, OS-Build, Commit und Ergebnis. |
| KF-006 | OPEN | Dependency/Build Defect | Marmot/MDK benötigt externe, separat gepinnte Quellen. | Eigener Windows-Marmot-Job; nie als durch SQLCipher-CI bestanden ausweisen. |
| KF-007 | OPEN | Environment/Security Boundary | Swap, Pagefile, Crash Dumps, kompromittierter Kernel, RAM-Abzug und Stromausfall werden durch DB-Artefakttests nicht vollständig ausgeschlossen. | Separates Threat-Model-/OS-/Power-Loss-Gate; keine pauschale Sicherheit behaupten. |
| KF-008 | CLOSED | Dependency/Build Defect | Zwei frühe Linux-Builds zeigten unterschiedliche Binärhashes durch zufällige Quellpfade in Compilerstrings. | Fester Epoch, stabile Prefix-/Buildparameter, normalisierte Quellpfade und Wheel-Zeiten; CLI und Wheel jeweils doppelt verglichen. |
| KF-009 | CLOSED | Supply-Chain Defect | Preflight prüfte nur, ob native Hashes 64 Zeichen lang waren, nicht ob sie zur erzeugten Inventory oder geladenen DLL gehörten. | Binding-, CLI- und geladene Windows-DLL-Hashes mit Build-Inventory vergleichen; Input-/Source-Pins der Inventory prüfen. |
| KF-010 | CLOSED | Supply-Chain Defect | Build-/Packaging-Tools und PEP-517-Backends konnten ungepinnt installiert werden. | Build-/Package-Locks mit `--require-hashes`, ohne Cache/Build-Isolation; Windows PyInstaller-Graph exakt gepinnt. |
| KF-011 | OPEN | Security Decision | OpenSSL 3.0 ist seit 2026-09-07 upstream EOL; DEL-004 darf den freigegebenen 3.0.13-Pin nicht eigenmächtig ändern. | Security Owner entscheidet Contract-/Extended-LTS-/Patch-Nachfolge vor betroffenem Release-Gate. |

Offene Einträge dürfen durch CI-Automation oder Dokumentation sichtbar bleiben,
sind aber kein Grund, Assertions, Pinning, Kryptografie oder negative Tests zu
lockern.
