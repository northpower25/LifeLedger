# RFC 0010: Zero-Knowledge Sync & Recovery Framework

- Status: Draft
- Type: Security RFC
- Owner: Platform Security
Depends On: RFC-0002 Platform Core Architecture  
Depends On: RFC-0003 Identity & Consent Framework  
Depends On: RFC-0005 Event Bus Architecture  

Blocks:
- Local + Zero Knowledge Sync
- Multi Device Support
- Encrypted Backup
- Cross Device Synchronization
- Relay Infrastructure

---

## 1. Zusammenfassung

Dieses RFC definiert die optionale Zero-Knowledge-Synchronisierung der LifeLedger Plattform.

Der Synchronisationsdienst darf Daten speichern.

Der Synchronisationsdienst darf Daten übertragen.

Der Synchronisationsdienst darf Daten sichern.

Der Synchronisationsdienst darf jedoch niemals:

```text
Passwörter kennen

Entschlüsselungsschlüssel kennen

Gesundheitsdaten lesen

Health Profile entschlüsseln
```

können.

Zero-Knowledge-Sync ist eine optionale Erweiterung.

Der lokale Betrieb bleibt vollständig funktionsfähig und benötigt keinen Cloud-Dienst. Dies folgt den Plattformprinzipien der Roadmaps und Deployment-Szenarien.

## Phase-1-Geltungsbereich

Dieses RFC beschreibt in der ersten Umsetzungsphase ausschließlich:

```text
Device Pairing
Device Revocation
Device Recovery
Device Sync
Device History
```

für mehrere eigene Geräte desselben Besitzers. Windows Desktop/Laptop,
Android, iPhone, Tablet und Web Client sind gleichberechtigte Zielgeräte.

Familienrollen, Delegationen, Betreuer-, Pflege-, Arzt-, Notfall- und sonstige
Drittzugriffe sind nicht Bestandteil dieses RFC. Diese `Sharing`-Fälle werden
separat in [RFC-0020](0020-health-data-sharing-and-delegation.md) behandelt,
nachdem ein stabiler Multi-Device-Betrieb nachgewiesen ist.

`Device Trust` bedeutet ausschließlich, dass ein Gerät als eigenes Gerät
desselben Owners zugelassen wurde. Device Trust erzeugt keinen Consent,
keine Familienrolle und keine Capability gegenüber einer anderen Person.

Der Pairing-Ablauf dient nur der Gerätevertrauensbildung. Der Benutzer
konfiguriert dabei weder Rollen noch Delegationen, Capabilities oder
Datenbereiche. Für eigene Geräte gilt eine einheitliche Owner-Berechtigung;
eine spätere Ressourcengranularität ist Teil von Sharing und nicht des
Pairing-Modells.

Beim Initialimport werden ausschließlich zwei Entscheidungen angeboten:
vollständiger Bestand oder nur neue Daten ab jetzt. Neue Dokumente werden
nach aktiviertem Device Trust automatisch synchronisiert; historische
Dokumente gehören ausschließlich zum gewählten Vollimport.

### NOSTR-/Marmot-Transport (Entwurf)

Für den Zwei-Windows-Prototyp ist Marmot mit MLS der unmittelbare Zielpfad,
NOSTR dient als nicht vertrauenswürdiger Transport. Der Prototyp soll
ausschließlich synthetische Patientendaten synchronisieren; er ist keine
Freigabe zur Synchronisation echter Gesundheitsdaten. Der lokale Event Bus und fachliche
Sync-Objekte sind getrennte Verträge. NIP-44 allein ist kein Schutz oder
Fallback für Gesundheitsdaten; die von Marmot für Steuerungs-/Welcome-
Umschläge verwendete NIP-59/NIP-44-Schicht ist davon zu unterscheiden.
Die Anforderungen an AES-256-GCM für Gesundheitsdaten- und Backupobjekte
bleiben unverändert. Details und offene Gates: [RFC-0010A](RFC-0010A-NOSTR-SYNC.md).

Die vorgeschlagene kausale fachliche Versionierung und getrennte Zeitqualität
beschreibt [RFC-0021](0021-causal-versioning-and-time-evidence.md). Sie
erweitert diesen Entwurf ohne die Konflikt-, Consent-, Widerrufs- und
Verschlüsselungsregeln aufzuweichen. Zeitdienste und Belege sind optional;
Relays liefern keine standardisierten signierten Empfangszeitstempel.

### Ergänzende Owner-Entscheidung (2026-12-03)

Storage ist nicht die Quelle der Wahrheit. Alle autorisierten,
entschlüsselungsfähigen LifeLedger-Clients sind gleichberechtigte Datenautoren;
ein einzelnes Primärgerät gibt es nicht. VitaFabric bleibt Eigentümer der
Gesundheitsdatenlogik, FHIR-Verträge und Konfliktbehandlung. Sync-/Cloud-
Storage speichert ausschließlich verschlüsselte Datenobjekte und minimale
Metadaten für Synchronisierung und Versionierung. Zeitstempel und Objektgrößen
sind nur zulässig, wenn sie für diese Zwecke erforderlich sind. Weder
Backends noch Cloud-Administratoren erhalten
Entschlüsselungsschlüssel oder einen Entschlüsselungspfad. Server- und
Storage-Upgrades migrieren keine Inhalte; Datenmigration erfolgt
ausschließlich clientseitig nach erfolgreicher Entschlüsselung.

FHIR-Konflikte werden durch den versionierten VitaFabric-Konfliktvertrag
behandelt; Last Writer Wins bleibt auf Settings, UI-Daten und Preferences
beschränkt. Das Plattformmodell bestimmt kein einzelnes Gerät zum Master.

---

## 2. Ziele

### Ziele

```text
Ende-zu-Ende Verschlüsselung

Mehrere Geräte

Recovery

Offline First

Zero Knowledge

Cloud Optional
```

---

### Nichtziele

```text
Cloud Pflicht

Serverseitige Entschlüsselung

Passwort Recovery durch Betreiber

Zentraler Schlüsseldienst
```

---

## 3. Grundprinzipien

### Local First

Alle Kernfunktionen funktionieren lokal.

---

### User Owns The Keys

Schlüssel gehören ausschließlich dem Nutzer.

---

### Zero Knowledge

Server besitzen keine Lesemöglichkeit.

---

### Verifizierbare Kryptographie

Keine proprietären Verfahren.

---

## 4. Architektur

```text
Device

↓

Encrypt

↓

Ciphertext

↓

Sync Service

↓

Ciphertext

↓

Authorized Device

↓

Decrypt
```

---

## 5. Datenklassen

### Synchronisierbar

```text
FHIR Daten

Dokumente

Timeline

Settings

Application Daten
```

---

### Nicht synchronisierbar

```text
Lokale Secrets

Recovery Seeds

Betriebssystemschlüssel
```

---

## 6. Schlüsselhierarchie

### Data Encryption Key

Ein einzelner zufällig erzeugter DEK verschlüsselt alle geschützten
Gesundheitsdaten. Der DEK wird über unabhängige Credential-Wrapper geschützt.
Ein Passwort oder Recovery-Credential darf nicht an den Sync-Dienst gegeben
werden. Ein erfolgreicher DEK-Unwrap ist kein Login-Nachweis. Die konkreten
Wrapper, Metadatenformate, Rotation und Gerätebindung sind clientseitig zu
spezifizieren.

```text
DEK
```

verschlüsselt Daten.

---

### Device Key

```text
DK
```

identifiziert Geräte.

---

## 7. Kryptographische Anforderungen

Passwortableitung:

```text
Argon2id
```

---

Datenverschlüsselung:

```text
AES-256-GCM
```

ist verpflichtend für Gesundheitsdatenobjekte und Backupobjekte.

Die lokale Referenzdatenbank bleibt SQLite. Ihre at-rest Verschlüsselung darf
ein etabliertes Verfahren mit kryptografischem Integritätsschutz verwenden;
konkrete Engine, Schlüsselbereitstellung und Schutz von WAL/SHM/Journalen/
Temp-Dateien sind vor Implementierung nachzuweisen. SQLite SEE wird nicht
beschafft; Open-Source-Optionen, insbesondere SQLCipher, sind vor einer
Kaufentscheidung zu prüfen.

Ergänzende Owner-Entscheidung vom 2026-12-03: SQLCipher 4.17.0 Community
Edition ist für SQLite-Seiten ausgewählt. Die Auswahl ersetzt nicht den
Windows-Build-, Integritäts-, Nebenartefakt-, Bootstrap- und Performance-
Nachweis; diese bleiben Sprint-02.5-Gates. Daten- und Backupobjekte verwenden
weiterhin AES-256-GCM.

---

Hashing:

```text
SHA-256
```

---

## 8. Benutzerkonto Modell

Ein Benutzer kann besitzen:

```text
Mehrere Geräte
```

---

Beispiel:

```text
Desktop

Laptop

Smartphone

Tablet
```

---

## 9. Device Enrollment

Neue Geräte werden aktiv freigegeben.

---

### Standardverfahren

```text
QR Code Pairing
```

---

Ablauf:

```text
Bestehendes Gerät

↓

Pairing Token

↓

QR Code

↓

Neues Gerät

↓

Vertrauen hergestellt
```

---

## 10. Trusted Device Modell

Nur autorisierte Geräte dürfen:

```text
Synchronisieren

Entschlüsseln

Recovery durchführen
```

---

## 11. Synchronisationsobjekte

Jedes Objekt besitzt:

```text
Object ID

Version

Timestamp

Ciphertext

Hash
```

Metadaten dürfen keine Klartext-Gesundheitsdaten, Dokumententitel,
Dateinamen, Patienten- oder Medikationsnamen oder Entschlüsselungsschlüssel
enthalten. Objektgröße und Zeitstempel dürfen nur offengelegt werden, wenn
sie für Synchronisierung oder Versionierung erforderlich sind; die konkrete
Notwendigkeit ist je Feld zu begründen. Gerätekennungen sind opake,
pseudonyme IDs. Integritätshashes beziehen sich auf Ciphertext, nicht auf
Klartextobjekte. Das genaue Feldschema ist vor Sync-Implementierung
festzulegen.

---

## 12. Konfliktbehandlung

Konflikte sind erwartbar.

---

### Beispiele

```text
Zwei Geräte

ändern denselben Datensatz
```

---

## 13. Konfliktstrategie

Last Writer Wins (LWW) ist ausschließlich zulässig für:

```text
Settings

UI-Daten

Preferences
```

Für andere Datenklassen ist Last Writer Wins damit nicht freigegeben.

---

### FHIR Conflict Resolution Workflow

Jede Änderung trägt eine Objekt-ID, Elternversion bzw. kausale
Versionsreferenz, Geräte-ID, monotone lokale Sequenz und Provenienz.
Zeitstempel dienen der Anzeige, niemals als alleinige Konfliktpriorität.
Wiederholte Übertragung derselben Operation ist idempotent.

1. **Kein Konflikt:** Eine Änderung, die auf der aktuellen Version basiert,
   wird übernommen.
2. **Unabhängige Änderungen:** Nur Felder/Elemente, die durch ein
   versioniertes Ressourcenschema als unabhängig und mergebar definiert sind,
   dürfen automatisch zusammengeführt werden. Provenienz beider Änderungen
   bleibt erhalten. FHIR-Arrays, klinische Werte und unbekannte Extensions
   werden nicht pauschal feldweise gemergt.
3. **Nicht mergebare Änderungen:** Beide Versionen bleiben als verschlüsselte
   Konfliktvarianten erhalten; keine Seite überschreibt die andere.
4. **Löschung gegen Änderung:** Ein bestätigter Lösch-Tombstone gewinnt
   standardmäßig gegen eine nebenläufige Änderung. Die Ressource wird auf
   allen Geräten verborgen und nicht weiter verarbeitet. Eine Wiederherstellung
   ist nur als explizite, auditierte Nutzeraktion mit neuer Ressourcenversion
   möglich; Synchronisation allein darf keine gelöschten Daten wiederbeleben.
   Der Tombstone wird bis zur Bestätigung aller autorisierten Geräte und danach
   entsprechend der festgelegten Tombstone-Retention weitergeführt.
5. **Konkurrierende Löschungen:** Werden idempotent zu einem Tombstone
   zusammengefasst. Ein späterer Restore ist eine neue, separat autorisierte
   Operation.

**Konfliktpriorität:** Consent- oder Gerätewiderruf sperrt Verarbeitung zuerst;
danach gilt Lösch-Tombstone vor Update; danach kausale Nachfolge; danach
deterministischer Merge nur für ausdrücklich freigegebene Felder. Es gibt
keinen Zeitstempel- oder Geräteprioritäts-Sieg für konkurrierende klinische
Änderungen.

**Manueller Review und UI:** Der Nutzer sieht Ressourcentyp, betroffene
Felder, Quelle/Gerät, Zeit und beide Werte sowie die Optionen „Version A
behalten“, „Version B behalten“ oder „sicher zusammenführen“, sofern ein
validierter Merge verfügbar ist. Bei Löschung gegen Änderung ist standardmäßig
„gelöscht lassen“ ausgewählt. Bis zur Entscheidung bleiben konkurrierende
Versionen lokal verschlüsselt, als Konflikt markiert und für Export, RAG,
Embedding-Erzeugung und nachgelagerte Workflows gesperrt. Eine Auflösung
erzeugt eine neue Version mit Provenienz und Audit-Eintrag; ohne verfügbaren
Owner wird der Konflikt nicht automatisch aufgelöst.

---

## 14. Synchronisationsmodell

### Push

```text
Client → Sync Service
```

---

### Pull

```text
Client ← Sync Service
```

---

### Hybrid

Festgelegt als Sync-Architektur.

```text
Push + Pull
```

---

## 15. Offline Support

Pflicht:

```text
Arbeiten ohne Verbindung
```

---

Synchronisation erfolgt später.

---

## 16. Backup Modell

### Lokales Backup

Pflicht.

---

### Verschlüsseltes Backup

Optional.

---

Backup enthält:

```text
Ciphertext

Metadaten

Versionen
```

Backupobjekte müssen AES-256-GCM verwenden. Ein Backup enthält keine
Entschlüsselungsschlüssel im Klartext; die dafür vorgesehenen Credentials
bleiben ausschließlich beim Benutzer bzw. dessen entschlüsselungsfähigem
Client.

---

## 17. Recovery Modell

Kritischer Bestandteil.

---

## 18. Recovery Key

Bei Einrichtung erzeugt:

```text
Recovery Key
```

---

Beispiel:

```text
24 Wörter
```

ähnlich:

```text
Signal

1Password

Bitwarden
```

---

## 19. Trusted Recovery Contact

Optional.

---

Beispiel:

```text
Partner

Familienmitglied

Guardian
```

---

Kann Recovery unterstützen.

---

Hat keinen Zugriff auf Daten.

---

## 20. Schlüsselverlust

### Ohne Recovery Key

und

### Ohne autorisiertes Gerät

---

Ergebnis:

```text
Daten gelten als verloren
```

---

Dies ist bewusstes Zero-Knowledge Verhalten.

---

## 21. Metadatenmodell

Zero Knowledge bedeutet nicht:

```text
Keine Metadaten
```

---

Mögliche Metadaten:

```text
Opake Objekt-ID und Version

Kausale Referenz / monotone Sequenz

Ciphertext-Größe und Zeitstempel, falls für Sync/Versionierung erforderlich

Opake Geräte-ID, falls für Konfliktauflösung erforderlich
```

---

## 22. Metadatenminimierung

Pflicht:

```text
Keine FHIR Inhalte

Keine Dokumententitel

Keine Patienten- oder Medikationsnamen

Keine Dateinamen oder Klartext-Hashes
```

---

## 23. Consent Integration

Synchronisation erzeugt keinen Consent. Device Pairing erzeugt nur Device
Trust für eigene Geräte.

---

Pflichtpfad für eigene Geräte:

```text
Owner

↓

Device Trust

↓

Owner Data Access
```

Spätere Freigaben an Dritte verwenden einen getrennten Pflichtpfad:

```text
Owner

↓

Consent

↓

Third-Party Capability

↓

Delegated Data Access
```

---

## 24. Externe Sharing-Integration

Dieses RFC synchronisiert keine Familien-, Betreuer- oder Arztfreigaben.
Externe Freigaben folgen künftig [RFC-0020](0020-health-data-sharing-and-delegation.md)
und bauen auf einem vorhandenen, stabilen Multi-Device-System auf.

---

Falls ein späteres RFC Sharing-Events definiert, dürfen sie nur als eigene,
separat autorisierte Vertragsfamilie transportiert werden. Device Sync darf
diese Events weder erzeugen noch implizit in Device Trust umwandeln.

---

Besitzrechte werden nicht verändert.

---

## 25. Event Bus Integration

Gemäß RFC-0005.

Events:

```text
SYNC_STARTED

SYNC_COMPLETED

SYNC_FAILED

SYNC_CONFLICT

DEVICE_ADDED

DEVICE_REMOVED
```

---

## 26. Relay Service

Optional.

---

Darf verwalten:

```text
Routing

Push Events

Notifications
```

---

Darf niemals besitzen:

```text
Plaintext

Keys

Passwords
```

---

## 27. Managed Cloud

Separates Deployment-Modell.

Nicht Bestandteil dieses RFC.

Für Managed Cloud ist ein zusätzliches Review erforderlich.

---

## 28. Audit Anforderungen

Protokollieren:

```text
Device Enrollment

Recovery

Sync

Revocation

Conflict Resolution
```

---

## 29. Sicherheitsanforderungen

Pflicht:

```text
Ende zu Ende Verschlüsselung

Device Trust

Recovery Verfahren

Metadatenminimierung

Offline Betrieb

Key Rotation
```

---

## 30. Nicht zulässig

```text
Master Keys beim Betreiber

Passwort Recovery durch Cloud

Unverschlüsselte Backups

Cloud Pflicht
```

---

## 31. Zukünftige Erweiterungen

### Phase 1

```text
Own-Device Sync for one owner
```

---

### Phase 2

```text
Family Sync
nach RFC-0020
```

---

### Phase 3

```text
Cross Household Sharing
```

---

### Phase 4

```text
Federated Sync Nodes
```

---

## 32. Architekturentscheidung

Dieses RFC legt fest:

✅ Zero Knowledge Architektur

✅ User Owns The Keys

✅ Ende-zu-Ende Verschlüsselung

✅ QR Device Pairing

✅ Recovery Key

✅ Trusted Recovery Contacts

✅ Lokaler Betrieb bleibt möglich

✅ Metadatenminimierung

✅ Offline First

✅ Konfliktlösung

✅ Device Trust Modell

✅ Kein Betreiberzugriff auf Inhalte

### Ergänzende Storage- und Migrationsentscheidungen (2026-12-03)

- VitaFabric bleibt Eigentümer aller Gesundheitsdatenlogik; Storage-Backends
  sind austauschbare Ciphertext-Persistenz und Synchronisierung.
- Datenobjekte und Backupobjekte verwenden AES-256-GCM. Die SQLite-
  Referenzdatenbank darf ein etabliertes Verschlüsselungsverfahren mit
  Integritätsschutz verwenden; Auswahl und Artefaktschutz sind ein
  vorgeschaltetes Engineering-Gate.
- Synchronisierungs- und Versionsmetadaten bleiben minimiert und enthalten
  keine Gesundheitsinhalte oder Schlüssel.
- Ausschließlich entschlüsselungsfähige Clients migrieren Daten. Server- und
  Storage-Upgrades führen niemals implizite Inhaltsmigrationen aus.
- Binäre Gesundheitsdokumente werden als verschlüsselte Objekte gespeichert
  und über FHIR `DocumentReference` referenziert.
