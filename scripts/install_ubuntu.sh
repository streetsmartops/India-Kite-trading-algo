#!/usr/bin/env bash
# India algo on Ubuntu/Debian Linux. Installs, as systemd *user* services (no root needed to run):
#   (1) kitesmaalgo-india-engine.timer   -> runs the engine Mon-Fri 09:10 IST (Asia/Kolkata, whatever the
#       machine's own time zone), keeping the machine awake while it runs when allowed;
#   (2) kitesmaalgo-india-dashboard      -> always-on local dashboard on http://localhost:5006;
#   (3) a "Kite SMA Algo India" desktop launcher (only useful on a desktop install).
# Usage:  ./scripts/install_ubuntu.sh            install or update
#         ./scripts/install_ubuntu.sh --dry-run  write the unit files to a temp folder and print them; change nothing
# Linux twin of install_mac.sh. Remove with ./scripts/uninstall_ubuntu.sh (data/ is kept).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PFX=kitesmaalgo-india
DRY=0; [ "${1:-}" = "--dry-run" ] && DRY=1
say() { printf '%s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

[ "$(uname -s)" = "Linux" ] || [ "$DRY" = 1 ] || die "This installer is for Linux. On a Mac use ./scripts/install_mac.sh"

# --- 1. Prerequisites -------------------------------------------------------------------------
if [ "$DRY" = 0 ]; then
  command -v systemctl >/dev/null || die "systemd not found. This installer needs systemd (Ubuntu 20.04 or newer)."

  # python3 + venv (Ubuntu ships python3 without the venv module)
  if ! command -v python3 >/dev/null || ! python3 -c 'import venv, ensurepip' 2>/dev/null; then
    say "Installing python3-venv (asks for your password)..."
    sudo apt-get update -qq && sudo apt-get install -y python3 python3-venv python3-pip
  fi
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || die "Python 3.9 or newer is needed (found $(python3 --version))."

  # Node 22.13+ (the dashboard uses the built-in node:sqlite module; Ubuntu's own nodejs package is too old)
  NODE="$(command -v node || true)"
  if [ -z "$NODE" ] || ! "$NODE" -e 'const [a,b]=process.versions.node.split(".").map(Number); process.exit(a>22||(a===22&&b>=13)?0:1)'; then
    die "Node.js 22.13 or newer is needed (found: ${NODE:+$("$NODE" --version)}${NODE:-none}).
  Install Node 22 LTS from https://nodejs.org (or with nvm: https://github.com/nvm-sh/nvm), then run this again."
  fi
  command -v curl >/dev/null || { say "Installing curl..."; sudo apt-get install -y curl; }
else
  NODE="$(command -v node || echo /usr/bin/node)"
fi

# --- 2. Python environment and settings --------------------------------------------------------
if [ "$DRY" = 0 ]; then
  mkdir -p "$ROOT/logs"
  if [ ! -x "$ROOT/.venv/bin/python" ]; then
    say "Creating Python environment in .venv ..."
    python3 -m venv "$ROOT/.venv"
  fi
  "$ROOT/.venv/bin/pip" install -q -r "$ROOT/requirements.txt"
  if [ ! -f "$ROOT/settings.json" ]; then
    if [ -f "$ROOT/config.json" ]; then mv "$ROOT/config.json" "$ROOT/settings.json"; say "Renamed config.json -> settings.json"
    else cp "$ROOT/settings.template.json" "$ROOT/settings.json"; say "Created settings.json from settings.template.json (paper mode)"; fi
    chmod 600 "$ROOT/settings.json"
  fi
fi

# --- 3. systemd user units ---------------------------------------------------------------------
if [ "$DRY" = 1 ]; then UNITS="$(mktemp -d)"; else UNITS="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"; fi
mkdir -p "$UNITS"

# Keep the machine from sleeping during the trading day (Mac: caffeinate). Only if this user may do so.
INHIBIT=""
if [ "$DRY" = 1 ] || systemd-inhibit --what=sleep:idle --who=kite-algo --why=test true 2>/dev/null; then
  INHIBIT="/usr/bin/systemd-inhibit --what=sleep:idle --who=kite-sma-algo --why=Trading-day "
fi

cat > "$UNITS/$PFX-engine.service" <<UNIT
[Unit]
Description=Kite SMA algo (India) - trading-day engine
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=$ROOT
ExecStart=${INHIBIT}"$ROOT/.venv/bin/python" -W ignore -m engine.cli run-day
StandardOutput=append:$ROOT/logs/engine.log
StandardError=append:$ROOT/logs/engine.err.log
UNIT

cat > "$UNITS/$PFX-engine.timer" <<UNIT
[Unit]
Description=Start the Kite SMA algo (India) engine Mon-Fri 09:10 IST

[Timer]
OnCalendar=Mon..Fri *-*-* 09:10:00 Asia/Kolkata
Persistent=true

[Install]
WantedBy=timers.target
UNIT

cat > "$UNITS/$PFX-dashboard.service" <<UNIT
[Unit]
Description=Kite SMA algo (India) - local dashboard on :5006
After=network.target

[Service]
Type=simple
WorkingDirectory=$ROOT
Environment=PORT=5006
ExecStart="$NODE" "$ROOT/dashboard/server.js"
Restart=always
RestartSec=5
StandardOutput=append:$ROOT/logs/dashboard.log
StandardError=append:$ROOT/logs/dashboard.err.log

[Install]
WantedBy=default.target
UNIT

if [ "$DRY" = 1 ]; then
  for f in "$UNITS"/*; do say "===== $(basename "$f")"; cat "$f"; done
  say "Dry run: unit files written to $UNITS. Nothing was installed."
  exit 0
fi

systemctl --user daemon-reload
systemctl --user enable --now "$PFX-engine.timer"
systemctl --user enable "$PFX-dashboard.service"
systemctl --user restart "$PFX-dashboard.service"

# Keep the user services running after logout and start them at boot without a login.
if [ "$(loginctl show-user "$USER" -p Linger --value 2>/dev/null)" != "yes" ]; then
  loginctl enable-linger "$USER" 2>/dev/null || sudo loginctl enable-linger "$USER" || \
    say "WARNING: could not turn on lingering. The algo only runs while you are logged in. Fix: sudo loginctl enable-linger $USER"
fi

# --- 4. Desktop launcher (desktop installs only) -------------------------------------------------
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"; mkdir -p "$APPS"
cat > "$APPS/$PFX.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=Kite SMA Algo India
Comment=Open the algo dashboard (http://localhost:5006)
Exec=sh -c 'curl -s -o /dev/null http://localhost:5006/api/state || { systemctl --user restart $PFX-dashboard.service; sleep 2; }; xdg-open http://localhost:5006'
Icon=utilities-system-monitor
Terminal=false
Categories=Office;Finance;
DESK

sleep 2
if curl -s -o /dev/null http://localhost:5006/api/state; then DASH="running"; else DASH="NOT answering yet (see logs/dashboard.err.log)"; fi
say ""
say "Installed."
say "  Engine:    Mon-Fri 09:10 IST. Next run: $(systemctl --user list-timers "$PFX-engine.timer" --no-legend 2>/dev/null | awk '{print $1, $2, $3, $4}')"
say "  Dashboard: http://localhost:5006 ($DASH)"
say "  Launcher:  'Kite SMA Algo India' in your app menu"
say "  Status:    systemctl --user status $PFX-engine.timer $PFX-dashboard.service"
say "  Logs:      $ROOT/logs/"
say "Remote server? The dashboard only listens on this machine. From your laptop: ssh -L 5006:localhost:5006 <server>"
