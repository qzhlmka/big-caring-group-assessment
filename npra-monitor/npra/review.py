"""Human review of newly collected lists.

Every list a check stores starts as "pending": it isn't exported or shown in
product search until a person has compared a sample of its products with the
PDF and approved it. This module works out the warning signs that tell the
reviewer where to look; anything unusual is a reason to look harder, never a
reason to skip the review.
"""
from __future__ import annotations

import sqlite3
from statistics import median
from typing import List

from .normalize import CATEGORIES
from .parser import ParseResult


def warning_signs(conn: sqlite3.Connection, dca_no: int, result: ParseResult) -> List[str]:
    """Plain-language reasons this list deserves a closer look."""
    signs: List[str] = []
    n = len(result.rows)

    sizes = [r[0] for r in conn.execute(
        "SELECT row_count FROM documents WHERE review_status = 'approved' AND dca_no != ? AND row_count > 0",
        (dca_no,))]
    if len(sizes) >= 3:
        mid = median(sizes)
        if n < 0.6 * mid or n > 1.6 * mid:
            signs.append(f"It has {n:,} products; lists usually have {min(sizes):,}–{max(sizes):,}. "
                         "Check that no pages were skipped or read twice.")

    unknown_type = sum(1 for r in result.rows if r.status == "UNKNOWN")
    if unknown_type:
        examples = sorted({r.status_raw for r in result.rows if r.status == "UNKNOWN"})[:3]
        signs.append(f"{unknown_type} product(s) have an approval type the tool doesn't recognise "
                     f"({', '.join(repr(e) for e in examples)}). They show as \"Other\".")

    new_cats = sorted({r.category for r in result.rows if r.category not in CATEGORIES})
    if new_cats:
        signs.append(f"{len(new_cats)} category name(s) haven't been seen before "
                     f"({', '.join(repr(c) for c in new_cats[:3])}). This may be a new category or a misread.")

    bad_dates = sum(1 for r in result.rows if not r.register_date or not r.expiry_date)
    if bad_dates:
        signs.append(f"{bad_dates} product(s) have a date that couldn't be read.")

    if result.warnings:
        signs.append(f"The reader noted {len(result.warnings)} problem(s) in the PDF's tables "
                     "(see this list's check log).")

    if not result.meeting_date:
        signs.append("The meeting date couldn't be found at the top of the PDF.")
    return signs


def review_sample(conn: sqlite3.Connection, dca_no: int, size: int = 6) -> List[dict]:
    """Products to compare with the PDF: anything odd first, then the first,
    middle and last rows (where page breaks and table edges cause most errors)."""
    conn.row_factory = sqlite3.Row
    cols = "row_no, reg_no, product_name, holder, status, status_raw, category, register_date, expiry_date, page"
    odd = [dict(r) for r in conn.execute(
        f"""SELECT {cols} FROM approvals WHERE dca_no = ? AND
              (status = 'UNKNOWN' OR register_date IS NULL OR expiry_date IS NULL
               OR category NOT IN ({','.join('?' * len(CATEGORIES))}))
            ORDER BY row_no LIMIT 3""", (dca_no, *CATEGORIES))]
    total = conn.execute("SELECT MAX(row_no) FROM approvals WHERE dca_no = ?", (dca_no,)).fetchone()[0] or 0
    picks = [1, max(1, total // 3), max(1, total // 2), max(1, 2 * total // 3), total]
    seen = {r["row_no"] for r in odd}
    rows = list(odd)
    for row_no in picks:
        if len(rows) >= size or row_no in seen:
            continue
        r = conn.execute(f"SELECT {cols} FROM approvals WHERE dca_no = ? AND row_no = ?", (dca_no, row_no)).fetchone()
        if r:
            rows.append(dict(r))
            seen.add(row_no)
    for r in rows:
        r["why"] = ("Unusual: please check" if r["row_no"] in {o["row_no"] for o in odd}
                    else "First product" if r["row_no"] == 1
                    else "Last product" if r["row_no"] == total else "Spot check")
    return rows
