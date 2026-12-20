# LifeLedger

**Your Health. Your Data. Your Timeline.**

LifeLedger is a planned local-first, privacy-first personal health platform.
This repository is an architectural foundation, not a working product. It does
not yet provide applications, services, deployments, FHIR conformance, AI
capabilities, or a security guarantee. Do not use it to store real health data
or make medical decisions.

## LifeLedger Platform Architecture

LifeLedger is envisioned as a local-first personal health platform. The
personal health record is its first reference application; applications,
integrations and AI capabilities are intended to use shared, secure platform
contracts rather than access data stores directly.

The platform's component responsibilities remain distinct:

- **LifeLedger** owns the health-record product experience and applications.
- **VitaFabric** owns health-data integration, FHIR mapping, provenance and
  storage abstraction. Health data must pass through VitaFabric.
- **LifeWeaver** owns optional AI providers, MCP and agents.

The first offline vertical slice is bounded by its
[implementation contract](docs/implementation/first-offline-slice.md) and
applicable reviewed specifications. RFC-0001 through RFC-0014 are architecture
proposals and are not collectively marked accepted. The implementation target
is a Windows desktop client using Tauri, a local FastAPI service, SQLite behind
VitaFabric, and the integrated Health Record. Its original slice supports only
synthetic `Patient`, `DocumentReference`, and `MedicationStatement` resources,
plus timeline and encrypted backup/restore. Later work now includes a
synthetic Marmot/Nostr test path; this does not change the slice boundary or
authorize production use. Plugins, marketplace, AI, family features,
Home Assistant, and external integrations remain outside the original slice.

The [implementation contract](docs/implementation/first-offline-slice.md)
records fixed implementation assumptions, backlog, API, storage schema and
test plan. The project owner reports a successful synthetic Windows offline
journey and has conditionally accepted the slice for continued sprint work.
Test-environment details and Windows IPC/security checks remain open; see the
[Windows test protocol](docs/implementation/windows-testprotokoll.md).
Same-user process isolation is not claimed. Do not use the test slice with real
health data or make medical decisions.

The current code-based implementation baseline is documented in four separate
German IST documents:

- [NOSTR, Marmot, Pairing und Gerätesync](docs/implementation/ist-stand-nostr-marmot.md)
- [Authentifizierung und MFA](docs/implementation/ist-stand-authentisierung-mfa.md)
- [Datenspeicherung und Verschlüsselung](docs/implementation/ist-stand-speicherung-verschluesselung.md)
- [Aktueller Slice-IST-Stand](docs/implementation/ist-stand-slice.md)

These documents distinguish implemented behavior from drafts, experiments,
historical contract text and unverified production gates.

The architecture is design intent, not a statement of implemented features.
The current implementation status, platform gaps and proposed future
architecture are tracked in the
[LifeLedger Platform Architecture Review](docs/architecture/future-platform/README.md).

## Repository layout

| Path | Purpose |
| --- | --- |
| `.github/` | Repository templates and workflows |
| `backend/` | Planned backend services |
| `frontend-web/` | Planned web client |
| `frontend-mobile/` | Planned mobile client |
| `frontend-desktop/` | Planned desktop client |
| `platform/vitafabric/` | VitaFabric platform |
| `platform/lifeweaver/` | LifeWeaver platform |
| `plugins/` | Future extension ecosystem |
| `integrations/` | External integrations, including Home Assistant |
| `docs/` | Project documentation and guidance |
| `specifications/` | Authoritative technical standards and design specifications |
| `tests/` | Cross-component test organization |
| `tools/` | Reserved for future developer tooling |
| `docker/`, `kubernetes/` | Reserved deployment configuration locations |
| `infrastructure/` | Infrastructure and operational architecture |
| `branding/` | Brand identity resources |
| `assets/` | Shared diagrams, images, screenshots, and presentations |
| `adr/`, `rfc/` | Architecture decisions and community proposals |

See the [platform vision](https://github.com/northpower25/LifeLedger/blob/main/docs/concept),
the [architecture overview](docs/architecture/README.md), the
[repository migration report](docs/architecture/repository_migration_report.md),
the [assessment and roadmaps](docs/roadmap/README.md), and
[CONTRIBUTING](CONTRIBUTING.md) to learn more.

## Get involved

The backend development instructions are in [backend/README](backend/README.md).
Current implementation status and acceptance limitations are recorded in the
[slice review](docs/review/offene-informationen-erste-testversion.md).
Architecture decisions are documented through [ADRs](adr/) and [RFCs](rfc/).
See [governance](docs/governance/README.md) for decision-making and
[SECURITY](SECURITY.md) for private vulnerability reporting.

## License

LifeLedger is licensed under the [GNU Affero General Public License v3.0 only](LICENSE).
