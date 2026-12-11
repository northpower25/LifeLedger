# Desktop frontend

The first Tauri 2 and React shell is under `src/` and `src-tauri/`. It provides
the synthetic-data Owner/MFA and Health Record screens. Packaged UI requests
are proxied through Rust Tauri commands; the API is never called directly by
the WebView.

The NOSTR/Marmot settings entry currently shows a security warning only.
Identity creation, relay configuration, device pairing and synchronization
are not yet available. An `nsec` grants control of the NOSTR identity; never
share it or store it unencrypted. If a shared `nsec` is compromised on one
device, removing that device from an MLS group does not replace the identity
key. Rotate the identity and re-establish trust on all devices.

On Windows, build the local API sidecar, then start the desktop shell:

```powershell
..\backend\scripts\build_windows_sidecar.ps1
npm install
npm run build
npm run tauri dev
```

The Tauri host starts the packaged API child and sends a per-run IPC secret
and ephemeral TLS keypair through stdin. It pins the generated certificate and
uses HTTPS for readiness and every proxied API call, so a loopback listener
without that key cannot receive credentials or API requests. Windows CI builds
the sidecar as a directory containing its runtime dependencies, and bundles
it with the desktop application in the MSI and NSIS installers. The desktop
executable alone is not a standalone distribution. Install, service
lifecycle, offline behavior, and runtime TLS still require manual Windows
testing. Isolation from another process running as the same user is not
claimed. Do not use real health data.

After creating a Patient, the app selects it immediately for document import
and medication entry; a timeline refresh is also available manually. Open a
timeline document to view PDF, PNG or UTF-8 text locally. PDF navigation,
zoom and scrolling depend on WebView2's PDF viewer and require the Windows
verification in W18. The temporary document preview consumes additional
memory and is released when closed. API requests can take up to 120 seconds;
if a write times out, check the data before retrying because it may have
completed.

In the desktop app, creating a backup opens a native save dialog. Select a
destination and keep the separate backup passphrase safe; the app confirms
the saved path. Cancelling saves nothing; an existing file is never overwritten.
The suggested name uses the client machine's local time to the minute. Two
backups in the same minute need different names. After a successful desktop
write, its time and encrypted path are recorded locally; if recording fails,
the file remains saved but the reminder can be outdated. The app displays up
to 100 entries and warns after more than 14 days or when none are recorded.
Check the system clock. This is a save record, not proof that the file remains
available or can be restored. Browser downloads cannot be confirmed and are
not recorded. A restored snapshot contains only history recorded before that
snapshot, so its own save and any later saves are absent.
The authenticated desktop window uses a burger menu to switch between the
patient overview and Settings. Settings group the LifeLedger user, Windows
Hello, TOTP, Passkeys and Backup/Restore into collapsible areas. Sensitive
credential additions, removals and password changes run as step-by-step dialogs
with fresh reauthentication. Deleting a recorded backup removes the local file
first and records that the path is no longer current without altering the
immutable audit history.
Restore validates the selected backup and warns that it replaces the current
data. Optionally save the current Owner's backup to a new file first, then
confirm using the current Owner password and a fresh TOTP code. Close other
instances before replacing data; the separately saved backup is a snapshot.

On a fresh profile without an Owner, recover from the start screen with the
backup file and its passphrase. This path refuses any nonempty database and
restores the original Owner credentials; the original password and TOTP are
still required to unlock. Owner setup displays a locally generated QR code
and the same secret for manual entry.
Fresh installations start with a guided Owner setup instead of one large form.
Primary login and MFA choices use dropdowns with platform-neutral explanations
so the same interaction model can be reused by future mobile and web clients.
The setup step and non-secret option choices are persisted locally so a cancelled
wizard can resume. Passwords, TOTP seeds and recovery secrets are never persisted
in browser storage.
After successful login, the UI displays the last successfully verified security
method and timestamp from local device state.

For Windows build, offline acceptance steps and a results form, see the
[Windows test protocol](../docs/implementation/windows-testprotokoll.md).
