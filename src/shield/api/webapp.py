"""One ASGI app for the API and the built frontend (frontend/dist) on the same origin. Shared by shield.api.site (deployed, behind the
password gate) and shield.api.local (the Mac app, loopback only). shield.api.main.app itself is never changed, so ./run.sh and the tests
that import it are unaffected."""
from pathlib import Path

from starlette.staticfiles import StaticFiles

DIST = Path(__file__).resolve().parents[3] / "frontend" / "dist"


def make_app():
    if not (DIST / "index.html").is_file():
        raise RuntimeError(f"{DIST} has no index.html: run `npm run build` in frontend/ first.")
    from shield.api.main import app as api
    static = StaticFiles(directory=DIST, html=True)   # dist/404.html for unknown paths

    async def route(scope, receive, send):
        """/api and /api/... (and the lifespan events, so the API loads its models at startup) go to the API; everything else is the built site."""
        path = scope.get("path", "")
        if scope["type"] == "lifespan" or path == "/api" or path.startswith("/api/"):
            return await api(scope, receive, send)
        return await static(scope, receive, send)

    return route
