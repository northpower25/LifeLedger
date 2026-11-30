# Sprint 13 – OCR Vertical Slice MVP

Status: Proposed

Owner:
- VitaFabric
- OCR Provider Framework
- LifeLedger Desktop

Depends On:
- RFC-0002 Platform Core Architecture
- RFC-0004 Capability Model
- RFC-0005 Event Architecture
- RFC-0006 Plugin Runtime
- RFC-0013 VitaFabric Data Contracts
- RFC-0020 OCR Provider Framework

---

# Ziel

Dieser Sprint liefert den ersten funktionsfähigen OCR Vertical Slice
innerhalb der lokalen Windows-Laufzeit.

Der Sprint dient nicht der Produktfreigabe.

Der Sprint dient nicht der Verarbeitung realer Gesundheitsdaten.

Der Sprint dient dem Nachweis:

- OCR Provider Architektur funktioniert
- OCR Lifecycle funktioniert
- OCR Speicherung funktioniert
- OCR Review Workflow funktioniert
- VitaFabric wird nicht umgangen

Alle Tests verwenden ausschließlich synthetische Dokumente.

---

# Sprint Mission

Ein Benutzer soll in der Windows Desktop Anwendung:

1. ein synthetisches Dokument importieren

2. OCR starten

3. OCR Ergebnis anzeigen

4. OCR Ergebnis überprüfen

5. Korrekturen speichern

6. OCR Ergebnis in VitaFabric speichern

7. Audit- und Outbox-Ereignisse erzeugen

---

# Scope

## Enthalten

- Windows Desktop
- Local Runtime
- VitaFabric Integration
- OCR Provider Registry
- Mock OCR Provider
- Tesseract OCR Provider
- OCR Job Service
- OCR Result Storage
- OCR Review UI
- Bounding Boxes
- OCR Audit
- OCR Outbox Events

---

## Nicht enthalten

- Cloud OCR
- Azure OCR
- AWS Textract
- Google Document AI
- KI OCR
- FHIR Extraktion
- Dokumentklassifikation
- Diagnosen
- Medikamentenerkennung
- Laborwerterkennung
- Health Twin
- RAG
- Embeddings
- Mehrbenutzerbetrieb
- Synchronisierung

---

# Zielarchitektur

LifeLedger Desktop

↓

VitaFabric OCR Service

↓

OCR Provider Registry

↓

Tesseract Provider

↓

OCR Result

↓

Review Workflow

↓

VitaFabric Storage

↓

Outbox Event

---

# Implementierungsumfang

## EPIC 1

OCR Provider Registry

### Ergebnis

Provider können:

- registriert werden
- gefunden werden
- ausgewählt werden

### Referenzprovider

MockOCRProvider

TesseractOCRProvider

---

## EPIC 2

OCR Job Service

### APIs

POST /api/v1/ocr/jobs

GET /api/v1/ocr/jobs/{id}

DELETE /api/v1/ocr/jobs/{id}

GET /api/v1/ocr/results/{id}

---

### Zustände

QUEUED

RUNNING

FAILED

CANCELLED

COMPLETED

---

## EPIC 3

Tesseract Integration

### Technologie

Tesseract OCR

Deutsch

Englisch

Offline Paketierung

Keine Runtime Downloads

---

### Dokumenttypen

PDF

PNG

---

### Optional

JPG

nur sofern vom bestehenden Import unterstützt

---

## EPIC 4

OCR Speicherung

VitaFabric speichert:

- Dokumentreferenz
- OCR Result
- Bounding Boxes
- Review Status
- Provenienz

Provider speichern niemals selbst.

---

## EPIC 5

Review UI

Layout:

Links:

Originaldokument

Rechts:

OCR Text

---

### Highlighting

Text markieren

↓

Bounding Box anzeigen

Bounding Box auswählen

↓

OCR Text markieren

---

### Korrekturen

MVP:

Wortkorrektur

Zeilenkorrektur

Review State Änderung

---

## EPIC 6

Outbox Events

Version 1

---

Erforderliche Events

ocr.job_created.v1

ocr.job_completed.v1

ocr.job_failed.v1

ocr.review_approved.v1

ocr.review_rejected.v1

---

Streaming

Nicht erforderlich

---

Replay

Nicht erforderlich

---

DLQ

Nicht erforderlich

---

# Testdaten

Verzeichnis

fixtures/ocr/

---

Müssen enthalten

good_scan.pdf

medium_scan.pdf

poor_scan.pdf

rotated_scan.pdf

empty_page.pdf

invalid_file.pdf

good_scan.png

---

Alle Inhalte synthetisch.

---

# Akzeptanzfälle

## OCR-001

Dokumentimport

Gegeben:

gültiges PDF

Dann:

Dokument wird importiert

Dokumentreferenz wird erzeugt

---

## OCR-002

OCR Ausführung

Gegeben:

gültiges PDF

Wenn:

OCR gestartet

Dann:

Job wechselt

QUEUED

↓

RUNNING

↓

COMPLETED

---

## OCR-003

OCR Speicherung

Nach erfolgreichem OCR

existiert:

OCR Result

in VitaFabric

---

## OCR-004

Bounding Box Navigation

OCR Text auswählen

↓

Bounding Box wird angezeigt

---

## OCR-005

Review Workflow

OCR korrigieren

↓

Korrektur speichern

↓

Review State aktualisiert

---

## OCR-006

Outbox

Nach erfolgreichem OCR

existiert:

ocr.job_completed.v1

---

## OCR-007

Provider Isolation

Provider besitzt keinen:

- Datenbankzugriff

- direkten Dateizugriff

- direkten Speichervorgang

---

## OCR-008

Offline Betrieb

OCR funktioniert

ohne Internetverbindung

---

# Definition of Done

Der Sprint gilt als erfolgreich wenn:

✅ Mock Provider funktioniert

✅ Tesseract Provider funktioniert

✅ OCR Job Service funktioniert

✅ OCR Result Storage funktioniert

✅ Review UI funktioniert

✅ Bounding Boxes funktionieren

✅ Outbox Events werden erzeugt

✅ VitaFabric wird nicht umgangen

✅ Provider Isolation nachgewiesen

✅ Alle Tests mit synthetischen Daten erfolgreich

✅ Windows Desktop Demonstration möglich

---

# Ergebnis des Sprints

Nach Sprint 13 existiert ein vollständiger lokaler OCR Vertical Slice.

Der Benutzer kann:

Dokument importieren

↓

OCR ausführen

↓

OCR Ergebnis prüfen

↓

Korrekturen speichern

↓

OCR Ergebnis in VitaFabric persistieren

ohne Cloud-Komponenten und ohne reale Gesundheitsdaten.
