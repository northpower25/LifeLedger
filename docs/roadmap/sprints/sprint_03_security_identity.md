# Sprint 03 – Security & Identity

**Status: Produktscope vom Projekteigentümer am 02.12.2026 entschieden;
Sprint 03A kann mit Vorbereitung und vertragskonformer Arbeit beginnen.**
Technische Entwürfe und Vertragsabgleich erfolgen vor der jeweils betroffenen
Implementierung; Governance-Reviews bleiben erforderlich. Im Rahmen dieser
Planungsänderung wird kein Code umgesetzt.

Die verbindlichen Produktanforderungen und offenen technischen Entscheidungen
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
Methode. Registrierung und Speicherung erfolgen atomar: Scheitert eines
davon, bleibt die alte Methode aktiv. Es findet keine Gesundheitsdaten- oder
Produktversionsmigration statt. Das LifeLedger-Passwort hat mindestens
14 Zeichen; die Backup-Passphrase ist separat zu betrachten.

Recovery ist in zwei getrennte Systeme aufgeteilt:

- **Authentication Recovery:** Recovery-Codes bei Verlust des TOTP-Geräts;
  kein vollständiges Abschalten der Faktoren und kein Zugang ohne
  Eigentumsnachweis.
- **Data Recovery:** Backup Recovery Secret für verschlüsselte Daten nach
  Geräteverlust oder Neuinstallation; unabhängig von Authentication Recovery
  und TPM/Windows Hello.

Der DEK schützt Datenbank, Dokumente, Anhänge und lokale Datenbestände.
Vorgesehen sind Passwort-basierte Ableitung, Backup Recovery Secret sowie
TPM/Windows Hello, wenn verfügbar. Hardwareverlust darf die Daten nicht
unwiederbringlich machen. AES-256-GCM, Argon2id und verschlüsselte Backups
bleiben verpflichtend. Sprint 03 verlangt vollständige Verschlüsselung der
lokalen Datenbestände einschließlich Datenbank, WAL, SHM, temporärer Dateien,
Backups und Dokumentenspeicher.

## Umsetzungsschnitt

### Sprint 03A – Identity & Recovery Foundation

- **Umgesetzt in diesem Arbeitsstand:** LifeLedger-Passwortminimum von 14
  Zeichen wird in API und Client validiert; Backup-Passphrase bleibt separat
  bei der bestehenden Slice-Grenze von 12 Zeichen. OpenAPI und Regressionstests
  sind aktualisiert.
- Vorhandene lokale Identität, Passwort/TOTP, Sessions, Audit, Consent und
  Capabilities anhand bestehender Verträge verifizieren; Lücken nur innerhalb
  freigegebener Verträge korrigieren.
- Interne User-ID und plattformunabhängige Identity-/Credential-Bindung
  festlegen; LifeLedger-Username und authentifizierbare Credentials ergänzen,
  falls nach Contract-Review erforderlich.
- Recovery-Codes und Backup Recovery Secret als getrennte, offlinefähige
  Abläufe spezifizieren und nach Freigabe umsetzen.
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
Vision. Konkrete Windows-APIs und deren Offline-Verfügbarkeit auf der
festgelegten Plattformmatrix sind vor der entsprechenden Umsetzung zu prüfen.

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
- Verschlüsselungsnachweis für lokale Datenbank und Backupdatei im Ruhezustand
  einschließlich der vereinbarten temporären Datenbankdateien.
- Offline-Betrieb, System-/App-Neustart, Session-Widerruf und Audit ohne
  Geheimnis- oder Gesundheitsdaten in Logs.
- Cold Start ≤ 5 s, Login ≤ 2 s und Backup-Restore ≤ 30 s bei synthetischem
  Testdatensatz. Testhardware, Datensatz, Messgrenzen und menschliche Eingabe
  müssen vor der Abnahme festgelegt und dokumentiert werden.
- Keine Behauptung von Same-User-Isolation.

## Start und verbleibende technische Arbeit

1. Vorbereitung und Arbeiten innerhalb bestehender Verträge können beginnen.
   Die technischen Punkte aus Abschnitt 8 der
   [Identity-Spezifikation](../../../specifications/security/identity-authentication-sprint03.md)
   sind vor der jeweiligen Funktion zu klären: Windows-Faktorprüfung, DEK-
   Wrapping, vollständige Datenbankverschlüsselung, Recovery-Protokolle,
   Backup-Beziehung und unterbrechungssicherer Methodenwechsel.
2. Security-, Backup/Restore-, API- und Slice-Verträge vor der jeweils
   betroffenen Implementierung konsistent aktualisieren; RFC-/ADR- und
   Security-Review gemäß Repository-Governance durchführen. Ist kein
   Spezialist benannt, übernehmen Repository-Maintainer das interimistische
   Review. Ein unabhängiger Security-Reviewer ist für synthetische Sprint-03-
   Arbeit nicht zusätzlich verlangt, bleibt aber vor Beta-, Public Release
   oder echten Daten erforderlich.
3. Implementierungs-, Test- und Migrationsplan für Authentifizierungs-
   Credentials und DEK-Wrapper freigeben. Gesundheitsdaten- und
   Produktversionsmigration sind explizit nicht Teil des Sprints.
4. Konkrete Testgeräte, Messmethode und Nachweisartefakte festlegen. Offene
   Sprint-05-Laufzeit-/IPC-Gates bleiben separate Befunde.

Diese Planungsfreigabe ist weder eine Produktionsfreigabe noch eine Freigabe
für echte Gesundheitsdaten.
