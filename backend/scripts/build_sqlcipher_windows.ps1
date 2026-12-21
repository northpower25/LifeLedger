param(
    [string]$VisualStudio2022Path = $env:LIFELEDGER_VS2022_INSTALLATION_PATH
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$toolchain = Get-Content -LiteralPath (Join-Path $PSScriptRoot "../toolchain/sqlcipher.json") -Raw | ConvertFrom-Json
. (Join-Path $PSScriptRoot "windows_vs2022_toolchain.ps1")

$sqlcipherCommit = $toolchain.sqlcipher.commit
$opensslCommit = $toolchain.openssl.commit
$windowsToolchain = $toolchain.toolchains.windows
$work = Join-Path $env:RUNNER_TEMP ("lifeledger-sqlcipher-" + [guid]::NewGuid().ToString("N"))
$opensslArchive = Join-Path $work "openssl.tar.gz"
$sqlcipherArchive = Join-Path $work "sqlcipher.tar.gz"
$perlMsi = Join-Path $work "strawberry-perl.msi"
$opensslSource = $null
$opensslInstall = Join-Path $work "openssl-install"
$sqlcipherSource = $null
$dist = Join-Path $env:RUNNER_TEMP "lifeledger-sqlcipher"
$diagnosticPath = Join-Path $env:RUNNER_TEMP "lifeledger-windows-toolchain-diagnostic.json"
$diagnostic = [ordered]@{
    schema_version = 1
    runner_image = @{
        image_os = $env:ImageOS
        image_version = $env:ImageVersion
    }
    requested_installation_path = $VisualStudio2022Path
    discovered_installations = @()
    selected_installation = $null
    environment = $null
    tools = $null
    error = $null
}

try {
    New-Item -ItemType Directory -Force -Path $work, $dist | Out-Null
    Get-ChildItem -LiteralPath $dist -Force | Remove-Item -Recurse -Force
    $perl = "C:\Strawberry\perl\bin\perl.exe"
    if (-not (Test-Path -LiteralPath $perl)) {
        Invoke-WebRequest -UseBasicParsing -Uri $toolchain.strawberry_perl.url -OutFile $perlMsi
        if ((Get-FileHash -LiteralPath $perlMsi -Algorithm SHA256).Hash.ToLowerInvariant() -ne $toolchain.strawberry_perl.sha256) {
            throw "The pinned Strawberry Perl installer failed SHA-256 verification."
        }
        $msiLog = Join-Path $work "strawberry-perl-msi.log"
        & msiexec.exe /i $perlMsi /qn /norestart /l*v $msiLog
        if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne 3010) {
            throw "Installing pinned Strawberry Perl failed with MSI exit code $LASTEXITCODE."
        }
    }
    if (-not (Test-Path -LiteralPath $perl)) { throw "Strawberry Perl was not found." }
    $env:PATH = "C:\Strawberry\perl\bin;$env:PATH"

    $vswhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio\Installer\vswhere.exe"
    $vsInstallations = @(Get-LifeLedgerVs2022Installations `
        -VsWherePath $vswhere `
        -VersionRange $windowsToolchain.vswhere_version_range `
        -RequiredComponent $windowsToolchain.required_component)
    $diagnostic.discovered_installations = @($vsInstallations | ForEach-Object {
        @{
            installation_version = [string]$_.installationVersion
            installation_path = [string]$_.installationPath
            product_id = [string]$_.productId
            packages = @($_.packages | ForEach-Object { [string]$_.id })
        }
    })
    $selectedVs = Select-LifeLedgerVs2022Installation `
        -Installations $vsInstallations `
        -RequestedInstallationPath $VisualStudio2022Path `
        -AllowedProductIds @($windowsToolchain.allowed_products) `
        -RequiredComponent $windowsToolchain.required_component `
        -WindowsSdkComponentPattern $windowsToolchain.windows_sdk_component_pattern
    Initialize-LifeLedgerVs2022DeveloperEnvironment -Installation $selectedVs
    $resolvedTools = Resolve-LifeLedgerVs2022Tools
    $developerEnvironment = @{}
    foreach ($name in @(
        "VisualStudioVersion", "VSCMD_ARG_TGT_ARCH", "VCToolsInstallDir",
        "VCToolsVersion", "WindowsSdkDir", "WindowsSDKVersion"
    )) {
        $developerEnvironment[$name] = [Environment]::GetEnvironmentVariable($name)
    }
    Assert-LifeLedgerVs2022DeveloperEnvironment `
        -Environment $developerEnvironment `
        -Tools $resolvedTools `
        -RequirePathsOnDisk
    $vsVersion = [string]$selectedVs.installationVersion
    $vsPath = [string]$selectedVs.installationPath
    $diagnostic.selected_installation = @{
        installation_version = $vsVersion
        installation_path = $vsPath
        product_id = [string]$selectedVs.productId
    }
    $diagnostic.environment = $developerEnvironment
    $diagnostic.tools = $resolvedTools
    $diagnostic | ConvertTo-Json -Depth 8 | Set-Content -Encoding ascii -LiteralPath $diagnosticPath
    Write-Host "Selected Visual Studio 2022 $vsVersion at '$vsPath'."
    Write-Host "MSVC $($developerEnvironment.VCToolsVersion); Windows SDK $($developerEnvironment.WindowsSDKVersion)."
    Write-Host ("Resolved tools: " + ($resolvedTools.GetEnumerator() | Sort-Object Name | ForEach-Object { "$($_.Name)=$($_.Value)" } | Join-String -Separator "; "))
    $env:PATH = "C:\Strawberry\perl\bin;$env:PATH"

    Invoke-WebRequest -UseBasicParsing -Uri $toolchain.openssl.archive_url -OutFile $opensslArchive
    if ((Get-FileHash -LiteralPath $opensslArchive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $toolchain.openssl.archive_sha256) {
        throw "The pinned OpenSSL source archive failed SHA-256 verification."
    }
    tar -xzf $opensslArchive -C $work
    if ($LASTEXITCODE -ne 0) { throw "Extracting the pinned OpenSSL source failed ($LASTEXITCODE)." }
    $opensslSource = @(Get-ChildItem -LiteralPath $work -Directory -Filter "openssl-*")[0].FullName
    if (-not $opensslSource) { throw "The pinned OpenSSL archive layout is invalid." }
    Push-Location $opensslSource
    try {
        & $perl Configure VC-WIN64A no-asm "--prefix=$opensslInstall" "--openssldir=$opensslInstall\ssl"
        if ($LASTEXITCODE -ne 0) { throw "Configuring OpenSSL failed ($LASTEXITCODE)." }
        nmake
        if ($LASTEXITCODE -ne 0) { throw "Building OpenSSL failed ($LASTEXITCODE)." }
        nmake install_sw
        if ($LASTEXITCODE -ne 0) { throw "Installing OpenSSL failed ($LASTEXITCODE)." }
    }
    finally {
        Pop-Location
    }

    Invoke-WebRequest -UseBasicParsing -Uri $toolchain.sqlcipher.archive_url -OutFile $sqlcipherArchive
    if ((Get-FileHash -LiteralPath $sqlcipherArchive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $toolchain.sqlcipher.archive_sha256) {
        throw "The pinned SQLCipher source archive failed SHA-256 verification."
    }
    tar -xzf $sqlcipherArchive -C $work
    if ($LASTEXITCODE -ne 0) { throw "Extracting the pinned SQLCipher source failed ($LASTEXITCODE)." }
    $sqlcipherSource = @(Get-ChildItem -LiteralPath $work -Directory -Filter "sqlcipher-*")[0].FullName
    if (-not $sqlcipherSource) { throw "The pinned SQLCipher archive layout is invalid." }

    $cryptoLibrary = Get-ChildItem -LiteralPath (Join-Path $opensslInstall "lib") -Filter "libcrypto.lib" -Recurse | Select-Object -First 1
    $cryptoRuntime = Get-ChildItem -LiteralPath (Join-Path $opensslInstall "bin") -Filter "libcrypto-3-x64.dll" -Recurse | Select-Object -First 1
    if (-not $cryptoLibrary -or -not $cryptoRuntime) { throw "OpenSSL crypto library or runtime DLL was not produced." }
    $env:PATH = "$($cryptoRuntime.DirectoryName);$env:PATH"
    $env:LIFELEDGER_SQLCIPHER_CRYPTO_DLL = $cryptoRuntime.FullName

    $options = "-DSQLITE_HAS_CODEC -DSQLITE_EXTRA_INIT=sqlcipher_extra_init -DSQLITE_EXTRA_SHUTDOWN=sqlcipher_extra_shutdown -DSQLITE_TEMP_STORE=2 -DSQLCIPHER_CRYPTO_OPENSSL -I`"$($opensslInstall)\include`""
    Push-Location $sqlcipherSource
    try {
        nmake /f Makefile.msc sqlite3.exe "OPTS=$options" "LTLIBPATHS=/LIBPATH:$($cryptoLibrary.DirectoryName)" "LTLIBS=rpcrt4.lib libcrypto.lib" USE_NATIVE_LIBPATHS=1
        if ($LASTEXITCODE -ne 0) { throw "Building SQLCipher 4.17.0 for Windows failed ($LASTEXITCODE)." }
        $probe = @"
PRAGMA key = "x'0101010101010101010101010101010101010101010101010101010101010101'";
PRAGMA cipher_status;
PRAGMA compile_options;
PRAGMA cipher_version;
"@
        $probe | & (Join-Path $sqlcipherSource "sqlite3.exe") -batch -bail ":memory:" | Out-File -Encoding ascii (Join-Path $work "probe.txt")
        if ($LASTEXITCODE -ne 0) { throw "The SQLCipher CLI smoke test failed ($LASTEXITCODE)." }
        $probeLines = @(Get-Content -LiteralPath (Join-Path $work "probe.txt") | ForEach-Object { $_.Trim() })
        Write-Host ("SQLCipher probe output: " + ($probeLines -join " | "))
        if (($probeLines -notcontains "1") -or ($probeLines -notcontains "TEMP_STORE=2") -or ($probeLines -notcontains "4.17.0 community")) {
            throw "The Windows CLI did not report the expected SQLCipher version and secure build options."
        }
    }
    finally {
        Pop-Location
    }

    python (Join-Path $PSScriptRoot "build_sqlcipher_python.py") `
        --amalgamation $sqlcipherSource `
        --output $dist `
        --openssl-include (Join-Path $opensslInstall "include") `
        --openssl-lib $cryptoLibrary.DirectoryName
    if ($LASTEXITCODE -ne 0) { throw "Building the pinned SQLCipher DB-API extension failed ($LASTEXITCODE)." }
    $nativeBinding = python -c "import os; dll_directory = os.add_dll_directory(os.path.dirname(os.environ['LIFELEDGER_SQLCIPHER_CRYPTO_DLL'])); from sqlcipher3 import _sqlite3; print(_sqlite3.__file__)"
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $nativeBinding)) {
        throw "The installed SQLCipher Python binding could not be identified."
    }

    Copy-Item -LiteralPath (Join-Path $sqlcipherSource "sqlite3.exe") -Destination (Join-Path $dist "sqlite3.exe")
    Copy-Item -LiteralPath $cryptoRuntime.FullName -Destination (Join-Path $dist $cryptoRuntime.Name)
    $licenses = Join-Path $dist "licenses"
    New-Item -ItemType Directory -Force -Path $licenses | Out-Null
    Copy-Item -LiteralPath (Join-Path $sqlcipherSource "LICENSE.md") -Destination (Join-Path $licenses "SQLCipher-LICENSE.txt")
    Copy-Item -LiteralPath (Join-Path $opensslSource "LICENSE.txt") -Destination (Join-Path $licenses "OpenSSL-LICENSE.txt")
    $inventory = @{
        inventory_version = 1
        platform = "win32"
        python = (python -c "import sys; print(sys.version.split()[0])")
        compiler = "Visual Studio $vsVersion"
        compiler_environment = @{
            installation_path = $vsPath
            visual_studio_version = $developerEnvironment.VisualStudioVersion
            msvc_toolset_version = $developerEnvironment.VCToolsVersion
            msvc_toolset_path = $developerEnvironment.VCToolsInstallDir
            windows_sdk_version = $developerEnvironment.WindowsSDKVersion
            windows_sdk_path = $developerEnvironment.WindowsSdkDir
            tools = $resolvedTools
        }
        source_commits = @{
            sqlcipher = $sqlcipherCommit
            openssl = $opensslCommit
        }
        source_archives = @{
            sqlcipher = $toolchain.sqlcipher.archive_sha256
            openssl = $toolchain.openssl.archive_sha256
            sqlcipher3 = $toolchain.sqlcipher3.archive_sha256
            strawberry_perl = $toolchain.strawberry_perl.sha256
        }
        input_files = @{
            toolchain = (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot "../toolchain/sqlcipher.json") -Algorithm SHA256).Hash.ToLowerInvariant()
            requirements_test_lock = (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot "../requirements-test.lock.txt") -Algorithm SHA256).Hash.ToLowerInvariant()
            requirements_build_lock = (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot "../requirements-build.lock.txt") -Algorithm SHA256).Hash.ToLowerInvariant()
            requirements_package_lock = (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot "../requirements-package.lock.txt") -Algorithm SHA256).Hash.ToLowerInvariant()
        }
        native_binding_sha256 = (Get-FileHash -LiteralPath $nativeBinding -Algorithm SHA256).Hash.ToLowerInvariant()
        artifacts = @{}
    }
    Get-ChildItem -LiteralPath $dist -File -Recurse | ForEach-Object {
        $relative = $_.FullName.Substring($dist.Length + 1).Replace('\', '/')
        $inventory.artifacts[$relative] = @{
            sha256 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
            bytes = $_.Length
        }
    }
    $inventory | ConvertTo-Json -Depth 6 | Set-Content -Encoding ascii -LiteralPath (Join-Path $dist "build-inventory.json")
    if ($env:GITHUB_ENV) {
        Add-Content -LiteralPath $env:GITHUB_ENV -Value "LIFELEDGER_SQLCIPHER_CLI=$(Join-Path $dist 'sqlite3.exe')"
        Add-Content -LiteralPath $env:GITHUB_ENV -Value "LIFELEDGER_SQLCIPHER_CRYPTO_DLL=$(Join-Path $dist $cryptoRuntime.Name)"
        Add-Content -LiteralPath $env:GITHUB_ENV -Value "LIFELEDGER_SQLCIPHER_BUILD_INVENTORY=$(Join-Path $dist 'build-inventory.json')"
        Add-Content -LiteralPath $env:GITHUB_PATH -Value $dist
    }
}
catch {
    $diagnostic.error = @{
        message = $_.Exception.Message
        type = $_.Exception.GetType().FullName
        script = $_.InvocationInfo.ScriptName
        line = $_.InvocationInfo.ScriptLineNumber
    }
    $diagnostic | ConvertTo-Json -Depth 8 | Set-Content -Encoding ascii -LiteralPath $diagnosticPath
    throw
}
finally {
    if (Test-Path -LiteralPath $work) {
        Remove-Item -LiteralPath $work -Recurse -Force
    }
}
