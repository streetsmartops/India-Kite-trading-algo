# Removes the Windows scheduled tasks, dashboard processes and shortcuts made by install_windows.ps1.
# data\, settings.json and .env are kept.   Run:  powershell -ExecutionPolicy Bypass -File scripts\uninstall_windows.ps1
$Root = Split-Path -Parent $PSScriptRoot
foreach ($t in 'KiteSmaAlgoIndia Engine', 'KiteSmaAlgoIndia Dashboard') {
  Stop-ScheduledTask -TaskName $t -ErrorAction SilentlyContinue
  Unregister-ScheduledTask -TaskName $t -Confirm:$false -ErrorAction SilentlyContinue
}
Get-CimInstance Win32_Process -Filter "Name='powershell.exe' OR Name='cmd.exe' OR Name='node.exe' OR Name='python.exe'" -ErrorAction SilentlyContinue |
  Where-Object { $cl = "$($_.CommandLine)"
    $cl -like "*$Root\scripts\windows\*" -or $cl -like "*$Root\dashboard\server.js*" -or
    ($_.Name -eq 'python.exe' -and $_.ExecutablePath -like "$Root\.venv\*" -and $cl -like '*run-day*') } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Remove-Item (Join-Path ([Environment]::GetFolderPath('Startup')) 'Kite SMA Algo India dashboard.lnk') -ErrorAction SilentlyContinue
Remove-Item (Join-Path ([Environment]::GetFolderPath('Programs')) 'Kite SMA Algo India.url') -ErrorAction SilentlyContinue
Write-Host "Removed India engine task, dashboard task and shortcuts (data\ kept)."
