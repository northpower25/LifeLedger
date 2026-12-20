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

## 2. Complete capability mapping

| ID | Function | Evidence | Preservation classification | Target owner | Required gate |
| --- | --- | --- | --- | --- | --- |
| `BASE-001` | React/Tauri desktop shell | `frontend-desktop/src-tauri/`, `src/App.tsx`; desktop tests/build in handoff | `REUSE_WITH_ADAPTER` | App Host | module/IPC contract |
| `BASE-002` | FastAPI `/api/v1` sidecar | `backend/lifeledger/app.py`, `test_api.py` | `REUSE_WITH_ADAPTER` | facades/domain owners | characterisation + IPC threat model |
| `BASE-003` | SQLCipher, AES-GCM, blobs | `database.py`, `crypto.py`, `document_blobs.py` and tests | `REUSE_WITH_ADAPTER` | Storage/Key Broker | pinned 4.17.0 baseline; key decision |
| `BASE-004` | Owner setup/lock/session | `identity_store.py`, routes/tests | `REUSE_WITH_ADAPTER` | Identity Service | generalized session contract |
| `BASE-005` | password/TOTP/passkey/Hello | backend/Tauri and tests | `REUSE_WITH_ADAPTER` | Identity/Step-up | Windows evidence; recovery separation |
| `BASE-006` | Patient/Coverage/DocumentReference/Medication/Timeline | routes, VitaFabric-like logic, OpenAPI | `REUSE_WITH_ADAPTER` | VitaFabric | no health bypass |
| `BASE-007` | Consent/capability/audit/outbox | `app.py`, schema and tests | `REUSE_WITH_ADAPTER` | Policy/Core | generic contract, fail-closed jobs |
| `BASE-008` | Backup/validate/restore/replace/recovery | `streaming_backup.py`, app/UI and tests | `REUSE_WITH_ADAPTER` | Storage | killpoints, domain manifest |
| `BASE-009` | Causal event/projection | `causal_*` sources/tests | `REFACTOR` | Domain Sync | separate from bus/audit |
| `BASE-010` | Nostr/Marmot pair and sync | `nostr_sync.py`, Rust host, UI/tests | `REFACTOR` | Device Sync + Messenger adapters | role/key/protocol split |
| `BASE-011` | FULL/NEW_ONLY | `device_management_event.py`, tests | `REUSE_WITH_ADAPTER` | Device Sync | idempotency/history boundary |
| `BASE-012` | OpenAPI | `docs/implementation/openapi.*` | `REUSE_AS_IS` then compatibility gate | API owner | generated/runtime diff |
| `BASE-013` | Windows installer/packaging | workflows/Tauri bundle | `REUSE_WITH_ADAPTER` | Release/Service Lifecycle | signing/update/rollback |
| `BASE-014` | App registry/plugin/WASM | RFCs and README only | `NEW_IMPLEMENTATION_REQUIRED` after proof | Module Host | threat/WIT/OS spike |
| `BASE-015` | Office/Contacts/Calendar/Tasks/Safes/Relay | absent | `NEW_IMPLEMENTATION_REQUIRED` | respective owners | domain contracts; P0 gates |
| `BASE-016` | Mobile/Web | README shells | `NEW_IMPLEMENTATION_REQUIRED` | client owners | cross-client API/OS contracts |

## 3. Preservation requirements

| ID | Preserved behavior | Verification evidence required |
| --- | --- | --- |
| `PRES-001` | Owner, MFA, lock/unlock, session | current UI and backend negative fixtures |
| `PRES-002` | consent/capability/audit fail closed | revoked/expired/missing policy cases on foreground/background |
| `PRES-003` | v1 Medical routes and response shape | checked-in OpenAPI + runtime diff |
| `PRES-004` | MIME/size/viewer/blob AAD | document positive/negative/tamper fixtures |
| `PRES-005` | separate verify/validate/restore/replace; cancel safe | atomic and interrupted restore cases |
| `PRES-006` | SQLCipher/temp/journal/key wrapper/blob | pinned driver and clean environment suite |
| `PRES-007` | opt-in and owner/device-bound sync | no silent history/import broadening |
| `PRES-008` | causal replay/signature/gap/collision/quarantine | focused causal fixture suite |
| `PRES-009` | pair/revoke/recovery/new epoch | stale invite and offline revoke tests |
| `PRES-010` | local core without optional infrastructure | network/relay/cloud/push/AI-off tests |
| `PRES-011` | security guarantees, not synthetic test artifacts | re-generation with no regression |
| `PRES-012` | Windows shell/IPC/backup/sidecar lifecycle | native Windows environment |
| `PRES-013` | API/client compatibility | compatibility matrix and breaking diff |
| `PRES-014` | i18n/timezone/DST/accessibility/responsive | DE/EN and OS/client matrix |
| `PRES-015` | no internal sync/Messenger key coalescing | cross-role/account storage and key tests |
| `PRES-016` | no unauthorized medical copy in Document Safe | opaque-reference and deny tests |
| `PRES-017` | no direct DB/FS/key/network for modules | hostile module tests |
| `PRES-018` | logs/events/notifications/minimal remote metadata | secret/PII canary scan |
| `PRES-019` | restore/rotation preserves active valid state | killpoint matrix |
| `PRES-020` | P0 controls have positive/negative/replay/regression tests | contract-to-test evidence |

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
