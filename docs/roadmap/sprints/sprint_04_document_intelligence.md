**Gültigkeitsvermerk:** OCR, automatische Klassifikation und Extraktion sind
nicht Teil des aktuellen Offline-Slices. Sie sind durch dieses frühe Dokument
nicht zur Umsetzung freigegeben und benötigen ein eigenes Produkt-, Datenschutz-,
Sicherheits- und Zweckbestimmungsreview. Für den Slice gilt ausschließlich der
[Implementation Contract](../../implementation/first-offline-slice.md); reale
Gesundheitsdaten bleiben ausgeschlossen.

# Sprint 04 - Document Intelligence

## Ziel

Intelligente Dokumentverarbeitung auf Basis OCR.

---

# Epic 4.1 OCR Pipeline

## Workflow

PDF
↓
OCR
↓
Text
↓
Review
↓
Speichern

## Anforderungen

Keine automatische Übernahme.

---

# Epic 4.2 Dokumentklassifikation

## Erkennen

- Arztbrief
- Befund
- Labor
- Entlassbrief
- Rezept
- Impfpass

---

# Epic 4.3 Automatische Titel

## Beispiel

labor_2027.pdf

→

Großes Blutbild

---

# Epic 4.4 OCR Review Dialog

## Ablauf

Dokument importieren
↓
OCR Ergebnis
↓
Benutzer prüft
↓
Benutzer bestätigt
↓
Speichern

---

# Epic 4.5 Strukturierte Daten

## Extrahieren

- Datum
- Arzt
- Fachrichtung
- Dokumenttyp

---

# Tests

- OCR Qualität
- Dokumentklassifikation
- Mehrsprachige Dokumente

---

# Sprint-Abnahme

- [ ] OCR aktiv
- [ ] Titelvorschläge
- [ ] Klassifikation vorhanden
- [ ] Benutzerbestätigung erforderlich
