# OCR Review State Machine

Version: 1.0

Status: Draft

---

# Ziel

Definiert den vollständigen Lebenszyklus eines OCR-Ergebnisses.

Review-Status und OCR-Ausführungsstatus sind getrennte Konzepte.

---

# OCR Job Status

QUEUED

RUNNING

CANCELLED

FAILED

COMPLETED

---

# OCR Review Status

RAW

REVIEW_PENDING

APPROVED

REJECTED

REOPENED

SUPERSEDED

---

# Zustandsübergänge

RAW
↓
REVIEW_PENDING

REVIEW_PENDING
↓
APPROVED

REVIEW_PENDING
↓
REJECTED

REJECTED
↓
REOPENED

REOPENED
↓
REVIEW_PENDING

APPROVED
↓
SUPERSEDED

---

# Bedeutungen

RAW

OCR wurde erzeugt.

Noch keine Benutzerprüfung.

---

REVIEW_PENDING

Zur Prüfung vorgesehen.

Noch keine finale Entscheidung.

---

APPROVED

Benutzer hat Ergebnis freigegeben.

---

REJECTED

Benutzer lehnt Ergebnis ab.

---

REOPENED

Erneute Prüfung erforderlich.

---

SUPERSEDED

Ergebnis wurde durch einen neuen OCR-Lauf ersetzt.

---

# Rechte

OCR_EXECUTE

OCR starten

---

OCR_REVIEW

Review durchführen

---

OCR_APPROVE

Review freigeben

---

OCR_REJECT

Review ablehnen

---

OCR_REOPEN

Review erneut öffnen

---

OCR_CANCEL_JOB

Laufenden Job abbrechen

---

# Konfliktregeln

Nur eine aktive Review-Version pro OCR-Ergebnis.

Parallele Bearbeitung:

Optimistic Locking

Version Counter

Review-Version erhöhen

---

# Re-OCR

Neuer OCR Lauf erzeugt:

neues OCR Result

neue Provenienz

neue Review Historie

altes Ergebnis → SUPERSEDED

---

# Audit

Review gestartet

Review abgeschlossen

Review abgelehnt

Review freigegeben

Review erneut geöffnet

müssen auditierbar sein.

Audit darf keine OCR-Inhalte enthalten.
