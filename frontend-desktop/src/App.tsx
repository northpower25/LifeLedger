import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { isTauri } from "@tauri-apps/api/core";
import { save } from "@tauri-apps/plugin-dialog";
import { writeTextFile } from "@tauri-apps/plugin-fs";
import { QRCodeSVG } from "qrcode.react";
import { api, FhirResource } from "./api";
import { backupAge, backupFilename, backupOverdue, BackupEntry, saveBackup, writeNewBackup } from "./backup";
import { createDocumentPreview, DocumentAttachment, DocumentPreview, documentContentType, getDocumentAttachment, releaseDocumentPreview } from "./documents";
import { Locale, message } from "./i18n";

type OwnerStatus = { owner_exists: boolean; owner_confirmed: boolean };
type TimelineEntry = {
  occurred_at: string;
  resource_type: string;
  resource: FhirResource;
};
type PatientDto = FhirResource & {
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
};

function base64(bytes: Uint8Array): string {
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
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
  const [locale, setLocale] = useState<Locale>("de");
  const [ownerStatus, setOwnerStatus] = useState<OwnerStatus>();
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [totp, setTotp] = useState("");
  const [totpSecret, setTotpSecret] = useState("");
  const [totpUri, setTotpUri] = useState("");
  const [token, setToken] = useState("");
  const [patientName, setPatientName] = useState("");
  const [patientPreviousNames, setPatientPreviousNames] = useState("");
  const [patientBirthDate, setPatientBirthDate] = useState("1985-03-10");
  const [patientGender, setPatientGender] = useState("unknown");
  const [patientPhone, setPatientPhone] = useState("");
  const [patientEmail, setPatientEmail] = useState("");
  const [patientCity, setPatientCity] = useState("");
  const [patientCountry, setPatientCountry] = useState("");
  const [coveragePayor, setCoveragePayor] = useState("");
  const [insuranceNumber, setInsuranceNumber] = useState("");
  const [coverageCountry, setCoverageCountry] = useState("DE");
  const [medicationName, setMedicationName] = useState("");
  const [documentTitle, setDocumentTitle] = useState("");
  const [documentFile, setDocumentFile] = useState<File>();
  const [backupPassword, setBackupPassword] = useState("");
  const [restorePassword, setRestorePassword] = useState("");
  const [patients, setPatients] = useState<PatientDto[]>([]);
  const [coverages, setCoverages] = useState<CoverageResource[]>([]);
  const [selectedPatient, setSelectedPatient] = useState("");
  const [timeline, setTimeline] = useState<TimelineEntry[]>([]);
  const [selectedDocument, setSelectedDocument] = useState<DocumentAttachment>();
  const [error, setError] = useState("");
  const [backupStatus, setBackupStatus] = useState("");
  const [backupError, setBackupError] = useState("");
  const [savingBackup, setSavingBackup] = useState(false);
  const [backupHistory, setBackupHistory] = useState<BackupEntry[] | null>(null);
  const [historyError, setHistoryError] = useState(false);
  const [now, setNow] = useState(Date.now());
  const historyVersion = useRef(0);
  const patientVersion = useRef(0);
  const timelineVersion = useRef(0);
  const selectedPatientRef = useRef("");
  const documentInput = useRef<HTMLInputElement>(null);
  const [recovering, setRecovering] = useState(false);
  const [recoveryStatus, setRecoveryStatus] = useState("");
  const [replacementBackup, setReplacementBackup] = useState("");
  const [replacementPassword, setReplacementPassword] = useState("");
  const [replacementCode, setReplacementCode] = useState("");
  const [replacementConfirmed, setReplacementConfirmed] = useState(false);
  const [replacementBusy, setReplacementBusy] = useState(false);
  const text = useMemo(() => (key: Parameters<typeof message>[1]) => message(locale, key), [locale]);

  useEffect(() => {
    api<OwnerStatus>("/owner/status")
      .then(setOwnerStatus)
      .catch(() => setError(text("error")));
  }, [text]);

  useEffect(() => {
    let active = true;
    const version = ++historyVersion.current;
    setBackupHistory(null);
    setHistoryError(false);
    if (token) {
      api<BackupEntry[]>("/backup/history", {}, token)
        .then((entries) => { if (active && historyVersion.current === version) setBackupHistory(entries); })
        .catch(() => { if (active && historyVersion.current === version) setHistoryError(true); });
    }
    return () => { active = false; };
  }, [token]);

  useEffect(() => {
    if (!token) return;
    setNow(Date.now());
    const timer = window.setInterval(() => setNow(Date.now()), 60_000);
    return () => window.clearInterval(timer);
  }, [token]);

  async function submit(event: FormEvent, operation: () => Promise<void>) {
    event.preventDefault();
    setError("");
    try {
      await operation();
    } catch (failure) {
      setError(failure === "local_api_timeout" ? text("operationTimedOut") : text("error"));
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
    setTimeline([]);
    setSelectedDocument(undefined);
    setSelectedPatient(patientId);
  }

  async function setup(event: FormEvent) {
    await submit(event, async () => {
      const result = await api<{ totp_secret: string; totp_uri: string }>("/owner/setup", {
        method: "POST",
        body: JSON.stringify({ display_name: displayName, password }),
      });
      setTotpSecret(result.totp_secret);
      setTotpUri(result.totp_uri);
      setOwnerStatus({ owner_exists: true, owner_confirmed: false });
    });
  }

  async function confirmSetup(event: FormEvent) {
    await submit(event, async () => {
      const session = await api<{ access_token: string }>("/owner/setup/confirm", {
        method: "POST",
        body: JSON.stringify({ password, code: totp }),
      });
      setToken(session.access_token);
      setTotpSecret("");
      setTotpUri("");
      setOwnerStatus({ owner_exists: true, owner_confirmed: true });
      await refreshPatients(session.access_token);
    });
  }

  async function resumeSetup(event: FormEvent) {
    await submit(event, async () => {
      const result = await api<{ totp_secret: string; totp_uri: string }>("/owner/setup/resume", {
        method: "POST",
        body: JSON.stringify({ password }),
      });
      setTotpSecret(result.totp_secret);
      setTotpUri(result.totp_uri);
    });
  }

  async function unlock(event: FormEvent) {
    await submit(event, async () => {
      const session = await api<{ access_token: string }>("/owner/unlock", {
        method: "POST",
        body: JSON.stringify({ password, code: totp }),
      });
      setToken(session.access_token);
      await refreshPatients(session.access_token);
    });
  }

  async function addPatient(event: FormEvent) {
    await submit(event, async () => {
      const telecom = [
        ...(patientPhone ? [{ system: "phone", value: patientPhone, use: "home" }] : []),
        ...(patientEmail ? [{ system: "email", value: patientEmail, use: "home" }] : []),
      ];
      const addresses = patientCity || patientCountry
        ? [{ ...(patientCity ? { city: patientCity } : {}), ...(patientCountry ? { country: patientCountry } : {}) }]
        : [];
      const patient = await api<PatientDto>("/patients", {
        method: "POST",
        body: JSON.stringify({
          current_name: patientName,
          previous_names: patientPreviousNames.split(",").map((name) => name.trim()).filter(Boolean),
          birth_date: patientBirthDate,
          gender: patientGender,
          telecom,
          addresses,
          synthetic: true,
        }),
      }, token);
      setPatientName("");
      setPatientPreviousNames("");
      setPatientPhone("");
      setPatientEmail("");
      setPatientCity("");
      setPatientCountry("");
      setPatients((current) => [...current.filter((record) => record.id !== patient.id), patient]);
      selectPatient(patient.id);
    });
  }

  async function refreshCoverages(patientId = selectedPatient) {
    if (!patientId) {
      setCoverages([]);
      return;
    }
    const records = await api<CoverageResource[]>(
      `/coverages?beneficiary_id=${encodeURIComponent(patientId)}`,
      {},
      token,
    );
    setCoverages(records);
  }

  async function addCoverage(event: FormEvent) {
    await submit(event, async () => {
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
              valueString: coverageCountry,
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
      const contentType = documentContentType(documentFile);
      if (!contentType) throw new Error("unsupported_file");
      const content = base64(new Uint8Array(await documentFile.arrayBuffer()));
      await api(`/patients/${selectedPatient}/documents`, {
        method: "POST",
        body: JSON.stringify({
          patient_id: selectedPatient,
          title: documentTitle,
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
    if (backupPassword.length < 12) {
      setBackupError(text("backupPasswordInvalid"));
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
          body: JSON.stringify({ passphrase: backupPassword }),
        }, token);
        return result.backup_base64;
      };
      if (isTauri()) {
        const path = await saveBackup(
          () => save({
            defaultPath: backupFilename(new Date()),
            filters: [{ name: "LifeLedger Backup", extensions: ["llbackup"] }],
          }),
          create,
          (path, content) => writeNewBackup(path, content, writeTextFile),
        );
        setBackupStatus(path === null ? text("backupCancelled") : `${text("backupSaved")} ${path}`);
        if (path !== null) {
          ++historyVersion.current;
          try {
            await api<BackupEntry>("/backup/saved", {
              method: "POST",
              body: JSON.stringify({ path }),
            }, token);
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
      if (!file || restorePassword.length < 12) throw new Error("invalid_backup_input");
      const backupBase64 = (await file.text()).trim();
      await api("/backup/validate", {
        method: "POST",
        body: JSON.stringify({
          passphrase: restorePassword,
          backup_base64: backupBase64,
        }),
      }, token);
      setReplacementBackup(backupBase64);
      setReplacementConfirmed(false);
    } catch {
      setBackupError(text("recoveryFailed"));
    } finally {
      setReplacementBusy(false);
    }
  }

  async function replaceBackup(event: FormEvent) {
    event.preventDefault();
    setBackupError("");
    setReplacementBusy(true);
    try {
      await api("/backup/replace", {
        method: "POST",
        body: JSON.stringify({
          passphrase: restorePassword,
          backup_base64: replacementBackup,
          password: replacementPassword,
          code: replacementCode,
        }),
      }, token);
      setToken("");
      ++patientVersion.current;
      ++timelineVersion.current;
      selectedPatientRef.current = "";
      setPatients([]);
      setSelectedPatient("");
      setTimeline([]);
      setSelectedDocument(undefined);
      setBackupPassword("");
      setRestorePassword("");
      setReplacementBackup("");
      setReplacementPassword("");
      setReplacementCode("");
      setOwnerStatus({ owner_exists: true, owner_confirmed: true });
      setRecoveryStatus(text("recoverySucceeded"));
    } catch {
      setBackupError(text("replacementFailed"));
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
    if (!file || backupPassword.length < 12) {
      setError(text("recoveryInputInvalid"));
      return;
    }
    setRecovering(true);
    try {
      await api("/backup/recover", {
        method: "POST",
        body: JSON.stringify({
          passphrase: backupPassword,
          backup_base64: (await file.text()).trim(),
        }),
      });
      setBackupPassword("");
      setRestorePassword("");
      setReplacementBackup("");
      setReplacementPassword("");
      setReplacementCode("");
      form.reset();
      setOwnerStatus({ owner_exists: true, owner_confirmed: true });
      setRecoveryStatus(text("recoverySucceeded"));
    } catch (error) {
      setError(error instanceof Error && error.message === "recovery_database_not_empty"
        ? text("recoveryNotEmpty") : text("recoveryFailed"));
    } finally {
      setRecovering(false);
    }
  }

  async function lock() {
    try {
      await api("/owner/lock", { method: "POST" }, token);
    } finally {
      setToken("");
      ++patientVersion.current;
      ++timelineVersion.current;
      selectedPatientRef.current = "";
      setPatients([]);
      setSelectedPatient("");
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

  return (
    <main>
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
          {token && <button className="secondary" disabled={savingBackup || replacementBusy} onClick={lock}>{text("lock")}</button>}
        </div>
      </header>

      <p className="warning" role="note">{text("syntheticWarning")}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {recoveryStatus && <p role="status">{recoveryStatus}</p>}
      {token && historyError && <p className="error" role="alert">{text("backupHistoryFailed")}</p>}
      {token && backupHistory && !historyError && (
        !latestBackup ? <p className="warning" role="note">{text("backupNever")}</p>
          : age === "future" || age === "invalid" ? <p className="warning" role="note">{text("backupClockWarning")}</p>
            : backupOverdue(latestBackup.saved_at, now) && <p className="warning" role="note">{text("backupReminder").replace("{days}", String(age))}</p>
      )}

      {!token && !totpSecret && ownerStatus?.owner_exists === false && (
        <>
          <form className="card narrow" onSubmit={setup}>
            <h2>{text("setup")}</h2>
            <label>{text("displayName")}<input required value={displayName} onChange={(event) => setDisplayName(event.target.value)} /></label>
            <label>{text("password")}<input required minLength={12} type="password" value={password} onChange={(event) => setPassword(event.target.value)} /></label>
            <button disabled={recovering}>{text("setup")}</button>
          </form>
          <form className="card narrow" onSubmit={recoverBackup}>
            <h2>{text("recover")}</h2>
            <p>{text("recoveryHint")}</p>
            <label>{text("backupFile")}<input required name="recoveryFile" type="file" accept=".llbackup,text/plain" /></label>
            <label>{text("backupPassword")}<input required minLength={12} type="password" value={backupPassword} onChange={(event) => setBackupPassword(event.target.value)} /></label>
            <button disabled={recovering}>{text("recover")}</button>
          </form>
        </>
      )}

      {!token && !totpSecret && ownerStatus?.owner_exists && !ownerStatus.owner_confirmed && (
        <form className="card narrow" onSubmit={resumeSetup}>
          <h2>{text("resumeSetup")}</h2>
          <label>{text("password")}<input required type="password" value={password} onChange={(event) => setPassword(event.target.value)} /></label>
          <button>{text("resumeSetup")}</button>
        </form>
      )}

      {!token && totpSecret && (
        <form className="card narrow" onSubmit={confirmSetup}>
          <h2>{text("confirm")}</h2>
          <p>{text("totpSetup")}</p>
          {totpUri && <QRCodeSVG value={totpUri} size={200} title={text("totpQr")} />}
          <code className="secret">{totpSecret}</code>
          <label>{text("totp")}<input required inputMode="numeric" pattern="[0-9]{6}" value={totp} onChange={(event) => setTotp(event.target.value)} /></label>
          <button>{text("confirm")}</button>
        </form>
      )}

      {!token && !totpSecret && ownerStatus?.owner_confirmed && (
        <form className="card narrow" onSubmit={unlock}>
          <h2>{text("unlock")}</h2>
          <label>{text("password")}<input required type="password" value={password} onChange={(event) => setPassword(event.target.value)} /></label>
          <label>{text("totp")}<input required inputMode="numeric" pattern="[0-9]{6}" value={totp} onChange={(event) => setTotp(event.target.value)} /></label>
          <button>{text("unlock")}</button>
        </form>
      )}

      {token && (
        <>
          <section className="card">
            <h2>{text("patient")}</h2>
            <button type="button" className="secondary" onClick={exportFhir}>{text("exportFhir")}</button>
            <form className="inline-form" onSubmit={addPatient}>
              <label>{text("patientName")}<input required value={patientName} onChange={(event) => setPatientName(event.target.value)} /></label>
              <label>{text("birthDate")}<input required type="date" value={patientBirthDate} onChange={(event) => setPatientBirthDate(event.target.value)} /></label>
              <label>{text("gender")}<select value={patientGender} onChange={(event) => setPatientGender(event.target.value)}>
                <option value="male">male</option><option value="female">female</option><option value="other">other</option><option value="unknown">unknown</option>
              </select></label>
              <button>{text("addPatient")}</button>
            </form>
            <div className="inline-form">
              <label>{text("previousNames")}<input value={patientPreviousNames} onChange={(event) => setPatientPreviousNames(event.target.value)} /></label>
              <label>{text("phone")}<input value={patientPhone} onChange={(event) => setPatientPhone(event.target.value)} /></label>
              <label>{text("email")}<input type="email" value={patientEmail} onChange={(event) => setPatientEmail(event.target.value)} /></label>
            </div>
            <div className="inline-form">
              <label>{text("city")}<input value={patientCity} onChange={(event) => setPatientCity(event.target.value)} /></label>
              <label>{text("country")}<input maxLength={2} value={patientCountry} onChange={(event) => setPatientCountry(event.target.value.toUpperCase())} /></label>
            </div>
            <label>{text("patient")}
              <select value={selectedPatient} onChange={(event) => selectPatient(event.target.value)}>
                <option value="" />
                {patients.map((patient) => (
                  <option key={patient.id} value={patient.id}>
                    {patient.current_name || patient.id}
                  </option>
                ))}
              </select>
            </label>
          </section>

          {selectedPatient && (
            <>
            <div className="columns">
              <section className="card">
                <h2>{text("document")}</h2>
                <form onSubmit={addDocument}>
                  <label>{text("documentTitle")}<input required value={documentTitle} onChange={(event) => setDocumentTitle(event.target.value)} /></label>
                  <label>{text("document")}<input ref={documentInput} required type="file" accept=".pdf,.png,.txt,application/pdf,image/png,text/plain" onChange={(event) => setDocumentFile(event.target.files?.[0])} /></label>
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
            <section className="card">
              <h2>{text("coverage")}</h2>
              <form className="inline-form" onSubmit={addCoverage}>
                <label>{text("payor")}<input required value={coveragePayor} onChange={(event) => setCoveragePayor(event.target.value)} /></label>
                <label>{text("insuranceNumber")}<input required value={insuranceNumber} onChange={(event) => setInsuranceNumber(event.target.value)} /></label>
                <label>{text("country")}<input required minLength={2} maxLength={2} value={coverageCountry} onChange={(event) => setCoverageCountry(event.target.value.toUpperCase())} /></label>
                <button>{text("addCoverage")}</button>
              </form>
              <ul>
                {coverages.map((coverage) => (
                  <li key={coverage.id}>
                    {coverage.payor[0]?.display} — {coverage.status}
                    {coverage.status !== "cancelled" && <button type="button" className="secondary" onClick={() => deleteCoverage(coverage.id)}>{text("cancelCoverage")}</button>}
                  </li>
                ))}
              </ul>
            </section>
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
                return (
                  <li key={entry.resource.id}>
                    <time>{new Date(entry.occurred_at).toLocaleString(locale)}</time>
                    <strong>{entry.resource_type}</strong>
                    {attachment
                      ? <button
                        type="button"
                        className="timeline-document"
                        onClick={() => setSelectedDocument(attachment)}
                      >
                        {attachment.title}
                      </button>
                      : <span>{entry.resource_type === "Patient"
                        ? String((entry.resource.name as Array<{ text?: string }> | undefined)?.[0]?.text ?? "")
                        : entry.resource_type === "MedicationStatement"
                          ? String((entry.resource.medicationCodeableConcept as { text?: string }).text ?? "")
                          : ""}
                      </span>}
                  </li>
                );
              })}
            </ol>
          </section>

          <section className="card">
            <h2>Backup</h2>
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
                <label>{text("backupPassword")}<input required minLength={12} type="password" value={backupPassword} onChange={(event) => setBackupPassword(event.target.value)} /></label>
                <button disabled={savingBackup || replacementBusy}>{text("backup")}</button>
              </form>
              {!replacementBackup && <form onSubmit={(event) => restoreBackup(event, (event.currentTarget.elements.namedItem("backup") as HTMLInputElement).files?.[0])}>
                <label>{text("backupFile")}<input required name="backup" type="file" accept=".llbackup,text/plain" /></label>
                <label>{text("backupPassword")}<input required minLength={12} type="password" value={restorePassword} onChange={(event) => setRestorePassword(event.target.value)} /></label>
                <button disabled={replacementBusy || savingBackup}>{text("restore")}</button>
              </form>}
            </div>
            {backupStatus && <p role="status">{backupStatus}</p>}
            {backupError && <p className="error" role="alert">{backupError}</p>}
            {replacementBackup && <form onSubmit={replaceBackup}>
              <p className="warning" role="note">{text("replacementWarning")}</p>
              <p>{text("replacementBackupHint")}</p>
              <label>{text("currentPassword")}<input required type="password" value={replacementPassword} onChange={(event) => setReplacementPassword(event.target.value)} /></label>
              <label>{text("freshTotp")}<input required inputMode="numeric" pattern="[0-9]{6}" value={replacementCode} onChange={(event) => setReplacementCode(event.target.value)} /></label>
              <label><span><input required type="checkbox" checked={replacementConfirmed} onChange={(event) => setReplacementConfirmed(event.target.checked)} /> {text("replacementConfirm")}</span></label>
              <div className="actions">
                <button disabled={replacementBusy || savingBackup || !replacementConfirmed}>{text("replacementAction")}</button>
                <button type="button" className="secondary" disabled={replacementBusy} onClick={() => { setReplacementBackup(""); setReplacementPassword(""); setReplacementCode(""); setBackupError(""); }}>{text("cancel")}</button>
              </div>
            </form>}
          </section>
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
    </main>
  );
}
