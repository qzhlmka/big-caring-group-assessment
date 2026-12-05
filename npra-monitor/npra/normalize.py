"""Pure text/value normalisers. No I/O, so they are easy to unit-test."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Optional

MALAY_MONTHS = {
    "JANUARI": 1, "JAN": 1, "FEBRUARI": 2, "FEB": 2, "MAC": 3, "APRIL": 4, "APR": 4,
    "MEI": 5, "JUN": 6, "JULAI": 7, "JUL": 7, "OGOS": 8, "OGO": 8, "SEPTEMBER": 9,
    "SEP": 9, "OKTOBER": 10, "OKT": 10, "NOVEMBER": 11, "NOV": 11, "DISEMBER": 12, "DIS": 12,
}


def join_cell(value: Optional[str]) -> str:
    """Collapse a wrapped PDF cell into one line.

    A line ending in '-' is joined without a space ("RE-\\nREGISTRATION" ->
    "RE-REGISTRATION"); other breaks become a single space.
    """
    if not value:
        return ""
    value = re.sub(r"\(cid:\d+\)", " ", value)  # unmapped glyphs, e.g. a stray tab
    lines = [ln.strip() for ln in value.splitlines() if ln.strip()]
    out = ""
    for ln in lines:
        if not out:
            out = ln
        elif out.endswith("-"):
            out += ln
        else:
            out += " " + ln
    return re.sub(r"\s+", " ", out).strip()


def tidy_hyphens(value: str) -> str:
    """'VETERINARY - SCHEDULED POISON' -> 'VETERINARY-SCHEDULED POISON'."""
    return re.sub(r"\s*-\s*", "-", value)


def squash_key(value: str) -> str:
    """Whitespace-insensitive comparison key.

    Narrow columns break words mid-token ("BIOS\\nIMILAR"), so two renderings
    of the same category can differ only in where spaces fall.
    """
    return re.sub(r"\s+", "", value).upper()


EXCEL_EPOCH = date(1899, 12, 30)


def parse_date(value: Optional[str]) -> Optional[str]:
    """'31-01-2025', '30/9/2023' or an Excel serial ('45784') -> ISO 'YYYY-MM-DD'.

    The serial form leaked into DCA418 from the source spreadsheet. Only
    serials in 1982-2064 are accepted so stray integers are not misread.
    """
    if not value:
        return None
    if re.fullmatch(r"\s*\d{5}\s*", value) and 30000 <= int(value) <= 60000:
        return (EXCEL_EPOCH + timedelta(days=int(value))).isoformat()
    m = re.fullmatch(r"\s*(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\s*", value)
    if not m:
        return None
    d, mo, y = (int(x) for x in m.groups())
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        return None


def parse_meeting_date(text: str) -> Optional[str]:
    """Find 'TARIKH MESYUARAT : 16 JANUARI 2025' in page text -> '2025-01-16'."""
    m = re.search(r"TARIKH\s+MESYUARAT\s*:?\s*(\d{1,2})\s+([A-Z]+)\s+(\d{4})", text.upper())
    if not m:
        return None
    month = MALAY_MONTHS.get(m.group(2))
    if not month:
        return None
    try:
        return date(int(m.group(3)), month, int(m.group(1))).isoformat()
    except ValueError:
        return None


# Status wording drifts between issues ("RE-REGISTRATION (RENEWAL)" vs
# "RENEWAL (RE-REGISTRATION)"), so map onto a small stable vocabulary and keep
# the raw text alongside it.
def normalize_status(raw: str) -> str:
    key = squash_key(raw)
    if "RENEWAL" in key or "REGISTRATION" in key:
        return "RENEWAL"
    if key.startswith("COH"):
        return "CHANGE_OF_HOLDER"
    if key.startswith("COS"):
        return "CHANGE_OF_SITE"
    if "PRODUCTAPPROVED" in key:  # "NEW PRODUCT APPROVED", DCA418's "PRODUCT APPROVED"
        return "NEW_PRODUCT"
    return "UNKNOWN"


# Canonical category spellings, observed across DCA404-DCA426. Narrow PDF
# columns break words mid-token ("BIOS IMILAR", "RADIOPHARMACEU TICAL"), so
# matching is on the whitespace-free key. Unlisted values pass through as-is
# and are reported by `python -m npra stats`.
CATEGORIES = [
    "BIOLOGICS-BIOLOGICAL/BIOTECH/BIOSIMILAR",
    "BIOLOGICS-BLOOD PRODUCTS",
    "BIOLOGICS-VACCINES",
    "HEALTH SUPPLEMENT-FEO",
    "HEALTH SUPPLEMENT-FUNCTIONAL (MEDIUM)",
    "HEALTH SUPPLEMENT-GENERAL",
    "NATURAL PRODUCT-FEO",
    "NATURAL PRODUCT-HERBAL (THERAPEUTIC CLAIM)",
    "NATURAL PRODUCT-TRADITIONAL(GENERAL)",
    "NEW CHEMICAL ENTITY-FEO",
    "NEW CHEMICAL ENTITY-NEW CHEMICAL ENTITY/RADIOPHARMACEUTICAL SUBSTANCE",
    "NEW CHEMICAL ENTITY-NEW COMBINATION PRODUCT",
    "NEW CHEMICAL ENTITY-SUPPLEMENTAL PRODUCT",
    "NON PRESCRIPTION-ABRIDGE",
    "NON PRESCRIPTION-FEO",
    "NON PRESCRIPTION-FULL",
    "PRESCRIPTION-FEO",
    "PRESCRIPTION-FULL",
    "VETERINARY-FEO",
    "VETERINARY-INNOVATOR/NCE",
    "VETERINARY-NON POISON",
    "VETERINARY-SCHEDULED POISON",
]
_CATEGORY_BY_KEY = {squash_key(c): c for c in CATEGORIES}


def normalize_category(raw: str) -> str:
    return _CATEGORY_BY_KEY.get(squash_key(raw), raw)


REG_NO_RE = re.compile(r"^MAL\d{8}[A-Z]*$")


def clean_reg_no(raw: str) -> str:
    return squash_key(raw)


def is_valid_reg_no(reg_no: str) -> bool:
    return bool(REG_NO_RE.match(reg_no))
