// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { DevicePairing } from "../src/DevicePairing";
import { NostrSettings } from "../src/NostrSettings";

const mocks = vi.hoisted(() => ({ api: vi.fn() }));
vi.mock("../src/api", () => ({ api: mocks.api }));
afterEach(() => { cleanup(); mocks.api.mockReset(); });

const status = (configured: boolean) => ({
  host_available: true, identity_configured: configured, npub_hint: configured ? "npub1abc…xyz" : null,
  sync: { enabled: false, mode: null, group_ready: false, pending_outbound: 0, conflicts: 0, rejected: 0, last_run: null, last_error: null },
});

function setup(configured: boolean, syncEnabled = false, onSyncApplied = () => {}) {
  const relays = [{ url: "wss://relay.example", builtin: true, status: null, latency_ms: null, error: null, last_checked: null }];
  let current = relays;
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/nostr/status") return {
      ...status(configured), sync: { ...status(configured).sync, enabled: syncEnabled },
    };
    if (path === "/nostr/relays") return current;
    if (path === "/nostr/capabilities") return {
      local: {
        device_id: "a".repeat(64), device_epoch: "local",
        label: "Dieses Gerät", status: "approved", app_version: "0.1.2",
        protocol_min: 1, protocol_max: 1, compatibility: "compatible",
      },
      peers: [],
    };
    if (path === "/nostr/causal/devices") return {
      local: {
        device_id: "a".repeat(64), device_epoch: "00000000-0000-4000-8000-000000000001",
        fingerprint: "f".repeat(64),
      },
      devices: [
        {
          device_id: "a".repeat(64), device_epoch: "00000000-0000-4000-8000-000000000001",
          fingerprint: "f".repeat(64), label: "Laptop", status: "approved",
          created_at: "2026-01-01T00:00:00Z", approved_at: "2026-01-01T00:00:00Z",
          revoked_at: null, last_seen_at: "2026-01-02T00:00:00Z", capabilities: null,
        },
        {
          device_id: "b".repeat(64), device_epoch: "00000000-0000-4000-8000-000000000002",
          fingerprint: "e".repeat(64), label: "Zweiter Rechner", status: "approved",
          created_at: "2026-01-01T00:00:00Z", approved_at: "2026-01-01T00:00:00Z",
          revoked_at: null, last_seen_at: "2026-01-02T00:00:00Z", capabilities: null,
        },
      ],
    };
    if (path === "/nostr/pairing/invites") return { invites: [] };
    if (path === "/nostr/pairing/offer") return {
      version: 1, nonce: "nonce", npub: "npub1joiner", group_id_hex: null,
      verification_code: "ABC123",
      device_id: "a".repeat(64), device_epoch: "local",
      fingerprint: "f".repeat(64), app_version: "0.1.2",
      protocol_min: 1, protocol_max: 1,
      created_at: "2026-01-01T00:00:00Z", expires_at: "2026-01-01T00:10:00Z",
      signature: "signature",
    };
    if (path === "/nostr/devices/link") return { new_device: null, prompts: [] };
    if (path === "/nostr/devices") return { devices: [
      { slot_id_hex: "123456789012", label: "Laptop", platform: "Windows", is_this_device: true, removal_pending: false },
      { slot_id_hex: "abcdefabcdef", label: "Zweiter Rechner", platform: "Windows", is_this_device: false, removal_pending: false },
    ], leftover_chats: 0 };
    if (path === "/nostr/identity/reveal") return { npub: "npub1full", nsec: "nsec1secret" };
    if (path === "/nostr/chat/messages") return [];
    if (path === "/nostr/sync/run") return {
      applied: 1,
      rejected: 0,
      management_applied: 0,
      authorization: "AUTHORIZED",
      import_status: "completed",
    };
    if (path === "/nostr/relays/check") {
      current = [{ ...relays[0], status: "connected", latency_ms: 42 }];
      return current;
    }
    return {};
  });
  const proof = vi.fn(async () => ({ password: "pw", code: "123456" }));
  render(<NostrSettings locale="de" token="t" securityProof={proof} reauthFields={null} onSyncApplied={onSyncApplied} />);
  return proof;
}

test("shows the nsec only after an authenticated reveal and hides it again", async () => {
  const proof = setup(true);
  fireEvent.click(await screen.findByText("Recovery und technische Identität"));
  expect(await screen.findByText("npub1abc…xyz")).toBeTruthy();
  expect(screen.queryByText("nsec1secret")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "nsec anzeigen" }));
  expect(await screen.findByText("nsec1secret")).toBeTruthy();
  expect(proof).toHaveBeenCalled();
  const call = mocks.api.mock.calls.find((c) => c[0] === "/nostr/identity/reveal")!;
  expect(JSON.parse(call[1].body)).toEqual({ password: "pw", code: "123456" });
  fireEvent.click(screen.getByRole("button", { name: "Ausblenden" }));
  expect(screen.queryByText("nsec1secret")).toBeNull();
});

test("explains unavailable sync without showing host-dependent actions", async () => {
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/nostr/status") return { ...status(true), host_available: false, sync: { ...status(true).sync, enabled: true } };
    if (path === "/nostr/relays") return [];
    throw new Error("unexpected_request");
  });
  render(<NostrSettings locale="de" token="t" securityProof={async () => ({})} reauthFields={null} onSyncApplied={() => {}} />);
  expect((await screen.findByRole("alert")).textContent).toContain("nicht vorhanden");
  expect(screen.queryByRole("button", { name: "Jetzt synchronisieren" })).toBeNull();
  expect(mocks.api.mock.calls.map(([path]) => path)).toEqual([
    "/nostr/status", "/nostr/relays", "/nostr/diagnostics", "/nostr/capabilities",
    "/nostr/sync/import/status",
  ]);
});

test("relay status check updates the displayed relay state", async () => {
  setup(false);
  fireEvent.click(await screen.findByText("Relays und Netzwerk"));
  expect(await screen.findByText(/Ungeprüft/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Status prüfen" }));
  await waitFor(() => expect(screen.getByText(/Online.*42 ms/)).toBeTruthy());
});

test("shows device status, version and lifecycle in one table", async () => {
  const proof = setup(true);
  expect(await screen.findByText("Verbundene Geräte")).toBeTruthy();
  expect(await screen.findByText(/Laptop/)).toBeTruthy();
  expect(await screen.findByText(/Zweiter Rechner/)).toBeTruthy();
  expect((screen.getByRole("checkbox", { name: "Testnachricht an Zweiter Rechner" }) as HTMLInputElement).checked).toBe(true);
  expect(screen.getAllByRole("button", { name: "Gerät entkoppeln und Freigabe widerrufen" })).toHaveLength(1);
  vi.spyOn(window, "prompt").mockReturnValue("Mein Laptop");
  fireEvent.click(screen.getByRole("button", { name: "Gerät umbenennen Laptop" }));
  await waitFor(() => {
    const request = mocks.api.mock.calls.find(([path]) => path === "/nostr/causal/devices/rename");
    expect(JSON.parse(request![1].body)).toEqual({
      password: "pw", code: "123456", label: "Mein Laptop",
      device_id: "a".repeat(64),
      device_epoch: "00000000-0000-4000-8000-000000000001",
    });
  });
  expect(proof).toHaveBeenCalledOnce();
});

test("separates causal fingerprint approval from Marmot pairing", async () => {
  const proof = setup(true);
  expect(await screen.findByText("Verbundene Geräte")).toBeTruthy();
  fireEvent.click(await screen.findByText("Manuelle Recovery-Freigabe (fortgeschritten)"));
  fireEvent.change(await screen.findByLabelText("Gerätename"), { target: { value: "Laptop" } });
  fireEvent.change(screen.getByLabelText("Öffentlicher Geräteschlüssel"), { target: { value: "a".repeat(64) } });
  fireEvent.change(screen.getByLabelText("Epoch"), { target: { value: "00000000-0000-4000-8000-000000000001" } });
  fireEvent.change(screen.getByLabelText("Unabhängig bestätigter Fingerabdruck"), { target: { value: "b".repeat(64) } });
  fireEvent.click(screen.getByRole("button", { name: "Gerät freigeben" }));
  await waitFor(() => {
    const request = mocks.api.mock.calls.find((call) => call[0] === "/nostr/causal/devices/approve");
    expect(JSON.parse(request![1].body)).toEqual({
      password: "pw", code: "123456", label: "Laptop", device_id: "a".repeat(64),
      device_epoch: "00000000-0000-4000-8000-000000000001", fingerprint: "b".repeat(64),
    });
  });
  expect(proof).toHaveBeenCalledOnce();
});

test("queues a custom test message and starts synchronization", async () => {
  const onSyncApplied = vi.fn();
  setup(true, true, onSyncApplied);
  const input = await screen.findByLabelText("Testnachricht");
  fireEvent.change(input, { target: { value: "Hallo Testgerät" } });
  fireEvent.click(screen.getByRole("button", { name: "Nachricht senden" }));
  await waitFor(() => {
    const request = mocks.api.mock.calls.find((call) =>
      call[0] === "/nostr/chat/messages" && call[1]?.method === "POST");
    expect(JSON.parse(request![1].body)).toEqual({ text: "Hallo Testgerät" });
    expect(mocks.api.mock.calls.some((call) => call[0] === "/nostr/sync/run")).toBe(true);
    expect(onSyncApplied).toHaveBeenCalledOnce();
  });
});

test("configures encrypted Nostr document size after fresh authentication", async () => {
  const proof = setup(true);
  fireEvent.click(await screen.findByText("Dokumente und Limit"));
  fireEvent.change(await screen.findByLabelText("Maximale Dateigröße (MiB)"), { target: { value: "8" } });
  fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
  await waitFor(() => {
    const request = mocks.api.mock.calls.find((call) => call[0] === "/nostr/documents/settings");
    expect(JSON.parse(request![1].body)).toEqual({
      password: "pw", code: "123456", enabled: true, max_mib: 8,
    });
  });
  expect(proof).toHaveBeenCalledOnce();
});

test("toggles detailed diagnostics without exposing secrets", async () => {
  let enabled = false;
  const proof = vi.fn(async () => ({ password: "pw", code: "123456" }));
  mocks.api.mockImplementation(async (path: string, options?: RequestInit) => {
    if (path === "/nostr/status") return status(true);
    if (path === "/nostr/relays") return [];
    if (path === "/nostr/capabilities") return { local: null, peers: [] };
    if (path === "/nostr/causal/devices") return { local: null, devices: [] };
    if (path === "/nostr/chat/messages") return [];
    if (path === "/nostr/sync/import/status") return null;
    if (path === "/nostr/diagnostics") return {
      enabled, path: "C:/Users/Test/AppData/Local/lifeledger/debug.jsonl", size: 128,
    };
    if (path === "/nostr/diagnostics/settings") {
      enabled = JSON.parse(String(options?.body)).enabled;
      return { enabled };
    }
    return {};
  });
  render(<NostrSettings
    locale="de" token="t" securityProof={proof}
    reauthFields={null} onSyncApplied={() => {}}
  />);
  fireEvent.click(await screen.findByText("Diagnoseprotokoll"));
  fireEvent.click(screen.getByRole("checkbox", {
    name: "Detailliertes Nostr-/Pairing-Diagnoseprotokoll aktivieren",
  }));
  await waitFor(() => expect(enabled).toBe(true));
  const request = mocks.api.mock.calls.find(
    ([path]) => path === "/nostr/diagnostics/settings",
  );
  expect(JSON.parse(request![1].body)).toEqual({
    password: "pw", code: "123456", enabled: true,
  });
});

test("pairing QR invitation uses short security code without nsec export", async () => {
  const onSyncApplied = vi.fn();
  setup(true, false, onSyncApplied);
  const original = mocks.api.getMockImplementation()!;
  const offer = {
    version: 1, nonce: "a".repeat(32), npub: "npub1other",
    verification_code: "A1B2C3",
    group_id_hex: null, device_id: "b".repeat(64),
    device_epoch: "00000000-0000-4000-8000-000000000002",
    fingerprint: "c".repeat(64), app_version: "0.1.2",
    protocol_min: 1, protocol_max: 1,
    created_at: "2026-12-12T18:00:00+00:00",
    expires_at: "2026-12-12T18:05:00+00:00",
    signature: "d".repeat(128),
  };
  mocks.api.mockImplementation(async (path: string, options?: RequestInit) => {
    if (path === "/nostr/pairing/invite") return { group_id_hex: "ab".repeat(16) };
    if (path === "/nostr/pairing/accept") return {
      group_id_hex: "ab".repeat(16), sync_enabled: true,
    };
    if (path === "/nostr/pairing/decline") return { declined: true };
    if (path === "/nostr/sync/enable") return { enabled: true };
    return original(path, options);
  });
  fireEvent.click(await screen.findByRole("button", { name: "Neues eigenes Gerät koppeln" }));
  fireEvent.click(await screen.findByRole("button", {
    name: /Ein weiteres Gerät zu diesem Sync hinzufügen/,
  }));
  fireEvent.change(await screen.findByLabelText("QR-Inhalt (manueller Fallback)"), {
    target: { value: JSON.stringify(offer) },
  });
  fireEvent.change(screen.getByLabelText("Sicherheitscode des QR-Geräts (6 Zeichen)"), {
    target: { value: "A1B2C3" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Gerät prüfen und einladen" }));
  await waitFor(() => {
    const request = mocks.api.mock.calls.find(([path]) => path === "/nostr/pairing/invite");
    expect(request).toBeTruthy();
    const body = JSON.parse(request![1].body);
    expect(body.offer).toEqual(offer);
    expect(body.approval).toBe("approved");
    expect(body.fingerprint).toBe(offer.fingerprint);
    expect(JSON.stringify(body)).not.toContain("nsec");
  });
  expect(onSyncApplied).not.toHaveBeenCalled();
});

test("confirms a one-off pairing retry when one relay lags", async () => {
  setup(true);
  const original = mocks.api.getMockImplementation()!;
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
  const offer = {
    version: 1, nonce: "a".repeat(32), npub: "npub1lagging",
    verification_code: "B2C3D4", group_id_hex: null,
    device_id: "e".repeat(64),
    device_epoch: "00000000-0000-4000-8000-000000000004",
    fingerprint: "f".repeat(64), app_version: "0.1.2",
    protocol_min: 1, protocol_max: 1,
    created_at: "2026-12-18T18:00:00+00:00",
    expires_at: "2026-12-18T18:10:00+00:00",
    signature: "1".repeat(128),
  };
  let attempts = 0;
  mocks.api.mockImplementation(async (path: string, options?: RequestInit) => {
    if (path === "/nostr/pairing/invite") {
      attempts += 1;
      if (attempts === 1) throw new Error(
        "pairing_invite_relay_undelivered",
      );
      return { group_id_hex: "ab".repeat(16) };
    }
    return original(path, options);
  });
  fireEvent.click(await screen.findByRole("button", {
    name: "Neues eigenes Gerät koppeln",
  }));
  fireEvent.click(await screen.findByRole("button", {
    name: /Ein weiteres Gerät zu diesem Sync hinzufügen/,
  }));
  fireEvent.change(await screen.findByLabelText("QR-Inhalt (manueller Fallback)"), {
    target: { value: JSON.stringify(offer) },
  });
  fireEvent.change(screen.getByLabelText(
    "Sicherheitscode des QR-Geräts (6 Zeichen)",
  ), { target: { value: "B2C3D4" } });
  fireEvent.click(screen.getByRole("button", {
    name: "Gerät prüfen und einladen",
  }));
  await waitFor(() => expect(attempts).toBe(2));
  expect(confirm).toHaveBeenCalled();
  const retry = mocks.api.mock.calls.filter(
    ([path]) => path === "/nostr/pairing/invite",
  )[1];
  expect(JSON.parse(retry[1].body).accept_undelivered).toBe(true);
  confirm.mockRestore();
});

test("requires the inviting device code before accepting an invitation", async () => {
  const pendingInvites = [{
    group_id_hex: "ab".repeat(16),
    welcomer_npub: "npub1inviter",
    welcomer_account_id_hex: "12".repeat(32),
    verification_code: "A1B2C3",
  }];
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/nostr/status") return status(true);
    if (path === "/nostr/pairing/invites") return { invites: pendingInvites };
    if (path === "/nostr/pairing/accept") {
      return { group_id_hex: pendingInvites[0].group_id_hex };
    }
    if (path === "/nostr/sync/run") return {
      applied: 0,
      management_applied: 1,
      authorization: "AUTHORIZED",
      import_status: "completed",
    };
    return {};
  });
  const proof = vi.fn(async () => ({ password: "pw", code: "123456" }));
  const initialImportCompleted = vi.fn(async () => {});
  const completed = vi.fn();
  render(<DevicePairing
    locale="de"
    token="t"
    securityProof={proof}
    reauthFields={null}
    onPaired={async () => {}}
    onInitialImportCompleted={initialImportCompleted}
    onCompleted={completed}
  />);
  fireEvent.click(await screen.findByRole("button", {
    name: /Dieses neue Gerät an einen bestehenden Sync koppeln/,
  }));
  fireEvent.click(screen.getByRole("button", {
    name: "2. Einladung bestätigen",
  }));
  fireEvent.change(await screen.findByLabelText(
    "Sicherheitscode des einladenden Geräts (6 Zeichen)",
  ), { target: { value: "A1B2C3" } });
  fireEvent.click(screen.getByRole("button", { name: "Einladung annehmen" }));
  await waitFor(() => {
    const request = mocks.api.mock.calls.find(
      ([path]) => path === "/nostr/pairing/accept",
    );
    expect(request).toBeTruthy();
    expect(JSON.parse(request![1].body)).toMatchObject({
      verification_code: "A1B2C3",
      expected_welcomer: "npub1inviter",
    });
    expect(initialImportCompleted).toHaveBeenCalledOnce();
    expect(completed).toHaveBeenCalledOnce();
  });
});

test("revoking another device asks for confirmation and fresh proof", async () => {
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
  const proof = setup(true);
  fireEvent.click(await screen.findByRole("button", { name: "Gerät entkoppeln und Freigabe widerrufen" }));
  await waitFor(() => {
    const request = mocks.api.mock.calls.find((call) => call[0] === "/nostr/causal/devices/revoke");
    expect(JSON.parse(request![1].body)).toEqual({
      password: "pw", code: "123456",
      device_id: "b".repeat(64),
      device_epoch: "00000000-0000-4000-8000-000000000002",
    });
  });
  expect(proof).toHaveBeenCalled();
  confirm.mockRestore();
});

test("restores a revoked device from the connected device list", async () => {
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
  const proof = setup(true);
  const original = mocks.api.getMockImplementation()!;
  mocks.api.mockImplementation(async (path: string, options?: RequestInit) => {
    if (path === "/nostr/causal/devices") return {
      local: {
        device_id: "a".repeat(64),
        device_epoch: "00000000-0000-4000-8000-000000000001",
        fingerprint: "f".repeat(64),
      },
      devices: [{
        device_id: "b".repeat(64),
        device_epoch: "00000000-0000-4000-8000-000000000002",
        fingerprint: "e".repeat(64),
        label: "Zweiter Rechner",
        status: "revoked",
        created_at: "2026-01-01T00:00:00Z",
        approved_at: "2026-01-01T00:00:00Z",
        revoked_at: "2026-01-02T00:00:00Z",
        last_seen_at: "2026-01-02T00:00:00Z",
        capabilities: null,
      }],
    };
    return original(path, options);
  });
  fireEvent.click(await screen.findByRole("button", {
    name: "Entkoppeltes Gerät wieder freigeben",
  }));
  await waitFor(() => {
    const request = mocks.api.mock.calls.find(
      ([path]) => path === "/nostr/causal/devices/restore",
    );
    expect(request).toBeTruthy();
    expect(JSON.parse(request![1].body)).toMatchObject({
      password: "pw", code: "123456",
      device_id: "b".repeat(64),
      device_epoch: "00000000-0000-4000-8000-000000000002",
    });
  });
  expect(proof).toHaveBeenCalled();
  confirm.mockRestore();
});

test("does not offer restoration for a superseded local epoch", async () => {
  setup(true);
  const original = mocks.api.getMockImplementation()!;
  mocks.api.mockImplementation(async (path: string, options?: RequestInit) => {
    if (path === "/nostr/causal/devices") return {
      local: {
        device_id: "a".repeat(64),
        device_epoch: "00000000-0000-4000-8000-000000000001",
        fingerprint: "f".repeat(64),
      },
      devices: [{
        device_id: "c".repeat(64),
        device_epoch: "00000000-0000-4000-8000-000000000003",
        fingerprint: "e".repeat(64),
        label: "Alte lokale Geräte-Epoch",
        status: "revoked",
        superseded: true,
        created_at: "2026-01-01T00:00:00Z",
        approved_at: "2026-01-01T00:00:00Z",
        revoked_at: "2026-01-02T00:00:00Z",
        last_seen_at: "2026-01-02T00:00:00Z",
        capabilities: null,
      }],
    };
    return original(path, options);
  });
  expect(await screen.findByText("Alte lokale Epoche")).toBeTruthy();
  expect(screen.queryByRole("button", {
    name: "Entkoppeltes Gerät wieder freigeben",
  })).toBeNull();
});

test("creates a QR immediately after rotating a revoked pairing epoch", async () => {
  let offerAttempts = 0;
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/nostr/status") return {
      ...status(true),
      sync: { ...status(true).sync, enabled: true },
    };
    if (path === "/nostr/pairing/invites") return { invites: [] };
    if (path === "/nostr/pairing/rotate") return {
      device_id: "c".repeat(64),
      device_epoch: "00000000-0000-4000-8000-000000000003",
    };
    if (path === "/nostr/pairing/offer") {
      offerAttempts += 1;
      if (offerAttempts === 1) throw new Error("device_authorization_revoked");
      return {
        version: 1, nonce: "a".repeat(32), npub: "npub1rotated",
        verification_code: "ABC123", group_id_hex: null,
        device_id: "c".repeat(64),
        device_epoch: "00000000-0000-4000-8000-000000000003",
        fingerprint: "d".repeat(64), app_version: "0.1.2",
        protocol_min: 1, protocol_max: 1,
        created_at: "2026-12-18T10:00:00+00:00",
        expires_at: "2026-12-18T10:10:00+00:00",
        signature: "e".repeat(128),
      };
    }
    return {};
  });
  render(<DevicePairing
    locale="de"
    token="t"
    securityProof={async () => ({ password: "pw", code: "123456" })}
    reauthFields={null}
    onPaired={async () => {}}
  />);
  fireEvent.click(await screen.findByRole("button", {
    name: "Neue Geräte-Epoche erstellen und erneut koppeln",
  }));
  expect(screen.queryByRole("button", {
    name: "Pairing-QR erstellen",
  })).toBeNull();
  await waitFor(() => expect(offerAttempts).toBe(2));
  expect(screen.queryByText("device_authorization_revoked")).toBeNull();
  expect(screen.getAllByText("ABC123").length).toBeGreaterThan(0);
});

test("identity creation explains the key pair before requiring proof", async () => {
  const originalShowModal = HTMLDialogElement.prototype.showModal;
  const originalClose = HTMLDialogElement.prototype.close;
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute("open", ""); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute("open"); };
  try {
    const proof = setup(false);
    fireEvent.click(await screen.findByRole("button", { name: "Neues eigenes Gerät koppeln" }));
    const dialog = screen.getByRole("dialog", { name: "Eigenes Gerät koppeln" });
    fireEvent.click(within(dialog).getByRole("button", { name: /Dieses neue Gerät an einen bestehenden Sync koppeln/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Pairing-QR erstellen" }));
    await waitFor(() => expect(mocks.api).toHaveBeenCalledWith(
      "/nostr/pairing/offer", expect.any(Object), "t",
    ));
    expect(proof).not.toHaveBeenCalled();
    expect(within(dialog).getByText("Dieses Gerät dem anderen Gerät zeigen")).toBeTruthy();
    expect(within(dialog).queryByText("Eingegangene Einladung bestätigen")).toBeNull();
  } finally {
    cleanup();
    HTMLDialogElement.prototype.showModal = originalShowModal;
    HTMLDialogElement.prototype.close = originalClose;
  }
});

test("pairing scanner lets the user choose the front or rear camera", async () => {
  const originalShowModal = HTMLDialogElement.prototype.showModal;
  const originalClose = HTMLDialogElement.prototype.close;
  const originalPlay = HTMLMediaElement.prototype.play;
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute("open", ""); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute("open"); };
  HTMLMediaElement.prototype.play = vi.fn(async () => {});
  const getUserMedia = vi.fn(async () => ({
    getTracks: () => [{ stop: vi.fn() }],
  }));
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: {
      getUserMedia,
      enumerateDevices: vi.fn(async () => [
        { kind: "videoinput", deviceId: "rear-id", label: "Rear camera" },
        { kind: "videoinput", deviceId: "front-id", label: "Front camera" },
      ]),
    },
  });
  try {
    setup(true, true);
    fireEvent.click(await screen.findByRole("button", { name: "Neues eigenes Gerät koppeln" }));
    const dialog = screen.getByRole("dialog", { name: "Eigenes Gerät koppeln" });
    const camera = await within(dialog).findByRole("combobox", { name: "Kamera auswählen" });
    await within(dialog).findByRole("option", { name: "Front camera" });
    fireEvent.change(camera, { target: { value: "device:front-id" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Kamera öffnen" }));
    await waitFor(() => expect(getUserMedia).toHaveBeenCalledWith({
      video: { deviceId: { exact: "front-id" } }, audio: false,
    }));
  } finally {
    cleanup();
    HTMLDialogElement.prototype.showModal = originalShowModal;
    HTMLDialogElement.prototype.close = originalClose;
    HTMLMediaElement.prototype.play = originalPlay;
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true, value: undefined,
    });
  }
});
