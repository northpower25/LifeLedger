import { QRCodeSVG } from "qrcode.react";
import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import type { Locale } from "./i18n";

type PairingOffer = {
  version: 1; nonce: string; npub: string; group_id_hex: string | null;
  device_id: string; device_epoch: string; fingerprint: string;
  app_version: string; protocol_min: number; protocol_max: number;
  created_at: string; expires_at: string; signature: string;
};
type PendingInvite = {
  group_id_hex: string; welcomer_npub: string; welcomer_account_id_hex: string;
};

type BarcodeDetectorInstance = {
  detect(source: HTMLVideoElement): Promise<Array<{ rawValue: string }>>;
};
type BarcodeDetectorConstructor = new (options?: { formats?: string[] }) => BarcodeDetectorInstance;

export function DevicePairing({ locale, token, securityProof, onPaired }: {
  locale: Locale;
  token: string;
  securityProof: () => Promise<Record<string, unknown>>;
  onPaired: () => Promise<void>;
}) {
  const de = locale === "de";
  const [offer, setOffer] = useState<PairingOffer | null>(null);
  const [scanned, setScanned] = useState("");
  const [invites, setInvites] = useState<PendingInvite[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [camera, setCamera] = useState(false);
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);

  async function refreshInvites() {
    const result = await api<{ invites: PendingInvite[] }>("/nostr/pairing/invites", {}, token);
    setInvites(result.invites ?? []);
  }

  useEffect(() => {
    void refreshInvites().catch(() => undefined);
    const timer = window.setInterval(() => void refreshInvites().catch(() => undefined), 5000);
    return () => {
      window.clearInterval(timer);
      stream.current?.getTracks().forEach((track) => track.stop());
    };
  }, [token]);

  async function post<T>(path: string, body: Record<string, unknown>) {
    setBusy(true);
    setError("");
    try {
      const result = await api<T>(`/nostr${path}`, {
        method: "POST", body: JSON.stringify(body),
      }, token);
      await onPaired();
      return result;
    } catch (cause) {
      setError(String((cause as Error).message));
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function createOffer() {
    try {
      setBusy(true);
      setError("");
      const proof = await securityProof();
      setOffer(await api<PairingOffer>("/nostr/pairing/offer", {
        method: "POST", body: JSON.stringify({ ...proof, creator: false }),
      }, token));
    } catch (cause) {
      setError(String((cause as Error).message));
    } finally {
      setBusy(false);
    }
  }

  async function scanCamera() {
    const Detector = (window as typeof window & {
      BarcodeDetector?: BarcodeDetectorConstructor;
    }).BarcodeDetector;
    if (!Detector || !navigator.mediaDevices?.getUserMedia) {
      setError(de ? "QR-Kamera wird nicht unterstützt; QR-Inhalt unten einfügen." : "QR camera is unavailable; paste the QR content below.");
      return;
    }
    setCamera(true);
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment" }, audio: false,
      });
      if (!video.current) return;
      video.current.srcObject = stream.current;
      await video.current.play();
      const detector = new Detector({ formats: ["qr_code"] });
      const scan = async () => {
        if (!stream.current || !video.current) return;
        const results = await detector.detect(video.current);
        if (results[0]?.rawValue) {
          setScanned(results[0].rawValue);
          stopCamera();
          return;
        }
        window.requestAnimationFrame(() => void scan());
      };
      void scan();
    } catch (cause) {
      setError(String((cause as Error).message));
      stopCamera();
    }
  }

  function stopCamera() {
    setCamera(false);
    stream.current?.getTracks().forEach((track) => track.stop());
    stream.current = null;
  }

  async function inviteScanned() {
    try {
      const parsed = JSON.parse(scanned.startsWith("lifeledger:") ? scanned.slice("lifeledger:".length) : scanned) as PairingOffer;
      if (!window.confirm(de
        ? `Fingerabdruck ${parsed.fingerprint} und Version ${parsed.app_version} prüfen und dieses eigene Gerät freigeben?`
        : `Verify fingerprint ${parsed.fingerprint} and version ${parsed.app_version}, then approve this own device?`)) return;
      const invited = await post<{ group_id_hex: string }>("/pairing/invite", {
        ...(await securityProof()),
        offer: parsed,
        fingerprint: parsed.fingerprint,
        label: de ? "LifeLedger Gerät" : "LifeLedger device",
        approval: "approved",
      });
      if (invited) {
        await api("/nostr/sync/enable", {
          method: "POST",
          body: JSON.stringify({ mode: "create", group_id_hex: invited.group_id_hex }),
        }, token);
        await onPaired();
      }
      setScanned("");
    } catch {
      setError(de ? "Ungültiger Pairing-QR." : "Invalid pairing QR.");
    }
  }

  return <section>
    <h3>{de ? "Neues eigenes Gerät koppeln" : "Pair a new own device"}</h3>
    <p>{de
      ? "Nur ein kurzlebiger, signierter Geräte-QR wird ausgetauscht. Kein nsec, Session-Token oder dauerhaftes Pairing-Geheimnis."
      : "Only a short-lived signed device QR is exchanged. No nsec, session token, or durable pairing secret."}</p>
    {error && <p className="error" role="alert">{error}</p>}
    <div>
      <h4>{de ? "Dieses neue Gerät anzeigen" : "Show this new device"}</h4>
      <button type="button" disabled={busy} onClick={() => void createOffer()}>
        {de ? "Pairing-QR erstellen" : "Create pairing QR"}
      </button>
      {offer && <>
        <QRCodeSVG value={`lifeledger:${JSON.stringify(offer)}`} size={220}
          title={de ? "LifeLedger Geräte-Pairing" : "LifeLedger device pairing"} />
        <p>{de ? "Fingerabdruck" : "Fingerprint"}: <code>{offer.fingerprint}</code></p>
        <p>{offer.app_version} · Protokoll {offer.protocol_min}–{offer.protocol_max}</p>
        <p>{de ? "Gültig bis" : "Valid until"} {new Date(offer.expires_at).toLocaleString(locale)}</p>
      </>}
    </div>
    <div>
      <h4>{de ? "QR eines anderen eigenen Geräts einscannen" : "Scan another own device QR"}</h4>
      <button type="button" disabled={camera} onClick={() => void scanCamera()}>
        {de ? "Kamera öffnen" : "Open camera"}
      </button>
      {camera && <video ref={video} aria-label={de ? "QR-Kamera" : "QR camera"} />}
      <label>{de ? "QR-Inhalt (manueller Fallback)" : "QR content (manual fallback)"}
        <textarea value={scanned} rows={4} onChange={(event) => setScanned(event.target.value)} />
      </label>
      <button type="button" disabled={busy || !scanned} onClick={() => void inviteScanned()}>
        {de ? "Gerät prüfen und einladen" : "Verify and invite device"}
      </button>
    </div>
    {invites.length > 0 && <div>
      <h4>{de ? "Eingegangene Einladungen" : "Incoming invitations"}</h4>
      <ul>{invites.map((invite) => <li key={invite.group_id_hex}>
        <code>{invite.welcomer_npub}</code> · <code>{invite.group_id_hex}</code>
        <button type="button" disabled={busy} onClick={() => void (async () => {
          await post("/pairing/accept", {
            group_id_hex: invite.group_id_hex,
            expected_welcomer: invite.welcomer_npub,
            ...(await securityProof()),
          });
          await api("/nostr/sync/enable", {
            method: "POST",
            body: JSON.stringify({ mode: "join", group_id_hex: invite.group_id_hex }),
          }, token);
          await refreshInvites();
        })()}>{de ? "Einladung annehmen" : "Accept invitation"}</button>
      </li>)}</ul>
    </div>}
  </section>;
}
