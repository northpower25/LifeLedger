# OCR Review UI

Version: 1.0

# Ziel

Benutzer muss OCR Ergebnis prüfen und korrigieren können.

---

# Layout

Links:

Originaldokument

Rechts:

OCR Text

---

# Interaktion

Text markieren

↓

Bounding Box hervorheben

---

Bounding Box anklicken

↓

OCR Text selektieren

---

# Korrektur

Benutzer darf:

- Wort ändern
- Zeile ändern
- Seite neu bewerten

Nicht erlaubt:

- Originaldokument verändern

---

# Qualitätsanzeige

Je Wort:

Confidence Score

Farben:

>= 95 %

grün

>= 85 % und <95 %

gelb

<85 %

rot

---

# Filter

Unsichere Wörter anzeigen

Leere Bereiche anzeigen

Nur korrigierte Wörter anzeigen

---

# Multi Column Support

MUSS unterstützt werden.

# Rotation Support

MUSS unterstützt werden.

# Bounding Box Overlay

MUSS zoombeständig sein.

# Accessibility

WCAG 2.2 AA

Pflicht.

---

# Accessibility

WCAG 2.2 AA

Tastatursteuerung

Screenreader

Zoom

Dark Mode

---

# Audit

Review Start

Review Ende

Anzahl Korrekturen

Reviewer

werden protokolliert.
