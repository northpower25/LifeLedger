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
Produktionsbetrieb. Weitere eigene Clients desselben Besitzers sind das
Zielbild der Phase 1. Family Sharing und externe Freigaben sind kein
Geltungsbereich dieses RFC.
RFC-0005 und der lokale Event-Bus-Vertrag bleiben unabhängig von NOSTR; ein
Sync-Adapter ersetzt sie nicht. Lokale Events enthalten keine Gesundheitsdaten
oder Secrets. Für fachliche Sync-Objekte ist ein eigener versionierter
VitaFabric-Vertrag mit Owner-Bindung, Provenienz und Audit notwendig.
Consent und personenspezifische Capabilities werden erst im späteren
Sharing-Modell [RFC-0020](0020-health-data-sharing-and-delegation.md)
ergänzend angewendet.

## Phase-1-Abgrenzung

Dieses RFC beschreibt ausschließlich Device Pairing, Device Revocation,
Device Recovery, Device Sync und Device History für Geräte desselben
Besitzers. Family Sharing, Guardians, Proxies, Caregiver-, Arzt-,
Pflege-, Betreuer-, Notfall- und sonstige Drittzugriffe sind ausdrücklich
nicht Bestandteil dieses RFC.

Die Gerätekopplung erzeugt weder Consent noch Rollen, Delegationen,
Capabilities oder ressourcenspezifische Datenbereiche. Sie stellt nur
`Device Trust` für den identischen Owner her. Externes `Sharing` ist ein
separates Sicherheitsproblem und erhält ein eigenes RFC.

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

Die Zielarchitektur verwendet keinen gemeinsamen NOSTR-`nsec` und keine
dauerhafte Hintergrundkopie eines Pairing-Secrets. Jedes Gerät erzeugt einen
eigenen Pairing-, Signier- und Transportschlüssel; gerätegebundene
Delegationen und Epochen sind einzeln widerrufbar. Das frühere
Zwei-Windows-Testverfahren mit NIP-49-Import ist ausschließlich bestehendes
Prototypverhalten und kein Zielmodell für Produktion oder künftige
Gerätekopplung.

Die Windows-App verwaltet eine lokale Nostr-/Recovery-Identität und
Relay-Einstellungen, zeigt Geheimwerte grundsätzlich nicht an und verlangt
für sicherheitskritische Änderungen frische Owner-Authentifizierung mit
allen konfigurierten Faktoren. Eine bestehende Sitzung allein genügt nicht.
Recovery-Secret, `nsec` und privater MLS-Zustand dürfen nicht in Logs,
Telemetrie, URLs,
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

Blocks:
- Multi Device Synchronization
- Zero Knowledge Sync Deployment Mode

Future dependency for external sharing:
- RFC-0020 Health Data Sharing & Delegation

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

Die Gesundheitsdaten verbleiben vollständig in VitaFabric.

---

# 2. Ziele

## Ziele

- Local First
- Zero Knowledge Sync
- Multi Device Support
- Plattformunabhängigkeit
- End-to-End Encryption
- Device Pairing
- Realtime Updates

## Nichtziele

- Zentrale Datenbank
- NOSTR als Primärspeicher
- NOSTR als FHIR-Datenbank
- Cloud-Pflicht
- Relay Vertrauen
- Familienrollen oder Drittzugriffe
- Personenspezifische Delegationen oder Consent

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

Pairing baut ausschließlich Vertrauen zwischen eigenen Geräten desselben
Owners auf. Das Ziel der Bedienoberfläche ist:

```text
1. Neues Gerät koppeln
2. QR-Code scannen
3. Gerätefingerabdruck bestätigen
4. MFA bestätigen
5. Datenübernahme wählen
6. Synchronisierung aktivieren

Sync aktiv
```

Beim Schritt Datenübernahme stehen genau zwei Optionen zur Verfügung:

- vollständigen Bestand übernehmen
- nur neue Daten ab jetzt

Neue Dokumente werden nach aktiviertem Device Trust automatisch
synchronisiert. Historische Dokumente folgen ausschließlich dem vollständigen
Bestand. Keine Rollen, Delegationen, Capabilities oder Ressourcentrennung
werden während dieses Pairings konfiguriert.

Pairing-Secrets sind kurzlebig; der geteilte `nsec`-Export ist kein Zielmodell.
Jedes Gerät erhält eigene Schlüssel und eine widerrufbare Geräte-Epoche.

---

# 15. Externe Freigaben

Dieses Kapitel wird nicht innerhalb von RFC-0010A spezifiziert. Familien-,
Guardian-, Proxy-, Caregiver-, Doctor- und Emergency-Contact-Zugriffe bauen
auf [RFC-0020](0020-health-data-sharing-and-delegation.md) auf. Device Pairing
erzeugt keinen Consent und synchronisiert keine personenbezogene Delegation.

---

# 16. Granulare Freigaben

Ressourcen-, Personen- oder Dokumentgranularität ist in Phase 1 nicht Teil
der Geräte-Sync-Berechtigung. Ein eigenes, freigegebenes Gerät erhält den
Owner-Datenstand gemäß der gewählten Initialimportoption. Granulare
Freigaben werden ausschließlich für spätere Zugriffe anderer Personen
entworfen.

---

# 17. Zeitbegrenzte Freigaben

Zeitbegrenzte, ressourcenspezifische oder personenbezogene Freigaben sind
nicht Teil des Phase-1-Gerätesyncs. Sie werden künftig ausschließlich in
[RFC-0020](0020-health-data-sharing-and-delegation.md) definiert.

---

# 18. Delegationsereignisse

`CONSENT_GRANTED`, `CONSENT_REVOKED`, `ROLE_GRANTED` und `ROLE_REVOKED`
bezeichnen externe Sharing-Ereignisse und werden von RFC-0010A weder erzeugt
noch als Device-Trust-Ereignisse behandelt. Eine spätere Transportbindung
wird im Sharing-RFC separat geprüft.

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
