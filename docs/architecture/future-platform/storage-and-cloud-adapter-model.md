# Storage, Cloud and NAS Adapter Model

- Version: 0.1
- Status: `DRAFT / PROPOSED`
- Deliverable: `DEL-009`
- Trace: `STORE-001..007`, `SEC-004..011`, `OAD-PLAT-007/008/009`, `GAP-P2-006/013/014`

## 1. Domain storage responsibilities

| Domain | Owner | Local contents | External adapter access |
| --- | --- | --- | --- |
| Health | VitaFabric | encrypted FHIR store, provenance, medical blobs | opaque encrypted health envelope only |
| Contacts/Calendar/Tasks | respective Shared Service | encrypted domain object/store | opaque ciphertext only |
| Messenger | account domain | messages, group state and relay profile | transport ciphertext; no private state export by default |
| Password Safe | isolated Vault | vault items and metadata | only explicitly reviewed encrypted backup, not routine adapter sync by default |
| General documents | Document Safe | document metadata + encrypted blobs | opaque blob/manifests |
| Platform metadata | Core | grants, registry, service lifecycle, key wrapper metadata | none unless explicitly minimized |

Logical namespaces and AAD are required even if physical storage is shared.
Applications and plugins have no direct database or filesystem path.

## 2. Local encrypted storage

Existing SQLCipher and AES-256-GCM contracts remain in force. The proposal adds
requirements only:

- a service/domain AAD or equivalent cryptographic binding;
- per-domain quota, retention and deletion policy;
- object/epoch version metadata;
- key-handle access via the key broker;
- minimized indexes and diagnostics;
- atomic transaction and recovery behavior;
- no raw key logging or plugin export.

SQLCipher is an implementation option already present, not a guarantee that a
new domain store or cloud adapter is approved.

## 3. Password Safe isolation

Password Safe:

- has an independent logical store and strong domain AAD;
- requires purpose-bound step-up for reveal, copy, export and update;
- never places vault plaintext in general Documents, Tasks, Notifications,
  diagnostics, crash dumps or audit;
- limits clipboard lifetime and auto-type exposure by a documented policy;
- separates authentication recovery from vault data recovery;
- does not allow a plugin or ordinary app session to enumerate items.

Exact process/workspace, OS secure-store, key hierarchy and recovery choices
remain an `OPEN_DECISION`.

## 4. Document ownership

General documents:

- are owned by Document Safe;
- have object/attachment references, versions, retention and encrypted blobs;
- may carry opaque Medical references only when separately authorized.

Medical documents:

- use VitaFabric-owned FHIR `DocumentReference`, provenance and consent;
- may be referenced from general Document Safe/PIM UI;
- may not be copied into Document Safe without explicit ownership, duplicate,
  retention, export and revocation rules;
- must be read through VitaFabric at access time.

## 5. Cloud/NAS adapter contract

The adapter receives:

```json
{
  "object_id": "opaque",
  "version": 7,
  "format": "ll-ciphertext-envelope.v1",
  "size": 1048576,
  "ciphertext_sha256": "opaque-checksum",
  "created_at_bucket": "coarse-optional",
  "device_id_pseudonym": "optional-opaque",
  "ciphertext": "transported as bytes, not parsed by adapter policy"
}
```

The following are forbidden remote plaintext metadata:

- patient, contact, assignee or participant identity;
- medical type, diagnosis or medication marker;
- document filename, title or MIME when sensitive;
- task/event title or note;
- message or group content;
- vault item/account/site;
- raw key, handle, recovery secret or consent detail.

Provider-specific metadata is allowlisted in an adapter manifest. Ciphertext,
object mapping and local authoritative state remain owned by the domain.

## 6. Adapter capabilities

| Capability | Meaning |
| --- | --- |
| `put` | upload opaque ciphertext/version |
| `get` | retrieve exact object/version |
| `list` | list opaque IDs/versions/cursors |
| `delete` | request remote removal or tombstone |
| `verify` | endpoint/provider integrity and object availability |
| `quota` | inspect bounded adapter quota |

No adapter capability dereferences a domain object or unwraps a key.

## 7. Local authority and conflict handling

Remote copies are replicas, not authority. Duplicate, delayed, stale, censored
or malicious remote objects:

- cannot change local policy;
- cannot resurrect a tombstone;
- cannot restore a revoked epoch;
- are quarantined if malformed or unrecognized;
- trigger explicit availability/conflict state;
- preserve a local offline workflow.

Sync is replay-safe and object/version bound. Remote deletion is best-effort and
subject to provider retention; no physical-erasure claim is made.

## 8. Backup and restore

A backup is encrypted, versioned and domain-manifested. Restore validates all
content before active replacement:

1. archive size/path containment;
2. format and version;
3. owner and key wrapper;
4. domain and object checksums;
5. blob presence, size and AAD;
6. restore authorization/step-up;
7. capability, tombstone and revocation epoch against an independently trusted,
   monotonic source when one is available;
8. staged database/blob consistency;
9. atomic publication;
10. killpoint recovery and rollback.

Current v3 behavior remains unchanged until a reviewed successor is accepted.

The backup manifest and its old capability epoch are not proof that a later
revocation or tombstone did not occur. During fully offline restore, if the
restore process has neither an authenticated external revocation journal,
owner-held recovery receipt nor another authoritative anti-entropy source,
all collaborative/PIM objects whose delete/share state cannot be proved remain
quarantined and hidden from normal owner reads. A later authenticated
reconciliation may activate them; a stale backup must not do so by itself.

## 9. Remote metadata residual risk

Providers can observe object count, size, timing, IP and some policy-compatible
routing metadata. Proposed mitigations include coarse upload schedules,
size buckets/padding, opaque IDs and pseudonym rotation. These reduce but do not
eliminate correlation. Residual risk requires explicit Privacy acceptance.

## 10. Key rotation and revocation

- old ciphertext remains readable only through validated legacy envelopes;
- new encryption uses the current domain/epoch key;
- adapters have no raw key;
- interrupted rotation preserves a complete prior or new state;
- a restored stale replica with authoritative current state cannot revive
  revoked access; without that state, uncertain shared or deleted PIM objects
  remain quarantined rather than owner-visible;
- domain rotation does not rotate unrelated domains under the proposed
  Domain-KEK alternatives.

## 11. Acceptance and negative tests

| Area | Tests |
| --- | --- |
| Offline | full local CRUD/unlock/backup with provider unavailable |
| Plaintext | scan local remote export and adapter API for forbidden metadata |
| Tamper | bit flip, truncated blob, wrong AAD, wrong domain/owner/key |
| Provider loss | local state remains authoritative; recovery report is explicit |
| Stale replay with authoritative state | old object after revoke/delete cannot become active |
| Offline stale restore without authoritative state | uncertain PIM/shared objects remain quarantined and hidden |
| Restore | wrong owner, version, disk full, crash at each publication step |
| Adapter | malformed cursor, duplicate, oversized object, redirect/rebinding |
| Password Safe | ordinary share/export flow cannot enumerate vault items |
| Localization | metadata/filename handling does not assume locale or path format |

## 12. Open decisions

| ID | Decision | Priority | Status |
| --- | --- | --- | --- |
| `OAD-PLAT-007` | shared vs domain-key hierarchy | P0 | `OPEN_DECISION` |
| `OAD-PLAT-008` | Document Safe vs VitaFabric references | P1 | `OPEN_DECISION` |
| `OAD-PLAT-009` | cloud/NAS metadata and retention | P1 | `OPEN_DECISION` |
| `STORE-006` | future backup manifest major | P0 | `BLOCKED_FOR_IMPLEMENTATION` |
| — | whether Password Safe permits any routine remote replica | P0 | `OPEN_DECISION` |
