// @vitest-environment jsdom
import { act, fireEvent, render, screen, waitFor, within, cleanup } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import App from "../src/App";

const mocks = vi.hoisted(() => ({ api: vi.fn(), invoke: vi.fn(), open: vi.fn(), save: vi.fn(), remove: vi.fn(), tauri: false }));
vi.mock("../src/api", () => ({ api: mocks.api }));
vi.mock("../src/SyncWorker", () => ({ SyncWorker: () => null }));
vi.mock("@tauri-apps/api/core", () => ({ isTauri: () => mocks.tauri, invoke: mocks.invoke }));
vi.mock("@tauri-apps/plugin-dialog", () => ({ open: mocks.open, save: mocks.save }));
vi.mock("@tauri-apps/plugin-fs", () => ({ writeTextFile: vi.fn(), remove: mocks.remove }));
vi.mock("@tauri-apps/api/window", () => ({ getCurrentWindow: () => ({ close: vi.fn() }) }));

afterEach(() => {
  cleanup();
  mocks.api.mockReset();
  mocks.invoke.mockReset();
  mocks.open.mockReset();
  mocks.save.mockReset();
  mocks.remove.mockReset();
  mocks.tauri = false;
  window.localStorage.clear();
});

async function openSetupWizard() {
  fireEvent.click(await screen.findByRole("button", {
    name: "Datenbank-/Benutzeranlage starten",
  }));
}

test("guided setup offers all 2FA and 3FA policies with explanations", async () => {
  mocks.api.mockResolvedValue({ owner_exists: false, owner_confirmed: false });
  render(<App />);
  await openSetupWizard();
  fireEvent.click(screen.getByRole("button", { name: "Weiter" }));
  fireEvent.change(screen.getByLabelText("Anzeigename"), { target: { value: "Test" } });
  fireEvent.change(screen.getByLabelText("Passwort (mindestens 14 Zeichen)"), {
    target: { value: "Synthetic-owner-password1" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Weiter" }));
  const mfa = screen.getByLabelText("Zweiter Faktor") as HTMLSelectElement;
  expect([...mfa.options].map((option) => option.value)).toEqual([
    "totp", "passkey", "passkey_totp_any", "passkey_totp",
  ]);
  fireEvent.change(mfa, { target: { value: "passkey_totp_any" } });
  expect(screen.getByText("Passkey oder TOTP wählen")).toBeTruthy();
  fireEvent.change(mfa, { target: { value: "passkey_totp" } });
  expect(screen.getByText("Passkey und TOTP verlangen")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Ausgewählte Sicherheitsmethode vorbereiten" }));
});

test("desktop creates a file backup and validates the selected file", async () => {
  mocks.tauri = true;
  mocks.save.mockResolvedValue("C:\\synthetic.llbackup");
  mocks.open.mockResolvedValue("C:\\synthetic.llbackup");
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return { owner_exists: true, owner_confirmed: true, credential_kind: "password" };
    if (path === "/owner/unlock") return { access_token: "synthetic-token" };
    if (path === "/backup/history" || path === "/patients") return [];
    if (path === "/backup/file" || path === "/backup/file/validate") return undefined;
    if (path === "/backup/file/verify") return { size_bytes: 12, sha256: "a".repeat(64) };
    if (path === "/backup/saved") return { saved_at: "2026-01-01", path: "C:\\synthetic.llbackup" };
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), { target: { value: "synthetic-password" } });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  const create = (await screen.findByRole("button", { name: "Verschlüsseltes Backup erstellen" })).closest("form")!;
  fireEvent.change(within(create).getByLabelText("Backup-Passphrase"), { target: { value: "Synthetic-backup-passphrase1" } });
  fireEvent.submit(create);
  await waitFor(() => expect(mocks.api).toHaveBeenCalledWith(
    "/backup/file", expect.objectContaining({ method: "POST", body: JSON.stringify({
      passphrase: "Synthetic-backup-passphrase1",
      path: "C:\\synthetic.llbackup",
      recovery_secret_confirmed: false,
    }) }), "synthetic-token",
  ));
  fireEvent.click(screen.getByRole("button", { name: "Backup-Datei auswählen" }));
  await screen.findByText("C:\\synthetic.llbackup");
  const restore = screen.getByRole("button", { name: "Backup-Datei wiederherstellen" }).closest("form")!;
  fireEvent.change(within(restore).getByLabelText("Backup-Passphrase"), { target: { value: "Synthetic-backup-passphrase1" } });
  fireEvent.submit(restore);
  await waitFor(() => expect(mocks.api).toHaveBeenCalledWith(
    "/backup/file/validate", expect.objectContaining({ method: "POST", body: JSON.stringify({ passphrase: "Synthetic-backup-passphrase1", path: "C:\\synthetic.llbackup" }) }), "synthetic-token",
  ));
});

test("session expiry keeps the reauthentication form in the same window", async () => {
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return {
      owner_exists: true, owner_confirmed: true, credential_kind: "password",
      passkeys: [], totps: [], mfa_policy: "totp",
    };
    if (path === "/owner/unlock") return { access_token: "session-token" };
    if (path === "/nostr/status") return { sync: { enabled: false } };
    if (path === "/backup/history" || path === "/patients") return [];
    if (path === "/owner/session/status") return {
      active: true, expires_at: "2026-12-12T23:00:00+00:00", expires_in: 1800,
    };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), {
    target: { value: "synthetic-password" },
  });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), {
    target: { value: "123456" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  await screen.findByRole("button", { name: "Anwendungsmenü öffnen" });
  window.dispatchEvent(new CustomEvent("lifeledger:session-expired"));
  expect(await screen.findByRole("button", { name: "Entsperren" })).toBeTruthy();
  expect(screen.getByText(/Sitzung ist abgelaufen/)).toBeTruthy();
});

test("setup registers the selected passkey policy without asking for TOTP", async () => {
  mocks.tauri = true;
  mocks.invoke.mockResolvedValue({ id: "credential", rawId: "credential", type: "public-key" });
  let confirmed = false;
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return {
      owner_exists: confirmed, owner_confirmed: confirmed, credential_kind: "password",
      passkey_registered: confirmed, mfa_policy: "passkey",
    };
    if (path === "/owner/setup") return {
      totp_secret: "unused", totp_uri: "otpauth://totp/unused", owner_id: "owner",
    };
    if (path === "/owner/setup/passkey/challenge") return {
      owner_id: "owner", challenge: "setup-challenge",
    };
    if (path === "/owner/setup/passkey/confirm") {
      confirmed = true;
      return { access_token: "passkey-token" };
    }
    if (path === "/backup/history" || path === "/patients") return [];
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  await openSetupWizard();
  fireEvent.click(screen.getByRole("button", { name: "Weiter" }));
  fireEvent.change(screen.getByLabelText("Anzeigename"), { target: { value: "Test" } });
  fireEvent.change(screen.getByLabelText("Passwort (mindestens 14 Zeichen)"), {
    target: { value: "Synthetic-owner-password1" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Weiter" }));
  fireEvent.change(screen.getByLabelText("Zweiter Faktor"), { target: { value: "passkey" } });
  fireEvent.click(screen.getByRole("button", {
    name: "Ausgewählte Sicherheitsmethode vorbereiten",
  }));
  expect(await screen.findByLabelText("Bezeichnung dieses Passkeys")).toBeTruthy();
  fireEvent.click(await screen.findByRole("button", {
    name: "Sicherheitseinrichtung bestätigen",
  }));
  await waitFor(() => expect(mocks.api).toHaveBeenCalledWith(
    "/owner/setup/passkey/confirm",
    expect.objectContaining({
      method: "POST",
      body: JSON.stringify({
        password: "Synthetic-owner-password1",
        challenge: "setup-challenge",
        response: { id: "credential", rawId: "credential", type: "public-key" },
        totp_label: "Primary authenticator",
        passkey_label: "Primary passkey",
      }),
    }),
  ));
  expect(mocks.invoke).toHaveBeenCalledWith(
    "passkey_register",
    { ownerId: "owner", challenge: "setup-challenge" },
  );
  expect(screen.queryByLabelText("Authenticator-Code")).toBeNull();
  await waitFor(() => expect(screen.queryByText(
    "Gerätezugriff wird geprüft",
  )).toBeNull());
  expect(await screen.findByRole("button", {
    name: "Anwendungsmenü öffnen",
  })).toBeTruthy();
});

test("passkey login requests a Windows assertion and uses TOTP only for combined policy", async () => {
  mocks.tauri = true;
  mocks.invoke.mockResolvedValue({ id: "credential", type: "public-key" });
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return {
      owner_exists: true, owner_confirmed: true, credential_kind: "password",
      passkey_registered: true, mfa_policy: "passkey_totp",
    };
    if (path === "/owner/passkey/login/challenge") return {
      credential_id: "credential", challenge: "login-challenge",
    };
    if (path === "/owner/passkey/login") return { access_token: "passkey-token" };
    if (path === "/backup/history" || path === "/patients") return [];
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });

  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), {
    target: { value: "Synthetic-owner-password1" },
  });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  await waitFor(() => expect(mocks.api).toHaveBeenCalledWith(
    "/owner/passkey/login",
    expect.objectContaining({
      method: "POST",
      body: JSON.stringify({
        password: "Synthetic-owner-password1",
        challenge: "login-challenge",
        response: { id: "credential", type: "public-key" },
        code: "123456",
      }),
    }),
  ));
  expect(mocks.invoke).toHaveBeenCalledWith(
    "passkey_authenticate",
    { credentialId: "credential", challenge: "login-challenge" },
  );
});

test("burger menu separates patient view and guided security settings", async () => {
  mocks.tauri = true;
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return {
      owner_exists: true,
      owner_confirmed: true,
      credential_kind: "password",
      windows_registered: false,
      mfa_policy: "totp",
      passkeys: [],
      totps: [{ id: "totp-1", label: "Primary", created_at: "2026-01-01T00:00:00Z" }],
    };
    if (path === "/owner/unlock") return { access_token: "token" };
    if (path === "/backup/history" || path === "/patients") return [];
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), {
    target: { value: "synthetic-password" },
  });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  fireEvent.click(await screen.findByRole("button", { name: "Anwendungsmenü öffnen" }));
  fireEvent.click(screen.getByRole("button", { name: "Einstellungen" }));
  expect(screen.getByText("LifeLedger-Benutzer")).toBeTruthy();
  expect(screen.getByText("Windows-Hello-Benutzer")).toBeTruthy();
  expect(screen.getByText("Backup und Wiederherstellung")).toBeTruthy();
  const settings = screen.getByText("Identität und Schutz").closest(".settings-workspace")!;
  fireEvent.click(within(settings).getByText("NOSTR / Marmot"));
  expect(within(settings).getByText(/Synchronisationsstatus wird geladen/)).toBeTruthy();
  fireEvent.click(within(settings).getByText("Passkeys"));
  expect(screen.getByRole("button", { name: "Weiteren Passkey registrieren" })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "TOTP-Authenticator hinzufügen" }));
  expect(screen.getByRole("dialog")).toBeTruthy();
  expect(screen.getByText(/Nicht zeitkritische Angaben/)).toBeTruthy();
});

test("fresh installation discovers backups from the configured directory", async () => {
  mocks.tauri = true;
  mocks.api.mockResolvedValue({
    owner_exists: false, owner_confirmed: false,
  });
  mocks.invoke.mockImplementation(async (command: string) => {
    if (command === "default_backup_directory")
      return "C:\\Users\\Test\\AppData\\Local\\LifeLedger\\Backup";
    if (command === "list_backup_files") return [
      { path: "C:\\Users\\Test\\AppData\\Local\\LifeLedger\\Backup\\LifeLedger-backup.llbackup" },
    ];
    throw new Error(`Unexpected command: ${command}`);
  });
  render(<App />);
  expect(await screen.findByDisplayValue(
    "C:\\Users\\Test\\AppData\\Local\\LifeLedger\\Backup"
  )).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Backups aktualisieren" }));
  fireEvent.click(await screen.findByRole("button", {
    name: "LifeLedger-backup.llbackup",
  }));
  expect(screen.getByText(
    "C:\\Users\\Test\\AppData\\Local\\LifeLedger\\Backup\\LifeLedger-backup.llbackup"
  )).toBeTruthy();
});

test("2FA uses one credential dropdown and 3FA restricts the second to the other kind", async () => {
  mocks.tauri = true;
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return {
      owner_exists: true,
      owner_confirmed: true,
      credential_kind: "password",
      mfa_policy: "passkey_totp",
      passkeys: [
        { id: "old-passkey", label: "Old passkey", credential_id: "old", created_at: "2026-01-01T00:00:00Z" },
        { id: "new-passkey", label: "New passkey", credential_id: "new", created_at: "2026-01-02T00:00:00Z" },
      ],
      totps: [
        { id: "old-totp", label: "Old TOTP", created_at: "2026-01-01T00:00:00Z" },
        { id: "new-totp", label: "New TOTP", created_at: "2026-01-02T00:00:00Z" },
      ],
    };
    if (path === "/owner/passkey/login/challenge") return {
      credential_id: "new", challenge: "challenge",
    };
    if (path === "/owner/passkey/login") return { access_token: "token" };
    if (path === "/patients" || path === "/backup/history") return [];
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  const second = await screen.findByLabelText("2FA-Nachweis auswählen") as HTMLSelectElement;
  expect([...second.options].map((option) => option.text)).toEqual([
    "Passkey: Old passkey",
    "Passkey: New passkey",
    "TOTP-Authenticator: Old TOTP",
    "TOTP-Authenticator: New TOTP",
  ]);
  const third = screen.getByLabelText("3FA-Nachweis auswählen") as HTMLSelectElement;
  expect([...third.options].every((option) => option.text.startsWith("TOTP-Authenticator:"))).toBe(true);
  fireEvent.change(second, { target: { value: "totp:new-totp" } });
  expect([...third.options].every((option) => option.text.startsWith("Passkey:"))).toBe(true);
});

test("prepares a new TOTP before freshly proving existing 3FA factors", async () => {
  mocks.invoke.mockResolvedValue({ signature: "signature" });
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return {
      owner_exists: true,
      owner_confirmed: true,
      credential_kind: "password",
      windows_registered: false,
      mfa_policy: "passkey_totp",
      passkey_registered: true,
      passkeys: [
        { id: "passkey", label: "Primary passkey", credential_id: "hardware", created_at: "2026-01-01T00:00:00Z" },
      ],
      totps: [
        { id: "totp", label: "Primary TOTP", created_at: "2026-01-01T00:00:00Z" },
      ],
    };
    if (path === "/owner/passkey/login/challenge")
      return { credential_id: "hardware", challenge: "login-challenge" };
    if (path === "/owner/passkey/login") return { access_token: "token" };
    if (path === "/owner/security/totp/options") return {
      credential_id: "new-totp", secret: "NEWSECRET", uri: "otpauth://totp/new",
    };
    if (path === "/owner/security/reauth/challenge") return {
      passkey_challenge: "reauth-challenge",
      mfa_policy: "passkey_totp",
    };
    if (path === "/owner/security/totps") return { credential_id: "new-totp" };
    if (path === "/backup/history" || path === "/patients") return [];
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), {
    target: { value: "synthetic-owner-password" },
  });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), {
    target: { value: "123456" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  fireEvent.click(await screen.findByRole("button", { name: "Anwendungsmenü öffnen" }));
  fireEvent.click(screen.getByRole("button", { name: "Einstellungen" }));
  fireEvent.click(screen.getByRole("button", { name: "TOTP-Authenticator hinzufügen" }));
  const dialog = screen.getByRole("dialog");
  fireEvent.change(within(dialog).getByLabelText("Name des neuen Authenticators"), {
    target: { value: "Replacement phone" },
  });
  fireEvent.click(within(dialog).getByRole("button", { name: "Zusätzlichen TOTP vorbereiten" }));
  await within(dialog).findByText("NEWSECRET");
  expect(mocks.api).not.toHaveBeenCalledWith(
    "/owner/security/reauth/challenge", expect.anything(), "token",
  );
  fireEvent.change(within(dialog).getByLabelText("Passwort des aktuellen Owners"), {
    target: { value: "synthetic-owner-password" },
  });
  fireEvent.click(within(dialog).getByRole("button", { name: "Vorhandene Faktoren bestätigen" }));
  await within(dialog).findByLabelText("Neuer Authenticator-Code des aktuellen Owners");
  fireEvent.change(within(dialog).getByLabelText("Neuer Authenticator-Code des aktuellen Owners"), {
    target: { value: "234567" },
  });
  fireEvent.change(within(dialog).getByLabelText("Code des neuen Authenticators"), {
    target: { value: "345678" },
  });
  fireEvent.click(within(dialog).getByRole("button", { name: "TOTP-Authenticator hinzufügen" }));
  await waitFor(() => expect(mocks.api).toHaveBeenCalledWith(
    "/owner/security/totps",
    expect.objectContaining({
      body: JSON.stringify({
        password: "synthetic-owner-password",
        passkey_credential_id: "passkey",
        passkey_challenge: "reauth-challenge",
        passkey_response: { signature: "signature" },
        totp_credential_id: "totp",
        code: "234567",
        label: "Replacement phone",
        credential_id: "new-totp",
        secret: "NEWSECRET",
        confirmation_code: "345678",
        restore_existing: false,
      }),
    }),
    "token",
  ));
});

test("prepares a new passkey before requesting the current authenticator code", async () => {
  mocks.invoke.mockImplementation(async (command: string) => {
    if (command === "passkey_register") return { id: "new-passkey" };
    return { signature: "signature" };
  });
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return {
      owner_exists: true,
      owner_confirmed: true,
      credential_kind: "password",
      windows_registered: false,
      mfa_policy: "totp",
      passkeys: [],
      totps: [
        { id: "totp", label: "Primary TOTP", created_at: "2026-01-01T00:00:00Z" },
      ],
    };
    if (path === "/owner/unlock") return { access_token: "token" };
    if (path === "/owner/security/passkey/challenge") return {
      owner_id: "owner", challenge: "registration-challenge",
    };
    if (path === "/owner/security/reauth/challenge") return {
      mfa_policy: "totp",
    };
    if (path === "/owner/security/passkeys") return { credential_id: "new-passkey" };
    if (path === "/backup/history" || path === "/patients") return [];
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), {
    target: { value: "synthetic-owner-password" },
  });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), {
    target: { value: "123456" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  fireEvent.click(await screen.findByRole("button", { name: "Anwendungsmenü öffnen" }));
  fireEvent.click(screen.getByRole("button", { name: "Einstellungen" }));
  fireEvent.click(screen.getByRole("button", { name: "Weiteren Passkey registrieren" }));
  const dialog = screen.getByRole("dialog");
  fireEvent.change(within(dialog).getByLabelText("Name des neuen Passkeys"), {
    target: { value: "Replacement passkey" },
  });
  expect(within(dialog).queryByLabelText("Neuer Authenticator-Code des aktuellen Owners")).toBeNull();
  fireEvent.click(within(dialog).getByRole("button", { name: "Passkey registrieren" }));
  await within(dialog).findByRole("button", { name: "Vorhandene Faktoren bestätigen" });
  expect(mocks.api).not.toHaveBeenCalledWith(
    "/owner/security/reauth/challenge", expect.anything(), "token",
  );
  fireEvent.change(within(dialog).getByLabelText("Passwort des aktuellen Owners"), {
    target: { value: "synthetic-owner-password" },
  });
  fireEvent.click(within(dialog).getByRole("button", { name: "Vorhandene Faktoren bestätigen" }));
  fireEvent.change(await within(dialog).findByLabelText("Neuer Authenticator-Code des aktuellen Owners"), {
    target: { value: "234567" },
  });
  fireEvent.click(within(dialog).getByRole("button", { name: "Weiteren Passkey registrieren" }));
  await waitFor(() => expect(mocks.api).toHaveBeenCalledWith(
    "/owner/security/passkeys",
    expect.objectContaining({
      body: JSON.stringify({
        password: "synthetic-owner-password",
        totp_credential_id: "totp",
        code: "234567",
        label: "Replacement passkey",
        challenge: "registration-challenge",
        response: { id: "new-passkey" },
        new_policy: "passkey_totp_any",
      }),
    }),
    "token",
  ));
});

test("restores a TOTP from its existing recovery secret without generating a replacement", async () => {
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return {
      owner_exists: true,
      owner_confirmed: true,
      credential_kind: "password",
      mfa_policy: "totp",
      totps: [
        { id: "current", label: "Current TOTP", created_at: "2026-01-01T00:00:00Z" },
      ],
    };
    if (path === "/owner/unlock") return { access_token: "token" };
    if (path === "/owner/security/totp/options")
      throw new Error("restore_must_not_generate_new_totp");
    if (path === "/owner/security/reauth/challenge") return { mfa_policy: "totp" };
    if (path === "/owner/security/totps") return { credential_id: "restored-totp" };
    if (path === "/backup/history" || path === "/patients") return [];
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), {
    target: { value: "synthetic-owner-password" },
  });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), {
    target: { value: "123456" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  fireEvent.click(await screen.findByRole("button", { name: "Anwendungsmenü öffnen" }));
  fireEvent.click(screen.getByRole("button", { name: "Einstellungen" }));
  fireEvent.click(screen.getByRole("button", { name: "TOTP-Authenticator hinzufügen" }));
  const dialog = screen.getByRole("dialog");
  fireEvent.change(within(dialog).getByLabelText("Name des neuen Authenticators"), {
    target: { value: "Existing phone" },
  });
  fireEvent.click(within(dialog).getByRole("checkbox", {
    name: "Vorhandenen Nachweis wiederherstellen",
  }));
  fireEvent.change(within(dialog).getByLabelText("TOTP-Wiederherstellungsschlüssel / vorhandenes Geheimnis"), {
    target: { value: "JBSWY3DPEHPK3PXP" },
  });
  fireEvent.click(within(dialog).getByRole("button", {
    name: "Zusätzlichen TOTP vorbereiten",
  }));
  fireEvent.click(await within(dialog).findByRole("button", {
    name: "Vorhandene Faktoren bestätigen",
  }));
  fireEvent.change(within(dialog).getByLabelText("Passwort des aktuellen Owners"), {
    target: { value: "synthetic-owner-password" },
  });
  fireEvent.change(await within(dialog).findByLabelText("Neuer Authenticator-Code des aktuellen Owners"), {
    target: { value: "234567" },
  });
  fireEvent.change(within(dialog).getByLabelText("Code des neuen Authenticators"), {
    target: { value: "345678" },
  });
  fireEvent.click(within(dialog).getByRole("button", {
    name: "TOTP-Authenticator hinzufügen",
  }));
  await waitFor(() => expect(mocks.api).toHaveBeenCalledWith(
    "/owner/security/totps",
    expect.objectContaining({
      body: expect.stringContaining("\"secret\":\"JBSWY3DPEHPK3PXP\""),
    }),
    "token",
  ));
  expect(mocks.api).not.toHaveBeenCalledWith(
    "/owner/security/totp/options", expect.anything(), "token",
  );
  expect(await within(dialog).findByText(/erfolgreich wieder verbunden/)).toBeTruthy();
  expect(within(dialog).queryByLabelText("Neuer Authenticator-Code des aktuellen Owners")).toBeNull();
});

test("reconnects a provider passkey from its recovery key", async () => {
  mocks.invoke.mockImplementation(async (command: string) => {
    if (command === "passkey_authenticate") return { id: "recovered-passkey" };
    return { signature: "signature" };
  });
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return {
      owner_exists: true,
      owner_confirmed: true,
      credential_kind: "password",
      mfa_policy: "totp",
      totps: [
        { id: "current", label: "Current TOTP", created_at: "2026-01-01T00:00:00Z" },
      ],
    };
    if (path === "/owner/unlock") return { access_token: "token" };
    if (path === "/owner/security/passkeys/restore/challenge") return {
      credential_id: "provider-hardware-id", challenge: "restore-challenge",
    };
    if (path === "/owner/security/reauth/challenge") return { mfa_policy: "totp" };
    if (path === "/owner/security/passkeys/restore") return {
      credential_id: "restored-passkey", recovery_key: "renewed-recovery-key",
    };
    if (path === "/backup/history" || path === "/patients") return [];
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), {
    target: { value: "synthetic-owner-password" },
  });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), {
    target: { value: "123456" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  fireEvent.click(await screen.findByRole("button", { name: "Anwendungsmenü öffnen" }));
  fireEvent.click(screen.getByRole("button", { name: "Einstellungen" }));
  fireEvent.click(screen.getByRole("button", { name: "Weiteren Passkey registrieren" }));
  const dialog = screen.getByRole("dialog");
  fireEvent.change(within(dialog).getByLabelText("Name des neuen Passkeys"), {
    target: { value: "Synced phone" },
  });
  fireEvent.click(within(dialog).getByRole("checkbox", {
    name: "Vorhandenen Nachweis wiederherstellen",
  }));
  fireEvent.change(within(dialog).getByLabelText("Passkey-Wiederherstellungsschlüssel"), {
    target: { value: " existing-\nrecovery-key " },
  });
  fireEvent.click(within(dialog).getByRole("button", { name: "Passkey registrieren" }));
  await within(dialog).findByRole("button", { name: "Vorhandene Faktoren bestätigen" });
  fireEvent.change(within(dialog).getByLabelText("Passwort des aktuellen Owners"), {
    target: { value: "synthetic-owner-password" },
  });
  fireEvent.click(within(dialog).getByRole("button", { name: "Vorhandene Faktoren bestätigen" }));
  fireEvent.change(await within(dialog).findByLabelText("Neuer Authenticator-Code des aktuellen Owners"), {
    target: { value: "234567" },
  });
  fireEvent.click(within(dialog).getByRole("button", { name: "Weiteren Passkey registrieren" }));
  expect(await within(dialog).findByDisplayValue("renewed-recovery-key")).toBeTruthy();
  expect(mocks.api).toHaveBeenCalledWith(
    "/owner/security/passkeys/restore",
    expect.objectContaining({
      body: expect.stringContaining("\"recovery_key\":\"existing-recovery-key\""),
    }),
    "token",
  );
});

test("shows an existing passkey recovery key only after fresh 2FA", async () => {
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return {
      owner_exists: true,
      owner_confirmed: true,
      credential_kind: "password",
      mfa_policy: "totp",
      totps: [
        { id: "current", label: "Current TOTP", created_at: "2026-01-01T00:00:00Z" },
      ],
      passkeys: [
        { id: "passkey", label: "Saved passkey", credential_id: "hardware", created_at: "2026-01-01T00:00:00Z" },
      ],
    };
    if (path === "/owner/unlock") return { access_token: "token" };
    if (path === "/owner/security/reauth/challenge") return { mfa_policy: "totp" };
    if (path.endsWith("/passkeys/passkey/recovery")) return {
      recovery_key: "displayed-recovery-key",
    };
    if (path === "/backup/history" || path === "/patients") return [];
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), {
    target: { value: "synthetic-owner-password" },
  });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), {
    target: { value: "123456" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  fireEvent.click(await screen.findByRole("button", { name: "Anwendungsmenü öffnen" }));
  fireEvent.click(screen.getByRole("button", { name: "Einstellungen" }));
  fireEvent.click(screen.getByRole("button", {
    name: "Passkey-Wiederherstellungsschlüssel anzeigen",
  }));
  const dialog = screen.getByRole("dialog");
  expect(within(dialog).queryByDisplayValue("displayed-recovery-key")).toBeNull();
  fireEvent.change(within(dialog).getByLabelText("Passwort des aktuellen Owners"), {
    target: { value: "synthetic-owner-password" },
  });
  fireEvent.change(within(dialog).getByLabelText("Neuer Authenticator-Code des aktuellen Owners"), {
    target: { value: "234567" },
  });
  fireEvent.click(within(dialog).getByRole("button", {
    name: "Passkey-Wiederherstellungsschlüssel anzeigen",
  }));
  expect(await within(dialog).findByDisplayValue("displayed-recovery-key")).toBeTruthy();
  expect(within(dialog).queryByLabelText("Neuer Authenticator-Code des aktuellen Owners")).toBeNull();
  expect(mocks.api).toHaveBeenCalledWith(
    "/owner/security/reauth/challenge", expect.anything(), "token",
  );
});

test("Windows login reauthenticates replacement with Hello and TOTP, not a password", async () => {
  mocks.tauri = true;
  mocks.open.mockResolvedValue("C:\\synthetic.llbackup");
  mocks.invoke.mockResolvedValue({ signature: "signature" });
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return {
      owner_exists: true, owner_confirmed: true, credential_kind: "recovery",
      windows_registered: true,
    };
    if (path === "/owner/windows/login/challenge" || path === "/backup/windows/challenge")
      return { credential_id: "id", challenge: "challenge" };
    if (path === "/owner/windows/login") return { access_token: "windows-token" };
    if (path === "/backup/history" || path === "/patients") return [];
    if (path === "/backup/file/validate" || path === "/backup/file/replace") return undefined;
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Windows Hello" }));
  await screen.findByRole("button", { name: "Backup-Datei auswählen" });
  fireEvent.click(screen.getByRole("button", { name: "Backup-Datei auswählen" }));
  await screen.findByText("C:\\synthetic.llbackup");
  const restore = screen.getByRole("button", { name: "Backup-Datei wiederherstellen" }).closest("form")!;
  fireEvent.change(within(restore).getByLabelText("Backup-Passphrase"), { target: { value: "Synthetic-backup-passphrase1" } });
  fireEvent.submit(restore);
  fireEvent.click((await screen.findByRole("button", { name: "Vorhandene Faktoren bestätigen" })));
  const replace = (await screen.findByRole("button", { name: "Lokale Daten ersetzen" })).closest("form")!;
  expect(within(replace).queryByLabelText("Passwort des aktuellen Owners")).toBeNull();
  expect(within(replace).getByText(/aktuellen Windows-Hello-Anmeldung/)).toBeTruthy();
  fireEvent.change(within(replace).getByLabelText("Neuer Authenticator-Code des aktuellen Owners"), { target: { value: "234567" } });
  fireEvent.click(within(replace).getByRole("checkbox"));
  fireEvent.submit(replace);
  await waitFor(() => expect(mocks.api).toHaveBeenCalledWith(
    "/backup/file/replace", expect.objectContaining({
      body: JSON.stringify({
        passphrase: "Synthetic-backup-passphrase1", path: "C:\\synthetic.llbackup",
        challenge: "challenge", signature: "signature", code: "234567",
      }),
    }), "windows-token",
  ));
  expect(await screen.findByText(/Backup wiederhergestellt/)).toBeTruthy();
  expect(screen.queryByRole("heading", { name: "Backup wiederherstellen" })).toBeNull();
});

test("shows backend restore errors without discarding the replacement form", async () => {
  mocks.tauri = true;
  mocks.open.mockResolvedValue("C:\\synthetic.llbackup");
  mocks.invoke.mockResolvedValue({ signature: "signature" });
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return {
      owner_exists: true, owner_confirmed: true, credential_kind: "recovery",
      windows_registered: true,
    };
    if (path === "/owner/windows/login/challenge" || path === "/backup/windows/challenge")
      return { credential_id: "id", challenge: "challenge" };
    if (path === "/owner/windows/login") return { access_token: "windows-token" };
    if (path === "/backup/history" || path === "/patients") return [];
    if (path === "/backup/file/validate") return undefined;
    if (path === "/backup/file/replace") throw new Error("invalid_backup");
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Windows Hello" }));
  await screen.findByRole("button", { name: "Backup-Datei auswählen" });
  fireEvent.click(screen.getByRole("button", { name: "Backup-Datei auswählen" }));
  await screen.findByText("C:\\synthetic.llbackup");
  const restore = screen.getByRole("button", { name: "Backup-Datei wiederherstellen" }).closest("form")!;
  fireEvent.change(within(restore).getByLabelText("Backup-Passphrase"), {
    target: { value: "Synthetic-backup-passphrase1" },
  });
  fireEvent.submit(restore);
  fireEvent.click((await screen.findByRole("button", { name: "Vorhandene Faktoren bestätigen" })));
  const replace = (await screen.findByRole("button", { name: "Lokale Daten ersetzen" })).closest("form")!;
  fireEvent.change(within(replace).getByLabelText("Neuer Authenticator-Code des aktuellen Owners"), {
    target: { value: "234567" },
  });
  fireEvent.click(within(replace).getByRole("checkbox"));
  fireEvent.submit(replace);
  expect(await screen.findByText(/invalid_backup/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Vorhandene Faktoren bestätigen" })).toBeTruthy();
});

test("successful restore closes the settings dialog after Passkey and Windows Hello", async () => {
  mocks.tauri = true;
  mocks.invoke.mockResolvedValue({ signature: "signature" });
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return {
      owner_exists: true,
      owner_confirmed: true,
      credential_kind: "recovery",
      windows_registered: true,
      passkey_registered: true,
      mfa_policy: "passkey_totp",
      passkeys: [
        { id: "passkey", label: "Primary passkey", credential_id: "hardware", created_at: "2026-01-01T00:00:00Z" },
      ],
      totps: [
        { id: "totp", label: "Primary TOTP", created_at: "2026-01-01T00:00:00Z" },
      ],
    };
    if (
      path === "/owner/windows/login/challenge"
      || path === "/backup/windows/challenge"
    ) return { credential_id: "id", challenge: "challenge" };
    if (
      path === "/owner/passkey/login/challenge"
      || path === "/backup/passkey/challenge"
    ) return { credential_id: "hardware", challenge: "passkey-challenge" };
    if (path === "/owner/windows/login") return { access_token: "windows-token" };
    if (path === "/backup/history") return [
      { path: "C:\\current.llbackup", saved_at: "2026-01-01T00:00:00Z" },
    ];
    if (path === "/patients") return [];
    if (path === "/backup/file/validate" || path === "/backup/file/replace") return undefined;
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Authenticator-Code"), {
    target: { value: "123456" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Windows Hello" }));
  fireEvent.click(await screen.findByRole("button", { name: "Anwendungsmenü öffnen" }));
  fireEvent.click(screen.getByRole("button", { name: "Einstellungen" }));
  await screen.findByText("current.llbackup");
  fireEvent.click(screen.getAllByRole("button", { name: "Backup-Datei wiederherstellen" })[0]);
  const dialog = screen.getByRole("heading", { name: "Backup wiederherstellen" }).closest("dialog")!;
  fireEvent.change(within(dialog).getByLabelText("Backup-Passphrase"), {
    target: { value: "Synthetic-backup-passphrase1" },
  });
  fireEvent.submit(within(dialog).getByRole("button", { name: "Backup prüfen" }).closest("form")!);
  fireEvent.click(await within(dialog).findByRole("button", { name: "Vorhandene Faktoren bestätigen" }));
  const replace = (await within(dialog).findByRole("button", { name: "Lokale Daten ersetzen" })).closest("form")!;
  fireEvent.change(within(replace).getByLabelText("Neuer Authenticator-Code des aktuellen Owners"), {
    target: { value: "234567" },
  });
  fireEvent.click(within(replace).getByRole("checkbox"));
  fireEvent.submit(replace);
  await waitFor(() =>
    expect(screen.queryByRole("heading", { name: "Backup wiederherstellen" })).toBeNull()
  );
  expect(await screen.findByText(/Backup wiederhergestellt/)).toBeTruthy();
});

test("an audit failure during login is visible in both languages", async () => {
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return { owner_exists: true, owner_confirmed: true, credential_kind: "password" };
    if (path === "/owner/unlock") return {
      access_token: "synthetic-token",
      security_warning: "authentication_audit_unavailable",
    };
    if (path === "/backup/history" || path === "/patients") return [];
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), { target: { value: "synthetic-password" } });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  expect((await screen.findByRole("alert")).textContent).toContain("Anmeldung konnte nicht im Audit-Protokoll gespeichert werden");
  fireEvent.change(screen.getByLabelText("Language"), { target: { value: "en" } });
  expect(screen.getByRole("alert").textContent).toContain("login could not be recorded in the audit log");
});

test("locking refreshes Windows login availability from the identity store", async () => {
  mocks.tauri = true;
  let statusRequests = 0;
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") {
      statusRequests += 1;
      return { owner_exists: true, owner_confirmed: true, credential_kind: "password", windows_registered: statusRequests > 1 };
    }
    if (path === "/owner/unlock") return { access_token: "synthetic-token" };
    if (path === "/owner/lock") return undefined;
    if (path === "/backup/history" || path === "/patients") return [];
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), { target: { value: "synthetic-password" } });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  fireEvent.click(await screen.findByRole("button", { name: "Anwendungsmenü öffnen" }));
  fireEvent.click(screen.getByRole("button", { name: "Abmelden" }));
  fireEvent.change(await screen.findByLabelText("Anmeldemethode"), {
    target: { value: "windows" },
  });
  expect(screen.getByRole("button", { name: "Windows Hello" })).toBeTruthy();
  expect(screen.queryByLabelText("Passwort (mindestens 14 Zeichen)")).toBeNull();
});

test("Windows-first setup offers Windows Hello after registration and logout", async () => {
  mocks.tauri = true;
  let created = false;
  let confirmed = false;
  let registered = false;
  let cancelRegistration = true;
  mocks.invoke.mockImplementation(async (command: string) => {
    if (command === "windows_hello_register") {
      if (cancelRegistration) throw "windows_hello_create_user_canceled";
      return { credential_id: "id", public_key: "key" };
    }
    if (command === "windows_hello_sign") return { signature: "signature" };
    throw new Error(`Unexpected command: ${command}`);
  });
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return { owner_exists: created, owner_confirmed: confirmed, credential_kind: "recovery", windows_registered: registered };
    if (path === "/owner/setup/windows") {
      created = true;
      return { totp_secret: "TESTSECRET", totp_uri: "otpauth://totp/test?secret=TESTSECRET", recovery_secret: "TEST-RECOVERY-SECRET" };
    }
    if (path === "/owner/setup/confirm") {
      confirmed = true;
      return { access_token: "synthetic-token" };
    }
    if (path === "/owner/windows/register/challenge") return { challenge: "challenge" };
    if (path === "/owner/windows/register") {
      registered = true;
      return {};
    }
    if (path === "/owner/windows/login/challenge") return { credential_id: "id", challenge: "challenge" };
    if (path === "/owner/windows/login") return { access_token: "windows-token" };
    if (path === "/owner/lock") return undefined;
    if (path === "/backup/history" || path === "/patients") return [];
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  await openSetupWizard();
  fireEvent.change(screen.getByLabelText("Anmeldemethode"), { target: { value: "windows" } });
  fireEvent.click(screen.getByRole("button", { name: "Weiter" }));
  fireEvent.change(screen.getByLabelText("Anzeigename"), { target: { value: "Test" } });
  fireEvent.click(screen.getByRole("button", { name: "Weiter" }));
  fireEvent.click(screen.getByRole("button", {
    name: "Ausgewählte Sicherheitsmethode vorbereiten",
  }));
  fireEvent.click(await screen.findByRole("checkbox", { name: /Recovery-Secret sicher gespeichert/ }));
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", {
    name: "Sicherheitseinrichtung bestätigen",
  }));
  const register = await screen.findByRole("button", { name: "Windows Hello registrieren" });
  expect(screen.getByText(/Windows Hello ist noch nicht registriert/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Verschlüsseltes Backup erstellen" })).toBeNull();
  expect((screen.getByLabelText("Authenticator-Code") as HTMLInputElement).value).toBe("");
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "234567" } });
  fireEvent.click(register);
  expect((await screen.findByRole("alert")).textContent).toContain("windows_hello_create_user_canceled");
  expect(screen.getByRole("button", { name: "Windows Hello registrieren" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Verschlüsseltes Backup erstellen" })).toBeNull();
  cancelRegistration = false;
  fireEvent.click(register);
  await waitFor(() => expect(mocks.api).toHaveBeenCalledWith("/owner/status"));
  await waitFor(() => expect(screen.queryByRole("button", { name: "Windows Hello registrieren" })).toBeNull());
  fireEvent.click(screen.getByRole("button", { name: "Anwendungsmenü öffnen" }));
  fireEvent.click(screen.getByRole("button", { name: "Abmelden" }));
  expect((await screen.findByLabelText("Anmeldemethode") as HTMLSelectElement).value).toBe("windows");
  expect(screen.getByRole("option", { name: "Recovery-Secret" })).toBeTruthy();
  cleanup();
  render(<App />);
  expect((await screen.findByLabelText("Anmeldemethode") as HTMLSelectElement).value).toBe("windows");
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "345678" } });
  fireEvent.click(screen.getByRole("button", { name: "Windows Hello" }));
  await waitFor(() => expect(mocks.api).toHaveBeenCalledWith(
    "/owner/windows/login", expect.objectContaining({ method: "POST" }),
  ));
});

test("incomplete Windows setup offers recovery, not an unregistered Hello", async () => {
  mocks.tauri = true;
  mocks.api.mockResolvedValue({
    owner_exists: true, owner_confirmed: true, credential_kind: "recovery",
    windows_registered: false,
  });
  render(<App />);
  expect(await screen.findByLabelText("Recovery-Secret")).toBeTruthy();
  expect(screen.queryByRole("radio", { name: "Windows Hello" })).toBeNull();
  expect(screen.getByText(/Windows Hello wurde noch nicht registriert/)).toBeTruthy();
});

test("adds a password to the same Windows-first owner and exposes all available methods", async () => {
  mocks.tauri = true;
  let added = false;
  mocks.invoke.mockResolvedValue({ signature: "signature" });
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return {
      owner_exists: true, owner_confirmed: true, credential_kind: "recovery",
      windows_registered: true, additional_password_registered: added,
      mfa_policy: "totp",
    };
    if (path === "/owner/windows/login/challenge" || path === "/owner/password/challenge")
      return { credential_id: "id", challenge: "challenge" };
    if (path === "/owner/security/reauth/challenge")
      return {
        windows_challenge: "challenge",
        windows_credential_id: "id",
        passkeys: [],
        totps: [],
        mfa_policy: "totp",
      };
    if (path === "/owner/windows/login") return { access_token: "synthetic-token" };
    if (path === "/owner/password") {
      added = true;
      return {};
    }
    if (path === "/owner/lock") return undefined;
    if (path === "/backup/history" || path === "/patients") return [];
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Windows Hello" }));
  fireEvent.click(await screen.findByRole("button", { name: "Anwendungsmenü öffnen" }));
  fireEvent.click(screen.getByRole("button", { name: "Einstellungen" }));
  const settings = screen.getByText("Identität und Schutz").closest(".settings-workspace")!;
  fireEvent.click(within(settings).getByRole("button", {
    name: "LifeLedger-Passwort hinzufügen",
  }));
  const dialog = screen.getByRole("dialog");
  fireEvent.change(within(dialog).getByLabelText("Neues LifeLedger-Passwort"), {
    target: { value: "Synthetic-Password-42!" },
  });
  fireEvent.change(within(dialog).getByLabelText("Passwort wiederholen"), {
    target: { value: "Synthetic-Password-42!" },
  });
  fireEvent.click(within(dialog).getByRole("button", {
    name: "Vorhandene Faktoren bestätigen",
  }));
  fireEvent.change(await within(dialog).findByLabelText(
    "Neuer Authenticator-Code des aktuellen Owners",
  ), { target: { value: "234567" } });
  fireEvent.click(within(dialog).getByRole("button", {
    name: "LifeLedger-Passwort hinzufügen",
  }));
  await waitFor(() => expect(mocks.api).toHaveBeenCalledWith(
    "/owner/password", expect.objectContaining({ method: "POST" }), "synthetic-token",
  ));
  const passwordRequest = mocks.api.mock.calls.find(([path]) => path === "/owner/password");
  expect(JSON.parse(passwordRequest![1].body)).toMatchObject({
    password: "Synthetic-Password-42!",
    code: "234567",
    windows_challenge: "challenge",
    windows_signature: "signature",
  });
  expect(JSON.parse(passwordRequest![1].body).password_proof).toBeUndefined();
  await waitFor(() => expect(screen.queryByRole("button", { name: "LifeLedger-Passwort hinzufügen" })).toBeNull());
  fireEvent.click(screen.getByRole("button", { name: "Anwendungsmenü öffnen" }));
  fireEvent.click(screen.getByRole("button", { name: "Abmelden" }));
  const loginSelect = await screen.findByLabelText("Anmeldemethode");
  expect(screen.getByRole("option", { name: "LifeLedger-Passwort" })).toBeTruthy();
  expect(screen.getByRole("option", { name: "Windows Hello" })).toBeTruthy();
  expect(screen.getByRole("option", { name: "Recovery-Secret" })).toBeTruthy();
  fireEvent.change(loginSelect, { target: { value: "password" } });
  expect(screen.getByLabelText("Passwort (mindestens 14 Zeichen)")).toBeTruthy();
});

test("owner password validation counts NFC-normalized codepoints", async () => {
  mocks.api.mockResolvedValue({ owner_exists: false, owner_confirmed: false });
  render(<App />);
  await openSetupWizard();
  fireEvent.click(screen.getByRole("button", { name: "Weiter" }));
  const input = await screen.findByLabelText("Passwort (mindestens 14 Zeichen)") as HTMLInputElement;

  fireEvent.change(input, { target: { value: "Ab1!".repeat(3) + "e\u0301" } });
  expect(input.checkValidity()).toBe(false);
  fireEvent.change(input, { target: { value: "Ab1!".repeat(3) + "xe\u0301" } });
  expect(input.checkValidity()).toBe(true);
  fireEvent.change(input, { target: { value: "😀".repeat(7) } });
  expect(input.checkValidity()).toBe(false);
  fireEvent.change(input, { target: { value: " Ab1!".repeat(3) + "😀😀" } });
  expect(input.checkValidity()).toBe(true);
  fireEvent.change(input, { target: { value: "12345678901112" } });
  expect(input.checkValidity()).toBe(false);
});

test("backup passphrase validation enforces the fourteen-character boundary", async () => {
  mocks.api.mockResolvedValue({ owner_exists: false, owner_confirmed: false });
  render(<App />);
  const input = await screen.findByLabelText("Backup-Passphrase") as HTMLInputElement;

  fireEvent.change(input, { target: { value: "a".repeat(13) } });
  expect(input.checkValidity()).toBe(false);
  fireEvent.change(input, { target: { value: "a".repeat(14) } });
  expect(input.checkValidity()).toBe(true);
});

test("backup recovery warns about offline storage in both languages", async () => {
  mocks.api.mockResolvedValue({ owner_exists: false, owner_confirmed: false });
  render(<App />);
  expect(await screen.findByText(/Wer das Backup und seine Passphrase besitzt/)).toBeTruthy();
  fireEvent.change(screen.getByLabelText("Language"), { target: { value: "en" } });
  expect(screen.getByText(/Anyone with the backup and its passphrase/)).toBeTruthy();
});

test("backup without a local password requires Recovery Secret confirmation", async () => {
  mocks.tauri = true;
  mocks.save.mockResolvedValue("C:\\synthetic.llbackup");
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return {
      owner_exists: true, owner_confirmed: true, credential_kind: "recovery",
      windows_registered: true, additional_password_registered: false,
    };
    if (path === "/owner/windows/login/challenge") return {
      credential_id: "id", challenge: "challenge",
    };
    if (path === "/owner/windows/login") return { access_token: "token" };
    if (path === "/backup/history" || path === "/patients") return [];
    if (path === "/backup/file") return undefined;
    if (path === "/backup/file/verify") return { size_bytes: 12, sha256: "a".repeat(64) };
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  mocks.invoke.mockResolvedValue({ signature: "signature" });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Authenticator-Code"), {
    target: { value: "123456" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Windows Hello" }));
  const backupForm = (await screen.findByRole(
    "button", { name: "Verschlüsseltes Backup erstellen" }
  )).closest("form")!;
  expect(backupForm.closest("section")!.textContent).toContain(
    "Recovery-Secret wird zwingend benötigt"
  );
  const create = within(backupForm).getByRole(
    "button", { name: "Verschlüsseltes Backup erstellen" }
  ) as HTMLButtonElement;
  expect(create.disabled).toBe(true);
  fireEvent.click(screen.getByRole("checkbox", {
    name: /aktuelle Recovery-Secret sicher besitze/,
  }));
  fireEvent.change(within(backupForm).getByLabelText("Backup-Passphrase"), {
    target: { value: "Synthetic-backup-passphrase1" },
  });
  fireEvent.submit(backupForm);
  await waitFor(() => expect(mocks.api).toHaveBeenCalledWith(
    "/backup/file",
    expect.objectContaining({
      body: JSON.stringify({
        passphrase: "Synthetic-backup-passphrase1",
        path: "C:\\synthetic.llbackup",
        recovery_secret_confirmed: true,
      }),
    }),
    "token",
  ));
  expect(mocks.api).toHaveBeenCalledWith(
    "/backup/saved",
    expect.objectContaining({
      body: JSON.stringify({
        path: "C:\\synthetic.llbackup",
        passphrase: "Synthetic-backup-passphrase1",
        sha256: "a".repeat(64),
      }),
    }),
    "token",
  );
});

test("empty backup recovery refreshes all restored sign-in methods immediately", async () => {
  mocks.tauri = true;
  mocks.open.mockResolvedValue("C:\\synthetic.llbackup");
  let restored = false;
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return restored
      ? {
          owner_exists: true,
          owner_confirmed: true,
          credential_kind: "recovery",
          windows_registered: true,
          additional_password_registered: true,
          mfa_policy: "totp",
        }
      : { owner_exists: false, owner_confirmed: false };
    if (path === "/backup/file/recover") {
      restored = true;
      return undefined;
    }
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Backup-Datei auswählen" }));
  await screen.findByText("C:\\synthetic.llbackup");
  const recover = screen.getByRole("button", { name: "Aus Backup wiederherstellen" }).closest("form")!;
  fireEvent.change(within(recover).getByLabelText("Backup-Passphrase"), {
    target: { value: "Synthetic-backup-passphrase1" },
  });
  fireEvent.submit(recover);
  await screen.findByLabelText("Anmeldemethode");
  expect(screen.getByRole("option", { name: "LifeLedger-Passwort" })).toBeTruthy();
  expect(screen.getByRole("option", { name: "Recovery-Secret" })).toBeTruthy();
  expect(screen.getByText(/für das Ersetzen verwendete Code wurde verbraucht/)).toBeTruthy();
});

test("legacy local storage requires explicit discard before setup or recovery", async () => {
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
  let reset = false;
  mocks.api.mockImplementation(async (path: string, options: RequestInit = {}) => {
    if (path === "/owner/status") {
      return reset
        ? { owner_exists: false, owner_confirmed: false, reset_required: false }
        : { owner_exists: false, owner_confirmed: false, reset_required: true };
    }
    if (path === "/system/reset-synthetic-database") {
      expect(options.method).toBe("POST");
      expect(JSON.parse(String(options.body))).toEqual({ confirmation: "DISCARD_SYNTHETIC_DATA" });
      reset = true;
      return {};
    }
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });

  render(<App />);
  expect(await screen.findByRole("button", { name: "Synthetische Datenbank verwerfen" })).toBeTruthy();
  expect(screen.queryByRole("heading", { name: "Lokalen Owner anlegen" })).toBeNull();
  expect(screen.queryByRole("heading", { name: "Aus Backup wiederherstellen" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Synthetische Datenbank verwerfen" }));
  expect(confirm).toHaveBeenCalledOnce();
  expect(await screen.findByRole("heading", {
    name: "Datenbank und lokalen Benutzer anlegen",
  })).toBeTruthy();
});

test("resuming an already confirmed setup switches to unlock", async () => {
  let resumed = false;
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return { owner_exists: true, owner_confirmed: resumed, reset_required: false, credential_kind: "password" };
    if (path === "/owner/setup/resume") {
      resumed = true;
      return { totp_secret: "", totp_uri: "", owner_confirmed: true };
    }
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), {
    target: { value: "synthetic-password" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Owner-Einrichtung fortsetzen" }));
  expect(await screen.findByRole("button", { name: "Entsperren" })).toBeTruthy();
  expect(screen.getByLabelText("Authenticator-Code")).toBeTruthy();
});

test("backup creation rejects thirteen supplementary Unicode codepoints", async () => {
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return { owner_exists: true, owner_confirmed: true, credential_kind: "password" };
    if (path === "/owner/unlock") return { access_token: "synthetic-token" };
    if (path === "/backup/history" || path === "/patients") return [];
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), { target: { value: "synthetic-password" } });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  const form = (await screen.findByRole("button", { name: "Verschlüsseltes Backup erstellen" })).closest("form")!;
  const input = within(form).getByLabelText("Backup-Passphrase") as HTMLInputElement;
  expect(screen.getByText(/Wer das Backup und seine Passphrase besitzt/)).toBeTruthy();
  fireEvent.change(input, { target: { value: "😀".repeat(13) } });
  fireEvent.submit(form);
  expect(screen.getByText("Bitte eine Backup-Passphrase mit 14–256 Zeichen und mindestens drei Zeichenklassen (keine einfachen Folgen) eingeben.")).toBeTruthy();
  expect(mocks.api.mock.calls.some(([path]) => path === "/backup")).toBe(false);
});

test("a new patient can immediately receive a document and medication even while the initial list is pending", async () => {
  let resolvePatients!: (value: unknown) => void;
  const pendingPatients = new Promise((resolve) => { resolvePatients = resolve; });
  const patient = { id: "new", active: true, current_name: "Testperson", previous_names: [], birth_date: "1985-03-10", gender: "unknown", telecom: [], addresses: [] };
  const existing = { id: "old", active: true, current_name: "Vorhanden", previous_names: [], birth_date: "1985-03-10", gender: "unknown", telecom: [], addresses: [] };
  const patientResource = { resourceType: "Patient", id: "new", name: [{ text: "Testperson" }] };
  const records = [{ occurred_at: "2026-01-01T00:00:00Z", resource_type: "Patient", resource: patientResource }];
  mocks.api.mockImplementation(async (path: string, options: RequestInit = {}) => {
    if (path === "/owner/status") return { owner_exists: true, owner_confirmed: true, credential_kind: "password" };
    if (path === "/owner/unlock") return { access_token: "synthetic-token" };
    if (path === "/backup/history") return [];
    if (path === "/patients" && options.method === "POST") return patient;
    if (path === "/patients") return pendingPatients;
    if (path.endsWith("/coverage-dates")) return [];
    if (path === "/coverages?beneficiary_id=new") return [];
    if (path === "/coverages?beneficiary_id=old") return [];
    if (path === "/patients/new/timeline") return [...records];
    if (path === "/patients/new/documents") {
      const body = JSON.parse(String(options.body));
      expect(body.patient_id).toBe("new");
      records.push({
        occurred_at: "2026-01-02T00:00:00Z",
        resource_type: "DocumentReference",
        resource: {
          resourceType: "DocumentReference",
          id: "document",
          content: [{ attachment: { contentType: body.content_type, title: body.title, url: "urn:lifeledger:blob:synthetic" } }],
        } as typeof patient,
      });
      return {};
    }
    if (path === "/documents/document") {
      return {
        resourceType: "DocumentReference", id: "document",
        content: [{ attachment: { contentType: "text/plain", title: "Testdokument", data: btoa("Synthetic text") } }],
      };
    }
    if (path === "/patients/new/medication-statements") {
      const body = JSON.parse(String(options.body));
      expect(body.patient_id).toBe("new");
      records.push({
        occurred_at: "2026-01-03T00:00:00Z",
        resource_type: "MedicationStatement",
        resource: {
          resourceType: "MedicationStatement", id: "medication",
          medicationCodeableConcept: { text: body.medication_text },
        } as typeof patient,
      });
      return {};
    }
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };

  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), { target: { value: "synthetic-password" } });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  fireEvent.change(await screen.findByLabelText("Synthetischer Patientenname"), { target: { value: "Testperson" } });
  fireEvent.click(screen.getByRole("button", { name: "Patient anlegen" }));

  expect(await screen.findByRole("button", { name: "Dokument importieren" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Medikation anlegen" })).toBeTruthy();
  expect((screen.getByRole("combobox", { name: "Patient" }) as HTMLSelectElement).value).toBe("new");

  resolvePatients([existing]);
  await screen.findByRole("option", { name: "Vorhanden" });
  expect((screen.getByRole("combobox", { name: "Patient" }) as HTMLSelectElement).value).toBe("new");

  const documentInput = screen.getByLabelText("Dokument") as HTMLInputElement;
  const file = new File(["Synthetic text"], "synthetic.txt", { type: "text/plain" });
  Object.defineProperty(file, "arrayBuffer", {
    value: async () => new TextEncoder().encode("Synthetic text").buffer,
  });
  fireEvent.change(screen.getByLabelText("Dokumenttitel"), { target: { value: "Testdokument" } });
  fireEvent.change(documentInput, { target: { files: [file] } });
  fireEvent.submit(screen.getByRole("button", { name: "Dokument importieren" }).closest("form")!);
  fireEvent.click(await screen.findByRole("button", { name: "Testdokument" }));
  expect(await within(await screen.findByRole("dialog")).findByText("Synthetic text")).toBeTruthy();
  fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Schließen" }));

  fireEvent.change(screen.getByLabelText("Medikamentenname"), { target: { value: "Testmedikation" } });
  fireEvent.click(screen.getByRole("button", { name: "Medikation anlegen" }));
  expect(await screen.findByText("Testmedikation")).toBeTruthy();
  expect(documentInput.value).toBe("");
  await waitFor(() => expect(mocks.api).toHaveBeenCalledWith(
    "/patients/new/timeline", {}, "synthetic-token",
  ));
});

test("a delayed timeline response cannot replace the newly selected patient's records", async () => {
  let resolveFirst!: (value: unknown) => void;
  const firstTimeline = new Promise((resolve) => { resolveFirst = resolve; });
  const first = { id: "first", active: true, current_name: "Alpha", previous_names: [], birth_date: "1985-03-10", gender: "unknown", telecom: [], addresses: [] };
  const second = { id: "second", active: true, current_name: "Beta", previous_names: [], birth_date: "1985-03-10", gender: "unknown", telecom: [], addresses: [] };
  const secondResource = { resourceType: "Patient", id: "second", name: [{ text: "Beta" }] };
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return { owner_exists: true, owner_confirmed: true, credential_kind: "password" };
    if (path === "/owner/unlock") return { access_token: "synthetic-token" };
    if (path === "/backup/history") return [];
    if (path === "/patients") return [first, second];
    if (path.endsWith("/coverage-dates")) return [];
    if (path.startsWith("/coverages?beneficiary_id=")) return [];
    if (path === "/patients/first/timeline") return firstTimeline;
    if (path === "/patients/second/timeline") return [
      { occurred_at: "2026-01-01T00:00:00Z", resource_type: "Patient", resource: secondResource },
    ];
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), { target: { value: "synthetic-password" } });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  await waitFor(() => expect(mocks.api).toHaveBeenCalledWith("/patients/first/timeline", {}, "synthetic-token"));
  fireEvent.change(screen.getByRole("combobox", { name: "Patient" }), { target: { value: "second" } });
  await waitFor(() => expect(document.querySelector(".timeline")?.textContent).toContain("Beta"));
  await act(async () => resolveFirst([{ occurred_at: "2026-01-01T00:00:00Z", resource_type: "Patient", resource: { resourceType: "Patient", id: "first", name: [{ text: "Alpha" }] } }]));
  expect(document.querySelector(".timeline")?.textContent).toContain("Beta");
  expect(document.querySelector(".timeline")?.textContent).not.toContain("Alpha");
});

test("patient selection loads editable data and preserves additional contacts and addresses", async () => {
  const first = {
    id: "first", active: true, current_name: "Alpha", previous_names: ["Name, früher"],
    birth_date: "1985-03-10", gender: "unknown",
    telecom: [{ system: "phone", value: "12345", use: "work" }, { system: "phone", value: "67890", use: "mobile" }],
    addresses: [{ line: ["Altstraße 3", "Hinterhaus", "Etage 2"], city: "Berlin", postalCode: "10115", country: "DE" },
      { line: ["Zweite Adresse"], city: "Bonn", country: "DE" }],
  };
  const second = { ...first, id: "second", current_name: "Beta", telecom: [], addresses: [] };
  mocks.api.mockImplementation(async (path: string, options: RequestInit = {}) => {
    if (path === "/owner/status") return { owner_exists: true, owner_confirmed: true, credential_kind: "password" };
    if (path === "/owner/unlock") return { access_token: "synthetic-token" };
    if (path === "/backup/history") return [];
    if (path === "/patients") return [first, second];
    if (path.endsWith("/coverage-dates")) return [];
    if (path.startsWith("/coverages?beneficiary_id=") || path.endsWith("/timeline")) return [];
    if (path === "/patients/first" && options.method === "PUT") {
      const body = JSON.parse(String(options.body));
      return { ...first, ...body };
    }
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), { target: { value: "synthetic-password" } });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  await waitFor(() => expect((screen.getByLabelText("Synthetischer Patientenname") as HTMLInputElement).value).toBe("Alpha"));
  fireEvent.change(screen.getByRole("combobox", { name: "Patient" }), { target: { value: "second" } });
  await waitFor(() => expect((screen.getByLabelText("Synthetischer Patientenname") as HTMLInputElement).value).toBe("Beta"));
  fireEvent.change(screen.getByRole("combobox", { name: "Patient" }), { target: { value: "first" } });
  await waitFor(() => expect((screen.getByLabelText("Stadt") as HTMLInputElement).value).toBe("Berlin"));
  expect((screen.getByLabelText("Hausnummer") as HTMLInputElement).value).toBe("");
  fireEvent.change(screen.getByLabelText("Synthetischer Patientenname"), { target: { value: "Alpha bearbeitet" } });
  fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
  await waitFor(() => expect(mocks.api).toHaveBeenCalledWith(
    "/patients/first", expect.objectContaining({ method: "PUT" }), "synthetic-token",
  ));
  const put = mocks.api.mock.calls.find(([path, options]) => path === "/patients/first" && options?.method === "PUT");
  const body = JSON.parse(String(put![1].body));
  expect(body.current_name).toBe("Alpha bearbeitet");
  expect(body.previous_names).toEqual(["Name, früher"]);
  expect(body.telecom).toEqual(first.telecom);
  expect(body.addresses).toEqual(first.addresses);
});

test("German and English country names are stored as ISO codes", async () => {
  mocks.api.mockImplementation(async (path: string, options: RequestInit = {}) => {
    if (path === "/owner/status") return { owner_exists: true, owner_confirmed: true, credential_kind: "password" };
    if (path === "/owner/unlock") return { access_token: "synthetic-token" };
    if (path === "/backup/history" || (path === "/patients" && !options.method)) return [];
    if (path.endsWith("/coverage-dates")) return [];
    if (path === "/patients" && options.method === "POST") {
      const body = JSON.parse(String(options.body));
      return { id: "new", active: true, ...body };
    }
    if (path.startsWith("/coverages?beneficiary_id=") || path.endsWith("/timeline")) return [];
    if (path === "/coverages" && options.method === "POST") {
      return {};
    }
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });

  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), { target: { value: "synthetic-password" } });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  fireEvent.change(await screen.findByLabelText("Synthetischer Patientenname"), { target: { value: "Test" } });
  fireEvent.change(screen.getByLabelText("Straße"), { target: { value: "Teststraße" } });
  fireEvent.change(screen.getByLabelText("Hausnummer"), { target: { value: "12" } });
  fireEvent.change(screen.getByLabelText("Postleitzahl"), { target: { value: "10115" } });
  fireEvent.change(screen.getByLabelText("Stadt"), { target: { value: "Berlin" } });
  fireEvent.change(screen.getByLabelText("Land (ISO Alpha-2)"), { target: { value: "Deutschland" } });
  fireEvent.click(screen.getByRole("button", { name: "Patient anlegen" }));
  fireEvent.change(await screen.findByLabelText("Versicherer"), { target: { value: "Testversicherung" } });
  fireEvent.change(screen.getByLabelText("Versicherungsnummer"), { target: { value: "123" } });
  fireEvent.change(screen.getByLabelText("Versicherungsland (ISO Alpha-2)"), { target: { value: "Germany" } });
  fireEvent.click(screen.getByRole("button", { name: "Versicherung anlegen" }));
  await waitFor(() => expect(mocks.api).toHaveBeenCalledWith("/coverages", expect.objectContaining({ method: "POST" }), "synthetic-token"));
  const patientPost = mocks.api.mock.calls.find(([path, options]) => path === "/patients" && options?.method === "POST");
  const coveragePost = mocks.api.mock.calls.find(([path, options]) => path === "/coverages" && options?.method === "POST");
  expect(JSON.parse(String(patientPost![1].body)).addresses[0]).toEqual({ line: ["Teststraße", "12"], postalCode: "10115", city: "Berlin", country: "DE" });
  expect(JSON.parse(String(coveragePost![1].body)).resource.extension[0].valueString).toBe("DE");
});

test("FHIR import previews unsupported-resource warnings and requires an explicit commit", async () => {
  const patient = {
    id: "imported-patient", active: true, current_name: "Import Person",
    previous_names: [], birth_date: "1985-03-10", gender: "unknown", telecom: [], addresses: [],
  };
  const preview = {
    preview_id: "preview-1",
    source: "EXTERNAL_FHIR_FILE",
    resource_count: 2,
    supported_count: 1,
    unsupported_count: 1,
    field_count: 4,
    warning_count: 1,
    warnings: ["Unsupported resource type Observation was skipped."],
    resources: [{
      key: "resource-0", resource_type: "Patient", original_id: "external-1",
      patient_reference: null, display: "Import Person", matches: [], deduplicate: false,
      field_count: 4, warnings: [],
    }],
  };
  let imported = false;
  mocks.api.mockImplementation(async (path: string, options: RequestInit = {}) => {
    if (path === "/owner/status") return { owner_exists: true, owner_confirmed: true, credential_kind: "password" };
    if (path === "/owner/unlock") return { access_token: "synthetic-token" };
    if (path === "/backup/history") return [];
    if (path === "/patients") return imported ? [patient] : [];
    if (path === "/import/fhir/preview") {
      expect(JSON.parse(String(options.body))).toEqual({ content: '{"resourceType":"Patient"}' });
      return preview;
    }
    if (path === "/import/fhir/commit") {
      expect(JSON.parse(String(options.body))).toEqual({
        preview_id: "preview-1",
        decisions: [{ candidate_key: "resource-0", action: "new", fields: [] }],
      });
      imported = true;
      return { resource_count: 1, field_count: 4, unsupported_count: 1, warning_count: 1, warnings: preview.warnings };
    }
    if (path.endsWith("/coverage-dates") || path.startsWith("/coverages?beneficiary_id=") || path.endsWith("/timeline")) return [];
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), { target: { value: "synthetic-password" } });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  await screen.findByRole("button", { name: "FHIR-Bundle exportieren" });
  const file = new File(['{"resourceType":"Patient"}'], "synthetic-fhir.json", { type: "application/json" });
  Object.defineProperty(file, "text", { value: async () => '{"resourceType":"Patient"}' });
  fireEvent.change(screen.getByLabelText("FHIR-JSON-Datei"), { target: { files: [file] } });
  fireEvent.click(screen.getByRole("button", { name: "FHIR-Import prüfen" }));
  expect(await screen.findByText("Unsupported resource type Observation was skipped.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "FHIR-Import übernehmen" }));
  expect((await screen.findByRole("status")).textContent).toContain("importierte Ressourcen: 1");
});

test("FHIR import refreshes the selected patient's editable data immediately after merge", async () => {
  let imported = false;
  const patient = (gender: string) => ({
    id: "existing-patient", active: true, current_name: "Max Mustermann",
    previous_names: [], birth_date: "1985-03-10", gender, telecom: [], addresses: [],
  });
  const preview = {
    preview_id: "preview-patient-refresh", source: "EXTERNAL_FHIR_FILE",
    resource_count: 1, supported_count: 1, unsupported_count: 0, field_count: 1,
    warning_count: 0, warnings: [],
    resources: [{
      key: "patient", resource_type: "Patient", original_id: "external-patient",
      patient_reference: null, display: "Max Mustermann", deduplicate: false,
      field_count: 1, warnings: [], matches: [{
        id: "existing-patient", label: "Max Mustermann", reason: "name_and_birth_date",
        field_options: [{ path: "gender", current: "male", imported: "female", repeating: false }],
      }],
    }],
  };
  mocks.api.mockImplementation(async (path: string, options: RequestInit = {}) => {
    if (path === "/owner/status") return { owner_exists: true, owner_confirmed: true, credential_kind: "password" };
    if (path === "/owner/unlock") return { access_token: "synthetic-token" };
    if (path === "/backup/history") return [];
    if (path === "/patients") return [patient(imported ? "female" : "male")];
    if (path === "/import/fhir/preview") return preview;
    if (path === "/import/fhir/commit") {
      expect(JSON.parse(String(options.body))).toEqual({
        preview_id: "preview-patient-refresh",
        decisions: [{
          candidate_key: "patient",
          action: "merge",
          target_id: "existing-patient",
          fields: ["gender"],
        }],
      });
      imported = true;
      return { resource_count: 1, field_count: 1, unsupported_count: 0, warning_count: 0, warnings: [] };
    }
    if (path.endsWith("/coverage-dates") || path.startsWith("/coverages?beneficiary_id=") || path.endsWith("/timeline")) return [];
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });

  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), { target: { value: "synthetic-password" } });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  await waitFor(() => expect((screen.getByLabelText("Geschlecht") as HTMLSelectElement).value).toBe("male"));

  const file = new File(['{"resourceType":"Patient"}'], "synthetic-fhir.json", { type: "application/json" });
  Object.defineProperty(file, "text", { value: async () => '{"resourceType":"Patient"}' });
  fireEvent.change(screen.getByLabelText("FHIR-JSON-Datei"), { target: { files: [file] } });
  fireEvent.click(screen.getByRole("button", { name: "FHIR-Import prüfen" }));
  fireEvent.change(await screen.findByLabelText("Aktion: Max Mustermann"), { target: { value: "merge" } });
  fireEvent.click(screen.getByLabelText(/Importwert übernehmen/));
  fireEvent.click(screen.getByRole("button", { name: "FHIR-Import übernehmen" }));

  await waitFor(() => expect((screen.getByLabelText("Geschlecht") as HTMLSelectElement).value).toBe("female"));
});

test("FHIR import requires explicit conflict and field choices", async () => {
  const preview = {
    preview_id: "preview-conflict", source: "LIFELEDGER_EXPORT",
    resource_count: 2, supported_count: 2, unsupported_count: 0, field_count: 5,
    warning_count: 0, warnings: [],
    resources: [{
      key: "patient", resource_type: "Patient", original_id: "patient-source",
      patient_reference: null, display: "Testperson", deduplicate: false,
      field_count: 2, warnings: [], matches: [{
        id: "patient-existing", label: "Testperson", reason: "name_and_birth_date",
        field_options: [{ path: "gender", current: "unknown", imported: "female", repeating: false }],
      }],
    }, {
      key: "coverage", resource_type: "Coverage", original_id: "coverage-source",
      patient_reference: "patient-source", display: "Testversicherung", deduplicate: false,
      field_count: 3, warnings: [], matches: [
        { id: "active", label: "Testversicherung — active — active", reason: "coverage_identifier", field_options: [] },
        { id: "cancelled", label: "Testversicherung — cancelled — cancelled", reason: "coverage_identifier", field_options: [] },
      ],
    }],
  };
  mocks.api.mockImplementation(async (path: string, options: RequestInit = {}) => {
    if (path === "/owner/status") return { owner_exists: true, owner_confirmed: true, credential_kind: "password" };
    if (path === "/owner/unlock") return { access_token: "synthetic-token" };
    if (path === "/backup/history" || path === "/patients") return [];
    if (path === "/import/fhir/preview") return preview;
    if (path === "/import/fhir/commit") {
      expect(JSON.parse(String(options.body))).toEqual({
        preview_id: "preview-conflict",
        decisions: [
          { candidate_key: "patient", action: "merge", target_id: "patient-existing", fields: ["gender"] },
          { candidate_key: "coverage", action: "merge", target_id: "cancelled", fields: [] },
        ],
      });
      return { resource_count: 2, field_count: 1, unsupported_count: 0, warning_count: 0, warnings: [] };
    }
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), { target: { value: "synthetic-password" } });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  await screen.findByRole("button", { name: "FHIR-Bundle exportieren" });
  const input = await screen.findByLabelText("FHIR-JSON-Datei");
  const file = new File(["{}"], "synthetic.json", { type: "application/json" });
  Object.defineProperty(file, "text", { value: async () => "{}" });
  fireEvent.change(input, { target: { files: [file] } });
  fireEvent.click(screen.getByRole("button", { name: "FHIR-Import prüfen" }));
  const commit = await screen.findByRole("button", { name: "FHIR-Import übernehmen" }) as HTMLButtonElement;
  expect(commit.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText("Aktion: Testperson"), { target: { value: "merge" } });
  expect(screen.getByText("Aktueller LiveLedger-Wert:")).toBeTruthy();
  expect(screen.getByText('"unknown"')).toBeTruthy();
  expect(screen.getByText('"female"')).toBeTruthy();
  fireEvent.click(screen.getByLabelText(/Importwert übernehmen/));
  fireEvent.change(screen.getByLabelText("Aktion: Testversicherung"), { target: { value: "merge" } });
  expect(commit.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText("Bestehender Datensatz: Testversicherung"), { target: { value: "cancelled" } });
  expect(commit.disabled).toBe(false);
  fireEvent.click(commit);
  expect((await screen.findByRole("status")).textContent).toContain("importierte Ressourcen: 2");
});

test("a delayed coverage response cannot replace the newly selected patient's coverages", async () => {
  let resolveFirst!: (value: unknown) => void;
  const pending = new Promise((resolve) => { resolveFirst = resolve; });
  const patient = (id: string) => ({ id, active: true, current_name: id, previous_names: [], birth_date: "1985-03-10", gender: "unknown", telecom: [], addresses: [] });
  const coverage = (id: string) => ({ id, resourceType: "Coverage", status: "active", identifier: [{ system: "urn:lifeledger:coverage:insurance-number", value: id }], payor: [{ display: id }] });
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return { owner_exists: true, owner_confirmed: true, credential_kind: "password" };
    if (path === "/owner/unlock") return { access_token: "synthetic-token" };
    if (path === "/backup/history") return [];
    if (path === "/patients") return [patient("first"), patient("second")];
    if (path.endsWith("/coverage-dates")) return [];
    if (path === "/coverages?beneficiary_id=first") return pending;
    if (path === "/coverages?beneficiary_id=second") return [coverage("second-insurer")];
    if (path.endsWith("/timeline")) return [];
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), { target: { value: "synthetic-password" } });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  await waitFor(() => expect(mocks.api).toHaveBeenCalledWith("/coverages?beneficiary_id=first", {}, "synthetic-token"));
  fireEvent.change(screen.getByRole("combobox", { name: "Patient" }), { target: { value: "second" } });
  await screen.findByText(/second-insurer — second-insurer/);
  await act(async () => resolveFirst([coverage("first-insurer")]));
  expect(screen.queryByText(/first-insurer/)).toBeNull();
});

test("coverage dates display known timestamps and do not invent missing cancellation dates", async () => {
  const patient = { id: "p", active: true, current_name: "Test", previous_names: [], birth_date: "1985-03-10", gender: "unknown", telecom: [], addresses: [] };
  const coverage = { resourceType: "Coverage", id: "c", status: "cancelled", identifier: [{ system: "urn:lifeledger:coverage:insurance-number", value: "ABC" }], payor: [{ display: "Versicherung" }] };
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/owner/status") return { owner_exists: true, owner_confirmed: true, credential_kind: "password" };
    if (path === "/owner/unlock") return { access_token: "synthetic-token" };
    if (path === "/backup/history") return [];
    if (path === "/patients") return [patient];
    if (path === "/coverages?beneficiary_id=p") return [coverage];
    if (path === "/patients/p/coverage-dates") return [{ id: "c", created_at: "2026-01-05T12:00:00Z", cancelled_at: null }];
    if (path.endsWith("/timeline")) return [];
    if (path === "/nostr/status") return { sync: { enabled: false } };
    throw new Error(`Unexpected request: ${path}`);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Passwort (mindestens 14 Zeichen)"), { target: { value: "synthetic-password" } });
  fireEvent.change(screen.getByLabelText("Authenticator-Code"), { target: { value: "123456" } });
  fireEvent.click(screen.getByRole("button", { name: "Entsperren" }));
  expect(await screen.findByText(/Versicherung — ABC — cancelled/)).toBeTruthy();
  expect(screen.getByText(/Angelegt: 5\.1\.2026/)).toBeTruthy();
  expect(screen.getByText("Storniert: Unbekannt")).toBeTruthy();
});
