"""Idempotency: saving the same document twice must not duplicate rows."""
from npra import db
from npra.parser import Approval, ParseResult


def _result(n_rows: int) -> ParseResult:
    rows = [Approval(row_no=i, reg_no="MAL15045161AZ", product_name="X", holder="H",
                     manufacturer="M", status_raw="COH APPROVE", status="CHANGE_OF_HOLDER",
                     category="C", category_raw="C", register_date="2025-01-01", expiry_date="2030-01-01",
                     register_date_raw="01-01-2025", expiry_date_raw="01-01-2030",
                     ref_no=None, page=1)
            for i in range(1, n_rows + 1)]
    return ParseResult(meeting_date="2025-01-16", rows=rows)


def test_same_reg_no_twice_in_one_document_is_kept(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    db.save_document(conn, dca_no=404, label="DCA404", url="u", sha256="s",
                     pdf_path="p", result=_result(2))
    assert conn.execute("SELECT COUNT(*) FROM approvals").fetchone()[0] == 2


def test_resave_replaces_instead_of_duplicating(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    for _ in range(3):
        db.save_document(conn, dca_no=404, label="DCA404", url="u", sha256="s",
                         pdf_path="p", result=_result(5))
    assert conn.execute("SELECT COUNT(*) FROM approvals").fetchone()[0] == 5
    assert db.done_dca_numbers(conn) == {404}


def test_failure_never_downgrades_a_good_document(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    db.save_document(conn, dca_no=404, label="DCA404", url="u", sha256="s",
                     pdf_path="p", result=_result(5))
    db.mark_failed(conn, dca_no=404, label="DCA404", url="u", error="boom")
    assert db.done_dca_numbers(conn) == {404}
    db.mark_failed(conn, dca_no=405, label="DCA405", url="u", error="boom")
    assert db.done_dca_numbers(conn) == {404}  # 405 will be retried next run
