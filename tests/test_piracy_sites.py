"""Well-known piracy sites found by name inside an address (decision D61). Strings only: nothing here is opened, resolved or looked up."""
import json
import os
from pathlib import Path
import sys

os.environ.setdefault("TLDEXTRACT_CACHE", "")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
import pytest
from fastapi.testclient import TestClient
from shield.api import main as api
from shield.config import PIRACY_SITES_PATH
from shield.contracts import LEVEL_RANK, Effect, Evidence, Level, LinkInfo, Report
from shield.core.report import to_report
from shield.core.router import analyse
from shield.links import piracy
from shield.links.piracy import piracy_site
from test_api import network_gate

DATA = json.loads(PIRACY_SITES_PATH.read_text(encoding="utf-8"))
STEMS = [(site["name"], s["stem"], s["mode"]) for site in DATA["sites"] for s in site["stems"]]
NORMAL = [(name, stem) for name, stem, mode in STEMS if mode == "normal"]
STRICT = [(name, stem) for name, stem, mode in STEMS if mode == "strict"]


class Ranks:
    """A stand-in for LinkLists: only the Tranco rank is read."""
    def __init__(self, ranks=None, has_tranco=True):
        self.ranks, self.has_tranco = ranks or {}, has_tranco

    def tranco_rank(self, reg):
        return self.ranks.get(reg)


def name(host, **kw):
    hit = piracy_site(f"https://{host}/", Ranks(**kw))
    return hit and hit["name"]


def test_catalog_is_well_formed():
    assert "UNVERIFIED" in DATA["own_domains_note"]
    assert len({stem for _, stem, _ in STEMS}) == len(STEMS)
    assert {mode for *_, mode in STEMS} == {"normal", "strict"}
    assert {site["category"] for site in DATA["sites"]} == {"indian", "global_torrent", "global_streaming"}
    assert all(stem == stem.lower() and stem.isalnum() for _, stem, _ in STEMS)
    assert {"yts", "yify", "1337x", "123movies", "piratebay", "skymovieshd", "eztv"} <= {stem for _, stem in STRICT}


@pytest.mark.parametrize("site,stem,mode", STEMS)
def test_every_stem_matches_its_mirrors(site, stem, mode):
    for host in (f"{stem}.com", f"{stem}.foo", f"7{stem}.ms", f"{stem}2.vip", f"ww4.{stem}.lol", f"new.{stem}.ink", f"{stem}-proxy.org",
                 f"unblock-{stem}.wiki", f"{stem}.co.in", f"{stem}.blogspot.com", f"www1.{stem.upper()}.CYOU"):
        assert name(host) == site, host


@pytest.mark.parametrize("site,stem", NORMAL)
def test_normal_stems_match_glued_filler_and_a_whole_hyphen_piece(site, stem):
    for host in (f"new{stem}.com", f"{stem}proxy.com", f"{stem}-telugu.com", f"watch-{stem}.com", f"watch-7{stem}-online.com"):
        assert name(host) == site, host


@pytest.mark.parametrize("site,stem", STRICT)
def test_strict_stems_are_exact(site, stem):
    for host in (f"new{stem}.com", f"{stem}proxy.com", f"{stem}-telugu.com", f"watch-{stem}.com"):
        assert name(host) is None, host


@pytest.mark.parametrize("site,stem", NORMAL)
def test_normal_stems_accept_hd_joined_to_the_name(site, stem):
    for host in (f"{stem}hd.com", f"hd{stem}.in", f"7{stem}hd.vip", f"{stem}hd2.lol", f"new{stem}hd.ink", f"{stem}hd-telugu.com", f"ww4.{stem}hd.foo"):
        assert name(host) == site, host
    for host in (f"{stem}hdfans.com", f"my{stem}hd.com", f"{stem}hds.com"):   # still no match inside a longer word
        assert name(host) is None, host


@pytest.mark.parametrize("site,stem", STRICT)
def test_strict_stems_do_not_accept_hd(site, stem):
    for host in (f"{stem}hd.com", f"hd{stem}.com", f"{stem}hd2.com", f"{stem}-hd.com", f"hd-{stem}.com", f"www.{stem}hd.org"):
        assert name(host) is None, host


def test_hd_alone_or_beside_an_ordinary_word_is_no_match():
    for host in ("hd.com", "movieshd.com", "hdmovies.com", "tamilhd.com", "filmyhd.com", "ytshd.com", "jalshamovieshd.com"):
        assert name(host) is None, host


@pytest.mark.parametrize("site,stem,mode", STEMS)
def test_no_match_inside_a_longer_word(site, stem, mode):
    for host in (f"a{stem}.com", f"{stem}a.com", f"my{stem}fans.com", f"www.a{stem}a.org"):
        assert name(host) in (None, *(other for other, longer, _ in STEMS if longer in (f"a{stem}", f"{stem}a"))), host


@pytest.mark.parametrize("site,stem", STRICT)
def test_strict_stems_skip_popular_sites_that_are_not_the_brands_own(site, stem):
    assert name(f"{stem}.example", ranks={f"{stem}.example": 100_000}) is None
    assert name(f"{stem}.example", ranks={f"{stem}.example": 100_001}) == site
    assert name(f"{stem}.example", has_tranco=False) is None   # no popularity list: no guess


def test_own_domains_match_whatever_their_rank():
    for site in DATA["sites"]:
        for domain in site["own_domains"]:
            assert name(domain, ranks={domain: 500}) == site["name"], domain
            assert name(domain, has_tranco=False) == site["name"], domain


def test_the_owners_choices_after_the_first_tranco_run():
    added = {"1337x.la": "1337x", "1337x.tw": "1337x", "x1337x.cc": "1337x", "katcr.to": "Kickass Torrents", "skymovieshd.clinic": "SkymoviesHD"}
    for domain, site in added.items():
        assert name(domain, ranks={domain: 500}) == site, domain
    for domain in ("yts.gg", "yts.pw"):   # left out on purpose: three letters, and popular
        assert name(domain, ranks={domain: 500}) is None, domain
    assert name("yts.co.jp") is None and name("yts.co.in") == "YTS/YIFY"


def test_normal_stems_ignore_popularity():
    assert name("movierulz.com", ranks={"movierulz.com": 500}) == "Movierulz"
    assert name("movierulz.com", has_tranco=False) == "Movierulz"


def test_a_stems_own_digits_and_hyphen_variants():
    assert name("0123movies.com") == name("123-movies.lol") == "123movies"
    assert name("11337x.foo") == "1337x"
    assert name("tamil-mv.ink") == "TamilMV"
    assert name("the-pirate-bay.wiki") == "The Pirate Bay"
    for host in ("movies.com", "x.com", "1337.com", "123.com", "4u.com", "starhd.com", "7star.com"):
        assert name(host) is None, host


def test_punycode_is_decoded():
    fake = "mоvierulz"   # Cyrillic o
    assert name(fake + ".com") == "Movierulz"
    assert name(fake.encode("idna").decode() + ".com") == "Movierulz"
    assert name("xn--movierulz-zzzzzzzz.com") is None   # does not decode: not readable text


def test_only_the_host_is_read():
    for url in ("https://example.com/movierulz", "https://example.com/?q=movierulz.com", "https://movierulz@example.com/", "", "http://["):
        assert piracy_site(url, Ranks()) is None, url
    for host in ("127.0.0.1", "movierulz.gov.in", "movierulz.sbi"):   # an IP address; names only a government or a brand can register
        assert name(host) is None, host


def test_the_allowlist_always_wins():
    assert "UNVERIFIED" in DATA["allow_note"]
    assert len(DATA["allow"]) == 28
    for entry in DATA["allow"]:
        domain = entry["domain"]
        assert name(domain) is None and name(f"movierulz.{domain}") is None and name(f"www.yts.{domain}") is None, domain
        assert name(f"movierulz.not{domain}") == "Movierulz", domain   # the domain or a subdomain of it, not a longer name


# ------------------------------------------------------------ the Link check and the extension page check
TITLE = "This address matches Movierulz, a well-known piracy site."


@pytest.fixture(scope="module")
def client():
    with TestClient(api.app, client=("127.0.0.1", 50000)) as c:
        yield c


def check(c, kind, text, **extra):
    with network_gate() as attempts:
        response = c.post("/api/check", json={"kind": kind, "text": text, **extra})
    assert attempts == [] and response.status_code == 200, response.text
    report = response.json()
    report["meta"].pop("ms")
    return report


def found(report):
    return [e for child in report["children"] for e in child["evidence"] if e["id"] == piracy.EVIDENCE_ID]


@pytest.mark.parametrize("address", ["https://7movierulz.ms/", "ww4.movierulz.vip", "https://movierulz.pages.dev/film?id=2", "hxxps://movierulz[.]foo"])
def test_the_link_check_warns_and_names_the_site(client, address):
    report = check(client, "auto", address)   # what the Link tab sends
    assert report["input"] == "link" and report["level"] == "suspicious" and report["children"][0]["level"] == "suspicious"
    assert TITLE in report["reasons"] and 30 <= report["risk_score"] <= 69
    (e,) = found(report)
    assert (e["title"], e["tag"], e["effect"], e["module"]) == (TITLE, "Piracy site", "caution", "links")
    assert e["detail"] == ("Such sites often carry malicious ads, fake download buttons and harmful app files. "
                           "This is a warning sign, not proof that the page is harmful.")
    assert "illegal" not in (e["title"] + e["detail"]).lower()


def test_the_link_check_warns_on_an_hd_mirror_but_not_for_a_strict_name(client):
    report = check(client, "auto", "https://movierulzhd.foo/")
    assert report["level"] == "suspicious" and TITLE in report["reasons"] and len(found(report)) == 1
    assert not found(check(client, "auto", "https://ytshd.foo/"))


# ------------------------------------------------------------ the "flix" names (decision D66): nine named sites, no general "ends in flix" rule
FLIX = [("BollyFlix", "bollyflix", "normal"), ("9xflix", "9xflix", "normal"), ("MoviesFlix", "moviesflix", "normal"), ("MoviesFlix", "themoviesflix", "normal"),
        ("PelisFlix", "pelisflix", "normal"), ("MyFlixer", "myflixer", "normal"), ("MyFlixer", "myflixerz", "normal"), ("Flixtor", "flixtor", "normal"),
        ("Braflix", "braflix", "normal"), ("SFlix", "sflix", "strict"), ("BFlix", "bflix", "strict")]
FLIX_MIRRORS = [("https://bollyflix.vote", "BollyFlix"), ("https://9xflix.foo/", "9xflix"), ("https://moviesflix-hub.ink/", "MoviesFlix"),
                ("https://themoviesflix.rsvp/", "MoviesFlix"), ("https://pelisflix2.lol/", "PelisFlix"), ("https://ww4.myflixer.cyou/", "MyFlixer"),
                ("https://myflixerz.wiki/film?id=2", "MyFlixer"), ("https://flixtor-proxy.ink/", "Flixtor"), ("https://braflix2.cyou/", "Braflix"),
                ("https://sflix2.rsvp/", "SFlix"), ("https://ww4.bflix.rsvp/", "BFlix")]
FLIX_ORDINARY = """netflix.com netflix.net flix.com flixbus.com flixcart.com flixster.com flix360.com studyflix.de shopflix.gr ertflix.gr iflix.com pureflix.com
passionflix.com popcornflix.com indieflix.com hireflix.com stlflix.com cineflix.com.br newsflix.at news-flix.com newbflix.com""".split()
FLIX_LEFT_OUT = ["pobreflix.sale", "wiflix.tv", "theflixer.sx"]   # on purpose: no solid public record was found


def test_the_flix_names_are_the_nine_the_owner_picked():
    sites = [site for site in DATA["sites"] if "flix" in site["name"].lower() and site["name"] != "FlixHQ"]
    assert [(site["name"], s["stem"], s["mode"]) for site in sites for s in site["stems"]] == FLIX
    assert all(site["own_domains"] == [] for site in sites)


@pytest.mark.parametrize("address,site", FLIX_MIRRORS)
def test_the_link_check_warns_on_a_flix_mirror(client, address, site):
    report = check(client, "auto", address)
    title = piracy.TITLE.format(site)
    assert report["level"] == "suspicious" == report["children"][0]["level"] and 30 <= report["risk_score"] <= 69
    assert title in report["reasons"] and [e["title"] for e in found(report)] == [title]


@pytest.mark.parametrize("host", FLIX_ORDINARY + FLIX_LEFT_OUT)
def test_ordinary_flix_names_are_not_matched(client, monkeypatch, host):
    for shown in (host, f"www.{host}"):
        assert name(shown) is None, shown   # no rank given, so the strict top-100k rule is not what holds it back
    with_rule = check(client, "auto", f"https://{host}/")
    monkeypatch.setattr(piracy, "apply", lambda report: None)
    assert with_rule == check(client, "auto", f"https://{host}/") and not found(with_rule)


def test_every_site_name_fits_the_title():
    for site in DATA["sites"]:
        Evidence(id=piracy.EVIDENCE_ID, module="links", effect=Effect.CAUTION, title=piracy.TITLE.format(site["name"]), tag=piracy.TAG)


def test_the_extension_page_check_gets_the_link_checks_answer(client):
    page = check(client, "link", "https://7movierulz.ms/")   # extension/worker.js checkPage: link(`https://${hostname}/`)
    assert page == check(client, "auto", "https://7movierulz.ms/")
    assert TITLE in page["reasons"] and page["level"] == "suspicious"


def test_a_higher_verdict_is_kept_and_the_match_is_an_extra_reason(client):
    report = check(client, "link", "https://movierulz-sbi.top/")
    assert report["level"] == "likely_scam" == report["children"][0]["level"] and report["risk_score"] >= 70
    assert len(report["reasons"]) == 3 and report["reasons"][-1] == TITLE and "SBI" in report["reasons"][0]


def bare(level, reasons=(), evidence=(), risk=None, url="https://movierulz.com/"):
    link = LinkInfo(url=url, host="movierulz.com", shown_host="movierulz.com", owner="movierulz.com", shortener=False, expandable=False)
    return Report(module="messages", input="link", level=level, reasons=list(reasons), risk_score=risk,
                  children=[Report(module="links", level=level, evidence=list(evidence), link=link)])


@pytest.mark.parametrize("level,risk", [(Level.CANT_JUDGE, None), (Level.NO_WARNING_SIGNS, 0), (Level.PROMOTIONAL, 12), (Level.SUSPICIOUS, 44), (Level.LIKELY_SCAM, 81)])
def test_suspicious_is_the_ceiling_and_nothing_is_lowered(level, risk):
    report = bare(level, ["first", "second", "third"], risk=risk)
    piracy.apply(report)
    want = Level.LIKELY_SCAM if level == Level.LIKELY_SCAM else Level.SUSPICIOUS
    assert report.level == want == report.children[0].level
    assert report.risk_score == (risk if level in (Level.SUSPICIOUS, Level.LIKELY_SCAM) else 30)
    assert TITLE in report.reasons and len(report.reasons) <= 3
    assert LEVEL_RANK[report.level] >= LEVEL_RANK.get(level, 0)
    Report.model_validate(report.model_dump())


def test_popularity_does_not_reassure_on_a_match():
    popular = Evidence(id="link.popular", module="links", effect=Effect.REASSURING, title="A well-known website", tag="Well-known site")
    report = bare(Level.NO_WARNING_SIGNS, evidence=[popular], risk=0)
    piracy.apply(report)
    assert report.children[0].evidence[0].effect == Effect.NEUTRAL


def test_an_ordinary_or_allowlisted_link_is_untouched(client, monkeypatch):
    addresses = ("https://archive.org/", "https://example.com/movierulz", "https://movies.com/")
    with_rule = [check(client, "link", a) for a in addresses]
    monkeypatch.setattr(piracy, "apply", lambda report: None)
    assert with_rule == [check(client, "link", a) for a in addresses]
    assert not any(found(r) for r in with_rule)


MESSAGES = ("I watched the new film on https://7movierulz.ms/ last night and it was good",
            "Dear customer, share your OTP now to avoid account block: https://movierulz.com/login", "Visit https://movierulz.com now")


@pytest.mark.parametrize("text", MESSAGES)
def test_a_message_with_a_piracy_address_scores_as_before(client, monkeypatch, text):
    def never(report):
        raise AssertionError("the piracy rule ran on a message")
    monkeypatch.setattr(piracy, "apply", never)
    state = client.app.state
    for kind in ("message", "auto"):
        report = check(client, kind, text)
        want = to_report(text, analyse(text, state.text_model, state.url_model), input=report["input"]).model_dump(mode="json")
        want["meta"].pop("ms")
        assert report == want and not found(report)
    assert client.post("/api/analyse", json={"text": text}).status_code == 200
    assert client.post("/api/analyse", json={"text": "https://movierulz.com/"}).status_code == 200   # the message endpoint, even for a bare link
    assert check(client, "message", "https://movierulz.com/")["level"] != "likely_scam"
    email = client.post("/api/check", json={"kind": "email", "subject": "Film night", "body": text})
    assert email.status_code == 200 and not found(email.json())
