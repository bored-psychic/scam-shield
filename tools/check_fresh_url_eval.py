"""Readiness check for the Phase B fresh URL data of decision D8, round 3 (branch codex/url-full-v3). No network, strings only.

    .venv/bin/python tools/check_fresh_url_eval.py [--dir data/fresh/url_eval_v3] [--urls data/final/urls.csv]

Required files in --dir, each with a `url` column and a `collected_on` date column (YYYY-MM-DD or an ISO timestamp):
    phishing.csv      >= 800 rows
    benign_path.csv   >= 1500 rows, every URL has a path or a query
    benign_bare.csv   >= 1500 rows, no URL has a path or a query (bare host)
Checks: columns present, every URL parses to a host, registered domain (bundled public-suffix list, no download) disjoint from EVERY
registered domain in urls.csv (train, val, test, feeds, gambling), collected_on strictly later than the latest date_added in urls.csv,
row minimums (after dropping unparseable rows and exact duplicate URLs), and no domain or URL shared between the three files.
An optional supplementary_phishing_2022_23.csv (url column) is checked for domain-disjointness only (from urls.csv and the three files); it is never required and never counted toward a minimum.
Prints a pass / fail report; exit code 0 only when everything passes. It never opens a URL and never reads data/real/.
"""
import argparse, os, re, sys
from urllib.parse import urlsplit
import pandas as pd
import tldextract

EXT = tldextract.TLDExtract(suffix_list_urls=())          # bundled list, no network
MINIMUMS = {"phishing.csv": 800, "benign_path.csv": 1500, "benign_bare.csv": 1500}
SUPPLEMENTARY = "supplementary_phishing_2022_23.csv"      # optional; checked for domain-disjointness only, never counted toward MINIMUMS
IP_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")

def parse(url):
    """(host, registered domain, has_path) or None when the string is not a usable URL"""
    u = str(url).strip()
    if not u or " " in u:
        return None
    s = urlsplit(u if "://" in u else "http://" + u)
    if s.scheme not in ("http", "https") or not s.hostname:
        return None
    host = s.hostname.lower().rstrip(".")
    if IP_RE.match(host):
        reg = host
    else:
        r = EXT(host)
        reg = getattr(r, "top_domain_under_public_suffix", None) or r.registered_domain
    if not reg:
        return None
    return host, reg, bool(s.path.strip("/") or s.query)

def latest_pull(urls_csv):
    d = pd.read_csv(urls_csv, usecols=["date_added", "reg_domain"], low_memory=False)
    dates = pd.to_datetime(d["date_added"].astype(str).str.replace(" UTC", "", regex=False), format="mixed", errors="coerce", utc=True).dropna()
    return dates.max().tz_localize(None).normalize(), set(d["reg_domain"].astype(str))

def check(directory, urls_csv):
    """returns (report_lines, ok)"""
    lines, ok = [], True
    def say(msg, good=None):
        nonlocal ok
        if good is False:
            ok = False
        lines.append(("PASS  " if good else "FAIL  " if good is False else "      ") + msg)
    latest, known = latest_pull(urls_csv)
    say(f"urls.csv: latest date_added {latest.date()}, {len(known)} registered domains to stay disjoint from")
    frames, missing = {}, []
    for name in MINIMUMS:
        p = os.path.join(directory, name)
        if not os.path.isfile(p):
            missing.append(name)
            say(f"{name}: file missing in {directory}", False)
            continue
        df = pd.read_csv(p, dtype=str, keep_default_na=False)
        cols = {"url", "collected_on"} - set(df.columns)
        if cols:
            say(f"{name}: missing column(s) {sorted(cols)}", False)
            continue
        frames[name] = df
    seen_dom, seen_url = {}, {}
    for name, df in frames.items():
        n_in = len(df)
        parsed = [parse(u) for u in df["url"]]
        bad = sum(p is None for p in parsed)
        df = df.assign(_p=parsed)[[p is not None for p in parsed]].copy()
        df["host"], df["reg"], df["path"] = zip(*df["_p"]) if len(df) else ([], [], [])
        dup = int(df.duplicated("url").sum())
        df = df.drop_duplicates("url")
        say(f"{name}: {n_in} rows read, {bad} unparseable dropped, {dup} duplicate URLs dropped, {len(df)} usable, {df['reg'].nunique()} registered domains")
        say(f"{name}: at least {MINIMUMS[name]} usable rows (has {len(df)})", len(df) >= MINIMUMS[name])
        ov = df[df["reg"].isin(known)]
        say(f"{name}: registered domains disjoint from urls.csv ({len(ov)} rows / {ov['reg'].nunique()} domains overlap)", len(ov) == 0)
        when = pd.to_datetime(df["collected_on"], format="mixed", errors="coerce", utc=True).dt.tz_localize(None)
        unp = int(when.isna().sum())
        late = int((when.dt.normalize() <= latest).sum())
        say(f"{name}: collected_on parses and is later than {latest.date()} ({unp} unparseable, {late} not later)", unp == 0 and late == 0)
        if name == "benign_path.csv":
            n = int((~df["path"]).sum())
            say(f"{name}: every URL has a path or query ({n} without)", n == 0)
        if name == "benign_bare.csv":
            n = int(df["path"].sum())
            say(f"{name}: no URL has a path or query ({n} with)", n == 0)
        for r_, u_ in zip(df["reg"], df["url"]):
            seen_dom.setdefault(r_, set()).add(name)
            seen_url.setdefault(u_, set()).add(name)
    if len(frames) > 1:
        cd = sum(len(v) > 1 for v in seen_dom.values())
        cu = sum(len(v) > 1 for v in seen_url.values())
        say(f"no registered domain appears in more than one file ({cd} do)", cd == 0)
        say(f"no URL appears in more than one file ({cu} do)", cu == 0)
    sp = os.path.join(directory, SUPPLEMENTARY)
    if not os.path.isfile(sp):
        say(f"{SUPPLEMENTARY}: not present (optional, supplementary, not a gate)")
    else:
        sdf = pd.read_csv(sp, dtype=str, keep_default_na=False)
        if "url" not in sdf.columns:
            say(f"{SUPPLEMENTARY}: missing column 'url'", False)
        else:
            sp_parsed = [parse(u) for u in sdf["url"]]
            regs = {p_[1] for p_ in sp_parsed if p_ is not None}
            say(f"{SUPPLEMENTARY}: {len(sdf)} rows read, {sum(p_ is None for p_ in sp_parsed)} unparseable, {len(regs)} registered domains (supplementary, not a gate, not counted toward any minimum)")
            n_old, n_new = len(regs & known), len(regs & set(seen_dom))
            say(f"{SUPPLEMENTARY}: registered domains disjoint from urls.csv ({n_old} overlap)", n_old == 0)
            say(f"{SUPPLEMENTARY}: registered domains disjoint from the three main files ({n_new} overlap)", n_new == 0)
    return lines, ok and not missing

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="data/fresh/url_eval_v3")
    ap.add_argument("--urls", default="data/final/urls.csv")
    a = ap.parse_args(argv)
    lines, ok = check(a.dir, a.urls)
    print("Fresh-data readiness for D8 round 3, Phase B")
    print("\n".join(lines))
    print("READY: all checks pass, Phase B may run." if ok else "NOT READY: Phase B must not run until every check passes.")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
