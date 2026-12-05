"""Command line entry point: python -m npra {run,export,stats}."""
from __future__ import annotations

import argparse
import csv
import hashlib
import logging
import sys
from pathlib import Path

from . import db
from .config import DATA_DIR, DB_PATH, MIN_DCA_NO, PDF_DIR
from .parser import parse_pdf

log = logging.getLogger("npra")


def cmd_run(args: argparse.Namespace) -> int:
    from .runlog import RunLogHandler

    conn = db.connect(args.db)
    run_id = conn.execute("INSERT INTO runs (started_at, note) VALUES (?, ?)",
                          (db.now(), getattr(args, "trigger", None) or "cli")).lastrowid
    conn.commit()

    # Everything logged under "npra" during this run is also stored in run_logs.
    handler = RunLogHandler(args.db, run_id)
    logging.getLogger("npra").addHandler(handler)
    try:
        return _run(args, conn, run_id)
    except Exception as e:
        # Crashed before finishing (site unreachable, page redesigned, bug...):
        # keep the traceback and close the run record so it is visible later.
        log.exception("Run crashed: %s", e)
        with conn:
            conn.execute("UPDATE runs SET finished_at=?, error=? WHERE id=?",
                         (db.now(), f"{type(e).__name__}: {e}"[:500], run_id))
        return 2
    finally:
        logging.getLogger("npra").removeHandler(handler)
        handler.close()


def _run(args: argparse.Namespace, conn, run_id: int) -> int:
    from playwright.sync_api import sync_playwright
    from .scraper import discover, download

    force = set(args.force or [])
    new_docs = rows_inserted = failures = 0
    log.info("Run #%d started (documents from DCA%d)", run_id, args.min_dca)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context()
        page = context.new_page()
        links = discover(page, args.min_dca)
        log.info("Found %d documents >= DCA%d (latest DCA%d)",
                 len(links), args.min_dca, links[0].dca_no)

        done = db.done_dca_numbers(conn)
        todo = [l for l in links if l.dca_no not in done or l.dca_no in force]
        log.info("%d already stored, %d to process", len(links) - len(todo), len(todo))

        for link in sorted(todo, key=lambda l: l.dca_no):
            sha = None
            try:
                body = download(context.request, link)
                sha = hashlib.sha256(body).hexdigest()
                pdf_path = PDF_DIR / f"DCA{link.dca_no}.pdf"
                pdf_path.parent.mkdir(parents=True, exist_ok=True)
                pdf_path.write_bytes(body)

                result = parse_pdf(pdf_path)
                errors = result.validate()
                if errors:
                    raise ValueError("; ".join(errors))
                for w in result.warnings:
                    log.warning("DCA%s: %s", link.dca_no, w)
                from .review import warning_signs
                flags = warning_signs(conn, link.dca_no, result)
                n = db.save_document(conn, dca_no=link.dca_no, label=link.label,
                                     url=link.url, sha256=sha,
                                     pdf_path=str(pdf_path.relative_to(DATA_DIR)),
                                     result=result, run_id=run_id, flags=flags)
                for f in flags:
                    log.warning("DCA%s needs a closer look: %s", link.dca_no, f)
                new_docs += 1
                rows_inserted += n
                log.info("DCA%s (%s): %d rows stored", link.dca_no, result.meeting_date, n)
            except Exception as e:
                failures += 1
                # exc_info keeps the traceback in run_logs for the dashboard.
                log.error("DCA%s failed: %s", link.dca_no, e, exc_info=True)
                db.mark_failed(conn, dca_no=link.dca_no, label=link.label, url=link.url,
                               error=str(e)[:500], sha256=sha, run_id=run_id)
        browser.close()

    with conn:
        conn.execute(
            """UPDATE runs SET finished_at=?, links_found=?, new_docs=?, rows_inserted=?,
               failures=? WHERE id=?""",
            (db.now(), len(links), new_docs, rows_inserted, failures, run_id))
    log.info("Run complete: %d new documents, %d rows, %d failures",
             new_docs, rows_inserted, failures)
    return 1 if failures else 0


def cmd_reparse(args: argparse.Namespace) -> int:
    """Re-run the parser over stored PDFs (no network), e.g. after a parser fix."""
    conn = db.connect(args.db)
    docs = conn.execute("SELECT * FROM documents WHERE pdf_path IS NOT NULL "
                        "ORDER BY dca_no").fetchall()
    failures = 0
    for d in docs:
        path = DATA_DIR / d["pdf_path"]
        if not path.exists():
            failures += 1
            log.error("DCA%s: %s missing; run `npra run --force %s` to re-download",
                      d["dca_no"], path, d["dca_no"])
            continue
        result = parse_pdf(path)
        errors = result.validate()
        if errors:
            failures += 1
            log.error("DCA%s: %s (stored rows left unchanged)", d["dca_no"], "; ".join(errors))
            continue
        # A parser change means the output must be re-checked: back to pending review.
        from .review import warning_signs
        n = db.save_document(conn, dca_no=d["dca_no"], label=d["label"], url=d["url"],
                             sha256=d["sha256"], pdf_path=d["pdf_path"], result=result,
                             flags=warning_signs(conn, d["dca_no"], result))
        log.info("DCA%s: %d rows re-parsed", d["dca_no"], n)
    return 1 if failures else 0


def cmd_report(args: argparse.Namespace) -> int:
    """Summarise the latest run: markdown on stdout, and with --kv FILE the
    key=value pairs new_docs, rows, failures, finished, dca_list (used by
    scripts/run-monitor.sh to decide whether to notify)."""
    conn = db.connect(args.db)
    run = conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    if run is None:
        print("No runs recorded.")
        return 0
    new = conn.execute(
        """SELECT dca_no, meeting_date, row_count FROM documents
           WHERE status = 'ok' AND processed_at >= ? ORDER BY dca_no""", (run["started_at"],)).fetchall()
    failed = conn.execute(
        "SELECT dca_no, error FROM documents WHERE status = 'failed' ORDER BY dca_no").fetchall()

    lines = [f"**Run #{run['id']}** ({run['started_at']}): {run['links_found'] or 0} documents listed, "
             f"{run['new_docs'] or 0} new, {run['rows_inserted'] or 0:,} rows added, "
             f"{run['failures'] or 0} failed."]
    if run["error"]:
        lines.append(f"\nThe run crashed: {run['error']}. Full traceback: `npra web` → Runs.")
    elif run["finished_at"] is None:
        lines.append("\nThe run did not finish. See data/monitor.log.")
    if new:
        lines.append("\n| Document | Meeting date | Rows |\n|---|---|---|")
        lines += [f"| DCA{d['dca_no']} | {d['meeting_date']} | {d['row_count']:,} |" for d in new]
    if failed:
        lines.append("\n**Failed documents** (retried on the next run):")
        lines += [f"- DCA{f['dca_no']}: {f['error']}" for f in failed]
    print("\n".join(lines))

    if args.kv:
        with open(args.kv, "w", encoding="utf-8") as fh:
            fh.write(f"new_docs={len(new)}\n")
            fh.write(f"rows={sum(d['row_count'] for d in new)}\n")
            fh.write(f"failures={len(failed)}\n")
            fh.write(f"finished={'false' if run['finished_at'] is None or run['error'] else 'true'}\n")
            fh.write(f"dca_list={', '.join('DCA' + str(d['dca_no']) for d in new)}\n")
    return 0


def cmd_web(args: argparse.Namespace) -> int:
    import uvicorn
    from .web.app import create_app
    url = f"http://{args.host}:{args.port}"
    log.info("Dashboard on %s (Ctrl+C to stop)", url)
    if not args.no_browser:
        import threading
        import webbrowser
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    uvicorn.run(create_app(args.db), host=args.host, port=args.port, log_level="warning")
    return 0


def cmd_snapshot(args: argparse.Namespace) -> int:
    from .snapshot import render
    png = None if args.no_png else args.out.with_suffix(".png")
    render(args.db, args.out, png)
    log.info("Wrote %s%s", args.out, f" and {png}" if png else "")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    conn = db.connect(args.db)
    cur = conn.execute(
        """SELECT a.dca_no, d.meeting_date, a.row_no, a.reg_no, a.product_name, a.holder,
                  a.manufacturer, a.status, a.status_raw, a.category,
                  a.register_date, a.expiry_date
           FROM approvals a JOIN documents d USING (dca_no)
           WHERE d.review_status = 'approved'
           ORDER BY a.dca_no, a.row_no""")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([c[0] for c in cur.description])
        n = 0
        for row in cur:
            w.writerow(list(row))
            n += 1
    log.info("Wrote %d rows to %s", n, args.out)
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    conn = db.connect(args.db)
    print("Documents:")
    for r in conn.execute(
            """SELECT d.dca_no, d.meeting_date, d.status, d.row_count,
                      (SELECT COUNT(*) FROM approvals a WHERE a.dca_no = d.dca_no) AS stored,
                      d.error
               FROM documents d ORDER BY d.dca_no"""):
        print(f"  DCA{r['dca_no']}  {r['meeting_date'] or '?':10}  {r['status']:6}  "
              f"rows={r['stored']}" + (f"  error={r['error']}" if r['error'] else ""))
    total = conn.execute("SELECT COUNT(*), COUNT(DISTINCT reg_no) FROM approvals").fetchone()
    print(f"Approvals: {total[0]}  distinct registration nos: {total[1]}")
    print("By status:")
    for r in conn.execute("SELECT status, COUNT(*) n FROM approvals GROUP BY status ORDER BY n DESC"):
        print(f"  {r['status']:18} {r['n']}")
    bad = conn.execute("SELECT COUNT(*) FROM approvals WHERE register_date IS NULL "
                       "OR expiry_date IS NULL").fetchone()[0]
    print(f"Rows with unparsed dates: {bad}")
    from .normalize import CATEGORIES
    odd = conn.execute(
        f"SELECT category, COUNT(*) FROM approvals WHERE category NOT IN "
        f"({','.join('?' * len(CATEGORIES))}) GROUP BY category", CATEGORIES).fetchall()
    unknown = conn.execute("SELECT COUNT(*) FROM approvals WHERE status='UNKNOWN'").fetchone()[0]
    print(f"Rows with UNKNOWN status: {unknown}")
    print(f"Unrecognised categories: {len(odd)}" +
          "".join(f"\n  {c!r}: {n}" for c, n in odd))
    print("Recent runs:")
    for r in conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 5"):
        print(f"  #{r['id']} {r['started_at']}  found={r['links_found']} new={r['new_docs']} "
              f"rows={r['rows_inserted']} failures={r['failures']}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="npra", description=__doc__)
    ap.add_argument("--db", type=Path, default=DB_PATH)
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="discover, download and store new documents")
    r.add_argument("--min-dca", type=int, default=MIN_DCA_NO)
    r.add_argument("--force", type=int, nargs="*", metavar="DCA_NO",
                   help="reprocess these DCA numbers even if already stored")
    r.add_argument("--trigger", choices=["cli", "scheduled", "manual"], default="cli",
                   help="how the run was started, recorded in runs.note")
    r.set_defaults(func=cmd_run)

    rp = sub.add_parser("reparse", help="re-parse stored PDFs without downloading")
    rp.set_defaults(func=cmd_reparse)

    rep = sub.add_parser("report", help="summarise the latest run")
    rep.add_argument("--kv", type=Path, help="also write key=value results to this file")
    rep.set_defaults(func=cmd_report)

    w = sub.add_parser("web", help="open the local dashboard (read-only)")
    w.add_argument("--host", default="127.0.0.1")
    w.add_argument("--port", type=int, default=8050)
    w.add_argument("--no-browser", action="store_true")
    w.set_defaults(func=cmd_web)

    sn = sub.add_parser("snapshot", help="render a screenshot-ready overview (HTML + PNG)")
    sn.add_argument("--out", type=Path, default=Path("data/db-overview.html"))
    sn.add_argument("--no-png", action="store_true")
    sn.set_defaults(func=cmd_snapshot)

    e = sub.add_parser("export", help="write all approvals to CSV")
    e.add_argument("--out", type=Path, default=Path("data/approvals.csv"))
    e.set_defaults(func=cmd_export)

    s = sub.add_parser("stats", help="summarise what is stored")
    s.set_defaults(func=cmd_stats)

    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
