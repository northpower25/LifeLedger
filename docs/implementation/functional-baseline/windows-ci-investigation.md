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

## Visual Studio 2022 follow-up

Run `50706430589`, job `156468357735`, failed before compilation because
`vswhere` JSON omits installed packages unless `-include packages` is requested.
The discovery command now requests them so the existing C++ and Windows SDK
checks can run. The missing SQLCipher evidence artifacts were a consequence of
the early failure. A successful Windows run is still required to verify the fix
and subsequent build stages.

The next run after the MSI correction, `50690333582`, exposed a separate
toolchain-selection failure in both Windows jobs:

| Job | Job ID | Result | Failed step |
|---|---:|---|---|
| windows-build-sqlcipher / build | 156423799532 | FAILURE | Build pinned SQLCipher 4.17.0 for Windows |
| Windows Marmot integration / build | 156423799170 | FAILURE | Build pinned SQLCipher 4.17.0 for Windows |

The runner log identifies the image as `windows-2025-vs2026`. The script used
unscoped `vswhere.exe -latest`, selected the Visual Studio 2026 / major-version
18 installation with the C++ component, and then rejected it with
`Visual Studio 2022 was not selected.` The Marmot host build and tests had
completed before the shared SQLCipher phase failed. The failure was therefore a
toolchain-recognition/configuration error, not an MSVC compiler, SQLCipher
native-build, product, or Marmot/MLS test failure.

Fix commits:

- `d378b0b fix(ci): select and initialize pinned VS2022 toolchain on Windows`
- `659380e test(ci): require VS2022 tool paths on Windows`

Changed files:

- `backend/scripts/windows_vs2022_toolchain.ps1`
- `backend/scripts/test_windows_vs2022_toolchain.ps1`
- `backend/scripts/build_sqlcipher_windows.ps1`
- `backend/toolchain/sqlcipher.json`
- `.github/workflows/windows-installer.yml`

The common workflow now uses explicit `windows-2022`. The manifest restricts
the toolchain to major version 17 with `vswhere` range `[17.0,18.0)`, the
x86/x64 C++ tools component, an installed Windows SDK component, and the
Enterprise, Professional, Community, or Build Tools product IDs. Multiple
matches are ordered by highest full version and then installation path.
An optional `LIFELEDGER_VS2022_INSTALLATION_PATH` or script parameter is
validated against the same constraints.

The selected installation initializes its x64 environment through
`VsDevCmd.bat`. The build then fails closed unless `cl.exe`, `link.exe`,
`lib.exe`, and `nmake.exe` resolve, the MSVC and Windows SDK directories exist,
and the developer environment reports Visual Studio 17 with x64 target
architecture. No PATH fallback, MinGW, or VS 2026 fallback is accepted.

Toolchain diagnostics are written before the native build to
`lifeledger-windows-toolchain-diagnostic.json`, including the runner image,
discovered/selected installations, MSVC/SDK values, resolved tool paths, and
the primary error. The evidence inventory additionally records the selected
installation, toolset, SDK, and executable paths. No pin, hash, DLL, temp-store,
WAL/journal, or runtime-preflight gate was changed.

Local validation:

- PowerShell parser: PASS for helper, build script, and synthetic test script
- Toolchain selection tests: 12 cases PASS
- Functional baseline: 15 passed
- SQLCipher preflight security tests: 18 passed
- Baseline artifact consistency check: PASS
- Secret scan: PASS
- CodeQL Actions scan: 0 alerts
- `git diff --check`: PASS

The actual MSVC toolset and Windows SDK version remain an integration result to
be taken from the Windows diagnostics; synthetic test versions are not reported
as runner evidence.

Runs generated for toolchain fix commit `659380e3adfb3be9f07e0e1d915b7cce0107ef2b`:

- Windows offline slice: `50706225242`
- Backend pinned SQLCipher: `50706225239` and `50706217551`
- Repository checks: `50706225219` and `50706217560`

All ended `action_required` before jobs were created. Consequently there is no
Windows SQLCipher build, runtime preflight, native hash inventory, or Marmot
integration result for the new toolchain logic yet. A maintainer must approve
the pending workflows and both Windows jobs must complete successfully before
an unrestricted merge recommendation is possible.

## Updated final merge verdict

`READY_WITH_DOCUMENTED_CONDITIONS`

The VS2022 selection defect and the earlier MSI defect are corrected in the
branch, but the required final Windows checks have not executed because of
GitHub Actions approval gating. SQLCipher, Windows installer, Windows/Hello,
and Marmot/MLS integration remain explicit required gates rather than being
inferred from local tests.
