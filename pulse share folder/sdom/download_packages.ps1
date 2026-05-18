<#
.SYNOPSIS
    ASPICE_PULSE - Offline Package Downloader

.DESCRIPTION
    Run this script on any Windows machine that HAS internet access and has
    the SAME Python version installed as the target server.

    It downloads all required Python wheels into a 'packages\' sub-folder.
    Copy that folder (and the rest of this project) to the server, then run
    install.ps1 - it will automatically detect the packages\ folder and
    install offline without needing internet.

.NOTES
    Run as normal user (no Admin required).
    Requires: Python 3.x + internet access.
#>

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$ScriptDir   = $PSScriptRoot
$PackagesDir = Join-Path $ScriptDir 'packages'
$ReqFile     = Join-Path $ScriptDir 'requirements.txt'

function Write-Step { param($msg) Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Write-OK   { param($msg) Write-Host "    [OK] $msg" -ForegroundColor Green }
function Write-Warn { param($msg) Write-Host "    [!!] $msg" -ForegroundColor Yellow }

# ---------------------------------------------------------------------------
# Detect Python version and platform on this machine
# ---------------------------------------------------------------------------
Write-Step "Detecting Python version..."
try {
    $pyVer = & python -c "import sys; print(f'{sys.version_info.major}{sys.version_info.minor}')" 2>&1
    $pyTag = "cp$pyVer"
    $pyFull = & python --version 2>&1
    Write-OK "$pyFull  (tag: $pyTag)"
} catch {
    Write-Error "Python not found on PATH. Install Python and try again."
    exit 1
}

# Detect bitness
$is64 = & python -c "import struct; print(struct.calcsize('P') * 8)" 2>&1
$platform = if ($is64 -eq '64') { 'win_amd64' } else { 'win32' }
Write-OK "Platform: $platform"

# ---------------------------------------------------------------------------
# Create packages folder
# ---------------------------------------------------------------------------
Write-Step "Creating packages folder: $PackagesDir"
if (-not (Test-Path $PackagesDir)) {
    New-Item -ItemType Directory -Path $PackagesDir | Out-Null
}
Write-OK "Folder ready."

# ---------------------------------------------------------------------------
# Download wheels for this exact Python version and platform
# ---------------------------------------------------------------------------
Write-Step "Downloading packages for Python $pyFull / $platform ..."
Write-Host "    This may take a minute..." -ForegroundColor Gray

$dlArgs = @(
    '-m', 'pip', 'download',
    '--dest', $PackagesDir,
    '--platform', $platform,
    "--python-version=$pyVer",
    '--implementation', 'cp',
    '--abi', $pyTag,
    '--only-binary', ':all:',
    '--trusted-host', 'pypi.org',
    '--trusted-host', 'pypi.python.org',
    '--trusted-host', 'files.pythonhosted.org',
    '-r', $ReqFile
)

Write-Host "    python $($dlArgs -join ' ')" -ForegroundColor Gray
$out  = & python @dlArgs 2>&1
$exit = $LASTEXITCODE

# pip exits with code 1 when it prints an upgrade notice to stderr even on
# success. Treat it as success if the output contains 'Successfully downloaded'
# or all files were already present ('File was already downloaded').
$succeeded = ($out -join ' ') -match 'Successfully downloaded|File was already downloaded'

if ($exit -ne 0 -and -not $succeeded) {
    Write-Host $out -ForegroundColor Red
    Write-Host ""
    Write-Warn "Binary download failed. Retrying without --only-binary (will include source packages)..."

    $dlArgs2 = @(
        '-m', 'pip', 'download',
        '--dest', $PackagesDir,
        '--trusted-host', 'pypi.org',
        '--trusted-host', 'pypi.python.org',
        '--trusted-host', 'files.pythonhosted.org',
        '-r', $ReqFile
    )
    $out2  = & python @dlArgs2 2>&1
    $exit2 = $LASTEXITCODE
    $succeeded2 = ($out2 -join ' ') -match 'Successfully downloaded|File was already downloaded'
    if ($exit2 -ne 0 -and -not $succeeded2) {
        Write-Host $out2 -ForegroundColor Red
        Write-Error "Download failed. Check internet connection and try again."
        exit 1
    }
}

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
$files = Get-ChildItem $PackagesDir | Where-Object { -not $_.PSIsContainer }
Write-Host ""
Write-Host "+------------------------------------------------------+" -ForegroundColor Green
Write-Host "|  Download complete!                                  |" -ForegroundColor Green
Write-Host "+------------------------------------------------------+" -ForegroundColor Green
Write-Host "|  Packages saved to: packages\                        |" -ForegroundColor Green
Write-Host "|  File count       : $($files.Count.ToString().PadRight(28))|" -ForegroundColor Green
Write-Host "+------------------------------------------------------+" -ForegroundColor Green
Write-Host ""
Write-Host "  NEXT STEPS:" -ForegroundColor Yellow
Write-Host "  1. Copy this entire project folder to the server." -ForegroundColor Yellow
Write-Host "  2. On the server, run install.ps1 as Administrator." -ForegroundColor Yellow
Write-Host "     It will detect the packages\ folder and install offline." -ForegroundColor Yellow
Write-Host ""
