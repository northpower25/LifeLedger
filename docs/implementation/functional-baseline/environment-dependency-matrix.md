# Environment Dependency Matrix

| Testfamilie | Benötigte Umgebung | Verfügbar | Ergebnis | Verantwortlicher Folgepunkt |
| --- | --- | --- | --- | --- |
| Statische Contract-/Fixture-Checks | Python 3.12, PyYAML | ja | `PASS` | DEL-003 |
| Frontend Unit/UI | Node, npm, jsdom, Vitest | ja | `PASS` | DEL-003 |
| Frontend Build | TypeScript, Vite | ja | `PASS` mit Bundle-Warnung | DEL-003 |
| Reine Backend-Crypto/Auth | Python 3.12, cryptography, fido2 | ja | `PASS` | DEL-003 |
| DB-backed Backend | `sqlcipher3` gegen gepinntes SQLCipher 4.17.0 | ja | `PASS` | DEL-004 auf Integrationscommit |
| SQLCipher CLI | `LIFELEDGER_SQLCIPHER_CLI` auf Pin 4.17.0 | ja | `PASS` | DEL-004 auf Integrationscommit |
| SQLCipher Temp/WAL/Journal | gepinnter Driver und CLI | ja | `PASS` | Linux-Pinned-Run |
| Windows DPAPI | Windows-Benutzerprofil | nein | `SKIP` | Windows CI |
| Windows Hello/WebAuthn | Windows, Credential/Hardware und Benutzeraktion | nein | `BLOCKED` | Windows CI / manueller Gate |
| Tauri/Installer | Windows + Rust/Tauri Toolchain | nein | `BLOCKED` | Windows CI |
| Tauri Rust Unit auf Linux | glib/webkit/pkg-config Systembibliotheken | nein | `BLOCKED` vor Teststart | CI-Image/Entwicklungsumgebung |
| Marmot Host | MDK Pin `64d29df981a28d20c9280ecf49edb779ec225d73`, Odin, OpenSSL-Native | nein | `BLOCKED` | bestehendes Windows-Workflow |
| Reale 2-Geräte-Windows-Sync | zwei isolierte Windows-Instanzen, LocalRelay/Netz, MFA | nein | `BLOCKED` | manueller E2E-Gate |
| Kombinierter DEL-003/DEL-004-Lauf | Integrationscommit aus #36 und gemergtem main | ja | `PASS` | `1a8aac4d308825a5a4153f52bd530c44328832fc`; 323 passed/5 Windows skips |

## Ausführliche Blockerursachen

- Backend-Collection: `ModuleNotFoundError: No module named 'sqlcipher3'`.
- SQLCipher CLI/`LIFELEDGER_SQLCIPHER_CLI`: nicht gesetzt bzw. kein Binärpfad
  vorhanden.
- Rust/Tauri Collection: `pkg-config` findet `glib-2.0 >= 2.70` nicht.
- MDK: kein Checkout `marmot-mdk`; Repository enthält nur den Host-Quellstand
  und `build.sh`.
- Windows: Linux-Ausführung; zwei reine DPAPI-Tests wurden korrekt
  übersprungen, keine Windows-Hardwaresemantik wurde behauptet.
- PR #37 ist in `main` gemergt. PR #36 wurde per Merge-Commit
  `1a8aac4d308825a5a4153f52bd530c44328832fc` darauf integriert; die
  DEL-004-Pins, Preflight-, Driver- und Builddateien blieben unverändert.
