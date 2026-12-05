"""Static configuration. Override paths with env vars if needed."""
from __future__ import annotations

import os
from pathlib import Path

SOURCE_URL = (
    "https://www.npra.gov.my/index.php/en/informationen/"
    "new-products-indication/new-products-approved-quest3.html"
)

# Assessment scope: DCA404 (January 2025) onwards.
MIN_DCA_NO = int(os.environ.get("NPRA_MIN_DCA", "404"))

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("NPRA_DATA_DIR", ROOT / "data"))
PDF_DIR = DATA_DIR / "pdfs"
DB_PATH = Path(os.environ.get("NPRA_DB", DATA_DIR / "npra.sqlite3"))

NAV_TIMEOUT_MS = 60_000
DOWNLOAD_RETRIES = 3
