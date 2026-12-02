# Sprint 03 – Security & Identity

**Status: Vorbereitung; keine Freigabe zur Implementierung neuer
Authentifizierungs- oder Recovery-Verfahren.** Das Produktziel erweitert die
Perspektive über den ersten Offline-Slice hinaus: lokale Identity Foundation,
Recovery und später optionale Windows-Authentifizierung und Windows Hello bzw.
Passkeys. Dieser Plan ist kein normativer Vertrag. Vor Änderungen an
Authentifizierung, Schlüsseln oder Recovery sind die betroffenen Verträge
und ein Architekturänderungsvorschlag inklusive Migrationsstrategie zu
reviewen und freizugeben. Es gelten weiterhin ausschließlich synthetische
Daten; eine Freigabe für echte Gesundheitsdaten ist gesondert erforderlich.

## Ausgangslage und Grenzen

- Der [Implementation Contract](../../implementation/first-offline-slice.md)
  beschreibt den ursprünglichen Slice: ein lokaler Owner, Passwort **und**
  Offline-TOTP bei jeder Entsperrung, Argon2id, AES-256-GCM, eine 30-minütige
  In-Memory-Session sowie Consent und Capabilities. Der Datenverschlüsselungs-
  schlüssel ist mit einem passwortabgeleiteten Schlüssel geschützt. Diese Basis wird
  durch diesen Plan nicht abgeschwächt. Sprint 02 erweitert den Datenumfang
  nach seinen [eigenen Verträgen](sprint_02_fhir_foundation.md); dessen
  Datenzugriffe bleiben von Identity, Consent und Capabilities abhängig.
- Die separate Backup-Passphrase entschlüsselt das Backup, ersetzt aber weder
  Owner-Passwort noch TOTP. Eine Recovery bei Verlust dieser Faktoren ist
  derzeit nicht implementiert. Ein eigenständiges Recovery Secret ist ein
  zusätzliches Ziel, nicht bereits vorhandene Funktionalität.
- Der Slice enthält bereits Setup, Entsperren, Sperren, Sessions und einzelne
  Audit-Ereignisse. Ein eigenständiger, generischer Identity Service oder ein
  vollständiger Credential-Lifecycle ist damit nicht nachgewiesen.
- W12 und weitere Windows-, IPC-, Integritäts- und Sicherheitsnachweise bleiben
  gemäß [Windows-Testprotokoll](../../implementation/windows-testprotokoll.md)
  offen. Insbesondere wird keine Isolation gegen Prozesse desselben Windows-
  Benutzers zugesichert.
- Die alten 14-Zeichen-/Zeichenklassenregeln, Wörterbuchprüfungen und
  plattformübergreifenden Credential-Manager-Integrationen sind keine
  beschlossenen Anforderungen. Es gelten die vorhandenen Verträge.

## Ziel und Aufteilung

Identity, Authentifizierung, Consent und Capability Enforcement bleiben
getrennte Verantwortlichkeiten; jeder Datenzugriff bleibt über VitaFabric
autorisiert. Zusätzliche Methoden sollen Sicherheit und Bedienbarkeit
ergänzen, nicht stillschweigend bestehende Anforderungen ersetzen.

### Sprint 03A – Security & Identity Foundation

**Auf bestehender Vertragsbasis unmittelbar möglich:** vorhandene
Owner-, Passwort-, TOTP-, Session-, Consent-/Capability- und Backup-Pfade
anhand der bestehenden Anforderungen prüfen; zielgerichtete Fehlerbehebungen
und Regressionstests innerhalb dieser Verträge umsetzen. Vorhandene
Funktionalität nicht erneut als Neuentwicklung planen. Prüfergebnisse und
offene Windows-Nachweise getrennt von Funktionsbehauptungen dokumentieren.

**Zuerst spezifizieren und freigeben, danach implementieren:**

1. Recovery Secret für Geräte- bzw. Credential-Verlust einschließlich
   Schlüsselhierarchie, Verfahren und Migration definieren. Ohne belastbare
   Definition weder Passwort-/TOTP-Reset noch Datenwiederherstellung behaupten.
2. Identity-Service-Grenze und Credential-/Session-Lebenszyklus als
   Architekturvorschlag ausarbeiten; prüfen, welche Extraktion tatsächlich
   erforderlich ist. Keine generische Provider-Architektur auf Vorrat.
3. Windows-Benutzererkennung und Hello/Passkey als Entwurf vorbereiten:
   Identitätsbindung, Vertrauensgrenze, Schutz des Datenschlüssels, Offline-
   Verhalten, Abbruch, Verlust und Sicherheitsprüfung beschreiben. Eine
   Anzeige des aktuellen Benutzernamens ist kein Authentifizierungsnachweis.
   Ob und welche Erkennung in 03A implementiert wird, ist offen.
4. Audit-Anforderungen für Setup, erfolgreiche und fehlgeschlagene Anmeldung,
   Sperre, Credential-Änderung und Recovery definieren, einschließlich
   Ausfallverhalten und vor Entsperrung verfügbarer Informationen. Niemals
   Passwörter, TOTP-Codes, Recovery Secrets, Schlüssel oder Tokens protokollieren.

### Sprint 03B – Native Platform Identity

Geplante, optionale Erweiterung nach 03A und nach Freigabe eigener Verträge:
Windows-Benutzerbindung und -Anmeldung, Windows Hello und gegebenenfalls
Passkeys, Gerätebindung und Trusted-Device-Lifecycle. Windows Hello ist nicht
automatisch ein Passkey; Mechanismus und Plattform-API sind zu entscheiden.
Eine gerätegebundene Hello-PIN oder Biometrie und ein Windows-Login sind nicht
automatisch unabhängige Faktoren. Daher keine pauschale 3FA-/4FA-Behauptung.
Andere Betriebssysteme, Cloud-Zwang, Familie und geräteübergreifende
Synchronisierung sind hier nicht freigegeben.

## Vor Implementierung zu entscheiden

1. **Faktormatrix:** Soll Passwort plus TOTP für jede Entsperrung zwingend
   bleiben und Hello nur zusätzlich wirken, oder darf eine explizit
   freigegebene alternative Kombination es ersetzen? Welche Kombinationen
   gelten für Einrichtung, Entsperrung und sensible Aktionen? Der Vorschlag
   „Windows-Konto oder LifeLedger-Konto“ ist mit dem bisherigen zwingenden
   Passwort noch nicht aufgelöst.
2. **Recovery-Ziel:** Welche Verluste soll ein separates Recovery Secret
   abdecken: Passwort, TOTP, Windows-/Hello-Zugang, Gerät oder Kombinationen?
   Ist es ein zusätzlicher Zugang zum lokalen Datenbestand, zum Backup oder
   beides? Welche weiteren Nachweise sind dafür erforderlich? Wie werden
   Erzeugung, sichere Übergabe, Bestätigung, Aufbewahrung, Einmal- bzw.
   Mehrfachnutzung, Rotation und Widerruf geregelt?
3. **Windows-Bindung und Schlüsselzugriff:** Welches Windows-Konto bzw. welche
   stabile Kennung wird gebunden, wie erfolgt ein verifizierter Nachweis und
   wie wird der Datenschlüssel ohne Passwort zugänglich, falls dies erlaubt
   werden soll? Was geschieht bei anderem Benutzer, Kontoänderung, fehlendem
   Hello, Neuinstallation oder Geräteverlust? Schutz gegen Prozesse desselben
   Benutzers und ein bereits entsperrtes Windows-Konto explizit bewerten.
4. **Credential-Lifecycle und Abuse-Schutz:** Regeln für Registrierung,
   Änderung, Entfernung, Kompromittierung, Session-Widerruf und konkurrierende
   Instanzen sowie für Fehlversuche, Drosselung und Sperre bestimmen. Lokale
   Offline-Kopien können Online-Drosselung umgehen; Aussperrung und Recovery
   müssen zusammen betrachtet werden.
5. **Migration und Kompatibilität:** Verhalten bestehender Datenbanken und
   Backups, unterbrochener Migration, Rollback und älterer Versionen festlegen.
   Bestehende Daten dürfen nicht unbemerkt unzugänglich werden; Backup- und
   Restore-Format einschließlich Schema-/Versionsprüfung sind zu berücksichtigen.
6. **Prüfung und Verantwortung:** Zuständigkeit für Architektur- und
   unabhängiges Security-Review, Bedrohungsmodell, unterstützte Windows-
   Versionen und Hardware, Testumgebung sowie Abnahmekriterien festlegen.
   Release-/Echtdatenfreigabe bleibt ein separates Gate.

## Erforderliche Änderungsartefakte vor neuer Funktionalität

- Architekturänderungsvorschlag und erforderliches RFC-/ADR-Review zu
  Identity-, Schlüssel-, Geräte- und Vertrauensgrenzen; insbesondere
  [RFC-0003](../../../rfc/0003-identity-and-consent-framework.md) und
  [RFC-0004](../../../rfc/0004-capability-and-permission-model.md) beachten.
- Änderungsantrag für die betroffenen Security-, API- und Backup-/Restore-
  Verträge unter `specifications/contracts/` sowie für den
  Implementation Contract; nach Entscheidungen konsistent aktualisieren.
  Neue normative Anforderungen nicht ausschließlich in dieser Roadmap ablegen.
- Versionierte Migrations- und Rollbackstrategie für Datenbank und Backups,
  einschließlich Verlust- und Unterbrechungsszenarien; API-/Schema-
  Änderungen und generiertes OpenAPI erst mit der Implementierung aktualisieren.
- Test- und Abnahmeplan mit synthetischen Daten: positive und negative
  Faktorkombinationen, Replay, falsche/geänderte Secrets, Verlust und
  Wiederherstellung, Widerruf, Audit-Ausfall, Consent-/Capability-Umgehung,
  Migration, Neustart, Offline-Betrieb und Windows-Grenzfälle. Automatisierte
  Tests und manuelle Windows-Nachweise getrennt ausweisen.

## Risiken und Abnahme

Ein zusätzlicher Recovery-Zugang vergrößert die Angriffsfläche; sein Verlust
oder eine fehlerhafte Schlüsselrotation kann Daten dauerhaft unzugänglich
machen. Gerätebindung kann Portabilität und Restore nach Hardwareverlust
erschweren. Hello-Verfügbarkeit, Nutzerinteraktion und wiederholte
Schlüsselableitung können Entsperrzeit und Bedienbarkeit beeinflussen.
Sicherheits- und Performanzgrenzen müssen vor der Freigabe gemessen werden.

- [ ] Entscheidungen, Bedrohungsmodell und Zuständigkeiten dokumentiert
- [ ] Architektur- und Vertragsänderungen einschließlich Migration reviewed
      und freigegeben, bevor neue Sicherheitsfunktionen implementiert werden
- [ ] 03A-Arbeitspakete entsprechend der Entscheidungen umgesetzt und mit
      positiven, negativen und Regressionstests belegt
- [ ] Relevante manuelle Windows-Nachweise einzeln dokumentiert; offene
      Sprint-05-Gates bleiben sichtbar und werden nicht als bestanden behauptet
- [ ] Dokumentation, API-/Schema-Verträge und Implementierungsstand abgeglichen
- [ ] Übergabe an 03B mit offenen Entscheidungen und gesondertem Freigabe-Gate
      dokumentiert; keine implizite Produktions- oder Echtdatenfreigabe
