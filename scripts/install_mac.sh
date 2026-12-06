#!/bin/zsh
# India algo: installs (1) weekday 09:10 IST engine job, (2) always-on local dashboard on :5006,
# (3) "Kite SMA Algo India.app" in ~/Applications.  Labels: com.kitesmaalgo.india.*
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LA="$HOME/Library/LaunchAgents"; mkdir -p "$LA" "$ROOT/logs"
NODE="$(command -v node)"
# Settings: migrate the old name, or create settings.json from the template on first install
if [ ! -f "$ROOT/settings.json" ]; then
  if [ -f "$ROOT/config.json" ]; then mv "$ROOT/config.json" "$ROOT/settings.json"; echo "Renamed config.json -> settings.json"
  else cp "$ROOT/settings.template.json" "$ROOT/settings.json"; echo "Created settings.json from settings.template.json"; fi
  chmod 600 "$ROOT/settings.json"
fi
PFX=com.kitesmaalgo.india

cat > "$LA/$PFX.engine.plist" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$PFX.engine</string>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>ProgramArguments</key><array>
    <string>/usr/bin/caffeinate</string><string>-i</string>
    <string>$ROOT/.venv/bin/python</string><string>-W</string><string>ignore</string><string>-m</string><string>engine.cli</string><string>run-day</string>
  </array>
  <key>StartCalendarInterval</key><array>
$(for d in 1 2 3 4 5; do echo "    <dict><key>Weekday</key><integer>$d</integer><key>Hour</key><integer>9</integer><key>Minute</key><integer>10</integer></dict>"; done)
  </array>
  <key>StandardOutPath</key><string>$ROOT/logs/engine.log</string>
  <key>StandardErrorPath</key><string>$ROOT/logs/engine.err.log</string>
</dict></plist>
PL

cat > "$LA/$PFX.dashboard.plist" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$PFX.dashboard</string>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>ProgramArguments</key><array><string>$NODE</string><string>$ROOT/dashboard/server.js</string></array>
  <key>EnvironmentVariables</key><dict><key>PORT</key><string>5006</string></dict>
  <key>RunAtLoad</key><true/><key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$ROOT/logs/dashboard.log</string>
  <key>StandardErrorPath</key><string>$ROOT/logs/dashboard.err.log</string>
</dict></plist>
PL

for j in engine dashboard; do
  launchctl bootout "gui/$(id -u)/$PFX.$j" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$LA/$PFX.$j.plist"
done

APP="$HOME/Applications/Kite SMA Algo India.app"; mkdir -p "$HOME/Applications"
osacompile -o "$APP" -e "do shell script \"curl -s -o /dev/null http://localhost:5006/api/state || launchctl kickstart gui/\$(id -u)/$PFX.dashboard; sleep 1\"" -e 'open location "http://localhost:5006"'
echo "Installed. Engine runs Mon-Fri 09:10 IST. Dashboard: http://localhost:5006  App: $APP"
