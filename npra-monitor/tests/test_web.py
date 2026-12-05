"""Dashboard API and run-log capture, against a temporary database."""
import logging
from argparse import Namespace
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from npra import cli, db
from npra.parser import Approval, ParseResult
from npra.web.app import create_app


def _rows(n, status="RENEWAL"):
    return [Approval(row_no=i, reg_no=f"MAL2501{i:04d}T", product_name=f"Product {i}", holder="Holder Sdn Bhd",
                     manufacturer="Maker", status_raw=status, status=status, category="PRESCRIPTION-FULL",
                     category_raw="PRESCRIPTION-\nFULL", register_date="2025-01-01", expiry_date="2030-01-01",
                     register_date_raw="01-01-2025", expiry_date_raw="01-01-2030", ref_no=None, page=1)
            for i in range(1, n + 1)]


@pytest.fixture
def setup(tmp_path):
    data = tmp_path / "data"
    (data / "pdfs").mkdir(parents=True)
    (data / "pdfs" / "DCA426.pdf").write_bytes(b"%PDF-1.4 test")
    path = data / "npra.sqlite3"
    conn = db.connect(path)
    run_id = conn.execute("INSERT INTO runs (started_at, finished_at, links_found, new_docs, rows_inserted, failures)"
                          " VALUES (?, ?, 2, 1, 3, 1)", (db.now(), db.now())).lastrowid
    conn.commit()
    db.save_document(conn, dca_no=426, label="DCA426", url="https://example/426.pdf", sha256="ab" * 32,
                     pdf_path="pdfs/DCA426.pdf", result=ParseResult("2026-11-05", _rows(3)), run_id=run_id)
    db.set_review(conn, 426, "approved", "")  # reviewed, so it appears in search
    db.mark_failed(conn, dca_no=427, label="DCA427", url="https://example/427.pdf",
                   error="missing row numbers: [4]", run_id=run_id)
    conn.execute("INSERT INTO run_logs (run_id, ts, level, logger, message) VALUES (?, ?, 'ERROR', 'npra', ?)",
                 (run_id, db.now(), "DCA427 failed: missing row numbers: [4]"))
    conn.commit()
    (data / "monitor.log").write_text("line 1\nline 2\nline 3\n")
    app = create_app(path, data, plist_path=tmp_path / "none.plist", windows_task=None)
    return TestClient(app), path, run_id


def test_summary_flags_failed_document(setup):
    client, _, _ = setup
    s = client.get("/api/summary").json()
    assert s["totals"]["documents"] == 1 and s["totals"]["failed_documents"] == 1
    assert s["health"] == "attention"
    assert s["recent_problems"][0]["level"] == "ERROR"
    assert s["schedule"] == {"installed": False}


def test_run_detail_has_documents_and_logs(setup):
    client, _, run_id = setup
    r = client.get(f"/api/runs/{run_id}").json()
    assert r["status"] == "failed"
    assert {d["dca_no"] for d in r["documents"]} == {426, 427}
    assert r["logs"][0]["message"].startswith("DCA427 failed")
    assert client.get("/api/runs").json()[0]["problems"] == 1


def test_document_detail_and_pdf(setup):
    client, _, _ = setup
    d = client.get("/api/documents/426").json()
    assert d["row_count"] == 3 and d["pdf_available"] is True
    assert d["by_status"] == [{"status": "RENEWAL", "n": 3}]
    assert client.get("/files/426.pdf").content.startswith(b"%PDF")
    assert client.get("/files/999.pdf").status_code == 404
    assert client.get("/api/documents/999").status_code == 404


def test_approvals_search_filter_paging(setup):
    client, _, _ = setup
    assert client.get("/api/approvals").json()["total"] == 3
    hit = client.get("/api/approvals", params={"q": "MAL25010002"}).json()
    assert hit["total"] == 1 and hit["rows"][0]["row_no"] == 2
    assert client.get("/api/approvals", params={"status": "NEW_PRODUCT"}).json()["total"] == 0
    page2 = client.get("/api/approvals", params={"page_size": 2, "page": 2}).json()
    assert [r["row_no"] for r in page2["rows"]] == [3]


def test_logs_filter_and_scheduler_tail(setup):
    client, _, _ = setup
    assert len(client.get("/api/logs", params={"level": "problems"}).json()) == 1
    assert client.get("/api/logs", params={"level": "INFO"}).json() == []
    assert client.get("/api/scheduler-log", params={"lines": 2}).text == "line 2\nline 3"


def test_dashboard_page_served(setup):
    client, _, _ = setup
    assert "NPRA Monitor" in client.get("/").text


def test_crashed_run_keeps_traceback(tmp_path, monkeypatch):
    """A crash before completion is recorded with its traceback, not lost."""
    path = tmp_path / "npra.sqlite3"

    def boom(*a, **k):
        raise RuntimeError("No DCA links found; page layout may have changed")
    monkeypatch.setattr(cli, "_run", boom)
    logging.getLogger("npra").setLevel(logging.INFO)

    code = cli.cmd_run(Namespace(db=path, min_dca=404, force=None))
    assert code == 2
    conn = db.connect(path)
    run = conn.execute("SELECT * FROM runs").fetchone()
    assert run["finished_at"] and "page layout may have changed" in run["error"]
    log = conn.execute("SELECT * FROM run_logs WHERE level='ERROR'").fetchone()
    assert "Run crashed" in log["message"]
    assert "RuntimeError" in log["traceback"] and "boom" in log["traceback"]

    client = TestClient(create_app(path, tmp_path, plist_path=tmp_path / "none.plist"))
    assert client.get("/api/runs").json()[0]["status"] == "crashed"
    assert client.get("/api/summary").json()["health"] == "attention"


# ---- the daily job: launchd on macOS, Task Scheduler on Windows -------------

from npra.web.app import _schedule  # noqa: E402

NOW = datetime(2026, 12, 5, 13, 0, tzinfo=timezone.utc)

TASK_XML = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>2026-12-05T09:30:00+08:00</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>
  </Triggers>
</Task>"""


def test_schedule_reads_launchd_plist(tmp_path):
    import plistlib
    plist = tmp_path / "job.plist"
    plist.write_bytes(plistlib.dumps({"StartCalendarInterval": {"Hour": 12, "Minute": 0}}))
    s = _schedule(plist, NOW, windows_task=lambda: TASK_XML)  # the plist wins on a Mac
    assert s["installed"] and s["readable"] and s["time"] == "12:00" and s["next_run"]


@pytest.mark.parametrize("boundary", ["2026-12-05T09:30:00", "2026-12-05T09:30:00+08:00",
                                      "2026-12-05T01:30:00Z"])
def test_schedule_reads_windows_task(tmp_path, boundary):
    """Local, offset or UTC: shown as this computer's local time of day."""
    xml = TASK_XML.replace("2026-12-05T09:30:00+08:00", boundary)
    s = _schedule(tmp_path / "none.plist", NOW, windows_task=lambda: xml)
    parsed = datetime.fromisoformat(boundary.replace("Z", "+00:00"))
    local = parsed.astimezone() if parsed.tzinfo else parsed
    assert s["installed"] and s["readable"] and s["next_run"]
    assert s["time"] == f"{local.hour:02d}:{local.minute:02d}"


def test_schedule_windows_task_missing_or_odd(tmp_path):
    none = tmp_path / "none.plist"
    assert _schedule(none, NOW, windows_task=lambda: None) == {"installed": False}
    assert _schedule(none, NOW, windows_task=None) == {"installed": False}
    weekly = TASK_XML.replace("<ScheduleByDay>", "<ScheduleByWeek>").replace("</ScheduleByDay>", "</ScheduleByWeek>")
    assert _schedule(none, NOW, windows_task=lambda: weekly) == {"installed": True, "readable": False}
