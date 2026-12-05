"""Save everything logged during a run into the run_logs table.

Uses its own connection, so log lines survive even when the work they
describe is rolled back (e.g. a document that fails validation).
"""
from __future__ import annotations

import logging
import sqlite3
import traceback
from datetime import datetime, timezone
from pathlib import Path


class RunLogHandler(logging.Handler):
    def __init__(self, db_path: Path, run_id: int, level: int = logging.INFO):
        super().__init__(level)
        self.run_id = run_id
        self.conn = sqlite3.connect(db_path, timeout=10)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            tb = None
            if record.exc_info:
                tb = "".join(traceback.format_exception(*record.exc_info))
            ts = datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds")
            with self.conn:
                self.conn.execute(
                    "INSERT INTO run_logs (run_id, ts, level, logger, message, traceback) VALUES (?,?,?,?,?,?)",
                    (self.run_id, ts, record.levelname, record.name, record.getMessage(), tb),
                )
        except Exception:  # never let logging break the run
            self.handleError(record)

    def close(self) -> None:
        try:
            self.conn.close()
        finally:
            super().close()
