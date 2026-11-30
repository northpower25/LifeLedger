# OCR Provider Compliance Specification

Version: 1.0

Status: Draft

---

# Ziel

Nachweis der Austauschbarkeit von OCR Providern.

---

# Pflichtanforderungen

Jeder Provider MUSS unterstützen:

getMetadata()

startJob()

cancelJob()

getJobStatus()

getResult()

healthCheck()

---

# Kompatibilität

Provider Interface Version

1.0

Provider dürfen nur kompatible APIs verwenden.

---

# Compliance Tests

Provider Registration

Provider Discovery

Provider Versioning

Provider Cancellation

Provider Timeouts

Provider Error Handling

Provider Audit

Provider Provenance

Provider Bounding Boxes

---

# Referenz Provider

LocalMockOCRProvider

implementiert vollständige Referenzsuite.

---

# Austauschbarkeit

Folgende Provider müssen dieselben Ergebnisse liefern:

Tesseract

Mock Provider

PaddleOCR

Cloud Provider

Innerhalb definierter Toleranzen.

---

# Verboten

Direkte Speicherung

Direkter Datenbankzugriff

Direkte Dokumentpersistenz

Direkte Consent-Prüfung

Direkter Capability Check

Dies erfolgt ausschließlich über VitaFabric.
