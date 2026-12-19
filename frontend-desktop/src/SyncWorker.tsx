import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import type { Locale } from "./i18n";

type SyncStatus = {
  host_available: boolean;
  sync: { enabled: boolean; rejected: number; authorization?: string };
};
type SyncResult = {
  applied: number; rejected_total: number; authorization?: string;
};
type SyncRejection = {
  group_id: string; insert_order: number; recorded_at: string; reason: string;
  event_kind: string | null; event_id: string | null;
};

export function SyncWorker({ token, locale, refresh, manualChanges = 0, onAuthorizationFailure }: {
  token: string;
  locale: Locale;
  refresh: () => Promise<void>;
  manualChanges?: number;
  onAuthorizationFailure?: (code: string) => void;
}) {
  const [error, setError] = useState("");
  const [rejected, setRejected] = useState(0);
  const [rejectionDetails, setRejectionDetails] = useState<SyncRejection[] | null>(null);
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
        if (status.sync.authorization === "REVOKED") {
          onAuthorizationFailure?.("device_authorization_revoked");
          setError("device_authorization_revoked");
        } else if (status.sync.enabled && !status.host_available) {
          setError("marmot_host_unavailable");
        } else if (status.sync.enabled) {
          const result = await api<SyncResult>("/nostr/sync/run", { method: "POST" }, token);
          if (!active) return;
          if (result.applied > 0) {
            changesVersion.current++;
            setChanges(true);
          }
          setRejected(result.rejected_total);
          if (result.authorization === "REVOKED") {
            onAuthorizationFailure?.("device_authorization_revoked");
            setError("device_authorization_revoked");
            return;
          }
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

  async function loadRejectionDetails() {
    if (rejectionDetails !== null) return;
    try {
      setRejectionDetails(await api<SyncRejection[]>("/nostr/sync/rejections", {}, token));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "sync_rejection_details_failed");
    }
  }

  return (
    <>
      {error && <p className="error" role="alert">
        {locale === "de" ? "Synchronisation fehlgeschlagen" : "Synchronization failed"}: {error}
      </p>}
      {rejected > 0 && <details className="error sync-rejections" onToggle={(event) => {
        if (event.currentTarget.open) void loadRejectionDetails();
      }}>
        <summary>
          {locale === "de"
            ? `Abgelehnte Synchronisationsereignisse: ${rejected}. Details anzeigen`
            : `Rejected synchronization events: ${rejected}. Show details`}
        </summary>
        <p>{locale === "de"
          ? "Diese Ereignisse wurden nicht übernommen."
          : "These events were not applied."}</p>
        {rejectionDetails === null && <p>{locale === "de" ? "Details werden geladen …" : "Loading details …"}</p>}
        {rejectionDetails?.map((item) => <article key={`${item.group_id}:${item.insert_order}`}>
          <strong>{item.reason}</strong>
          <dl>
            <dt>{locale === "de" ? "Zeitpunkt" : "Time"}</dt>
            <dd>{new Date(item.recorded_at).toLocaleString(locale)}</dd>
            {item.event_kind && <>
              <dt>{locale === "de" ? "Ereignistyp" : "Event type"}</dt>
              <dd><code>{item.event_kind}</code></dd>
            </>}
            {item.event_id && <>
              <dt>{locale === "de" ? "Ereignis-ID" : "Event ID"}</dt>
              <dd><code>{item.event_id}</code></dd>
            </>}
            <dt>{locale === "de" ? "Nachrichtenposition" : "Message position"}</dt>
            <dd>{item.insert_order}</dd>
          </dl>
        </article>)}
        <button type="button" className="secondary" onClick={() => void (async () => {
          try {
            await api("/nostr/sync/rejections", { method: "DELETE" }, token);
            setRejected(0);
            setRejectionDetails([]);
          } catch (cause) {
            setError(cause instanceof Error ? cause.message : "sync_rejection_clear_failed");
          }
        })()}>{locale === "de" ? "Alte Syncfehler löschen" : "Clear old sync errors"}</button>
      </details>}
      {changes && <p className="warning" role="status">
        {locale === "de" ? "Synchronisierte Änderungen sind verfügbar. " : "Synchronized changes are available. "}
        <button type="button" disabled={refreshing} onClick={() => void refreshView()}>
          {locale === "de" ? "Ansicht aktualisieren" : "Refresh view"}
        </button>
      </p>}
    </>
  );
}
