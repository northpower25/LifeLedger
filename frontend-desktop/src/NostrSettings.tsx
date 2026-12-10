import { ReactNode, useCallback, useEffect, useState } from "react";
import { api } from "./api";
import type { Locale } from "./i18n";

type Relay = { url: string; builtin: boolean; status: string | null; latency_ms: number | null; error: string | null; last_checked: string | null };
type Status = {
  host_available: boolean;
  identity_configured: boolean;
  npub_hint: string | null;
  sync: { enabled: boolean; mode: string | null; group_ready: boolean; pending_outbound: number; conflicts: number; last_run: string | null; last_error: string | null };
};
type Emoji = { emoji: string; description: string };
type Prompt = { prompt_id: string; state: string; code?: Emoji[] };
type Link = { new_device?: { state: string; code?: Emoji[]; reason?: string } | null; prompts: Prompt[] };

const strings = {
  de: {
    title: "NOSTR / Marmot (Testclient, nur synthetische Daten)",
    warning: "Halte deinen nsec geheim. Wer ihn besitzt, kann deine NOSTR-Identität verwenden. Ein gemeinsamer Schlüssel, der auf einem Gerät kompromittiert wird, betrifft alle Geräte; das Entfernen eines Geräts ersetzt keine Schlüsselrotation. Verwende ausschließlich synthetische Daten.",
    hostMissing: "Die Marmot-Laufzeit wurde nicht gefunden. NOSTR ist in dieser Installation nicht verfügbar.",
    reauth: "Erzeugen, Anzeigen, Export, Import und Relay-Änderungen erfordern frische Authentifizierung inkl. aller aktivierten MFA-Faktoren (siehe Felder oben).",
    identity: "Identität",
    none: "Noch keine Identität eingerichtet.",
    create: "Neue Identität erzeugen",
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
    start: "Kopplung starten (neues Gerät)",
    approve: "Freigeben",
    confirm: "Emojis stimmen überein",
    cancel: "Abbrechen",
    refresh: "Aktualisieren",
    sync: "Patientensynchronisation",
    syncCreate: "Sync aktivieren (erstes Gerät)",
    syncJoin: "Sync beitreten (gekoppeltes Gerät)",
    syncRun: "Jetzt synchronisieren",
    pending: "Ausstehend",
    conflicts: "Konflikte",
    lastRun: "Letzter Lauf",
    error: "Fehler",
    working: "Bitte warten …",
  },
  en: {
    title: "NOSTR / Marmot (test client, synthetic data only)",
    warning: "Keep your nsec private. Anyone who has it can act as your NOSTR identity. A shared key compromised on one device affects every device; removing one device does not replace the key. Use synthetic data only.",
    hostMissing: "The Marmot runtime was not found. NOSTR is unavailable in this installation.",
    reauth: "Creating, revealing, exporting, importing and relay changes require fresh authentication including all enabled MFA factors (see the fields above).",
    identity: "Identity",
    none: "No identity configured yet.",
    create: "Create new identity",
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
    start: "Start pairing (new device)",
    approve: "Approve",
    confirm: "Emojis match",
    cancel: "Cancel",
    refresh: "Refresh",
    sync: "Patient synchronization",
    syncCreate: "Enable sync (first device)",
    syncJoin: "Join sync (paired device)",
    syncRun: "Synchronize now",
    pending: "Pending",
    conflicts: "Conflicts",
    lastRun: "Last run",
    error: "Error",
    working: "Please wait …",
  },
} as const;

export function NostrSettings({ locale, token, securityProof, reauthFields }: {
  locale: Locale;
  token: string;
  securityProof: () => Promise<Record<string, unknown>>;
  reauthFields: ReactNode;
}) {
  const t = strings[locale === "de" ? "de" : "en"];
  const [status, setStatus] = useState<Status | null>(null);
  const [relays, setRelays] = useState<Relay[]>([]);
  const [link, setLink] = useState<Link | null>(null);
  const [revealed, setRevealed] = useState<{ npub: string; nsec: string } | null>(null);
  const [exported, setExported] = useState("");
  const [transferPassphrase, setTransferPassphrase] = useState("");
  const [importText, setImportText] = useState("");
  const [newRelay, setNewRelay] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  const refresh = useCallback(async () => {
    try {
      const current = await api<Status>("/nostr/status", {}, token);
      const list = await api<Relay[]>("/nostr/relays", {}, token);
      setStatus(current ?? null);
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
  const withProof = async (extra: Record<string, unknown> = {}) => ({ ...(await securityProof()), ...extra });

  const pollLink = useCallback(async () => {
    try { setLink(await api<Link>("/nostr/devices/link", {}, token)); } catch { setLink(null); }
  }, [token]);

  useEffect(() => {
    if (!status?.identity_configured) return;
    void pollLink();
    const timer = window.setInterval(() => void pollLink(), 4000);
    return () => window.clearInterval(timer);
  }, [status?.identity_configured, pollLink]);

  useEffect(() => {
    if (!status?.sync.enabled) return;
    const timer = window.setInterval(() => { void post("/sync/run").then(refresh).catch(() => undefined); }, 15000);
    return () => window.clearInterval(timer);
  }, [status?.sync.enabled]);

  const emojis = (code?: Emoji[]) => code && (
    <p className="emoji-code" aria-label="emoji-code" style={{ fontSize: "2rem" }}>{code.map((item) => item.emoji).join(" ")}</p>
  );

  return (
    <>
      <p className="warning" role="note">{t.warning}</p>
      {status && !status.host_available && <p className="warning" role="alert">{t.hostMissing}</p>}
      <p>{t.reauth}</p>
      {reauthFields}
      {message && <p className="error" role="alert">{message}</p>}
      {busy && <p>{t.working}</p>}

      <h3>{t.identity}</h3>
      {status?.identity_configured
        ? <p>npub: <code>{status.npub_hint}</code></p>
        : <p>{t.none}</p>}
      {!status?.identity_configured && (
        <button type="button" disabled={busy} onClick={() => void run(async () => { await post("/identity/create", await withProof()); })}>{t.create}</button>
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
              {relay.status === "online" ? `✅ ${t.online}${relay.latency_ms != null ? ` (${relay.latency_ms} ms)` : ""}` : relay.status ? `❌ ${t.offline}${relay.error ? `: ${relay.error}` : ""}` : `❔ ${t.never}`}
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
          <p>{t.linkHelp}</p>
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

          <h3>{t.sync}</h3>
          {!status.sync.enabled ? (
            <>
              <button type="button" disabled={busy} onClick={() => void run(async () => { await post("/sync/enable", { mode: "create" }); })}>{t.syncCreate}</button>
              <button type="button" disabled={busy} onClick={() => void run(async () => { await post("/sync/enable", { mode: "join" }); })}>{t.syncJoin}</button>
            </>
          ) : (
            <>
              <p>{t.pending}: {status.sync.pending_outbound} · {t.conflicts}: {status.sync.conflicts} · {t.lastRun}: {status.sync.last_run ?? "–"}</p>
              {status.sync.last_error && <p className="error">{t.error}: {status.sync.last_error}</p>}
              <button type="button" disabled={busy} onClick={() => void run(async () => { await post("/sync/run"); })}>{t.syncRun}</button>
            </>
          )}
        </>
      )}
    </>
  );
}
