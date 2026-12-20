# Contacts Service Contract Draft

- Version: 0.1
- Status: `DRAFT — NOT APPROVED`
- Service ID: `contacts`
- Schema: `contacts.contact.v1`
- Proposed API: `/platform/contacts/v1`
- Related: [ADR-0008](../../../adr/0008-proposed-shared-personal-information-services.md),
  [Shared PIM Services](../../../docs/architecture/future-platform/shared-personal-information-services.md)

## 1. Ownership and scope

The Contacts Service owns persons, organizations, contact methods, Nostr public
identity references, provenance and verification state. Office is a UI
consumer. Medical, Messenger and Document Safe resolve only opaque Contact IDs.

## 2. Model

```json
{
  "service_id": "contacts",
  "schema": "contacts.contact.v1",
  "object_id": "ctc_synthetic_001",
  "revision": "r1",
  "capability_epoch": "epoch_synthetic_001",
  "kind": "person",
  "display_name": "Synthetic Ada Example",
  "organization_ids": [],
  "contact_methods": [
    {
      "method_id": "cm_synthetic_001",
      "kind": "email",
      "value": "synthetic@example.invalid",
      "visibility": "private",
      "provenance": "owner-entered",
      "verified": "unverified"
    }
  ],
  "nostr_identities": [
    {
      "identity_id": "ni_synthetic_001",
      "npub": "npub-synthetic-placeholder",
      "label": "Personal",
      "verification": "unverified",
      "messenger_account_ref": "opaque-account-ref",
      "relay_profile_ref": "opaque-profile-ref",
      "valid_from": "2026-01-01T00:00:00Z",
      "valid_to": null,
      "revoked": false
    }
  ],
  "references": [],
  "visibility": "private",
  "tombstone": false
}
```

The model must never include `nsec`, seed, recovery secret, private device key or
Message/MLS state. Private notes, emergency relations and medical references
are independently visible fields.

## 3. Field classification

| Class | Examples | Default exposure |
| --- | --- | --- |
| Public profile | chosen name, public alias | none until explicitly shared |
| Communication | email, phone, postal route | field capability |
| Nostr public | `npub`, label, verification state | account/purpose-specific |
| Relationship | organization, role, medical contact | object/field capability |
| Private note | owner notes | owner only |
| Reference | Medical/Messenger/Document ID | reference capability plus target dereference |

## 4. Operations

| Operation | Request/Response rule |
| --- | --- |
| create | generated ID, schema, creator, default private |
| read | pre-filtered field view |
| patch | expected revision; field names capability checked |
| delete | tombstone after reference and retention policy |
| search | no denied facets, counts or cursor leakage |
| merge | explicit duplicate candidates, review, provenance-preserving audit |
| add Nostr identity | `npub` only; no key import |
| verify identity | actor, proof type, time and purpose recorded |
| export | owner capability, field policy and step-up |

## 5. Proposed semantic operations

Each operation becomes `payload.domain_operation` in the mandatory Event Bus
envelope defined in `contract_event_bus_v1.md`; it is not a replacement event
name.

- `contacts.contact.created`
- `contacts.contact.fields-updated` with allowlisted changed-field names
- `contacts.contact.merged`
- `contacts.contact.tombstoned`
- `contacts.identity.attested`
- `contacts.identity.revoked`
- `contacts.sharing.changed`

The bus `event_type` uses the registered `category.name.v{version}` format.
For example, `application.updated.v1` carries operation
`contacts.contact.updated`. Events carry no address, display name, private note
or Nostr private material.

## 6. Duplicate and merge rules

Duplicate suggestion compares normalized service-local values inside an
authorized scope. Suggestions may not reveal a hidden contact. Merge is
explicit, reversible for a recovery window by audit/reference where feasible,
retains provenance, redirects active references only through the Contacts
Service and creates no new capability.

## 7. Deletion and tombstones

Delete:

1. verifies owner/policy;
2. creates a tombstone and revokes derived shares;
3. preserves only dedupe/version metadata;
4. records which domain-owned references remain;
5. prevents stale sync resurrection when an authoritative tombstone is
   available; without that evidence, restore keeps the candidate quarantined;
6. does not claim physical deletion from external exports/backups.

## 8. Synthetic negative examples

```json
{
  "schema": "contacts.contact.v1",
  "object_id": "ctc_synthetic_bad_001",
  "nostr_identities": [
    { "npub": "npub-synthetic-placeholder", "nsec": "forbidden" }
  ]
}
```

Expected: validation rejects `nsec`; logs echo only field name and request ID.

```json
{
  "operation": "search",
  "query": "synthetic hidden contact",
  "capabilities": ["contacts:read:own"]
}
```

Expected: hidden object does not alter total, facet or cursor behavior.

## 9. Acceptance tests

| Class | Required tests |
| --- | --- |
| Positive | person/organization, multiple verified/unverified `npub`, field-scoped share, merge with provenance, offline update |
| Negative | private `nsec`, wrong field grant, hidden search/count, expired share, unauthorized merge |
| Replay | duplicate create/update/invite/revoke, stale tombstone and late event |
| Backup | wrong owner/key, independent-journal tombstone, no-journal quarantine, interrupted restore |
| Regression | no Medical data copied; no existing contact implies Messenger capability |

## 10. Open decisions

- field name and capability wire vocabulary;
- normalization and duplicate thresholds;
- organization and role object detail;
- public profile and discovery behavior;
- `nsec` import/export location in Messenger contract;
- retention period for tombstones and merge undo.

An illustrative machine-readable surface is available in
[shared-pim-v1.yaml](openapi/shared-pim-v1.yaml); it remains `DRAFT`.
