"""src/eval_free_hosting.py and scripts/eval_safe_browsing_platforms.py (stage 1, report only). Made-up addresses, a stand-in for Google, no network, no data file."""
import base64
import importlib.util
import json
import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
import httpx
import pandas as pd
import pytest

import eval_free_hosting as F
from shield.core import net
from shield.links import live

spec = importlib.util.spec_from_file_location("eval_safe_browsing_platforms", ROOT / "scripts/eval_safe_browsing_platforms.py")
SB = importlib.util.module_from_spec(spec)
spec.loader.exec_module(SB)
KEY = "stand-in-key-1234"


# ------------------------------------------------------------------ grouping by platform
@pytest.mark.parametrize("url, group, platform, owner", [
    ("https://calm-otter.pages.dev/x", F.FREE, "pages.dev", "calm-otter"), ("http://www.a.b.vercel.app", F.FREE, "vercel.app", "a.b"),
    ("https://name.edgeone.dev/", F.UC, "edgeone.dev", "name"), ("https://docs.google.com/forms/x", F.UC, "docs.google.com", ""),
    ("https://bit.ly/abc", F.SHORT, "bit.ly", ""), ("https://example.com/pages.dev", F.NEITHER, "", ""), ("https://notpages.dev/", F.NEITHER, "", ""),
])
def test_grouping(url, group, platform, owner):
    assert F.place(url)[:2] == (group, platform) and F.owner_part(url) == owner


def test_front_pages_are_not_user_pages_and_www_is_one_owner():
    urls = ["https://vercel.app/", "https://www.vercel.app/", "https://x.vercel.app/", "https://www.x.vercel.app/login"]
    assert not F.is_front_page("https://bit.ly/abc") and not F.is_front_page("https://docs.google.com/forms/x")
    assert F.user_pages(urls) == urls[2:] and len(F.one_per_host(urls[2:])) == 1
    assert dict(F.by_host(urls[2:], F.has_path)) == {"x.vercel.app": True}


# ------------------------------------------------------------------ TEST rows
def test_test_rows_are_dropped():
    df = pd.DataFrame({"split": ["train", "test", "val", "test"], "url": list("abcd")})
    assert F.drop_test(df)["url"].tolist() == ["a", "c"]
    with pytest.raises(AssertionError):
        F.drop_test(pd.DataFrame({"split": ["train", "holdout"], "url": ["a", "b"]}))


def test_rows_seen_in_test_are_dropped_from_other_files_by_address_and_by_host():
    urls = ["https://a.pages.dev/1", "https://www.b.pages.dev/2", "https://c.pages.dev/3"]
    kept, n = F.drop_seen_in_test(urls, {"https://a.pages.dev/1"}, {"b.pages.dev"})
    assert kept == ["https://c.pages.dev/3"] and n == 2


# ------------------------------------------------------------------ blocklists on and off
class StandInChecker:
    """The two parts of eval_url_evasion.Checker that link_results uses; listed() is a class method, as on LinkLists."""
    class Lists:
        def listed(self, url, host):
            return [("OpenPhish", "host")] if "bad" in url else []

    def __init__(self):
        self.lists, self.cache = self.Lists(), {}

    def link(self, u):
        if u not in self.cache:
            hit = bool(self.lists.listed(u, ""))
            self.cache[u] = ("ok", "likely_scam" if hit else "cant_judge", ("link.listed",) if hit else ("link.free_hosting",))
        return self.cache[u]

    def head(self, urls):
        return {u: (0.9, 1) for u in urls}


def test_blocklist_matches_are_switched_off_and_come_back():
    chk = StandInChecker()
    got = F.link_results(chk, ["https://bad.pages.dev", "https://ok.pages.dev"])
    assert got["https://bad.pages.dev"] == ("likely_scam", "cant_judge", True, True)
    assert got["https://ok.pages.dev"] == ("cant_judge", "cant_judge", False, True)
    assert chk.lists.listed("https://bad.pages.dev", "") and "listed" not in vars(chk.lists)
    assert chk.link("https://bad.pages.dev")[1] == "likely_scam"          # the lists-off answers did not stay in the cache


# ------------------------------------------------------------------ name rules and shapes
@pytest.mark.parametrize("name, c1, c2, c4", [
    ("hdfc-offers", True, True, True), ("flipkrat-sale", False, True, False), ("linkedin-page", False, False, True), ("zoom06", False, False, True),
    ("pineapple-recipes", False, False, False), ("zoomies", False, False, False), ("finance-notes", False, False, False), ("lesbian-books", False, False, False),
    ("riverbank-photos", False, False, False),
])
def test_name_rules(name, c1, c2, c4):
    u = f"https://{name}.netlify.app/"
    assert (F.rule_c1(u), F.rule_c2(u), F.rule_c4(u)) == (c1, c2, c4)


@pytest.mark.parametrize("name, want", [("sp99ct-abode-biz-fogij-klomo", True), ("ab1cd-23e-4fgh-01-02-2026-zz", True), ("abqd12efgk-h01b", True), ("bolgari-tumvelo-rasbani", False),
                                        ("small-biz-tools", False), ("priya-portfolio", False), ("trip-04-10-2026", False)])
def test_october_templates(name, want):
    assert F.rule_template(f"https://{name}.pages.dev/") == want


def test_path_rules_read_only_the_path():
    assert F.rule_c3("https://a.pages.dev/hdfc/kyc") and F.rule_c3b("https://a.pages.dev/x?next=login") and not F.rule_c3("https://login.pages.dev/about")


@pytest.mark.parametrize("name, want", [("paytm-help", F.BRAND), ("qxzrtvbnwkpldhgc7m", F.RANDOM), ("glowing-river-adebe1", F.CODE), ("stone-garden", F.WORDS), ("bramvolt", F.OTHER)])
def test_shapes(name, want):
    assert F.shape(f"https://{name}.vercel.app/") == want


def test_pineapple_is_the_only_kind_of_flag_the_stricter_rule_removes():
    assert not F.stricter_today("https://pineapple-recipes.netlify.app/") and F.stricter_today("https://apple-id.netlify.app/")
    assert F.stricter_today("https://my-support-group.vercel.app/")


# ------------------------------------------------------------------ Safe Browsing with a stand-in reply
class Google:
    """Lists the given expressions; `script` holds replies to give first (a status, or an httpx.Response)."""
    def __init__(self, listed=(), script=(), attributes=(), threat="SOCIAL_ENGINEERING"):
        self.listed, self.script, self.attributes, self.threat, self.asked = list(listed), list(script), list(attributes), threat, []

    def __call__(self, req):
        assert req.url.host == "safebrowsing.googleapis.com" and req.url.path == "/v5/hashes:search" and req.method == "GET"
        self.asked.append(req)
        if self.script:
            r = self.script.pop(0)
            return r if isinstance(r, httpx.Response) else httpx.Response(r)
        sent = req.url.params.get_list("hashPrefixes")
        hits = [{"fullHash": base64.b64encode(SB.digest(e)).decode(), "fullHashDetails": [{"threatType": self.threat, "attributes": self.attributes}]}
                for e in self.listed if SB.prefix(SB.digest(e)) in sent]
        return httpx.Response(200, json={"fullHashes": hits, "cacheDuration": "300s"})


TEST_PAGE = "testsafebrowsing.appspot.com/s/phishing.html"
PAGES = {"scam pages": ["https://evil-one.pages.dev/", "https://evil-two.pages.dev/sign/in.html", "https://quiet.pages.dev/"]}


@pytest.fixture
def google(monkeypatch):
    monkeypatch.setenv("SAFE_BROWSING_KEY", KEY)

    def use(**kw):
        g = Google(**kw)
        net.set_transport(httpx.MockTransport(g))
        return g
    yield use
    net.set_transport(None)
    live.CACHE.clear()


def go(capsys, args=(), waits=None):
    code = SB.main(list(args), sleep=(waits if waits is not None else []).append, groups=PAGES)
    return code, capsys.readouterr().out


def test_match_by_host_and_by_path_and_nothing_private_is_printed_or_sent(google, capsys):
    g = google(listed=[TEST_PAGE, "evil-one.pages.dev/", "evil-two.pages.dev/sign/in.html"])
    code, out = go(capsys)
    assert code == 0 and "3 pages; listed by host 1, listed by host or path 2" in out
    assert not any(x in out for x in (KEY, "evil", "quiet", "pages.dev"))
    for req in g.asked:
        assert set(req.url.params.keys()) == {"key", "hashPrefixes"} and not req.content
        assert all(len(base64.b64decode(p, validate=True)) == 4 for p in req.url.params.get_list("hashPrefixes"))
        assert not any(x in str(req.url) + str(req.headers) for x in ("evil", "quiet", "pages.dev"))


def test_no_match(google, capsys):
    google(listed=[TEST_PAGE])
    code, out = go(capsys)
    assert code == 0 and "3 pages; listed by host 0, listed by host or path 0" in out


def test_a_shared_prefix_is_not_a_match(google):
    g = google()
    other = SB.digest("evil-one.pages.dev/")[:4] + b"x" * 28
    g.script = [httpx.Response(200, json={"fullHashes": [{"fullHash": base64.b64encode(other).decode(), "fullHashDetails": [{"threatType": "MALWARE"}]}]})]
    assert SB.look_up(["evil-one.pages.dev/"], KEY)[0] == {}


@pytest.mark.parametrize("kw, counter", [({"attributes": ["CANARY"]}, "canary or frame-only"), ({"threat": "SOMETHING_NEW"}, "unknown threat type")])
def test_entries_that_must_not_count(google, kw, counter):
    google(listed=["evil-one.pages.dev/"], **kw)
    hits, count = SB.look_up(["evil-one.pages.dev/"], KEY)
    assert hits == {} and count[counter] == 1


@pytest.mark.parametrize("reply", [
    httpx.Response(200, content=b"", headers={"content-type": "application/x-protobuf"}), httpx.Response(200, content=b"\x0a\x24\x0a\x20", headers={"content-type": "application/x-protobuf"}),
    httpx.Response(200, content=b"{oops", headers={"content-type": "application/json"}), httpx.Response(200, json={"fullHashes": [{"wrong": 1}]}), httpx.Response(200, json=["x"]),
])
def test_bad_reply_stops_the_run(google, capsys, reply):
    google(script=[reply])
    code, out = go(capsys)
    assert code == 4 and out.startswith("Stopped:") and KEY not in out


def test_the_app_reads_an_empty_binary_reply_as_not_listed(google):
    """The doubt written up in the report: with an empty protobuf body live.safe_browsing says ok / no threat, so it could be blind without anyone noticing."""
    google(script=[httpx.Response(200, content=b"", headers={"content-type": "application/x-protobuf"})])
    live.CACHE.clear()
    r = live.safe_browsing("evil-one.pages.dev", "pages.dev", live.time.monotonic() + 2)
    assert r["status"] == "ok" and r["threats"] == []


def test_the_app_counts_a_canary_entry_as_a_threat(google):
    google(listed=["evil-one.pages.dev/"], attributes=["CANARY"])
    live.CACHE.clear()
    assert live.safe_browsing("evil-one.pages.dev", "pages.dev", live.time.monotonic() + 2)["threats"] == ["SOCIAL_ENGINEERING"]


def test_rate_limit_waits_and_goes_on(google, capsys):
    waits = []
    google(listed=[TEST_PAGE], script=[httpx.Response(429, headers={"retry-after": "30"}), 503])
    code, _ = go(capsys, ["--self-test"], waits)
    assert code == 0 and waits == [30, 20]


def test_rate_limit_that_stays_stops_the_run(google, capsys):
    waits = []
    google(script=[429] * 9)
    code, out = go(capsys, (), waits)
    assert code == 4 and "HTTP 429" in out and waits == list(SB.WAITS)


def test_wrong_key_and_failed_self_test(google, capsys):
    google(script=[403])
    code, out = go(capsys)
    assert code == 4 and "HTTP 403" in out and KEY not in out
    google()
    code, out = go(capsys)
    assert code == 3 and "NOT found" in out and "scam pages" not in out


def test_missing_key_sends_nothing(monkeypatch, capsys):
    monkeypatch.delenv("SAFE_BROWSING_KEY", raising=False)
    g = Google()
    net.set_transport(httpx.MockTransport(g))
    try:
        code, out = go(capsys)
    finally:
        net.set_transport(None)
    assert code == 2 and "not set" in out and g.asked == []
