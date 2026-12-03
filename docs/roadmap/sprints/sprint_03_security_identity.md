# Sprint 03 – Security & Identity

**Status: Sprint 03A/03B teilweise implementiert, nicht abgenommen und bis
Sprint 02.5 pausiert.**
Technische Designs, Vertragsabgleich, Plattformnachweise und Governance-
Reviews sind für die verbleibenden Sicherheitsfunktionen erforderlich. Der
Windows-Testbuild bleibt ein synthetischer First-Slice-Test, kein Nachweis
des vollständigen Sprint 03. Die neue
[Sprint-02.5-Architekturgrundlage](sprint_02_5_client_owned_encrypted_storage.md)
muss vor den von ihr abhängigen Sprint-03-Implementierungen abgenommen werden.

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
unwiederbringlich machen. Datenobjekte und Backupobjekte müssen AES-256-GCM
verwenden. SQLite bleibt die lokale Referenzdatenbank; ein etabliertes
Verschlüsselungsverfahren mit kryptografischem Integritätsschutz ist für die
Datenbank zulässig. SQLite SEE wird nicht beschafft; Open-Source-Lösungen,
einschließlich SQLCipher, werden zuerst im vorgeschalteten Sprint 02.5
bewertet. Datenbank, WAL, Journal, SHM und temporäre Dateien müssen gegen
unbefugten Zugriff geschützt oder nachweislich frei von sensiblen Inhalten
sein. Auswahl und Schutz sämtlicher Artefakte werden in Sprint 02.5
nachgewiesen; Sprint 03 darf diese Architektur nicht vorwegnehmen.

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
- Verschlüsselungs- und Integritätsnachweis für lokale Datenbank und
  Nebenartefakte gemäß der in Sprint 02.5 freigegebenen Engine; Daten- und
  Backupobjekte bleiben AES-256-GCM-verschlüsselt.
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

1. Sprint-03-Produktscope ist entschieden; vor Implementierung der
   datenbank-, DEK-, Recovery- und Objekt-Speicherpfade muss
   [Sprint 02.5](sprint_02_5_client_owned_encrypted_storage.md) abgenommen
   sein. Die übrigen technischen Umsetzungsdetails sind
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
  WAL/SHM/Journalen und temporären Dateien sowie das Backup-Keymodell.
  Sprint 02.5 muss einen Open-Source-Provider auswählen oder die Blockade
  belegen und den Umgang mit allen persistenten Artefakten spezifizieren.
  AES-256-GCM bleibt für Daten- und Backupobjekte Pflicht; der aktuelle Slice
  verschlüsselt Payloads und Backups, aber nicht die gesamte SQLite-Datei.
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

## Neue Architekturentscheidung: Datenbank- und Objektverschlüsselung

Stand 03.12.2026. Die frühere Sprint-03-Annahme, AES-256-GCM sei auch für
SQLite-Seiten zwingend, ist durch die neue Owner-Entscheidung ersetzt. Für
Daten- und Backupobjekte bleibt AES-256-GCM verbindlich. SQLite darf mit einem
etablierten Verschlüsselungsverfahren mit Integritätsschutz geschützt werden.
Die folgende Kandidatenbewertung ist eine Recherche, keine Auswahl oder
Integration.

| Kandidat | Eigenschaften | Bewertung für Sprint 03 |
| --- | --- | --- |
| [SQLCipher](https://www.zetetic.net/sqlcipher/design/) | Hersteller dokumentiert für die beschriebene Implementierung AES-256-CBC mit HMAC-SHA512 pro Seite. Open-Source-Community-Edition verfügbar. | **Kandidat unter der aktualisierten Datenbankregel**, weil Verschlüsselung und Integritätsprüfung getrennt von AES-GCM für Datenobjekte betrachtet werden dürfen. Build-/Lizenzbedingungen, Algorithmusparameter, Schlüsselbereitstellung und Schutz von WAL/SHM/Temp müssen im gewählten Release überprüft werden. Nicht ausgewählt. |
| [SQLite3 Multiple Ciphers](https://github.com/utelle/SQLite3MultipleCiphers) | MIT-lizenziert; die frühere Recherche fand im Release v2.7.1 keine gewöhnliche AES-GCM-Cipher-Implementierung. Die aktuelle [GCM-Schemadokumentation](https://utelle.github.io/SQLite3MultipleCiphers/docs/ciphers/cipher_aes256gcm/) nennt AES-256-GCM-SIV und XAES-256-GCM. | Kann als Open-Source-Datenbankoption geprüft werden; die konkrete Cipher, Integritätseigenschaften, Release-Verfügbarkeit, Header-/SHM-/Temp-Behandlung und Windows-Bindung sind zu verifizieren. |
| [SQLite Encryption Extension (SEE)](https://sqlite.org/see/doc/release/www/readme.wiki) | Dokumentiert eine AES-256-GCM-Variante unter Windows; proprietäre, kostenpflichtige Erweiterung. | **Nicht beschaffen.** Die neue Regel nimmt den Kaufdruck weg; SEE kann erst bei einer späteren ausdrücklichen Kaufentscheidung wieder betrachtet werden. |

**Nächster Schritt:** Sprint 02.5 vergleicht praktikable Open-Source-Engines
und testet Integrität, Schlüssel-Bootstrap, Nebenartefakte und Windows-
Packaging. SQLite WAL nutzt eine SHM-Datei als WAL-Index; dasselbe gilt nicht
als Beleg für Inhaltsverschlüsselung. TEMP-Verhalten, Crash-/Restore-Pfade
und alle persistenten Artefakte sind separat zu untersuchen. Ohne erfolgreiche
Engine- und Integrationsnachweise beginnt die datenbankabhängige Umsetzung in
Sprint 03 nicht. Die SEE-Beschaffung ist ausdrücklich nicht freigegeben.

## Backup-Hinweis

Die aktuelle GUI warnt beim Erstellen und beim Wiederherstellen vor dem
gemeinsamen Besitz von Backup und Backup-Passphrase und empfiehlt getrennte
Offline-Aufbewahrung. Das noch nicht implementierte Backup Recovery Secret
muss bei seiner Einführung denselben Hinweis erhalten, einschließlich der
Möglichkeit, nach Wiederherstellung neue Credentials zu registrieren. Die
heutige Anzeige behauptet diese noch nicht verfügbare Funktion nicht.
