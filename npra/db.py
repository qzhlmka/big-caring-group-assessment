"""SQLite storage.

Each PDF row is an *approval event*, not a product: the same registration
number can appear twice in one issue (e.g. COS + renewal) and again in later
issues. So the natural key is (dca_no, row_no), never reg_no alone.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Set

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
    # Older rows stored absolute paths, which break when the folder moves and
    # leak the local directory into a committed database. Keep "pdfs/<file>".
    with conn:
        conn.execute(
            """UPDATE documents SET pdf_path = 'pdfs/' || replace(pdf_path, rtrim(pdf_path, replace(pdf_path, '/', '')), '')
               WHERE pdf_path LIKE '/%'""")
    return conn


def done_dca_numbers(conn: sqlite3.Connection) -> Set[int]:
    return {r[0] for r in conn.execute("SELECT dca_no FROM documents WHERE status = 'ok'")}


def save_document(conn: sqlite3.Connection, *, dca_no: int, label: str, url: str,
                  sha256: str, pdf_path: str, result: ParseResult) -> int:
    """Replace this document's rows atomically. Re-running is a no-op in effect."""
    with conn:
        conn.execute("DELETE FROM approvals WHERE dca_no = ?", (dca_no,))
        conn.execute(
            """INSERT INTO documents (dca_no, label, url, meeting_date, sha256, pdf_path,
                                      row_count, status, error, processed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'ok', NULL, ?)
               ON CONFLICT(dca_no) DO UPDATE SET
                 label=excluded.label, url=excluded.url, meeting_date=excluded.meeting_date,
                 sha256=excluded.sha256, pdf_path=excluded.pdf_path,
                 row_count=excluded.row_count, status='ok', error=NULL,
                 processed_at=excluded.processed_at""",
            (dca_no, label, url, result.meeting_date, sha256, pdf_path, len(result.rows), now()),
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


def mark_failed(conn: sqlite3.Connection, *, dca_no: int, label: str, url: str,
                error: str, sha256: Optional[str] = None) -> None:
    """Record a failure without touching rows; a later run retries it."""
    with conn:
        conn.execute(
            """INSERT INTO documents (dca_no, label, url, sha256, status, error, processed_at)
               VALUES (?, ?, ?, ?, 'failed', ?, ?)
               ON CONFLICT(dca_no) DO UPDATE SET status='failed', error=excluded.error,
                 sha256=COALESCE(excluded.sha256, documents.sha256),
                 processed_at=excluded.processed_at
               WHERE documents.status != 'ok'""",
            (dca_no, label, url, sha256, error, now()),
        )
