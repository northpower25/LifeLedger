# Windows-Testprotokoll: erster Offline-Slice

**Status: Sprint-01- und lokaler Sprint-03-Funktionsumfang bedingt
abgeschlossen; erweiterte Security-, Storage- und Release-Gates offen.**
Der Projekteigentümer meldete am 01.12.2026 die erfolgreiche Prüfung der
geforderten Funktionen mit ausschließlich synthetischen Daten. Der
Funktionsnachweis umfasst die sofortige Patientenauswahl, Dokumentimport,
Medikation, Timeline und Dokumentviewer ohne Neustart. Die unabhängigen
Windows-CI-Nachweise für Commit `e903ed8` sind in Run
[46666196135](https://github.com/northpower25/LifeLedger/actions/runs/46666196135)
und Artefakt
[15496918711](https://github.com/northpower25/LifeLedger/actions/artifacts/15496918711)
festgehalten. Der Build und der MSI-Installations-Smoke-Test waren
erfolgreich.

Die manuelle Funktionsmeldung ist eine Nutzerangabe und ersetzt keine
vollständige technische Sicherheits- oder Release-Abnahme. Windows-Version,
Testgerät und exakte manuelle Einzelmetadaten wurden nicht mitgeteilt.

Der aktuelle Sprint-03-Windows-Testclient ist als unsigniertes Actions-Artefakt
[`LifeLedger-windows-internal-test`](https://github.com/northpower25/LifeLedger/actions/runs/48374820501/artifacts/16323252963)
verfügbar; er wurde aus Commit
`aee3e673c781ea992006f8e838dc0cd3089ee524` gebaut. Windows-CI bestand
Installer-Build und MSI-Start/Shutdown-Smoke-Test.
Das Artefakt ist ausschließlich für synthetische Daten bestimmt. Der
Projekteigentümer meldete am 09.12.2026 zusätzlich eine erfolgreiche
Windows-11-Hardwareprüfung der 2FA/3FA-Journey einschließlich
TOTP-/Passkey-Sicherung und Wiederherstellung. Der aktuelle Nachweis-Build ist
Commit `aee3e673c781ea992006f8e838dc0cd3089ee524` aus Windows-CI-Run
[48374820501](https://github.com/northpower25/LifeLedger/actions/runs/48374820501)
mit Artefakt
[16323252963](https://github.com/northpower25/LifeLedger/actions/runs/48374820501/artifacts/16323252963).
Für einen formalen Security-Evidence-Eintrag fehlen weiterhin exaktes
Windows-Build, Gerätemodell, Provider und Wiederholungs-/Zeitprotokoll.

W12 sowie Prozessabbruch während Schreibvorgang und Backup,
anschließende Integritätsprüfung, Loopback-Bindung und Offline-Verfügbarkeit
der paketierten Abhängigkeiten wurden nicht nachgewiesen. Zu W11 und
W13–W17 liegen keine Einzelresultate vor; sie gelten nicht als bestanden.
Auch die Abhängigkeits- und Lizenzprüfung ist nicht als abgeschlossen belegt.
Diese Punkte blockieren die weitere synthetische Sprintarbeit nicht, bleiben
aber als offene Prüfungen bestehen und sind im weiteren Sprintverlauf oder
spätestens in der anschließenden Härtungsphase zu bearbeiten.

Bis zum ersten Durchlauf aller Sprints und der anschließenden Härtung werden
keine echten Gesundheitsdaten verwendet. Auch danach ist eine gesonderte
Freigabe erforderlich. Insbesondere werden Same-User-Isolation und
Produktionssicherheit nicht zugesichert.

Der historische CI-Lauf für Commit `56279b3` hat Sidecar, Desktop-EXE und
MSI/NSIS-Installer gebaut; Actions Run
[46139999458](https://github.com/northpower25/LifeLedger/actions/runs/46139999458),
Artefakt `LifeLedger-windows-internal-test`. Es ist nicht belegt, dass
dies das beim gemeldeten Referenzlauf verwendete Artefakt war. Der Build ist
unsigniert und keine Freigabe für echte Gesundheitsdaten.

## Vorbereitung und Build

1. Für Sprint-03-Plattformnachweise Windows 10 22H2+ oder Windows 11 x64 mit
   lokalem Windows-Konto (keine Microsoft-, Entra-, Active-Directory-,
   Domänen- oder Hybridkonten) verwenden. Für den bisherigen First-Slice-
   Funktionstest wird Windows 10/11 x64 verwendet. Möglichst saubere VM,
   WebView2 Runtime, Python 3.12,
   Node.js 22, Rust mit `x86_64-pc-windows-msvc` sowie Visual Studio C++ Build
   Tools installieren. Für Setup, Paketdownloads und Installer-Build ist
   Internetzugang erforderlich. Der eigentliche Offline-Test erfolgt erst
   nach Installation und Deaktivierung aller Netzwerkadapter.
2. Repository einschließlich des PR-Branches auschecken. In PowerShell im
   Repositoryverzeichnis ausführen:

   ```powershell
   git rev-parse HEAD
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -e "./backend[test]"
   python -m pytest backend/tests -q
   .\backend\scripts\build_windows_sidecar.ps1
   Push-Location frontend-desktop
   npm ci
   npm run tauri build
   Pop-Location
   ```

   Jeder Schritt muss erfolgreich enden; bei einem Fehler abbrechen und die
   Fehlermeldung im Formular notieren. Der Sidecar liegt unter
   `frontend-desktop/src-tauri/binaries/lifeledger-api/lifeledger-api.exe`
   mit den zugehörigen Laufzeitdateien im selben Verzeichnis,
   die Installer unter `frontend-desktop/src-tauri/target/release/bundle/`.
   Alternativ kann ein erfolgreiches Windows-Actions-Artefakt desselben
   Commits verwendet werden. Ein erfolgreicher Build ersetzt die folgenden
   interaktiven Tests nicht.
3. Einen erzeugten Installer installieren. Für einen isolierten Erststart eine
   neue Windows-Testbenutzerumgebung verwenden. Standard-Datenbank:
   `%LOCALAPPDATA%\LifeLedger\lifeledger.sqlite3`. Bestehende Datenbanken
   nicht ungefragt löschen oder überschreiben. Falls eine inkompatible
   Änderung eine Neuinitialisierung erfordert, darf ausschließlich ein als
   synthetisch bestätigter Testbestand nach ausdrücklicher Bestätigung
   verworfen werden. Das Restore ersetzt den aktuellen Datenbestand.
4. Lokal eine UTF-8-Textdatei `synthetisch.txt` mit dem Inhalt
   `SYNTHETISCHES TESTDOKUMENT 123` anlegen. Einen offlinefähigen
   TOTP-Authenticator bereithalten und die Windows-Uhr überprüfen. Passwörter
   und TOTP-Schlüssel niemals im Protokoll oder in Screenshots festhalten.
5. Netzwerkkonnektivität vorübergehend deaktivieren (alle Adapter, auch VPN).
   Sicherstellen, dass auch WLAN und Mobilfunk aus sind. Erst danach die
   installierte Anwendung starten. Die Tests W01–W10 offline durchführen.

## Tests

Ergebnis jeweils **bestanden**, **fehlgeschlagen** oder **nicht durchgeführt**
eintragen. Bei Abweichungen Schritte, Zeitpunkt und bereinigte Fehlermeldung
festhalten; keine Geheimnisse, Tokens oder personenbezogenen Daten teilen.

Dieses Protokoll dokumentiert den bestehenden First Offline Slice und ergänzt
W19-W21 für die begrenzte Sprint-03-Windows-Testclient-Abnahme. Die GUI weist
bei Backup-Erstellung und Wiederherstellung auf die getrennte sichere
Offline-Aufbewahrung der Backup-Passphrase hin. Ein entsprechender Hinweis
für das noch nicht implementierte Backup Recovery Secret ist bei dessen
Einführung zu ergänzen. W19-W21 belegen weder die vollständige Sprint-03-
Abnahme noch Recovery Codes, Backup Recovery Secret, Mehrgerätefähigkeit,
vollständige Credential-Migration oder vollständige DB/WAL/SHM-/Temp-
Dateiverschlüsselung. Dafür gelten die weiteren Akzeptanzszenarien der
[Sprint-03-Identity-Spezifikation](../../specifications/security/identity-authentication-sprint03.md).
Ein bestehender Restore-Test mit der alten Owner-Anmeldung ist kein Nachweis
des neuen Data-Recovery-Flows.

| ID | Durchführung | Erwartetes Ergebnis |
| --- | --- | --- |
| W01 Start | App starten; im Task-Manager den Prozess `lifeledger-api.exe` suchen. | UI mit Hinweis auf synthetische Daten erscheint; ein API-Prozess läuft. |
| W02 Owner | Owner mit Testnamen und Passwort (mindestens 14 Zeichen) anlegen; QR-Code im Authenticator scannen oder den angezeigten TOTP-Schlüssel manuell erfassen und aktuellen Code bestätigen. Auch Wiederaufnahme einer unterbrochenen Einrichtung prüfen. | Einrichtung erfolgreich, Patient-Bereich erscheint; QR-Code und manueller Schlüssel richten denselben TOTP-Zugang ein. Dieser bestehende First-Slice-Test belegt nicht die Sprint-03-Anforderung Unicode-NFC, kein Trimmen und 14 Unicode-Codepoints; dafür gilt die separate Sprint-03-Abnahme in der Identity-Spezifikation. |
| W03 Daten | Patient `Testperson Alpha` anlegen, auswählen, `synthetisch.txt` unter Titel `Testdokument 123` importieren, Medikation `Testmedikation 123` anlegen. | Timeline zeigt Patient, DocumentReference und MedicationStatement mit den Testbezeichnungen. |
| W04 Backup | Separate Test-Passphrase mit mindestens 14 Zeichen eingeben und verschlüsseltes Backup erstellen. Im Speicherdialog neuen Dateinamen wählen; danach erneut denselben Dateinamen wählen und den Dialog zusätzlich abbrechen. | Datei ist vorhanden und nicht leer; Speicherort wird bestätigt. Eine vorhandene Datei wird nicht überschrieben; bei Abbruch wird nichts gespeichert. W04 allein belegt nicht, dass kürzere Passphrasen abgelehnt werden. |
| W05 Veränderung | Nach dem Backup `Testperson Beta` anlegen. | Beide Testpersonen sind auswählbar. |
| W06 Negativ-Restore | Backup mit falscher Passphrase und anschließend mit falschem Owner-Passwort oder bereits verwendetem TOTP-Code wiederherstellen. | Fehlermeldung; beide Testpersonen bleiben erhalten. |
| W07 Restore | Korrekte Backup-Passphrase eingeben, Warnung prüfen, optional aktuelle Daten in eine neue Datei sichern. Ersetzen bestätigen und Owner-Passwort sowie frischen TOTP-Code eingeben; nach Restore erneut entsperren. | Erneute Anmeldung erforderlich; Alpha und dessen drei Timeline-Einträge vorhanden, Beta fehlt. |
| W08 Sperren | `Sperren` wählen und mit Passwort und frischem TOTP-Code wieder entsperren. | Geschützte Daten verschwinden und erscheinen erst nach erfolgreicher Anmeldung. |
| W09 Negativ-Anmeldung | Nach Sperren falsches Passwort bzw. falschen TOTP-Code verwenden; anschließend mit gültigen Daten anmelden. | Falsche Daten werden abgelehnt; gültige Anmeldung funktioniert mit einem noch nicht verwendeten TOTP-Code. |
| W10 Beenden/Neustart | App schließen; Prozessliste prüfen; neu starten und anmelden. | Sidecar endet ebenfalls; erneuter Start und persistierte Daten funktionieren offline. |
| W11 Mehrfachstart | Bei laufender App ein zweites Exemplar starten; Prozesse, Meldungen und Datenbestand beobachten. | Keine konkurrierenden Instanzen/Seiteneffekte; ansonsten als Fehler bzw. offene Sicherheitsgrenze dokumentieren. |
| W12 IPC-Basistest | Bei laufender App deren Sidecar-PID und lokalen TCP-Port ermitteln. Plain-HTTP-Anfrage ohne Geheimnis versuchen, danach eine HTTPS-Anfrage ohne IPC-Header senden. | HTTP wird nicht verwendet; HTTPS ohne Vertrauen zum ephemeren Zertifikat scheitert im TLS-Handshake. Selbst bei manuell akzeptiertem Zertifikat wird eine Anfrage ohne IPC-Header mit HTTP 403 abgewiesen. Kein Testbeweis für Same-User-Isolation. |
| W13 Dokumentgrenze | Unterstützte synthetische Textdatei über 10 MiB bzw. ungültige PDF-Datei importieren. | Import wird abgewiesen und kein neuer Timeline-Eintrag erzeugt. |
| W14 Wiederherstellung ohne Owner | In einem separaten, frischen Windows-Testprofil die App starten und auf dem Startbildschirm das Backup aus W04 mit falscher, danach richtiger Backup-Passphrase auswählen. Mit dem ursprünglichen Owner-Passwort und einem frischen TOTP-Code entsperren. | Falsche Passphrase wird abgewiesen; korrektes Backup wird wiederhergestellt und Alpha erscheint nach Entsperrung. Ein bereits vorhandener Owner wird nicht überschrieben. |
| W15 Anderer Owner | Im separaten Testprofil neuen Owner anlegen und Daten erfassen. Backup aus W04 wählen, Warnung prüfen, aktuelles Backup unter neuem Namen erstellen und mit aktuellem Owner-Passwort und frischem TOTP ersetzen. | Ursprüngliche Backup-Datei unverändert; nach Ersetzen Anmeldung mit ursprünglichem Owner und dessen TOTP möglich; separat gespeichertes Backup bleibt vorhanden. Abbruch verändert nichts. |
| W16 Backup-Verlauf | Bei neuem Owner Hinweis auf fehlendes Backup prüfen; Backup speichern, Sperren/Entsperren und App-Neustart durchführen. Ein weiteres Backup innerhalb derselben Minute mit demselben Namen versuchen; danach mit neuem Namen speichern. | Lokaler Name enthält Datum und Uhrzeit. Der Verlauf zeigt erfolgreiche Speicherungen mit Datum und Pfad auch nach Neustart; die vorhandene Datei wird nicht überschrieben und der fehlgeschlagene Versuch nicht erfasst. |
| W17 Erinnerung und Restore | In isolierter Testumgebung Systemzeit kontrolliert um mehr als 14 Tage vorstellen; TOTP-Uhr beachten. Danach ein älteres Backup wiederherstellen und Verlauf vergleichen. | Nach über 14 Tagen erscheint der Hinweis mit Tageszahl. Nach Restore entspricht der Verlauf dem Snapshot vor dem Speichern der wiederhergestellten Datei; spätere Einträge fehlen. Systemzeit anschließend zurückstellen. |
| W18 Sofortiger Import und Viewer | Nach Neuanlage eines Patienten ohne Neustart ein mehrseitiges synthetisches PDF und eine UTF-8-Textdatei importieren sowie Medikation erfassen. Beide Dokumente jeweils aus der Timeline öffnen; PDF-Seiten, Zoom und Scrollen prüfen. Optional synthetisches PNG prüfen. Patienten wechseln und zurückwechseln, anschließend PDF erneut öffnen. | Patient ist sofort ausgewählt; Dokumente und Medikation erscheinen ohne Neustart beim richtigen Patienten. Text ist lesbar; PDF ist mehrseitig lesbar, zoombar und scrollbar. Nach Patientenwechsel sind weiterhin nur dessen eigene Einträge sichtbar. |
| W19 Windows Hello registrieren | In der installierten Desktop-App einen lokalen Owner mit Passwort/TOTP einrichten oder entsperren. Im angemeldeten Zustand im Abschnitt „Windows Hello registrieren“ einen frischen TOTP-Code eingeben und Registrierung starten. Die angezeigte Windows-Hello-Bestätigung mit PIN oder Biometrie abschließen. | Registrierung wird bestätigt und die Anmeldeauswahl bietet anschließend Windows Hello an. Ein ungültiger/abgelaufener TOTP-Code oder abgebrochener Hello-Dialog aktiviert keine Methode. Der bei der Registrierung verbrauchte TOTP-Code wird nicht wiederverwendet. |
| W20 Windows Hello Login | App sperren und neu starten. „Windows Hello“ auswählen, den Windows-Hello-Dialog bestätigen und einen frischen TOTP-Code eingeben. Den zuvor angelegten synthetischen Patienten lesen, danach abmelden/sperren. | Session wird nur nach gültiger Hello-Signatur und TOTP erstellt; dieselben geschützten Daten sind verfügbar. Nach Logout sind die Daten nicht mehr zugänglich. Fehler bei Hello oder TOTP erstellen keine Session. |
| W21 LifeLedger Login nach Registrierung | Nach W20 erneut anmelden, diesmal „LifeLedger-Passwort“ auswählen und Passwort sowie einen frischen TOTP-Code verwenden. Prüfen, dass dieselbe Owner-ID und derselbe Patient angezeigt werden. Danach sperren. | Beide Methoden öffnen denselben Owner-Datenbestand; die Registrierung von Windows Hello hat das Passwortverfahren nicht entfernt. TOTP-Codes nicht wiederverwenden. |

Für W12 im separaten PowerShell-Fenster (nicht im Entwicklungsmodus starten;
`LIFELEDGER_DEV_MODE` darf nicht gesetzt sein):

```powershell
Get-Process lifeledger-api
Get-NetTCPConnection -State Listen -OwningProcess <PID>
try {
  Invoke-WebRequest "http://127.0.0.1:<Port>/api/v1/health" -UseBasicParsing
} catch {
  "Plain HTTP rejected: $($_.Exception.Message)"
}
```

PID und Port durch tatsächlich ermittelte Werte ersetzen. Eine HTTPS-Anfrage
mit Standard-Zertifikatsprüfung muss wegen des selbstsignierten, nicht
installierten Zertifikats ebenfalls scheitern. Die Tauri-Anwendung selbst
validiert mit ihrem angehefteten Zertifikat. W12 prüft nicht die Isolation
gegen einen Prozess desselben Windows-Benutzers. Scheitert W11 oder der
HTTPS-Start, bleibt das IPC-Gate offen. W12 ist derzeit nicht nachgewiesen
und später erneut durchzuführen. Erst nach allen Tests Netzwerkadapter wieder
aktivieren.

### W11: Mehrfachstart reproduzierbar prüfen

Nur ein isoliertes Testprofil mit synthetischen Daten und separat gesichertem
Test-Backup verwenden. App offline starten, Owner entsperren und einen
synthetischen Patienten anlegen. Ein zweites App-Exemplar über denselben
Installer-Eintrag starten. Meldungen und Fenster beobachten und in PowerShell
die Desktop- und Sidecar-Prozesse samt Elternprozess erfassen:

```powershell
Get-CimInstance Win32_Process |
  Where-Object { $_.Name -in @("lifeledger-desktop.exe", "lifeledger-api.exe") } |
  Select-Object Name, ProcessId, ParentProcessId
```

Wird der zweite Start zugelassen, in beiden Fenstern abwechselnd einen
synthetischen Patienten anlegen und Listen aktualisieren; danach jeweils ein
Fenster schließen, das andere erneut prüfen und schließlich neu starten.
Kontrollieren, ob alle erwarteten Daten vorhanden sind und keine unerwarteten
Fehler oder verwaisten Sidecars auftreten. Anzahl und Zuordnung der Prozesse,
Aktionen und Abweichungen protokollieren. Zwei Instanzen allein beweisen weder
einen Datenfehler noch Sicherheit: W11 verlangt keine konkurrierenden
Instanzen oder Seiteneffekte; bei Abweichung bleibt der Fall offen.
Dieser Funktionstest prüft keine Isolation gegen bösartige Prozesse desselben
Windows-Benutzers; dafür ist ein separates Bedrohungsmodell und
Sicherheitsreview erforderlich.

## Auszufüllendes Formular

```text
Tester/in (optional):                 Datum:
Commit-SHA / PR:
Windows-Version / Architektur:
VM oder Gerät / frisches Benutzerprofil:
Buildquelle (lokal / Actions) / Installer-Typ:
Python / Node / Rust:
Build Sidecar:      bestanden / fehlgeschlagen / nicht durchgeführt
Build Installer:    bestanden / fehlgeschlagen / nicht durchgeführt
Backend-Tests:      bestanden / fehlgeschlagen / nicht durchgeführt
Netzwerk für W01–W10 deaktiviert und geprüft: ja / nein

W01: bestanden       W02: bestanden       W03: bestanden
W04: bestanden       W05: bestanden       W06: bestanden
W07: bestanden       W08: bestanden       W09: bestanden
W10: bestanden       W11: nicht durchgeführt  W12: nicht durchgeführt
W13: nicht durchgeführt W14: nicht durchgeführt W15: nicht durchgeführt
W16: nicht durchgeführt W17: nicht durchgeführt
W18: bestanden (gemeldet)
W19: bestanden (gemeldet)  W20: bestanden (gemeldet)  W21: bestanden (gemeldet)

Zusatzabnahme 09.12.2026: 2FA/3FA einschließlich Sicherung und
Wiederherstellung von TOTP/Passkey auf Windows 11 erfolgreich. TOTP wurde nach
Neuanlage bzw. Neuinstallation über Recovery-/Backup-Pfade geprüft; das
Hinzufügen, Löschen und Wiederverwenden der verbleibenden Faktoren sperrte den
Owner nicht aus.

Abweichungen / bereinigte Fehlermeldungen: Keine im Sprint-01-Funktionsumfang.
Nicht durchgeführte Schritte und Grund: W11–W17 bleiben separate Windows-
Sicherheits-, Integritäts-, Recovery- und Zeit-/Verlaufsprüfungen.
Gesamtergebnis: Sprint-01- und lokaler Sprint-03-Funktionsumfang bedingt
bestanden; Gesamtprotokoll und Release-Gates nicht vollständig.
Bestätigung: Nur synthetische Daten verwendet: ja / nein
```

**Vollständiges Gesamtergebnis bestanden** nur, wenn Build und alle Tests
bestanden und W01–W10 tatsächlich offline durchgeführt wurden. Der vom
Projekteigentümer beschlossene Abschluss für die Sprintfortsetzung ist
demgegenüber **bedingt** und setzt keine ungeprüften Fälle auf bestanden.
Die Windows-IPC-Sicherheitsprüfung bleibt separat offen; Same-User-Grenze,
gegenseitige Authentisierung und Startup-Race sind fachlich zu bewerten.
Die frühere Port-Race-Schwachstelle wurde durch zertifikat-gepinntes TLS
adressiert; W12 ist in der Windows-Laufzeit noch nicht nachgewiesen. Die
[Implementierungsgrenzen](../review/offene-informationen-erste-testversion.md)
beschreiben den verbleibenden Same-User-Vorbehalt.

## Diagnose Windows Hello (Testbuild 2)

- Hello nutzt jetzt die WinRT-API `KeyCredentialManager` (statt direktem
  NCrypt-Zugriff auf den Passport-KSP). Öffentlicher Schlüssel: X.509-SPKI-DER,
  Signatur: RSASSA-PKCS1-v1_5/SHA-256.
- Fehler zeigt die Oberfläche mit technischem Code an, z. B.
  `Windows Hello konnte nicht registriert werden. (windows_hello_create_user_canceled_1)`.
- Der native Host schreibt Schritt und Fehlercode (nie Schlüssel, Challenge,
  TOTP oder Passwörter) nach `%LOCALAPPDATA%\LifeLedger\client.log`.
- W19–W21 wurden am 09.12.2026 vom Projekteigentümer auf Windows 11 als
  erfolgreich bestätigt. Exakter Windows-Build, Gerätemodell, Provider und
  reproduzierbare Einzelzeiten sind für spätere formale Evidenz nachzutragen.
- Neu anlegen von Passwort/Backup-Passphrase erzwingt Komplexität (siehe
  Spezifikation); `12345678901112` wird abgelehnt.
- Erst-Setup: Bei „Windows-Benutzer (Windows Hello + Authenticator)“ erzeugt
  das Backend ein einmalig angezeigtes Recovery-Secret statt eines Passworts.
  Nach der TOTP-Bestätigung folgt ausdrücklich die Registrierung von Windows
  Hello. Erst nach erfolgreicher Registrierung ist die Einrichtung vollständig.
  Hierfür ist wegen des Replay-Schutzes der nächste TOTP-Code abzuwarten.
  Bei Abbruch bleibt die Anmeldung mit Recovery-Secret und TOTP möglich; nach
  dem Entsperren kann Windows Hello registriert werden.
- Nach dem Sperren liest der Client den Anmeldestatus erneut vom Identity Store.
  W20 bestätigte auf Windows 11 die Anmeldung nach Sperren/erneuter Auswahl.
- Nach Windows-Erstsetup kann im entsperrten Client ein LifeLedger-Passwort
  hinzugefügt werden. Dazu sind ein neuer TOTP-Code und eine erneute Windows-
  Hello-Bestätigung erforderlich. Beim nächsten Entsperren stehen Passwort,
  Windows Hello und Recovery-Secret getrennt zur Auswahl; TOTP bleibt Pflicht.
  Das Passwort öffnet dieselbe Owner-ID und denselben DEK. Das Recovery-Secret
  bleibt erhalten. Ein anschließend erstelltes Backup enthält den zusätzlichen
  Wrapper; ältere Backups enthalten ihn nicht.
- Der zusätzliche Argon2id-Wrapper kann Passwortanmeldungen verlängern. Bei
  fehlgeschlagener Einrichtung bleibt der bisherige Zugang erhalten; wegen
  TOTP-Replay-Schutz ist für einen erneuten Versuch ggf. ein neuer Code nötig.
- Der Testclient bietet bei der Einrichtung TOTP, Passkey, Passkey ODER TOTP
  oder Passkey UND TOTP. Bei ODER wird pro Anmeldung oder Bestätigung genau ein
  zweiter Faktor gewählt; bei UND sind beide erforderlich.
  Registrierung und Anmeldung verwenden native Windows-WebAuthn-Dialoge. Echte
  Die grundlegenden Hardware- und Provider-Fälle wurden auf Windows 11
  bestätigt; reproduzierbare Offline- und Gerätevarianten bleiben offen.
  Windows Hello ist nicht automatisch ein unabhängiger zweiter Faktor, wenn der
  Passkey über dieselbe Hello-Geste bestätigt wird.
- Zwischen Backend und nativem Windows-Host wird die Challenge in Standard-
  Base64 transportiert. Der native Host dekodiert diese Darstellung und setzt
  sie im WebAuthn-ClientData-JSON ausschließlich URL-safe und ohne Padding ein.
  Die Credential-ID aus dem Backend wird ebenfalls als Standard-Base64
  dekodiert. Eine Vermischung der Dialekte führt vor dem Windows-Dialog zu
  `passkey_challenge_invalid` bzw. `passkey_credential_invalid`.
  In der kombinierten Einrichtung ist der QR-Code ausdrücklich als zusätzliche
  TOTP-Komponente gekennzeichnet, nicht als Teil des Passkeys.
- Alle aktuellen Restore- und Ersetzen-API-Endpunkte verlangen vor dem
  Überschreiben die primäre Anmeldemethode der aktuellen Session (Passwort,
  Recovery-Secret oder Windows Hello) und einen frischen TOTP-Code. Ein
  vorhandener Identity Store schützt vor erneuter Verwendung eines Codes.
  Bei einem späteren Fehler kann ein neuer Code nötig sein. Die Backup-Sicherung
  und Wiederherstellung tragbarer Identitätsmetadaten ist für beide Backupformate
  vorbereitet: Bei Wiederherstellung in eine leere Datenbank wird der
  Identity Store mit wiederhergestellt; eine vorhandene Identität wird dabei
  nicht überschrieben. Ein fehlender Identity Store führt bei
  Passkey-Backups nicht zum stillen TOTP-Rückfall. Die Passkey-Auswahl und
  Passkey-Anmeldung ist in denselben Pfaden integriert. Die Kernpfade wurden
  am 09.12.2026 auf Windows 11 bestätigt; weitere Geräte-/Provider-Matrizen
  bleiben separat offen.
  Ersetzen durch einen anderen Owner wird bei vorhandenem Identity Store bis
  zur atomaren Identity-Wiederherstellung ausdrücklich abgelehnt.
  Bei gleichem Owner müssen Identität und Datenschlüssel zum Backup passen.
  Neu erstellte Backup-Snapshots enthalten zusätzlich den DPAPI-geschützten
  Windows-Hello-Wrapper. Ältere Testbackups enthielten diesen Wrapper nicht und
  können Windows Hello daher nach einer Leer-Wiederherstellung nicht
  rekonstruieren. Der Wrapper wird nur unter demselben Windows-Benutzer
  verwendbar; auf einem anderen Konto/Gerät wird die Bindung verworfen und muss
  neu registriert werden. Der private Passport-Schlüssel wird nicht von
  LifeLedger kopiert.
  Das System „erkennt“ dabei nicht zuverlässig, ob ein Rechner neu oder
  bestehend ist. Es versucht ausschließlich den DPAPI-Wrapper unter dem
  aktuellen Windows-Sicherheitskontext zu öffnen. Erfolg bedeutet: vorhandene
  Hello-Konfiguration kann ohne erneute Einrichtung weiterverwendet werden.
  Entschlüsselungsscheitern bedeutet: Hello ist nicht verfügbar und muss nach
  Anmeldung mit Passwort oder Recovery-Secret neu registriert werden.
- Für einen Owner ohne zusätzliches lokales Passwort verlangt API und GUI vor
  dem Backup die ausdrückliche Bestätigung, dass das Recovery-Secret noch
  sicher verfügbar ist.
- Im angemeldeten Client können mehrere Passkeys und TOTP-Authenticator
  verwaltet werden. Jede Hinzufügung oder Entfernung verlangt eine frische
  primäre Anmeldung und die konfigurierte 2FA/3FA. Der letzte gemäß Policy
  erforderliche Faktor wird serverseitig nicht entfernt. Nach erfolgreicher
  Änderung muss sich der Benutzer neu anmelden.
- Das LifeLedger-Passwort kann im angemeldeten Client nach frischer
  Policy-Authentifizierung gewechselt werden. Nur der Passwort-Wrapper wird
  rotiert; DEK, Daten und andere Faktoren bleiben bestehen. Der bisherige
  Session-Token wird invalidiert.
- Beim Überschreiben lässt sich der aktuelle zweite Faktor auswählen. Bei
  Passkey ODER TOTP genügt der gewählte Faktor; bei Passkey UND TOTP werden
  beide mit einer frischen Challenge bzw. einem neuen Code verlangt.
- Nach Restore oder Ersetzen wird die Owner-Statusantwort erneut geladen. So
  werden Passwort, Recovery-Secret, Windows Hello und Passkey unmittelbar
  gemäß dem tatsächlichen Identity Store angeboten. Der für die Autorisierung
  des Überschreibens verbrauchte TOTP-Code wird nicht erneut akzeptiert; die
  GUI weist auf einen neuen Zeitabschnitt hin.
- Der Bootstrap speichert für neue Konten, ob der passwortbasierte Wrapper ein
  LifeLedger-Passwort oder ein Recovery-Secret verwendet. Bei älteren Konten
  und bei alten Backups ist der Typ unbekannt und wird als „Passwort oder
  Recovery-Secret“ bezeichnet; es wird nichts geraten. Windows Hello erscheint
  nur, wenn der Identity Store eine unter dem aktuellen Windows-Benutzer
  entschlüsselbare Registrierung meldet.
