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
