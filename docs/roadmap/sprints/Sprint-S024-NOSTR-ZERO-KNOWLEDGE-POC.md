# Sprint S-024

Titel:
NOSTR Zero Knowledge Sync MVP

Dauer:
4 Wochen

Story Points:
89

Ziel:
Aufbau eines funktionsfähigen Multi-Device-Syncs
zwischen Desktop und Mobile
über verschlüsselte NOSTR Events.

---

# Epic

Als Benutzer

möchte ich

alle meine Geräte synchronisieren

ohne zentrale Datenbank

damit meine Gesundheitsdaten vollständig unter meiner Kontrolle bleiben.

---

# Scope

In Scope

- NOSTR Client
- Event Replay
- Device Pairing
- Device Keys
- Event Store
- Event Encryption
- Event Signatures
- SQLite Projektionen
- Sync Status

Out of Scope

- CRDT
- Browser Sync
- Arztfreigaben
- Family Sharing UI
- Produktionsbetrieb

---

# Story 1

Device Identity

SP 8

Akzeptanz:

- Device Key Pair
- Device Registration
- Gerätezertifikate

---

# Story 2

NOSTR Transport Layer

SP 13

Akzeptanz:

- Relay Verbindung
- Publish
- Subscribe
- Reconnect

---

# Story 3

Encrypted Event Layer

SP 13

Akzeptanz:

- AES Payload
- Signaturen
- Replay Schutz

---

# Story 4

Sequence Engine

SP 8

Akzeptanz:

- device_sequence
- sequence validation
- duplicate detection

---

# Story 5

Event Store

SP 8

Akzeptanz:

- SQLite Event Store
- Replay
- Recovery

---

# Story 6

Projection Builder

SP 13

Akzeptanz:

- Event → SQLite
- FHIR_CREATED
- FHIR_UPDATED

---

# Story 7

Desktop ↔ Mobile Sync

SP 13

Akzeptanz:

- Änderung Desktop
- Sync Mobile

- Änderung Mobile
- Sync Desktop

---

# Story 8

Conflict Detection

SP 8

Akzeptanz:

- Konflikt erkennen
- Sync Event erzeugen

---

# Technische Tasks

## Platform Core

- NostrService
- EventStore
- SyncEngine
- DeviceRegistry

## VitaFabric

- EventEmitter
- EventProjection
- ConsentSyncHooks

## Mobile

- NOSTR Client
- Background Sync

## Desktop

- NOSTR Client
- Event Replay

---

# Architekturreview

GitHub Copilot soll prüfen:

1. Ist NOSTR als Event-Mesh geeignet?

2. Ist White Noise / Marmot technisch geeigneter als reine NIP-44 Kommunikation?

3. Benötigt LifeLedger einen eigenen NIP?

4. Reicht device_sequence aus?

5. Werden Vector Clocks benötigt?

6. Ist der Event-Sourcing Ansatz praktikabel?

7. Kann Consent als Event repliziert werden?

8. Wie wird Gerätewiderruf umgesetzt?

9. Ist die Schlüsselhierarchie ausreichend?

10. Welche Relay-Metadaten bleiben sichtbar?

---

# Definition of Done

- Desktop ↔ Mobile Synchronisation
- End-to-End verschlüsselte Events
- Keine Klartextdaten auf Relays
- Event Replay funktionsfähig
- Device Pairing funktionsfähig
- Sequence Tracking funktionsfähig
- Unit Tests >= 80%
- Integrationstests erfolgreich
