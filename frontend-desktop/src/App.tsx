import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { invoke, isTauri } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { open, save } from "@tauri-apps/plugin-dialog";
import { writeTextFile } from "@tauri-apps/plugin-fs";
import { QRCodeSVG } from "qrcode.react";
import { api, FhirResource } from "./api";
import { DevicePairing } from "./DevicePairing";
import { backupAge, backupFilename, backupOverdue, BackupEntry } from "./backup";
import { createDocumentPreview, DocumentAttachment, DocumentPreview, documentContentType, documentTitleForContentType, getDocumentAttachment, releaseDocumentPreview } from "./documents";
import { Locale, message } from "./i18n";
import { NostrSettings } from "./NostrSettings";
import { SyncWorker } from "./SyncWorker";
import { countries, countryCode } from "./countries";

type OwnerStatus = {
  owner_exists: boolean;
  owner_confirmed: boolean;
  reset_required: boolean;
  windows_registered?: boolean;
  credential_kind?: "password" | "recovery" | "unknown";
  additional_password_registered?: boolean;
  passkey_registered?: boolean;
  mfa_policy?: "totp" | "passkey" | "passkey_totp_any" | "passkey_totp";
  passkeys?: Array<{ id: string; label: string; credential_id: string; created_at: string }>;
  totps?: Array<{ id: string; label: string; created_at: string }>;
  removable_passkey_ids?: string[];
  removable_totp_ids?: string[];
  schema_version?: string;
  identity_version?: string;
  crypto_version?: string;
  backup_format_version?: string;
};
type TimelineEntry = {
  occurred_at: string;
  resource_type: string;
  resource: FhirResource;
};
type PatientDto = {
  id: string;
  active: boolean;
  current_name: string;
  previous_names: string[];
  birth_date: string;
  gender: string;
  telecom: Array<{ system: string; value: string; use?: string }>;
  addresses: Array<Record<string, unknown>>;
};
type CoverageResource = FhirResource & {
  status: string;
  beneficiary: { reference: string };
  payor: Array<{ display: string }>;
  identifier: Array<{ system: string; value: string }>;
};
type CoverageDates = { id: string; created_at: string; cancelled_at: string | null };
type ImportFieldOption = { path: string; current: unknown; imported: unknown; repeating: boolean };
type ImportCandidate = {
  key: string;
  resource_type: string;
  original_id: string | null;
  patient_reference: string | null;
  warnings: string[];
  display: string;
  matches: Array<{ id: string; label: string; reason: string; field_options: ImportFieldOption[] }>;
  deduplicate: boolean;
  field_count: number;
};
type FhirImportPreview = {
  preview_id: string;
  source: string;
  resource_count: number;
  supported_count: number;
  unsupported_count: number;
  field_count: number;
  warning_count: number;
  warnings: string[];
  resources: ImportCandidate[];
};
type FhirImportAction = {
  action: "new" | "merge" | "skip";
  target_id?: string;
  fieldDecisions?: Record<string, "keep" | "import">;
};
type FhirImportSummary = {
  resource_count: number;
  field_count: number;
  unsupported_count: number;
  warning_count: number;
  warnings: string[];
};
type SqlcipherDiagnostic = {
  engine_version: string;
  database_encrypted: boolean;
  temp_storage_in_memory: boolean;
  correct_key_accepted: boolean;
  wrong_key_rejected: boolean;
  tampering_rejected: boolean;
  temporary_files_removed: boolean;
};
const MAX_FHIR_IMPORT_BYTES = 20 * 1024 * 1024;

function addressLines(address?: Record<string, unknown>) {
  const lines = Array.isArray(address?.line) ? address.line as string[] : [];
  const hasHouseNumber = typeof lines[1] === "string" && /^\d+[\p{L}\d/-]*$/u.test(lines[1]);
  return {
    street: lines[0] ?? "",
    houseNumber: hasHouseNumber ? lines[1] : "",
    remaining: lines.slice(hasHouseNumber ? 2 : 1),
  };
}

function base64(bytes: Uint8Array): string {
  const result: string[] = [];
  for (let offset = 0; offset < bytes.length; offset += 32766) {
    const chunk = bytes.subarray(offset, offset + 32766);
    result.push(btoa(String.fromCharCode(...chunk)));
  }
  return result.join("");
}

function errorCode(error: unknown): string {
  const raw = typeof error === "string" ? error : error instanceof Error ? error.message : "";
  return /^[a-z0-9_]{3,80}$/.test(raw) ? raw : "unknown";
}

function validPasswordLength(value: string, normalize = false): boolean {
  const length = Array.from(normalize ? value.normalize("NFC") : value).length;
  return length >= 14 && length <= 256;
}

// Spiegelt backend `_require_complexity`: drei von vier Zeichenklassen, keine Wiederholungen/Folgen.
function strongPassword(value: string, normalize = false): boolean {
  if (!validPasswordLength(value, normalize)) return false;
  const text = normalize ? value.normalize("NFC") : value;
  const classes = [/\p{Ll}/u, /\p{Lu}/u, /\p{Nd}/u, /[^\p{L}\p{N}]/u].filter((rule) => rule.test(text)).length;
  const folded = text.toLowerCase();
  const sequence = "01234567890123456789abcdefghijklmnopqrstuvwxyz";
  const chars = Array.from(folded);
  if (classes < 3 || new Set(chars).size < 6) return false;
  for (let index = 0; index + 6 <= chars.length; index += 1) {
    if (sequence.includes(chars.slice(index, index + 6).join(""))) return false;
  }
  return true;
}

function PasswordInput({ value, onChange, errorMessage, normalize = false, strong = false }: {
  value: string;
  onChange: (value: string) => void;
  errorMessage: string;
  normalize?: boolean;
  strong?: boolean;
}) {
  const input = useRef<HTMLInputElement>(null);
  const valid = (candidate: string) => (strong ? strongPassword(candidate, normalize) : validPasswordLength(candidate, normalize));
  useEffect(() => {
    input.current?.setCustomValidity(value && !valid(value) ? errorMessage : "");
  }, [value, errorMessage, normalize, strong]);

  return <input
    ref={input}
    required
    type="password"
    autoComplete="off"
    value={value}
    onChange={(event) => {
      const next = event.target.value;
      event.target.setCustomValidity(next && !valid(next) ? errorMessage : "");
      onChange(next);
    }}
  />;
}

function DocumentViewer({
  attachment,
  closeLabel,
  errorLabel,
  onClose,
  pdfLabel,
}: {
  attachment: DocumentAttachment;
  closeLabel: string;
  errorLabel: string;
  onClose: () => void;
  pdfLabel: string;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [preview, setPreview] = useState<DocumentPreview>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const currentDialog = dialog.current;
    if (currentDialog && !currentDialog.open) currentDialog.showModal();
    let currentPreview: DocumentPreview | undefined;
    try {
      currentPreview = createDocumentPreview(attachment);
      setPreview(currentPreview);
    } catch {
      setFailed(true);
    }
    return () => {
      if (currentDialog?.open) currentDialog.close();
      if (currentPreview) releaseDocumentPreview(currentPreview);
    };
  }, [attachment]);

  return (
    <dialog
      ref={dialog}
      className="document-viewer"
      aria-labelledby="document-viewer-title"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
    >
      <header className="document-viewer-header">
        <h2 id="document-viewer-title">{attachment.title}</h2>
        <button type="button" className="secondary" onClick={onClose}>
          {closeLabel}
        </button>
      </header>
      {failed && <p role="alert">{errorLabel}</p>}
      {preview?.kind === "pdf" && <iframe src={preview.url} title={pdfLabel} />}
      {preview?.kind === "image" && <img src={preview.url} alt={attachment.title} />}
      {preview?.kind === "text" && <pre>{preview.text}</pre>}
    </dialog>
  );
}

export default function App() {
  const [workspace, setWorkspace] = useState<"main" | "settings">("main");
  const [menuOpen, setMenuOpen] = useState(false);
  const [setupWizardOpen, setSetupWizardOpen] = useState(false);
  const [setupStep, setSetupStep] = useState(0);
  const [credentialDialog, setCredentialDialog] = useState<
    "passkey" | "totp" | "passkeyRecovery" | "remove" | "password" | "changePassword" | "hello" | null
  >(null);
  const [credentialDialogError, setCredentialDialogError] = useState("");
  const [credentialDialogStep, setCredentialDialogStep] = useState(0);
  const [backupDialog, setBackupDialog] = useState<"create" | "restore" | "delete" | null>(null);
  const [selectedBackup, setSelectedBackup] = useState<BackupEntry | null>(null);
  const [pendingRemoval, setPendingRemoval] = useState<{ kind: "passkey" | "totp"; id: string; label: string } | null>(null);
  const [pendingPasskeyRecoveryId, setPendingPasskeyRecoveryId] = useState("");
  const [pendingBackupRemoval, setPendingBackupRemoval] = useState<BackupEntry | null>(null);
  const [pendingRestoreCatalog, setPendingRestoreCatalog] = useState<{
    paths: string[];
    passphrase: string;
  } | null>(null);
  const [lastSecurityCheck, setLastSecurityCheck] = useState(() => {
    try {
      const value = window.localStorage.getItem("lifeledger.last-security-check");
      return value ? JSON.parse(value) as { method: string; at: string } : null;
    } catch {
      return null;
    }
  });
  const [locale, setLocale] = useState<Locale>("de");
  const [ownerStatus, setOwnerStatus] = useState<OwnerStatus>();
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [totp, setTotp] = useState("");
  const [loginMethod, setLoginMethod] = useState<"password" | "windows" | "recovery" | null>(null);
  const [sessionMethod, setSessionMethod] = useState<"password" | "windows" | "recovery">("password");
  const [newLocalPassword, setNewLocalPassword] = useState("");
  const [confirmLocalPassword, setConfirmLocalPassword] = useState("");
  const [passwordRegistrationCode, setPasswordRegistrationCode] = useState("");
  const [passwordRegistrationBusy, setPasswordRegistrationBusy] = useState(false);
  const [windowsSetupPending, setWindowsSetupPending] = useState(false);
  const [windowsBusy, setWindowsBusy] = useState(false);
  const [totpSecret, setTotpSecret] = useState("");
  const [setupMethod, setSetupMethod] = useState<"password" | "windows">("password");
  const [setupMfaPolicy, setSetupMfaPolicy] = useState<"totp" | "passkey" | "passkey_totp_any" | "passkey_totp">("totp");
  const [setupTotpLabel, setSetupTotpLabel] = useState("Primary authenticator");
  const [setupPasskeyLabel, setSetupPasskeyLabel] = useState("Primary passkey");
  const [setupRestoreTotp, setSetupRestoreTotp] = useState(false);
  const [setupTotpRecoveryKey, setSetupTotpRecoveryKey] = useState("");
  const [setupRestorePasskey, setSetupRestorePasskey] = useState(false);
  const [setupPasskeyRecoveryKey, setSetupPasskeyRecoveryKey] = useState("");
  const [loginSecondFactor, setLoginSecondFactor] = useState<"passkey" | "totp">("passkey");
  const [selectedPasskeyId, setSelectedPasskeyId] = useState("");
  const [selectedTotpId, setSelectedTotpId] = useState("");
  const [passkeySetupPending, setPasskeySetupPending] = useState(false);
  const [recoverySecret, setRecoverySecret] = useState("");
  const [recoverySaved, setRecoverySaved] = useState(false);
  const [totpUri, setTotpUri] = useState("");
  const [token, setToken] = useState("");
  const [sessionExpiresAt, setSessionExpiresAt] = useState<string | null>(null);
  const [inactivityMinutes, setInactivityMinutes] = useState(() => {
    const saved = Number(window.localStorage.getItem("lifeledger.inactivity-minutes"));
    return [1, 5, 10, 15, 20, 30].includes(saved) ? saved : 15;
  });
  const [trustGate, setTrustGate] = useState<"unchecked" | "authorized" | "blocked">("unchecked");
  const [trustError, setTrustError] = useState("");
  const [deviceRevoked, setDeviceRevoked] = useState(false);
  const [pairingRecoveryOpen, setPairingRecoveryOpen] = useState(false);
  const [patientName, setPatientName] = useState("");
  const [patientPreviousNames, setPatientPreviousNames] = useState("");
  const [patientBirthDate, setPatientBirthDate] = useState("1985-03-10");
  const [patientGender, setPatientGender] = useState("unknown");
  const [patientPhone, setPatientPhone] = useState("");
  const [patientEmail, setPatientEmail] = useState("");
  const [patientCity, setPatientCity] = useState("");
  const [patientCountry, setPatientCountry] = useState("");
  const [patientStreet, setPatientStreet] = useState("");
  const [patientHouseNumber, setPatientHouseNumber] = useState("");
  const [patientPostalCode, setPatientPostalCode] = useState("");
  const [creatingPatient, setCreatingPatient] = useState(true);
  const [masterOpen, setMasterOpen] = useState(true);
  const [coveragePayor, setCoveragePayor] = useState("");
  const [insuranceNumber, setInsuranceNumber] = useState("");
  const [coverageCountry, setCoverageCountry] = useState("DE");
  const [medicationName, setMedicationName] = useState("");
  const [documentTitle, setDocumentTitle] = useState("");
  const [documentFile, setDocumentFile] = useState<File>();
  const [backupPassword, setBackupPassword] = useState("");
  const [backupRecoveryAcknowledged, setBackupRecoveryAcknowledged] = useState(false);
  const [securityPassword, setSecurityPassword] = useState("");
  const [securityCode, setSecurityCode] = useState("");
  const [securityBusy, setSecurityBusy] = useState(false);
  const [newPasskeyLabel, setNewPasskeyLabel] = useState("");
  const [preparedPasskeyRegistration, setPreparedPasskeyRegistration] = useState<{
    challenge: string;
    response: unknown;
    recoveryKey?: string;
  } | null>(null);
  const [newPasskeyRecoveryKey, setNewPasskeyRecoveryKey] = useState("");
  const [passkeyRecoveryKey, setPasskeyRecoveryKey] = useState("");
  const [restoreCredential, setRestoreCredential] = useState(false);
  const [newTotpLabel, setNewTotpLabel] = useState("");
  const [newTotpSecret, setNewTotpSecret] = useState("");
  const [newTotpUri, setNewTotpUri] = useState("");
  const [newTotpId, setNewTotpId] = useState("");
  const [newTotpCode, setNewTotpCode] = useState("");
  const [preparedCredentialProof, setPreparedCredentialProof] = useState<Record<string, unknown> | null>(null);
  const [credentialTargetPolicy, setCredentialTargetPolicy] = useState<
    "same" | "passkey_totp_any" | "passkey_totp"
  >("same");
  const [changedPassword, setChangedPassword] = useState("");
  const [restorePassword, setRestorePassword] = useState("");
  const [patients, setPatients] = useState<PatientDto[]>([]);
  const [coverages, setCoverages] = useState<CoverageResource[]>([]);
  const [coverageDates, setCoverageDates] = useState<CoverageDates[]>([]);
  const [selectedPatient, setSelectedPatient] = useState("");
  const [timeline, setTimeline] = useState<TimelineEntry[]>([]);
  const [selectedDocument, setSelectedDocument] = useState<DocumentAttachment>();
  const [error, setError] = useState("");
  const [authenticationAuditWarning, setAuthenticationAuditWarning] = useState(false);
  const [manualSyncChanges, setManualSyncChanges] = useState(0);
  const [backupStatus, setBackupStatus] = useState("");
  const [backupError, setBackupError] = useState("");
  const [savingBackup, setSavingBackup] = useState(false);
  const [backupHistory, setBackupHistory] = useState<BackupEntry[] | null>(null);
  const [historyError, setHistoryError] = useState(false);
  const [fhirFile, setFhirFile] = useState<File>();
  const [fhirPreview, setFhirPreview] = useState<FhirImportPreview>();
  const [fhirActions, setFhirActions] = useState<Record<string, FhirImportAction | undefined>>({});
  const [fhirSummary, setFhirSummary] = useState<FhirImportSummary>();
  const [fhirImportBusy, setFhirImportBusy] = useState(false);
  const fhirFileInput = useRef<HTMLInputElement>(null);
  const [now, setNow] = useState(Date.now());
  const historyVersion = useRef(0);
  const patientVersion = useRef(0);
  const timelineVersion = useRef(0);
  const coverageVersion = useRef(0);
  const selectedPatientRef = useRef("");
  const lastActivity = useRef(Date.now());
  const lastTouchSent = useRef(0);
  const documentInput = useRef<HTMLInputElement>(null);
  const [recovering, setRecovering] = useState(false);
  const [resettingDatabase, setResettingDatabase] = useState(false);
  const [recoveryStatus, setRecoveryStatus] = useState("");
  const [replacementBackup, setReplacementBackup] = useState("");
  const [backupFilePath, setBackupFilePath] = useState("");
  const [backupDirectory, setBackupDirectory] = useState(
    () => window.localStorage.getItem("lifeledger.backup-directory") ?? ""
  );
  const [backupCandidates, setBackupCandidates] = useState<Array<{ path: string }>>([]);
  const [backupScanBusy, setBackupScanBusy] = useState(false);
  const [replacementPassword, setReplacementPassword] = useState("");
  const [replacementCode, setReplacementCode] = useState("");
  const [replacementConfirmed, setReplacementConfirmed] = useState(false);
  const [replacementBusy, setReplacementBusy] = useState(false);
  const [preparedBackupProof, setPreparedBackupProof] = useState<Record<string, unknown> | null>(null);
  const [sqlcipherDiagnostic, setSqlcipherDiagnostic] = useState<SqlcipherDiagnostic>();
  const [sqlcipherBusy, setSqlcipherBusy] = useState(false);
  const [sqlcipherError, setSqlcipherError] = useState(false);
  const text = useMemo(() => (key: Parameters<typeof message>[1]) => message(locale, key), [locale]);

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem("lifeledger.setup-progress");
      if (saved) {
        const progress = JSON.parse(saved) as {
          step?: number;
          method?: "password" | "windows";
          mfa?: typeof setupMfaPolicy;
        };
        if (typeof progress.step === "number") setSetupStep(progress.step);
        if (progress.method === "password" || progress.method === "windows") {
          setSetupMethod(progress.method);
        }
        if (
          progress.mfa === "totp"
          || progress.mfa === "passkey"
          || progress.mfa === "passkey_totp_any"
          || progress.mfa === "passkey_totp"
        ) {
          setSetupMfaPolicy(progress.mfa);
        }
      }
    } catch {
      // A damaged optional progress hint must not block setup.
    }
  }, []);

  useEffect(() => {
    if (!setupWizardOpen) return;
    try {
      window.localStorage.setItem("lifeledger.setup-progress", JSON.stringify({
        step: setupStep,
        method: setupMethod,
        mfa: setupMfaPolicy,
      }));
    } catch {
      // Setup remains usable when optional browser storage is unavailable.
    }
  }, [setupWizardOpen, setupStep, setupMethod, setupMfaPolicy]);

  function recordSecurityCheck(method: string) {
    const value = { method, at: new Date().toISOString() };
    setLastSecurityCheck(value);
    try {
      window.localStorage.setItem(
        "lifeledger.last-security-check",
        JSON.stringify(value)
      );
    } catch {
      // The in-memory status remains available even when optional persistence fails.
    }
  }

  const selectedSecurityMethod = ownerStatus?.mfa_policy === "passkey_totp"
    ? "Passkey + TOTP"
    : ownerStatus?.mfa_policy === "passkey_totp_any"
      ? loginSecondFactor === "passkey" ? "Passkey" : "TOTP"
      : ownerStatus?.mfa_policy === "passkey" ? "Passkey" : "TOTP";

  useEffect(() => {
    api<OwnerStatus>("/owner/status")
      .then(setOwnerStatus)
      .catch(() => setError(text("error")));
  }, [text]);

  useEffect(() => {
    if (!isTauri() || backupDirectory) return;
    Promise.resolve(invoke<string>("default_backup_directory"))
      .then((path) => {
        if (typeof path !== "string" || !path.trim()) return;
        setBackupDirectory(path);
        window.localStorage.setItem("lifeledger.backup-directory", path);
      })
      .catch(() => setBackupError(text("backupDirectoryUnavailable")));
  }, [backupDirectory, text]);

  useEffect(() => {
    for (const dialog of document.querySelectorAll<HTMLDialogElement>("dialog[open]")) {
      if (typeof dialog.showModal === "function") {
        dialog.close();
        dialog.showModal();
      }
    }
  }, [setupWizardOpen, credentialDialog, backupDialog]);

  useEffect(() => {
    if (
      (credentialDialog === "passkey" && ownerStatus?.mfa_policy === "totp")
      || (credentialDialog === "totp" && ownerStatus?.mfa_policy === "passkey")
    ) {
      if (credentialTargetPolicy === "same") {
        setCredentialTargetPolicy("passkey_totp_any");
      }
    }
  }, [credentialDialog, ownerStatus?.mfa_policy, credentialTargetPolicy]);

  useEffect(() => {
    if (
      !ownerStatus?.passkeys?.some((item) => item.id === selectedPasskeyId)
      && ownerStatus?.passkeys?.[0]
    ) {
      setSelectedPasskeyId(ownerStatus.passkeys[0].id);
    }
    if (
      !ownerStatus?.totps?.some((item) => item.id === selectedTotpId)
      && ownerStatus?.totps?.[0]
    ) {
      setSelectedTotpId(ownerStatus.totps[0].id);
    }
  }, [ownerStatus, selectedPasskeyId, selectedTotpId]);

  useEffect(() => {
    let active = true;
    const version = ++historyVersion.current;
    setBackupHistory(null);
    setHistoryError(false);
    if (token && trustGate === "authorized") {
      api<BackupEntry[]>("/backup/history", {}, token)
        .then((entries) => {
          if (active && historyVersion.current === version) {
            setNow(Date.now());
            setBackupHistory(entries);
          }
        })
        .catch(() => { if (active && historyVersion.current === version) setHistoryError(true); });
    }
    return () => { active = false; };
  }, [token, trustGate]);

  useEffect(() => {
    if (!token) setManualSyncChanges(0);
  }, [token]);

  useEffect(() => {
    if (!token || trustGate !== "blocked" || !deviceRevoked) return;
    const timer = window.setInterval(
      () => void verifyTrustBeforeData(token, true),
      15_000,
    );
    return () => window.clearInterval(timer);
  }, [token, trustGate, deviceRevoked]);

  useEffect(() => {
    if (!token) return;
    const expired = async () => {
      clearLocalSession();
      setTrustError(locale === "de"
        ? "Die Sitzung ist abgelaufen. Bitte erneut anmelden. Der Synchronisationsdienst wird danach automatisch fortgesetzt."
        : "The session has expired. Sign in again to resume synchronization.");
      try { setOwnerStatus(await api<OwnerStatus>("/owner/status")); } catch { /* login view remains available */ }
    };
    window.addEventListener("lifeledger:session-expired", expired);
    return () => window.removeEventListener("lifeledger:session-expired", expired);
  }, [token, locale]);

  useEffect(() => {
    if (!token) return;
    const touch = () => {
      lastActivity.current = Date.now();
      const now = Date.now();
      if (now - lastTouchSent.current < 30_000) return;
      lastTouchSent.current = now;
      void api<{ expires_at?: string }>("/owner/session/touch", {
        method: "POST",
        body: JSON.stringify({ inactivity_minutes: inactivityMinutes }),
      }, token).then((status) => {
        if (status.expires_at) setSessionExpiresAt(status.expires_at);
      }).catch(() => undefined);
    };
    const events: Array<keyof WindowEventMap> = ["pointerdown", "keydown", "mousemove", "touchstart"];
    for (const event of events) window.addEventListener(event, touch, { passive: true });
    lastActivity.current = Date.now();
    const timer = window.setInterval(() => {
      if (Date.now() - lastActivity.current >= inactivityMinutes * 60_000) {
        void lock();
      }
    }, 15_000);
    return () => {
      window.clearInterval(timer);
      for (const event of events) window.removeEventListener(event, touch);
    };
  }, [token, inactivityMinutes]);

  useEffect(() => {
    if (!token) return;
    setNow(Date.now());
    void api<{ expires_at: string; expires_in: number }>("/owner/session/status", {}, token)
      .then((status) => setSessionExpiresAt(status.expires_at))
      .catch(() => undefined);
    const timer = window.setInterval(() => {
      setNow(Date.now());
      void api<{ expires_at: string; expires_in: number }>("/owner/session/status", {}, token)
        .then((status) => setSessionExpiresAt(status.expires_at))
        .catch(() => undefined);
    }, 60_000);
    return () => window.clearInterval(timer);
  }, [token]);

  async function submit(event: FormEvent, operation: () => Promise<void>) {
    event.preventDefault();
    setError("");
    try {
      await operation();
      return true;
    } catch (failure) {
      setError(failure instanceof Error && failure.message === "invalid_country" ? text("invalidCountry")
        : failure instanceof Error && failure.message === "street_required" ? text("streetRequired")
          : failure === "local_api_timeout" ? text("operationTimedOut") : text("error"));
      return false;
    }
  }

  async function runSqlcipherDiagnostic() {
    setSqlcipherBusy(true);
    setSqlcipherError(false);
    setSqlcipherDiagnostic(undefined);
    try {
      const result = await api<SqlcipherDiagnostic>(
        "/system/sqlcipher-test",
        { method: "POST" },
        token,
      );
      setSqlcipherDiagnostic(result);
    } catch {
      setSqlcipherError(true);
    } finally {
      setSqlcipherBusy(false);
    }
  }

  async function refreshPatients(session = token) {
    const version = ++patientVersion.current;
    const records = await api<PatientDto[]>("/patients", {}, session);
    if (version !== patientVersion.current) return;
    setPatients((current) => [
      ...records,
      ...current.filter((patient) => !records.some((record) => record.id === patient.id)),
    ]);
    if (!selectedPatientRef.current && records[0]) selectPatient(records[0].id);
  }

  function selectPatient(patientId: string) {
    if (selectedPatientRef.current === patientId) return;
    selectedPatientRef.current = patientId;
    ++timelineVersion.current;
    ++coverageVersion.current;
    setTimeline([]);
    setCoverages([]);
    setCoverageDates([]);
    setSelectedDocument(undefined);
    setSelectedPatient(patientId);
    setCreatingPatient(!patientId);
  }

  function newPatient() {
    selectPatient("");
    setCreatingPatient(true);
    setMasterOpen(true);
    setPatientName("");
    setPatientPreviousNames("");
    setPatientBirthDate("");
    setPatientGender("unknown");
    setPatientPhone("");
    setPatientEmail("");
    setPatientStreet("");
    setPatientHouseNumber("");
    setPatientPostalCode("");
    setPatientCity("");
    setPatientCountry("");
  }

  useEffect(() => {
    if (!selectedPatient) return;
    const patient = patients.find((item) => item.id === selectedPatient);
    if (!patient) return;
    const address = patient.addresses[0];
    const lines = addressLines(address);
    setPatientName(patient.current_name);
    setPatientPreviousNames(patient.previous_names.join("\n"));
    setPatientBirthDate(patient.birth_date);
    setPatientGender(patient.gender);
    setPatientPhone(patient.telecom.find((entry) => entry.system === "phone")?.value ?? "");
    setPatientEmail(patient.telecom.find((entry) => entry.system === "email")?.value ?? "");
    setPatientStreet(lines.street);
    setPatientHouseNumber(lines.houseNumber);
    setPatientPostalCode(typeof address?.postalCode === "string" ? address.postalCode : "");
    setPatientCity(typeof address?.city === "string" ? address.city : "");
    setPatientCountry(typeof address?.country === "string" ? address.country : "");
  }, [patients, selectedPatient]);

  async function setup(event: FormEvent) {
    return submit(event, async () => {
      const windowsSetup = isTauri() && setupMethod === "windows";
      const result = await api<{ totp_secret: string; totp_uri: string; recovery_secret?: string }>(
        windowsSetup ? "/owner/setup/windows" : "/owner/setup",
        {
          method: "POST",
          body: JSON.stringify({
            display_name: displayName,
            mfa_policy: setupMfaPolicy,
            ...(setupRestoreTotp
              ? { recovery_totp_secret: setupTotpRecoveryKey.replace(/\s+/g, "").toUpperCase() }
              : {}),
            ...(setupRestorePasskey
              ? { passkey_recovery_key: setupPasskeyRecoveryKey.replace(/\s+/g, "") }
              : {}),
            ...(windowsSetup ? {} : { password }),
          }),
        },
      );
      if (windowsSetup && result.recovery_secret) {
        setPassword(result.recovery_secret);
        setRecoverySecret(result.recovery_secret);
        setRecoverySaved(false);
      }
      setPasskeySetupPending(setupMfaPolicy !== "totp");
      setTotpSecret(setupMfaPolicy === "passkey" ? "" : result.totp_secret);
      setTotpUri(setupMfaPolicy === "passkey" ? "" : result.totp_uri);
      setOwnerStatus({
        owner_exists: true,
        owner_confirmed: false,
        reset_required: false,
        credential_kind: windowsSetup ? "recovery" : "password",
        mfa_policy: setupMfaPolicy,
      });
    });
  }

  async function confirmSetup(event: FormEvent) {
    return submit(event, async () => {
      const session = await api<{ access_token: string; security_warning?: string | null }>("/owner/setup/confirm", {
        method: "POST",
        body: JSON.stringify({ password, code: totp, totp_label: setupTotpLabel }),
      });
      setToken(session.access_token);
      setSessionMethod(ownerStatus?.credential_kind === "recovery" ? "recovery" : "password");
      setAuthenticationAuditWarning(session.security_warning === "authentication_audit_unavailable");
      const windowsSetup = isTauri() && ownerStatus?.credential_kind === "recovery";
      const windowsRegistered = windowsSetup
        ? await registerWindowsCredential(session.access_token, totp, ownerStatus)
        : false;
      setTotpSecret("");
      setTotpUri("");
      setRecoverySecret("");
      setPassword("");
      setTotp("");
      setWindowsSetupPending(windowsSetup && !windowsRegistered);
      setOwnerStatus(await api<OwnerStatus>("/owner/status"));
      recordSecurityCheck("TOTP");
      window.localStorage.removeItem("lifeledger.setup-progress");
      await verifyTrustBeforeData(session.access_token);
    });
  }

  async function confirmPasskeySetup(event: FormEvent) {
    event.preventDefault();
    setWindowsBusy(true);
    setError("");
    try {
      const challenge = await api<{ owner_id: string; challenge: string; credential_id?: string }>(
        "/owner/setup/passkey/challenge",
        {
          method: "POST",
          body: JSON.stringify({
            password,
            ...(setupRestorePasskey
              ? { recovery_key: setupPasskeyRecoveryKey.replace(/\s+/g, "") }
              : {}),
          }),
        },
      );
      const response = await invoke<unknown>(
        setupRestorePasskey ? "passkey_authenticate" : "passkey_register",
        setupRestorePasskey
          ? {
              credentialId: challenge.credential_id,
              challenge: challenge.challenge,
            }
          : {
              ownerId: challenge.owner_id,
              challenge: challenge.challenge,
            },
      );
      const session = await api<{ access_token: string; security_warning?: string | null }>(
        "/owner/setup/passkey/confirm",
        {
          method: "POST",
          body: JSON.stringify({
            password,
            challenge: challenge.challenge,
            response,
            totp_label: setupTotpLabel,
            passkey_label: setupPasskeyLabel,
            ...(setupRestorePasskey
              ? { recovery_key: setupPasskeyRecoveryKey.replace(/\s+/g, "") }
              : {}),
            ...(setupMfaPolicy === "passkey" ? {} : { code: totp }),
          }),
        },
      );
      setToken(session.access_token);
      setSessionMethod(ownerStatus?.credential_kind === "recovery" ? "recovery" : "password");
      setAuthenticationAuditWarning(session.security_warning === "authentication_audit_unavailable");
      setTotpSecret("");
      setTotpUri("");
      setRecoverySecret("");
      setPassword("");
      setTotp("");
      setPasskeySetupPending(false);
      recordSecurityCheck(`Passkey${setupMfaPolicy === "passkey" ? "" : " + TOTP"}`);
      window.localStorage.removeItem("lifeledger.setup-progress");
      setWindowsSetupPending(isTauri() && ownerStatus?.credential_kind === "recovery");
      setOwnerStatus(await api<OwnerStatus>("/owner/status"));
      await verifyTrustBeforeData(session.access_token);
      return true;
    } catch (cause) {
      setError(`${text("passkeyRegistrationFailed")} (${errorCode(cause)})`);
      return false;
    } finally {
      setWindowsBusy(false);
    }
  }

  async function resumeSetup(event: FormEvent) {
    await submit(event, async () => {
      const result = await api<{ totp_secret: string; totp_uri: string; owner_confirmed: boolean }>("/owner/setup/resume", {
        method: "POST",
        body: JSON.stringify({ password }),
      });
      if (result.owner_confirmed) {
        setOwnerStatus(await api<OwnerStatus>("/owner/status"));
        return;
      }
      setTotpSecret(result.totp_secret);
      setTotpUri(result.totp_uri);
      setSetupMfaPolicy(ownerStatus?.mfa_policy ?? "totp");
      setPasskeySetupPending(ownerStatus?.mfa_policy !== "totp");
      if (ownerStatus?.mfa_policy === "passkey") {
        setTotpSecret("");
        setTotpUri("");
      }
    });
  }

  async function verifyTrustBeforeData(
    sessionToken: string,
    preserveVisibleWorkspace = false,
  ) {
    if (!preserveVisibleWorkspace) setTrustGate("unchecked");
    setTrustError("");
    let revokedDetected = false;
    try {
      const gate = await api<{ status?: string }>(
        "/nostr/causal/management-gate", {}, sessionToken,
      ).catch(() => null);
      if (gate?.status === "REVOKED") {
        revokedDetected = true;
        setDeviceRevoked(true);
        await api<{ authorization?: string }>(
          "/nostr/sync/run", { method: "POST" }, sessionToken,
        )
          .then((result) => {
            if (result.authorization !== "AUTHORIZED") {
              setTrustGate("blocked");
              setTrustError(locale === "de"
                ? "Dieses Gerät ist widerrufen. Der Eventbus wird auf eine noch nicht zugestellte Wiederfreigabe geprüft."
                : "This device is revoked. The event bus is checked for a pending restoration.");
              throw new Error("device_authorization_revoked");
            }
          });
      }
      const syncStatus = await api<{
        sync?: { enabled: boolean; import_status: string | null };
      }>("/nostr/status", {}, sessionToken);
      if (syncStatus.sync?.enabled) {
        if (syncStatus.sync.import_status !== "confirmation_required") {
          await api("/nostr/sync/run", { method: "POST" }, sessionToken);
        }
      }
      setTrustGate("authorized");
      setDeviceRevoked(false);
      await refreshPatients(sessionToken);
      await catalogRestoredBackups(sessionToken);
      return true;
    } catch (cause) {
      setTrustGate("blocked");
      setDeviceRevoked(
        String((cause as Error).message).includes("device_authorization_revoked")
        || revokedDetected
      );
      setTrustError(locale === "de"
        ? revokedDetected
          ? "Dieses Gerät ist widerrufen. Die Gesundheitsdaten bleiben lokal gesperrt. Du kannst auf eine Wiederfreigabe warten, dich erneut koppeln oder den lokalen Client zurücksetzen."
          : `Geräteberechtigung konnte nicht online bestätigt werden (${String((cause as Error).message)}). Daten bleiben gesperrt.`
        : `Device authorization could not be verified (${String((cause as Error).message)}). Data remains locked.`);
      return false;
    }
  }

  async function unlock(event: FormEvent) {
    await submit(event, async () => {
      const passkey = ownerStatus?.passkey_registered
        && (ownerStatus.mfa_policy !== "passkey_totp_any"
          || loginSecondFactor === "passkey");
      let session: { access_token: string; security_warning?: string | null };
      if (passkey) {
        const challenge = await api<{ credential_id: string; challenge: string }>(
          "/owner/passkey/login/challenge",
          {
            method: "POST",
            body: JSON.stringify({ passkey_credential_id: selectedPasskeyId || undefined }),
          },
        );
        const response = await invoke<unknown>("passkey_authenticate", {
          credentialId: challenge.credential_id,
          challenge: challenge.challenge,
        });
        session = await api("/owner/passkey/login", {
          method: "POST",
          body: JSON.stringify({
            password,
            challenge: challenge.challenge,
            response,
            passkey_credential_id: selectedPasskeyId || undefined,
            totp_credential_id: selectedTotpId || undefined,
            ...(ownerStatus?.mfa_policy === "passkey_totp" ? { code: totp } : {}),
          }),
        });
      } else {
        session = await api("/owner/unlock", {
          method: "POST",
          body: JSON.stringify({
            password, code: totp, totp_credential_id: selectedTotpId || undefined,
          }),
        });
      }
      setToken(session.access_token);
      setSessionMethod(activeLoginMethod === "recovery" ? "recovery" : "password");
      setAuthenticationAuditWarning(session.security_warning === "authentication_audit_unavailable");
      recordSecurityCheck(`${activeLoginMethod === "recovery" ? "Recovery Secret" : "LifeLedger"} + ${passkey ? "Passkey" : selectedSecurityMethod}`);
      await verifyTrustBeforeData(session.access_token);
    });
  }

  async function unlockWithWindows() {
    setWindowsBusy(true);
    setError("");
    try {
      const challenge = await api<{ credential_id: string; challenge: string }>(
        "/owner/windows/login/challenge",
        { method: "POST" },
      );
      const proof = await invoke<{ signature: string }>("windows_hello_sign", {
        credentialId: challenge.credential_id,
        challenge: challenge.challenge,
      });
      let passkeyProof: Record<string, unknown> = {};
      if (
        ownerStatus?.passkey_registered
        && (ownerStatus.mfa_policy !== "passkey_totp_any"
          || loginSecondFactor === "passkey")
      ) {
        const passkeyChallenge = await api<{ credential_id: string; challenge: string }>(
          "/owner/passkey/login/challenge",
          {
            method: "POST",
            body: JSON.stringify({ passkey_credential_id: selectedPasskeyId || undefined }),
          },
        );
        const response = await invoke<unknown>("passkey_authenticate", {
          credentialId: passkeyChallenge.credential_id,
          challenge: passkeyChallenge.challenge,
        });
        passkeyProof = {
          passkey_challenge: passkeyChallenge.challenge,
          passkey_response: response,
        };
      }
      const session = await api<{
        access_token: string;
        security_warning?: string | null;
      }>("/owner/windows/login", {
        method: "POST",
        body: JSON.stringify({
          challenge: challenge.challenge,
          signature: proof.signature,
          ...(ownerStatus?.mfa_policy === "passkey_totp"
            ? { code: totp }
            : Object.keys(passkeyProof).length > 0 ? {} : { code: totp }),
          ...passkeyProof,
          passkey_credential_id: selectedPasskeyId || undefined,
          totp_credential_id: selectedTotpId || undefined,
        }),
      });
      setToken(session.access_token);
      setSessionMethod("windows");
      setAuthenticationAuditWarning(session.security_warning === "authentication_audit_unavailable");
      recordSecurityCheck(`Windows Hello + ${Object.keys(passkeyProof).length ? "Passkey" : selectedSecurityMethod}`);
      setTotp("");
      await verifyTrustBeforeData(session.access_token);
    } catch (cause) {
      setError(`${text("windowsLoginFailed")} (${errorCode(cause)})`);
    } finally {
      setWindowsBusy(false);
    }
  }

  async function registerWindowsCredential(
    sessionToken = token,
    codeOverride = totp,
    statusOverride = ownerStatus,
  ) {
    setWindowsBusy(true);
    setError("");
    try {
      const credential = await invoke<{
        credential_id: string;
        public_key: string;
      }>("windows_hello_register");
      const challenge = await api<{ challenge: string }>(
        "/owner/windows/register/challenge",
        {
          method: "POST",
          body: JSON.stringify(credential),
        },
        sessionToken,
      );
      const proof = await invoke<{ signature: string }>("windows_hello_sign", {
        credentialId: credential.credential_id,
        challenge: challenge.challenge,
      });
      let passkeyProof: Record<string, unknown> = {};
      if (
        statusOverride?.passkey_registered
        && (statusOverride.mfa_policy !== "passkey_totp_any"
          || loginSecondFactor === "passkey")
      ) {
        const passkeyChallenge = await api<{ credential_id: string; challenge: string }>(
          "/backup/passkey/challenge",
          {
            method: "POST",
            body: JSON.stringify({ passkey_credential_id: selectedPasskeyId || undefined }),
          },
          sessionToken,
        );
        const response = await invoke<unknown>("passkey_authenticate", {
          credentialId: passkeyChallenge.credential_id,
          challenge: passkeyChallenge.challenge,
        });
        passkeyProof = {
          passkey_challenge: passkeyChallenge.challenge,
          passkey_response: response,
        };
      }
      const registration = await api<{ security_warning?: string | null }>(
        "/owner/windows/register",
        {
          method: "POST",
          body: JSON.stringify({
            ...credential,
            challenge: challenge.challenge,
            signature: proof.signature,
            ...(statusOverride?.mfa_policy === "passkey_totp"
              ? { code: codeOverride }
              : statusOverride?.passkey_registered && loginSecondFactor === "passkey"
                ? {} : { code: codeOverride }),
            ...passkeyProof,
            passkey_credential_id: selectedPasskeyId || undefined,
            totp_credential_id: selectedTotpId || undefined,
          }),
        },
        sessionToken,
      );
      setAuthenticationAuditWarning(
        registration.security_warning === "authentication_audit_unavailable",
      );
      const currentStatus = await api<OwnerStatus>("/owner/status");
      if (!currentStatus.windows_registered) {
        throw new Error("windows_binding_missing_after_registration");
      }
      setOwnerStatus(currentStatus);
      setTotp("");
      setWindowsSetupPending(false);
      setCredentialDialog(null);
      setSessionMethod("windows");
      return true;
    } catch (cause) {
      setError(`${text("windowsRegistrationFailed")} (${errorCode(cause)})`);
      return false;
    } finally {
      setWindowsBusy(false);
    }
  }

  async function addLocalPassword(event: FormEvent) {
    event.preventDefault();
    setCredentialDialogError("");
    setError("");
    if (newLocalPassword.normalize("NFC") !== confirmLocalPassword.normalize("NFC")) {
      setCredentialDialogError(text("passwordMismatch"));
      return;
    }
    setPasswordRegistrationBusy(true);
    try {
      const proof = preparedCredentialProof ?? await securityProof(passwordRegistrationCode);
      const reauthenticationProof = { ...proof };
      const passwordProof = reauthenticationProof.password as string | undefined;
      delete reauthenticationProof.password;
      const result = await api<{ security_warning?: string | null }>(
        "/owner/password",
        {
          method: "POST",
          body: JSON.stringify({
            ...reauthenticationProof,
            code: securityCode || undefined,
            password: newLocalPassword,
            password_proof: passwordProof,
          }),
        },
        token,
      );
      setAuthenticationAuditWarning(result.security_warning === "authentication_audit_unavailable");
      setOwnerStatus(await api<OwnerStatus>("/owner/status"));
      setNewLocalPassword("");
      setConfirmLocalPassword("");
      setPasswordRegistrationCode("");
      setSecurityCode("");
      setCredentialDialog(null);
      setSecurityPassword("");
    } catch (cause) {
      setPreparedCredentialProof(null);
      setSecurityCode("");
      setCredentialDialogError(
        `${text("addPasswordFailed")} (${errorCode(cause)})`
      );
    } finally {
      setPasswordRegistrationBusy(false);
    }
  }

  async function securityProof(codeOverride = securityCode): Promise<Record<string, unknown>> {
    const challenge = await api<{
      windows_challenge?: string;
      windows_credential_id?: string;
      passkey_challenge?: string;
      mfa_policy?: "totp" | "passkey" | "passkey_totp_any" | "passkey_totp";
    }>("/owner/security/reauth/challenge", {
      method: "POST",
      body: JSON.stringify({ passkey_credential_id: selectedPasskeyId || undefined }),
    }, token);
    let windowsProof: Record<string, unknown> = {};
    if (sessionMethod === "windows" && challenge.windows_challenge && challenge.windows_credential_id) {
      const proof = await invoke<{ signature: string }>("windows_hello_sign", {
        credentialId: challenge.windows_credential_id,
        challenge: challenge.windows_challenge,
      });
      windowsProof = {
        windows_challenge: challenge.windows_challenge,
        windows_signature: proof.signature,
      };
    }
    let passkeyProof: Record<string, unknown> = {};
    const policy = challenge.mfa_policy ?? ownerStatus?.mfa_policy;
    const needsPasskey = policy === "passkey"
      || policy === "passkey_totp"
      || (policy === "passkey_totp_any" && loginSecondFactor === "passkey");
    const needsTotp = policy === "totp"
      || policy === "passkey_totp"
      || (policy === "passkey_totp_any" && loginSecondFactor === "totp");
    if (needsPasskey && challenge.passkey_challenge) {
      const selected = ownerStatus?.passkeys?.find((item) => item.id === selectedPasskeyId);
      const response = await invoke<unknown>("passkey_authenticate", {
        credentialId: selected?.credential_id ?? "",
        challenge: challenge.passkey_challenge,
      });
      passkeyProof = {
        passkey_credential_id: selectedPasskeyId || undefined,
        passkey_challenge: challenge.passkey_challenge,
        passkey_response: response,
      };
    }
    return {
      ...(sessionMethod === "windows" ? windowsProof : { password: securityPassword }),
      ...passkeyProof,
      totp_credential_id: selectedTotpId || undefined,
      ...(needsTotp ? { code: codeOverride } : {}),
    };
  }

  async function prepareAdditionalPasskey() {
    setSecurityBusy(true);
    setCredentialDialogError("");
    try {
      if (restoreCredential) {
        const recovery = await api<{ credential_id: string; challenge: string }>(
          "/owner/security/passkeys/restore/challenge",
          {
            method: "POST",
            body: JSON.stringify({
              recovery_key: passkeyRecoveryKey.replace(/\s+/g, ""),
            }),
          },
          token,
        );
        const response = await invoke<unknown>("passkey_authenticate", {
          credentialId: recovery.credential_id,
          challenge: recovery.challenge,
        });
        setPreparedPasskeyRegistration({
          challenge: recovery.challenge,
          response,
          recoveryKey: passkeyRecoveryKey.replace(/\s+/g, ""),
        });
        return;
      }
      const registrationChallenge = await api<{ owner_id: string; challenge: string }>(
        "/owner/security/passkey/challenge", { method: "POST" }, token,
      );
      const response = await invoke<unknown>("passkey_register", {
        ownerId: registrationChallenge.owner_id,
        challenge: registrationChallenge.challenge,
      });
      setPreparedPasskeyRegistration({
        challenge: registrationChallenge.challenge,
        response,
      });
    } catch (cause) {
      setCredentialDialogError(
        `${text("credentialChangeFailed")} (${errorCode(cause)})`
      );
    } finally {
      setSecurityBusy(false);
    }
  }

  async function prepareAdditionalPasskeyProof() {
    setSecurityBusy(true);
    setCredentialDialogError("");
    try {
      const proof = await securityProof();
      delete proof.code;
      setPreparedCredentialProof(proof);
    } catch (cause) {
      setCredentialDialogError(
        `${text("credentialChangeFailed")} (${errorCode(cause)})`
      );
    } finally {
      setSecurityBusy(false);
    }
  }

  async function registerAdditionalPasskey() {
    setSecurityBusy(true);
    setCredentialDialogError("");
    try {
      if (!preparedPasskeyRegistration || !preparedCredentialProof) {
        throw new Error("security_reauth_required");
      }
      const result = await api<{ credential_id: string; recovery_key: string }>(
        preparedPasskeyRegistration.recoveryKey
          ? "/owner/security/passkeys/restore"
          : "/owner/security/passkeys",
        {
        method: "POST",
        body: JSON.stringify({
          ...preparedCredentialProof,
          code: securityCode || undefined,
          label: newPasskeyLabel,
          challenge: preparedPasskeyRegistration.challenge,
          response: preparedPasskeyRegistration.response,
          ...(preparedPasskeyRegistration.recoveryKey
            ? { recovery_key: preparedPasskeyRegistration.recoveryKey }
            : {}),
          new_policy: credentialTargetPolicy === "same"
            ? undefined
            : credentialTargetPolicy,
        }),
      }, token);
      setNewPasskeyLabel("");
      setPreparedPasskeyRegistration(null);
      setPreparedCredentialProof(null);
      setNewPasskeyRecoveryKey(result.recovery_key);
      setSecurityPassword("");
      setSecurityCode("");
      setOwnerStatus(await api<OwnerStatus>("/owner/status"));
      setToken("");
      setCredentialDialogStep(2);
      recordSecurityCheck(`${sessionMethod === "windows" ? "Windows Hello" : "Primary login"} + ${selectedSecurityMethod}`);
    } catch (cause) {
      setPreparedCredentialProof(null);
      setSecurityCode("");
      setCredentialDialogError(
        `${text("credentialChangeFailed")} (${errorCode(cause)})`
      );
    } finally {
      setSecurityBusy(false);
    }
  }

  async function prepareAdditionalTotp() {
    setSecurityBusy(true);
    setCredentialDialogError("");
    try {
      if (restoreCredential) {
        setNewTotpId(crypto.randomUUID());
        setNewTotpSecret(passkeyRecoveryKey.replace(/\s+/g, "").toUpperCase());
        setNewTotpUri("");
      } else {
        const result = await api<{ credential_id: string; secret: string; uri: string }>(
          "/owner/security/totp/options", { method: "POST" }, token,
        );
        setNewTotpId(result.credential_id);
        setNewTotpSecret(result.secret);
        setNewTotpUri(result.uri);
      }
      setCredentialDialogStep(1);
    } catch (cause) {
      setCredentialDialogError(
        `${text("credentialChangeFailed")} (${errorCode(cause)})`
      );
    } finally {
      setSecurityBusy(false);
    }
  }

  async function prepareAdditionalTotpProof() {
    setSecurityBusy(true);
    setCredentialDialogError("");
    try {
      const proof = await securityProof();
      delete proof.code;
      setPreparedCredentialProof(proof);
    } catch (cause) {
      setCredentialDialogError(
        `${text("credentialChangeFailed")} (${errorCode(cause)})`
      );
    } finally {
      setSecurityBusy(false);
    }
  }

  async function prepareCredentialProof() {
    setSecurityBusy(true);
    setCredentialDialogError("");
    try {
      const proof = await securityProof();
      delete proof.code;
      setPreparedCredentialProof(proof);
    } catch (cause) {
      setCredentialDialogError(
        `${text("credentialChangeFailed")} (${errorCode(cause)})`
      );
    } finally {
      setSecurityBusy(false);
    }
  }

  async function registerAdditionalTotp() {
    setSecurityBusy(true);
    setCredentialDialogError("");
    try {
      if (!preparedCredentialProof) throw new Error("security_reauth_required");
      await api("/owner/security/totps", {
        method: "POST",
        body: JSON.stringify({
          ...preparedCredentialProof,
          code: securityCode || undefined,
          label: newTotpLabel,
          credential_id: newTotpId,
          secret: newTotpSecret,
          confirmation_code: newTotpCode,
          restore_existing: restoreCredential,
          new_policy: credentialTargetPolicy === "same"
            ? undefined
            : credentialTargetPolicy,
        }),
      }, token);
      setNewTotpLabel("");
      setNewTotpUri("");
      setNewTotpId("");
      setNewTotpCode("");
      setPreparedCredentialProof(null);
      setSecurityPassword("");
      setSecurityCode("");
      setOwnerStatus(await api<OwnerStatus>("/owner/status"));
      setToken("");
      setCredentialDialogStep(2);
      recordSecurityCheck(`${sessionMethod === "windows" ? "Windows Hello" : "Primary login"} + ${selectedSecurityMethod}`);
    } catch (cause) {
      setPreparedCredentialProof(null);
      setSecurityCode("");
      setCredentialDialogError(
        `${text("credentialChangeFailed")} (${errorCode(cause)})`
      );
    } finally {
      setSecurityBusy(false);
    }
  }

  async function loadPasskeyRecoveryKey() {
    setSecurityBusy(true);
    setCredentialDialogError("");
    try {
      const result = await api<{ recovery_key: string }>(
        `/owner/security/passkeys/${pendingPasskeyRecoveryId}/recovery`,
        {
          method: "POST",
          body: JSON.stringify(await securityProof()),
        },
        token,
      );
      setNewPasskeyRecoveryKey(result.recovery_key);
      setSecurityPassword("");
      setSecurityCode("");
      setCredentialDialogStep(2);
    } catch (cause) {
      setCredentialDialogError(
        `${text("credentialChangeFailed")} (${errorCode(cause)})`
      );
    } finally {
      setSecurityBusy(false);
    }
  }

  async function removeCredential(kind: "passkey" | "totp", credentialId: string) {
    setSecurityBusy(true);
    setCredentialDialogError("");
    try {
      const proof = await securityProof();
      await api(`/owner/security/${kind === "passkey" ? "passkeys" : "totps"}/${credentialId}`, {
        method: "DELETE",
        body: JSON.stringify({ ...proof, credential_id: credentialId }),
      }, token);
      setSecurityPassword("");
      setSecurityCode("");
      const currentStatus = await api<OwnerStatus>("/owner/status");
      setOwnerStatus(currentStatus);
      setToken("");
      setCredentialDialog(null);
      setPendingRemoval(null);
      setPendingPasskeyRecoveryId("");
      recordSecurityCheck(`${sessionMethod === "windows" ? "Windows Hello" : "Primary login"} + ${selectedSecurityMethod}`);
    } catch (cause) {
      setError(`${text("credentialChangeFailed")} (${errorCode(cause)})`);
    } finally {
      setSecurityBusy(false);
    }
  }

  async function rotatePassword(event: FormEvent) {
    event.preventDefault();
    setSecurityBusy(true);
    setCredentialDialogError("");
    try {
      if (!preparedCredentialProof) throw new Error("security_reauth_required");
      await api("/owner/password/change", {
        method: "POST",
        body: JSON.stringify({
          ...preparedCredentialProof,
          code: securityCode || undefined,
          ...(sessionMethod === "windows" ? {} : { current_password: securityPassword }),
          new_password: changedPassword,
        }),
      }, token);
      setToken("");
      setOwnerStatus(await api<OwnerStatus>("/owner/status"));
      setSecurityPassword("");
      setSecurityCode("");
      setChangedPassword("");
      setCredentialDialog(null);
      recordSecurityCheck(`${sessionMethod === "windows" ? "Windows Hello" : "Primary login"} + ${selectedSecurityMethod}`);
    } catch (cause) {
      setPreparedCredentialProof(null);
      setSecurityCode("");
      setCredentialDialogError(
        `${text("passwordChangeFailed")} (${errorCode(cause)})`
      );
    } finally {
      setSecurityBusy(false);
    }
  }

  async function upgradeToThreeFactor() {
    setSecurityBusy(true);
    setError("");
    try {
      await api("/owner/security/mfa-policy", {
        method: "POST",
        body: JSON.stringify({
          ...(await securityProof()),
          new_policy: "passkey_totp",
        }),
      }, token);
      setToken("");
      setOwnerStatus(await api<OwnerStatus>("/owner/status"));
      recordSecurityCheck(
        `${sessionMethod === "windows" ? "Windows Hello" : "Primary login"} + ${selectedSecurityMethod}`
      );
    } catch (cause) {
      setError(`${text("credentialChangeFailed")} (${errorCode(cause)})`);
    } finally {
      setSecurityBusy(false);
    }
  }

  async function addPatient(event: FormEvent) {
    await submit(event, async () => {
      const current = creatingPatient ? undefined : patients.find((item) => item.id === selectedPatient);
      const currentCountry = current?.addresses[0]?.country;
      const country = patientCountry.trim() ? countryCode(patientCountry) : undefined;
      if (patientCountry.trim() && !country && patientCountry !== currentCountry) throw new Error("invalid_country");
      if (patientHouseNumber && !patientStreet) throw new Error("street_required");
      const oldPhone = current?.telecom.find((entry) => entry.system === "phone");
      const oldEmail = current?.telecom.find((entry) => entry.system === "email");
      const telecom = [
        ...(patientPhone ? [{ ...oldPhone, system: "phone", value: patientPhone }] : []),
        ...(patientEmail ? [{ ...oldEmail, system: "email", value: patientEmail }] : []),
        ...(current?.telecom.filter((entry) => entry !== oldPhone && entry !== oldEmail) ?? []),
      ];
      const firstAddress = current?.addresses[0];
      const existingLines = addressLines(firstAddress).remaining;
      const lines = [...(patientStreet ? [patientStreet] : []), ...(patientHouseNumber ? [patientHouseNumber] : []), ...existingLines];
      const hasAddress = patientStreet || patientHouseNumber || patientPostalCode || patientCity || patientCountry || existingLines.length;
      const unchangedAddress = firstAddress
        && JSON.stringify(lines) === JSON.stringify(firstAddress.line ?? [])
        && patientCity === (firstAddress.city ?? "")
        && patientPostalCode === (firstAddress.postalCode ?? "")
        && patientCountry === (firstAddress.country ?? "");
      const addresses = [
        ...(hasAddress ? [unchangedAddress ? firstAddress : {
          ...firstAddress,
          ...(lines.length ? { line: lines } : { line: undefined }),
          city: patientCity || undefined,
          postalCode: patientPostalCode || undefined,
          country: country ?? (patientCountry || undefined),
        }] : []),
        ...(current?.addresses.slice(1) ?? []),
      ];
      const patient = await api<PatientDto>(current ? `/patients/${current.id}` : "/patients", {
        method: current ? "PUT" : "POST",
        body: JSON.stringify({
          current_name: patientName,
          previous_names: patientPreviousNames.split("\n").map((name) => name.trim()).filter(Boolean),
          birth_date: patientBirthDate,
          gender: patientGender,
          telecom,
          addresses,
          synthetic: true,
        }),
      }, token);
      setPatients((current) => [...current.filter((record) => record.id !== patient.id), patient]);
      if (selectedPatientRef.current === (current?.id ?? "")) {
        selectPatient(patient.id);
        setCreatingPatient(false);
      }
    });
  }

  async function refreshCoverages(patientId = selectedPatient) {
    if (!patientId) {
      setCoverages([]);
      return;
    }
    const version = ++coverageVersion.current;
    const [records, dates] = await Promise.all([
      api<CoverageResource[]>(`/coverages?beneficiary_id=${encodeURIComponent(patientId)}`, {}, token),
      api<CoverageDates[]>(`/patients/${encodeURIComponent(patientId)}/coverage-dates`, {}, token),
    ]);
    if (version === coverageVersion.current && selectedPatientRef.current === patientId) {
      setCoverages(records);
      setCoverageDates(dates);
    }
  }

  async function addCoverage(event: FormEvent) {
    await submit(event, async () => {
      const country = countryCode(coverageCountry);
      if (!country) throw new Error("invalid_country");
      await api<CoverageResource>("/coverages", {
        method: "POST",
        body: JSON.stringify({
          synthetic: true,
          resource: {
            resourceType: "Coverage",
            status: "active",
            identifier: [{
              system: "urn:lifeledger:coverage:insurance-number",
              value: insuranceNumber,
            }],
            beneficiary: { reference: `Patient/${selectedPatient}` },
            payor: [{ display: coveragePayor }],
            extension: [{
              url: "urn:lifeledger:fhir:StructureDefinition:coverage-country",
              valueString: country,
            }],
          },
        }),
      }, token);
      setCoveragePayor("");
      setInsuranceNumber("");
      await refreshCoverages();
    });
  }

  async function deleteCoverage(coverageId: string) {
    setError("");
    try {
      await api(`/coverages/${coverageId}`, { method: "DELETE" }, token);
      await refreshCoverages();
    } catch {
      setError(text("error"));
    }
  }

  async function exportFhir() {
    setError("");
    try {
      const bundle = await api<{
        resourceType: "Bundle";
        type: "collection";
        entry: unknown[];
      }>("/export/fhir", {}, token);
      const contents = `${JSON.stringify(bundle, null, 2)}\n`;
      if (isTauri()) {
        const path = await save({
          defaultPath: "lifeledger-fhir-bundle.json",
          filters: [{ name: "FHIR JSON", extensions: ["json"] }],
        });
        if (path) await writeTextFile(path, contents);
      } else {
        const url = URL.createObjectURL(new Blob([contents], { type: "application/fhir+json" }));
        const link = document.createElement("a");
        link.href = url;
        link.download = "lifeledger-fhir-bundle.json";
        link.click();
        URL.revokeObjectURL(url);
      }
    } catch {
      setError(text("error"));
    }
  }

  async function previewFhirImport(event: FormEvent) {
    event.preventDefault();
    if (!fhirFile) return;
    setError("");
    setFhirSummary(undefined);
    if (fhirFile.size > MAX_FHIR_IMPORT_BYTES) {
      setError(text("fhirImportFileTooLarge"));
      return;
    }
    setFhirImportBusy(true);
    try {
      const content = await fhirFile.text();
      const preview = await api<FhirImportPreview>("/import/fhir/preview", {
        method: "POST",
        body: JSON.stringify({ content }),
      }, token);
      setFhirPreview(preview);
      setFhirActions(Object.fromEntries(preview.resources.map((item) => [
        item.key,
        item.deduplicate ? { action: "skip" } : item.matches.length ? undefined : { action: "new" },
      ])));
    } catch (failure) {
      const code = failure instanceof Error ? ` (${failure.message})` : "";
      setError(`${text("fhirImportFailed")}${code}`);
    } finally {
      setFhirImportBusy(false);
    }
  }

  async function commitFhirImport() {
    if (!fhirPreview) return;
    setError("");
    setFhirImportBusy(true);
    try {
      const decisions = fhirPreview.resources.map((item) => {
        const choice = fhirActions[item.key];
        if (!choice) throw new Error("import_decision_required");
        const target = item.matches.find((match) => match.id === choice.target_id);
        const fields = choice.action === "merge" && target
          ? target.field_options
            .filter((field) => choice.fieldDecisions?.[field.path] === "import")
            .map((field) => field.path)
          : [];
        return {
          candidate_key: item.key,
          action: choice.action,
          ...(choice.target_id ? { target_id: choice.target_id } : {}),
          fields,
        };
      });
      const summary = await api<FhirImportSummary>("/import/fhir/commit", {
        method: "POST",
        body: JSON.stringify({ preview_id: fhirPreview.preview_id, decisions }),
      }, token);
      setFhirSummary(summary);
      setFhirPreview(undefined);
      setFhirActions({});
      setFhirFile(undefined);
      if (fhirFileInput.current) fhirFileInput.current.value = "";
      try {
        await refreshPatients();
        if (selectedPatientRef.current) {
          await Promise.all([refreshTimeline(), refreshCoverages()]);
        }
      } catch {
        setError(text("fhirImportRefreshFailed"));
      }
    } catch (failure) {
      const code = failure instanceof Error ? ` (${failure.message})` : "";
      setError(failure instanceof Error && failure.message === "import_patient_mismatch"
        ? text("fhirImportPatientMismatch")
        : `${text("fhirImportFailed")}${code}`);
      setFhirPreview(undefined);
      setFhirActions({});
    } finally {
      setFhirImportBusy(false);
    }
  }

  async function refreshTimeline(patientId = selectedPatient) {
    if (!patientId || patientId !== selectedPatientRef.current) return;
    const version = ++timelineVersion.current;
    const entries = await api<TimelineEntry[]>(
      `/patients/${patientId}/timeline`,
      {},
      token,
    );
    if (version === timelineVersion.current && selectedPatientRef.current === patientId) {
      setTimeline(entries);
    }
  }

  async function addMedication(event: FormEvent) {
    await submit(event, async () => {
      await api(`/patients/${selectedPatient}/medication-statements`, {
        method: "POST",
        body: JSON.stringify({
          patient_id: selectedPatient,
          medication_text: medicationName,
          effective_datetime: new Date().toISOString(),
          synthetic: true,
        }),
      }, token);
      setMedicationName("");
      try {
        await refreshTimeline();
      } catch {
        setError(text("savedRefreshFailed"));
      }
    });
  }

  async function addDocument(event: FormEvent) {
    await submit(event, async () => {
      if (!documentFile) throw new Error("missing_file");
      if (documentFile.size > 100 * 1024 * 1024) throw new Error("document_too_large");
      const contentType = documentContentType(documentFile);
      if (!contentType) throw new Error("unsupported_file");
      const content = base64(new Uint8Array(await documentFile.arrayBuffer()));
      await api(`/patients/${selectedPatient}/documents`, {
        method: "POST",
        body: JSON.stringify({
          patient_id: selectedPatient,
          title: documentTitleForContentType(
            documentTitle || documentFile.name, contentType
          ),
          content_type: contentType,
          content_base64: content,
          synthetic: true,
        }),
      }, token);
      setDocumentTitle("");
      setDocumentFile(undefined);
      if (documentInput.current) documentInput.current.value = "";
      try {
        await refreshTimeline();
      } catch {
        setError(text("savedRefreshFailed"));
      }
    });
  }

  async function createBackup(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBackupError("");
    setBackupStatus("");
    if (!strongPassword(backupPassword)) {
      setBackupError(text("backupPasswordInvalid"));
      return;
    }
    if (
      ownerStatus?.credential_kind === "recovery"
      && !ownerStatus.additional_password_registered
      && !backupRecoveryAcknowledged
    ) {
      setBackupError(text("backupRecoveryConfirmationRequired"));
      return;
    }
    if (replacementBackup && !isTauri()) {
      setBackupError(text("replacementDesktopOnly"));
      return;
    }
    setSavingBackup(true);
    try {
      const create = async () => {
        const result = await api<{ backup_base64: string }>("/backup", {
          method: "POST",
          body: JSON.stringify({
            passphrase: backupPassword,
            recovery_secret_confirmed: backupRecoveryAcknowledged,
          }),
        }, token);
        return result.backup_base64;
      };
      if (isTauri()) {
        const defaultPath = backupDirectory
          ? `${backupDirectory}\\${backupFilename(new Date())}`
          : backupFilename(new Date());
        const path = await save({
          defaultPath,
          filters: [{ name: "LifeLedger Backup", extensions: ["llbackup"] }],
        });
        if (path !== null) {
          await api("/backup/file", {
            method: "POST",
            body: JSON.stringify({
              passphrase: backupPassword,
              path,
              recovery_secret_confirmed: backupRecoveryAcknowledged,
            }),
          }, token);
          const verification = await api<{
            size_bytes: number;
            sha256: string;
          }>("/backup/file/verify", {
            method: "POST",
            body: JSON.stringify({ passphrase: backupPassword, path }),
          }, token);
          setBackupStatus(
            `${text("backupVerified")} ${path} (${verification.size_bytes.toLocaleString(locale)} B)`
          );
          setBackupDialog(null);
          await api<BackupEntry>("/backup/saved", {
            method: "POST",
            body: JSON.stringify({
              path,
              passphrase: backupPassword,
              sha256: verification.sha256,
            }),
          }, token);
          void scanBackupDirectory();
        }
        if (path === null) setBackupStatus(text("backupCancelled"));
        if (path !== null) {
          setBackupRecoveryAcknowledged(false);
          ++historyVersion.current;
          try {
            const verification = await api<{
              size_bytes: number;
              sha256: string;
            }>("/backup/file/verify", {
              method: "POST",
              body: JSON.stringify({ passphrase: backupPassword, path }),
            }, token);
            if (!verification.sha256) throw new Error("backup_verification_missing");
          } catch {
            setHistoryError(true);
            setBackupError(text("backupRecordFailed"));
            return;
          }
          try {
            const entries = await api<BackupEntry[]>("/backup/history", {}, token);
            setBackupHistory(entries);
            setHistoryError(false);
            setNow(Date.now());
          } catch {
            setHistoryError(true);
          }
        }
      } else {
        const content = await create();
        const link = document.createElement("a");
        link.href = URL.createObjectURL(new Blob([content], { type: "text/plain" }));
        link.download = backupFilename(new Date());
        link.click();
        setBackupRecoveryAcknowledged(false);
        window.setTimeout(() => URL.revokeObjectURL(link.href), 60_000);
        setBackupStatus(text("backupDownloadStarted"));
      }
    } catch {
      setBackupError(text("backupSaveFailed"));
    } finally {
      setSavingBackup(false);
    }
  }

  async function restoreBackup(event: FormEvent, file?: File) {
    event.preventDefault();
    setBackupStatus("");
    setBackupError("");
    setReplacementBusy(true);
    try {
      if ((!isTauri() && !file) || (isTauri() && !backupFilePath) || !validPasswordLength(restorePassword)) throw new Error("invalid_backup_input");
      const backupBase64 = isTauri() ? backupFilePath : (await file!.text()).trim();
      await api(isTauri() ? "/backup/file/validate" : "/backup/validate", {
        method: "POST",
        body: JSON.stringify(isTauri() ? {
          passphrase: restorePassword, path: backupBase64,
        } : {
          passphrase: restorePassword,
          backup_base64: backupBase64,
        }),
      }, token);
      setReplacementBackup(backupBase64);
      setReplacementConfirmed(false);
      setPreparedBackupProof(null);
      setReplacementCode("");
    } catch (cause) {
      setBackupError(`${text("recoveryFailed")} (${errorCode(cause)})`);
    } finally {
      setReplacementBusy(false);
    }
  }

  async function chooseBackupFile() {
    try {
      const path = await open({
        multiple: false,
        filters: [{ name: "LifeLedger Backup", extensions: ["llbackup"] }],
      });
      if (typeof path === "string") setBackupFilePath(path);
    } catch {
      setBackupError(text("recoveryFailed"));
    }
  }

  async function chooseBackupDirectory() {
    try {
      const path = await open({ directory: true, multiple: false });
      if (typeof path === "string") {
        setBackupDirectory(path);
        window.localStorage.setItem("lifeledger.backup-directory", path);
        await scanBackupDirectory(path);
      }
    } catch (cause) {
      setBackupError(`${text("backupDirectoryUnavailable")} (${errorCode(cause)})`);
    }
  }

  async function scanBackupDirectory(path = backupDirectory) {
    if (!isTauri() || !path) return;
    setBackupScanBusy(true);
    setBackupError("");
    try {
      const candidates = await invoke<Array<{ path: string }>>(
        "list_backup_files",
        { path },
      );
      setBackupCandidates(Array.isArray(candidates) ? candidates : []);
      if (!candidates?.length) setBackupStatus(text("backupDirectoryEmpty"));
    } catch (cause) {
      setBackupCandidates([]);
      setBackupError(`${text("backupDirectoryUnavailable")} (${errorCode(cause)})`);
    } finally {
      setBackupScanBusy(false);
    }
  }

  async function showDocument(resource: FhirResource) {
    try {
      const attachment = getDocumentAttachment(resource);
      if (attachment) {
        setSelectedDocument(attachment);
        return;
      }
      const loaded = await api<FhirResource>(`/documents/${resource.id}`, {}, token);
      const result = getDocumentAttachment(loaded);
      if (!result) throw new Error("document_unavailable");
      setSelectedDocument(result);
    } catch {
      setError(text("documentPreviewFailed"));
    }
  }

  async function replaceBackup(event: FormEvent) {
    event.preventDefault();
    setBackupError("");
    setReplacementBusy(true);
    try {
      if (!preparedBackupProof) throw new Error("security_reauth_required");
      await api(isTauri() ? "/backup/file/replace" : "/backup/replace", {
        method: "POST",
        body: JSON.stringify(isTauri() ? {
          passphrase: restorePassword,
          path: replacementBackup,
          ...preparedBackupProof,
          ...(ownerStatus?.mfa_policy === "passkey_totp"
            ? { code: replacementCode }
            : preparedBackupProof.passkey_challenge ? {} : { code: replacementCode }),
        } : {
          passphrase: restorePassword,
          backup_base64: replacementBackup,
          ...preparedBackupProof,
          ...(ownerStatus?.mfa_policy === "passkey_totp"
            ? { code: replacementCode }
            : preparedBackupProof.passkey_challenge ? {} : { code: replacementCode }),
        }),
      }, token);
      if (isTauri()) {
        try {
          const candidates = await invoke<Array<{ path: string }>>(
            "list_backup_files",
            { path: replacementBackup },
          );
          setPendingRestoreCatalog({
            paths: candidates.map((item) => item.path),
            passphrase: restorePassword,
          });
        } catch {
          setHistoryError(true);
        }
      }
      setToken("");
      setAuthenticationAuditWarning(false);
      ++patientVersion.current;
      ++timelineVersion.current;
      ++coverageVersion.current;
      selectedPatientRef.current = "";
      setPatients([]);
      setCoverages([]);
      setCoverageDates([]);
      setSelectedPatient("");
      newPatient();
      setTimeline([]);
      setSelectedDocument(undefined);
      setBackupPassword("");
      setRestorePassword("");
      setReplacementBackup("");
      setBackupFilePath("");
      setReplacementPassword("");
      setReplacementCode("");
      setPreparedBackupProof(null);
      setBackupDialog(null);
      setSelectedBackup(null);
      setPendingBackupRemoval(null);
      setReplacementConfirmed(false);
      setBackupError("");
      setLoginMethod(null);
      setPassword("");
      setTotp("");
      setRecoveryStatus(text("recoverySucceeded"));
      try {
        setOwnerStatus(await api<OwnerStatus>("/owner/status"));
      } catch (cause) {
        setError(`${text("error")} (${errorCode(cause)})`);
      }
    } catch (cause) {
      setPreparedBackupProof(null);
      setReplacementCode("");
      setBackupError(`${text("replacementFailed")} (${errorCode(cause)})`);
    } finally {
      setReplacementBusy(false);
    }
  }

  async function prepareBackupReplacementProof() {
    setBackupError("");
    setReplacementBusy(true);
    try {
      let helloProof: Record<string, unknown> = {};
      let passkeyProof: Record<string, unknown> = {};
      if (
        ownerStatus?.passkey_registered
        && (ownerStatus.mfa_policy !== "passkey_totp_any"
          || loginSecondFactor === "passkey")
      ) {
        const challenge = await api<{ credential_id: string; challenge: string }>(
          "/backup/passkey/challenge",
          {
            method: "POST",
            body: JSON.stringify({ passkey_credential_id: selectedPasskeyId || undefined }),
          },
          token,
        );
        const response = await invoke<unknown>("passkey_authenticate", {
          credentialId: challenge.credential_id,
          challenge: challenge.challenge,
        });
        passkeyProof = {
          passkey_credential_id: selectedPasskeyId || undefined,
          passkey_challenge: challenge.challenge,
          passkey_response: response,
        };
      }
      if (sessionMethod === "windows") {
        const challenge = await api<{ credential_id: string; challenge: string }>(
          "/backup/windows/challenge", { method: "POST" }, token,
        );
        const proof = await invoke<{ signature: string }>("windows_hello_sign", {
          credentialId: challenge.credential_id, challenge: challenge.challenge,
        });
        helloProof = {
          challenge: challenge.challenge,
          signature: proof.signature,
        };
      }
      setPreparedBackupProof({
        ...(sessionMethod === "windows"
          ? helloProof
          : { password: replacementPassword }),
        ...passkeyProof,
        totp_credential_id: selectedTotpId || undefined,
      });
      setReplacementCode("");
    } catch (cause) {
      setPreparedBackupProof(null);
      setBackupError(`${text("replacementFailed")} (${errorCode(cause)})`);
    } finally {
      setReplacementBusy(false);
    }
  }

  async function recoverBackup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fileInput = form.elements.namedItem("recoveryFile");
    const file = fileInput instanceof HTMLInputElement ? fileInput.files?.[0] : undefined;
    setError("");
    setRecoveryStatus("");
    if ((!isTauri() && !file) || (isTauri() && !backupFilePath) || !validPasswordLength(backupPassword)) {
      setError(text("recoveryInputInvalid"));
      return;
    }
    setRecovering(true);
    try {
      await api(isTauri() ? "/backup/file/recover" : "/backup/recover", {
        method: "POST",
        body: JSON.stringify(isTauri() ? {
          passphrase: backupPassword, path: backupFilePath,
        } : {
          passphrase: backupPassword,
          backup_base64: (await file!.text()).trim(),
        }),
      });
      if (isTauri()) {
        try {
          const candidates = await invoke<Array<{ path: string }>>(
            "list_backup_files",
            { path: backupFilePath },
          );
          setPendingRestoreCatalog({
            paths: candidates.map((item) => item.path),
            passphrase: backupPassword,
          });
        } catch {
          setHistoryError(true);
        }
      }
      setBackupPassword("");
      setRestorePassword("");
      setReplacementBackup("");
      setBackupFilePath("");
      setReplacementPassword("");
      setReplacementCode("");
      form.reset();
      setOwnerStatus(await api<OwnerStatus>("/owner/status"));
      setLoginMethod(null);
      setPassword("");
      setTotp("");
      setRecoveryStatus(text("recoverySucceeded"));
    } catch (error) {
      setError(error instanceof Error && error.message === "recovery_database_not_empty"
        ? text("recoveryNotEmpty") : text("recoveryFailed"));
    } finally {
      setRecovering(false);
    }
  }

  async function resetSyntheticDatabase() {
    if (!window.confirm(text("resetSyntheticConfirm"))) return;
    setResettingDatabase(true);
    setError("");
    setRecoveryStatus("");
    try {
      await api("/system/reset-synthetic-database", {
        method: "POST",
        body: JSON.stringify({ confirmation: "DISCARD_SYNTHETIC_DATA" }),
      });
      setOwnerStatus(await api<OwnerStatus>("/owner/status"));
      setLastSecurityCheck(null);
      window.localStorage.removeItem("lifeledger.last-security-check");
      setPassword("");
      setTotp("");
      setNewLocalPassword("");
      setConfirmLocalPassword("");
      setPasswordRegistrationCode("");
      setLoginMethod(null);
      setWindowsSetupPending(false);
      setRecoveryStatus(text("resetSyntheticSucceeded"));
    } catch {
      setError(text("resetSyntheticFailed"));
    } finally {
      setResettingDatabase(false);
    }
  }

  async function eraseRevokedDevice() {
    if (!window.confirm(locale === "de"
      ? "Das Gerät ist authentifiziert widerrufen. Lokale Datenbank, Dokumente und Marmot-Zustand kryptografisch unbrauchbar machen und eine neue Datenbank vorbereiten?"
      : "This device is authentically revoked. Destroy the local database, documents and Marmot state and prepare a new database?")) return;
    try {
      await api("/system/reset-revoked-device", {
        method: "POST",
        body: JSON.stringify({ confirmation: "ERASE_REVOKED_DEVICE" }),
      }, token);
      clearLocalSession();
      setRecoveryStatus(locale === "de"
        ? "Widerruf bestätigt. Lokale Daten wurden unbrauchbar gemacht; ein neues leeres Setup ist verfügbar."
        : "Revocation confirmed. Local data was made unusable; a new empty setup is available.");
      setOwnerStatus(await api<OwnerStatus>("/owner/status"));
    } catch (cause) {
      setError(locale === "de"
        ? `Löschen des widerrufenen Geräts fehlgeschlagen (${String((cause as Error).message)}).`
        : `Failed to erase the revoked device (${String((cause as Error).message)}).`);
    }
  }

  async function resetLocalDevice() {
    if (!window.confirm(locale === "de"
      ? "Diesen LifeLedger-Client vollständig zurücksetzen? Das Gerät wird zuerst im aktiven Nostr/Marmot-Sync gesperrt. Danach werden lokale Daten, Dokumente, Schlüssel und Konfigurationen gelöscht. Dieser Vorgang kann nicht rückgängig gemacht werden."
      : "Reset this LifeLedger client completely? The device is revoked from the active Nostr/Marmot sync first, then local data, documents, keys and configuration are deleted. This cannot be undone.")) return;
    setResettingDatabase(true);
    try {
      await api("/system/reset-local-device", {
        method: "POST",
        body: JSON.stringify({
          ...(await securityProof()),
          confirmation: "RESET_LOCAL_CLIENT",
        }),
      }, token);
      clearLocalSession();
      setRecoveryStatus(locale === "de"
        ? "Lokaler Client wurde gesperrt und vollständig zurückgesetzt. LifeLedger ist jetzt für eine neue Einrichtung bereit."
        : "Local client revoked and reset. LifeLedger is ready for a new setup.");
      setOwnerStatus(await api<OwnerStatus>("/owner/status"));
    } catch (cause) {
      setError(locale === "de"
        ? `Lokaler Reset fehlgeschlagen (${String((cause as Error).message)}).`
        : `Local reset failed (${String((cause as Error).message)}).`);
    } finally {
      setResettingDatabase(false);
    }
  }

  function clearLocalSession() {
    setToken("");
    setSessionExpiresAt(null);
    setTrustGate("unchecked");
    setDeviceRevoked(false);
    setPassword("");
    setTotp("");
    setNewLocalPassword("");
    setConfirmLocalPassword("");
    setPasswordRegistrationCode("");
    setLoginMethod(null);
    setWindowsSetupPending(false);
    ++patientVersion.current;
    ++timelineVersion.current;
    ++coverageVersion.current;
    selectedPatientRef.current = "";
    setPatients([]);
    setCoverages([]);
    setCoverageDates([]);
    setSelectedPatient("");
    newPatient();
    setTimeline([]);
    setSelectedDocument(undefined);
    setBackupStatus("");
    setBackupError("");
    setBackupPassword("");
    setRestorePassword("");
    setReplacementBackup("");
    setReplacementPassword("");
    setReplacementCode("");
  }

  const blockSensitiveView = useCallback((reason: string) => {
    setTrustGate("blocked");
    setDeviceRevoked(reason === "device_authorization_revoked");
    setTrustError(locale === "de"
      ? "Das Gerät wurde während der Sitzung entkoppelt. Patientendaten und Dokumentvorschauen sind sofort gesperrt."
      : "This device was revoked during the session. Patient data and document previews are immediately locked.");
    ++patientVersion.current;
    ++timelineVersion.current;
    ++coverageVersion.current;
    selectedPatientRef.current = "";
    setPatients([]);
    setCoverages([]);
    setCoverageDates([]);
    setSelectedPatient("");
    newPatient();
    setTimeline([]);
    setSelectedDocument(undefined);
    setBackupHistory(null);
    setBackupStatus("");
    setBackupPassword("");
    setRestorePassword("");
  }, [locale]);

  async function lock() {
    try {
      await api("/owner/lock", { method: "POST" }, token);
    } finally {
      clearLocalSession();
      try {
        setOwnerStatus(await api<OwnerStatus>("/owner/status"));
      } catch {
        setError(text("error"));
      }
    }
  }

  async function exitApplication() {
    setMenuOpen(false);
    if (isTauri()) {
      await getCurrentWindow().close();
    }
  }

  async function deleteBackup(entry: BackupEntry) {
    try {
      const proof = await securityProof();
      await api("/backup/history", {
        method: "DELETE",
        body: JSON.stringify({ path: entry.path, ...proof }),
      }, token);
      const entries = await api<BackupEntry[]>("/backup/history", {}, token);
      setBackupHistory(entries);
      ++historyVersion.current;
    } catch {
      setBackupError(text("deleteBackupFailed"));
      return;
    }
    setPendingBackupRemoval(null);
    setBackupDialog(null);
  }

  async function catalogRestoredBackups(sessionToken: string) {
    if (!pendingRestoreCatalog) return;
    try {
      const entries = await api<BackupEntry[]>("/backup/file/catalog", {
        method: "POST",
        body: JSON.stringify(pendingRestoreCatalog),
      }, sessionToken);
      const current = new Set(
        (await api<BackupEntry[]>("/backup/history", {}, sessionToken))
          .map((entry) => entry.path)
      );
      for (const entry of entries) {
        if (!current.has(entry.path)) {
          const verification = await api<{ sha256: string }>(
            "/backup/file/verify",
            {
              method: "POST",
              body: JSON.stringify({
                path: entry.path,
                passphrase: pendingRestoreCatalog.passphrase,
              }),
            },
            sessionToken,
          );
          await api("/backup/saved", {
            method: "POST",
            body: JSON.stringify({
              path: entry.path,
              passphrase: pendingRestoreCatalog.passphrase,
              sha256: verification.sha256,
            }),
          }, sessionToken);
        }
      }
      setNow(Date.now());
      setBackupHistory(await api<BackupEntry[]>("/backup/history", {}, sessionToken));
    } catch {
      setHistoryError(true);
    } finally {
      setPendingRestoreCatalog(null);
    }
  }

  function selectRestoreBackup(entry: BackupEntry) {
    setSelectedBackup(entry);
    setBackupFilePath(entry.path);
    setBackupDialog("restore");
  }

  useEffect(() => {
    if (token && selectedPatient) {
      refreshTimeline().catch(() => setError(text("error")));
      refreshCoverages().catch(() => setError(text("error")));
    } else {
      setCoverages([]);
    }
  }, [token, selectedPatient]);

  const latestBackup = backupHistory?.[0];
  const age = latestBackup ? backupAge(latestBackup.saved_at, now) : null;
  const activeLoginMethod = loginMethod ?? (
    ownerStatus?.credential_kind === "recovery"
      ? isTauri() && ownerStatus.windows_registered
        ? "windows" : ownerStatus.additional_password_registered ? "password" : "recovery"
      : "password"
  );
  const chooseFactor = (value: string) => {
    setPreparedBackupProof(null);
    setReplacementCode("");
    const [kind, id] = value.split(":");
    if (kind === "passkey") {
      setLoginSecondFactor("passkey");
      setSelectedPasskeyId(id);
    } else if (kind === "totp") {
      setLoginSecondFactor("totp");
      setSelectedTotpId(id);
    }
  };
  const closeCredentialDialog = () => {
    setCredentialDialog(null);
    setPendingRemoval(null);
    setCredentialDialogStep(0);
    setPreparedCredentialProof(null);
    setCredentialDialogError("");
    setSecurityPassword("");
    setSecurityCode("");
    setPreparedPasskeyRegistration(null);
    setNewPasskeyRecoveryKey("");
    setPasskeyRecoveryKey("");
    setRestoreCredential(false);
    setNewLocalPassword("");
    setConfirmLocalPassword("");
    setChangedPassword("");
    setNewPasskeyLabel("");
    setNewTotpLabel("");
    setNewTotpCode("");
    setNewTotpId("");
    setNewTotpSecret("");
    setNewTotpUri("");
  };
  const closeBackupDialog = () => {
    setBackupDialog(null);
    setSelectedBackup(null);
    setPendingBackupRemoval(null);
    setBackupError("");
    setBackupFilePath("");
    setBackupPassword("");
    setRestorePassword("");
    setReplacementBackup("");
    setReplacementPassword("");
    setReplacementCode("");
    setPreparedBackupProof(null);
    setReplacementConfirmed(false);
  };
  const factorOptions = [
    ...(ownerStatus?.passkeys ?? []).slice().sort((left, right) =>
      left.created_at.localeCompare(right.created_at)
    ).map((item) => ({
      kind: "passkey" as const,
      id: item.id,
      label: `${text("factorPasskey")}: ${item.label}`,
    })),
    ...(ownerStatus?.totps ?? []).slice().sort((left, right) =>
      left.created_at.localeCompare(right.created_at)
    ).map((item) => ({
      kind: "totp" as const,
      id: item.id,
      label: `${text("factorTotp")}: ${item.label}`,
    })),
  ];
  const secondFactorValue =
    `${loginSecondFactor}:${loginSecondFactor === "passkey" ? selectedPasskeyId : selectedTotpId}`;
  const thirdFactorOptions = factorOptions.filter(
    (item) => item.kind !== loginSecondFactor
  );
  const thirdFactorValue = loginSecondFactor === "passkey"
    ? `totp:${selectedTotpId}`
    : `passkey:${selectedPasskeyId}`;
  const currentTotpRequired = ownerStatus?.mfa_policy === "totp"
    || ownerStatus?.mfa_policy === "passkey_totp"
    || (ownerStatus?.mfa_policy === "passkey_totp_any"
      && loginSecondFactor === "totp");
  const showCredentialReauthFields = !preparedCredentialProof && (
    credentialDialog === "totp"
      ? credentialDialogStep === 1
      : credentialDialogStep === 0
        && (
          credentialDialog !== "passkey"
          || Boolean(preparedPasskeyRegistration)
        )
  );

  return (
    <main className={`workspace-${workspace}`}>
      <header className="topbar">
        <div>
          <h1>{text("title")}</h1>
          <p>{text("subtitle")}</p>
        </div>
        <div className="top-actions">
          <label className="visually-hidden" htmlFor="locale">Language</label>
          <select id="locale" value={locale} onChange={(event) => setLocale(event.target.value as Locale)}>
            <option value="de">Deutsch</option>
            <option value="en">English</option>
          </select>
          {token && <div className="menu-wrap">
            <button
              type="button"
              className="icon-button"
              aria-label={text("menu")}
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen((value) => !value)}
            >
              ☰
            </button>
            {menuOpen && <nav className="app-menu" aria-label={text("mainNavigation")}>
              <button type="button" onClick={() => { setWorkspace("main"); setMenuOpen(false); }}>
                {text("patientHome")}
              </button>
              <button type="button" onClick={() => { setWorkspace("settings"); setMenuOpen(false); }}>
                {text("settings")}
              </button>
              <button type="button" onClick={() => { setMenuOpen(false); void lock(); }}>
                {text("logout")}
              </button>
              <button type="button" onClick={() => void exitApplication()}>
                {text("exit")}
              </button>
            </nav>}
          </div>}
        </div>
      </header>

      <p className="warning" role="note">{text("syntheticWarning")}</p>
      {lastSecurityCheck && ownerStatus?.owner_confirmed && (
        <p className="security-status" aria-label={text("lastSecurityCheck")}>
          <strong>{text("lastSecurityCheck")}:</strong>{" "}
          {lastSecurityCheck.method} · {new Date(lastSecurityCheck.at).toLocaleString(locale)}
        </p>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {token && sessionExpiresAt && (() => {
        const remaining = Math.round((new Date(sessionExpiresAt).getTime() - now) / 60000);
        return remaining <= 5 ? (
          <p className="warning" role="alert">
            {locale === "de"
              ? `Die Sitzung läuft in etwa ${Math.max(0, remaining)} Minuten ab. Bitte danach erneut anmelden.`
              : `This session expires in about ${Math.max(0, remaining)} minutes. Sign in again afterward.`}
          </p>
        ) : null;
      })()}
      {token && trustGate === "blocked" && (
        <section className="card narrow" role="alert">
          <h2>{locale === "de" ? "Gerätezugriff geprüft: Daten gesperrt" : "Device access checked: data locked"}</h2>
          <p>{trustError}</p>
          <button type="button" onClick={() => void verifyTrustBeforeData(token)}>
            {locale === "de" ? "Geräteprüfung erneut versuchen" : "Retry device verification"}
          </button>
          {deviceRevoked && <button type="button" onClick={() => setPairingRecoveryOpen(true)}>
            {locale === "de"
              ? "Gerät mit neuer Epoche erneut koppeln"
              : "Pair device again with a new epoch"}
          </button>}
          {deviceRevoked && <button type="button" className="danger" onClick={() => void eraseRevokedDevice()}>
            {locale === "de"             ? "Lokale Daten dieses Geräts unbrauchbar machen" : "Destroy data of this device"}
          </button>}
        </section>
      )}
      {token && trustGate === "unchecked" && (
        <section className="card narrow" role="status">
          <h2>{locale === "de"
            ? "Gerätezugriff wird geprüft"
            : "Checking device access"}</h2>
          <p>{locale === "de"
            ? "Die lokale Gerätefreigabe und der Nostr/Marmot-Status werden geprüft. Sensible Daten bleiben bis zum Abschluss gesperrt."
            : "Local device authorization and Nostr/Marmot state are being checked. Sensitive data remains locked until complete."}</p>
          <button type="button" onClick={() => void verifyTrustBeforeData(token)}>
            {locale === "de" ? "Prüfung erneut starten" : "Restart check"}
          </button>
        </section>
      )}
        {token && pairingRecoveryOpen && <dialog open className="wizard-dialog pairing-dialog">
          <header className="dialog-header">
            <div>
              <p className="eyebrow">LifeLedger Sync</p>
              <h2>{locale === "de" ? "Gerät neu koppeln" : "Pair device again"}</h2>
            </div>
            <button
              type="button"
              className="icon-button"
              aria-label={locale === "de" ? "Schließen" : "Close"}
              onClick={() => setPairingRecoveryOpen(false)}
            >×</button>
          </header>
          <div className="dialog-body">
            <DevicePairing
              locale={locale}
              token={token}
              securityProof={securityProof}
              reauthFields={<>
                {sessionMethod !== "windows" && <label>
                  {text(sessionMethod === "recovery" ? "recoveryLogin" : "currentPassword")}
                  <PasswordInput normalize value={securityPassword}
                    onChange={setSecurityPassword}
                    errorMessage={text("passwordLengthError")} />
                </label>}
                {(ownerStatus?.mfa_policy === "totp"
                  || ownerStatus?.mfa_policy === "passkey_totp"
                  || (ownerStatus?.mfa_policy === "passkey_totp_any" && loginSecondFactor === "totp")) &&
                  <label>{text("freshTotp")}
                    <input inputMode="numeric" pattern="[0-9]{6}" value={securityCode}
                      onChange={(event) => setSecurityCode(event.target.value)} />
                  </label>}
              </>}
              onPaired={async () => {
                await verifyTrustBeforeData(token, true);
              }}
              onCompleted={() => setPairingRecoveryOpen(false)}
              onInitialImportCompleted={async () => {
                await refreshPatients(token);
                await Promise.all([refreshTimeline(), refreshCoverages()]);
              }}
            />
          </div>
        </dialog>}
      {!token && trustError && <p className="warning recoverable-warning" role="status">{trustError}</p>}
      {token && authenticationAuditWarning && <p className="warning" role="alert">{text("authenticationAuditWarning")}</p>}
      {token && trustGate === "authorized" && <SyncWorker token={token} locale={locale} manualChanges={manualSyncChanges} refresh={async () => {
        await refreshPatients();
        await Promise.all([refreshTimeline(), refreshCoverages()]);
      }} onAuthorizationFailure={blockSensitiveView} />}
      {recoveryStatus && <p role="status">{recoveryStatus}</p>}
      {token && historyError && <p className="error" role="alert">{text("backupHistoryFailed")}</p>}
      {token && backupHistory && !historyError && (
        !latestBackup ? <p className="warning" role="note">{text("backupNever")}</p>
          : age === "future" || age === "invalid" ? <p className="warning" role="note">{text("backupClockWarning")}</p>
            : backupOverdue(latestBackup.saved_at, now) && <p className="warning" role="note">{text("backupReminder").replace("{days}", String(age))}</p>
      )}

      {!token && ownerStatus?.reset_required && (
        <section className="card narrow">
          <h2>{text("resetSyntheticTitle")}</h2>
          <p className="warning" role="note">{text("resetSyntheticWarning")}</p>
          <button type="button" className="secondary" disabled={resettingDatabase} onClick={resetSyntheticDatabase}>
            {resettingDatabase ? text("resetSyntheticRunning") : text("resetSyntheticAction")}
          </button>
        </section>
      )}

      {!setupWizardOpen && !token && !ownerStatus?.reset_required && !totpSecret && ownerStatus?.owner_exists === false && (
        <>
          <section className="card narrow welcome-card">
            <h2>{text("createOwnerTitle")}</h2>
            <p>{text("createOwnerIntro")}</p>
            <ol className="step-list">
              <li>{text("createOwnerStep1")}</li>
              <li>{text("createOwnerStep2")}</li>
              <li>{text("createOwnerStep3")}</li>
            </ol>
            <button type="button" onClick={() => { setSetupStep(0); setSetupWizardOpen(true); }}>
              {text("startSetup")}
            </button>
          </section>
          <form className="card narrow" onSubmit={recoverBackup}>
            <h2>{text("recover")}</h2>
            <p>{text("recoveryHint")}</p>
            <p className="warning" role="note">{text("backupSecretWarning")}</p>
            {isTauri() && (
              <div className="backup-directory">
                <label>{text("backupDirectory")}
                  <input value={backupDirectory} readOnly />
                </label>
                <div className="row-actions">
                  <button type="button" className="secondary"
                    onClick={() => void chooseBackupDirectory()}>
                    {text("changeBackupDirectory")}
                  </button>
                  <button type="button" className="secondary" disabled={backupScanBusy}
                    aria-label={text("rescanBackups")}
                    onClick={() => void scanBackupDirectory()}>
                    {text("rescanBackups")}
                  </button>
                </div>
                {backupCandidates.length > 0 && (
                  <ul className="backup-candidates">
                    {backupCandidates.map((candidate) => (
                      <li key={candidate.path}>
                        <button type="button" className="secondary"
                          onClick={() => setBackupFilePath(candidate.path)}>
                          {candidate.path.split(/[\\/]/).pop()}
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
            {isTauri() ? <div><button type="button" onClick={chooseBackupFile}>{text("chooseBackupFile")}</button><p>{backupFilePath}</p></div>
              : <label>{text("backupFile")}<input required name="recoveryFile" type="file" accept=".llbackup,text/plain" /></label>}
            <label>{text("backupPassword")}<PasswordInput value={backupPassword} onChange={setBackupPassword} errorMessage={text("passwordLengthError")} /></label>
            <button disabled={recovering}>{text("recover")}</button>
          </form>
        </>
      )}

      {!token && !ownerStatus?.reset_required && !totpSecret && !passkeySetupPending && ownerStatus?.owner_exists && !ownerStatus.owner_confirmed && (
        <form className="card narrow" onSubmit={resumeSetup}>
          <h2>{text("resumeSetup")}</h2>
          <label>{text(ownerStatus.credential_kind === "recovery" ? "recoveryLogin" : ownerStatus.credential_kind === "password" ? "password" : "legacyCredentialLogin")}<PasswordInput normalize value={password} onChange={setPassword} errorMessage={text("passwordLengthError")} /></label>
          <button>{text("resumeSetup")}</button>
        </form>
      )}

      {!setupWizardOpen && !token && !ownerStatus?.reset_required && totpSecret && !passkeySetupPending && (
        <form className="card narrow" onSubmit={confirmSetup}>
          <h2>{text("confirm")}</h2>
          <p>{text("totpSetup")}</p>
          {totpUri && <QRCodeSVG value={totpUri} size={200} title={text("totpQr")} />}
          <code className="secret">{totpSecret}</code>
          {recoverySecret && (
            <>
              <h3>{text("recoverySecretTitle")}</h3>
              <code className="secret">{recoverySecret}</code>
              <p className="warning" role="note">{text("recoverySecretWarning")}</p>
              <label className="authentication-choice"><input type="checkbox" checked={recoverySaved} onChange={(event) => setRecoverySaved(event.target.checked)} />{text("recoverySecretSaved")}</label>
            </>
          )}
          {ownerStatus?.mfa_policy !== "passkey" && <label>{text("totp")}<input required inputMode="numeric" pattern="[0-9]{6}" value={totp} onChange={(event) => setTotp(event.target.value)} /></label>}
          <button disabled={Boolean(recoverySecret) && !recoverySaved}>{text("confirm")}</button>
        </form>
      )}

      {!setupWizardOpen && !token && !ownerStatus?.reset_required && passkeySetupPending && ownerStatus?.owner_exists && !ownerStatus.owner_confirmed && (
        <form className="card narrow" onSubmit={confirmPasskeySetup}>
          <h2>{text("confirmPasskey")}</h2>
          <p>{text("passkeySetupHint")}</p>
          {(setupMfaPolicy === "passkey_totp_any" || setupMfaPolicy === "passkey_totp") && (
            <>
              <h3>{text("totpAdditionalSetup")}</h3>
              <p>{text("totpSetup")}</p>
              {totpUri && <QRCodeSVG value={totpUri} size={200} title={text("totpQr")} />}
              {totpSecret && <code className="secret">{totpSecret}</code>}
              <label>{text("totp")}<input required inputMode="numeric" pattern="[0-9]{6}" value={totp} onChange={(event) => setTotp(event.target.value)} /></label>
            </>
          )}
          {recoverySecret && (
            <>
              <h3>{text("recoverySecretTitle")}</h3>
              <code className="secret">{recoverySecret}</code>
              <p className="warning" role="note">{text("recoverySecretWarning")}</p>
              <label className="authentication-choice"><input type="checkbox" checked={recoverySaved} onChange={(event) => setRecoverySaved(event.target.checked)} />{text("recoverySecretSaved")}</label>
            </>
          )}
          <button disabled={windowsBusy || (Boolean(recoverySecret) && !recoverySaved)}>
            {windowsBusy ? text("windowsWorking") : text("registerPasskey")}
          </button>
        </form>
      )}

      {!token && !ownerStatus?.reset_required && !totpSecret && ownerStatus?.owner_confirmed && (
        <section className="card narrow">
          <h2>{text("unlock")}</h2>
          <label>{text("loginMethod")}
            <select value={activeLoginMethod} onChange={(event) =>
              setLoginMethod(event.target.value as "password" | "windows" | "recovery")}>
              {(ownerStatus.credential_kind !== "recovery" || ownerStatus.additional_password_registered)
                && <option value="password">{text("passwordLogin")}</option>}
              {ownerStatus.credential_kind === "recovery"
                && <option value="recovery">{text("recoveryLogin")}</option>}
              {isTauri() && ownerStatus.windows_registered
                && <option value="windows">{text("windowsHelloLogin")}</option>}
            </select>
          </label>
          <label>{text("selectSecondFactor")}
            <select value={secondFactorValue} onChange={(event) =>
              chooseFactor(event.target.value)}>
              {factorOptions.filter((item) =>
                ownerStatus.mfa_policy !== "passkey"
                || item.kind === "passkey"
              ).filter((item) =>
                ownerStatus.mfa_policy !== "totp"
                || item.kind === "totp"
              ).map((item) =>
                <option key={`${item.kind}:${item.id}`}
                  value={`${item.kind}:${item.id}`}>{item.label}</option>)}
            </select>
          </label>
          {ownerStatus.mfa_policy === "passkey_totp" && thirdFactorOptions.length > 0 && (
            <label>{text("selectThirdFactor")}
              <select value={thirdFactorValue} onChange={(event) => {
                const [kind, id] = event.target.value.split(":");
                if (kind === "passkey") setSelectedPasskeyId(id);
                if (kind === "totp") setSelectedTotpId(id);
              }}>
                {thirdFactorOptions.map((item) =>
                  <option key={`${item.kind}:${item.id}`}
                    value={`${item.kind}:${item.id}`}>{item.label}</option>)}
              </select>
            </label>
          )}
          {activeLoginMethod === "windows" && isTauri() && ownerStatus.windows_registered ? (
            <form onSubmit={(event) => { event.preventDefault(); void unlockWithWindows(); }}>
              {ownerStatus.mfa_policy !== "passkey" && (ownerStatus.mfa_policy !== "passkey_totp_any" || loginSecondFactor === "totp") && <label>{text("totp")}<input required inputMode="numeric" pattern="[0-9]{6}" value={totp} onChange={(event) => setTotp(event.target.value)} /></label>}
              <button disabled={windowsBusy}>{windowsBusy ? text("windowsWorking") : text("windowsHelloLogin")}</button>
            </form>
          ) : (
            <form onSubmit={unlock}>
              {ownerStatus.credential_kind === "recovery" && !ownerStatus.windows_registered && <p className="warning" role="note">{text("windowsSetupIncomplete")}</p>}
              <label>{text(ownerStatus.credential_kind === "recovery" && activeLoginMethod === "recovery" ? "recoveryLogin" : ownerStatus.credential_kind === "unknown" ? "legacyCredentialLogin" : "password")}<PasswordInput normalize value={password} onChange={setPassword} errorMessage={text("passwordLengthError")} /></label>
              {ownerStatus.mfa_policy !== "passkey" && (ownerStatus.mfa_policy !== "passkey_totp_any" || loginSecondFactor === "totp") && <label>{text("totp")}<input required inputMode="numeric" pattern="[0-9]{6}" value={totp} onChange={(event) => setTotp(event.target.value)} /></label>}
              <button>{text("unlock")}</button>
            </form>
          )}
        </section>
      )}

      {token && isTauri() && !ownerStatus?.windows_registered && (
            <form className="card narrow" onSubmit={(event) => {
              event.preventDefault();
              void registerWindowsCredential();
            }}>
              <h2>{text("registerWindowsHello")}</h2>
              <p>{text(windowsSetupPending ? "windowsSetupRegistrationHint" : "registerWindowsHelloHint")}</p>
              {ownerStatus?.mfa_policy !== "passkey" && (ownerStatus?.mfa_policy !== "passkey_totp_any" || loginSecondFactor === "totp") && <label>{text("totp")}<input required inputMode="numeric" pattern="[0-9]{6}" value={totp} onChange={(event) => setTotp(event.target.value)} /></label>}
              <button disabled={windowsBusy}>{windowsBusy ? text("windowsWorking") : text("registerWindowsHello")}</button>
            </form>
      )}
      {token && trustGate === "authorized" && !windowsSetupPending && (
        <>
          {workspace === "settings" && (
            <div className="settings-workspace">
              <header className="workspace-header">
                <div>
                  <p className="eyebrow">{text("securityArea")}</p>
                  <h2>{text("settings")}</h2>
                  <p>{text("settingsIntro")}</p>
                </div>
              </header>

              <details className="settings-group">
                <summary>{text("nostrSettings")}</summary>
                <NostrSettings locale={locale} token={token}
                  onSyncApplied={() => setManualSyncChanges((value) => value + 1)}
                  onInitialImportCompleted={async () => {
                    await refreshPatients(token);
                    await Promise.all([refreshTimeline(), refreshCoverages()]);
                  }}
                  securityProof={securityProof} reauthFields={(
                  <>
                    {sessionMethod !== "windows" && (
                      <label>{text(sessionMethod === "recovery" ? "recoveryLogin" : "currentPassword")}<PasswordInput normalize value={securityPassword}
                        onChange={setSecurityPassword} errorMessage={text("passwordLengthError")} /></label>
                    )}
                    {(ownerStatus?.mfa_policy === "totp"
                      || ownerStatus?.mfa_policy === "passkey_totp"
                      || (ownerStatus?.mfa_policy === "passkey_totp_any" && loginSecondFactor === "totp")) && (
                      <label>{text("freshTotp")}<input inputMode="numeric" pattern="[0-9]{6}" value={securityCode}
                        onChange={(event) => setSecurityCode(event.target.value)} /></label>
                    )}
                  </>
                )} />
              </details>
              <details className="settings-group">
                <summary>{locale === "de" ? "Lokalen Client zurücksetzen" : "Reset local client"}</summary>
                <p className="warning">{locale === "de"
                  ? "Meldet dieses Gerät am aktiven Sync ab und löscht anschließend lokal Datenbank, Dokumente, Identität und Sync-Konfiguration. Falls die Sperrnachricht nicht veröffentlicht werden kann, bleibt der Reset unverändert gesperrt und löscht nichts."
                  : "Revokes this device from the active sync, then deletes the local database, documents, identity and sync configuration. If the revocation cannot be published, the reset is blocked and nothing is deleted."}</p>
                <button type="button" className="danger" disabled={resettingDatabase}
                  onClick={() => void resetLocalDevice()}>
                  {locale === "de" ? "Client gesperrt zurücksetzen" : "Revoke and reset client"}
                </button>
              </details>

              <details className="settings-group">
                <summary>{locale === "de" ? "Automatische Sperre" : "Automatic lock"}</summary>
                <p>{locale === "de"
                  ? "Nach der gewählten Inaktivitätszeit wird die Ansicht geleert. Du kannst dich direkt am gleichen Fenster wieder anmelden; die Synchronisation wird danach fortgesetzt."
                  : "After the selected inactive time, the view is cleared. Sign in again in the same window; synchronization resumes afterward."}</p>
                <label>{locale === "de" ? "Sperren nach" : "Lock after"}
                  <select value={inactivityMinutes} onChange={(event) => {
                    const value = Number(event.target.value);
                    setInactivityMinutes(value);
                    window.localStorage.setItem("lifeledger.inactivity-minutes", String(value));
                    lastActivity.current = Date.now();
                    lastTouchSent.current = 0;
                    void api("/owner/session/touch", {
                      method: "POST",
                      body: JSON.stringify({ inactivity_minutes: value }),
                    }, token);
                  }}>
                    {[1, 5, 10, 15, 20, 30].map((minutes) => <option key={minutes} value={minutes}>
                      {minutes} {locale === "de" ? "Minuten" : "minutes"}
                    </option>)}
                  </select>
                </label>
              </details>

              <details className="settings-group" open>
                <summary>{text("lifeledgerUser")}</summary>
                <p>{text("lifeledgerUserExplain")}</p>
                {(ownerStatus?.credential_kind === "recovery" && !ownerStatus.additional_password_registered)
                  ? <p className="warning" role="note">{text("noLocalPassword")}</p>
                  : <p className="success-note">{text("localPasswordAvailable")}</p>}
                {ownerStatus?.credential_kind === "recovery" && !ownerStatus.additional_password_registered
                  ? <button type="button" onClick={() => setCredentialDialog("password")}>{text("addPassword")}</button>
                  : <button type="button" onClick={() => setCredentialDialog("changePassword")}>{text("changePassword")}</button>}
              </details>

              <details className="settings-group">
                <summary>{text("windowsHelloUser")}</summary>
                <p>{text("windowsHelloExplain")}</p>
                <p className={ownerStatus?.windows_registered ? "success-note" : "warning"}>
                  {text(ownerStatus?.windows_registered ? "windowsHelloAvailable" : "windowsHelloMissing")}
                </p>
                {!ownerStatus?.windows_registered && (
                  <button type="button" disabled={windowsBusy}
                    onClick={() => setCredentialDialog("hello")}>
                    {text("registerWindowsHello")}
                  </button>
                )}
              </details>

              <details className="settings-group">
                  <summary>
                    <span>{text("totpAuthenticators")}</span>
                    <button type="button" className="icon-button add-button" aria-label={text("addTotp")}
                      onClick={(event) => { event.preventDefault(); setCredentialDialogStep(0); setCredentialDialog("totp"); }}>+</button>
                  </summary>
                  <p>{text("totpSettingsExplain")}</p>
                  <div className="settings-list">
                    {ownerStatus?.totps?.map((item) => (
                      <div key={item.id} className="settings-row">
                        <div><strong>{item.label}</strong><small>{new Date(item.created_at).toLocaleString(locale)}</small></div>
                        <button type="button" className="icon-button danger" aria-label={`${text("remove")} ${item.label}`}
                          disabled={!ownerStatus?.removable_totp_ids?.includes(item.id)}
                          title={ownerStatus?.removable_totp_ids?.includes(item.id) ? undefined : text("removeLastFactorBlocked")}
                          onClick={() => { setPendingRemoval({ kind: "totp", id: item.id, label: item.label }); setCredentialDialog("remove"); }}>🗑</button>
                      </div>
                    ))}
                  </div>
              </details>

              <details className="settings-group">
                  <summary>
                    <span>{text("passkeys")}</span>
                    <button type="button" className="icon-button add-button" aria-label={text("addPasskey")}
                      onClick={(event) => { event.preventDefault(); setCredentialDialogStep(0); setCredentialDialog("passkey"); }}>+</button>
                  </summary>
                  <p>{text("passkeySettingsExplain")}</p>
                  <div className="settings-list">
                    {ownerStatus?.passkeys?.map((item) => (
                      <div key={item.id} className="settings-row">
                        <div><strong>{item.label}</strong><small>{new Date(item.created_at).toLocaleString(locale)}</small></div>
                        <button type="button" className="icon-button danger" aria-label={`${text("remove")} ${item.label}`}
                          disabled={!ownerStatus?.removable_passkey_ids?.includes(item.id)}
                          title={ownerStatus?.removable_passkey_ids?.includes(item.id) ? undefined : text("removeLastFactorBlocked")}
                          onClick={() => { setPendingRemoval({ kind: "passkey", id: item.id, label: item.label }); setCredentialDialog("remove"); }}>🗑</button>
                        <button type="button" className="secondary"
                          onClick={() => {
                            setPendingPasskeyRecoveryId(item.id);
                            setCredentialDialogStep(0);
                            setCredentialDialog("passkeyRecovery");
                          }}>
                          {text("showPasskeyRecoveryKey")}
                        </button>
                      </div>
                    ))}
                  </div>
              </details>

              {ownerStatus?.mfa_policy === "passkey_totp_any"
                && Boolean(ownerStatus.passkeys?.length)
                && Boolean(ownerStatus.totps?.length) && (
                <section className="card security-upgrade">
                  <h3>{text("upgradeToThreeFactorTitle")}</h3>
                  <p>{text("upgradeToThreeFactorExplain")}</p>
                  <button type="button" disabled={securityBusy}
                    onClick={() => void upgradeToThreeFactor()}>
                    {text("upgradeToThreeFactor")}
                  </button>
                </section>
              )}

              <details className="settings-group" open>
                <summary>
                  <span>{text("backupRestore")}</span>
                  <span className="row-actions">
                    <button type="button" className="icon-button" aria-label={text("rescanBackups")}
                      disabled={backupScanBusy}
                      onClick={(event) => {
                        event.preventDefault();
                        void scanBackupDirectory();
                      }}>↻</button>
                    <button type="button" className="icon-button add-button" aria-label={text("createBackup")}
                      onClick={(event) => { event.preventDefault(); setBackupDialog("create"); }}>+</button>
                  </span>
                </summary>
                <p>{text("backupSettingsExplain")}</p>
                <div className="backup-directory">
                  <label>{text("backupDirectory")}
                    <input value={backupDirectory} readOnly />
                  </label>
                  <button type="button" className="secondary"
                    onClick={() => void chooseBackupDirectory()}>
                    {text("changeBackupDirectory")}
                  </button>
                </div>
                <div className="settings-list">
                  {backupHistory?.map((entry) => {
                    const parts = entry.path.split(/[/\\]/);
                    const filename = parts.pop() || entry.path;
                    return <div key={`${entry.path}-${entry.saved_at}`} className="backup-row">
                      <div>
                        <strong>{filename}</strong>
                        <small>{new Date(entry.saved_at).toLocaleString(locale)}</small>
                        <span>{parts.join("\\")}</span>
                      </div>
                      <div className="row-actions">
                        <button type="button" className="secondary" onClick={() => selectRestoreBackup(entry)}>
                          {text("restore")}
                        </button>
                        <button type="button" className="icon-button danger" aria-label={`${text("deleteBackup")} ${filename}`}
                          onClick={() => {
                            setBackupError("");
                            setPendingBackupRemoval(entry);
                            setBackupDialog("delete");
                          }}>🗑</button>
                      </div>
                    </div>;
                  })}
                  {!backupHistory?.length && <p>{text("backupNoEntries")}</p>}
                  {backupCandidates.filter((candidate) =>
                    !backupHistory?.some((entry) => entry.path === candidate.path)
                  ).map((candidate) => (
                    <div key={`candidate-${candidate.path}`} className="backup-row">
                      <div>
                        <strong>{candidate.path.split(/[\\/]/).pop()}</strong>
                        <span>{text("backupNotYetCataloged")}</span>
                      </div>
                      <button type="button" className="secondary"
                        onClick={() => {
                          setSelectedBackup(null);
                          setBackupFilePath(candidate.path);
                          setBackupDialog("restore");
                        }}>
                        {text("restore")}
                      </button>
                    </div>
                  ))}
                </div>
              </details>
            </div>
          )}
          <div className="legacy-workspace">
          {ownerStatus?.mfa_policy === "passkey_totp_any" && ownerStatus.passkey_registered && (
            <fieldset className="card narrow authentication-options legacy-security">
              <legend>{text("reauthSecondFactor")}</legend>
              <label>
                <input type="radio" name="reauth-second-factor"
                  checked={loginSecondFactor === "passkey"}
                  onChange={() => setLoginSecondFactor("passkey")} />
                {text("factorPasskey")}
              </label>
              <label>
                <input type="radio" name="reauth-second-factor"
                  checked={loginSecondFactor === "totp"}
                  onChange={() => setLoginSecondFactor("totp")} />
                {text("factorTotp")}
              </label>
            </fieldset>
          )}
          <section className="card legacy-security">
            <h2>{text("securityCredentials")}</h2>
            <p className="warning" role="note">{text("securityCredentialsHint")}</p>
            {sessionMethod !== "windows" && (
              <label>{text(sessionMethod === "recovery" ? "recoveryLogin" : "currentPassword")}<PasswordInput normalize value={securityPassword}
                onChange={setSecurityPassword} errorMessage={text("passwordLengthError")} /></label>
            )}
            {(ownerStatus?.mfa_policy === "totp"
              || ownerStatus?.mfa_policy === "passkey_totp"
              || (ownerStatus?.mfa_policy === "passkey_totp_any" && loginSecondFactor === "totp")) && (
              <label>{text("freshTotp")}<input required inputMode="numeric" pattern="[0-9]{6}"
                value={credentialDialog === "password" ? passwordRegistrationCode : securityCode}
                onChange={(event) => credentialDialog === "password"
                  ? setPasswordRegistrationCode(event.target.value)
                  : setSecurityCode(event.target.value)} /></label>
            )}
            {ownerStatus?.passkeys?.length ? (
              <label>{text("selectPasskey")}<select value={selectedPasskeyId}
                onChange={(event) => setSelectedPasskeyId(event.target.value)}>
                {ownerStatus.passkeys.map((item) =>
                  <option key={item.id} value={item.id}>{item.label}</option>)}
              </select></label>
            ) : null}
            {ownerStatus?.totps?.length ? (
              <label>{text("selectTotp")}<select value={selectedTotpId}
                onChange={(event) => setSelectedTotpId(event.target.value)}>
                {ownerStatus.totps.map((item) =>
                  <option key={item.id} value={item.id}>{item.label}</option>)}
              </select></label>
            ) : null}
            <div className="credential-grid">
              <h3>{text("passkeys")}</h3>
              {ownerStatus?.passkeys?.map((item) =>
                <div key={item.id} className="credential-row">
                  <span>{item.label}</span>
                  <code>{item.id.slice(0, 8)}</code>
                  <button type="button" className="secondary" disabled={securityBusy}
                    onClick={() => void removeCredential("passkey", item.id)}>
                    {text("remove")}
                  </button>
                </div>)}
              {ownerStatus?.mfa_policy !== "totp" && <>
                <label>{text("newPasskeyLabel")}<input required value={newPasskeyLabel}
                  onChange={(event) => setNewPasskeyLabel(event.target.value)} /></label>
                <button type="button" disabled={securityBusy || !newPasskeyLabel.trim()}
                  onClick={() => void registerAdditionalPasskey()}>
                  {text("addPasskey")}
                </button>
              </>}

              <h3>{text("totpAuthenticators")}</h3>
              {ownerStatus?.totps?.map((item) =>
                <div key={item.id} className="credential-row">
                  <span>{item.label}</span>
                  <code>{item.id.slice(0, 8)}</code>
                  <button type="button" className="secondary" disabled={securityBusy}
                    onClick={() => void removeCredential("totp", item.id)}>
                    {text("remove")}
                  </button>
                </div>)}
              {ownerStatus?.mfa_policy !== "passkey" && !newTotpSecret ? (
                <>
                  <label>{text("newTotpLabel")}<input value={newTotpLabel}
                    onChange={(event) => setNewTotpLabel(event.target.value)} /></label>
                  <button type="button" disabled={securityBusy || !newTotpLabel.trim()}
                    onClick={() => void prepareAdditionalTotp()}>{text("prepareTotp")}</button>
                </>
              ) : ownerStatus?.mfa_policy !== "passkey" ? (
                <>
                  {newTotpUri && <QRCodeSVG value={newTotpUri} size={180} title={text("totpQr")} />}
                  <code className="secret">{newTotpSecret}</code>
                  <label>{text("confirmNewTotp")}<input required inputMode="numeric"
                    pattern="[0-9]{6}" value={newTotpCode}
                    onChange={(event) => setNewTotpCode(event.target.value)} /></label>
                  <button type="button" disabled={securityBusy || !newTotpCode}
                    onClick={() => void registerAdditionalTotp()}>{text("addTotp")}</button>
                </>
              ) : null}
            </div>
            {(ownerStatus?.credential_kind === "password" || ownerStatus?.additional_password_registered) && (
              <form onSubmit={rotatePassword}>
                <h3>{text("changePassword")}</h3>
                <label>{text("newPassword")}<PasswordInput strong normalize
                  value={changedPassword} onChange={setChangedPassword}
                  errorMessage={text("passwordStrengthError")} /></label>
                <button disabled={securityBusy || !changedPassword}>{text("changePassword")}</button>
              </form>
            )}
          </section>
          {isTauri() && ownerStatus?.windows_registered && ownerStatus.credential_kind === "recovery" && !ownerStatus.additional_password_registered && (
            <form className="card narrow legacy-security" onSubmit={(event) => void addLocalPassword(event)}>
              <h2>{text("addPassword")}</h2>
              <p>{text("addPasswordHint")}</p>
              <label>{text("password")}<PasswordInput strong normalize value={newLocalPassword} onChange={setNewLocalPassword} errorMessage={text("passwordStrengthError")} /></label>
              <label>{text("confirmPassword")}<PasswordInput strong normalize value={confirmLocalPassword} onChange={setConfirmLocalPassword} errorMessage={text("passwordStrengthError")} /></label>
              {ownerStatus?.mfa_policy !== "passkey" && (ownerStatus?.mfa_policy !== "passkey_totp_any" || loginSecondFactor === "totp") && <label>{text("totp")}<input required inputMode="numeric" pattern="[0-9]{6}" value={passwordRegistrationCode} onChange={(event) => setPasswordRegistrationCode(event.target.value)} /></label>}
              <button disabled={passwordRegistrationBusy}>{passwordRegistrationBusy ? text("windowsWorking") : text("addPassword")}</button>
            </form>
          )}
          <section className="card">
            <h2>{text("sqlcipherTestTitle")}</h2>
            <p>{text("sqlcipherTestHint")}</p>
            <button type="button" className="secondary" disabled={sqlcipherBusy} onClick={runSqlcipherDiagnostic}>
              {sqlcipherBusy ? text("sqlcipherTestRunning") : text("sqlcipherTestStart")}
            </button>
            {sqlcipherError && <p className="error" role="alert">{text("sqlcipherTestFailed")}</p>}
            {sqlcipherDiagnostic && (
              <div role="status">
                <p>{text("sqlcipherEngineVersion")}: {sqlcipherDiagnostic.engine_version}</p>
                <ul>
                  <li>{text("sqlcipherEncrypted")}: {sqlcipherDiagnostic.database_encrypted ? text("yes") : text("no")}</li>
                  <li>{text("sqlcipherTempStorage")}: {sqlcipherDiagnostic.temp_storage_in_memory ? text("yes") : text("no")}</li>
                  <li>{text("sqlcipherCorrectKey")}: {sqlcipherDiagnostic.correct_key_accepted ? text("yes") : text("no")}</li>
                  <li>{text("sqlcipherWrongKey")}: {sqlcipherDiagnostic.wrong_key_rejected ? text("yes") : text("no")}</li>
                  <li>{text("sqlcipherTamper")}: {sqlcipherDiagnostic.tampering_rejected ? text("yes") : text("no")}</li>
                  <li>{text("sqlcipherCleanup")}: {sqlcipherDiagnostic.temporary_files_removed ? text("yes") : text("no")}</li>
                </ul>
              </div>
            )}
          </section>
          <section className="card">
            <button type="button" className="secondary" onClick={exportFhir}>{text("exportFhir")}</button>
            <form className="inline-form" onSubmit={previewFhirImport}>
              <label>{text("importFhirFile")}
                <input
                  ref={fhirFileInput}
                  type="file"
                  accept=".json,application/json,application/fhir+json"
                  onChange={(event) => {
                    setFhirFile(event.target.files?.[0]);
                    setFhirPreview(undefined);
                    setFhirActions({});
                    setFhirSummary(undefined);
                  }}
                />
              </label>
              <button type="submit" disabled={!fhirFile || fhirImportBusy}>{text("previewFhirImport")}</button>
            </form>
            {fhirPreview && (
              <div className="fhir-import-preview">
                <h2>{text("fhirImportPreview")}</h2>
                <p>{text("fhirImportCounts")
                  .replace("{resources}", String(fhirPreview.resource_count))
                  .replace("{supported}", String(fhirPreview.supported_count))
                  .replace("{unsupported}", String(fhirPreview.unsupported_count))
                  .replace("{warnings}", String(fhirPreview.warning_count))}</p>
                {fhirPreview.warnings.length > 0 && (
                  <ul aria-label={text("fhirImportWarnings")}>
                    {fhirPreview.warnings.map((warning, index) => <li key={`${warning}-${index}`}>{warning}</li>)}
                  </ul>
                )}
                {fhirPreview.resources.map((item) => {
                  const choice = fhirActions[item.key];
                  const target = item.matches.find((match) => match.id === choice?.target_id)
                    ?? (item.matches.length === 1 ? item.matches[0] : undefined);
                  return (
                    <fieldset key={item.key}>
                      <legend>{item.resource_type}: {item.display}</legend>
                      {item.original_id && <p>{text("fhirOriginalId")}: {item.original_id}</p>}
                      {item.deduplicate ? (
                        <p>{text("fhirDuplicateDocument")}</p>
                      ) : item.matches.length > 0 ? (
                        <>
                          <p>{text("fhirPossibleMatches")}</p>
                          <label>{text("fhirImportAction")}
                            <select
                              aria-label={`${text("fhirImportAction")}: ${item.display}`}
                              value={choice?.action ?? ""}
                              onChange={(event) => {
                                const action = event.target.value as FhirImportAction["action"] | "";
                                setFhirActions((current) => ({
                                  ...current,
                                  [item.key]: action ? {
                                    action,
                                    target_id: action === "merge" && item.matches.length === 1 ? item.matches[0].id : undefined,
                                    fieldDecisions: {},
                                  } : undefined,
                                }));
                              }}
                            >
                              <option value="">{text("fhirChooseAction")}</option>
                              <option value="new">{text("fhirCreateNew")}</option>
                              <option value="merge">{text("fhirMerge")}</option>
                              <option value="skip">{text("fhirSkip")}</option>
                            </select>
                          </label>
                          {choice?.action === "merge" && (
                            <>
                              {item.matches.length > 1 && (
                                <label>{text("fhirMatchTarget")}
                                  <select
                                    aria-label={`${text("fhirMatchTarget")}: ${item.display}`}
                                    value={choice.target_id ?? ""}
                                    onChange={(event) => setFhirActions((current) => ({
                                      ...current,
                                      [item.key]: {
                                        ...choice,
                                        target_id: event.target.value,
                                        fieldDecisions: {},
                                      },
                                    }))}
                                  >
                                    <option value="">{text("fhirChooseMatch")}</option>
                                    {item.matches.map((match) => <option key={match.id} value={match.id}>{match.label}</option>)}
                                  </select>
                                </label>
                              )}
                              {item.matches.length === 1 && target && (
                                <p>{text("fhirMatchTarget")}: {target.label}</p>
                              )}
                              {target && target.field_options.map((field) => (
                                <fieldset key={field.path} className="fhir-import-field">
                                  <legend>{field.path}</legend>
                                  <p>{text("fhirCurrentValue")}: <code>{JSON.stringify(field.current) ?? "null"}</code></p>
                                  <label>
                                    <input
                                      type="radio"
                                      name={`import-${item.key}-${field.path}`}
                                      value="keep"
                                      checked={choice.fieldDecisions?.[field.path] === "keep"}
                                      onChange={() => setFhirActions((current) => ({
                                        ...current,
                                        [item.key]: {
                                          ...choice,
                                          fieldDecisions: { ...choice.fieldDecisions, [field.path]: "keep" },
                                        },
                                      }))}
                                    />
                                    {text("fhirKeepCurrent")}
                                  </label>
                                  <label>
                                    <input
                                      type="radio"
                                      name={`import-${item.key}-${field.path}`}
                                      value="import"
                                      checked={choice.fieldDecisions?.[field.path] === "import"}
                                      onChange={() => setFhirActions((current) => ({
                                        ...current,
                                        [item.key]: {
                                          ...choice,
                                          fieldDecisions: { ...choice.fieldDecisions, [field.path]: "import" },
                                        },
                                      }))}
                                    />
                                    {text("fhirUseImportedValue")}: <code>{JSON.stringify(field.imported) ?? "null"}</code>
                                  </label>
                                </fieldset>
                              ))}
                            </>
                          )}
                        </>
                      ) : (
                        <p>{text("fhirNoMatch")}</p>
                      )}
                      {item.warnings.length > 0 && <ul>{item.warnings.map((warning, index) => <li key={`${warning}-${index}`}>{warning}</li>)}</ul>}
                    </fieldset>
                  );
                })}
                <button
                  type="button"
                  disabled={fhirImportBusy || fhirPreview.resources.some((item) => {
                    const choice = fhirActions[item.key];
                    if (!choice) return true;
                    if (choice.action !== "merge") return false;
                    const target = item.matches.find((match) => match.id === choice.target_id);
                    return !target || target.field_options.some(
                      (field) => !choice.fieldDecisions?.[field.path],
                    );
                  })}
                  onClick={() => void commitFhirImport()}
                >{fhirImportBusy ? text("fhirImporting") : text("commitFhirImport")}</button>
              </div>
            )}
            {fhirSummary && (
              <p role="status">{text("fhirImportComplete")
                .replace("{resources}", String(fhirSummary.resource_count))
                .replace("{fields}", String(fhirSummary.field_count))
                .replace("{unsupported}", String(fhirSummary.unsupported_count))
                .replace("{warnings}", String(fhirSummary.warning_count))}</p>
            )}
            <label>{text("patient")}
              <select value={selectedPatient} onChange={(event) => {
                if (event.target.value) selectPatient(event.target.value);
                else newPatient();
              }}>
                <option value="" />
                {patients.map((patient) => (
                  <option key={patient.id} value={patient.id}>{patient.current_name || patient.id}</option>
                ))}
              </select>
            </label>
            <button type="button" className="secondary" onClick={newPatient}>{text("newPatient")}</button>
          </section>
          <details className="card" open={masterOpen} onToggle={(event) => setMasterOpen(event.currentTarget.open)}>
            <summary><strong>{text("masterData")}</strong></summary>
            <form className="inline-form" onSubmit={addPatient}>
              <label>{text("patientName")}<input required value={patientName} onChange={(event) => setPatientName(event.target.value)} /></label>
              <label>{text("birthDate")}<input required type="date" value={patientBirthDate} onChange={(event) => setPatientBirthDate(event.target.value)} /></label>
              <label>{text("gender")}<select value={patientGender} onChange={(event) => setPatientGender(event.target.value)}>
                <option value="male">male</option><option value="female">female</option><option value="other">other</option><option value="unknown">unknown</option>
              </select></label>
              <label>{text("previousNames")}<textarea value={patientPreviousNames} onChange={(event) => setPatientPreviousNames(event.target.value)} /></label>
              <label>{text("phone")}<input value={patientPhone} onChange={(event) => setPatientPhone(event.target.value)} /></label>
              <label>{text("email")}<input type="email" value={patientEmail} onChange={(event) => setPatientEmail(event.target.value)} /></label>
              <label>{text("street")}<input value={patientStreet} onChange={(event) => setPatientStreet(event.target.value)} /></label>
              <label>{text("houseNumber")}<input value={patientHouseNumber} onChange={(event) => setPatientHouseNumber(event.target.value)} /></label>
              <label>{text("postalCode")}<input value={patientPostalCode} onChange={(event) => setPatientPostalCode(event.target.value)} /></label>
              <label>{text("city")}<input value={patientCity} onChange={(event) => setPatientCity(event.target.value)} /></label>
              <label>{text("country")}<input list="country-options" value={patientCountry} onChange={(event) => setPatientCountry(event.target.value)} /></label>
              <button>{text(creatingPatient ? "addPatient" : "save")}</button>
            </form>
            <p><small>{text("addressOffline")}</small></p>
            <datalist id="country-options">
              {countries.flatMap((country) => [...new Set([country.de, country.en])].map((name) =>
                <option key={`${country.code}-${name}`} value={`${name} (${country.code})`} />
              ))}
            </datalist>
            {selectedPatient && !creatingPatient && <>
              <h2>{text("coverage")}</h2>
              <form className="inline-form" onSubmit={addCoverage}>
                <label>{text("payor")}<input required value={coveragePayor} onChange={(event) => setCoveragePayor(event.target.value)} /></label>
                <label>{text("insuranceNumber")}<input required value={insuranceNumber} onChange={(event) => setInsuranceNumber(event.target.value)} /></label>
                <label>{text("coverageCountry")}<input required list="country-options" value={coverageCountry} onChange={(event) => setCoverageCountry(event.target.value)} /></label>
                <button>{text("addCoverage")}</button>
              </form>
              <ul>
                {coverages.map((coverage) => {
                  const dates = coverageDates.find((item) => item.id === coverage.id);
                  return (
                  <li key={coverage.id}>
                    {coverage.payor[0]?.display} — {coverage.identifier.find((item) => item.system === "urn:lifeledger:coverage:insurance-number")?.value} — {coverage.status}
                    <div>{text("coverageCreated")}: {dates ? new Date(dates.created_at).toLocaleDateString(locale) : text("dateUnknown")}</div>
                    {coverage.status === "cancelled" && <div>{text("coverageCancelled")}: {dates?.cancelled_at ? new Date(dates.cancelled_at).toLocaleDateString(locale) : text("dateUnknown")}</div>}
                    {coverage.status !== "cancelled" && <button type="button" className="secondary" onClick={() => deleteCoverage(coverage.id)}>{text("cancelCoverage")}</button>}
                  </li>
                  );
                })}
              </ul>
            </>}
          </details>

          {selectedPatient && (
            <>
            <div className="columns">
              <section className="card">
                <h2>{text("document")}</h2>
                <form onSubmit={addDocument}>
                  <label>{text("documentTitle")}<input required value={documentTitle} onChange={(event) => setDocumentTitle(event.target.value)} /></label>
                  <label>{text("document")}<input ref={documentInput} required type="file" accept=".pdf,.png,.txt,application/pdf,image/png,text/plain" onChange={(event) => {
                    const file = event.target.files?.[0];
                    setDocumentFile(file);
                    if (file && !documentTitle) setDocumentTitle(file.name);
                  }} /></label>
                  <small>{text("unsupportedFile")}</small>
                  <button>{text("addDocument")}</button>
                </form>
              </section>
              <section className="card">
                <h2>{text("medication")}</h2>
                <form onSubmit={addMedication}>
                  <label>{text("medicationName")}<input required value={medicationName} onChange={(event) => setMedicationName(event.target.value)} /></label>
                  <button>{text("addMedication")}</button>
                </form>
              </section>
            </div>
            </>
          )}

          <section className="card">
            <h2>{text("timeline")}</h2>
            {selectedPatient && <button type="button" className="secondary" onClick={() => {
              refreshTimeline().catch(() => setError(text("error")));
            }}>{text("refreshTimeline")}</button>}
            {timeline.length === 0 && <p>{text("empty")}</p>}
            <ol className="timeline">
              {timeline.map((entry) => {
                const attachment = getDocumentAttachment(entry.resource);
                const rawAttachment = ((entry.resource.content as Array<{ attachment?: { title?: string; url?: string } }> | undefined)?.[0]?.attachment);
                const localBlob = rawAttachment?.url?.startsWith("urn:lifeledger:blob:");
                return (
                  <li key={entry.resource.id}>
                    <time>{new Date(entry.occurred_at).toLocaleString(locale)}</time>
                    <strong>{entry.resource_type}</strong>
                    {attachment || localBlob
                      ? <button
                        type="button"
                        className="timeline-document"
                        onClick={() => { void showDocument(entry.resource); }}
                      >
                        {attachment?.title ?? rawAttachment?.title ?? text("document")}
                      </button>
                      : <span>{entry.resource_type === "Patient"
                        ? String((entry.resource.name as Array<{ text?: string }> | undefined)?.[0]?.text ?? "")
                        : entry.resource_type === "MedicationStatement"
                          ? String((entry.resource.medicationCodeableConcept as { text?: string }).text ?? "")
                          : entry.resource_type === "DocumentReference"
                            ? `${String(((entry.resource.content as Array<{ attachment?: { title?: string } }> | undefined)?.[0]?.attachment?.title) ?? text("document"))} · ${text("documentUnavailableOffline")}`
                            : ""}
                      </span>}
                  </li>
                );
              })}
            </ol>
          </section>

          <section className="card backup-legacy">
            <h2>Backup</h2>
            <p className="warning" role="note">{text("backupSecretWarning")}</p>
            {ownerStatus?.credential_kind === "recovery" && !ownerStatus.additional_password_registered && (
              <div className="warning" role="alert">
                <strong>{text("backupRecoveryWarningTitle")}</strong>
                <p>{text("backupRecoveryWarning")}</p>
                <label className="authentication-choice">
                  <input
                    required
                    type="checkbox"
                    checked={backupRecoveryAcknowledged}
                    onChange={(event) => setBackupRecoveryAcknowledged(event.target.checked)}
                  />
                  {text("backupRecoveryConfirmed")}
                </label>
              </div>
            )}
            {backupHistory && backupHistory.length > 0 && !historyError && (
              <>
                <h3>{text("backupHistory")}</h3>
                <p>{text("backupHistoryHint")}</p>
                <ol>
                  {backupHistory.map((entry, index) => (
                    <li key={`${entry.saved_at}-${index}`}>
                      <time>{new Date(entry.saved_at).toLocaleString(locale)}</time>{" — "}{entry.path}
                    </li>
                  ))}
                </ol>
              </>
            )}
            <div className="actions">
              <form onSubmit={createBackup}>
                <label>{text("backupPassword")}<PasswordInput strong value={backupPassword} onChange={setBackupPassword} errorMessage={text("passwordStrengthError")} /></label>
                <button
                  disabled={
                    savingBackup
                    || replacementBusy
                    || (
                      ownerStatus?.credential_kind === "recovery"
                      && !ownerStatus.additional_password_registered
                      && !backupRecoveryAcknowledged
                    )
                  }
                >
                  {text("backup")}
                </button>
              </form>
              {!replacementBackup && <form onSubmit={(event) => restoreBackup(event, (event.currentTarget.elements.namedItem("backup") as HTMLInputElement | null)?.files?.[0])}>
                {isTauri() ? <div><button type="button" onClick={chooseBackupFile}>{text("chooseBackupFile")}</button><p>{backupFilePath}</p></div>
                  : <label>{text("backupFile")}<input required name="backup" type="file" accept=".llbackup,text/plain" /></label>}
                <label>{text("backupPassword")}<PasswordInput value={restorePassword} onChange={setRestorePassword} errorMessage={text("passwordLengthError")} /></label>
                <button disabled={replacementBusy || savingBackup}>{text("restore")}</button>
              </form>}
            </div>
            {backupStatus && <p role="status">{backupStatus}</p>}
            {backupError && <p className="error" role="alert">{backupError}</p>}
            {replacementBackup && <form onSubmit={replaceBackup}>
              <p className="warning" role="note">{text("replacementWarning")}</p>
              <p>{text("replacementBackupHint")}</p>
              {sessionMethod === "windows"
                ? <p>{text("restoreWindowsHello")}</p>
                : <label>{text(sessionMethod === "recovery" ? "recoveryLogin" : "currentPassword")}<PasswordInput normalize value={replacementPassword} onChange={setReplacementPassword} errorMessage={text("passwordLengthError")} /></label>}
              {preparedBackupProof && ownerStatus?.mfa_policy !== "passkey" && (ownerStatus?.mfa_policy !== "passkey_totp_any" || loginSecondFactor === "totp") && <label>{text("freshTotp")}<input required inputMode="numeric" pattern="[0-9]{6}" value={replacementCode} onChange={(event) => setReplacementCode(event.target.value)} /></label>}
              <label><span><input required type="checkbox" checked={replacementConfirmed} onChange={(event) => setReplacementConfirmed(event.target.checked)} /> {text("replacementConfirm")}</span></label>
              <div className="actions">
                {preparedBackupProof
                  ? <button disabled={
                      replacementBusy || savingBackup || !replacementConfirmed
                      || (currentTotpRequired && !replacementCode)
                    }>{text("replacementAction")}</button>
                  : <button type="button" disabled={replacementBusy || savingBackup}
                      onClick={() => void prepareBackupReplacementProof()}>
                      {text("prepareTotpProof")}
                    </button>}
                <button type="button" className="secondary" disabled={replacementBusy} onClick={() => {
                  setReplacementBackup("");
                  setReplacementPassword("");
                  setReplacementCode("");
                  setPreparedBackupProof(null);
                  setBackupError("");
                }}>{text("cancel")}</button>
              </div>
            </form>}
          </section>
          </div>
        </>
      )}
      {selectedDocument && (
        <DocumentViewer
          attachment={selectedDocument}
          closeLabel={text("close")}
          errorLabel={text("documentPreviewFailed")}
          onClose={() => setSelectedDocument(undefined)}
          pdfLabel={text("documentPdfViewer")}
        />
      )}
      {setupWizardOpen && (
        <dialog open className="wizard-dialog" aria-labelledby="setup-dialog-title">
          <div className="wizard-content">
            <header className="dialog-header">
              <div>
                <p className="eyebrow">{text("setupStepOf").replace("{step}", String(setupStep + 1)).replace("{total}", "4")}</p>
                <h2 id="setup-dialog-title">{text("setupWizardTitle")}</h2>
              </div>
              <button type="button" className="icon-button" aria-label={text("cancel")}
                onClick={() => setSetupWizardOpen(false)}>×</button>
            </header>
            {setupStep === 0 && (
              <>
                <p>{text("setupMethodExplain")}</p>
                <label>{text("setupMethod")}
                  <select value={setupMethod} onChange={(event) =>
                    setSetupMethod(event.target.value as "password" | "windows")}>
                    <option value="password">{text("setupMethodPassword")}</option>
                    {isTauri() && <option value="windows">{text("setupMethodWindows")}</option>}
                  </select>
                </label>
                <div className="option-explanation">
                  <strong>{setupMethod === "password" ? text("recommendedSimple") : text("advancedOption")}</strong>
                  <p>{setupMethod === "password"
                    ? text("setupMethodPasswordExplain")
                    : text("setupMethodWindowsExplain")}</p>
                </div>
              </>
            )}
            {setupStep === 1 && (
              <>
                <p>{text("setupIdentityExplain")}</p>
                <label>{text("displayName")}<input required value={displayName}
                  onChange={(event) => setDisplayName(event.target.value)} /></label>
                {setupMethod === "windows" && isTauri()
                  ? <p className="warning" role="note">{text("setupMethodWindowsHint")}</p>
                  : <label>{text("password")}<PasswordInput normalize strong value={password}
                      onChange={setPassword} errorMessage={text("passwordStrengthError")} /></label>}
              </>
            )}
            {setupStep === 2 && (
              <>
                <p>{text("mfaChoiceExplain")}</p>
                <label>{text("mfaMethod")}
                  <select value={setupMfaPolicy} onChange={(event) =>
                    setSetupMfaPolicy(event.target.value as typeof setupMfaPolicy)}>
                    <option value="totp">{text("mfaTotp")}</option>
                    <option value="passkey">{text("mfaPasskey")}</option>
                    <option value="passkey_totp_any">{text("mfaPasskeyOrTotp")}</option>
                    <option value="passkey_totp">{text("mfaPasskeyTotp")}</option>
                  </select>
                </label>
                <div className="option-explanation">
                  <strong>{text(
                    setupMfaPolicy === "totp" ? "mfaExplainTotpTitle"
                      : setupMfaPolicy === "passkey" ? "mfaExplainPasskeyTitle"
                        : setupMfaPolicy === "passkey_totp_any" ? "mfaExplainOrTitle"
                          : "mfaExplainAndTitle"
                  )}</strong>
                  <p>{text(
                    setupMfaPolicy === "totp" ? "mfaExplainTotp"
                      : setupMfaPolicy === "passkey" ? "mfaExplainPasskey"
                        : setupMfaPolicy === "passkey_totp_any" ? "mfaExplainOr"
                          : "mfaExplainAnd"
                  )}</p>
                </div>
                {(setupMfaPolicy === "totp"
                  || setupMfaPolicy === "passkey_totp_any"
                  || setupMfaPolicy === "passkey_totp") && (
                  <>
                    <label className="authentication-choice">
                      <input type="checkbox" checked={setupRestoreTotp}
                        onChange={(event) => setSetupRestoreTotp(event.target.checked)} />
                      {text("restoreTotpDuringSetup")}
                    </label>
                    {setupRestoreTotp && (
                      <label>{text("totpRecoveryKey")}
                        <textarea value={setupTotpRecoveryKey}
                          onChange={(event) => setSetupTotpRecoveryKey(event.target.value)} />
                      </label>
                    )}
                  </>
                )}
                {setupMfaPolicy !== "totp" && (
                  <>
                    <label className="authentication-choice">
                      <input type="checkbox" checked={setupRestorePasskey}
                        onChange={(event) => setSetupRestorePasskey(event.target.checked)} />
                      {text("restorePasskeyDuringSetup")}
                    </label>
                    {setupRestorePasskey && (
                      <label>{text("passkeyRecoveryKey")}
                        <textarea value={setupPasskeyRecoveryKey}
                          onChange={(event) => setSetupPasskeyRecoveryKey(event.target.value)} />
                      </label>
                    )}
                  </>
                )}
                <p className="warning" role="note">{text("passkeyOnlineHint")}</p>
              </>
            )}
            {setupStep === 3 && (
              <>
                <p className="wizard-intro">{text("setupFactorExplain")}</p>
                {(setupMfaPolicy === "totp"
                  || setupMfaPolicy === "passkey_totp_any"
                  || setupMfaPolicy === "passkey_totp") && (
                  <>
                    <h3>{text(
                      setupMfaPolicy === "totp"
                        ? "setupTotpTitle"
                        : "totpAdditionalSetup"
                    )}</h3>
                    <p>{text("totpSetup")}</p>
                    <label>{text("initialTotpLabel")}<input
                      required value={setupTotpLabel}
                      onChange={(event) => setSetupTotpLabel(event.target.value)} /></label>
                    {!setupRestoreTotp && totpUri && <QRCodeSVG value={totpUri} size={200} title={text("totpQr")} />}
                    {totpSecret && <code className="secret">{totpSecret}</code>}
                    <label>{text("totp")}<input required inputMode="numeric"
                      pattern="[0-9]{6}" value={totp}
                      onChange={(event) => setTotp(event.target.value)} /></label>
                  </>
                )}
                {setupMfaPolicy !== "totp" && (
                  <div className="option-explanation">
                    <strong>{text("setupPasskeyTitle")}</strong>
                    <p>{text("setupPasskeyExplain")}</p>
                    <label>{text("initialPasskeyLabel")}<input
                      required value={setupPasskeyLabel}
                      onChange={(event) => setSetupPasskeyLabel(event.target.value)} /></label>
                  </div>
                )}
                {recoverySecret && (
                  <>
                    <h3>{text("recoverySecretTitle")}</h3>
                    <code className="secret">{recoverySecret}</code>
                    <p className="warning" role="note">{text("recoverySecretWarning")}</p>
                    <label className="authentication-choice">
                      <input type="checkbox" checked={recoverySaved}
                        onChange={(event) => setRecoverySaved(event.target.checked)} />
                      {text("recoverySecretSaved")}
                    </label>
                  </>
                )}
              </>
            )}
            <footer className="dialog-actions">
              <button type="button" className="secondary" disabled={setupStep === 0}
                onClick={() => setSetupStep((step) => Math.max(0, step - 1))}>
                {text("back")}
              </button>
              {setupStep < 2
                ? <button type="button" onClick={() => {
                    if (setupStep === 1 && (!displayName || (setupMethod === "password" && !strongPassword(password, true)))) return;
                    setSetupStep((step) => step + 1);
                  }}>{text("next")}</button>
                : setupStep === 2
                  ? <button
                      type="button"
                      disabled={
                        recovering
                        || (setupRestoreTotp && !setupTotpRecoveryKey.trim())
                        || (setupRestorePasskey && !setupPasskeyRecoveryKey.trim())
                      }
                      onClick={async (event) => {
                        event.preventDefault();
                        setSetupStep(2);
                        const started = await setup(event);
                        if (started) setSetupStep(3);
                      }}
                    >{text("prepareSelectedFactor")}</button>
                  : <button
                      type="button"
                      disabled={windowsBusy || (Boolean(recoverySecret) && !recoverySaved)}
                      onClick={async (event) => {
                        const completed = setupMfaPolicy === "totp"
                          ? await confirmSetup(event)
                          : await confirmPasskeySetup(event);
                        if (completed) setSetupWizardOpen(false);
                      }}
                    >
                      {windowsBusy ? text("windowsWorking") : text("confirmSetupFactors")}
                    </button>}
            </footer>
          </div>
        </dialog>
      )}
      {credentialDialog && (
        <dialog open className="wizard-dialog" aria-labelledby="credential-dialog-title">
          <header className="dialog-header">
            <div>
              <p className="eyebrow">{text("securityStep")}</p>
              <h2 id="credential-dialog-title">
                {text(credentialDialog === "passkey" ? "addPasskey"
                  : credentialDialog === "totp" ? "addTotp"
                    : credentialDialog === "passkeyRecovery" ? "showPasskeyRecoveryKey"
                    : credentialDialog === "password" ? "addPassword"
                      : credentialDialog === "changePassword" ? "changePassword"
                      : credentialDialog === "hello" ? "registerWindowsHello"
                        : "removeCredential")}
              </h2>
            </div>
            <button type="button" className="icon-button" aria-label={text("cancel")}
              onClick={closeCredentialDialog}>×</button>
          </header>
          <div className="dialog-body">
            {credentialDialogError && (
              <p className="error" role="alert">{credentialDialogError}</p>
            )}
            <p className="wizard-intro">{text("credentialDialogExplain")}</p>
            {credentialDialog !== "remove" && credentialDialog !== "passkeyRecovery" && (
              <ol className="step-list">
                <li>{text("credentialDialogStep1")}</li>
                {(credentialDialog === "passkey" || credentialDialog === "totp") && (
                  <li>{text(credentialDialog === "passkey"
                    ? "credentialDialogStepPasskey"
                    : "credentialDialogStepTotp")}</li>
                )}
                <li>{text("credentialDialogStep3")}</li>
              </ol>
            )}
            {(credentialDialog === "passkey" || credentialDialog === "totp")
              && credentialDialogStep === 0 && (
              <p className="option-explanation">{text("credentialDialogReauthExplain")}</p>
            )}
            {credentialDialog === "password" && (
              <div className="option-explanation">
                <p>{text("addPasswordHint")}</p>
              </div>
            )}
            {credentialDialog === "hello" && (
              <ol className="step-list">
                <li>{text("helloDialogStep1")}</li>
                <li>{text("helloDialogStep2")}</li>
                <li>{text("helloDialogStep3")}</li>
              </ol>
            )}
            {credentialDialogStep === 0 && credentialDialog === "passkey" && (
              <label>{text("newPasskeyLabel")}<input value={newPasskeyLabel}
                onChange={(event) => setNewPasskeyLabel(event.target.value)} /></label>
            )}
            {credentialDialogStep === 0 && credentialDialog === "totp" && (
              <label>{text("newTotpLabel")}<input value={newTotpLabel}
                onChange={(event) => setNewTotpLabel(event.target.value)} /></label>
            )}
            {credentialDialogStep === 0 && (credentialDialog === "passkey" || credentialDialog === "totp")
              && ownerStatus?.mfa_policy !== "passkey_totp" && (
              <label>{text("targetMfaPolicy")}
                <select
                  value={credentialTargetPolicy}
                  onChange={(event) =>
                    setCredentialTargetPolicy(event.target.value as typeof credentialTargetPolicy)
                  }
                >
                  {!(
                    (credentialDialog === "passkey" && ownerStatus?.mfa_policy === "totp")
                    || (credentialDialog === "totp" && ownerStatus?.mfa_policy === "passkey")
                  ) && <option value="same">{text("keepMfaPolicy")}</option>}
                  <option value="passkey_totp_any">{text("mfaPasskeyOrTotp")}</option>
                  <option value="passkey_totp">{text("mfaPasskeyTotp")}</option>
                </select>
              </label>
            )}
            {credentialDialogStep === 0
              && (credentialDialog === "passkey" || credentialDialog === "totp") && (
              <>
                <label className="authentication-choice">
                  <input type="checkbox" checked={restoreCredential}
                    onChange={(event) => {
                      setRestoreCredential(event.target.checked);
                      setPreparedPasskeyRegistration(null);
                      setPreparedCredentialProof(null);
                      setPasskeyRecoveryKey("");
                      setSecurityCode("");
                    }} />
                  {text("restoreExistingCredential")}
                </label>
                {restoreCredential && (
                  <label>
                    <span>{text(credentialDialog === "passkey"
                      ? "passkeyRecoveryKey" : "totpRecoveryKey")}</span>
                    <textarea value={passkeyRecoveryKey}
                      onChange={(event) => setPasskeyRecoveryKey(event.target.value)} />
                  </label>
                )}
                {restoreCredential && credentialDialog === "passkey" && (
                  <p className="option-explanation">{text("passkeyRecoveryKeyHint")}</p>
                )}
              </>
            )}
            {credentialDialog === "password" && (
              <>
                <label>{text("newPassword")}<PasswordInput strong normalize
                  value={newLocalPassword} onChange={setNewLocalPassword}
                  errorMessage={text("passwordStrengthError")} /></label>
                <label>{text("confirmPassword")}<PasswordInput strong normalize
                  value={confirmLocalPassword} onChange={setConfirmLocalPassword}
                  errorMessage={text("passwordStrengthError")} /></label>
              </>
            )}
            {credentialDialog === "changePassword" && (
              <label>{text("newPassword")}<PasswordInput strong normalize
                value={changedPassword} onChange={setChangedPassword}
                errorMessage={text("passwordStrengthError")} /></label>
            )}
            {showCredentialReauthFields && sessionMethod !== "windows" && (
              <label>{text(sessionMethod === "recovery" ? "recoveryLogin" : "currentPassword")}<PasswordInput normalize value={securityPassword}
                onChange={setSecurityPassword} errorMessage={text("passwordLengthError")} /></label>
            )}
            {showCredentialReauthFields && (
              <label>{text("selectSecondFactor")}
                <select value={secondFactorValue} onChange={(event) =>
                  chooseFactor(event.target.value)}>
                  {factorOptions.map((item) =>
                    <option key={`${item.kind}:${item.id}`}
                      value={`${item.kind}:${item.id}`}>{item.label}</option>)}
                </select>
              </label>
            )}
            {showCredentialReauthFields
              && ownerStatus?.mfa_policy === "passkey_totp"
              && thirdFactorOptions.length > 0 && (
              <label>{text("selectThirdFactor")}
                <select value={thirdFactorValue} onChange={(event) => {
                  const [kind, id] = event.target.value.split(":");
                  if (kind === "passkey") setSelectedPasskeyId(id);
                  if (kind === "totp") setSelectedTotpId(id);
                }}>
                  {thirdFactorOptions.map((item) =>
                    <option key={`${item.kind}:${item.id}`}
                      value={`${item.kind}:${item.id}`}>{item.label}</option>)}
                </select>
              </label>
            )}
            {credentialDialogStep !== 2
              && (credentialDialog === "passkeyRecovery"
                ? credentialDialogStep === 0
                : Boolean(preparedCredentialProof))
              && (ownerStatus?.mfa_policy === "totp"
              || ownerStatus?.mfa_policy === "passkey_totp"
              || (ownerStatus?.mfa_policy === "passkey_totp_any" && loginSecondFactor === "totp")) && (
              <label>{text("freshTotp")}<input required inputMode="numeric" pattern="[0-9]{6}"
                value={securityCode} onChange={(event) => setSecurityCode(event.target.value)} /></label>
            )}
            {credentialDialogStep === 0 && credentialDialog === "totp" && !newTotpSecret && (
              <>
                <button type="button" disabled={
                    securityBusy || !newTotpLabel.trim()
                    || (restoreCredential && !passkeyRecoveryKey.trim())
                  }
                  onClick={() => void prepareAdditionalTotp()}>{text("prepareTotp")}</button>
              </>
            )}
            {credentialDialogStep === 1 && credentialDialog === "totp" && newTotpSecret && (
              <>
                <p>{text("totpNewDeviceExplain")}</p>
                {newTotpUri && <QRCodeSVG value={newTotpUri} size={190} title={text("totpQr")} />}
                <code className="secret">{newTotpSecret}</code>
                {preparedCredentialProof && (
                  <label>{text("confirmNewTotp")}<input inputMode="numeric" pattern="[0-9]{6}"
                    value={newTotpCode} onChange={(event) => setNewTotpCode(event.target.value)} /></label>
                )}
              </>
            )}
            {credentialDialog === "remove" && pendingRemoval && (
              <div className="warning" role="alert">
                <strong>{pendingRemoval.label}</strong>
                <p>{text("removeCredentialWarning")}</p>
              </div>
            )}
            {credentialDialogStep === 2 && newPasskeyRecoveryKey && (
              <>
                <p className="success-note">{text(restoreCredential
                  ? "credentialRecovered" : "credentialRecoveryKeySaved")}</p>
                <label>{text("passkeyRecoveryKey")}
                  <textarea readOnly value={newPasskeyRecoveryKey} />
                </label>
              </>
            )}
            {credentialDialog === "totp" && credentialDialogStep === 2
              && newTotpSecret && (
              <>
                <p className="success-note">{text(restoreCredential
                  ? "credentialRecovered" : "totpAddedSuccess")}</p>
                <p>{text("credentialChangedRelogin")}</p>
                <label>{text("totpRecoveryKey")}
                  <code className="secret">{newTotpSecret}</code>
                </label>
              </>
            )}
          </div>
          <footer className="dialog-actions">
            <button type="button" className="secondary"
              onClick={closeCredentialDialog}>
              {text("cancel")}
            </button>
            {credentialDialog === "passkey" && credentialDialogStep === 0
              && !preparedPasskeyRegistration && (
              <button type="button" disabled={
                  securityBusy || !newPasskeyLabel.trim()
                  || (restoreCredential && !passkeyRecoveryKey.trim())
                }
                onClick={() => void prepareAdditionalPasskey()}>{text("registerPasskey")}</button>
            )}
            {credentialDialog === "passkey" && credentialDialogStep === 0
              && preparedPasskeyRegistration && !preparedCredentialProof && (
              <button type="button" disabled={securityBusy}
                onClick={() => void prepareAdditionalPasskeyProof()}>
                {text("prepareTotpProof")}
              </button>
            )}
            {credentialDialog === "passkey" && credentialDialogStep === 0
              && preparedPasskeyRegistration && preparedCredentialProof && (
              <button type="button" disabled={
                securityBusy || !newPasskeyLabel.trim()
                || (currentTotpRequired && !securityCode)
              }
                onClick={() => void registerAdditionalPasskey()}>{text("addPasskey")}</button>
            )}
            {credentialDialog === "totp" && credentialDialogStep === 1
              && newTotpSecret && !preparedCredentialProof && (
              <button type="button" disabled={securityBusy}
                onClick={() => void prepareAdditionalTotpProof()}>
                {text("prepareTotpProof")}
              </button>
            )}
            {credentialDialog === "totp" && credentialDialogStep === 1
              && newTotpSecret && preparedCredentialProof && (
              <button type="button" disabled={
                securityBusy || !newTotpCode || (currentTotpRequired && !securityCode)
              }
                onClick={() => void registerAdditionalTotp()}>{text("addTotp")}</button>
            )}
            {credentialDialog === "remove" && pendingRemoval && (
              <button type="button" className="danger-button" disabled={securityBusy}
                onClick={() => void removeCredential(pendingRemoval.kind, pendingRemoval.id)}>
                {text("confirmRemove")}
              </button>
            )}
            {credentialDialog === "hello" && (
              <button type="button" disabled={windowsBusy}
                onClick={() => void registerWindowsCredential()}>
                {text("registerWindowsHello")}
              </button>
            )}
            {credentialDialog === "password" && (
              preparedCredentialProof
                ? <button type="button" disabled={
                    passwordRegistrationBusy || (currentTotpRequired && !securityCode)
                  }
                    onClick={(event) => void addLocalPassword(event)}>
                    {text("addPassword")}
                  </button>
                : <button type="button" disabled={securityBusy}
                    onClick={() => void prepareCredentialProof()}>
                    {text("prepareTotpProof")}
                  </button>
            )}
            {credentialDialog === "changePassword" && (
              preparedCredentialProof
                ? <button type="button" disabled={
                    securityBusy || !changedPassword
                    || (currentTotpRequired && !securityCode)
                  }
                    onClick={(event) => void rotatePassword(event)}>
                    {text("changePassword")}
                  </button>
                : <button type="button" disabled={securityBusy || !changedPassword}
                    onClick={() => void prepareCredentialProof()}>
                    {text("prepareTotpProof")}
                  </button>
            )}
            {credentialDialog === "passkey" && credentialDialogStep === 2 && (
              <button type="button" onClick={closeCredentialDialog}>
                {text("finishCredentialSetup")}
              </button>
            )}
            {credentialDialog === "totp" && credentialDialogStep === 2 && (
              <button type="button" onClick={closeCredentialDialog}>
                {text("finishCredentialSetup")}
              </button>
            )}
            {credentialDialog === "passkeyRecovery" && credentialDialogStep === 0 && (
              <button type="button" disabled={securityBusy}
                onClick={() => void loadPasskeyRecoveryKey()}>
                {text("showPasskeyRecoveryKey")}
              </button>
            )}
            {credentialDialog === "passkeyRecovery" && credentialDialogStep === 2 && (
              <button type="button" onClick={closeCredentialDialog}>
                {text("finishCredentialSetup")}
              </button>
            )}
          </footer>
        </dialog>
      )}
      {backupDialog && (
        <dialog open className="wizard-dialog" aria-labelledby="backup-dialog-title">
          <header className="dialog-header">
            <div>
              <p className="eyebrow">{text("backupRestore")}</p>
              <h2 id="backup-dialog-title">{text(
                backupDialog === "create" ? "createBackup"
                  : backupDialog === "delete" ? "deleteBackup" : "restoreBackup"
              )}</h2>
            </div>
            <button type="button" className="icon-button" aria-label={text("cancel")}
              onClick={closeBackupDialog}>×</button>
          </header>
          {backupDialog === "delete" && pendingBackupRemoval ? (
            <div>
              <div className="dialog-body">
                <p className="warning" role="alert">
                  {text("deleteBackupSecurityWarning")}
                </p>
                {backupError && <p className="error" role="alert">{backupError}</p>}
                <code className="secret">{pendingBackupRemoval.path}</code>
                {sessionMethod !== "windows" && (
                  <label>{text(sessionMethod === "recovery" ? "recoveryLogin" : "currentPassword")}<PasswordInput normalize value={securityPassword}
                    onChange={setSecurityPassword} errorMessage={text("passwordLengthError")} /></label>
                )}
                <label>{text("selectSecondFactor")}
                  <select value={secondFactorValue}
                    onChange={(event) => chooseFactor(event.target.value)}>
                    {factorOptions.map((item) =>
                      <option key={`${item.kind}:${item.id}`}
                        value={`${item.kind}:${item.id}`}>{item.label}</option>)}
                  </select>
                </label>
                {ownerStatus?.mfa_policy === "passkey_totp"
                  && thirdFactorOptions.length > 0 && (
                  <label>{text("selectThirdFactor")}
                    <select value={thirdFactorValue} onChange={(event) => {
                      const [kind, id] = event.target.value.split(":");
                      if (kind === "passkey") setSelectedPasskeyId(id);
                      if (kind === "totp") setSelectedTotpId(id);
                    }}>
                      {thirdFactorOptions.map((item) =>
                        <option key={`${item.kind}:${item.id}`}
                          value={`${item.kind}:${item.id}`}>{item.label}</option>)}
                    </select>
                  </label>
                )}
                {(ownerStatus?.mfa_policy === "totp"
                  || ownerStatus?.mfa_policy === "passkey_totp"
                  || (ownerStatus?.mfa_policy === "passkey_totp_any"
                    && loginSecondFactor === "totp")) && (
                  <label>{text("freshTotp")}<input inputMode="numeric" pattern="[0-9]{6}"
                    value={securityCode} onChange={(event) => setSecurityCode(event.target.value)} /></label>
                )}
              </div>
              <footer className="dialog-actions">
                <button type="button" className="secondary" onClick={closeBackupDialog}>
                  {text("cancel")}
                </button>
                <button type="button" className="danger-button" disabled={securityBusy}
                  onClick={() => void deleteBackup(pendingBackupRemoval)}>
                  {text("confirmDeleteBackup")}
                </button>
              </footer>
            </div>
          ) : backupDialog === "create" ? (
            <form onSubmit={createBackup}>
              <div className="dialog-body">
                <ol className="step-list">
                  <li>{text("backupDialogStep1")}</li>
                  <li>{text("backupDialogStep2")}</li>
                  <li>{text("backupDialogStep3")}</li>
                </ol>
                <p className="warning" role="note">{text("backupSecretWarning")}</p>
                {ownerStatus?.credential_kind === "recovery" && !ownerStatus.additional_password_registered && (
                  <>
                    <p className="warning">{text("backupRecoveryWarning")}</p>
                    <label className="authentication-choice">
                      <input required type="checkbox" checked={backupRecoveryAcknowledged}
                        onChange={(event) => setBackupRecoveryAcknowledged(event.target.checked)} />
                      {text("backupRecoveryConfirmed")}
                    </label>
                  </>
                )}
                <label>{text("backupPassword")}<PasswordInput strong value={backupPassword}
                  onChange={setBackupPassword} errorMessage={text("passwordStrengthError")} /></label>
              </div>
              <footer className="dialog-actions">
                <button type="button" className="secondary" onClick={closeBackupDialog}>{text("cancel")}</button>
                <button disabled={savingBackup}>{text("chooseSaveLocation")}</button>
              </footer>
            </form>
          ) : (
            <form onSubmit={replacementBackup ? replaceBackup : (event) => void restoreBackup(event)}>
              <div className="dialog-body">
                <ol className="step-list">
                  <li>{text("restoreDialogStep1")}</li>
                  <li>{text("restoreDialogStep2")}</li>
                  <li>{text("restoreDialogStep3")}</li>
                </ol>
                <p className="warning" role="alert">{text("replacementWarning")}</p>
                {backupError && <p className="error" role="alert">{backupError}</p>}
                {!selectedBackup && <button type="button" onClick={() => void chooseBackupFile()}>{text("chooseBackupFile")}</button>}
                {(selectedBackup || backupFilePath) && <code className="secret">{selectedBackup?.path ?? backupFilePath}</code>}
                <label>{text("backupPassword")}<PasswordInput value={restorePassword}
                  onChange={setRestorePassword} errorMessage={text("passwordLengthError")} /></label>
                {replacementBackup && (
                  <>
                    {!preparedBackupProof && <>
                      {sessionMethod !== "windows" && <label>{text(sessionMethod === "recovery" ? "recoveryLogin" : "currentPassword")}<PasswordInput normalize
                        value={replacementPassword} onChange={setReplacementPassword}
                        errorMessage={text("passwordLengthError")} /></label>}
                      <label>{text("selectSecondFactor")}
                        <select value={secondFactorValue}
                          onChange={(event) => chooseFactor(event.target.value)}>
                          {factorOptions.map((item) =>
                            <option key={`${item.kind}:${item.id}`}
                              value={`${item.kind}:${item.id}`}>{item.label}</option>)}
                        </select>
                      </label>
                      {ownerStatus?.mfa_policy === "passkey_totp"
                        && thirdFactorOptions.length > 0 && (
                        <label>{text("selectThirdFactor")}
                          <select value={thirdFactorValue} onChange={(event) => {
                            const [kind, id] = event.target.value.split(":");
                            if (kind === "passkey") setSelectedPasskeyId(id);
                            if (kind === "totp") setSelectedTotpId(id);
                          }}>
                            {thirdFactorOptions.map((item) =>
                              <option key={`${item.kind}:${item.id}`}
                                value={`${item.kind}:${item.id}`}>{item.label}</option>)}
                          </select>
                        </label>
                      )}
                    </>}
                    {preparedBackupProof && ownerStatus?.mfa_policy !== "passkey"
                      && (ownerStatus?.mfa_policy !== "passkey_totp_any"
                        || loginSecondFactor === "totp") && (
                      <label>{text("freshTotp")}<input inputMode="numeric" pattern="[0-9]{6}"
                        value={replacementCode} onChange={(event) => setReplacementCode(event.target.value)} /></label>
                    )}
                    <label className="authentication-choice">
                      <input type="checkbox" checked={replacementConfirmed}
                        onChange={(event) => setReplacementConfirmed(event.target.checked)} />
                      {text("replacementConfirm")}
                    </label>
                  </>
                )}
              </div>
              <footer className="dialog-actions">
                <button type="button" className="secondary" onClick={closeBackupDialog}>{text("cancel")}</button>
                {replacementBackup && !preparedBackupProof
                  ? <button type="button" disabled={replacementBusy}
                      onClick={() => void prepareBackupReplacementProof()}>
                      {text("prepareTotpProof")}
                    </button>
                  : <button disabled={
                      replacementBusy
                      || (replacementBackup !== "" && !replacementConfirmed)
                      || Boolean(
                        replacementBackup && currentTotpRequired && !replacementCode
                      )
                    }>
                      {text(replacementBackup ? "replacementAction" : "validateBackup")}
                    </button>}
              </footer>
            </form>
          )}
        </dialog>
      )}
    </main>
  );
}
