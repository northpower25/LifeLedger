# Sprint S-024

Titel:
NOSTR White Noise/Marmot Secure Sync MVP

Dauer:
4 Wochen

Story Points:
89

Ziel:
Aufbau einer funktionsfähigen Kommunikation zwischen zwei Windows-Desktop-Apps
mit White Noise/Marmot für MLS-basierte Gruppenverschlüsselung und NOSTR als
Transport. Der Marmot-basierte Schutz von Gesundheitsdaten ist das unmittelbare
technische Ziel dieses Sprints; ein direkter NIP-44-Kanal ist dafür weder
Ziel noch Fallback. Der erste Test umfasst ausschließlich synthetische
Patientendatensätze: Änderungen auf einem Windows-Gerät sollen nach
verschlüsselter Übertragung auf dem anderen Gerät übernommen und angezeigt
werden. Echte Gesundheitsdaten sowie weitere FHIR-Ressourcen bleiben gesperrt.

Bis zur erfolgreichen Sicherheits- und Interoperabilitätsprüfung werden
ausschließlich synthetische Daten verwendet. Der POC ist keine Freigabe für
den Produktivbetrieb oder echte Gesundheitsdaten. Die angesetzten 4 Wochen und
89 Story Points müssen nach dem frühen Bibliotheks- und Plattform-Spike
validiert werden.

**Stand 2026-12-19:** Der synthetische End-to-End-Pfad ist im
Windows-Testclient implementiert. Er umfasst QR-/MFA-Pairing, getrennte lokale
Ed25519-Geräteepochen, signierte Enrollment-/Revocation-/Restoration-Events,
initialen Vollimport oder New-only-Import, kausalen Patientensync, ausgewählte
FHIR-Ressourcen, Dokumente und adressierte Testnachrichten. Der Windows-Workflow
baut und testet den gepinnten Marmot-Host und liefert genau ein
Nostr-Installer-Artefakt mit MSI-Smoke-Test. Das bleibt eine Testimplementierung
ohne Produktions- oder Gesundheitsdaten-Freigabe.

**Aktuelle Abhängigkeit:** Die vorgeschaltete
[Sprint S-025](Sprint-S025-KAUSALE-VERSIONIERUNG-ZEITNACHWEISE.md)
stellt den implementierten Kausalvertrag bereit. Verbleibende Gates betreffen
insbesondere Produktivbetrieb, Langzeitbetrieb, Anti-Entropy, formale
Sicherheits-/Datenschutzabnahme und Interoperabilitätsfreigabe.

---

# Epic

Als Benutzer

möchte ich

alle meine Geräte synchronisieren

ohne zentrale Datenbank und mit einer für Gesundheitsdaten geeigneten
Gruppenverschlüsselung

damit meine Gesundheitsdaten vollständig unter meiner Kontrolle bleiben.

---

# Scope

In Scope

- NOSTR Client
- White Noise/Marmot mit MLS-Gruppenverwaltung
- Getrennte lokale NOSTR-Kontoidentitäten und separate KeyPackages pro
  Windows-Gerät; die gemeinsame Sachfreigabe entsteht durch signiertes
  LifeLedger-Geräte-Enrollment innerhalb der Marmot-Gruppe
- Passwortgeschützter NIP-49-Export/-Import bleibt eine manuelle
  Identitäts-Recovery-Funktion; normales Gerät-Pairing überträgt keinen `nsec`
  und nutzt QR-, Code- und MFA-Bestätigung
- Hinzufügen und Entfernen von Relays sowie Anzeige ihres Verbindungsstatus
- Übernahme und Anzeige synthetischer Patientendaten auf beiden Geräten
- Windows-Einstellungen für lokal erzeugtes `nsec`/`npub` und Relays:
  zunächst ausgeblendet; Erzeugung, Anzeige und Änderung nur nach frischer
  Owner-Authentifizierung und Bestätigung aller konfigurierten MFA-Faktoren
- Event Replay
- Device Pairing
- Device Keys
- Geräteaufnahme, -entfernung und Schlüsselrotation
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
- NIP-44 als Schutz oder Fallback für Gesundheitsdaten
- Produktionsbetrieb

---

# Story 1

Device Identity

SP 8

Akzeptanz:

- Device Key Pair
- Device Registration
- Gerätezertifikate
- Geräteidentität und MLS-Gruppenmitgliedschaft sind eindeutig verknüpft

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

- Marmot/MLS-geschützte Gruppennachrichten ohne eigenes Transport-
  Verschlüsselungsformat; AES-256-GCM für Gesundheitsdaten- und Backupobjekte
  bleibt gemäß Storage-Vertrag verpflichtend
- Authentizität und Gruppenzugehörigkeit eingehender Nachrichten werden geprüft
- Gruppenupdates für Aufnahme, Entfernung und Schlüsselrotation
- Forward Secrecy und Post-Compromise Security nach MLS-Gruppenupdates sind
  durch Tests und Bedrohungsmodell belegt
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

Desktop ↔ Desktop Kommunikation

SP 13

Akzeptanz:

- Synthetischen Patienten auf Gerät A anlegen und auf Gerät B anzeigen
- Synthetischen Patienten auf Gerät B ändern und auf Gerät A anzeigen
- Wiederholte Zustellung ist idempotent; konkurrierende Änderungen werden
  nicht still überschrieben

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
- White Noise/Marmot-Integration und MLS-Gruppenlebenszyklus
- EventStore
- SyncEngine
- DeviceRegistry

## VitaFabric

- EventEmitter
- EventProjection
- ConsentSyncHooks

## Desktop

- NOSTR Client auf beiden Windows-Geräten
- Geschützte Identitäts- und Relay-Einstellungen

## Technischer Spike: Marmot Development Kit

- Kandidat: [MDK v0.23.0](https://github.com/marmot-protocol/mdk/tree/v0.23.0),
  Commit `64d29df981a28d20c9280ecf49edb779ec225d73`, MIT-Lizenz. Die
  `marmot-account`-Bibliothek wurde unter Linux mit `cargo check --locked`
  gebaut. Auch `cargo check --locked -p marmot-app` war unter Linux mit
  Odin `dev-2026-10` (`84bc3fc`) und LLVM-Tools erfolgreich; das ist kein
  Nachweis für Windows, Packaging oder die Integration in LifeLedger.
- Das SDK bietet NIP-49-Export und getrenntes Geräte-Pairing mit Vergleich
  auf beiden Geräten. Der C-API-Guide dokumentiert einen Import von `nsec`,
  aber keinen direkten NIP-49-Import; Entschlüsselung und Übergabe des
  Schlüssels müssen sicher integriert und geprüft werden.
- Der SDK-eigene SQLCipher-Speicher und Secret Store sind von LifeLedgers
  bestehendem Storage-Vertrag und Backup getrennt zu betrachten; Windows-
  Schlüsselablage, Backup/Restore, Audit und Datenlöschung sind vor einer
  Integration zu klären. Update: Ein eigener Rust-Host (`backend/marmot-host`) bindet `marmot-app` an; Nutzung und Grenzen siehe `docs/implementation/nostr-zwei-rechner-test.md`.

---

# Architekturreview

## Ist NOSTR als Event-Mesh geeignet?

**Antwort:** Ja, als dezentraler Transport- und Fan-out-Layer für signierte, verschlüsselte Events. NOSTR-Relays bieten aber weder eine verlässliche Zustellung noch eine globale Reihenfolge oder garantierte dauerhafte Speicherung. LifeLedger muss daher lokal einen dauerhaften Event Store führen und Zustellung, Wiederholung, Deduplizierung, Bestätigungen, Lückenreparatur und Abgleich über mehrere Relays selbst behandeln. Relay-Ereignisse sind Transportkopien, nicht die maßgebliche Datenbank. (Siehe [NIP-01](https://github.com/nostr-protocol/nips/blob/master/01.md).)

## Ist NIP-44 als Schutz für Gesundheitsdaten ausreichend?

**Antwort:** Nein. NIP-44 verschlüsselt Nachrichten zwischen Schlüsseln, definiert aber keine MLS-Gruppenverwaltung und bietet keine Forward Secrecy oder Post-Compromise Security. Eine spätere Kompromittierung eines langfristigen Schlüssels kann deshalb aufgezeichnete frühere Kommunikation gefährden. Ein direkter NIP-44-Kanal wird für Gesundheitsdaten nicht als Schutzmechanismus oder Rückfalloption verwendet. Marmot verwendet NIP-44 innerhalb von NIP-59 für protokollinterne Welcome-Umschläge; diese sind von MLS-geschützten Gruppen-Nachrichten zu unterscheiden.

Das unmittelbare Ziel ist White Noise mit Marmot als NOSTR-Gruppenprotokoll und MLS für den Gruppen-Schlüsselzustand. Der Sprint muss die konkrete Client-Bibliothek für Windows, Geräteaufnahme und -entfernung, Gruppenupdates sowie Schlüsselwiederherstellung praktisch validieren. Forward Secrecy und Post-Compromise Security sind im tatsächlich verwendeten Ablauf nachzuweisen; die bloße Verwendung von MLS/Marmot ist kein vollständiger Sicherheitsnachweis. Die zusätzliche Protokoll-, Bibliotheks- und Interoperabilitätskomplexität kann den angesetzten Aufwand und Zeitplan überschreiten; bei nicht erfüllten Plattform- oder Sicherheitskriterien bleibt der Sync blockiert statt auf NIP-44 zurückzufallen. ([NIP-44](https://github.com/nostr-protocol/nips/blob/master/44.md), [Marmot](https://github.com/marmot-protocol/marmot), [White Noise](https://www.whitenoise.chat/docs/marmot/README.md).)

## Benötigt LifeLedger einen eigenen NIP?

**Antwort:** Nicht für den MVP. LifeLedger braucht ein versioniertes, dokumentiertes Event-Schema und klare Regeln für Verschlüsselung, Sequenzen und Konflikte, aber noch keinen eigenen NIP. NIP-78 (Kind 30078) eignet sich für anwendungsspezifischen, adressierbaren Zustand, bei dem ältere Versionen ersetzt werden können; es ist deshalb nicht passend als append-only Event-Log. Ein eigener NIP bzw. standardisierte Event-Kinds sind erst sinnvoll, wenn unabhängige Implementierungen interoperabel sein sollen und das Schema stabil ist. ([NIP-78](https://github.com/nostr-protocol/nips/blob/master/78.md), [NIP-01](https://github.com/nostr-protocol/nips/blob/master/01.md).)

## Reicht device_sequence aus?

**Antwort:** Für Reihenfolge und Replay-Erkennung innerhalb eines einzelnen Geräts grundsätzlich ja, sofern die Sequenz pro Gerät monoton, signiert und dauerhaft gespeichert wird und nach Backup/Restore nicht wiederverwendet wird. Sie liefert keine Reihenfolge zwischen Geräten und erkennt keine geräteübergreifende Kausalität. Sequenz und interne Gerätekennung sollten im verschlüsselten Payload liegen; Event-ID und Sequenz-/Gerätepaar dienen lokal der Deduplizierung. Sequenzlücken müssen einen Abgleich auslösen, können aber wegen Relay-Retention nicht immer durch Replay geschlossen werden.

## Werden Vector Clocks benötigt?

**Antwort:** Vollständige Vector Clocks sind nicht zwingend. `device_sequence`
allein reicht für konkurrierende Änderungen desselben Datensatzes nicht:
Der vorgeschlagene Vertrag verwendet kausale Eltern-Event-IDs pro Ressource.
Auch ein fachlich definierter deterministischer Merge ist damit möglich;
Vector Clocks und CRDTs sind mögliche Alternativen, aber keine pauschale
Voraussetzung für jeden automatischen Merge.

## Ist der Event-Sourcing Ansatz praktikabel?

**Antwort:** Ja. Ein append-only Event Store passt zu Auditierbarkeit, Synchronisierung und wiederaufbaubaren SQLite-Projektionen. Dafür müssen Relays ausdrücklich als nicht-autoritative Transport- und Cache-Schicht gelten. Erforderlich sind versionierte Event-Schemas, idempotente Projektionen, Wiederanlauf-/Lückenstrategien und gegebenenfalls lokale Snapshots für schnelleres Replay. Korrekturen sollten als neue Ereignisse modelliert werden; Aufbewahrung, Export und Löschung sensibler Gesundheitsdaten müssen zusätzlich geplant werden, da Append-only nicht automatisch mit Löschanforderungen vereinbar ist.

## Kann Consent als Event repliziert werden?

**Antwort:** Ja, als signierte, append-only Consent-Änderungen (z. B. erteilt, eingeschränkt, widerrufen) mit Subjekt, Zweck, Datenumfang, Gültigkeitszeitraum und Bezug auf die vorherige Version. Repliziert werden darf der Inhalt nur verschlüsselt an berechtigte Geräte. Die aktuelle Consent-Projektion muss Widerrufe deterministisch berücksichtigen. Ein replizierter Widerruf kann bereits empfangene oder exportierte Kopien jedoch nicht zurückholen und ersetzt keine Durchsetzung bei einem Empfänger.

## Wie wird Gerätewiderruf umgesetzt?

**Antwort:** Ein autorisiertes Recovery-/Root-Gerät signiert ein Widerrufsereignis, das Geräteverzeichnis und alle Sync-Clients prüfen; Ereignisse des widerrufenen Geräts nach dem festgelegten Widerrufszeitpunkt bzw. Sequenz-Cutoff werden abgelehnt. Danach müssen die Schlüssel für künftige Daten rotiert und nur an verbleibende Geräte verteilt werden; bei MLS/Marmot geschieht dies über einen neuen Gruppenstatus/-Epoch. Der Widerruf verhindert keinen Zugriff auf Daten oder Schlüssel, die das Gerät bereits erhalten hat, und ein offline befindliches Gerät kann den Widerruf erst beim nächsten Abgleich erfahren.

## Ist die Schlüsselhierarchie ausreichend?

**Antwort:** Im Sprintdokument ist noch keine Schlüsselhierarchie beschrieben; die bloße Nennung von Device Keys reicht als Design nicht aus. Festzulegen sind mindestens getrennte Schlüsselrollen: ein gut geschützter Identity-/Recovery-Schlüssel für Registrierung und Widerruf, individuelle Geräteschlüssel für Signaturen sowie der durch MLS verwaltete, rotierbare Gruppenschlüsselzustand. Der Recovery-Schlüssel sollte nicht routinemäßig auf allen Geräten liegen. Schlüsselableitung bzw. -verpackung, Backup/Wiederherstellung, Rotation, Geräteverlust und Widerruf müssen Teil des Designs sein. NIP-44 wird nicht als Ersatz für diese Gruppen- und Schlüsselverwaltung verwendet.

## Welche Relay-Metadaten bleiben sichtbar?

**Antwort:** Bei normalen NOSTR-Events sieht ein Relay mindestens Event-ID, öffentlichen Absender-Schlüssel, `created_at`, Kind, Tags, Signatur und Größe des Inhalts; Gruppenverschlüsselung schützt nicht automatisch diese äußeren Event-Felder. Außerdem sieht der Relay Netzwerkdaten wie Quell-IP, Verbindungszeitpunkte, Publish-Zeitpunkte sowie angefragte Subscription-Filter. Empfänger-, Geräte- oder FHIR-Kennungen in Tags würden damit Metadaten offenlegen. NIP-59 Gift Wrap kann Absender und inneren Event-Inhalt verbergen, lässt aber den äußeren Empfänger-Marker und Verkehrs-/Zeitmuster nicht grundsätzlich verschwinden. Daher keine Gesundheitskennungen in Klartext-Tags, Tags minimieren und die verbleibende Traffic-Analyse als Restrisiko dokumentieren. ([NIP-01](https://github.com/nostr-protocol/nips/blob/master/01.md), [NIP-59](https://github.com/nostr-protocol/nips/blob/master/59.md).)

---

# Definition of Done

- Synthetische Patientendaten zwischen zwei Windows-Desktop-Apps in beide
  Richtungen übertragen, übernehmen und anzeigen
- Relay-Liste erweiterbar und reduzierbar; Verbindungsstatus je Relay sichtbar
- End-to-End verschlüsselte Marmot/MLS-Gruppennachrichten
- Geräteaufnahme, Geräteentfernung und MLS-Schlüsselrotation getestet
- Forward Secrecy und Post-Compromise Security im verwendeten Ablauf nachgewiesen
- Keine NIP-44-Fallback-Verschlüsselung für Gesundheitsdaten
- Keine Klartextdaten auf Relays
- Keine Gesundheits-, Geräte- oder FHIR-Kennungen in Klartext-Metadaten
- Event Replay funktionsfähig
- Device Pairing funktionsfähig
- Sequence Tracking funktionsfähig
- Sicherheits- und Interoperabilitätsprüfung mit ausschließlich synthetischen Daten erfolgreich
- Unit Tests >= 80%
- Integrationstests erfolgreich

### Aktueller Abschluss des synthetischen Testziels

- [x] Patientendaten, Coverage, MedicationStatement, Dokumente und
      Testnachrichten werden über Marmot/Nostr übertragen.
- [x] Geräteaufnahme, erneute Kopplung, Entkopplung, remote Sperren/Freigeben,
      neue lokale Geräte-Epoch und lokaler Reset sind testbar.
- [x] Kausale Eltern, Signaturen, Gerätefreigabe, Import-Entscheidung,
      Deduplizierung, Replay und Versionskompatibilität sind im Sync-Pfad.
- [x] Windows-Marmot-Host, Backend, Desktop und MSI werden im gemeinsamen
      Workflow gebaut und geprüft.
- [ ] Forward-Secrecy-/Post-Compromise-Security-Nachweis, Langzeitbetrieb,
      Quoten-/Anti-Entropy-Grenzen und unabhängiger Security Review.
