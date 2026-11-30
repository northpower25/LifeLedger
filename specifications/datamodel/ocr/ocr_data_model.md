# OCR Data Model

Version: 1.0

---

# OCRResult

{
  "ocr_result_id": "",
  "document_id": "",
  "provider_id": "",
  "provider_version": "",
  "status": "",
  "review_status": "",
  "pages": []
}

---

# OCRPage

{
"page_id": "",
"page_number": 1,
 
"page_width": 2480,
"page_height": 3508,
 
"dpi": 300,
 
"rotation": 0,
 
"coordinate_space": "PIXEL",
 
"lines": []
}

---

# OCRWord

{
  "word_id": "",
  "line_id": "",
  "page_id": "",
  "text": "",
  "confidence": 0.0,
  "reading_order": 0,
  "bounding_box": {}
}

---

# OCRLine

{
  "line_id": "",
  "reading_order": 1,
  "words": []
}

---

# Bounding Box

{
  "x": 100,
  "y": 250,

  "width": 50,
  "height": 20,

  "rotation": 0
}

Koordinatensystem:

Pixelbasiert

Ursprung links oben

---

# OCRProvenance

{
  "provider_id": "",
  "provider_version": "",
  "execution_time_utc": "",
  "language": "",
  "source_document_hash": "",
  "reviewed": false,
  "reviewed_by": null
}

---

# Review Status

RAW

REVIEW_PENDING

REVIEWED

APPROVED

REJECTED

---

# User Correction

{
  "word_id": "",
  "original_text": "",
  "corrected_text": "",
  "user_id": "",
  "timestamp": ""
}

---
Transformation

PDF Space

↓

Rasterization Space

↓

OCR Space

↓

Viewer Space

---

Mehrspaltige Dokumente

column_index
reading_order

---

# Speicherung

Original Dokument

OCR Result

Korrekturen

Provenienz

werden getrennt gespeichert.
