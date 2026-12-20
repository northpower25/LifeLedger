# Nostr and Marmot Role Separation

- Version: 0.1
- Status: `DRAFT / PROPOSED`
- Deliverable: `DEL-007`
- Trace: `BASE-009..011`, `MAP-007/012`, `SYNC-001..010`, `PRES-007..009/015`, `DEL-007`

## 1. Three independent roles

Nostr and Marmot are building blocks, not a single security or identity domain.

| Role | Identity | State owner | Private key scope | External reach |
| --- | --- | --- | --- | --- |
| Internal LifeLedger sync | own-device identity and epochs | Device/Sync domain | device/domain sync keys | own paired devices via relays |
| Personal Messenger | one or more independent `nsec`/`npub` accounts | Messenger account/chat domain | per-account Nostr and MLS state | selected peers/groups |
| Nostr Relay Service | service/operator identity | Relay service | no user `nsec`, no MLS private state | service clients |

Shared Rust/protocol libraries may be reused only if stores, keys, policy,
accounts, epochs and lifecycles remain separate.

## 2. Protocol layering

```text
Local Event Bus: opaque local domain intents, local only
Domain Sync: VitaFabric/PIM operation envelopes and authorization
Nostr Transport: relay/event routing and delivery
Marmot/MLS Adapter: optional group encryption/protocol state
Messenger: account/chat UX, content and relay profile
Relay Service: opaque event storage/forwarding
Audit/Outbox: local minimized security/operation records and pending work
```

The local bus never becomes a distributed Nostr fabric. Domain sync is not
Messenger. Marmot/MLS is not a relay. A relay is not an authorization authority.

## 3. Role A: internal own-device sync

Required behavior:

- signed QR/MFA pairing;
- own-device identity and epoch;
- explicit `FULL` or `NEW_ONLY`;
- causal parents, sequence and collision handling;
- idempotent replay and deduplication;
- consent/capability recheck at consumption;
- patient, Coverage, MedicationStatement and document reference/blob flows;
- explicit targeted import and no history broadening;
- device revocation, new epoch and republishing/recovery behavior;
- offline reconnection and anti-entropy.

The existing health-sync envelope may be adapted. It must not use a Messenger
account's private key or expose the full existing app state to a generic relay.

## 4. Role B: personal Messenger

Each account owns:

- unique account ID;
- independent `nsec`/`npub`;
- account store and chat history;
- relay profile;
- Marmot/MLS groups and state;
- session/grant and backup/export policy;
- notification privacy profile;
- optional Contacts references.

Account switching changes the complete domain context. It must not merely swap
a global `npub` string while reusing stores, caches, keys or subscriptions.
Contacts can list a contact's public `npub` identities and verification
metadata, but it receives no private key or Messenger session.

Classic Nostr and Marmot messaging are separate transport/security modes with
explicit UI and protocol labels. No silent fallback to a weaker mode.

## 5. Role C: Relay Service

The Relay Service is a separately deployed, optional service with:

- service credentials and storage;
- event and byte quotas;
- authentication and abuse policies;
- retention, expiry and deletion rules;
- TLS/endpoint, backup, recovery and monitoring;
- rate limiting and denial-of-service controls;
- opaque ciphertext enforcement and metadata inventory.

It never receives user `nsec`, device private key, MLS private state, group
plaintext or decrypted domain data. A client host or LocalRelay test fixture is
not a relay product.

## 6. Reuse and refactor matrix

| Component / path | Present evidence | Classification | Allowed target reuse | Open proof |
| --- | --- | --- | --- | --- |
| Causal event/store `backend/lifeledger/causal_*` | source and focused tests | `REFACTOR` | versioned domain envelope, parents, duplicate/quarantine | genericity and restore integration |
| Nostr sync `backend/lifeledger/nostr_sync.py` | source + `backend/tests/test_nostr_sync.py` | `REFACTOR` | internal-sync adapter | current SQLCipher run, protocol pins |
| Device events `device_management_event.py` | FULL/NEW_ONLY/revocation tests present | `REUSE_WITH_ADAPTER` | internal device domain only | multi-device epoch recovery |
| Marmot bridge `backend/lifeledger/marmot_bridge.py` | wrapper/test path | `REFACTOR` | protocol adapter behind Messenger/Sync roles | interop, protocol version |
| Rust Marmot host `backend/marmot-host/src/*`, `tests/two_devices.rs` | two-device synthetic test path | `REUSE_WITH_ADAPTER` | cryptographic/protocol transport helper | SDK pin, malicious relay, MLS guarantees |
| Desktop sync UI `SyncWorker.tsx`, device components, `tests/nostr.test.tsx` | UI tests/build evidence | `REUSE_WITH_ADAPTER` | own-device pairing UX | account/relay UX separation |
| LocalRelay Rust fixture | local test fixture | `NOT_A_PRODUCT` | protocol integration testing | no production relay claim |
| Current account Nostr state | installation/account scoped | `REIMPLEMENT_WITH_JUSTIFICATION` | no global Messenger state reuse | migration/reauth design |
| Multi-account Messenger | no implementation evidence | `NEW_IMPLEMENTATION_REQUIRED` | new account domain after contracts | full P0 profile |
| Relay server | no production implementation evidence | `NEW_IMPLEMENTATION_REQUIRED` | due diligence or existing relay | operational/security proof |

## 7. Preservation and maturity

| Claim category | Current assessment |
| --- | --- |
| Pairing/event source present | implemented/experimental paths exist |
| FULL/NEW_ONLY tests present | implemented but current DB-backed run not uniformly green |
| Causal duplicate/gap/quarantine tests present | test evidence, not general Event Bus proof |
| Revocation and republishing paths present | synthetic tests present; production/offline proof open |
| Multi-account Nostr/Marmot | future implementation; not demonstrated |
| Independent client interoperability | not demonstrated |
| Forward secrecy | not proven by repository evidence |
| Post-compromise security | not proven by repository evidence |
| MLS backup/recovery | not proven |
| Relay abuse/retention/availability | not proven |

## 8. Required tests

| Role | Positive | Negative |
| --- | --- | --- |
| Internal sync | pair, FULL, NEW_ONLY, duplicate/gap, revoke/re-pair, restore | wrong device, replay, stale revoke, consent revoked, cross-role key |
| Messenger | two independent accounts, classic Nostr, MLS join/leave/rotate, offline send queue | cross-account cache/key/session, silent downgrade, wrong group epoch |
| Relay | opaque store/forward, quota, retention, restart | plaintext/MLS/private key, replay flood, oversized event, abuse |
| Cross-role | independent stores and UI | sync `nsec` in Messenger, Messenger key in relay, Contact private key |

## 9. Open P0/P1 decisions

- exact NIP/MIP/SDK versions, license and supported profiles;
- `FULL`/`NEW_ONLY` wire/profile compatibility;
- device revocation and old-epoch recovery;
- per-account backup/recovery and migration from current installation state;
- MLS forward-secrecy/PCS evidence and supported claims;
- relay build-vs-adopt;
- relay deletion/retention and external metadata;
- multi-account notification and subscription lifecycle.

## 10. Gate

Production sync, Messenger or Relay implementation is
`BLOCKED_FOR_IMPLEMENTATION` until distinct contracts, identity stores, protocol
pins, malicious-relay/interoperability fixtures and independent Security review
exist. Reuse of existing code does not transfer unproven security properties.
