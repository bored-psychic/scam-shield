"""Production entry point for the deployed site (deploy/hf, Hugging Face Space): the same API as shield.api.main, plus the built frontend
(frontend/dist) served from the same origin, behind one shared password.

    SHIELD_SITE_PASSWORD=... PYTHONPATH=src uvicorn shield.api.site:app --host 0.0.0.0 --port 7860

* Password gate: HTTP Basic on every path except GET /api/health. Any user name is accepted; only the password is compared (constant time).
  The process refuses to start without SHIELD_SITE_PASSWORD, so a deployment can never be open by accident.
* Static files: frontend/dist (`npm run build`), with dist/404.html for unknown paths. /api/... always goes to the API routes first.
* Nothing new is logged: the gate never logs the header or the password, and uvicorn's access log shows method, path and status only.
* The dev workflow (./run.sh, Vite on 5173) does not use this module and is unchanged.
"""
import base64
import hmac
import os

from shield.api.webapp import make_app

OPEN_PATHS = frozenset({"/api/health"})


def _password() -> bytes:
    value = os.environ.get("SHIELD_SITE_PASSWORD", "")
    if len(value) < 8:
        raise RuntimeError("SHIELD_SITE_PASSWORD must be set (8 characters or more) before the site can start.")
    return value.encode()


class PasswordGate:
    """Pure ASGI middleware (no response buffering, so uploads and the review polling are untouched)."""

    def __init__(self, inner, password: bytes):
        self.inner, self.password = inner, password

    def allowed(self, headers) -> bool:
        for name, value in headers:
            if name == b"authorization" and value[:6].lower() == b"basic ":
                try:
                    decoded = base64.b64decode(value[6:].strip(), validate=True)
                except ValueError:
                    return False
                _, sep, given = decoded.partition(b":")
                return bool(sep) and hmac.compare_digest(given, self.password)
        return False

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] in OPEN_PATHS or self.allowed(scope.get("headers", [])):
            return await self.inner(scope, receive, send)
        await send({"type": "http.response.start", "status": 401, "headers": [
            (b"www-authenticate", b'Basic realm="Scam Shield", charset="UTF-8"'), (b"content-type", b"text/plain; charset=utf-8"),
            (b"cache-control", b"no-store")]})
        await send({"type": "http.response.body", "body": b"Password required."})


_PASSWORD = _password()   # checked first: no password, no site
app = PasswordGate(make_app(), _PASSWORD)
