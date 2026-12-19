# ADR 0006: Proposed Optional Connect Service Scope

- Status: proposed
- Date: 2026-12-19
- Decision makers: pending architecture, security and OS-platform review
- Related RFC: [RFC-0022](../rfc/0022-privacy-transport-connect-service.md)
- Review package: [Technical Constraints](../docs/architecture/future-platform/technical-constraints.md)

## Context

LifeLedger may need networking while its GUI is closed, but a universal
background daemon and system VPN are not available with consistent semantics
across Desktop, Android and iOS. Automatically changing routes, DNS, firewall
or VPN settings would violate user choice and enlarge the privileged trust
boundary. Relays and commercial providers are optional external dependencies.

## Decision

**Proposed:** Define Connect as an optional, least-privilege per-user
service/agent for approved host-mediated network operations. It may be
packaged with an installer but is not enabled for system routing by install.
Default behavior makes no network configuration changes and does not require
Connect for local/offline applications.

Application-only routing and existing user-managed VPN/proxy detection are
earlier candidates than selected-app or system-wide VPN. Any system VPN,
network extension, driver, privileged firewall/route control or OS background
extension is a distinct, signed, platform-specific feature with explicit
user/OS consent, separate threat model, settings, uninstall behavior and
leak tests. The service receives ciphertext and opaque metadata only; no
Health DEK, Nostr identity secret or MLS group key.

## Alternatives considered

- **Always-on privileged system daemon:** broad functionality, but highest
  privilege and privacy impact; rejected as default.
- **No background service:** smallest attack surface, but prevents supported
  desktop receive/store while UI is closed.
- **One identical daemon for every OS:** rejected because Apple mobile,
  Android, Windows, Linux and macOS expose distinct service/network APIs and
  lifecycle constraints.
- **Use an external VPN provider as the Connect service:** creates vendor,
  API, subscription and legal dependency; not appropriate as core.

## Consequences

- Local and core application use remain functional without Connect.
- Background delivery is best-effort, particularly on mobile; no
  always-online guarantee.
- Per-user service/IPC must be hardened; process separation does not
  automatically isolate same-user malware.
- System-wide route, DNS, IPv6 and kill-switch claims require native,
  platform-by-platform evidence and may conflict with existing VPNs.
- Install/update/uninstall need tests proving network configuration is
  unchanged absent explicit permission.
- No commercial provider partnership or provisioning API is implied.

## Open questions

- Which platform starts with application-only routing and which service
  manager supports its lifecycle?
- Does a local Nostr relay belong in Connect or a separate optional process?
- Which exact OS permission prompts and network modes are acceptable?
- What is the approved data-retention and queue policy for offline ciphertext?

## Outcome

Pending review. This proposal does not authorize installation of a service or
system network change.
