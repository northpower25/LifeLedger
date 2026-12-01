# FHIR Fix Proposals

Diese Vorschläge ändern keinen Code. Erst nach Architekturfreigabe werden sie
implementiert und migriert.

## 1. UUID-Strategie

**Vorschlag:** UUIDv7 als externe und interne Ressourcenzusatz-ID verwenden.
FHIR `id` ist kein UUID-Datentyp und kann beliebige sichere logische IDs tragen.

**Migration:** Bestehende UUIDv4-Ressourcen bleiben gültige FHIR-IDs und erhalten
keine neue Ressource. Neue Ressourcen erhalten UUIDv7; bestehende Daten werden
nach einer formalen Konvertierungsregel nicht unbemerkt geändert.

**Auswirkungen:**

- keine Änderungen an FHIR-Ressourcenstruktur
- mögliche Client-/Testfixtures müssen IDs als abstrakte strings behandeln
- Datenbank-Indizes bleiben unverändert
- Breaking Change nur bei Annahme eines UUIDv7-Schemas

**Entscheidung erst P0:** Die FHIR-Konformität erfordert keine UUID-Version.
UUIDv7 ist daher eine Platform-Entscheidung, kein FHIR-Muss.

## 2. Patient-Mapping

**Vorschlag:** Slice-Eingabe `name` wird auf `HumanName.text` gesetzt und
zusätzlich in einem Migration-/Profilvertrag auf `given/family` abgebildet.
Die Canonical-Version soll `HumanName.given` und `HumanName.family` verwenden,
falls das Profil das verlangt.

**Migration:** `name.text -> name.text`; kein willkürliches Splitten des Namens
automatisch. Nutzer kann vor Migration Familie/Vorname bestätigen.

**Risiko:** Automatisches Namenssplitten ist sprach- und kulturabhängig.

## 3. Medication-Status

**Vorschlag:** Ausschließlich R4-Codes:

```text
active
completed
entered-in-error
intended
on-hold
stopped
unknown
not-taken
```

Keine `_`-Varianten. Bestehende contract-Dokumente werden in die Migration
überführt.

**Breaking Change:** `on_hold` und `entered_in_error` werden abgelehnt oder
über eine explizite Eingangs-Migration gemappt.

## 4. Attachment.hash

**Historischer Vorschlag; für Sprint 02 durch die Projekteigentümer-
Entscheidung ersetzt.** Die aktuelle Entscheidung und Abweichung ist in der
[Validator-Konfiguration](validators/validator_configuration.md) dokumentiert.

**Früherer Vorschlag:**

- `Attachment.hash` enthält den R4-konformen SHA-1-Hash des unkodierten
  Dateiinhalts, base64Binary repräsentiert.
- Zusätzliche Projektmetadaten enthalten einen SHA-256-Hash für Backup und
  Restore.

**Migration:** Beide Hashwerte werden für bestehende Dokumente berechnet.
Bestehende SHA-256-Werte dürfen nicht in `Attachment.hash` belassen werden.

**Risiko:** SHA-1 ist FHIR-R4-Kompatibilität, aber kein moderner Angriffsschutz.
Die Integrität in LifeLedger darf ausschließlich auf SHA-256/AES-GCM-Verifikation
beruhen. SHA-1 dient dann Interoperabilitäts-Kompatibilität.
