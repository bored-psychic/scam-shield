"""The piracy rule reads a lone address the same with a final dot (x.com.); the web-review lookup, which can cost money, is triggered exactly as before.
Made-up addresses, no network."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]

from shield import config
from shield.api import main

TAILS = ["", "/", "/a/b?x=1", ":8443/a"]
PIRACY = "link.piracy_site"


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


def ask(client, text, kind="link", **kw):
    r = client.post("/api/check", json={"kind": kind, "text": text, "live": False, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def shown(d):
    return d["level"], d["risk_score"], d["reasons"], d["advice"], [e["id"] for c in d["children"] for e in c["evidence"]]


@pytest.mark.parametrize("kind", ["link", "auto"])
@pytest.mark.parametrize("tail", TAILS)
@pytest.mark.parametrize("host", ["filmyzilla-hub.com", "filmyzilla-hub.pages.dev"])
def test_a_final_dot_changes_nothing(client, host, tail, kind):
    dotted, plain = ask(client, f"https://{host}.{tail}", kind), ask(client, f"https://{host}{tail}", kind)
    assert shown(dotted) == shown(plain)
    assert dotted["level"] == "suspicious" and PIRACY in shown(dotted)[-1]
    assert "This address matches Filmyzilla, a well-known piracy site." in dotted["reasons"]


def test_ordinary_addresses_and_messages_get_no_piracy_warning(client):
    for text, kind in (("https://example.com.", "link"), ("https://example.com.", "auto"), ("https://filmyzilla-hub.com.", "message"),
                       ("Watch at https://filmyzilla-hub.com.", "auto"), ("https://filmyzilla-hub.com. https://example.com.", "auto")):
        assert PIRACY not in shown(ask(client, text, kind))[-1], text


# What starts a web-review lookup, written out by hand: a bare address with a final dot does not, today as before.
TRIGGERS = [("https://filmyzilla-hub.com", True), ("https://filmyzilla-hub.com/", True), ("filmyzilla-hub.com", True), ("filmyzilla-hub.com.", False), ("https://filmyzilla-hub.com./", True),
            ("https://example.com", True), ("https://example.com/a?x=1", True), ("https://example.com./a", True), ("https://calm-otter.vercel.app/", True),
            ("https://filmyzilla-hub.com.", False), ("https://example.com.", False), ("https://example.com/a.", False), ("https://calm-otter.vercel.app.", False),
            ("see https://example.com", False), ("https://example.com https://example.org", False)]


@pytest.mark.parametrize("kind", ["link", "auto", "message"])
@pytest.mark.parametrize("text, starts", TRIGGERS)
def test_the_web_review_trigger_is_unchanged(client, monkeypatch, text, starts, kind):
    asked = []
    monkeypatch.setattr(config, "LIVE_CHECKS", False)
    monkeypatch.setattr(main.web_reviews, "enabled", lambda: True)
    monkeypatch.setattr(main.web_reviews, "apply", lambda report, allowed: asked.append(report.children[0].link.url))
    r = client.post("/api/check", json={"kind": kind, "text": text, "live": True, "review_lookup": True})
    assert r.status_code in (200, 422)
    assert bool(asked) == (starts and kind != "message")
    assert len(asked) <= 1
