# RFC 0003: Identity & Consent Framework

- Status: Draft
- Type: Architecture RFC
- Owner: Platform Core
Depends On: RFC-0002 Platform Core Architecture  
Blocks: RFC-0004, RFC-0006, RFC-0008, RFC-0010

---

## 1. Zusammenfassung

Dieses RFC definiert das zentrale Identity- und Consent-Modell der LifeLedger-Plattform.

Es legt fest:

- Benutzeridentitäten
- Familienbeziehungen
- Vertretungsmodelle
- Einwilligungen
- Berechtigungsdelegation
- Widerruf
- Notfallzugriffe
- Auditierbarkeit

## Phase-1-Abgrenzung: Device Trust ist kein Consent

Gerätekopplung erzeugt keinen Consent. Sie stellt ausschließlich fest, ob
ein Gerät dem bestehenden Owner gehört und für den Multi-Device-Betrieb
vertraut werden darf.

```text
Eigene Geräte:
Owner -> Device Trust

Spätere Freigaben an Dritte:
Owner -> Consent -> Dritte
```

`Device Trust` beinhaltet keine Familienrolle, Guardian-, Betreuer-, Arzt-
oder Notfallberechtigung. Rollen, Delegationen und Capabilities werden nicht
als Teil des Pairings konfiguriert. Ein freigegebenes eigenes Gerät arbeitet
im Owner-Kontext und ist deshalb innerhalb der Phase-1-Sync-Freigabe dem
Owner-Datenstand gleichberechtigt.

Consent wird erforderlich, wenn Daten an eine andere Person, einen anderen
Owner, eine Organisation oder einen externen Prozess freigegeben werden.
Dieses spätere Sharing-Modell wird in
[RFC-0020](0020-health-data-sharing-and-delegation.md) behandelt. Die
Technologie des Device Sync darf die Begriffe und Zustände von Device Trust
nicht als Consent wiederverwenden.

Alle Datenzugriffe innerhalb von LifeLedger, VitaFabric, LifeWeaver und Plugins müssen dieses Modell verwenden. Gesundheitsdaten dürfen niemals außerhalb dieses Modells freigegeben werden. Die Notwendigkeit eines gemeinsamen Identity-&-Consent-Layers ergibt sich direkt aus der Plattformvision, den Roadmaps und den gemeinsamen Plattformfähigkeiten.

Für zeitabhängige Einwilligungen, Delegationen und Notfallzugriffe sind
Fail-Closed-Entscheidungen bei unbekannter oder unzuverlässiger Zeit noch
festzulegen. [RFC-0021](0021-causal-versioning-and-time-evidence.md) beschreibt
getrennte Zeitqualität und optionale, asynchrone RFC-3161-Belege; ein solcher
Beleg ersetzt weder Autorisierung noch Consent, belegt keinen Urheber und
darf ohne eigene Freigabe keine externe Übermittlung auslösen.

---

## 2. Ziele

### Ziele

```text
Nachvollziehbare Datenfreigaben

Familienmodelle

Notfallzugriffe

Delegationsmodelle

Widerrufbarkeit

Auditierbarkeit

Plugin-Integrierbarkeit
```

### Nichtziele

```text
Externe Identitätsprovider im MVP

Single Sign-On Systeme

Klinische Rollenmodelle

Krankenhaus-Berechtigungssysteme
```

---

## 3. Grundprinzipien

### Ownership First

Jeder Gesundheitsdatensatz besitzt genau einen Owner.

---

### Consent First

Kein Zugriff ohne gültige Einwilligung.

Für Phase-1-Geräte desselben Owners ist die Voraussetzung stattdessen der
gültige Owner-Kontext plus Device Trust; dies ist keine Consent-Erzeugung.
Für jeden Zugriff auf Daten außerhalb des Owner-Geräteverbunds gilt die
unveränderte Consent-First-Regel.

---

### Least Privilege

Freigaben müssen minimal sein.

---

### Revocable Access

Jede Freigabe muss widerrufbar sein.

---

### Audit Required

Jede Freigabe wird protokolliert.

---

## 4. Identitätsmodell

### User

Basisobjekt.

```text
User
├── UserID
├── Profile
├── Devices
├── Credentials
└── Settings
```

---

### Health Profile

Gesundheitsdaten gehören einem Profil.

```text
HealthProfile
├── ProfileID
├── Owner
├── Household
└── Resources
```

---

## 5. Household Modell

### Household

Verwaltet Familienbeziehungen.

```text
Household
├── Members
├── Guardians
├── Caregivers
├── Proxies
└── EmergencyContacts
```

---

## 6. Rollenmodell

Dieses RFC ist die maßgebliche Quelle für die Definitionen der folgenden
Rollen. RFC-0008 beschreibt deren Anwendung im Familien- und
Delegationsmodell und definiert die Rollen nicht erneut.

### Primary Owner

Besitzer eines Gesundheitsprofils.

Darf:

```text
lesen
schreiben
löschen
delegieren
freigeben
widerrufen
exportieren
```

---

### Guardian

Gesetzlicher Vertreter.

Beispiele:

```text
Eltern
Vormund
```

Darf:

```text
lesen
schreiben
freigeben
widerrufen
```

Die Guardian-Befugnisse enden bei Entzug, Volljährigkeit oder Widerruf,
soweit rechtlich zulässig.

---

### Caregiver

Pflegeperson.

Beispiele:

```text
Pflegedienst
Angehörige
```

Darf:

```text
lesen
teilweise schreiben
```

Nicht erlaubt:

```text
Besitz übertragen
Freigaben vergeben
Neue Vertreter ernennen
Notfalldefinition ändern
```

---

### Proxy

Bevollmächtigter Vertreter.

Beispiele:

```text
Vorsorgevollmacht
gesetzliche Vertretung
```

Die Rechte werden individuell vergeben und können dieselben Rechte wie beim
Owner umfassen.

---

### Emergency Contact

Darf ausschließlich Notfallinformationen im Emergency Profile einsehen.

Kein Zugriff auf das volle Gesundheitsprofil, Dokumentenarchiv oder die
Historie.

---

## 7. Consent Modell

### Consent Object

Jede Freigabe wird als Consent gespeichert.

```json
{
  "id": "consent_001",
  "owner": "user_123",
  "grantee": "user_456",
  "scope": [
    "Medication",
    "Allergies"
  ],
  "expires": null,
  "purpose": "example-purpose",
  "operation": "read",
  "resource": "MedicationStatement",
  "version": "1",
  "status": "DRAFT"
}
```

---

## Consent State Machine

Ein Consent bindet eine eindeutige ID und Version an betroffene Profil-ID,
Aussteller, Empfänger, Zweck, Ressourcen-/Operationsscope, Gültigkeitsbeginn,
optionales Ende und Zustand. Jede Änderung erzeugt eine nachvollziehbare neue
Version; eine Erweiterung erfordert eine neue explizite Zustimmung. Die
bestehende JSON-Skizze in §7 ist nicht das vollständige Schema.

| Zustand | Wirkung und erlaubte Übergänge |
| --- | --- |
| `DRAFT` | Kein Zugriff; nach ausdrücklicher Freigabe `ACTIVE`, sonst verwerfen. |
| `ACTIVE` | Zugriff nur innerhalb aller Grenzen; → `SUSPENDED`, `REVOKED` oder bei Fristende `EXPIRED`. |
| `SUSPENDED` | Kein Zugriff; berechtigter Aussteller → `ACTIVE` nach erneuter Prüfung oder → `REVOKED`; Fristende → `EXPIRED`. |
| `REVOKED` | Endzustand, kein Zugriff; neue Zustimmung erzeugt neues Objekt. |
| `EXPIRED` | Endzustand, kein Zugriff; Erneuerung erzeugt neues Objekt. |

Zeit wird bei jedem Zugriff geprüft; ein verspätetes Ablauf-Event darf keinen
Zugriff verlängern. Widerruf und geschützte Schreiboperationen werden am
Zugriffspunkt serialisiert: Ein nach bestätigtem Widerruf begonnener Zugriff
wird verweigert, noch nicht festgeschriebene Änderungen werden abgebrochen.
Bereits ausgelieferte Daten und offline Kopien lassen sich nicht zurückholen.
Wie lesende Streams beendet werden und welche messbare lokale Obergrenze
gilt, bleibt vor Implementierung zu entscheiden.

## Consent Ownership Rules

Der authentisierte, handlungsberechtigte Profil-Owner erstellt, genehmigt,
ändert, widerruft und erneuert eigene Freigaben. Ein Empfänger kann eine
Freigabe ablehnen oder aufgeben, sie aber nicht selbst erweitern oder
erneuern. Vertreter dürfen nur innerhalb nachgewiesener, gültiger
Vertretungsbefugnisse und ihres engeren Scopes handeln; Haushaltszugehörigkeit
allein genügt nicht. Bei unklarer Befugnis gilt Default Deny. Jede Entscheidung
und Version wird datensparsam auditiert; Familienrecht ist vor dieser Funktion
separat zu prüfen (RFC-0008).

## Bootstrap Ownership

Der erste lokale Owner wird bei einer neuen Installation ausdrücklich angelegt;
anschließend folgen die getrennte Authentication-Recovery- und Data-Recovery-
Einrichtung, Zuordnung des ersten Geräts und
der initiale Consent-Kontext. Der Schlüssel darf erst als verwendbare Recovery
gelten, wenn Erstellung, sichere Übergabe und Wiederherstellung spezifiziert
und geprüft sind. Vor dem Anlegen dürfen keine
Gesundheitsdaten übernommen werden. Der Owner wählt ein Credential, das
Schlüsselmaterial wird lokal erzeugt und geschützt; weder Credential noch
Klartextschlüssel gelangen in Logs oder Prozessargumente. Eine erste Sitzung
entsteht erst nach erfolgreicher Entsperrung. Auch der Zugriff auf eigene
Daten benötigt einen ausdrücklich bestätigten, zweck- und operationsgebundenen
Owner-Consent und eine Capability; ein UI-Häkchen allein ersetzt keine Prüfung.

Das erste MFA-Setup und die Kernanmeldung müssen offline durchführbar sein.
Der Projekteigentümer hat für Sprint 03 zuletzt präzisiert: Bei der
Ersteinrichtung wird eine Methode ausgewählt; weitere Methoden können für
dieselbe User-ID hinzugefügt und parallel verwendet werden. Die LifeLedger-
Methode erfordert Benutzername, Passwort und TOTP. Die Windows-Methode
erfordert den gebundenen lokalen Windows-Benutzer, Windows Hello und TOTP.
TOTP-Seeds, Recovery-Codes und Authenticator-Metadaten gehören zum getrennt
geschützten Identity Store und sind vor Öffnung des Gesundheitsdatenspeichers
verfügbar. Dies ist Zielarchitektur und noch nicht vollständig umgesetzt.
Ein bloßer Windows-Login reicht nicht. Authentication Recovery (Recovery-Codes
für verlorenes TOTP-Gerät) und Data Recovery (Backup Recovery Secret) sind
getrennt zu spezifizieren. Erzeugung, sichere Übergabe, Faktorbindung,
Eigentumsnachweis und Wiederherstellung müssen vor Implementierung technisch
festgelegt und geprüft werden; die Entscheidung ist keine Aussage über
bereits vorhandene Funktionalität. Siehe
[`identity-authentication-sprint03.md`](../specifications/security/identity-authentication-sprint03.md).
Bootstrapping muss bei Unterbrechung atomar fortgesetzt oder zurückgerollt
werden; ein zweiter gleichzeitiger Bootstrap wird verweigert. Ein kompromittiertes
lokales Konto wird dadurch nicht ausgeschlossen. Konkrete Faktorprotokolle,
KDF-Parameter, DEK-Wrapping und Schlüsselspeicher sind vor Umsetzung zu
reviewen.

## 8. Scope-Modell

Nicht:

```text
Vollzugriff
```

sondern:

```text
Dokumente
Medikationen
Allergien
Timeline
Observations
Notfallprofil
```

einzeln.

---

## 9. Delegation

Delegationsfähig:

```text
Owner
Guardian
Proxy
```

Nicht delegationsfähig:

```text
Caregiver
Emergency Contact
```

---

## 10. Notfallzugriff

### Emergency Bundle

Separater Datensatz.

Enthält:

```text
Name
Geburtsdatum
Allergien
Medikationen
Blutgruppe
Notfallkontakte
```

---

### Emergency Access Workflow

```text
Anfrage

↓

Protokollierung

↓

Zugriff auf Emergency Bundle

↓

Audit Event
```

---

## 11. Widerrufsmodell

Widerruf muss sofort wirken.

### Session Revocation Behaviour

Nach bestätigtem Widerruf darf die betroffene Session keinen Zugriff aus dem
widerrufenen Scope mehr ausführen; andere Berechtigungen werden nicht
automatisch widerrufen. Neue Zugriffe werden synchron verweigert, nicht
festgeschriebene Schreibvorgänge abgebrochen. Laufende Exporte und AI-Anfragen
müssen vor weiterer Herausgabe erneut geprüft und bei Widerruf abgebrochen
werden; bereits ausgelieferte Daten lassen sich nicht zurückholen. Die
technische Abbruchgrenze für Streams und externe Provider ist noch zu
spezifizieren. Export und AI sind nicht Teil des ersten Slice.

---

### Widerruf betrifft

```text
aktive Sessions

Plugin Berechtigungen

API Tokens

Provider Freigaben
```

---

## 12. Audit Anforderungen

Jeder Zugriff erzeugt:

```text
Zeitpunkt
Akteur
Aktion
Ressource
Ergebnis
```

---

## 13. Plugin Integration

Plugins sehen niemals Rollen.

Plugins erhalten ausschließlich:

```text
Capabilities
Consent Result
```

---

## 14. API Anforderungen

Identity API

```text
createUser
updateUser
disableUser
```

Consent API

```text
grantConsent
revokeConsent
checkConsent
```

Emergency API

```text
requestEmergencyAccess
```

---

## 15. Sicherheitsanforderungen

Pflicht:

```text
MFA Unterstützung

Audit Logging

Session Management

Recovery Verfahren
```

---

## 16. Architekturentscheidung

Dieses RFC legt fest:

✅ Consent First

✅ Household Modell

✅ Guardian/Caregiver/Proxy Rollen

✅ Widerrufbarkeit

✅ Audit Pflicht

✅ Emergency Bundle

✅ Ressourcenbasierte Freigaben

✅ Plattformweites Modell
