# Environment Dependency Matrix

| Testfamilie | Benötigte Umgebung | Verfügbar | Ergebnis | Verantwortlicher Folgepunkt |
| --- | --- | --- | --- | --- |
| Statische Contract-/Fixture-Checks | Python 3.12, PyYAML | ja | `PASS` | DEL-003 |
| Frontend Unit/UI | Node, npm, jsdom, Vitest | ja | `PASS` | DEL-003 |
| Frontend Build | TypeScript, Vite | ja | `PASS` mit Bundle-Warnung | DEL-003 |
| Reine Backend-Crypto/Auth | Python 3.12, cryptography, fido2 | ja | `PASS` | DEL-003 |
| DB-backed Backend | `sqlcipher3` gegen gepinntes SQLCipher 4.17.0 | nein | `BLOCKED` | DEL-004 |
| SQLCipher CLI | `LIFELEDGER_SQLCIPHER_CLI` auf Pin 4.17.0 | nein | `BLOCKED` | DEL-004 |
| SQLCipher Temp/WAL/Journal | gepinnter Driver und CLI | nein | `BLOCKED` | DEL-004 |
| Windows DPAPI | Windows-Benutzerprofil | nein | `SKIP` | Windows CI |
| Windows Hello/WebAuthn | Windows, Credential/Hardware und Benutzeraktion | nein | `BLOCKED` | Windows CI / manueller Gate |
| Tauri/Installer | Windows + Rust/Tauri Toolchain | nein | `BLOCKED` | Windows CI |
| Tauri Rust Unit auf Linux | glib/webkit/pkg-config Systembibliotheken | nein | `BLOCKED` vor Teststart | CI-Image/Entwicklungsumgebung |
| Marmot Host | MDK Pin `64d29df981a28d20c9280ecf49edb779ec225d73`, Odin, OpenSSL-Native | nein | `BLOCKED` | bestehendes Windows-Workflow |
| Reale 2-Geräte-Windows-Sync | zwei isolierte Windows-Instanzen, LocalRelay/Netz, MFA | nein | `BLOCKED` | manueller E2E-Gate |
| Kombinierter DEL-003/DEL-004-Lauf | konfliktfrei zusammengeführter Integrationscommit aus #36 und #37 | nein | `BLOCKED` als nachgelagertes Gate | #37 ist offen; README/pyproject-Konflikt muss kontrolliert gelöst werden |

## Ausführliche Blockerursachen

- Backend-Collection: `ModuleNotFoundError: No module named 'sqlcipher3'`.
- SQLCipher CLI/`LIFELEDGER_SQLCIPHER_CLI`: nicht gesetzt bzw. kein Binärpfad
  vorhanden.
- Rust/Tauri Collection: `pkg-config` findet `glib-2.0 >= 2.70` nicht.
- MDK: kein Checkout `marmot-mdk`; Repository enthält nur den Host-Quellstand
  und `build.sh`.
- Windows: Linux-Ausführung; zwei reine DPAPI-Tests wurden korrekt
  übersprungen, keine Windows-Hardwaresemantik wurde behauptet.
- PR #37 liefert SQLCipher 4.17.0, `sqlcipher3` 0.6.3, PyYAML im Lock und
  angepasste Linux-/Windows-CI. Diese Evidenz wird weder in #36 noch in den
  DEL-003-Testergebnissen vorweggenommen. Ein gemeinsamer Lauf am gemeinsamen
  Integrations-HEAD ist erforderlich, nachdem #37 reviewt/freigegeben wurde.
