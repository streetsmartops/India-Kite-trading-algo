@echo off
rem One trading day of the engine. Started Mon-Fri 09:10 IST by the "KiteSmaAlgoIndia Engine" task (via run.ps1).
cd /d "%~dp0..\.."
set PYTHONUTF8=1
if not exist logs mkdir logs
".venv\Scripts\python.exe" -W ignore -m engine.cli run-day >> "logs\engine.log" 2>> "logs\engine.err.log"
exit /b %ERRORLEVEL%
