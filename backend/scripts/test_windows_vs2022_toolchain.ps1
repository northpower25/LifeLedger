$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

. (Join-Path $PSScriptRoot "windows_vs2022_toolchain.ps1")

$requiredComponent = "Microsoft.VisualStudio.Component.VC.Tools.x86.x64"
$sdkPattern = "^Microsoft\.VisualStudio\.Component\.Windows(10|11)SDK"
$allowedProducts = @(
    "Microsoft.VisualStudio.Product.Enterprise",
    "Microsoft.VisualStudio.Product.Professional",
    "Microsoft.VisualStudio.Product.Community",
    "Microsoft.VisualStudio.Product.BuildTools"
)

function New-Candidate {
    param(
        [string]$Version = "17.14.1",
        [string]$Path = "C:\Program Files\Microsoft Visual Studio\2022\Enterprise",
        [string]$Product = "Microsoft.VisualStudio.Product.Enterprise",
        [string[]]$Packages = @(
            "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
            "Microsoft.VisualStudio.Component.Windows11SDK.26100"
        ),
        [bool]$Complete = $true
    )
    return [pscustomobject]@{
        installationVersion = $Version
        installationPath = $Path
        productId = $Product
        isComplete = $Complete
        packages = @($Packages | ForEach-Object { [pscustomobject]@{ id = $_ } })
    }
}

function Assert-Throws {
    param(
        [string]$Name,
        [scriptblock]$Action
    )
    $thrown = $false
    try {
        & $Action
    }
    catch {
        $thrown = $true
    }
    if (-not $thrown) {
        throw "Expected failure in test '$Name'."
    }
    Write-Host "PASS $Name"
}

function Assert-Equal {
    param([string]$Name, $Expected, $Actual)
    if ($Expected -ne $Actual) {
        throw "Test '$Name' expected '$Expected' but received '$Actual'."
    }
    Write-Host "PASS $Name"
}

$single = New-Candidate
$selected = Select-LifeLedgerVs2022Installation -Installations @($single) `
    -AllowedProductIds $allowedProducts -RequiredComponent $requiredComponent `
    -WindowsSdkComponentPattern $sdkPattern
Assert-Equal "one compatible VS2022 installation" $single.installationVersion $selected.installationVersion

$multiple = @(
    (New-Candidate -Version "17.10.0" -Path "C:\VS\Z"),
    (New-Candidate -Version "18.13.0" -Path "C:\VS\2026"),
    (New-Candidate -Version "17.14.20" -Path "C:\VS\B"),
    (New-Candidate -Version "17.14.20" -Path "C:\VS\A")
)
$selected = Select-LifeLedgerVs2022Installation -Installations $multiple `
    -AllowedProductIds $allowedProducts -RequiredComponent $requiredComponent `
    -WindowsSdkComponentPattern $sdkPattern
Assert-Equal "newest VS2022 and stable path tie-break" "C:\VS\A" $selected.installationPath

Assert-Throws "VS2022 without C++ build components" {
    Select-LifeLedgerVs2022Installation -Installations @(New-Candidate -Packages @(
        "Microsoft.VisualStudio.Component.Windows11SDK.26100"
    )) -AllowedProductIds $allowedProducts -RequiredComponent $requiredComponent `
        -WindowsSdkComponentPattern $sdkPattern
}

Assert-Throws "only unapproved Visual Studio major version" {
    Select-LifeLedgerVs2022Installation -Installations @(New-Candidate -Version "18.13.0") `
        -AllowedProductIds $allowedProducts -RequiredComponent $requiredComponent `
        -WindowsSdkComponentPattern $sdkPattern
}

Assert-Throws "missing Windows SDK component" {
    Select-LifeLedgerVs2022Installation -Installations @(New-Candidate -Packages @(
        "Microsoft.VisualStudio.Component.VC.Tools.x86.x64"
    )) -AllowedProductIds $allowedProducts -RequiredComponent $requiredComponent `
        -WindowsSdkComponentPattern $sdkPattern
}

Assert-Throws "missing vswhere.exe" {
    Get-LifeLedgerVs2022Installations -VsWherePath "C:\missing\vswhere.exe" `
        -VersionRange "[17.0,18.0)" -RequiredComponent $requiredComponent
}

$mockVswhere = Join-Path ([System.IO.Path]::GetTempPath()) ("vswhere-" + [guid]::NewGuid().ToString("N") + ".ps1")
try {
    @'
$global:LASTEXITCODE = 0
$candidate = @{
    installationVersion = "17.14.1"
    installationPath = "C:\VS\2022"
    productId = "Microsoft.VisualStudio.Product.Enterprise"
    isComplete = $true
}
if (($args -join " ") -match "(^| )-include packages( |$)") {
    $candidate.packages = @(
        @{ id = "Microsoft.VisualStudio.Component.VC.Tools.x86.x64" },
        @{ id = "Microsoft.VisualStudio.Component.Windows11SDK.26100" }
    )
}
ConvertTo-Json -InputObject @($candidate) -Depth 4
'@ | Set-Content -LiteralPath $mockVswhere
    $discovered = @(Get-LifeLedgerVs2022Installations -VsWherePath $mockVswhere `
        -VersionRange "[17.0,18.0)" -RequiredComponent $requiredComponent)
    Assert-Equal "discovery includes installed packages" 2 @($discovered[0].packages).Count
    $selected = Select-LifeLedgerVs2022Installation -Installations $discovered `
        -AllowedProductIds $allowedProducts -RequiredComponent $requiredComponent `
        -WindowsSdkComponentPattern $sdkPattern
    Assert-Equal "discovered installation is selectable" "17.14.1" $selected.installationVersion
}
finally {
    Remove-Item -LiteralPath $mockVswhere -Force -ErrorAction SilentlyContinue
}

Assert-Throws "explicit invalid installation path" {
    Select-LifeLedgerVs2022Installation -Installations @($single) `
        -RequestedInstallationPath "C:\missing\Visual Studio\2022" `
        -AllowedProductIds $allowedProducts -RequiredComponent $requiredComponent `
        -WindowsSdkComponentPattern $sdkPattern
}

$validEnvironment = @{
    VisualStudioVersion = "17.0"
    VSCMD_ARG_TGT_ARCH = "x64"
    VCToolsInstallDir = "C:\VS\VC\Tools\MSVC\14.44.35207\"
    WindowsSdkDir = "C:\Program Files (x86)\Windows Kits\10\"
    WindowsSDKVersion = "10.0.26100.0\"
}
$validTools = @{
    cl = "C:\VS\VC\Tools\MSVC\14.44.35207\bin\Hostx64\x64\cl.exe"
    link = "C:\VS\VC\Tools\MSVC\14.44.35207\bin\Hostx64\x64\link.exe"
    lib = "C:\VS\VC\Tools\MSVC\14.44.35207\bin\Hostx64\x64\lib.exe"
    nmake = "C:\VS\VC\Tools\MSVC\14.44.35207\bin\Hostx64\x64\nmake.exe"
}

Assert-Throws "failed VsDevCmd process exit" {
    Import-LifeLedgerDeveloperEnvironment -Output @("compiler setup failed") -ExitCode 1
}

Assert-Throws "failed developer environment initialization" {
    Assert-LifeLedgerVs2022DeveloperEnvironment -Environment @{} -Tools $validTools
}

Assert-Throws "missing compiler or linker tools" {
    $missingTools = $validTools.Clone()
    $missingTools.link = $null
    Assert-LifeLedgerVs2022DeveloperEnvironment -Environment $validEnvironment -Tools $missingTools
}

Assert-Throws "toolchain paths are not present on disk" {
    Assert-LifeLedgerVs2022DeveloperEnvironment -Environment $validEnvironment `
        -Tools $validTools -RequirePathsOnDisk
}

Assert-LifeLedgerVs2022DeveloperEnvironment -Environment $validEnvironment -Tools $validTools
Write-Host "PASS successful VS2022 toolchain environment"
