# Event-Bus Alignment Report

## Maturity Model

| Level | Fähigkeit | Aktueller Status |
|---|---|---|
| 1 – Outbox | Persistenter Outbox-Eintrag bei Ressourcen-/Consent-/Backup-Ereignissen | Implementiert als verschlüsselter SQLite-Outbox-Eintrag |
| 2 – Replay | Persistierte Events nach Zeit/Typ/Stream replayen | Fehlt |
| 3 – Subscriptions | Abonnements, Zustellstatus, Dead Letter Queue | Fehlt |
| 4 – Full Event Bus | Registry, Delivery Guarantees, Retention, Monitoring, Remote Ready | Fehlt |

## Aktueller Stand

- `event_outbox` wird atomar mit Fachoperationen geschrieben.
- Payload enthält keine vollständige RFC-0017-Hülle.
- `event_id` ist UUIDv4 statt projectweit UUIDv7.
- Kategorie/Name/Version sind teilweise als `event_type` sichtbar.
- Kein Replay-/Retry-/DLQ-/Dedupe-/Retentionpfad.
- Keine JSON-Schemas oder Event-Registry.

## Fehlende Funktionen

- Maschinenlesbare JSON-Schemas für alle Producer
- `correlation_id`
- `event_category`, `event_name`, `event_version`, `timestamp`, `source`
- Dedupe über stabile Event-ID
- n/n-1 Consumer-Kompatibilität
- Replay-API und Autorisierung
- Retry und DLQ
- Retention
- Delivery-Metriken

## Roadmap

**P2:** Outbox-Hülle und Schemas ergänzen.

**P3:** Replay und DLQ implementieren.

**P4:** Subscriptions und Full-Transport optional erweitern.

Plugins, Cloud oder Distributed Replay sind nicht für den aktuellen Slice.
