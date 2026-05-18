#Requires -RunAsAdministrator
<#
.SYNOPSIS
    ASPICE_PULSE - Windows Uninstaller

.DESCRIPTION
    Removes the ASPICE_PULSE compliance dashboard from this computer.

    What this script does:
      1. Stops and removes the Windows Task Scheduler task
      2. Removes the 'aspicepulse' hosts file entry
      3. Removes the Windows Firewall rule for port 80
      4. Removes the application files from C:\aspicepulse\app\
      5. Leaves C:\aspicepulse\input\ and C:\aspicepulse\output\ intact
         (your data is preserved)

.NOTES
    Run as: Administrator (right-click -> Run with PowerShell as Admin)
#>

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$AppRoot    = 'C:\aspicepulse'
$AppDir     = "$AppRoot\app"
$TaskName   = 'ASPICE_PULSE'
$FwRuleName = 'ASPICE_PULSE HTTP'

function Write-Step { param($msg) Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Write-OK   { param($msg) Write-Host "    [OK] $msg" -ForegroundColor Green }
function Write-Warn { param($msg) Write-Host "    [!!] $msg" -ForegroundColor Yellow }

# 1. Stop and remove the scheduled task
Write-Step "Removing scheduled task '$TaskName'..."
$task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($task) {
    if ($task.State -eq 'Running') {
        Stop-ScheduledTask -TaskName $TaskName
        Write-OK "Task stopped."
    }
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-OK "Task '$TaskName' removed."
} else {
    Write-Warn "Task '$TaskName' not found - skipping."
}

# 2. Remove 'aspicepulse' hosts file entry
Write-Step "Removing 'aspicepulse' from Windows hosts file..."
$HostsFile = "$env:SystemRoot\System32\drivers\etc\hosts"
$lines = Get-Content $HostsFile | Where-Object { $_ -notmatch '\baspicepulse\b' }
Set-Content -Path $HostsFile -Value $lines -Encoding ASCII
Write-OK "Hosts entry removed."

# 3. Remove Windows Firewall rule
Write-Step "Removing Windows Firewall rule '$FwRuleName'..."
$fwRule = Get-NetFirewallRule -DisplayName $FwRuleName -ErrorAction SilentlyContinue
if ($fwRule) {
    Remove-NetFirewallRule -DisplayName $FwRuleName
    Write-OK "Firewall rule '$FwRuleName' removed."
} else {
    Write-Warn "Firewall rule not found - skipping."
}

# 4. Remove application files
Write-Step "Removing application files from $AppDir ..."
if (Test-Path $AppDir) {
    Remove-Item $AppDir -Recurse -Force
    Write-OK "Removed: $AppDir"
} else {
    Write-Warn "Not found: $AppDir"
}

# 5. Remove launcher scripts
foreach ($f in @('start.bat', 'stop.bat')) {
    $p = Join-Path $AppRoot $f
    if (Test-Path $p) {
        Remove-Item $p -Force
        Write-OK "Removed: $p"
    }
}

Write-Host ""
Write-Host "ASPICE_PULSE has been uninstalled." -ForegroundColor Green
Write-Host "Your data folders are preserved:" -ForegroundColor Yellow
Write-Host "  $AppRoot\input\"  -ForegroundColor Yellow
Write-Host "  $AppRoot\output\" -ForegroundColor Yellow
Write-Host ""