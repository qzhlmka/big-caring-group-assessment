"""Start `npra run` from the dashboard, one at a time.

The extraction runs as a separate process (the same command the daily job
uses), so a slow site or a crash never blocks or takes down the dashboard.
Its output goes to data/monitor.log and its log lines to run_logs, where the
dashboard already shows them.
"""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[2]  # npra-monitor/

# A run without finished_at older than this is treated as abandoned (killed
# process, laptop shut mid-run), not as "in progress".
STALE_AFTER = timedelta(minutes=30)


class ExtractionError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def _chromium_installed() -> bool:
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            return Path(p.chromium.executable_path).exists()
    except Exception:
        return False


class ExtractionRunner:
    def __init__(self, db_path: Path, data_dir: Path,
                 spawn: Optional[Callable[[list, Path], subprocess.Popen]] = None,
                 browser_check: Callable[[], bool] = _chromium_installed):
        self.db_path = db_path
        self.data_dir = data_dir
        self._spawn = spawn or self._default_spawn
        self._browser_check = browser_check
        self._browser_ok = False
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self._current: Optional[dict] = None

    # ---- state -------------------------------------------------------------
    def status(self) -> dict:
        with self._lock:
            mine = self._proc is not None and self._proc.poll() is None
            if mine:
                return {"running": True, **(self._current or {})}
        other = self._unfinished_run()
        if other:
            return {"running": True, "run_id": other["id"], "trigger": other["note"] or "cli",
                    "started_at": other["started_at"]}
        return {"running": False}

    def _query(self, sql: str, *params) -> list:
        if not self.db_path.exists():
            return []
        conn = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in conn.execute(sql, params)]
        finally:
            conn.close()

    def _unfinished_run(self) -> Optional[dict]:
        """A run started elsewhere (the daily job, a terminal) that is still going."""
        cutoff = (datetime.now(timezone.utc) - STALE_AFTER).isoformat(timespec="seconds")
        rows = self._query("""SELECT id, note, started_at FROM runs
                              WHERE finished_at IS NULL AND started_at >= ?
                              ORDER BY id DESC LIMIT 1""", cutoff)
        return rows[0] if rows else None

    def _max_run_id(self) -> int:
        rows = self._query("SELECT COALESCE(MAX(id), 0) AS m FROM runs")
        return rows[0]["m"] if rows else 0

    # ---- start ---------------------------------------------------------------
    def start(self, dca: Optional[int] = None) -> dict:
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                raise ExtractionError(409, "A check is already running. It usually takes under a minute.")
            other = self._unfinished_run()
            if other:
                who = {"scheduled": "The automatic daily check", "manual": "A check started from this page"
                       }.get(other["note"], "A check started from the command line")
                raise ExtractionError(409, f"{who} is already running. Try again in a minute.")
            if not self._browser_ok:
                if not self._browser_check():
                    raise ExtractionError(503, "This computer isn't set up to download from NPRA yet. "
                                               "Ask whoever set it up to run: python -m playwright install chromium")
                self._browser_ok = True

            before = self._max_run_id()
            cmd = [sys.executable, "-m", "npra", "--db", str(self.db_path), "run", "--trigger", "manual"]
            if dca:
                cmd += ["--force", str(dca)]
            self._proc = self._spawn(cmd, self.data_dir / "monitor.log")
            self._current = {"dca": dca, "started": time.time()}

            # Wait for the new run row so the page can follow it.
            run_id = None
            deadline = time.time() + 15
            while time.time() < deadline:
                newest = self._max_run_id()
                if newest > before:
                    run_id = newest
                    break
                if self._proc.poll() is not None:
                    break
                time.sleep(0.2)
            if run_id is None:
                code = self._proc.poll()
                raise ExtractionError(500, "The check couldn't start"
                                      + (f" (exit code {code})" if code is not None else "")
                                      + ". The Issues page has the technical details.")
            self._current["run_id"] = run_id
            threading.Thread(target=self._after_exit, args=(self._proc, run_id), daemon=True).start()
            return {"run_id": run_id, "dca": dca}

    def _default_spawn(self, cmd: list, log_path: Path) -> subprocess.Popen:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log = open(log_path, "a", encoding="utf-8")
        log.write(f"\n===== {datetime.now().astimezone():%Y-%m-%d %H:%M:%S %Z} (manual, from dashboard) =====\n")
        log.flush()
        env = {**os.environ, "PYTHONUNBUFFERED": "1"}
        return subprocess.Popen(cmd, cwd=PROJECT_ROOT, stdout=log, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, env=env)

    def _after_exit(self, proc: subprocess.Popen, run_id: int) -> None:
        """Refresh the CSV export when new rows arrived, as the daily job does."""
        proc.wait()
        rows = self._query("SELECT new_docs FROM runs WHERE id = ?", run_id)
        if rows and rows[0]["new_docs"]:
            try:
                self._spawn([sys.executable, "-m", "npra", "--db", str(self.db_path), "export",
                             "--out", str(self.data_dir / "approvals.csv")],
                            self.data_dir / "monitor.log").wait()
            except Exception:
                pass
