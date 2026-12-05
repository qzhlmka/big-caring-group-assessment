"""One site for both parts of the assessment.

    /             tab shell (Part 1, Part 2, Notes)
    /healthlink/  Part 1: HealthLink (Angular build + its FastAPI API at /healthlink/api)
    /npra/        Part 2: NPRA Monitor dashboard (read-only, over the SQLite database)
    /notes        NOTES.md (the full notes), rendered in the Notes tab

Each part stays a self-contained project; this only mounts them side by side
in one process so a reviewer runs one command and gets one URL.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HL_BACKEND = ROOT / "healthlink" / "backend"
HL_DIST = ROOT / "healthlink" / "frontend" / "dist" / "frontend" / "browser"
NPRA = ROOT / "npra-monitor"
sys.path[:0] = [str(HL_BACKEND), str(NPRA)]

from portal.env import load_env  # noqa: E402

# ANTHROPIC_API_KEY and other settings can live in .env at the repo root (kept out of git).
ENV_LOADED = load_env(ROOT / ".env")

from fastapi import FastAPI  # noqa: E402
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from starlette.exceptions import HTTPException as StarletteHTTPException  # noqa: E402

from app.main import create_live_app as create_healthlink  # noqa: E402  (healthlink/backend/app)
from npra.web.app import create_app as create_npra  # noqa: E402


class SPAStaticFiles(StaticFiles):
    """Static files with an index.html fallback, so Angular deep links like
    /healthlink/doctor load the app instead of 404ing."""

    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as e:
            if e.status_code != 404:
                raise
            return await super().get_response("index.html", scope)


def create_site() -> FastAPI:
    site = FastAPI(title="Assessment", docs_url=None, redoc_url=None)

    @site.middleware("http")
    async def no_stale_cache(request, call_next):
        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-cache")
        return response

    # Sub-apps use relative URLs, so they need the trailing slash.
    for prefix in ("healthlink", "npra"):
        site.add_api_route(f"/{prefix}", lambda p=prefix: RedirectResponse(f"/{p}/"), include_in_schema=False)

    notes = ROOT / "NOTES.md"  # the full notes; SUBMISSION.md is the short version

    @site.get("/notes", response_class=PlainTextResponse)
    def notes_md():
        return notes.read_text(encoding="utf-8") if notes.exists() else "NOTES.md not found."

    healthlink = create_healthlink()  # with its AI features (see healthlink/backend/app/claude.py)
    if (HL_DIST / "index.html").exists():
        healthlink.mount("/", SPAStaticFiles(directory=HL_DIST, html=True), name="healthlink-ui")
    else:
        @healthlink.get("/")
        def not_built():
            return PlainTextResponse("HealthLink frontend is not built. Run ./run.sh (needs Node.js).", 503)
    site.mount("/healthlink", healthlink)

    site.mount("/npra", create_npra())

    shell = Path(__file__).parent / "static" / "index.html"

    @site.get("/")
    def index():
        return FileResponse(shell)

    return site


def main() -> None:
    import uvicorn
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8080)
    args = ap.parse_args()
    if ENV_LOADED:
        print(f"\n  Loaded from .env: {', '.join(ENV_LOADED)}")
    print(f"\n  Assessment site: http://{args.host}:{args.port}\n")
    uvicorn.run(create_site(), host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
