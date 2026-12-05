"""Manual extraction from the dashboard: guards and hand-off to the run page."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from npra import db
from npra.parser import ParseResult
from npra.web.app import create_app
from npra.web.runner import ExtractionRunner

HDR = {"X-Requested-With": "npra-dashboard"}


class FakeProc:
    """Stands in for `npra run`: creates its runs row, then 'runs' until finished()."""

    def __init__(self, db_path, cmd):
        self.cmd = cmd
        self.code = None
        self.db_path = db_path
        conn = db.connect(db_path)
        self.run_id = conn.execute("INSERT INTO runs (started_at, note) VALUES (?, 'manual')",
                                   (db.now(),)).lastrowid
        conn.commit()
        conn.close()

    def poll(self):
        return self.code

    def wait(self):
        return self.code

    def finished(self):
        # Like a real run: close the runs row, then exit.
        conn = db.connect(self.db_path)
        conn.execute("UPDATE runs SET finished_at = ?, new_docs = 0 WHERE id = ?", (db.now(), self.run_id))
        conn.commit()
        conn.close()
        self.code = 0


@pytest.fixture
def env(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    path = data / "npra.sqlite3"
    conn = db.connect(path)
    db.save_document(conn, dca_no=426, label="DCA426", url="u", sha256="s", pdf_path="pdfs/x.pdf",
                     result=ParseResult("2026-11-05", []))
    conn.close()
    spawned = []

    def spawn(cmd, log_path):
        proc = FakeProc(path, cmd)
        spawned.append(proc)
        return proc

    def make(browser=True):
        runner = ExtractionRunner(path, data, spawn=spawn, browser_check=lambda: browser)
        return TestClient(create_app(path, data, plist_path=tmp_path / "none.plist", runner=runner))
    return make, spawned, path


def test_requires_dashboard_header(env):
    make, spawned, _ = env
    assert make().post("/api/extract", json={}).status_code == 403
    assert spawned == []


def test_starts_run_and_reports_it(env):
    make, spawned, _ = env
    client = make()
    r = client.post("/api/extract", json={}, headers=HDR)
    assert r.status_code == 202 and r.json()["run_id"] == 1
    assert spawned[0].cmd[-2:] == ["--trigger", "manual"]
    status = client.get("/api/extract").json()
    assert status["running"] is True and status["run_id"] == 1
    runs = client.get("/api/runs").json()
    assert runs[0]["status"] == "running" and runs[0]["trigger"] == "manual"


def test_one_at_a_time(env):
    make, spawned, _ = env
    client = make()
    assert client.post("/api/extract", json={}, headers=HDR).status_code == 202
    second = client.post("/api/extract", json={}, headers=HDR)
    assert second.status_code == 409 and "already running" in second.json()["detail"]
    spawned[0].finished()
    assert client.post("/api/extract", json={}, headers=HDR).status_code == 202


def test_waits_for_a_scheduled_run_in_progress(env):
    make, spawned, path = env
    conn = db.connect(path)
    conn.execute("INSERT INTO runs (started_at, note) VALUES (?, 'scheduled')", (db.now(),))
    conn.commit()
    r = make().post("/api/extract", json={}, headers=HDR)
    assert r.status_code == 409 and "automatic daily check" in r.json()["detail"]
    assert spawned == []


def test_abandoned_run_does_not_block(env):
    make, spawned, path = env
    old = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(timespec="seconds")
    conn = db.connect(path)
    conn.execute("INSERT INTO runs (started_at, note) VALUES (?, 'scheduled')", (old,))
    conn.commit()
    client = make()
    assert client.get("/api/runs").json()[0]["status"] == "abandoned"
    assert client.post("/api/extract", json={}, headers=HDR).status_code == 202


def test_reextract_one_document(env):
    make, spawned, _ = env
    client = make()
    assert client.post("/api/extract", json={"dca": 999}, headers=HDR).status_code == 404
    assert client.post("/api/extract", json={"dca": 426}, headers=HDR).status_code == 202
    assert spawned[0].cmd[-2:] == ["--force", "426"]


def test_clear_message_when_browser_missing(env):
    make, spawned, _ = env
    r = make(browser=False).post("/api/extract", json={}, headers=HDR)
    assert r.status_code == 503 and "playwright install chromium" in r.json()["detail"]
    assert spawned == []
