import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import type { Locale } from "./i18n";

type DeviceIdentity = { device_id: string; device_epoch: string; fingerprint: string };
type ApprovedDevice = DeviceIdentity & { label: string; revoked_at: string | null };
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
    <h4>{de ? "Separate Freigabe für kausale Geräte (experimentell)" : "Separate causal device approval (experimental)"}</h4>
    <p className="warning" role="note">{de
      ? "Diese Freigabe ist unabhängig von der Marmot-Kopplung. Der kausale Sync ist noch nicht angeschlossen. Vergleiche Schlüssel, Epoch und Fingerabdruck über einen vertrauenswürdigen zweiten Kanal; gib nur selbst überprüfte Geräte frei."
      : "This approval is independent of Marmot pairing. Causal sync is not connected yet. Compare the key, epoch and fingerprint over a trusted separate channel; approve only devices you have verified."}</p>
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
      {device.label} · <code>{device.fingerprint}</code> · <code>{device.device_epoch}</code>
      {device.revoked_at ? ` · ${de ? "Widerrufen" : "Revoked"}` : ""}
      {device.device_id !== data.local?.device_id && !device.revoked_at &&
        <button type="button" disabled={busy} onClick={() => {
          if (window.confirm(de ? "Diese Gerätefreigabe widerrufen?" : "Revoke this device approval?")) {
            void perform("devices/revoke", { device_id: device.device_id, device_epoch: device.device_epoch });
          }
        }}>{de ? "Freigabe widerrufen" : "Revoke approval"}</button>}
    </li>)}</ul>}
    {data && <form onSubmit={(event) => {
      event.preventDefault();
      void perform("devices/approve", { label, device_id: key, device_epoch: epoch, fingerprint });
    }}>
      <label>{de ? "Gerätename" : "Device name"}<input required maxLength={64} value={label} onChange={(event) => setLabel(event.target.value)} /></label>
      <label>{de ? "Öffentlicher Geräteschlüssel" : "Device public key"}<input required pattern="[0-9a-f]{64}" value={key} onChange={(event) => setKey(event.target.value)} /></label>
      <label>Epoch<input required minLength={36} maxLength={36} value={epoch} onChange={(event) => setEpoch(event.target.value)} /></label>
      <label>{de ? "Unabhängig bestätigter Fingerabdruck" : "Independently verified fingerprint"}<input required pattern="[0-9a-f]{64}" value={fingerprint} onChange={(event) => setFingerprint(event.target.value)} /></label>
      <button disabled={busy}>{de ? "Gerät freigeben" : "Approve device"}</button>
    </form>}
  </section>;
}
