"""Render a one-page, screenshot-ready overview of the database (HTML + PNG)."""
from __future__ import annotations

import html
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

CSS = """
/* Same tokens as HealthLink and the NPRA dashboard, so the exported image matches the site. */
:root { --ink:#10233d; --ink2:#44566c; --muted:#64748b; --line:#e1e8f0; --line2:#c9d6e3;
        --canvas:#f4f8fb; --wash:#e9f3fa; --head:#f6f9fc; --card:#fff;
        --brand:#0a5cad; --brand-tint:#e6f0fa; --teal:#0f8a8f; --teal-tint:#e0f3f2;
        --ok:#16834a; --ok-tint:#e3f4ea; --warn:#8a5a00; --warn-tint:#fdf3dc;
        --display:'Plus Jakarta Sans', 'Segoe UI', system-ui, sans-serif;
        --body:'Inter', 'Segoe UI', system-ui, sans-serif;
        --mono: ui-monospace, SFMono-Regular, Menlo, monospace; }
* { box-sizing: border-box; }
body { margin:0; background:var(--canvas); color:var(--ink); font: 400 13px/1.5 var(--body); -webkit-font-smoothing: antialiased; }
.wrap { width: 1480px; margin: 0 auto; padding: 0 44px; }
code, .mono, td.mono { font-family: var(--mono); font-size: 12px; }
h1, h2, h3 { font-family: var(--display); margin: 0; color: var(--ink); }

.hero { background: linear-gradient(180deg, var(--wash), var(--canvas)); border-bottom: 1px solid var(--line); }
.hero .wrap { display:flex; gap:20px; align-items:center; padding-top: 34px; padding-bottom: 30px; }
.hero-icon { display:grid; place-items:center; width:60px; height:60px; flex:none; border-radius:50%; background:var(--card); color:var(--teal); border:1px solid #cfe5f2; }
.hero-text { flex:1; }
.eyebrow { margin:0 0 4px; font-size:13px; font-weight:600; color:var(--teal); }
h1 { font-size:30px; font-weight:700; letter-spacing:-.02em; line-height:1.15; }
.lede { margin:8px 0 0; color:var(--ink2); font-size:14px; }
.meta { text-align:right; color:var(--muted); font-size:12px; line-height:1.7; }
.meta b { color:var(--ink); font-weight:600; }
.page { padding-top: 26px; padding-bottom: 36px; }

.schema { display:grid; grid-template-columns: 1.1fr 2.2fr 1fr 1fr; gap:14px; margin-bottom: 30px; }
.tbl { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:14px 16px; }
.tbl h3 { margin:0 0 2px; font: 600 14px/1.3 var(--mono); display:flex; justify-content:space-between; }
.tbl h3 span { color:var(--brand); font: 700 14px var(--display); }
.tbl p { margin:0 0 10px; color:var(--muted); font-size:12px; }
.cols { display:flex; flex-wrap:wrap; gap:4px; }
.cols code { background:var(--canvas); border:1px solid var(--line); border-radius:5px; padding:1px 6px; font-size:11px; color:var(--ink2); }
.cols code.key { background:var(--brand-tint); border-color:#c9ddf3; color:var(--brand); font-weight:600; }

.row2 { display:grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.4fr); gap: 28px; align-items:start; margin-top: 32px; }
section h2 { font-size:17px; font-weight:700; margin:0 0 4px; }
section .note { margin:0 0 12px; color:var(--muted); font-size:12.5px; }
.tw { border:1px solid var(--line); border-radius:12px; overflow:hidden; background:var(--card); }
table { width:100%; border-collapse:collapse; }
th, td { padding:8px 12px; text-align:left; vertical-align:top; border-bottom:1px solid var(--line); }
th { font-size:11px; font-weight:600; letter-spacing:.04em; text-transform:uppercase; color:var(--muted); background:var(--head); white-space:nowrap; }
td.nw { white-space: nowrap; }
td.num { text-align:right; font-variant-numeric: tabular-nums; }
tbody tr:last-child td { border-bottom:0; }
tr.flag td { background: var(--warn-tint); }
td.why-col { width: 230px; color: var(--warn); font-size: 12px; font-weight: 500; }
td.dates { white-space: nowrap; font-variant-numeric: tabular-nums; }
td.dates small { display:block; color: var(--muted); }
.pill { display:inline-block; padding:1px 9px; border-radius:999px; font: 600 11px/18px var(--body); white-space:nowrap; background:var(--brand-tint); color:var(--brand); }
.pill.ok { background:var(--ok-tint); color:var(--ok); }
.bars { display:grid; gap:8px; padding:16px 18px; }
.bar { display:grid; grid-template-columns: 160px 1fr 60px; gap:12px; align-items:center; font-size:12.5px; color:var(--ink2); }
.bar i { display:block; height:9px; background:var(--brand); border-radius:5px; }
.bar span:last-child { text-align:right; font-variant-numeric: tabular-nums; color:var(--ink); font-weight:600; }
.stack { display:grid; gap:28px; }
footer { margin-top:30px; padding-top:14px; border-top:1px solid var(--line); color:var(--muted); font-size:11.5px; display:flex; justify-content:space-between; }
"""


def _e(v) -> str:
    return "" if v is None else html.escape(str(v))


def _table(headers: Sequence[str], rows: Iterable[Sequence], num_cols: Sequence[int] = (),
           mono_cols: Sequence[int] = (), nowrap_cols: Sequence[int] = (),
           flags: Optional[List[Optional[str]]] = None, raw_cols: Sequence[int] = ()) -> str:
    """flags: per-row note; rows with a note are highlighted and the note fills
    an extra last column. raw_cols hold pre-escaped HTML."""
    hs = list(headers) + (["Why it matters"] if flags else [])
    out = ['<div class="tw"><table><thead><tr>', *(f"<th>{_e(h)}</th>" for h in hs), "</tr></thead><tbody>"]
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
    out.append("</tbody></table></div>")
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

    docs = [(d[0], d[1], d[2], '<span class="pill ok">Stored</span>' if d[3] == "ok" else f'<span class="pill">{_e(d[3])}</span>', d[4])
            for d in q("""SELECT 'DCA' || dca_no, meeting_date, row_count, status, substr(sha256, 1, 12) || '…'
                          FROM documents ORDER BY dca_no""")]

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
    sample_rows = [(f"DCA{r[0]}", r[1], r[2], r[3], r[4], r[5], f'<span class="pill">{_e(r[6])}</span>', r[7],
                    f"{_e(r[8])}<small>to {_e(r[9])}</small>") for r in sample]

    status = q("SELECT status, COUNT(*) FROM approvals GROUP BY status ORDER BY 2 DESC")
    top = max(n for _, n in status)
    bars = "".join(
        f'<div class="bar"><span class="mono">{_e(s)}</span><i style="width:{n / top * 100:.1f}%"></i>'
        f'<span>{n:,}</span></div>' for s, n in status)

    runs = q("""SELECT id, replace(substr(started_at, 1, 19), 'T', ' '), note, links_found, new_docs,
                       rows_inserted, failures FROM runs ORDER BY id""")
    by = {"scheduled": "Scheduled", "manual": "Manual", "cli": "Command line"}
    run_notes = {1: "full backfill", 2: "re-run: nothing new", 3: "DCA426 removed, re-run"}
    runs = [(r[0], r[1], by.get(r[2], "–"), r[3], r[4], f"{r[5]:,}" if r[5] is not None else "–", r[6],
             run_notes.get(r[0], "")) for r in runs]

    generated = datetime.now().strftime("%d %b %Y, %H:%M")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>NPRA approvals database</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Plus+Jakarta+Sans:wght@600;700&display=swap" rel="stylesheet">
<style>{CSS}</style></head><body>
<section class="hero"><div class="wrap">
  <span class="hero-icon"><svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M22 12h-4l-3 9L9 3l-3 9H2"/></svg></span>
  <div class="hero-text">
    <p class="eyebrow">Part 2 · NPRA new product approvals</p>
    <h1>{n_rows:,} approvals from {n_docs} PBKD meetings</h1>
    <p class="lede">DCA{first} ({_e(d_first)}) to DCA{last} ({_e(d_last)}) · {n_reg:,} distinct registration numbers · {n_runs} monitor runs</p>
  </div>
  <div class="meta"><b class="mono">data/npra.sqlite3</b><br>{size_mb:.1f} MB · SQLite<br>Generated {generated}</div>
</div></section>
<div class="wrap page">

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
          sample_rows, num_cols=[1], mono_cols=[0, 2], nowrap_cols=[0, 2], raw_cols=[6, 8], flags=flags)}
</section>

<div class="row2">
  <section>
    <h2>documents</h2>
    <p class="note">Every issue since January 2025, with a content hash.</p>
    {_table(["dca", "meeting", "rows", "status", "sha256"], docs, num_cols=[2], mono_cols=[0, 4],
            nowrap_cols=[0, 1, 4], raw_cols=[3])}
  </section>
  <div class="stack">
    <section>
      <h2>runs</h2>
      <p class="note">Re-running is safe: run 2 found nothing new; run 3 picked up only the removed document. Later runs show how they were started.</p>
      {_table(["#", "started (UTC)", "by", "links", "new docs", "rows", "failures", "note"], runs,
              num_cols=[0, 3, 4, 5, 6], mono_cols=[1], nowrap_cols=[1, 2, 7])}
    </section>
    <section>
      <h2>approvals by status</h2>
      <p class="note">Normalised from the raw wording, which changed between issues.</p>
      <div class="tw"><div class="bars">{bars}</div></div>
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
            page = browser.new_page(viewport={"width": 1480, "height": 900}, device_scale_factor=2)
            page.goto(out_html.resolve().as_uri(), wait_until="networkidle")
            page.screenshot(path=str(out_png), full_page=True)
            browser.close()
