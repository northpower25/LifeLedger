$ErrorActionPreference = "Stop"

$toolchain = Get-Content -LiteralPath (Join-Path $PSScriptRoot "../toolchain/sqlcipher.json") -Raw | ConvertFrom-Json
$sqlcipherCommit = $toolchain.sqlcipher.commit
$opensslCommit = $toolchain.openssl.commit
$opensslTag = "openssl-" + $toolchain.openssl.version
$work = Join-Path $env:RUNNER_TEMP ("lifeledger-sqlcipher-" + [guid]::NewGuid().ToString("N"))
$opensslSource = Join-Path $work "openssl"
$opensslInstall = Join-Path $work "openssl-install"
$sqlcipherSource = Join-Path $work "sqlcipher"
$dist = Join-Path $env:RUNNER_TEMP "lifeledger-sqlcipher"

try {
    New-Item -ItemType Directory -Force -Path $work, $dist | Out-Null
    choco install strawberryperl --yes --no-progress
    if ($LASTEXITCODE -ne 0) { throw "Installing Strawberry Perl failed ($LASTEXITCODE)." }
    $perl = "C:\Strawberry\perl\bin\perl.exe"
    if (-not (Test-Path -LiteralPath $perl)) { throw "Strawberry Perl was not found." }
    $env:PATH = "C:\Strawberry\perl\bin;$env:PATH"

    $vswhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio\Installer\vswhere.exe"
    $vsPath = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if (-not $vsPath) { throw "Visual Studio C++ build tools were not found." }
    $vcvars = Join-Path $vsPath "VC\Auxiliary\Build\vcvars64.bat"
    cmd /c "`"$vcvars`" >nul && set" | ForEach-Object {
        if ($_ -match "^([^=]+)=(.*)$") { Set-Item -LiteralPath "Env:$($Matches[1])" -Value $Matches[2] }
    }
    $env:PATH = "C:\Strawberry\perl\bin;$env:PATH"

    git clone --quiet --depth 1 --branch $opensslTag https://github.com/openssl/openssl.git $opensslSource
    if ($LASTEXITCODE -ne 0) { throw "Cloning pinned OpenSSL source failed ($LASTEXITCODE)." }
    $checkedOutOpenSsl = git -C $opensslSource rev-parse HEAD
    if ($checkedOutOpenSsl -ne $opensslCommit) { throw "The OpenSSL tag does not resolve to the pinned commit." }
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

    git clone --quiet https://github.com/sqlcipher/sqlcipher.git $sqlcipherSource
    if ($LASTEXITCODE -ne 0) { throw "Cloning SQLCipher source failed ($LASTEXITCODE)." }
    git -C $sqlcipherSource checkout --quiet $sqlcipherCommit
    if ($LASTEXITCODE -ne 0) { throw "Checking out pinned SQLCipher source failed ($LASTEXITCODE)." }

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

    Copy-Item -LiteralPath (Join-Path $sqlcipherSource "sqlite3.exe") -Destination (Join-Path $dist "sqlite3.exe")
    Copy-Item -LiteralPath $cryptoRuntime.FullName -Destination (Join-Path $dist $cryptoRuntime.Name)
    $licenses = Join-Path $dist "licenses"
    New-Item -ItemType Directory -Force -Path $licenses | Out-Null
    Copy-Item -LiteralPath (Join-Path $sqlcipherSource "LICENSE.md") -Destination (Join-Path $licenses "SQLCipher-LICENSE.txt")
    Copy-Item -LiteralPath (Join-Path $opensslSource "LICENSE.txt") -Destination (Join-Path $licenses "OpenSSL-LICENSE.txt")
    $inventory = @{
        inventory_version = 1
        platform = "windows"
        python = (python -c "import sys; print(sys.version.split()[0])")
        source_commits = @{
            sqlcipher = $sqlcipherCommit
            openssl = $opensslCommit
        }
        source_archives = @{
            sqlcipher = $toolchain.sqlcipher.archive_sha256
            openssl = $toolchain.openssl.archive_sha256
            sqlcipher3 = $toolchain.sqlcipher3.archive_sha256
        }
        input_files = @{
            toolchain = (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot "../toolchain/sqlcipher.json") -Algorithm SHA256).Hash.ToLowerInvariant()
            requirements_test_lock = (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot "../requirements-test.lock.txt") -Algorithm SHA256).Hash.ToLowerInvariant()
        }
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
        Add-Content -LiteralPath $env:GITHUB_PATH -Value $dist
    }
}
finally {
    if (Test-Path -LiteralPath $work) {
        Remove-Item -LiteralPath $work -Recurse -Force
    }
}
