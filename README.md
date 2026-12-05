# AI/Automation Engineer assessment

Both parts of the take-home, served as one site with a tab for each.

| Tab | What it is | Project |
|---|---|---|
| **Part 1 · HealthLink** | "Book a Doctor Consultation": doctor list, booking form, my consultations. Angular 21 + FastAPI. Includes a doctor-side view (header switch). | [`healthlink/`](healthlink/) |
| **Part 2 · NPRA Monitor** | Playwright + PDF parsing of NPRA's monthly approvals into SQLite, run daily, with a dashboard for runs, documents, extracted rows and logs, and a button to run an extraction on demand. | [`npra-monitor/`](npra-monitor/) |
| **Notes** | Reflection, how the monitor is scheduled, and MyHealthAdvisor feedback. | [`SUBMISSION.md`](SUBMISSION.md) |

## Run it

Needs Python 3.9+ and Node.js 20.19+ / 22.12+ / 24+.

```bash
./run.sh
```

Then open **http://127.0.0.1:8080**. The first run creates a Python environment, builds
the HealthLink frontend and restores a snapshot of the NPRA database (12,214 rows,
DCA404 to DCA426), which takes a minute or two. After that it starts in seconds.

To fetch newer NPRA documents, use **Run extraction now** on the Part 2 tab, or from a terminal
(the first time, install Playwright's browser):

```bash
cd npra-monitor
../.venv/bin/python -m playwright install chromium
../.venv/bin/python -m npra run
```

## How it fits together

`portal/server.py` mounts the two projects side by side in one FastAPI process:

- `/healthlink/`: the Angular build, with HealthLink's API at `/healthlink/api`
- `/npra/`: the NPRA Monitor dashboard (read-only over `npra-monitor/data/npra.sqlite3`)
- `/`: the tab shell; each part loads in its own frame and keeps its state when you switch

Each project still runs on its own as described in its README. The projects were
developed as separate repositories and merged here with their history intact.
