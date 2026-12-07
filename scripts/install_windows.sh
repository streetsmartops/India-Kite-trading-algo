#!/usr/bin/env bash
# Windows installer entry point for Git Bash (Git for Windows). The real work is in install_windows.ps1
# (Task Scheduler + Start-menu shortcut); this just runs it with PowerShell.
#   ./scripts/install_windows.sh            install or update
#   ./scripts/install_windows.sh --dry-run  show what it would do; change nothing
# From PowerShell instead:  powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1 [-DryRun]
set -euo pipefail
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) ;;
  *) echo "ERROR: this is for Windows (Git Bash). On a Mac use ./scripts/install_mac.sh, on Linux ./scripts/install_ubuntu.sh" >&2; exit 1 ;;
esac
HERE="$(cd "$(dirname "$0")" && pwd)"
ARGS=()
[ "${1:-}" = "--dry-run" ] && ARGS+=(-DryRun)
exec powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(cygpath -w "$HERE/install_windows.ps1")" "${ARGS[@]+"${ARGS[@]}"}"
