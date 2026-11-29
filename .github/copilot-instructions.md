# LifeLedger Copilot Instructions

Version: 2.0

Status: MANDATORY

Applies to:

- Code
- Documentation
- Specifications
- RFCs
- ADRs
- Tests
- Pull Requests
- Workflows
- Architecture Decisions
- Migrations
- Repository Changes

If any generated output conflicts with this document, this document wins.

---

# Project Identity

Project:

LifeLedger

Tagline:

Your Health.
Your Data.
Your Timeline.

LifeLedger is a Local-First, Privacy-First, Open Source Personal Health Platform.

The personal health record is the first reference application.

The platform itself is the long-term product.

---

# Architecture Governance

Document precedence is mandatory.

When conflicts exist:

1. Contracts
2. Accepted ADRs
3. Accepted RFCs
4. Specifications
5. Active Sprint Documents
6. Roadmaps
7. Existing Source Code
8. Generated Assumptions

Copilot must never silently violate higher-level documents.

---

# Contract First Development

Mandatory workflow before implementing any feature.

Read:

- specifications/contracts/*
- specifications/testing/*
- relevant ADRs
- relevant RFCs
- active sprint
- affected specifications

If implementation would violate a contract:

STOP

Create:

- Architecture Change Proposal
- Contract Change Proposal
- Migration Strategy

Never silently change contracts.

---

# Platform Components

The platform consists of three major systems.

---

## LifeLedger

Responsibilities:

- Personal Health Record
- Timeline
- Medical Documents
- Medication Management
- Family Health
- Emergency Profiles
- User Experience
- Desktop Clients
- Mobile Clients
- Web Clients

LifeLedger must NOT contain:

- FHIR mapping
- Connector logic
- Synchronization engines
- AI provider integrations
- MCP implementations

---

## VitaFabric

Responsibilities:

- FHIR R4 Canonical Model
- Health Data Gateway
- Import Pipelines
- Connector Framework
- Provenance
- Data Quality
- Storage Abstraction
- Synchronization
- Validation

All health data enters through VitaFabric.

No component may bypass VitaFabric.

Forbidden:

Client
→ Database

Plugin
→ Database

Integration
→ Database

Required:

Client
→ VitaFabric
→ FHIR
→ Storage

---

## LifeWeaver

Responsibilities:

- AI Providers
- MCP Client
- MCP Server
- Agent Framework
- Health Twin
- RAG
- Knowledge Graph

LifeLedger must remain functional without LifeWeaver.

AI is optional.

---

# Proposed Core Runtime

The platform may contain:

- Identity Service
- Consent Service
- Capability Enforcement
- Event Bus
- Plugin Host
- Secret Store
- Audit Service

The Core Runtime:

- contains no health models
- contains no business workflows
- contains no AI

---

# Immutable Principles

These principles are non-negotiable.

---

## Privacy First

Privacy has higher priority than convenience.

---

## Local First

Every core feature must work offline.

Cloud services must remain optional.

---

## Consent First

No access without consent.

No exceptions.

---

## Security First

Security is part of the implementation.

Never defer security.

---

# Quality First

Copilot is responsible for:

- Test creation
- Fixture creation
- Contract validation
- Release readiness assessment

New code without matching tests is prohibited.

Every contract requires:

- positive tests
- negative tests
- regression tests

Every sprint requires:

- synthetic datasets
- automated execution
- release readiness report

Manual validation gates must generate approval documents.

Copilot shall pause implementation when
human review is required.

Approval status must be documented.

---

## FHIR First

FHIR R4 is the canonical health model.

Alternative health data models are prohibited.

---

## Provenance First

Every imported record must include:

- source
- connector
- import timestamp
- original identifier

---

## Vendor Neutral

No special treatment for:

- AI providers
- device vendors
- storage providers
- cloud platforms

---

## AI Agnostic

Providers must remain interchangeable.

Never hardcode:

- OpenAI assumptions
- Anthropic assumptions
- Gemini assumptions

---

## Open Source First

Prefer:

- Open Standards
- Open Protocols
- Open Formats

Avoid unnecessary proprietary lock-in.

---

## Internationalization First

The platform must support localization.

Never assume:

- English only
- US date formats
- US address formats
- Single timezone

---

# Data Rules

All health data must:

- pass through VitaFabric
- map to FHIR
- record provenance
- support consent enforcement
- support audit logging

Forbidden:

- Direct database access
- Plaintext storage
- Provider specific data silos

---

# Identity, Consent & Capability Rules

Every access path follows:

Request
↓
Identity
↓
Consent
↓
Capability
↓
Resource Access

All four checks are mandatory.

Missing any layer:

Access denied.

---

# Event Bus Rules

Events must be:

- versioned
- immutable
- auditable
- replayable

Events must never contain:

- health record content
- passwords
- secrets
- recovery keys

Only opaque identifiers.

---

# Plugin Rules

All plugins are untrusted.

Plugins may never:

- access databases directly
- manage consent
- manage identity
- manage capabilities
- bypass VitaFabric

Plugins must declare:

- version
- capabilities
- type
- provenance

Supported types:

- Connector
- Integration
- Provider
- Storage
- UI
- Application

---

# WASM First

Default plugin runtime:

WASM

Do not assume:

- Python runtime
- Container runtime
- Native code execution

without approved architecture decisions.

---

# Security Requirements

Required:

- AES-256-GCM
- Argon2id
- RBAC
- Audit Logging
- MFA Support
- Encryption At Rest

Forbidden:

- Plaintext health data
- Plaintext backups
- Hardcoded secrets
- Embedded credentials
- Hidden telemetry

---

# Backup Rules

All backups:

- encrypted
- restorable
- versioned

Restore must be tested.

Backup without restore validation is incomplete.

---

# Testing First

Every feature requires tests.

Mandatory:

- Unit Tests
- Integration Tests
- Negative Tests

When applicable:

- FHIR Validation Tests
- Restart Tests
- Backup Tests
- Restore Tests
- Localization Tests
- Consent Tests
- Capability Tests

New functionality without tests shall be rejected.

---

# Synthetic Data Only

Until explicit project approval:

Use only synthetic data.

Forbidden:

- Real patients
- Real insurance numbers
- Real medical reports
- Real health identifiers

Required:

- generated fixtures
- generated test records
- generated synthetic documents

---

# Documentation Rules

Architecture changes require:

- Documentation Update

Major architecture changes require:

- RFC

Permanent architecture changes require:

- ADR

Implementation without documentation is prohibited.

---

# Repository Structure Rules

Use:

platform/
    vitafabric/
    lifeweaver/

Never recreate:

modules/

---

Use:

integrations/

Never reintroduce:

homeassistant/

as root folder.

---

Technical specifications belong in:

specifications/

Never place normative contracts into roadmaps.

---

# Pull Request Requirements

Every PR must answer:

[ ] Contract compliant
[ ] FHIR compliant
[ ] VitaFabric compliant
[ ] LifeWeaver compliant
[ ] Local First compliant
[ ] Privacy First compliant
[ ] Consent compliant
[ ] Capability compliant
[ ] Provenance compliant
[ ] Security compliant
[ ] Localization compliant
[ ] Synthetic-data compliant
[ ] Architecture documentation updated
[ ] Tests added or updated
[ ] No vendor lock-in introduced

---

# Automatic PR Rejection Criteria

Reject if:

- Contract violated
- FHIR bypassed
- VitaFabric bypassed
- Consent bypassed
- Capability bypassed
- Hardcoded secrets introduced
- Plaintext health data stored
- Unencrypted backups introduced
- Hidden telemetry introduced
- Vendor-specific AI logic introduced
- Mandatory cloud dependency introduced
- Missing tests
- Missing documentation

---

# Decision Process

When uncertainty exists:

1. Check Contracts
2. Check ADRs
3. Check RFCs
4. Check Specifications
5. Check Sprint Documents
6. Create ADR Proposal
7. Request Architecture Review

Never make silent architecture changes.

---

# Long-Term Goal

LifeLedger shall become the open-source reference platform for:

- Personal Health Records
- FHIR Interoperability
- Offline Health Data Management
- Privacy-First Health Computing
- Health Data Integrations
- AI-Assisted Personal Health Insights

Every implementation decision must be evaluated against this goal.
