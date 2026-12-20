# Tasks Service Contract Draft

- Version: 0.1
- Status: `DRAFT — NOT APPROVED`
- Service ID: `tasks`
- Schema: `tasks.task.v1`
- Proposed API: `/platform/tasks/v1`
- Related: [ADR-0008](../../../adr/0008-proposed-shared-personal-information-services.md),
  [Shared PIM Services](../../../docs/architecture/future-platform/shared-personal-information-services.md)

## 1. Ownership and scope

Tasks owns task trees, assignment, delegation, status, due time, recurrence and
collaboration. Medical tasks may originate from a health workflow but the
service stores no unreviewed medical payload.

## 2. Model

```json
{
  "service_id": "tasks",
  "schema": "tasks.task.v1",
  "object_id": "tsk_synthetic_001",
  "revision": "r4",
  "capability_epoch": "epoch_synthetic_001",
  "origin": {
    "domain": "general",
    "object_ref": null
  },
  "owner_id": "owner_synthetic",
  "title": "Prepare synthetic checklist",
  "description": "No real personal or medical data",
  "parent_task_id": null,
  "status": "open",
  "due": {
    "at": "2026-12-31T15:00:00+01:00",
    "time_zone": "Europe/Berlin"
  },
  "assignee_refs": ["ctc_synthetic_001"],
  "delegation": [],
  "references": [],
  "visibility": "private",
  "checklist": [],
  "tombstone": false
}
```

Allowed `origin.domain` values are versioned and include `general`, `medical`,
`messenger`, `document`, `service` and `plugin`. Unknown origins fail closed
unless the API supports negotiated extension.

## 3. Operation semantics

Create, assign, delegate, start, complete, reopen, reschedule and delete are
versioned operations. They require expected revision and, for sensitive
delegation or export, a purpose-bound capability. Completion and deletion
cannot be overwritten by a stale offline update without explicit conflict
handling.

## 4. Visibility and references

- Assignee reference is resolved by Contacts but grants no Contact read.
- Event reference is resolved by Calendar under separate policy.
- Medical reference is resolved only by VitaFabric.
- Document reference is resolved by Document Safe or VitaFabric, as applicable.
- Messenger reference is resolved only in the relevant account domain.
- Sharing a task never shares all references.

The task title, note and checklist may contain user-authored general text. The Tasks Service and its callers must not programmatically copy medical
diagnosis, medication, document text, attachment or sensitive metadata from a
resolved medical object into these fields. The API can enforce explicit payload
and reference constraints, but it cannot infer from arbitrary user-authored
free text whether medical facts were copied. Automatic DLP/content
classification remains `OPEN_DECISION`; user-entered text is not represented as
a medical resource by the service.

## 5. Recurrence and subtasks

Recurring task generation must identify source rule, generated occurrence and
exception. Parent/subtask status propagation is explicit and reviewable:
completing a parent does not implicitly complete all subtasks unless the
operation declares and authorizes that behavior. Tombstoning a parent does not
silently expose or delete a child's independent data.

## 6. Proposed semantic operations

Each operation becomes a minimized payload inside the mandatory Event Bus
envelope; semantic strings below do not replace the `category.name.v{version}`
bus event name.

- `tasks.task.created`
- `tasks.task.assigned`
- `tasks.task.delegated`
- `tasks.task.status-changed`
- `tasks.task.rescheduled`
- `tasks.task.tombstoned`
- `tasks.sharing.changed`

For example, `application.updated.v1` carries operation
`tasks.task.status-changed`. Events carry IDs, revision, origin domain and
coarse operation only. They carry no title, note, health payload or assignee
contact data.

## 7. Offline conflict matrix

| Concurrent operations | Classification |
| --- | --- |
| Different checklist items added | auto-mergeable |
| Note fields changed independently | auto-mergeable if disjoint |
| complete vs reopen | manual |
| assign vs delegate | manual |
| delete vs update | manual or rejected with tombstone precedence |
| due vs recurrence rule | manual/quarantined |

## 8. Synthetic negative examples

```json
{
  "origin": { "domain": "medical", "object_ref": "opaque" },
  "title": "contains copied medical content",
  "medical_payload": {
    "type": "MedicationStatement",
    "forbidden": true
  }
}
```

Expected: the undeclared `medical_payload` field is rejected; only opaque
reference and allowed coordination text remain. The example does not claim
that arbitrary `title` text can be semantically classified as medical content.

```json
{
  "operation": "complete",
  "expected_revision": "r1",
  "current_revision": "r4"
}
```

Expected: conflict response with candidate revisions; no silent overwrite.

## 9. Acceptance tests

| Class | Required tests |
| --- | --- |
| Positive | task/subtask, assignment/delegation, recurrence, opaque cross-domain reference, offline completion |
| Negative | medical payload, assignment without contact dereference, stale/replayed revoke, unknown origin |
| Conflict | complete/reopen, delete/update, delegate/assign, concurrent recurrence |
| Audit | actor/scope of sensitive status and share changes without title leak |
| Backup | tombstone monotonicity, malformed due/zone, interrupted restore |
| Localization | due display and recurrence across locale/zone |

## 10. Open decisions

- status vocabulary and state transitions;
- delegation and owner-transfer policy;
- generated occurrence identity and retention;
- medical-origin validation strength;
- attachment reference support;
- notification privacy and exact reminder model.

An illustrative machine-readable surface is available in
[shared-pim-v1.yaml](openapi/shared-pim-v1.yaml); it remains `DRAFT`.
