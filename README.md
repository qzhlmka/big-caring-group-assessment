# AI/Automation Engineer assessment

[![CI](https://github.com/qzhlmka/big-caring-group-assessment/actions/workflows/ci.yml/badge.svg)](https://github.com/qzhlmka/big-caring-group-assessment/actions/workflows/ci.yml)

Both parts of the take-home, served as one site with a tab for each.

| Tab | What it is | Project |
|---|---|---|
| **Part 1 · HealthLink** | "Book a Doctor Consultation": doctor list, booking form, my consultations. Angular 21 + FastAPI. Includes a doctor-side view (header switch), and red-flag triage that holds emergency-sounding bookings for a clinician to review. | [`healthlink/`](healthlink/) |
| **Part 2 · NPRA Monitor** | Playwright + PDF parsing of NPRA's monthly approvals into SQLite, run daily, with a plain-language dashboard of products, monthly lists, checks and issues, a button to check for new lists on demand, and a human review step before each new list is used. | [`npra-monitor/`](npra-monitor/) |
| **Notes** | Short submission answers in [`SUBMISSION.md`](SUBMISSION.md); the full write-up (how each part works, human review, AI features, scheduling, tests) in the site's Notes tab. | [`NOTES.md`](NOTES.md) |

## Run it

Needs Python 3.9+ (3.10+ for the AI features) and Node.js 20.19+ / 22.12+ / 24+.
The scripts use the newest Python from 3.13 down to 3.10 they can find, and fall back to
3.9 only if there is none, with a note that the AI features are off. To fix that later,
install a newer Python (on macOS, `brew install python@3.12`), delete `.venv` and run the
script again.

On macOS or Linux:

```bash
./run.sh
```

On Windows, in Command Prompt or PowerShell, from the repo folder:

```bat
run
```

(`run.cmd` starts `run.ps1`; you can also use `powershell -ExecutionPolicy Bypass -File run.ps1`. Add `-Port 9000` for another port.)

Then open **http://127.0.0.1:8080**. For HealthLink's AI features, copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY`, or paste a key in the site's **AI settings**. The first run creates a Python environment, builds
the HealthLink frontend and restores a snapshot of the NPRA database (12,214 rows,
DCA404 to DCA426), which takes a minute or two. After that it starts in seconds.

To fetch newer NPRA lists, use **Check for new lists now** on the Part 2 tab, or from a terminal
(the first time, install Playwright's browser):

```bash
cd npra-monitor
../.venv/bin/python -m playwright install chromium   # Windows: ..\.venv\Scripts\python ...
../.venv/bin/python -m npra run
```

To run the check automatically every day, use the scheduler for your system: on macOS,
`npra-monitor/scripts/schedule.sh install` (launchd); on Windows,
`powershell -ExecutionPolicy Bypass -File npra-monitor\scripts\schedule.ps1 install`
(Task Scheduler). See [`npra-monitor/README.md`](npra-monitor/README.md#scheduling).

## How it fits together

`portal/server.py` mounts the two projects side by side in one FastAPI process:

- `/healthlink/`: the Angular build, with HealthLink's API at `/healthlink/api`
- `/npra/`: the NPRA Monitor dashboard over `npra-monitor/data/npra.sqlite3`
- `/`: the tab shell; each part loads in its own frame and keeps its state when you switch

Each project still runs on its own as described in its README. The projects were
developed as separate repositories and merged here with their history intact.

## Tests and CI

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every push to `main`, on
pull requests, and on demand from the Actions tab, on a clean machine:

| Job | What it runs |
|---|---|
| Python tests (3.9) and (3.12) | NPRA monitor tests (41) and HealthLink API tests (86). 3.9 is the oldest version supported; it runs on `ubuntu-22.04` because `ubuntu-latest` no longer provides it. |
| HealthLink frontend | Unit tests, then the production build with `--base-href /healthlink/`, as the combined site serves it. |

The tests never call NPRA: extraction is exercised with a fake process, and the checks
against real PDFs are skipped when the PDFs aren't present (they aren't committed).

Run the same suites locally after `./run.sh` has set up the environment:

```bash
(cd npra-monitor && ../.venv/bin/python -m pytest -q)
```

```bash
(cd healthlink/backend && ../../.venv/bin/python -m pytest -q)
```

```bash
(cd healthlink/frontend && npx ng test --watch=false)
```
