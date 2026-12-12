param([switch]$WithoutMarmotHost)

$ErrorActionPreference = "Stop"

$repository = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$bundle = Join-Path $repository "frontend-desktop/src-tauri/target/release/bundle/msi"
$installers = @(Get-ChildItem $bundle -Filter "*.msi")
if ($installers.Count -ne 1) { throw "Expected one MSI, found $($installers.Count)." }

$install = Start-Process msiexec.exe -ArgumentList @(
    "/i", "`"$($installers[0].FullName)`"", "/qn", "/norestart"
) -Wait -PassThru
if ($install.ExitCode -ne 0) { throw "MSI installation failed ($($install.ExitCode))." }

$desktop = Join-Path $env:ProgramFiles "LifeLedger/lifeledger-desktop.exe"
$sidecar = Join-Path $env:ProgramFiles "LifeLedger/lifeledger-api/lifeledger-api.exe"
if (!(Test-Path $desktop) -or !(Test-Path $sidecar)) {
    throw "Installed desktop or sidecar is missing."
}
$marmotHost = Join-Path $env:ProgramFiles "LifeLedger/lifeledger-api/lifeledger-marmot-host.exe"
if ($WithoutMarmotHost) {
    if (Test-Path $marmotHost) { throw "Offline installer unexpectedly contains the Marmot host." }
}
else {
    if (!(Test-Path $marmotHost)) { throw "Installed Marmot host is missing." }
    $probe = '{"id":1,"cmd":"relay.probe","args":{"relays":["wss://relay.invalid"]}}' + "`n" + '{"id":2,"cmd":"shutdown"}'
    $probeOutput = $probe | & $marmotHost
    if ($LASTEXITCODE -ne 0 -or -not ($probeOutput -match '"ok":true')) {
        throw "Installed Marmot host did not answer: $probeOutput"
    }
}

$env:LIFELEDGER_DATABASE = Join-Path $env:RUNNER_TEMP "lifeledger-smoke-$([guid]::NewGuid()).sqlite3"
if ($env:LIFELEDGER_SQLCIPHER_CRYPTO_DLL) {
    $buildRuntimeDirectory = Split-Path -Parent $env:LIFELEDGER_SQLCIPHER_CRYPTO_DLL
    $env:PATH = (($env:PATH -split ';' | Where-Object { $_ -ne $buildRuntimeDirectory }) -join ';')
}
Remove-Item Env:LIFELEDGER_API_BIN -ErrorAction SilentlyContinue
Remove-Item Env:LIFELEDGER_DEV_MODE -ErrorAction SilentlyContinue
Remove-Item Env:LIFELEDGER_SQLCIPHER_CLI -ErrorAction SilentlyContinue
Remove-Item Env:LIFELEDGER_SQLCIPHER_CRYPTO_DLL -ErrorAction SilentlyContinue
$errorLog = Join-Path $env:RUNNER_TEMP "lifeledger-smoke-stderr.log"
$app = Start-Process $desktop -RedirectStandardError $errorLog -PassThru
$apiProcessId = $null
try {
    $deadline = (Get-Date).AddSeconds(45)
    while ((Get-Date) -lt $deadline) {
        $app.Refresh()
        if ($app.HasExited) { throw "Desktop exited during startup ($($app.ExitCode))." }
        $api = @(Get-CimInstance Win32_Process -Filter "ParentProcessId = $($app.Id)" |
            Where-Object { $_.Name -eq "lifeledger-api.exe" })
        if ($api.Count -eq 1) { $apiProcessId = $api[0].ProcessId }
        if ($apiProcessId -and $app.MainWindowHandle -ne 0) {
            break
        }
        Start-Sleep -Milliseconds 500
    }
    if (!$apiProcessId -or $app.MainWindowHandle -eq 0) {
        throw "Installed app or API sidecar did not start."
    }
    Start-Sleep -Seconds 3
    $app.Refresh()
    if ($app.HasExited -or !(Get-Process -Id $apiProcessId -ErrorAction SilentlyContinue)) {
        throw "Installed app or API sidecar exited during startup."
    }
    if (Test-Path $env:LIFELEDGER_DATABASE) {
        throw "The empty database must not be created before Owner setup."
    }
    if (!$app.CloseMainWindow()) { throw "Could not close the desktop window." }
    if (!$app.WaitForExit(15000)) { throw "Desktop did not exit after closing its window." }
    $apiHandle = Get-Process -Id $apiProcessId -ErrorAction SilentlyContinue
    if ($apiHandle -and !$apiHandle.WaitForExit(10000)) {
        throw "API process remained running after desktop shutdown."
    }
}
catch {
    if (Test-Path $errorLog) { Get-Content $errorLog }
    throw
}
finally {
    if (!$app.HasExited) { Stop-Process -Id $app.Id -ErrorAction SilentlyContinue }
    if ($apiProcessId) { Stop-Process -Id $apiProcessId -ErrorAction SilentlyContinue }
}
