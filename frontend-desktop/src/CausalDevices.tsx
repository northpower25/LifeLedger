import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import type { Locale } from "./i18n";

type DeviceIdentity = { device_id: string; device_epoch: string; fingerprint: string };
type ApprovedDevice = DeviceIdentity & {
  label: string; status: "pending" | "approved" | "revoked";
  superseded?: boolean;
  created_at: string | null; approved_at: string | null; revoked_at: string | null;
  last_seen_at: string | null; capabilities: {
    app_version: string; protocol_min: number; protocol_max: number; features: string[];
    observed_at?: string;
  } | null;
};
type Devices = { local: DeviceIdentity | null; devices: ApprovedDevice[] };
type PeerCapability = {
  device_id: string; device_epoch: string; app_version: string | null;
  compatibility: "compatible" | "warning" | "incompatible"; last_seen_at: string | null;
};

export function CausalDevices({
  locale, token, securityProof, recipientDeviceIds, onRecipientChange,
}: {
  locale: Locale;
  token: string;
  securityProof: () => Promise<Record<string, unknown>>;
  recipientDeviceIds?: string[] | null;
  onRecipientChange?: (deviceId: string, selected: boolean) => void;
}) {
  const de = locale === "de";
  const [data, setData] = useState<Devices | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [label, setLabel] = useState("");
  const [key, setKey] = useState("");
  const [epoch, setEpoch] = useState("");
  const [fingerprint, setFingerprint] = useState("");
  const [capabilities, setCapabilities] = useState<Record<string, PeerCapability>>({});

  const refresh = useCallback(async () => {
    const [devices, peer] = await Promise.all([
      api<Devices>("/nostr/causal/devices", {}, token),
      api<{ local: PeerCapability; peers: PeerCapability[] }>("/nostr/capabilities", {}, token)
        .catch(() => ({ local: null, peers: [] })),
    ]);
    setData(devices);
    const current: Record<string, PeerCapability> = {};
    for (const item of [...peer.peers, ...(peer.local ? [peer.local] : [])]) {
      if (item?.device_id) current[`${item.device_id}:${item.device_epoch}`] = item;
    }
    setCapabilities(current);
  }, [token]);
  useEffect(() => { void refresh().catch((cause) => setError(String((cause as Error).message))); }, [refresh]);
  useEffect(() => {
    const timer = window.setInterval(
      () => void refresh().catch((cause) => setError(String((cause as Error).message))),
      5_000,
    );
    return () => window.clearInterval(timer);
  }, [refresh]);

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

  return <section className="device-overview">
    <div className="section-heading">
      <div>
        <h3>{de ? "Verbundene Geräte" : "Connected devices"}</h3>
        <p>{de
          ? "Nur eigene Geräte desselben Besitzers. Entkoppeln stoppt Synchronisation und weiteren Datenzugriff für dieses Gerät."
          : "Only own devices of the same owner. Revoking stops synchronization and future data access."}</p>
      </div>
    </div>
    {error && <p className="error" role="alert">{error}</p>}
    {data && !data.local && <button type="button" disabled={busy} onClick={() => void perform("identity")}>
      {de ? "Lokalen Geräteschlüssel erstellen" : "Create local device key"}
    </button>}
    {data && <div className="table-wrap"><table className="device-table">
      <thead><tr>
        <th>{de ? "Gerät" : "Device"}</th>
        <th>{de ? "Status" : "Status"}</th>
        <th>{de ? "Version" : "Version"}</th>
        <th>{de ? "Zuletzt gesehen" : "Last seen"}</th>
        {onRecipientChange && <th>{de ? "Testnachricht" : "Test message"}</th>}
        <th>{de ? "Aktionen" : "Actions"}</th>
      </tr></thead>
      <tbody>{data.devices.map((device) => {
        const capability = capabilities[`${device.device_id}:${device.device_epoch}`];
        const isLocal = device.device_id === data.local?.device_id;
        return <tr key={`${device.device_id}:${device.device_epoch}`}>
          <td>
            <strong>{device.label}{isLocal ? ` (${de ? "dieses Gerät" : "this device"})` : ""}</strong>
            <details>
              <summary>{de ? "Technische Details" : "Technical details"}</summary>
              <dl>
                <dt>{de ? "Fingerabdruck" : "Fingerprint"}</dt><dd><code>{device.fingerprint}</code></dd>
                <dt>Device ID</dt><dd><code>{device.device_id}</code></dd>
                <dt>Epoch</dt><dd><code>{device.device_epoch}</code></dd>
                <dt>{de ? "Verbunden" : "Paired"}</dt><dd>{device.approved_at ? new Date(device.approved_at).toLocaleString(locale) : "–"}</dd>
                <dt>{de ? "Entkoppelt" : "Revoked"}</dt><dd>{device.revoked_at ? new Date(device.revoked_at).toLocaleString(locale) : "–"}</dd>
              </dl>
            </details>
          </td>
          <td><span className={`status-badge status-${device.status}`}>
            {device.status === "approved" ? (de ? "Verbunden" : "Connected")
              : device.status === "pending" ? (de ? "Freigabe ausstehend" : "Approval pending")
                : device.superseded
                  ? (de ? "Alte lokale Epoche" : "Superseded local epoch")
                  : (de ? "Entkoppelt" : "Revoked")}
          </span></td>
          <td>
            <strong>{device.capabilities?.app_version ?? capability?.app_version ?? "–"}</strong>
            {capability?.app_version && <small className={`compatibility-${capability.compatibility}`}>
              {capability.compatibility === "compatible"
                ? (de ? "Kompatibel" : "Compatible")
                : capability.compatibility === "warning"
                  ? (de ? "Update empfohlen" : "Update recommended")
                  : (de ? "Update erforderlich" : "Update required")}
            </small>}
            {!capability?.app_version && !isLocal && <small>{de ? "Noch nicht gemeldet" : "Not reported yet"}</small>}
          </td>
          <td>{device.last_seen_at ? new Date(device.last_seen_at).toLocaleString(locale) : "–"}</td>
          {onRecipientChange && <td className="message-recipient-cell">
            {!isLocal && device.status === "approved" && <input
              type="checkbox"
              aria-label={`${de ? "Testnachricht an" : "Test message to"} ${device.label}`}
              checked={recipientDeviceIds === null || recipientDeviceIds?.includes(device.device_id)}
              onChange={(event) => onRecipientChange(device.device_id, event.target.checked)}
            />}
          </td>}
          <td className="device-actions">
        <button type="button" className="icon-button" title={de ? "Gerät umbenennen" : "Rename device"} aria-label={`${de ? "Gerät umbenennen" : "Rename device"} ${device.label}`} disabled={busy} onClick={() => {
          const next = window.prompt(
            de ? "Neuer Gerätename:" : "New device name:",
            device.label,
          )?.trim();
          if (!next || next === device.label) return;
          void perform("devices/rename", {
            label: next, device_id: device.device_id,
            device_epoch: device.device_epoch,
          });
        }}>✎</button>
          {!isLocal && device.status === "pending" &&
        <button type="button" className="icon-button" title={de ? "Fingerabdruck prüfen und freigeben" : "Verify fingerprint and approve"} aria-label={de ? "Fingerabdruck prüfen und freigeben" : "Verify fingerprint and approve"} disabled={busy} onClick={() => {
          const confirmed = window.prompt(de
            ? "Fingerabdruck des zweiten Geräts erneut eingeben:"
            : "Enter the second device fingerprint again:");
          if (!confirmed) return;
          void perform("devices/approve", {
            label: device.label, device_id: device.device_id,
            device_epoch: device.device_epoch, fingerprint: confirmed,
          });
        }}>✓</button>}
      {!isLocal && device.status === "approved" &&
        <button type="button" className="icon-button danger" title={de ? "Gerät entkoppeln und Freigabe widerrufen" : "Unpair and revoke access"} aria-label={de ? "Gerät entkoppeln und Freigabe widerrufen" : "Unpair and revoke access"} disabled={busy} onClick={() => {
          if (window.confirm(de ? "Diese Gerätefreigabe widerrufen?" : "Revoke this device approval?")) {
            void perform("devices/revoke", { device_id: device.device_id, device_epoch: device.device_epoch });
          }
        }}>⛓</button>}
      {!isLocal && device.status === "revoked" && !device.superseded &&
        <button type="button" className="icon-button" title={de ? "Gerät wieder freigeben" : "Restore device approval"} aria-label={de ? "Entkoppeltes Gerät wieder freigeben" : "Restore revoked device approval"} disabled={busy} onClick={() => {
          if (window.confirm(de
            ? "Dieses Gerät und diese Geräte-Epoch wieder freigeben? Das Gerät erhält erst nach erfolgreicher Zustellung wieder Zugriff."
            : "Restore this device and epoch? Access returns only after successful delivery.")) {
            void perform("devices/restore", {
              device_id: device.device_id, device_epoch: device.device_epoch,
            });
          }
        }}>↻</button>}
      {!isLocal && device.status === "revoked" &&
        <button type="button" className="icon-button" title={de ? "Aus Liste ausblenden" : "Hide from list"} aria-label={de ? "Entkoppeltes Gerät ausblenden" : "Hide revoked device"} disabled={busy} onClick={() => {
          if (window.confirm(de ? "Dieses entkoppelte Gerät nur aus der Geräteliste ausblenden? Die Widerrufsinformation bleibt erhalten." : "Hide this revoked device from the list only? Revocation data remains retained.")) {
            void perform("devices/hide", {
              device_id: device.device_id, device_epoch: device.device_epoch,
            });
          }
        }}>×</button>}
          </td>
        </tr>;
      })}</tbody>
    </table></div>}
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
