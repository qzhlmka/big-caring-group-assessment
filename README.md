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
.venv/bin/python -m pytest -q
```

`run --force 426` reprocesses a specific document. `--min-dca` changes the cut-off.

### Scheduling

NPRA has no feed or webhook and publishes roughly monthly with no fixed date, so
the monitor polls daily. Because `run` is idempotent, a quiet day costs one page
load and changes nothing.

**GitHub Actions** ([`.github/workflows/monitor.yml`](.github/workflows/monitor.yml))
runs every day at 08:17 Malaysia time, or on demand from the Actions tab:

1. `npra run` checks the listing and stores only new documents.
2. `npra ci-report` writes a summary to the job page and tells later steps what changed.
3. If there is a new document: refresh `approvals.csv` and the snapshot, commit them
   with `npra.sqlite3`, and open an issue such as *"New NPRA approvals: DCA427 (512 rows)"*.
4. If the run failed (site down, page redesigned, parse check failed): open or update
   one "NPRA monitor failing" issue and mark the run red.

`data/npra.sqlite3` is committed so each run knows what is already stored. Quiet days
are not committed; they show in the Actions tab only.

**Locally**, the same thing with cron (08:00 daily):

```
0 8 * * * cd /path/to/npra-monitor && .venv/bin/python -m npra run >> data/monitor.log 2>&1
```

`run` exits non-zero if any document failed, so a scheduler can alert on it.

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
| `runs` | `id` | history of each monitor run |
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
