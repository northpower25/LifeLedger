# RFC 0005: Event Bus Architecture

- Status: Draft
- Type: Architecture RFC
- Owner: Platform Core
Depends On: RFC-0002 Platform Core Architecture  
Depends On: RFC-0003 Identity & Consent Framework  
Depends On: RFC-0004 Capability & Permission Model  
Blocks: RFC-0006, RFC-0007, RFC-0010, RFC-0011

---

## 1. Zusammenfassung

Dieses RFC definiert den plattformweiten Event Bus der LifeLedger Plattform.

Der Event Bus ermöglicht die lose Kopplung zwischen:

```text
LifeLedger
VitaFabric
LifeWeaver
Plugins
Integrationen
Deployment-Komponenten
```

Der Event Bus ist Bestandteil des Core Runtime.

Der lokale Event Bus bleibt unabhängig von Netzwerk und NOSTR. Ein optionaler
Marmot-Sync-Adapter ist ein separater Consumer/Producer und ersetzt weder den
lokalen Bus noch dessen Autorisierungs-, Persistenz- und Auditpflichten.
Lokale Events enthalten keine Gesundheitsinhalte; die Übertragung fachlicher
Sync-Objekte benötigt einen eigenen versionierten VitaFabric-Vertrag.
Ein Zwei-Windows-Testclient überträgt bereits synthetische Patientenressourcen;
dies ist kein vollständiger fachlicher Event-Store und keine Freigabe für
echte Gesundheitsdaten. Der vorgeschlagene getrennte VitaFabric-Event-Store
mit Kausalität und Replay ist in
[RFC-0021](0021-causal-versioning-and-time-evidence.md) beschrieben;
zum Transport siehe [RFC-0010A](RFC-0010A-NOSTR-SYNC.md).

Er stellt sicher:

- Entkopplung von Komponenten
- Erweiterbarkeit
- Auditierbarkeit
- Pluginfähigkeit
- Synchronisationsunterstützung
- Reaktionsfähigkeit auf Änderungen

---

## 2. Ziele

### Ziele

```text
Lose Kopplung

Asynchrone Verarbeitung

Erweiterbarkeit

Auditierbarkeit

Offline-Fähigkeit

Event Replay

Plugin Integration
```

---

### Nichtziele

```text
Message Broker Cluster

Enterprise Service Bus

Cloud-Abhängigkeit

Externe MQ Pflicht
```

---

## 3. Architekturprinzipien

### Local First

Der Event Bus muss lokal funktionieren.

Keine Netzwerkverbindung erforderlich.

---

### Event Driven

Komponenten fragen nicht regelmäßig Daten ab.

Stattdessen werden Änderungen publiziert.

---

### Immutable Events

Events dürfen nach Veröffentlichung nicht verändert werden.

---

### Auditability

Jedes Event muss nachvollziehbar sein.

---

## 4. Architekturübersicht

```text
LifeLedger

      ↓

   Event Bus

      ↓

┌───────────────┐
│ VitaFabric    │
│ Plugins       │
│ Integrationen │
│ LifeWeaver    │
└───────────────┘
```

---

## 5. Event Struktur

Jedes Event besitzt einen Standardaufbau.

```json
{
  "event_id": "evt_001",
  "event_category": "fhir",
  "event_name": "created",
  "event_version": 1,
  "event_type": "fhir.created.v1",
  "timestamp": "2027-01-01T10:00:00Z",
  "source": "vitafabric",
  "subject": "opaque-resource-id"
}
```

---

## 6. Event Kategorien und Namensschema

Jedes Event MUSS eine Kategorie, einen Namen und eine eigene Schema-Version
angeben. Das kanonische Routing-Schema ist
`<category>.<name>.v<version>`; alle Segmente sind kleingeschriebene
ASCII-Bezeichner mit Punkttrennung: Kategorie `[a-z][a-z0-9_]*`, Name
`[a-z][a-z0-9_]*`, Version positive Ganzzahl. Diese Felder entsprechen den logischen
Werten `EVENT_CATEGORY`, `EVENT_NAME` und `EVENT_VERSION`; im JSON-Envelope
werden sie als `event_category`, `event_name` und `event_version` serialisiert.
Eventnamen sind stabil und beschreiben vergangene Fakten, nicht Befehle.

```json
{
  "event_category": "consent",
  "event_name": "revoked",
  "event_version": 1,
  "event_type": "consent.revoked.v1"
}
```

`event_type` wird deterministisch aus Kategorie, Name und Version gebildet.
Die drei Quellfelder bleiben im Envelope verfügbar; die Versionierung eines
Eventtyps ist unabhängig von der Event-Bus-Implementierung. Eine inkompatible
Schemaänderung erfordert eine neue Version. Ein Consumer MUSS unbekannte
Versionen sicher ablehnen oder in eine Dead-Letter-Queue leiten; er darf sie
nicht stillschweigend als kompatibel behandeln.

Standardkategorien sind `identity`, `consent`, `household`, `fhir`, `import`, `backup`,
`sync`, `plugin`, `security`, `ai` und `application`. Der jeweilige Owner aus
§16 registriert Namen innerhalb seiner Kategorie. Die kanonischen Routen
für bestehende Events sind:

| Bestehender Name | Kanonischer Eventtyp |
|---|---|
| `ROLE_GRANTED` | `identity.role_granted.v1` |
| `ROLE_REVOKED` | `identity.role_revoked.v1` |
| `CONSENT_REVOKED` | `consent.revoked.v1` |
| `CONSENT_GRANTED` | `consent.granted.v1` |
| `FHIR_CREATED` | `fhir.created.v1` |
| `FHIR_UPDATED` | `fhir.updated.v1` |
| `USER_CREATED` | `identity.user_created.v1` |
| `BACKUP_CREATED` | `backup.created.v1` |
| `PROVIDER_CONSENT_GRANTED` | `consent.provider_consent_granted.v1` |
| `PROVIDER_CONSENT_REVOKED` | `consent.provider_consent_revoked.v1` |
| `EMBEDDING_PURGED` | `ai.embedding_purged.v1` |

Events enthalten keine Gesundheitsinhalte, Passwörter, Schlüssel oder
Secrets. Ressourcenzugriffe referenzieren nur opake IDs und erfordern bei
Auflösung erneut Identity-, Consent- und Capability-Prüfung.

---

## 7. Identity Events

```text
USER_CREATED
USER_UPDATED
USER_DISABLED
USER_DELETED

DEVICE_REGISTERED
DEVICE_REMOVED

ROLE_GRANTED
ROLE_REVOKED
```

---

## 8. Consent Events

```text
CONSENT_GRANTED

CONSENT_UPDATED

CONSENT_REVOKED

PROVIDER_CONSENT_GRANTED

PROVIDER_CONSENT_REVOKED
```

---

## 9. Household Events

```text
HOUSEHOLD_CREATED

MEMBER_ADDED

MEMBER_REMOVED

ROLE_CHANGED
```

---

## 10. FHIR Events

VitaFabric ist Owner dieser Events.

```text
FHIR_CREATED

FHIR_UPDATED

FHIR_DELETED
```

---

### Beispiel

```text
Observation erstellt

↓

FHIR_CREATED

↓

Dashboard aktualisiert
```

---

## 11. Import Events

```text
IMPORT_STARTED

IMPORT_COMPLETED

IMPORT_FAILED

IMPORT_CONFLICT
```

---

## 12. Synchronisations Events

```text
SYNC_STARTED

SYNC_COMPLETED

SYNC_CONFLICT

SYNC_FAILED
```

---

## 13. Plugin Events

```text
PLUGIN_INSTALLED

PLUGIN_ENABLED

PLUGIN_DISABLED

PLUGIN_UPDATED

PLUGIN_REMOVED
```

---

## 14. Security Events

```text
LOGIN_SUCCESS

LOGIN_FAILED

MFA_CHALLENGE

EMERGENCY_ACCESS

PERMISSION_DENIED
```

---

## 15. AI Events

LifeWeaver nutzt eigene Eventtypen.

```text
AI_REQUEST

AI_RESPONSE

AI_PROVIDER_SELECTED

AI_PROVIDER_FAILED

EMBEDDING_PURGED
```

---

## 16. Event Ownership

### VitaFabric

Verantwortlich für:

```text
FHIR

Import

Sync
```

---

### LifeLedger

Verantwortlich für:

```text
UI

Workflow

Navigation
```

---

### LifeWeaver

Verantwortlich für:

```text
AI

MCP

Provider Events
```

---

### Platform Core

Verantwortlich für:

```text
Identity

Consent

Audit

Security

Backup
```

---

## 17. Event Persistenz

### Pflicht

Events werden lokal gespeichert.

---

### Standard

```text
SQLite Event Store
```

---

### Vorteile

```text
Replay

Audit

Recovery

Debugging
```

---

## Delivery Guarantees

Für registrierte dauerhafte Events gilt als Entwurfsvertrag mindestens
einmalige Zustellung: Änderung und Outbox-Eintrag werden in derselben Transaktion
persistiert; der Dispatcher bestätigt erst nach dauerhaft gespeichertem
Consumer-Ergebnis. Ein Absturz kann Duplikate verursachen. Consumer müssen
`event_id` dauerhaft und transaktional deduplizieren und Seiteneffekte
idempotent ausführen. Externe Seiteneffekte erfordern eigene
Idempotenzschlüssel; Exactly-once ist nicht garantiert.

Reihenfolge gilt nur je explizit definiertem Stream und Sequenznummer, nicht
global. Fehlgeschlagene Zustellung wird begrenzt wiederholt und danach sichtbar
in eine geschützte DLQ verschoben; Kapazitätsgrenzen und Retry-Parameter sind
vor Implementierung festzulegen. Volle Outbox oder fehlende Auditpersistenz
führt bei Pflicht-Events zum Abbruch der auslösenden Transaktion. Widerruf
wird synchron am Datenzugriff durchgesetzt, nicht durch Event-Auslieferung.

## Event Retention

Events sind kein Ersatz für das verpflichtende Audit. Audit, Replay, Debugging
und Sync haben getrennte Zwecke, Zugriffsrechte und Fristen. Das vorgeschlagene
Modell speichert nur datensparsame Envelope- und Statusdaten verschlüsselt;
auch opake IDs können personenbezogen sein. Replay erfordert erneute
Autorisierung und berücksichtigt Widerruf und Lösch-Tombstones. Debugdaten
werden nicht für unbegrenzte Diagnose gesammelt. Archivierung darf Schutz,
Löschfristen und Zugriffsprüfung nicht umgehen; Backup-Restore wendet
Löschmarkierungen vor Freigabe an. Sind Retention oder Löschpflichten nicht
geklärt, wird die jeweilige Funktion nicht freigegeben.

| Kategorie | Aufbewahrung, Archivierung und Löschung |
| --- | --- |
| Normale Events | Für benötigten Replay; Frist und geschütztes Archiv offen, danach kontrolliert löschen. |
| Audit Events | Getrenntes verpflichtendes Audit; Frist und Löschverfahren offen, kein Ersatz durch normale Events. |
| Sync Events | Erst für spätere Synchronisierung; Frist, Tombstones und Archivierung vor deren Freigabe festlegen. |
| Security Events | Zweckgebunden und zugriffsbeschränkt; Frist, Archivierung und Löschung offen. |

Konkrete Fristen, rechtliche Grundlage, Archivformat, Speicherobergrenzen,
Tombstone-Lebensdauer und Verhalten bei offline Replikaten sind noch offen;
keine unbegrenzte Speicherung aus dieser Skizze ableiten. Ausgelagerte
Kopien können nicht zuverlässig zurückgerufen werden.

## Slice Event Set

Der erste Slice registriert `FHIR_CREATED`, `FHIR_UPDATED`, `CONSENT_GRANTED`,
`CONSENT_REVOKED`, `USER_CREATED` und `BACKUP_CREATED` mit den kanonischen
Typen aus §6. Schemas, Ereignisgrenzen, Consumer und atomare Verarbeitung sind
noch auszuarbeiten; insbesondere ist ein Backup-Erfolg nicht gleichbedeutend
mit einem erfolgreich geprüften Restore.

## 18. Event Replay

Das System muss Events erneut abspielen können.

---

### Beispiele

```text
Plugin Neuinstallation

Dashboard Wiederaufbau

Sync Recovery
```

---

## 19. Event Prioritäten

### Critical

```text
CONSENT_REVOKED

EMERGENCY_ACCESS
```

---

### High

```text
FHIR_CREATED

FHIR_UPDATED
```

---

### Normal

```text
USER_UPDATED

PLUGIN_UPDATED
```

---

### Low

```text
UI_REFRESH
```

---

## 20. Event Versionierung

Jeder Eventtyp besitzt:

```text
Version
Schema
Migration
```

---

### Beispiel

```text
FHIR_CREATED

v1
v2
v3
```

---

## 21. Event Security

### Pflichtfelder

```text
Source
Timestamp
Version
Event ID
```

---

### Verboten

Events dürfen niemals enthalten:

```text
Passwörter

Recovery Keys

Private Keys

Secrets
```

---

## 22. Event Berechtigungen

Veröffentlichung und Konsum erfordern Capabilities.

Beispiele:

```text
FHIR_CREATED

READ_OBSERVATION
```

---

```text
CONSENT_REVOKED

MANAGE_CONSENT
```

---

## 23. Plugin Integration

Plugins abonnieren Events.

---

### Beispiel

```text
Medication Dashboard

↓

FHIR_CREATED

↓

Aktualisierung
```

---

### Beispiel

```text
Garmin Connector

↓

IMPORT_COMPLETED

↓

Statistik aktualisieren
```

---

## 24. Offline Verhalten

Pflicht:

```text
Events funktionieren ohne Internet
```

---

Nicht zulässig:

```text
Cloud Broker erforderlich
```

---

## 25. Fehlerbehandlung

### Retry

Nicht kritische Events erhalten Retry.

---

### Dead Letter Queue

Fehlgeschlagene Events werden separat gespeichert.

```text
Dead Letter Store
```

---

## 26. Audit Anforderungen

Jedes Event protokolliert:

```text
Quelle

Ziel

Zeit

Status

Korrelation
```

---

## 27. Monitoring

Bereitzustellende Kennzahlen:

```text
Events pro Minute

Queue Länge

Fehlerrate

Replay Anzahl
```

---

## 28. API

### Publish

```text
publish(event)
```

---

### Subscribe

```text
subscribe(type)
```

---

### Replay

```text
replay(start,end)
```

---

### Query

```text
query(filters)
```

---

## 29. Sicherheitsanforderungen

Pflicht:

```text
Offline Betrieb

Persistenz

Audit

Replay

Versionierung

Dead Letter Queue
```

---

## 30. Architekturentscheidung

Dieses RFC legt fest:

✅ Plattformweiter Event Bus

✅ Local-First Betrieb

✅ Persistenter Event Store

✅ Event Replay

✅ Event Versionierung

✅ Audit Pflicht

✅ Plugin Subscription Modell

✅ VitaFabric Event Ownership

✅ Consent Events

✅ Security Events

✅ Offline Funktionalität
