# Platform 2.0 Threat Model Proposal

- Version: 0.1
- Status: `DRAFT / PROPOSED — NOT A COMPLETED SECURITY REVIEW`
- Deliverable: `DEL-005`
- Trace: `SEC-001..011`, `GAP-P2-005`, `OAD-PLAT-006`

## 1. Scope and assurance

This proposal identifies assets, flows, adversaries, trust boundaries,
countermeasures and required negative tests for the target architecture. It does
not certify the current implementation, Tauri, FastAPI, SQLCipher, Marmot/MLS,
plugins or operating-system services.

## 2. Assets

| Asset class | Protection objective |
| --- | --- |
| Owner identity, MFA and recovery | availability, authenticity, anti-replay, no key/session confusion |
| Health, PIM, document and vault records | confidentiality, integrity, field/object authorization, provenance |
| Messenger messages, `nsec`, MLS state, relay profiles | account isolation, forward access control, integrity |
| Device pairing and sync epochs | authenticity, revocation monotonicity, replay resistance |
| Domain keys and key handles | non-export, domain/AAD binding, rotation/recovery separation |
| SQLCipher stores, blobs and backups | authenticated encryption, atomic restore, no active-state damage |
| Capabilities, consent grants and invites | least privilege, expiry, purpose binding, revocation |
| Audit and diagnostics | tamper evidence, minimization, availability, no sensitive payload |
| Network/VPN policy | no unexpected route or privacy downgrade |

## 3. Actors and attacker model

| Actor | Capabilities assumed |
| --- | --- |
| Malicious or compromised plugin | attempts host imports, DB/file/key/network access, resource exhaustion |
| Malicious local application/process | same-user IPC spoofing, file observation, replay and denial |
| Untrusted web content | origin/script/command abuse, navigation and oversized-input attacks |
| Local administrator | OS configuration, process inspection and service manipulation |
| Kernel/root compromise | arbitrary read/write/observation; outside primary containment claim |
| Malicious relay/network/provider | drop, reorder, replay, retain, censor and correlate ciphertext |
| Collaborator/recipient | malicious invites, stale grants, replay, unauthorized field export |
| Restored attacker-controlled backup | stale revocation, malformed version, key/tamper substitution |
| Accidental user/operator error | wrong restore, duplicate install, privilege approval, key loss |

## 4. Data-flow model

```text
WebView --TB-01--> Rust/Tauri Host --TB-02--> FastAPI/domain facades
                                             |--TB-03--> SQLCipher/blob store
                                             |--Key API--> Key Broker
                                             |--Audit--> local audit
                                             |--Event intent--> local bus
Domain service --TB-05--> transport adapter --> relay/cloud/NAS
Plugin --TB-04--> WASM host imports --> allowed domain operation
App/service --TB-06--> native OS broker --> network/notification OS API
```

## 5. Threat and misuse register

| Threat ID | Scenario | Trust boundary/assets | Proposed controls | Residual risk | Negative tests |
| --- | --- | --- | --- | --- | --- |
| `TM-01` | WebView origin invokes Tauri command | `TB-01` | origin allowlist, host authority, session/audience, CSP | UI-process compromise can attempt permitted operations | wrong origin, stale session, oversized body, command not allowlisted |
| `TM-02` | Same-user process spoofs sidecar peer | `TB-02` | launch identity, nonce/challenge, process epoch, replay/size limits | filesystem permissions may be insufficient on compromised OS | spoofed token, replay, stale process, body limit |
| `TM-03` | Wrong domain AAD/key decrypts ciphertext | `TB-03` | domain/version/purpose-bound handles and AAD | compromise in key-broker TCB | cross-domain and old-version substitution |
| `TM-04` | Plugin escapes via FS/network/key imports | `TB-04` | WIT allowlist, fuel/RAM/time/disk/network limits, mediated UI | sandbox bugs and unsupported-host variance | malformed WASM, loop, memory growth, path/socket attempt |
| `TM-05` | Relay replays/reorders/delays a revoked epoch | `TB-05` | signatures, causal IDs, idempotency, monotonic revocation | already-decrypted copies cannot be recalled | duplicate, out-of-order, stale revoke, malicious relay |
| `TM-06` | Privileged service broadens scope or survives uninstall | `TB-06` | exact IPC commands, OS consent, signed service package, cleanup snapshot | OS-specific persistence and admin override | crash/reboot/uninstall/upgrade with no network-policy residue |
| `TM-07` | Password Safe leaks through unlocked UI/log/clipboard | `TB-07` | isolated key/workspace, step-up, short clipboard, redaction, capture policy best effort | screenshots/accessibility/admin/debugger can observe displayed data | locked, expired step-up, clipboard timeout, log scan |
| `TM-08` | Cloud/NAS infers sensitive lifecycle from metadata | `TB-08` | opaque IDs, minimal metadata, padding/bucketing review, rotation | size/timing correlation and provider retention | metadata allowlist scan, stale object, provider loss |
| `TM-09` | Restore replaces a valid active store with corrupt/stale backup | backup boundary | full validate before replace, owner/version/checksum/key gates, independently trusted monotonic tombstone/revocation state, killpoint rollback; otherwise quarantine uncertain PIM/shared objects | interrupted storage failures and absent external revocation authority require tested recovery | tamper, truncation, wrong owner/key, disk full, stale revocation with and without authority |
| `TM-10` | Search/caches/notifications reveal denied fields or counts | domain boundary | pre-filtered index, field ACL, generic notifications, redacted audit | timing attacks may remain | unauthorized list/search/count/cache/subscription |
| `TM-11` | Family/contact relation grants implicit access | collaboration | explicit invitation/acceptance and recipient capability | user may misunderstand prior export reach | relation-only access, declined invite, expired grant |
| `TM-12` | Diagnostic export contains secret or health marker | all boundaries | schema allowlist, redaction tests, opt-in, no raw object logging | third-party libraries may emit unexpected logs | secret canary, PII/Messenger/Vault marker scan |
| `TM-13` | Nostr/Messenger identity is reused for internal sync or relay | key/account boundary | separate stores, service IDs, key types, relay profiles and epochs | migration of a legacy install requires reauth | cross-role key, account switch, relay access |
| `TM-14` | Stale old client bypasses new field policy | API/event boundary | server-side revalidation, negotiated major/capability, unknown-version deny | revocation metadata delay on offline client | old client, cached capability, unknown schema major |
| `TM-15` | Audit outage or event replay causes unsafe side effects | local bus/audit | explicit failure behavior, idempotent consumers, effect journal | durable external delivery has no absolute guarantee | audit outage, duplicate event, crash after external effect |

## 6. Security controls and invariants

- Identity, authentication recovery and data recovery are separate.
- Four-stage authorization is mandatory on every path, including jobs and
  retries.
- A key handle is not a bearer key; it is bound to domain, actor, purpose,
  session, version and operation.
- SQLCipher, AES-256-GCM and Argon2id assumptions remain contractually in force.
- Unknown key/schema/API major versions fail closed.
- Events and logs never carry secrets or health, vault or messenger payloads.
- Remote providers are not authoritative.
- Password Safe never relies on a normal unlocked app session alone for access.
- Revocation is monotonic and checked again at consumption.

## 7. Residual-risk register

| Risk | Proposed disposition |
| --- | --- |
| Compromised same-user process or OS | outside containment unless an OS feature provides evidence; explicitly record |
| Root/kernel/admin compromise | not prevented; backup and external detection are limited |
| Revealed screen/clipboard/previous export | cannot be recalled; minimize lifetime and display |
| Remote timing/size correlation | privacy residual; consider padding and scheduling |
| Offline recipient retains old epoch | revocation takes effect on authenticated reconnect; user warning |
| MLS key-state and interoperability maturity | block production and do not claim FS/PCS without independent evidence |
| Cryptographic library or sandbox vulnerability | pin, review, update, CVE and compatibility process required |

## 8. Required review and test package

The future Security review must include:

1. exact supported OS and process topology;
2. reviewed data-flow diagrams and key/API ownership;
3. negative tests for every `TM-*` row;
4. dependency/license/SBOM and pinned protocol evidence;
5. memory, crash dump, swap, clipboard, screenshot, accessibility and logging
   assumptions per OS;
6. restore, revocation, rotation and rollback killpoint drills;
7. explicit acceptance, deferral or block for every residual risk.

## 9. Gate

Privileged services, third-party executable plugins and production messaging
remain `BLOCKED_FOR_IMPLEMENTATION` until a responsible Security reviewer
upgrades this draft to reviewed threat-model evidence.
