#!/usr/bin/env bash
# Removes the Linux engine timer, dashboard service and desktop launcher. data/, settings.json and .env are kept.
set -u
PFX=kitesmaalgo-india
UNITS="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
systemctl --user disable --now "$PFX-engine.timer" "$PFX-dashboard.service" 2>/dev/null || true
systemctl --user stop "$PFX-engine.service" 2>/dev/null || true
rm -f "$UNITS/$PFX-engine.service" "$UNITS/$PFX-engine.timer" "$UNITS/$PFX-dashboard.service"
rm -f "${XDG_DATA_HOME:-$HOME/.local/share}/applications/$PFX.desktop"
systemctl --user daemon-reload 2>/dev/null || true
echo "Removed India engine timer, dashboard service and launcher (data/ kept)."
echo "Lingering was left on; turn it off with: loginctl disable-linger $USER"
