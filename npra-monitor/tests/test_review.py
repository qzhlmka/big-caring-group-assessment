"""Human review of newly collected lists."""
import csv
import json
from argparse import Namespace

import pytest
from fastapi.testclient import TestClient

from npra import cli, db
from npra.parser import Approval, ParseResult
from npra.review import review_sample, warning_signs
from npra.web.app import create_app

HDR = {"X-Requested-With": "npra-dashboard"}


def rows(n, status="RENEWAL", category="PRESCRIPTION-FULL", dates=True):
    return [Approval(row_no=i, reg_no=f"MAL2501{i:04d}T", product_name=f"Product {i}", holder="Holder",
                     manufacturer="Maker", status_raw=status, status=status, category=category,
                     category_raw=category, register_date="2025-01-01" if dates else None,
                     expiry_date="2030-01-01" if dates else None, register_date_raw="01-01-2025",
                     expiry_date_raw="01-01-2030", ref_no=None, page=1 + i // 15)
            for i in range(1, n + 1)]


def store(conn, dca, n=500, **kw):
    result = ParseResult("2026-11-05", rows(n, **kw))
    db.save_document(conn, dca_no=dca, label=f"DCA{dca}", url="u", sha256="s", pdf_path=None,
                     result=result, flags=warning_signs(conn, dca, result))


@pytest.fixture
def env(tmp_path):
    path = tmp_path / "npra.sqlite3"
    conn = db.connect(path)
    for dca in (404, 405, 406):
        store(conn, dca)
        db.set_review(conn, dca, "approved", "")
    return path, conn, TestClient(create_app(path, tmp_path, plist_path=tmp_path / "none.plist"))


def test_lists_from_before_review_existed_count_as_approved(tmp_path):
    path = tmp_path / "old.sqlite3"
    conn = db.connect(path)
    conn.execute("""INSERT INTO documents (dca_no, label, url, row_count, status, processed_at, review_status)
                    VALUES (400, 'DCA400', 'u', 10, 'ok', 'x', NULL)""")
    conn.commit()
    conn.close()
    conn = db.connect(path)  # migration runs on connect
    assert conn.execute("SELECT review_status FROM documents WHERE dca_no=400").fetchone()[0] == "approved"


def test_new_list_is_pending_and_hidden_from_search_and_export(env, tmp_path):
    path, conn, client = env
    store(conn, 407)
    doc = client.get("/api/documents/407").json()
    assert doc["review_status"] == "pending" and len(doc["review_sample"]) >= 3
    assert client.get("/api/summary").json()["pending_reviews"][0]["dca_no"] == 407
    assert client.get("/api/approvals").json()["total"] == 1500          # 3 approved lists only
    assert client.get("/api/approvals", params={"dca": 407}).json()["total"] == 500  # visible on its own page
    out = tmp_path / "export.csv"
    cli.cmd_export(Namespace(db=path, out=out))
    assert {r["dca_no"] for r in csv.DictReader(out.open())} == {"404", "405", "406"}


def test_warning_signs(env):
    _, conn, _ = env
    assert warning_signs(conn, 407, ParseResult("2026-11-05", rows(500))) == []
    signs = warning_signs(conn, 407, ParseResult(None, rows(90, status="UNKNOWN", category="SOMETHING-NEW", dates=False)))
    text = " ".join(signs)
    assert "90 products" in text                  # far fewer than usual
    assert "approval type" in text and "category" in text and "date" in text
    assert "meeting date" in text


def test_sample_puts_unusual_rows_first(env):
    _, conn, _ = env
    store(conn, 408, n=40, status="UNKNOWN")
    sample = review_sample(conn, 408)
    assert sample[0]["why"].startswith("Unusual")
    assert len(sample) <= 6


def test_approving_refreshes_the_export(env, tmp_path):
    _, conn, client = env
    store(conn, 407)
    client.post("/api/documents/407/review", headers=HDR, json={"decision": "approved"})
    exported = {r["dca_no"] for r in csv.DictReader((tmp_path / "approvals.csv").open())}
    assert "407" in exported and len(exported) == 4


def test_approve_and_reject(env):
    _, conn, client = env
    store(conn, 407)
    store(conn, 408)
    assert client.post("/api/documents/407/review", json={"decision": "approved"}).status_code == 403
    assert client.post("/api/documents/407/review", headers=HDR, json={"decision": "maybe"}).status_code == 422
    assert client.post("/api/documents/408/review", headers=HDR, json={"decision": "rejected"}).status_code == 422  # needs a note
    ok = client.post("/api/documents/407/review", headers=HDR, json={"decision": "approved", "note": "6 rows match"})
    assert ok.status_code == 200 and ok.json()["review_status"] == "approved"
    assert client.post("/api/documents/407/review", headers=HDR, json={"decision": "approved"}).status_code == 409
    rej = client.post("/api/documents/408/review", headers=HDR, json={"decision": "rejected", "note": "Page 3 read twice"})
    assert rej.json()["review_status"] == "rejected"
    assert client.get("/api/approvals").json()["total"] == 2000  # 404-407; 408 rejected
    assert client.post("/api/documents/999/review", headers=HDR, json={"decision": "approved"}).status_code == 404


def test_downloading_again_needs_a_new_review(env):
    _, conn, client = env
    assert client.get("/api/documents/404").json()["review_status"] == "approved"
    store(conn, 404)  # same as "Download again" storing a fresh parse
    assert client.get("/api/documents/404").json()["review_status"] == "pending"
    flags = conn.execute("SELECT review_flags FROM documents WHERE dca_no=404").fetchone()[0]
    assert json.loads(flags) == []
