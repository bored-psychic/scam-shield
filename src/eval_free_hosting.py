"""Free hosting, stage 1 (measure only): what could warn about scam pages on vercel.app, pages.dev, netlify.app ... without accusing honest users?

Report only. The app, its models, lists, thresholds and data are not changed, no model is fitted, and nothing is opened, resolved or fetched: every address is a
string. The shipped Link check is called offline (SHIELD_LIVE_CHECKS=0) through eval_url_evasion.Checker, with its audit hook that blocks every socket call and
any open under data/real/ or data/collected/phones/.

    SHIELD_LIVE_CHECKS=0 .venv/bin/python src/eval_free_hosting.py --work DIR [--play CSV]    -> DIR/free_hosting.json, DIR/tables.md

Blocklists. The feed of 26 December is also the app's own OpenPhish list, so with the lists on the app "catches" it by construction. Every measurement of any other
signal is made with the OpenPhish and URLhaus matches switched off (blocklists_off).

TEST. Rows of the public TEST split are dropped right after urls.csv is read (drop_test asserts it). From every other file, rows whose address or host is in that
split are dropped too (drop_seen_in_test).

Options C (name and path checks) are the rule_* functions below. The brand list WIDE was written from general knowledge after reading the October feed and
BEFORE the December names were read, so December is the fair test of it and October is not.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from multiprocessing import get_context
from pathlib import Path
from urllib.parse import unquote, urlsplit

os.environ.setdefault("OMP_NUM_THREADS", "1")        # one address at a time: extra model threads only spin
import eval_url_evasion as E
from url_features import BRANDS, SUSPICIOUS, parse_url

ROOT = E.ROOT
T0 = time.monotonic()
URLS = ROOT / "data/final/urls.csv"
OCT = ROOT / "data/raw/openphish_2026-10-05.csv"
DEC = ROOT / "data/eval_live/openphish_feed_2026-12-26.txt"
BAD22, GOOD22 = ROOT / "data/eval_live/phish_2026-10-22.csv", ROOT / "data/eval_live/benign_2026-10-22.csv"
PHIUSIIL = ROOT / "data/fresh/raw/PhiUSIIL_Phishing_URL_Dataset.csv"
MESSAGES = ROOT / "data/final/messages.csv"
FREE, UC, SHORT, NEITHER = "FREE_HOSTING", "USER_CONTENT", "shortener", "neither"
LEVEL_WORD = {"likely_scam": "Likely scam", "suspicious": "Suspicious", "no_warning_signs": "No warning signs", "cant_judge": "Can't judge"}
B_OCT, B_22, B_DEC, B_EALV, B_PHI = "OpenPhish 5 Oct", "OpenPhish 22 Oct (sample)", "OpenPhish 26 Dec", "ealvaradob phishing", "PhiUSIIL phishing 2022-23"
G_EALV, G_22, G_PLAY = "ealvaradob good", "Tranco sample 22 Oct", "Play developers 2021"


# ------------------------------------------------------------------ strings
def refang(u):
    return re.sub(r"^hxxp", "http", u.strip()).replace("[.]", ".")


def bare(host):
    """The host without one leading www., so www.x.vercel.app and x.vercel.app count as one page owner."""
    return host[4:] if host.startswith("www.") and host.count(".") >= 2 else host


@lru_cache(maxsize=None)
def place(url):
    """(group, platform, bare host): which platforms.py list the host is on, in the order the app reads them."""
    from shield.links.platforms import FREE_HOSTING, SHORTENERS, USER_CONTENT, suffix_match
    host = parse_url(url)[0].rstrip(".")
    for name, lst in ((SHORT, SHORTENERS), (FREE, FREE_HOSTING), (UC, USER_CONTENT)):
        if (d := suffix_match(host, lst)):
            return name, d, bare(host)
    return NEITHER, "", bare(host)


def is_front_page(url):
    """The free-hosting platform's own site (vercel.app, www.vercel.app): nobody's user page. A short link or a docs.google.com form is not a front page."""
    kind, d, h = place(url)
    return kind == FREE and h == d


def owner_part(url):
    """What the page's owner chose: the host in front of the platform's name (without www.)."""
    _, d, h = place(url)
    return h[: -len(d) - 1] if d and h != d else ""


def rest_of(url):
    """Path, query and fragment, percent-decoded twice, lower case."""
    return unquote(unquote(E.split_url(url).rest)).lower()


def has_path(url):
    s = urlsplit(url if "://" in url else "http://" + url)
    return bool(s.path.strip("/") or s.query or s.fragment)


def tokens(s):
    return [t for t in re.split(r"[^a-z0-9]+", s.lower()) if t]


# ------------------------------------------------------------------ rows
def drop_test(df):
    """df without the public TEST split; every later step sees only what this returns."""
    out = df[df["split"].astype(str) != "test"].copy()
    assert set(out["split"].astype(str)) <= {"train", "val"}, "a TEST row is left"
    return out


def drop_seen_in_test(urls, test_urls, test_hosts):
    """(kept, dropped count): rows of another file whose exact address or host is in the public TEST split are dropped."""
    kept = [u for u in urls if u not in test_urls and bare(parse_url(u)[0]) not in test_hosts]
    assert not any(u in test_urls or bare(parse_url(u)[0]) in test_hosts for u in kept)
    return kept, len(urls) - len(kept)


def load_play(path):
    """({bare host: (developer id, first address)}, listings read): user pages on FREE_HOSTING named as an app's website or privacy policy. Only those two columns and
    the developer id are read; the e-mail column never is."""
    import pandas as pd
    from shield.links.platforms import FREE_HOSTING
    rx = "|".join(re.escape(d) for d in sorted(FREE_HOSTING))
    out, n = {}, 0
    for ch in pd.read_csv(path, usecols=["Developer Website", "Privacy Policy", "Developer Id"], dtype=str, chunksize=300_000):
        n += len(ch)
        for col in ("Developer Website", "Privacy Policy"):
            x = ch[[col, "Developer Id"]].dropna()
            for u, dev in x[x[col].str.contains(rx, case=False)].itertuples(index=False):
                u = u.strip()
                kind, d, h = place(u)
                if kind == FREE and h != d:
                    out.setdefault(h, (hashlib.sha256(dev.encode()).hexdigest()[:12], u))
    return out, n


def load(play_path):
    """(bad {source: [url]}, good {source: [url]}, accounting rows [file, step, rows])."""
    import pandas as pd
    raw = pd.read_csv(URLS, usecols=["url", "label", "source", "split"], low_memory=False)
    test = raw[raw["split"].astype(str) == "test"]["url"].astype(str)
    test_urls, test_hosts = set(test), {bare(parse_url(u)[0]) for u in test}
    df, acct = drop_test(raw), []
    acct.append(["urls.csv", "read", len(raw)])
    acct.append(["urls.csv", "dropped: public TEST split", len(raw) - len(df)])
    pick = lambda s, l: df.loc[(df["source"] == s) & (df["label"] == l), "url"].astype(str).tolist()
    bad, good = {B_OCT: pick("openphish", "phishing"), B_EALV: pick("ealvaradob", "phishing")}, {G_EALV: pick("ealvaradob", "benign")}
    tranco = pick("tranco", "benign")
    assert set(bad[B_OCT]) <= set(pd.read_csv(OCT)["url"].astype(str)), "urls.csv holds OpenPhish rows that are not in the October file"
    acct += [["urls.csv", f"kept as {n}", len(v)] for n, v in ((B_OCT, bad[B_OCT]), (B_EALV, bad[B_EALV]), (G_EALV, good[G_EALV]))]
    acct.append(["urls.csv", "set aside: Tranco rows (bare domains; the ones on a platform are the platform's own front page, not a user page)", len(tranco)])
    acct.append(["urls.csv", "set aside: gambling and malware rows (another question)", len(df) - sum(map(len, (bad[B_OCT], bad[B_EALV], good[G_EALV], tranco)))])
    files = [(B_DEC, bad, DEC.read_text().split()), (B_22, bad, [refang(u) for u in pd.read_csv(BAD22)["url_defanged"]]),
             (G_22, good, [refang(u) for u in pd.read_csv(GOOD22)["url_defanged"]])]
    phi = pd.read_csv(PHIUSIIL, usecols=["URL", "label"], dtype=str)
    files.append((B_PHI, bad, phi.loc[phi["label"] == "0", "URL"].str.strip().tolist()))
    acct.append(["PhiUSIIL", "not used: label 1 (good; none is a user page on a hosting platform)", int((phi["label"] == "1").sum())])
    for name, side, urls in files:
        uniq = list(dict.fromkeys(urls))
        side[name], n = drop_seen_in_test(uniq, test_urls, test_hosts)
        acct += [[name, "read", len(urls)], [name, "dropped: repeated address", len(urls) - len(uniq)], [name, "dropped: address or host is in the public TEST split", n],
                 [name, "kept", len(side[name])]]
        assert len(urls) == len(urls) - len(uniq) + n + len(side[name])
    devs = {}
    if play_path:
        play, n = load_play(play_path)
        bad_hosts = {bare(parse_url(u)[0]) for v in bad.values() for u in v}
        in_test, in_bad = [h for h in play if h in test_hosts], [h for h in play if h in bad_hosts and h not in test_hosts]
        keep = {h: v for h, v in play.items() if h not in test_hosts and h not in bad_hosts}
        assert len(play) == len(in_test) + len(in_bad) + len(keep)
        good[G_PLAY], devs = [v[1] for v in keep.values()], {h: v[0] for h, v in keep.items()}
        acct += [[G_PLAY, "app listings read", n], [G_PLAY, "different free-hosted names in them", len(play)], [G_PLAY, "dropped: host is in the public TEST split", len(in_test)],
                 [G_PLAY, "dropped: host is also in a phishing source", len(in_bad)], [G_PLAY, "kept (one address per name)", len(keep)]]
    return bad, good, acct, devs


# ------------------------------------------------------------------ the Link check, blocklists on and off
class blocklists_off:
    """Inside the block LinkLists.listed() answers "on no list" (this process only). Without it, any signal measured on a feed that is also the app's own OpenPhish
    list would look perfect."""
    def __init__(self, chk):
        self.chk = chk

    def __enter__(self):
        self.saved_cache, self.chk.cache = self.chk.cache, {}
        self.chk.lists.listed = lambda url, host: []
        return self.chk

    def __exit__(self, *a):
        del self.chk.lists.listed          # the instance attribute; the class method is back
        self.chk.cache = self.saved_cache


def link_results(chk, urls):
    """{url: (level with lists on, level with lists off, listed?, URL head flags it?)}. The lists can only matter for a row that carries link.listed, so only those
    are run again with the lists off."""
    on = {u: chk.link(u) for u in urls}
    listed = [u for u, r in on.items() if any(i == "link.listed" for i in r[2])]
    with blocklists_off(chk):
        off = {u: chk.link(u) for u in listed}
    assert not any("link.listed" in r[2] for r in off.values())
    head = chk.head(urls)
    return {u: (on[u][1], off.get(u, on[u])[1], u in off, head[u][1] >= 1) for u in urls}


_CHK = None


def _start():
    global _CHK
    E.install_guard()
    _CHK = E.Checker()


def _chunk(urls):
    """link_results in a worker, plus what its guard blocked."""
    _CHK.cache = {}
    return link_results(_CHK, urls), dict(E.ATTEMPTS)


def link_results_all(pool, urls, size=1500):
    out = {}
    urls = list(dict.fromkeys(urls))
    for r, attempts in pool.map(_chunk, [urls[i:i + size] for i in range(0, len(urls), size)]):
        assert attempts == {"network": 0, "private_data": 0}, attempts
        out.update(r)
    assert len(out) == len(urls)
    return out


# ------------------------------------------------------------------ option C: name and path rules (strings; the app has none of these)
# Brands that phishing pages copy, from general knowledge. Left out on purpose because they are ordinary words or names that honest developers use: chase, wise, phantom,
# exodus, gemini, spectrum, booking, fidelity, visa, target, steam, signal, meta, prime.
WIDE = ("microsoft office365 outlook onedrive sharepoint icloud gmail hotmail yahoo linkedin youtube twitter tiktok snapchat telegram discord roblox spotify disneyplus airbnb "
        "metamask trezor ledger coinbase binance kraken uniswap opensea trustwallet kucoin bybit bitget walletconnect walmart costco ebay shopee lazada aliexpress alibaba "
        "mercadolibre mercadopago dhl fedex usps royalmail wellsfargo bankofamerica citibank capitalone hsbc barclays santander bbva americanexpress schwab revolut nubank "
        "bradesco xfinity comcast verizon tmobile att adobe docusign dropbox wetransfer godaddy zoom").split()
WHOLE_ONLY = {"att", "zoom", "ledger", "kraken", "discord"}      # short, or also an ordinary word: whole token only, digits at its ends ignored (zoom06)
CREDENTIAL = ("login", "signin", "logon", "verify", "verification", "password", "passwd", "kyc", "otp", "wallet", "webmail", "banking")


@lru_cache(maxsize=1)
def repo_brands():
    """Brand names the repo already has beyond url_features.BRANDS: brands_india.json (22 Indian brands) and exact_brands.json (41 brands)."""
    base = ROOT / "src/shield/links"
    toks = {t for b in json.loads((base / "brands_india.json").read_text())["brands"] for t in b["tokens"]}
    return tuple(sorted(toks | {l for b in json.loads((base / "exact_brands.json").read_text())["brands"] for l in b["labels"]}))


@lru_cache(maxsize=1)
def dictionary():
    """Ordinary English words of 4+ letters (macOS word list), to tell a misspelled brand from a real word (finance is one letter from binance)."""
    p = Path("/usr/share/dict/words")
    return frozenset(w for w in p.read_text().lower().split() if len(w) >= 4) if p.exists() else frozenset()


def is_word(t):
    d = dictionary()
    return t in d or (t.endswith("s") and t[:-1] in d) or (t.endswith("es") and t[:-2] in d) or (t.endswith("ing") and (t[:-3] in d or t[:-3] + "e" in d)) or (t.endswith("ed") and t[:-2] in d)


def names_brand(s, brands):
    """The first brand written as such in s, or None: 5+ letters anywhere inside a token, shorter ones a whole token or its start or end (the app's rule R4);
    WHOLE_ONLY brands only as a whole token. A token that is an ordinary word never counts (pineapple)."""
    return next((b for t in tokens(s) if (b := _named(t, brands))), None)


@lru_cache(maxsize=None)
def _named(t, brands):
    from shield.links.lookalike import _token_hit
    for b in brands:
        if b not in t:
            continue
        if (t.strip("0123456789") == b) if b in WHOLE_ONLY else (t == b or (_token_hit(t, b) == "name" and not is_word(t))):
            return b
    return None


def misspells_brand(s, brands):
    """The first brand s misspells, or None: the app's near-miss rule (digit swaps undone, distance 1 for up to 7 letters, 2 above) for brands of 6+ letters, never
    for a token that is an ordinary word."""
    return next((b for t in tokens(s) for b in near_brands(t) if b in brands), None)


@lru_cache(maxsize=1)
def all_brands():
    return tuple(dict.fromkeys(tuple(BRANDS) + repo_brands() + tuple(WIDE)))


NEAR = {}        # token -> every brand it misspells; the slow comparison is made once per token


def near_brands(t):
    if t not in NEAR:
        from shield.links.lookalike import _fold, _near
        folded = _fold(t)       # the length test only skips pairs that _near would refuse anyway
        NEAR[t] = () if len(t) < 5 or is_word(t) or is_word(t.strip("0123456789")) else tuple(
            b for b in all_brands() if len(b) >= 6 and b not in WHOLE_ONLY and b not in t and (b in folded or abs(len(folded) - len(b)) <= 2) and _near(t, b))
    return NEAR[t]


def _near_chunk(ts):
    return {t: near_brands(t) for t in ts}


def rule_c1(url):
    return bool(names_brand(owner_part(url), repo_brands()))


def rule_c2(url):
    return rule_c1(url) or bool(misspells_brand(owner_part(url), tuple(dict.fromkeys(repo_brands() + tuple(BRANDS)))))


def rule_c3(url):
    rest = rest_of(url)
    return bool(names_brand(rest, tuple(dict.fromkeys(tuple(BRANDS) + repo_brands()))) or set(tokens(rest)) & set(SUSPICIOUS))


def rule_c3b(url):
    return bool(set(tokens(rest_of(url))) & set(CREDENTIAL))


def rule_c4(url):
    return rule_c1(url) or bool(names_brand(owner_part(url), tuple(WIDE)))


def rule_c5(url):
    return rule_c4(url) or rule_c2(url) or bool(misspells_brand(owner_part(url), tuple(WIDE)))


def rule_random(url):
    return shape(url) == RANDOM


def rule_auto(url):
    return shape(url) in (RANDOM, CODE)


# Name templates that repeat in the 5 October feed (one campaign makes many names). Written after the December names were read, but only templates visible in October
# are here, so December shows how long such a template lives. The invented three-word names (bolgari-tumvelo-rasbani) are in December only and are left out.
TEMPLATES = re.compile(r"^(?:sp\d+ct\d*|meta)-[a-z]+-biz-[a-z]+-[a-z]+$|-mpt-[a-z]+-[a-z0-9]{8}$|-\d{2}-\d{2}-20\d{2}-[a-z]{2}$|^[a-z0-9]{10}-h0\d[a-z]$")


def rule_template(url):
    return bool(TEMPLATES.search(owner_part(url)))


RULES = {"C1 Indian brands already in the repo": rule_c1, "C2 = C1 + misspellings": rule_c2, "C3 path: brand or scam word": rule_c3, "C3b path: sign-in word only": rule_c3b,
         "C4 = C1 + wide brand list": rule_c4, "C5 = C4 + misspellings": rule_c5, "X4 October campaign templates": rule_template, "C5 + X4": lambda u: rule_c5(u) or rule_template(u),
         "X1 random-letter names": rule_random, "X2 random or automatic names": rule_auto}


def stricter_today(url):
    """Today's name rule without its known mistakes: a brand inside an ordinary word (pineapple) does not count. True = still raised."""
    from shield.links.platforms import brand_hits, keyword_hits
    sub = owner_part(url)
    words = [t for t in tokens(sub) if not is_word(t) or t in BRANDS]
    return bool(brand_hits(" ".join(words)) or keyword_hits(sub))


# ------------------------------------------------------------------ the shape of a name
BRAND, RANDOM, CODE, WORDS, OTHER = "brand or misspelled brand", "random letters", "ordinary words plus a code", "ordinary words only", "anything else (invented words, people, projects)"
SHAPES = (BRAND, RANDOM, CODE, WORDS, OTHER)


def _looks_random(t):
    """A token no one would say: 7+ characters with letters and digits mixed at 3+ places, or 5+ consonants in a row, or almost no vowels."""
    if len(t) < 7 or is_word(t):
        return False
    letters = re.sub(r"\d", "", t)
    changes = sum(a.isdigit() != b.isdigit() for a, b in zip(t, t[1:]))
    vowels = sum(c in "aeiouy" for c in letters)
    return changes >= 3 or bool(re.search(r"[bcdfghjklmnpqrstvwxz]{5}", letters)) or (len(letters) >= 7 and vowels / len(letters) < 0.2)


def _is_code(t):
    """A generated tag: 4 to 9 characters mixing letters and digits, or 5+ hex characters with a digit, or 3+ digits."""
    return bool(re.fullmatch(r"\d{3,}", t) or (4 <= len(t) <= 9 and re.search(r"\d", t) and re.search(r"[a-z]", t) and not is_word(t.strip("0123456789"))))


@lru_cache(maxsize=None)
def shape(url):
    """One of SHAPES for the owner's part of the host, by rule. Order matters: a brand first, then random letters, then words with a code."""
    sub = owner_part(url)
    brands = all_brands()
    if names_brand(sub, brands) or misspells_brand(sub, brands):
        return BRAND
    ts = tokens(sub)
    if any(_looks_random(t) for t in ts) or sum(_is_code(t) for t in ts) >= 2:
        return RANDOM
    words = [t for t in ts if is_word(t) or is_word(t.strip("0123456789"))]
    if words and (any(_is_code(t) for t in ts) or any(t[-1].isdigit() and len(t) > 3 for t in ts)):
        return CODE
    if ts and len(words) == len(ts):
        return WORDS
    return OTHER


# ------------------------------------------------------------------ counting
def cell(k, n):
    """'12 of 40 (30.0%, 18.1 to 45.4)'."""
    if not n:
        return "0 of 0"
    lo, hi = E.wilson(k, n)
    return f"{k:,} of {n:,} ({100 * k / n:.1f}%, {100 * lo:.1f} to {100 * hi:.1f})"


def one_per_host(urls):
    """The first address of every bare host (scam pages are often listed several times: with www., with a path)."""
    out = {}
    for u in urls:
        out.setdefault(place(u)[2], u)
    return list(out.values())


def by_host(urls, pred):
    """{bare host: True if pred holds for any of its addresses}."""
    out = defaultdict(bool)
    for u in urls:
        out[place(u)[2]] |= bool(pred(u))
    return out


def baseline_rows(source, urls, res):
    """One row per group: n, URL head flags, and the Link check's four answers with the lists on and off."""
    groups = defaultdict(list)
    for u in urls:
        groups["platform front page" if is_front_page(u) else place(u)[0]].append(u)
    out = []
    for g in (FREE, UC, SHORT, "platform front page", NEITHER):
        us = groups.get(g, [])
        if us:
            out.append({"source": source, "group": g, "rows": len(us), "hosts": len({place(u)[2] for u in us}), "head": sum(res[u][3] for u in us), "head_open": sum(res[u][3] and res[u][1] == "cant_judge" for u in us),
                        "listed": sum(res[u][2] for u in us), "on": Counter(res[u][0] for u in us), "off": Counter(res[u][1] for u in us)})
    assert sum(r["rows"] for r in out) == len(urls)
    return out


def user_pages(urls):
    return [u for u in urls if place(u)[0] == FREE and not is_front_page(u)]


def private_suffix(url):
    """The entry of the Public Suffix List's private section the host is under (a platform that hands out names), or None. Bundled snapshot, no network."""
    import tldextract
    global _PSL
    if "_PSL" not in globals():
        _PSL = tldextract.TLDExtract(suffix_list_urls=(), include_psl_private_domains=True)
    e = _PSL(parse_url(url)[0].rstrip("."))
    return e.suffix if e.is_private and e.domain else None


NAMED = ("wasmer.app", "myddns.me", "cloud-ip.cc", "on-forge.com")          # named by stage 1 of D64


def unknown_platforms(sources, res):
    """{suffix: {source: [hosts, rows, rows flagged with lists off]}} for rows on none of the platforms.py lists."""
    out = defaultdict(lambda: defaultdict(lambda: [set(), 0, 0]))
    for s, urls in sources.items():
        for u in urls:
            if place(u)[0] != NEITHER:
                continue
            reg = parse_url(u)[1]
            suf = private_suffix(u) or (reg if reg in NAMED else None)
            if suf:
                c = out[suf][s]
                c[0].add(place(u)[2])
                c[1] += 1
                c[2] += res[u][1] in E.FLAGGED if u in res else 0
    return {k: {s: [len(c[0]), c[1], c[2]] for s, c in v.items()} for k, v in out.items()}


# ------------------------------------------------------------------ option D: messages (validation only)
_CLAIM = re.compile(r"\b(?:bank|rbi|sbi|hdfc|icici|axis|kotak|pnb|uidai|aadhaar|income tax|epfo|police|court|government|govt|customs|courier|parcel|india post|dhl|fedex|blue ?dart|delhivery|"
                    r"amazon|flipkart|paytm|phonepe|google|microsoft|apple|paypal|netflix|whatsapp|facebook|instagram|jio|airtel)\b", re.I)


def message_counts():
    """Validation messages with a link, with a free-hosted link, and with a free-hosted link plus a claimed sender. {label: counts}."""
    import pandas as pd
    from textprep import extract_urls
    df = pd.read_csv(MESSAGES, usecols=["text", "label", "split"], low_memory=False)
    df = drop_test(df)
    df = df[df["split"] == "val"]
    out = {}
    for label, x in df.groupby("label"):
        c = Counter(messages=len(x))
        for t in x["text"].astype(str):
            us = extract_urls(t, 10)
            free = [u for u in us if place(u)[0] == FREE]
            c["with a link"] += bool(us)
            c["with a free-hosted link"] += bool(free)
            c["free-hosted link and a claimed sender"] += bool(free and _CLAIM.search(t))
        out["scam" if int(label) else "good"] = dict(c)
    return out


# ------------------------------------------------------------------ the run
def run(play_path, work, reuse=False):
    saved = work / "link_results.json"
    pool = ProcessPoolExecutor(4, mp_context=get_context("spawn"), initializer=None if reuse else _start)      # started before this process installs its own guard
    list(pool.map(len, [[]] * 4))
    E.install_guard()
    chk = E.Checker()
    bad, good, acct, devs = load(play_path)
    R = {"acct": acct, "sha": {str(p.relative_to(ROOT)): E.sha256(p) for p in (URLS, OCT, DEC, BAD22, GOOD22, PHIUSIIL, MESSAGES)}, "lists": chk.list_status,
         "list_sha": chk.list_sha, "model_sha": E.sha256(ROOT / "models/url_head.joblib"), "words": len(dictionary())}
    if play_path:
        R["sha"]["Google-Playstore.csv (outside the repo)"] = E.sha256(Path(play_path))
    # PhiUSIIL and Play are supplementary and large: only their free-hosted user pages go through the Link check
    res = {u: tuple(v) for u, v in json.loads(saved.read_text()).items()} if reuse else {}
    R["baseline"] = []
    for side, srcs in (("bad", bad), ("good", good)):
        for s, urls in srcs.items():
            us = user_pages(urls) if s in (B_PHI, G_PLAY) else urls
            r = {u: res[u] for u in us} if reuse else link_results_all(pool, us)
            res.update(r)
            R["baseline"] += [dict(x, side=side) for x in baseline_rows(s, us, r)]
            print(f"{s}: {len(us):,} addresses, {time.monotonic() - T0:.0f} s", flush=True)
    if not reuse:
        saved.write_text(json.dumps(res))
    ts = sorted({t for v in {**bad, **good}.values() for u in user_pages(v) for t in tokens(owner_part(u))})
    for got in pool.map(_near_chunk, [ts[i::40] for i in range(40)]):
        NEAR.update(got)
    pool.shutdown()
    print(f"names compared with the brand lists: {len(ts):,} words, {time.monotonic() - T0:.0f} s", flush=True)
    R["unknown"] = unknown_platforms({s: v for s, v in {**bad, **good}.items() if s not in (B_PHI, G_PLAY)}, res)
    R["path"] = {s: sum(map(has_path, user_pages(v))) for s, v in bad.items()}
    # everything below: free-hosted user pages, one per host, lists off
    pages = {s: user_pages(v) for s, v in {**bad, **good}.items()}
    today = {s: by_host(v, lambda u: res[u][1] in E.FLAGGED) for s, v in pages.items()}
    plat = {place(u)[2]: place(u)[1] for v in pages.values() for u in v}
    R["today"] = {s: [sum(t.values()), len(t)] for s, t in today.items()}
    count = lambda hs: Counter(plat[h] for h in hs)
    everyone = {s: count(t) for s, t in today.items()}
    not_raised = {s: [h for h in t if not t[h]] for s, t in today.items()}
    open_by = {s: count(v) for s, v in not_raised.items()}
    R["today_platform"] = {s: {p: [n - open_by[s][p], n] for p, n in everyone[s].items()} for s in today}
    R["rules"] = {}
    rules = dict(RULES, **{"X3 the URL model, switched on": lambda u: res[u][3]})
    for name, fn in rules.items():
        R["rules"][name] = {}
        t0 = time.monotonic()
        for s, v in pages.items():
            hit = by_host(v, fn)
            new = {h for h in hit if hit[h] and not today[s][h]}
            by = count(new)
            R["rules"][name][s] = {"new": len(new), "open": len(not_raised[s]), "all": len(today[s]),
                                   "platform": {p: [by[p], open_by[s][p], n] for p, n in everyone[s].items()},
                                   "owners": len({devs.get(h, h) for h in new})}
        print(f"rule {name}: {time.monotonic() - t0:.0f} s", flush=True)
    strict = {s: by_host(v, stricter_today) for s, v in pages.items()}
    R["strict"] = {s: [sum(today[s][h] and not strict[s][h] for h in today[s]), sum(today[s].values()), len(today[s])] for s in pages}
    R["shape"], R["shape_platform"] = {}, {}
    for s, v in pages.items():
        c = Counter((today[s][place(u)[2]], place(u)[1], shape(u)) for u in one_per_host(v))
        R["shape"][s] = {k: {sh: sum(n for (t, _, x), n in c.items() if t == k and x == sh) for sh in SHAPES} for k in (False, True)}
        R["shape_platform"][s] = {p: {sh: c[(False, p, sh)] for sh in SHAPES} for p in everyone[s]}
    # option B: what a list adds. No local copy of another phishing list has any row, so only the lists on disk can speak.
    hosts = {s: set(today[s]) for s in pages}
    R["overlap"] = {"December free-hosted names": len(hosts[B_DEC]), "also in the 5 October feed": len(hosts[B_DEC] & hosts[B_OCT]), "also in the 22 October sample": len(hosts[B_DEC] & hosts[B_22])}
    uh = chk.lists.hosts["urlhaus"]
    R["urlhaus"] = {s: [sum(h in uh or "www." + h in uh for h in hosts[s]), len(hosts[s])] for s in pages}
    R["messages"] = message_counts()
    R["clones"] = {s: [sum("clone" in h for h in t if t[h]), sum(t.values()), sum("clone" in u.lower() for u in one_per_host(pages[s])), len(t)] for s, t in today.items()}
    assert E.ATTEMPTS == {"network": 0, "private_data": 0}, E.ATTEMPTS
    R["blocked"] = dict(E.ATTEMPTS)
    return R


# ------------------------------------------------------------------ tables
def tables(R):
    L = ["## Row accounting", "", E.md_table(["File", "Step", "Rows"], [[a, b, f"{c:,}"] for a, b, c in R["acct"]]), "", "## Baseline, rows", ""]
    fl = lambda c: c.get("likely_scam", 0) + c.get("suspicious", 0)
    order = ("likely_scam", "suspicious", "no_warning_signs", "cant_judge")
    odd = lambda c: sum(v for k, v in c.items() if k not in order)
    L.append(E.md_table(["Source", "Group", "Rows (names)", "URL model flags", "of those, Can't judge (lists OFF)", "On OpenPhish or URLhaus", "Lists ON: flagged", "Lists OFF: flagged", "Lists OFF: Likely / Suspicious / No signs / Can't judge / not read"],
                        [[b["source"], b["group"], f"{b['rows']:,} ({b['hosts']:,})", f"{b['head']:,}", f"{b['head_open']:,}", f"{b['listed']:,}", cell(fl(b["on"]), b["rows"]), cell(fl(b["off"]), b["rows"]),
                          " / ".join(f"{b['off'].get(k, 0):,}" for k in order) + f" / {odd(b['off'])}"] for b in R["baseline"]]))
    L += ["", "## Today's name rule per platform (names, lists off)", ""]
    L += [E.md_table(["Source", "Platform", "Flagged today"], [[s, p, cell(*v)] for s, d in R["today_platform"].items() for p, v in sorted(d.items(), key=lambda x: -x[1][1])[:16]])]
    L += ["", "## Rules (names, lists off)", ""]
    srcs = list(R["today"])
    L.append(E.md_table(["Rule"] + [s for s in srcs if s != G_22], [[n] + [cell(r[s]["new"], r[s]["all"] if s in (G_EALV, G_PLAY) else r[s]["open"]) for s in srcs if s != G_22] for n, r in R["rules"].items()]))
    L += ["", "Bad sources: newly caught, out of the names that get Can't judge today. Good sources: newly flagged, out of all good names.", ""]
    for n, r in R["rules"].items():
        rows = []
        for s in srcs:
            for p, (k, o, a) in sorted(r[s]["platform"].items(), key=lambda x: -x[1][2]):
                if k or (a >= 40):
                    rows.append([s, p, cell(k, a if s in (G_EALV, G_PLAY) else o)])
        L += [f"### {n}", "", E.md_table(["Source", "Platform", "New"], rows), ""]
    L += ["## Shapes of names (names; not flagged today / flagged today)", "", E.md_table(["Source"] + list(SHAPES), [[s] + [f"{d[False].get(k, 0):,} / {d[True].get(k, 0):,}" for k in SHAPES] for s, d in R["shape"].items()])]
    for k in ("clones", "unknown", "strict", "overlap", "urlhaus", "messages", "path", "today", "sha", "lists", "list_sha", "model_sha", "blocked"):
        L += ["", f"## {k}", "", "```", json.dumps(R[k], indent=0)[:9000], "```"]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--play", default=None, help="Google-Playstore.csv (public Kaggle file, June 2021); leave out to run without that supplementary good set")
    ap.add_argument("--reuse", action="store_true", help="read the Link check answers of the last run from DIR instead of asking again (only when no input or list changed)")
    a = ap.parse_args(argv)
    R = run(a.play, a.work, a.reuse)
    (a.work / "free_hosting.json").write_text(json.dumps(R, default=str))
    (a.work / "tables.md").write_text(tables(R))
    print(f"written: {a.work}/free_hosting.json, tables.md; blocked attempts {R['blocked']}")


if __name__ == "__main__":
    sys.exit(main())
