#Requires -RunAsAdministrator
<#
.SYNOPSIS
    ASPICE_PULSE - Windows Installer

.DESCRIPTION
    Installs the ASPICE_PULSE compliance dashboard on this computer.

    What this script does:
      1. Creates the required folder structure under C:\aspicepulse\
      2. Copies the application files to C:\aspicepulse\app\
      3. Installs Python dependencies (pip install -r requirements.txt)
      4. Adds 'aspicepulse' to the Windows hosts file (maps to 127.0.0.1)
      5. Opens port 80 in Windows Firewall (allows access from any machine)
      6. Installs Python dependencies
      7. Creates Start / Stop batch scripts in C:\aspicepulse\
      8. Registers a Windows Task Scheduler task so the server starts
         automatically when the computer boots (runs as SYSTEM).

    After installation open a browser and go to:
      http://aspicepulse          (on this machine)
      http://<server-ip-address>  (from any other machine on the network)

    Place the input Excel files in:
      C:\aspicepulse\input\I_FD_FDEC.xlsx
      C:\aspicepulse\input\I_SW_FDEC.xlsx

.NOTES
    Requirements : Python 3.11+ must be installed and on the system PATH.
    Run as       : Administrator (right-click -> Run with PowerShell as Admin)
#>

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
$AppRoot    = 'C:\aspicepulse'
$AppDir     = "$AppRoot\app"
$InputDir   = "$AppRoot\input"
$OutputDir  = "$AppRoot\output"
$TaskName   = 'ASPICE_PULSE'
$Port       = 80
$FwRuleName = 'ASPICE_PULSE HTTP'
$ScriptDir  = $PSScriptRoot

# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------
function Write-Step { param($msg) Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Write-OK   { param($msg) Write-Host "    [OK] $msg"   -ForegroundColor Green }
function Write-Warn { param($msg) Write-Host "    [!!] $msg"   -ForegroundColor Yellow }

# ---------------------------------------------------------------------------
# 1. Check Python
# ---------------------------------------------------------------------------
Write-Step "Checking Python installation..."
try {
    $pyVersion = & python --version 2>&1
    Write-OK "Found: $pyVersion"
} catch {
    Write-Error "Python is not found on the PATH. Install Python 3.11+ and re-run this script."
    exit 1
}

# ---------------------------------------------------------------------------
# 2. Create folder structure
# ---------------------------------------------------------------------------
Write-Step "Creating folder structure..."
foreach ($dir in @($AppDir, $InputDir, $OutputDir)) {
    if (-not (Test-Path $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
        Write-OK "Created: $dir"
    } else {
        Write-OK "Exists:  $dir"
    }
}

# ---------------------------------------------------------------------------
# 3. Copy application files
# ---------------------------------------------------------------------------
Write-Step "Copying application files to $AppDir ..."

$filesToCopy = @(
    'app.py', 'serve.py', 'config.py', 'data_loader.py',
    'aging.py', 'analytics.py', 'export_for_powerbi.py',
    'file_watcher.py', 'requirements.txt'
)
foreach ($f in $filesToCopy) {
    $src = Join-Path $ScriptDir $f
    if (Test-Path $src) {
        Copy-Item $src $AppDir -Force
        Write-OK "Copied: $f"
    } else {
        Write-Warn "Not found (skipped): $f"
    }
}

foreach ($folder in @('rules', 'templates')) {
    $src = Join-Path $ScriptDir $folder
    if (Test-Path $src) {
        Copy-Item $src $AppDir -Recurse -Force
        Write-OK "Copied folder: $folder\"
    } else {
        Write-Warn "Folder not found (skipped): $folder\"
    }
}

# ---------------------------------------------------------------------------
# 4. Add 'aspicepulse' to Windows hosts file
# ---------------------------------------------------------------------------
Write-Step "Adding 'aspicepulse' to Windows hosts file..."
$HostsFile  = "$env:SystemRoot\System32\drivers\etc\hosts"
$HostsEntry = "127.0.0.1`t`taspicepulse"
$hostCheck  = Get-Content $HostsFile | Where-Object { $_ -match '\baspicepulse\b' }
if ($hostCheck) {
    Write-OK "Hosts entry already present."
} else {
    Add-Content -Path $HostsFile -Value "`r`n$HostsEntry" -Encoding ASCII
    Write-OK "Added: $HostsEntry"
}

# ---------------------------------------------------------------------------
# 5. Open Windows Firewall - allow inbound HTTP on port 80
# ---------------------------------------------------------------------------
Write-Step "Opening Windows Firewall for inbound HTTP (port $Port)..."
$fwExisting = Get-NetFirewallRule -DisplayName $FwRuleName -ErrorAction SilentlyContinue
if ($fwExisting) {
    Write-OK "Firewall rule '$FwRuleName' already exists."
} else {
    New-NetFirewallRule `
        -DisplayName  $FwRuleName `
        -Direction    Inbound `
        -Protocol     TCP `
        -LocalPort    $Port `
        -Action       Allow `
        -Profile      Any `
        -Description  'Allow inbound HTTP for ASPICE_PULSE dashboard' | Out-Null
    Write-OK "Firewall rule '$FwRuleName' created - port $Port open for all network profiles."
}

# ---------------------------------------------------------------------------
# 6. Install Python dependencies
# ---------------------------------------------------------------------------
Write-Step "Installing Python dependencies..."
$req = Join-Path $AppDir 'requirements.txt'

# Check for a local offline packages folder placed next to this script.
# This is the recommended approach for servers with no internet access.
# To prepare it, run download_packages.ps1 on any internet-connected machine
# that has the SAME Python version as this server.
$OfflineDir = Join-Path $ScriptDir 'packages'

if (Test-Path $OfflineDir) {
    Write-Host "    Offline packages folder found: $OfflineDir" -ForegroundColor Gray
    Write-Host "    Installing from local folder (no internet required)..." -ForegroundColor Gray
    $pipArgs = @(
        '-m', 'pip', 'install',
        '--no-index',
        "--find-links=$OfflineDir",
        '--no-warn-script-location',
        '-r', $req
    )
} else {
    Write-Host "    No local packages\ folder found - trying PyPI..." -ForegroundColor Gray
    Write-Host "    (If this fails, run download_packages.ps1 on an internet machine first)" -ForegroundColor Gray
    $pipArgs = @(
        '-m', 'pip', 'install',
        '--trusted-host', 'pypi.org',
        '--trusted-host', 'pypi.python.org',
        '--trusted-host', 'files.pythonhosted.org',
        '--no-warn-script-location',
        '-r', $req
    )
}

Write-Host "    Running: python $($pipArgs -join ' ')" -ForegroundColor Gray
$pipOutput = & python @pipArgs 2>&1
$pipExit   = $LASTEXITCODE

if ($pipExit -ne 0) {
    Write-Host $pipOutput -ForegroundColor Red
    Write-Host ""
    Write-Host "  Dependency installation failed (exit code $pipExit)." -ForegroundColor Yellow
    Write-Host ""
    Write-Host "  OFFLINE INSTALL (recommended for servers without internet):" -ForegroundColor Yellow
    Write-Host "    1. On an internet machine with the SAME Python version as this server," -ForegroundColor Yellow
    Write-Host "       copy this project folder and run:" -ForegroundColor Yellow
    Write-Host "         powershell -ExecutionPolicy Bypass -File download_packages.ps1" -ForegroundColor Yellow
    Write-Host "    2. Copy the generated 'packages\' folder next to install.ps1 on this server." -ForegroundColor Yellow
    Write-Host "    3. Re-run install.ps1 - it will detect the folder and install offline." -ForegroundColor Yellow
    Write-Host ""
    Write-Host "  PROXY (if this server reaches the internet via a proxy):" -ForegroundColor Yellow
    Write-Host "    Set before running install.ps1:" -ForegroundColor Yellow
    Write-Host "      `$env:HTTPS_PROXY = 'http://proxy.company.com:8080'" -ForegroundColor Yellow
    Write-Error "Dependency installation failed. See instructions above."
    exit 1
}
Write-OK "Dependencies installed."

# ---------------------------------------------------------------------------
# 7. Create Start / Stop batch scripts
# ---------------------------------------------------------------------------
Write-Step "Creating Start / Stop scripts..."

$startLines = @(
    '@echo off',
    'title ASPICE_PULSE Server',
    'echo Starting ASPICE_PULSE on http://aspicepulse ...',
    "cd /d `"$AppDir`"",
    "python serve.py --port $Port",
    'pause'
)
[System.IO.File]::WriteAllLines("$AppRoot\start.bat", $startLines, [System.Text.Encoding]::ASCII)
Write-OK "Created: $AppRoot\start.bat"

$stopLines = @(
    '@echo off',
    'echo Stopping ASPICE_PULSE ...',
    'schtasks /End /TN "ASPICE_PULSE"',
    'echo Done.',
    'pause'
)
[System.IO.File]::WriteAllLines("$AppRoot\stop.bat", $stopLines, [System.Text.Encoding]::ASCII)
Write-OK "Created: $AppRoot\stop.bat"

# ---------------------------------------------------------------------------
# 8. Register Windows Task Scheduler task (auto-start on boot)
# ---------------------------------------------------------------------------
Write-Step "Registering Windows Task Scheduler task '$TaskName'..."

$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existing) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Warn "Removed previous task '$TaskName'."
}

$action  = New-ScheduledTaskAction `
    -Execute 'python.exe' `
    -Argument "serve.py --port $Port" `
    -WorkingDirectory $AppDir

$trigger = New-ScheduledTaskTrigger -AtStartup

$settings = New-ScheduledTaskSettingsSet `
    -ExecutionTimeLimit (New-TimeSpan -Hours 0) `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -StartWhenAvailable

$principal = New-ScheduledTaskPrincipal `
    -UserId 'SYSTEM' `
    -LogonType ServiceAccount `
    -RunLevel Highest

Register-ScheduledTask `
    -TaskName  $TaskName `
    -Action    $action `
    -Trigger   $trigger `
    -Settings  $settings `
    -Principal $principal `
    -Description 'ASPICE_PULSE compliance dashboard server' | Out-Null

Write-OK "Task '$TaskName' registered - server starts automatically at boot."

# ---------------------------------------------------------------------------
# 9. Start the server now
# ---------------------------------------------------------------------------
Write-Step "Starting the server now..."
Start-ScheduledTask -TaskName $TaskName
Start-Sleep -Seconds 3
$task = Get-ScheduledTask -TaskName $TaskName
Write-OK "Task state: $($task.State)"

# ---------------------------------------------------------------------------
# Done
# ---------------------------------------------------------------------------
Write-Host ""
Write-Host "+----------------------------------------------------------+" -ForegroundColor Green
Write-Host "|       ASPICE_PULSE installation complete!                |" -ForegroundColor Green
Write-Host "+----------------------------------------------------------+" -ForegroundColor Green
Write-Host "|  Dashboard URL : http://aspicepulse                      |" -ForegroundColor Green
Write-Host "|  Network URL   : http://<server-ip-address>              |" -ForegroundColor Green
Write-Host "|  Input folder  : C:\aspicepulse\input\                   |" -ForegroundColor Green
Write-Host "|  Output folder : C:\aspicepulse\output\                  |" -ForegroundColor Green
Write-Host "|  Start server  : C:\aspicepulse\start.bat                |" -ForegroundColor Green
Write-Host "|  Stop server   : C:\aspicepulse\stop.bat                 |" -ForegroundColor Green
Write-Host "+----------------------------------------------------------+" -ForegroundColor Green
Write-Host ""
Write-Host "  NEXT STEP: Copy your Excel files to the input folder:" -ForegroundColor Yellow
Write-Host "    C:\aspicepulse\input\I_FD_FDEC.xlsx" -ForegroundColor Yellow
Write-Host "    C:\aspicepulse\input\I_SW_FDEC.xlsx" -ForegroundColor Yellow
Write-Host ""