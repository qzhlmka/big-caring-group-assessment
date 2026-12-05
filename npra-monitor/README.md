# NPRA new-product monitor

Collects the monthly "Senarai Produk" PDFs from NPRA's
[new products approved page](https://www.npra.gov.my/index.php/en/informationen/new-products-indication/new-products-approved-quest3.html),
parses each product table, and stores the rows in SQLite. Safe to run repeatedly:
only documents not yet stored are processed.

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m playwright install chromium
```

## Usage

```bash
.venv/bin/python -m npra run        # backfill from DCA404, then only new documents
.venv/bin/python -m npra stats      # per-document counts, data-quality checks, run history
.venv/bin/python -m npra export     # data/approvals.csv
.venv/bin/python -m npra reparse    # re-apply the parser to stored PDFs, no network
.venv/bin/python -m npra snapshot   # data/db-overview.html + .png: one-page view of the DB
.venv/bin/python -m npra report     # summary of the latest run
.venv/bin/python -m pytest -q
```

`run --force 426` reprocesses a specific document. `--min-dca` changes the cut-off.

### Dashboard

```bash
.venv/bin/python -m npra web        # http://127.0.0.1:8050, opens in your browser
```

A local website over the database (FastAPI + one static page), written for
non-technical readers: it talks about monthly lists, products and checks rather than
documents, rows and runs. The technical detail (DCA numbers, file hashes, log lines,
tracebacks) is still there, under "Technical details" sections. The dashboard only
reads the database itself, so it can stay open while the scheduled job runs.

- **Overview:** a plain explanation of what the tool does, whether everything is up to
  date, totals, and the latest monthly list: how many new products, renewals, new
  license holders and new manufacturing sites it has, plus its newly approved products.
- **Products:** search every approval by product name, company or registration number,
  and filter by list, type of approval and category. Click a product for its details
  and the text exactly as written in the PDF.
- **Monthly lists:** one per NPRA meeting ("November 2026 list", with the DCA number as
  a small reference), each with a breakdown, its products, and links to the original PDF.
- **Checks:** every time the tool looked for new lists, in plain words ("Added 1 list ·
  532 products", "No new lists"), with the technical log one click away.
- **Issues:** problems explained in one sentence each, with the technical message and
  the background job's output (`data/monitor.log`) under "Technical details".

**Checking on demand.** *Check for new lists now* (Overview) checks NPRA immediately,
and *Download again* (on a monthly list) downloads and re-reads that one PDF, e.g.
after a parser fix. Either starts `npra run` as a separate process, the same command
the daily job uses, and opens that check's page, which updates live until it finishes.
Guards:

- one check at a time, including the automatic daily one (`409`);
- the request must carry `X-Requested-With: npra-dashboard`, so another website open
  in the browser can't trigger it (`403`);
- if Playwright's Chromium isn't installed, it says so instead of starting a check that
  would crash (`503`).

Every check records how it was started (automatic, manual or command line).

Each run's log lines are saved in the `run_logs` table. A crash closes the run with
its error and full traceback, so it shows on the dashboard instead of only in a
terminal. Runs from before this was added kept counts only.

### Human review of new lists

Every list a check collects starts as **Needs review**. Until a person approves it,
its products stay out of product search and the CSV export, though they're visible on
the list's own page so it can be checked. The review screen shows:

- **Warning signs**, worked out in [`npra/review.py`](npra/review.py): a product count
  far outside the usual range, approval types or categories it hasn't seen before,
  dates it couldn't read, problems noted while reading the tables, or a missing
  meeting date. If there are none, it says so.
- **A sample to check against the PDF:** anything unusual first, then the first,
  middle and last products, each with a link to its page in the stored PDF.
- **Approve or Reject.** Rejecting requires a note saying what didn't match, and a
  rejected list stays out until it is downloaded again and re-reviewed.

*Download again* and `npra reparse` both send a list back to review, because new
parsing output has to be checked again. Lists collected before this step existed
were marked approved, since they were checked while the tool was built. The daily
job's notification now says a new list is waiting for review.

### Scheduling

NPRA has no feed or webhook and publishes roughly monthly with no fixed date, so
the monitor polls daily. Because `run` is idempotent, a quiet day costs one page
load and changes nothing.

It runs locally, on a Mac or a Windows PC, using the computer's own scheduler.

**macOS** (launchd):

```bash
scripts/schedule.sh install     # daily at 12:00 noon (NPRA_HOUR / NPRA_MINUTE to change)
scripts/schedule.sh run-now     # trigger it immediately
scripts/schedule.sh status      # loaded? last exit code?
scripts/schedule.sh uninstall
```

**Windows** (Task Scheduler), from PowerShell in this folder:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\schedule.ps1 install     # daily at 12:00 noon
powershell -ExecutionPolicy Bypass -File scripts\schedule.ps1 run-now     # trigger it immediately
powershell -ExecutionPolicy Bypass -File scripts\schedule.ps1 status      # installed? last result? next run?
powershell -ExecutionPolicy Bypass -File scripts\schedule.ps1 uninstall
```

On Windows the virtualenv's Python is `.venv\Scripts\python.exe` rather than
`.venv/bin/python` (create it with `py -m venv .venv`). The task runs as you while
you're signed in, and "start when available" is on, so a time missed while the PC was
asleep or off runs once when it's next on.

Both run scripts look for Python in this folder's `.venv`, then in the combined site's
`../.venv`; set `NPRA_PYTHON` before `install` to use another one (it is written into
the job, which doesn't see your shell's variables). The dashboard shows the next
automatic check whichever scheduler set it up.

Each run calls [`scripts/run-monitor.sh`](scripts/run-monitor.sh) on macOS or
[`scripts/run-monitor.ps1`](scripts/run-monitor.ps1) on Windows, which:

1. runs `npra run` (checks the listing, stores only new documents);
2. reads the result with `npra report`;
3. if a new document was stored: refreshes `data/approvals.csv` and the snapshot, and
   shows a desktop notification such as *"New NPRA approvals: DCA427: 512 rows stored"*;
4. if the run failed (site down, page redesigned, a parse check failed): shows a
   *"NPRA monitor failed"* notification. The failed document is retried next run.

Everything is appended to `data/monitor.log` (UTF-8 on both systems). launchd is used
rather than cron because a run missed while the Mac was asleep happens once on wake.

## Limitations

- **Runs only while that computer is on.** A missed time is caught up on wake (Mac) or
  when the PC is next on (Windows), and alerts are desktop notifications on that
  machine only. With hosting resources, the same `npra run` could be moved to
  the cloud unchanged: a scheduled job (e.g. GitHub Actions, a cloud scheduler with a
  container, or cron on a small VM) with the database on persistent storage or a
  managed database, and alerts by email/Slack. A GitHub Actions version was built and
  tested end to end (see commits `69836f6`–`6b03dcd`), then disabled in favour of
  running locally.
- **Polling, not push.** NPRA offers no feed or webhook, so new documents are found
  within a day of publication, not instantly.
- **Tied to the page structure.** Discovery relies on PDF links whose text contains
  `DCA<number>`. A redesign breaks discovery, but the run fails loudly rather than
  reporting "nothing new".
- **Known table layout.** Parsing maps columns by their Malay headers and validates
  row numbering. A new layout fails validation and is not stored, rather than being
  stored wrong; it would need a parser update.
- **Categories are matched against an observed list.** A new category is stored as
  published and flagged by `npra stats`, so the canonical list needs occasional review.

## Result of the first backfill (5 Dec 2026)

23 documents, DCA404 (16 Jan 2025) to DCA426 (5 Nov 2026), 12,214 approval rows,
11,863 distinct registration numbers, 0 failures. A second run processed nothing;
removing DCA426 and re-running processed only DCA426 and restored the same totals.

## Design

**Discovery.** Playwright loads the page and reads every PDF link. The DCA number
comes from the link text (`DCA426`), not the URL: folders and file names on the
site are inconsistent (`/1047/` vs `/1153/`, `PBKD416-` vs `PBKD-426-`). If no
DCA links are found at all, the run fails loudly instead of reporting "nothing new".

**Storage.** Three tables plus a view:

| table | key | purpose |
|---|---|---|
| `documents` | `dca_no` | one row per PDF: URL, meeting date, SHA-256, status (`ok`/`failed`) |
| `approvals` | `UNIQUE(dca_no, row_no)` | one row per line in a PDF table |
| `runs` | `id` | history of each monitor run, with the error if it crashed |
| `run_logs` | `id` | every log line from a run, with tracebacks |
| `products_latest` (view) | `reg_no` | most recent approval per registration number |

**Why registration number is not the key.** Each table row is an approval
*event*. The same `MAL...` number can appear twice in one issue (e.g. DCA426:
`MAL10012473AZ` as both "COS - Approved" and "Renewal") and again in later issues
(Brintellix: renewal in DCA404, change of holder in DCA426). A unique constraint on
`reg_no` would silently drop real records.

**Idempotency.** A document is skipped once its `documents.status` is `ok`.
Each document is written in one transaction (delete its rows, insert all rows),
so re-processing replaces, never duplicates. A failed document is recorded as
`failed` and retried on the next run; a failure never overwrites an `ok` document.

**Validation before commit.** Row numbers must run 1..N with no gaps or
duplicates, and every registration number must match `MAL\d{8}[A-Z]*`.
Otherwise nothing from that PDF is stored.

## Parsing quirks found in the real data

Found by running the full backfill and inspecting distinct values, not visible
in the first three samples checked:

- **Column drift.** DCA404 has an extra "No. Rujukan" column. Columns are mapped
  by header text, not position.
- **Mid-word line breaks.** Narrow columns split words: `BIOSIMILAR` appeared in 7
  spellings (`BIOS IMILAR`, `BIOSIMILA R`, ...). Categories are matched on a
  whitespace-free key against a canonical list; the original text is kept in
  `category_raw`. `stats` reports any category not on the list.
- **Excel serial dates.** DCA418 row 21 has `45784` / `47610` instead of dates
  (spreadsheet leakage). Converted from the Excel epoch to 2025-05-07 / 2030-05-07,
  consistent with a 5-year registration.
- **Mixed date formats.** `31-01-2025` and `30/9/2023` both occur.
- **Status wording drift.** `RE-REGISTRATION (RENEWAL)` became
  `RENEWAL (RE-REGISTRATION)`; DCA418 has `PRODUCT APPROVED`. Mapped to
  `RENEWAL`, `NEW_PRODUCT`, `CHANGE_OF_HOLDER`, `CHANGE_OF_SITE`; raw text kept in
  `status_raw`.
- **PDF glyph artefacts.** `(cid:9)` stripped from cells.

Registration periods are 5 years for 12,170 rows; 44 are 1–2 years. Those were
checked against the raw cell text and are as published, not parse errors.
