#!/bin/bash
# Install, remove or inspect the daily launchd job for this Mac user.
#
#   scripts/schedule.sh install     # run daily at 12:00 (noon) (also catches up after sleep)
#   scripts/schedule.sh run-now     # trigger the job immediately
#   scripts/schedule.sh status      # is it loaded? last exit code?
#   scripts/schedule.sh uninstall   # remove it
#
# Set NPRA_PYTHON before "install" to use a Python other than .venv or ../.venv;
# it is written into the job, since launchd doesn't see your shell's variables.
# The Windows equivalent is scripts/schedule.ps1 (Task Scheduler).
#
# launchd rather than cron: on macOS, a job whose time passed while the Mac
# was asleep runs once on wake. (Nothing runs while the Mac is shut down.)
set -euo pipefail

LABEL="local.npra-monitor"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
DOMAIN="gui/$(id -u)"
HOUR="${NPRA_HOUR:-12}"
MINUTE="${NPRA_MINUTE:-0}"

case "${1:-}" in
  install)
    chmod +x "$REPO/scripts/run-monitor.sh"
    mkdir -p "$HOME/Library/LaunchAgents"
    cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>$REPO/scripts/run-monitor.sh</string></array>
  <key>WorkingDirectory</key><string>$REPO</string>
  <key>StartCalendarInterval</key>
  <dict><key>Hour</key><integer>$HOUR</integer><key>Minute</key><integer>$MINUTE</integer></dict>
${NPRA_PYTHON:+  <key>EnvironmentVariables</key>
  <dict><key>NPRA_PYTHON</key><string>$NPRA_PYTHON</string></dict>
}  <key>StandardErrorPath</key><string>$REPO/data/launchd.err</string>
  <key>ProcessType</key><string>Background</string>
</dict>
</plist>
EOF
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    launchctl bootstrap "$DOMAIN" "$PLIST"
    printf 'Installed %s: daily at %02d:%02d.\nLog: %s/data/monitor.log\n' "$LABEL" "$HOUR" "$MINUTE" "$REPO"
    ;;
  run-now)
    launchctl kickstart "$DOMAIN/$LABEL"
    echo "Started. Follow with: tail -f $REPO/data/monitor.log"
    ;;
  status)
    if launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; then
      launchctl print "$DOMAIN/$LABEL" | grep -E "state =|last exit code|runs =" | sed 's/^[[:space:]]*/  /'
    else
      echo "Not installed."
    fi
    ;;
  uninstall)
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    rm -f "$PLIST"
    echo "Removed $LABEL."
    ;;
  *)
    echo "usage: $0 install | run-now | status | uninstall" >&2
    exit 2
    ;;
esac
