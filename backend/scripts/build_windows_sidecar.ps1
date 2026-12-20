$ErrorActionPreference = "Stop"

$backend = Split-Path -Parent $PSScriptRoot
$repository = Split-Path -Parent $backend
$binaries = Join-Path $repository "frontend-desktop/src-tauri/binaries"
$work = Join-Path $env:TEMP "lifeledger-pyinstaller"
$schema = Join-Path $backend "lifeledger/schema.sql"
$migration = Join-Path $backend "lifeledger/migrations/002_sprint02_migration.sql"
$licenses = Join-Path $env:RUNNER_TEMP "lifeledger-sqlcipher/licenses"
$sqlcipherCli = $env:LIFELEDGER_SQLCIPHER_CLI
$sqlcipherCryptoDll = $env:LIFELEDGER_SQLCIPHER_CRYPTO_DLL
if (-not $sqlcipherCli -or -not (Test-Path -LiteralPath $sqlcipherCli)) {
    throw "The pinned Windows SQLCipher CLI is required to package the sidecar."
}
if (-not $sqlcipherCryptoDll -or -not (Test-Path -LiteralPath $sqlcipherCryptoDll)) {
    throw "The OpenSSL runtime required by SQLCipher is missing."
}

Push-Location $backend
try {
    python -m pip check
    if ($LASTEXITCODE -ne 0) { throw "The pinned sidecar Python environment is inconsistent." }
    python -c "import PyInstaller; import lifeledger.launcher"
    if ($LASTEXITCODE -ne 0) { throw "Pinned PyInstaller or the LifeLedger backend is not installed." }
    python -m PyInstaller `
        --clean `
        --noconfirm `
        --onedir `
        --name lifeledger-api `
        --paths $backend `
        --hidden-import sqlcipher3.dbapi2 `
        --collect-data fido2 `
        --add-data "$schema;lifeledger" `
        --add-data "$migration;lifeledger/migrations" `
        --add-binary "$sqlcipherCli;lifeledger/sqlcipher" `
        --add-binary "$sqlcipherCryptoDll;lifeledger/sqlcipher" `
        --add-data "$licenses;lifeledger/licenses" `
        --distpath $binaries `
        --workpath (Join-Path $work "work") `
        --specpath $work `
        lifeledger/launcher.py
    if ($LASTEXITCODE -ne 0) { throw "Building the sidecar failed ($LASTEXITCODE)." }
}
finally {
    Pop-Location
}
