# OCR Provider API Specification

Version: 1.0

---

# OCR Provider Interface

interface OCRProvider

## getMetadata()

Liefert:

- Provider ID
- Version
- unterstützte Formate
- unterstützte Sprachen

---

## startOCRJob()

Input:

{
  "document_id": "",
  "language": "deu",
  "options": {}
}

Output:

{
  "job_id": ""
}

---

## getJobStatus()

Output:

QUEUED
RUNNING
FAILED
COMPLETED

---

## getResult()

Output:

OCRResult

---

# Fehler

INVALID_DOCUMENT

UNSUPPORTED_FORMAT

OCR_ENGINE_ERROR

TIMEOUT

ACCESS_DENIED

---

# Performance

Provider darf keine UI blockieren.

Asynchrone Verarbeitung verpflichtend.

---

# Offline Verhalten

Local OCR Provider:

MUSS offline funktionieren.

Cloud OCR Provider:

DARF Netzwerk benötigen.

MUSS aber optional bleiben.

---

## Provider Registry

Provider ID

Version

Capabilities

Supported Formats

Supported Languages

Deployment Mode

---

## Dokumentzugriff

Provider erhält niemals Dateipfade.

Provider erhält niemals Datenbankzugriff.

Provider verwendet:

acquireDocumentStream(document_id)

über VitaFabric.

---

## Provider Capabilities

LOCAL_OCR

CLOUD_OCR

AI_OCR

MULTI_LANGUAGE

BATCH_PROCESSING

LAYOUT_EXTRACTION

---

## Cancellation

cancelJob(job_id)

muss implementiert werden.

---

## Health Check

healthCheck()

muss implementiert werden.

---

## Provider Versionierung

SemVer verpflichtend

Major Versions dürfen inkompatibel sein.
