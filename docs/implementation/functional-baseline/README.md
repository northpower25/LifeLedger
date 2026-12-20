# DEL-003 Functional Baseline

Status: `BASELINE_PARTIALLY_VERIFIED`

Dieser Ordner ist der nachvollziehbare Nachweis für DEL-003. Er friert die
bestehende Slice-Implementierung am Quellstand
`bf4086d1c3cd9570668aa58a4320cc204887c356` ein. Referenz der historischen
Functional Baseline ist
`09c65c3a88a30924a990571317997f622f5be816`.

`BASELINE_VERIFIED` wird ausdrücklich nicht vergeben: Die gepinnte
SQLCipher-Umgebung, Windows-native Tests und der externe MDK-Workspace fehlen
in der ausgeführten Umgebung. Fehlende Umgebungsnachweise bleiben `BLOCKED`
und werden nicht als erfolgreiche Tests gezählt.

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

DB-abhängige Läufe erfordern die von DEL-004 bereitzustellende gepinnte
SQLCipher-4.17.0-Umgebung. Windows und Marmot/MLS verlangen die jeweils
dokumentierten Referenzumgebungen.
