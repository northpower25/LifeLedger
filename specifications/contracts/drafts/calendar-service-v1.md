# Calendar Service Contract Draft

- Version: 0.1
- Status: `DRAFT — NOT APPROVED`
- Service ID: `calendar`
- Schema: `calendar.event.v1`
- Proposed API: `/platform/calendar/v1`
- Related: [ADR-0008](../../../adr/0008-proposed-shared-personal-information-services.md),
  [Shared PIM Services](../../../docs/architecture/future-platform/shared-personal-information-services.md)

## 1. Ownership and privacy

The Calendar Service owns event series, instances, exceptions, participants,
invitations, free/busy and reminders. An accepted general attendee does not
receive a Medical, Messenger or Document capability.

## 2. Model

```json
{
  "service_id": "calendar",
  "schema": "calendar.event.v1",
  "object_id": "evt_synthetic_001",
  "series_id": "ser_synthetic_001",
  "revision": "r3",
  "capability_epoch": "epoch_synthetic_001",
  "owner_id": "owner_synthetic",
  "title": "Synthetic review",
  "description": "Synthetic detail",
  "start": {
    "kind": "zoned",
    "local": "2026-07-01T10:00:00",
    "time_zone": "Europe/Berlin",
    "offset_at_creation": "+02:00"
  },
  "duration_minutes": 30,
  "recurrence": {
    "rule": "weekly",
    "until": "2026-08-01T00:00:00Z",
    "exception_ids": []
  },
  "visibility": {
    "busy_free": "shared",
    "title": "invitees",
    "details": "owner",
    "references": "owner"
  },
  "participants": [
    {
      "participant_ref": "ctc_synthetic_001",
      "state": "invited",
      "visibility_scope": "busy_free"
    }
  ],
  "references": [],
  "tombstone": false
}
```

The event stores start, zone and creation offset. Display must use a capable
timezone library; local clock order is not causal event order.

## 3. Invitation state machine

```text
created -> invited -> accepted
                    -> declined
                    -> cancelled
accepted -> expired/revoked
declined -> invited (new invite version only)
```

Invitation, reply and revoke carry actor, recipient, object, scope, version,
capability epoch, expiry, idempotency value and authenticated signature where
required. Acceptance is explicit; an imported or relay-delivered invite is not
acceptance.

## 4. Visibility matrix

| Consumer | busy/free | title | details | references | attachments |
| --- | --- | --- | --- | --- | --- |
| owner | yes | yes | yes | target-authorized | target-authorized |
| accepted participant | explicit | explicit | explicit | none by default | none by default |
| contact-only caller | if explicitly granted | no default | no default | no default | no default |
| external free/busy adapter | yes/minimized only | no | no | no | no |

## 5. Recurrence and offline behavior

Series operations carry series ID and revision. Instance exceptions are
first-class revisions and cannot silently alter unrelated instances. Timezone
rule changes, DST gaps/folds and duration-preserving vs wall-clock recurrence
need explicit behavior. A concurrent series/instance edit resolves according to
the series policy or creates a manual conflict.

## 6. Reminders and notifications

Reminder execution uses a local event intent. Notification payload while locked
is generic or omitted. Reminder state is idempotent and bound to event revision,
series exception and recipient. A removed or revoked event cancels pending
reminders where possible; delayed jobs are revalidated.

## 7. Medical and document references

An event may reference an opaque medical or document object for coordination.
The reference grants no target access. Medical descriptions are not copied into
`title` or `description` merely because the event references a medical
resource. VitaFabric or the Document owner remains the dereference and consent
authority.

## 8. Synthetic negative examples

```json
{
  "schema": "calendar.event.v1",
  "title": "Synthetic medical content copied from a resource",
  "references": [{ "domain_id": "vitafabric", "object_id": "opaque" }]
}
```

Expected: Draft validation cannot infer that the text is authorized merely from
the reference. A production policy must detect/categorize unauthorized
cross-domain copy according to the chosen validation and DLP decision.

```json
{
  "invite_state": "accepted",
  "recipient": "synthetic-recipient",
  "explicit_acceptance": false
}
```

Expected: transition rejected; delivery is not acceptance.

## 9. Acceptance tests

| Class | Required tests |
| --- | --- |
| Time | DST gap/fold, zone change, all-day, floating vs zoned, offset serialization |
| Positive | create, series/exception, invitation, accepted reply, reminder, busy/free view |
| Negative | medical reference access escalation, declined actor write, expired invite, hidden title/count |
| Conflict | concurrent series+instance edit, timezone and recurrence update, reminder duplication |
| Replay | duplicate invitation/reply, old event revision, revocation after offline edit |
| Backup | stale series/exception, invalid timezone/rule, interrupted restore |

## 10. Open decisions

- recurrence syntax and version;
- timezone/DST library and supported zones;
- attendee identity proof;
- delegation and calendar ownership transfer;
- display snapshot and availability caching;
- external calendar interoperability format.

An illustrative machine-readable surface is available in
[shared-pim-v1.yaml](openapi/shared-pim-v1.yaml); it remains `DRAFT`.
