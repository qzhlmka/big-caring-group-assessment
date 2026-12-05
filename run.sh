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
if [ ! -x .venv/bin/python ]; then
  step "Creating Python environment (.venv)"
  python3 -m venv .venv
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
