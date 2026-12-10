# RFC-0010A
# NOSTR Event Mesh Zero-Knowledge Synchronization

Status: Draft

Type: Architecture RFC

Owner: VitaFabric + Platform Core

Depends On:
- RFC-0002 Platform Core Architecture
- RFC-0003 Identity & Consent
- RFC-0004 Capability Model
- RFC-0005 Event Bus
- RFC-0008 Family & Delegation

Blocks:
- Multi Device Synchronization
- Secure Family Sharing
- Secure Doctor Access
- Zero Knowledge Sync Deployment Mode

---

# 1. Zusammenfassung

Dieses RFC definiert die Verwendung von NOSTR als verschlüsselte
Synchronisations- und Event-Transport-Schicht der LifeLedger Plattform.

NOSTR wird nicht als Datenbank verwendet.

NOSTR wird nicht als FHIR-Storage verwendet.

NOSTR wird verwendet als:

- Event Transport
- Device Discovery
- Device Pairing
- Secure Message Transport
- Synchronisationsschicht
- Consent Propagation Layer

Die Gesundheitsdaten verbleiben vollständig in VitaFabric.

---

# 2. Ziele

## Ziele

- Local First
- Zero Knowledge Sync
- Multi Device Support
- Plattformunabhängigkeit
- End-to-End Encryption
- Family Sharing
- Delegation
- Device Pairing
- Realtime Updates

## Nichtziele

- Zentrale Datenbank
- NOSTR als Primärspeicher
- NOSTR als FHIR-Datenbank
- Cloud-Pflicht
- Relay Vertrauen

---

# 3. Zielarchitektur

Desktop
│
├── SQLite
├── Blob Store
└── Event Store

Mobile
│
├── SQLite
├── Blob Store
└── Event Store

Web
│
├── SQLite
├── Blob Store
└── Event Store

↓
NOSTR Event Mesh
↓

Relays

---

# 4. Architekturprinzip

Die Wahrheit liegt im Event Log.

Nicht:

Datenbank = Wahrheit

Sondern:

Event Log = Wahrheit

Datenbank = Projektion

Read Model

Cache

---

# 5. Event Sourcing

Jede Änderung erzeugt ein Event.

Beispiele:

FHIR_CREATED

FHIR_UPDATED

FHIR_DELETED

CONSENT_GRANTED

CONSENT_REVOKED

ROLE_GRANTED

ROLE_REVOKED

DOCUMENT_IMPORTED

DOCUMENT_REMOVED

---

# 6. Eventmodell

{
  "event_id": "uuid",
  "device_id": "desktop",
  "device_sequence": 155,
  "timestamp": "ISO8601",
  "event_version": 1,
  "event_type": "FHIR_CREATED",
  "payload": "encrypted"
}

---

# 7. Reihenfolge

Zeitstempel dienen ausschließlich:

- Anzeige
- Audit
- Debugging

Nicht:

- Konfliktlösung
- Eventreihenfolge

Verbindlich:

device_id
device_sequence

Beispiel

desktop-155

desktop-156

desktop-157

iphone-32

iphone-33

---

# 8. Event Replay

Clients speichern:

last_seen_sequence

pro Gerät.

Beim Start:

fehlende Events abrufen

Replay durchführen

lokale Projektion aktualisieren

---

# 9. Synchronisationsablauf

Desktop

↓

Dokument importiert

↓

VitaFabric erzeugt Event

↓

Event verschlüsseln

↓

NOSTR Relay

↓

Mobilgerät empfängt

↓

Event entschlüsseln

↓

Lokale Projektion aktualisieren

↓

SQLite aktualisieren

---

# 10. Dokumente

Dokumente werden niemals als Klartext übertragen.

Dokument:

PDF

↓

VitaFabric Encryption

↓

Cipher Blob

↓

Storage Provider

↓

NOSTR Event referenziert Blob

---

# 11. Verschlüsselung

Pflicht:

AES-256-GCM

Argon2id

Ed25519

X25519

NIP-44-kompatible Transportverschlüsselung

---

# 12. Schlüsselmodell

Root Key
│
├── Identity Key
├── Device Key
├── Sync Key
├── Sharing Key
└── Recovery Key

---

# 13. Geräte

Jedes Gerät besitzt:

device_id

device_public_key

device_private_key

device_sequence

Geräte werden separat autorisiert.

---

# 14. Pairing

Desktop

↓

Pairing Event

↓

QR Code

↓

Mobilgerät

↓

gegenseitige Signatur

↓

Gerät autorisiert

---

# 15. Family Sharing

Unterstützt:

Owner

Guardian

Proxy

Caregiver

Emergency Contact

gemäß RFC-0003 und RFC-0008.

---

# 16. Granulare Freigaben

Freigaben sind möglich auf:

Profil

Patient

FHIR Resource

Dokument

Observation

Medication

Timeline Eintrag

Beliebige Ressourcengruppe

---

# 17. Zeitbegrenzte Freigaben

Beispiel

Dr. Müller

READ_DOCUMENT

Gültig:

2027-01-01

bis

2027-02-01

---

# 18. Delegationsereignisse

CONSENT_GRANTED

CONSENT_REVOKED

ROLE_GRANTED

ROLE_REVOKED

werden ebenfalls synchronisiert.

---

# 19. Metadatenminimierung

Relays dürfen niemals sehen:

Patient ID

Dokumentnamen

Diagnosen

FHIR Inhalte

Dokumenteninhalte

---

# 20. Relay Sichtbarkeit

Relay sieht lediglich:

Event ID

Signatur

Zeitstempel

Verschlüsseltes Payload

---

# 21. Konfliktmodell

V1:

Last Writer Wins

unter Verwendung:

device_sequence

logical_clock

V2:

Vector Clocks

V3:

CRDT

---

# 22. Offlinebetrieb

Pflicht:

vollständiger Offlinebetrieb

Synchronisation erfolgt später.

---

# 23. Recovery

Unterstützt:

Recovery Key

autorisiertes Gerät

verschlüsseltes Recovery Bundle

---

# 24. Offene Fragen

- NIP-44 ausreichend?
- Eigener NIP notwendig?
- White Noise/Marmot kompatibel?
- CRDT erforderlich?
- Mehrere Benutzerprofile pro Gerät?
- Browser Key Storage?
