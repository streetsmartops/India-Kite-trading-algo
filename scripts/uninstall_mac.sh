#!/bin/zsh
PFX=com.kitesmaalgo.india
for j in engine dashboard; do
  launchctl bootout "gui/$(id -u)/$PFX.$j" 2>/dev/null || true
  rm -f "$HOME/Library/LaunchAgents/$PFX.$j.plist"
done
rm -rf "$HOME/Applications/Kite SMA Algo India.app"
echo "Removed India scheduler, dashboard service and app (data/ kept)."
