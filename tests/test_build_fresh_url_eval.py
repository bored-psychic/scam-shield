"""tools/build_fresh_url_eval.py on invented data in a temp folder: strings only, sockets are blocked, CDX answers are stubbed,
data/real and data/fresh are never touched."""
import json
import os
import socket
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).absolute().parents[1]
sys.path[:0] = [str(ROOT / "tools")]
import build_fresh_url_eval as b
import check_fresh_url_eval as c

DAY = "2026-11-17"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network used")
    monkeypatch.setattr(socket, "socket", boom)
    monkeypatch.setattr(socket, "getaddrinfo", boom)


# ------------------------------------------------------------------------------------------------ fixtures
def make_urls(tmp_path):
    p = tmp_path / "urls.csv"
    pd.DataFrame({"reg_domain": ["old-a.com", "old-b.org", "pages.dev"], "date_added": ["2026-10-09", "2026-10-05 12:00:00 UTC", "2026-10-05"]}).to_csv(p, index=False)
    return str(p)


def make_tranco(tmp_path, domains, header=False):
    p = tmp_path / "tranco.csv"
    lines = (["rank,domain"] if header else []) + [f"{i},{d}" for i, d in enumerate(domains, 1)]
    p.write_text("\n".join(lines) + "\n")
    return str(p)


class Clock:
    def __init__(self):
        self.t = 0.0
        self.sleeps = []

    def now(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s


class Stub:
    """stands in for the HTTP layer: records every URL it is asked for, answers collinfo and per-domain CDX bodies"""
    def __init__(self, cdx_by_domain=None, collinfo=None, default_status=200, status_for=None, raise_for=None):
        self.calls = []
        self.cdx = cdx_by_domain or {}
        self.collinfo = collinfo if collinfo is not None else [
            {"id": "CC-MAIN-2026-40", "name": "Oct 2026", "cdx-api": f"https://{b.CC_HOST}/CC-MAIN-2026-40-index", "from": "2026-10-20T00:00:00", "to": "2026-11-01T00:00:00"},
            {"id": "CC-MAIN-2026-30", "name": "Jul 2026", "cdx-api": f"https://{b.CC_HOST}/CC-MAIN-2026-30-index", "from": "2026-07-01T00:00:00", "to": "2026-07-10T00:00:00"}]
        self.status_for = status_for or {}
        self.raise_for = raise_for or {}

    def __call__(self, url, headers, timeout):
        self.calls.append(url)
        assert "scam-shield" in headers["User-Agent"]
        if url.endswith("collinfo.json"):
            return 200, json.dumps(self.collinfo)
        dom = url.split("url=")[1].split("%2F")[0].split("&")[0]
        if dom in self.raise_for and self.raise_for[dom] > 0:
            self.raise_for[dom] -= 1
            raise OSError("connection reset")
        if dom in self.status_for:
            return self.status_for[dom], ""
        if dom not in self.cdx:
            return 404, json.dumps({"message": "No Captures found"})
        return 200, "\n".join(json.dumps({"url": u, "timestamp": "20261025000000"}) for u in self.cdx[dom])


def client(tmp_path, stub, **kw):
    clk = Clock()
    return b.CdxClient(str(tmp_path / "cache"), opener=stub, sleep=clk.sleep, clock=clk.now, **kw), clk


def sub(tmp_path, name):
    p = tmp_path / name
    p.mkdir()
    return p


def read(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


# ------------------------------------------------------------------------------------------------ PII rule, blocklist
# The rule was narrowed (2026-11-18): only e-mail addresses, personal-data query parameters and 10+ digit query values drop a URL.
# The old word / long-hex / long-base64 cases below were rewritten for it: the same URL shapes now stay in.
PII_PARAM_NAMES = ["email", "e-mail", "mail", "phone", "mobile", "msisdn", "otp", "password", "passwd", "pwd", "token", "access_token",
                   "id_token", "refresh_token", "session", "sessionid", "sid", "auth", "authorization", "api_key", "apikey", "key", "secret"]


@pytest.mark.parametrize("name", PII_PARAM_NAMES)
def test_pii_every_query_param_name_drops(name):
    assert b.pii_reason(f"https://a.com/p?x=1&{name}=abc") == "query-param"
    assert b.pii_reason(f"https://a.com/p?{name.upper()}=abc") == "query-param"      # case-insensitive
    assert b.pii_reason(f"https://a.com/p#{name}=abc") == "query-param"              # fragment parameter


@pytest.mark.parametrize("url,why", [
    ("https://a.com/reset?token=abc", "query-param"), ("https://a.com/e?email=x", "query-param"), ("https://a.com/?apikey=1", "query-param"),
    ("https://a.com/x?KEY=1", "query-param"), ("https://a.com/x?a=1&%74oken=2", "query-param"),                   # percent-encoded name
    ("https://a.com/contact/john.doe@example.com", "email"), ("https://a.com/x?u=john%40example.com", "email"),
    ("https://a.com/x#a@b.co", "email"), ("https://john@a.com/x", "email"),                                         # any part of the URL
    ("https://a.com/x?id=9876543210", "query-digits"), ("https://a.com/x?id=12345678901234", "query-digits"),
    ("https://a.com/x#ref=9876543210", "query-digits"), ("https://a.com/x?t=%2B919876543210", "query-digits"),
])
def test_pii_dropped(url, why):
    assert b.pii_reason(url) == why


@pytest.mark.parametrize("url", [
    "https://a.com/SESSION/1", "https://a.com/phone/9", "https://a.com/otp/1", "https://a.com/PassWord", "https://a.com/auth/login",
    "https://a.com/reset/password", "https://a.com/token/list", "https://a.com/session/new", "https://a.com/auth-token-guide",   # words in the PATH
    "https://auth.a.com/login", "https://session.a.com/", "https://token.a.com/x",                                                # words in the host
    "https://a.com/" + "a1b2c3d4" * 4, "https://a.com/e/" + "9f" * 20,                                                          # 32 / 40-character hex path segment
    "https://a.com/Zm9vYmFyQmF6UXV4MTIzNDU2Nzg5MEFCQw", "https://a.com/x/Zm9vYmFyQmF6UXV4MTIzNDU2Nzg5MEFCQw==/y",                # long base64-looking segment
    "https://a.com/x?id=Zm9vYmFyQmF6UXV4MTIzNDU2Nzg5MEFCQw==", "https://a.com/x?id=" + "a1b2c3d4" * 4,                             # a long hex / base64 query VALUE alone
    "https://a.com/x?id=987654321", "https://a.com/x?page=2&sort=asc", "https://a.com/x?monkey=1&keyword=2&keys=3",            # 9 digits; names that only contain a listed word
    "https://a.com/x#section-2", "https://a.com/@user/page", "https://a.com/x?q=a@", "https://a.com/x/12345678901234",          # '@' without word chars on both sides; digits in the path
    "https://news.example.com/world/2026/11/markets-rally-as-investors-weigh-the-latest-data",
    "https://a.com/products/blue-widget-3000", "https://a.com/a" * 3, "https://a.com/" + "abcdefghij" * 3,
])
def test_pii_clean_urls_kept(url):
    assert b.pii_reason(url) is None


def test_blocklist():
    for d in ["github.io", "foo.github.io", "blogspot.com", "myblog.blogspot.in", "x.wixsite.com", "pages.dev", "cloudfront.net", "my.canva.site", "s3.amazonaws.com"]:
        assert b.is_blocked(d), d
    for d in ["bbc.com", "netlifyx.com", "agithub.io", "example.org", "mediumsized.com"]:
        assert not b.is_blocked(d), d


# ------------------------------------------------------------------------------------------------ A: bare
def test_bare(tmp_path):
    urls = make_urls(tmp_path)
    doms = [f"top{i}.com" for i in range(1, 5001)] + ["old-a.com", "www.sub.example.com", "keep1.org", "keep2.org", "old-b.org", "keep3.net"]
    tr = make_tranco(tmp_path, doms)   # old-a.com is rank 5001, keep*.. ranks 5002..5006 (ranks 5000-100000 are used)
    out = tmp_path / "out"
    r = b.build_bare(tr, urls, str(out), DAY, lo=5000, hi=100000, n=3, seed=1)
    df = read(out / "benign_bare.csv")
    assert list(df.columns) == b.COLUMNS and len(df) == 3 == r["written"]
    assert (df["collected_on"] == DAY).all() and df["url"].str.fullmatch(r"https://[a-z0-9.-]+").all()
    assert (df["url"] == "https://" + df["registered_domain"]).all()
    assert not ({"old-a.com", "old-b.org", "www.sub.example.com"} & set(df["registered_domain"]))
    assert df["registered_domain"].map(lambda d: int(d[3:-4]) >= 5000 if d.startswith("top") else True).all()   # ranks below 5000 never used
    assert r["drops"]["not a registered domain"] == 1 and r["drops"]["in urls.csv or another output file"] == 2
    again = b.build_bare(tr, urls, str(tmp_path / "out2"), DAY, lo=5000, hi=100000, n=3, seed=1)
    assert read(tmp_path / "out2" / "benign_bare.csv")["url"].tolist() == df["url"].tolist(), "same seed, same draw"


def test_bare_header_line_and_date_rule(tmp_path):
    urls = make_urls(tmp_path)
    tr = make_tranco(tmp_path, [f"d{i}.com" for i in range(1, 30)], header=True)
    b.build_bare(tr, urls, str(tmp_path / "o"), DAY, lo=1, hi=100, n=5)
    assert len(read(tmp_path / "o" / "benign_bare.csv")) == 5
    with pytest.raises(SystemExit):
        b.build_bare(tr, urls, str(tmp_path / "o2"), "2026-10-09", lo=1, hi=100, n=5)
    assert not (tmp_path / "o2").exists()


# ------------------------------------------------------------------------------------------------ B: phishing
def make_links(tmp_path, lines):
    p = tmp_path / "links.txt"
    p.write_text("\n".join(lines) + "\n")
    return str(p)


def test_phishing(tmp_path):
    urls = make_urls(tmp_path)
    lines = ["# comment", "ftp://x.com/a", "not a url", "evil.com/bare-no-scheme",
             "http://bad1.com/a", "http://bad1.com/b", "http://sub.bad1.com/c", "https://bad1.com/d", "http://bad1.com/e",     # 5 for one domain
             "http://old-a.com/login", "http://x.pages.dev/z",                                                               # in urls.csv
             "http://bad2.net/reset?token=1", "http://bad2.net/ok1", "http://bad3.org/x?e=a%40b.co",
             "http://192.0.2.7/x", "http://192.0.2.7/y", "HTTPS://Bad4.COM/Path"]
    f = make_links(tmp_path, lines)
    day = "2026-11-12"
    t = pd.Timestamp(day).timestamp()
    os.utime(f, (t, t))
    out = tmp_path / "out"
    r = b.build_phishing(f, urls, str(out), per_domain=3)
    df = read(out / "phishing.csv")
    assert r["collected_on"] == day and (df["collected_on"] == day).all()
    assert df.groupby("registered_domain").size().max() <= 3 and (df.groupby("registered_domain").size()["bad1.com"] == 3)
    assert not df["url"].str.contains("old-a.com|pages.dev|token|ftp:|comment").any() and "bad3.org" not in set(df["registered_domain"])
    assert set(df["registered_domain"]) == {"bad1.com", "bad2.net", "192.0.2.7", "bad4.com"}
    assert df["url"].str.match(r"(?i)https?://").all()
    assert r["drops"]["pii"] == 2 and r["drops"]["domain in urls.csv or another file"] == 2
    assert r["drops"]["pii by reason"] == {"query-param": 1, "email": 1}


def test_phishing_collected_on_must_be_later_than_pull(tmp_path):
    urls = make_urls(tmp_path)
    f = make_links(tmp_path, ["http://bad.com/a"])
    t = pd.Timestamp("2026-10-01").timestamp()
    os.utime(f, (t, t))
    with pytest.raises(SystemExit):
        b.build_phishing(f, urls, str(tmp_path / "o"))
    b.build_phishing(f, urls, str(tmp_path / "o"), collected_on="2026-11-12")
    assert len(read(tmp_path / "o" / "phishing.csv")) == 1


def test_phishing_max_rows_and_seed(tmp_path):
    urls = make_urls(tmp_path)
    f = make_links(tmp_path, [f"http://bad{i}.com/p{j}" for i in range(50) for j in range(5)])
    b.build_phishing(f, urls, str(tmp_path / "o1"), collected_on="2026-11-12", max_rows=20, seed=3)
    b.build_phishing(f, urls, str(tmp_path / "o2"), collected_on="2026-11-12", max_rows=20, seed=3)
    a, a2 = read(tmp_path / "o1" / "phishing.csv"), read(tmp_path / "o2" / "phishing.csv")
    assert len(a) == 20 and a["url"].tolist() == a2["url"].tolist()
    assert a.groupby("registered_domain").size().max() <= 3


# ------------------------------------------------------------------------------------------------ C: Common Crawl
def good(dom, n=5):
    return [f"https://{dom}/articles/story-{i}" for i in range(n)]


def run_path(tmp_path, stub, doms, out=None, **kw):
    urls = make_urls(tmp_path)
    tr = make_tranco(tmp_path, doms)
    cl, clk = client(tmp_path, stub)
    params = dict(lo=1, hi=100000, seed=7, min_rows=6, min_domains=2, max_tried=50, say=lambda *_: None)
    params.update(kw)
    r = b.build_path(cl, tr, urls, str(out or tmp_path / "out"), **params)
    return r, cl, clk


def test_path_filters_caps_and_columns(tmp_path):
    cdx = {
        "site1.com": good("site1.com", 6) + ["https://site1.com/", "https://site1.com", "https://www.other.com/a/b", "https://site1.com/" + "x" * 250,
                                              "https://site1.com/u?token=1", "https://site1.com/e/" + "9f" * 20, "ftp://site1.com/a", "https://site1.com/reset/password"],
        "site2.org": good("site2.org", 2),
        "site3.net": ["https://site3.net/", "https://sub.site3.net/blog/post-1"],    # sub.site3.net has registered domain site3.net: kept
        "old-a.com": good("old-a.com"),                                             # in urls.csv: never queried
        "foo.github.io": good("foo.github.io"), "github.io": good("github.io"),     # blocklist: never queried
    }
    stub = Stub(cdx)
    r, cl, _ = run_path(tmp_path, stub, ["site1.com", "site2.org", "site3.net", "old-a.com", "github.io", "none.com"], min_rows=100, min_domains=100)
    df = read(tmp_path / "out" / "benign_path.csv")
    assert list(df.columns) == b.COLUMNS
    assert df.groupby("registered_domain").size().max() <= 3
    assert set(df["registered_domain"]) == {"site1.com", "site2.org", "site3.net"}
    assert (df["collected_on"] == "2026-10-20").all() and (df["source"] == "commoncrawl:CC-MAIN-2026-40").all()   # 'from' of the newest crawl
    assert len(df[df.registered_domain == "site2.org"]) == 2 and len(df[df.registered_domain == "site1.com"]) == 3
    assert (df[df.registered_domain == "site3.net"]["url"] == "https://sub.site3.net/blog/post-1").all()
    for u in df["url"]:
        assert len(u) <= 200 and b.pii_reason(u) is None
        assert c.parse(u)[1] in set(df["registered_domain"]) and urlsplit_path(u)
    queried = " ".join(stub.calls)
    assert "old-a.com" not in queried and "github.io" not in queried, "excluded domains must never be queried"
    assert r["url_drops"]["too long"] == 1 and r["url_drops"]["other domain or unparseable"] >= 2 and r["url_drops"]["no path"] >= 2
    assert not r["reached_target"]


def urlsplit_path(u):
    from urllib.parse import urlsplit
    return bool(urlsplit(u).path.strip("/"))


def test_path_query_shape_and_only_commoncrawl_host(tmp_path):
    stub = Stub({"site1.com": good("site1.com")})
    run_path(tmp_path, stub, ["site1.com", "site2.org"])
    assert stub.calls[0] == f"https://{b.CC_HOST}/collinfo.json"
    q = stub.calls[1]
    assert q.startswith(f"https://{b.CC_HOST}/CC-MAIN-2026-40-index?")
    for part in ["url=site1.com%2F%2A", "output=json", "filter=status%3A200", "filter=mime%3Atext%2Fhtml", "limit=30"]:
        assert part in q, part
    from urllib.parse import urlsplit
    assert {urlsplit(u).hostname for u in stub.calls} == {b.CC_HOST}


def test_host_guard_and_no_redirects(tmp_path):
    with pytest.raises(ValueError):
        b.real_open("https://example.com/x", {}, 1)                     # raises before any socket
    for bad in ["http://index.commoncrawl.org/x", "https://index.commoncrawl.org.evil.com/x", "https://user@index.commoncrawl.org/x",
                "https://index.commoncrawl.org:8443/x", "https://phish.example/a"]:
        with pytest.raises(ValueError):
            b.check_allowed(bad)
    b.check_allowed("https://index.commoncrawl.org/CC-MAIN-2026-40-index?url=a.com")
    assert b._NoRedirect().redirect_request(None, None, 302, "Found", {}, "https://evil.example") is None
    # a collinfo entry pointing anywhere else is refused, and the sampled site itself is never asked
    stub = Stub(collinfo=[{"id": "CC-MAIN-2026-40", "cdx-api": "https://evil.example/index", "from": "2026-10-20", "to": "2026-11-01"}])
    cl, _ = client(tmp_path, stub)
    with pytest.raises(ValueError):
        b.pick_crawl(cl)
    assert all(b.CC_HOST in u for u in stub.calls)


def test_crawl_date_must_be_later_than_pull(tmp_path):
    old = [{"id": "CC-MAIN-2026-30", "cdx-api": f"https://{b.CC_HOST}/CC-MAIN-2026-30-index", "from": "2026-07-01", "to": "2026-10-09T12:00:00"}]
    stub = Stub(collinfo=old)
    with pytest.raises(SystemExit):
        run_path(tmp_path, stub, ["site1.com"])
    assert len(stub.calls) == 1, "only collinfo was requested; no domain query before the date check"
    r, *_ = run_path(sub(tmp_path, "x"), Stub({"site1.com": good("site1.com")}, collinfo=old), ["site1.com"], date_field="to", collected_on="2026-11-02")
    assert r["collected_on"] == "2026-11-02"


def test_cache_means_rerun_costs_no_requests(tmp_path):
    stub = Stub({"site1.com": good("site1.com"), "site2.org": good("site2.org")})
    r1, cl1, _ = run_path(tmp_path, stub, ["site1.com", "site2.org", "site3.net"], min_rows=100, min_domains=100)
    n = len(stub.calls)
    assert n == 1 + 3 and r1["requests"] == 4
    stub2 = Stub({})
    r2, cl2, _ = run_path(tmp_path, stub2, ["site1.com", "site2.org", "site3.net"], min_rows=100, min_domains=100)
    assert stub2.calls == [] and r2["requests"] == 0 and r2["cache_hits"] == 4
    assert read(tmp_path / "out" / "benign_path.csv")["url"].nunique() == r2["written"] == r1["written"]
    cached = json.loads(next((tmp_path / "cache").glob("CC-MAIN-2026-40__prefix__site3.net.json")).read_text())
    assert cached["status"] == 404, "no captures is cached too"


def test_rate_limit_one_request_per_second(tmp_path):
    stub = Stub({f"s{i}.com": good(f"s{i}.com") for i in range(6)})
    r, cl, clk = run_path(tmp_path, stub, [f"s{i}.com" for i in range(6)], min_rows=1000, min_domains=1000)
    assert cl.requests == 7
    assert clk.t >= 6 * 1.0 - 1e-9, "7 requests need at least 6 seconds between first and last"
    assert all(s <= 1.0 + 1e-9 for s in clk.sleeps)


def test_retry_with_backoff_then_success(tmp_path):
    stub = Stub({"site1.com": good("site1.com")}, raise_for={"site1.com": 2})
    r, cl, clk = run_path(tmp_path, stub, ["site1.com"], min_rows=1, min_domains=1)
    assert r["written"] == 3 and cl.requests == 1 + 3
    assert 2.0 in clk.sleeps and 4.0 in clk.sleeps


def test_failed_domain_is_skipped_and_five_in_a_row_stops(tmp_path):
    stub = Stub({"site2.org": good("site2.org")}, raise_for={"site1.com": 99})
    r, *_ = run_path(tmp_path, stub, ["site1.com", "site2.org"], min_rows=100, min_domains=100)
    assert r["fetch_failed"] == 1 and r["written"] == 3 and r["stopped"] is None
    stub = Stub({}, raise_for={f"bad{i}.com": 99 for i in range(8)})
    r, *_ = run_path(sub(tmp_path, "z"), stub, [f"bad{i}.com" for i in range(8)], min_rows=100, min_domains=100)
    assert r["stopped"] and "5 domains in a row" in r["stopped"]


@pytest.mark.parametrize("code", [429, 503])
def test_429_503_stop_clearly_keep_partial_and_do_not_cache(tmp_path, code):
    stub = Stub({"site1.com": good("site1.com")}, status_for={"site2.org": code})
    r, cl, _ = run_path(tmp_path, stub, ["site1.com", "site2.org", "site3.net"], min_rows=100, min_domains=100)
    assert r["stopped"] and str(code) in r["stopped"]
    assert f"site2.org" in stub.calls[-1], "the overload answer is the last request made; nothing is sent after it"
    seen_site1 = any("url=site1.com" in u for u in stub.calls)
    assert len(read(tmp_path / "out" / "benign_path.csv")) == (3 if seen_site1 else 0), "what was found before the stop is written"
    assert not list((tmp_path / "cache").glob("*site2.org*")), "an overload answer is never cached"


def test_stops_at_target_and_at_max_tried_and_never_pads(tmp_path):
    doms = [f"s{i}.com" for i in range(40)]
    cdx = {d: good(d) for d in doms}
    r, *_ = run_path(tmp_path, Stub(cdx), doms, min_rows=9, min_domains=3, max_tried=40)
    assert r["reached_target"] and r["tried"] == 3 and r["written"] == 9, "stops as soon as both targets are met"
    r, *_ = run_path(sub(tmp_path, "m"), Stub(cdx), doms, out=tmp_path / "m" / "out", min_rows=1000, min_domains=1000, max_tried=5)
    assert r["tried"] == 5 and not r["reached_target"] and r["written"] == 15
    df = read(tmp_path / "m" / "out" / "benign_path.csv")
    assert len(df) == 15 and all(urlsplit_path(u) for u in df["url"]), "short of target: write what was found, no bare URLs"


def test_candidates_exclude_other_output_files(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    pd.DataFrame({"url": ["https://site1.com"], "collected_on": DAY, "source": "t", "registered_domain": "site1.com"}).to_csv(out / "benign_bare.csv", index=False)
    pd.DataFrame({"url": ["http://site2.org/x"], "collected_on": DAY, "source": "t", "registered_domain": "site2.org"}).to_csv(out / "phishing.csv", index=False)
    stub = Stub({d: good(d) for d in ["site1.com", "site2.org", "site3.net"]})
    run_path(tmp_path, stub, ["site1.com", "site2.org", "site3.net"], out=out, min_rows=100, min_domains=100)
    q = " ".join(stub.calls)
    assert "site3.net" in q and "site1.com" not in q and "site2.org" not in q
    assert set(read(out / "benign_path.csv")["registered_domain"]) == {"site3.net"}


def test_match_domain_mode_uses_matchtype(tmp_path):
    stub = Stub({})
    run_path(tmp_path, stub, ["site1.com"], match="domain")
    assert "matchType=domain" in stub.calls[1] and "url=site1.com&" in stub.calls[1]


# ------------------------------------------------------------------------------------------------ B2: supplementary
def test_supplementary(tmp_path):
    urls = make_urls(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    pd.DataFrame({"url": ["http://in-phish.com/x"], "collected_on": DAY, "source": "t", "registered_domain": "in-phish.com"}).to_csv(out / "phishing.csv", index=False)
    pd.DataFrame({"url": ["https://in-bare.org"], "collected_on": DAY, "source": "t", "registered_domain": "in-bare.org"}).to_csv(out / "benign_bare.csv", index=False)
    rows = [("http://old-a.com/p", "0"), ("http://in-phish.com/p", "0"), ("http://in-bare.org/p", "0"), ("https://legit.com/p", "1"),
            ("ftp://zz.com/p", "0"), ("http://tok.com/?token=1", "0")]
    rows += [(f"http://p{i % 10}.com/path{i}", "0") for i in range(60)]
    f = tmp_path / "phiusiil.csv"
    pd.DataFrame(rows, columns=["URL", "label"]).to_csv(f, index=False)
    r = b.build_supplementary(str(f), urls, str(out), per_domain=3, max_rows=3000, seed=1)
    df = read(out / b.SUPPLEMENTARY)
    assert list(df.columns) == b.SUPP_COLUMNS and "collected_on" not in df.columns
    assert (df["collection_window"] == "2022-03-01..2023-05-31").all()
    assert set(df["registered_domain"]) == {f"p{i}.com" for i in range(10)} and df.groupby("registered_domain").size().max() == 3
    assert not df["url"].str.contains("legit|old-a|in-phish|in-bare|zz.com|token").any()
    b.build_supplementary(str(f), urls, str(out), per_domain=3, max_rows=7, seed=1)
    assert len(read(out / b.SUPPLEMENTARY)) == 7


def test_checker_supplementary_is_optional_disjoint_only_not_counted(tmp_path):
    d, u = make_complete(tmp_path)
    lines, ok = c.check(str(d), str(u))
    assert ok and any("supplementary" in x and "not present" in x for x in lines)
    pd.DataFrame({"url": [f"http://supp{i}.net/x" for i in range(5)], "source": "s", "registered_domain": "x", "collection_window": b.SUPP_WINDOW}).to_csv(d / b.SUPPLEMENTARY, index=False)
    lines, ok = c.check(str(d), str(u))
    assert ok, "\n".join(lines)   # 5 rows would be far below any minimum: it is not counted
    for bad in ["http://old-a.com/x", "http://ph0.bad-sites.net/y", "https://good0.org/z", "https://plain0.io/q"]:
        pd.DataFrame({"url": ["http://supp1.net/x", bad]}).to_csv(d / b.SUPPLEMENTARY, index=False)
        lines, ok = c.check(str(d), str(u))
        assert not ok and any(x.startswith("FAIL") and "supplementary" in x or x.startswith("FAIL") and b.SUPPLEMENTARY in x for x in lines), bad


def make_complete(tmp_path, day="2026-11-17"):
    urls = pd.DataFrame({"reg_domain": ["old-a.com", "old-b.org"], "date_added": ["2026-10-09", "2026-10-05"]})
    urls.to_csv(tmp_path / "urls.csv", index=False)
    d = tmp_path / "fresh"
    d.mkdir()
    pd.DataFrame({"url": [f"http://ph{i}.bad-sites.net/login/x{i}" for i in range(800)]}).assign(collected_on=day).to_csv(d / "phishing.csv", index=False)
    pd.DataFrame({"url": [f"https://good{i}.org/articles/{i}" for i in range(1500)]}).assign(collected_on=day).to_csv(d / "benign_path.csv", index=False)
    pd.DataFrame({"url": [f"https://plain{i}.io" for i in range(1500)]}).assign(collected_on=day).to_csv(d / "benign_bare.csv", index=False)
    return d, tmp_path / "urls.csv"


# ------------------------------------------------------------------------------------------------ D: seal, and the whole chain
def test_seal(tmp_path):
    d, u = make_complete(tmp_path)
    meta = b.seal(str(d), today="2026-11-20")
    s = json.loads((d / "SEALED.json").read_text())
    assert s["frozen_model_sha256"] == "53c97b658cdd7a9c16a513ddd5dad38725f390bd9f27f65a07dd6c8be18889c0" and s["sealed_on"] == "2026-11-20"
    assert set(s["files"]) == set(b.OUT.values()) and s["supplementary"] is None
    assert s["files"]["phishing.csv"]["sha256"] == b.sha256_file(str(d / "phishing.csv")) and s["files"]["benign_bare.csv"]["path_share"] == 0.0
    assert s["files"]["benign_path.csv"]["path_share"] == 1.0 and s["files"]["benign_path.csv"]["rows"] == 1500
    with pytest.raises(SystemExit):
        b.seal(str(d))
    pd.DataFrame({"url": ["http://s.net/x"], "source": "s", "registered_domain": "s.net", "collection_window": b.SUPP_WINDOW}).to_csv(d / b.SUPPLEMENTARY, index=False)
    s = b.seal(str(d), today="2026-11-20", reseal=True)
    assert s["supplementary"]["gate"] is False and s["supplementary"]["report_label"] == "supplementary, not a gate"
    (d / "benign_bare.csv").unlink()
    with pytest.raises(SystemExit):
        b.seal(str(d), reseal=True)


def test_end_to_end_passes_the_checker(tmp_path, capsys):
    urls = make_urls(tmp_path)
    raw = tmp_path / "raw"
    raw.mkdir()
    doms = [f"w{i}.com" for i in range(1, 12001)] + ["old-a.com", "old-b.org"]
    tr = make_tranco(tmp_path, doms)
    links = make_links(tmp_path, [f"http://ph{i}.evil-{i % 400}.xyz/login/{i}" for i in range(2000)] + ["http://old-a.com/x"])
    t = pd.Timestamp("2026-11-15").timestamp()
    os.utime(links, (t, t))
    phi = tmp_path / "phi.csv"
    pd.DataFrame([(f"http://supp{i}.top/a{i}", "0") for i in range(50)] + [("https://fine.com/x", "1")], columns=["URL", "label"]).to_csv(phi, index=False)
    out = str(tmp_path / "out")
    base = ["--dir", out, "--urls", urls, "--raw", str(raw), "--seed", "5"]
    assert b.main(base + ["bare", "--tranco", tr, "--n", "1600"]) == 0
    assert b.main(base + ["phishing", "--links", links]) == 0
    stub = Stub({f"w{i}.com": good(f"w{i}.com", 4) for i in range(1, 12001)})
    clk = Clock()
    cl = b.CdxClient(str(raw / "cdx_cache"), opener=stub, sleep=clk.sleep, clock=clk.now)
    r = b.build_path(cl, tr, urls, out, seed=5, say=lambda *_: None)
    assert r["reached_target"] and r["written"] >= 1600 and r["domains"] >= 500
    assert b.main(base + ["supplementary", "--phiusiil", str(phi)]) == 0
    assert b.main(base + ["seal"]) == 0
    printed = capsys.readouterr().out
    assert "run tools/check_fresh_url_eval.py next" in printed
    lines, ok = c.check(out, urls)
    assert ok, "\n".join(lines)
    assert {urlparse_host(u) for u in stub.calls} == {b.CC_HOST}


def urlparse_host(u):
    from urllib.parse import urlsplit
    return urlsplit(u).hostname
