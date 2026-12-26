"""Safe Browsing replies: a clean result is shown only when a clean JSON reply arrived. Stand-in replies only; the real service is never asked."""
import base64
import hashlib
import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]

from shield import config
from shield.api import main
from shield.core import net
from shield.links import live

URL, HOST = "https://calm-otter.pages.dev/", "calm-otter.pages.dev"
KEY = "stand-in-key"


def entry(expression=HOST + "/", **detail):
    return {"fullHash": base64.b64encode(hashlib.sha256(expression.encode()).digest()).decode(), "fullHashDetails": [detail]}


def reply(*entries):
    return httpx.Response(200, json={"fullHashes": list(entries), "cacheDuration": "300s"})


PHISHING = {"threatType": "SOCIAL_ENGINEERING"}
UNREADABLE = "Couldn't verify (the service did not answer properly)"
CASES = {   # name: (reply, level shown, what the Safe Browsing row says)
    "match": (reply(entry(**PHISHING)), "likely_scam", "Listed (social engineering)"),
    "no match, empty list": (reply(), "cant_judge", "Not listed"),
    "no match, empty object": (httpx.Response(200, json={}), "cant_judge", "Not listed"),
    "only the 4-byte prefix is shared": (reply({"fullHash": base64.b64encode(hashlib.sha256((HOST + "/").encode()).digest()[:4] + b"x" * 28).decode(),
                                                "fullHashDetails": [PHISHING]}), "cant_judge", "Not listed"),
    "empty body": (httpx.Response(200, content=b""), "cant_judge", UNREADABLE),
    "empty body, binary type": (httpx.Response(200, content=b"", headers={"content-type": "application/x-protobuf"}), "cant_judge", UNREADABLE),
    "binary body": (httpx.Response(200, content=b"\x0a\x24\x0a\x20\xff\xfe" + b"\x81" * 30, headers={"content-type": "application/x-protobuf"}), "cant_judge", UNREADABLE),
    "cut-off JSON": (httpx.Response(200, content=b'{"fullHashes": ['), "cant_judge", UNREADABLE),
    "JSON but not an object": (httpx.Response(200, json=[]), "cant_judge", UNREADABLE),
    "JSON null": (httpx.Response(200, content=b"null"), "cant_judge", UNREADABLE),
    "an error object": (httpx.Response(200, json={"error": {"code": 400}}), "cant_judge", UNREADABLE),
    "an entry without its hash": (reply({"fullHashDetails": [PHISHING]}), "cant_judge", UNREADABLE),
    "marked CANARY": (reply(entry(**PHISHING, attributes=["CANARY"])), "cant_judge", "Not listed"),
    "marked FRAME_ONLY": (reply(entry(**PHISHING, attributes=["FRAME_ONLY"])), "cant_judge", "Not listed"),
    "one marked, one real": ({"mixed": True}, "likely_scam", "Listed (malware)"),
    "HTTP 403": (httpx.Response(403, json={"error": {}}), "cant_judge", None),
    "HTTP 429": (httpx.Response(429), "cant_judge", None),
    "HTTP 500": (httpx.Response(500, content=b""), "cant_judge", None),
}
CASES["one marked, one real"] = (reply({**entry(), "fullHashDetails": [{**PHISHING, "attributes": ["CANARY"]}, {"threatType": "MALWARE"}]}), *CASES["one marked, one real"][1:])


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def google(monkeypatch):
    """Every call goes to the stand-in; anything but Safe Browsing fails the test."""
    monkeypatch.setenv("SAFE_BROWSING_KEY", KEY)
    monkeypatch.setattr(config, "LIVE_CHECKS", True)
    asked = []

    def use(answer):
        def handler(req):
            assert req.url.host == "safebrowsing.googleapis.com"
            asked.append(req)
            return answer
        net.set_transport(httpx.MockTransport(handler))
        live.CACHE.clear()
        return asked
    yield use
    net.set_transport(None)
    live.CACHE.clear()


@pytest.mark.parametrize("name", CASES)
def test_what_the_user_sees(client, google, name):
    answer, level, shown = CASES[name]
    asked = google(answer)
    d = client.post("/api/check", json={"kind": "link", "text": URL, "live": True}).json()
    child, = d["children"]
    row, = [f for f in child["link"]["facts"] if f["key"] == "safe_browsing"]
    assert d["level"] == level, row
    assert row["value"] == shown if shown else row["value"].startswith("Couldn't verify (")
    if row["value"].startswith("Couldn't verify"):
        assert (row["status"], row["effect"]) == ("failed", "unknown") and "Not listed" not in [f["value"] for f in child["link"]["facts"]]
    assert ("link.safe_browsing" in [e["id"] for e in child["evidence"]]) == (level == "likely_scam")
    req, = asked
    assert req.url.params["alt"] == "json" and set(req.url.params.keys()) == {"key", "alt", "hashPrefixes"}
    assert "otter" not in str(req.url) and KEY not in str(d)


@pytest.mark.parametrize("name", ["empty body", "binary body", "HTTP 500"])
def test_an_unreadable_reply_is_not_remembered(google, name):
    asked = google(CASES[name][0])
    for _ in range(2):
        assert live.safe_browsing(HOST, "pages.dev", live.time.monotonic() + 2)["status"] == "failed"
    assert len(asked) == 2
