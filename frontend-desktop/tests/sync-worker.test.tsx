// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { SyncWorker } from "../src/SyncWorker";

const mocks = vi.hoisted(() => ({ api: vi.fn() }));
vi.mock("../src/api", () => ({ api: mocks.api }));

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
  mocks.api.mockReset();
});

test("syncs without the settings view, retries errors and stops on unmount", async () => {
  vi.useFakeTimers();
  let attempts = 0;
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/nostr/status") return { host_available: true, sync: { enabled: true, rejected: 0 } };
    if (path === "/nostr/sync/run") {
      attempts++;
      if (attempts === 1) throw new Error("sync_publish_failed");
      return { applied: 1, rejected_total: 0 };
    }
    throw new Error("unexpected_request");
  });
  const refresh = vi.fn(async () => {});
  const confirmation = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
  const view = render(<SyncWorker token="session" locale="de" refresh={refresh} />);
  await act(async () => {});
  expect(screen.getByRole("alert").textContent).toContain("sync_publish_failed");
  await act(async () => { await vi.advanceTimersByTimeAsync(15_000); });
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.getByRole("status").textContent).toContain("Synchronisierte Änderungen");
  fireEvent.click(screen.getByRole("button", { name: "Ansicht aktualisieren" }));
  expect(refresh).not.toHaveBeenCalled();
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Ansicht aktualisieren" })); });
  expect(confirmation).toHaveBeenCalledTimes(2);
  expect(refresh).toHaveBeenCalledTimes(1);
  expect(screen.queryByRole("status")).toBeNull();
  view.unmount();
  await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
  expect(attempts).toBe(2);
});

test("reports an active-session revocation to the parent without a reload", async () => {
  const onAuthorizationFailure = vi.fn();
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/nostr/status") return { host_available: true, sync: { enabled: true, rejected: 0 } };
    throw new Error("device_authorization_revoked");
  });
  render(<SyncWorker
    token="session" locale="de" refresh={async () => {}}
    onAuthorizationFailure={onAuthorizationFailure}
  />);
  await act(async () => {});
  expect(onAuthorizationFailure).toHaveBeenCalledWith("device_authorization_revoked");
  expect(screen.getByRole("alert").textContent).toContain("device_authorization_revoked");
});

test("locks immediately when a successful sync run applies revocation", async () => {
  const onAuthorizationFailure = vi.fn();
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/nostr/status") return {
      host_available: true,
      sync: { enabled: true, rejected: 0, authorization: "AUTHORIZED" },
    };
    return {
      applied: 1,
      rejected_total: 0,
      authorization: "REVOKED",
      management_applied: 1,
    };
  });
  render(<SyncWorker
    token="session" locale="de" refresh={async () => {}}
    onAuthorizationFailure={onAuthorizationFailure}
  />);
  await act(async () => {});
  expect(onAuthorizationFailure).toHaveBeenCalledWith(
    "device_authorization_revoked",
  );
  expect(screen.getByRole("alert").textContent).toContain(
    "device_authorization_revoked",
  );
});

test("does not overlap sync runs and ignores results after logout", async () => {
  vi.useFakeTimers();
  let complete: ((result: object) => void) | undefined;
  mocks.api.mockImplementation((path: string) => path === "/nostr/status"
    ? Promise.resolve({ host_available: true, sync: { enabled: true, rejected: 0 } })
    : new Promise((resolve) => { complete = resolve; }));
  const view = render(<SyncWorker token="session" locale="de" refresh={async () => {}} />);
  await act(async () => {});
  await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
  expect(mocks.api.mock.calls.filter(([path]) => path === "/nostr/sync/run")).toHaveLength(1);
  view.unmount();
  await act(async () => { complete?.({ applied: 1, rejected_total: 0 }); });
  await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
  expect(mocks.api).toHaveBeenCalledTimes(2);
});

test("starts after sync is enabled and reports rejected events", async () => {
  vi.useFakeTimers();
  let enabled = false;
  mocks.api.mockImplementation(async (path: string) => {
    if (path === "/nostr/status") return { host_available: true, sync: { enabled, rejected: 0 } };
    if (path === "/nostr/sync/rejections") return [{
      group_id: "ab".repeat(16), insert_order: 7,
      recorded_at: "2026-12-13T00:00:00+00:00",
      reason: "chat_device_not_approved",
      event_kind: "lifeledger.test-chat.v2",
      event_id: "event-1",
    }];
    return { applied: 0, rejected_total: 1 };
  });
  render(<SyncWorker token="session" locale="de" refresh={async () => {}} />);
  await act(async () => {});
  expect(mocks.api.mock.calls.filter(([path]) => path === "/nostr/sync/run")).toHaveLength(0);
  enabled = true;
  await act(async () => { await vi.advanceTimersByTimeAsync(15_000); });
  const summary = screen.getByText(/Abgelehnte Synchronisationsereignisse: 1/);
  const details = summary.closest("details")!;
  details.open = true;
  await act(async () => { fireEvent(details, new Event("toggle")); });
  expect(screen.getByText("chat_device_not_approved")).toBeTruthy();
  expect(screen.getByText("lifeledger.test-chat.v2")).toBeTruthy();
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Alte Syncfehler löschen" }));
  });
  expect(mocks.api).toHaveBeenCalledWith(
    "/nostr/sync/rejections", { method: "DELETE" }, "session",
  );
});

test("keeps the refresh notice when newer changes arrive during refresh", async () => {
  vi.useFakeTimers();
  vi.spyOn(window, "confirm").mockReturnValue(true);
  let finishRefresh: (() => void) | undefined;
  const refresh = () => new Promise<void>((resolve) => { finishRefresh = resolve; });
  mocks.api.mockImplementation(async (path: string) => path === "/nostr/status"
    ? { host_available: true, sync: { enabled: false, rejected: 0 } }
    : { applied: 0, rejected_total: 0 });
  const view = render(<SyncWorker token="session" locale="de" refresh={refresh} manualChanges={1} />);
  await act(async () => {});
  fireEvent.click(screen.getByRole("button", { name: "Ansicht aktualisieren" }));
  view.rerender(<SyncWorker token="session" locale="de" refresh={refresh} manualChanges={2} />);
  await act(async () => { finishRefresh?.(); });
  expect(screen.getByRole("status").textContent).toContain("Synchronisierte Änderungen");
});

test("does not run previously enabled sync without the Marmot host", async () => {
  mocks.api.mockResolvedValue({ host_available: false, sync: { enabled: true, rejected: 0 } });
  render(<SyncWorker token="session" locale="de" refresh={async () => {}} />);
  await act(async () => {});
  expect(screen.getByRole("alert").textContent).toContain("marmot_host_unavailable");
  expect(mocks.api.mock.calls.map(([path]) => path)).toEqual(["/nostr/status"]);
});
