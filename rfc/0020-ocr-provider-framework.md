# RFC 0020 - OCR Provider Framework

Status: Draft

Owner: VitaFabric

Depends On:
- RFC-0001 Platform Direction
- RFC-0002 Platform Core Architecture
- RFC-0004 Capability Model
- RFC-0006 Plugin Runtime
- RFC-0013 VitaFabric Data Contracts

---

# Ziel

OCR soll als austauschbarer Provider innerhalb der LifeLedger Plattform unterstützt werden.

OCR ist keine Gesundheitsfunktion.

OCR erzeugt:

- abgeleiteten Text
- Strukturinformationen
- Bounding Boxes
- Qualitätsmetadaten
- Provenienz

OCR erzeugt nicht:

- Diagnosen
- medizinische Interpretation
- FHIR-Ressourcen
- Dokumentklassifikation

---

# Architektur

LifeLedger UI
↓
VitaFabric OCR API
↓
OCR Provider
↓
OCR Result
↓
VitaFabric Storage

---

# Verantwortlichkeiten

## LifeLedger

Verantwortlich für:

- Dokumentanzeige
- OCR-Start
- OCR-Review
- Nutzerkorrekturen

Nicht verantwortlich für:

- OCR-Ausführung
- OCR-Speicherung
- OCR-Provenienz

## VitaFabric

Verantwortlich für:

- Dokumenthaltung
- OCR-Aufträge
- OCR-Provenienz
- OCR-Ergebnismodell
- Speicherung
- Audit

## OCR Provider

Verantwortlich für:

- Texterkennung
- Bounding Boxes
- Confidence Scores

Weder Provider noch Plugin dürfen Daten direkt speichern.

---

# Provider-Klassen

## Local OCR

Beispiele:

- Tesseract
- PaddleOCR
- EasyOCR

## AI OCR

Beispiele:

- Vision Models
- multimodale LLMs

## Cloud OCR

Beispiele:

- Azure OCR
- AWS Textract
- Google Document AI

Cloud OCR benötigt separate Consent-Freigabe.

---

# Capability Modell

Neue Capabilities:

OCR_EXECUTE

OCR_READ_RESULT

OCR_DELETE_RESULT

Cloud OCR zusätzlich:

OCR_EXTERNAL_TRANSFER

---

# Event Bus

Neue Events:

OCR_JOB_CREATED

OCR_JOB_STARTED

OCR_JOB_COMPLETED

OCR_JOB_FAILED

OCR_REVIEW_COMPLETED

OCR_RESULT_DELETED

---

# Prinzipien

- Local First
- Provider austauschbar
- Keine Cloud-Pflicht
- Vollständige Provenienz
- Bounding Boxes verpflichtend
- Originaldokument unverändert
