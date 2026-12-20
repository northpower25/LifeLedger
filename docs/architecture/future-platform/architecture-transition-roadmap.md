# Platform 2.0 Architecture Transition Roadmap

- Version: 0.1
- Status: `DRAFT / PROPOSED`
- Scope: documentation, review, characterization and future implementation gates

## 1. Transition principles

1. preserve first-slice function before extracting boundaries;
2. add facades/contracts before moving code;
3. keep Health in VitaFabric;
4. never infer implementation approval from a proposal;
5. separate protocol, identity, key and process migrations;
6. migrate with backup, rollback and killpoints;
7. preserve local operation at every stage.

## 2. Workstreams

| Workstream | Deliverables | Gate |
| --- | --- | --- |
| W0 Governance | DEL-001/002 drafts, Owner reviews | ADR-0008 remains proposed until recorded |
| W1 Baseline | DEL-003 characterization freeze | no refactor before trusted baseline |
| W2 Security | DEL-005/006/008 | no key/process/plugin code before approval |
| W3 Storage/contracts | DEL-009/010 | no breaking format or cloud adapter |
| W4 Shared PIM | Contacts/Calendar/Tasks facade and implementation in future PRs | P0 domain and key decisions |
| W5 Sync/Messenger | DEL-007 role split | protocol/interop/security proof |
| W6 Modules/services | DEL-011 and OS spikes | untrusted runtime proof |
| W7 Readiness | DEL-012 signed evidence | independent human approval |

## 3. Dependency and Go/No-Go plan

| Sequence | Go criteria | No-Go result |
| --- | --- | --- |
| A: Owner review | ADR-0008 source ownership, Security/Privacy scope and open decisions assigned | documentation stays proposed; no PIM implementation |
| B: baseline freeze (`DEL-003`) | clean pinned environment, golden API/DB/backup/IPC/UI fixtures, exact results | stop boundary refactor |
| C: threat/process (`DEL-005/008`) | TCB, IPC and OS residual risks reviewed | plugin/service/privileged work blocked |
| D: key/backup (`DEL-006`) | accepted key/backup/recovery/rollback decision | no crypto/storage migration |
| E: PIM contracts (`DEL-002`) | schema/API/capability/merge/invite negative fixtures reviewed | no shared-service implementation |
| F: PIM facades | adapters preserve existing slice; no direct DB | characterize and roll back |
| G: storage/cloud (`DEL-009`) | metadata, deletion, provider-loss and offline contract accepted | no remote adapter/default |
| H: protocol roles (`DEL-007`) | pins, independent vectors, malicious relay, key/account isolation | keep experimental |
| I: module runtime (`DEL-011`) | sandbox, WIT, quotas, package/lifecycle proof per OS | module unsupported |
| J: release (`DEL-012`) | P0/P1 evidence, security/privacy/restore/license/manual approvals | no real data/release |

## 4. Recommended PR sequence

1. **PR-A (this proposal):** governance, architecture, contracts, threat model and plans.
2. **PR-B Baseline Freeze:** golden fixtures and reproducible environment only.
3. **PR-C SQLCipher/CI:** pinned build and test inventory; no format change.
4. **PR-D Identity/Key Decision Implementation Spec:** accepted migration and rollback package only.
5. **PR-E Platform Policy/IPC:** narrow facades and characterization tests.
6. **PR-F Contacts Service:** add-only service after reviewed contract.
7. **PR-G Calendar Service:** timezone/recurrence/invite vertical slice.
8. **PR-H Tasks Service:** origin/reference/conflict vertical slice.
9. **PR-I Office Adapter:** UI consumes service APIs; no PIM owner.
10. **PR-J Collaboration:** invite/accept/revoke/epoch integration.
11. **PR-K Storage Domains:** no-move or migration under approved key plan.
12. **PR-L Messenger Roles:** split account/domain from device sync.
13. **PR-M Plugin/WASM spike:** unsupported-host rule and hostile fixtures.
14. **PR-N Optional Services:** notifications, relay/connect one at a time.
15. **PR-O Readiness:** signed release evidence and residual-risk review.

These are proposal sequence IDs, not implementation approvals or existing PRs.

## 5. Plans for DEL-003, DEL-004 and DEL-012

### `DEL-003` Baseline Freeze plan

- Inventory exact API, DB/schema, blob, backup, Tauri command, UI journey and
  sync fixtures at a fixed known commit.
- Use current historical and preflight references; preserve only function and
  contracts, not unpublished synthetic files/pairings.
- Execute in clean Linux and Windows environments with pinned SQLCipher/MDK
  dependencies.
- Record command, environment, result, skipped tests and known pre-existing
  failures.
- Approval: Maintainer + QA + Security for security-sensitive characterization.

### `DEL-004` SQLCipher/CI reproducibility plan

- Define a deterministic SQLCipher 4.17.0 acquisition/build path.
- Pin source, checksums, compiler, temporary-directory and platform requirements.
- Add Linux and Windows clean-environment test jobs in a later PR.
- Classify every current backend failure as baseline, environmental or code.
- Approval requires green suite or explicitly reviewed pre-existing inventory;
  no production claim from installation alone.

### `DEL-012` Readiness and release evidence plan

- Collect exact CI/build/test commands and artifact versions.
- Produce synthetic FHIR, backup/restore, key rotation, revocation, plugin and
  OS matrices.
- Run dependency/license/SBOM and independent Security/Privacy review.
- Record manual Accessibility, recovery and OS privilege approvals.
- Require all P0 closed and affected P1 accepted/mitigated.
- Produce a human-signed release decision; this architecture PR performs none
  of these approvals.

## 6. Test matrices by deliverable

| Deliverable | Positive | Negative | Regression | Approval |
| --- | --- | --- | --- | --- |
| DEL-001 | stable owner/model/API | Office/other app direct owner denied | health slice unchanged | Architecture/Platform |
| DEL-002 | each PIM CRUD/share | field/private/medical leakage | existing routes unchanged | Domain/Security/Privacy |
| DEL-003 | journeys/golden states | tamper/stale/corrupt fixtures | exact baseline | QA/Maintainer |
| DEL-004 | clean pinned DB suite | unpinned/insecure temp fail | existing storage tests | Platform/Security |
| DEL-005 | control mapping | every TM threat test plan | no overclaim | Security |
| DEL-006 | rotate/recover domain | cross-domain/wrong owner/rollback | v3 read/restore | Crypto/Privacy/Owner |
| DEL-007 | role/account isolation | cross-key/replay/relay abuse | FULL/NEW_ONLY preserved | Protocol/Security |
| DEL-008 | crash/restart/install | stale IPC/privilege leak | local app unaffected | Platform/OS/Security |
| DEL-009 | offline/opaque adapter | metadata/tamper/provider loss | restore atomicity | Storage/Privacy |
| DEL-010 | negotiated versions | unknown major/stale client | v1 routes preserved | API/Client owners |
| DEL-011 | valid manifest/limit | escape/DoS/malformed/unknown | host survives failure | Security/Platform |
| DEL-012 | full release matrix | all critical negatives | historical function | Maintainer/Independent reviewers |

## 7. Release gates

No public release with real data, productive Messaging/Relay, privileged Connect,
third-party executable plugins or a new cryptographic/store format is allowed by
this roadmap. Every gate must have named owner approval and persistent
evidence.
