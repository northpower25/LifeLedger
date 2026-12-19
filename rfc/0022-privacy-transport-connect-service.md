# RFC 0022: Privacy Transport Framework and Connect Service

- Status: Draft
- Type: Architecture RFC
- Owner: Platform Architecture / Platform Core; named maintainers open
- Date: 2026-12-19
- Related RFCs: RFC-0002, RFC-0003, RFC-0004, RFC-0005, RFC-0006,
  RFC-0010, RFC-0010A, RFC-0014, RFC-0016, RFC-0017, RFC-0019
- Related ADR proposals: [ADR-0006](../adr/0006-proposed-connect-service-scope.md)
- Review package: [LifeLedger Platform Architecture Review](../docs/architecture/future-platform/README.md)

## Summary

This proposal defines a transport-neutral host API for communication policies
and an optional LifeLedger Connect Service. Applications describe endpoint,
privacy, authentication, offline and transport requirements; a host policy
engine selects only a compatible, authorized adapter. Installation never
changes system routes, DNS, proxy, firewall or VPN state. System-wide VPN and
native Network Extension behavior require explicit OS-level user consent and
separate platform-specific review.

The proposal does not define Nostr event formats, Marmot/MLS group semantics,
FHIR data contracts, VPN-provider APIs or notification payloads. Existing
RFC-0010A remains the own-device Nostr/Marmot sync proposal.

## Motivation and goals

- Prevent applications/plugins from implementing arbitrary socket/routing
  behavior or downgrading an anonymity/transport policy.
- Support local-only, LAN, HTTPS/WSS, optional HTTP/3/QUIC, proxy, Tor, Nostr
  relay and later WireGuard/system VPN/private-network adapters through one
  versioned policy boundary.
- Keep core/local operation available without Connect, external relays,
  commercial VPN, Marketplace, push service or cloud.
- Make connection decisions and failure states explicit, auditable and
  testable, including DNS, IPv4/IPv6 and network changes.
- Keep Connect least-privilege and unable to decrypt user or Marmot payloads.

## Non-goals

- A promise of anonymity, perfect DNS leak prevention, a universal background
  daemon, a VPN provider partnership, a relay service or end-to-end
  reliability.
- A new cryptographic protocol, custom VPN protocol, global traffic broker or
  mandatory cloud control plane.
- Replacing TLS 1.3, WireGuard, Tor, Nostr, MLS/Marmot or platform network APIs.
- Sharing health data or adding any Health Data path outside VitaFabric.

## Proposal

### Transport Request

Each caller supplies a versioned request containing:

- application identity, operation purpose and data classification;
- endpoint identity and allowed host/port/protocol;
- allowed adapter set and required security properties;
- policy strength `REQUIRED`, `PREFERRED` or `ALLOWED`;
- DNS/IPv4/IPv6, LAN/private-address and proxy constraints;
- connection/idle timeouts, retry/backoff, maximum payload/queue limits;
- whether encrypted offline queueing is allowed and maximum age;
- auth identity/certificate requirements and audit correlation ID.

These are requests, not grants. Host policy checks app signature, current
session, capability and applicable consent, then chooses a supported adapter.
The adapter exposes typed operations; apps/plugins receive no raw socket or
route control. All policy decisions return a typed result: `CONNECTED`,
`QUEUED`, `DENIED`, `UNAVAILABLE`, `POLICY_CONFLICT`, `AUTHENTICATION_ERROR`,
`ENDPOINT_IDENTITY_ERROR`, `DNS_ERROR`, `TIMEOUT`, `QUOTA_EXCEEDED` or
`INTEGRITY_ERROR`. Errors are not converted to successful empty results.

### Transport Profiles

Initial profile names are proposals; each profile is composed of explicit
requirements rather than hidden fallback ordering:

| Profile | Intended scope | Downgrade rule |
| --- | --- | --- |
| `OFFLINE_ONLY` | No network egress. | Any network attempt denied. |
| `DIRECT_TLS` | Application-to-local/remote endpoint with TLS 1.3 and endpoint authentication. | TLS/certificate failure is denied; no cleartext fallback. |
| `DIRECT_QUIC` | Optional HTTP/3/QUIC where UDP and endpoint authentication are supported. | UDP/path failure is denied or queued per request; no implicit downgrade to a weaker policy. |
| `LAN_TLS` | Local network with authenticated endpoint and explicit LAN permission. | No LAN egress unless named capability/user approval. |
| `APP_PROXY` | Named application traffic through SOCKS5 or HTTP CONNECT. | Proxy failure denies/queues; host does not silently use direct. |
| `TOR_REQUIRED` | TCP-based service over configured Tor path with required endpoint constraints. | Tor/DNS/circuit failure denies/queues; direct or non-Tor fallback forbidden. |
| `RELAY_E2EE` | Store-and-forward events whose payloads are already protocol encrypted. | Relay outage is visible; no claim of durable delivery. |
| `PRIVATE_NETWORK` | An explicitly configured private network adapter (for example WireGuard or Tailscale/Headscale). | Network membership is not LifeLedger consent; no endpoint outside the declared private policy. |
| `SYSTEM_VPN` | Explicitly approved system-wide or selected-app VPN using native OS APIs. | Requires OS permission and tested leak controls; connection failure follows fail-closed setting. |

Policy conflict is resolved by denial, never by choosing weaker protection.
Changing from `REQUIRED` to `PREFERRED` requires an explicit app/user policy
change and new audit context. `TOR_REQUIRED` is not satisfied by VPN alone
unless the caller explicitly defines that requirement; anonymity/network
privacy are not interchangeable labels.

### Endpoint Resolver and adapter boundary

Host resolver validates each returned address and redirect against the
requested endpoint and address policy. It blocks private, loopback, link-local
or metadata-service addresses for external requests by default, unless a
specific local/LAN capability is present. DNS changes, rebinding, certificate
identity, redirects and proxy remote-DNS semantics are part of adapter
conformance. No adapter gains filesystem access to credentials/config files;
secrets are supplied through opaque, narrowly scoped host handles.

Adapter registry includes ID, version, supported protocols, OS/platform
matrix, endpoint authentication, DNS behavior, IPv4/IPv6, background
availability, resource limits, license, SBOM, status and test vectors. A
registry entry does not imply support until its tests pass on a named OS
release.

### Connect Service

**Recommendation:** desktop installers include the Connect service package
as a disabled, least-privilege per-user component where this can be done
without changing network state. The package must not register an active
network service or auto-start route on install. Service activation and
background operation require an explicit user choice; if a platform cannot
install it safely disabled, Connect is offered separately. Mobile
OS-compliant service/extension components are enabled only after a user
selects the feature and the OS grants permission. The service runs only when
enabled. Privileged network extensions/drivers are separate signed
components. Connect may route
authorized ciphertext/opaque protocol traffic and provide system interfaces,
but receives no Health keys, passwords, Nostr user keys or MLS state.

Installation, upgrade and removal do not set a route, DNS server, firewall
rule, system proxy, VPN profile, default route, startup policy or auto-start
VPN. The user must explicitly select an application-only, selected-app, private
network or system-wide mode; system VPN additionally requires the OS-native permission.
The UI must report active scope and current route without displaying
misleading “protected” status when health checks fail.

Desktop may run a background per-user service under OS service management
where supported. Android and Apple use platform-approved foreground/
extension APIs and cannot promise a continuously running arbitrary daemon.
When UI is closed, service may receive/store protocol ciphertext if OS
permits; it must never decrypt protected content.

### Lifecycle, state, audit and failure

Connection states: `DISABLED`, `STARTING`, `AWAITING_OS_CONSENT`,
`CONNECTED`, `DEGRADED`, `RECONNECTING`, `BLOCKED_BY_POLICY`, `STOPPING`,
`FAILED`. Each state transition is observable and localized. Reconnect is
bounded exponential backoff with jitter and user-visible retry; no policy
downgrade. Queue entries are encrypted, bounded by count/bytes/age and
deleted only under an explicit retention contract.

Audit records include app ID, profile, adapter/version, endpoint identity or
opaque endpoint token, policy result, timestamps, state and error code. They
exclude payload, credentials, private keys, exact health identifiers and
unnecessary resolved endpoint history. Diagnostic logs are opt-in, local,
redacted, size-bounded and have a reviewed retention/purge contract.

Required profile failure returns a policy error. Optional offline queue may
retain only protocol-protected payloads. No cleartext fallback, silent relay
switch to untrusted endpoint or “success” after unverified delivery.

### VPN modes

1. **Application-only routing** through an in-process/host proxy is the first
   candidate; it affects only calls through that API and is not a system VPN.
2. **Selected application routing** needs app identity and per-platform
   routing APIs; verify exclusions and split DNS.
3. **System-wide VPN** requires separate user selection, native permission,
   explicit route/DNS/IPv6 policy, kill-switch contract and recovery/uninstall
   test. It is not enabled/installed active by default.
4. **Existing system VPN** remains user-owned and unmodified; Connect may
   detect status only if supported and permitted.

Kill-switch behavior cannot be claimed from a tunnel alone. It requires a
platform-specific network enforcement mechanism and negative tests for tunnel
drop, DNS/IPv6, network switch, process crash, system restart, sleep/wake,
existing VPN conflict and uninstall/rollback.

### Nostr/MLS, relay and notifications

Nostr/Marmot adapters transport events produced by their own versioned
contracts. This RFC neither creates a Nostr relay nor defines message
encryption. A relay stores the provided ciphertext and transport metadata; it
must not receive MLS decryption state. `RELAY_E2EE` does not mean hidden
traffic metadata or guaranteed retention.

Notification delivery can use a transport adapter, but app-specific content
is outside this API. Push is best effort. Push payloads are opaque wake hints
or generic text; unlock and renewed authorization are required before content
is fetched/decrypted.

### Commercial VPN providers

Provider adapters are optional and separate from generic transport. Public
WireGuard config availability does not imply a supported provisioning API,
OAuth/account linking, subscription validation or partner rights. Each
provider requires source-verified API documentation or written provider
confirmation, ToS/privacy/licensing/store/legal review and a credential/
rotation design. Do not scrape provider web portals. User-supplied config or
handoff to an official provider application is a possible interim path, after
its own secret and license review. No provider is named as integrated by this
RFC.

## Alternatives

1. **Each app implements networking:** simplest initially but breaks policy
   consistency and plugin capability enforcement; rejected for future apps.
2. **One always-on privileged system VPN daemon:** broad routing feature, but
   large TCB, OS-dependent privileges and user-surprise risk; not default.
3. **Only app-specific proxy, no system VPN ever:** safer and simpler but
   cannot satisfy system-wide VPN use cases. Keep as MVP and defer/optionally
   extend.
4. **Direct-to-Nostr for all communication:** confuses data/message protocol
   with transport policy and cannot serve HTTP, CalDAV, Tor/VPN or local APIs;
   rejected.
5. **Use commercial provider app/API for all routes:** provider lock-in and
   unverified API contracts; keep as optional provider adapter only.

## Privacy, security, and interoperability

- All Health data still passes through VitaFabric; network adapter is not
  Health-data owner.
- Authenticate remote endpoints; TLS 1.3 for direct HTTPS where applicable.
  Do not invent custom cryptographic transport.
- Capability/consent checks occur at host API and protected data boundary;
  no capability is inferred from a selected route.
- DNS, IPv4, IPv6, redirects, proxy resolution, local/private ranges and
  service identity are threat surfaces; validate them per OS and adapter.
- Tor-required calls never fall back to Direct; Tor does not prove anonymity
  against traffic correlation or endpoint compromise.
- Relays see ciphertext and metadata; not all traffic patterns are hidden.
- System-wide VPN may conflict with an existing VPN, corporate network,
  firewall, split DNS, captive portal, app-store policy or local LAN.
- No mandatory network dependency; required offline/local features remain
  usable without Connect or external provider.
- No health record content, secrets or keys in audit, telemetry, transport
  error messages or push payloads.

## Rollout and compatibility

1. RFC review and threat model.
2. Versioned Transport Request / Adapter API contracts and synthetic vectors.
3. App-only proxy/LAN/TLS adapter proof on the existing Windows desktop, no
   system route changes.
4. Nostr/Marmot integration adapter against RFC-0010A independently.
5. Optional per-user Connect service per platform after IPC, installer and
   service isolation review.
6. Native system VPN only after explicit ADR, OS permission, leak matrix and
   legal/store approval.
7. Provider adapters only after API/partner verification and credential/
   commercial review.

API major version changes require manifest compatibility review. Unsupported
adapter/platform combination is rejected. Install, update and uninstall
preserve user settings/data unless explicit authorization; network settings
are removed only if created by Connect and only after confirmation.

## Open questions

- Which host process owns policy and resolver, and how is peer identity
  verified against same-user processes?
- Which precise route policy is acceptable for LAN/private IPs and split DNS?
- What performance/resource and reconnect limits apply on reference hardware?
- Which desktop service manager/user-session model is supported first?
- Which Android/iOS extension entitlements are feasible and store-compliant?
- Does any named provider confirm API/partner access and redistribution
  rights? No such access is assumed.
- Which maintained Nostr relay implementation, if any, meets storage,
  licensing, abuse and maintenance requirements?
- Which notification delivery failures are acceptable to each app?

## Outcome

**Pending review.** This RFC is a proposed architecture boundary, not a
decision that Connect/VPN/provider/relay features are accepted or implemented.
No RFC/ADR status is changed by its creation.
