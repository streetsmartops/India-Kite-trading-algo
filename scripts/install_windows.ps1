# India algo on Windows 10/11. Windows twin of install_mac.sh / install_ubuntu.sh.
# Creates, for the signed-in user (no administrator rights needed):
#   (1) Task Scheduler task "KiteSmaAlgoIndia Engine"    -> engine Mon-Fri 09:10 IST (converted to this PC's
#       time zone), wakes the PC from sleep to run, starts late if the PC was off at 09:10;
#   (2) Task Scheduler task "KiteSmaAlgoIndia Dashboard" -> dashboard on http://localhost:5006 at every sign-in,
#       restarted if it stops;
#   (3) a "Kite SMA Algo India" Start-menu shortcut that opens the dashboard.
# Also creates .venv, installs the Python libraries and creates settings.json (paper mode) if missing.
#
# Run from the project folder in PowerShell:
#   powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1            install or update
#   powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1 -DryRun    show what it would do
# or from Git Bash:  ./scripts/install_windows.sh [--dry-run]
# Remove with scripts\uninstall_windows.ps1 (data\ is kept).
param([switch]$DryRun)
$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
$Run = Join-Path $PSScriptRoot 'windows\run.ps1'
$EngineTask = 'KiteSmaAlgoIndia Engine'
$DashTask = 'KiteSmaAlgoIndia Dashboard'
$User = "$env:USERDOMAIN\$env:USERNAME"
function Say($m) { Write-Host $m }
function Die($m) { Write-Host "ERROR: $m" -ForegroundColor Red; exit 1 }

# --- 1. Prerequisites --------------------------------------------------------------------------
# Python 3.9+: the 'py' launcher (python.org installer) or python on PATH. The Microsoft Store
# 'python' stub that only opens the Store is skipped.
$Py = $null; $PyPre = @()
foreach ($spec in 'py -3', 'python', 'python3') {
  $parts = $spec -split ' '
  $exe = $parts[0]; $pre = @($parts | Select-Object -Skip 1)
  if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
  try { $ok = & $exe @pre -c 'import sys; print(sys.version_info >= (3, 9))' 2>$null } catch { $ok = $null }
  if ("$ok".Trim() -eq 'True') { $Py = $exe; $PyPre = $pre; break }
}
if (-not $Py) {
  Die "Python 3.9 or newer not found. Install it from https://www.python.org/downloads/windows/ (tick 'Add python.exe to PATH'), or: winget install -e --id Python.Python.3.12  - then open a NEW PowerShell window and run this again."
}

# Node.js 22.13+ (the dashboard uses the built-in node:sqlite module)
$NodeCmd = Get-Command node -ErrorAction SilentlyContinue
if (-not $NodeCmd) {
  Die "Node.js not found. Install the LTS version from https://nodejs.org, or: winget install -e --id OpenJS.NodeJS.LTS  - then open a NEW PowerShell window and run this again."
}
$Node = $NodeCmd.Source
& $Node -e 'const [a,b]=process.versions.node.split(".").map(Number); process.exit(a>22||(a===22&&b>=13)?0:1)'
if ($LASTEXITCODE -ne 0) { Die "Node.js 22.13 or newer is needed (found $(& $Node --version)). Install the current LTS from https://nodejs.org" }

# --- 2. Engine run time: 09:10 IST on Mon-Fri, in this PC's time zone ---------------------------
$IstTz = [TimeZoneInfo]::FindSystemTimeZoneById('India Standard Time')
$IstToday = [TimeZoneInfo]::ConvertTimeFromUtc([DateTime]::UtcNow, $IstTz).Date
$Days = @(); $At = $null
foreach ($i in 0..6) {
  $d = $IstToday.AddDays($i)
  if ([int]$d.DayOfWeek -lt 1 -or [int]$d.DayOfWeek -gt 5) { continue }
  $istRun = [DateTime]::SpecifyKind($d.AddHours(9).AddMinutes(10), [DateTimeKind]::Unspecified)
  $local = [TimeZoneInfo]::ConvertTime($istRun, $IstTz, [TimeZoneInfo]::Local)
  $Days += $local.DayOfWeek
  if (-not $At) { $At = $local }
}
$Days = @($Days | Sort-Object -Unique)
$When = "$(($Days | ForEach-Object { $_.ToString().Substring(0,3) }) -join ',') at $($At.ToString('HH:mm')) $([TimeZoneInfo]::Local.Id)"

$HiddenPS = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$Run`""
$EngineArgs = "$HiddenPS -Job engine"
$DashArgs = "$HiddenPS -Job dashboard -Node `"$Node`""

if ($DryRun) {
  Say "Dry run - nothing will be changed."
  Say "  Project:     $Root"
  Say "  Python:      $Py $($PyPre -join ' ')  ->  .venv\Scripts\python.exe"
  Say "  Node:        $Node ($(& $Node --version))"
  Say "  Task:        '$EngineTask'  $When  (= Mon-Fri 09:10 IST), wake to run, start late if missed"
  Say "               powershell.exe $EngineArgs"
  Say "  Task:        '$DashTask'  at sign-in of $User, restart on failure"
  Say "               powershell.exe $DashArgs"
  Say "  Shortcut:    Start menu > Kite SMA Algo India  ->  http://localhost:5006"
  exit 0
}

# --- 3. Python environment and settings ---------------------------------------------------------
Set-Location -LiteralPath $Root
New-Item -ItemType Directory -Force -Path (Join-Path $Root 'logs') | Out-Null
$VenvPy = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path $VenvPy)) {
  Say "Creating Python environment in .venv ..."
  & $Py @PyPre -m venv (Join-Path $Root '.venv')
  if ($LASTEXITCODE -ne 0) { Die "could not create .venv" }
}
& $VenvPy -m pip install -q --disable-pip-version-check -r (Join-Path $Root 'requirements.txt')
if ($LASTEXITCODE -ne 0) { Die "pip install failed (see the messages above)" }
$Settings = Join-Path $Root 'settings.json'
if (-not (Test-Path $Settings)) {
  if (Test-Path (Join-Path $Root 'config.json')) { Move-Item (Join-Path $Root 'config.json') $Settings; Say "Renamed config.json -> settings.json" }
  else { Copy-Item (Join-Path $Root 'settings.template.json') $Settings; Say "Created settings.json from settings.template.json (paper mode)" }
}

# --- 4. Scheduled tasks -------------------------------------------------------------------------
function Stop-Dashboard {
  Stop-ScheduledTask -TaskName $DashTask -ErrorAction SilentlyContinue
  # Task Scheduler may leave the restart loop and node running: stop this project's ones only.
  Get-CimInstance Win32_Process -Filter "Name='powershell.exe' OR Name='cmd.exe' OR Name='node.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $cl = "$($_.CommandLine)"
      $cl -like "*$Root\scripts\windows\run.ps1*-Job dashboard*" -or
      $cl -like "*$Root\scripts\windows\dashboard.cmd*" -or
      $cl -like "*$Root\dashboard\server.js*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

$Principal = New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Limited

$EngineAction = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $EngineArgs -WorkingDirectory $Root
$EngineTrigger = New-ScheduledTaskTrigger -Weekly -WeeksInterval 1 -DaysOfWeek $Days -At $At
$EngineSet = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
  -ExecutionTimeLimit (New-TimeSpan -Hours 23) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $EngineTask -Action $EngineAction -Trigger $EngineTrigger -Settings $EngineSet -Principal $Principal `
  -Description 'Kite SMA algo (India): trading-day engine, Mon-Fri 09:10 IST' -Force | Out-Null

Stop-Dashboard
$DashAction = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $DashArgs -WorkingDirectory $Root
$DashTrigger = New-ScheduledTaskTrigger -AtLogOn -User $User
$DashSet = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) `
  -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
$StartupLnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'Kite SMA Algo India dashboard.lnk'
try {
  Register-ScheduledTask -TaskName $DashTask -Action $DashAction -Trigger $DashTrigger -Settings $DashSet -Principal $Principal `
    -Description 'Kite SMA algo (India): local dashboard on http://localhost:5006' -Force | Out-Null
  Remove-Item $StartupLnk -ErrorAction SilentlyContinue
  Start-ScheduledTask -TaskName $DashTask
} catch {
  # Some locked-down PCs refuse sign-in triggers without admin rights: use the Startup folder instead.
  Say "Note: could not create the sign-in task ($($_.Exception.Message)); using the Startup folder instead."
  $sh = New-Object -ComObject WScript.Shell
  $lnk = $sh.CreateShortcut($StartupLnk)
  $lnk.TargetPath = 'powershell.exe'; $lnk.Arguments = $DashArgs; $lnk.WorkingDirectory = $Root; $lnk.WindowStyle = 7
  $lnk.Save()
  Start-Process powershell.exe -ArgumentList $DashArgs -WindowStyle Hidden -WorkingDirectory $Root
}

# --- 5. Start-menu shortcut ---------------------------------------------------------------------
$Programs = [Environment]::GetFolderPath('Programs')
Set-Content -Path (Join-Path $Programs 'Kite SMA Algo India.url') -Encoding ASCII -Value "[InternetShortcut]`r`nURL=http://localhost:5006/`r`n"

Start-Sleep -Seconds 3
try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 http://localhost:5006/api/state | Out-Null; $Dash = 'running' }
catch { $Dash = 'NOT answering yet (see logs\dashboard.err.log)' }
Say ""
Say "Installed."
Say "  Engine:    $When  (= Mon-Fri 09:10 IST). Task: '$EngineTask'"
Say "  Dashboard: http://localhost:5006 ($Dash). Task: '$DashTask'"
Say "  Shortcut:  Start menu > Kite SMA Algo India"
Say "  Logs:      $Root\logs\"
Say "Stay signed in to Windows on market days (locking the screen is fine); the tasks run only while you are signed in."
Say "If India time vs your time zone changes (daylight saving), run this installer again."
