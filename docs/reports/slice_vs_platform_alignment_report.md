# Slice-vs-Platform Alignment Report

## Ergebnis

Der allgemeine Contract darf nicht länger implizit behaupten, er sei
vollständig für den aktuellen Slice. Die Zielarchitektur bleibt Platform;
der First Offline Slice ist eine dokumentierte Teilmenge.

## Ressource-Entscheidung

| Ressource | Slice | Platform |
|---|---|---|
| Patient | Name, ID, aktive Kennzeichnung, Synthetic | Identifiers, HumanName, birthDate, gender und Profilfelder |
| DocumentReference | Inline-Original, MIME, Titel, Größe, Hash, status, Patient-Bezug | Storage-Abstraktion, Connector, Profil-Codings, externe URLs, Lifecycle |
| MedicationStatement | Status, Name als text, effectiveDateTime, dateAsserted, Patient-Bezug | R4-Medication-Model, Codings, Dosage, route, reason, provenance |

## Konflikte

1. UUIDv7 wird als Platform-Anforderung geführt, die Implementierung nutzt UUIDv4.
2. Der generische Patient-Contract verlangt first_name/last_name, die Implementierung
   nutzt einen HumanName-Text.
3. Der generische MedicationContract führt `_`-Codes, während FHIR R4 `-`-Codes nutzt.
4. Der Dokument-Contract verlangt 100 MB und externe Ablage, der Slice begrenzt auf
   10 MiB und inline verschlüsselte Attachment-Daten.
5. Die Plattform verlangt Update/Delete/Lifecycle, der Slice bietet keine Operationen.

## Resolution

- Neue `specifications/contracts/slice/*`-Dateien sind für V1 führend.
- Neue `specifications/contracts/platform/*`-Dateien bleiben Zielbild.
- Bestehende Monolith-Verträge bleiben Kontext, werden aber als „für Migration“
   gekennzeichnet und nicht still als vollständige Slice-Anforderung interpretiert.
- Keine Werte oder Felder werden ohne Profile und Migration in den FHIR-Kanon
   übernommen.
