# ADR 0005: Proposed Unified Application Shell and Registry

- Status: proposed
- Date: 2026-12-19
- Decision makers: pending architecture, security and product review
- Related RFCs: [RFC-0007](../rfc/0007-application-framework.md),
  [RFC-0014](../rfc/0014-core-runtime-platform-boundaries.md),
  [RFC-0016](../rfc/0016-platform-api-contract-standards.md),
  [RFC-0019](../rfc/0019-plugin-apis-and-sdk-contracts.md)
- Review package: [Architecture concept](../docs/architecture/future-platform/architecture-concept.md)

## Context

LifeLedger needs a common experience across a Health Record, Messenger,
Password Vault and future Office applications. RFC-0007 already proposes
shared routes/settings and an application model, but does not settle a
manifest/registry contract, host UI isolation, per-platform rendering model,
or how third-party UI differs from trusted built-in apps. The existing
Tauri/React Shell is a Windows test client; Flutter Mobile and React Web are
placeholders.

## Decision

**Proposed:** Keep a host-owned Shell and stable versioned application
contracts. Applications register a signed, local manifest for capability
requests, namespaced navigation, settings schema, locale resources, app-owned
domain, dependencies and lifecycle. The host validates these descriptors and
determines visibility/access; the manifest does not authorize an operation.

Use the existing Tauri 2 + React/TypeScript Shell for the current Windows
slice. Preserve a shared declarative route/settings/API contract and design
system across target clients, but do not require one UI runtime across Desktop,
Mobile and Web. Evaluate Flutter for native mobile separately. Third-party
executable UI is not loaded into the privileged host WebView; until a reviewed
per-platform rendering sandbox exists, extensions may register declarative
navigation/settings only and run non-UI logic through a capability-limited
runtime.

LifeLedger Health Record remains integrated in the current slice per
[ADR-0003](0003-first-slice-application-boundary.md); future apps do not become
Health-data owners and cannot bypass VitaFabric.

## Alternatives considered

- **One React/Tauri UI on all targets:** maximizes component reuse, but mobile
  native APIs, accessibility and background/security behaviors vary, and a
  shared WebView does not provide equivalent isolation.
- **Fully independent native apps:** best OS integration, but duplicates
  app contracts, navigation and settings and risks behavior drift.
- **All apps are WASM plugins:** attractive isolation boundary for logic, but
  Wasmtime/WASI support across mobile/browser and rendering UI are unproven;
  also unnecessary for the built-in Health Record.
- **Load arbitrary JavaScript in the main WebView:** rejected because access
  to host commands/session context can turn a UI extension into a trusted
  process component.

## Consequences

- Users can get a common navigation/settings experience without requiring the
  same widget toolkit on every platform.
- A declarative registry adds schema/version/migration and accessibility work.
- Signed package identity is integrity, not a security review or proof of
  trust. Authorization remains host-side.
- Built-in and third-party apps need explicit trust class and process boundary;
  the host cannot claim isolation if code shares its privileged process.
- Additional clients require compatibility and manual accessibility tests.
- This proposal does not accept RFC-0007/0006 or authorize plugin execution.

## Open questions

- Which client implementations are supported and for how long?
- Which UI extension contract is secure and practical on each OS?
- How are local package signatures and offline dependency lockfiles rooted?
- How are schemas, localization assets, route conflicts and rollback managed?

## Outcome

Pending review. Do not treat the proposal as accepted or implemented.
