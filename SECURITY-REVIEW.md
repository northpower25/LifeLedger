# Sicherheitsprüfung: Nostr-Geräteverwaltung und Synchronisation

## Umfang

Bewertet wurden die vorgesehenen Erweiterungen 1–11 für die bestehende
Marmot/Nostr-Gerätekopplung, den kausalen Patientensync, Dokumenttransport,
Sitzungsablauf, Versionsaushandlung, Gerätehistorie, Mesh-Weitergabe und
QR-Kopplung.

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
| 2 | Ja | Beim Entkoppeln Marmot-Mitgliedschaft, kausale Gerätefreigabe, Dokumentberechtigung und delegierte Signierrechte gemeinsam widerrufen. Bei einem geteilten `nsec` kann ein entkoppeltes Gerät weiterhin die Nostr-Identität kontrollieren. |
| 3 | Ja | Zuerst ein signiertes Manifest mit Datenarten, Anzahl, Größe und Zeitraum zeigen. Initialexport nur nach MFA, separater Bestätigung und erfolgreicher Gerätefreigabe. Keine automatische Übernahme aller Historien aus einer beliebigen Marmot-Gruppe. |
| 4 | Ja, mit separater Opt-in-Regel | Dokumenttransport kann für neu hinzugefügte Dokumente standardmäßig aktiv sein, darf aber bestehende Dokumente nicht ohne erneute Bestätigung nachreichen. Pro Zielgerät muss die Datenart erkennbar deaktiviert werden können. |
| 5 | Ja | Keine Session unbegrenzt verlängern. Bei `session_expired` Token, Poller, Vorschauen und sensitive UI-State leeren, Nutzer neu authentifizieren lassen und danach Sync wieder starten. Ablauf vorab ankündigen. |
| 6 | Ja | Empfängerlisten werden aus freigegebenen Geräte-IDs erzeugt. Testnachrichten tragen explizite Zielgeräte und zeigen diese sichtbar an. Keine vertraulichen Daten ohne adressierte Autorisierung weitergeben. |
| 7 | Ja | Verschlüsseltes Capability-Manifest mit App-Version, Protokollversion, Feature-Set und Kryptosuite aushandeln. Abwärtskompatibilität whitelisten; unbekannte oder zu neue/alte Kombinationen fail-closed behandeln. |
| 8 | Ja | Manifest über die bestehende verschlüsselte Gerätegruppe senden; bei Freigabe und in der Geräteliste anzeigen. Status `kompatibel`, `hinweis` oder `inkompatibel`. Inkompatibel blockiert den Sync, nicht lokale Datenzugriffe. |
| 9 | Ja | Geräte werden mit lokalem Zustand `pending`, `approved`, `revoked` und Zeitstempeln geführt. Entkoppelte Geräte bleiben sichtbar, ihre Schlüssel sind aber für künftige Events gesperrt. Historische Signaturen bleiben nachvollziehbar. |
| 10 | Bedingt | Eine replizierbare, signierte Enrollment-/Revocation-Kette kann andere Geräte informieren. Sie darf nicht automatisch neuen Trust erzeugen. Jeder Client prüft die eigene Marmot-Mitgliedschaft und Gerätefreigabe weiterhin eigenständig. |
| 11 | Ja, mit One-time-Pairing | QR enthält nur eine kurzlebige Pairing-URI mit zufälligem Handshake-Commitment, Protokollversion und Relay-Hints. Kein `nsec`, Session-Token, Dokumentschlüssel oder dauerhaftes Freigabe-Token. Ablauf 2–5 Minuten, Single-use, MFA auf beiden Geräten und Fingerabdruckvergleich. |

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
     CausalApproved → SyncApproved → Revoked`.
   - Kein Übergang erzeugt automatisch den nächsten. Kritische Übergänge
     benötigen sichtbare Bestätigung und gegebenenfalls MFA.

3. **Signierte Verträge statt Namen**
   - Gruppen werden über persistierte Group-ID, Zweck, Protokollfamilie,
     Owner-Fingerprint und erwartete Mitglieder identifiziert.
   - Geräteversion und Kompatibilität werden als Capability-Manifest signiert.
   - Enrollment, Initialexport, Dokumentfreigabe und Widerruf sind getrennte
     Eventtypen mit eigener Freigaberegel.

4. **Initialer Datenstand**
   - Erst Manifest mit Anzahl, Datenarten, Größen und Hashes.
   - Danach nach MFA eine explizite Freigabe „auch vor Kopplung vorhandene
     Daten übertragen“.
   - Erst anschließend Snapshot-Objekte, dann Delta-Events.

5. **Dokumente**
   - Für neu erstellte Dokumente kann der Transport standardmäßig aktiv sein.
   - Bestehende Dokumente werden nicht implizit nachgereicht.
   - Per Zielgerät Opt-out, maximale Größe und optionaler Ablauf.

6. **Entkopplung**
   - Widerruf wird atomar gegen Marmot-Mitgliedschaft, lokale Causal-Approval
     und Dokumentfreigabe ausgeführt.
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
3. Marmot-Mitgliedschaft, Causal-Approval und Dokumentfreigabe in einer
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
Datenarten, Anzahl, Gesamtgröße, Dokumentanzahl, Root-Hashes und
Quell-`device_epoch`. Das empfangende Gerät zeigt daraus eine Vorschau und
benötigt für „Daten vor Kopplung übertragen“ eine eigene MFA-Bestätigung.
Anschließend werden Snapshot-Objekte in nummerierten, idempotenten Blöcken
gesendet; erst nach erfolgreicher Prüfsumme startet der normale Delta-Sync.

**Usability:** Zwei klare Auswahlmöglichkeiten:

- „Nur neue Änderungen ab jetzt“
- „Bestehenden Stand vollständig übernehmen“

Die zweite Wahl zeigt Anzahl und Größe, nicht einzelne Geheimnisse. Bei einer
Unterbrechung kann der Import fortgesetzt werden, ohne bereits empfangene
Objekte erneut anzuwenden.

**Sicherheit:** Der Snapshot ist kein impliziter Bestandteil der
Marmot-Historie. Ein kompromittiertes oder irrtümlich ausgewähltes Gerät kann
nicht allein durch Kopplung zum Vollzugriff kommen. Struktur- und Objekt-Hashes
verhindern, dass ein Zwischenstand als vollständig markiert wird.

### 4. Dokumenttransport standardmäßig aktiv, pro Gerät abwählbar

**Vorschlag:** Für **neu erstellte synthetische Dokumente** ist der Transport
standardmäßig aktiviert, sobald der Sync freigegeben wurde. Historische
Dokumente bleiben davon zunächst unberührt und benötigen dieselbe
Snapshot-Bestätigung wie Punkt 3. Jedes Gerät besitzt eine explizite
Dokumentpolicy: `documents_to: enabled/disabled`, optional ein MiB-Limit und
optional ein Ablaufdatum.

**Usability:** Nach Aktivieren des Syncs ist kein weiterer Schalter für normale
neue Dokumente nötig. In der Geräteliste kann „Dokumente an dieses Gerät“
abgewählt werden. Ein übergroßes oder abgewähltes Dokument bleibt lokal und
erscheint mit verständlicher Ursache als ausstehend beziehungsweise nicht
freigegeben.

**Sicherheit:** Der per-Device-Schalter wird als signierte, replizierte
Freigabe behandelt. Er wird beim Versand und Empfang geprüft. Dokumentkeys
bleiben pro Objekt frisch; vorhandene Dokumente werden nicht nachträglich an
ein neu gekoppeltes Gerät gestreut.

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
Selbstfreigabe. Nur eine signierte Delegationskette mit zulässigem
`device_admin`-Scope darf weitere Geräte anmelden. Der Administrator kann
festlegen, ob genau ein Root-Gerät oder mehrere autorisierte Geräte
Enrollment-Rechte besitzen.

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
2. QR oder kurzlebigen Code am zweiten Gerät verwenden
3. Gerätefingerabdruck, Version und Kompatibilitätsstatus vergleichen
4. „Freigeben“ mit aktueller MFA-Bestätigung
5. Datenumfang wählen:
   - nur neue Daten
   - bestehender Stand vollständig
6. Dokumenttransport bleibt für neue Dokumente aktiv; Zielgeräte können
   einzeln abgewählt werden
7. Beide Geräte zeigen den abgeschlossenen Kopplungsstatus und den nächsten
   Sync-Bereitschaftscheck

Diese Oberfläche enthält keine sichtbaren Langzeit-Token. Komplexität wird
über Protokollzustände, klare Statusanzeigen und gezielte Bestätigungsschritte
unter dem sichtbaren Ablauf verborgen, nicht durch unsichtbare Dauerfreigaben.

## Vorschlag für gestufte Umsetzung

| Stufe | Inhalt | Sicherheits-/Usability-Ziel |
|---|---|---|
| A | `session_expired`-Cleanup, gruppen-ID-basierte Auswahl, Initialexport mit MFA | Sofortige Schäden und Unterbrechungen beheben |
| B | Pairing-Transkript, gerätespezifische Delegationen, atomarer Widerruf | Geteilten `nsec` aus der normalen Kopplung entfernen |
| C | Full-State-Manifest, per-Device-Dokumentpolicy, Zielgeräte für Nachrichten | Datenumfang bewusst steuern |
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
