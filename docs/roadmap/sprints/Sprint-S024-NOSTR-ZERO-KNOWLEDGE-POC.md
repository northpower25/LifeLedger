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

## Ist NOSTR als Event-Mesh geeignet?

**Antwort:** Ja, als dezentraler Transport- und Fan-out-Layer für signierte, verschlüsselte Events. NOSTR-Relays bieten aber weder eine verlässliche Zustellung noch eine globale Reihenfolge oder garantierte dauerhafte Speicherung. LifeLedger muss daher lokal einen dauerhaften Event Store führen und Zustellung, Wiederholung, Deduplizierung, Bestätigungen, Lückenreparatur und Abgleich über mehrere Relays selbst behandeln. Relay-Ereignisse sind Transportkopien, nicht die maßgebliche Datenbank. (Siehe [NIP-01](https://github.com/nostr-protocol/nips/blob/master/01.md).)

## Ist White Noise / Marmot technisch geeigneter als reine NIP-44 Kommunikation?

**Antwort:** Für eine kleine, feste Gerätezahl kann NIP-44 für den POC einfacher sein, bietet aber keine Forward Secrecy: Eine später kompromittierte Schlüsselkomponente kann auch aufgezeichnete ältere Nachrichten gefährden. White Noise/Marmot ergänzt NOSTR um MLS-basierte Gruppen-Schlüsselverwaltung und eignet sich besser, wenn dynamische Gerätegruppen, Mitgliedschaftsänderungen und Schlüsselrotation zentrale Anforderungen sind. Es bringt allerdings zusätzliche Protokoll-, Bibliotheks- und Interoperabilitätskomplexität mit sich und ist kein bloßer NIP-44-Ersatz. Empfehlung: POC zunächst mit NIP-44 nur bei dokumentiertem Schlüssel-/Bedrohungsmodell; Marmot vor Produktion evaluieren, falls sichere Gruppenrotation und Forward Secrecy gefordert sind. ([NIP-44](https://github.com/nostr-protocol/nips/blob/master/44.md), [Marmot](https://github.com/marmot-protocol/marmot).)

## Benötigt LifeLedger einen eigenen NIP?

**Antwort:** Nicht für den MVP. LifeLedger braucht ein versioniertes, dokumentiertes Event-Schema und klare Regeln für Verschlüsselung, Sequenzen und Konflikte, aber noch keinen eigenen NIP. NIP-78 (Kind 30078) eignet sich für anwendungsspezifischen, adressierbaren Zustand, bei dem ältere Versionen ersetzt werden können; es ist deshalb nicht passend als append-only Event-Log. Ein eigener NIP bzw. standardisierte Event-Kinds sind erst sinnvoll, wenn unabhängige Implementierungen interoperabel sein sollen und das Schema stabil ist. ([NIP-78](https://github.com/nostr-protocol/nips/blob/master/78.md), [NIP-01](https://github.com/nostr-protocol/nips/blob/master/01.md).)

## Reicht device_sequence aus?

**Antwort:** Für Reihenfolge und Replay-Erkennung innerhalb eines einzelnen Geräts grundsätzlich ja, sofern die Sequenz pro Gerät monoton, signiert und dauerhaft gespeichert wird und nach Backup/Restore nicht wiederverwendet wird. Sie liefert keine Reihenfolge zwischen Geräten und erkennt keine geräteübergreifende Kausalität. Sequenz und interne Gerätekennung sollten im verschlüsselten Payload liegen; Event-ID und Sequenz-/Gerätepaar dienen lokal der Deduplizierung. Sequenzlücken müssen einen Abgleich auslösen, können aber wegen Relay-Retention nicht immer durch Replay geschlossen werden.

## Werden Vector Clocks benötigt?

**Antwort:** Für den MVP mit expliziter Konflikterkennung und ohne CRDT sind vollständige Vector Clocks nicht zwingend. `device_sequence` allein reicht für konkurrierende Änderungen desselben Datensatzes jedoch nicht: Das Event-Schema sollte mindestens die Basisrevision bzw. die Eltern-Event-IDs pro Datensatz referenzieren, damit kausale Änderungen von echten Konflikten unterschieden werden. Vector Clocks oder ein CRDT werden erst nötig, wenn LifeLedger Konflikte automatisch zusammenführen soll; bei vielen Geräten sind Vector Clocks zudem mit wachsendem Metadatenaufwand verbunden.

## Ist der Event-Sourcing Ansatz praktikabel?

**Antwort:** Ja. Ein append-only Event Store passt zu Auditierbarkeit, Synchronisierung und wiederaufbaubaren SQLite-Projektionen. Dafür müssen Relays ausdrücklich als nicht-autoritative Transport- und Cache-Schicht gelten. Erforderlich sind versionierte Event-Schemas, idempotente Projektionen, Wiederanlauf-/Lückenstrategien und gegebenenfalls lokale Snapshots für schnelleres Replay. Korrekturen sollten als neue Ereignisse modelliert werden; Aufbewahrung, Export und Löschung sensibler Gesundheitsdaten müssen zusätzlich geplant werden, da Append-only nicht automatisch mit Löschanforderungen vereinbar ist.

## Kann Consent als Event repliziert werden?

**Antwort:** Ja, als signierte, append-only Consent-Änderungen (z. B. erteilt, eingeschränkt, widerrufen) mit Subjekt, Zweck, Datenumfang, Gültigkeitszeitraum und Bezug auf die vorherige Version. Repliziert werden darf der Inhalt nur verschlüsselt an berechtigte Geräte. Die aktuelle Consent-Projektion muss Widerrufe deterministisch berücksichtigen. Ein replizierter Widerruf kann bereits empfangene oder exportierte Kopien jedoch nicht zurückholen und ersetzt keine Durchsetzung bei einem Empfänger.

## Wie wird Gerätewiderruf umgesetzt?

**Antwort:** Ein autorisiertes Recovery-/Root-Gerät signiert ein Widerrufsereignis, das Geräteverzeichnis und alle Sync-Clients prüfen; Ereignisse des widerrufenen Geräts nach dem festgelegten Widerrufszeitpunkt bzw. Sequenz-Cutoff werden abgelehnt. Danach müssen die Schlüssel für künftige Daten rotiert und nur an verbleibende Geräte verteilt werden; bei MLS/Marmot geschieht dies über einen neuen Gruppenstatus/-Epoch. Der Widerruf verhindert keinen Zugriff auf Daten oder Schlüssel, die das Gerät bereits erhalten hat, und ein offline befindliches Gerät kann den Widerruf erst beim nächsten Abgleich erfahren.

## Ist die Schlüsselhierarchie ausreichend?

**Antwort:** Im Sprintdokument ist noch keine Schlüsselhierarchie beschrieben; die bloße Nennung von Device Keys reicht als Design nicht aus. Festzulegen sind mindestens getrennte Schlüsselrollen: ein gut geschützter Identity-/Recovery-Schlüssel für Registrierung und Widerruf, individuelle Geräteschlüssel für Signaturen sowie rotierbare Daten-/Gruppenschlüssel für Verschlüsselung. Der Recovery-Schlüssel sollte nicht routinemäßig auf allen Geräten liegen. Schlüsselableitung bzw. -verpackung, Backup/Wiederherstellung, Rotation, Geräteverlust und Widerruf müssen Teil des Designs sein; NIP-44 allein liefert keine Forward Secrecy.

## Welche Relay-Metadaten bleiben sichtbar?

**Antwort:** Bei normalen NOSTR-Events sieht ein Relay mindestens Event-ID, öffentlichen Absender-Schlüssel, `created_at`, Kind, Tags, Signatur und Größe des Inhalts; NIP-44 verschlüsselt den Inhalt, nicht Tags oder sonstige Event-Felder. Außerdem sieht der Relay Netzwerkdaten wie Quell-IP, Verbindungszeitpunkte, Publish-Zeitpunkte sowie angefragte Subscription-Filter. Empfänger-, Geräte- oder FHIR-Kennungen in Tags würden damit Metadaten offenlegen. NIP-59 Gift Wrap kann Absender und inneren Event-Inhalt verbergen, lässt aber den äußeren Empfänger-Marker und Verkehrs-/Zeitmuster nicht grundsätzlich verschwinden. Daher keine Gesundheitskennungen in Klartext-Tags, Tags minimieren und die verbleibende Traffic-Analyse als Restrisiko dokumentieren. ([NIP-01](https://github.com/nostr-protocol/nips/blob/master/01.md), [NIP-44](https://github.com/nostr-protocol/nips/blob/master/44.md), [NIP-59](https://github.com/nostr-protocol/nips/blob/master/59.md).)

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
