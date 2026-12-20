# Collaboration and Sharing Model

- Version: 0.1
- Status: `DRAFT / PROPOSED`
- Deliverable: `DEL-002`
- Trace: `COLLAB-001..006`, `SHARED-040..044`, `GAP-P2-003`, `OAD-PLAT-004`

## 1. Principle

Sharing is an explicit, recipient-bound, revocable state transition. It is not
implied by contact presence, family relation, messenger membership, relay
delivery, prior export or object storage location.

## 2. Nine-stage flow

```text
1 create invitation
2 deliver technical envelope
3 authenticate recipient
4 accept or decline explicitly
5 recheck purpose/capability
6 grant cryptographic access material
7 synchronize data
8 modify or revoke sharing
9 apply change after offline device reconnects
```

Steps 2 and 7 may use Nostr, another transport or cloud/NAS, but transport
delivery never proves recipient acceptance or authorization.

## 3. Invitation envelope

```json
{
  "invite_id": "inv_synthetic_001",
  "invite_version": 1,
  "domain_id": "calendar",
  "object_id": "opaque-object",
  "creator": "opaque-actor",
  "recipient_binding": "opaque-recipient-key-or-identity",
  "requested_scope": {
    "operations": ["read"],
    "fields": ["busy_free"],
    "purpose": "schedule-coordination"
  },
  "capability_epoch": "epoch_ref",
  "created_at": "2026-12-20T00:00:00Z",
  "expires_at": "2026-12-21T00:00:00Z",
  "nonce": "opaque-random",
  "signature": "opaque-signature"
}
```

The invitation preview is data-minimized. Encryption recipient, signature
audience, domain, object, scope and epoch are bound together. Nonces and
idempotency IDs prevent replay.

## 4. State machines

### Invitation

```text
draft -> issued -> delivered -> authenticating
      -> accepted -> active -> amended -> revoked/expired
      -> declined -> expired
issued/delivered -> cancelled
```

### Member capability

```text
none -> pending -> active(epoch N)
                  -> active(epoch N+1)
                  -> revoked_pending_sync -> revoked
```

`revoked_pending_sync` is a server/issuer view, not proof that an offline copy
has been erased.

## 5. Object and field permissions

Permissions are nested:

```text
service:operation:object:field:purpose:audience:epoch
```

An object grant does not imply access to cross-domain references. A field grant
does not imply list/search, history, attachment or related-object access.
Delegation requires an explicitly grantable role; roles do not transfer owner or
key-export rights by default.

Suggested roles are proposal-only:

| Role | Default scope |
| --- | --- |
| Owner | all domain operations, with step-up for sensitive operations |
| Editor | approved object fields and operations |
| Commenter | operation-specific comments, if future contract allows |
| Viewer | selected fields |
| Busy/Free Viewer | calendar availability only |
| Delegate | explicitly delegated operations, expiry and non-export default |

## 6. Cryptographic materialization

After recipient authentication and acceptance:

1. local authority records the accepted invite;
2. capability epoch and recipient binding are revalidated;
3. an object/epoch encryption grant is materialized through the key broker;
4. the recipient receives only the minimum necessary wrapped material;
5. the domain service syncs an authorized view;
6. audit records operation and epoch, never key material.

The exact key-envelope and group algorithm remain `OPEN_DECISION` under the
key decision package.

## 7. Revocation

Revocation:

- publishes a monotonic capability-epoch change;
- prevents new reads/writes and new sync material after validation;
- rotates or splits future object keys where feasible;
- is repeated idempotently until relevant devices acknowledge;
- is reapplied after restore only when an independently trusted monotonic
  revocation source is available; otherwise uncertain shared state remains
  quarantined and hidden;
- cannot erase files already exported, printed or decrypted.

The user must be warned that a revoked collaborator may retain already
accessible copies. Tombstones prevent active resurrection when their later
state is authoritatively known. In fully offline restore without a trusted
revocation journal, recovery receipt or anti-entropy source, uncertain
collaborative and PIM state remains quarantined and owner-invisible until
authenticated reconciliation. Tombstones are not a remote physical deletion
guarantee.

## 8. Offline and conflict semantics

Each synchronized edit includes object revision, causal parents, operation type,
actor, epoch and idempotency key. Conflict classification:

| Class | Behavior |
| --- | --- |
| auto-mergeable | deterministic domain merge, audit both operations |
| manual | retain both candidates and require resolution |
| rejected | current policy/epoch forbids operation |
| quarantined | malformed/unsigned/unknown schema until review |

No stale write can restore a grant, resurrect a known tombstone, or rerun an
external side effect. If the current tombstone state is unknown during
restore, the object is withheld from normal access rather than assumed live.

## 9. Errors and abuse cases

| Scenario | Required behavior |
| --- | --- |
| invite delivered to wrong recipient | recipient binding fails; no preview beyond safe metadata |
| expired invitation | reject; new invite version required |
| replayed accept | idempotent same state, no duplicate key grant |
| accepted with old epoch | reject or start explicit re-invite |
| collaborator edits denied field | reject field operation and do not leak other fields |
| offline recipient edits after revoke | rejected/quarantined on reconnect by epoch |
| relay drops revoke and delivers data later | reconnect anti-entropy reconciles authoritative state; without it restored uncertainty stays quarantined |
| capability service unavailable | deny protected operation |
| recipient exports shared data | log allowed operation; irreversible external copy remains residual |

## 10. Audit and metadata

Audit captures invite ID, operation, actor, domain, object ID, scope class,
epoch, result and time. It excludes object title, message, notes, addresses,
private key, key envelope and sensitive field content.

Remote transports get only opaque encrypted invite/update envelopes and minimum
routing/expiry metadata.

## 11. Requirement traceability

| Requirement ID | Description | Source | Component | Security/privacy boundary | Reference | Phase | Acceptance test | Status | Open decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `COLLAB-001` | bound invitation | Handoff §11 | Collaboration | invite/recipient | OAD-PLAT-004 | P0 | wrong recipient/epoch denied | `PROPOSED` | envelope |
| `COLLAB-002` | explicit acceptance | Handoff §11 | PIM services | identity | RFC-0018 | P0 | delivery does not imply accept | `PROPOSED` | proof |
| `COLLAB-003` | future-epoch revocation | Handoff §11 | Key/Sync | offline copies | ADR-0007 proposed | P0 | stale/offline grant fails reconnect | `BLOCKED_FOR_IMPLEMENTATION` | key model |
| `COLLAB-004` | domain merge semantics | Handoff §11 | PIM services | conflicts | S-025 | P0 | concurrent cases in contracts | `PROPOSED` | per-domain details |
| `COLLAB-005` | no indirect disclosure | Handoff §11 | Search/cache/event | metadata | Security contract | P0 | denied count/index/cache negative | `PROPOSED` | audit vocabulary |
| `COLLAB-006` | signed/idempotent replay | Handoff §11 | Sync/Invite | replay | RFC-0010A | P0 | replay has no side effect | `PROPOSED` | protocol profile |

## 12. Test plan

Positive tests cover issued/delivered/accepted/active, field-scoped read, delegated
edit, key epoch amendment and reconnect. Negative tests cover relation-only
access, wrong recipient, malformed signature, expired/replayed invitation,
denied field, stale epoch, revoked offline edit, old backup and duplicate
external side effect.
