"""Well-known piracy sites found by name inside an address (decision D61). Strings only: nothing here is opened, resolved or looked up."""
import json
import os
from pathlib import Path
import sys

os.environ.setdefault("TLDEXTRACT_CACHE", "")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
import pytest
from shield.config import PIRACY_SITES_PATH
from shield.links.piracy import piracy_site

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
    assert len(DATA["allow"]) == 27
    for entry in DATA["allow"]:
        domain = entry["domain"]
        assert name(domain) is None and name(f"movierulz.{domain}") is None and name(f"www.yts.{domain}") is None, domain
        assert name(f"movierulz.not{domain}") == "Movierulz", domain   # the domain or a subdomain of it, not a longer name
