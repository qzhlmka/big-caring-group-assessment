"""SQLite storage.

Each PDF row is an *approval event*, not a product: the same registration
number can appear twice in one issue (e.g. COS + renewal) and again in later
issues. So the natural key is (dca_no, row_no), never reg_no alone.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
import json
from typing import List, Optional, Set

from .parser import ParseResult

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    dca_no        INTEGER PRIMARY KEY,
    label         TEXT NOT NULL,
    url           TEXT NOT NULL,
    meeting_date  TEXT,
    sha256        TEXT,
    pdf_path      TEXT,
    row_count     INTEGER,
    status        TEXT NOT NULL CHECK (status IN ('ok', 'failed')),
    error         TEXT,
    processed_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS approvals (
    id                 INTEGER PRIMARY KEY,
    dca_no             INTEGER NOT NULL REFERENCES documents(dca_no),
    row_no             INTEGER NOT NULL,
    reg_no             TEXT NOT NULL,
    product_name       TEXT NOT NULL,
    holder             TEXT NOT NULL,
    manufacturer       TEXT NOT NULL,
    status             TEXT NOT NULL,
    status_raw         TEXT NOT NULL,
    category           TEXT NOT NULL,
    category_raw       TEXT NOT NULL,
    register_date      TEXT,
    expiry_date        TEXT,
    register_date_raw  TEXT NOT NULL,
    expiry_date_raw    TEXT NOT NULL,
    ref_no             TEXT,
    page               INTEGER NOT NULL,
    UNIQUE (dca_no, row_no)
);
CREATE INDEX IF NOT EXISTS idx_approvals_reg_no ON approvals(reg_no);

CREATE TABLE IF NOT EXISTS runs (
    id            INTEGER PRIMARY KEY,
    started_at    TEXT NOT NULL,
    finished_at   TEXT,
    links_found   INTEGER,
    new_docs      INTEGER,
    rows_inserted INTEGER,
    failures      INTEGER,
    note          TEXT
);

-- Everything the monitor logged during a run, including warnings from the
-- parser and full tracebacks, so problems can be inspected after the fact.
CREATE TABLE IF NOT EXISTS run_logs (
    id         INTEGER PRIMARY KEY,
    run_id     INTEGER NOT NULL REFERENCES runs(id),
    ts         TEXT NOT NULL,
    level      TEXT NOT NULL,
    logger     TEXT NOT NULL,
    message    TEXT NOT NULL,
    traceback  TEXT
);
CREATE INDEX IF NOT EXISTS idx_run_logs_run ON run_logs(run_id);

-- Latest known state per registration number, for convenience.
CREATE VIEW IF NOT EXISTS products_latest AS
SELECT a.* FROM approvals a
JOIN (SELECT reg_no, MAX(dca_no * 10000 + row_no) AS k FROM approvals GROUP BY reg_no) l
  ON a.reg_no = l.reg_no AND a.dca_no * 10000 + a.row_no = l.k;
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    _add_missing_columns(conn)
    # Older rows stored absolute paths, which break when the folder moves and
    # leak the local directory into a committed database. Keep "pdfs/<file>".
    with conn:
        conn.execute(
            """UPDATE documents SET pdf_path = 'pdfs/' || replace(pdf_path, rtrim(pdf_path, replace(pdf_path, '/', '')), '')
               WHERE pdf_path LIKE '/%'""")
    return conn


# Columns added after the first release; SQLite has no ADD COLUMN IF NOT EXISTS.
_LATER_COLUMNS = {
    "runs": [("error", "TEXT")],
    "documents": [("run_id", "INTEGER"),  # run that last stored or failed it
                  # Human review of each stored list: pending -> approved / rejected.
                  ("review_status", "TEXT"), ("review_flags", "TEXT"),
                  ("review_note", "TEXT"), ("reviewed_at", "TEXT")],
}


def _add_missing_columns(conn: sqlite3.Connection) -> None:
    for table, cols in _LATER_COLUMNS.items():
        have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        for name, decl in cols:
            if name not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
    # Lists stored before the review step existed were checked while the tool was
    # built; mark them approved so they stay visible.
    conn.execute("""UPDATE documents SET review_status = 'approved',
                      review_note = 'Collected before the review step was added.'
                    WHERE review_status IS NULL AND status = 'ok'""")
    conn.commit()


def done_dca_numbers(conn: sqlite3.Connection) -> Set[int]:
    return {r[0] for r in conn.execute("SELECT dca_no FROM documents WHERE status = 'ok'")}


def save_document(conn: sqlite3.Connection, *, dca_no: int, label: str, url: str,
                  sha256: str, pdf_path: str, result: ParseResult,
                  run_id: Optional[int] = None, flags: Optional[List[str]] = None) -> int:
    """Store a parsed list. It starts as pending review: see npra/review.py."""
    """Replace this document's rows atomically. Re-running is a no-op in effect."""
    with conn:
        conn.execute("DELETE FROM approvals WHERE dca_no = ?", (dca_no,))
        conn.execute(
            """INSERT INTO documents (dca_no, label, url, meeting_date, sha256, pdf_path,
                                      row_count, status, error, processed_at, run_id,
                                      review_status, review_flags, review_note, reviewed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'ok', NULL, ?, ?, 'pending', ?, NULL, NULL)
               ON CONFLICT(dca_no) DO UPDATE SET
                 label=excluded.label, url=excluded.url, meeting_date=excluded.meeting_date,
                 sha256=excluded.sha256, pdf_path=excluded.pdf_path,
                 row_count=excluded.row_count, status='ok', error=NULL,
                 processed_at=excluded.processed_at,
                 run_id=COALESCE(excluded.run_id, documents.run_id),
                 review_status='pending', review_flags=excluded.review_flags,
                 review_note=NULL, reviewed_at=NULL""",
            (dca_no, label, url, result.meeting_date, sha256, pdf_path, len(result.rows), now(),
             run_id, json.dumps(flags or [])),
        )
        conn.executemany(
            """INSERT INTO approvals (dca_no, row_no, reg_no, product_name, holder, manufacturer,
                 status, status_raw, category, category_raw, register_date, expiry_date,
                 register_date_raw, expiry_date_raw, ref_no, page)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            [(dca_no, r.row_no, r.reg_no, r.product_name, r.holder, r.manufacturer,
              r.status, r.status_raw, r.category, r.category_raw,
              r.register_date, r.expiry_date,
              r.register_date_raw, r.expiry_date_raw, r.ref_no, r.page)
             for r in result.rows],
        )
    return len(result.rows)


def set_review(conn: sqlite3.Connection, dca_no: int, decision: str, note: str) -> bool:
    """Record a person's decision on a pending list. False if it wasn't pending."""
    with conn:
        cur = conn.execute(
            """UPDATE documents SET review_status = ?, review_note = ?, reviewed_at = ?
               WHERE dca_no = ? AND review_status = 'pending'""",
            (decision, note or None, now(), dca_no))
    return cur.rowcount == 1


def mark_failed(conn: sqlite3.Connection, *, dca_no: int, label: str, url: str,
                error: str, sha256: Optional[str] = None, run_id: Optional[int] = None) -> None:
    """Record a failure without touching rows; a later run retries it."""
    with conn:
        conn.execute(
            """INSERT INTO documents (dca_no, label, url, sha256, status, error, processed_at, run_id)
               VALUES (?, ?, ?, ?, 'failed', ?, ?, ?)
               ON CONFLICT(dca_no) DO UPDATE SET status='failed', error=excluded.error,
                 sha256=COALESCE(excluded.sha256, documents.sha256),
                 processed_at=excluded.processed_at, run_id=excluded.run_id
               WHERE documents.status != 'ok'""",
            (dca_no, label, url, sha256, error, now(), run_id),
        )
