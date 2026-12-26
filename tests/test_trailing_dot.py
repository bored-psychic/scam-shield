"""A trailing dot in a host name (x.pages.dev., the full DNS form) changes nothing for free hosting and shorteners. Made-up addresses, no network."""
import json
import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]

from shield.api import main
from shield.core import net
from shield.links import live, platforms

TAILS = ["/", "/a/login?x=1", ":8443/a", ":8443", "/#top"]
HOSTS = ["calm-otter.pages.dev", "sbi-login.pages.dev", "vercel.app", "a.b.netlify.app", "calm-otter.duckdns.org", "calm-otter.craftum.io", "bit.ly", "www.bit.ly", "zd.lc"]


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


def report(client, text, host, **kw):
    """The whole answer, with the host written one way and the parts that only count characters or time left out."""
    r = client.post("/api/check", json={"kind": "link", "text": text, "live": False, **kw})
    assert r.status_code == 200, r.text
    d = r.json()
    d["meta"].pop("ms")
    for child in d["children"]:
        for e in child["evidence"]:
            assert e["quote"] == text and e.pop("span") == [0, len(text)]
    return json.loads(json.dumps(d).replace(host + ".", host))


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("tail", TAILS)
def test_the_full_answer_is_the_same(client, host, tail):
    assert report(client, f"https://{host}.{tail}", host) == report(client, f"https://{host}{tail}", host)


@pytest.mark.parametrize("url", ["calm-otter.pages.dev.", "https://CALM-otter.Pages.DEV./x", "http://bit.ly./abc", "https://bit.ly.:443/login"])
def test_assess_link(url):
    assert platforms.assess_link(url) == platforms.assess_link(url.replace("./", "/").replace(".:", ":").rstrip(".")) is not None


def test_only_free_hosting_and_shorteners_changed():
    for url in ("https://example.com./", "https://calm-otter.edgeone.dev./", "https://docs.google.com./x"):
        assert platforms.assess_link(url) is None   # the URL model still reads these as before (D62)


@pytest.mark.parametrize("url, sent", [("https://bit.ly./abc?x=1", "https://bit.ly/abc?x=1"), ("https://bit.ly.:443/abc", "https://bit.ly/abc"), ("https://bit.ly/abc", "https://bit.ly/abc")])
def test_expanding_a_short_link(url, sent):
    asked = []

    def shortener(req):
        asked.append(str(req.url))
        return httpx.Response(301, headers={"Location": "https://bit.ly./two" if len(asked) == 1 else "https://destination.example/"})

    net.add_expand_hosts(platforms.SHORTENERS)
    net.set_transport(httpx.MockTransport(shortener))
    live.CACHE.clear()
    try:
        r = live.expand(url, live.time.monotonic() + 2)
    finally:
        net.set_transport(None)
        live.CACHE.clear()
    assert r["status"] == "ok" and r["destination"] == "https://destination.example/"
    assert asked == [sent, "https://bit.ly/two"]   # the second hop is a shortener with a dot, followed as one; the destination is never asked


def test_the_reveal_button_accepts_a_dotted_short_link():
    main._validate_expand("https://bit.ly./abc", True, ["https://bit.ly./abc"])
