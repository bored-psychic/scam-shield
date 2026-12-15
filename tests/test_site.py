"""shield.api.site: the deployed entry point (password gate + built frontend). No network, no model needed for these paths."""
import base64, os, sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "src")]
from fastapi.testclient import TestClient

DIST = os.path.join(HERE, "..", "frontend", "dist", "index.html")
pytestmark = pytest.mark.skipif(not os.path.isfile(DIST), reason="frontend/dist not built")


def site(monkeypatch, password="correct horse"):
    monkeypatch.setenv("SHIELD_SITE_PASSWORD", password)
    sys.modules.pop("shield.api.site", None)
    import shield.api.site as s
    return s


def auth(pw, user="evaluator"):
    return {"Authorization": "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()}


def test_refuses_to_start_without_a_password(monkeypatch):
    monkeypatch.delenv("SHIELD_SITE_PASSWORD", raising=False)
    sys.modules.pop("shield.api.site", None)
    with pytest.raises(RuntimeError):
        import shield.api.site  # noqa: F401
    monkeypatch.setenv("SHIELD_SITE_PASSWORD", "short")
    sys.modules.pop("shield.api.site", None)
    with pytest.raises(RuntimeError):
        import shield.api.site  # noqa: F401


def test_gate(monkeypatch):
    s = site(monkeypatch)
    c = TestClient(s.app)   # no lifespan: these paths need no model
    r = c.get("/")
    assert r.status_code == 401 and "Basic" in r.headers["www-authenticate"]
    assert c.get("/", headers=auth("wrong password")).status_code == 401
    assert c.get("/", headers={"Authorization": "Basic !!!"}).status_code == 401
    assert c.post("/api/check", json={"kind": "message", "text": "hi"}).status_code == 401
    assert c.get("/api/health").status_code == 200   # the only open path
    ok = c.get("/", headers=auth("correct horse", user="anyone"))
    assert ok.status_code == 200 and "<html" in ok.text.lower()
    missing = c.get("/no-such-page", headers=auth("correct horse"))
    assert missing.status_code == 404


def test_main_app_is_not_gated(monkeypatch):
    site(monkeypatch)
    from shield.api.main import app
    assert TestClient(app).get("/api/health").status_code == 200
    assert not any(type(m.cls).__name__ == "type" and m.cls.__name__ == "PasswordGate" for m in app.user_middleware)


def test_local_app_serves_site_and_api_without_a_password(monkeypatch):
    monkeypatch.delenv("SHIELD_SITE_PASSWORD", raising=False)
    sys.modules.pop("shield.api.local", None)
    import shield.api.local as local
    c = TestClient(local.app)
    assert c.get("/").status_code == 200 and c.get("/api/health").status_code == 200
    assert c.get("/no-such-page").status_code == 404
