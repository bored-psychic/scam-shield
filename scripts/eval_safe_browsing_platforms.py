"""How many free-hosted scam pages does Google Safe Browsing know? For the project owner to run by hand; it makes network calls to Google.

    export SAFE_BROWSING_KEY=...        (in your own terminal; never paste the key anywhere else)
    .venv/bin/python scripts/eval_safe_browsing_platforms.py --self-test      two requests: does the service answer in the form we expect?
    .venv/bin/python scripts/eval_safe_browsing_platforms.py                  the self-test, then the totals

What is sent, and where: only to https://safebrowsing.googleapis.com, through shield.core.net (https, allowlist, no redirects, 2 s per call). Each request holds the
key, alt=json (the reply format) and 4-byte SHA-256 prefixes, never an address, a name or a path in clear. As with any request, Google also sees this computer's IP address and the app's fixed
User-Agent. No page in the list is ever opened.

What is printed: totals only. No address, no prefix and no key is printed, logged or written.

Two views of each address are counted:
  host   the expressions the app sends today (live.sb_expressions: the host and its parents, path "/")
  full   those plus the exact path, as Google's own rules define it. The app does not send these (D23: no path), so this shows what that costs.
"""
import argparse
import base64
import hashlib
import json
import os
import random
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from shield.core import net  # noqa: E402
from shield.links import live  # noqa: E402
from shield.links.lookalike import link_domain  # noqa: E402

FEED = ROOT / "data/eval_live/openphish_feed_2026-12-26.txt"
# Google's published test pages, written here from memory: confirm them in Google's documentation if the self-test finds nothing.
TEST_PAGES = ("http://testsafebrowsing.appspot.com/s/phishing.html", "http://testsafebrowsing.appspot.com/s/malware.html")
BATCH = 50                    # prefixes per request; the documented maximum is 1,000
PAUSE = 1.0                   # seconds between requests
WAITS = (5, 20, 60)           # seconds before the 1st, 2nd and 3rd retry after "too many requests" or "unavailable"
KNOWN_THREATS = {"MALWARE", "SOCIAL_ENGINEERING", "UNWANTED_SOFTWARE", "POTENTIALLY_HARMFUL_APPLICATION"}


class Stop(Exception):
    """A clear reason to stop; the text never holds the key or an address."""


def host_expressions(url):
    host, reg = link_domain(url)
    return live.sb_expressions(host, reg) if host else []


def full_expressions(url):
    """The host expressions plus the path ones: with the query, without it, and up to four leading folders."""
    out = host_expressions(url)
    s = urlsplit(url if "://" in url else "http://" + url)
    path = s.path or "/"
    parts = path.split("/")[1:-1]
    paths = ([path + "?" + s.query] if s.query else []) + [path] + ["/"] + ["/" + "/".join(parts[:i]) + "/" for i in range(1, min(len(parts), 3) + 1)]
    hosts = [e[:-1] for e in out]
    return list(dict.fromkeys(out + [h + p for h in hosts for p in paths]))


def digest(expression):
    return hashlib.sha256(expression.encode()).digest()


def prefix(d):
    return base64.b64encode(d[:4]).decode()


def read_reply(status, headers, body):
    """[(full hash, threat type, attributes)] from one 200 reply. Raises Stop when the reply is not the JSON we expect (alt=json asks for it; the service's
    default is binary protobuf). The app says "couldn't verify" in the same cases (live.sb_threats)."""
    kind = headers.get("content-type", "").split(";")[0].strip().lower()
    if "json" not in kind:
        raise Stop(f"the reply is not JSON (content type {kind or 'missing'}, {len(body)} bytes); the app would say \"couldn't verify\"")
    try:
        out = []
        for h in json.loads(body).get("fullHashes", []):
            full = base64.b64decode(h["fullHash"])          # required: an entry without it is not the documented form
            out += [(full, d.get("threatType", ""), tuple(d.get("attributes", ()))) for d in h.get("fullHashDetails", [])]
        return out
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Stop("the reply is JSON but not in the documented form") from None


def ask(prefixes, key, sleep=time.sleep):
    """One request, retried after a rate limit or an overload. Returns (read_reply's list, retries used)."""
    for tries, wait in enumerate((*WAITS, None)):
        try:
            r = net.request(live.SB_URL, params=[("key", key), ("alt", "json")] + [("hashPrefixes", p) for p in prefixes], headers={"Accept": "application/json"}, max_bytes=2_000_000)
        except net.NetError as e:
            if e.status != "timeout" or wait is None:
                raise Stop(f"the call failed: {e.status}") from None
        else:
            if r.status == 200:
                return read_reply(r.status, r.headers, r.body), tries
            if r.status not in (429, 503):
                raise Stop(f"Google answered HTTP {r.status}" + (" (is the Safe Browsing API switched on for this key?)" if r.status in (400, 401, 403) else ""))
            if wait is None:
                raise Stop(f"still HTTP {r.status} after {len(WAITS)} retries: the limit is reached, try again tomorrow")
            after = r.headers.get("retry-after", "")
            wait = max(wait, min(int(after), 300)) if after.isdigit() else wait
        sleep(wait)


def look_up(expressions, key, sleep=time.sleep):
    """{expression: set of threat types} for the listed ones, and counters. Test entries (CANARY) and entries for frames only (FRAME_ONLY) are counted apart, not as listed."""
    by_prefix = {}
    for e in dict.fromkeys(expressions):
        by_prefix.setdefault(prefix(digest(e)), []).append(e)
    todo, hits, count = list(by_prefix), {}, {"requests": 0, "prefixes": len(by_prefix), "retries": 0, "canary or frame-only": 0, "unknown threat type": 0}
    for i in range(0, len(todo), BATCH):
        if i:
            sleep(PAUSE)
        found, tries = ask(todo[i:i + BATCH], key, sleep)
        count["requests"] += 1 + tries
        count["retries"] += tries
        full = {digest(e): e for p in todo[i:i + BATCH] for e in by_prefix[p]}
        for h, threat, attributes in found:
            if h not in full:
                continue              # another address that shares the 4-byte prefix
            if set(attributes) & {"CANARY", "FRAME_ONLY"}:
                count["canary or frame-only"] += 1
            elif threat not in KNOWN_THREATS:
                count["unknown threat type"] += 1
            else:
                hits.setdefault(full[h], set()).add(threat)
    return hits, count


def self_test(key, sleep=time.sleep):
    """(lines to print, passed). Two requests: Google's test pages with their path, then the app's own function on the same host."""
    hits, _ = look_up([e for u in TEST_PAGES for e in full_expressions(u)], key, sleep)
    ok = bool(hits)
    host, reg = link_domain(TEST_PAGES[0])
    live.CACHE.clear()
    r = live.safe_browsing(host, reg, time.monotonic() + 2.0)
    app = f"{r['status']}" + (f" ({r['why']})" if r.get("why") else f", {'listed' if r.get('threats') else 'not listed'}")
    return [f"self-test: Google's test pages {'are listed: the request and the reply work' if ok else 'were NOT found'}",
            f"self-test: the app's own function on the test host (no path): {app}"], ok


def load_groups(feed, n_good):
    """{group: [url]}: free-hosted pages of the feed that the app cannot judge or already raises (blocklists do not matter here), and good free-hosted pages."""
    import eval_free_hosting as F
    from shield.links.platforms import assess_link
    import pandas as pd
    df = F.drop_test(pd.read_csv(F.URLS, usecols=["url", "label", "source", "split"], low_memory=False))
    pages = F.one_per_host(F.user_pages(list(dict.fromkeys(F.refang(u) for u in Path(feed).read_text().split()))))
    good = F.one_per_host(F.user_pages(df.loc[(df["source"] == "ealvaradob") & (df["label"] == "benign"), "url"].astype(str).tolist()))
    good = random.Random(0).sample(good, min(n_good, len(good)))
    raised = {u: assess_link(u)["level"] is not None for u in pages}
    return {"scam pages, Can't judge today": [u for u in pages if not raised[u]], "scam pages, already Suspicious by name": [u for u in pages if raised[u]], "good pages": good}


def main(argv=None, sleep=time.sleep, groups=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--self-test", action="store_true", help="only the two test requests")
    ap.add_argument("--feed", default=str(FEED), help="a file with one address per line; use the newest OpenPhish file, because listed pages are taken down within days")
    ap.add_argument("--good", type=int, default=300, help="how many good free-hosted pages to check")
    a = ap.parse_args(argv)
    key = os.environ.get("SAFE_BROWSING_KEY", "").strip()
    if not key:
        print("SAFE_BROWSING_KEY is not set, so nothing was sent.")
        return 2
    try:
        lines, ok = self_test(key, sleep)
        print("\n".join(lines))
        if not ok:
            print("Stopped: without a working self-test, 'not listed' would mean nothing.")
            return 3
        if a.self_test:
            return 0
        for name, urls in (groups or load_groups(a.feed, a.good)).items():
            hits, count = look_up([e for u in urls for e in full_expressions(u)], key, sleep)
            host = sum(any(e in hits for e in host_expressions(u)) for u in urls)
            full = sum(any(e in hits for e in full_expressions(u)) for u in urls)
            print(f"{name}: {len(urls)} pages; listed by host {host}, listed by host or path {full}; " + ", ".join(f"{k} {v}" for k, v in count.items()))
    except Stop as e:
        print(f"Stopped: {e}. Totals above this line are complete; the group being checked is not counted.")
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
