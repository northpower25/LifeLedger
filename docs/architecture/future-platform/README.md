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
