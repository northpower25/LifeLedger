# LifeLedger Platform – Architekturprüfung und Umsetzungsrahmen

- Version: 1.0
- Stand: 2026-12-19
- Status: Architekturvorschlag; keine neuen Entscheidungen angenommen
- Bewerteter Stand: Branch `main`, Commit `29fb2ee5a0bcb9d391a8bb7103a5e04b248530ab`
- Daten: ausschließlich synthetische Testdaten

## Zweck und Lesereihenfolge

Dieses Dokumentenpaket aktualisiert den Repository-Abgleich für eine
plattformweite LifeLedger-Vision. Es ergänzt bestehende RFCs, ADRs,
Spezifikationen und Roadmaps, ersetzt sie nicht und erteilt keine
Implementierungs- oder Produktionsfreigabe. Bei Konflikten gilt weiterhin die
[Dokumentenrangfolge](../../../.github/copilot-instructions.md) sowie die
konkrete Geltungsbereichsregel des jeweiligen Vertrags. Alle hier neu
formulierten Architekturentscheidungen sind **PROPOSAL** oder **OPEN
QUESTION**, bis der vorgesehene Review sie akzeptiert.

1. [Repository Assessment](repository-assessment.md) – verifizierter Stand,
   Reifegrade, Widersprüche und aktuelle Blocker.
2. [Architecture Concept](architecture-concept.md) – Zielmodell, Grenzen,
   Alternativen und Mermaid-Abläufe.
3. [Gap Analysis](gap-analysis.md) – priorisierte, rückverfolgbare Maßnahmen.
4. [Technical Constraints](technical-constraints.md) – Plattformgrenzen und
   Restrisiken.
5. [RFC/ADR Change Matrix](rfc-adr-matrix.md) – bestehende RFCs,
   vorgeschlagene Änderungen, Draft-RFC-0022 und ADR-Vorschläge.
6. [Sprint Roadmap](sprint-roadmap.md) – vorgeschlagene, abhängigkeitengesteuerte
   Sprints S-026 bis S-040 ohne Termine.
7. [Readiness and Traceability](readiness-traceability.md) – messbare Gates,
   Tests und Requirement-to-Acceptance-Zuordnung.
8. [Platform 2 Handoff](review/platform-2-agent-handoff.md) – verbindliche
   Preflight-/Readiness- und Requirement-IDs.

## Platform 2.0 consolidation package

The following documents implement the `READY_WITH_CONDITIONS` documentation
scope. Every item remains `DRAFT` or `PROPOSED`.

1. [Platform Vision 2](platform-vision-2.md)
2. [Platform and Service Boundaries](platform-service-boundaries.md)
3. [Threat Model Proposal](threat-model-proposal.md)
4. [Shared Personal Information Services](shared-personal-information-services.md)
5. [Collaboration and Sharing Model](collaboration-and-sharing-model.md)
6. [Identity and Cryptographic Domains](identity-and-cryptographic-domains.md)
7. [Nostr/Marmot Role Separation](nostr-marmot-role-separation.md)
8. [Storage and Cloud Adapter Model](storage-and-cloud-adapter-model.md)
9. [App and Service Module Framework](app-and-service-module-framework.md)
10. [API Compatibility Proposal](api-compatibility-proposal.md)
11. [Slice Functional Preservation Matrix](slice-functional-preservation-matrix.md)
12. [Architecture Transition Roadmap](architecture-transition-roadmap.md)
13. Draft contracts:
   [Contacts](../../../specifications/contracts/drafts/contacts-service-v1.md),
   [Calendar](../../../specifications/contracts/drafts/calendar-service-v1.md),
   [Tasks](../../../specifications/contracts/drafts/tasks-service-v1.md)
14. Proposed [ADR-0008](../../../adr/0008-proposed-shared-personal-information-services.md)

## Evidence delta from the preflight

The only repository change between preflight
`a5e75ccb317d50dfdf7ffd9f2e2df41dc0405868` and current handoff HEAD
`adc016c4346c0d4fcdb15783584011e83b6759d5` was the addition of the handoff
itself. No application, test, schema, contract or OpenAPI evidence changed.

## Statusbegriffe

| Status | Bedeutung |
| --- | --- |
| `IMPLEMENTED` | Code oder automatisierte Tests sind im bewerteten Checkout vorhanden. Keine Aussage über Produktionssicherheit. |
| `SPECIFIED` | Vertrag oder überprüfbare Spezifikation ist vorhanden; Implementierung kann fehlen. |
| `DRAFT` | RFC, Plan oder Vertrag ist nicht als endgültig angenommen dokumentiert. |
| `PROPOSED` | Neue Empfehlung dieses Pakets; erfordert Review/Annahme. |
| `MISSING` | Im überprüften Checkout kein Beleg für die Fähigkeit gefunden. |
| `CONFLICTING` | Dokumentierte Vorgaben oder Implementierungsstände widersprechen sich. |
| `BLOCKED` | Implementierung/Freigabe darf ohne benannte Entscheidung oder Nachweis nicht fortfahren. |

`IMPLEMENTED` beschreibt nur den angegebenen synthetischen Umfang. Tests,
Owner-Rückmeldungen und CI-Nachweise sind jeweils als solche gekennzeichnet;
sie werden nicht zu einer unabhängigen Sicherheitszertifizierung
hochgestuft.

## Verbindliche Grenzen und Empfehlung in Kürze

- LifeLedger/Core enthält keine Gesundheitsmodelle, kein FHIR-Mapping, keine
  Connector-Implementierung, keine Sync-Engine und keine AI. VitaFabric bleibt
  alleiniger Health-Data-Gateway und FHIR-R4-Eigentümer; LifeWeaver bleibt
  optional.
- Der Health Record bleibt im bestehenden Offline-Slice integriert. Spätere
  Applications erhalten eine hostvermittelte, versionsgebundene
  Application-Schnittstelle; Drittanbieter-JavaScript wird nicht im
  privilegierten Shell-WebView ausgeführt.
- **Ein Schlüssel pro App-Domain ist das Ziel**, nicht der derzeitige
  Slice-Vertrag: Sprint 03 beschreibt einen gemeinsamen DEK für die
  geschützten Slice-Daten. Die Domain-Isolation ist deshalb ein expliziter
  Vertrags-/Migrationsblocker und darf nicht stillschweigend umgesetzt werden.
- Ein universeller OS-Daemon oder ein systemweites VPN ist kein
  plattformneutraler Kern. Connect wird als optionaler, niedrig privilegierter
  Dienst mit nutzerbestätigten Betriebssystem-Erweiterungen und strikt
  getrennten Routing-Profilen vorgeschlagen.
- Nostr Relay, Nostr-Protokoll, Marmot/MLS und LifeLedger-Anwendungssemantik
  bleiben getrennte Schichten. Relays erhalten Ciphertext, nicht MLS-Schlüssel.
- Dokumentation allein bedeutet weder Platform Readiness noch
  Produktionsreife. Ausschließlich synthetische Daten sind bis zu einer
  gesonderten Freigabe zulässig.

## Verwandte maßgebliche Dokumente

- [RFC-0002 – Platform Core](../../../rfc/0002-platform-core-architecture.md)
- [RFC-0006 – Plugin Runtime](../../../rfc/0006-plugin-runtime-and-isolation.md)
- [RFC-0007 – Application Framework](../../../rfc/0007-application-framework.md)
- [RFC-0010 – Zero-Knowledge Sync](../../../rfc/0010-zero-knowledge-sync-and-recovery-framework.md)
- [RFC-0010A – Nostr Sync](../../../rfc/RFC-0010A-NOSTR-SYNC.md)
- [RFC-0014 – Core Runtime Boundaries](../../../rfc/0014-core-runtime-platform-boundaries.md)
- [RFC-0016 – API Standards](../../../rfc/0016-platform-api-contract-standards.md)
- [RFC-0017 – Event Contracts](../../../rfc/0017-event-schemas-and-messaging-contracts.md)
- [RFC-0019 – Plugin APIs](../../../rfc/0019-plugin-apis-and-sdk-contracts.md)
- [RFC-0021 – Causal Versioning](../../../rfc/0021-causal-versioning-and-time-evidence.md)
- [Security Contract](../../../specifications/contracts/contract_security_v1.md)
- [Client-Owned Storage Contract](../../../specifications/storage/client_owned_encrypted_storage_v1.md)
- [Security/Identity Specification](../../../specifications/security/identity-authentication-sprint03.md)
- [First Offline Slice](../../implementation/first-offline-slice.md)

## Governance

Der Text ist ein Planungs- und Review-Artefakt. RFC-0022 und ADR-0005/0006
haben den Status `Draft` bzw. `Proposed`. Vor Implementierung eines
betroffenen Sicherheits- oder Datenvertrags müssen die RFCs abgestimmt,
versionierte Spezifikationen erstellt und erforderliche Verträge/ADRs formal
aktualisiert werden. Der Entwurf überstimmt keine Owner-Entscheidung für den
bestehenden Slice. Verbleibende Konsistenzbefunde sind in
[GAP-22](gap-analysis.md#gap-22-dokumentations-und-governance-konsistenz)
und der [Traceability Matrix](readiness-traceability.md#2-requirement-to-acceptance-traceability) erfasst.
