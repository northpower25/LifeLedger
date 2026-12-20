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
| Causal event/store `backend/lifeledger/causal_*` | source; `backend/tests/test_causal_patient_store.py` plus projection/graph/simulator tests | `REFACTOR` | versioned domain envelope, parents, duplicate/quarantine | genericity and restore integration; no Event-Bus authority |
| Nostr sync `backend/lifeledger/nostr_sync.py` | source; 56 tests in `backend/tests/test_nostr_sync.py` | `REFACTOR` | internal-sync adapter | current SQLCipher run, protocol pins, role/key separation |
| Device events `backend/lifeledger/device_management_event.py` | event model; FULL/NEW_ONLY/revoke tests reside in `test_nostr_sync.py` | `REUSE_WITH_ADAPTER` | internal device domain only | multi-device epoch recovery and stale-era denial |
| Marmot bridge `backend/lifeledger/marmot_bridge.py` | Python adapter and focused tests | `REFACTOR` | protocol adapter behind Device Sync and Messenger | protocol/SDK pin, interop, account isolation |
| Rust Marmot host `backend/marmot-host/src/*`, `tests/two_devices.rs` | synthetic `identity_transfer_link_and_sync_message` async test | `REUSE_WITH_ADAPTER` | cryptographic/protocol transport helper | external MDK workspace, malicious relay, MLS security claims |
| Desktop sync UI `frontend-desktop/src/SyncWorker.tsx`, `CausalDevices.tsx`, `tests/nostr.test.tsx`, `tests/sync-worker.test.tsx` | desktop handoff verified 74 combined tests/build | `REUSE_WITH_ADAPTER` | own-device pairing/diagnostic UX | account and Relay UX must not reuse the device role |
| LocalRelay Rust fixture | local integration-test fixture | `NOT_A_PRODUCT` | protocol integration testing only | no production relay classification |
| Current single-account Nostr state | installation/account-scoped source, no multi-account evidence | `REFACTOR` behind account-store migration facade; do not copy device keys | preserve existing synthetic flow while creating account domain | explicit migration/reauth; absent account isolation remains blocking |
| Multi-account Messenger | no implementation evidence | `NEW_IMPLEMENTATION_REQUIRED` | per-account store/key/relay/group domain | P0 isolation, backup and interoperability profile |
| Relay server | no production implementation evidence | `NEW_IMPLEMENTATION_REQUIRED` or adopt an existing relay after due diligence | separate relay deployment/service | operational, quota, abuse, retention and security proof |

### 6.1 Evidence-linked internal sync flows

| Capability | Existing source/test evidence | Status and regression risk | Later target test |
| --- | --- | --- | --- |
| signed pairing / compare / MFA | `test_pairing_offer_invite_accept_bootstraps_only_pending_authority`, `test_removing_device_requires_fresh_mfa`, UI `pairing QR invitation uses short security code without nsec export` | test paths exist; current backend baseline unverified | tampered/stale offer, wrong compare code, replay and missing MFA all deny |
| invitation resume/reapprove | `test_pairing_reinvites_existing_epoch_reapproves_and_replays`, `test_pairing_resumes_when_marmot_already_has_member` | synthetic test paths | idempotent resume does not create an extra authority, leaf or side effect |
| revoke / wipe ordering | `test_received_revocation_persists_marker_and_only_then_allows_wipe`, `test_revoked_device_restores_when_owner_revokes_the_revocation` | synthetic tests; offline authority limits remain | persisted revocation precedes wipe/restore; stale event cannot reopen access |
| new epoch / re-pair | `test_revoked_device_can_issue_fresh_pairing_epoch_after_explicit_rotation`, `test_rotated_epoch_exposes_resumed_invite_without_new_marmot_leaf` | synthetic tests | old epoch cannot decrypt/use new authority; explicit new pairing remains possible |
| FULL / NEW_ONLY | `test_new_only_does_not_queue_preexisting_state_and_confirmation_is_idempotent`, `test_full_import_includes_historical_documents`, `test_pairing_directional_full_import_transfers_history_only_after_decision`, `test_full_import_targets_only_the_device_that_confirmed_it` | implemented test paths; no uniform green DB run | no implicit history broadening; target and decision are preserved |
| causal/replay/dedupe/conflicts | `test_two_stores_gap_duplicate_restart_and_no_remote_republication`, `test_changed_event_id_and_sequence_reuse_are_quarantined`, `test_sequence_collision_halts_only_affected_epoch_and_quarantines_pending`, `test_pending_policy_is_rechecked_before_projection` | tests present for focused causal store | duplicate/gap/collision/replay is idempotent and cannot project unauthorized data |
| Patient / Coverage / Medication / Document | `test_patient_changes_sync_between_two_devices`, `test_coverage_and_medication_changes_sync_live`, `test_encrypted_document_syncs_between_approved_causal_devices` | synthetic tests present; no release proof | approved target receives exactly authorized resource/blob; revoked consent/capability blocks publication and consumption |
| offline/reconnect worker | `frontend-desktop/tests/sync-worker.test.tsx::syncs without the settings view, retries errors and stops on unmount`, `locks immediately when a successful sync run applies revocation` | frontend evidence verified in handoff | reconnect retries pending work but does not bypass session, consent or revocation |
| Rust/Marmot host | `backend/marmot-host/tests/two_devices.rs::identity_transfer_link_and_sync_message` | experimental; external MDK workspace and independent vectors open | independent MLS/Nostr profile passes lifecycle/recovery/replay tests |

The existence of these test names is not evidence that a current backend,
Windows or external-MDK run is green. The separate handoff recorded the
environmental blockers. Multi-account Messenger, independent interop, Forward
Secrecy, Post-Compromise Security and production Relay behavior remain
unproven.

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
