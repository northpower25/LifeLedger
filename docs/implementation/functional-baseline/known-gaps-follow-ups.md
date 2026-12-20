# Known Gaps und Folgeaufträge

1. **DEL-004 – SQLCipher/CI-Reproduzierbarkeit**: Pin, Build, Installation
   und Linux-/Windows-Clean-Run für `sqlcipher3`, CLI, Temp/Journale/WAL sowie
   die vollständige Backend-Suite. PR #37 stellt diese Infrastruktur vor, ist
   aber nicht Teil von #36. Beide Branches haben kontrolliert zu lösende
   Änderungen in `backend/README.md` und `backend/pyproject.toml`; kein
   gemeinsamer Integrationscommit oder gemeinsamer Lauf ist behauptet.
2. **DEL-010 – API-Kompatibilität**: Runtime-OpenAPI-Diff, bewusste
   Versionsverhandlung, Breaking-Policy und Old-/New-Client-Matrix.
3. **Windows-native Referenz**: Hello/WebAuthn, DPAPI, Tauri-IPC, Installer,
   Backupdialog, Start/Stop/Update/Uninstall und Crash-/Reboot-Gates.
4. **PRES-014**: explizite DE/EN-, DST-, Keyboard-, Screenreader- und
   Responsive-Tests auf unterstützten Clients.
5. **PRES-015**: Cross-account-/Role-isolierte Nostr-, Messenger-, Cache-,
   Store-, Group- und Relay-Profile-Negativtests.
6. **PRES-016**: Document Safe existiert noch nicht. Kein bestehender
   `DocumentReference`- oder Blob-Test belegt eine zukünftige Safe-Grenze.
7. **PRES-017**: feindlicher Plugin-/WASM-Host ist nicht implementiert; es gibt
   keinen Escape-/Quota-/Capability-Nachweis.
8. **PRES-018**: die punktuelle Diagnostic-Redaction reicht nicht für einen
   plattformweiten Canary-Scan aller Logs, Events, Notifications, Exports und
   Remote-Metadaten.
9. **Marmot/MLS**: realer MDK-Hostlauf mit Pin
   `64d29df981a28d20c9280ecf49edb779ec225d73` und anschließend echtes
   Zwei-Windows-Geräte-E2E.
10. **Rust IPC Security**: reproduzierbare Negativtests für kodierte Traversal,
    Fragmente, ungültige Prozentkodierung und Header-Steuerzeichen in einem
    separaten Produktfix, falls reproduzierbar.

Keiner dieser Punkte rechtfertigt eine stillschweigende Änderung der
Produktsemantik. Security- oder Verhaltensfehler werden über einen separaten,
reviewpflichtigen Folgeauftrag behoben.

## Nachgelagerter DEL-004-Integrationsschritt

Erforderlich ist nach Freigabe von PR #37 ein kontrollierter Integrationscommit,
der die Testmarker, PyYAML-Abhängigkeit und Backend-README-Inhalte beider PRs
zusammenführt. Auf diesem eindeutig identifizierten Commit sind mindestens
DEL-003-Baselinecheck, vollständige SQLCipher-Backend-Suite und die getrennten
Windows-/Marmot-Gates auszuführen. Automatisches Mergen oder Cherry-Picking aus
#37 wurde für DEL-003 nicht durchgeführt.
