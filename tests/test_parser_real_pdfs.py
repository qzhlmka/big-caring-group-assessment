"""Checks against real downloaded PDFs. Skipped until `python -m npra run` has run."""
import pytest

from npra.config import PDF_DIR
from npra.parser import parse_pdf

# Spot-checked by hand against the PDFs.
CASES = {
    404: dict(meeting_date="2025-01-16", rows=501,
              row1=("MAL10011922TC", "Cordyceps Capsule 350mg", "CHANGE_OF_HOLDER")),
    415: dict(meeting_date="2025-12-04", rows=502,
              row1=("MAL23086028AZ", "NABOTA Powder 100 Units for Solution for Injection",
                    "CHANGE_OF_HOLDER")),
}


@pytest.mark.parametrize("dca", sorted(CASES))
def test_known_documents(dca):
    path = PDF_DIR / f"DCA{dca}.pdf"
    if not path.exists():
        pytest.skip(f"{path.name} not downloaded yet")
    res = parse_pdf(path)
    exp = CASES[dca]
    assert res.validate() == []
    assert res.meeting_date == exp["meeting_date"]
    assert len(res.rows) == exp["rows"]
    first = res.rows[0]
    assert (first.reg_no, first.product_name, first.status) == exp["row1"]
    assert all(r.register_date and r.expiry_date for r in res.rows)
