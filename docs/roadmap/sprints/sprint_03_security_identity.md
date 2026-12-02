# Sprint 03 – Security & Identity

**Status: Produktscope vom Projekteigentümer am 02.12.2026 entschieden;
technische Umsetzung gesperrt, bis Spezifikation, Vertragsabgleich und
Security-Review abgeschlossen sind.** Es wird kein Code im Rahmen dieser
Planungsänderung umgesetzt.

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
Methode. Es findet keine Gesundheitsdaten- oder Produktversionsmigration
statt.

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
bleiben verpflichtend.

## Umsetzungsschnitt

### Sprint 03A – Identity & Recovery Foundation

- Vorhandene lokale Identität, Passwort/TOTP, Sessions, Audit, Consent und
  Capabilities anhand bestehender Verträge verifizieren; Lücken nur innerhalb
  freigegebener Verträge korrigieren.
- Interne User-ID und plattformunabhängige Identity-/Credential-Bindung
  festlegen; LifeLedger-Username und authentifizierbare Credentials ergänzen,
  falls nach Contract-Review erforderlich.
- Recovery-Codes und Backup Recovery Secret als getrennte, offlinefähige
  Abläufe spezifizieren und nach Freigabe umsetzen.
- DEK-Wrapping und at-rest Verschlüsselungsgrenze so spezifizieren, dass
  Recovery unabhängig vom verlorenen Gerät funktioniert.

### Sprint 03B – Windows-Anmeldung

- Windows-Benutzeridentität und Windows Hello mit verpflichtendem TOTP
  integrieren.
- Beide Methodenwechsel mit Re-Authentifizierung und ausschließlicher
  Aktivierung des Zielverfahrens umsetzen.
- Windows-Versionen, unterstützte Konto-/Hello-Typen und Gerätewechsel anhand
  der vorab freigegebenen Spezifikation testen.

03B ist Teil des entschiedenen Sprint-03-Produktscopes, keine optionale
Vision. Seine konkrete Windows-API und unterstützte Plattformmatrix sind noch
nicht festgelegt. Kein Arbeitspaket darf eine Authentifizierungsmethode
einführen, bevor die offenen Spezifikationspunkte entschieden und reviewed
sind.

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
- Gemessene Login-/Setup-Latenz, Datenbank-Overhead und Backup-/Restore-Zeit
  gegen vorab festgelegte Budgets auf unterstützter Hardware.
- Keine Behauptung von Same-User-Isolation.

## Vor Implementierung verpflichtend

1. Offene Entscheidungen aus Abschnitt 8 der
   [Identity-Spezifikation](../../../specifications/security/identity-authentication-sprint03.md)
   schließen: Username-Modell, Windows-Faktorprüfung, DEK- und
   Datenbankverschlüsselung, beide Recovery-Protokolle, Backup-Beziehung,
   atomarer Methodenwechsel, Passwortgrenze sowie Bedrohungsmodell und Review.
2. Security-, Backup/Restore-, API- und Slice-Verträge konsistent aktualisieren;
   RFC-/ADR- und Sicherheitsreview gemäß Governance durchführen.
3. Implementierungs-, Test- und Migrationsplan für Authentifizierungs-
   Credentials und DEK-Wrapper freigeben. Gesundheitsdaten- und
   Produktversionsmigration sind explizit nicht Teil des Sprints.
4. Unterstützte Windows-Umgebung, Testgeräte und geforderte Nachweisartefakte
   festlegen. Offene Sprint-05-Laufzeit-/IPC-Gates bleiben separate Befunde.

Diese Planungsfreigabe ist weder eine Produktionsfreigabe noch eine Freigabe
für echte Gesundheitsdaten.
