"""Render a one-page, screenshot-ready overview of the database (HTML + PNG)."""
from __future__ import annotations

import html
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

CSS = """
:root { --ink:#16242a; --ink2:#43545b; --muted:#6b7b81; --line:#dde3e4; --paper:#fbfaf7;
        --card:#fff; --accent:#0f6e5c; --accent-tint:#e4f1ed; --warn:#8a5a00; --warn-tint:#fbf0d9; }
* { box-sizing: border-box; }
body { margin:0; background:var(--paper); color:var(--ink);
       font: 400 13px/1.45 'IBM Plex Sans', 'Segoe UI', system-ui, sans-serif; }
.page { width: 1480px; margin: 0 auto; padding: 40px 44px 48px; }
td.nw, th { white-space: nowrap; }
td.why-col { width: 220px; color: var(--warn); font-size: 12px; font-weight: 500; }
td.dates { white-space: nowrap; font-variant-numeric: tabular-nums; }
td.dates small { display:block; color: var(--muted); }
code, .mono, td.mono { font-family: 'IBM Plex Mono', ui-monospace, Menlo, monospace; font-size: 12px; }
header { display:grid; grid-template-columns: 1fr auto; gap: 24px; align-items:end;
         padding-bottom: 20px; border-bottom: 2px solid var(--ink); }
.kicker { margin:0 0 6px; font-size:12px; letter-spacing:.08em; text-transform:uppercase; color:var(--accent); font-weight:600; }
h1 { margin:0; font: 600 30px/1.1 'IBM Plex Sans', sans-serif; letter-spacing:-.01em; }
.sub { margin:8px 0 0; color:var(--ink2); }
.meta { text-align:right; color:var(--muted); font-size:12px; line-height:1.6; }
.meta b { color:var(--ink); font-weight:600; }

.schema { display:grid; grid-template-columns: 1.1fr 2.2fr 1fr 1fr; gap:14px; margin:24px 0 28px; }
.tbl { background:var(--card); border:1px solid var(--line); border-radius:8px; padding:12px 14px; }
.tbl h3 { margin:0 0 2px; font: 600 14px/1.3 'IBM Plex Mono', monospace; display:flex; justify-content:space-between; }
.tbl h3 span { color:var(--accent); font-weight:500; }
.tbl p { margin:0 0 8px; color:var(--muted); font-size:12px; }
.cols { display:flex; flex-wrap:wrap; gap:4px; }
.cols code { background:#f2f4f3; border-radius:4px; padding:1px 6px; font-size:11px; color:var(--ink2); }
.cols code.key { background:var(--accent-tint); color:var(--accent); font-weight:600; }

.row2 { display:grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.4fr); gap: 28px; align-items:start; margin-top: 32px; }
section h2 { margin:0 0 4px; font: 600 16px/1.3 'IBM Plex Sans', sans-serif; }
section .note { margin:0 0 10px; color:var(--muted); font-size:12px; }
table { width:100%; border-collapse:collapse; background:var(--card); border:1px solid var(--line); }
th, td { padding:6px 10px; text-align:left; vertical-align:top; border-bottom:1px solid var(--line); }
th { font-size:11px; font-weight:600; letter-spacing:.04em; text-transform:uppercase; color:var(--muted);
     background:#f6f7f5; white-space:nowrap; }
td.num { text-align:right; font-variant-numeric: tabular-nums; }
tr:last-child td { border-bottom:0; }
tr.flag td { background: var(--warn-tint); }
.tag { display:inline-block; padding:0 6px; border-radius:4px; font-size:11px; font-weight:600;
       background:var(--accent-tint); color:var(--accent); white-space:nowrap; }
.why { display:block; margin-top:2px; font-size:11px; color:var(--warn); font-weight:500; }
.bars { display:grid; gap:6px; margin-top:14px; }
.bar { display:grid; grid-template-columns: 150px 1fr 56px; gap:10px; align-items:center; font-size:12px; }
.bar i { display:block; height:10px; background:var(--accent); border-radius:2px; }
.bar span:last-child { text-align:right; font-variant-numeric: tabular-nums; }
.stack { display:grid; gap:28px; }
footer { margin-top:28px; padding-top:12px; border-top:1px solid var(--line); color:var(--muted); font-size:11px;
         display:flex; justify-content:space-between; }
"""


def _e(v) -> str:
    return "" if v is None else html.escape(str(v))


def _table(headers: Sequence[str], rows: Iterable[Sequence], num_cols: Sequence[int] = (),
           mono_cols: Sequence[int] = (), nowrap_cols: Sequence[int] = (),
           flags: Optional[List[Optional[str]]] = None, raw_cols: Sequence[int] = ()) -> str:
    """flags: per-row note; rows with a note are highlighted and the note fills
    an extra last column. raw_cols hold pre-escaped HTML."""
    hs = list(headers) + (["Why it matters"] if flags else [])
    out = ["<table><thead><tr>", *(f"<th>{_e(h)}</th>" for h in hs), "</tr></thead><tbody>"]
    for i, r in enumerate(rows):
        why = flags[i] if flags else None
        out.append('<tr class="flag">' if why else "<tr>")
        for j, v in enumerate(r):
            cls = " ".join(c for c, cols in (("num", num_cols), ("mono", mono_cols), ("nw", nowrap_cols),
                                               ("dates", raw_cols)) if j in cols)
            out.append(f'<td class="{cls}">{v if j in raw_cols else _e(v)}</td>')
        if flags:
            out.append(f'<td class="why-col">{_e(why or "")}</td>')
        out.append("</tr>")
    out.append("</tbody></table>")
    return "".join(out)


def _cols(conn: sqlite3.Connection, table: str, keys: Sequence[str]) -> str:
    names = [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
    return "".join(f'<code class="{"key" if n in keys else ""}">{_e(n)}</code>' for n in names)


def build_html(db_path: Path) -> str:
    conn = sqlite3.connect(db_path)
    q = lambda sql, *a: conn.execute(sql, a).fetchall()  # noqa: E731
    n_docs = q("SELECT COUNT(*) FROM documents")[0][0]
    n_rows, n_reg = q("SELECT COUNT(*), COUNT(DISTINCT reg_no) FROM approvals")[0]
    n_runs = q("SELECT COUNT(*) FROM runs")[0][0]
    first, last = q("SELECT MIN(dca_no), MAX(dca_no) FROM documents")[0]
    d_first, d_last = q("SELECT MIN(meeting_date), MAX(meeting_date) FROM documents")[0]
    size_mb = db_path.stat().st_size / 1_048_576

    docs = q("""SELECT 'DCA' || dca_no, meeting_date, row_count, status, substr(sha256, 1, 12) || '…'
                FROM documents ORDER BY dca_no""")

    # Real rows that illustrate the design decisions, plus ordinary ones.
    picks = [
        (426, 1, None),
        (404, 485, None),
        (426, 35, "Same reg. no. twice in one issue (change of site)…"),
        (426, 352, "…and renewal. Both kept: key is (dca_no, row_no)."),
        (404, 362, "Brintellix in DCA404 (renewal)…"),
        (426, 1, None),
        (418, 21, "Source had Excel serials 45784 / 47610; converted."),
        (415, 2, None),
        (404, 37, "2-year registration: as published, not a parse error."),
    ]
    seen, sample, flags = set(), [], []
    for dca, row, why in picks:
        if (dca, row) in seen:
            continue
        seen.add((dca, row))
        r = q("""SELECT dca_no, row_no, reg_no, product_name, holder, manufacturer, status,
                        category, register_date, expiry_date
                 FROM approvals WHERE dca_no=? AND row_no=?""", dca, row)
        if r:
            sample.append(r[0])
            flags.append(why)
    # Mark the Brintellix pair across issues on the DCA426 row too.
    for i, r in enumerate(sample):
        if r[0] == 426 and r[1] == 1:
            flags[i] = "…and change of holder in DCA426. Same product, two events."
    # Keep related rows together: Brintellix 404 then 426.
    order = {(404, 362): 0, (426, 1): 1, (426, 35): 2, (426, 352): 3, (418, 21): 4,
             (404, 37): 5, (415, 2): 6, (404, 485): 7}
    pairs = sorted(zip(sample, flags), key=lambda p: order.get((p[0][0], p[0][1]), 99))
    sample, flags = [p[0] for p in pairs], [p[1] for p in pairs]
    sample_rows = [(f"DCA{r[0]}", r[1], r[2], r[3], r[4], r[5], r[6], r[7],
                    f"{_e(r[8])}<small>to {_e(r[9])}</small>") for r in sample]

    status = q("SELECT status, COUNT(*) FROM approvals GROUP BY status ORDER BY 2 DESC")
    top = max(n for _, n in status)
    bars = "".join(
        f'<div class="bar"><span class="mono">{_e(s)}</span><i style="width:{n / top * 100:.1f}%"></i>'
        f'<span>{n:,}</span></div>' for s, n in status)

    runs = q("""SELECT id, replace(substr(started_at, 1, 19), 'T', ' '), links_found, new_docs,
                       rows_inserted, failures FROM runs ORDER BY id""")
    run_notes = {1: "full backfill", 2: "re-run: nothing new", 3: "DCA426 removed, re-run"}
    runs = [(r[0], r[1], r[2], r[3], f"{r[4]:,}", r[5], run_notes.get(r[0], "")) for r in runs]

    generated = datetime.now().strftime("%d %b %Y, %H:%M")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>NPRA approvals database</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet">
<style>{CSS}</style></head><body><div class="page">
<header>
  <div>
    <p class="kicker">Part 2 · NPRA new product approvals</p>
    <h1>{n_rows:,} approvals from {n_docs} PBKD meetings</h1>
    <p class="sub">DCA{first} ({_e(d_first)}) to DCA{last} ({_e(d_last)}) · {n_reg:,} distinct registration numbers · {n_runs} monitor runs</p>
  </div>
  <div class="meta"><b class="mono">data/npra.sqlite3</b><br>{size_mb:.1f} MB · SQLite<br>Generated {generated}</div>
</header>

<div class="schema">
  <div class="tbl"><h3>documents <span>{n_docs}</span></h3><p>One row per PDF. Skip if status = ok.</p>
    <div class="cols">{_cols(conn, "documents", ["dca_no"])}</div></div>
  <div class="tbl"><h3>approvals <span>{n_rows:,}</span></h3><p>One row per line in a PDF table. UNIQUE (dca_no, row_no).</p>
    <div class="cols">{_cols(conn, "approvals", ["dca_no", "row_no"])}</div></div>
  <div class="tbl"><h3>runs <span>{n_runs}</span></h3><p>History of every monitor run.</p>
    <div class="cols">{_cols(conn, "runs", ["id"])}</div></div>
  <div class="tbl"><h3>products_latest <span>view</span></h3><p>Latest approval per reg. no.</p>
    <div class="cols"><code>approvals.*</code></div></div>
</div>

<section>
  <h2>approvals: sample rows</h2>
  <p class="note">Real rows from the database, all eight required fields. Highlighted rows show why the schema is shaped this way.</p>
  {_table(["dca", "row", "reg. no.", "product", "holder", "manufacturer", "status", "category", "registered"],
          sample_rows, num_cols=[1], mono_cols=[0, 2], nowrap_cols=[0, 2, 6], raw_cols=[8], flags=flags)}
</section>

<div class="row2">
  <section>
    <h2>documents</h2>
    <p class="note">Every issue since January 2025, with a content hash.</p>
    {_table(["dca", "meeting", "rows", "status", "sha256"], docs, num_cols=[2], mono_cols=[0, 4],
            nowrap_cols=[0, 1, 4])}
  </section>
  <div class="stack">
    <section>
      <h2>runs</h2>
      <p class="note">Re-running is safe: run 2 found nothing new; run 3 picked up only the removed document.</p>
      {_table(["#", "started (UTC)", "links", "new docs", "rows inserted", "failures", ""], runs,
              num_cols=[0, 2, 3, 4, 5], mono_cols=[1], nowrap_cols=[1, 6])}
    </section>
    <section>
      <h2>approvals by status</h2>
      <p class="note">Normalised from the raw wording, which changed between issues.</p>
      <div class="bars">{bars}</div>
    </section>
  </div>
</div>
<footer><span>Generated by <code>python -m npra snapshot</code> directly from the SQLite file.</span>
<span>Source: npra.gov.my · Senarai produk yang diluluskan dalam PBKD</span></footer>
</div></body></html>"""


def render(db_path: Path, out_html: Path, out_png: Optional[Path]) -> None:
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(build_html(db_path), encoding="utf-8")
    if out_png:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1360, "height": 900}, device_scale_factor=2)
            page.goto(out_html.resolve().as_uri(), wait_until="networkidle")
            page.screenshot(path=str(out_png), full_page=True)
            browser.close()
