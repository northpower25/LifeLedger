import { ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import { CausalDevices } from "./CausalDevices";
import type { Locale } from "./i18n";

type Relay = { url: string; builtin: boolean; status: string | null; latency_ms: number | null; error: string | null; last_checked: string | null };
type Status = {
  host_available: boolean;
  identity_configured: boolean;
  npub_hint: string | null;
  sync: { enabled: boolean; mode: string | null; group_ready: boolean; pending_outbound: number; conflicts: number; rejected: number; last_run: string | null; last_error: string | null };
  documents?: { enabled: boolean; max_mib: number; pending: number; last_error: string | null };
};
type Emoji = { emoji: string; description: string };
type Prompt = { prompt_id: string; state: string; code?: Emoji[] };
type Link = { new_device?: { state: string; code?: Emoji[]; reason?: string } | null; prompts: Prompt[] };
type Device = { slot_id_hex: string; is_this_device: boolean; label: string; platform: string; removal_pending: boolean };
type Conflict = {
  conflict_id: string; patient_id: string; created_at: string;
  differences: { field: string; local: unknown; incoming: unknown }[];
};
type ChatMessage = {
  event_id: string; direction: "sent" | "received"; text: string;
  created_at: string; sent_at: string | null;
};

const strings = {
  de: {
    title: "NOSTR / Marmot (Testclient, nur synthetische Daten)",
    warning: "Halte deinen nsec geheim. Wer ihn besitzt, kann deine NOSTR-Identität verwenden. Ein gemeinsamer Schlüssel, der auf einem Gerät kompromittiert wird, betrifft alle Geräte; das Entfernen eines Geräts ersetzt keine Schlüsselrotation. Verwende ausschließlich synthetische Daten.",
    hostMissing: "Die Marmot-Laufzeit wurde nicht gefunden. Gerätefreigabe und Synchronisation sind in dieser Installation nicht verfügbar. Dokumentdateien werden nicht übertragen.",
    experimental: "Experimentell: Gerätetests verwenden eine getrennte Fingerabdruckfreigabe. Der Patienten-Sync nutzt den Kausalgraphen; Dokumentdateien können innerhalb des eingestellten Limits über NOSTR übertragen werden. Nur synthetische Daten verwenden.",
    documents: "Verschlüsselte Dokumentübertragung über NOSTR",
    documentsHint: "Dokumente werden zusätzlich AES-256-GCM-verschlüsselt und über Marmot übertragen. Relays können größere Nachrichten ablehnen. Der hier eingestellte Wert begrenzt die Originaldatei; 4 MiB ist der Standard, maximal sind 16 MiB.",
    enableDocuments: "Dokumenttransport aktivieren",
    documentLimit: "Maximale Originalgröße (MiB)",
    saveDocumentSettings: "Dokumenteinstellungen speichern",
    reauth: "Erzeugen, Anzeigen, Export, Import und Relay-Änderungen erfordern frische Authentifizierung inkl. aller aktivierten MFA-Faktoren (siehe Felder oben).",
    identity: "Identität",
    none: "Noch keine Identität eingerichtet.",
    create: "Neue Identität erzeugen",
    identityExplanation: "Die App erzeugt ein Schlüsselpaar: Der npub ist die öffentliche Adresse, der nsec der geheime Schlüssel zu dieser Identität. Bewahre den nsec sicher auf und teile ihn nicht. Zum Verbinden eines zweiten Geräts wird stattdessen ein passwortverschlüsselter Export verwendet.",
    close: "Schließen",
    reveal: "nsec/npub anzeigen",
    hide: "Ausblenden",
    exportTitle: "Auf anderen Rechner übertragen (NIP-49, passwortverschlüsselt)",
    exportPass: "Transfer-Passphrase (mind. 12 Zeichen)",
    export: "Verschlüsselten Schlüssel exportieren",
    importLabel: "ncryptsec1… einfügen",
    import: "Identität importieren",
    relays: "Relays",
    addRelay: "Relay hinzufügen (wss://…)",
    add: "Hinzufügen",
    remove: "Entfernen",
    check: "Status prüfen",
    never: "ungeprüft",
    online: "online",
    offline: "offline",
    link: "Gerätekopplung",
    linkHelp: "Neues Gerät: gleiche Identität importieren, dann Kopplung starten. Bestehendes Gerät: Anfrage freigeben. Beide Geräte müssen dieselben Emojis zeigen.",
    pairingDialog: "Gerätekopplung öffnen",
    start: "Kopplung starten (neues Gerät)",
    approve: "Freigeben",
    confirm: "Emojis stimmen überein",
    cancel: "Abbrechen",
    refresh: "Aktualisieren",
    devices: "Gekoppelte Geräte",
    noDevices: "Noch keine gekoppelten Geräte angezeigt.",
    thisDevice: "Dieses Gerät",
    deviceError: "Geräteliste konnte nicht geladen werden",
    removeDevice: "Kopplung widerrufen",
    removalPending: "Entfernung ausstehend",
    removalWarning: "Das Gerät aus dieser Kopplung und ihren Chats entfernen? Das kann verzögert erfolgen. Wer den gemeinsamen nsec kennt, behält die Identität; bei Kompromittierung ist eine Schlüsselrotation nötig.",
    leftoverChats: "Chats, aus denen das Gerät noch entfernt werden muss",
    sync: "Patientensynchronisation",
    syncCreate: "Sync aktivieren (erstes Gerät)",
    syncJoin: "Sync beitreten (gekoppeltes Gerät)",
    syncRun: "Jetzt synchronisieren",
    pending: "Ausstehend",
    conflicts: "Konflikte",
    rejected: "Abgelehnt",
    showConflicts: "Konfliktdetails laden",
    conflictHint: "Verglichen werden der aktuelle lokale Stand und die empfangene Version. Es wird nichts automatisch überschrieben.",
    localValue: "Aktuell auf diesem Gerät",
    incomingValue: "Empfangene Version",
    chat: "Test-Chat",
    chatHint: "Nur synthetische Testnachrichten. Alle Geräte dieser Kopplung können sie lesen.",
    chatInput: "Testnachricht",
    chatSend: "Nachricht senden",
    chatQueued: "Wartet auf Übertragung",
    chatSent: "Veröffentlicht",
    chatReceived: "Empfangen",
    lastRun: "Letzter Lauf",
    error: "Fehler",
    working: "Bitte warten …",
  },
  en: {
    title: "NOSTR / Marmot (test client, synthetic data only)",
    warning: "Keep your nsec private. Anyone who has it can act as your NOSTR identity. A shared key compromised on one device affects every device; removing one device does not replace the key. Use synthetic data only.",
    hostMissing: "The Marmot runtime was not found. Device approval and synchronization are unavailable in this installation. Document files are not transferred.",
    experimental: "Experimental: Device tests use a separate fingerprint approval. Patient sync uses the causal graph; document files can be transferred through NOSTR within the configured limit. Use synthetic data only.",
    documents: "Encrypted document transfer through NOSTR",
    documentsHint: "Documents receive an additional AES-256-GCM layer and are sent through Marmot. Relays can reject larger messages. This setting limits the source file; the default is 4 MiB and the maximum is 16 MiB.",
    enableDocuments: "Enable document transfer",
    documentLimit: "Maximum source size (MiB)",
    saveDocumentSettings: "Save document settings",
    reauth: "Creating, revealing, exporting, importing and relay changes require fresh authentication including all enabled MFA factors (see the fields above).",
    identity: "Identity",
    none: "No identity configured yet.",
    create: "Create new identity",
    identityExplanation: "The app creates a key pair: npub is the public address and nsec is the secret key for this identity. Keep the nsec safe and do not share it. Use a password-encrypted export to connect a second device.",
    close: "Close",
    reveal: "Show nsec/npub",
    hide: "Hide",
    exportTitle: "Transfer to another computer (NIP-49, password-encrypted)",
    exportPass: "Transfer passphrase (min. 12 characters)",
    export: "Export encrypted key",
    importLabel: "Paste ncryptsec1…",
    import: "Import identity",
    relays: "Relays",
    addRelay: "Add relay (wss://…)",
    add: "Add",
    remove: "Remove",
    check: "Check status",
    never: "unchecked",
    online: "online",
    offline: "offline",
    link: "Device pairing",
    linkHelp: "New device: import the same identity, then start pairing. Existing device: approve the request. Both devices must show the same emojis.",
    pairingDialog: "Open device pairing",
    start: "Start pairing (new device)",
    approve: "Approve",
    confirm: "Emojis match",
    cancel: "Cancel",
    refresh: "Refresh",
    devices: "Linked devices",
    noDevices: "No linked devices shown yet.",
    thisDevice: "This device",
    deviceError: "Could not load the device list",
    removeDevice: "Revoke pairing",
    removalPending: "Removal pending",
    removalWarning: "Remove this device from the pairing and its chats? Removal may be delayed. Anyone who knows the shared nsec retains the identity; rotate the key if compromised.",
    leftoverChats: "Chats from which the device still needs to be removed",
    sync: "Patient synchronization",
    syncCreate: "Enable sync (first device)",
    syncJoin: "Join sync (paired device)",
    syncRun: "Synchronize now",
    pending: "Pending",
    conflicts: "Conflicts",
    rejected: "Rejected",
    showConflicts: "Load conflict details",
    conflictHint: "The current local data is compared with the received version. Nothing is overwritten automatically.",
    localValue: "Current value on this device",
    incomingValue: "Received version",
    chat: "Test chat",
    chatHint: "Synthetic test messages only. All devices in this pairing can read them.",
    chatInput: "Test message",
    chatSend: "Send message",
    chatQueued: "Waiting to send",
    chatSent: "Published",
    chatReceived: "Received",
    lastRun: "Last run",
    error: "Error",
    working: "Please wait …",
  },
} as const;

function NostrDialog({ title, closeLabel, onClose, children }: {
  title: string; closeLabel: string; onClose: () => void; children: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current;
    if (element && !element.open) element.showModal();
    return () => { if (element?.open) element.close(); };
  }, []);
  return (
    <dialog ref={dialog} className="wizard-dialog" aria-label={title} onCancel={(event) => {
      event.preventDefault();
      onClose();
    }}>
      <header className="dialog-header">
        <h3>{title}</h3>
        <button type="button" onClick={onClose}>{closeLabel}</button>
      </header>
      <div className="dialog-body">{children}</div>
    </dialog>
  );
}

export function NostrSettings({ locale, token, securityProof, reauthFields, onSyncApplied }: {
  locale: Locale;
  token: string;
  securityProof: () => Promise<Record<string, unknown>>;
  reauthFields: ReactNode;
  onSyncApplied: () => void;
}) {
  const t = strings[locale === "de" ? "de" : "en"];
  const [status, setStatus] = useState<Status | null>(null);
  const [relays, setRelays] = useState<Relay[]>([]);
  const [link, setLink] = useState<Link | null>(null);
  const [devices, setDevices] = useState<Device[] | null>(null);
  const [deviceError, setDeviceError] = useState("");
  const [leftoverChats, setLeftoverChats] = useState(0);
  const [conflicts, setConflicts] = useState<Conflict[] | null>(null);
  const [chat, setChat] = useState<ChatMessage[]>([]);
  const [chatText, setChatText] = useState("");
  const [identityDialog, setIdentityDialog] = useState(false);
  const [pairingDialog, setPairingDialog] = useState(false);
  const [revealed, setRevealed] = useState<{ npub: string; nsec: string } | null>(null);
  const [exported, setExported] = useState("");
  const [transferPassphrase, setTransferPassphrase] = useState("");
  const [importText, setImportText] = useState("");
  const [newRelay, setNewRelay] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [documentEnabled, setDocumentEnabled] = useState(false);
  const [documentMaxMib, setDocumentMaxMib] = useState(4);

  const refresh = useCallback(async () => {
    try {
      const current = await api<Status>("/nostr/status", {}, token);
      const list = await api<Relay[]>("/nostr/relays", {}, token);
      setStatus(current ?? null);
      if (current?.documents) {
        setDocumentEnabled(current.documents.enabled);
        setDocumentMaxMib(current.documents.max_mib);
      }
      setRelays(Array.isArray(list) ? list : []);
    } catch (cause) {
      setMessage(String((cause as Error).message));
    }
  }, [token]);

  useEffect(() => { void refresh(); }, [refresh]);
  useEffect(() => () => { setRevealed(null); setExported(""); }, []);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setMessage("");
    try {
      await action();
    } catch (cause) {
      setMessage(String((cause as Error).message));
    } finally {
      setBusy(false);
    }
    await refresh();
  }

  const post = <T,>(path: string, body: Record<string, unknown> = {}) =>
    api<T>(`/nostr${path}`, { method: "POST", body: JSON.stringify(body) }, token);
  const syncNow = async () => {
    const result = await post<{ applied: number; rejected: number }>("/sync/run");
    if (result.applied > 0) onSyncApplied();
    if (result.rejected > 0) throw new Error("sync_rejected_events");
  };
  const withProof = async (extra: Record<string, unknown> = {}) => ({ ...(await securityProof()), ...extra });

  const pollLink = useCallback(async () => {
    try { setLink(await api<Link>("/nostr/devices/link", {}, token)); } catch { setLink(null); }
    try {
      const result = await api<{ devices: Device[]; leftover_chats: number }>("/nostr/devices", {}, token);
      setDevices(result.devices);
      setLeftoverChats(result.leftover_chats);
      setDeviceError("");
    } catch (cause) {
      setDevices(null);
      setDeviceError(String((cause as Error).message));
    }
  }, [token]);

  const refreshChat = useCallback(async () => {
    setChat(await api<ChatMessage[]>("/nostr/chat/messages", {}, token));
  }, [token]);

  useEffect(() => {
    if (!status?.host_available || !status.identity_configured) return;
    void pollLink();
    const timer = window.setInterval(() => void pollLink(), 4000);
    return () => window.clearInterval(timer);
  }, [status?.host_available, status?.identity_configured, pollLink]);

  useEffect(() => {
    if (!status?.host_available || !status.sync.enabled) return;
    void refreshChat().catch((cause) => setMessage(String((cause as Error).message)));
    const timer = window.setInterval(() => {
      void refresh().then(refreshChat)
        .catch((cause) => setMessage(String((cause as Error).message)));
    }, 15000);
    return () => window.clearInterval(timer);
  }, [status?.host_available, status?.sync.enabled, token, refresh, refreshChat]);

  const emojis = (code?: Emoji[]) => code && (
    <p className="emoji-code" aria-label="emoji-code" style={{ fontSize: "2rem" }}>{code.map((item) => item.emoji).join(" ")}</p>
  );
  const fieldLabels: Record<string, string> = locale === "de"
    ? { current_name: "Name", previous_names: "Frühere Namen", birth_date: "Geburtsdatum", gender: "Geschlecht", telecom: "Kontaktdaten", addresses: "Adresse" }
    : { current_name: "Name", previous_names: "Previous names", birth_date: "Date of birth", gender: "Gender", telecom: "Contact details", addresses: "Address" };

  if (!status) {
    return <>
      <p className="warning" role="note">{t.experimental}</p>
      <p className="warning" role="note">{t.warning}</p>
      {message && <p className="error" role="alert">{message}</p>}
    </>;
  }
  if (!status.host_available) {
    return <p className="warning" role="alert">{t.hostMissing}</p>;
  }

  return (
    <>
      <p className="warning" role="note">{t.experimental}</p>
      <p className="warning" role="note">{t.warning}</p>
      <p>{t.reauth}</p>
      {reauthFields}
      {message && <p className="error" role="alert">{message}</p>}
      {busy && <p>{t.working}</p>}

      <h3>{t.identity}</h3>
      {status?.identity_configured
        ? <p>npub: <code>{status.npub_hint}</code></p>
        : <p>{t.none}</p>}
      {!status?.identity_configured && (
        <button type="button" disabled={busy} onClick={() => setIdentityDialog(true)}>{t.create}</button>
      )}
      {identityDialog && (
        <NostrDialog title={t.create} closeLabel={t.close} onClose={() => setIdentityDialog(false)}>
          <p>{t.identityExplanation}</p>
          <p>{t.reauth}</p>
          {reauthFields}
          <button type="button" disabled={busy} onClick={() => void run(async () => {
            await post("/identity/create", await withProof());
            setIdentityDialog(false);
          })}>{t.create}</button>
          {message && <p className="error" role="alert">{message}</p>}
        </NostrDialog>
      )}
      {status?.identity_configured && (
        <>
          {revealed ? (
            <div role="group" aria-label="revealed-identity">
              <p>npub: <code>{revealed.npub}</code></p>
              <p>nsec: <code>{revealed.nsec}</code></p>
              <button type="button" onClick={() => setRevealed(null)}>{t.hide}</button>
            </div>
          ) : (
            <button type="button" disabled={busy} onClick={() => void run(async () => setRevealed(await post("/identity/reveal", await withProof())))}>{t.reveal}</button>
          )}
        </>
      )}
      <h4>{t.exportTitle}</h4>
      <label>{t.exportPass}<input type="password" autoComplete="off" value={transferPassphrase} minLength={12} onChange={(event) => setTransferPassphrase(event.target.value)} /></label>
      {status?.identity_configured && (
        <button type="button" disabled={busy || transferPassphrase.length < 12} onClick={() => void run(async () => {
          const result = await post<{ ncryptsec: string }>("/identity/export", await withProof({ export_passphrase: transferPassphrase }));
          setExported(result.ncryptsec);
        })}>{t.export}</button>
      )}
      {exported && (
        <>
          <textarea readOnly aria-label="ncryptsec" value={exported} rows={3} />
          <button type="button" onClick={() => setExported("")}>{t.hide}</button>
        </>
      )}
      {!status?.identity_configured && (
        <>
          <label>{t.importLabel}<textarea value={importText} rows={3} onChange={(event) => setImportText(event.target.value.trim())} /></label>
          <button type="button" disabled={busy || !importText || transferPassphrase.length < 12} onClick={() => void run(async () => {
            await post("/identity/import", await withProof({ ncryptsec: importText, export_passphrase: transferPassphrase }));
            setImportText("");
            setTransferPassphrase("");
          })}>{t.import}</button>
        </>
      )}

      <h3>{t.relays}</h3>
      <ul>
        {relays.map((relay) => (
          <li key={relay.url}>
            <code>{relay.url}</code>{" "}
            <span data-status={relay.status ?? "unknown"}>
              {relay.status === "connected" ? `✅ ${t.online}${relay.latency_ms != null ? ` (${relay.latency_ms} ms)` : ""}` : relay.status === "offline" ? `❌ ${t.offline}${relay.error ? `: ${relay.error}` : ""}` : `❔ ${t.never}`}
            </span>{" "}
            <button type="button" disabled={busy || relays.length <= 1} onClick={() => void run(async () => {
              setRelays(await post<Relay[]>("/relays/remove", await withProof({ url: relay.url })));
            })}>{t.remove}</button>
          </li>
        ))}
      </ul>
      <label>{t.addRelay}<input value={newRelay} onChange={(event) => setNewRelay(event.target.value)} /></label>
      <button type="button" disabled={busy || !newRelay} onClick={() => void run(async () => {
        setRelays(await post<Relay[]>("/relays", await withProof({ url: newRelay })));
        setNewRelay("");
      })}>{t.add}</button>
      <button type="button" disabled={busy} onClick={() => void run(async () => setRelays(await post<Relay[]>("/relays/check")))}>{t.check}</button>

      {status?.identity_configured && (
        <>
          <h3>{t.link}</h3>
          <h4>{t.devices}</h4>
          {deviceError && <p className="error" role="alert">{t.deviceError}: {deviceError}</p>}
          {devices && (devices.length ? (
            <ul>{devices.map((device) => (
              <li key={device.slot_id_hex}>
                {device.label || device.platform || device.slot_id_hex.slice(0, 12)}
                {device.is_this_device ? ` (${t.thisDevice})` : ""}
                {" · "}<code>{device.slot_id_hex.slice(0, 12)}</code>
                {device.removal_pending && ` · ${t.removalPending}`}
                {!device.is_this_device && !device.removal_pending && (
                  <button type="button" disabled={busy} onClick={() => {
                    if (window.confirm(t.removalWarning)) void run(async () => {
                      await post("/devices/remove", await withProof({ slot_id_hex: device.slot_id_hex }));
                      await pollLink();
                    });
                  }}>{t.removeDevice}</button>
                )}
              </li>
            ))}</ul>
          ) : <p>{t.noDevices}</p>)}
          <CausalDevices locale={locale} token={token} securityProof={securityProof} />
          <section>
            <h4>{t.documents}</h4>
            <p className="warning" role="note">{t.documentsHint}</p>
            {status.documents?.last_error && <p className="error" role="alert">{t.error}: {status.documents.last_error}</p>}
            <label><input type="checkbox" checked={documentEnabled} onChange={(event) => setDocumentEnabled(event.target.checked)} />{t.enableDocuments}</label>
            <label>{t.documentLimit}<input type="number" min={1} max={16} value={documentMaxMib} onChange={(event) => setDocumentMaxMib(Number(event.target.value))} /></label>
            <p>{status.documents?.pending ?? 0} {t.pending.toLowerCase()}</p>
            <button type="button" disabled={busy} onClick={() => void run(async () => {
              await post("/documents/settings", await withProof({ enabled: documentEnabled, max_mib: documentMaxMib }));
            })}>{t.saveDocumentSettings}</button>
          </section>
          {leftoverChats > 0 && <p className="warning">{t.leftoverChats}: {leftoverChats}</p>}
          <button type="button" onClick={() => setPairingDialog(true)}>
            {t.pairingDialog}{link?.prompts.length ? ` (${link.prompts.length})` : ""}
          </button>
          {pairingDialog && (
          <NostrDialog title={t.link} closeLabel={t.close} onClose={() => setPairingDialog(false)}>
          <p>{t.linkHelp}</p>
          <p>{t.reauth}</p>
          {reauthFields}
          {message && <p className="error" role="alert">{message}</p>}
          <button type="button" disabled={busy} onClick={() => void run(async () => { await post("/devices/link/start", await withProof()); await pollLink(); })}>{t.start}</button>
          <button type="button" onClick={() => void pollLink()}>{t.refresh}</button>
          {link?.new_device && (
            <div role="group" aria-label="new-device-link">
              <p>{link.new_device.state}{link.new_device.reason ? ` (${link.new_device.reason})` : ""}</p>
              {emojis(link.new_device.code)}
              {link.new_device.state === "comparing" && (
                <button type="button" onClick={() => void run(async () => { await post("/devices/link/confirm"); await pollLink(); })}>{t.confirm}</button>
              )}
            </div>
          )}
          {link?.prompts.map((prompt) => (
            <div role="group" aria-label="link-request" key={prompt.prompt_id}>
              <p>{prompt.state}</p>
              {emojis(prompt.code)}
              {prompt.state === "comparing" && (
                <>
                  <button type="button" disabled={busy} onClick={() => void run(async () => { await post("/devices/link/approve", await withProof({ prompt_id: prompt.prompt_id })); await pollLink(); })}>{t.approve}</button>
                  <button type="button" onClick={() => void run(async () => { await post("/devices/link/confirm"); await pollLink(); })}>{t.confirm}</button>
                </>
              )}
            </div>
          ))}
          {(link?.new_device || link?.prompts.length) ? (
            <button type="button" onClick={() => void run(async () => { await post("/devices/link/cancel"); await pollLink(); })}>{t.cancel}</button>
          ) : null}
          </NostrDialog>
          )}

          <h3>{t.sync}</h3>
          {!status.sync.enabled ? (
            <>
              <button type="button" disabled={busy} onClick={() => void run(async () => { await post("/sync/enable", { mode: "create" }); })}>{t.syncCreate}</button>
              <button type="button" disabled={busy} onClick={() => void run(async () => { await post("/sync/enable", { mode: "join" }); })}>{t.syncJoin}</button>
            </>
          ) : (
            <>
              <p>{t.pending}: {status.sync.pending_outbound} · {t.conflicts}: {status.sync.conflicts} · {t.rejected}: {status.sync.rejected} · {t.lastRun}: {status.sync.last_run ?? "–"}</p>
              {status.sync.last_error && <p className="error">{t.error}: {status.sync.last_error}</p>}
              <button type="button" disabled={busy} onClick={() => void run(async () => { await syncNow(); await refreshChat(); })}>{t.syncRun}</button>
              {status.sync.conflicts > 0 && (
                <>
                  <button type="button" disabled={busy} onClick={() => void run(async () => {
                    setConflicts(await api<Conflict[]>("/nostr/sync/conflicts", {}, token));
                  })}>{t.showConflicts}</button>
                  {conflicts && (
                    <section>
                      <p>{t.conflictHint}</p>
                      {conflicts.map((conflict) => (
                        <div key={conflict.conflict_id}>
                          <h4>{conflict.patient_id} · {conflict.created_at}</h4>
                          {conflict.differences.map((difference) => (
                            <div key={difference.field}>
                              <strong>{fieldLabels[difference.field] ?? difference.field}</strong>
                              <p>{t.localValue}: <code>{JSON.stringify(difference.local)}</code></p>
                              <p>{t.incomingValue}: <code>{JSON.stringify(difference.incoming)}</code></p>
                            </div>
                          ))}
                        </div>
                      ))}
                    </section>
                  )}
                </>
              )}
              <h4>{t.chat}</h4>
              <p>{t.chatHint}</p>
              <ol>
                {chat.map((item) => (
                  <li key={item.event_id}>
                    <span>{item.created_at} · {item.direction === "received" ? t.chatReceived : item.sent_at ? t.chatSent : t.chatQueued}</span>
                    <p>{item.text}</p>
                  </li>
                ))}
              </ol>
              <label>{t.chatInput}<textarea value={chatText} maxLength={4096} onChange={(event) => setChatText(event.target.value)} /></label>
              <button type="button" disabled={busy || !chatText.trim()} onClick={() => void run(async () => {
                await post("/chat/messages", { text: chatText });
                setChatText("");
                await refreshChat();
                await syncNow();
                await refreshChat();
              })}>{t.chatSend}</button>
            </>
          )}
        </>
      )}
    </>
  );
}
