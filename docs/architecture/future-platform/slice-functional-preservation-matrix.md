# Slice Functional Preservation Matrix

- Version: 0.1
- Status: `DRAFT / PROPOSED`
- Historical reference: `09c65c3a88a30924a990571317997f622f5be816`
- Preflight: `a5e75ccb317d50dfdf7ffd9f2e2df41dc0405868`
- Scope: functional preservation, not migration of test data

## 1. Classification policy

| Classification | Meaning |
| --- | --- |
| `REUSE_AS_IS` | preserve component and existing contract if bounded evidence remains valid |
| `REUSE_WITH_ADAPTER` | preserve capability behind a stricter/versioned boundary |
| `REFACTOR` | restructure without changing accepted behavior |
| `NEW_IMPLEMENTATION_REQUIRED` | no prior implementation exists for a new module/domain |
| `REIMPLEMENT_WITH_JUSTIFICATION` | existing component cannot satisfy target ownership/security; rationale and adapter required |
| `BLOCKED` | prohibited until decision/contract/test gate |

A new UI, framework or process is not by itself a reason to reimplement.

## 2. Complete existing capability mapping

Evidence status is deliberately distinct from the existence of a test file:
`verified` means the handoff recorded a successful relevant run; `implemented,
unverified` means code/tests exist but no green current run is evidenced;
`experimental` means a test/prototype path exists without production proof.

| ID | Function, source evidence and existing tests | Current evidence status | Future owner / target | Classification / adapter | Required regression result and gate |
| --- | --- | --- | --- | --- | --- |
| `BASE-001` | React/Tauri shell: `frontend-desktop/src/main.tsx`, `src/App.tsx`, `src-tauri/src/main.rs`; desktop Node/Vitest suites in `frontend-desktop/tests/` | `verified` at handoff for 74 desktop tests and Vite build; no Windows runtime claim | App Host / module registry UI | `REUSE_AS_IS` for prototype shell, `REUSE_WITH_ADAPTER` for module host | existing journeys retain route/session behavior; module host cannot inherit UI authority; Windows IPC gate |
| `BASE-002` | FastAPI sidecar `/api/v1`: `backend/lifeledger/app.py`; `backend/tests/test_api.py::test_packaged_api_requires_the_private_host_channel` | `implemented, unverified` for DB-backed current baseline | Platform/API facades and domain services | `REUSE_WITH_ADAPTER` | v1 routes/auth/error envelope unchanged or versioned; local peer and oversized/replay requests fail closed; SQLCipher baseline |
| `BASE-003` | `backend/lifeledger/database.py`, `sqlcipher_driver.py`, `crypto.py`, `document_blobs.py`; `test_sqlcipher_engine.py::test_pinned_sqlcipher_encrypts_and_checks_pages`, `test_sqlcipher_storage.py::test_product_database_rejects_wrong_key_and_tampered_page`, `test_crypto.py::test_argon2id_and_aes_gcm_are_salted_and_authenticated`, `test_document_blobs.py::test_blob_rejects_tampering_wrong_key_missing_and_wrong_identity` | `implemented, unverified` because pinned SQLCipher/secure-temp suite was not green | Storage/Key Broker | `REUSE_WITH_ADAPTER` | pinned 4.17.0, temp/journal/WAL, wrong-key and tamper fixtures pass before key-contract work |
| `BASE-004` | Owner setup/lock/session: `backend/lifeledger/identity_store.py`, `backend/lifeledger/app.py`; `backend/tests/test_api.py::test_passkey_setup_and_password_login`, `test_owner_password_requires_fourteen_characters`, `test_session_touch_uses_inactivity_timeout_without_refresh_token` | `implemented, unverified` | Identity Service | `REUSE_WITH_ADAPTER` | setup, replay state, lock/unlock, expiry and audit failure preserve fail-closed behavior; generalized session contract |
| `BASE-005` | MFA: `backend/lifeledger/totp.py`, `passkey_verification.py`, `windows_login.py`, `windows_key_wrapper.py`, Tauri `windows_hello.rs`; `test_identity_store.py::test_concurrent_totp_consumption_and_write_failure`, `test_windows_login.py::test_windows_login_requires_hello_totp_and_wrapped_dek`, `test_windows_key_wrapper.py::test_two_stage_envelope_binds_owner_and_credential` | `implemented, unverified`; Windows-native run open | Identity/Step-up | `REUSE_WITH_ADAPTER` | no factor bypass, no unwrap-as-login, one-use/replay/fresh-step-up denial; native Windows evidence |
| `BASE-006` | Patient, Coverage, DocumentReference, MedicationStatement, Timeline: `backend/lifeledger/app.py`, `fhir_import.py`, `schema.sql`; `test_api.py::test_patient_dto_validation_crud_and_soft_delete`, `test_coverage_crud_export_and_soft_delete` and journey tests | `implemented, unverified` | VitaFabric | `REUSE_WITH_ADAPTER` | existing v1 routes, IDs, errors and FHIR-shaped flows remain; no PIM/Document Safe bypass |
| `BASE-007` | Consent/capability/audit/outbox: `backend/lifeledger/app.py`, `schema.sql`; `test_nostr_sync.py::test_revoked_patient_consent_stops_outgoing_sync_and_keeps_outbox`, `test_revoked_patient_capability_stops_outgoing_sync`, `test_api.py::test_authorization_denial_rolls_back_work_and_persists_audit` | `implemented, unverified` for DB-backed run | Policy/Identity/Platform Audit | `REUSE_WITH_ADAPTER` | revoked/expired/missing policy denies foreground and background work; audit failure has explicit behavior; no manifest grant |
| `BASE-008` | Backup/restore/replacement/recovery: `streaming_backup.py`, `app.py`, `frontend-desktop/src/backup.ts`; `test_streaming_backup.py::test_streaming_archive_round_trip_and_no_overwrite`, `test_api.py::test_interrupted_replacement_restores_the_previous_database_pair`, `test_recovery_rejects_authenticated_invalid_schema_without_partial_data`; desktop `backup.test.ts` | desktop `verified`; backend/restore `implemented, unverified` | Storage/Backup owner | `REUSE_WITH_ADAPTER` | wrong owner/key/tamper/truncation/disk-full/killpoint cannot damage active state; future domain manifest/legacy reader |
| `BASE-009` | Causal event/projection: `backend/lifeledger/causal_patient_event.py`, `causal_graph.py`, `causal_patient_projection.py`, `causal_patient_store.py`; `test_causal_patient_store.py::test_two_stores_gap_duplicate_restart_and_no_remote_republication`, `test_changed_event_id_and_sequence_reuse_are_quarantined` | `partially implemented` | Domain Sync, not Event Bus/Audit | `REFACTOR` | gap, duplicate, collision, quarantine, replay and projection remain deterministic; no external side effect on replay |
| `BASE-010` | Pairing/Sync: `backend/lifeledger/nostr_sync.py`, `marmot_bridge.py`, `backend/marmot-host/src/*`, `frontend-desktop/src/SyncWorker.tsx`; `test_nostr_sync.py`, `frontend-desktop/tests/nostr.test.tsx`, Rust `two_devices.rs` | `experimental` | Internal Device Sync plus separate Messenger adapters | `REFACTOR` / role-specific adapter | exact pairing/revoke/FULL/NEW_ONLY/import behavior retained; Nostr/Messenger/Relay keys and stores cannot coalesce |
| `BASE-011` | FULL/NEW_ONLY/import: `device_management_event.py`, `nostr_sync.py`; `test_nostr_sync.py::test_new_only_does_not_queue_preexisting_state_and_confirmation_is_idempotent`, `test_full_import_includes_historical_documents`, `test_full_import_targets_only_the_device_that_confirmed_it` | `implemented, unverified` for DB-backed current run | Internal Device Sync | `REUSE_WITH_ADAPTER` | no silent historical import; source confirmation and idempotency retained |
| `BASE-012` | OpenAPI: `docs/implementation/openapi.yaml/.json`, `backend/scripts/export_openapi.py`, `test_api.py::test_checked_in_openapi_contract_matches_fastapi` | `partially implemented`; runtime diff not current | API Owner | `REUSE_AS_IS` for v1 then compatibility gate | generated v1 matches runtime; unknown major and breaking changes fail closed |
| `BASE-013` | Windows packaging: `.github/workflows/windows-installer.yml`, `windows-slice.yml`, `frontend-desktop/src-tauri/tauri.conf.json` | `implemented, unverified`; workflow definition is not current run evidence | Release / Service Lifecycle | `REUSE_WITH_ADAPTER` | Windows install/start/stop/update/uninstall restores prior state and leaves no unintended service/network privilege |

New domains remain outside the existing capability baseline:

| ID | Function | Current evidence | Target | Classification / gate |
| --- | --- | --- | --- | --- |
| `BASE-014` | App registry/plugin/WASM | RFC/README only; no host/runtime evidence | Module Host | `NEW_IMPLEMENTATION_REQUIRED` after threat/WIT/OS spike |
| `BASE-015` | Office/Contacts/Calendar/Tasks/Safes/Relay | absent | named domain/service owners | `NEW_IMPLEMENTATION_REQUIRED`; not `REIMPLEMENT` |
| `BASE-016` | Mobile/Web | README placeholders only | client owners | `NEW_IMPLEMENTATION_REQUIRED`; shared API contracts |

## 3. Preservation requirements

| ID | Preserved behavior and relevant existing evidence | Evidence / risk status | Future acceptance result |
| --- | --- | --- | --- |
| `PRES-001` | Owner/MFA/session: `test_api.py::test_passkey_setup_and_password_login`, `test_windows_login.py::test_windows_api_registration_login_and_logout_end_to_end`, `journey.test.tsx` auth/lock flows | Tests present; Windows and DB-backed current run not verified | unchanged owner journeys; expired/replayed/wrong factor denies |
| `PRES-002` | Consent/capability/audit/outbox: `test_nostr_sync.py::test_revoked_patient_consent_stops_outgoing_sync_and_keeps_outbox`, `test_api.py::test_authorization_denial_rolls_back_work_and_persists_audit` | focused tests present; generalized non-health contract missing | all foreground/background paths deny when any policy check fails |
| `PRES-003` | v1 Medical shape: `test_api.py::test_checked_in_openapi_contract_matches_fastapi`, patient/coverage CRUD tests | test present; runtime diff not freshly executed | exact OpenAPI/runtime compatibility or approved major migration |
| `PRES-004` | Blob/MIME/size: `frontend-desktop/tests/documents.test.ts`, `test_document_blobs.py::test_blob_rejects_tampering_wrong_key_missing_and_wrong_identity` | desktop verified; backend set unverified | unsupported/tampered/oversize object is denied without partial publication |
| `PRES-005` | Verify/restore/replace: `frontend-desktop/tests/backup.test.ts`, `test_api.py::test_interrupted_replacement_restores_the_previous_database_pair`, `test_streaming_backup.py::test_streaming_archive_rejects_wrong_passphrase_and_tampering` | desktop verified; backend set unverified | no in-place replacement; cancellation/killpoint retains previous valid state |
| `PRES-006` | SQLCipher/temp/key wrapper: `test_sqlcipher_engine.py`, `test_sqlcipher_storage.py`, `test_windows_key_wrapper.py` | blocked by pinned build and native evidence | clean pinned environment passes journal/temp/wrong-key/wrapper suite |
| `PRES-007` | Opt-in/device-bound sync: `test_nostr_sync.py::test_sync_cannot_be_enabled_when_patient_consent_is_revoked`, `test_pairing_directional_full_import_transfers_history_only_after_decision` | tests present; run unverified | no pre-existing history, revoked consent or unrelated target is transferred |
| `PRES-008` | Causal replay/conflict: `test_causal_patient_store.py::test_two_stores_gap_duplicate_restart_and_no_remote_republication`, `test_sequence_collision_halts_only_affected_epoch_and_quarantines_pending`, `test_changed_event_id_and_sequence_reuse_are_quarantined` | present, partially implemented | replay/dedupe/gap/collision produces no duplicate projection or remote side effect |
| `PRES-009` | Pair/revoke/re-pair/epoch: `test_nostr_sync.py::test_removing_device_requires_fresh_mfa`, `test_received_revocation_persists_marker_and_only_then_allows_wipe`, `test_revoked_device_can_issue_fresh_pairing_epoch_after_explicit_rotation` | synthetic tests present; production/offline claim absent | stale invite, stale epoch and revoked device fail; explicit new pairing succeeds |
| `PRES-010` | Offline/local optionality: Desktop journeys and handoff; `test_offline_health_record_journey_and_encrypted_backup_restore` in `test_api.py` | partial evidence only | core CRUD/unlock/backup runs with relay/cloud/push/VPN/AI unavailable |
| `PRES-011` | Synthetic-data replacement without security reduction | no legacy-data migration required; fixture regeneration is a plan | function/security behavior must be reproducible from generated synthetic fixtures |
| `PRES-012` | Windows shell/IPC/backup/sidecar: `windows-installer.yml`, Tauri UI journey/backup tests | workflow and local frontend evidence; native Windows run not evidenced in this PR | supported Windows environment passes process/IPC/Hello/backup lifecycle |
| `PRES-013` | API/client compatibility: checked-in OpenAPI + `test_checked_in_openapi_contract_matches_fastapi`; new PIM OpenAPI is draft-only | current v1 evidence partial; PIM version policy open | generated breaking-diff and old/new client matrix pass |
| `PRES-014` | i18n/timezone/DST/accessibility: current DE/EN journey fixtures; no PIM implementation | localization contract incomplete | DE/EN, DST, keyboard/screen-reader/responsive cases pass per supported client |
| `PRES-015` | Sync/Messenger key separation | no current multi-account test; existing single-account/sync state is not evidence | `BLOCKED` | cross-account/role key/store/cache/subscription/relay-profile leakage tests fail closed |
| `PRES-016` | Document Safe/Medical separation | architecture-only negative cases; no Document Safe implementation | missing implementation/tests | opaque reference resolves only through VitaFabric; unauthorized copy denied |
| `PRES-017` | No direct DB/FS/key/network for module | plugin contract/RFC only; no hostile runtime test | missing | malformed/hostile module cannot import DB/files/key/socket APIs and host remains responsive |
| `PRES-018` | Logs/events/notifications/remote metadata | tests such as UI diagnostic redaction and existing canary patterns; platform-wide coverage missing | partial | secret/health/vault/Messenger canary scans persistently pass all sinks |
| `PRES-019` | Restore/rotation active-state preservation: interrupted replacement/recovery tests in `test_api.py`, streaming backup tests | tests present; domain-key rotation matrix missing | each killpoint restores previous complete state; no partial active store |
| `PRES-020` | All P0 decisions/controls have positive, negative, replay/tamper and regression evidence | this proposal documents test classes but does not execute them | no implementation PR merges without named test-to-contract trace and result |

## 4. Test maturity

| Evidence state | Included capabilities |
| --- | --- |
| Current verified in handoff | frontend 12/12 Node + 62/62 Vitest; Vite build; local FHIR fixture validator |
| Present but not green in current environment | SQLCipher/backend/restore/sync-dependent suite |
| Present but not run | Windows Tauri/Hello/installer CI, external MDK/Rust host path |
| Experimental | Nostr/Marmot pair/sync, LocalRelay |
| Not evidenced | multi-account isolation, independent MLS interop, FS/PCS, production Relay |

## 5. Test data and migration policy

No productive data migration exists or is required by this proposal. Synthetic
fixtures, experimental pairings, test keys and unpublished formats may be
regenerated. This exception never permits weakening:

- encryption and integrity;
- backup/restore atomicity;
- consent, capability or audit;
- revocation and tombstones;
- user flows;
- negative tests.

The first released storage format must establish versioned migration, read-only
legacy compatibility, backup and rollback planning for future releases.

## 6. Evidence Delta since preflight

Comparing `a5e75ccb317d50dfdf7ffd9f2e2df41dc0405868` to current
`adc016c4346c0d4fcdb15783584011e83b6759d5` yields exactly one added file:

```text
docs/architecture/future-platform/review/platform-2-agent-handoff.md
```

There is no post-preflight application, schema, OpenAPI, contract, key, sync or
test implementation change. The original handoff remains unchanged.

## 7. Reimplementation gate

`REIMPLEMENT_WITH_JUSTIFICATION` is not available for a mere framework or UI
change. Its rationale must show an existing security/ownership/protocol conflict
or no compatible stable contract, and must identify characterization/adapter
work. New domains use `NEW_IMPLEMENTATION_REQUIRED`.
