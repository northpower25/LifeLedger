Set-StrictMode -Version Latest

function Get-LifeLedgerVisualStudioInstallationSummary {
    param(
        [AllowNull()]
        [object[]]$Installations
    )

    if (-not $Installations) {
        return "none"
    }

    return (($Installations | ForEach-Object {
        $missing = @()
        $packageIds = @($_.packages | ForEach-Object { [string]$_.id })
        if ($packageIds -notcontains "Microsoft.VisualStudio.Component.VC.Tools.x86.x64") {
            $missing += "Microsoft.VisualStudio.Component.VC.Tools.x86.x64"
        }
        if (-not ($packageIds -match "^Microsoft\.VisualStudio\.Component\.Windows(10|11)SDK")) {
            $missing += "Windows SDK component"
        }
        "{0} {1} product={2} missing=[{3}]" -f $_.installationVersion, $_.installationPath, $_.productId, ($missing -join ", ")
    }) -join "; ")
}

function Get-LifeLedgerVs2022Installations {
    param(
        [Parameter(Mandatory = $true)]
        [string]$VsWherePath,
        [Parameter(Mandatory = $true)]
        [string]$VersionRange,
        [Parameter(Mandatory = $true)]
        [string]$RequiredComponent
    )

    if (-not (Test-Path -LiteralPath $VsWherePath -PathType Leaf)) {
        throw "vswhere.exe was not found at '$VsWherePath'."
    }

    $output = & $VsWherePath -all -products * -format json -utf8 -include packages `
        -version $VersionRange -requires $RequiredComponent
    if ($LASTEXITCODE -ne 0) {
        throw "vswhere.exe failed with exit code $LASTEXITCODE while searching for Visual Studio 2022."
    }

    if (-not $output) {
        return @()
    }

    $installations = $output | ConvertFrom-Json
    if ($installations -isnot [System.Array]) {
        return @($installations)
    }
    return $installations
}

function Select-LifeLedgerVs2022Installation {
    param(
        [AllowNull()]
        [object[]]$Installations,
        [AllowNull()]
        [string]$RequestedInstallationPath,
        [Parameter(Mandatory = $true)]
        [string[]]$AllowedProductIds,
        [Parameter(Mandatory = $true)]
        [string]$RequiredComponent,
        [Parameter(Mandatory = $true)]
        [string]$WindowsSdkComponentPattern
    )

    $requested = [string]$RequestedInstallationPath
    if ($requested) {
        $requested = [System.IO.Path]::GetFullPath($requested.TrimEnd('\'))
    }

    $compatible = @($Installations | Where-Object {
        $installation = $_
        $packageIds = @($installation.packages | ForEach-Object { [string]$_.id })
        $version = [string]$installation.installationVersion
        $productAllowed = $AllowedProductIds -contains [string]$installation.productId
        $versionAllowed = $version -match "^17\."
        $complete = $installation.isComplete -ne $false
        $componentPresent = $packageIds -contains $RequiredComponent
        $sdkPresent = [bool]($packageIds -match $WindowsSdkComponentPattern)
        $pathMatches = -not $requested -or (
            [System.IO.Path]::GetFullPath(([string]$installation.installationPath).TrimEnd('\')) -eq $requested
        )
        $versionAllowed -and $productAllowed -and $complete -and $componentPresent -and $sdkPresent -and $pathMatches
    })

    if (-not $compatible) {
        $discovered = Get-LifeLedgerVisualStudioInstallationSummary -Installations $Installations
        if ($requested) {
            throw "The explicitly requested Visual Studio 2022 installation '$requested' is invalid. Discovered installations: $discovered"
        }
        throw "No complete Visual Studio 2022 installation with the x86/x64 C++ tools and a Windows SDK was found. Discovered installations: $discovered"
    }

    return $compatible |
        Sort-Object @{ Expression = { [version]$_.installationVersion }; Descending = $true },
                    @{ Expression = { [string]$_.installationPath }; Ascending = $true } |
        Select-Object -First 1
}

function Initialize-LifeLedgerVs2022DeveloperEnvironment {
    param(
        [Parameter(Mandatory = $true)]
        [object]$Installation
    )

    $vsDevCmd = Join-Path $Installation.installationPath "Common7\Tools\VsDevCmd.bat"
    if (-not (Test-Path -LiteralPath $vsDevCmd -PathType Leaf)) {
        throw "The selected Visual Studio 2022 installation has no VsDevCmd.bat at '$vsDevCmd'."
    }

    $output = & cmd.exe /d /s /c "call `"$vsDevCmd`" -no_logo -arch=x64 -host_arch=x64 >nul && set" 2>&1
    $exitCode = $LASTEXITCODE
    Import-LifeLedgerDeveloperEnvironment -Output $output -ExitCode $exitCode
}

function Import-LifeLedgerDeveloperEnvironment {
    param(
        [AllowNull()]
        [object[]]$Output,
        [Parameter(Mandatory = $true)]
        [int]$ExitCode
    )

    if ($exitCode -ne 0) {
        $detail = ($output | ForEach-Object { [string]$_ } | Where-Object { $_ }) -join [Environment]::NewLine
        throw "VsDevCmd.bat failed with exit code $exitCode. Output: $detail"
    }

    $output | ForEach-Object {
        $line = [string]$_
        if ($line -match "^([^=]+)=(.*)$") {
            Set-Item -LiteralPath "Env:$($Matches[1])" -Value $Matches[2]
        }
    }
}

function Assert-LifeLedgerVs2022DeveloperEnvironment {
    param(
        [Parameter(Mandatory = $true)]
        [hashtable]$Environment,
        [Parameter(Mandatory = $true)]
        [hashtable]$Tools,
        [switch]$RequirePathsOnDisk
    )

    $requiredEnvironment = @("VisualStudioVersion", "VCToolsInstallDir", "WindowsSdkDir", "WindowsSDKVersion")
    foreach ($name in $requiredEnvironment) {
        if (-not $Environment.ContainsKey($name) -or -not [string]$Environment[$name]) {
            throw "Developer environment variable '$name' was not initialized."
        }
    }
    if ([string]$Environment.VisualStudioVersion -notmatch "^17\.") {
        throw "Developer environment reports Visual Studio '$($Environment.VisualStudioVersion)', not Visual Studio 2022."
    }
    if ([string]$Environment.VSCMD_ARG_TGT_ARCH -and [string]$Environment.VSCMD_ARG_TGT_ARCH -ne "x64") {
        throw "Developer environment target architecture is '$($Environment.VSCMD_ARG_TGT_ARCH)', not x64."
    }

    foreach ($name in @("cl", "link", "lib", "nmake")) {
        if (-not $Tools.ContainsKey($name) -or -not [string]$Tools[$name]) {
            throw "Required MSVC tool '$name.exe' did not resolve after developer environment initialization."
        }
        if ($RequirePathsOnDisk -and -not (Test-Path -LiteralPath ([string]$Tools[$name]) -PathType Leaf)) {
            throw "Required MSVC tool '$name.exe' resolved to missing path '$($Tools[$name])'."
        }
    }
    if ($RequirePathsOnDisk) {
        foreach ($name in @("VCToolsInstallDir", "WindowsSdkDir")) {
            if (-not (Test-Path -LiteralPath ([string]$Environment[$name]) -PathType Container)) {
                throw "Developer environment path '$name' does not exist at '$($Environment[$name])'."
            }
        }
    }
}

function Resolve-LifeLedgerVs2022Tools {
    param()

    $tools = @{}
    foreach ($name in @("cl", "link", "lib", "nmake")) {
        $command = Get-Command "$name.exe" -CommandType Application -ErrorAction SilentlyContinue |
            Select-Object -First 1
        $tools[$name] = if ($command) { [string]$command.Source } else { $null }
    }
    return $tools
}
