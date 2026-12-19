# NOSTR/Marmot-Testclient: Zwei-Rechner-Test (nur synthetische Daten)

Dieser Testclient synchronisiert **ausschließlich synthetische Patientendaten**
zwischen zwei Windows-Rechnern mit der LifeLedger Windows App über NOSTR/Marmot
(MLS, Ende-zu-Ende-verschlüsselt; kein NIP-44-Fallback). Der Installer ist
unsigniert und nur für interne Tests gedacht.

**Testinstaller:** Der Windows-Workflow veröffentlicht genau ein
Installationsartefakt, `LifeLedger-windows-nostr-internal-test`. Es enthält den
LifeLedger-Client einschließlich des gepinnten Marmot-Hosts; ein separater
Offline- oder Host-Download wird nicht mehr angeboten. Die Gerätefreigabe ist
experimentell und unabhängig von der Marmot-Kopplung.
Der Patienten-Sync verwendet signierte Elternbeziehungen und verifiziert die
separate Gerätefreigabe. Dokumentdateien können innerhalb des in den
Einstellungen gewählten MiB-Limits über NOSTR übertragen werden. Der Marmot-Host
muss für den NOSTR-Installer erfolgreich gebaut und hochgeladen werden; ein
anschließend fehlgeschlagener Host-Test verhindert dessen Build nicht, kann
aber den Gesamtworkflow als fehlgeschlagen markieren.

## Sicherheitshinweis zur Identität (auch in der App-GUI)

- Halte deinen **nsec geheim**. Wer ihn besitzt, kann deine NOSTR-Identität
  verwenden.
- Der neue Pairing-Ablauf erzeugt auf jedem Rechner eine eigene NOSTR- und
  Ed25519-Geräteidentität. Ein nsec-Export/Import wird dafür nicht verwendet.
- Der bisherige NIP-49-Export bleibt nur im Bereich *Recovery-Identität* für
  bestehende Testbestände und Recovery verfügbar.
- Der nsec liegt ausschließlich im Windows Credential Manager (Dienst
  `org.lifeledger.marmot`), nie in der LifeLedger-Datenbank, in Backups, Logs
  oder Events. Erzeugen, Anzeigen, Export, Import und Relay-Änderungen
  erfordern frische Authentifizierung inklusive aller aktivierten MFA-Faktoren.
- Verwende keine echten Gesundheitsdaten.

## Ablauf

**Rechner A**

1. LifeLedger installieren, Owner einrichten (Passwort + 2FA/3FA).
2. Einstellungen → *NOSTR / Marmot* → *Neues eigenes Gerät koppeln* wählen.
3. Relays prüfen (*Status prüfen*), bei Bedarf hinzufügen (`wss://…`) oder
   nicht funktionierende entfernen (Änderungen erfordern Authentifizierung).
4. Den Pairing-Dialog öffnen und den QR-Code beziehungsweise signierten
   QR-Inhalt von Rechner B scannen.
5. Der Dialog zeigt jetzt zwei Bereiche: den sechsstelligen Code dieses Geräts
   und ein Eingabefeld für den sechsstelligen Code des QR-Geräts. Den Code vom
   Bildschirm B in A eintragen und die Einladung mit einem frischen
   MFA-Nachweis bestätigen. Der nsec wird nicht übertragen. Das reine Erzeugen
   des öffentlichen QR-Codes benötigt keine zusätzliche MFA-Wiederholung.

**Rechner B**

1. LifeLedger installieren, eigenen Owner einrichten.
2. Einstellungen → *NOSTR / Marmot* → *Pairing-QR erstellen*. Dadurch werden
   lokale NOSTR- und gerätespezifische Ed25519-Schlüssel erzeugt.
3. Den QR-Code Rechner A vorhalten oder dessen Inhalt übertragen.
4. Unter *Eingegangene Einladungen* den sechsstelligen Code von Rechner A
   eingeben. Dieser Code ist auf dem Scan-Dialog von A dauerhaft sichtbar und
   ist an dessen Einladung gebunden. Die App übernimmt die feste Gruppen-ID.
   Der eigene Code von B bleibt weiterhin auf dessen QR-Seite sichtbar, damit
   A ihn vor dem Versenden der Einladung prüfen kann.
5. Die Einladung einmal mit MFA annehmen. Das Quellgerät wird aus dem
   signierten QR-/Einladungsweg automatisch als eigenes Gerät freigegeben; ein
   erneuter 64-stelliger Fingerabdruckeintrag ist nicht nötig.
6. Der vollständige vorhandene Bestand wird anschließend automatisch
   angefordert und übertragen. Unter *NOSTR / Marmot* bleibt *Vollständigen
   Bestand anfordern* für eine manuelle Wiederholung verfügbar.

Die Gerätekopplung wird als signierte Enrollment-/Capability-/Revocation-Kette
an andere eigene Geräte verteilt. Jede Epoch bleibt separat widerrufbar.

**Synchronisation:** Die App ruft während der entsperrten Sitzung alle 15 s
nach Abschluss des vorigen Laufs automatisch ab; *Jetzt
synchronisieren* löst sofort aus. Lege auf A einen synthetischen Patienten an,
ändere ihn oder lösche ihn — B übernimmt die Änderung. Ändern beide Rechner
dasselbe Patientenfeld gleichzeitig unterschiedlich, bleiben beide kausalen
Varianten unter *Konflikte* sichtbar statt still überschrieben zu werden.
Die Nutzerin kann den gewünschten Wert im normalen Patientenformular erneut
speichern; das erzeugt ein Ereignis mit beiden Konfliktköpfen als Eltern und
löst den Konflikt. Identische parallele Werte konvergieren automatisch.
Unverändertes erneutes Speichern erzeugt kein neues Sync-Ereignis.
Versicherungen und Medikamente verwenden denselben Live-Sync-Pfad. Die
ursprüngliche lokale Entstehungszeit wird für Patienten, Dokumente,
Versicherungen und Medikamente transportiert und auf dem Zielgerät als
Timeline-Zeit beibehalten.

Alte Syncfehler können in der Fehlermeldung über *Alte Syncfehler löschen*
bereinigt werden. Entkoppelte Geräte bleiben widerrufssicher in der Historie,
können aber über *Aus Liste ausblenden* aus der sichtbaren Geräteliste
entfernt werden.

Damit bleibt im normalen Ablauf je Gerät genau eine Kopplungsfreigabe mit MFA:
Rechner A bei Einladung nach QR-/Codeabgleich und Rechner B bei Annahme der
Einladung. Beide Anzeigen verwenden denselben, aus der signierten lokalen
NOSTR-Identität abgeleiteten Code, unabhängig davon, ob gerade die QR-Seite,
der Scan-Dialog oder die eingegangene Einladung geöffnet ist. Der vollständige
Ed25519-Geräte-Fingerabdruck bleibt zusätzlich im signierten QR enthalten.
Der API-Endpunkt vergleicht die Eingabe zusätzlich serverseitig. Die volle
Signatur, die Marmot-Gruppe und die Geräte-Epoch werden weiterhin
kryptografisch geprüft.

Nach erfolgreicher Windows-Hello-Registrierung wird die bestehende, bereits
frisch authentifizierte Sitzung serverseitig als Windows-Hello-Sitzung
weitergeführt. Dadurch fordert ein unmittelbar folgender Pairing-Schritt nicht
versehentlich das Passwort einer Recovery-/Windows-Ersteinrichtung an.

Die Einladung ist wiederaufsetzbar. Erkennt der Marmot-Host das zu scannende
Gerät bereits als Gruppenmitglied, wird kein zweiter Welcome erzeugt. Das
gesperrte Zielgerät erkennt die zu seiner aktiven signierten QR-Offer passende
Enrollment-Nachricht des bereits freigegebenen Quellgeräts dennoch als
Resume-Einladung. Unter *Eingegangene Einladungen* erscheint deshalb wie beim
ersten Pairing der sechsstellige Code des Quellgeräts. Erst nach Eingabe und
MFA-Bestätigung setzt der Scanner die lokale Gerätefreigabe fort und wiederholt
Enrollment, Capability und Import-Manifest. So können Nachrichten, die vor dem
Marmot-Welcome versendet wurden und deshalb auf dem neuen Gerät nicht
entschlüsselbar waren, nicht den Pairing-Abschluss blockieren. Frühere, für
dieses Gerät abgelehnte Nachrichten werden bei diesem Resume-Lauf ab dem
ältesten Fehler erneut ausgewertet. Eine bereits bekannte Geräte-ID und Epoch
wird durch den neuen, signierten QR-/MFA-Pairing-Vorgang ausdrücklich
reaktiviert: Ein alter `revoked`-Status, ein Tombstone und eine reine
Listen-Ausblendung werden gelöscht. Damit erscheint das Gerät auf dem Scanner
wieder in *Verbundene Geräte*, und direkt danach eintreffende Capability- und
Import-Entscheidungsereignisse werden nicht als nicht freigegeben abgelehnt.
Historische, selbstsignierte Revocations der eigenen, inzwischen ersetzten Epoch
werden idempotent verarbeitet; eine jüngere Reaktivierung hat Vorrang und wird
durch verspätete alte Revocation nicht rückgängig gemacht. Fremde
Marmot-Transportcontainer mit unbekanntem Top-Level- oder verschachteltem
Kind werden als irrelevant ignoriert und erzeugen keinen `unsupported_event`-
Fehler. Bekannte LifeLedger-Kinds mit ungültigem Schema werden weiterhin
abgelehnt.

## Widerruf, Wiederaufnahme und lokaler Reset

- Wird eine lokale Geräte-Revocation im laufenden Sync empfangen, meldet der
  Backendlauf den Zustand `REVOKED` bereits mit dem Ergebnis dieses Durchlaufs
  an die Oberfläche. Die Patientendaten, Timeline und Dokumentvorschauen
  werden dann sofort geleert und der gesamte sensible Workspace wird aus dem
  Renderbaum entfernt; ein Neustart ist nicht erforderlich. Auch das Formular
  der Patientengrunddaten wird dabei geleert.
- Ein wiedergefundenes, widerrufenes Gerät kann im Sperrbildschirm mit
  *Gerät mit neuer Epoche erneut koppeln* eine neue Geräte-Epoch erzeugen. Die
  alte, signierte Epoch bleibt als Sicherheitsnachweis erhalten. Der neue QR
  kann erneut mit dem ursprünglichen Sync gekoppelt oder von einem anderen
  NOSTR/Marmot-Sync gescannt werden. Dabei wird die neue Gruppen-ID nur für
  eine ausdrücklich bestätigte Pairing-Sitzung übernommen.
  Die neue lokale Epoch bleibt während QR-Erzeugung und Einladungsannahme
  `pending`; normale Daten-, Status- und Sync-Endpunkte bleiben in dieser
  Zwischenzeit gesperrt. Bei gleicher Marmot-Kontoidentität wird vorhandene
  Gruppenmitgliedschaft wiederverwendet; die signierte neue Enrollment-Kette
  liefert dabei die sichtbare Resume-Einladung. Erst deren erfolgreiche
  Annahme setzt die neue Epoch serverseitig auf `approved` und öffnet den
  Workspace wieder.
  Wiederholtes Klicken nach einer noch offenen Rotation erzeugt keinen
  zweiten Schlüssel: Der bestehende pending-Schlüssel wird erneut verwendet
  und nur ein frischer, signierter Pairing-QR angefordert. Wird Rotation von
  einer aktuell aktiven Epoch gestartet, veröffentlicht das Gerät zuerst
  seine eigene signierte Revocation. Erst nach bestätigter Veröffentlichung
  wird die alte Identität archiviert und die neue Epoch angelegt; ein
  Netzwerkfehler lässt die aktive Epoch und alle lokalen Daten unverändert.
  Nach der Rotation wird der Folge-QR im selben Klick erzeugt; der noch alte
  React-Zustand darf diesen ausdrücklich autorisierten Folgeaufruf nicht wieder
  als widerrufen sperren. Ohne vorherige Rotation bleibt die QR-Erzeugung für
  die widerrufene Epoch weiterhin blockiert.
  Eine archivierte frühere lokale Epoch bleibt sichtbar, ist aber ausdrücklich
  als *Alte lokale Epoche* markiert. Backend und Oberfläche bieten dafür keine
  Wiederfreigabe an. Nur die aktuell lokal signierende Epoch kann aktiv sein;
  ein Rollback auf einen archivierten Schlüssel wäre eine zweite gleichzeitige
  Identität desselben Rechners. Entfernte oder widerrufene andere Geräte bleiben
  mit expliziter MFA wieder freigebbar.
- Alternativ kann ein weiterhin gekoppeltes Gerät auf der Geräteliste ein
  widerrufenes Gerät mit derselben Geräte-Epoch wieder freigeben. Das erzeugt
  ein signiertes `lifeledger.device.restored.v1`. Das gesperrte Zielgerät darf
  im Recovery-Modus ausschließlich solche Wiederfreigaben lesen, nicht senden
  oder Patientendaten anwenden. Nach erfolgreichem Empfang werden Tombstone und
  lokaler Revocation-Marker entfernt; die vorhandenen verschlüsselten lokalen
  Daten bleiben erhalten und der normale Workspace öffnet wieder.
  Das ist insbesondere auch die Recovery-Möglichkeit für einen gesperrten
  ursprünglichen Pairing-Inviter: Jedes weiterhin freigegebene eigene Gerät kann
  seine `RESTORATION` signieren. Fällt oder widerruft das einzige andere Gerät
  zugleich, ist eine neue QR-/MFA-Kopplung mit dem Recovery-Dialog erforderlich.
- Der initiale Austausch wird direkt nach Annahme beziehungsweise Einladung
  bis zum Zustand `completed` angestoßen. Der Bootstrap-Empfänger sortiert
  ausschließlich für diesen kurzen Zustand ein signiertes Enrollment vor
  Capability und Import-Manifest. Dadurch können Nostr-Lieferungen in anderer
  Reihenfolge weder `management_device_not_approved` noch eine
  `management_sequence_invalid`-Lücke erzeugen. Nach `completed` werden die
  Patientendaten der geöffneten Kopplung unmittelbar neu geladen; ein
  Client-Neustart ist nicht erforderlich. Der Kopplungsdialog schließt nach
  erfolgreicher Annahme automatisch. Eine neue Generation synchronisierter
  Daten erzeugt höchstens einen Aktualisierungshinweis; wiederholte Teilverläufe
  derselben Kopplung erhöhen diesen Hinweis nicht mehrfach.
  Kommen Capability oder Manifest vor dem Enrollment an, wird der Abrufstand
  nicht darüber hinausgeschoben. Ältere signierte Management-Ereignisse unter
  einem frischen, QR-verankerten Enrollment werden als veraltet ignoriert,
  statt eine neue Sequenzlücke zu erzeugen.
- Unter *Lokalen Client zurücksetzen* kann eine authentifizierte Nutzerin das
  Gerät zunächst vom aktiven Sync selbst widerrufen und anschließend die
  lokale Datenbank, Dokumente, Identität und Sync-Konfiguration löschen. Schlägt
  die Revocation-Veröffentlichung eines aktiven Syncs fehl, wird nichts
  gelöscht; die Schaltfläche kann nach Wiederherstellung des Netzwerks erneut
  verwendet werden. Bei einem bereits widerrufenen Gerät ist der Reset
  ebenfalls über den Sperrbildschirm möglich. Nach einem solchen Reset wird
  unmittelbar nach Abschluss des neuen Owner-/MFA-Setups dieselbe
  Gerätezugriffsprüfung ausgeführt wie beim regulären Anmelden; die Oberfläche
  bleibt deshalb nicht im Zustand *Gerätezugriff wird geprüft* hängen.

## Diagnoseprotokoll

Im Bereich *NOSTR / Marmot → Diagnoseprotokoll* kann ein detailliertes
JSONL-Protokoll nach frischer Sicherheitsprüfung aktiviert oder deaktiviert
werden. Die App zeigt den lokalen Pfad und die aktuelle Größe an. Die Datei wird
bei etwa 2 MiB rotiert; eine vorherige Generation bleibt als `.1` erhalten.

Protokolliert werden insbesondere:

- Marmot-Host-Start, Befehle, Dauer und stabile Fehlercodes;
- KeyPackage-Veröffentlichung, Einladung, Wiederaufnahme und Annahme;
- Sync-Start, gesendete/übernommene Ereignisanzahl, Importstatus und
  Management-Autorisierung;
- Cursor, Sequenz- und Nachrichtenpositionen sowie abgelehnte Ereignisarten.

Nicht protokolliert werden QR-Inhalte, Pairing-Sicherheitscodes, Passwörter,
Tokens, Passkey-/Windows-Hello-Proofs, nsec/NIP-49-Daten, Nachrichten- oder
Dokumentpayloads, Patientendaten, Dokumenttitel oder Recovery-Geheimnisse.
Öffentliche lange Geräte-/Gruppenkennungen werden redigiert oder gekürzt. Das
Logging ist standardmäßig deaktiviert und darf nur für die gezielte Diagnose
vorübergehend aktiviert werden.

Ist die letzte Gruppenänderung seit mehr als zwei Minuten noch nicht bei jedem
konfigurierten Relay bestätigt, blockiert Marmot weitere Gruppenänderungen mit
`GroupCommitUndelivered`. LifeLedger verwandelt das in
`pairing_invite_relay_undelivered` und bietet am scannenden Gerät einen zweiten,
ausdrücklich bestätigten Einladungsversuch an. Nur dieser Versuch bestätigt den
MDK-Risiko-Gate-Eintrag und wird anschließend einmalig wiederholt. Andere
Fehler, insbesondere Offline-, KeyPackage-, Authentifizierungs- oder
Kompatibilitätsfehler, werden dadurch nicht umgangen.

Beim Dokumentimport darf eine vom Benutzer eingetippte oder aus der Auswahl
übernommene Endung nicht vom erkannten Inhalt abweichen. Eine falsche
`.pdf`-/`.png`-/`.txt`-Endung wird deshalb client- und serverseitig durch die
Endung des tatsächlich erkannten MIME-Typs ersetzt.

**Test-Chat:** Unter der Patientensynchronisation eine Nachricht eingeben,
alle freigegebenen Geräte oder einzelne Empfänger auswählen und
*Nachricht senden*. Nicht adressierte Geräte verwerfen die Nachricht.
*Veröffentlicht* bedeutet nicht, dass die Nachricht bei
einem anderen Gerät angekommen ist. Der Chat ist ausschließlich für
synthetische Testnachrichten bestimmt, nicht für die Kommunikation mit
Familienmitgliedern oder Behandelnden.

## Sync-Vertrag `lifeledger.causal.patient.v1`

Nachricht (JSON, max. 60 KB) in einer Marmot-Gruppe des gemeinsamen Kontos:

```json
{"kind":"lifeledger.causal.patient.v1","event":{"version":1,
 "stream":"synthetic.patient.v1","event_id":"…","resource_id":"…",
 "device_id":"<Ed25519 public key>","device_epoch":"…",
 "device_sequence":2,"parents":["…"],"operation":"update",
 "changes":{"gender":"female"},"synthetic":true},
 "signature":"…Ed25519…"}
```

- Die Ed25519-Signatur deckt das kanonische Event und dessen Eltern vollständig
  ab. Annahme und erneute Freigabeprüfung erfolgen getrennt von der
  Marmot-Kontoidentität.
- `device_sequence` steigt ausschließlich innerhalb von Gerät, Epoch und
  Stream. Kollisionen oder rückwärtslaufende kausale Sequenzen sperren nur den
  betroffenen Stream; die Annahme ist idempotent über `event_id`.
- Fehlende Eltern bleiben ausstehend. Unabhängige Felder werden
  zusammengeführt; verschiedene parallele Werte desselben Felds bleiben
  Konfliktvarianten.
- Events ohne `synthetic:true`, mit ungültiger Signatur, nicht freigegebenem
  Geräteschlüssel, ungültiger Ressource oder zu groß werden abgelehnt und in
  der lokalen Datenbank gezählt; sensible Inhalte werden nicht geloggt.
- Die Aktivierung und der Versand vorgemerkter Patientenereignisse prüfen
  Patienten-Leserechte, die Übernahme prüft Patienten-Schreibrechte.
  Bei verweigerter Übernahme wird der Abrufstand nicht weitergeschaltet.
  Diese Prüfungen ersetzen weder Geräte-Enrollment noch einen Nachweis
  gegen gleichzeitigen Widerruf während eines bereits laufenden Versands.
- Zu große ausgehende Events bleiben in der Warteschlange und stoppen den
  Sync-Lauf sichtbar mit `sync_event_too_large`; sie gelten nicht als
  übertragen. Eine automatische Aufteilung gibt es noch nicht.
- Wenn kein Relay eine Veröffentlichung bestätigt, bleibt das Event zur
  Wiederholung vorgemerkt und der Lauf meldet `sync_publish_failed`. Eine
  erfolgreiche Veröffentlichung belegt weiterhin nicht die Zustellung.
- Die Patienten-Leseberechtigung wird vor jedem ausgehenden Event erneut
  geprüft. Ein bereits begonnener Netzwerkversand lässt sich dadurch nicht
  rückwirkend verhindern.
- Patientenänderungen übertragen nur die tatsächlich geänderten Felder; Listen
  innerhalb eines Felds bleiben atomar.
- Chat-Nachrichten verwenden den getrennten Nachrichtentyp
  `lifeledger.test-chat.v2`, signierte Empfängerlisten und werden lokal
  verschlüsselt gespeichert.

## Kausale Freigabe und Dokumenttransport

1. Auf beiden Rechnern unter *NOSTR / Marmot → Gekoppelte Geräte* den lokalen
   Geräteschlüssel erzeugen.
2. Öffentlichen Schlüssel, Epoch und Fingerabdruck über einen zweiten,
   vertrauenswürdigen Kanal vergleichen. Auf jedem Rechner den Fingerabdruck
   des anderen Geräts eingeben und ausdrücklich freigeben. Marmot-Kopplung und
   Fingerabdruckfreigabe sind getrennte Prüfungen.
3. Dokumenttransport ist für eigene freigegebene Geräte standardmäßig aktiv.
   Nur das technische Größenlimit ist konfigurierbar (Standard 4 MiB,
   höchstens 16 MiB). Relays können größere Nachrichten ablehnen; das
   konfigurierte Limit ist deshalb keine Zustellgarantie.
4. Patientenänderungen werden als signierte kausale Events übertragen.
   Unabhängige Felder werden zusammengeführt; parallele Änderungen desselben
   Felds bleiben als Konflikt sichtbar. Identische parallele Werte gelten
   als konvergiert.
5. Dokumentdateien erhalten einen frischen AES-256-GCM-Transferschlüssel,
   werden vor dem Versand in ein authentifiziertes Transportobjekt
   umverschlüsselt und zusammen mit freigegebener Geräteidentität sowie
   Signatur in der Marmot-verschlüsselten NOSTR-Nachricht übertragen.
   Empfänger importieren erst nach Signatur-, Gerätefreigabe- und
   Dokumenthashprüfung. Dateien über dem eingestellten Limit bleiben lokal
   und werden sichtbar als nicht übertragen gemeldet.

## Session, Entkopplung und lokale Daten

- Bei `session_expired` sperrt und leert die GUI sensitive Ansichten und den
  Sync-Worker. Nach erneuter Anmeldung wird die Geräteberechtigung online
  geprüft und der Sync automatisch fortgesetzt; ein App-Neustart ist nicht
  erforderlich.
- Vor Anzeige vorhandener Daten wird eine aktive Sync-Verbindung auf aktuelle
  Gerätefreigabe geprüft. Offline oder Timeout führt zu gesperrten Daten,
  nicht zur Löschung.
- Ein authentifiziert empfangener Widerruf sperrt das Gerät sofort. Die App
  bietet danach an, lokale Daten, Dokumentobjekte und Marmot-Zustand
  kryptografisch unbrauchbar zu machen und eine leere Datenbank neu
  anzulegen. Ein Netzwerkfehler allein löst diese Löschung niemals aus.
- Der Widerruf wird vor der Marmot-Entfernung veröffentlicht. Die
  Geräteliste zeigt gekoppelt, ausstehend und entkoppelt sowie Kopplungs-,
  Sicht- und Widerrufszeit.

## Architektur

`lifeledger-marmot-host.exe` (Rust, MDK `marmot-app`, gepinnt) läuft als
Kindprozess des Python-Sidecars (Stdio-JSON, Datei
`marmot_bridge.py`). API: `/api/v1/nostr/*`.

## Bekannte Grenzen

- Installer unsigniert (SmartScreen-Warnung); kein Produktionsrelease.
- Der Zwei-Rechner-Test auf zwei echten Windows-Rechnern muss manuell durch
  den Tester erfolgen; CI prüft den Host (Zwei-Geräte-Test mit lokalem Relay)
  und den Installer-Start.
- Relay-Status (*online/offline*) zeigt nur die Verbindbarkeit, **keinen**
  Zustellnachweis. Öffentliche Relays können Nachrichten verwerfen oder
  limitieren.
- Relay-Änderungen in der App veröffentlichen keine neuen Relay-Listen im Netz;
  beide Rechner müssen manuell dieselben Relays führen.
- Sync läuft nur bei entsperrter Sitzung.
- Der automatische Abruf läuft nur, solange die App geöffnet und die Sitzung
  entsperrt ist. Übernommene Daten können nach Bestätigung in der Ansicht
  aktualisiert werden; dabei gehen nicht gespeicherte Eingaben verloren.
- Medikamente und Versicherungen werden noch nicht synchronisiert.
- Dokumenttransport ist auf das in den Einstellungen konfigurierte MiB-Limit
  beschränkt. Externe Ablagen wie OneDrive oder Google Drive sind nicht Teil
  dieses Testbuilds.
- Nur synthetische Daten; Löschen = Tombstone, keine physische Löschung auf
  Relays.
