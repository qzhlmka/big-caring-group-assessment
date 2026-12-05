"""Playwright: discover DCA document links and download PDFs."""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from typing import List

from playwright.sync_api import APIRequestContext, Page

from .config import DOWNLOAD_RETRIES, NAV_TIMEOUT_MS, SOURCE_URL

log = logging.getLogger(__name__)

DCA_RE = re.compile(r"DCA\s*-?\s*(\d{3,4})", re.I)


@dataclass(frozen=True)
class DocLink:
    dca_no: int
    url: str
    label: str


def discover(page: Page, min_dca: int) -> List[DocLink]:
    """Return one link per DCA number >= min_dca, newest first.

    The DCA number is read from the link *text*: file names and folders on
    the site are inconsistent (PBKD416- vs PBKD-426-, /1047/ vs /1153/).
    """
    page.goto(SOURCE_URL, wait_until="domcontentloaded", timeout=NAV_TIMEOUT_MS)
    anchors = page.locator("a[href*='.pdf' i]").evaluate_all(
        "els => els.map(e => ({href: e.href, text: e.textContent || ''}))"
    )
    found = {}
    for a in anchors:
        m = DCA_RE.search(a["text"]) or DCA_RE.search(a["href"])
        if not m:
            continue
        n = int(m.group(1))
        if n >= min_dca and n not in found:
            found[n] = DocLink(n, a["href"], " ".join(a["text"].split()))
    if not found:
        # A page redesign would otherwise look like "nothing new this month".
        raise RuntimeError(f"No DCA links found on {SOURCE_URL}; page layout may have changed")
    return sorted(found.values(), key=lambda d: d.dca_no, reverse=True)


def download(request: APIRequestContext, link: DocLink) -> bytes:
    last_err = None
    for attempt in range(1, DOWNLOAD_RETRIES + 1):
        try:
            resp = request.get(link.url, timeout=NAV_TIMEOUT_MS)
            body = resp.body()
            if resp.ok and body[:5] == b"%PDF-":
                return body
            last_err = f"HTTP {resp.status}, {len(body)} bytes, starts {body[:5]!r}"
        except Exception as e:  # network errors, timeouts
            last_err = repr(e)
        log.warning("DCA%s download attempt %d failed: %s", link.dca_no, attempt, last_err)
        time.sleep(2 ** attempt)
    raise RuntimeError(f"DCA{link.dca_no}: download failed: {last_err}")
