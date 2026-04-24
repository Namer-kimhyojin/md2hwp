param(
    [switch]$Reinstall
)

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$venvDir = Join-Path $repoRoot ".venv"
$venvPython = Join-Path $venvDir "Scripts\python.exe"
$md2hwpExe = Join-Path $venvDir "Scripts\md2hwp.exe"

Set-Location $repoRoot

function Get-BootstrapPythonVersion {
    $versions = @("3.13", "3.12", "3.11", "3.10")

    foreach ($version in $versions) {
        & py "-$version" -c "import sys; print(sys.executable)" *> $null
        if ($LASTEXITCODE -eq 0) {
            return $version
        }
    }

    throw "Python 3.10+ was not found via the Windows py launcher."
}

function Get-VenvPythonVersion {
    if (-not (Test-Path -LiteralPath $venvPython)) {
        return $null
    }

    $versionText = & $venvPython -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
    if ($LASTEXITCODE -ne 0) {
        return $null
    }

    return [version]$versionText.Trim()
}

$venvVersion = Get-VenvPythonVersion
$needsBootstrap = (
    $Reinstall.IsPresent -or
    -not (Test-Path -LiteralPath $md2hwpExe) -or
    $null -eq $venvVersion -or
    $venvVersion -lt [version]"3.10"
)

if ($needsBootstrap) {
    $bootstrapVersion = Get-BootstrapPythonVersion

    if (Test-Path -LiteralPath $venvDir) {
        Write-Host "Removing existing .venv ..."
        Remove-Item -LiteralPath $venvDir -Recurse -Force
    }

    Write-Host "Creating .venv with Python $bootstrapVersion ..."
    & py "-$bootstrapVersion" -m venv $venvDir
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to create .venv with Python $bootstrapVersion."
    }

    Write-Host "Installing md2hwp and UI dependencies ..."
    & $venvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to upgrade pip."
    }

    & $venvPython -m pip install -e ".[dev]"
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to install project dependencies."
    }
} else {
    Write-Host "Using existing .venv (Python $venvVersion)."
}

Write-Host "Starting md2hwp UI ..."
$env:STREAMLIT_SERVER_HEADLESS = "true"
$env:STREAMLIT_BROWSER_GATHER_USAGE_STATS = "false"
& $md2hwpExe ui
