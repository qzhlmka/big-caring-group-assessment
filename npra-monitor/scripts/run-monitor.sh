#!/bin/bash
# One scheduled check: run the monitor, refresh exports if something new was
# stored, and show a macOS notification for new data or failure.
# Called daily by launchd (see scripts/schedule.sh); safe to run by hand.
# The Windows equivalent is scripts/run-monitor.ps1.
set -u

cd "$(dirname "$0")/.." || exit 1
# Python: $NPRA_PYTHON if set, else this project's .venv, else the combined
# site's .venv one level up (the one ../run.sh creates).
PY="${NPRA_PYTHON:-}"
if [ -z "$PY" ]; then
  PY=".venv/bin/python"
  [ -x "$PY" ] || [ ! -x "../.venv/bin/python" ] || PY="../.venv/bin/python"
fi
LOG="data/monitor.log"
mkdir -p data

notify() {  # title, message
  /usr/bin/osascript -e "display notification \"$2\" with title \"$1\"" >/dev/null 2>&1 || true
}

{
  echo
  echo "===== $(date '+%Y-%m-%d %H:%M:%S %Z') ====="

  if [ ! -x "$PY" ]; then
    echo "Missing $PY. Create the virtualenv first (see README)."
    notify "NPRA monitor failed" "Python environment missing. See README setup."
    exit 1
  fi

  "$PY" -m npra run --trigger scheduled
  run_status=$?

  kv=$(mktemp)
  "$PY" -m npra report --kv "$kv"
  new_docs=$(sed -n 's/^new_docs=//p' "$kv")
  rows=$(sed -n 's/^rows=//p' "$kv")
  dca_list=$(sed -n 's/^dca_list=//p' "$kv")
  rm -f "$kv"

  if [ "${new_docs:-0}" != "0" ]; then
    "$PY" -m npra export
    "$PY" -m npra snapshot
    notify "New NPRA list to review" "$dca_list: $rows products waiting for review in the dashboard."
  fi

  if [ "$run_status" != "0" ]; then
    notify "NPRA monitor failed" "See data/monitor.log for details."
  fi
  exit "$run_status"
} >> "$LOG" 2>&1
