# Sprint 03 – Security & Identity

**Status: Sprint 03A/03B teilweise implementiert, nicht abgenommen.**
Technische Designs, Vertragsabgleich, Plattformnachweise und Governance-
Reviews sind für die verbleibenden Sicherheitsfunktionen erforderlich. Der
Windows-Testbuild bleibt ein synthetischer First-Slice-Test, kein Nachweis
des vollständigen Sprint 03.

Die verbindlichen Produktanforderungen und technischen Arbeitspakete
stehen in der [Sprint-03-Identity-Spezifikation](../../../specifications/security/identity-authentication-sprint03.md).
Sie erweitert ausschließlich lokale Identity und Authentifizierung innerhalb
des First-Offline-Slice. Keine Cloud, externen Identity Provider, Microsoft-
oder Google-Konten; vollständiger Offline-Betrieb bleibt erforderlich.
Ausschließlich synthetische Daten. Same-User-Isolation und Schutz vor einem
vollständig kompromittierten Prozess desselben Betriebssystem-Benutzers
werden nicht zugesichert.

## Entschiedener Produktscope

Dieselbe interne LifeLedger User-ID wird mit genau einer aktiven Login-Methode
verwendet:

| Login-Methode | Zwingende Faktoren |
| --- | --- |
| LifeLedger Benutzer | LifeLedger Benutzername, Passwort und TOTP |
| Windows Benutzer | Aktueller Windows Benutzer, Windows Hello (PIN, Biometrie oder unterstützter Passkey) und TOTP |

Windows-Anmeldung oder Hello allein reichen nicht. TOTP ist bei beiden
Methoden verpflichtend. Registrierung oder Wechsel der Methode erzeugt keine
neue Identität, Datenbank oder Gesundheitsdaten. Unterstützt werden beide
Wechselrichtungen. Der Wechsel erfordert Re-Authentifizierung mit der
aktuellen Methode, Registrierung der neuen Methode, Session-Ende und
automatische Abmeldung; der nächste Login akzeptiert ausschließlich die neue
Methode. Die neue Methode wird vor Aktivierung getestet und atomar gespeichert;
bei Registrierungs-, Test- oder Speicherfehler bleibt die alte Methode aktiv.
Die alte Methode wird nach erfolgreichem Commit widerrufen und die Session
beendet. Es findet keine Gesundheitsdaten- oder Produktversionsmigration
statt. Das LifeLedger-Passwort hat mindestens 14 Unicode-Codepoints nach
Unicode-NFC-Normalisierung; Eingaben werden nicht getrimmt. Client und API
müssen identisch validieren. Für inkompatible synthetische Altinstallationen
werden keine Migrationen gebaut; Testdaten können explizit verworfen und neu
initialisiert werden, aber niemals stillschweigend.

Recovery ist in zwei getrennte Systeme aufgeteilt:

- **Authentication Recovery:** Recovery-Codes bei Verlust des TOTP-Geräts;
  kein vollständiges Abschalten der Faktoren und kein Zugang ohne
  Eigentumsnachweis. Zehn Codes werden einmalig nutzbar erzeugt und gehasht
  gespeichert; sie sind widerrufbar, rotierbar und auditierbar.
- **Data Recovery:** Backup-Passphrase und zusätzliches Backup Recovery
  Secret können Backups entschlüsseln. Das Recovery Secret ist kein
  Login-Verfahren und erstellt keine Session. Nach Entschlüsselung werden
  neue Credentials und TOTP registriert, danach erfolgt eine normale
  Anmeldung; Windows Hello kann anschließend registriert werden.

Windows-Unterstützung ist auf lokale Konten unter Windows 11 und Windows 10
22H2+ beschränkt. Microsoft Accounts, Entra ID, Active Directory, Domänen- und
Hybridkonten gehören nicht zum Sprint.

Ein einzelner DEK schützt alle geschützten Daten einschließlich Datenbank,
Dokumenten, Anhängen und Backups.
Vorgesehen sind Passwort-basierte Ableitung, Backup Recovery Secret sowie
TPM/Windows Hello, wenn verfügbar. Hardwareverlust darf die Daten nicht
unwiederbringlich machen. AES-256-GCM, Argon2id und verschlüsselte Backups
bleiben verpflichtend. Sprint 03 verlangt vollständige Verschlüsselung der
lokalen Datenbestände einschließlich Datenbank, WAL, SHM, temporärer Dateien,
Backups und Dokumentenspeicher. Eine etablierte SQLite-Verschlüsselung wie
SQLCipher darf evaluiert und bei nachgewiesener Vertragserfüllung eingesetzt
werden; sie belegt weder AES-256-GCM noch die Abdeckung sämtlicher Artefakte
automatisch.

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
- Beide Methodenwechsel mit Re-Authentifizierung und ausschließlicher
  Aktivierung des Zielverfahrens umsetzen.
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

- Gültige/ungültige LifeLedger- und Windows-Hello-Anmeldung; TOTP ist bei
  beiden zwingend.
- Recovery-Code bei verlorenem TOTP-Gerät und Data Recovery nach
  Neuinstallation/Gerätewechsel ohne ursprüngliches TPM.
- Beide Methodenwechsel, erneute Prüfung mit bisheriger Methode,
  unveränderte User-ID und Daten, abgewiesene alte Methode und
  Unterbrechungsszenario.
- Methodenwechsel ≤ 10 s auf dem Referenzsystem.
- Verschlüsselungsnachweis für lokale Datenbank und Backupdatei im Ruhezustand
  einschließlich der vereinbarten temporären Datenbankdateien.
- Offline-Betrieb, System-/App-Neustart, Session-Widerruf und Audit ohne
  Geheimnis- oder Gesundheitsdaten in Logs.
- Zehn gehashte einmalig nutzbare Recovery-Codes und Login bei isoliertem
  Audit-Ausfall samt Security-Event-Meldung; keine Umgehung von Replay-Schutz
  oder Faktoren.
- Cold Start ≤ 5 s, Login ≤ 2 s, Methodenwechsel ≤ 10 s und Backup-Restore
  ≤ 30 s mit synthetischem Standarddatensatz/Standard-Backup. Referenzsystem:
  Windows 10 22H2+ oder Windows 11, 16 GB RAM, 4 CPU-Kerne, SSD. Genaue
  Messgrenzen, Interaktionen und Wiederholbarkeit sind im Testprotokoll
  festzuhalten; Verschlüsselung und Argon2id dürfen nicht abgeschwächt werden.
- Keine Behauptung von Same-User-Isolation.

## Start und verbleibende technische Arbeit

1. Sprint-03-Produktscope ist entschieden; technische Umsetzungsdetails sind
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

## Aktueller Teststand und offene Punkte

Der geplante Windows-Artefaktbuild prüft und verpackt die vorhandene lokale
Owner-/Passwort-/TOTP-Journey; das Artefakt ist nur für synthetische Daten
geeignet. Ein erfolgreicher Installer-Smoke-Test ist kein Nachweis der
vollständigen Offline-Journey oder der nachstehenden Anforderungen.

- **Nicht umgesetzt:** Login-Username, Windows-Kontobindung, Windows Hello und
  Passkeys; Windows-API-Auswahl, lokale Konten und Offline-Verfügbarkeit auf
  Windows 10 22H2/11 müssen nachgewiesen werden.
- **Nicht umgesetzt:** zehn Recovery-Codes, Backup Recovery Secret und
  geräteunabhängiger Recovery-Flow. Eigentumsnachweis, Code-Hashing, sichere
  Anzeige und Registrierung neuer Faktoren bedürfen eines technischen Designs.
- **Nicht umgesetzt:** einzelner vollständig geschützter DEK mit
  Passwort-/Recovery-/Hello-Wrappern sowie beide atomaren Methodenwechsel;
  native Registrierung, Rollback, Revoke und Session-Invalidierung sind zu
  entwerfen und unter Unterbrechung zu testen.
- **Nicht umgesetzt:** vollständige Verschlüsselung der Datenbank samt
  WAL/SHM/Journalen, temporären Dateien und Backup-Keymodell. Auswahl und
  Lizenz eines SQLite-Providers, AES-256-GCM-Vertragserfüllung und Umgang mit
  allen persistenten Artefakten sind nachzuweisen. Der aktuelle Slice
  verschlüsselt Payloads und Backup, aber nicht die gesamte SQLite-Datei.
- **Nicht umgesetzt:** Authentifizierung bei isoliertem Audit-Speicherfehler
  mit unabhängig sichtbarem Security Event. Fällt auch dieser Meldeweg aus,
  kann keine erfolgreiche Ereignisspeicherung garantiert werden; Faktor-
  und Replay-Schutz bleiben verpflichtend.
- **Noch offen:** Versionsmarker für Identity, Crypto und Backupformat;
  Wiederherstellung und Offline-Journey auf realen Windows-Testgeräten;
  Performance-Messungen und Maintainer-Security-Review.
- **Kompatibilität:** synthetische Accounts oder Backups mit kürzeren
  Zugangsdaten können nach dem Update nicht mehr genutzt werden. Es gibt
  keinen automatischen Reset oder Migrationspfad; nur ausdrücklich bestätigte
  synthetische Bestände dürfen verworfen werden.

## Entscheidungsgrundlage: SQLite-Verschlüsselung

Stand 02.12.2026; dies ist eine Dokumentations- und Quellenprüfung, kein
Integrationstest oder Sicherheitsnachweis. Der Security Contract fordert
AES-256-GCM für die Datenbank; kein Algorithmuswechsel ist freigegeben.

| Kandidat | Eigenschaften | Bewertung für Sprint 03 |
| --- | --- | --- |
| [SQLite Encryption Extension (SEE)](https://sqlite.org/see/doc/release/www/readme.wiki) | Dokumentiert AES-256-GCM über Windows BCrypt und Verschlüsselung von DB-Seiten und Rollback-Journal/WAL. Quellcode ist proprietär; laut [Preisliste](https://sqlite.org/purchase/see) kostet eine dauerhafte Lizenz derzeit einmalig 2.000 USD, Support separat. | **Vielversprechender Kandidat für die GCM-Vorgabe**, aber kostenpflichtig und bisher nicht integriert. Lizenz und Verteilbarkeit, Python-/PyInstaller-Bindung, Windows-Versionen, Dateiartefakte, Backup/Restore und Performance sind vor Verwendung nachzuweisen. Die Dokumentation nennt unverschlüsselte TEMP-Tabellen; Temp-Dateien müssen verhindert oder separat geschützt werden. SHM und sichtbare Header-Bytes sind separat zu prüfen. |
| [SQLCipher](https://www.zetetic.net/sqlcipher/design/) | Hersteller dokumentiert für die beschriebene Implementierung AES-256-CBC mit HMAC-SHA512 pro Seite. | **Nicht ohne Vertragsänderung als AES-256-GCM für Datenbankseiten geeignet.** CBC mit HMAC ist ein anderes authentifiziertes Design; die Anwendung von GCM auf Backups oder Payloads ändert den Seitenalgorithmus nicht. |
| [SQLite3 Multiple Ciphers](https://github.com/utelle/SQLite3MultipleCiphers) | MIT-lizenziert; das verifizierte Release v2.7.1 bietet Windows-Binaries. Die aktuelle [GCM-Schemadokumentation](https://utelle.github.io/SQLite3MultipleCiphers/docs/ciphers/cipher_aes256gcm/) nennt AES-256-GCM-SIV und XAES-256-GCM, nicht gewöhnliches AES-256-GCM. | Keine stillschweigende Gleichsetzung mit der bestehenden Vorgabe. Die genannten Varianten und ihre Verfügbarkeit im konkret gewählten Release müssten unabhängig geprüft und gegebenenfalls ausdrücklich freigegeben werden. Header, SHM, Temp und Windows-Bindung sind ebenfalls nachzuweisen. |

**Empfehlung:** Zuerst eine technisch und lizenzrechtlich zulässige SEE-
Evaluierung für Windows prüfen, ohne eine Lizenz zu kaufen oder den Anbieter
auszuwählen. AES-256-GCM, Nonce-/Tag-Verhalten und Argon2id-Key-Hierarchie
müssen am konkret eingebundenen Build überprüft werden. Die SQLite-
[WAL-Dokumentation](https://sqlite.org/wal.html) beschreibt SHM als
speicherabgebildeten WAL-Index; sie belegt keine Verschlüsselung des SHM.
Deshalb sind SHM-Vermeidung oder ein vertragskonformer Schutz und Tests auf
Datenträger erforderlich. TEMP-Verhalten, Crash-/Restore-Pfade und Ausnahmen
dürfen nicht durch einen Test nur der Hauptdatei ersetzt werden.

Für eine verbindliche Anbieterentscheidung fehlen noch technische Ergebnisse
und gegebenenfalls die Zustimmung zum kostenpflichtigen Lizenzmodell.
Ein Algorithmuskompromiss ist nicht notwendig, solange ein passender
GCM-Kandidat praktikabel nachgewiesen werden kann; eine Zustimmung zu einer
anderen Chiffre wird nicht vorweggenommen. Eine neue Datenbank mit extern
zugänglichen Schlüsselhüllen muss außerdem die Henne-Ei-Abhängigkeit lösen:
Die aktuelle Owner-Zeile und TOTP-Daten liegen in der Datenbank, deren DEK vor
dem Lesen erst wiederhergestellt werden muss.

## Backup-Hinweis

Die aktuelle GUI warnt beim Erstellen und beim Wiederherstellen vor dem
gemeinsamen Besitz von Backup und Backup-Passphrase und empfiehlt getrennte
Offline-Aufbewahrung. Das noch nicht implementierte Backup Recovery Secret
muss bei seiner Einführung denselben Hinweis erhalten, einschließlich der
Möglichkeit, nach Wiederherstellung neue Credentials zu registrieren. Die
heutige Anzeige behauptet diese noch nicht verfügbare Funktion nicht.
