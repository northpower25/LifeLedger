# DEL-003 Functional Baseline

Status: `BASELINE_PARTIALLY_VERIFIED`

Dieser Ordner ist der nachvollziehbare Nachweis für DEL-003. Referenz der
historischen Functional Baseline ist
`09c65c3a88a30924a990571317997f622f5be816`. Die integrierte Prüfung basiert
auf `main` `5cde22bdc8d232f6ac73a587a55d196ac42f5a4c` einschließlich
DEL-004 und dem Integrationscommit
`1a8aac4d308825a5a4153f52bd530c44328832fc`.

`BASELINE_VERIFIED` wird ausdrücklich nicht vergeben: Windows-native Tests,
der externe MDK-Workspace und reale Zwei-Geräte-E2E fehlen weiterhin. Die
verwendete SQLCipher-Umgebung ist dagegen gepinnt und aktuell verifiziert.

## Artefakte

- [Functional Baseline Report](functional-baseline-report.md)
- [Requirement-to-Test Coverage Matrix](coverage-matrix.md)
- [API Compatibility Report](api-compatibility-report.md)
- [Security Negative Test Matrix](security-negative-matrix.md)
- [Nostr/Marmot Regression Matrix](nostr-marmot-regression-matrix.md)
- [Environment Dependency Matrix](environment-dependency-matrix.md)
- [Test Execution Report](test-execution-report.md)
- [Known Gaps und Folgeaufträge](known-gaps-follow-ups.md)
- Maschinenlesbare Matrix:
  `backend/tests/fixtures/functional-baseline/v1/requirements.json`
- Synthetische v1-Golden-Fixtures:
  `backend/tests/fixtures/functional-baseline/v1/`

## Reproduktion

```sh
PYTHONPATH=backend python backend/scripts/check_functional_baseline.py
PYTHONPATH=backend python -m pytest backend/tests/test_functional_baseline.py -q
cd frontend-desktop
npm ci --no-audit --no-fund
npm test
npm run build
```

DB-abhängige Läufe verwenden die von DEL-004 bereitgestellte gepinnte
SQLCipher-4.17.0-Umgebung. Windows und Marmot/MLS verlangen die jeweils
dokumentierten Referenzumgebungen.
