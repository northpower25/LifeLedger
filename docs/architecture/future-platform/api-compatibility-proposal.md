# Platform API, Schema and Format Compatibility Proposal

- Version: 0.1
- Status: `DRAFT / PROPOSED`
- Deliverable: `DEL-010`
- Trace: `OAD-PLAT-012`, `BASE-012`, `MAP-015`, `GAP-P2-009`

## 1. Scope

Compatibility applies independently to:

- HTTP/IPC API major and additive minor versions;
- OpenAPI request/response and error models;
- domain object and event schema;
- plugin manifest and WIT host interface;
- encryption/backup/restore and configuration formats;
- client capability negotiation and downgrade behavior.

The existing First Offline Slice `/api/v1` remains authoritative for its
approved scope. New domain namespaces and majors are additive proposals; they
do not replace v1.

## 2. Version policy

| Change | Version action |
| --- | --- |
| optional field, operation or event consumers may ignore | new minor/additive schema version |
| optional semantic capability with negotiated feature | capability/version advertisement |
| required field, changed meaning, enum narrowing, removed field/route | new major |
| key/wrapper/ciphertext/backup read semantics changed | new format major plus legacy-read plan |
| event consumer behavior changed for old payload | new event version |
| manifest/WIT host import changed incompatibly | new manifest/WIT major |

Unknown major versions are denied by default. Unknown additive fields are
preserved or explicitly rejected under the chosen strictness profile; never
silently reinterpreted.

## 3. Consumer negotiation

A client presents:

```json
{
  "api_major": 1,
  "service_schemas": {
    "contacts": "contacts.contact.v1"
  },
  "event_versions": ["application.created.v1", "application.updated.v1", "application.deleted.v1"],
  "capabilities": ["contacts.read.fields.v1"]
}
```

The server/host returns supported major ranges, deprecations, minimum client
security version and a deterministic incompatibility error. Negotiation never
grants access; policy is checked on every call.

## 4. API breaking-diff gate

Generated OpenAPI and compatibility tests must detect:

- route/operation removal;
- request requiredness or type narrowing;
- response field removal/change;
- status/error shape change;
- auth and capability requirement change;
- pagination/cursor semantics;
- idempotency and replay behavior;
- domain event or schema version drift.

An intentional break requires a new major, migration/adapter, EOL window,
downgrade policy, release note and owner approval.

## 5. Legacy client and cached state

- Every request is revalidated against current policy and server version.
- A cached grant, invite or field projection is not authoritative.
- Old clients may receive only explicitly supported fields and operations.
- A stale client cannot bypass a new revoke, tombstone or key epoch.
- Downgrade is permitted only to a previously verified, supported state; secrets,
  schema and format remain compatible or migration rollback is atomic.
- Offline clients are told which actions are pending and which policy/version
  requires reconnect/upgrade.

## 6. Backup/config compatibility

Each format has:

- immutable format major;
- explicit legacy reader decision;
- checksummed manifest;
- key wrapper and domain version map;
- tested old->new and interruption/rollback paths;
- no silent destructive normalization;
- a documented EOL and reset exception approved by Owner/Security.

A reader may recognize an old encrypted format without automatically importing
or reactivating stale revocation state.

## 7. Deprecation

Deprecation declares:

- affected API/schema/event/manifest/backup format;
- replacement;
- first deprecated and final supported release;
- clients/platforms affected;
- migration tool/adaptor;
- security fixes that cannot be preserved on the old major;
- observed telemetry without sensitive identifiers.

Time alone does not revoke a legacy offline format; a policy, safe read path and
documented user decision are required.

## 8. Test matrix

| Test | Expected |
| --- | --- |
| old v1 Medical client -> unchanged v1 response | compatible |
| new client -> unknown service major | explicit fail |
| old PIM client -> new field-only minor | compatible, ignored/preserved according to profile |
| old event consumer -> new event major | explicit route/reject, no side effect |
| stale invite/capability -> current policy | current deny/revocation wins |
| old encrypted backup -> accepted reader | validation and revocation reconciliation |
| interrupted migration/downgrade | previous verified active state retained |
| plugin unknown WIT major | unsupported, no native fallback |

## 9. Open decisions

- route namespace finalization;
- support/EOL windows per platform and client;
- negotiated strict vs preserve-unknown-field semantics;
- backup v3 compatibility strategy;
- downgrade support for encrypted stores;
- generated compatibility tool and CI location.

## 10. Gate

`DEL-010` remains `BLOCKED_FOR_IMPLEMENTATION` until a responsible API owner
accepts the support matrix and exact test tooling. This proposal does not
authorize breaking changes.
