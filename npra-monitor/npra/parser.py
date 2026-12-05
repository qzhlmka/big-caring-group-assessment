"""Extract approval rows from an NPRA 'Senarai Produk' PDF."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

import pdfplumber

from .normalize import (
    clean_reg_no, is_valid_reg_no, join_cell, normalize_category, normalize_status, parse_date,
    parse_meeting_date, squash_key, tidy_hyphens,
)

log = logging.getLogger(__name__)

# Header text (whitespace-squashed, upper-case) -> our column name.
# Columns are mapped by name, not position: DCA404 has an extra
# "No. Rujukan" column that later issues dropped.
HEADER_MAP = {
    "BIL.": "row_no",
    "NO.": "row_no",
    "NO.RUJUKAN": "ref_no",
    "NO.PENDAFTARANMAL": "reg_no",
    "NAMAPRODUK": "product_name",
    "PEMEGANG": "holder",
    "PENGILANG": "manufacturer",
    "STATUS": "status",
    "KATEGORI": "category",
    "TARIKHDAFTAR": "register_date",
    "TARIKHLUPUT": "expiry_date",
}
REQUIRED = {"row_no", "reg_no", "product_name", "holder", "manufacturer",
            "status", "category", "register_date", "expiry_date"}


@dataclass
class Approval:
    row_no: int
    reg_no: str
    product_name: str
    holder: str
    manufacturer: str
    status_raw: str
    status: str
    category: str
    category_raw: str
    register_date: Optional[str]
    expiry_date: Optional[str]
    register_date_raw: str
    expiry_date_raw: str
    ref_no: Optional[str]
    page: int


@dataclass
class ParseResult:
    meeting_date: Optional[str]
    rows: List[Approval] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def validate(self) -> List[str]:
        """Hard errors that mean the file must not be committed."""
        errors = []
        if not self.rows:
            return ["no rows extracted"]
        nums = [r.row_no for r in self.rows]
        expected = set(range(1, max(nums) + 1))
        missing = sorted(expected - set(nums))
        dupes = sorted({n for n in nums if nums.count(n) > 1})
        if missing:
            errors.append(f"missing row numbers: {missing[:20]}")
        if dupes:
            errors.append(f"duplicate row numbers: {dupes[:20]}")
        bad_reg = [r.row_no for r in self.rows if not is_valid_reg_no(r.reg_no)]
        if bad_reg:
            errors.append(f"malformed registration no. on rows: {bad_reg[:20]}")
        return errors


def _header_mapping(row: List[Optional[str]]) -> Optional[Dict[int, str]]:
    mapping = {}
    for i, cell in enumerate(row):
        name = HEADER_MAP.get(squash_key(join_cell(cell)))
        if name:
            mapping[i] = name
    return mapping if REQUIRED <= set(mapping.values()) else None


def parse_pdf(path: Path) -> ParseResult:
    with pdfplumber.open(path) as pdf:
        first_text = pdf.pages[0].extract_text() or ""
        result = ParseResult(meeting_date=parse_meeting_date(first_text))
        mapping: Optional[Dict[int, str]] = None

        for page_no, page in enumerate(pdf.pages, start=1):
            for table in page.extract_tables():
                for raw in table:
                    header = _header_mapping(raw)
                    if header:
                        mapping = header  # header repeats on most pages
                        continue
                    if mapping is None:
                        result.warnings.append(f"p{page_no}: row before any header, skipped")
                        continue
                    rec = {name: join_cell(raw[i]) if i < len(raw) else ""
                           for i, name in mapping.items()}
                    if not rec["row_no"].isdigit():
                        # Continuation fragment of a row split across pages.
                        # Not seen in 2025-26 issues; surfaced, not guessed.
                        result.warnings.append(f"p{page_no}: non-numeric row {raw!r}")
                        continue
                    reg_d = parse_date(rec["register_date"])
                    exp_d = parse_date(rec["expiry_date"])
                    if reg_d is None or exp_d is None:
                        result.warnings.append(
                            f"row {rec['row_no']}: unparsed date "
                            f"{rec['register_date']!r}/{rec['expiry_date']!r}")
                    result.rows.append(Approval(
                        row_no=int(rec["row_no"]),
                        reg_no=clean_reg_no(rec["reg_no"]),
                        product_name=rec["product_name"],
                        holder=rec["holder"],
                        manufacturer=rec["manufacturer"],
                        status_raw=tidy_hyphens(rec["status"]),
                        status=normalize_status(rec["status"]),
                        category=normalize_category(tidy_hyphens(rec["category"])),
                        category_raw=rec["category"],
                        register_date=reg_d,
                        expiry_date=exp_d,
                        register_date_raw=rec["register_date"],
                        expiry_date_raw=rec["expiry_date"],
                        ref_no=rec.get("ref_no") or None,
                        page=page_no,
                    ))
    return result
