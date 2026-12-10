# Sprint 03 – Security & Identity

**Status (09.12.2026): für den lokalen, ausschließlich mit synthetischen
Daten getesteten Identity-/MFA-/Backup-Umfang bedingt abgeschlossen.** Der
Projekteigentümer bestätigte die MFA-2FA/3FA-Journey, Passkey/TOTP-Sicherung
und Wiederherstellung sowie Credential-Management auf Windows 11 Hardware.
API, UI, Identity Store, Windows-Wrapper und nativer CNG-Challenge-Pfad sind
verbunden. Der aktuelle Windows-CI-Run
[48374820501](https://github.com/northpower25/LifeLedger/actions/runs/48374820501)
baute am Commit `aee3e673c781ea992006f8e838dc0cd3089ee524` den Sidecar und
Installer und bestand Backend-, Frontend-, TLS-, MSI-Start/Shutdown- und
SQLCipher-Smoke-Tests. Das zugehörige unsignierte Artefakt ist
[`LifeLedger-windows-internal-test`](https://github.com/northpower25/LifeLedger/actions/runs/48374820501/artifacts/16323252963).
Es ist ausschließlich für synthetische Daten bestimmt. Dieser Abschluss ist
keine Produktions-, Beta- oder Security-Review-Freigabe. Recovery-Codes,
separates Backup Recovery Secret, Multi-Device/Sync/NOSTR, formale
Versions-/Migrationsmarker, vollständige Performance- und Storage-Gates sowie
Maintainer-/unabhängiger Security Review bleiben offen. Die
[Sprint-02.5-Architekturgrundlage](sprint_02_5_client_owned_encrypted_storage.md)
ist freigegeben; die dort dokumentierten offenen Gates gelten weiterhin für
die betroffenen Arbeiten und Releases.

Die verbindlichen Produktanforderungen und technischen Arbeitspakete
stehen in der [Sprint-03-Identity-Spezifikation](../../../specifications/security/identity-authentication-sprint03.md).
Sie erweitert ausschließlich lokale Identity und Authentifizierung innerhalb
des First-Offline-Slice. Keine Cloud, externen Identity Provider, Microsoft-
oder Google-Konten; vollständiger Offline-Betrieb bleibt erforderlich.
Ausschließlich synthetische Daten. Same-User-Isolation und Schutz vor einem
vollständig kompromittierten Prozess desselben Betriebssystem-Benutzers
werden nicht zugesichert.

## Entschiedener Produktscope

Bei der Ersteinrichtung wird eine Login-Methode gewählt. Anschließend können
weitere Methoden für dieselbe interne LifeLedger User-ID hinzugefügt werden;
mehrere registrierte Methoden bleiben gleichzeitig aktiv. Diese Klarstellung
ersetzt die frühere Beschränkung auf eine einzige Methode.

| Login-Methode | Zwingende Faktoren |
| --- | --- |
| LifeLedger Benutzer | LifeLedger Benutzername, Passwort und TOTP |
| Windows Benutzer | Aktueller lokaler Windows Benutzer, Windows Hello (PIN, Biometrie oder unterstützter Passkey) und TOTP |

Der Windows-Login allein reicht nicht; Windows Hello und TOTP müssen
erfolgreich geprüft werden. TOTP ist für beide Anmeldeverfahren
verpflichtend; dies ersetzt die frühere optionale Windows-TOTP-Vorgabe. Beim
Hinzufügen einer Methode ist eine Re-Authentifizierung erforderlich; die neue
Methode wird vor Aktivierung getestet und atomar gespeichert. Bereits aktive
Methoden bleiben bei Erfolg und bei Fehlern aktiv. Registrierung erzeugt
keine neue Identität, Datenbank oder Gesundheitsdaten. Es findet keine
Gesundheitsdaten- oder Produktversionsmigration statt. Das LifeLedger-Passwort
hat mindestens 14 Unicode-Codepoints nach
Unicode-NFC-Normalisierung; Eingaben werden nicht getrimmt. Client und API
müssen identisch validieren. Für inkompatible synthetische Altinstallationen
werden keine Migrationen gebaut; Testdaten können explizit verworfen und neu
initialisiert werden, aber niemals stillschweigend.

Der Identity Service speichert TOTP-Seeds, Recovery-Codes und Authenticator-
Metadaten in einem getrennten lokalen Identity Store, geschützt etwa durch
DPAPI oder TPM. Die TOTP-Prüfung benötigt keinen Zugriff auf die
Gesundheitsdatenbank. Die Zielreihenfolge ist LifeLedger-Passwort → TOTP →
DEK → Session beziehungsweise Windows Hello → Windows-Wrapper → TOTP →
DEK → Session. Der Windows-Wrapper schützt einen separaten zufälligen
Schlüsselverschlüsselungsschlüssel; erst dieser öffnet nach erfolgreichem
Hello-Nachweis und TOTP den DEK. Der Windows-Testclient implementiert diese
beiden Login-Abläufe. Der Identity Store enthält noch keine Recovery-Codes oder
vollständige Credential-Verwaltung.

Recovery ist in zwei getrennte Systeme aufgeteilt:

- **Authentication Recovery:** Recovery-Codes bei Verlust des TOTP-Geräts;
  kein vollständiges Abschalten der Faktoren und kein Zugang ohne
  Eigentumsnachweis. Zehn Codes werden einmalig nutzbar erzeugt und gehasht
  gespeichert; sie sind widerrufbar, rotierbar und auditierbar.
- **Data Recovery:** Backup-Passphrase und zusätzliches Backup Recovery
  Secret können Backups entschlüsseln. Das Recovery Secret ist kein
  Login-Verfahren und erstellt keine Session. Nach Entschlüsselung werden
  neue Credentials und TOTP registriert, danach erfolgt eine normale Anmeldung.

Windows-Unterstützung ist auf lokale Konten unter Windows 11 und Windows 10
22H2+ beschränkt. Microsoft Accounts, Entra ID, Active Directory, Domänen- und
Hybridkonten gehören nicht zum Sprint.

Ein unabhängig von der Anmeldemethode erzeugter DEK schützt alle geschützten
Daten einschließlich Datenbank, Dokumenten, Anhängen und Backups. Windows
Hello erzeugt den DEK nicht und ist für dessen Wiederherstellung nicht nötig.
Vorgesehen sind Passwort-basierte Ableitung, Backup Recovery Secret sowie
ein zusätzlicher lokaler Wrapper für die Windows-Methode. WebAuthn-PRF darf
verwendet werden, ist aber keine Voraussetzung; alternativ ist ein geeigneter
lokal geschützter Wrapper, beispielsweise TPM-basiert, zulässig. Der Schutz
des konkreten Verfahrens muss nachgewiesen und korrekt bezeichnet werden.
Hardwareverlust darf die Daten nicht
unwiederbringlich machen. Datenobjekte und Backupobjekte müssen AES-256-GCM
verwenden. SQLite bleibt die lokale Referenzdatenbank; ein etabliertes
Verschlüsselungsverfahren mit kryptografischem Integritätsschutz ist für die
Datenbank zulässig. SQLCipher 4.17.0 Community Edition ist in Sprint 02.5 als
Referenzengine freigegeben; SQLite SEE wird nicht beschafft. Datenbank, WAL,
Journal, SHM und temporäre Dateien müssen gegen unbefugten Zugriff geschützt
oder nachweislich frei von sensiblen Inhalten sein. Die Produktintegration
ist umgesetzt. Vollständige Windows-Artefakt- und Sicherheitsnachweise bleiben
offen; Sprint 03 setzt die freigegebene Architektur ohne erneute
Grundsatzdiskussion voraus.

Audit-Ausfälle allein dürfen eine ansonsten erfolgreiche Authentifizierung
nicht blockieren. Der Ausfall muss als Security Event über einen unabhängigen
Meldepfad sichtbar werden. Faktorprüfung, Replay-Schutz und Autorisierung
bleiben verpflichtend; die atomare Auditierung von Gesundheitsdatenänderungen
wird dadurch nicht aufgehoben.

## Umsetzungsschnitt

### Sprint 03A – Identity & Recovery Foundation

- **Teilweise umgesetzt:** API und Client validieren LifeLedger-Passwörter
  nach NFC-Normalisierung ohne Trimmen mit 14 bis 256 Unicode-Codepoints;
  die API verwendet das normalisierte Passwort auch für Hash und
  Schlüsselableitung. Für Backup-Passphrasen gelten nun ebenfalls mindestens
  14 Zeichen; sie werden nicht automatisch normalisiert. OpenAPI und
  Regressionstests sind aktualisiert.
- Vorhandene lokale Identität, Passwort/TOTP, Sessions, Audit, Consent und
  Capabilities anhand bestehender Verträge verifizieren; Lücken nur innerhalb
  freigegebener Verträge korrigieren.
- Interne User-ID stabil halten und plattformunabhängige
  Identity-/Credential-Bindung um einen Login-Username erweitern; eindeutige
  Username-Semantik und APIs in der Implementierungsspezifikation definieren.
- Recovery-Codes und Backup Recovery Secret als getrennte, offlinefähige
  Abläufe umsetzen; beide Data-Recovery-Credentials müssen Backups
  entschlüsseln können.
- DEK-Wrapping und vollständige at-rest Verschlüsselung so spezifizieren, dass
  Recovery unabhängig vom verlorenen Gerät funktioniert.

### Sprint 03B – Windows-Anmeldung

- Windows-Benutzeridentität und Windows Hello mit verpflichtendem TOTP
  integrieren.
- Beide Methoden beim Setup auswählbar machen und das spätere Hinzufügen der
  jeweils anderen Methode mit Re-Authentifizierung umsetzen, ohne bestehende
  Methoden zu widerrufen.
- Windows 11 und Windows 10 ab 22H2 unterstützen. Windows Hello per PIN,
  Fingerabdruck oder Gesichtserkennung sowie Passkeys über native Windows-
  Hello-Provider vorsehen; Gerätewechsel und Offline-Betrieb nachweisen.

03B ist Teil des entschiedenen Sprint-03-Produktscopes, keine optionale
Vision. Konkrete Windows-APIs und deren Offline-Verfügbarkeit sind vor der
entsprechenden Umsetzung zu prüfen.

## Abnahme

Die [Spezifikation](../../../specifications/security/identity-authentication-sprint03.md)
enthält die vollständigen positiven und negativen Szenarien. Sprint-Abnahme
erfordert mindestens:

- Gültige/ungültige LifeLedger- und Windows-Hello-Anmeldung; TOTP ist für
  beide Methoden verpflichtend.
- Recovery-Code bei verlorenem TOTP-Gerät und Data Recovery nach
  Neuinstallation/Gerätewechsel ohne ursprüngliches TPM.
- Beide Setup-Varianten und beide Richtungen des Hinzufügens, erneute Prüfung
  mit bisheriger Methode, unveränderte User-ID und Daten, erfolgreiche
  Anmeldung über beide Methoden und Unterbrechungsszenario.
- Hinzufügen einer Methode ≤ 10 s auf dem Referenzsystem.
- Verschlüsselungs- und Integritätsnachweis für lokale Datenbank und
  Nebenartefakte gemäß der in Sprint 02.5 freigegebenen Engine; Daten- und
  Backupobjekte bleiben AES-256-GCM-verschlüsselt.
- Offline-Betrieb, System-/App-Neustart, Session-Widerruf und Audit ohne
  Geheimnis- oder Gesundheitsdaten in Logs.
- Zehn gehashte einmalig nutzbare Recovery-Codes und Login bei isoliertem
  Audit-Ausfall samt Security-Event-Meldung; keine Umgehung von Replay-Schutz
  oder Faktoren.
- Cold Start ≤ 5 s, Login ≤ 2 s, Hinzufügen einer Methode ≤ 10 s und Backup-Restore
  ≤ 30 s mit synthetischem Standarddatensatz/Standard-Backup. Referenzsystem:
  Windows 10 22H2+ oder Windows 11, 16 GB RAM, 4 CPU-Kerne, SSD. Genaue
  Messgrenzen, Interaktionen und Wiederholbarkeit sind im Testprotokoll
  festzuhalten; Verschlüsselung und Argon2id dürfen nicht abgeschwächt werden.
- Keine Behauptung von Same-User-Isolation.

## Start und verbleibende technische Arbeit

1. Sprint-03-Produktscope ist entschieden; [Sprint 02.5](sprint_02_5_client_owned_encrypted_storage.md)
   ist auf Owner-Wunsch unter Vorbehalt abgeschlossen. Seine offenen Gates
   bleiben für die betroffenen Arbeiten und Releases verbindlich. Die
   übrigen technischen Umsetzungsdetails sind
   in Abschnitt 8 der
   [Identity-Spezifikation](../../../specifications/security/identity-authentication-sprint03.md)
   als Engineering-Arbeit dokumentiert. Sie blockieren keine
   Produktentscheidung, müssen aber vor den jeweils betroffenen
   sicherheitskritischen Implementierungen entworfen und getestet sein.
2. Security-, Backup/Restore-, API- und Slice-Verträge konsistent halten;
   RFC-/ADR- und Security-Review gemäß Repository-Governance durchführen.
   Security-sensitive Änderungen benötigen Maintainer-Security-Review.
   Unabhängiger Security-Review ist vor Beta, Public Release oder echten Daten
   erforderlich.
3. Keine synthetischen Testdatenmigrationen und keine produktiven
   Migrationspfade entwickeln. Inkompatible synthetische Bestände können
   ausdrücklich verworfen werden; Löschung erfolgt nie stillschweigend.
   `schema_version`, `identity_version`, `crypto_version` und
   `backup_format_version` als Zukunftsgrundlage vorbereiten. Im aktuellen
   Stand werden sie für neue Datenbanken, Bootstrap-Dateien, Identity-State
   und Backup-Snapshots geschrieben und bei unbekannten Werten strikt
   abgelehnt; ältere synthetische Zustände ohne Marker bleiben nur in exakt
   ihrem bisher validierten Format lesbar.
4. Performanceziele mit dem genannten Referenzsystem und Datensatz messen und
   Belege dokumentieren. Offene Sprint-05-Laufzeit-/IPC-Gates bleiben separate
   Befunde.

Diese Planungsfreigabe ist weder eine Produktionsfreigabe noch eine Freigabe
für echte Gesundheitsdaten.

## Eingrenzung der Testclient-Abnahme

Für den nächsten Windows-Testclient genügt die End-to-End-Journey:
Windows Hello registrieren, Hello und TOTP prüfen, den Windows-Wrapper und
anschließend denselben DEK öffnen, eine Session erzeugen, bestehende
geschützte Daten verwenden und sich wieder abmelden. Vollständige Recovery-
Workflows, Multi-Device, Zero-Knowledge-Sync, NOSTR, erweiterte
Geräteverwaltung und vollständige Credential-Migration bleiben spätere
Arbeitspakete; diese Eingrenzung ist keine vollständige Sprint-Abnahme.

## Aktueller Teststand und offene Punkte

Der lokale Identity-Umfang ist auf Windows 11 hardwareseitig bestätigt. Das
Owner-Setup unterstützt LifeLedger-Passwort und Windows-first. Passkey-only,
TOTP-only, Passkey-ODER-TOTP und Passkey-UND-TOTP sind auswählbar. Die
Oberfläche unterstützt das Hinzufügen, Wiederverbinden, Sichern, Löschen und
Wiederherstellen der Faktoren. Das Windows-Actions-Artefakt ist gebaut; der
CI-Smoke-Test installierte und startete die MSI erfolgreich. Am 09.12.2026
meldete der Projekteigentümer die erfolgreiche Prüfung der 2FA/3FA-Journey
einschließlich TOTP-/Passkey-Sicherung und Wiederherstellung auf Windows 11.
Einzelne Hardwaremodell-, Provider-, Zeit- und Wiederholungsmetadaten sind
noch nachzutragen, falls diese als formaler Security-Evidence dienen sollen.

- **Implementiert und auf Windows 11 gemeldet:** Der native Host legt einen RSA-
  Schlüssel im Microsoft Passport Key Storage Provider an und signiert
  einmalige serverseitige Challenges. Der Backend-Prüfer bindet die Signatur
  an Owner, Credential und Zweck. Windows verlangt dabei die hohe
  Bestätigungsschutzstufe; dass das konfigurierte Windows-Gerät tatsächlich
  eine PIN- oder Biometrie-Bestätigung anzeigt und die Signatur anschließend
  korrekt liefert, wurde in der manuellen Windows-11-Abnahme des
  Projekteigentümers erfolgreich geprüft. Formale Protokolldetails für
  Geräte-/Provider-Metadaten bleiben nachzutragen.
- **Implementiert, Hardware-Schutzgrenze beachten:** Ein DPAPI-geschützter
  Schlüssel schützt den GCM-Wrapper für denselben unabhängigen DEK. Die
  erfolgreiche CNG-Hello-Challenge ist vor dessen Öffnung erforderlich; TOTP
  wird vor DEK-Öffnung und Session geprüft. DPAPI allein ist kein Hello-
  Nachweis und wird nicht als solcher bezeichnet. Schutz gegen vollständig
  kompromittierte Prozesse desselben Windows-Benutzers ist nicht zugesichert.
- **Implementiert:** TOTP-Seed und Replay-Stand liegen im separaten, DPAPI-
  geschützten Identity Store. Owner-Erstbestätigung legt ihn vor der ersten
  Session an; Passwort- und Windows-Login verbrauchen TOTP-Codes dort
  gemeinsam, unabhängig von der Gesundheitsdatenbank. Bei bereits bestehenden
  synthetischen Konten ohne diesen Store bleibt für den Passwort-Login ein
  Legacy-Fallback auf den Datenbank-Replay-Stand erhalten.
- **Implementiert:** Registrierungs-Challenge, Hello-Signatur, TOTP-Prüfung,
  Windows-Wrapper, DEK-Integritätsprüfung und Session-Ausgabe sind über API
  und Desktop-Oberfläche verbunden. Ein automatisierter End-to-End-Test
  simuliert den nativen Hello-Schlüssel und DPAPI-Schutz, legt eine echte
  SQLCipher-Datenbank an, liest geschützte Patientendaten und prüft Logout
  sowie TOTP-Replay über beide Login-Wege. Das ist kein Ersatz für Windows-
  Hello-Hardware- oder Installer-Test.
- **Implementiert:** Bestehende Passkey- und TOTP-Credentials können im
  Hinzufügen-Dialog wieder verbunden werden. Bei Passkeys wird ein
  DEK-/Owner-gebundener öffentlicher Wiederherstellungsschlüssel angezeigt;
  die Wiederherstellung erzeugt keine Assertion ohne den weiterhin beim
  Provider vorhandenen privaten Passkey. Bestehende Passkeys können ihren
  Wiederherstellungsschlüssel nach frischer 2FA/3FA-Bestätigung anzeigen.
  TOTP-Wiederherstellung nutzt das zuvor angezeigte vorhandene Geheimnis.
- **Implementiert:** Das Löschen des initialen Passkeys/TOTP zerstört den
  Identity Store nicht; Windows- und Passwortanmeldung verwenden die
  ausgewählte verbleibende Credential-ID. Nach Hinzufügen oder Wiederherstellen
  wird der Status sofort aktualisiert. Die Neuanlage kann außerdem einen
  vorhandenen TOTP-Schlüssel oder portablen Passkey-Recovery-Key übernehmen.
- **Implementiert:** Bereits im Erst-Setup kann zwischen LifeLedger-Passwort
  und Windows-Benutzer gewählt werden. Anschließend bleiben beide Methoden
  für denselben Owner hinzufügbar. Windows-first erzeugt ein lokales
  Recovery-Secret für den DEK-Wrapper und fordert die Windows-Hello-
  Registrierung nach MFA-Bestätigung ausdrücklich an.
- **Windows-Installer bereitgestellt:** Der erfolgreiche Windows-CI-Lauf
  [48374820501](https://github.com/northpower25/LifeLedger/actions/runs/48374820501)
  baute den nativen Host, Sidecar, MSI/NSIS-Installer und bestand Backend,
  Desktop, Sidecar-TLS, MSI-Start/Shutdown und große-DB-Smoke-Tests. Das
  unsignierte
  [`LifeLedger-windows-internal-test`](https://github.com/northpower25/LifeLedger/actions/runs/48374820501/artifacts/16323252963)
  gehört zu Commit `aee3e673c781ea992006f8e838dc0cd3089ee524`. Es ist
  ausschließlich für synthetische Daten bestimmt.
- **Nicht Bestandteil dieser Testclient-Abnahme:** zehn Recovery-Codes,
  Backup Recovery Secret, geräteunabhängiger Recovery-Flow, vollständige
  Credential-Migration, mehrere Windows-Geräte, Zero-Knowledge-Sync, NOSTR
  und erweiterte Geräteverwaltung. Diese Arbeiten bleiben im vollständigen
  Sprint-03-Scope offen, blockieren aber nicht die hier abgegrenzte Journey.
- **Recovery-Format vorbereitet, nicht nutzbar in der GUI:** Die interne
  Streaming-Backup-Bibliothek kann ein experimentelles Version-4-Backup mit
  unabhängigem Passphrase- und Recovery-Secret-Wrapper lesen und schreiben.
  Der Recovery-Wrapper benötigt ein 256-Bit-Secret; beide Wrapper sind durch
  das AES-GCM-Tag des vollständigen Backups authentifiziert. Version 3 kann
  weiterhin mit Passphrase gelesen werden. Der produktive Backup-Endpunkt
  erstellt weiterhin Version 3. Es fehlen insbesondere sichere profilweite
  Secret-Erzeugung, Anzeige, Rotation, API-/GUI-Anbindung und Recovery mit
  Registrierung neuer Zugangsdaten. Das Format ist deshalb noch keine
  vollständige Recovery-Funktion; vor Freigabe müssen Format, Schlüssel-
  Rotation und Crash-Verhalten sicherheitsgeprüft werden. Der geprüfte
  interne Backup-Lesepfad akzeptiert nun auch das Recovery Secret und prüft
  dabei ebenso Datenbankintegrität und Dokumentvollständigkeit; der
  Recovery-Endpunkt und die GUI nutzen dies noch nicht.
- **Aus Sprint 03 ausgegliedert / nachgelagert:** zehn Recovery-Codes,
  separates Backup Recovery Secret, produktive Credential-/Format-Migration,
  Multi-Device, Zero-Knowledge-Sync und NOSTR. Der lokale Sprint wird dadurch
  funktional abgeschlossen, ohne diese späteren Produktpfade als umgesetzt
  oder automatisch freigegeben auszuweisen.
- **Teilweise umgesetzt:** SQLCipher 4.17.0 verschlüsselt die lokale
  Datenbank; Windows-Build und Paketierung wurden in CI geprüft. Separate
  Dokument-Blobs und Backup v3 verwenden AES-256-GCM. Der vollständige
  Nachweis aller persistenten und OS-Artefakte sowie das Recovery-/Hello-
  Schlüsselmodell bleiben offen.
- **Teilweise umgesetzt:** Bei einem isolierten Datenbankfehler beim Auditieren
  von TOTP-Erstbestätigung oder Passwort-/TOTP-Anmeldung wird nur der
  Audit-Eintrag zurückgerollt. Ein Login ist nur nach erfolgreichem Commit
  des Replay-Schutzes möglich. Die Windows-Testclient-Anmeldung verwendet
  dieselbe Sicherheitswarnung und denselben geheimnisfreien Anwendungslog-
  Fallback. Dessen dauerhafte Speicherung ist nicht garantiert; bei dessen
  Ausfall behauptet die GUI keine Speicherung. Recovery und vollständige
  Credential-Wechsel sind hiervon nicht abgedeckt.
- **Implementiert:** `schema_version=2`, `identity_version=3`,
  `crypto_version=1` und `backup_format_version=3` sind explizit in Client-
  Zustand, Bootstrap und Backup-Metadaten vorhanden; unbekannte Werte werden
  abgelehnt. Die spätere Migration bleibt bewusst getrennt und ohne
  produktiven Migrationspfad.
- **Noch offen / keine Sprint-03-Freigabe:** die vollständige produktive
  Versions-/Migrationsstrategie und Rollout-Verfahren;
  formales Hardwareprotokoll mit exakten Gerätemetadaten; Performance-Messungen;
  vollständige WAL/SHM/Temp-/OS-Artefakt-, Crash- und Power-Loss-Nachweise;
  Maintainer-Security-Review und unabhängiger Security-Review. Diese Punkte
  bleiben harte Gates vor Beta, öffentlichem Release oder echten Daten.
- **Kompatibilität:** synthetische Accounts oder Backups mit kürzeren
  Zugangsdaten können nach dem Update nicht mehr genutzt werden. Es gibt
  keinen automatischen Reset oder Migrationspfad; nur ausdrücklich bestätigte
  synthetische Bestände dürfen verworfen werden.

## Neue Architekturentscheidung: Datenbank- und Objektverschlüsselung

Stand 03.12.2026. Die frühere Sprint-03-Annahme, AES-256-GCM sei auch für
SQLite-Seiten zwingend, ist durch die neue Owner-Entscheidung ersetzt. Für
Daten- und Backupobjekte bleibt AES-256-GCM verbindlich. SQLite darf mit einem
etablierten Verschlüsselungsverfahren mit Integritätsschutz geschützt werden.
Der Projekteigentümer hat am 03.12.2026 SQLCipher 4.17.0 Community Edition
ausgewählt. Die Integration und der Windows-Testclient sind umgesetzt; die
offenen technischen und Sicherheitsnachweise sind keine Releasefreigabe.

| Kandidat | Eigenschaften | Bewertung für Sprint 03 |
| --- | --- | --- |
| [SQLCipher 4.17.0](https://github.com/sqlcipher/sqlcipher/releases/tag/v4.17.0) | Community-Edition, BSD-style; AES-256-CBC mit HMAC-SHA512 pro Seite. | **Als Sprint-02.5-Referenz freigegeben am 03.12.2026.** Produktintegration und Bootstrap sind umgesetzt; Windows-CI mit Installer und >4-GiB-Test bestand, der Owner meldet den Windows-Test erfolgreich. Vollständige Artefakt-, Crash-, Lizenz- und Performance-Nachweise bleiben offen. |
| [SQLite3 Multiple Ciphers](https://github.com/utelle/SQLite3MultipleCiphers) | MIT-lizenziert. Die aktuelle Projektdokumentation beschreibt AES-256-GCM-SIV und XAES-256-GCM; der Quellbaum von v2.7.1 enthält diese Cipher-Implementierung nicht. | Nicht ausgewählt. Ein konkretes Release und Cipher wären vor einer erneuten Bewertung zu prüfen. Die APSW-Bindung erfordert größere Änderungen; Header-/Nebenartefakte bleiben nachzuweisen. |
| [SQLite Encryption Extension (SEE)](https://sqlite.org/see/doc/release/www/readme.wiki) | Dokumentiert eine AES-256-GCM-Variante unter Windows; proprietäre, kostenpflichtige Erweiterung. | **Nicht beschaffen.** Die neue Regel nimmt den Kaufdruck weg; SEE kann erst bei einer späteren ausdrücklichen Kaufentscheidung wieder betrachtet werden. |

**Nächster Schritt:** Den lokalen Sprint-03-Funktionsumfang ausliefern;
parallel verbleibende Sprint-02.5-/Release-Gates nachholen. SQLite WAL nutzt
eine SHM-Datei als WAL-Index; dies ist kein Beleg für Inhaltsverschlüsselung.
TEMP-Verhalten, Crash-/Restore-Pfade und persistente OS-Artefakte bleiben
gesondert zu untersuchen. Die SEE-Beschaffung ist nicht freigegeben.

## Backup-Hinweis

Die aktuelle GUI warnt beim Erstellen und beim Wiederherstellen vor dem
gemeinsamen Besitz von Backup und Backup-Passphrase und empfiehlt getrennte
Offline-Aufbewahrung. Das noch nicht implementierte Backup Recovery Secret
muss bei seiner Einführung denselben Hinweis erhalten, einschließlich der
Möglichkeit, nach Wiederherstellung neue Credentials zu registrieren. Die
heutige Anzeige behauptet diese noch nicht verfügbare Funktion nicht.
