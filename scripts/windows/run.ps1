# Hidden launcher used by the Windows scheduled tasks (created by scripts/install_windows.ps1).
#   run.ps1 -Job engine                 -> one trading day (engine.cli run-day)
#   run.ps1 -Job dashboard -Node <exe>  -> the dashboard on 127.0.0.1:5006, restarted 5 s after it stops
# The task starts PowerShell with -WindowStyle Hidden; the .cmd files below inherit that hidden console
# and do the log redirection, so logs stay plain UTF-8 text (PowerShell 5 '>>' would write UTF-16).
param(
  [Parameter(Mandatory = $true)][ValidateSet('engine', 'dashboard')][string]$Job,
  [string]$Node = 'node'
)
$env:PYTHONUTF8 = '1'
$env:PORT = '5006'
$env:KITE_NODE_EXE = $Node
& (Join-Path $PSScriptRoot "$Job.cmd")
exit $LASTEXITCODE
