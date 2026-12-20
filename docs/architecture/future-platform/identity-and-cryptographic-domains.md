# Identity and Cryptographic Domain Decision Package

- Version: 0.1
- Status: `DRAFT / PROPOSED`
- Deliverables: `DEL-006`
- Trace: `SEC-002..009`, `OAD-PLAT-007`, `GAP-P2-006`
- Governance: does not modify the owner-approved Single-DEK contract

## 1. Current security model

The first offline slice uses:

- password/TOTP/passkey/Windows Hello as authentication factors;
- a single independently generated Slice DEK as the protected data key;
- SQLCipher encryption for the database;
- AES-GCM-derived protection for encrypted document/payload objects;
- wrapped key material and backup recovery;
- existing backup/restore contracts that require encrypted, versioned and
  integrity-checked recovery.

The existing `client_owned_encrypted_storage_v1.md`, Security Contract,
Backup/Restore Contract and Sprint-03 key requirements remain authoritative.
ADR-0007 proposes domain-key separation but is `proposed / conflicting` and
cannot be treated as an accepted contract change.

## 2. Target requirements

Distinct logical identity types:

| Identity | Purpose | Must not imply |
| --- | --- | --- |
| Owner/User | login/session and local owner actions | Messenger account or vault unlock |
| Device/Sync | own-device pairing, epoch and import | Nostr personal identity |
| Messenger account | `nsec`/`npub`, relay profile and MLS groups | owner login or device sync |
| Service | broker, connector, relay or OS service operation | user session or private data access |
| Collaborator | authenticated invite recipient/audience | contact or family relation |

Domain cryptographic boundaries are required in principle for Health,
Messenger, Password Safe, Office/PIM, Document Safe, Connect and Relay
operations. A final key hierarchy remains a P0 Owner/Security decision.

## 3. Candidate A: retain one Slice DEK

All currently contracted protected objects derive from the same random Slice
DEK; domain separation is enforced by logical AAD, namespaces and policy.

### Security

- simplest recovery and migration;
- one key compromise unlocks all slice domains;
- domain AAD mistakes are contained only if every consumer and backup path is
  independently correct;
- password/vault isolation is weak for a platform-wide blast radius.

### Compatibility

- compatible with the current approved engineering contract;
- lowest short-term implementation cost;
- compatible backup format unless wrappers change;
- unsuitable for the strongest future Password Safe/Messenger isolation.

## 4. Candidate B: root KEK -> domain KEKs -> domain/object keys

A password/OS/recovery-wrapped root KEK unwraps independent domain KEKs. Each
domain KEK wraps random domain, workspace or epoch keys. Raw keys remain in the
key broker; consumers receive operation-scoped handles.

```text
authentication / recovery factor
             |
       root recovery KEK
             |
  +----------+----------+----------+----------+
  |          |          |          |          |
Health     Messenger    Vault       PIM       Connect
```

### Security

- independently random domain keys limit cross-domain substitution;
- one rotation can be contained to one domain;
- Password Safe may require an additional strict step-up unwrap;
- more complex key wrapping, recovery, export and atomic migration.

### Compatibility

- directly conflicts with current Single-DEK wording;
- requires a versioned backup manifest and legacy read/rewrap plan;
- requires rollback, dual-read and old/new restore fixtures;
- no migration begins before accepted contract and old-state killpoint tests.

## 5. Candidate C: independent per-domain roots, assembled by vault policy

Each security domain has an independently wrapped root. There is no universal
DEK. The platform's recovery metadata maps factors, owners and domain roots.

### Security

- strongest accidental cross-domain compromise containment;
- Password Safe may be independently recoverable or intentionally unrecoverable
  after data recovery is designed;
- more user-visible recovery choices and failure modes;
- highest operational risk for forgotten factor or inconsistent backup policy.

### Compatibility

- largest migration and UX change;
- requires explicit per-domain export, rewrap and restore;
- broadest contract and backup schema update;
- candidate only after security, privacy and recovery Owner review.

## 6. Comparison

| Criterion | A Single DEK | B Root + domain KEKs | C Independent roots |
| --- | --- | --- | --- |
| Existing contract compatibility | high | low until changed | low |
| Cross-domain containment | low | high | highest |
| Recovery simplicity | high | medium | low |
| Rotation scope | broad | domain-scoped | domain-scoped |
| Password Safe separation | insufficient for target | strong | strongest |
| Backup complexity | low | medium/high | high |
| Sync/Messenger separation | policy-dependent | naturally scoped | naturally scoped |
| Migration risk | lowest | medium/high | highest |

## 7. Recommendation

**Recommendation, not accepted decision:** Candidate B is the preferred
direction because it limits domain compromise while preserving a coherent
user-recovery hierarchy. Password Safe must receive an additional strict
step-up/domain policy and independent storage namespace. Candidate C remains
appropriate if the Owner decides that independent recovery of Password Safe
must be stronger than a common platform recovery hierarchy.

Candidate B must not be implemented until:

- the single-DEK contract conflict is formally resolved;
- the exact KEK wrappers and OS/hardware availability matrix are reviewed;
- a v3 read/legacy backup and v4/new backup path is defined;
- auth recovery is proven not to unwrap domain data;
- rollback and interrupted rotation are reproducible;
- negative cross-domain and old-key tests pass.

## 8. Key Broker contract

The key broker returns only opaque handles. A handle is bound to:

```text
owner, actor/module, service identity, domain, object/epoch,
purpose, operation, session, version, expiry
```

No normal app/plugin API exports raw bytes. `wrong-domain`, `wrong-purpose`,
`expired`, `replayed`, `unknown-version`, `revoked-session` and tamper conditions
fail without plaintext. Password Safe step-up is purpose-bound and consumed
once for the selected operation; a successful authentication does not
implicitly call unwrap.

## 9. Backup and restore implications

The backup manifest records:

- backup format and schema version;
- domain and key-wrapper versions;
- ciphertext objects and checksums;
- tombstone/revocation epoch;
- required recovery methods and owners;
- blobs, store and audit boundaries;
- migration/read compatibility.

Restore:

1. parses and limits archive structure;
2. authenticates version and owner binding;
3. validates ciphertext, checksums, blobs and references;
4. validates key/recovery requirements;
5. reconciles tombstones and revocation epochs only against an independently
   trusted monotonic source available to the restore process;
6. stages a candidate state;
7. atomically replaces active state only after final verification;
8. preserves prior valid state and rollback on any failure.

The backup manifest is not by itself a trustworthy source for a revocation that
occurred after that backup. A future design must provide either an
authenticated local revocation journal outside the replaced state, a
user-held recovery receipt, or an online anti-entropy source. During a fully
offline restore without such evidence, collaborative/PIM objects restored from
old shared epochs remain `quarantined` and withheld from normal owner-visible reads until authenticated
reconciliation. This includes private objects whose tombstone state cannot be
proved, because a stale delete must not be mistaken for a live owner-only
object. Nothing is activated from a stale share or object grant.

## 10. Rotation, revocation and sync

- Rotate a domain key without rotating unrelated domains.
- Rotate device and collaboration epochs independently.
- New devices receive new epoch material, not all historic plaintext keys.
- Revoked material fails on reconnect even if cached.
- Old ciphertext remains readable only through an authorized legacy envelope.
- Relay/cloud/NAS receive no raw keys.
- Messenger account and internal sync key domains must not be coalesced.

## 11. Required tests

| Scenario | Expected result |
| --- | --- |
| Health key on PIM ciphertext | no plaintext; AAD/domain failure |
| Messenger key on sync event | failure without changing account state |
| expired/replayed step-up handle | denied |
| one-domain rotation | unrelated domain remains readable/unchanged |
| interrupted rotation | old or fully completed state, never partial active mix |
| old approved backup | readable through documented legacy path or explicit reviewed reset |
| stale backup after revocation, independent journal available | revoked objects not resurrected |
| stale backup, no independent revocation evidence | all uncertain collaborative/PIM object and share state quarantined and hidden until authenticated reconciliation |
| wrong owner/recovery factor | no replacement, no plaintext |
| disk full during restore | previous active state retained |
| Password Safe auth without step-up | metadata only, no vault plaintext |

## 12. Owner decision

| Decision | Priority | Options | Status |
| --- | --- | --- | --- |
| Key hierarchy | P0 | A/B/C | `OPEN_DECISION` |
| Common vs independent recovery | P0 | B common / C independent / hybrid | `OPEN_DECISION` |
| Password Safe step-up and isolation | P0 | process/workspace/OS options | `OPEN_DECISION` |
| Existing Slice migration | P0 | dual-read rewrap / explicit reset / preserve | `BLOCKED_FOR_IMPLEMENTATION` |
| Backup format successor | P0 | additive v3 / new major | `OPEN_DECISION` |
| raw key export policy | P0 | prohibited / explicit owner recovery export | `OPEN_DECISION` |
