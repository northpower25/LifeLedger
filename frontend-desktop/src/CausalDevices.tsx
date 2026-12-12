import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import type { Locale } from "./i18n";

type DeviceIdentity = { device_id: string; device_epoch: string; fingerprint: string };
type ApprovedDevice = DeviceIdentity & {
  label: string; status: "pending" | "approved" | "revoked";
  created_at: string | null; approved_at: string | null; revoked_at: string | null;
  last_seen_at: string | null; capabilities: {
    app_version: string; protocol_min: number; protocol_max: number; features: string[];
    observed_at?: string;
  } | null;
};
type Devices = { local: DeviceIdentity | null; devices: ApprovedDevice[] };

export function CausalDevices({ locale, token, securityProof }: {
  locale: Locale;
  token: string;
  securityProof: () => Promise<Record<string, unknown>>;
}) {
  const de = locale === "de";
  const [data, setData] = useState<Devices | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [label, setLabel] = useState("");
  const [key, setKey] = useState("");
  const [epoch, setEpoch] = useState("");
  const [fingerprint, setFingerprint] = useState("");

  const refresh = useCallback(async () => {
    setData(await api<Devices>("/nostr/causal/devices", {}, token));
  }, [token]);
  useEffect(() => { void refresh().catch((cause) => setError(String((cause as Error).message))); }, [refresh]);

  async function perform(path: string, values: Record<string, string> = {}) {
    setBusy(true);
    setError("");
    try {
      await api(`/nostr/causal/${path}`, {
        method: "POST", body: JSON.stringify({ ...(await securityProof()), ...values }),
      }, token);
      await refresh();
    } catch (cause) {
      setError(String((cause as Error).message));
    } finally {
      setBusy(false);
    }
  }

  return <section>
    <h4>{de ? "Vertrauenswürdige eigene Geräte" : "Trusted own devices"}</h4>
    <p className="warning" role="note">{de
      ? "Device Trust gilt nur für eigene Geräte desselben Besitzers. Vergleiche Fingerabdruck, App-Version und Epoch; Rollen oder Datenfreigaben an andere Personen gehören nicht zu dieser Kopplung."
      : "Device Trust applies only to own devices of the same owner. Compare fingerprint, app version and epoch; roles or data sharing with other people are not part of pairing."}</p>
    {error && <p className="error" role="alert">{error}</p>}
    {data && (data.local ? <div>
      <p>{de ? "Dieses Gerät" : "This device"}</p>
      <p>{de ? "Öffentlicher Schlüssel" : "Public key"}: <code>{data.local.device_id}</code></p>
      <p>Epoch: <code>{data.local.device_epoch}</code></p>
      <p>{de ? "Fingerabdruck" : "Fingerprint"}: <code>{data.local.fingerprint}</code></p>
    </div> : <button type="button" disabled={busy} onClick={() => void perform("identity")}>
      {de ? "Lokalen Geräteschlüssel erstellen" : "Create local device key"}
    </button>)}
    {data && <ul>{data.devices.map((device) => <li key={`${device.device_id}:${device.device_epoch}`}>
      <strong>{device.label}</strong> · <code>{device.fingerprint}</code> · <code>{device.device_epoch}</code>
      <br />
      {device.status === "approved" ? (de ? "Verbunden" : "Connected") : device.status === "pending" ? (de ? "Freigabe ausstehend" : "Approval pending") : (de ? "Entkoppelt" : "Revoked")}
      {device.capabilities && <> · {device.capabilities.app_version} · Protokoll {device.capabilities.protocol_min}–{device.capabilities.protocol_max}</>}
      {device.created_at && <> · {de ? "angelegt" : "created"} {new Date(device.created_at).toLocaleString(locale)}</>}
      {device.approved_at && <> · {de ? "gekoppelt" : "paired"} {new Date(device.approved_at).toLocaleString(locale)}</>}
      {device.last_seen_at && <> · {de ? "zuletzt gesehen" : "last seen"} {new Date(device.last_seen_at).toLocaleString(locale)}</>}
      {device.revoked_at && <> · {de ? "entkoppelt" : "revoked"} {new Date(device.revoked_at).toLocaleString(locale)}</>}
      {device.device_id !== data.local?.device_id && device.status === "pending" &&
        <button type="button" disabled={busy} onClick={() => {
          const confirmed = window.prompt(de
            ? "Fingerabdruck des zweiten Geräts erneut eingeben:"
            : "Enter the second device fingerprint again:");
          if (!confirmed) return;
          void perform("devices/approve", {
            label: device.label, device_id: device.device_id,
            device_epoch: device.device_epoch, fingerprint: confirmed,
          });
        }}>{de ? "Fingerabdruck bestätigen" : "Confirm fingerprint"}</button>}
      {device.device_id !== data.local?.device_id && device.status === "approved" &&
        <button type="button" disabled={busy} onClick={() => {
          if (window.confirm(de ? "Diese Gerätefreigabe widerrufen?" : "Revoke this device approval?")) {
            void perform("devices/revoke", { device_id: device.device_id, device_epoch: device.device_epoch });
          }
        }}>{de ? "Freigabe widerrufen" : "Revoke approval"}</button>}
    </li>)}</ul>}
    {data && <details><summary>{de ? "Manuelle Recovery-Freigabe (fortgeschritten)" : "Manual recovery approval (advanced)"}</summary>
    <form onSubmit={(event) => {
      event.preventDefault();
      void perform("devices/approve", { label, device_id: key, device_epoch: epoch, fingerprint });
    }}>
      <label>{de ? "Gerätename" : "Device name"}<input required maxLength={64} value={label} onChange={(event) => setLabel(event.target.value)} /></label>
      <label>{de ? "Öffentlicher Geräteschlüssel" : "Device public key"}<input required pattern="[0-9a-f]{64}" value={key} onChange={(event) => setKey(event.target.value)} /></label>
      <label>Epoch<input required minLength={36} maxLength={36} value={epoch} onChange={(event) => setEpoch(event.target.value)} /></label>
      <label>{de ? "Unabhängig bestätigter Fingerabdruck" : "Independently verified fingerprint"}<input required pattern="[0-9a-f]{64}" value={fingerprint} onChange={(event) => setFingerprint(event.target.value)} /></label>
      <button disabled={busy}>{de ? "Gerät freigeben" : "Approve device"}</button>
    </form></details>}
  </section>;
}
