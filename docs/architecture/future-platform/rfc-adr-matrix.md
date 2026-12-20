# RFC Change Matrix und ADR Proposal Matrix

- Version: 1.0
- Stand: 2026-12-19
- Status: Vorschläge; bestehende Drafts bleiben Drafts
- Nummerierung: höchste belegte fortlaufende RFC-Nummer ist 0021; 0022 wird
  für das neue Transport-/Connect-Proposal vorgeschlagen. Die bestehende
  Doppelbelegung 0020 ist offen und vor Annahme zu bereinigen.

## 1. RFC Change Matrix

| RFC | Iststatus / Wiederverwendung | Erforderliche Änderung oder Folge | Sprint / Beziehung |
| --- | --- | --- | --- |
| [RFC-0001 Platform Direction](../../../rfc/0001-platform-direction.md) | `Draft`; Produkt-/Plattformrahmen. | Begrenzung auf Personal Data Platform ergänzen, aber LifeLedger/VitaFabric/LifeWeaver Ownership nicht umdeuten. Health Record bleibt Referenz-App; keine Universal-Health-Modelle. | S-026; keine Annahme in dieser Aufgabe. |
| [RFC-0002 Platform Core](../../../rfc/0002-platform-core-architecture.md) | `Draft`; Core services/identity/consent/plugin host. | Shell/Registry, Key Broker, service-process boundary, non-health storage responsibility, Connect optionality und fail-closed boundaries konkretisieren; Core bleibt ohne Health business logic. | S-026–029. |
| [RFC-0003 Identity & Consent](../../../rfc/0003-identity-and-consent-framework.md) | `Draft`; teils Slice Contracts sind darüber hinausgehende Implementierung. | Ergänzen: Purpose-bound step-up grants, device/session revocation, offline expiry/revocation semantics, distinction between auth recovery and data recovery. | S-028; kompatibel mit `identity-authentication-sprint03.md`. |
| [RFC-0004 Capability Model](../../../rfc/0004-capability-and-permission-model.md) | `Draft`; capability naming and baseline. | Manifest request never grants capability; host enforces API, background jobs, event subscription, storage and transport. Namespaced, versioned, revocable scope. | S-028/S-032. |
| [RFC-0005 Event Bus](../../../rfc/0005-event-bus-architecture.md) | `Draft`; local bus is distinct from S-025 domain event store. | Tighten event/audit/notification/sync separation, retention, failure/queue semantics; no health payloads. Resolve RFC-0005 delivery guarantees against S-025 replay. | S-034; do not make platform bus a health event store. |
| [RFC-0006 Plugin Runtime](../../../rfc/0006-plugin-runtime-and-isolation.md) | `Draft`; WASM/Wasmtime/WASI 0.2 proposal; not implemented. | Keep Wasmtime candidate pending version/platform proof. Add resource ceilings, hostile module test vectors, UI component separation and unsupported-host rule. No unisolated fallback. | S-029/S-032; Wasmtime alone is not a security guarantee. |
| [RFC-0007 Application Framework](../../../rfc/0007-application-framework.md) | `Draft`; routes/settings/lifecycle and WCAG target. | Elaborate Shell, App/Navigation/Settings/Notification registries, app metadata, lifecycle and accessibility; keep Health built-in for first slice per ADR-0003. | S-030/S-031/S-039. |
| [RFC-0008 Family & Delegation](../../../rfc/0008-family-and-delegation-model.md) | `Draft`; family roles not needed for own-device stage. | Preserve as later scope; distinguish own-device trust, app capabilities, person-to-person consent and family roles. | Not a prerequisite for S-026–039; only after S-038 and separate review. |
| [RFC-0009 Marketplace](../../../rfc/0009-marketplace-governance-and-trust-framework.md) | `Draft`; Community/Verified/Official taxonomy proposed. | Defer marketplace until signed/offline package, governance and verifiable review rules; labels never imply safe. | After S-039; local install cannot require central Marketplace. |
| [RFC-0010 Sync & Recovery](../../../rfc/0010-zero-knowledge-sync-and-recovery-framework.md) | `Draft`; storage contract and client-owned sync constraints exist. | Align key hierarchy and Domain Key conflict; specify offline revoke, restore/tombstone, retention and old-key rotation. | S-028/S-033/S-037; formal change before key separation. |
| [RFC-0010A Nostr Sync](../../../rfc/RFC-0010A-NOSTR-SYNC.md) | `Draft`; own-device only, broader sharing excluded. | Update implementation status to S-024/S-025 current test path; pin Marmot/NIP versions, metadata, relay failure, interop, dedupe and product gates. Do not mix Nostr/Marmot or expand to community messaging here. | S-037; S-025 already feeds the experimental sync path. |
| [RFC-0011 AI/MCP](../../../rfc/0011-ai-provider-framework-and-health-twin-architecture.md) | `Draft`; LifeWeaver remains optional. | Reaffirm optionality and provider-neutral contract; no Connect, Shell or local core dependency on AI. | S-026 review; future optional work only. |
| [RFC-0012 Sustainability/Governance](../../../rfc/0012-sustainability-governance-and-operations.md) | `Draft`; governance and operations. | Define support/security response, maintainer succession, release approval and privacy-preserving diagnostics for new services. | S-026/S-040. |
| [RFC-0013 VitaFabric Contracts](../../../rfc/0013-vitafabric-data-contracts-and-fhir-governance.md) | `Draft`; authoritative health data owner and FHIR boundary. | Keep FHIR R4/VitaFabric limited to health domain; specify domain keys and sync envelope only after Security/Storage contracts. | S-028/S-033/S-039. |
| [RFC-0014 Core Runtime Boundaries](../../../rfc/0014-core-runtime-platform-boundaries.md) | `Draft`; separates core, VitaFabric, LifeWeaver and apps. | Clarify host service/process boundaries; generic app domains must not be put into VitaFabric or bypass it for Health. | S-026/S-029/S-033. |
| [RFC-0015 FHIR Profiles](../../../rfc/0015-fhir-profiles-and-terminology-governance.md) | `Draft`; repository has profile artifacts but validator evidence open. | Pin official artifacts and checksums, define supported profile release and negative vectors. | S-039; no conformance claim until test evidence. |
| [RFC-0016 API Standards](../../../rfc/0016-platform-api-contract-standards.md) | `Draft`; API version/error conventions. | Add typed cross-process APIs for registry, step-up, Key Broker, transport and notifications; compatibility/error/timeout rules. | S-028/S-030–036. |
| [RFC-0017 Event Schemas](../../../rfc/0017-event-schemas-and-messaging-contracts.md) | `Draft`; versioned local event contracts. | Differentiate UI notification intents, audit, local bus and encrypted VitaFabric sync. Specify retry/dedupe/retention and no sensitive payloads. | S-034/S-037. |
| [RFC-0018 Identity & Consent APIs](../../../rfc/0018-identity-and-consent-apis.md) | `Draft`; API surface. | Add operation-specific step-up proof, audience/domain scope, one-use expiry, revoke semantics, fail-closed errors. | S-028. |
| [RFC-0019 Plugin APIs/SDK](../../../rfc/0019-plugin-apis-and-sdk-contracts.md) | `Draft`; WIT/SDK proposal. | Publish actual WIT and compatibility matrix only after runtime spike; capability checks at host import, constrained UI contract and offline package lock. | S-031/S-032. |
| [RFC-0020 Health Sharing](../../../rfc/0020-health-data-sharing-and-delegation.md) | `Draft`; one of two files claiming 0020. | Do not renumber silently. Resolve duplicate number; preserve own-device sync vs sharing boundary. | S-026 governance task. |
| [RFC-0020 OCR Provider](../../../rfc/0020-ocr-provider-framework.md) | `Draft`; duplicate 0020, omitted from current index. | Decide stable ID and add to index; not a Connect or app framework replacement. | S-026. |
| [RFC-0021 Causal Versioning](../../../rfc/0021-causal-versioning-and-time-evidence.md) | `Draft`; top matter says “not implemented”, while S-025 and test-client report local/transport implementation. | Update maturity/status to partial synthetic implementation; distinguish RFC contract, code, enabled tests and open production gates. Do not claim full event sourcing or timestamp authority. | S-026. |
| **RFC-0022 Privacy Transport & Connect** | **New `Draft` below**; no existing RFC covers transport policy and installed optional system service. | Transport adapter contract, app routing, privacy profiles, fallback, service privilege, VPN OS boundaries, provider/relay policies. Must not duplicate Nostr sync or app-level data semantics. | S-035/S-036; depends on RFC-0003/0004/0014/0016/0017/0019. |

### RFC ordering and overlap rules

1. RFC-0022 governs transport selection and Connect service behavior, not
   Nostr event format, MLS state, FHIR semantics, billing or notification
   contents.
2. RFC-0010A remains own-device data synchronization; future independent
   Messenger contract must explicitly distinguish app payload from health
   sync.
3. RFC-0005 local Event Bus never becomes Nostr transport or VitaFabric
   event-store authority.
4. RFC-0014 defines ownership; RFC-0016 defines cross-boundary APIs;
   technical normative contracts must reside in `specifications/`.
5. Before `Draft → Accepted`, record decision makers, issue/PR review,
   resolved open questions and exact spec/ADR dependencies. Nothing here
   accepts a prior or new RFC.

## 2. Proposed ADRs

| ADR | Status | Decision problem / proposal | Alternatives and consequences | Requires / gates |
| --- | --- | --- | --- | --- |
| [ADR-0005 Unified Application Shell](../../../adr/0005-proposed-unified-application-shell.md) | `Proposed` | Shared host-owned Shell/registries/API contracts, per-platform UI clients; declarative manifest. No third-party executable UI in privileged WebView. | Fully shared React/Tauri mobile avoids duplicate UI but weakens native OS integration/platform guarantees; fully separate native apps improve native integration but duplicate work. Shared contract/design system is balanced option. | RFC-0007/0014/0016/0019; S-030/S-031; accessibility, lifecycle and host-isolation prototype. |
| [ADR-0006 Connect Service](../../../adr/0006-proposed-connect-service-scope.md) | `Proposed` | Optional low-privilege per-user service, no default system network modifications; system VPN separated behind native OS consent. | Always-on privileged daemon is simpler to integrate but expands TCB and user surprise; app-only proxy is safer but not system-wide. Recommend application-level first, system route later and independently. | RFC-0022; S-035/S-036/S-038; OS-specific consent/kill-switch evidence. |
| [ADR-0007 Domain Key Separation](../../../adr/0007-proposed-domain-key-separation.md) | `Proposed / CONFLICTING` | Future apps require independently protected keys per domain; the existing single-Slice-DEK requirement remains until a new contract/migration is approved. | One key simplifies backup but magnifies compromise and violates isolation; domain keys improve containment at cost of recovery/rotation complexity. | RFC-0010/0013/0014; Security/Storage Contracts; S-028/S-033; owner/security review required. |

An ADR proposal is not an accepted decision. Do not update source code or
contracts on the assumption that one of these alternatives has been accepted.

## 3. Platform 2.0 governance additions

| Record | Status | Scope | Relationship |
| --- | --- | --- | --- |
| [ADR-0008 Shared Personal Information Services](../../../adr/0008-proposed-shared-personal-information-services.md) | `proposed` | Contacts/Calendar/Tasks ownership; Office UI boundary | formalizes sponsor direction DEC-004, not a new accepted contract |
| [PIM contract drafts](../../../specifications/contracts/drafts/) | `draft` | service schemas, APIs, capabilities, events and tests | subordinate to ADR-0008 review; cannot override approved Health/Security/Storage contracts |
| Threat, storage and process proposals | `proposed` | security, key, backup, service and IPC boundaries | identify changes/dependencies; no automatic RFC or contract change |

No new RFC is allocated by this consolidation. RFC-0020 remains twice allocated
and must not be silently renumbered. A future RFC number for these proposals must
be confirmed by Maintainer governance after separate scope review.

ADR-0008 intentionally does not resolve:

- the ADR-0007 Single-DEK/domain-key conflict;
- database/process topology;
- invitation key-envelope or sync protocol;
- Medical Document Safe duplication;
- API and backup EOL policy.
