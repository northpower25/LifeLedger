// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { NostrSettings } from "../src/NostrSettings";

const mocks = vi.hoisted(() => ({ api: vi.fn() }));
vi.mock("../src/api", () => ({ api: mocks.api }));
afterEach(() => { cleanup(); mocks.api.mockReset(); });

const status = (configured: boolean) => ({
  host_available: true, identity_configured: configured, npub_hint: configured ? "npub1abc…xyz" : null,
  sync: { enabled: false, mode: null, group_ready: false, pending_outbound: 0, conflicts: 0, last_run: null, last_error: null },
});

function setup(configured: boolean) {
  const relays = [{ url: "wss://relay.example", builtin: true, status: null, latency_ms: null, error: null, last_checked: null }];
  let current = relays;
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/nostr/status") return status(configured);
    if (path === "/nostr/relays") return current;
    if (path === "/nostr/devices/link") return { new_device: null, prompts: [] };
    if (path === "/nostr/identity/reveal") return { npub: "npub1full", nsec: "nsec1secret" };
    if (path === "/nostr/relays/check") {
      current = [{ ...relays[0], status: "online", latency_ms: 42 }];
      return current;
    }
    return {};
  });
  const proof = vi.fn(async () => ({ password: "pw", code: "123456" }));
  render(<NostrSettings locale="de" token="t" securityProof={proof} reauthFields={null} />);
  return proof;
}

test("shows the nsec only after an authenticated reveal and hides it again", async () => {
  const proof = setup(true);
  expect(await screen.findByText("npub1abc…xyz")).toBeTruthy();
  expect(screen.queryByText("nsec1secret")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "nsec/npub anzeigen" }));
  expect(await screen.findByText("nsec1secret")).toBeTruthy();
  expect(proof).toHaveBeenCalled();
  const call = mocks.api.mock.calls.find((c) => c[0] === "/nostr/identity/reveal")!;
  expect(JSON.parse(call[1].body)).toEqual({ password: "pw", code: "123456" });
  fireEvent.click(screen.getByRole("button", { name: "Ausblenden" }));
  expect(screen.queryByText("nsec1secret")).toBeNull();
});

test("relay status check updates the displayed relay state", async () => {
  setup(false);
  expect(await screen.findByText(/ungeprüft/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Status prüfen" }));
  await waitFor(() => expect(screen.getByText(/online \(42 ms\)/)).toBeTruthy());
});
