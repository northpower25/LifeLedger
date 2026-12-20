# Windows CI Investigation for PR #36

## Failing runs

| Job | Run | Job ID | Runner | Result |
|---|---:|---:|---|---|
| windows-build-sqlcipher / build | 50682539582 | 156394480925 | `windows-2025` | FAILURE |
| Windows Marmot integration / build | 50682539582 | 156394480632 | `windows-2025` | FAILURE |

Both jobs used CPython 3.12.3, Node.js 22, Visual Studio 2022 tooling, and the
pinned SQLCipher 4.17.0 toolchain.

## Root cause

Both failures occurred before test execution. The exact failed step was
`Build pinned SQLCipher 4.17.0 for Windows`.

The first causal Windows Installer diagnostic was:

`This installation package could not be opened. Verify that the package exists and that you can access it, or contact the application vendor to verify that this is a valid Windows Installer package.`

PowerShell then terminated at `backend/scripts/build_sqlcipher_windows.ps1:25`
with `Installing pinned Strawberry Perl failed`.

No SQLCipher build inventory, preflight report, backend JUnit report, or test
was produced.

For the Marmot job, the pinned MDK was checked out and the LifeLedger Marmot host
was built successfully in its release profile before the SQLCipher phase failed.
There was no Marmot/MLS test failure.

Classification:

- `FAILURE-WIN-001`: `DEPENDENCY_OR_PIN` plus `PATH_OR_QUOTING`
- `FAILURE-WIN-002`: `DEPENDENCY_OR_PIN` plus `PATH_OR_QUOTING`

The failure is attributable to the integrated DEL-004 Windows build script and
was visible in both PR #36 Windows jobs. It is not evidence of a Nostr/Marmot
protocol or product regression. A Windows run on `main` at the same final
integration commit is not available to prove whether the same script already
failed independently of PR #36.

## Correction

`backend/scripts/build_sqlcipher_windows.ps1` now:

- reuses an already installed Strawberry Perl from `C:\Strawberry\perl\bin\perl.exe`;
- downloads the manifest-pinned MSI only when Perl is absent;
- verifies its SHA-256 before installation;
- invokes `msiexec.exe` directly with `/i`, `/qn`, `/norestart`, and an MSI log;
- reports the exact MSI exit code; and
- preserves archive, hash, temporary-store, and SQLCipher preflight checks.

No SQLCipher or Nostr/MLS protocol, pin, database format, key hierarchy,
pairing behavior, sync behavior, or test skip was changed.

## Validation

Validated locally:

- `PYTHONPATH=backend python backend/scripts/check_functional_baseline.py`: PASS
- Clean locked test environment:
  `PYTHONPATH=backend python -m pytest backend/tests/test_functional_baseline.py -q`
  -> `15 passed`
- `git diff --check`: PASS

PowerShell (`pwsh`) was not available in the Linux sandbox, so Windows MSI
installation cannot be reproduced locally.

## Remaining CI gate

A final commit `56aa513f1a72a9240cf1c24df1475889ae6e1385` replaces the failed
PR head. GitHub Actions created the following runs for that commit:

- Backend pinned SQLCipher: `50690295999` and `50690290790`
- Repository checks: `50690295998` and `50690290748`
- Windows offline slice: `50690295995`

All five runs ended `action_required`; none produced executable job or artifact
evidence for the final commit. The concrete maintainer action is to approve the
pending workflow runs. A maintainer must then confirm both Windows jobs on
`56aa513` without changing SQLCipher or Marmot protocol requirements.

## Final merge verdict

`READY_WITH_DOCUMENTED_CONDITIONS`

The identified Windows Perl/MSI build defect has a scope-conforming fix and the
DEL-003 characterization tests pass locally. No required check on the final
commit has been successfully rerun yet, so `READY_TO_MERGE` is not supported.
