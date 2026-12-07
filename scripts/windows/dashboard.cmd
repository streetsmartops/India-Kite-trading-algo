@echo off
rem Dashboard on http://localhost:5006, restarted 5 s after it stops. Started at logon by the "KiteSmaAlgoIndia Dashboard" task (via run.ps1).
cd /d "%~dp0..\.."
set PYTHONUTF8=1
set PORT=5006
if "%KITE_NODE_EXE%"=="" set "KITE_NODE_EXE=node"
if not exist logs mkdir logs
:loop
"%KITE_NODE_EXE%" "%CD%\dashboard\server.js" >> "logs\dashboard.log" 2>> "logs\dashboard.err.log"
ping -n 6 127.0.0.1 > nul
goto loop
