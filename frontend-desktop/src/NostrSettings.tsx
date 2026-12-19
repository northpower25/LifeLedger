import { ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import { CausalDevices } from "./CausalDevices";
import { DevicePairing } from "./DevicePairing";
import type { Locale } from "./i18n";

type Relay = { url: string; builtin: boolean; status: string | null; latency_ms: number | null; error: string | null; last_checked: string | null };
type Status = {
  host_available: boolean;
  identity_configured: boolean;
  npub_hint: string | null;
  sync: {
    enabled: boolean; mode: string | null; group_id: string | null; group_ready: boolean;
    pending_outbound: number; conflicts: number; rejected: number; last_run: string | null;
    last_error: string | null; authorization: string;
    import_status: string | null; import_manifest_id: string | null;
  };
  documents?: { enabled: boolean; max_mib: number; pending: number; last_error: string | null };
};
type CapabilityDevice = {
  device_id: string; device_epoch: string; label: string; status: string;
  app_version: string | null; compatibility: "compatible" | "warning" | "incompatible";
};
type Capabilities = { local: CapabilityDevice | null; peers: CapabilityDevice[] };
type Conflict = {
  conflict_id: string; patient_id: string;
  differences: { field: string; local: unknown; incoming: unknown }[];
};
type ChatMessage = {
  event_id: string; direction: "sent" | "received"; text: string;
  created_at: string; sent_at: string | null; recipient_device_ids?: string[];
};
type ImportStatus = {
  manifest_id: string | null; status: string;
  direction: "inbound" | "outbound" | null; request_status: string | null;
  manifest: {
    patient_event_count: number; patient_total_bytes: number;
    document_count: number; document_total_bytes: number;
  } | null;
};

function Modal({ title, onClose, children }: {
  title: string; onClose: () => void; children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = ref.current;
    if (element && !element.open) {
      if (typeof element.showModal === "function") element.showModal();
      else element.setAttribute("open", "");
    }
    return () => {
      if (element?.open && typeof element.close === "function") element.close();
      else element?.removeAttribute("open");
    };
  }, []);
  return <dialog ref={ref} className="wizard-dialog pairing-dialog" aria-label={title} onCancel={(event) => {
    event.preventDefault();
    onClose();
  }}>
    <header className="dialog-header">
      <div><p className="eyebrow">LifeLedger Sync</p><h2>{title}</h2></div>
      <button type="button" className="icon-button" aria-label="Schließen" title="Schließen" onClick={onClose}>×</button>
    </header>
    <div className="dialog-body">{children}</div>
  </dialog>;
}

export function NostrSettings({
  locale, token, securityProof, reauthFields, onSyncApplied,
  onInitialImportCompleted,
}: {
  locale: Locale;
  token: string;
  securityProof: () => Promise<Record<string, unknown>>;
  reauthFields: ReactNode;
  onSyncApplied: () => void;
  onInitialImportCompleted?: () => Promise<void>;
}) {
  const de = locale === "de";
  const [status, setStatus] = useState<Status | null>(null);
  const [relays, setRelays] = useState<Relay[]>([]);
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [importStatus, setImportStatus] = useState<ImportStatus | null>(null);
  const [conflicts, setConflicts] = useState<Conflict[] | null>(null);
  const [chat, setChat] = useState<ChatMessage[]>([]);
  const [chatText, setChatText] = useState("");
  const [recipientDeviceIds, setRecipientDeviceIds] = useState<string[] | null>(null);
  const [importSourceId, setImportSourceId] = useState("");
  const [newRelay, setNewRelay] = useState("");
  const [documentMaxMib, setDocumentMaxMib] = useState(4);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [pairingOpen, setPairingOpen] = useState(false);
  const [revealed, setRevealed] = useState<{ npub: string; nsec: string } | null>(null);
  const [exported, setExported] = useState("");
  const [transferPassphrase, setTransferPassphrase] = useState("");
  const [importText, setImportText] = useState("");
  const [diagnostics, setDiagnostics] = useState<{
    enabled: boolean; path: string; size: number;
  } | null>(null);

  const refresh = useCallback(async () => {
    try {
      const current = await api<Status>("/nostr/status", {}, token);
      const relayList = await api<Relay[]>("/nostr/relays", {}, token);
      setStatus(current);
      setRelays(relayList);
      const diagnostic = await api<{
        enabled?: boolean; path?: string; size?: number;
      }>("/nostr/diagnostics", {}, token).catch(() => null);
      if (
        diagnostic &&
        typeof diagnostic.enabled === "boolean"
        && typeof diagnostic.path === "string"
        && typeof diagnostic.size === "number"
      ) {
        setDiagnostics({
          enabled: diagnostic.enabled,
          path: diagnostic.path,
          size: diagnostic.size,
        });
      }
      setDocumentMaxMib(current.documents?.max_mib ?? 4);
      const peer = await api<Capabilities>("/nostr/capabilities", {}, token).catch(() => null);
      setCapabilities(peer);
      if (current.sync.enabled) {
        setImportStatus(await api<ImportStatus>("/nostr/sync/import/status", {}, token).catch(() => null));
      } else {
        setImportStatus(null);
      }
    } catch (cause) {
      setMessage(String((cause as Error).message));
    }
  }, [token]);

  useEffect(() => { void refresh(); }, [refresh]);
  useEffect(() => {
    const timer = window.setInterval(() => void refresh(), 15_000);
    return () => window.clearInterval(timer);
  }, [refresh]);
  useEffect(() => () => { setRevealed(null); setExported(""); }, []);

  const post = <T,>(path: string, body: Record<string, unknown> = {}) =>
    api<T>(`/nostr${path}`, { method: "POST", body: JSON.stringify(body) }, token);
  const withProof = async (extra: Record<string, unknown> = {}) => ({ ...(await securityProof()), ...extra });

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setMessage("");
    try {
      await action();
      await refresh();
    } catch (cause) {
      setMessage(String((cause as Error).message));
    } finally {
      setBusy(false);
    }
  }

  const refreshChat = useCallback(async () => {
    setChat(await api<ChatMessage[]>("/nostr/chat/messages", {}, token));
  }, [token]);
  useEffect(() => {
    if (!status?.host_available || !status.sync.enabled) return;
    void refreshChat().catch(() => undefined);
    const timer = window.setInterval(() => void refreshChat().catch(() => undefined), 15000);
    return () => window.clearInterval(timer);
  }, [refreshChat, status?.host_available, status?.sync.enabled]);

  const syncNow = async () => {
    const result = await post<{ applied: number; rejected: number }>("/sync/run");
    if (result.applied > 0) onSyncApplied();
    if (result.rejected > 0) setMessage(de ? "Es wurden abgelehnte Synchronisationsereignisse erkannt." : "Rejected synchronization events were detected.");
  };

  const fieldLabels: Record<string, string> = de
    ? { current_name: "Name", previous_names: "Frühere Namen", birth_date: "Geburtsdatum", gender: "Geschlecht", telecom: "Kontaktdaten", addresses: "Adresse" }
    : { current_name: "Name", previous_names: "Previous names", birth_date: "Date of birth", gender: "Gender", telecom: "Contact details", addresses: "Address" };

  if (!status) {
    return <section className="sync-panel"><p>{de ? "Synchronisationsstatus wird geladen …" : "Loading synchronization status …"}</p>{message && <p className="error">{message}</p>}</section>;
  }
  if (!status.host_available) {
    return <section className="sync-panel warning" role="alert">
      <h2>{de ? "Synchronisation nicht verfügbar" : "Synchronization unavailable"}</h2>
      <p>{de ? "Die verschlüsselte Nostr-Laufzeit ist in dieser Installation nicht vorhanden." : "The encrypted Nostr runtime is missing from this installation."}</p>
    </section>;
  }

  const activeDevices = capabilities?.peers.filter((peer) => peer.status === "approved") ?? [];
  const hasWarning = capabilities?.peers.some((peer) =>
    peer.app_version && peer.compatibility !== "compatible"
  ) ?? false;

  return <div className="nostr-settings">
    <div className="sync-hero">
      <div>
        <p className="eyebrow">{de ? "Eigene Geräte" : "Own devices"}</p>
        <h2>{status.sync.enabled
          ? (de ? "Synchronisation aktiv" : "Synchronization active")
          : (de ? "Dieses Gerät ist noch nicht gekoppelt" : "This device is not paired yet")}</h2>
        <p>{de
          ? "Kopplung, Dokumente und Synchronisation gehören zu einem Ablauf. Recovery- und Diagnosefunktionen sind getrennt eingeklappt."
          : "Pairing, documents and synchronization form one workflow. Recovery and diagnostics remain collapsed."}</p>
      </div>
      <button type="button" onClick={() => setPairingOpen(true)}>
        {de ? "Neues eigenes Gerät koppeln" : "Pair new own device"}
      </button>
    </div>

    {message && <p className="error" role="alert">{message}</p>}
    {busy && <p role="status">{de ? "Bitte warten …" : "Please wait …"}</p>}
    {status.sync.authorization === "REVOKED" && <p className="error" role="alert">
      {de ? "Dieses Gerät wurde entkoppelt. Neue Synchronisation ist gesperrt." : "This device was revoked. New synchronization is blocked."}
    </p>}
    {hasWarning && <section className="compatibility-banner">
      <strong>{de ? "Versionshinweis" : "Version notice"}</strong>
      {capabilities?.peers.filter((peer) => peer.app_version && peer.compatibility !== "compatible").map((peer) => <p key={peer.device_id}>
        {peer.label}: {peer.app_version ?? (de ? "Version unbekannt" : "unknown version")} · {peer.compatibility === "incompatible"
          ? (de ? "Update erforderlich; Synchronisation gesperrt" : "update required; synchronization blocked")
          : (de ? "kompatibel, Update empfohlen" : "compatible, update recommended")}
      </p>)}
    </section>}

    <section className="sync-summary" aria-label={de ? "Synchronisationsstatus" : "Synchronization status"}>
      <div><span>{de ? "Ausstehend" : "Pending"}</span><strong>{status.sync.pending_outbound}</strong></div>
      <div><span>{de ? "Konflikte" : "Conflicts"}</span><strong>{status.sync.conflicts}</strong></div>
      <div><span>{de ? "Abgelehnt" : "Rejected"}</span><strong>{status.sync.rejected}</strong></div>
      <div><span>{de ? "Letzter Lauf" : "Last run"}</span><strong>{status.sync.last_run ? new Date(status.sync.last_run).toLocaleString(locale) : "–"}</strong></div>
      <button type="button" disabled={busy || !status.sync.enabled} onClick={() => void run(syncNow)}>
        {de ? "Jetzt synchronisieren" : "Synchronize now"}
      </button>
    </section>

    <CausalDevices
      locale={locale}
      token={token}
      securityProof={securityProof}
      recipientDeviceIds={recipientDeviceIds}
      onRecipientChange={(deviceId, selected) => {
        const current = recipientDeviceIds ?? activeDevices.map((device) => device.device_id);
        setRecipientDeviceIds(selected
          ? Array.from(new Set([...current, deviceId]))
          : current.filter((id) => id !== deviceId));
      }}
    />

    {status.sync.import_status === "confirmation_required" && status.sync.import_manifest_id && (
      <section className="card import-card">
        <h3>{de ? "Datenübernahme bestätigen" : "Confirm data import"}</h3>
        <p>{de
          ? "Wähle einmal, ob der vor der Kopplung vorhandene Bestand übertragen wird oder nur neue Änderungen ab jetzt."
          : "Choose once whether existing data is transferred or only new changes from now on."}</p>
        {importStatus?.manifest && <div className="import-metrics">
          <span>{importStatus.manifest.patient_event_count} {de ? "Patientenereignisse" : "patient events"}</span>
          <span>{importStatus.manifest.document_count} {de ? "Dokumente" : "documents"}</span>
          <span>{((importStatus.manifest.patient_total_bytes + importStatus.manifest.document_total_bytes) / 1024 / 1024).toFixed(1)} MiB</span>
        </div>}
        <div className="button-row">
          <button type="button" disabled={busy} onClick={() => void run(async () => {
            await post("/sync/import/confirm", await withProof({ manifest_id: status.sync.import_manifest_id, mode: "FULL" }));
          })}>{de ? "Vollständigen Bestand übernehmen" : "Import complete existing data"}</button>
          <button type="button" className="secondary" disabled={busy} onClick={() => void run(async () => {
            await post("/sync/import/confirm", await withProof({ manifest_id: status.sync.import_manifest_id, mode: "NEW_ONLY" }));
          })}>{de ? "Nur neue Daten" : "New data only"}</button>
        </div>
      </section>
    )}

    {status.sync.mode === "join"
      && activeDevices.length > 0 && (
      <section className="card import-card">
        <h3>{de ? "Bestand erneut anfordern" : "Request complete inventory again"}</h3>
        <p>{de
          ? "Sendet eine signierte Anfrage an das verbundene Quellgerät. Dort muss die Übertragung aller vorhandenen Patienten, Medikamente, Versicherungen und Dokumente bestätigt werden."
          : "Sends a signed request to the connected source device. That device must approve transfer of all existing patients, medications, coverage records and documents."}</p>
        {activeDevices.length > 1 && <label>{de ? "Quellgerät" : "Source device"}
          <select value={importSourceId || activeDevices[0].device_id}
            onChange={(event) => setImportSourceId(event.target.value)}>
            {activeDevices.map((device) => <option key={`${device.device_id}:${device.device_epoch}`}
              value={device.device_id}>{device.label}</option>)}
          </select>
        </label>}
        <button type="button" disabled={busy} onClick={() => void run(async () => {
          const source = activeDevices.find(
            (device) => device.device_id === (importSourceId || activeDevices[0].device_id)
          ) ?? activeDevices[0];
          await post("/sync/import/request", await withProof({
            manifest_id: importStatus?.direction === "inbound" && importStatus.manifest_id
              ? importStatus.manifest_id : crypto.randomUUID(),
            source_device_id: source.device_id,
            source_device_epoch: source.device_epoch,
          }));
          await syncNow();
        })}>{de ? "Vollständigen Bestand anfordern" : "Request complete inventory"}</button>
      </section>
    )}

    {status.sync.mode === "create"
      && importStatus?.manifest_id
      && importStatus.direction === "outbound"
      && importStatus.request_status === "request_pending" && (
      <section className="card import-card">
        <h3>{de ? "Bestandsübertragung angefordert" : "Inventory transfer requested"}</h3>
        <p>{de
          ? "Ein verbundenes eigenes Gerät fordert den vollständigen aktuellen Bestand an. Mit der Freigabe werden Patientendaten, Medikamente, Versicherungen und Dokumente erneut zielgerichtet an dieses Gerät übertragen."
          : "A connected own device requests the complete current inventory. Approval requeues patient data, medications, coverage records and documents specifically for that device."}</p>
        <button type="button" disabled={busy} onClick={() => void run(async () => {
          await post("/sync/import/approve", await withProof({
            manifest_id: importStatus.manifest_id,
          }));
          await syncNow();
        })}>{de ? "Übertragung freigeben" : "Approve transfer"}</button>
      </section>
    )}

    {status.sync.mode === "join" && importStatus?.request_status === "request_sent" && (
      <p className="muted-note">{de
        ? "Bestandsanfrage gesendet. Freigabe auf dem Quellgerät abwarten."
        : "Inventory request sent. Await approval on the source device."}</p>
    )}

    <details className="settings-group">
      <summary><span>{de ? "Dokumente und Limit" : "Documents and limit"}</span></summary>
      <p>{de ? "Neue Dokumente werden automatisch übertragen. Historische Dokumente folgen der gewählten vollständigen Datenübernahme." : "New documents are transferred automatically. Historical documents follow the selected full import."}</p>
      <div className="inline-form">
        <label>{de ? "Maximale Dateigröße (MiB)" : "Maximum file size (MiB)"}
          <input type="number" min={1} max={16} value={documentMaxMib} onChange={(event) => setDocumentMaxMib(Number(event.target.value))} />
        </label>
        <button type="button" disabled={busy} onClick={() => void run(async () => {
          await post("/documents/settings", await withProof({ enabled: true, max_mib: documentMaxMib }));
        })}>{de ? "Speichern" : "Save"}</button>
      </div>
      {status.documents?.last_error && <p className="error">{status.documents.last_error}</p>}
    </details>

    <details className="settings-group">
      <summary><span>{de ? "Testnachricht" : "Test message"}</span></summary>
      <p>{de ? "Nur synthetische Testnachrichten. Nicht adressierte Geräte verwerfen die Nachricht." : "Synthetic test messages only. Non-recipient devices discard the message."}</p>
      {activeDevices.length > 0 && <p className="muted-note">{de
        ? "Empfänger werden direkt in der Gerätetabelle ausgewählt."
        : "Recipients are selected directly in the device table."}</p>}
      <ol className="chat-list">{chat.map((item) => <li key={item.event_id}>
        <small>{new Date(item.created_at).toLocaleString(locale)} · {item.direction === "received" ? (de ? "Empfangen" : "Received") : (item.sent_at ? (de ? "Gesendet" : "Sent") : (de ? "Ausstehend" : "Pending"))}</small>
        <p>{item.text}</p>
      </li>)}</ol>
      <label>{de ? "Testnachricht" : "Test message"}<textarea value={chatText} maxLength={4096} onChange={(event) => setChatText(event.target.value)} /></label>
      <button type="button" disabled={busy || !chatText.trim()} onClick={() => void run(async () => {
        await post("/chat/messages", {
          text: chatText,
          ...(recipientDeviceIds === null ? {} : { target_device_ids: recipientDeviceIds }),
        });
        setChatText("");
        await syncNow();
        await refreshChat();
      })}>{de ? "Nachricht senden" : "Send message"}</button>
    </details>

    {status.sync.conflicts > 0 && <details className="settings-group">
      <summary><span>{de ? "Synchronisationskonflikte" : "Synchronization conflicts"} ({status.sync.conflicts})</span></summary>
      <button type="button" onClick={() => void run(async () => {
        setConflicts(await api<Conflict[]>("/nostr/sync/conflicts", {}, token));
      })}>{de ? "Konflikte anzeigen" : "Show conflicts"}</button>
      {conflicts?.map((conflict) => <article className="conflict-card" key={conflict.conflict_id}>
        <strong>{conflict.patient_id}</strong>
        {conflict.differences.map((difference) => <p key={difference.field}>
          <b>{fieldLabels[difference.field] ?? difference.field}</b>:{" "}
          <code>{JSON.stringify(difference.incoming)}</code>
        </p>)}
      </article>)}
    </details>}

    <details className="settings-group">
      <summary><span>{de ? "Relays und Netzwerk" : "Relays and network"}</span></summary>
      <p>{de ? "Mehrere Relays sichern die Zustellung ab. Ein Online-Status ist kein Zustellnachweis." : "Multiple relays improve delivery. Online status is not proof of delivery."}</p>
      <div className="relay-list">{relays.map((relay) => <div className="relay-row" key={relay.url}>
        <code>{relay.url}</code>
        <span className={`status-badge ${relay.status === "connected" ? "status-approved" : "status-warning"}`}>
          {relay.status === "connected" ? `${de ? "Online" : "Online"}${relay.latency_ms != null ? ` · ${relay.latency_ms} ms` : ""}` : (relay.status === "offline" ? (de ? "Offline" : "Offline") : (de ? "Ungeprüft" : "Unchecked"))}
        </span>
        <button type="button" className="icon-button danger" title={de ? "Relay entfernen" : "Remove relay"} disabled={busy || relays.length <= 1} onClick={() => void run(async () => {
          setRelays(await post<Relay[]>("/relays/remove", await withProof({ url: relay.url })));
        })}>×</button>
      </div>)}</div>
      <div className="inline-form">
        <label>{de ? "Relay hinzufügen" : "Add relay"}<input placeholder="wss://…" value={newRelay} onChange={(event) => setNewRelay(event.target.value)} /></label>
        <button type="button" disabled={busy || !newRelay} onClick={() => void run(async () => {
          setRelays(await post<Relay[]>("/relays", await withProof({ url: newRelay })));
          setNewRelay("");
        })}>{de ? "Hinzufügen" : "Add"}</button>
        <button type="button" className="secondary" disabled={busy} onClick={() => void run(async () => {
          setRelays(await post<Relay[]>("/relays/check"));
        })}>{de ? "Status prüfen" : "Check status"}</button>
      </div>
    </details>

    <details className="settings-group recovery-details">
      <summary><span>{de ? "Recovery und technische Identität" : "Recovery and technical identity"}</span></summary>
      <p className="warning">{de
        ? "Dieser Bereich ist nur für Wiederherstellung bestehender Installationen. Die normale Gerätekopplung exportiert keinen nsec."
        : "This area is for recovery of existing installations only. Normal pairing does not export nsec."}</p>
      <p>npub: <code>{status.npub_hint ?? "–"}</code></p>
      {reauthFields}
      <div className="button-row">
        <button type="button" disabled={busy || !status.identity_configured} onClick={() => void run(async () => {
          setRevealed(await post("/identity/reveal", await withProof()));
        })}>{de ? "nsec anzeigen" : "Show nsec"}</button>
        {revealed && <button type="button" className="secondary" onClick={() => setRevealed(null)}>{de ? "Ausblenden" : "Hide"}</button>}
      </div>
      {revealed && <p><code>{revealed.nsec}</code></p>}
      <label>{de ? "Transfer-Passphrase" : "Transfer passphrase"}<input type="password" minLength={12} value={transferPassphrase} onChange={(event) => setTransferPassphrase(event.target.value)} /></label>
      <button type="button" disabled={busy || transferPassphrase.length < 12} onClick={() => void run(async () => {
        const result = await post<{ ncryptsec: string }>("/identity/export", await withProof({ export_passphrase: transferPassphrase }));
        setExported(result.ncryptsec);
      })}>{de ? "Verschlüsselten Recovery-Schlüssel exportieren" : "Export encrypted recovery key"}</button>
      {exported && <textarea readOnly aria-label="ncryptsec" value={exported} rows={3} />}
      <label>{de ? "Recovery-Import" : "Recovery import"}<textarea value={importText} rows={3} onChange={(event) => setImportText(event.target.value.trim())} /></label>
      <button type="button" disabled={busy || !importText || transferPassphrase.length < 12} onClick={() => void run(async () => {
        await post("/identity/import", await withProof({ ncryptsec: importText, export_passphrase: transferPassphrase }));
        setImportText("");
        setTransferPassphrase("");
      })}>{de ? "Recovery-Schlüssel importieren" : "Import recovery key"}</button>
    </details>

    <details className="settings-group">
      <summary>{de ? "Diagnoseprotokoll" : "Diagnostic log"}</summary>
      <p>{de
        ? "Das optionale JSONL-Protokoll enthält nur technische Zustände, Zeitpunkte, reduzierte IDs, Kommandonamen und Fehlercodes. Es enthält keine Passwörter, Schlüssel, QR-Inhalte, Patientendaten oder Dokumentinhalt."
        : "The optional JSONL log contains only technical states, timestamps, reduced IDs, command names and error codes. It never contains passwords, keys, QR contents, patient data or document contents."}</p>
      {diagnostics && <>
        <p><strong>{de ? "Status" : "Status"}:</strong>{" "}
          {diagnostics.enabled
            ? (de ? "Aktiv" : "Enabled")
            : (de ? "Deaktiviert" : "Disabled")}
          {" · "}{diagnostics.size.toLocaleString(locale)} B
        </p>
        <p><code>{diagnostics.path}</code></p>
        <label>
          <input type="checkbox" checked={diagnostics.enabled}
            disabled={busy}
            onChange={(event) => {
              const next = event.currentTarget.checked;
              void run(async () => {
                const proof = await securityProof();
                await post("/diagnostics/settings", {
                  ...proof, enabled: next,
                });
                setDiagnostics(await api(
                  "/nostr/diagnostics", {}, token,
                ));
              });
            }} />
          {de ? "Detailliertes Nostr-/Pairing-Diagnoseprotokoll aktivieren" : "Enable detailed Nostr/pairing diagnostics"}
        </label>
      </>}
    </details>

    {pairingOpen && <Modal title={de ? "Eigenes Gerät koppeln" : "Pair own device"} onClose={() => setPairingOpen(false)}>
      <DevicePairing
        locale={locale}
        token={token}
        securityProof={securityProof}
        reauthFields={reauthFields}
        onPaired={async () => {
          await refresh();
        }}
        onInitialImportCompleted={onInitialImportCompleted}
        onCompleted={() => setPairingOpen(false)}
      />
    </Modal>}
  </div>;
}
