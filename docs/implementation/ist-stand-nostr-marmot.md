# Implementierter IST-Stand: NOSTR, Marmot, Pairing und Gerätesync

Stand: 2026-12-20

Codebasis: Commit
`09c65c3a88a30924a990571317997f622f5be816`

## Zweck und Geltungsbereich

Dieses Dokument beschreibt ausschließlich das aktuell im Repository erkennbare
Verhalten des NOSTR-/Marmot-Testpfads. Es ist kein Zielentwurf und keine
Produktfreigabe. Der Pfad darf nur mit synthetischen Daten verwendet werden.

Maßgebliche Quellen sind
[`backend/lifeledger/nostr_sync.py`](../../backend/lifeledger/nostr_sync.py),
[`backend/lifeledger/sync_protocol.py`](../../backend/lifeledger/sync_protocol.py),
der Rust-Marmot-Host unter
[`backend/marmot-host`](../../backend/marmot-host) und die Tests unter
[`backend/tests/test_nostr_sync.py`](../../backend/tests/test_nostr_sync.py),
[`backend/marmot-host/tests/two_devices.rs`](../../backend/marmot-host/tests/two_devices.rs)
und
[`frontend-desktop/tests/nostr.test.tsx`](../../frontend-desktop/tests/nostr.test.tsx).

RFC-0010A beschreibt weiterhin Zielarchitektur und offene Produktionsthemen;
für den aktuellen Ablauf ist
[`nostr-zwei-rechner-test.md`](nostr-zwei-rechner-test.md) die ausführliche
Bedienanleitung.

## Kurzüberblick

Der aktuelle Testclient koppelt lokale Windows-Installationen über einen
signierten QR-/MFA-Ablauf, lässt den gepinnten Marmot-Host die MLS-Gruppe
verwalten und nutzt NOSTR-Relays ausschließlich als Transport. LifeLedger
verwaltet zusätzlich eine eigene, mit Ed25519 signierte Geräte-, Enrollment-,
Capability-, Revocation- und Importkette. Beide Autorisierungsmodelle sind
separate Prüfungen: eine Marmot-Gruppenmitgliedschaft allein genügt nicht,
einen LifeLedger-Sync zu akzeptieren.

| Bereich | Implementierter Stand |
| --- | --- |
| lokale NOSTR-Identität | implementiert; pro Installation eigener Host-Account |
| lokale LifeLedger-Geräteidentität | implementiert; Ed25519-Schlüssel, Geräte-ID und Epoch |
| QR-/Code-/MFA-Pairing | implementiert |
| manuelle NIP-49-Identitätsübernahme | implementiert, nur als Recovery/Legacy |
| Marmot/MLS-Gruppe | implementiert über den separaten Rust-Host |
| Aufnahme, Einladung, Annahme, Ablehnung | implementiert |
| Entfernen und Wiederfreigeben | implementiert |
| neue lokale Geräte-Epoche nach Widerruf | implementiert |
| Patient-, Coverage-, Medication- und Dokument-Sync | implementiert und in Backend-Tests geprüft |
| Testchat mit Empfängerbindung | implementiert |
| Produktiv-, Interop- und Langzeitfreigabe | nicht implementiert |

## Komponenten und Vertrauensgrenzen

### Backend

`backend/lifeledger/nostr_sync.py` stellt die HTTP-Endpunkte unter
`/api/v1/nostr/*` bereit. Es verwaltet:

- Geräte- und Managementzustand in SQLCipher,
- Pairing-Angebote und Einladungen,
- Enrollment-, Capability-, Revocation- und Restoration-Ereignisse,
- Outbox, Inbox, Wiederholung, Ablehnungen und Konflikte,
- Importentscheidungen `FULL` oder `NEW_ONLY`,
- Protokollkompatibilität und Fail-Closed-Prüfungen,
- den Aufruf des Marmot-Hosts über `marmot_bridge.py`.

Identitäts-, Relay- und Pairing-Mutationen erfordern eine frische
Reauthentifizierung mit der konfigurierten MFA-Policy.

### Marmot-Host

`backend/marmot-host` ist ein zeilenorientierter JSON-Unterprozess. Der
produktive Einstiegspunkt `src/main.rs` öffnet `AccountHome` mit dem
plattformgebundenen Keychain-Dienst `org.lifeledger.marmot`. Der Host kennt
unter anderem:

- `identity.create`, `identity.import_nip49`, `identity.export_nip49`;
- `device.link.*`, `device.list`, `device.remove`;
- `sync.ensure_group`, `sync.find_group`;
- `sync.invite_member`, `sync.pending_invites`;
- `sync.accept_invite`, `sync.decline_invite`;
- `sync.publish_key_package`, `sync.send`, `sync.poll`.

LifeLedger verwendet den Host nicht als Authentifizierungsgrenze. Secrets
werden ausschließlich über den privaten Prozesskanal übertragen. Die
Windows-Anwendung schützt den Kanal zum Python-Sidecar zusätzlich über
serverseitig verifizierte Session- und Tauri-/IPC-Grenzen.

### Frontend

[`frontend-desktop/src/DevicePairing.tsx`](../../frontend-desktop/src/DevicePairing.tsx)
implementiert QR-Anzeige, Kamera- oder Dateiscan, Codevergleich, Einladung,
Annahme/Ablehnung, Rotation und den initialen Importdialog.
[`NostrSettings.tsx`](../../frontend-desktop/src/NostrSettings.tsx) zeigt
Identität, Relays, Geräte, Sync-Status, Fehler, Konflikte und Importzustand.
[`SyncWorker.tsx`](../../frontend-desktop/src/SyncWorker.tsx) startet Syncläufe
während einer entsperrten Sitzung.

## Identitäten

Ein Gerät besitzt zwei gekoppelte, aber unterschiedliche Identitätsbereiche:

1. **Marmot/NOSTR-Kontoidentität**
   - Der Host erzeugt die eigene NOSTR-Identität und den Marmot-Account.
   - `npub` ist die öffentlich verwendbare Kennung.
   - `nsec` verbleibt im Plattform-Keychain-Store des Hosts.
   - NIP-49-Export/-Import ist nur ein manueller Recovery-/Altbestandspfad.

2. **LifeLedger-Geräteidentität**
   - Das Backend erzeugt und schützt einen lokalen Ed25519-Schlüssel.
   - Aus dem öffentlichen Schlüssel entstehen `device_id` und Fingerabdruck.
   - `device_epoch` bindet die momentan signierende Geräteschlüsselgeneration.
   - Enrollment, Capabilities, Revocation und Restoration werden mit diesem
     Schlüssel signiert.

Die normale QR-Kopplung überträgt keinen `nsec`. Die getrennten
Marmot-Accounts werden über KeyPackage und Gruppeneinladung gekoppelt;
LifeLedger verknüpft ihre Sachfreigabe durch die signierte Enrollment-Kette.

## Ablauf der Erstkopplung

1. Gerät B erzeugt ein Pairing-Angebot. Das Angebot enthält Version, Nonce,
   `npub`, optional Gruppen-ID, Geräte-ID/Epoch, Fingerabdruck, App-Version,
   Protokollbereich, Erstellungs-/Ablaufzeit und Ed25519-Signatur.
2. Gerät A scannt das Angebot und vergleicht lokal den sechsstelligen Code.
3. Gerät A sendet nach frischer MFA-Prüfung `pairing/invite`. Der Server prüft
   unter anderem Ablauf, Signatur, Fingerabdruck, Wiederverwendung der Nonce
   und Protokollkompatibilität.
4. Der Marmot-Host stellt die Gruppe sicher bzw. lädt das neue Mitglied ein.
5. LifeLedger persistiert das Zielgerät als freigegeben und stellt signierte
   Enrollment-, Capability- und Import-Manifest-Ereignisse in die Gruppe.
6. Gerät B sieht die Einladung, prüft den Code des Einladenden und bestätigt
   mit frischer MFA `pairing/accept`.
7. Der Marmot-Welcome wird angenommen. Während des Pairing-Bootstraps wird
   die Verarbeitung so sortiert, dass Enrollment vor Capability und
   Import-Manifest autorisiert wird.
8. Danach wird der gewählte initiale Import verarbeitet.

Eine Nonce darf nur einmal zur Einladung verwendet werden. Stale,
manipulierte oder abgelaufene Angebote werden abgelehnt.

## Bestehende Gruppenmitgliedschaft und Wiederaufnahme

Wenn das Ziel im Marmot-Host bereits Mitglied der Gruppe ist, wird kein
zweiter Welcome erzeugt. Der aktuelle Pairing-Pfad kann die Einladung dennoch
wieder aufnehmen:

- das signierte QR-Angebot wird erneut mit der aktiven Pairing-Nonce geprüft;
- das bekannte Gerät wird reaktiviert, sofern es erneut über QR und MFA
  freigegeben wurde;
- relevante Revocation-/Tombstone-/Hidden-Zustände werden für genau diese
  Geräte-ID und Epoch entfernt;
- früher wegen fehlender Freigabe abgelehnte Managementnachrichten können ab
  einem gespeicherten Wiedereinstiegspunkt erneut ausgewertet werden.

Eine alte Revocation eines ersetzten Selbst-Epochennachweises darf eine jüngere
Reaktivierung nicht zurücksetzen.

## Entkopplung und Entfernung

Es gibt mehrere getrennte Vorgänge:

- **Andere Geräte widerrufen:** Ein autorisiertes Gerät erstellt und
  veröffentlicht ein signiertes Revocation-Ereignis. Erst danach wird die
  Marmot-Entfernung ausgelöst. Lokale Gerätehistorie und Tombstone bleiben
  erhalten.
- **Eigenes Gerät lokal widerrufen/Reset:** Der Reset veröffentlicht bei
  aktivem Sync zuerst die eigene Revocation. Scheitert die Veröffentlichung,
  bleiben Daten und Identität unverändert. Anschließend können lokale
  Datenbank, Blobs, Identitäts- und Synczustand entfernt werden.
- **Marmot-Mitglied entfernen:** `device.remove` wird im Host ausgeführt.
  Das ersetzt nicht die LifeLedger-Enrollment-Prüfung; beide Seiten müssen
  konsistent verarbeitet werden.
- **Ausblenden:** Ein entkoppeltes Gerät kann aus der sichtbaren Liste
  ausgeblendet werden, ohne den Widerrufsnachweis zu löschen.

Beim Empfang eines authentifizierten eigenen Widerrufs meldet der Synclauf
`REVOKED`. Die Oberfläche sperrt und leert sensible Ansichten sofort, löscht
die verschlüsselten lokalen Daten aber nicht allein wegen Netzwerk- oder
Verbindungsfehlern.

## Wiederfreigabe und neue Geräte-Epoche

### Wiederfreigabe derselben fremden Epoche

Ein verbleibendes, autorisiertes Gerät kann eine entfernte oder widerrufene
fremde Geräte-ID/Epoch mit frischer MFA über
`/nostr/causal/devices/restore` reaktivieren. Dabei wird ein signiertes
`RESTORATION`-Ereignis erzeugt. Das Zielgerät darf im Recovery-Modus nur die
Wiederfreigabe lesen und seine lokale Revocation-Sperre aufheben; es darf
währenddessen keine Patientendaten anwenden. Die vorhandenen verschlüsselten
lokalen Daten bleiben erhalten.

### Rotation der eigenen lokalen Epoche

Bei Widerruf der lokalen Epoche kann das Gerät eine neue Epoche erzeugen.
Das Backend:

1. archiviert die alte lokale Schlüsseldatei mit Bezug zur alten Epoch,
2. erzeugt genau einen neuen pending Schlüssel,
3. erzeugt ein neues QR-Angebot,
4. lässt Daten- und Syncendpunkte bis zur erfolgreichen erneuten Enrollment-
   Kette gesperrt.

Bei Rotation einer noch aktiven Epoche wird zuerst die eigene Revocation in
die Gruppe veröffentlicht. Bei Publikationsfehler bleibt die aktive Epoch
unverändert. Ein erneuter Klick auf eine bereits offene Rotation verwendet
den vorhandenen pending Schlüssel.

Eine archivierte eigene Epoch wird nicht über die UI reaktiviert. Ein
Rollback auf einen archivierten Schlüssel würde eine zweite gleichzeitige
Identität desselben Rechners erzeugen.

## MLS-Gruppenverwaltung

Der Rust-Host delegiert die eigentliche MLS-/Marmot-Funktion an die
gepinnten `marmot-app`-, `marmot-account`- und NOSTR-Abhängigkeiten.
Implementiert sind:

- Gruppe erzeugen und anhand der Gruppen-ID wiederfinden;
- KeyPackage veröffentlichen;
- Mitglied über Marmot einladen;
- Einladungen auflisten, annehmen oder ablehnen;
- Gruppenmitglieder in `device.list` anzeigen;
- Mitglied entfernen;
- verschlüsselte Gruppennachrichten senden und pollen;
- Gruppenstatus nach Host-Neustart wiederfinden.

Nicht separat nachgewiesen ist:

- dass der LifeLedger-Rotationspfad eine konkrete MLS-Schlüsselrotation
  semantisch vollständig abbildet;
- Forward Secrecy oder Post-Compromise Security für den konkreten
  End-to-End-Ablauf;
- Interoperabilität mit einem unabhängigen Marmot/MLS-Client;
- Langzeitbetrieb, Anti-Entropy und alle Fehlerpfade unter Relayausfall.

## Syncinhalte

Der aktuelle Backendpfad verarbeitet:

- synthetische Patienten als kausale Ed25519-signierte Events;
- Coverage- und `MedicationStatement`-Änderungen als FHIR-Sync-Ereignisse;
- Dokumentmetadaten und verschlüsselte Dokumentobjekte;
- gezielte synthetische Testchat-Nachrichten;
- LifeLedger-Gerätemanagement;
- Tombstones für Löschungen.

Events tragen unter anderem Event-ID, Gerät/ Epoch, monoton steigende Sequenz,
Elternreferenzen, Stream und Signatur. Annahme ist über Event-ID idempotent.
Fehlende Eltern bleiben ausstehend. Unterschiedliche parallele Werte desselben
Felds bleiben als Konflikt sichtbar; ein identischer paralleler Wert kann
konvergieren. Eine spätere Speicherung mit beiden Konfliktköpfen als Eltern
löst den Konflikt auf.

## Initialimport

`FULL` importiert ausdrücklich freigegebenen historischen Bestand. `NEW_ONLY`
übernimmt nur nach Aktivierung entstandene Ereignisse. Ein Vollimport erfordert
ein Manifest und eine explizite Zielentscheidung; vorhandene Daten werden nicht
ohne Entscheidung nachgesendet.

Tests prüfen insbesondere:

- vollstandige historische Patienten-/Dokumentübernahme;
- richtungsabhängigen Transfer nur an das Gerät, das den Import bestätigt hat;
- wiederholte Bestätigung als idempotent;
- `NEW_ONLY` ohne Vorbestandsereignisse.

## Dokumenttransport

Lokale Dokumente werden nicht als Klartext über Relays transportiert:

1. Der lokale Blob wird mit dem lokalen DEK authentifiziert entschlüsselt.
2. Im Transferpfad wird ein neues zufälliges 256-Bit-AES-GCM-Schlüsselmaterial
   verwendet.
3. Das Transferobjekt wird mit Header-AAD, Größe und GCM-Tag geschrieben.
4. Schlüssel und Metadaten werden nur im Marmot-geschützten Syncobjekt
   übertragen.
5. Der Empfänger prüft Signatur, Gerätefreigabe, Objektmetadaten, Größe,
   GCM-Tag und SHA-256 vor der erneuten lokalen Verschlüsselung.

Standardlimit ist 4 MiB, Maximum 16 MiB für den konfigurierbaren
NOSTR-Dokumenttransport. Ein lokales Dokument kann dagegen bis 100 MiB groß
sein. Das konfigurierte Limit ist keine Zusicherung, dass ein Relay die
Nachricht annimmt.

Weitere harte Grenzen gelten für die übrigen Nachrichtentypen: ein
kausales Sync-Event ist auf 60.000 serialisierte Bytes begrenzt, ein
Testchat-Text auf 4.096 UTF-8-Bytes. Ein zu großes ausgehendes Sync-Event
bleibt in der Outbox, beendet den Synclauf sichtbar mit
`sync_event_too_large` und wird nicht still geteilt oder verworfen.

## Relays, Zustellung und Scheduling

- Nur `wss://`-Relays werden im Produktpfad akzeptiert; Loopback ist für Tests
  separat freizuschalten.
- Relays können hinzugefügt und entfernt werden.
- `online` bedeutet lediglich, dass eine Verbindung möglich war. Es ist kein
  Zustell- oder Persistenznachweis.
- Die Relayliste wird nicht zwischen Geräten verteilt; beide Installationen
  müssen kompatible Relays führen.
- Ohne Relay-Bestätigung bleibt ein ausgehendes Ereignis pending und der Sync
  meldet einen Publikationsfehler.
- Der Desktop-Worker synchronisiert automatisch während einer entsperrten
  Sitzung; geschlossene App, gesperrte Sitzung und Offlinezustand sind keine
  Hintergrundgarantie.

## Protokoll- und Clientversionen

Aktuell gelten im Code:

- `PROTOCOL_MIN = 1`
- `PROTOCOL_MAX = 1`
- Features: `causal-patient-v1`, `document-transfer-v1`,
  `device-management-v1`, `targeted-chat-v1`

Bei Pairing und laufendem Sync werden App-Version, Protokollbereich und
Featureliste gespeichert. Nicht überlappende Protokollbereiche oder fehlende
Pflichtfeatures werden als inkompatibel bewertet und der Sync blockiert.
Der Backend-Test mit einem erfundenen Peer-Protokoll `99` prüft dieses
Fail-Closed-Verhalten.

### Was „Migration zwischen Client-Versionen“ tatsächlich bedeutet

Es gibt aktuell nur eine Versionsaushandlung und Ablehnung inkompatibler
Peers. Es gibt keinen implementierten Reader-/Writer-Adapter, keine
Dualread-/Dualwrite-Phase, keinen kontrollierten Downgrade und keinen
Rollback für NOSTR-/Marmot-Zustände verschiedener Clientversionen. Das
Format der Version-1-Ereignisse ist versioniert, aber eine Migration von
vorhandenen privaten MLS-Zuständen zwischen verschiedenen MDK-/Clientständen
ist nicht implementiert oder nachgewiesen.

## Tatsächlich getestete Funktionen

### Rust-Host mit lokalem Relay

`backend/marmot-host/tests/two_devices.rs` prüft:

- NIP-49-Export/import, einschließlich falscher Passphrase;
- Link-Codes und Bestätigung;
- Gruppenaufnahme;
- Versand/Empfang einer generischen verschlüsselten Nachricht;
- Gruppen- und Gerätepersistenz nach Host-Neustart;
- Versand nach Neustart;
- Geräteentfernung.

Der Test verwendet für Secrets einen In-Memory-Store und beweist daher nicht
die Windows-Keychain-Persistenz oder Backup-/Restore-Sicherheit des
Produktivpfads.

### Python-Backend

Die Backend-Suite prüft unter anderem:

- Reauthentication und Secret-Hiding;
- getrennte Fingerprintfreigabe;
- Relayverwaltung;
- Patient-, Coverage-, Medication-, Dokument- und Testchat-Sync;
- Deduplizierung, Replay, Konflikte und Ablehnungen;
- pending Outbox bei Größenlimit, Publikationsfehler und Revocation;
- Revocation, Restore, Rotation, Reinvite und lokalen Reset;
- `FULL`-/`NEW_ONLY`-Import und richtungsgebundenen Vollimport;
- inkompatible Protokolle als Fail Closed;
- Schutz vor manipulierten/stalen Pairing-Angeboten.

### Desktop-Frontend

Die React-Tests decken insbesondere QR-/MFA-Ablauf, Warnung bei verzögertem
Relay, Widerruf, Restore, Epoch-Rotation, Kameraauswahl, Geräteansicht und
die Anzeige von Versions-/Kompatibilitätsstatus ab.

## Bekannte Grenzen und offene Gates

- Nur synthetische Daten.
- Keine Produktions- oder echte Gesundheitsdatenfreigabe.
- Keine unabhängige Marmot/MLS-Interop-Abnahme.
- Forward Secrecy und Post-Compromise Security sind für den konkreten
  LifeLedger-Ablauf nicht nachgewiesen.
- Kein getesteter privater-MLS-Backup/Restore-Migrationspfad.
- Kein automatischer Anti-Entropy-Abgleich ohne zeitnahe Relayverfügbarkeit.
- Relaystatus ist kein Zustellnachweis.
- Sync läuft nur während geöffneter und entsperrter Anwendung.
- Löschen wird als Tombstone modelliert; Relays löschen frühere Chiffren nicht.
- Die manuelle Abnahme mit zwei echten Windows-Rechnern ist weiterhin getrennt
  von den automatisierten lokalen-Relay-Tests.
- Der interne Installer ist unsigniert.

## Abweichungen in älteren Dokumenten

RFC-0010A enthält weiterhin offene Zielfragen und historische Prototyptexte;
es darf nicht als vollständiger Nachweis des Ist-Stands gelesen werden.
Die Bedienanleitung [`nostr-zwei-rechner-test.md`](nostr-zwei-rechner-test.md)
enthält ebenfalls historische Aussagen. Insbesondere darf der Satz, Medikamente
und Versicherungen würden noch nicht synchronisiert, nicht als aktueller
IST-Status gelten: Der Backend-Test
`test_coverage_and_medication_changes_sync_live` prüft diesen Pfad.
