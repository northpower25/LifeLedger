# RFC-0010A
# NOSTR Event Mesh Zero-Knowledge Synchronization

Status: Draft

Type: Architecture RFC

Owner: VitaFabric + Platform Core

## Aktueller Prototyp und Vertragsgrenze

Das unmittelbare Ziel ist Marmot/MLS-Kommunikation zwischen zwei
Windows-Desktop-Installationen, die ausschließlich synthetische
Patientendatensätze überträgt und auf beiden Geräten anzeigt. Dies ist keine
Freigabe für echte Gesundheitsdaten, weitere FHIR-Ressourcen oder
Produktionsbetrieb. Beschreibungen weiterer Clients,
Family Sharing und fachlicher Replikation in diesem RFC sind Zielbilder.
RFC-0005 und der lokale Event-Bus-Vertrag bleiben unabhängig von NOSTR; ein
Sync-Adapter ersetzt sie nicht. Lokale Events enthalten keine Gesundheitsdaten
oder Secrets. Für fachliche Sync-Objekte ist ein eigener versionierter
VitaFabric-Vertrag mit Identity, Consent, Capability, Provenienz und Audit
notwendig.

Die Fortsetzung der fachlichen Sync-Implementierung setzt die einschlägigen
Grundlagen aus [S-025](../docs/roadmap/sprints/Sprint-S025-KAUSALE-VERSIONIERUNG-ZEITNACHWEISE.md)
und [RFC-0021](0021-causal-versioning-and-time-evidence.md) voraus. Der
bestehende Testclient bleibt davon unberührt; er ist kein Nachweis für
Event-Sourcing, lückenloses Replay oder Produktivreife.

Der Patiententest ist ein neues Ziel; ein Testclient-Prototyp
(`lifeledger.patient.v1`, siehe `docs/implementation/nostr-zwei-rechner-test.md`)
existiert, ist aber nicht durch den lokalen Event-Bus-Vertrag abgedeckt. Die bestehende Outbox enthält nur
opake Referenzen, keine Patientendaten. Vor der Übernahme ist deshalb ein
eigener versionierter Vertrag für verschlüsselte Patientensynchronisations-
objekte erforderlich: Erzeugung und Prüfung synthetischer Testdaten,
VitaFabric-Autorisierung, Provenienz und Audit, stabile Event-IDs und
transaktionale Deduplizierung, kausale Basisrevisionen und Konfliktbehandlung,
Lösch-Tombstones sowie Wiederanlauf und Offline-Abgleich. Ein gesetzter
Synthetik-Marker allein beweist nicht, dass die eingegebenen Daten tatsächlich
synthetisch sind. Die Anforderungen aus RFC-0010 und der bestehende
AES-256-GCM-Vertrag für Gesundheitsdatenobjekte bleiben bestehen.

Beide Windows-Rechner verwenden dieselbe NOSTR-Kontoidentität (`nsec`/`npub`),
aber getrennten lokalen MLS-Gerätezustand und eigene KeyPackages.
Die Identität wird über einen passwortgeschützten NIP-49-Export auf den
zweiten Rechner übertragen und dort importiert. Das Exportpasswort wird
getrennt vom verschlüsselten Export behandelt und nicht dauerhaft gespeichert;
der Import erfordert wie andere Änderungen eine frische Reauthentifizierung.
Der Export überträgt keinen MLS-Gruppenzustand und ersetzt nicht das
authentifizierte Marmot-Geräte-Pairing.
Die Windows-App soll `nsec`, das aus dem lokalen privaten Schlüssel
abgeleitete `npub` und Relay-Einstellungen verwalten. Die Werte sind zunächst
ausgeblendet. Erzeugung, Anzeige und Änderung erfordern jeweils frische
Owner-Authentifizierung und die für das Profil konfigurierte zweite bzw.
dritte Faktorprüfung; eine bestehende Sitzung allein genügt nicht.
`nsec` und privater MLS-Zustand dürfen nicht in Logs, Telemetrie, URLs,
Klartextdateien, Relay-Events, Event-Bus-Payloads oder unverschlüsselte
Backups gelangen. Ablage, Speicherlebensdauer, Backup/Restore, Gerätebindung,
Rotation und Fail-Closed-Verhalten müssen vor Freigabe spezifiziert und
getestet werden. Ein Schlüsselwechsel darf bestehende Gruppen nicht
still beschädigen.

Die Auswahl einer versionierten Marmot-Bibliothek erfordert Prüfung von
Windows-Build, Paketierung, Lizenz, Wartbarkeit, Interoperabilität,
Speicherverschlüsselung und Gruppenstatus-Recovery. Geräteaufnahme,
Entfernung und Gruppenupdates müssen getestet werden. Relays sind in den
Einstellungen hinzufügbar und entfernbar; der tatsächliche Verbindungsstatus
ist je Relay anzuzeigen. Ein Verbindungsstatus ist kein Zustellnachweis.
Das konkrete Pairing-Erlebnis und der Test-Relay-Betrieb sind offen.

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

Relays sind Transportkopien, nicht die maßgebliche Datenbank. Autorisierte,
entschlüsselungsfähige Clients sind gleichberechtigte Datenautoren; VitaFabric
besitzt die Gesundheitsdatenlogik. Ein lokaler Event Store und Projektionen
sind mögliche Bausteine, aber ein vollständiges Event-Sourcing-Modell ist
noch nicht implementiert oder durch diesen Entwurf freigegeben.

---

# 5. Event Sourcing

Als Zielbild kann jede unterstützte Änderung ein Event erzeugen. Das
existierende lokale Outbox-Modell ist noch kein vollständiger Event Store.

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

Die folgende Illustration ist historisch und kein vollständiges Schema für
kausales Replay. Der zukünftige fachliche Vertrag benötigt insbesondere
Elternreferenzen und eine definierte Geräteinstanz nach RFC-0021.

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

Für die lokale Reihenfolge innerhalb einer Geräteinstanz und eines
definierten Streams:

device_id
device_sequence

Beispiel

desktop-155

desktop-156

desktop-157

iphone-32

iphone-33

Diese Zahlen liefern keine geräteübergreifende Reihenfolge. Kausalität wird
über validierte Elternereignisse bestimmt; eine Uhrzeit oder das Eintreffen
bei einem Relay ersetzt sie nicht.

---

# 8. Event Replay

Clients speichern:

last_seen_sequence

pro Gerät.

Beim Start:

fehlende Events abrufen

Replay durchführen

lokale Projektion aktualisieren

`last_seen_sequence` allein beweist weder Vollständigkeit noch erkennt er
ausgelassene frühere Nachrichten. Der zukünftige Vertrag benötigt persistente
Lücken-/Elternprüfung und autorisierten Abgleich; Relays garantieren keine
dauerhafte Speicherung. Fehlende Historie bleibt sichtbar, bis sie aus einer
geeigneten autorisierten Quelle verfügbar ist.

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

Marmot mit MLS ist der unmittelbare Zielpfad für Gruppenkommunikation; ein
direkter NIP-44-Nachrichtenkanal ist kein Ersatz und kein Fallback für
Gesundheitsdaten. NIP-44 allein bietet weder MLS-Gruppenverwaltung noch
Forward Secrecy oder Post-Compromise Security.

Marmot verwendet NIP-59 Gift Wrap mit NIP-44 für Einladungs- und
Pairing-Umschläge. Diese protokollinternen Steuerungsumschläge sind kein
direkter Kanal für Gesundheitsdaten; die eigentlichen Gruppen-Nachrichten
werden mit MLS geschützt. Schutz und Inhalt der konkreten Welcome-Variante,
Schlüsselzustand und Metadaten müssen anhand der ausgewählten
Protokoll-/SDK-Version überprüft werden. MLS allein ist kein vollständiger
Sicherheitsnachweis. Die bestehenden Anforderungen an AES-256-GCM für
Gesundheitsdaten- und Backupobjekte bleiben unverändert.
Siehe [Marmot NOSTR Transport](https://github.com/marmot-protocol/marmot/blob/master/transports/nostr.md).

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

Für den Zwei-Windows-Prototyp wird nach dem NIP-49-Import die
Marmot-Gerätekopplung separat durchgeführt. Die Identität allein autorisiert
noch kein Gerät; die Geräte vergleichen die im gewählten SDK angebotenen
Pairing-Merkmale und bestätigen die Aufnahme explizit. Ein QR-Code ist für
diesen Prototyp nicht vorausgesetzt.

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

Ein Relay sieht äußere Event-Felder und Tags, Inhaltsgrößen sowie
Netzwerk- und Verkehrsmuster. Gift Wrap und MLS beseitigen diese Metadaten
nicht vollständig. Sichtbare Routing-Metadaten müssen minimiert und begründet
werden; keine Patienten-, Dokument-, FHIR- oder Gesundheitskennungen in
Klartext-Tags.

---

# 21. Konfliktmodell

Für klinische Daten ist Last Writer Wins nicht freigegeben. Konkurrierende
FHIR-Änderungen benötigen kausale Basisrevisionen und den Konfliktvertrag aus
RFC-0010. `device_sequence` ordnet nur Vorgänge desselben Geräts. Replay darf
Widerrufe und Löschungen nicht umgehen.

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

- Pairing und Test-Relay-Betrieb?
- Eigener NIP notwendig?
- Welche versionierte Marmot-Bibliothek erfüllt die Windows- und Sicherheits-Gates?
- CRDT erforderlich?
- Mehrere Benutzerprofile pro Gerät?
- Browser Key Storage?
