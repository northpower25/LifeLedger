# Shared Personal Information Services

- Version: 0.1
- Status: `DRAFT / PROPOSED — contract/OpenAPI/fixture inputs; not a complete DEL-002 acceptance package`
- Deliverables: `DEL-001`; partial `DEL-002` design inputs
- Decision: proposed [ADR-0008](../../../adr/0008-proposed-shared-personal-information-services.md)
- Trace: `SHARED-001..044`, `GAP-P2-001/002/003`

## 1. Service ownership

Contacts, Calendar and Tasks are independent services with stable IDs
`contacts`, `calendar` and `tasks`. Office is their primary UI and is not an
owner, policy authority, schema authority or key owner. A client obtains only
the service contract and capabilities it needs.

| Concern | Contacts | Calendar | Tasks |
| --- | --- | --- | --- |
| Root object | person or organization contact | event series/instance | task or subtask |
| Schema | `contacts.contact.v1` | `calendar.event.v1` | `tasks.task.v1` |
| Contract | [Contacts Draft](../../../specifications/contracts/drafts/contacts-service-v1.md) | [Calendar Draft](../../../specifications/contracts/drafts/calendar-service-v1.md) | [Tasks Draft](../../../specifications/contracts/drafts/tasks-service-v1.md) |
| Primary owner | Contacts Service | Calendar Service | Tasks Service |
| Primary UI | Office | Office | Office |

## 2. Common object envelope

Every mutable object uses a service-owned envelope:

```json
{
  "service_id": "contacts",
  "schema": "contacts.contact.v1",
  "object_id": "01J...opaque",
  "revision": "opaque-revision",
  "owner_id": "owner-ref",
  "created_at": "RFC3339",
  "updated_at": "RFC3339",
  "capability_epoch": "epoch-ref",
  "visibility_class": "private",
  "tombstone": false
}
```

The service-specific fields defined by each Draft are serialized at the same
object level. They are omitted independently in partial views. This avoids
turning the administrative envelope into a second, untyped payload model.

Timestamps describe local/API facts, not causal security authority. Causal
parents or vector metadata are additive and versioned where the domain needs
them.

## 3. Cross-domain references

Permitted reference fields contain an opaque identifier and local relation
metadata. They do not embed the target:

```json
{
  "domain_id": "vitafabric",
  "object_id": "opaque-resource-id",
  "relation_type": "related-health-resource",
  "revision": "optional-etag",
  "purpose": "medical-coordinate",
  "visibility_class": "private"
}
```

| Reference target | Stored in referring service | Resolution authority |
| --- | --- | --- |
| Contact -> contact | other contact ID/reference | Contacts Service |
| Event/task -> Contact participant/assignee | Contact ID plus display snapshot class, if approved | Contacts Service |
| PIM -> Medical resource | opaque VitaFabric reference | VitaFabric only |
| PIM -> Messenger thread/account | opaque Messenger reference | Messenger only |
| PIM -> document | opaque Document Safe or VitaFabric reference | owning document domain |
| PIM -> attachment | blob reference only, no blob bytes in event/task | Blob/Document owner |

Display snapshots, when allowed, must be minimized, revisioned and treated as
non-authoritative. A reference never grants access. Dereference rechecks identity,
purpose, capability and object policy.

## 4. API conventions

Initial proposal only:

```text
GET/POST/PATCH/DELETE /platform/{service}/v1/{collection}
GET/POST              /platform/{service}/v1/{collection}/{id}/invites
POST                  /platform/{service}/v1/{collection}/{id}/operations
GET                   /platform/{service}/v1/changes?cursor=...
GET                   /platform/{service}/v1/capabilities
```

Every write accepts an expected revision or idempotency key. Unknown major
versions, unsupported field versions and stale capabilities fail closed.
List/search must enforce field filtering before returning counts or cursor
tokens. The proposal uses `404` for inaccessible/unknown objects and `403` only
for a visible resource where a field or operation is denied. Error responses
must be indistinguishable for hidden objects and use the common schema in the
[PIM OpenAPI draft](../../../specifications/contracts/drafts/openapi/shared-pim-v1.yaml).

## 5. Capability matrix

| Capability | Contacts | Calendar | Tasks | Notes |
| --- | --- | --- | --- | --- |
| `list` | X | X | X | field-filtered, no hidden count |
| `read` | X | X | X | object/field scope |
| `create` | X | X | X | no implicit share |
| `update` | X | X | X | field and revision scope |
| `delete/tombstone` | X | X | X | domain retention policy |
| `search` | X | X | X | same leakage constraints |
| `invite` | X | X | X | actor/object/scope bound |
| `share.field` | X | X | X | future grant vocabulary |
| `accept/delegate` | selected | selected | selected | role rules |
| `resolve.reference` | X | X | X | delegated to target domain |
| `subscribe` | X | X | X | minimized event envelope |
| `backup/export` | X | X | X | explicit step-up/policy |

Manifest declaration requests a capability; it does not grant it.

## 6. Event contracts

PIM-specific events use the approved First-Slice bus envelope. A domain event
may add a future registered category only through reviewed event-contract
governance; this draft therefore uses the existing `application` category:

```json
{
  "event_id": "01J...UUIDv7",
  "event_category": "application",
  "event_name": "updated",
  "event_version": 1,
  "event_type": "application.updated.v1",
  "timestamp": "2026-12-20T00:00:00Z",
  "source": "contacts",
  "subject": "opaque-object-id",
  "correlation_id": "opaque-operation-id",
  "payload": {
    "service_id": "contacts",
    "schema": "contacts.contact.v1",
    "domain_operation": "contacts.contact.updated",
    "revision": "opaque",
    "changed_fields": ["field-class-not-value"],
    "tombstone": false
  }
}
```

Allowed local bus content is minimized to IDs, schema/version, operation and
changed-field names that are not sensitive. Events contain no health payload,
contact address, note, appointment detail, task title, document name,
attachment, secret or private key.

## 7. Search and metadata minimization

Search indexes are per service and security context. A candidate denied at field
or object level is removed before ranking, highlighting, facet counts and
cursor creation. Index snapshots, caches and diagnostics obey the same
retention as the searchable object or are discarded on revoke. Remote storage
does not receive search terms or plaintext titles.

## 8. Offline conflict policy

| Service | Auto-merge candidates | Manual conflict candidates |
| --- | --- | --- |
| Contacts | unrelated fields, additive communication channels if unique | duplicate merge, destructive same-field edit, identity verification change |
| Calendar | attendee response from distinct attendee, unrelated local metadata | series/instance overlap, timezone or recurrence, title/detail with separate epochs |
| Tasks | distinct checklist items, delegated actor acknowledgement | status/completion, deletion, reassignment or due-time races |

Conflicting operations preserve both causal candidates and are quarantined for
user resolution. Consumers do not silently select the newest wall-clock value.

## 9. Privacy and security boundary

- No private `nsec` in Contacts.
- LifeLedger login TOTP remains in the Identity Service; only external-credential
  TOTP data may be considered Password Safe content.
- No medical payload in Calendar or Tasks.
- No task/chat/appointment title in notification or remote metadata.
- No implicit family, employer, contact or Messenger relation capability.
- No direct app/plugin storage, key or network access.
- Tombstone metadata is minimized and retained only for dedupe/revocation.
- Restore replays revocation/tombstone checks before exposing an object.

## 10. Positive and negative acceptance matrix

| Test | Expected result |
| --- | --- |
| Office reads authorized Contact fields | only fields in the grant are returned |
| Medical creates opaque task reference to own resource | Task stores only reference metadata |
| Unknown caller searches PIM data | no result, count or cursor leak |
| Calendar attendee is accepted | busy/free only unless separately granted |
| Contact with multiple `npub` values | independent verification/validity states |
| Private `nsec` in Contact payload | schema rejection and no log echo |
| Medical payload field copied into Task payload | schema/contract rejection of the undeclared or explicit payload |
| User-authored text appears to contain medical content | not automatically classified or denied; DLP/content policy remains OPEN_DECISION |
| Concurrent field updates | service rule produces merge or explicit conflict |
| stale invite after revocation | denied/idempotently replayed |
| stale backup contains deleted object | authority available: tombstone wins; no authority: restore remains quarantined |
| cloud adapter inspected | ciphertext and allowlisted operational metadata only |

## 11. Open decisions

| Decision | Priority | Options | Owner |
| --- | --- | --- | --- |
| API transport and route namespace | P1 | local HTTP/IPC/RPC facade | API owner |
| physical store topology | P0 | shared with logical isolation / separate stores | Architecture + Security |
| display snapshot policy | P1 | none / TTL reference cache | domain owners + Privacy |
| contact duplicate/merge authority | P1 | service-only / user-assisted | Contacts owner |
| EOL and downgrade policy | P0 | negotiated major / strict simultaneous | Platform owner |
| backup manifest shape | P0 | per-domain segments / monolithic signed manifest | Storage owner |
| field audit vocabulary | P1 | field names / coarse operation only | Privacy + Security |

## 12. DEL-002 evidence boundary

This package supplies service models, capability/event constraints, illustrative
payloads and a draft OpenAPI. It does not provide executable contract tests,
accepted schemas, a frozen event category/owner registration or an approved
compatibility profile. Those remain required before `DEL-002` can be called
complete.
