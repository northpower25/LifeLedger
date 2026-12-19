import { QRCodeSVG } from "qrcode.react";
import jsQR from "jsqr";
import { ReactNode, useEffect, useRef, useState } from "react";
import { api } from "./api";
import type { Locale } from "./i18n";

type PairingOffer = {
  version: 1; nonce: string; npub: string; group_id_hex: string | null;
  verification_code: string;
  device_id: string; device_epoch: string; fingerprint: string;
  replaces_device_id?: string; replaces_device_epoch?: string; replaces_signature?: string;
  app_version: string; protocol_min: number; protocol_max: number;
  created_at: string; expires_at: string; signature: string;
};
type PendingInvite = {
  group_id_hex: string; welcomer_npub: string; welcomer_account_id_hex: string;
  verification_code: string;
  first_seen_at?: string; last_seen_at?: string;
};

export function DevicePairing({
  locale, token, securityProof, reauthFields, onPaired,
  onInitialImportCompleted, onCompleted,
}: {
  locale: Locale;
  token: string;
  securityProof: () => Promise<Record<string, unknown>>;
  reauthFields: ReactNode;
  onPaired: () => Promise<void>;
  onInitialImportCompleted?: () => Promise<void>;
  onCompleted?: () => void;
}) {
  const de = locale === "de";
  const [offer, setOffer] = useState<PairingOffer | null>(null);
  const [scanned, setScanned] = useState("");
  const [peerCode, setPeerCode] = useState("");
  const [inviterCode, setInviterCode] = useState("");
  const [invites, setInvites] = useState<PendingInvite[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [camera, setCamera] = useState(false);
  const [cameraSelection, setCameraSelection] = useState("environment");
  const [cameras, setCameras] = useState<MediaDeviceInfo[]>([]);
  const [purpose, setPurpose] = useState<"choose" | "new" | "join" | "invite">("choose");
  const [step, setStep] = useState<"show" | "scan" | "incoming">("show");
  const [identityReady, setIdentityReady] = useState(false);
  const [sentInvite, setSentInvite] = useState(false);
  const [rotateRequired, setRotateRequired] = useState(false);
  const video = useRef<HTMLVideoElement>(null);
  const canvas = useRef<HTMLCanvasElement | null>(null);
  const stream = useRef<MediaStream | null>(null);

  async function refreshInvites() {
    const result = await api<{ invites: PendingInvite[] }>("/nostr/pairing/invites", {}, token);
    setInvites(result.invites ?? []);
  }

  useEffect(() => {
    void api<{ identity_configured: boolean; sync: { enabled: boolean } }>("/nostr/status", {}, token)
      .then((status) => {
        setIdentityReady(status.identity_configured);
        if (status.identity_configured && status.sync.enabled) {
          setPurpose("invite");
          setStep("scan");
          void api<PairingOffer>("/nostr/pairing/offer", {
            method: "POST", body: JSON.stringify({ creator: false }),
          }, token).then(setOffer).catch((cause) => {
            const code = String((cause as Error).message);
            if (code === "device_epoch_revoked" || code === "device_authorization_revoked") {
              setPurpose("join");
              setStep("show");
              setRotateRequired(true);
            }
          });
        } else if (status.identity_configured) {
          setPurpose("choose");
        }
      })
      .catch(() => {
        void api<{ status: string }>("/nostr/causal/management-gate", {}, token)
          .then((gate) => {
            if (gate.status === "REVOKED") {
              setPurpose("join");
              setStep("show");
              setRotateRequired(true);
            }
          })
          .catch(() => undefined);
      });
    void refreshInvites().catch(() => undefined);
    const timer = window.setInterval(() => void refreshInvites().catch(() => undefined), 5000);
    return () => {
      window.clearInterval(timer);
      stream.current?.getTracks().forEach((track) => track.stop());
    };
  }, [token]);

  async function refreshCameras() {
    if (!navigator.mediaDevices?.enumerateDevices) return;
    const devices = await navigator.mediaDevices.enumerateDevices();
    setCameras(devices.filter((device) => device.kind === "videoinput"));
  }

  useEffect(() => {
    if (step !== "scan") return;
    void refreshCameras().catch(() => undefined);
  }, [step]);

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

  async function createOffer(afterRotation = false) {
    if (rotateRequired && !afterRotation) {
      setError(de
        ? "Die alte Geräte-Epoch ist widerrufen. Bitte zuerst eine neue Geräte-Epoche erstellen."
        : "The old device epoch is revoked. Create a new device epoch first.");
      return;
    }
    try {
      setBusy(true);
      setError("");
      setOffer(await api<PairingOffer>("/nostr/pairing/offer", {
        method: "POST", body: JSON.stringify({ creator: false }),
      }, token));
    } catch (cause) {
      const code = String((cause as Error).message);
      setError(code);
      setRotateRequired(code === "device_epoch_revoked" || code === "device_authorization_revoked");
    } finally {
      setBusy(false);
    }
  }

  async function rotateDevice() {
    try {
      setBusy(true);
      setError("");
      await api("/nostr/pairing/rotate", {
        method: "POST", body: JSON.stringify(await securityProof()),
      }, token);
      setRotateRequired(false);
      setIdentityReady(true);
      await createOffer(true);
      await onPaired();
    } catch (cause) {
      setError(String((cause as Error).message));
    } finally {
      setBusy(false);
    }
  }

  async function bootstrapFirstDevice() {
    try {
      setBusy(true);
      setError("");
      const proof = await securityProof();
      await api("/nostr/pairing/bootstrap", {
        method: "POST", body: JSON.stringify(proof),
      }, token);
      setIdentityReady(true);
      setPurpose("invite");
      setStep("scan");
      await onPaired();
    } catch (cause) {
      setError(String((cause as Error).message));
    } finally {
      setBusy(false);
    }
  }

  async function settlePairingSync() {
    for (let attempt = 0; attempt < 30; attempt += 1) {
      try {
        const result = await api<{
          applied: number; management_applied: number; authorization?: string;
          import_status?: string | null;
        }>("/nostr/sync/run", { method: "POST" }, token);
        await onPaired();
        if (
          result.authorization === "AUTHORIZED"
          && result.import_status === "completed"
        ) {
          await onInitialImportCompleted?.();
          break;
        }
      } catch (cause) {
        const code = String((cause as Error).message);
        if (code !== "sync_in_progress") throw cause;
      }
      await new Promise((resolve) => window.setTimeout(resolve, 500));
    }
  }

  async function scanCamera() {
    if (!navigator.mediaDevices?.getUserMedia) {
      setError(de
        ? "Dieser WebView unterstützt keinen Kamerazugriff. Der QR-Inhalt kann unten manuell eingefügt werden."
        : "This WebView does not support camera access. Paste the QR content below.");
      return;
    }
    setCamera(true);
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({
        video: cameraSelection.startsWith("device:")
          ? { deviceId: { exact: cameraSelection.slice("device:".length) } }
          : { facingMode: { ideal: cameraSelection } },
        audio: false,
      });
      await refreshCameras();
      if (!video.current) return;
      video.current.srcObject = stream.current;
      await video.current.play();
      const scan = async () => {
        if (!stream.current || !video.current) return;
        if (!canvas.current) canvas.current = document.createElement("canvas");
        const width = video.current.videoWidth;
        const height = video.current.videoHeight;
        if (width && height) {
          canvas.current.width = width;
          canvas.current.height = height;
          const context = canvas.current.getContext("2d", { willReadFrequently: true });
          if (context) {
            context.drawImage(video.current, 0, 0, width, height);
            const image = context.getImageData(0, 0, width, height);
            const code = jsQR(image.data, width, height, { inversionAttempts: "attemptBoth" });
            if (code?.data) {
              setScanned(code.data);
              stopCamera();
              return;
            }
          }
        }
        window.setTimeout(() => void scan(), 120);
      };
      void scan();
    } catch (cause) {
      const reason = cause instanceof Error ? cause.message : String(cause);
      setError(de
        ? `Kamerazugriff nicht möglich: ${reason}. Erlaube Kamera im Systemdialog oder füge den QR-Inhalt manuell ein.`
        : `Camera access failed: ${reason}. Allow camera access or paste the QR content manually.`);
      stopCamera();
    }
  }

  function stopCamera() {
    setCamera(false);
    stream.current?.getTracks().forEach((track) => track.stop());
    stream.current = null;
  }

  async function scanImage(file?: File) {
    if (!file) return;
    const image = await createImageBitmap(file);
    const scanCanvas = document.createElement("canvas");
    scanCanvas.width = image.width;
    scanCanvas.height = image.height;
    const context = scanCanvas.getContext("2d", { willReadFrequently: true });
    if (!context) throw new Error("canvas_unavailable");
    context.drawImage(image, 0, 0);
    const data = context.getImageData(0, 0, image.width, image.height);
    const code = jsQR(data.data, data.width, data.height, { inversionAttempts: "attemptBoth" });
    if (!code?.data) {
      setError(de ? "Kein QR-Code im Foto erkannt. Bitte näher und scharf fotografieren." : "No QR code was detected. Take a closer, sharp photo.");
      return;
    }
    setScanned(code.data);
  }

  async function inviteScanned() {
    let parsed: PairingOffer;
    try {
      parsed = JSON.parse(scanned.startsWith("lifeledger:") ? scanned.slice("lifeledger:".length) : scanned) as PairingOffer;
    } catch {
      setError(de ? "Der Text ist kein gültiger LifeLedger-Pairing-QR." : "The text is not a valid LifeLedger pairing QR.");
      return;
    }
    const expectedCode = parsed.verification_code;
    const enteredCode = peerCode.trim().toUpperCase();
    if (enteredCode !== expectedCode) {
      setError(de ? "Der Sicherheitscode stimmt nicht überein." : "The security code does not match.");
      return;
    }
    try {
      let proof = await securityProof();
      let invited: { group_id_hex: string } | null = null;
      try {
        invited = await api<{ group_id_hex: string }>("/nostr/pairing/invite", {
          method: "POST",
          body: JSON.stringify({
            ...proof,
            offer: parsed,
            fingerprint: parsed.fingerprint,
            label: de ? "LifeLedger Gerät" : "LifeLedger device",
            approval: "approved",
          }),
        }, token);
      } catch (cause) {
        const code = String((cause as Error).message);
        if (code !== "pairing_invite_relay_undelivered") throw cause;
        const acceptedRisk = window.confirm(de
          ? "Die letzte Änderung dieser Gruppe wurde noch nicht von jedem Relay bestätigt. Mit diesem einmaligen Versuch dennoch koppeln? Geräte, die nur diesen verzögerten Relay lesen, können die neue Mitgliedschaft vorübergehend nicht sehen."
          : "The group's latest change was not confirmed by every relay. Continue this one pairing attempt anyway? Devices reading only the delayed relay may temporarily miss the new membership.");
        if (!acceptedRisk) return;
        proof = await securityProof();
        invited = await api<{ group_id_hex: string }>("/nostr/pairing/invite", {
          method: "POST",
          body: JSON.stringify({
            ...proof,
            offer: parsed,
            fingerprint: parsed.fingerprint,
            label: de ? "LifeLedger Gerät" : "LifeLedger device",
            approval: "approved",
            accept_undelivered: true,
          }),
        }, token);
      }
      if (invited) {
        await onPaired();
      }
      if (invited) {
        await api("/nostr/sync/enable", {
          method: "POST",
          body: JSON.stringify({ mode: "create", group_id_hex: invited.group_id_hex }),
        }, token);
        await settlePairingSync();
        setSentInvite(true);
        setStep("scan");
      }
      setScanned("");
    } catch (cause) {
      setError(String((cause as Error).message));
    }
  }

  return <section>
    {purpose === "choose" && <div className="pairing-step">
      <p className="wizard-intro">{de
        ? "Was möchten Sie mit diesem Gerät tun?"
        : "What would you like to do with this device?"}</p>
      <div className="pairing-choices">
        <button type="button" onClick={() => setPurpose("new")}>
          <strong>{de ? "Erstes Gerät / neuen Sync erstellen" : "Set up first device / create new sync"}</strong>
          <span>{de ? "Dieses Gerät startet den gemeinsamen Nostr/Marmot-Eventbus." : "This device starts the shared Nostr/Marmot event bus."}</span>
        </button>
        <button type="button" onClick={() => { setPurpose("join"); setStep("show"); }}>
          <strong>{de ? "Dieses neue Gerät an einen bestehenden Sync koppeln" : "Connect this new device to an existing sync"}</strong>
          <span>{de ? "Dieses Gerät zeigt seinen QR; ein bereits gekoppeltes Gerät scannt ihn." : "This device shows its QR; an already paired device scans it."}</span>
        </button>
        {identityReady && <button type="button" onClick={() => {
          setPurpose("invite");
          setStep("scan");
          void createOffer();
        }}>
          <strong>{de ? "Ein weiteres Gerät zu diesem Sync hinzufügen" : "Add another device to this sync"}</strong>
          <span>{de ? "Dieses Gerät scannt den QR des neuen Geräts." : "This device scans the new device QR."}</span>
        </button>}
      </div>
      <details className="option-explanation">
        <summary>{de ? "Wie funktioniert das?" : "How does it work?"}</summary>
        <p>{de
          ? "Stelle dir Nostr/Marmot wie eine verschlossene Gruppentasche vor: Die Geräte kennen dieselbe Gruppe, aber jedes Gerät behält seinen eigenen Schlüssel. Der QR enthält nur eine zehn Minuten gültige, signierte Einladung – keinen nsec."
          : "Think of Nostr/Marmot as a locked group bag: devices share the same group, but each keeps its own key. The QR contains only a ten-minute signed invitation, never an nsec."}</p>
      </details>
    </div>}
    {purpose === "new" && <div className="pairing-step">
      <h3>{de ? "Erstes Gerät einrichten" : "Set up the first device"}</h3>
      <ol className="step-list">
        <li>{de ? "Eigene gerätespezifische Schlüssel erzeugen" : "Create device-specific keys"}</li>
        <li>{de ? "Nostr-Identität und eine neue sichere Sync-Gruppe erzeugen" : "Create Nostr identity and a new secure sync group"}</li>
        <li>{de ? "Dokumenttransport automatisch aktivieren" : "Enable document transport automatically"}</li>
      </ol>
      <div className="pairing-auth">{reauthFields}</div>
      <button type="button" disabled={busy} onClick={() => void bootstrapFirstDevice()}>
        {de ? "Neuen LifeLedger-Sync einrichten" : "Set up new LifeLedger sync"}
      </button>
    </div>}
    {purpose !== "choose" && purpose !== "new" && <>
    <button type="button" className="secondary" onClick={() => setPurpose("choose")}>← {de ? "Zur Auswahl" : "Back to choices"}</button>
    <nav className="pairing-tabs" aria-label={de ? "Kopplungsschritt" : "Pairing step"}>
      {purpose === "join" && <button type="button" className={step === "show" ? "active" : ""} onClick={() => setStep("show")}>{de ? "1. QR zeigen" : "1. Show QR"}</button>}
      {purpose === "invite" && <button type="button" className={step === "scan" ? "active" : ""} onClick={() => setStep("scan")}>{de ? "1. QR scannen" : "1. Scan QR"}</button>}
      <button type="button" className={step === "incoming" ? "active" : ""} onClick={() => setStep("incoming")}>{de ? "2. Einladung bestätigen" : "2. Confirm invitation"}</button>
    </nav>
    {error && <p className="error" role="alert">{error}</p>}
    <div className="pairing-auth">{reauthFields}</div>
    {step === "show" && <div className="pairing-step">
      <h3>{de ? "Dieses Gerät dem anderen Gerät zeigen" : "Show this device to the other device"}</h3>
      <p>{de ? "Auf dem bereits gekoppelten Gerät den QR scannen und den unten angezeigten sechsstelligen Sicherheitscode vergleichen." : "Scan with the already paired device and compare the six-character security code below."}</p>
      {!rotateRequired && <button type="button" disabled={busy} onClick={() => void createOffer()}>
        {de ? "Pairing-QR erstellen" : "Create pairing QR"}
      </button>}
      {rotateRequired && <button type="button" className="danger-button" disabled={busy} onClick={() => void rotateDevice()}>
        {de ? "Neue Geräte-Epoche erstellen und erneut koppeln" : "Create new device epoch and pair again"}
      </button>}
      {offer && <div className="pairing-code">
        <QRCodeSVG value={`lifeledger:${JSON.stringify(offer)}`} size={220}
          title={de ? "LifeLedger Geräte-Pairing" : "LifeLedger device pairing"} />
        <p>{de ? "Sicherheitscode" : "Security code"}: <strong><code>{offer.verification_code}</code></strong></p>
        <details><summary>{de ? "Vollständiger Fingerabdruck" : "Full fingerprint"}</summary><code>{offer.fingerprint}</code></details>
        <p>{offer.app_version} · Protokoll {offer.protocol_min}–{offer.protocol_max}</p>
        <p>{de ? "Gültig bis" : "Valid until"} {new Date(offer.expires_at).toLocaleString(locale)}</p>
      </div>}
      {offer && <p className="success-note">{de
        ? `Code auf diesem Gerät: ${offer.verification_code}. Auf dem scannenden Gerät den Code dieses QR-Geräts eingeben.`
        : `Code on this device: ${offer.verification_code}. Enter this QR-device code on the scanning device.`}</p>}
      <button type="button" className="secondary" onClick={() => setStep("incoming")}>{de ? "Weiter: Einladung prüfen" : "Next: check invitation"}</button>
    </div>}
    {step === "scan" && <div className="pairing-step">
      <h3>{de ? "QR des anderen eigenen Geräts scannen" : "Scan the other own device QR"}</h3>
      {offer && <div className="pairing-code">
        <p>{de ? "Sicherheitscode dieses Geräts" : "This device security code"}:
          {" "}<strong><code>{offer.verification_code}</code></strong>
        </p>
        <small>{de
          ? "Diesen Code am neuen Gerät eingeben, nachdem dessen Einladung eingegangen ist."
          : "Enter this code on the new device after its invitation arrives."}</small>
      </div>}
      <label>{de ? "Kamera auswählen" : "Select camera"}
        <select value={cameraSelection} onChange={(event) => {
          stopCamera();
          setCameraSelection(event.target.value);
        }}>
          <option value="environment">{de ? "Rückkamera (Standard)" : "Rear camera (default)"}</option>
          <option value="user">{de ? "Frontkamera" : "Front camera"}</option>
          {cameras.filter((device) => device.deviceId).map((device, index) => <option key={device.deviceId} value={`device:${device.deviceId}`}>
            {device.label || `${de ? "Kamera" : "Camera"} ${index + 1}`}
          </option>)}
        </select>
      </label>
      <button type="button" disabled={camera} onClick={() => void scanCamera()}>
        {de ? "Kamera öffnen" : "Open camera"}
      </button>
      <label className="secondary camera-file-button">
        {de ? "Foto mit Kamera aufnehmen" : "Take camera photo"}
        <input type="file" accept="image/*" capture={cameraSelection === "user" ? "user" : "environment"} onChange={(event) => void scanImage(event.target.files?.[0]).catch((cause) => setError(String((cause as Error).message)))} />
      </label>
      {camera && <video ref={video} className="camera-preview" aria-label={de ? "QR-Kamera" : "QR camera"} playsInline muted />}
      <label>{de ? "QR-Inhalt (manueller Fallback)" : "QR content (manual fallback)"}
        <textarea value={scanned} rows={4} onChange={(event) => setScanned(event.target.value)} />
      </label>
      <label>{de ? "Sicherheitscode des QR-Geräts (6 Zeichen)" : "QR device security code (6 characters)"}
        <input
          value={peerCode}
          maxLength={6}
          pattern="[A-Za-z0-9]{6}"
          autoComplete="off"
          onChange={(event) => setPeerCode(event.target.value.toUpperCase())}
        />
      </label>
      <button type="button" disabled={busy || !scanned || peerCode.length !== 6} onClick={() => void inviteScanned()}>
        {de ? "Gerät prüfen und einladen" : "Verify and invite device"}
      </button>
      {sentInvite && <p className="success-note">{de
        ? "Einladung wurde gesendet. Auf dem neuen Gerät bleibt Schritt 2 offen; dort die Einladung jetzt annehmen."
        : "Invitation sent. Keep step 2 open on the new device and accept the invitation there."}</p>}
    </div>}
    {step === "incoming" && <div className="pairing-step">
      <h3>{de ? "Eingegangene Einladung bestätigen" : "Confirm incoming invitation"}</h3>
      <p>{de
        ? "Die Einladung bleibt bestehen, bis sie angenommen oder abgelehnt wird; eine frühere QR-Ablaufzeit löscht sie nicht. Die neueste Einladung steht zuerst."
        : "The invitation remains until accepted or declined; QR expiry does not remove it. The newest invitation appears first."}</p>
      {offer && <p><strong>{de ? "Sicherheitscode dieses Geräts" : "This device security code"}:</strong>{" "}
        <code>{offer.verification_code}</code>
      </p>}
      {invites.length === 0 && <p>{de ? "Noch keine Einladung. Das vorhandene Gerät muss jetzt den QR dieses Geräts scannen." : "No invitation yet. The existing device must now scan this device's QR."}</p>}
      <ul>{invites.map((invite) => <li key={invite.group_id_hex}>
        <code>{invite.welcomer_npub}</code> · <code>{invite.group_id_hex}</code>
        {invite.first_seen_at && <small> · {de ? "eingegangen" : "received"} {new Date(invite.first_seen_at).toLocaleString(locale)}</small>}
        <label>{de ? "Sicherheitscode des einladenden Geräts (6 Zeichen)" : "Inviting device security code (6 characters)"}
          <input
            value={inviterCode}
            maxLength={6}
            pattern="[A-Fa-f0-9]{6}"
            autoComplete="off"
            onChange={(event) => setInviterCode(event.target.value.toUpperCase())}
          />
        </label>
        <button type="button" disabled={busy || inviterCode.length !== 6} onClick={() => void (async () => {
          const accepted = await post("/pairing/accept", {
            group_id_hex: invite.group_id_hex,
            expected_welcomer: invite.welcomer_npub,
            verification_code: inviterCode,
            ...(await securityProof()),
          });
          if (!accepted) return;
          await api("/nostr/sync/enable", {
            method: "POST",
            body: JSON.stringify({ mode: "join", group_id_hex: invite.group_id_hex }),
          }, token);
          await settlePairingSync();
          await refreshInvites();
          setInviterCode("");
          onCompleted?.();
        })()}>{de ? "Einladung annehmen" : "Accept invitation"}</button>
        <button type="button" className="secondary" disabled={busy} onClick={() => void (async () => {
          const declined = await post("/pairing/decline", {
            group_id_hex: invite.group_id_hex,
            ...(await securityProof()),
          });
          if (declined) await refreshInvites();
        })()}>{de ? "Ablehnen" : "Decline"}</button>
      </li>)}</ul>
    </div>}
    </>}
  </section>;
}
