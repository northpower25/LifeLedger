# Known Gaps und Folgeaufträge

1. **DEL-004 – SQLCipher/CI-Reproduzierbarkeit**: PR #37 ist in `main`.
   Linux-Pin, Build, Preflight und vollständige Backend-Suite wurden am
   Integrationscommit `1a8aac4` erfolgreich ausgeführt. Der Windows-CI-/Native-
   Nachweis bleibt als separater Plattformgate offen.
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

## Abgeschlossener DEL-004-Integrationsschritt

PR #37 wurde kontrolliert per Merge-Commit
`1a8aac4d308825a5a4153f52bd530c44328832fc` integriert. Nur README und
pyproject-Konflikte wurden gelöst; DEL-004-Sicherheits- und Builddateien
blieben unverändert. DEL-003-Check und vollständige SQLCipher-Suite liefen am
gemeinsamen Commit grün. Windows- und Marmot-Gates bleiben davon getrennt.
