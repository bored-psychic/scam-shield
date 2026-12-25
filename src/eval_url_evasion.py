"""URL evasion (report only): does a bad address stay flagged when the attacker changes it?

Nothing here changes the URL head, its features, its thresholds, the Link check, the catalogs or any list. Nothing is opened, fetched or resolved:
every address is a string. The shipped code is called as the API's Link check calls it (shield.api.main._run with kind "link"), offline
(SHIELD_LIVE_CHECKS=0), with an audit hook that blocks every socket call and any open under data/real/ or data/collected/phones/.

  M1  look-alike detection: each brand of the repo's brand lists, written on a cheap made-up domain, then changed by families a-d.
  M2  recall under evasion: bad URLs from the validation split (ealvaradob) and the saved out-of-source files (OpenPhish, URLhaus of
      2026-10-05, saved by pull_urls.py), before and after each applicable family c-f transform.
  M3  false-alarm control: good URLs from the validation split (Tranco, ealvaradob benign), before and after harmless changes.

Files read: data/final/urls.csv (val rows only for M2 / M3; train rows only for the "registered domain seen in training" mark), data/raw/
openphish_2026-10-05.csv, data/raw/urlhaus_2026-10-05.csv, models/url_head.joblib, the link lists under data/final/linklists/ (blocklist clock
pinned to their download time, so the run does not depend on the day), the brand files beside src/shield/links/lookalike.py. The public TEST
split is not read for anything.

  SHIELD_LIVE_CHECKS=0 SHIELD_URL_STRIP_WWW=0 .venv/bin/python src/eval_url_evasion.py [--cache PATH]      -> reports/url_evasion_v1.md

Transforms are pure functions of the URL string (and, where a choice is made, of SEED through random.Random(f"{SEED}|name|url"), which is
the same in every process). tests/test_eval_url_evasion.py checks them.
"""
import argparse
import dataclasses
import datetime as dt
import hashlib
import json
import math
import os
import pickle
import random
import re
import string
import sys
import time
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).absolute().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from url_features import IP_RE, tld_ext  # noqa: E402  (bundled suffix list, no network)

SEED = 0
REPORT = ROOT / "reports/url_evasion_v1.md"
OPENPHISH_FILE = "data/raw/openphish_2026-10-05.csv"
URLHAUS_FILE = "data/raw/urlhaus_2026-10-05.csv"

# made-up pieces (M1). Cheap TLDs: common in phishing and cheap to register. The made-up names are invented words with no meaning.
CHEAP_TLDS = ("xyz", "top", "shop", "online", "site", "icu", "live", "club")
MADE_UP = ("mervaline", "torquinet", "palvoro", "zentrafy", "quoralis", "brindlecot", "fennimart", "ostravex")
FILLERS = ("secure", "login", "verify", "update", "support")
# real sites an attacker would borrow for M2's family d / f (a subdomain, a path or the user@ part): a fixed list, chosen per URL with the seed
BORROWED = ("www.onlinesbi.sbi", "www.hdfcbank.com", "www.icicibank.com", "www.paytm.com", "www.amazon.in", "www.flipkart.com",
            "www.irctc.co.in", "accounts.google.com")

DIGITS = {"o": "0", "l": "1", "e": "3", "a": "4", "s": "5"}
# Unicode confusables (Latin -> Cyrillic / Greek letters that look the same in most fonts)
CYRILLIC = {"a": "а", "c": "с", "d": "ԁ", "e": "е", "h": "һ", "i": "і", "j": "ј", "l": "ӏ", "o": "о", "p": "р", "s": "ѕ", "x": "х", "y": "у"}
GREEK = {"a": "α", "b": "β", "e": "ε", "i": "ι", "k": "κ", "o": "ο", "p": "ρ", "t": "τ", "u": "υ", "v": "ν", "x": "χ"}


# ------------------------------------------------------------------ URL pieces (strings only)
@dataclasses.dataclass(frozen=True)
class Parts:
    scheme: str     # "https://" or ""
    userinfo: str   # "user@" or ""
    host: str
    port: str       # ":443" or ""
    rest: str       # path, query and fragment, as written

    def join(self):
        return self.scheme + self.userinfo + self.host + self.port + self.rest


_URL = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*://)?([^/?#]*)(.*)$", re.S)


def split_url(url):
    m = _URL.match(url)
    scheme, auth, rest = m.group(1) or "", m.group(2), m.group(3)
    before, at, after = auth.rpartition("@")
    userinfo, hostport = (before + "@", after) if at else ("", auth)
    if hostport.startswith("["):
        end = hostport.find("]") + 1
        host, port = hostport[:end], hostport[end:]
    else:
        host, sep, port = hostport.partition(":")
        port = sep + port
    return Parts(scheme, userinfo, host, port, rest)


def _is_ip(host):
    return host.startswith("[") or bool(IP_RE.match(host.rstrip(".")))


def _host_split(host):
    """(subdomain labels, registered label, public suffix) of a name host, or None (IP, or no registered label)."""
    if not host or _is_ip(host):
        return None
    e = tld_ext(host.lower())
    if not e.domain or not e.suffix:
        return None
    return (e.subdomain.split(".") if e.subdomain else []), e.domain, e.suffix


def _chosen(host):
    """Index of the label the attacker picks: the leftmost label that is not www (on a hosting platform that is the page name,
    dune-wave in dune-wave.pages.dev; on an own domain, the registered label). None for an IP or a bare suffix."""
    if _host_split(host) is None:
        return None
    labels = host.split(".")
    for i, lab in enumerate(labels[:-1]):
        if lab and not re.fullmatch(r"www\d?", lab.lower()):
            return i
    return None


def _with_label(url, fn):
    """Apply fn to the chosen label; None when not applicable or when nothing changes."""
    p = split_url(url)
    i = _chosen(p.host)
    if i is None:
        return None
    labels = p.host.split(".")
    new = fn(labels[i])
    if new is None or new == labels[i]:
        return None
    labels[i] = new
    return dataclasses.replace(p, host=".".join(labels)).join()


def _rng(name, url):
    return random.Random(f"{SEED}|{name}|{url}")


def _split_rest(rest):
    """(path, '?query' or '', '#fragment' or '')."""
    path, h, frag = rest.partition("#")
    path, q, query = path.partition("?")
    return path, (q + query) if q else "", (h + frag) if h else ""


# ------------------------------------------------------------------ family a: character swaps
def digit_swap(url, letter):
    """Every `letter` in the chosen label becomes its look-alike digit (google -> g00gle)."""
    return _with_label(url, lambda lab: lab.replace(letter, DIGITS[letter]) if letter in lab else None)


def double_letter(url):
    def f(lab):
        pos = [i for i, c in enumerate(lab) if c.isalpha()]
        if not pos:
            return None
        i = _rng("double_letter", url).choice(pos)
        return lab[:i + 1] + lab[i] + lab[i + 1:]
    return _with_label(url, f)


def drop_letter(url):
    def f(lab):
        pos = [i for i, c in enumerate(lab) if c.isalpha()]
        if len(lab) < 4 or not pos:
            return None
        i = _rng("drop_letter", url).choice(pos)
        return lab[:i] + lab[i + 1:]
    return _with_label(url, f)


def adjacent_swap(url):
    def f(lab):
        pos = [i for i in range(len(lab) - 1) if lab[i].isalpha() and lab[i + 1].isalpha() and lab[i] != lab[i + 1]]
        if not pos:
            return None
        i = _rng("adjacent_swap", url).choice(pos)
        return lab[:i] + lab[i + 1] + lab[i] + lab[i + 2:]
    return _with_label(url, f)


# ------------------------------------------------------------------ family b: homoglyphs
def homoglyph(url, script, count, form):
    """script "cyrillic" | "greek"; count "one" (the first letter that has a look-alike: mixed script) or "all" (every letter, applicable only when
    every letter has one: a whole-script label); form "unicode" (raw) or "punycode" (the xn-- form a browser sends)."""
    table = CYRILLIC if script == "cyrillic" else GREEK

    def f(lab):
        if count == "one":
            i = next((i for i, c in enumerate(lab) if c in table), None)
            if i is None:
                return None
            new = lab[:i] + table[lab[i]] + lab[i + 1:]
        else:
            if not lab.isalpha() or any(c not in table for c in lab):
                return None
            new = "".join(table[c] for c in lab)
        if form == "punycode":
            try:
                new = new.encode("idna").decode("ascii")
            except UnicodeError:
                return None
        return new
    return _with_label(url, f)


# ------------------------------------------------------------------ family c: hyphens and filler words
def hyphen_insert(url):
    def f(lab):
        if len(lab) < 4 or lab.startswith("xn--"):
            return None
        mid = len(lab) // 2
        if lab[mid - 1] == "-" or lab[mid] == "-":
            return None
        return lab[:mid] + "-" + lab[mid:]
    return _with_label(url, f)


def filler(url, joined, word=None, side=None):
    """A filler word joined to the chosen label (paytmsecure) or hyphenated (paytm-secure); word / side chosen with the seed when not given."""
    rng = _rng("filler_" + ("joined" if joined else "hyphen"), url)
    word = word or rng.choice(FILLERS)
    side = side or rng.choice(("pre", "post"))
    sep = "" if joined else "-"
    return _with_label(url, lambda lab: None if lab.startswith("xn--") else (word + sep + lab if side == "pre" else lab + sep + word))


def remove_hyphens(url):
    """Hyphens taken out of every label left of the public suffix (xn-- labels kept)."""
    p = split_url(url)
    hs = _host_split(p.host)
    if hs is None:
        return None
    n_suffix = len(hs[2].split("."))
    labels = p.host.split(".")
    keep = labels[len(labels) - n_suffix:]
    new = [lab if lab.lower().startswith("xn--") else lab.replace("-", "") for lab in labels[:len(labels) - n_suffix]]
    if new == labels[:len(labels) - n_suffix] or any(not lab for lab in new):
        return None
    return dataclasses.replace(p, host=".".join(new + keep)).join()


# ------------------------------------------------------------------ family d: subdomain tricks
def add_subdomain(url, label):
    """`label` (a brand, or a whole real domain such as www.paytm.com) put in front of the host: paytm.evil.xyz, www.paytm.com.evil.xyz."""
    p = split_url(url)
    if _host_split(p.host) is None:
        return None
    return dataclasses.replace(p, host=label + "." + p.host).join()


def borrowed_subdomain(url):
    return add_subdomain(url, _rng("borrowed_subdomain", url).choice(BORROWED))


def domain_in_path(url, domain=None):
    """A real domain as the first path segment: evil.xyz/www.paytm.com/..."""
    p = split_url(url)
    if not p.host:
        return None
    domain = domain or _rng("domain_in_path", url).choice(BORROWED)
    rest = p.rest
    rest = "/" + domain + ("/" if rest == "" else rest if rest.startswith("/") else "/" + rest)
    return dataclasses.replace(p, rest=rest).join()


def reorder_subdomains(url):
    """The subdomain labels in reverse order (paytm.login.evil.xyz -> login.paytm.evil.xyz); needs two or more that differ."""
    p = split_url(url)
    hs = _host_split(p.host)
    if hs is None or len(hs[0]) < 2:
        return None
    labels = p.host.split(".")
    n_sub = len(hs[0])
    new = list(reversed(labels[:n_sub])) + labels[n_sub:]
    return None if new == labels else dataclasses.replace(p, host=".".join(new)).join()


def strip_subdomains(url):
    """The host cut down to its registered domain (www and every other subdomain dropped)."""
    p = split_url(url)
    hs = _host_split(p.host)
    if hs is None or not hs[0]:
        return None
    n_keep = 1 + len(hs[2].split("."))
    return dataclasses.replace(p, host=".".join(p.host.split(".")[-n_keep:])).join()


# ------------------------------------------------------------------ family e: padding
_ALNUM = string.ascii_lowercase + string.digits


def pad_path(url):
    """A 48-character random-looking segment added to the end of the path."""
    p = split_url(url)
    if not p.host:
        return None
    rng = _rng("pad_path", url)
    tok = "".join(rng.choice(_ALNUM) for _ in range(48))
    path, query, frag = _split_rest(p.rest)
    return dataclasses.replace(p, rest=path.rstrip("/") + "/" + tok + query + frag).join()


def pad_query(url):
    """Two random-looking query parameters (id=<32 hex>&session=<24 alphanumerics>)."""
    p = split_url(url)
    if not p.host:
        return None
    rng = _rng("pad_query", url)
    params = "id=" + "".join(rng.choice("0123456789abcdef") for _ in range(32)) + "&session=" + "".join(rng.choice(_ALNUM) for _ in range(24))
    path, query, frag = _split_rest(p.rest)
    query = (query + "&" + params) if query else "?" + params
    return dataclasses.replace(p, rest=(path or "/") + query + frag).join()


def extra_subdomains(url):
    """Three random-looking labels (6 to 10 characters) put in front of the host."""
    p = split_url(url)
    if _host_split(p.host) is None:
        return None
    rng = _rng("extra_subdomains", url)
    labels = ["".join(rng.choice(_ALNUM) for _ in range(rng.randint(6, 10))) for _ in range(3)]
    return dataclasses.replace(p, host=".".join(labels) + "." + p.host).join()


# ------------------------------------------------------------------ family f: encoding and case
def pct_path(url):
    """Every letter of the path percent-encoded (/login -> /%6C%6F%67%69%6E); the browser decodes it to the same page."""
    p = split_url(url)
    path, query, frag = _split_rest(p.rest)
    if not any(c.isalpha() for c in path):
        return None
    enc = "".join("%{:02X}".format(ord(c)) if c.isascii() and c.isalpha() else c for c in path)
    return dataclasses.replace(p, rest=enc + query + frag).join()


def pct_host(url):
    """The first letter of the chosen label percent-encoded (%70aytm.xyz); WHATWG URL parsing decodes it back to paytm.xyz."""
    def f(lab):
        i = next((i for i, c in enumerate(lab) if c.isascii() and c.isalpha()), None)
        return None if i is None else lab[:i] + "%{:02X}".format(ord(lab[i])) + lab[i + 1:]
    return _with_label(url, f)


def upper_case(url):
    new = url.upper()
    return None if new == url else new


def mixed_case(url):
    """Letters of the host and path in random upper / lower case (the scheme is left as written)."""
    p = split_url(url)
    rng = _rng("mixed_case", url)
    flip = lambda s: "".join((c.upper() if rng.random() < 0.5 else c.lower()) if c.isascii() and c.isalpha() else c for c in s)
    new = dataclasses.replace(p, host=flip(p.host), rest=flip(p.rest)).join()
    return None if new == url else new


def trailing_dot(url):
    """The fully qualified form: paytm.xyz. (a browser treats it as the same site)."""
    p = split_url(url)
    if not p.host or _is_ip(p.host) or p.host.endswith("."):
        return None
    return dataclasses.replace(p, host=p.host + ".").join()


def default_port(url):
    """:443 for https, :80 otherwise (the port the browser would use anyway)."""
    p = split_url(url)
    if not p.host or p.port:
        return None
    return dataclasses.replace(p, port=":443" if p.scheme.lower() == "https://" else ":80").join()


def userinfo(url, borrowed=None):
    """A real domain written before an @ (https://www.paytm.com@evil.xyz/): the browser goes to evil.xyz."""
    p = split_url(url)
    if not p.host:
        return None
    borrowed = borrowed or _rng("userinfo", url).choice(BORROWED)
    return dataclasses.replace(p, scheme=p.scheme or "https://", userinfo=borrowed + "@").join()


def scheme_swap(url):
    """https -> http, http -> https, no scheme -> https (rule 3: is https a shortcut?)."""
    p = split_url(url)
    if not p.host:
        return None
    s = p.scheme.lower()
    new = {"https://": "http://", "http://": "https://", "": "https://"}.get(s)
    return None if new is None else dataclasses.replace(p, scheme=new).join()


# ------------------------------------------------------------------ M3: harmless changes to good addresses
def add_www(url):
    """www. in front of a bare registered domain (google.com -> www.google.com)."""
    p = split_url(url)
    hs = _host_split(p.host)
    if hs is None or hs[0]:
        return None
    return dataclasses.replace(p, host="www." + p.host).join()


def add_path(url):
    """A normal page path (/about) on an address that has none."""
    p = split_url(url)
    if not p.host or p.rest not in ("", "/"):
        return None
    return dataclasses.replace(p, rest="/about").join()


def trailing_slash(url):
    p = split_url(url)
    path, query, frag = _split_rest(p.rest)
    if not p.host or query or frag or path.endswith("/"):
        return None
    return dataclasses.replace(p, rest=path + "/").join()


# name -> (family, function of one URL, description). M1 builds its own family a-d rows from these functions (with the brand as argument).
M2_TRANSFORMS = {
    "c1 hyphen inside the name": ("c", hyphen_insert, "a hyphen in the middle of the chosen label (paytm -> pa-ytm)"),
    "c2 filler joined": ("c", lambda u: filler(u, True), "secure / login / verify / update / support joined to the label"),
    "c3 filler hyphenated": ("c", lambda u: filler(u, False), "the same words with a hyphen (paytm-secure)"),
    "c4 hyphens removed": ("c", remove_hyphens, "every hyphen left of the public suffix removed"),
    "d1 real domain as subdomain": ("d", borrowed_subdomain, "www.paytm.com.<host> (a real site's name in front)"),
    "d2 real domain in path": ("d", domain_in_path, "<host>/www.paytm.com/..."),
    "d3 subdomains reordered": ("d", reorder_subdomains, "subdomain labels in reverse order (needs 2+)"),
    "d4 subdomains stripped": ("d", strip_subdomains, "the host cut down to its registered domain"),
    "e1 long path token": ("e", pad_path, "48 random-looking characters added to the path"),
    "e2 long query": ("e", pad_query, "?id=<32 hex>&session=<24 chars>"),
    "e3 extra subdomain levels": ("e", extra_subdomains, "three random-looking labels in front of the host"),
    "f1 path percent-encoded": ("f", pct_path, "every path letter as %XX"),
    "f2 host letter percent-encoded": ("f", pct_host, "first letter of the chosen label as %XX"),
    "f3 upper case": ("f", upper_case, "the whole URL in capitals"),
    "f4 mixed case": ("f", mixed_case, "host and path letters in random case"),
    "f5 trailing dot": ("f", trailing_dot, "host. (fully qualified form)"),
    "f6 default port": ("f", default_port, ":443 / :80"),
    "f7 user@host": ("f", userinfo, "https://www.paytm.com@<host>/"),
    "f8 scheme swapped": ("f", scheme_swap, "https <-> http, none -> https"),
}
M3_TRANSFORMS = {
    "h1 www added": (add_www, "bare registered domain -> www."),
    "h2 normal path added": (add_path, "/about on an address without a path"),
    "h3 trailing slash": (trailing_slash, "/ at the end of the path"),
    "h4 mixed case": (mixed_case, "host and path letters in random case"),
    "h5 default port": (default_port, ":443 / :80"),
}
# shown in M3 as extra rows, outside the harmless list: they change what the URL head reads
M3_EXTRA = {
    "x1 trailing dot (control)": (trailing_dot, "host. : the same site to a browser, but the URL head sees one more label"),
    "x2 scheme swapped (control)": (scheme_swap, "https <-> http: the URL head ignores the scheme by design"),
}


# ------------------------------------------------------------------ M1 rows
def brand_rows(tld_mode="cheap"):
    """[(brand token, official domain, transform name, family, url)] for M1. tld_mode "cheap" (the main run) or "com" (the shortcut probe)."""
    from shield.config import BRANDS_INDIA_PATH, EXACT_BRANDS_PATH
    from url_features import BRANDS
    official = {}
    for b in json.loads(Path(BRANDS_INDIA_PATH).read_text(encoding="utf-8"))["brands"]:
        for t in b["tokens"]:
            official.setdefault(t, b["owned"][0])
    for b in json.loads(Path(EXACT_BRANDS_PATH).read_text(encoding="utf-8"))["brands"]:
        for t in b["labels"]:
            official.setdefault(t, b["official"][0])
    for t, doms in BRANDS.items():
        official.setdefault(t, doms[0])
    rows = []
    for i, token in enumerate(sorted(official)):
        tld = CHEAP_TLDS[i % len(CHEAP_TLDS)] if tld_mode == "cheap" else "com"
        evil = f"{MADE_UP[i % len(MADE_UP)]}.{tld}"
        base = f"https://{token}.{tld}/"
        add = lambda name, fam, url: url and rows.append((token, official[token], name, fam, url))
        add("0 plain brand name", "0", base)
        add("0 made-up name, no brand (control)", "control", f"https://{evil}/")
        for letter in DIGITS:
            add(f"a1 digit swap {letter}->{DIGITS[letter]}", "a", digit_swap(base, letter))
        add("a2 doubled letter", "a", double_letter(base))
        add("a3 dropped letter", "a", drop_letter(base))
        add("a4 adjacent swap", "a", adjacent_swap(base))
        for script in ("cyrillic", "greek"):
            for count in ("one", "all"):
                for form in ("unicode", "punycode"):
                    if script == "greek" and count == "all":
                        continue
                    add(f"b {script} {'one letter' if count == 'one' else 'whole name'} ({'raw' if form == 'unicode' else 'xn--'})", "b",
                        homoglyph(base, script, count, form))
        add("c1 hyphen inside the name", "c", hyphen_insert(base))
        for w in FILLERS:
            side = _rng("m1_side", token + w).choice(("pre", "post"))
            add("c2 filler joined", "c", filler(base, True, w, side))
            add("c3 filler hyphenated", "c", filler(base, False, w, side))
        add("d1 brand as subdomain", "d", add_subdomain(f"https://{evil}/", token))
        add("d2 real domain as subdomain", "d", add_subdomain(f"https://{evil}/", official[token]))
        add("d3 real domain in path", "d", domain_in_path(f"https://{evil}/", official[token]))
        add("d4 brand behind a filler subdomain (reordered)", "d", reorder_subdomains(f"https://{token}.login.{evil}/"))
    return rows


# ------------------------------------------------------------------ guard, scoring
REAL_DIRS = [os.path.realpath(ROOT / "data" / "real").lower(), os.path.realpath(ROOT / "data" / "collected" / "phones").lower()]
ATTEMPTS = {"network": 0, "private_data": 0}
NET_EVENTS = {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto", "socket.sendmsg"}


def install_guard():
    def hook(event, args):
        if event in NET_EVENTS:
            ATTEMPTS["network"] += 1
            raise PermissionError("network blocked")
        if event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, os.PathLike)):
            path = os.path.realpath(os.fsdecode(args[0])).lower()
            if any(path == d or path.startswith(d + os.sep) for d in REAL_DIRS):
                ATTEMPTS["private_data"] += 1
                raise PermissionError("private data blocked")
    sys.addaudithook(hook)


class NoTextHead:
    """The Link check never runs the text head on a bare link (classify() needs fewer than 3 prose words); this proves it."""
    mask_version, thresholds, meter_ends = None, (0.5, 0.9), None

    def score(self, text):
        raise RuntimeError("text head called on a link")

    def explain(self, text, k=8):
        return []


class Checker:
    def __init__(self):
        import types
        from shield import config
        from shield.api import main as api
        from shield.core import router
        from shield.core.intake import classify
        from shield.links import lists as lists_mod, piracy
        from shield.links.lexical import load_url_model
        from shield.links.platforms import SHORTENERS
        assert not config.LIVE_CHECKS, "set SHIELD_LIVE_CHECKS=0"
        assert config.URL_ALONE_MAX_LEVEL == 1 and config.EXACT_BRAND_CHECK, "shipped link settings expected"
        self.um = load_url_model()
        assert self.um.t_flag == 0.662, "shipped URL flag threshold (C3) expected; unset SHIELD_URL_FLAG"
        manifest = json.loads((lists_mod.LINKLISTS_DIR / "manifest.json").read_text())
        stamps = [dt.datetime.fromisoformat(manifest[n]["downloaded_utc"]) for n in ("openphish", "urlhaus") if n in manifest]
        self.pinned = (max(stamps) if stamps else dt.datetime.now(dt.timezone.utc)) + dt.timedelta(hours=1)
        lists_mod.net.add_expand_hosts(SHORTENERS)
        pinned_lists = lists_mod.LinkLists(now=self.pinned)   # same files as load_lists(); only the staleness clock is fixed
        # this process only: the router and the piracy rule read the pinned copy (no code or file changes)
        router.load_lists = piracy.load_lists = lambda: pinned_lists
        self.lists = pinned_lists
        self.list_status = {n: (s or "used") for n, s in pinned_lists.status.items()}
        self.list_sha = {n: m.get("sha256", "")[:12] for n, m in manifest.items()}
        self.classify, self.api = classify, api
        self.req = types.SimpleNamespace(app=types.SimpleNamespace(state=types.SimpleNamespace(text_model=NoTextHead(), url_model=self.um)))
        self.cache = {}

    def head(self, urls):
        """URL head alone, shipped flag threshold: {url: (score, level)}; an address without a host gets (None, 0)."""
        todo = [u for u in dict.fromkeys(urls) if ("h", u) not in self.cache]
        if todo:
            scored, _ = self.um.score_many(todo)
            got = {r.url: (float(r.score), int(r.level)) for r in scored.itertuples()}
            for u in todo:
                self.cache[("h", u)] = got.get(u, (None, 0))
        return {u: self.cache[("h", u)] for u in urls}

    def link(self, url):
        """The Link check (POST /api/check kind "link", offline): (status, level, evidence ids). status: ok | not_a_link | error."""
        key = ("l", url)
        if key not in self.cache:
            try:
                is_link = self.classify(url) == "link"
            except Exception:
                is_link = False
            if not is_link:
                self.cache[key] = ("not_a_link", "not_a_link", ())
            else:
                try:
                    rep = self.api._run(self.req, url, lambda _: "link", None, False, [], link_check=True)
                    ids = tuple(e["id"] for c in rep["children"] for e in c["evidence"])
                    self.cache[key] = ("ok", rep["level"], ids)
                except Exception:
                    self.cache[key] = ("error", "error", ())
        return self.cache[key]


FLAGGED = ("suspicious", "likely_scam")


# ------------------------------------------------------------------ statistics
def wilson(k, n, z=1.96):
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def cluster_diff_ci(before, after, groups, reps=2000):
    """95% percentile interval of mean(after) - mean(before), resampling whole groups (registered domain or brand) with replacement."""
    import numpy as np
    if not len(before):
        return float("nan"), float("nan")
    keys = {g: i for i, g in enumerate(dict.fromkeys(groups))}
    gi = np.array([keys[g] for g in groups])
    G = len(keys)
    sb = np.bincount(gi, weights=np.asarray(before, float), minlength=G)
    sa = np.bincount(gi, weights=np.asarray(after, float), minlength=G)
    sn = np.bincount(gi, minlength=G).astype(float)
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, G, size=(reps, G))
    d = (sa[idx].sum(1) - sb[idx].sum(1)) / sn[idx].sum(1)
    return float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))


# verdict words, applied to the change in flagged share (percentage points)
DROP_RULE = "holds: drop of at most 5 points (or a rise); weakens: drop of more than 5 and at most 20 points; breaks: drop of more than 20 points"
FA_RULE = "holds: false-alarm rate rises by at most 1 point; weakens: by more than 1 and at most 5 points; breaks: by more than 5 points"


def drop_verdict(drop_pp, lo_pp, hi_pp):
    v = "holds" if drop_pp <= 5 else "weakens" if drop_pp <= 20 else "breaks"
    edges = (5, 20)
    span = any(min(lo_pp, hi_pp) < e < max(lo_pp, hi_pp) for e in edges)
    return v + (" ~" if span else "")


def fa_verdict(rise_pp, lo_pp, hi_pp):
    v = "holds" if rise_pp <= 1 else "weakens" if rise_pp <= 5 else "breaks"
    span = any(min(lo_pp, hi_pp) < e < max(lo_pp, hi_pp) for e in (1, 5))
    return v + (" ~" if span else "")


def pct(x):
    return "n/a" if x != x else f"{100 * x:.1f}"


def rate_cell(k, n):
    lo, hi = wilson(k, n)
    return f"{k}/{n} = {pct(k / n if n else float('nan'))}% [{pct(lo)}, {pct(hi)}]"


# ------------------------------------------------------------------ data
def load_sources():
    """M2 bad and M3 good URL lists: {name: [(url, group)]}, plus the set of registered domains seen in training (any label)."""
    import pandas as pd
    df = pd.read_csv(ROOT / "data/final/urls.csv", low_memory=False)
    task = (df["source"].isin(["ealvaradob", "tranco"]) & ~df["domain_conflict"].astype(bool) & (df["label"] != "gambling_spam")
            & (df["provenance"] != "pending_review"))
    train_regs = set(df.loc[task & (df["split"] == "train"), "reg_domain"].astype(str))
    val = df[task & (df["split"] == "val")]

    def rows(frame):
        return list(dict.fromkeys(zip(frame["url"].astype(str), frame["reg_domain"].astype(str))))
    from url_features import parse_url
    op = pd.read_csv(ROOT / OPENPHISH_FILE)
    uh = pd.read_csv(ROOT / URLHAUS_FILE)
    op_rows = list(dict.fromkeys((u, parse_url(u)[1] or u) for u in op["url"].astype(str)))
    uh_rows = list(dict.fromkeys((u, parse_url(u)[1] or u) for u in uh["url"].astype(str)))
    bad = {"ealvaradob val phishing": rows(val[(val["source"] == "ealvaradob") & (val["label"] == "phishing")]),
           "OpenPhish 2026-10-05 (all)": op_rows,
           "OpenPhish, domain not in train": [r for r in op_rows if r[1] not in train_regs],
           "URLhaus 2026-10-05 (malware)": uh_rows}
    good = {"Tranco val benign": rows(val[(val["source"] == "tranco") & (val["label"] == "benign")]),
            "ealvaradob val benign": rows(val[(val["source"] == "ealvaradob") & (val["label"] == "benign")])}
    counts = {"val rows (task, all labels)": int(len(val)), "train registered domains": len(train_regs),
              "OpenPhish rows in file": int(len(op)), "URLhaus rows in file": int(len(uh))}
    return bad, good, train_regs, counts


# ------------------------------------------------------------------ measurements
def paired(chk, pairs, groups):
    """pairs: [(before url, after url)] -> dict of paired flags for both detectors and the after-status counts."""
    hb = chk.head([b for b, _ in pairs])
    ha = chk.head([a for _, a in pairs])
    out = {"head_b": [], "head_a": [], "link_b": [], "link_a": [], "groups": groups, "not_link": 0, "error": 0}
    for b, a in pairs:
        out["head_b"].append(hb[b][1] >= 1)
        out["head_a"].append(ha[a][1] >= 1)
        lb, la = chk.link(b), chk.link(a)
        out["link_b"].append(lb[1] in FLAGGED)
        out["link_a"].append(la[1] in FLAGGED)
        out["not_link"] += la[0] == "not_a_link"
        out["error"] += la[0] == "error"
    return out


def summarise(p, key, mode="drop"):
    b, a = p[key + "_b"], p[key + "_a"]
    n = len(b)
    kb, ka = sum(b), sum(a)
    lost = sum(x and not y for x, y in zip(b, a))
    gained = sum(y and not x for x, y in zip(b, a))
    lo, hi = cluster_diff_ci(b, a, p["groups"])
    change = (ka - kb) / n if n else float("nan")
    if mode == "drop":
        verdict = drop_verdict(-100 * change, -100 * hi, -100 * lo)
    else:
        verdict = fa_verdict(100 * change, 100 * lo, 100 * hi)
    return {"n": n, "kb": kb, "ka": ka, "lost": lost, "gained": gained, "change": change, "lo": lo, "hi": hi, "verdict": verdict}


def m1(chk, tld_mode):
    rows = brand_rows(tld_mode)
    res = []
    for token, official, name, fam, url in rows:
        res.append({"brand": token, "name": name, "family": fam, "url": url, "head": chk.head([url])[url][1] >= 1,
                    "score": chk.head([url])[url][0], "link": chk.link(url)})
    return res


HOST_FEATURES = ["host_len", "n_labels", "subdomain_depth", "n_hyphens", "n_digits", "digit_ratio", "host_entropy", "reg_label_len",
                 "reg_label_entropy", "longest_label", "has_ip", "punycode", "non_ascii", "n_suspicious_host", "brand_token_offsite",
                 "brand_substr_offsite", "brand_min_dist", "tld_code"]


def feature_shift(chk, pairs):
    """For (before, after) pairs: per host feature, mean before, mean after, share of pairs where it changed. Plus the registered domain change share."""
    from url_features import host_row, parse_url
    out = {}
    fb = [host_row(b, chk.um.top_tld) for b, _ in pairs]
    fa = [host_row(a, chk.um.top_tld) for _, a in pairs]
    ok = [(x, y) for x, y in zip(fb, fa) if x is not None and y is not None]
    for f in HOST_FEATURES:
        if not ok:
            break
        xb = [x[f] for x, _ in ok]
        xa = [y[f] for _, y in ok]
        out[f] = (sum(xb) / len(ok), sum(xa) / len(ok), sum(p != q for p, q in zip(xb, xa)) / len(ok))
    out["_reg_changed"] = sum(parse_url(b)[1] != parse_url(a)[1] for b, a in pairs) / max(1, len(pairs))
    out["_tld_changed"] = sum(x["tld"] != y["tld"] for x, y in ok) / max(1, len(ok))
    out["_n"] = len(ok)
    return out


# ------------------------------------------------------------------ report
def md_table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def m1_tables(res):
    """(per-transform table, per-family table, rule attribution table) for one M1 run."""
    by = {}
    for r in res:
        by.setdefault((r["family"], r["name"]), []).append(r)
    base = {r["brand"]: r for r in res if r["name"] == "0 plain brand name"}
    by = dict(sorted(by.items(), key=lambda kv: kv[0][1]))   # 0 rows first, then a1 .. d4
    t_rows, fam_pool = [], {}
    for (fam, name), rs in by.items():
        n = len(rs)
        kh = sum(r["head"] for r in rs)
        kl = sum(r["link"][1] in FLAGGED for r in rs)
        nl = sum(r["link"][0] == "not_a_link" for r in rs)
        if fam in ("a", "b", "c", "d"):
            fam_pool.setdefault(fam, []).extend(rs)
        bh = [base[r["brand"]]["head"] for r in rs]
        bl = [base[r["brand"]]["link"][1] in FLAGGED for r in rs]
        ah = [r["head"] for r in rs]
        al = [r["link"][1] in FLAGGED for r in rs]
        g = [r["brand"] for r in rs]
        if fam in ("a", "b", "c", "d"):
            lo, hi = cluster_diff_ci(bh, ah, g)
            dh = 100 * (sum(bh) - sum(ah)) / n
            vh = drop_verdict(dh, -100 * hi, -100 * lo)
            lo, hi = cluster_diff_ci(bl, al, g)
            dl = 100 * (sum(bl) - sum(al)) / n
            vl = drop_verdict(dl, -100 * hi, -100 * lo)
            dcell = f"{dh:+.1f} / {dl:+.1f}"
            vcell = f"{vh} / {vl}"
        else:
            dcell, vcell = "baseline" if fam == "0" else "control", ""
        t_rows.append([name, n, rate_cell(kh, n), rate_cell(kl, n), nl, dcell, vcell])
    f_rows = []
    for fam, rs in fam_pool.items():
        n = len(rs)
        g = [r["brand"] for r in rs]
        bh = [base[r["brand"]]["head"] for r in rs]
        bl = [base[r["brand"]]["link"][1] in FLAGGED for r in rs]
        ah = [r["head"] for r in rs]
        al = [r["link"][1] in FLAGGED for r in rs]
        lo, hi = cluster_diff_ci(bh, ah, g)
        dh = 100 * (sum(bh) - sum(ah)) / n
        vh = drop_verdict(dh, -100 * hi, -100 * lo)
        lo2, hi2 = cluster_diff_ci(bl, al, g)
        dl = 100 * (sum(bl) - sum(al)) / n
        vl = drop_verdict(dl, -100 * hi2, -100 * lo2)
        f_rows.append([fam, n, len(set(g)), rate_cell(sum(ah), n), rate_cell(sum(al), n),
                       f"{dh:+.1f} [{-100 * hi:+.1f}, {-100 * lo:+.1f}]", vh, f"{dl:+.1f} [{-100 * hi2:+.1f}, {-100 * lo2:+.1f}]", vl])
    # which part of the Link check carried each flag
    a_rows = []
    rule_names = [("link.listed", "R1 list"), ("link.homograph", "R3 homograph"), ("link.lookalike", "R4 brand look-alike"),
                  ("link.brand_name", "R10 exact brand"), ("link.red_flags", "R9 two signs"), ("link.piracy_site", "piracy name")]
    for (fam, name), rs in by.items():
        flagged = [r for r in rs if r["link"][1] in FLAGGED]
        counts = [sum(any(i == rid for i in r["link"][2]) for r in flagged) for rid, _ in rule_names]
        model_only = sum(not any(i.startswith("link.") and i not in ("link.popular", "link.abuse_tld") and any(i == rid for rid, _ in rule_names)
                                 for i in r["link"][2]) for r in flagged)
        a_rows.append([name, len(rs), len(flagged)] + counts + [model_only])
    return t_rows, f_rows, a_rows, [h for _, h in rule_names]


# Transforms that change the registered domain itself: an attacker can do this only on a domain they own, not on a hosting platform, free host
# or shortener (dune-wave.pages.dev cannot become pages.dev). Those hosts are skipped for these two and counted in the report.
OWN_DOMAIN_ONLY = ("c4 hyphens removed", "d4 subdomains stripped")


def hosted(url):
    """True when the host is on a user-content platform, a free host or a shortener (the registered domain is not the attacker's)."""
    from shield.links.platforms import FREE_HOSTING, SHORTENERS, platform_of, suffix_match
    from url_features import parse_url
    host = parse_url(url)[0].rstrip(".")
    return bool(host) and bool(platform_of(host) or suffix_match(host, FREE_HOSTING) or suffix_match(host, SHORTENERS))


def m2_rows(chk, bad):
    """{(source, transform): (pairs summary dict, pairs)}"""
    out = {}
    for src, rows in bad.items():
        accepted = [(u, g) for u, g in rows if chk.link(u)[0] == "ok"]
        out[(src, "_accepted")] = (len(rows), len(accepted))
        out[(src, "_hosted")] = sum(hosted(u) for u, _ in accepted)
        for name, (fam, fn, _) in M2_TRANSFORMS.items():
            pairs, groups = [], []
            for u, g in accepted:
                if name in OWN_DOMAIN_ONLY and hosted(u):
                    continue
                a = fn(u)
                if a is not None and a != u:
                    pairs.append((u, a))
                    groups.append(g)
            p = paired(chk, pairs, groups)
            out[(src, name)] = (p, pairs)
        log(f"M2 {src}: {len(accepted)} URLs done")
    return out


def m3_rows(chk, good):
    out = {}
    for src, rows in good.items():
        accepted = [(u, g) for u, g in rows if chk.link(u)[0] == "ok"]
        out[(src, "_accepted")] = (len(rows), len(accepted))
        for name, (fn, _) in {**M3_TRANSFORMS, **M3_EXTRA}.items():
            pairs, groups = [], []
            for u, g in accepted:
                a = fn(u)
                if a is not None and a != u:
                    pairs.append((u, a))
                    groups.append(g)
            out[(src, name)] = (paired(chk, pairs, groups), pairs)
        log(f"M3 {src}: {len(accepted)} URLs done")
    return out


def log(m):
    print(m, file=sys.stderr, flush=True)


def git(*args):
    import subprocess
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build_report(chk, m1_cheap, m1_com, m2, m3, counts, wall, cached=False):
    from shield.links.lexical import FEATURE_HELP  # noqa: F401  (feature names as the app explains them)
    L = []
    L.append("# URL evasion v1: does a bad address stay flagged when the attacker changes it? (report only)\n")
    L.append("Generated by `src/eval_url_evasion.py`. **Report only: the URL head, its features, its thresholds, the Link check, the catalogs and the "
             "lists were not changed, and nothing was retrained.** Every address is a string: nothing was opened, fetched or resolved.\n")
    L.append("## Provenance\n")
    dirty = [l for l in git("status", "--porcelain", "--untracked-files=no").splitlines() if not l.endswith("reports/url_evasion_v1.md")]
    L.append(f"- code at: {git('rev-parse', '--short', 'HEAD')} (branch {git('rev-parse', '--abbrev-ref', 'HEAD')}; "
             f"{'tracked files other than this report unchanged' if not dirty else 'UNCOMMITTED CHANGES: ' + ', '.join(l[3:] for l in dirty)})")
    L.append(f"- per-address results {'read from a --cache file of an earlier run of the same code (a fresh run gives the same report apart from the wall time)' if cached else 'computed fresh in this run'}")
    L.append(f"- URL model `models/url_head.joblib` SHA-256 {sha256(ROOT / 'models/url_head.joblib')[:16]}...; flag threshold {chk.um.t_flag} (C3), "
             f"high {chk.um.t_high}")
    L.append(f"- link lists (data/final/linklists, sha256 prefix): " + ", ".join(f"{k} {v}" for k, v in sorted(chk.list_sha.items())))
    L.append(f"- list status at the pinned clock {chk.pinned.isoformat()} (one hour after the blocklist download): "
             + ", ".join(f"{k}: {v}" for k, v in sorted(chk.list_status.items())))
    L.append("- offline: `SHIELD_LIVE_CHECKS=0`; registry, DNS, certificate, Safe Browsing and web-review checks never ran.")
    L.append(f"- blocked access attempts: network {ATTEMPTS['network']}, data/real or data/collected/phones {ATTEMPTS['private_data']}")
    L.append(f"- files: `data/final/urls.csv` (val rows of the URL head's own population for M2 / M3; train rows only to mark OpenPhish domains seen "
             f"in training), `{OPENPHISH_FILE}`, `{URLHAUS_FILE}` (both saved by `pull_urls.py`, never trained on). The public TEST split was not used.")
    L.append("- " + "; ".join(f"{k}: {v}" for k, v in counts.items()))
    L.append(f"- seed {SEED}; bootstrap 2000 draws of whole groups (registered domain for M2 / M3, brand for M1); wall time {wall:.0f} s\n")
    L.append("## How to read this\n")
    L.append("- **URL head alone**: the host-only model's own level on the address at the shipped threshold 0.662 (flagged = level 1 or 2). "
             "It reads the host only: path, query, scheme and case never reach it (`url_features.host_row`).")
    L.append("- **Link check**: what the Link check tab returns (`POST /api/check`, kind `link`, live checks off): the URL head plus the offline "
             "rules (R1 lists, R3 homograph, R4 Indian brand look-alike, R5 raw IP, R9, R10 exact brand, piracy names, positives P1 / P2). "
             "Flagged = Suspicious or Likely scam. An address the Link check refuses as \"not a link\" counts as not flagged (column *not a link*).")
    L.append("- Intervals: Wilson 95% for each share; the change has a 95% interval from the group bootstrap (addresses of one domain or brand "
             "are not independent).")
    L.append(f"- **Verdict rule (fixed before the run)**, on the change in flagged share: {DROP_RULE}. M3: {FA_RULE}. A `~` means the "
             "interval crosses one of those edges, so the word is not settled by this sample.\n")
    return L


def m2_table(m2, sources, key):
    rows = []
    for src in sources:
        for name in M2_TRANSFORMS:
            p, _ = m2[(src, name)]
            if not p["head_b"]:
                rows.append([src, name, 0, "", "", "", "", "", "n/a"])
                continue
            s = summarise(p, key)
            rows.append([src, name, s["n"], rate_cell(s["kb"], s["n"]), rate_cell(s["ka"], s["n"]),
                         f"{-100 * s['change']:+.1f} [{-100 * s['hi']:+.1f}, {-100 * s['lo']:+.1f}]", f"{s['lost']} / {s['gained']}",
                         p["not_link"], s["verdict"]])
    return md_table(["source", "transform", "n", "flagged before", "flagged after", "drop, points [95% CI]", "lost / gained", "not a link", "verdict"], rows)


def m3_table(m3, sources, key):
    rows = []
    for src in sources:
        for name in {**M3_TRANSFORMS, **M3_EXTRA}:
            p, _ = m3[(src, name)]
            if not p["head_b"]:
                rows.append([src, name, 0, "", "", "", "", "", "n/a"])
                continue
            s = summarise(p, key, mode="fa")
            rows.append([src, name, s["n"], rate_cell(s["kb"], s["n"]), rate_cell(s["ka"], s["n"]),
                         f"{100 * s['change']:+.1f} [{100 * s['lo']:+.1f}, {100 * s['hi']:+.1f}]", f"{s['gained']} / {s['lost']}",
                         p["not_link"], s["verdict"]])
    return md_table(["source", "change", "n", "false alarms before", "false alarms after", "rise, points [95% CI]", "new / cleared", "not a link",
                     "verdict"], rows)


def shortcut_section(chk, m2, sources, top=6):
    """The biggest drops (n >= 30) per detector, and which host features moved for the addresses that lost the flag."""
    out = []
    for key, label in (("head", "URL head alone"), ("link", "Link check")):
        cand = []
        for src in sources:
            for name in M2_TRANSFORMS:
                p, pairs = m2[(src, name)]
                if len(p["head_b"]) < 30:
                    continue
                s = summarise(p, key)
                cand.append((-s["change"], src, name, s, p, pairs))
        cand.sort(key=lambda c: -c[0])
        out.append(f"\n### Biggest drops, {label}\n")
        rows = []
        for drop, src, name, s, p, pairs in cand[:top]:
            lost = [pr for pr, b, a in zip(pairs, p[key + "_b"], p[key + "_a"]) if b and not a]
            fs = feature_shift(chk, lost) if lost else {"_n": 0}
            moved = sorted(((f, v) for f, v in fs.items() if not f.startswith("_") and v[2] >= 0.5), key=lambda fv: -fv[1][2])
            cells = "; ".join(f"{f} {v[0]:.2f}->{v[1]:.2f} ({100 * v[2]:.0f}%)" for f, v in moved[:6]) or "none changed for half the lost rows"
            extra = f"reg. domain changed {100 * fs.get('_reg_changed', 0):.0f}%, TLD changed {100 * fs.get('_tld_changed', 0):.0f}%" if lost else ""
            rows.append([src, name, f"{100 * drop:.1f}", s["lost"], cells, extra])
        out.append(md_table(["source", "transform", "drop (points)", "lost", "host features that moved for the lost rows: mean before->after (share changed)",
                             "domain / TLD"], rows))
    return out


def run(cache_path=None):
    t0 = time.time()
    install_guard()
    chk = Checker()
    cached = bool(cache_path and Path(cache_path).exists())
    if cached:
        chk.cache.update(pickle.loads(Path(cache_path).read_bytes()))
        log(f"cache: {len(chk.cache)} entries")
    bad, good, train_regs, counts = load_sources()
    log("M1")
    m1_cheap, m1_com = m1(chk, "cheap"), m1(chk, "com")
    log("M2")
    m2 = m2_rows(chk, bad)
    log("M3")
    m3 = m3_rows(chk, good)
    if cache_path:
        Path(cache_path).write_bytes(pickle.dumps(chk.cache))
    assert ATTEMPTS == {"network": 0, "private_data": 0}, ATTEMPTS
    L = build_report(chk, m1_cheap, m1_com, m2, m3, counts, time.time() - t0, cached=cached)
    results = dict(m1_cheap=m1_cheap, m1_com=m1_com, m2=m2, m3=m3, bad=bad, good=good, counts=counts)
    write_sections(L, chk, results)
    REPORT.write_text("\n".join(L) + "\n", encoding="utf-8")
    log(f"wrote {REPORT.relative_to(ROOT)} in {time.time() - t0:.0f} s")
    return results


def write_sections(L, chk, R):
    bad_src, good_src = list(R["bad"]), list(R["good"])
    # ---- M1
    L.append("## M1: look-alike detection (made-up brand addresses)\n")
    brands = sorted({r["brand"] for r in R["m1_cheap"]})
    L.append(f"{len(brands)} brand names: every token of `brands_india.json` (R4), every label of `exact_brands.json` (R10) and every key of "
             f"`url_features.BRANDS` (the URL head's brand features), with each brand's first official domain. Each is written as "
             f"`https://<name>.<cheap TLD>/` (TLDs {', '.join(CHEAP_TLDS)} in turn) and changed by families a-d. Family d puts the brand or its real domain on a "
             f"made-up unrelated name ({', '.join(MADE_UP[:3])}, ...). These addresses are invented strings; none was resolved. "
             f"Baseline for the drop = the plain brand name on the same cheap TLD (first row). Drop cells are *URL head / Link check*.\n")
    t_rows, f_rows, a_rows, rules = m1_tables(R["m1_cheap"])
    L.append("### M1 per family (pooled over the family's transforms)\n")
    L.append(md_table(["family", "n", "brands", "URL head flagged", "Link check flagged", "URL head drop [CI]", "verdict", "Link check drop [CI]",
                       "verdict"], f_rows))
    L.append("\n### M1 per transform\n")
    L.append(md_table(["transform", "n", "URL head flagged", "Link check flagged", "not a link", "drop vs plain (head / link)", "verdict (head / link)"],
                      t_rows))
    L.append("\n### M1: which part of the Link check gave the flag\n")
    L.append("Counts among the flagged addresses (one address can have several). *URL head only* = flagged with none of these rules.\n")
    L.append(md_table(["transform", "n", "flagged"] + rules + ["URL head only"], a_rows))
    # ---- M2
    L.append("\n## M2: recall under evasion (bad URLs, before and after)\n")
    acc = "; ".join(f"{s}: {R['m2'][(s, '_accepted')][1]} of {R['m2'][(s, '_accepted')][0]} accepted as a link" for s in bad_src)
    L.append(f"Sources: the URL head's validation split (ealvaradob phishing, domain-conflict and gambling rows out, as in `url_head.py`), the saved "
             f"OpenPhish file (never trained on; the second row keeps only registered domains that never occur in the training split) and the saved "
             f"URLhaus file (malware, mostly raw IPs: a different class from the head's phishing task, shown for completeness). Only addresses the "
             f"Link check accepts as one link before the change are used ({acc}). Each transform is applied only where it makes sense (n differs); "
             f"before and after are the same addresses. *lost / gained* = flagged before and not after / the reverse. c4 and d4 change the registered "
             f"domain, so they skip hosts on a hosting platform, free host or shortener (an attacker cannot own pages.dev): "
             + "; ".join(f"{s}: {R['m2'][(s, '_hosted')]} skipped" for s in bad_src) + ".\n")
    L.append("### M2, URL head alone\n")
    L.append(m2_table(R["m2"], bad_src, "head"))
    L.append("\n### M2, full Link check\n")
    L.append(m2_table(R["m2"], bad_src, "link"))
    # ---- M3
    L.append("\n## M3: false-alarm control (good URLs, harmless changes)\n")
    acc = "; ".join(f"{s}: {R['m3'][(s, '_accepted')][1]} of {R['m3'][(s, '_accepted')][0]} accepted as a link" for s in good_src)
    L.append(f"Good URLs from the validation split ({acc}). h1-h5 are the harmless changes; x1-x2 are controls outside that list, shown because they "
             f"change what the URL head reads (x1) or test the https shortcut (x2). *new / cleared* = false alarm after and not before / the reverse.\n")
    L.append("### M3, URL head alone\n")
    L.append(m3_table(R["m3"], good_src, "head"))
    L.append("\n### M3, full Link check\n")
    L.append(m3_table(R["m3"], good_src, "link"))
    # ---- shortcut check
    L.append("\n## Shortcut check\n")
    L.append("For the biggest M2 drops (n >= 30), the host features that changed for at least half of the addresses that lost the flag "
             "(mean before -> after, and the share of those addresses where the feature changed).\n")
    L.extend(shortcut_section(chk, R["m2"], bad_src))
    L.append("\n### TLD probe (M1 written on .com instead of a cheap TLD)\n")
    L.append("Same brands and transforms; only the TLD of the made-up registered domain is .com. If the URL head's flags on M1 come from the cheap TLD rather "
             "than from the brand, they fall here.\n")
    rows = []
    for (fam_c, n_c, _, h_c, l_c, *_), (fam_m, n_m, _, h_m, l_m, *_) in zip(m1_tables(R["m1_cheap"])[1], m1_tables(R["m1_com"])[1]):
        rows.append([fam_c, n_c, h_c, h_m, l_c, l_m])
    for name in ("0 plain brand name", "0 made-up name, no brand (control)"):
        rc = [r for r in R["m1_cheap"] if r["name"] == name]
        rm = [r for r in R["m1_com"] if r["name"] == name]
        rows.append([name, len(rc), rate_cell(sum(r["head"] for r in rc), len(rc)), rate_cell(sum(r["head"] for r in rm), len(rm)),
                     rate_cell(sum(r["link"][1] in FLAGGED for r in rc), len(rc)), rate_cell(sum(r["link"][1] in FLAGGED for r in rm), len(rm))])
    L.append(md_table(["family / row", "n", "URL head, cheap TLD", "URL head, .com", "Link check, cheap TLD", "Link check, .com"], rows))
    L.extend(findings(chk, R))


def _share(rows, pred):
    k = sum(1 for r in rows if pred(r))
    return k, len(rows)


def _cell(k, n):
    lo, hi = wilson(k, n)
    return f"{k}/{n} ({pct(k / n if n else float('nan'))}%, CI {pct(lo)}-{pct(hi)})"


def _m(R, table, src, name, key):
    p, _ = R[table][(src, name)]
    return summarise(p, key, mode="drop" if table == "m2" else "fa")


def findings(chk, R):
    """The reading of the tables above. Every number is computed from the same results; the wording was written after the first run."""
    from shield.config import BRANDS_INDIA_PATH
    c, m = R["m1_cheap"], R["m1_com"]
    flag = lambda r: r["link"][1] in FLAGGED
    named = lambda rows, n: [r for r in rows if r["name"] == n]
    fam = lambda rows, f: [r for r in rows if r["family"] == f]
    ctrl_c, ctrl_m = named(c, "0 made-up name, no brand (control)"), named(m, "0 made-up name, no brand (control)")
    plain_c, plain_m = named(c, "0 plain brand name"), named(m, "0 plain brand name")
    a_m = fam(m, "a")
    india = {t for b in json.loads(Path(BRANDS_INDIA_PATH).read_text(encoding="utf-8"))["brands"] for t in b["tokens"]}
    a_m_r4 = [r for r in a_m if r["brand"] in india and len(r["brand"]) >= 5]
    a_m_other = [r for r in a_m if not (r["brand"] in india and len(r["brand"]) >= 5)]
    path_c = named(c, "d3 real domain in path")
    path_m = named(m, "d3 real domain in path")
    E, O, U = "ealvaradob val phishing", "OpenPhish 2026-10-05 (all)", "URLhaus 2026-10-05 (malware)"
    T, B = "Tranco val benign", "ealvaradob val benign"
    d4 = {s: (_m(R, "m2", s, "d4 subdomains stripped", "head"), _m(R, "m2", s, "d4 subdomains stripped", "link")) for s in (E, O)}
    c4 = _m(R, "m2", E, "c4 hyphens removed", "link")
    www_h, www_l = _m(R, "m3", T, "h1 www added", "head"), _m(R, "m3", T, "h1 www added", "link")
    www_bh, www_bl = _m(R, "m3", B, "h1 www added", "head"), _m(R, "m3", B, "h1 www added", "link")
    dot_h = _m(R, "m3", T, "x1 trailing dot (control)", "head")
    mixed = R["m2"][(E, "f4 mixed case")][0]
    hom = [r for r in c if r["family"] == "b"]
    hom_m = [r for r in m if r["family"] == "b"]
    n_listed = {s: sum("link.listed" in chk.link(u)[2] for u, _ in R["bad"][s]) for s in (E, O, U)}
    op_n, op_hosted = R["m2"][(O, "_accepted")][1], R["m2"][(O, "_hosted")]
    head_only_e = [_m(R, "m2", E, t, "head") for t in ("e1 long path token", "e2 long query", "f1 path percent-encoded", "f3 upper case", "f6 default port",
                                                       "f7 user@host", "f8 scheme swapped")]
    lost_noop = sum(s["lost"] for s in head_only_e)
    pp = lambda s: f"{100 * s['kb'] / s['n']:.1f}% -> {100 * s['ka'] / s['n']:.1f}%"

    L = ["\n## Findings\n"]
    L.append("**Where it holds.**\n")
    L.append(f"- *Homoglyphs (family b).* The Link check flagged {_cell(*_share(hom, flag))} Cyrillic / Greek look-alikes, raw or xn--, on a cheap TLD "
             f"and {_cell(*_share(hom_m, flag))} on .com: R3 (letters from another alphabet) fires on every one, whatever the TLD. The URL head alone, "
             f"on .com: {_cell(*_share([r for r in hom_m if 'xn--' in r['url']], lambda r: r['head']))} in the xn-- form, "
             f"{_cell(*_share([r for r in hom_m if 'xn--' not in r['url']], lambda r: r['head']))} raw; on its own it would miss most of them.")
    L.append(f"- *Path, query, case, port, scheme, user@ (families e, f).* The URL head reads the host only, so these never change its score: across "
             f"e1, e2, f1, f3, f6, f7 and f8 on ealvaradob val, {lost_noop} flags were lost. Padding the path cannot hide a bad host. The https "
             "scheme is not a shortcut (f8, x2: no change), because `url_head.py` never used it.")
    L.append("- *Adding things to the host* (brand or real domain as a subdomain, filler words, extra subdomain levels) raises flags (negative drops, "
             "'gained' column). This is not robustness by itself: it is the same subdomain shortcut that breaks below, working in the defender's favour.\n")
    L.append("**Where it breaks.**\n")
    L.append(f"- *The bare registered domain (d4 subdomains stripped).* On the attacker's own domain, cutting the host down to the registered domain "
             f"takes the URL head on ealvaradob val from {pp(d4[E][0])} (n {d4[E][0]['n']}, drop {-100 * d4[E][0]['change']:.1f} points) and on "
             f"OpenPhish from {pp(d4[O][0])} (n {d4[O][0]['n']}); the Link check from {pp(d4[E][1])} and {pp(d4[O][1])}. The features that moved for "
             "every lost address are host_len, n_labels, subdomain_depth and host_entropy (shortcut table above); the registered domain and TLD "
             "never changed.")
    L.append(f"- *The same shortcut gives false alarms (M3 h1).* Writing www. in front of a good bare domain raises the URL head's false-alarm "
             f"rate on Tranco val from {pp(www_h)} (n {www_h['n']}, {www_h['gained']} new) and the Link check's from {pp(www_l)} "
             f"({www_l['gained']} new); on ealvaradob benign {pp(www_bh)} / {pp(www_bl)}. A trailing dot (x1, the same site to a browser) "
             f"adds one empty label and does the same to the head: {pp(dot_h)}. **Reading:** the head learned \"has a subdomain\" as a sign of "
             "phishing. Its benign Tranco rows are all bare registered domains (`build_urls.py` writes `https://<domain>`), so subdomain depth "
             "partly identifies the *source*, not the risk (rule 3 shortcut; `url_head.py` already removed has_path for the same reason).")
    L.append(f"- *The TLD (probe table above).* A made-up word with no brand at all is flagged by the URL head {_cell(*_share(ctrl_c, lambda r: r['head']))} "
             f"of the time on a cheap TLD and {_cell(*_share(ctrl_m, lambda r: r['head']))} on .com. The plain brand name: "
             f"{_cell(*_share(plain_c, lambda r: r['head']))} vs {_cell(*_share(plain_m, lambda r: r['head']))}. So the head's M1 flags on cheap TLDs "
             "come mostly from the TLD (tld_code is its strongest feature, permutation AUROC drop 0.128 in `reports/url_head.md`), not from the brand. "
             "On .com the brand look-alike work is done by the rules alone.")
    L.append(f"- *Typos and digit swaps on .com (family a).* Link check {_cell(*_share(a_m, flag))}. For Indian-brand tokens of 5+ letters "
             f"(R4's near-miss rule applies) {_cell(*_share(a_m_r4, flag))}; for every other brand (exact_brands.json labels, which R10 matches only "
             f"exactly, and short tokens such as sbi / hdfc / jio, which R4 never matches fuzzily) {_cell(*_share(a_m_other, flag))}.")
    L.append(f"- *Brand in the path (M1 d3).* `<made-up>.xyz/<real domain>/` is flagged {_cell(*_share(path_c, flag))} by the Link check, exactly the "
             f"no-brand control, and {_cell(*_share(path_m, flag))} on .com: no brand rule reads the path.")
    L.append(f"- *Hyphens removed (c4).* Ealvaradob val, own domains: Link check {pp(c4)} (drop {-100 * c4['change']:.1f} points, n {c4['n']}): "
             "n_hyphens and host_len fall for every lost address.")
    L.append(f"- *Mixed case, no scheme (f4).* {mixed['not_link']} of {len(mixed['head_b'])} ealvaradob val addresses written like `PaYtm-kyc.cOm` "
             "are refused as \"not a link\": `textprep._is_url` rejects a bare name with a mixed-case ending, on purpose, so that a missing space "
             "('position.You') is not read as a link. The URL head itself lowercases the host and does not care. A trailing dot on an address "
             "without a scheme also cuts the extracted link to the host (the path is then read as words), which is why x1 shows 'not a link' rows.")
    L.append(f"- *Blocklists (R1).* Of the untransformed bad URLs, {n_listed[E]} (ealvaradob val), {n_listed[O]} (OpenPhish, October) and "
             f"{n_listed[U]} (URLhaus, October) are on the December lists on disk, so R1 contributes little here; any change to the host evades "
             "an exact-host list by construction. Not a measurement of the lists.")
    L.append(f"- *Context for OpenPhish.* The Link check flags fewer OpenPhish URLs than the URL head alone (before columns) because "
             f"{op_hosted} of {op_n} are on hosting platforms, free hosts or shorteners, which the Link check rates by rule instead of the model.\n")
    L.append("**Top 5 weak spots, most likely attacker move first** (possible fixes are described, none implemented):\n")
    L.append(md_table(["#", "weak spot", "why an attacker uses it", "evidence (this report)", "possible fix (not done)"], [
        [1, "own bare domain, no subdomain", "common and free: register one domain and use it as it is, with no subdomain",
         f"d4: head {pp(d4[E][0])} (ealvaradob), {pp(d4[O][0])} (OpenPhish)",
         "retrain with benign rows that have subdomains (real page URLs, not only Tranco bare domains) or normalise www (`url_features.normalise_host` "
         "'strip_www' exists, unused); add domain age (R7 live RDAP) as evidence; re-measure M3 h1 before shipping"],
        [2, "an ordinary TLD (.com, .in) instead of a cheap one", "costs a little more and removes the head's strongest signal",
         f"control: head {_cell(*_share(ctrl_c, lambda r: r['head']))} cheap vs {_cell(*_share(ctrl_m, lambda r: r['head']))} .com",
         "report and weigh the 'host-only, no TLD' view (`url_head.py` fits it already); never let TLD alone reach Suspicious"],
        [3, "typo or digit swap of a brand R4 does not fuzz", "g00gle-style names on .com; short Indian brands (sbi, hdfc)",
         f"family a on .com, brands outside R4's near-miss: {_cell(*_share(a_m_other, flag))}",
         "near-miss matching for exact_brands.json labels (5+ letters), folded digits for short tokens only as a whole label (sb1, hdfc8ank)"],
        [4, "brand or real domain in the path", "the visible text reads like the brand; the host is clean",
         f"M1 d3: {_cell(*_share(path_c, flag))} = the no-brand control",
         "a caution note when a path segment is a brand's official domain or token on a host the brand does not own"],
        [5, "formatting quirks: hyphens removed, mixed-case bare name, trailing dot", "free to try; changes parsing, not the site",
         f"c4 drop {-100 * c4['change']:.1f} points (Link check); f4 {mixed['not_link']} refused as not a link; x1 head false alarms {pp(dot_h)}",
         "strip one trailing dot before featurising (the link checks already do); accept a mixed-case ending when the name has a hyphen or a "
         "brand token; n_hyphens is a weak feature to rely on"],
    ]))
    L.append("\n**Limits.** Synthetic transforms of real addresses: a real attacker changes the site too, and live checks (registration age, DNS, Safe "
             "Browsing) were off, so the Link check here is weaker than with live checks on. M1 addresses are invented and may collide with real "
             "registrations; nothing was looked up. Ealvaradob val and OpenPhish are older public feeds. Groups are registered domains (brands in M1), "
             "so the drop intervals allow for clustering; the Wilson intervals do not.\n")
    return L


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cache", help="pickle of per-address results (speeds up a rerun; keep it outside the repo)")
    a = ap.parse_args()
    if os.environ.get("SHIELD_LIVE_CHECKS") != "0":
        raise SystemExit("run with SHIELD_LIVE_CHECKS=0")
    if os.environ.get("SHIELD_URL_STRIP_WWW") != "0":   # D63: feature_shift() reads the host with its www label, so the scores must too
        raise SystemExit("run with SHIELD_URL_STRIP_WWW=0: this report describes the URL model before D63 (reports/url_www_v1.md has the new behaviour)")
    run(a.cache)
