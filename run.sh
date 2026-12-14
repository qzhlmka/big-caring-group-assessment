#!/bin/bash
# Start the combined site: Part 1 (HealthLink) and Part 2 (NPRA Monitor) as tabs
# at http://127.0.0.1:8080. Safe to re-run; it only does what is missing.
#
#   ./run.sh              # set up if needed, then serve
#   PORT=9000 ./run.sh    # another port
set -euo pipefail
cd "$(dirname "$0")"
PORT="${PORT:-8080}"

step() { printf '\n\033[1m%s\033[0m\n' "$*"; }

# 1. Python environment (shared by both backends)
# Prefer a recent Python the packages have wheels for (3.14 may need a compiler);
# the AI features need 3.10+, so plain python3 is only the fallback.
if [ ! -x .venv/bin/python ]; then
  PY=""
  for v in 3.13 3.12 3.11 3.10; do
    for cand in "python$v" "/opt/homebrew/opt/python@$v/bin/python$v" "/usr/local/opt/python@$v/bin/python$v"; do
      if command -v "$cand" >/dev/null 2>&1; then PY="$cand"; break 2; fi
    done
  done
  if [ -z "$PY" ]; then
    if ! command -v python3 >/dev/null 2>&1 \
       || ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)'; then
      echo "Python 3.9 or newer is needed (3.10+ for the AI features): https://www.python.org/downloads/" >&2
      exit 1
    fi
    PY=python3
  fi
  step "Creating Python environment (.venv) with $PY ($("$PY" -c 'import platform; print(platform.python_version())'))"
  "$PY" -m venv .venv
fi
if ! .venv/bin/python -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
  printf '\n\033[33m%s\n%s\033[0m\n' \
    "Note: .venv uses Python $(.venv/bin/python -c 'import platform; print(platform.python_version())'), so HealthLink's AI features will be off (they need 3.10+)." \
    "To turn them on: install Python 3.12 (macOS: brew install python@3.12), then: rm -rf .venv && ./run.sh"
fi
if [ ! -f .venv/.installed ] || [ requirements.txt -nt .venv/.installed ] \
   || [ npra-monitor/requirements.txt -nt .venv/.installed ] \
   || [ healthlink/backend/requirements.txt -nt .venv/.installed ]; then
  step "Installing Python packages"
  .venv/bin/pip install -q --disable-pip-version-check -r requirements.txt
  touch .venv/.installed
fi

# 2. HealthLink frontend: build once, and again whenever its source changes
DIST=healthlink/frontend/dist/frontend/browser
if [ ! -f "$DIST/index.html" ] || [ -n "$(find healthlink/frontend/src -newer "$DIST/index.html" -print -quit)" ]; then
  if ! command -v npm >/dev/null; then
    echo "Node.js (npm) is needed to build the HealthLink frontend: https://nodejs.org" >&2
    exit 1
  fi
  step "Building HealthLink frontend"
  (cd healthlink/frontend && { [ -d node_modules ] || npm ci --no-audit --no-fund; } && npx ng build --base-href /healthlink/)
fi

# 3. NPRA data: start from the committed snapshot if there is no local database yet
DB=npra-monitor/data/npra.sqlite3
if [ ! -f "$DB" ]; then
  step "Restoring NPRA database snapshot (12,214 rows, DCA404-DCA426)"
  gunzip -c npra-monitor/data/seed/npra-seed.sqlite3.gz > "$DB"
  echo "To fetch anything newer from NPRA: cd npra-monitor && ../.venv/bin/python -m playwright install chromium && ../.venv/bin/python -m npra run"
fi

step "Serving on http://127.0.0.1:$PORT"
exec .venv/bin/python -m portal --port "$PORT"
