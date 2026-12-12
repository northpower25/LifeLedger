import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import type { Locale } from "./i18n";

type SyncStatus = { host_available: boolean; sync: { enabled: boolean; rejected: number } };
type SyncResult = { applied: number; rejected_total: number };

export function SyncWorker({ token, locale, refresh, manualChanges = 0, onAuthorizationFailure }: {
  token: string;
  locale: Locale;
  refresh: () => Promise<void>;
  manualChanges?: number;
  onAuthorizationFailure?: (code: string) => void;
}) {
  const [error, setError] = useState("");
  const [rejected, setRejected] = useState(0);
  const [changes, setChanges] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const refreshRef = useRef(refresh);
  const changesVersion = useRef(0);
  refreshRef.current = refresh;

  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    setError("");
    setChanges(false);
    setRejected(0);

    async function run() {
      try {
        const status = await api<SyncStatus>("/nostr/status", {}, token);
        if (!active) return;
        setRejected(status.sync.rejected);
        if (status.sync.enabled && !status.host_available) {
          setError("marmot_host_unavailable");
        } else if (status.sync.enabled) {
          const result = await api<SyncResult>("/nostr/sync/run", { method: "POST" }, token);
          if (!active) return;
          if (result.applied > 0) {
            changesVersion.current++;
            setChanges(true);
          }
          setRejected(result.rejected_total);
          setError("");
        } else {
          setError("");
        }
      } catch (cause) {
        if (active && (!(cause instanceof Error) || cause.message !== "sync_in_progress")) {
          setError(cause instanceof Error ? cause.message : "sync_failed");
          if (cause instanceof Error && cause.message === "device_authorization_revoked") {
            onAuthorizationFailure?.(cause.message);
          }
        }
      } finally {
        if (active) timer = setTimeout(() => void run(), 15_000);
      }
    }

    void run();
    return () => {
      active = false;
      if (timer !== undefined) clearTimeout(timer);
    };
  }, [token, onAuthorizationFailure]);

  useEffect(() => {
    if (manualChanges > 0) {
      changesVersion.current++;
      setChanges(true);
    }
  }, [manualChanges, token]);

  async function refreshView() {
    const warning = locale === "de"
      ? "Die Ansicht wird neu geladen. Nicht gespeicherte Änderungen gehen verloren. Fortfahren?"
      : "Reloading the view discards unsaved changes. Continue?";
    if (!window.confirm(warning)) return;
    setRefreshing(true);
    const version = changesVersion.current;
    try {
      await refreshRef.current();
      if (changesVersion.current === version) setChanges(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "sync_refresh_failed");
    } finally {
      setRefreshing(false);
    }
  }

  return (
    <>
      {error && <p className="error" role="alert">
        {locale === "de" ? "Synchronisation fehlgeschlagen" : "Synchronization failed"}: {error}
      </p>}
      {rejected > 0 && <p className="error" role="alert">
        {locale === "de"
          ? `Abgelehnte Synchronisationsereignisse: ${rejected}. Diese Daten wurden nicht übernommen.`
          : `Rejected synchronization events: ${rejected}. These data were not applied.`}
      </p>}
      {changes && <p className="warning" role="status">
        {locale === "de" ? "Synchronisierte Änderungen sind verfügbar. " : "Synchronized changes are available. "}
        <button type="button" disabled={refreshing} onClick={() => void refreshView()}>
          {locale === "de" ? "Ansicht aktualisieren" : "Refresh view"}
        </button>
      </p>}
    </>
  );
}
