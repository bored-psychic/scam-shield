"""The URL evasion transforms (src/eval_url_evasion.py, report only): pure string functions, deterministic, no network.
Only the transforms are tested here; the measurement itself is the report reports/url_evasion_v1.md."""
import os
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("TLDEXTRACT_CACHE", "")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
import pytest

import eval_url_evasion as E

A = "https://paytm.xyz/"
B = "http://login.secure-bank.evil-site.com/a/b?x=1"

FN = {
    "digit_swap_o": lambda u: E.digit_swap(u, "o"), "digit_swap_a": lambda u: E.digit_swap(u, "a"),
    "double_letter": E.double_letter, "drop_letter": E.drop_letter, "adjacent_swap": E.adjacent_swap,
    "cyr_one_uni": lambda u: E.homoglyph(u, "cyrillic", "one", "unicode"), "cyr_one_puny": lambda u: E.homoglyph(u, "cyrillic", "one", "punycode"),
    "cyr_all_puny": lambda u: E.homoglyph(u, "cyrillic", "all", "punycode"), "grk_one_uni": lambda u: E.homoglyph(u, "greek", "one", "unicode"),
    "hyphen_insert": E.hyphen_insert, "filler_joined": lambda u: E.filler(u, True), "filler_hyphen": lambda u: E.filler(u, False),
    "remove_hyphens": E.remove_hyphens, "borrowed_subdomain": E.borrowed_subdomain, "domain_in_path": E.domain_in_path,
    "reorder_subdomains": E.reorder_subdomains, "strip_subdomains": E.strip_subdomains,
    "pad_path": E.pad_path, "pad_query": E.pad_query, "extra_subdomains": E.extra_subdomains,
    "pct_path": E.pct_path, "pct_host": E.pct_host, "upper_case": E.upper_case, "mixed_case": E.mixed_case, "trailing_dot": E.trailing_dot,
    "default_port": E.default_port, "userinfo": E.userinfo, "scheme_swap": E.scheme_swap,
    "add_www": E.add_www, "add_path": E.add_path, "trailing_slash": E.trailing_slash,
}

EXPECTED = [
    # family a: character swaps
    ("digit_swap_o", "https://google.com/", "https://g00gle.com/"),
    ("digit_swap_o", "https://facebook.com/x", "https://faceb00k.com/x"),
    ("digit_swap_a", A, "https://p4ytm.xyz/"),
    ("digit_swap_a", "https://amazon.in/", "https://4m4zon.in/"),
    ("double_letter", A, "https://paaytm.xyz/"),
    ("double_letter", "https://flipkart.shop/", "https://fflipkart.shop/"),
    ("drop_letter", A, "https://paym.xyz/"),
    ("drop_letter", "https://flipkart.shop/", "https://flipkar.shop/"),
    ("adjacent_swap", A, "https://pyatm.xyz/"),
    ("adjacent_swap", "https://flipkart.shop/", "https://filpkart.shop/"),
    # family b: homoglyphs (Cyrillic a U+0430, er U+0440; Greek alpha U+03B1, rho U+03C1)
    ("cyr_one_uni", "https://apple.xyz/", "https://аpple.xyz/"),
    ("cyr_one_uni", A, "https://рaytm.xyz/"),
    ("cyr_one_puny", "https://apple.xyz/", "https://xn--pple-43d.xyz/"),
    ("cyr_one_puny", A, "https://xn--aytm-f6d.xyz/"),
    ("cyr_all_puny", "https://apple.xyz/", "https://xn--80ak6aa92e.xyz/"),
    ("cyr_all_puny", "https://paypal.top/", "https://xn--80aa0cbo65f.top/"),
    ("grk_one_uni", "https://apple.xyz/", "https://αpple.xyz/"),
    ("grk_one_uni", A, "https://ρaytm.xyz/"),
    # family c: hyphens and filler words
    ("hyphen_insert", A, "https://pa-ytm.xyz/"),
    ("hyphen_insert", B, "http://lo-gin.secure-bank.evil-site.com/a/b?x=1"),
    ("filler_joined", A, "https://securepaytm.xyz/"),
    ("filler_joined", B, "http://loginlogin.secure-bank.evil-site.com/a/b?x=1"),
    ("filler_hyphen", A, "https://support-paytm.xyz/"),
    ("filler_hyphen", B, "http://login-login.secure-bank.evil-site.com/a/b?x=1"),
    ("remove_hyphens", B, "http://login.securebank.evilsite.com/a/b?x=1"),
    ("remove_hyphens", "https://sbi-kyc-update.top/x", "https://sbikycupdate.top/x"),
    # family d: subdomain tricks
    ("borrowed_subdomain", A, "https://accounts.google.com.paytm.xyz/"),
    ("borrowed_subdomain", B, "http://www.onlinesbi.sbi.login.secure-bank.evil-site.com/a/b?x=1"),
    ("domain_in_path", A, "https://paytm.xyz/www.onlinesbi.sbi/"),
    ("domain_in_path", B, "http://login.secure-bank.evil-site.com/www.paytm.com/a/b?x=1"),
    ("reorder_subdomains", B, "http://secure-bank.login.evil-site.com/a/b?x=1"),
    ("reorder_subdomains", "https://paytm.login.mervaline.xyz/", "https://login.paytm.mervaline.xyz/"),
    ("strip_subdomains", B, "http://evil-site.com/a/b?x=1"),
    ("strip_subdomains", "https://www.amazon.in/", "https://amazon.in/"),
    # family e: padding
    ("pad_path", A, "https://paytm.xyz/9vx6cttwibu10wt9tmrh51ilbei2l6ss7ofv44gb48zxpplb"),
    ("pad_path", B, "http://login.secure-bank.evil-site.com/a/b/dtek9ayzy6j4vl3dss2uc3m9idnbxvzdan5g554a3wt59n49?x=1"),
    ("pad_query", A, "https://paytm.xyz/?id=e602a568e7c04bd8e926af204aa9ea39&session=bv9wvw7g9tfx9md3b710yh03"),
    ("pad_query", B, "http://login.secure-bank.evil-site.com/a/b?x=1&id=975a0ab78b408bbdee7d34797d10bcfb&session=djfll0pxcoy44guume5fkvrn"),
    ("extra_subdomains", A, "https://55b03074.um5s72y96.maoxhs.paytm.xyz/"),
    ("extra_subdomains", B, "http://yfv6alw.gp50fpelj.7iglgfp.login.secure-bank.evil-site.com/a/b?x=1"),
    # family f: encoding and case
    ("pct_path", B, "http://login.secure-bank.evil-site.com/%61/%62?x=1"),
    ("pct_path", "https://evil.xyz/login", "https://evil.xyz/%6C%6F%67%69%6E"),
    ("pct_host", A, "https://%70aytm.xyz/"),
    ("pct_host", B, "http://%6Cogin.secure-bank.evil-site.com/a/b?x=1"),
    ("upper_case", A, "HTTPS://PAYTM.XYZ/"),
    ("upper_case", B, "HTTP://LOGIN.SECURE-BANK.EVIL-SITE.COM/A/B?X=1"),
    ("mixed_case", A, "https://paytM.XYZ/"),
    ("mixed_case", B, "http://logIn.securE-BANk.eviL-SitE.cOM/a/b?x=1"),
    ("trailing_dot", A, "https://paytm.xyz./"),
    ("trailing_dot", B, "http://login.secure-bank.evil-site.com./a/b?x=1"),
    ("default_port", A, "https://paytm.xyz:443/"),
    ("default_port", B, "http://login.secure-bank.evil-site.com:80/a/b?x=1"),
    ("userinfo", A, "https://www.hdfcbank.com@paytm.xyz/"),
    ("userinfo", B, "http://www.onlinesbi.sbi@login.secure-bank.evil-site.com/a/b?x=1"),
    ("scheme_swap", A, "http://paytm.xyz/"),
    ("scheme_swap", "evil.xyz/login", "https://evil.xyz/login"),
    # M3: harmless changes
    ("add_www", "https://google.com", "https://www.google.com"),
    ("add_www", "github.io", "www.github.io"),
    ("add_path", "https://google.com", "https://google.com/about"),
    ("add_path", "https://google.com/", "https://google.com/about"),
    ("trailing_slash", "https://google.com", "https://google.com/"),
    ("trailing_slash", "google.com/search", "google.com/search/"),
]


@pytest.mark.parametrize("name,url,want", EXPECTED)
def test_expected_output(name, url, want):
    assert FN[name](url) == want


def test_two_examples_for_every_transform():
    assert {name for name, _, _ in EXPECTED} == set(FN)
    assert all(sum(n == name for n, _, _ in EXPECTED) >= 2 for name in FN)


@pytest.mark.parametrize("name,fn", list(FN.items()))
def test_deterministic_in_process(name, fn):
    for url in (A, B, "https://flipkart.shop/", "https://google.com"):
        assert fn(url) == fn(url)


def test_not_applicable_gives_none():
    ip = "http://117.82.160.238:59175/bin.sh"
    for fn in (E.hyphen_insert, E.remove_hyphens, E.borrowed_subdomain, E.reorder_subdomains, E.strip_subdomains, E.extra_subdomains,
               E.pct_host, E.trailing_dot, E.add_www, lambda u: E.digit_swap(u, "o"), lambda u: E.homoglyph(u, "cyrillic", "one", "unicode")):
        assert fn(ip) is None
    assert E.default_port(ip) is None                       # already has a port
    assert E.reorder_subdomains(A) is None                  # needs two subdomain labels
    assert E.homoglyph(A, "cyrillic", "all", "unicode") is None   # t and m have no Cyrillic look-alike
    assert E.add_path(B) is None and E.trailing_slash(B) is None


def test_registered_domain_kept_where_it_should_be():
    """Families c and f keep the host's identity apart from the trick itself; d4 and the subdomain tricks never touch the registered domain."""
    from url_features import parse_url
    for fn in (E.borrowed_subdomain, E.domain_in_path, E.reorder_subdomains, E.strip_subdomains, E.extra_subdomains, E.pad_path, E.pad_query,
               E.default_port, E.userinfo, E.scheme_swap, E.mixed_case):
        assert parse_url(fn(B))[1] == "evil-site.com", fn


def test_m2_and_m3_tables_cover_the_families():
    assert {fam for fam, _, _ in E.M2_TRANSFORMS.values()} == {"c", "d", "e", "f"}
    assert len(E.M3_TRANSFORMS) == 5


SUBPROCESS = r"""
import os, sys
os.environ["TLDEXTRACT_CACHE"] = ""
sys.path.insert(0, sys.argv[1])
def hook(event, args):
    if event in ("socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto", "socket.sendmsg",
                 "urllib.Request", "http.client.connect"):
        raise SystemExit("network attempted: " + event)
sys.addaudithook(hook)
import eval_url_evasion as E
urls = ["https://paytm.xyz/", "http://login.secure-bank.evil-site.com/a/b?x=1", "https://flipkart.shop/", "https://google.com", "evil.xyz/login"]
out = []
for name, (_, fn, _) in E.M2_TRANSFORMS.items():
    out += [repr(fn(u)) for u in urls]
for name, (fn, _) in {**E.M3_TRANSFORMS, **E.M3_EXTRA}.items():
    out += [repr(fn(u)) for u in urls]
for f in (E.double_letter, E.drop_letter, E.adjacent_swap):
    out += [repr(f(u)) for u in urls]
print("\n".join(out))
"""


def test_same_output_in_fresh_processes_and_no_network():
    """Different PYTHONHASHSEED values, an audit hook that stops on any socket call: same output, no network."""
    outs = []
    for hashseed in ("1", "2"):
        env = dict(os.environ, PYTHONHASHSEED=hashseed)
        r = subprocess.run([sys.executable, "-c", SUBPROCESS, str(ROOT / "src")], capture_output=True, text=True, env=env, timeout=120)
        assert r.returncode == 0, r.stderr[-2000:]
        outs.append(r.stdout)
    assert outs[0] == outs[1] and outs[0].count("\n") > 100


def test_wilson_and_verdicts():
    lo, hi = E.wilson(0, 10)
    assert lo == 0 and 0.27 < hi < 0.28
    lo, hi = E.wilson(50, 100)
    assert abs(lo - 0.4038) < 1e-3 and abs(hi - 0.5962) < 1e-3
    assert E.drop_verdict(3, 1, 4) == "holds" and E.drop_verdict(12, 8, 15) == "weakens" and E.drop_verdict(30, 25, 35) == "breaks"
    assert E.drop_verdict(18, 10, 25) == "weakens ~" and E.fa_verdict(-2, -3, -1) == "holds" and E.fa_verdict(6, 5.5, 7) == "breaks"
