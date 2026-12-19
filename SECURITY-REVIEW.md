# Sicherheitsprüfung: Nostr-Geräteverwaltung und Synchronisation

## Umfang

Bewertet wurden die vorgesehenen Erweiterungen 1–11 für die bestehende
Marmot/Nostr-Gerätekopplung, den kausalen Patientensync, Dokumenttransport,
Sitzungsablauf, Versionsaushandlung, Gerätehistorie, Mesh-Weitergabe und
QR-Kopplung.

## Verbindliche Phase-1-Abgrenzung

Phase 1 beschreibt den sicheren Multi-Device-Betrieb für **einen einzigen
Besitzer** und ausschließlich dessen eigene Geräte. Typische Ziele sind:

```text
Windows Desktop
Windows Laptop
Android Smartphone
iPhone
Tablet
Web Client
```

Nicht Bestandteil dieses Modells sind Familienmitglieder, Ärzte,
Pflegekräfte, Betreuer, Notfallkontakte oder sonstige Delegationen. Diese
Fälle sind `Sharing` und werden später in einem eigenen Freigabe- und
Delegationsmodell beschrieben.

Die beiden Begriffe sind architektonisch strikt zu trennen:

```text
Device Trust
= vertrauenswürdiges Gerät desselben Besitzers

Sharing
= Datenfreigabe an andere Personen
```

Pairing baut ausschließlich `Device Trust` auf. Es erzeugt weder Consent noch
eine externe Delegation, Rollen, Capabilities oder Datenbereiche. Innerhalb
von Phase 1 gilt: Ein freigegebenes eigenes Gerät ist grundsätzlich
gleichberechtigt für den Datenbestand des Owners. Ressourcengranularität,
personenspezifische Zuständigkeiten und Teilfreigaben werden dem späteren
Sharing-Modell vorbehalten.

## Kurzbewertung

Die Punkte 1–11 sind nicht alle in einer transparenten, vollständig
automatischen Form sicher umsetzbar. Insbesondere darf „Schlüsseldaten im
Hintergrund“ weder den gemeinsamen `nsec` noch dauerhafte Geheimnisse oder
Refresh-Tokens kopieren. Sicher ist stattdessen ein explizites, kurzlebiges
Pairing-Protokoll, das pro Gerät separate, widerrufbare Signier- und
Transportschlüssel erzeugt. Der Marmot-`nsec` bleibt ausschließlich
Recovery-/Identitätsgeheimnis und wird nicht regulär zwischen Geräten
weitergereicht.

| Punkt | Prinzipiell umsetzbar | Sichere Umsetzung / Grenze |
|---|---|---|
| 1 | Ja, aber nicht als transparente Master-Key-Kopie | Pairing-Handshake mit sichtbarer Bestätigung, kurzlebigem Secret und gerätespezifischen Delegationen. Keinen `nsec` dauerhaft hinterlegen oder automatisch weitergeben. |
| 2 | Ja | Beim Entkoppeln Marmot-Mitgliedschaft, Device Trust und delegierte Signierrechte gemeinsam widerrufen. Dokumente folgen in Phase 1 dem allgemeinen Owner-Sync und benötigen keine gesonderte Gerätefreigabe. Bei einem geteilten `nsec` kann ein entkoppeltes Gerät weiterhin die Nostr-Identität kontrollieren. |
| 3 | Ja | Zuerst ein signiertes Gesamtmanifest mit Anzahl, Größe und Hashes zeigen. Nach MFA kann der Benutzer zwischen vollständigem Bestand und nur neuen Daten wählen. Eine Aufteilung nach Ressourcen ist in Phase 1 nicht vorgesehen. |
| 4 | Ja, implizit über Device Trust | Neue Dokumente werden automatisch synchronisiert. Historische Dokumente folgen ausschließlich der gewählten vollständigen Initialübernahme; eine getrennte Dokument-Freigabelogik zwischen eigenen Geräten gibt es nicht. |
| 5 | Ja | Keine Session unbegrenzt verlängern. Bei `session_expired` Token, Poller, Vorschauen und sensitive UI-State leeren, Nutzer neu authentifizieren lassen und danach Sync wieder starten. Ablauf vorab ankündigen. |
| 6 | Ja | Empfängerlisten werden aus freigegebenen Geräte-IDs erzeugt. Testnachrichten tragen explizite Zielgeräte und zeigen diese sichtbar an. Keine vertraulichen Daten ohne adressierte Autorisierung weitergeben. |
| 7 | Ja | Verschlüsseltes Capability-Manifest mit App-Version, Protokollversion, Feature-Set und Kryptosuite aushandeln. Abwärtskompatibilität whitelisten; unbekannte oder zu neue/alte Kombinationen fail-closed behandeln. |
| 8 | Ja | Manifest über die bestehende verschlüsselte Gerätegruppe senden; bei Freigabe und in der Geräteliste anzeigen. Status `kompatibel`, `hinweis` oder `inkompatibel`. Inkompatibel blockiert den Sync, nicht lokale Datenzugriffe. |
| 9 | Ja | Geräte werden mit lokalem Zustand `pending`, `approved`, `revoked` und Zeitstempeln geführt. Entkoppelte Geräte bleiben sichtbar, ihre Schlüssel sind aber für künftige Events gesperrt. Historische Signaturen bleiben nachvollziehbar. |
| 10 | Bedingt | Eine replizierbare, signierte Enrollment-/Revocation-Kette kann andere Geräte informieren. Sie darf nicht automatisch neuen Trust erzeugen. Jeder Client prüft die eigene Marmot-Mitgliedschaft und Gerätefreigabe weiterhin eigenständig. |
| 11 | Ja, mit One-time-Pairing | QR enthält nur eine kurzlebige Pairing-URI mit zufälligem Handshake-Commitment, Protokollversion und Relay-Hints. Kein `nsec`, Session-Token, Dokumentschlüssel oder dauerhaftes Freigabe-Token. Ablauf 2–5 Minuten, Single-use, MFA auf beiden Geräten und Fingerabdruckvergleich. |

## Umsetzungsstand 2026-12-19

Die nachfolgenden Befunde beschreiben den Stand **vor** der S-024/S-025-
Implementierung. Sie bleiben als Review-Nachweis erhalten. Der aktuelle
synthetische Windows-Testclient setzt die verbindliche Phase-1-Abgrenzung
für eigene Geräte eines Owners in folgender Form um:

| Befund / Punkt | Aktueller Stand |
|---|---|
| Sync-Gruppe anhand des Namens | Behoben. Gruppe und Einladung verwenden die persistierte 32-Hex-Zeichen-Group-ID. |
| Initialexport ohne MFA | Für `FULL`-Import gibt es ein signiertes Manifest und eine separate Importentscheidung mit frischer Reauthentifizierung. `NEW_ONLY` bleibt die kleine Standardoption. |
| Automatische Historie / Chat-Erweiterung | Der LifeLedger-Sync verwendet keine Chat-Historie als Freigabegrund; Pairing erzeugt nur die benötigten Management-Events. |
| Gemeinsamer `nsec` | Im normalen Pairing wird kein `nsec` übertragen. Jedes Gerät besitzt eine eigene Ed25519-Geräteidentität und einen eigenen Marmot-KeyPackage/Leaf. |
| Session-Ablauf und sensitive UI | Abgelaufene Sessions sperren Sync und sensible Ansichten. Nach Login, Setup oder Reset wird die Gerätefreigabe unmittelbar erneut geprüft. |
| One-time-QR | Umgesetzt als signierter, zehn Minuten gültiger, nonce-basierter Offer. Scanner und Zielgerät bestätigen sechsstelligen Code und eine frische Sicherheitsprüfung. |
| Revocation/Restoration | Implementiert mit signierten Enrollment-, Capability-, Revocation- und Restoration-Events. Empfänger prüfen Autorisierung, Kette, lokale Epoch und bestätigte Widerrufe. |
| Geräte-Epochen | Nur eine lokale Epoch darf aktiv sein. Rotation bindet die neue Epoch mit einem kryptografischen Vorgänger-Nachweis an die alte; superseded Epochen können nicht parallel reaktiviert werden. |
| Lokale Wipe-Grenze | Ein authentifiziertes, lokal verifiziertes Revocation erzeugt einen persistenten Marker und einen Benutzer-gesteuerten Resetpfad. Offline-, Timeout- und Netzwerkfehler allein löschen nichts. |
| Dokumenttransport / Versionen | Synthetische Dokumente folgen Phase-1-Device-Trust und der bestätigten Initialimport-Wahl. Capabilities und Versionskompatibilität werden angezeigt. |
| Windows-Installer | Der konsolidierte Workflow baut und testet Marmot-Host, Backend, Desktop und MSI und veröffentlicht genau `LifeLedger-windows-nostr-internal-test`. |

Offen bleiben insbesondere eine unabhängige Security-Prüfung, vollständige
Produktiv-/Datenschutzfreigabe, formale MLS Forward-Secrecy-/Post-Compromise-
Security-Nachweise, Anti-Entropy-/Quoten-Grenzen, Langzeitbetrieb, vollständige
FHIR-/Interoperabilitätsprüfung und reale medizinische Datentests. Die
synthetische Implementierung ist daher **kein Freigabenachweis für echte
Gesundheitsdaten**.

## Befunde

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟠 HIGH | `backend/marmot-host/src/lib.rs` | 380–404 | Sync-Gruppe wird nur anhand des Anzeigenamens ausgewählt; eine fremde Gruppe kann lokale Events erhalten. | 9/10 |
| 2 | 🟡 MEDIUM | `backend/lifeledger/nostr_sync.py` | 946–990 | Sync-Aktivierung und Initialexport aller Patienten erfordern keine frische MFA-Bestätigung. | 9/10 |
| 3 | 🟡 MEDIUM | `backend/marmot-host/src/lib.rs` | 341–342 | Gerätekopplung fügt das neue Gerät mit Historie automatisch allen Chats hinzu. | 9/10 |
| 4 | 🟠 HIGH | `backend/lifeledger/nostr_sync.py` | 768–782, 898–906 | Entkopplung widerruft den geteilten Nostr-`nsec` nicht; ein entferntes Gerät kann die Identität weiterhin verwenden. | 9/10 |
| 5 | 🟡 MEDIUM | `frontend-desktop/src/App.tsx` | 285, 513–516, 2328 | Ablaufende Session wird nur als Polling-Fehler angezeigt; sensitive UI- und Preview-Zustände bleiben erhalten. | 10/10 |

## Architekturvorschlag

1. **Getrennte Credential-Domänen**
   - Nostr-Kontoidentität als Recovery-/Root-Schlüssel.
   - Marmot-Gruppenmitgliedschaft als Transportmitgliedschaft.
   - Pro Gerät neuer Ed25519-Kausalschlüssel und widerrufbare Delegation.
   - Session-Token nur im Speicher und nach lokalem Inaktivitäts-/Ablauflimit.
   - Dokument-Transferkey nur pro Objekt und pro Übertragung.

2. **Pairing-Zustandsautomat**
   - `PendingPairing → MarmotPaired → FingerprintVerified →
     DeviceTrusted → Revoked`.
   - Kein Übergang erzeugt automatisch den nächsten. Kritische Übergänge
     benötigen sichtbare Bestätigung und gegebenenfalls MFA.

3. **Signierte Verträge statt Namen**
   - Gruppen werden über persistierte Group-ID, Zweck, Protokollfamilie,
     Owner-Fingerprint und erwartete Mitglieder identifiziert.
   - Geräteversion und Kompatibilität werden als Capability-Manifest signiert.
   - Enrollment, Initialimport, synchronisierte Daten und Widerruf sind
     getrennte Eventtypen; Dokumente benötigen innerhalb von Phase 1 keinen
     zusätzlichen Freigabeschritt.

4. **Initialer Datenstand**
   - Erst ein vollständiges Manifest mit Anzahl, Gesamtgröße und Hashes.
   - Danach nach MFA die Auswahl „vollständigen Bestand übernehmen“ oder
     „nur neue Daten ab jetzt“.
   - Erst anschließend Snapshot-Objekte, dann Delta-Events.

5. **Dokumente**
   - Neue Dokumente werden zwischen den eigenen Geräten automatisch
     synchronisiert.
   - Historische Dokumente gehören zum optionalen vollständigen Initialimport.
   - Größe und technisches Transportlimit bleiben Schutzgrenzen, sind aber
     keine neue fachliche Berechtigung.

6. **Entkopplung**
   - Widerruf wird atomar gegen Marmot-Mitgliedschaft, lokale Causal-Approval
     und Lifecycle-Berechtigung ausgeführt.
   - Alle verbliebenen Geräte erhalten das signierte Widerrufs-Event.
   - Nachfolgende Events aus einem widerrufenen Schlüssel/Epoch werden
     abgewiesen.

7. **Session**
   - Keine dauerhaften Hintergrund-Refresh-Tokens.
   - Ablaufwarnung, Lock-on-suspend und vollständiges Leeren sensitiver
     Zustände bei Ablauf.
   - Nach Neu-Anmeldung wird der lokale Poller mit derselben abgesicherten
     Synchronisationskonfiguration neu gestartet.

8. **QR**
   - QR enthält kein dauerhaftes Geheimnis.
   - Kurze Gültigkeit, Einmalnutzung, Transcript-Hash und unabhängige
     Fingerabdruckanzeige auf beiden Geräten.
   - Foto oder Aufnahme des QR allein ist keine Freigabe.

## Umsetzungsvorschlag je Punkt: Sicherheit und Bedienbarkeit

Die folgende Ausführung trennt bewusst, welche Aktion automatisch und welche
nur nach sichtbarer Benutzerbestätigung erfolgen soll. Dadurch kann die
Oberfläche einfach bleiben, ohne empfindliche Berechtigungen als vermeintlich
technisches Detail zu verstecken.

### 1. Schlüsseldaten bei der Kopplung

**Vorschlag:** Kein manueller Export eines gemeinsamen `nsec` mehr im normalen
Kopplungsablauf. Stattdessen erzeugt das neue Gerät lokal einen eigenen
Ed25519-Schlüssel und einen kurzlebigen Pairing-Key. Beide Geräte erstellen
über einen PAKE-/Diffie-Hellman-artigen Handshake ein verschlüsseltes
Pairing-Transkript. Die bestehende Emoji-/Fingerabdruckanzeige bindet dieses
Transkript sichtbar an beide Geräte. Anschließend erhält das neue Gerät eine
vom autorisierenden Gerät signierte, auf `device_id`, `device_epoch`,
Protokoll und Scope begrenzte Delegation.

**Usability:** Der Benutzer sieht nur „Neues Gerät koppeln“, QR-Code oder Code
scannen, Geräteinformationen vergleichen und „Sicher bestätigen“. Schlüssel,
Tokens und Passphrasen müssen nicht kopiert oder dauerhaft gespeichert werden.

**Sicherheit:** Der gemeinsame `nsec` bleibt außerhalb des regulären Pairings
als Recovery-Geheimnis. Delegationen sind pro Gerät einzeln widerrufbar. Das
Pairing-Transkript enthält einen Einmalcode, Ablaufzeit und einen Hash der
beabsichtigten Freigaben, damit es nicht auf einen anderen Sync-Zweck umgebogen
werden kann.

### 2. Entkoppeln und Weitergabe an verbleibende Geräte

**Vorschlag:** Entkopplung als atomarer lokaler Workflow:

1. Zielgerät per Fingerabdruck auswählen und MFA bestätigen.
2. Ein signiertes `device.revoked.v1` mit Grund und Zeitpunkt erzeugen.
3. Marmot-Mitgliedschaft, Causal-Approval und Device-Trust-Lifecycle in einer
   Transaktion auf `revoked` setzen.
4. Widerruf über den Eventbus an alle weiterhin freigegebenen Geräte senden.
5. Empfangene Events desselben `device_id`/`device_epoch` ab dem Widerruf
   ablehnen.

**Usability:** In der Geräteliste steht „Entkoppeln“ mit einer verständlichen
Vorwarnung: Das Gerät verliert zukünftige Synchronisation, lokale alte Kopien
auf diesem Gerät können technisch nicht sicher gelöscht werden, wenn es
offline ist. Ein Fortschrittsstatus zeigt, welche aktuell erreichbaren Geräte
den Widerruf bestätigt haben.

**Sicherheit:** Ein Netz-Gerät muss den Widerruf nicht interpretieren können,
damit es den Datensatz löscht. Sicherheit entsteht aus der Weitergabe des
Widerrufs an die verbleibenden Geräte und dem Ausschluss des betroffenen
Schlüssels. Das abgetrennte Gerät kann alte lokale Daten behalten, aber keine
neuen freigegebenen Daten erhalten und keine neuen Daten in akzeptierte
Graphen einspeisen.

### 3. Initialer Vollstand und Daten vor der Kopplung

**Vorschlag:** Nach Pairing zunächst nur ein Snapshot-Manifest übertragen:
Anzahl der Objekte, Gesamtgröße, Dokumentanzahl, Root-Hashes und
Quell-`device_epoch`. Das empfangende Gerät zeigt daraus eine Vorschau und
benötigt für „Vollständigen Bestand übernehmen“ eine eigene MFA-Bestätigung.
Anschließend werden Snapshot-Objekte in nummerierten, idempotenten Blöcken
gesendet; erst nach erfolgreicher Prüfsumme startet der normale Delta-Sync.

**Usability:** Genau zwei Auswahlmöglichkeiten:

- „Nur neue Änderungen ab jetzt“
- „Bestehenden Stand vollständig übernehmen“

Die zweite Wahl zeigt Anzahl und Größe, nicht einzelne Geheimnisse. Bei einer
Unterbrechung kann der Import fortgesetzt werden, ohne bereits empfangene
Objekte erneut anzuwenden.

**Sicherheit:** Der Snapshot ist kein impliziter Bestandteil der
Marmot-Historie. Ein kompromittiertes oder irrtümlich ausgewähltes Gerät kann
nicht allein durch Kopplung zum Vollzugriff kommen. Struktur- und Objekt-Hashes
verhindern, dass ein Zwischenstand als vollständig markiert wird. Eine
Ressourcentrennung wird hier bewusst nicht angeboten, weil Phase 1 nur eigene
Geräte desselben Owners kennt.

### 4. Dokumenttransport für eigene Geräte

**Vorschlag:** Für neu erstellte Dokumente ist der Transport standardmäßig
aktiv, sobald der Device Trust aktiviert wurde. Historische Dokumente werden
Teil des vollständigen Initialimports, wenn diese Option gewählt wurde. Es
gibt in Phase 1 keine separate Freigabe „Dokumente ja/nein“ pro eigenem Gerät.

**Usability:** Nach Aktivieren des Syncs ist kein weiterer Schalter für normale
neue Dokumente nötig. Ein übergroßes Dokument bleibt lokal und erscheint mit
verständlicher technischer Ursache als ausstehend.

**Sicherheit:** Der bestehende Device Trust autorisiert den Dokumenttransport
innerhalb des Owner-Kontexts. Dokumentkeys bleiben pro Objekt frisch.
Historische Dokumente werden nicht unabhängig vom gewählten Initialimport
nachgereicht. Eine spätere, tatsächlich personenspezifische Dokumentfreigabe
gehört zu `Sharing`, nicht zu Phase 1.

### 5. `session_expired` ohne Neustart

**Vorschlag:** Das Frontend erhält einen zentralen Authentifizierungszustand
mit Ablaufdatum und eine einzige 401-/`session_expired`-Behandlung. Bei Ablauf:

1. Sync-Poller und aktive Dokumentvorgänge stoppen.
2. Token, Secrets, Blobs, Dokumentvorschauen und unsicher sichtbar gebliebene
   sensitive Daten werden aus React-State und URLs gelöscht.
3. Die App wechselt in einen Re-Anmelde-Dialog, bewahrt aber nur nicht
   sensible UI-Einstellungen.
4. Nach erfolgreicher lokaler Anmeldung wird der Poller mit unveränderter
   Pairing-/Freigabekonfiguration neu gestartet.

**Usability:** Kein App-Neustart. Optional kann fünf Minuten vor Ablauf ein
dezent unaufdringlicher Hinweis erscheinen; automatische Verlängerung ohne
Benutzerinteraktion ist nicht vorgesehen.

**Sicherheit:** Keine langlebigen Refresh-Tokens im Dateisystem oder im
Browser-Speicher. Die Freigabe zum Weiterarbeiten erfolgt erneut durch
Mindestrichtlinie für Anmeldung/MFA. Hintergrund-Sync läuft nie mit einem
bereits abgelaufenen Client-Token.

### 6. Testnachrichten an alle oder ausgewählte Geräte

**Vorschlag:** Testnachrichten enthalten eine signierte Empfängerhülle:
`all_approved_devices` oder eine eindeutige Liste von `device_id`-Werten. Die
GUI zeigt vor Versand die tatsächlichen Gerätelabel und Fingerabdruck-Endungen.
Empfänger, die nicht in der Liste stehen, verwerfen das Event; sie leiten es
nicht weiter.

**Usability:** Zwei Auswahlmodi:

- „Alle freigegebenen Geräte“
- „Geräte auswählen“

Die letzte Auswahl kann als lokale, nicht geheime Voreinstellung gespeichert
werden. Versand und Empfang zeigen klar „Testnachricht an Laptop A, Desktop B“.

**Sicherheit:** Die Empfängerliste wird bei jeder Zustellung gegen die aktuelle
Freigabekette geprüft. Nicht adressierte Geräte dürfen die Nachricht weder
persistieren noch an andere weiterleiten. Testnachrichten bleiben von
Gesundheitsdaten und Dokumentevents getrennt.

### 7. Kompatibilitätsprüfung der App-Version

**Vorschlag:** Ein signiertes `device.capabilities.v1`-Manifest enthält:
App-Version, Protokollversion, Mindest-/Maximalversion, unterstützte
Eventtypen, Kryptosuite und Build-Kanal. Die Kompatibilitätsmatrix wird
versioniert im Code gehalten und getestet. Regeln:

- gleicher Protokollbereich: kompatibel
- App-Build unterschiedlich, Protokoll kompatibel: gelber Hinweis
- Protokoll außerhalb des zulässigen Bereichs oder Crypto-Mismatch: rot und
  Sync blockiert

**Usability:** Nutzer sehen „Aktualisierung empfohlen“ statt einen technischen
Fehler bei kompatiblen Abweichungen. Bei inkompatiblen Ständen erscheint
„Update erforderlich“, mit direkter Öffnung der Download-/Update-Seite.
Lokales Öffnen vorhandener Daten bleibt möglich.

**Sicherheit:** Die Version wird nicht als reiner Anzeigename vertraut, sondern
mit dem Geräteschlüssel signiert. Unbekannte Regeln werden nicht optimistisch
als kompatibel behandelt. Ein Downgrade auf schwächere Verschlüsselung ist
verboten.

### 8. Übertragung und Anzeige der Version bei Freigabe

**Vorschlag:** Das Capabilities-Manifest wird erstmals im Pairing-Transkript
mitbestätigt und danach bei jeder App-Änderung sowie auf Anfrage über den
verschlüsselten Eventbus aktualisiert. Die Geräteliste zeigt Version,
Kompatibilitätsstatus, letzten beobachteten Zeitpunkt und Fingerabdruck.

**Usability:** Bei der Freigabe stehen Gerätebezeichnung, Fingerabdruck und
Version auf derselben Karte. Gelb bedeutet „funktioniert, Update empfohlen“;
rot bedeutet „Sync gesperrt, aktualisieren“. Eine Schaltfläche „Erneut prüfen“
fordert das Manifest an, ohne Daten neu zu übertragen.

**Sicherheit:** Eine Versionsangabe ohne gültige Signatur und aktive
Gerätefreigabe wird als unbekannt behandelt. Veraltete Manifeste erzeugen
keine stillen Downgrades. Die Version selbst enthält keine Installationstokens
oder eindeutigen Geräteseriennummern.

### 9. Entkoppelte Geräte und Zeitverlauf

**Vorschlag:** Eine lokale, verschlüsselte Gerätetabelle enthält `created_at`,
`approved_at`, `revoked_at`, `last_seen_at`, Status und den signierten
Fingerprint-Verlauf. Auf diese Tabelle verweist die replizierte
Enroll-/Revoke-Kette. Die Ansicht trennt „Verbunden“, „Zur Freigabe“ und
„Entkoppelt/Archiviert“.

**Usability:** Entkoppelte Geräte werden nicht gelöscht, sondern ausgegraut
unter „Entkoppelte Geräte“ angezeigt. Uhrzeiten werden lokal formatiert; ein
UTC-Zeitstempel bleibt im verschlüsselten Audit. Eine Wiederkopplung desselben
Rechners erzeugt sichtbar eine neue Epoch, nicht eine Wiederbelebung des
alten Schlüssels.

**Sicherheit:** Historische Einträge sind nicht gleichzeitig aktiv. Das UI
darf die früher gültige Freigabe nicht als heutigen Trust darstellen.
Widerrufszeiten sind Beobachtungen; die kryptografische Wirksamkeit entsteht
aus dem signierten Widerruf und der aktuellen Keyliste.

### 10. Neue Kopplung und Entkopplung an alle Geräte replizieren

**Vorschlag:** Enrollment und Revocation werden als separate, signierte
Management-Events an die vorhandenen Mitglieder verteilt. Beim Empfang prüft
jeder Client die Signatur eines bereits freigegebenen Autorisators, wendet das
Management-Event idempotent an und bestätigt den Hash des neuen
Geräteverzeichnisses. Ein einzelnes Management-Event erzeugt niemals
automatisch App-Berechtigungen für Daten.

**Usability:** Ein neu freigegebenes Gerät erscheint mit „Prüfung ausstehend“
auf den anderen Clients und wird bei erfolgreicher Verifikation automatisch in
die Geräteliste übernommen. Zwischen den Clients muss dieselbe Freigabe nicht
manuell erneut eingegeben werden. Sichtbar bleibt ein Zeitstempel sowie
„vom Gerät X freigegeben“.

**Sicherheit:** Vorherige Geräte erhalten keine Vertrauensmacht zur spontanen
Selbstfreigabe. Nur eine signierte, auf Geräteverwaltung begrenzte
Delegationskette darf weitere Geräte anmelden. Diese technische
Enrollment-Berechtigung ist keine Owner-Rolle, keine Consent-Capability und
wird dem Benutzer nicht als Datenfreigabe angeboten. Beim ersten Modell kann
genau ein Root-Gerät Enrollment-Rechte besitzen; mehrere autorisierte
Enrollment-Geräte werden erst nach separater Prüfung zugelassen.

### 11. QR-Kopplung und Kamera

**Vorschlag:** QR-Code und Kamera verwenden denselben kurzlebigen
Pairing-Handshake wie ein manuell eingegebener Code. Der QR enthält:
Protokollversion, zufällige Session-ID, Hash eines ephemeren öffentlichen
Schlüssels, Relay-Hints, Ablaufzeit und einen Zweck-Scope. Er enthält keine
Kontoidentität, keinen `nsec` und keine zukünftige Datenfreigabe.

**Usability:** Auf einem Gerät „Neues Gerät per QR verbinden“, auf dem anderen
Kamera öffnen. Danach zeigt der scannende Client Name, Fingerabdruck und
Version des anbietenden Geräts. Beide bestätigen den gleichen sechs- bis
zwölfstelligen Sicherheitscode. Bei Kamera-Problemen bleibt die manuelle
Eingabe des kurzlebigen Codes möglich.

**Sicherheit:** Ablauf nach 2–5 Minuten, einmalige Verwendung, automatische
Rücknahme nach Bestätigung oder Abbruch und keine Speicherung des QR im
Clipboard/Verlauf. Kamera- und QR-Bibliotheken erhalten nur die Berechtigung,
keine API-Schlüssel oder globalen Sessiondaten zu speichern. Ein im QR-Bild
enthaltener Pairing-Code ist ohne den ephemeren Geheimschlüssel und die
Bestätigung auf beiden Geräten wertlos.

## Empfohlene sichere UX-Abfolge

Für die normale Kopplung ergibt sich daraus ein kurzer, nachvollziehbarer
Ablauf:

1. „Neues Gerät koppeln“
2. QR-Code scannen
3. Gerätefingerabdruck bestätigen
4. MFA bestätigen
5. Datenübernahme wählen:
   - vollständigen Bestand übernehmen
   - nur neue Daten ab jetzt
6. Synchronisierung aktivieren

Danach zeigt die Anwendung ausschließlich „Sync aktiv“.
Rollen, Delegationen, Capabilities und Datenbereiche werden dabei nicht
abgefragt.

Diese Oberfläche enthält keine sichtbaren Langzeit-Token. Komplexität wird
über Protokollzustände, klare Statusanzeigen und gezielte Bestätigungsschritte
unter dem sichtbaren Ablauf verborgen, nicht durch unsichtbare Dauerfreigaben.

## Login-Gate, erneuter Sync und mögliche Datenlöschung bei Widerruf

### Bewertung des vorgeschlagenen Ablaufs

Ein Berechtigungsabgleich **vor Anzeige bereits lokal vorhandener Daten** ist
sinnvoll und technisch möglich. Er darf aber nicht als gewöhnlicher vollständiger
Patienten- oder Dokumentensync ausgeführt werden. Benötigt wird ein schmaler,
früher Management-Check, der nur Realm, Geräte-ID, Schlüssel-Epoche,
Protokollstand und signierte Berechtigungs-/Widerrufsnachweise verarbeitet.
Patienten, Dokumente, Vorschaudaten und Suchindizes bleiben dabei noch gesperrt.

Der sicherste Ablauf ist daher:

1. Lokale Anmeldung und Datenbankentschlüsselung öffnen nur eine
   **vorläufige Session** für Trust- und Recovery-Prüfung.
2. Der Client fragt mehrere unabhängige Relays beziehungsweise einen
   gepinnten Management-Endpunkt nach dem neuesten signierten
   Management-Checkpoint seiner Geräte-Epoche.
3. Nur ein gültiger positiver Nachweis macht die Datenansicht und den normalen
   Sync verfügbar.
4. Ein gültiger, quorum-bestätigter Widerruf sperrt sofort den Zugriff und
   startet den unten beschriebenen Wipe-Workflow.
5. Offline, Timeout, fehlendes Quorum, ungültige Kette oder widersprüchliche
   Antworten bedeuten **„Status unbekannt“**. Die Daten bleiben gesperrt,
   aber sie werden nicht gelöscht. Angezeigt wird nur „Verbindung erneut
   prüfen“, Diagnose und Recovery.

`sync fehlgeschlagen → Daten löschen` wäre dagegen falsch: Ein ISP-Ausfall,
abgeschaltetes Relay, unzureichendes Quorum oder ein kurzzeitiger
DNS-/TLS-Fehler würden ansonsten gesunde lokale Daten zerstören.

### Entscheidungstabelle am Login

| Prüfungsergebnis | Zugriff | Sync | Lokale Daten | Empfehlung in der UI |
|---|---|---|---|---|
| Gültiger, frischer positiver Berechtigungsnachweis | Erlaubt | Erlaubt | Anzeigen | Normal weiterarbeiten |
| Gültiger, quorum-bestätigter Widerruf | Gesperrt | Gesperrt | Verschlüsselte Löschphase starten | „Gerät entkoppelt; lokale Daten werden entfernt“ |
| Keine Verbindung oder Timeout | Gesperrt | Gesperrt | Behalten, aber nicht anzeigen | „Erneut verbinden / Retry“ |
| Kein ausreichendes Quorum | Gesperrt | Gesperrt | Behalten, aber nicht anzeigen | „Berechtigung kann nicht bestätigt werden“ |
| Gültige, widersprüchliche Management-Ketten | Gesperrt | Gesperrt | Behalten | Recovery/Quorum-Prüfung |
| Korruptes lokales Trust-Manifest | Gesperrt | Gesperrt | Behalten | Recovery, keine automatische Löschung |
| Widerruf nur von unberechtigtem Schlüssel | Keine Statusänderung | Beweissicher behandeln | Behalten | „Ungültiger Widerruf wurde protokolliert“ |

Für die in der Anfrage gewünschte maximale Schutzwirkung sollte dies der
Standardmodus sein. Falls Fachanwender künftig ausdrücklich Offlinebetrieb
benötigen, darf das nur eine separate, sichtbare Profilentscheidung mit
begrenzter Dauer und aufgezeichnetem letzten positiven Checkpoint sein.
Beispiel: „Offline bis höchstens 24 Stunden“. Diese Ausnahme darf niemals
automatisch aktiv sein und darf keinen Widerruf umgehen, der lokal bereits
bekannt ist.

### Wie ein entkoppeltes Gerät den Widerruf überhaupt erhält

Ein Widerruf darf nicht allein in der normalen Marmot-Sync-Gruppe liegen:
Nach dem Entfernen gehört das Zielgerät dieser Gruppe möglicherweise nicht
mehr an und erhält dann genau den Widerruf nicht. Erforderlich ist eine
separate, inhaltsarme Management-Ebene, die das entkoppelte Gerät weiterhin
abfragen kann, ohne Zugriff auf Gesundheitsdaten zu erhalten.

Sicheres Verfahren:

1. Das Gerät hat eine stabile, pseudonyme Geräte-Epoch-ID und eine
   lokale Management-Query-Fähigkeit.
2. Der berechtigte Autorisator erzeugt vor dem Gruppenentzug ein signiertes
   `device.revoked.v1` mit `realm_id`, `device_id`, `device_epoch`,
   Management-Sequenz, Vorgängerhash, Quorum und Ausgabestand.
3. Der Widerruf wird mehrfach an Relays beziehungsweise ein explizites
   Management-Ledger veröffentlicht. Er enthält keine Patientendaten oder
   Dokumentinhalte.
4. Das Zielgerät darf diesen Management-Datensatz abfragen, aber nicht als
   normales Mitglied Daten senden oder empfangen.
5. Die Durchführung des Entkoppelns meldet nur „Widerruf an veröffentlichende
   Relays bestätigt“. Ein positives Acknowledgement des Zielgeräts ist
   optional; sein Fehlen ist keine Sicherheitseigenschaft.

Der empfohlene Management-Vertrag muss mindestens enthalten:

```text
realm_id
event_type: enroll | revoke | checkpoint
target_device_id
target_device_epoch
management_sequence
previous_checkpoint_hash
policy_scope
quorum_threshold
reason_code
nonce/event_id
canonical_signature(s)
```

Zeitstempel dienen der Anzeige. Reihenfolge und Vorrang werden durch
Sequenz, Vorgängerhash und Signaturen bestimmt, nicht durch Relay-Reihenfolge
oder die lokale Uhr.

### Grenzen der „Remote-Löschung“

Eine echte Fernlöschung ist nur eine **kooperative Best-Effort-Anfrage**. Das
Gerät muss einschalten, die App beziehungsweise einen privilegierten
Hintergrunddienst starten, die Management-Ebene erreichen und den Widerruf
gültig annehmen. Ein dauerhaft ausgeschaltetes, zurückgesetztes, isoliertes,
manipuliertes oder neu installiertes Gerät kann nicht zu seiner eigenen
Löschung gezwungen werden.

Bei einem verlorenen Gerät ist deshalb die realistische Schutzkette:

1. sofortige Sperre der Geräte-Epoche für alle anderen Geräte;
2. keine neuen Patientendaten oder Dokumente an diese Epoche;
3. lokaler sofortiger Lock beim nächsten Start des verlorenen Geräts;
4. kryptografische Löschung des lokalen Datenbestands, wenn der Widerruf
   erreichbar und geprüft wird;
5. fehlerfreies, aber nicht manipulationssicheres Löschen der unbrauchbaren
   Dateireste als Nachlaufaktion.

Es darf nicht behauptet werden, dass ein verlorenes Gerät sicher „ferngelöscht“
wurde, solange kein vertrauenswürdiger Abschluss vorliegt. Selbst ein
Acknowledgement kann auf einem kompromittierten Gerät gefälscht oder
zurückgehalten werden.

### Sicherer lokaler Löschablauf nach authentifiziertem Widerruf

Empfohlen wird ein schreibgeschützter beziehungsweise append-only lokaler
Revocation-Tombstone außerhalb der portablen Datenbank. Er enthält nur
`realm_id`, Geräte-Epoche, Widerrufs-Hash, Wipe-Policy und Phasenstatus.
Dann wird gelöscht:

```text
access_active
revocation_verified
access_blocked
wipe_pending
database_handles_closed
ui_state_cleared
key_destroyed
file_cleanup_complete
reset_offered
```

Konkreter Ablauf:

1. Token, Poller, ausgehende Synchronisation und normale Session sperren.
2. Patientendaten, Dokumentlisten, Blob-URLs, Vorschauen, Suchcache und
   Formulare aus dem Frontend entfernen.
3. Sidecar, SQLCipher-Verbindungen, Marmot-Prozess und offene Blob-Dateien
   kontrolliert schließen.
4. Den lokal geschützten Revocation-Tombstone atomar und dauerhaft speichern.
5. Den Datenbank-/Dokument-Generationsschlüssel aus dem OS-Key-Store vernichten.
6. Datenbank, Blobs, temporäre Exporte und Caches als kryptografisch
   unbrauchbar kennzeichnen und bestmöglich entfernen.
7. Einen nicht sensitiven Abschluss-/Fehlerstatus speichern.
8. Danach ausschließlich „Neue leere Datenbank anlegen“ oder „Recovery
   starten“ anbieten. Letzteres muss eine neue Geräte-Epoche und eine neue
   Freigabe erzeugen.

Der Tombstone muss vor der Schlüsselvernichtung dauerhaft bestätigt worden
sein. Schlägt sein Schreiben fehl, darf der Generationsschlüssel nicht
zerstört werden. Der Ablauf muss nach einem Absturz von der letzten Phase aus
idempotent fortgesetzt werden.

Primärschutz ist die **kryptografische Löschung**, nicht das Überschreiben oder
Entfernen einzelner Dateien. Bei SSDs, Journaling, Snapshots, Betriebssystemkopien
und verschlüsselten Backups ist physisches Löschen nicht zuverlässig
nachweisbar.

### Schutz vor unbeabsichtigtem Datenverlust

| Risiko | Sichere Gegenmaßnahme |
|---|---|
| Vorübergehende Netzwerkstörung | Nicht löschen; `UNKNOWN_OFFLINE` und Zugriffssperre |
| Relay-Timeout oder einzelnes Relay fehlt | Quorum über mehrere Quellen, kein Löschentscheid aus einem Fehler |
| Widerrufs-Event wird absichtlich zurückgehalten | Positiver frischer Berechtigungsnachweis ist Pflicht; andernfalls bleibt Zugriff gesperrt |
| Veraltete Freigabe wird wiederholt | Monotone Management-Sequenz und permanente Revocation-Überordnung |
| Kompromittierter normaler Geräteschlüssel fälscht Widerruf | Nur Root-/Admin-Delegationen und Quorum dürfen Management-Events signieren |
| Versehentliches Entkoppeln | Fingerabdruck/Zielgerät anzeigen, zweite Bestätigung oder Quorum, kurze Grace Period |
| Sofortige Reue nach Fehler | `revoke_pending` mit Zugriffssperre, aber Schlüsselvernichtung erst nach Ablauf; Abbruch muss getrennt signiert werden |
| Split Brain oder widersprüchliche Ketten | Für Zugriff sperren, keine automatische Löschung, Recovery-Entscheid |
| Unstimmige lokale Uhr | Zeitstempel nur anzeigen; Kettenhöhe entscheidet |
| Hard Crash während Wipe | Persistierter Phasenstatus und idempotente Fortsetzung |
| Tombstone kann nicht gespeichert werden | Wipe abbrechen, Zugriff gesperrt halten, Recovery-Fehler anzeigen |
| Unvollständiges Dateilöschen | Generationsschlüsselvernichtung ist maßgeblich; Dateilöschung nur ergänzend |
| Offene Dokumentvorschau oder Blob-URL | UI/Handles/URLs vor Schlüsselvernichtung schließen und nullsetzen |
| Wipe konkurriert mit Sync oder Backup | Gemeinsamer Lifecycle-Lock für Frontend, Sidecar, Marmot, DB, Blobs, Temp und Backup |
| Falsches oder zu spätes Zielgerät | Widerrufs-Event bindet Fingerprint, Geräte-Epoche und Realm; Anzeige im Klartext bestätigt |

Die Grace Period betrifft nur die endgültige Schlüsselvernichtung, nicht den
Zugriff. Bei gültigem Widerruf wird der Datenzugriff sofort gesperrt. Standard
ist zum Beispiel 24 Stunden: ein dokumentierter Widerrufsfehler kann in dieser
Zeit durch einen autorisierten, getrennt signierten Cancel aufgehoben werden.
Danach ist ausschließlich kryptografische Löschung vorgesehen. Bei akutem
Geräteverlust kann ein Root-Gerät mit zusätzlicher MFA „sofort löschen“ wählen.

### Backup- und Recovery-Regeln

Backups dürfen eine Gerätefreigabe weder enthalten noch wiederherstellen.
Ein Backup beweist Besitz verschlüsselter Daten, aber keinen aktuellen
Zugriffsstatus. Deshalb:

1. Backup-Datei erhält Realm-ID, Generations-ID, Trust-Checkpoint-Hash und
   Formatversion als authentisierte, verschlüsselte Metadaten.
2. Restore wird als `RESTORED_UNTRUSTED` behandelt. Bis zur neuen
   Gerätefreigabe und einem frischen Management-Checkpoint bleibt die normale
   Datenansicht gesperrt.
3. Eine Restore-Datei darf den geschützten lokalen Tombstone oder eine
   größere, bekannte Revocation-Sequenz niemals überschreiben.
4. Backup- und Live-Datenbank verwenden getrennte Schlüssel. Die Wiederherstellung
   erzeugt eine neue Datenbank-/Gerätegeneration.
5. Vor Restore wird angezeigt: Quelle, Erstellungsdatum, Trust-Checkpoint,
   betroffene Ressourcentypen und dass keine Gerätefreigabe wiederhergestellt
   wird.
6. Backups, die durch Automatisierung nach einem Wipe wieder erscheinen,
   erhalten keinen lokalen DEK und bleiben unbrauchbar, solange ihr eigener
   Backup-Schlüssel nicht entsperrt wird.

Wichtig: Ein außerhalb der App liegendes oder vom Nutzer entnommenes Backup
mit bekanntem Backup-Passwort kann nicht zuverlässig durch ein späteres
Nostr-Ereignis gelöscht oder kryptografisch widerrufen werden. App-integrierte
Backups können eine server-/gerätgebundene Recovery-Komponente verwenden, die
vor Entschlüsselung einen frischen Berechtigungsnachweis verlangt. Das erhöht
jedoch die Online-Abhängigkeit. Vollständig offline portable Backups haben
deshalb eine unumgehbare Gegenposition: Sind Passphrase und Ciphertext
vorhanden, entscheidet nur deren sichere Verwahrung, nicht der spätere
Gerätewiderruf.

Empfohlene UI-Eingrenzung:

- mindestens ein ausdrücklich bestätigter Backup-Ordner;
- Anzeige letzter Verifikation und Aufbewahrungszeit;
- Warnung vor USB-, Cloud- und manuell kopierten Sicherungen;
- Recovery nur mit MFA plus neuer Gerätefreigabe;
- kein automatisches Löschen aller externen Backups, weil Vollständigkeit nicht
  beweisbar ist.

### Was Lock-before-Display und Verschlüsselung tatsächlich leisten

Lock-before-Display und die vorläufige Session verhindern, dass Patientendaten
im Frontend erscheinen, bevor die lokale Authentifizierung und der
Management-Check abgeschlossen sind. Verschlüsselung im Ruhezustand schützt
gegen Lesen der Datenbankdatei ohne den aktuellen Generationsschlüssel.

Sie schützen jedoch nicht vor:

- einem Angreifer, der den DEK oder entschlüsselte Daten bereits kopiert hat;
- Root-/Kernel-Zugriff, Debugging, Process-Dumps oder Malware im aktiven
  System;
- dauerhaft offline gebliebenen oder manipulierbaren verlorenen Geräten;
- externen Backups, wenn ihr Schlüssel und Passwort ebenfalls verfügbar sind;
- physischer Umgehung durch Entnahme eines SSD-Chips und späteren Angriff auf
  einen zuvor kopierten Schlüssel.

Die vorgesehene Architektur erhöht deshalb den Schutz für normale
Geräteverluste und saubere Betriebssystemumgebungen deutlich. Sie kann bei
einem aktiven kompromittierten Endgerät keine absolute Vernichtungsgarantie
geben.

### Praktische Empfehlung

Für den nächsten Implementierungsschritt sollte nicht zuerst eine automatische
Dateilöschung gebaut werden. Vorrangig sind:

1. separater signierter Management-/Revocation-Check, der auch nach Entkopplung
   noch vom Zielgerät abgefragt werden kann;
2. vorläufige Login-Session und Lock-before-Display;
3. sofortige Zugriffssperre bei gültigem Widerruf;
4. keine Löschung bei Netzwerkfehler;
5. geschützter Tombstone plus kryptografische Generationsschlüssellöschung;
6. Backup-/Restore-Trust-State und neue Geräte-Epoche;
7. zuletzt optionale Bestätigungs-/Wipe-Antwort und Monitoring.

Damit erfüllt das Vorgehen das gewünschte Ziel: Ein verlorenes oder
entkoppeltes Gerät erhält bei erreichbarer Infrastruktur keine neuen Daten und
kann seinen lokalen Datenbestand zuverlässig aus Sicht der Anwendung
unbrauchbar machen. Eine unvermeidbare Offline-/Offline-Backup-Grenze bleibt
klar und wird nicht durch eine scheinbare Löschgarantie verdeckt.

## Vorschlag für gestufte Umsetzung

| Stufe | Inhalt | Sicherheits-/Usability-Ziel |
|---|---|---|
| A | `session_expired`-Cleanup, gruppen-ID-basierte Auswahl, Initialexport mit MFA | Sofortige Schäden und Unterbrechungen beheben |
| B | Pairing-Transkript, gerätespezifische Delegationen, atomarer Widerruf | Geteilten `nsec` aus der normalen Kopplung entfernen |
| C | Full-State-Manifest, automatische Dokumente, Zielgeräte für Nachrichten | Datenumfang ohne Freigabekomplexität steuern |
| D | Capabilities, Versionsstatus, replizierte Gerätehistorie | Inkompatibilitäten früh erkennen |
| E | Propagierte Enrollment-/Revocation-Kette | Geräteverwaltung konsistent halten |
| F | QR-/Kamera-Onboarding | Beste Bedienbarkeit nach dem Sicherheitsfundament |

## Vor der Umsetzung zu entscheiden

1. Soll die Nostr-Identität künftig ausschließlich Root-/Recovery-Identität
   sein und pro Gerät delegierte Schlüssel verwenden?
2. Darf ein entkoppeltes Gerät seine bereits lokal vorhandenen Kopien behalten,
   oder muss die App sie bei Erreichbarkeit löschen?
3. Umfasst der Full-State-Import Patienten, Dokumente und weitere
   Ressourcentypen oder jeweils separate, bestätigte Bereiche?
4. Bedeutet Dokumenttransport „standardmäßig aktiv“ nur neue Dokumente oder
   auch historische?
5. Welche App-/Protokollversionen sind kompatibel, und welche Kombinationen
   müssen den Sync vollständig blockieren?
6. Wird Direktversand nur an ausgewählte Geräte oder auch eine explizit
   freigegebene Mesh-Weiterleitung gewünscht?
7. Welche Gerätehistorie darf lokal nur sichtbar sein und welche Informationen
   müssen über den Eventbus repliziert werden?

## Empfehlung

Punkt 1–11 sollten in sicherheitsbezogenen Schichten umgesetzt werden, nicht
als ein einzelner Automatismus:

1. Geteilte Nostr-Identität durch gerätespezifische Delegationen ersetzen.
2. Gruppenidentität und Lebenszyklus absichern.
3. Session-Ablauf und Cleanup korrigieren.
4. Signiertes Capability-/Versionsmanifest einführen.
5. Pairing-, Initialsync-, Dokument- und QR-Funktionen darauf aufbauen.

Vor den funktionalen Erweiterungen sollten insbesondere die beiden High-Befunde
behoben werden.
