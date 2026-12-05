"""Dashboard for the monitor: `python -m npra web`.

Serves a small JSON API over the SQLite database plus a static single-page
front end. The dashboard itself only reads (the database is opened read-only
per request). The one action, "run extraction", starts `npra run` as a
separate process, exactly like the daily job, and the dashboard follows it.
"""
from __future__ import annotations

import json
import os
import plistlib
import re
import sqlite3
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional

from fastapi import Body, FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from .. import db as dbmod
from ..config import DATA_DIR, DB_PATH, SOURCE_URL
from ..review import review_sample
from .runner import STALE_AFTER, ExtractionError, ExtractionRunner

STATIC = Path(__file__).parent / "static"
LAUNCHD_PLIST = Path.home() / "Library/LaunchAgents/local.npra-monitor.plist"
WINDOWS_TASK = "NPRA Monitor"  # scripts/schedule.ps1


def read_windows_task(name: str = WINDOWS_TASK) -> Optional[str]:
    """The Task Scheduler job's XML definition, or None if it isn't installed."""
    try:
        out = subprocess.run(["schtasks", "/Query", "/TN", name, "/XML"], capture_output=True,
                             timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    raw = out.stdout
    return raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8", "replace")
MYT = timezone(timedelta(hours=8))


def _parse_ts(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def _run_status(r: dict) -> str:
    if r.get("error"):
        return "crashed"
    if r.get("finished_at") is None:
        started = _parse_ts(r.get("started_at"))
        if started and started < datetime.now(timezone.utc) - STALE_AFTER:
            return "abandoned"  # process was killed or the Mac shut down mid-run
        return "running"
    if r.get("failures"):
        return "failed"
    return "ok"


def _schedule(plist_path: Path, now: datetime,
              windows_task: Optional[Callable[[], Optional[str]]] = None) -> dict:
    """Read the daily job, if installed (launchd on macOS, Task Scheduler on
    Windows), and compute the next run."""
    if plist_path.exists():
        try:
            with plist_path.open("rb") as fh:
                interval = plistlib.load(fh).get("StartCalendarInterval", {})
            hour, minute = int(interval["Hour"]), int(interval["Minute"])
        except Exception:
            return {"installed": True, "readable": False}
    else:
        xml = windows_task() if windows_task else None
        if xml is None:
            return {"installed": False}
        # A daily trigger's time of day is its StartBoundary's, which Windows may
        # store as local time, with an offset, or in UTC ("...Z").
        m = re.search(r"<CalendarTrigger>.*?<StartBoundary>([^<]+)</StartBoundary>", xml, re.S)
        try:
            start = datetime.fromisoformat(m.group(1).strip().replace("Z", "+00:00"))
        except (AttributeError, ValueError):
            return {"installed": True, "readable": False}
        if "<ScheduleByDay>" not in xml:
            return {"installed": True, "readable": False}
        if start.tzinfo is not None:
            start = start.astimezone()  # this computer's local time, like launchd's Hour/Minute
        hour, minute = start.hour, start.minute
    local = now.astimezone()
    nxt = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if nxt <= local:
        nxt += timedelta(days=1)
    return {"installed": True, "readable": True, "time": f"{hour:02d}:{minute:02d}",
            "next_run": nxt.astimezone(timezone.utc).isoformat(timespec="seconds")}


def create_app(db_path: Path = DB_PATH, data_dir: Path = DATA_DIR,
               plist_path: Path = LAUNCHD_PLIST, now=lambda: datetime.now(timezone.utc),
               runner: Optional[ExtractionRunner] = None,
               windows_task: Optional[Callable[[], Optional[str]]] =
               read_windows_task if os.name == "nt" else None) -> FastAPI:
    app = FastAPI(title="NPRA monitor dashboard", docs_url="/api/docs", redoc_url=None)
    runner = runner or ExtractionRunner(db_path, data_dir)

    @app.middleware("http")
    async def no_stale_cache(request, call_next):
        # Local tool: always revalidate, so code updates and fresh data show at once.
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-cache"
        return response

    if db_path.exists():
        dbmod.connect(db_path).close()  # apply migrations once, then read-only

    def q(sql: str, *params) -> list:
        if not db_path.exists():
            raise HTTPException(503, "Database not found. Run `python -m npra run` first.")
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in conn.execute(sql, params)]
        finally:
            conn.close()

    def runs_with_status(rows: list) -> list:
        for r in rows:
            r["status"] = _run_status(r)
            s, f = _parse_ts(r["started_at"]), _parse_ts(r["finished_at"])
            r["duration_s"] = round((f - s).total_seconds()) if s and f else None
            r["trigger"] = r.get("note")  # scheduled / manual / cli; None for early runs
        return rows

    # ---- summary ------------------------------------------------------------
    @app.get("/api/summary")
    def summary():
        totals = q("""SELECT (SELECT COUNT(*) FROM documents WHERE status='ok') AS documents,
                             (SELECT COUNT(*) FROM documents WHERE status='failed') AS failed_documents,
                             (SELECT COUNT(*) FROM approvals) AS approvals,
                             (SELECT COUNT(DISTINCT reg_no) FROM approvals) AS reg_nos,
                             (SELECT COUNT(*) FROM runs) AS runs""")[0]
        last_run = runs_with_status(q("SELECT * FROM runs ORDER BY id DESC LIMIT 1"))
        latest_doc = q("""SELECT dca_no, meeting_date, row_count, processed_at FROM documents
                          WHERE status='ok' ORDER BY dca_no DESC LIMIT 1""")
        pending = q("""SELECT dca_no, meeting_date, row_count, review_flags FROM documents
                       WHERE status = 'ok' AND review_status = 'pending' ORDER BY dca_no""")
        for p in pending:
            p["review_flags"] = json.loads(p["review_flags"] or "[]")
        problems = q("""SELECT l.run_id, l.ts, l.level, l.message FROM run_logs l
                        WHERE l.level IN ('WARNING', 'ERROR', 'CRITICAL')
                        ORDER BY l.id DESC LIMIT 5""")
        current = now()
        last = last_run[0] if last_run else None
        stale = bool(last and _parse_ts(last["started_at"]) < current - timedelta(hours=36))
        if last is None:
            health = "never_run"
        elif last["status"] in ("crashed", "failed") or totals["failed_documents"]:
            health = "attention"
        elif stale:
            health = "stale"
        else:
            health = "healthy"
        return {"totals": totals, "last_run": last, "latest_document": latest_doc[0] if latest_doc else None,
                "recent_problems": problems, "health": health, "schedule": _schedule(plist_path, current, windows_task),
                "pending_reviews": pending,
                "source_url": SOURCE_URL, "now": current.isoformat(timespec="seconds")}

    # ---- runs ---------------------------------------------------------------
    @app.get("/api/runs")
    def runs():
        rows = q("""SELECT r.*, (SELECT COUNT(*) FROM run_logs l WHERE l.run_id = r.id
                                  AND l.level IN ('WARNING','ERROR','CRITICAL')) AS problems,
                               (SELECT COUNT(*) FROM run_logs l WHERE l.run_id = r.id) AS log_lines
                    FROM runs r ORDER BY r.id DESC""")
        return runs_with_status(rows)

    @app.get("/api/runs/{run_id}")
    def run_detail(run_id: int):
        rows = runs_with_status(q("SELECT * FROM runs WHERE id = ?", run_id))
        if not rows:
            raise HTTPException(404, "Run not found")
        docs = q("""SELECT dca_no, meeting_date, row_count, status, error, processed_at
                    FROM documents WHERE run_id = ? ORDER BY dca_no""", run_id)
        logs = q("SELECT * FROM run_logs WHERE run_id = ? ORDER BY id", run_id)
        return {**rows[0], "documents": docs, "logs": logs}

    # ---- documents ----------------------------------------------------------
    @app.get("/api/documents")
    def documents():
        rows = q("""SELECT dca_no, label, url, meeting_date, row_count, status, error, processed_at,
                           run_id, substr(sha256, 1, 12) AS sha_short, review_status, review_flags
                    FROM documents ORDER BY dca_no DESC""")
        for r in rows:
            r["review_flags"] = json.loads(r["review_flags"] or "[]")
        return rows

    @app.get("/api/documents/{dca_no}")
    def document_detail(dca_no: int):
        rows = q("SELECT * FROM documents WHERE dca_no = ?", dca_no)
        if not rows:
            raise HTTPException(404, "Document not found")
        d = rows[0]
        d["pdf_available"] = bool(d["pdf_path"]) and (data_dir / d["pdf_path"]).is_file()
        d["by_status"] = q("""SELECT status, COUNT(*) AS n FROM approvals WHERE dca_no = ?
                              GROUP BY status ORDER BY n DESC""", dca_no)
        d["by_category"] = q("""SELECT category, COUNT(*) AS n FROM approvals WHERE dca_no = ?
                                GROUP BY category ORDER BY n DESC""", dca_no)
        d["pages"] = q("SELECT MAX(page) AS pages FROM approvals WHERE dca_no = ?", dca_no)[0]["pages"]
        d["review_flags"] = json.loads(d.get("review_flags") or "[]")
        if d.get("review_status") == "pending":
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
            try:
                d["review_sample"] = review_sample(conn, dca_no)
            finally:
                conn.close()
        return d

    @app.post("/api/documents/{dca_no}/review")
    def review_document(dca_no: int, decision: str = Body(..., embed=True), note: str = Body("", embed=True),
                        x_requested_with: Optional[str] = Header(None)):
        """A person's decision on a newly collected list. Approved lists appear in
        product search and the CSV export; rejected ones stay out until downloaded again."""
        if x_requested_with != "npra-dashboard":
            raise HTTPException(403, "Missing X-Requested-With: npra-dashboard header.")
        if decision not in ("approved", "rejected"):
            raise HTTPException(422, "Decision must be 'approved' or 'rejected'.")
        note = (note or "").strip()[:500]
        if decision == "rejected" and not note:
            raise HTTPException(422, "Please say what was wrong, so whoever fixes it knows where to look.")
        if not q("SELECT 1 FROM documents WHERE dca_no = ?", dca_no):
            raise HTTPException(404, "List not found")
        conn = dbmod.connect(db_path)
        try:
            if not dbmod.set_review(conn, dca_no, decision, note):
                raise HTTPException(409, "This list isn't waiting for review.")
        finally:
            conn.close()
        # The CSV export only contains approved lists, so refresh it now; otherwise
        # an approved list would stay missing from it until the next new list.
        from argparse import Namespace
        from ..cli import cmd_export
        cmd_export(Namespace(db=db_path, out=data_dir / "approvals.csv"))
        return document_detail(dca_no)

    @app.get("/files/{dca_no}.pdf")
    def pdf(dca_no: int):
        rows = q("SELECT pdf_path FROM documents WHERE dca_no = ?", dca_no)
        if not rows or not rows[0]["pdf_path"]:
            raise HTTPException(404, "No stored PDF for this document")
        path = (data_dir / rows[0]["pdf_path"]).resolve()
        if data_dir.resolve() not in path.parents or not path.is_file():
            raise HTTPException(404, "PDF file not found on disk")
        return FileResponse(path, media_type="application/pdf")

    # ---- approvals explorer -------------------------------------------------
    @app.get("/api/approvals")
    def approvals(q_: Optional[str] = Query(None, alias="q"), dca: Optional[int] = None,
                  status: Optional[str] = None, category: Optional[str] = None,
                  page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)):
        where, params = [], []
        if not dca:
            # Search covers reviewed lists only; a pending list is still visible on its own page.
            where.append("dca_no IN (SELECT dca_no FROM documents WHERE review_status = 'approved')")
        if q_:
            like = f"%{q_.strip()}%"
            where.append("(reg_no LIKE ? OR product_name LIKE ? OR holder LIKE ? OR manufacturer LIKE ?)")
            params += [like] * 4
        if dca:
            where.append("dca_no = ?"); params.append(dca)
        if status:
            where.append("status = ?"); params.append(status)
        if category:
            where.append("category = ?"); params.append(category)
        clause = ("WHERE " + " AND ".join(where)) if where else ""
        total = q(f"SELECT COUNT(*) AS n FROM approvals {clause}", *params)[0]["n"]
        rows = q(f"""SELECT * FROM approvals {clause} ORDER BY dca_no DESC, row_no
                     LIMIT ? OFFSET ?""", *params, page_size, (page - 1) * page_size)
        return {"total": total, "page": page, "page_size": page_size, "rows": rows}

    @app.get("/api/facets")
    def facets():
        return {
            "statuses": q("SELECT status AS value, COUNT(*) AS n FROM approvals GROUP BY status ORDER BY n DESC"),
            "categories": q("SELECT category AS value, COUNT(*) AS n FROM approvals GROUP BY category ORDER BY value"),
            "documents": q("SELECT dca_no AS value, meeting_date FROM documents WHERE status='ok' ORDER BY dca_no DESC"),
        }

    # ---- manual extraction ----------------------------------------------------
    @app.get("/api/extract")
    def extract_status():
        return runner.status()

    @app.post("/api/extract", status_code=202)
    def extract(dca: Optional[int] = Body(None, embed=True),
                x_requested_with: Optional[str] = Header(None)):
        # A custom header can't be sent by a plain cross-site form post, so another
        # website open in the browser can't trigger extractions on this machine.
        if x_requested_with != "npra-dashboard":
            raise HTTPException(403, "Missing X-Requested-With: npra-dashboard header.")
        if dca is not None and not q("SELECT 1 FROM documents WHERE dca_no = ?", dca):
            raise HTTPException(404, f"DCA{dca} is not a stored document.")
        try:
            return runner.start(dca)
        except ExtractionError as e:
            raise HTTPException(e.status, e.message)

    # ---- logs ---------------------------------------------------------------
    @app.get("/api/logs")
    def logs(level: Optional[str] = None, run_id: Optional[int] = None,
             limit: int = Query(300, ge=1, le=2000)):
        where, params = [], []
        if level == "problems":
            where.append("level IN ('WARNING', 'ERROR', 'CRITICAL')")
        elif level:
            where.append("level = ?"); params.append(level.upper())
        if run_id:
            where.append("run_id = ?"); params.append(run_id)
        clause = ("WHERE " + " AND ".join(where)) if where else ""
        return q(f"SELECT * FROM run_logs {clause} ORDER BY id DESC LIMIT ?", *params, limit)

    @app.get("/api/scheduler-log", response_class=PlainTextResponse)
    def scheduler_log(lines: int = Query(200, ge=1, le=5000)):
        """Tail of data/monitor.log: what launchd saw, including failures that
        happen before Python starts (e.g. missing virtualenv)."""
        path = data_dir / "monitor.log"
        if not path.is_file():
            return ""
        with path.open("rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - 400_000))
            text = fh.read().decode("utf-8", errors="replace")
        return "\n".join(text.splitlines()[-lines:])

    app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
    return app
