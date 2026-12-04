# Sprint 03 – Security & Identity

**Status: Sprint 03A/03B teilweise implementiert und nicht abgenommen;
Fortsetzung nach bedingtem Abschluss von Sprint 02.5 möglich.**
Technische Designs, Vertragsabgleich, Plattformnachweise und Governance-
Reviews sind für die verbleibenden Sicherheitsfunktionen erforderlich. Der
Windows-Testbuild bleibt ein synthetischer First-Slice-Test, kein Nachweis
des vollständigen Sprint 03. Die neue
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
DEK → Session. Der Windows-Wrapper kann dazu einen separaten
Schlüsselverschlüsselungsschlüssel schützen; erst dieser öffnet nach TOTP den
DEK. Diese Zielabläufe sind noch nicht vollständig implementiert.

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
   `backup_format_version` als Zukunftsgrundlage vorbereiten.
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

Windows-Testclient 0.1.2 verpackt die vorhandene lokale Owner-/Passwort-/
TOTP-Journey und ist nur für synthetische Daten geeignet. Der Owner meldete
den Test als erfolgreich, ohne Einzelresultate und Hardwaredaten zu
übermitteln. Das ist kein Nachweis der nachstehenden Anforderungen.

- **Nicht umgesetzt:** Login-Username, Windows-Kontobindung, Windows Hello und
  Passkeys; Windows-API-Auswahl, lokale Konten und Offline-Verfügbarkeit auf
  Windows 10 22H2/11 müssen nachgewiesen werden.
- **Nicht umgesetzt:** zehn Recovery-Codes, Backup Recovery Secret und
  geräteunabhängiger Recovery-Flow. Eigentumsnachweis, Code-Hashing, sichere
  Anzeige und Registrierung neuer Faktoren bedürfen eines technischen Designs.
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
- **Windows-Wrapper als interner Baustein vorbereitet:** Die Backend-Funktionen
  `protect_windows_key` und `open_windows_key` schützen einen vorhandenen
  256-Bit-DEK mit benutzerbezogener Windows-DPAPI. Die IDs des Owners und des
  Credentials werden als Kontext gebunden. DPAPI ist weder ein Hello-Nachweis
  noch eine Zusicherung von TPM-Schutz; im Kontext desselben angemeldeten
  Windows-Benutzers kann der Wrapper unabhängig von Hello geöffnet werden.
  Es gibt noch keine Registrierung, Speicherung, API, GUI oder Session-
  Anbindung für diesen Baustein. Windows-Integrationstests erfordern einen
  tatsächlichen Windows-Lauf.
- **Identity Store vorbereitet, noch nicht integriert:** Ein separater
  DPAPI-geschützter Baustein speichert den TOTP-Seed und Replay-Stand
  unabhängig vom Gesundheitsdaten-DEK und aktualisiert den Replay-Stand vor
  erfolgreicher Rückgabe atomar unter Dateisperre. Ein zweistufiger
  Windows-Wrapper schützt einen separaten Schlüssel, der den DEK öffnet.
  Keine dieser Funktionen stellt bereits eine Anmeldung oder Session bereit.
  Setup, Wiederherstellung, Methodenregistrierung und alle anderen
  TOTP-Verwendungen müssen auf denselben Zustand umgestellt werden; dabei
  dürfen Backup-Wiederherstellung oder Dateiaustausch keine verbrauchten
  Codes wieder aktivieren. Der Schutz von DPAPI gegen Änderungen ist kein
  allgemeiner kryptografischer Rollback-Schutz.
- **Hello-Challenge-Prüfung vorbereitet, nicht integriert:** Ein interner
  Baustein bindet einmalige, zeitlich begrenzte Challenges an User-ID,
  Credential, Zweck, öffentlichen RSA-Schlüssel und Signaturalgorithmus.
  Auch ein ungültiger Prüfversuch verbraucht die Challenge. Es gibt noch
  keine native Registrierung, keine Windows-API-Anbindung und keinen
  Login-Endpunkt. Welches Signaturformat der tatsächliche Hello-Provider auf
  den unterstützten Windows-Versionen liefert, muss dort geprüft werden.
- **Interner Login-Ablauf vorbereitet:** Hello-Challenge, lokaler Wrapper,
  TOTP-Prüfung und DEK-Öffnung sind miteinander verbunden. Ein automatisierter
  Test verwendet einen simulierten Hello-Schlüssel und lokalen Schutz, öffnet
  damit die echte SQLCipher-Datenbank, erstellt eine Session, liest dieselben
  synthetischen Daten und meldet sich ab. Das ist kein Windows-Hello-
  Hardwaretest und noch keine über GUI oder API nutzbare Funktion. Native
  Registrierung, lokales Windows-Konto, Session-Integration und Abstimmung
  mit dem vorhandenen TOTP-Replay-Zustand fehlen weiterhin.
- **Nicht umgesetzt:** einzelner vollständig geschützter DEK mit
  Passwort-/Recovery-/Hello-Wrappern sowie das atomare Hinzufügen beider
  Methoden; native Registrierung, Rollback, Wrapper-Verwaltung und
  Session-Invalidierung sind zu entwerfen und unter Unterbrechung zu testen.
  Nach neuer Entscheidung ist ein geeigneter lokal geschützter Wrapper auch
  ohne kryptografische Hello-Bindung zulässig. Hello und TOTP sind aber
  unabhängig davon vor einer Session verbindlich zu prüfen. Eine Hello-
  Signatur allein öffnet keinen DEK; ein UI-Prompt vor DPAPI macht den
  Wrapper nicht kryptografisch Hello-gebunden. Windows-Benutzerbindung,
  Schutz des Wrappers, Challenge-/Replay-Schutz und Recovery müssen für den
  gewählten Provider nachgewiesen werden. Ein interaktiver Test auf den
  Zielgeräten bleibt nötig; fehlende PRF-Unterstützung ist für sich genommen
  kein Ausschlussgrund.
- **Login-Reihenfolge:** Der bestehende Login nutzt weiterhin TOTP-Schlüssel
  und Replay-Stand in der mit dem DEK verschlüsselten Datenbank. Der separate
  Identity Store muss erst in beide Login-Flows integriert werden; eine
  erfolgreiche Schlüsselöffnung darf keine Sitzung erzeugen.
- **Teilweise umgesetzt:** SQLCipher 4.17.0 verschlüsselt die lokale
  Datenbank; Windows-Build und Paketierung wurden in CI geprüft. Separate
  Dokument-Blobs und Backup v3 verwenden AES-256-GCM. Der vollständige
  Nachweis aller persistenten und OS-Artefakte sowie das Recovery-/Hello-
  Schlüsselmodell bleiben offen.
- **Teilweise umgesetzt:** Bei einem isolierten Datenbankfehler beim Auditieren
  von TOTP-Erstbestätigung oder Passwort-/TOTP-Anmeldung wird nur der
  Audit-Eintrag zurückgerollt. Ein Login ist nur nach erfolgreichem Commit
  des Replay-Schutzes möglich. Die API liefert eine Sicherheitswarnung, der
  Desktop zeigt sie an und die Anwendung versucht ein geheimnisfreies
  Security Event über das Anwendungsprotokoll auszugeben. Die dauerhafte
  Speicherung dieses alternativen Meldewegs ist nicht garantiert; bei dessen
  Ausfall behauptet die GUI keine Speicherung. Windows-Hello-, Recovery- und
  Methodenregistrierungspfade existieren noch nicht und können hierdurch nicht als
  abgedeckt gelten.
- **Noch offen:** Versionsmarker für Identity, Crypto und Backupformat;
  detailliertes Windows-Testprotokoll und Hardwaredaten; Performance-Messungen
  und Maintainer-Security-Review.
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

**Nächster Schritt:** Sprint 03 auf der freigegebenen SQLCipher-Architektur
fortsetzen und die offenen Gates aus Sprint 02.5 nachholen. SQLite WAL nutzt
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
