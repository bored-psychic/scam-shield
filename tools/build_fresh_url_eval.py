"""Collector for the fresh URL evaluation files of decision D8, round 3 (branch codex/url-collector).

Builds, in data/fresh/url_eval_v3/, the files tools/check_fresh_url_eval.py needs, then seals them. Run in this order:

    python tools/build_fresh_url_eval.py bare           # A: benign_bare.csv     (Tranco list, local file only)
    python tools/build_fresh_url_eval.py phishing       # B: phishing.csv        (Phishing.Database text file, local only)
    python tools/build_fresh_url_eval.py path           # C: benign_path.csv     (Common Crawl index, the ONLY network step)
    python tools/build_fresh_url_eval.py supplementary  # B2: supplementary_phishing_2022_23.csv (PhiUSIIL label 0, not a gate)
    python tools/build_fresh_url_eval.py seal           # D: SEALED.json with SHA-256 of every file
    python tools/check_fresh_url_eval.py

Every file has the columns url, collected_on, source, registered_domain (the supplementary file has collection_window instead
of collected_on, so the checker's date column never carries a 2022-23 range). Registered domains come from
check_fresh_url_eval.parse, the same function the checker uses, so both tools agree on what "the same domain" means.

Network: step C only, and only GET requests to https://index.commoncrawl.org (collinfo.json and the CDX index API) with a
domain string in the query. No redirects are followed, no sampled site and no phishing host is ever contacted, no URL from the
data is opened (every URL is handled as text). Raw responses are cached under data/fresh/raw/cdx_cache/, so a rerun costs no
requests. It stops with a clear message on HTTP 429 or 503. Nothing here computes a model score and nothing reads data/real/.
"""
import argparse
import hashlib
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from urllib.parse import unquote, urlencode, urlsplit

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_fresh_url_eval as chk  # noqa: E402  (parse = the registered-domain function shared with the checker)

CC_HOST = "index.commoncrawl.org"
COLLINFO_URL = f"https://{CC_HOST}/collinfo.json"
USER_AGENT = "scam-shield-url-eval/1.0 (student research project; one Common Crawl CDX index query per second, domain strings only)"
K1_SHA256 = "53c97b658cdd7a9c16a513ddd5dad38725f390bd9f27f65a07dd6c8be18889c0"  # frozen candidate K1, reports/url_full_gates_v3.md
DEFAULT_SEED = 20261118
OUT = {"bare": "benign_bare.csv", "phishing": "phishing.csv", "path": "benign_path.csv"}
SUPPLEMENTARY = chk.SUPPLEMENTARY
SUPP_WINDOW = "2022-03-01..2023-05-31"
COLUMNS = ["url", "collected_on", "source", "registered_domain"]
SUPP_COLUMNS = ["url", "source", "registered_domain", "collection_window"]

# Written before any result was looked at. A candidate whose registered domain equals an entry or ends with ".entry" is skipped,
# because anyone can publish pages there, so "genuine" would not hold.
USER_CONTENT_BLOCKLIST = (
    "github.io", "githubusercontent.com", "gitlab.io", "bitbucket.io", "sites.google.com", "googleusercontent.com",
    "googleapis.com", "blogspot.com", "wordpress.com", "medium.com", "herokuapp.com", "netlify.app", "vercel.app",
    "now.sh", "web.app", "firebaseapp.com", "pages.dev", "workers.dev", "r2.dev", "weebly.com", "wixsite.com",
    "wixstudio.com", "wixstudio.io", "squarespace.com", "notion.site", "carrd.co", "my.canva.site", "canva.site",
    "gitbook.io", "ghost.io", "substack.com", "tumblr.com", "appspot.com", "azurewebsites.net", "windows.net",
    "cloudfront.net", "amazonaws.com", "s3.amazonaws.com", "myshopify.com", "webflow.io", "onrender.com", "fly.dev",
    "railway.app", "replit.app", "repl.co", "glitch.me", "surge.sh", "ngrok.io", "ngrok-free.app", "pythonanywhere.com",
    "000webhostapp.com", "typepad.com", "livejournal.com", "hatenablog.com", "jimdofree.com", "jimdosite.com",
    "godaddysites.com", "business.site", "mystrikingly.com", "strikingly.com", "site123.me", "framer.website",
    "bubbleapps.io", "duckdns.org", "no-ip.org", "ddns.net", "hopto.org", "zapto.org",
)
BLOCK_LABELS = ("blogspot", "wixsite", "wixstudio")   # these appear under many country suffixes (blogspot.in, blogspot.co.uk ...)


class StopCollection(Exception):
    """a rate-limit or overload answer (429 / 503), or too many failures in a row: stop and say so"""


class FetchFailed(Exception):
    """one request failed after its retries"""


# ----------------------------------------------------------------------------------------------- shared helpers
def is_blocked(domain):
    d = domain.lower()
    if any(d == e or d.endswith("." + e) for e in USER_CONTENT_BLOCKLIST):
        return True
    return any(label in BLOCK_LABELS for label in d.split("."))


# Privacy rule: drop a URL only if it carries personal data. Plain words (auth, token, session ...), host names, path
# segments and long hex / base64 path IDs never trigger a drop: those are ordinary links, and the URL model must be tested on them.
_EMAIL = re.compile(r"\w(?:@|%40)\w", re.IGNORECASE)
_PII_PARAMS = frozenset((
    "email", "e-mail", "mail", "phone", "mobile", "msisdn", "otp", "password", "passwd", "pwd", "token", "access_token", "id_token",
    "refresh_token", "session", "sessionid", "sid", "auth", "authorization", "api_key", "apikey", "key", "secret"))
_DIGITS10 = re.compile(r"\d{10,}")


def pii_reason(url):
    """why a URL must not be stored (rule 5 for this collector), or None. Reasons: 'email', 'query-param', 'query-digits'.
    (a) an e-mail address (@ or %40 between word characters) anywhere in the URL; (b) a query-string or fragment parameter whose NAME
    is in _PII_PARAMS (exact name, case-insensitive, percent-decoded); (c) a query-string or fragment value that contains a run of
    10 or more digits (a phone number or similar). The first reason found is returned."""
    if _EMAIL.search(url):
        return "email"
    cut = [i for i in (url.find("?"), url.find("#")) if i >= 0]
    if not cut:
        return None
    tail = url[min(cut):]
    digits = False
    for part in re.split(r"[?#&;]", tail):
        if not part:
            continue
        name, _, value = part.partition("=")
        if unquote(name).strip().lower() in _PII_PARAMS:
            return "query-param"
        if _DIGITS10.search(unquote(value)):
            digits = True
    return "query-digits" if digits else None


def known_domains(urls_csv):
    latest, known = chk.latest_pull(urls_csv)
    return latest, {str(d).lower() for d in known}


def domains_in_files(directory, names):
    """registered domains of the output files that already exist (cross-file disjointness: the checker fails on any shared domain)"""
    out = set()
    for n in names:
        p = os.path.join(directory, n)
        if os.path.isfile(p):
            for u in pd.read_csv(p, dtype=str, keep_default_na=False).get("url", []):
                r = chk.parse(u)
                if r:
                    out.add(r[1])
    return out


def write_rows(path, rows, columns):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    pd.DataFrame(rows, columns=columns).to_csv(path, index=False)


def read_tranco(path):
    df = pd.read_csv(path, header=None, names=["rank", "domain"], usecols=[0, 1], dtype=str, keep_default_na=False)
    if len(df) and df.iloc[0]["rank"].strip().lower() == "rank":
        df = df.iloc[1:]
    df = df.assign(rank=pd.to_numeric(df["rank"], errors="coerce")).dropna(subset=["rank"])
    return [(int(r), d.strip().lower()) for r, d in zip(df["rank"], df["domain"])]


def tranco_candidates(path, lo, hi, excluded):
    """Tranco domains with lo <= rank <= hi that are their own registered domain and not excluded. Returns (list, drop counters)"""
    drops = {"outside rank range": 0, "not a registered domain": 0, "in urls.csv or another output file": 0}
    out = []
    for rank, dom in read_tranco(path):
        if not lo <= rank <= hi:
            drops["outside rank range"] += 1
            continue
        p = chk.parse("https://" + dom)
        if p is None or p[1] != dom or p[0] != dom:
            drops["not a registered domain"] += 1
            continue
        if dom in excluded:
            drops["in urls.csv or another output file"] += 1
            continue
        out.append(dom)
    return out, drops


def need_later_than_pull(label, day, latest):
    d = pd.Timestamp(day).normalize()
    if d <= latest:
        raise SystemExit(f"{label}: collected_on {d.date()} is not later than the latest pull in urls.csv ({latest.date()}); the checker would fail. Nothing written.")


def capped_sample(rows_by_domain, per_domain, seed, max_rows):
    """at most per_domain rows per registered domain (a seeded draw, not file order), then at most max_rows rows overall (seeded)"""
    rng = random.Random(seed)
    kept = []
    for dom in sorted(rows_by_domain):
        rows = list(rows_by_domain[dom])
        rng.shuffle(rows)
        kept.extend(rows[:per_domain])
    if max_rows and len(kept) > max_rows:
        kept = rng.sample(kept, max_rows)
    return kept


# ----------------------------------------------------------------------------------------------- A: bare
def build_bare(tranco_csv, urls_csv, out_dir, list_date, lo=5000, hi=100000, n=2000, seed=DEFAULT_SEED):
    latest, known = known_domains(urls_csv)
    need_later_than_pull("bare", list_date, latest)
    excluded = known | domains_in_files(out_dir, [OUT["phishing"], OUT["path"]])
    cand, drops = tranco_candidates(tranco_csv, lo, hi, excluded)
    random.Random(seed).shuffle(cand)
    chosen = cand[:n]
    source = f"tranco:{os.path.splitext(os.path.basename(tranco_csv))[0]} ranks {lo}-{hi}"
    rows = [(f"https://{d}", list_date, source, d) for d in chosen]   # the same URL form urls.csv uses for tranco rows
    write_rows(os.path.join(out_dir, OUT["bare"]), rows, COLUMNS)
    return {"written": len(rows), "candidates": len(cand), "drops": drops}


# ----------------------------------------------------------------------------------------------- B: phishing
_HTTP = re.compile(r"https?://", re.I)


def read_url_lines(path):
    seen, out = set(), []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            u = line.strip()
            if _HTTP.match(u) and u not in seen:
                seen.add(u)
                out.append(u)
    return out


def split_usable(urls, excluded):
    """text-only filtering of URL strings: parse, PII rule, domain exclusion. Returns ({reg: [url]}, drop counters)"""
    drops = {"unparseable": 0, "pii": 0, "domain in urls.csv or another file": 0}
    pii_by = {}
    by_dom = {}
    for u in urls:
        p = chk.parse(u)
        if p is None:
            drops["unparseable"] += 1
            continue
        why = pii_reason(u)
        if why:
            drops["pii"] += 1
            pii_by[why] = pii_by.get(why, 0) + 1
            continue
        if p[1] in excluded:
            drops["domain in urls.csv or another file"] += 1
            continue
        by_dom.setdefault(p[1], []).append(u)
    drops["pii by reason"] = pii_by
    return by_dom, drops


def build_phishing(links_file, urls_csv, out_dir, collected_on=None, per_domain=3, max_rows=3000, seed=DEFAULT_SEED):
    latest, known = known_domains(urls_csv)
    if collected_on is None:
        collected_on = datetime.fromtimestamp(os.path.getmtime(links_file)).date().isoformat()
        print(f"collected_on = {collected_on}  (modification date of {links_file}; confirm it is the day you downloaded it, or pass --collected-on)")
    need_later_than_pull("phishing", collected_on, latest)
    excluded = known | domains_in_files(out_dir, [OUT["bare"], OUT["path"]])
    urls = read_url_lines(links_file)
    by_dom, drops = split_usable(urls, excluded)
    kept = capped_sample({d: [(u, d) for u in us] for d, us in by_dom.items()}, per_domain, seed, max_rows)
    source = f"phishing.database:{os.path.basename(links_file)}"
    rows = [(u, collected_on, source, d) for u, d in kept]
    write_rows(os.path.join(out_dir, OUT["phishing"]), rows, COLUMNS)
    return {"written": len(rows), "http_lines": len(urls), "domains_available": len(by_dom), "collected_on": collected_on, "drops": drops}


# ----------------------------------------------------------------------------------------------- B2: supplementary
def build_supplementary(phiusiil_csv, urls_csv, out_dir, per_domain=3, max_rows=3000, seed=DEFAULT_SEED):
    """PhiUSIIL label 0 (phishing) only; supplementary, never a gate, and the date goes in collection_window, not collected_on"""
    _, known = known_domains(urls_csv)
    excluded = known | domains_in_files(out_dir, list(OUT.values()))
    df = pd.read_csv(phiusiil_csv, usecols=["URL", "label"], dtype=str, keep_default_na=False)
    urls = list(dict.fromkeys(u.strip() for u, lab in zip(df["URL"], df["label"]) if lab.strip() == "0" and _HTTP.match(u.strip())))
    by_dom, drops = split_usable(urls, excluded)
    kept = capped_sample({d: [(u, d) for u in us] for d, us in by_dom.items()}, per_domain, seed, max_rows)
    source = f"PhiUSIIL_Phishing_URL_Dataset label=0 (collected {SUPP_WINDOW})"
    rows = [(u, source, d, SUPP_WINDOW) for u, d in kept]
    write_rows(os.path.join(out_dir, SUPPLEMENTARY), rows, SUPP_COLUMNS)
    return {"written": len(rows), "label0_http": len(urls), "domains_available": len(by_dom), "drops": drops}


# ----------------------------------------------------------------------------------------------- C: Common Crawl
def check_allowed(url):
    """the only host this tool may contact is index.commoncrawl.org, over https, with no userinfo or port"""
    s = urlsplit(url)
    if s.scheme != "https" or s.netloc != CC_HOST:
        raise ValueError(f"refusing to contact {s.netloc or url!r}: only https://{CC_HOST} is allowed")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def real_open(url, headers, timeout=30):
    """(status, body text); never follows a redirect; refuses any host except index.commoncrawl.org before touching a socket"""
    check_allowed(url)
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout) as r:
            return r.status, r.read(4_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        try:
            body = e.read(4_000_000).decode("utf-8", "replace")
        except Exception:
            body = ""
        return e.code, body


class CdxClient:
    def __init__(self, cache_dir, opener=real_open, min_interval=1.0, sleep=time.sleep, clock=time.monotonic, max_retries=3, backoff=2.0, timeout=30):
        self.cache_dir, self.opener, self.min_interval = cache_dir, opener, min_interval
        self.sleep, self.clock, self.max_retries, self.backoff, self.timeout = sleep, clock, max_retries, backoff, timeout
        self.requests = self.cache_hits = 0
        self._last = None
        self.headers = {"User-Agent": USER_AGENT, "Accept": "application/json, text/plain"}

    def _pace(self):
        if self._last is not None:
            wait = self.min_interval - (self.clock() - self._last)
            if wait > 0:
                self.sleep(wait)
        self._last = self.clock()

    def fetch(self, url, cache_name=None):
        """(status, body). Status 200 and 404 (no captures) are cached; 429 / 503 raise StopCollection; other failures are retried with backoff"""
        check_allowed(url)
        cache_file = os.path.join(self.cache_dir, cache_name) if cache_name else None
        if cache_file and os.path.isfile(cache_file):
            with open(cache_file, "r", encoding="utf-8") as fh:
                c = json.load(fh)
            self.cache_hits += 1
            return c["status"], c["body"]
        err = "no answer"
        for attempt in range(self.max_retries + 1):
            self._pace()
            try:
                status, body = self.opener(url, self.headers, self.timeout)
            except OSError as e:
                status, body, err = None, "", f"{type(e).__name__}: {e}"
            self.requests += 1
            if status in (429, 503):
                raise StopCollection(f"HTTP {status} from {CC_HOST}: it is asking us to slow down or is overloaded. Stopped; everything fetched so far is cached, rerun later to continue.")
            if status in (200, 404):
                if cache_file:
                    os.makedirs(self.cache_dir, exist_ok=True)
                    with open(cache_file, "w", encoding="utf-8") as fh:
                        json.dump({"url": url, "status": status, "body": body}, fh)
                return status, body
            if status is not None:
                err = f"HTTP {status}"
            if attempt < self.max_retries:
                self.sleep(self.backoff * 2 ** attempt)
        raise FetchFailed(err)


def pick_crawl(client, crawl_id=None, date_field="from"):
    """(crawl id, cdx-api URL, crawl date YYYY-MM-DD, entry) from collinfo.json; newest crawl unless crawl_id is given"""
    status, body = client.fetch(COLLINFO_URL, "collinfo.json")
    if status != 200:
        raise SystemExit(f"collinfo.json answered HTTP {status}")
    entries = json.loads(body)
    if crawl_id:
        entries = [e for e in entries if e.get("id") == crawl_id]
        if not entries:
            raise SystemExit(f"crawl {crawl_id} is not in collinfo.json")
    e = max(entries, key=lambda x: (str(x.get("to") or x.get("from") or ""), str(x.get("id"))))
    cid = e.get("id", "")
    if not re.fullmatch(r"CC-MAIN-[0-9-]+", cid):
        raise SystemExit(f"unexpected crawl id {cid!r}")
    cdx = e.get("cdx-api", "")
    check_allowed(cdx)
    raw = e.get(date_field) or e.get("to") or e.get("from")
    if not raw or not re.match(r"\d{4}-\d{2}-\d{2}", str(raw)):
        raise SystemExit(f"collinfo entry {cid} has no usable '{date_field}' date; pass --collected-on YYYY-MM-DD")
    return cid, cdx, str(raw)[:10], e


def cdx_query(cdx_api, domain, match="prefix", limit=30):
    q = [("url", f"{domain}/*" if match == "prefix" else domain)]
    if match == "domain":
        q.append(("matchType", "domain"))
    q += [("output", "json"), ("filter", "status:200"), ("filter", "mime:text/html"), ("limit", str(limit)), ("fl", "url,timestamp")]
    return f"{cdx_api}?{urlencode(q)}"


def parse_cdx(body):
    """URLs from a CDX answer: one JSON object per line (or a JSON array); anything else is ignored"""
    out = []
    body = body.strip()
    if not body:
        return out
    items = []
    if body.startswith("["):
        try:
            items = json.loads(body)
        except ValueError:
            items = []
    else:
        for line in body.splitlines():
            try:
                items.append(json.loads(line))
            except ValueError:
                continue
    for it in items:
        if isinstance(it, dict) and isinstance(it.get("url"), str):
            out.append(it["url"].strip())
    return out


def eligible_urls(domain, urls, counters):
    """URLs of this exact registered domain with a real path, <= 200 chars, no PII pattern; deduplicated ignoring the scheme"""
    seen, out = set(), []
    for u in urls:
        if len(u) > 200:
            counters["too long"] = counters.get("too long", 0) + 1
            continue
        why = pii_reason(u)
        if why:
            counters["pii " + why] = counters.get("pii " + why, 0) + 1
            continue
        p = chk.parse(u)
        if p is None or p[1] != domain:
            counters["other domain or unparseable"] = counters.get("other domain or unparseable", 0) + 1
            continue
        if not urlsplit(u).path.strip("/"):
            counters["no path"] = counters.get("no path", 0) + 1
            continue
        key = u.split("://", 1)[-1]
        if key in seen:
            continue
        seen.add(key)
        out.append(u)
    return out


def build_path(client, tranco_csv, urls_csv, out_dir, lo=2000, hi=100000, seed=DEFAULT_SEED, min_rows=1600, min_domains=500,
               max_tried=3000, per_domain=3, crawl_id=None, match="prefix", date_field="from", collected_on=None, say=print):
    latest, known = known_domains(urls_csv)
    cid, cdx, crawl_date, entry = pick_crawl(client, crawl_id, date_field)
    day = collected_on or crawl_date
    say(f"crawl {cid}: from {entry.get('from')} to {entry.get('to')}; collected_on = {day} (collinfo '{date_field}' date)")
    need_later_than_pull("path", day, latest)
    excluded = known | domains_in_files(out_dir, [OUT["bare"], OUT["phishing"]])
    cand, drops = tranco_candidates(tranco_csv, lo, hi, excluded)
    blocked = [d for d in cand if is_blocked(d)]
    cand = [d for d in cand if not is_blocked(d)]
    drops["user-content blocklist"] = len(blocked)
    random.Random(seed).shuffle(cand)
    say(f"{len(cand)} candidate domains (Tranco ranks {lo}-{hi}); dropped: {drops}")
    counters, rows, tried, failed_in_row, failed, no_hits = {}, [], 0, 0, 0, 0
    domains_done = set()
    stopped = None
    try:
        for dom in cand:
            if len(rows) >= min_rows and len(domains_done) >= min_domains:
                break
            if tried >= max_tried:
                break
            tried += 1
            try:
                status, body = client.fetch(cdx_query(cdx, dom, match), f"{cid}__{match}__{dom}.json")
                failed_in_row = 0
            except FetchFailed as e:
                failed += 1
                failed_in_row += 1
                if failed_in_row >= 5:
                    raise StopCollection(f"5 domains in a row failed ({e}); stopped. Check the connection and rerun; the cache keeps what was fetched.")
                continue
            ok = eligible_urls(dom, parse_cdx(body) if status == 200 else [], counters)
            if not ok:
                no_hits += 1
                continue
            r = random.Random(f"{seed}:{dom}")
            r.shuffle(ok)
            rows.extend((u, day, f"commoncrawl:{cid}", dom) for u in ok[:per_domain])
            domains_done.add(dom)
            if tried % 25 == 0:
                say(f"  tried {tried} domains: {len(rows)} rows from {len(domains_done)} domains ({client.requests} requests, {client.cache_hits} cache hits)")
    except StopCollection as e:
        stopped = str(e)
    write_rows(os.path.join(out_dir, OUT["path"]), rows, COLUMNS)
    reached = len(rows) >= min_rows and len(domains_done) >= min_domains
    return {"written": len(rows), "domains": len(domains_done), "tried": tried, "no_usable_url": no_hits, "fetch_failed": failed,
            "requests": client.requests, "cache_hits": client.cache_hits, "crawl": cid, "collected_on": day,
            "url_drops": counters, "reached_target": reached, "stopped": stopped}


# ----------------------------------------------------------------------------------------------- D: seal
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def file_stats(path):
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    parsed = [chk.parse(u) for u in df["url"]]
    ok = [p for p in parsed if p]
    return {"rows": len(df), "registered_domains": len({p[1] for p in ok}), "path_share": (sum(p[2] for p in ok) / len(ok)) if ok else 0.0}


def seal(out_dir, today=None, reseal=False):
    target = os.path.join(out_dir, "SEALED.json")
    if os.path.exists(target) and not reseal:
        raise SystemExit(f"{target} already exists; the files are sealed. Pass --reseal only if you deliberately rebuilt them.")
    missing = [n for n in OUT.values() if not os.path.isfile(os.path.join(out_dir, n))]
    if missing:
        raise SystemExit(f"cannot seal: missing {missing} in {out_dir}")
    files = {}
    for n in OUT.values():
        p = os.path.join(out_dir, n)
        files[n] = {"sha256": sha256_file(p), **file_stats(p)}
    sp = os.path.join(out_dir, SUPPLEMENTARY)
    supp = None
    if os.path.isfile(sp):
        supp = {"file": SUPPLEMENTARY, "sha256": sha256_file(sp), **file_stats(sp), "gate": False, "report_label": "supplementary, not a gate",
                "collection_window": SUPP_WINDOW}
    meta = {"sealed_on": today or datetime.now(timezone.utc).date().isoformat(), "frozen_model": "K1", "frozen_model_sha256": K1_SHA256,
            "files": files, "supplementary": supp}
    with open(target, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2)
        fh.write("\n")
    return meta


# ----------------------------------------------------------------------------------------------- command line
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dir", default="data/fresh/url_eval_v3")
    ap.add_argument("--urls", default="data/final/urls.csv")
    ap.add_argument("--raw", default="data/fresh/raw")
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("bare", help="A: benign_bare.csv from the Tranco list")
    a.add_argument("--tranco", default=None, help="default <raw>/tranco_V38GN.csv")
    a.add_argument("--list-date", default="2026-11-17")
    a.add_argument("--min-rank", type=int, default=5000)
    a.add_argument("--max-rank", type=int, default=100000)
    a.add_argument("--n", type=int, default=2000)
    b = sub.add_parser("phishing", help="B: phishing.csv from the Phishing.Database active-links file")
    b.add_argument("--links", required=True, help="the downloaded text file, one URL per line")
    b.add_argument("--collected-on", default=None, help="default: the file's modification date")
    b.add_argument("--max-rows", type=int, default=3000, help="0 = no cap")
    c = sub.add_parser("path", help="C: benign_path.csv from the Common Crawl index (the only network step)")
    c.add_argument("--tranco", default=None)
    c.add_argument("--min-rank", type=int, default=2000)
    c.add_argument("--max-rank", type=int, default=100000)
    c.add_argument("--min-rows", type=int, default=1600)
    c.add_argument("--min-domains", type=int, default=500)
    c.add_argument("--max-tried", type=int, default=3000)
    c.add_argument("--crawl", default=None, help="a CC-MAIN-... id; default the newest in collinfo.json")
    c.add_argument("--date-field", choices=["from", "to"], default="from", help="which collinfo date becomes collected_on; 'from' is the conservative one")
    c.add_argument("--collected-on", default=None)
    c.add_argument("--match", choices=["prefix", "domain"], default="prefix", help="prefix: url=<domain>/* (exact host); domain: also subdomains such as www.")
    s = sub.add_parser("supplementary", help="B2: PhiUSIIL label 0 rows, supplementary and not a gate")
    s.add_argument("--phiusiil", default=None, help="default <raw>/PhiUSIIL_Phishing_URL_Dataset.csv")
    s.add_argument("--max-rows", type=int, default=3000)
    d = sub.add_parser("seal", help="D: write SEALED.json")
    d.add_argument("--reseal", action="store_true")
    args = ap.parse_args(argv)

    if args.cmd == "bare":
        r = build_bare(args.tranco or os.path.join(args.raw, "tranco_V38GN.csv"), args.urls, args.dir, args.list_date, args.min_rank, args.max_rank, args.n, args.seed)
        print(f"benign_bare.csv: {r['written']} rows written from {r['candidates']} candidate domains; dropped {r['drops']}")
        if r["written"] < 1500:
            print("WARNING: fewer than the 1500 rows the checker needs.")
    elif args.cmd == "phishing":
        r = build_phishing(args.links, args.urls, args.dir, args.collected_on, 3, args.max_rows, args.seed)
        print(f"phishing.csv: {r['written']} rows ({r['domains_available']} registered domains available, {r['http_lines']} http(s) lines); dropped {r['drops']}")
        print(f"collected_on written: {r['collected_on']}")
        if r["written"] < 800:
            print("WARNING: fewer than the 800 rows the checker needs.")
    elif args.cmd == "path":
        client = CdxClient(os.path.join(args.raw, "cdx_cache"))
        r = build_path(client, args.tranco or os.path.join(args.raw, "tranco_V38GN.csv"), args.urls, args.dir, args.min_rank, args.max_rank, args.seed,
                       args.min_rows, args.min_domains, args.max_tried, 3, args.crawl, args.match, args.date_field, args.collected_on)
        print(f"benign_path.csv: {r['written']} rows from {r['domains']} domains; {r['tried']} domains tried, {r['no_usable_url']} with no usable URL, "
              f"{r['fetch_failed']} failed; {r['requests']} requests, {r['cache_hits']} cache hits; URL drops {r['url_drops']}")
        if r["stopped"]:
            print("STOPPED:", r["stopped"])
            print("Partial file written; do not seal it.")
            return 2
        if not r["reached_target"]:
            print(f"TARGET NOT REACHED ({args.min_rows} rows from {args.min_domains} domains). What was found is written; no bare URLs were added to pad it.")
            return 3
    elif args.cmd == "supplementary":
        r = build_supplementary(args.phiusiil or os.path.join(args.raw, "PhiUSIIL_Phishing_URL_Dataset.csv"), args.urls, args.dir, 3, args.max_rows, args.seed)
        print(f"{SUPPLEMENTARY}: {r['written']} rows ({r['domains_available']} registered domains available from {r['label0_http']} label-0 http(s) URLs); dropped {r['drops']}")
    elif args.cmd == "seal":
        meta = seal(args.dir, reseal=args.reseal)
        print(f"sealed {meta['sealed_on']} for frozen model K1 ({meta['frozen_model_sha256'][:12]}...)")
        print(f"{'file':44} {'rows':>7} {'domains':>8} {'with path':>10}  sha256")
        for n, f in list(meta["files"].items()) + ([(meta["supplementary"]["file"] + " (supplementary)", meta["supplementary"])] if meta["supplementary"] else []):
            print(f"{n:44} {f['rows']:>7} {f['registered_domains']:>8} {f['path_share']:>9.1%}  {f['sha256'][:16]}...")
        print("run tools/check_fresh_url_eval.py next")
    return 0


if __name__ == "__main__":
    sys.exit(main())
