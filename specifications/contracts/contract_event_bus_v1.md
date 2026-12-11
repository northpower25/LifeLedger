# Event Bus Contract

Version: 1.0

Status: Approved For First Offline Slice

Owner: Platform Core

Related Contracts:

- Security Contract
- API Contract
- Patient Contract
- DocumentReference Contract
- MedicationStatement Contract

---

# Purpose

This contract defines:

- Event architecture
- Event schemas
- Event lifecycle
- Event ownership
- Event versioning
- Event persistence
- Event replay
- Event security

The Event Bus is the canonical communication mechanism between:

```text
LifeLedger
VitaFabric
LifeWeaver
Core Runtime
Plugins
Applications
Integrations
```

The Event Bus is not optional.

All inter-component communication should prefer events over direct coupling wherever practical. 

---

# Goals

Required

```text
Loose Coupling

Local First

Replay Support

Auditability

Version Stability

Plugin Extensibility

Observability
```

---

# Non Goals

Not intended to become:

```text
Enterprise Service Bus

Cloud Message Broker

Distributed Event Fabric

Third Party Dependency
```

Local operation is mandatory. 

## Proposed sync boundary

The approved V1 contract remains local. A future NOSTR transport is an
optional adapter, not a replacement for the local bus or its delivery,
authorization and audit requirements. The proposed two-Windows Marmot/MLS
experiment targets synthetic Patient records only; it does not approve
distributed replay, health-data payloads in the local bus, or real health-data
synchronization. A separately versioned sync contract and security review
are required for the proposed Patient data path.
See [RFC-0010A](../../rfc/RFC-0010A-NOSTR-SYNC.md).

---

# Architectural Principles

## Local First

Event processing must work:

```text
without Internet
without cloud
without sync service
```

---

## Immutable Events

Published events cannot be modified.

If data changes:

```text
New Event
```

must be created.

---

## Event Driven

Components react to events.

Avoid polling whenever possible.

---

## Replayable

Every persisted event must support replay.

---

## Auditable

Every event must be traceable.

---

# Ownership Model

## Platform Core

Owns:

```text
Identity Events

Consent Events

Security Events

Audit Events
```

---

## VitaFabric

Owns:

```text
FHIR Events

Import Events

Sync Events

Storage Events
```

---

## LifeLedger

Owns:

```text
Workflow Events

UI Events

Navigation Events
```

---

## LifeWeaver

Owns:

```text
AI Events

MCP Events

Provider Events
```



---

# Event Envelope

Every event MUST follow this structure.

```json
{
  "event_id": "",
  "event_category": "",
  "event_name": "",
  "event_version": 1,
  "event_type": "",
  "timestamp": "",
  "source": "",
  "subject": "",
  "correlation_id": "",
  "payload": {}
}
```

---

# Required Fields

## event_id

Type

UUIDv7

Required

Yes

Unique

Globally

---

## event_category

Examples

```text
identity
consent
fhir
plugin
security
ai
application
```

---

## event_name

Examples

```text
created
updated
deleted
revoked
```

---

## event_version

Integer

Required

Yes

---

## timestamp

ISO 8601 UTC

Required

Yes

---

## source

Component owner.

Examples

```text
vitafabric
identity
lifeledger
lifeweaver
plugin
```

---

## subject

Opaque identifier.

Never patient content.

---

# Event Naming Convention

Format

```text
category.name.v{version}
```

Example

```text
fhir.created.v1

consent.revoked.v1

plugin.installed.v1
```

Required.



---

# Event Categories

## Identity

```text
USER_CREATED
USER_UPDATED
USER_DISABLED
USER_DELETED

DEVICE_REGISTERED
DEVICE_REMOVED
```

---

## Consent

```text
CONSENT_GRANTED
CONSENT_UPDATED
CONSENT_REVOKED
```

---

## Security

```text
LOGIN_SUCCESS
LOGIN_FAILED
PERMISSION_DENIED

EMERGENCY_ACCESS
```

---

## FHIR

```text
FHIR_CREATED
FHIR_UPDATED
FHIR_DELETED
```

---

## Import

```text
IMPORT_STARTED
IMPORT_COMPLETED
IMPORT_FAILED
IMPORT_CONFLICT
```

---

## Sync

```text
SYNC_STARTED
SYNC_COMPLETED
SYNC_FAILED
SYNC_CONFLICT
```

---

## Plugin

```text
PLUGIN_INSTALLED
PLUGIN_ENABLED
PLUGIN_DISABLED
PLUGIN_REMOVED
```

---

## AI

```text
AI_REQUEST
AI_RESPONSE
AI_PROVIDER_FAILED
```



---

# Event Persistence

Mandatory

```text
Persistent Event Store
```

Default

```text
SQLite
```

Future providers possible.

---

# Retention

Minimum

```text
90 Days
```

Recommended

```text
365 Days
```

Administrative configuration allowed.

---

# Event Replay

Supported Operations

```text
Replay Single Event

Replay Time Range

Replay Event Type

Replay Resource Stream
```

---

Replay requires authorization.

---

# Event Ordering

Within one stream:

```text
Ordering Preserved
```

Across all streams:

```text
Not Guaranteed
```

Consumers must not depend on global ordering.

---

# Event Delivery Guarantees

Minimum Guarantee

```text
At Least Once
```

Consumers must be idempotent.

Duplicate events are possible.

---

# Event Deduplication

Consumers use

```text
event_id
```

for deduplication.

---

# Dead Letter Queue

Required.

Failed Events →

```text
Dead Letter Queue
```

Stored separately.

---

DLQ Entry

```json
{
  "event_id": "",
  "error": "",
  "attempt_count": 0
}
```

---

# Retry Strategy

Default

```text
3 retries
```

Configurable.

---

# Event Security

Events must never contain:

```text
Passwords

Patient Documents

Private Keys

Secrets

Recovery Keys

Authentication Tokens
```

Required

```text
Opaque IDs

Metadata

References
```

【1-a37742】

---

# Consent Enforcement

Event publication does not bypass:

```text
Consent

Capabilities

Identity
```

Consumers must re-check authorization before data access.

---

# Capability Requirements

Event Subscription

```text
EVENT_SUBSCRIBE
```

---

Event Publishing

```text
EVENT_PUBLISH
```

---

Replay

```text
EVENT_REPLAY
```

---

Administrative access

```text
EVENT_ADMIN
```

Capability enforcement follows platform security contracts. 

---

# Plugin Rules

Plugins may:

```text
Subscribe
Publish
Replay
```

only through Host APIs.

Plugins must never access:

```text
Event Store Database Directly
```



---

# Event Bus APIs

Publish

```text
publish(event)
```

---

Subscribe

```text
subscribe(event_type)
```

---

Replay

```text
replay(start,end)
```

---

Query

```text
query(filters)
```

---

# Monitoring

Required Metrics

```text
Events Published

Events Consumed

Queue Length

Retry Count

DLQ Count

Replay Count

Error Rate
```

---

# Audit Requirements

Every event operation records:

```text
event_id

timestamp

actor

action

result
```

Audit records remain separate from events.

---

# Recovery Requirements

Event Store must support:

```text
Backup

Restore

Replay After Restore
```

Recovery tests mandatory.

---

# Synthetic Test Dataset

Minimum

```text
100 Events
```

Covering:

```text
FHIR

Consent

Identity

Plugin

Security
```

Events.

No real data.

---

# Mandatory Positive Tests

```text
Publish Event

Consume Event

Replay Event

Replay Stream

Retry Handling

DLQ Handling
```

---

# Mandatory Negative Tests

```text
Invalid Schema

Unknown Version

Corrupt Event

Missing Fields

Unauthorized Replay

Unauthorized Subscribe
```

---

# Performance Targets

Local Publish

```text
<50 ms
```

---

Local Consume

```text
<50 ms
```

---

Replay 1,000 Events

```text
<5 seconds
```

---

# Future Extensions

Reserved For

```text
Cross Device Sync

Relay Events

Cloud Events

Distributed Replay
```

Not part of V1.



---

# Forbidden

Forbidden

```text
Cloud Required Event Bus

Mutable Events

Direct Plugin Event Store Access

Event Payloads Containing Secrets

Consent Bypass Through Events

Health Documents Embedded In Events
```

---

# Definition Of Done

Event Bus implementation is compliant when:

- Local operation works
- Persistence works
- Replay works
- Audit works
- Capability enforcement works
- DLQ works
- Retry works
- Security requirements met
- Synthetic event suite passes
- Backup/Restore verified

---

# Anhang: NOSTR-Testsync (nicht Teil des lokalen Event-Bus)

Der Patienten-Sync-Testvertrag `lifeledger.patient.v1` ist von diesem lokalen
Event-Bus-Vertrag getrennt, überträgt ausschließlich synthetische Daten über
Marmot und ist in `docs/implementation/nostr-zwei-rechner-test.md` beschrieben.
Lokale Events bleiben frei von Gesundheitsdaten und Secrets.
