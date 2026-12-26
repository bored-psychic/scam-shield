"""Subdomains and the URL head, stage 1 (measure only): how often are good addresses flagged because they have a subdomain, and can that be fixed?

Report only. No model is fitted, nothing is downloaded, and no file of the app, the models or the data is changed. Every address is a string: nothing is
opened or resolved. The shipped setup is measured: www stripping on (D63), thresholds 0.662 / 0.903, live checks off, link lists as they are on disk with
the blocklist clock pinned to their download time. An audit hook blocks sockets and any open under data/real/ or data/collected/phones/.

The public TEST split is dropped right after urls.csv is read (load_rows asserts it). That includes the OpenPhish and URLhaus rows whose registered domain
falls in the TEST bucket, so those two sources have fewer rows here than in reports/url_www_v1.md.

    SHIELD_LIVE_CHECKS=0 .venv/bin/python src/eval_url_subdomains.py --part links --work DIR     -> DIR/links.json     (steps 1.1 to 1.6)
    SHIELD_LIVE_CHECKS=0 .venv/bin/python src/eval_url_subdomains.py --part train --work DIR     -> DIR/train.json     (steps 2 and 3; training split only)
    SHIELD_LIVE_CHECKS=0 .venv/bin/python src/eval_url_subdomains.py --part tables --work DIR    -> DIR/tables.md, DIR/tables.json
The first two parts are independent and can run side by side.
"""
import argparse
import hashlib
import json
import os
import random
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
import eval_url_evasion as E
import eval_url_www as W
from url_features import IP_RE, SUSPICIOUS, entropy, host_row, parse_url, tld_ext

ROOT = E.ROOT
URLS = ROOT / "data/final/urls.csv"
OLD_LABELS = W.SUBDOMAINS                                                               # published in reports/url_www_v1.md
NEW_LABELS = ("netbanking", "portal", "student", "results", "careers", "api", "cdn", "en")
LABELS = OLD_LABELS + NEW_LABELS
GROUPS = ("no subdomain", "one extra label", "two or more")
GOOD_T, GOOD_E = "Tranco val good", "ealvaradob val good"
BAD_E, BAD_O, BAD_U = "ealvaradob val phishing", "OpenPhish (no TEST rows)", "URLhaus (no TEST rows)"
GOOD, BAD = (GOOD_T, GOOD_E), (BAD_E, BAD_O, BAD_U)
WORKERS = 4
# leading labels that ordinary sites use, written from general knowledge before any count was made (option B's word list; not used by any model)
COMMON_LABELS = frozenset("""mail webmail email smtp imap blog blogs shop store support help helpdesk docs doc wiki forum forums community news press media app apps m
mobile touch api cdn static assets img images image files download downloads video tv en de fr es it pt ru ja in uk us ca au careers jobs portal my account accounts
login secure admin dev beta test staging demo web online events research library lib students student results netbanking portal2 intranet extranet search maps
status go get learn academy edu cs math physics old new home info about about-us corporate business developer developers partners investor investors""".split())


# ------------------------------------------------------------------ strings
def sub_labels(url):
    """The labels left of the registered domain after one leading www. (www1. to www9.) label is removed, as the URL model reads the host. [] for an IP
    address, a bare registered domain, or a string without a host."""
    host, reg = parse_url(url, "strip_www")
    if not host or IP_RE.match(host) or not host.endswith("." + reg):
        return []
    return host[: -len(reg) - 1].split(".")


def group_of(url):
    n = len(sub_labels(url))
    return GROUPS[min(n, 2)]


def is_ip(url):
    return bool(IP_RE.match(parse_url(url)[0]))


def with_label(url, label):
    """`label` in front of the host after www stripping (www.a.com/x -> mail.a.com/x, b.a.com -> mail.b.a.com). None for an IP address or a host without a
    registered domain. The address with www. and the one without it score the same since D63, so this is the change from the same address without the label."""
    p = E.split_url(url)
    if E._host_split(p.host) is None:
        return None
    host, reg = p.host, parse_url(url)[1]
    m = W.WWW_HOST.match(host.lower())
    if m and (host[m.end():].lower() == reg or host[m.end():].lower().endswith("." + reg)):
        host = host[m.end():]
    return E.dataclasses.replace(p, host=label + "." + host).join()


def bucket(reg):
    """The split rule of src/build_urls.py (0 to 99; 80 to 89 = val, 90 to 99 = test). That script cannot be imported: it rewrites urls.csv."""
    return int(hashlib.md5(reg.encode()).hexdigest(), 16) % 100


# ------------------------------------------------------------------ rows
def drop_test(df):
    """df without the public TEST split. Every later step sees only what this returns."""
    out = df[df["split"].astype(str) != "test"].copy()
    assert not out["split"].astype(str).eq("test").any() and set(out["split"].astype(str)) <= {"train", "val"}
    assert (out["reg_domain"].astype(str).map(bucket) < 90).all(), "a TEST-bucket registered domain is left"
    return out


def role(df):
    """What each non-TEST row is used for, as src/url_head.py defines its populations (one word per row)."""
    import numpy as np
    base = df["source"].isin(["ealvaradob", "tranco"])
    conflict = df["domain_conflict"].astype(bool)
    return np.select([df["label"] == "gambling_spam", df["provenance"] == "pending_review", base & conflict, base & (df["split"] == "train"), base,
                      df["source"].isin(["openphish", "urlhaus"])],
                     ["dropped: gambling class, not in this task", "dropped: gambling review pending", "dropped: domain with both good and bad rows (domain_conflict)",
                      "training split (steps 2 and 3)", "validation split (step 1)", "feed, never trained on (step 1)"], "UNKNOWN")


def load_rows():
    """(non-TEST rows with a `role` column, accounting)."""
    import pandas as pd
    raw = pd.read_csv(URLS, low_memory=False)
    n = len(raw)
    df = drop_test(raw)
    del raw
    df["role"] = role(df)
    assert not (df["role"] == "UNKNOWN").any()
    acct = [["(any)", "(not looked at)", "dropped: public TEST split", n - len(df)]]
    acct += [[s, l, r, int(k)] for (s, l, r), k in df.groupby(["source", "label", "role"]).size().items()]
    assert sum(a[3] for a in acct) == n
    return df, {"rows in urls.csv": n, "table": acct}


def eval_sources(df):
    """{source name: [(url, registered domain)]} for step 1, exact duplicates removed (there are none in urls.csv)."""
    val, feed = df[df["role"].str.startswith("validation")], df[df["role"].str.startswith("feed")]
    pick = lambda f, s, l: list(dict.fromkeys(zip(f.loc[(f["source"] == s) & (f["label"] == l), "url"].astype(str), f.loc[(f["source"] == s) & (f["label"] == l), "reg_domain"].astype(str))))
    out = {GOOD_T: pick(val, "tranco", "benign"), GOOD_E: pick(val, "ealvaradob", "benign"), BAD_E: pick(val, "ealvaradob", "phishing"),
           BAD_O: pick(feed, "openphish", "phishing"), BAD_U: pick(feed, "urlhaus", "malware")}
    assert sum(map(len, out.values())) == len(val) + len(feed), "rows lost or repeated"
    return out


# ------------------------------------------------------------------ scoring (the shipped code, in worker processes)
class BatchScorer:
    """The shipped UrlScorer with its scores computed once per chunk. score_many gives the same rows; breakdown (the per-feature explanation, which no verdict
    reads) is skipped. An address the chunk did not hold (the Link check cleans some strings first) goes to the shipped method. score_all() compares a sample."""

    def __init__(self, um):
        self.um, self.t_flag, self.t_high, self.level = um, um.t_flag, um.t_high, um.level
        self.known = {}

    def prepare(self, urls):
        out, X = self.um.score_many(urls)
        self.known = {r.url: i for i, r in enumerate(out.itertuples())}
        self.out, self.X = out, X
        return {r.url: (float(r.score), int(r.level)) for r in out.itertuples()}

    def score_many(self, urls):
        if all(u in self.known for u in urls):
            idx = [self.known[u] for u in urls]
            return self.out.iloc[idx].reset_index(drop=True), self.X.iloc[idx].reset_index(drop=True)
        return self.um.score_many(urls)

    def breakdown(self, x_row):
        return None


_CHK = _FAST = _SUFFIX = None


def _memo_suffix(on):
    """platforms.suffix_match (a scan over 1,600 names) remembers its answers while `on`; off = the shipped function back in every module that imported it."""
    global _SUFFIX
    from shield.links import platforms
    if _SUFFIX is None:
        orig, memo = platforms.suffix_match, {}

        def cached(host, domains):
            key = (host, id(domains))
            if key not in memo:
                memo[key] = orig(host, domains)
            return memo[key]
        _SUFFIX = (orig, cached, [m for n, m in list(sys.modules.items()) if n.startswith("shield") and getattr(m, "suffix_match", None) is orig])
    for m in _SUFFIX[2]:
        m.suffix_match = _SUFFIX[1] if on else _SUFFIX[0]


def _start():
    global _CHK, _FAST
    E.install_guard()
    _CHK = E.Checker()
    from shield import config
    assert config.URL_STRIP_WWW and _CHK.um.t_high == 0.903, "shipped setup expected (SHIELD_URL_STRIP_WWW unset)"
    _FAST = BatchScorer(_CHK.um)


def _score_chunk(urls):
    """[[url, head score, head level, link status, link level, evidence ids]] and the blocked attempts of this worker."""
    head = _FAST.prepare(urls)
    state = _CHK.req.app.state
    state.url_model, _CHK.cache = _FAST, {}
    _memo_suffix(True)
    rows = [[u, *head.get(u, (None, 0)), *_CHK.link(u)] for u in urls]
    state.url_model = _CHK.um
    return rows, dict(E.ATTEMPTS)


def _sample_chunk(urls):
    """The same through the untouched path (shipped scorer, shipped suffix_match): score_all() compares."""
    _memo_suffix(False)
    _CHK.cache = {}
    return [[u, *_CHK.head([u])[u], *_CHK.link(u)] for u in urls]


def score_all(urls, n_sample=1200):
    """{url: (head score, head level, link status, link level, ids)} plus how many of n_sample random addresses were re-checked through the untouched path."""
    urls = list(dict.fromkeys(urls))
    order = sorted(urls, key=lambda u: parse_url(u)[1])            # labels of one domain together: even work per chunk
    chunks = [order[i::120] for i in range(120)]
    sample = random.Random(E.SEED).sample(urls, min(n_sample, len(urls)))
    got = {}
    with ProcessPoolExecutor(WORKERS, mp_context=get_context("spawn"), initializer=_start) as pool:
        slow = pool.map(_sample_chunk, [sample[i::8] for i in range(8)])
        for rows, attempts in pool.map(_score_chunk, [c for c in chunks if c]):
            assert attempts == {"network": 0, "private_data": 0}, attempts
            got.update({r[0]: r[1:] for r in rows})
        for rows in slow:
            for r in rows:
                assert list(got[r[0]]) == list(r[1:]), f"fast and untouched paths differ: {r[0]!r}"
    assert len(got) == len(urls)
    return got, len(sample)


def list_files(chk):
    """{list: [SHA-256 of the file on disk, SHA-256 the manifest claims, file time]}: the manifest is written last, so an interrupted update leaves it stale."""
    import datetime as dt
    from shield.links.lists import LINKLISTS_DIR
    return {n: [E.sha256(LINKLISTS_DIR / m["file"]), m.get("sha256", ""), dt.datetime.fromtimestamp((LINKLISTS_DIR / m["file"]).stat().st_mtime).isoformat(timespec="minutes")]
            for n, m in sorted(chk.lists.manifest.items())}


def part_links(work):
    E.install_guard()
    df, acct = load_rows()
    src = eval_sources(df)
    good_bare = {s: [(u, g) for u, g in src[s] if E.add_www(u) is not None] for s in GOOD}   # the bare good addresses of reports/url_www_v1.md
    todo = [u for rows in src.values() for u, _ in rows]
    todo += [E.add_subdomain(u, lab) for s in GOOD for u, _ in good_bare[s] for lab in LABELS]
    todo += [v for s in BAD for u, _ in src[s] for lab in LABELS if (v := with_label(u, lab)) is not None]
    got, n_sample = score_all(todo)
    chk = E.Checker()
    from shield.links.platforms import platform_of
    base = {u: [chk.lists.tranco_rank(g), platform_of(parse_url(u)[0])] for rows in src.values() for u, g in rows}
    # 1.6: the 25 highest-scoring real good hosts with a subdomain, explained by the shipped breakdown()
    by_host = {}
    for u, g in src[GOOD_E]:
        if sub_labels(u):
            by_host.setdefault(parse_url(u, "strip_www")[0], []).append(u)
    top = []
    for host, us in sorted(by_host.items(), key=lambda kv: (-got[kv[1][0]][0], kv[0]))[:25]:
        _, X = chk.um.score_many([us[0]])
        b = chk.um.breakdown(X.iloc[0])
        push = [f"{r.feature} = {r.value} ({r._4:+.3f})" for r in b.itertuples() if r._4 > 0][:4]
        top.append({"host": host, "rows": len(us), "score": got[us[0]][0], "link": got[us[0]][3], "rank": base[us[0]][0], "push": push})
    out = {"acct": acct, "src": src, "good_bare": good_bare, "got": got, "base": base, "top": top, "sample": n_sample,
           "provenance": {"model_sha": E.sha256(ROOT / "models/url_head.joblib"), "urls_sha": E.sha256(URLS), "lists": list_files(chk), "clock": chk.pinned.isoformat(),
                          "status": chk.list_status, "t_flag": chk.um.t_flag, "t_high": chk.um.t_high, "blocked": dict(E.ATTEMPTS)}}
    assert E.ATTEMPTS == {"network": 0, "private_data": 0}, E.ATTEMPTS
    (work / "links.json").write_text(json.dumps(out))
    print(f"links: {len(got):,} addresses scored, {n_sample} re-checked through the untouched path, 0 different")


# ------------------------------------------------------------------ steps 2 and 3: the training split, counting only
def auroc(bad, good, wb=None, wg=None):
    """Chance that a random bad row has a higher value than a random good one, ties count half. Optional row weights."""
    import numpy as np
    bad, good = np.asarray(bad, float), np.asarray(good, float)
    wb = np.ones(len(bad)) if wb is None else np.asarray(wb, float)
    wg = np.ones(len(good)) if wg is None else np.asarray(wg, float)
    order = np.argsort(good, kind="stable")
    g, cw = good[order], np.concatenate([[0.0], np.cumsum(wg[order])])
    lo, hi = np.searchsorted(g, bad, "left"), np.searchsorted(g, bad, "right")
    return float((wb * (cw[lo] + (cw[hi] - cw[lo]) / 2)).sum() / (wb.sum() * wg.sum()))


def sub_features(url):
    """Counts on the subdomain part alone, for option B. No model uses them today."""
    labs = sub_labels(url)
    s = ".".join(labs)
    return {"sub_len": len(s), "sub_longest_label": max(map(len, labs)), "sub_digits": sum(c.isdigit() for c in s), "sub_hyphens": s.count("-"),
            "sub_entropy": entropy(s), "sub_suspicious_words": sum(k in s for k in SUSPICIOUS), "sub_first_label_is_common": int(labs[0] in COMMON_LABELS)}


def part_train(work):
    import numpy as np
    import pandas as pd
    E.install_guard()
    df, _ = load_rows()
    tr = df[df["role"].str.startswith("training")]
    assert (tr["split"] == "train").all() and not tr["domain_conflict"].astype(bool).any()
    top_tld = E_bundle_tlds()
    H = pd.DataFrame([host_row(u, top_tld, host_norm="strip_www") for u in tr["url"].astype(str)], index=tr.index)[E.HOST_FEATURES + ["tld"]]
    # rows whose stored host is what parse_url gives (all of them, or the features here are not the ones the model trains on)
    assert all(parse_url(u)[0] == h for u, h in zip(tr["url"].astype(str), tr["host"].astype(str)))
    labs = tr["url"].astype(str).map(sub_labels)
    n_sub = labs.map(len)
    assert (n_sub == H["subdomain_depth"]).mean() > 0.999
    bad = tr["label"] == "phishing"
    out = {"train rows": int(len(tr)), "depth_mismatch": int((n_sub != H["subdomain_depth"]).sum())}
    out["counts"] = [[s, "bad" if b else "good", g, int(len(x)), int(x["reg_domain"].nunique())]
                     for (s, b, g), x in tr.assign(bad=bad, g=[GROUPS[min(n, 2)] for n in n_sub]).groupby(["source", "bad", "g"])]
    S = n_sub > 0
    sub, X = tr[S], H[S]
    sb = bad[S]
    out["sub"] = {"good rows": int((~sb).sum()), "bad rows": int(sb.sum()), "good domains": int(sub.loc[~sb, "reg_domain"].nunique()), "bad domains": int(sub.loc[sb, "reg_domain"].nunique())}
    out["big domains"] = {c: [[d, int(k), k / m.sum()] for d, k in sub.loc[m, "reg_domain"].value_counts().items() if k > 0.02 * m.sum()] for c, m in (("good", ~sb), ("bad", sb))}
    # each registered domain weighs 1 inside its class, so a big site cannot carry a number
    w = 1 / sub.groupby([sb, sub["reg_domain"]])["url"].transform("size")
    feats = {f: X[f] for f in E.HOST_FEATURES if f != "tld_code"}
    extra = pd.DataFrame([sub_features(u) for u in sub["url"].astype(str)], index=sub.index)
    both = lambda v: [auroc(v[sb], v[~sb]), auroc(v[sb], v[~sb], w[sb], w[~sb]), float(v[~sb].median()), float(v[sb].median())]
    out["auroc"] = {f: both(v) for f, v in feats.items()}
    out["auroc_new"] = {f: both(extra[f]) for f in extra}
    share = sb.groupby(X["tld_code"]).mean()              # counting, not a fit: endings ordered by their own bad share, so this number is in-sample and optimistic
    out["auroc"]["tld_code (endings ordered by their bad share, in-sample)"] = both(X["tld_code"].map(share))
    t = pd.crosstab(X["tld"].where(X["tld"].isin(top_tld), "(other)"), sb)
    out["tld"] = [[i or "(IP)", int(r.get(False, 0)), int(r.get(True, 0))] for i, r in t.sort_values(True, ascending=False).iterrows()][:14]
    by_end = pd.crosstab(X["tld"], [sb])
    out["good endings"] = {"endings with at least 50 good rows": [[i, int(r[False]), int(r[True])] for i, r in by_end.iterrows() if r[False] >= 50],
                           "in": [int(by_end.loc["in", False]), int(by_end.loc["in", True]), int(sub.loc[~sb & (X["tld"] == "in"), "reg_domain"].nunique())],
                           "endings with bad rows and no good row": int(((by_end[False] == 0) & (by_end[True] > 0)).sum()), "bad rows on them": int(by_end.loc[by_end[False] == 0, True].sum())}
    out["common first label"] = {c: [int(extra.loc[m, "sub_first_label_is_common"].sum()), int(m.sum())] for c, m in (("good", ~sb), ("bad", sb))}
    quote = tr["host"].astype(str).str.startswith(("'", '"'))
    out["stray quotes"] = {"good rows": int((quote & ~bad).sum()), "bad rows": int((quote & bad).sum()), "bad rows starting 'www.": int(tr.loc[quote & bad, "host"].str[1:5].eq("www.").sum())}
    # 2.3 exact feature twins
    key = X[E.HOST_FEATURES].round(9).apply(tuple, axis=1)
    bk, gk = set(key[sb]), set(key[~sb])
    out["twins"] = {"good with a bad twin": int(key[~sb].isin(bk).sum()), "bad with a good twin": int(key[sb].isin(gk).sum())}
    int_f = [f for f in E.HOST_FEATURES if f not in ("host_entropy", "reg_label_entropy", "digit_ratio")]
    k2 = X[int_f].apply(tuple, axis=1)
    out["twins_int"] = {"features": int_f, "good with a bad twin": int(k2[~sb].isin(set(k2[sb])).sum()), "bad with a good twin": int(k2[sb].isin(set(k2[~sb])).sum())}
    # coarse cells: ending, depth, length band, and yes / no for hyphen, digit, listed word. Which class is the majority where the good rows sit?
    cell = pd.Series(list(zip(X["tld_code"], X["subdomain_depth"].clip(upper=3), (X["host_len"] // 8).clip(upper=6), X["n_hyphens"] > 0, X["n_digits"] > 0, X["n_suspicious_host"] > 0)), index=X.index)
    cs = sb.groupby(cell).agg(["mean", "size"])
    gshare, gsize = cell[~sb].map(cs["mean"]), cell[~sb].map(cs["size"])
    bshare = cell[sb].map(cs["mean"])
    out["cells"] = {"cells": int(len(cs)), "good in cells mostly good (bad share < 25%)": int((gshare < .25).sum()), "good in mixed cells (25 to 75%)": int(((gshare >= .25) & (gshare <= .75)).sum()),
                    "good in cells mostly bad (> 75%)": int((gshare > .75).sum()), "good alone in their cell": int((gsize == 1).sum()),
                    "bad in cells mostly bad (> 75%)": int((bshare > .75).sum()), "bad in mixed cells (25 to 75%)": int(((bshare >= .25) & (bshare <= .75)).sum())}
    first = labs[S].map(lambda x: x[0])
    out["first labels"] = {c: [[l, int(k)] for l, k in first[m].value_counts().head(20).items()] for c, m in (("good", ~sb), ("bad", sb))}
    out["test labels in training"] = [[l, int((first[~sb] == l).sum()), int((first[sb] == l).sum()), int(labs[S][~sb].map(lambda x: l in x).sum())] for l in LABELS]
    # what each test label does to the word and brand features: www-stripped "<label>.example.com" against "example.com"
    b0 = host_row("example.com", top_tld)
    out["label effects"] = {l: {f: [b0[f], r[f]] for f in E.HOST_FEATURES if (r := host_row(f"{l}.example.com", top_tld))[f] != b0[f]} for l in LABELS}

    # step 3a: good rows with a subdomain that urls.csv already holds but training drops
    con = df[df["role"].str.contains("domain_conflict") & (df["split"] == "train") & (df["label"] == "benign")]
    cl = con["url"].astype(str).map(sub_labels).map(len) > 0
    from shield.links.platforms import FREE_HOSTING, SHORTENERS, USER_CONTENT, platform_of
    plat = con.loc[cl, "host"].astype(str).map(lambda h: platform_of(h) is not None)
    out["conflict good"] = {"train rows": int(len(con)), "with subdomain": int(cl.sum()), "of these on a listed platform or shortener": int(plat.sum()),
                            "registered domains": int(con.loc[cl, "reg_domain"].nunique()), "largest": [[d, int(k)] for d, k in con.loc[cl, "reg_domain"].value_counts().head(8).items()]}
    # step 3 filters, tried on the local Tranco list (registered domains only): how much survives, and the mix of endings
    from shield.links import lists as L
    T = pd.read_csv(L.LINKLISTS_DIR / "tranco_top1m.csv", names=["rank", "domain"], keep_default_na=False)
    platforms = SHORTENERS | FREE_HOSTING | USER_CONTENT          # platform_of() as set look-ups: a million names against 1,600 suffixes one by one takes minutes
    on_platform = lambda d: any(d.split(".", i)[-1] in platforms for i in range(d.count(".")))
    assert all(on_platform(x) == (platform_of(x) is not None) for x in [*T["domain"].head(3000), *sorted(platforms), "a.b.pages.dev", "notpages.dev"])
    lists = L.LinkLists(now=max(L.LinkLists().updated(n) for n in ("openphish", "urlhaus")))
    listed = {parse_url("http://" + h)[1] for n in lists.hosts for h in lists.hosts[n]} | {parse_url("http://" + h)[1] for n in lists.prefixes for h in lists.prefixes[n]}
    bad_regs = set(df.loc[df["is_bad"] == 1, "reg_domain"].astype(str))
    # is every entry a registered domain (no subdomains to use)? Checked on every 10th entry: parsing all of them takes a minute and is only a statement about the list
    tenth = T["domain"].iloc[::10]
    n_reg = int(sum((tld_ext(d).top_domain_under_public_suffix or d) == d for d in tenth))
    out["tranco entries that are registered domains"] = [n_reg, len(tenth)]
    steps, keep = [["entries in the local Tranco list", len(T)]], pd.Series(True, index=T.index)
    for name, m in (("split rule: hash bucket below 80 (training)", T["domain"].map(bucket) < 80),
                    ("no bad row in urls.csv (TEST rows never needed: the split rule already removed their domains)", ~T["domain"].isin(bad_regs)),
                    ("not on the local OpenPhish / URLhaus lists", ~T["domain"].isin(listed)), ("not a listed platform, shortener or dynamic-DNS domain", ~T["domain"].map(on_platform))):
        keep &= m
        steps.append([name, int(keep.sum())])
    out["filter steps"] = steps
    kept = T.loc[keep, "domain"].str.rsplit(".", n=1).str[-1]
    mix = lambda s: {k: round(float((s == k).mean()), 4) for k in ("com", "org", "net", "ru", "de", "uk", "in", "edu", "gov", "top", "xyz", "shop", "cn")}
    out["tld mix"] = {"training good, all": mix(H.loc[~bad, "tld"]), "training good, with subdomain": mix(X.loc[~sb, "tld"]), "training bad, all": mix(H.loc[bad, "tld"]),
                      "training bad, with subdomain": mix(X.loc[sb, "tld"]), "local Tranco after the filters (proxy for a popular-site list)": mix(kept)}
    assert E.ATTEMPTS == {"network": 0, "private_data": 0}, E.ATTEMPTS
    (work / "train.json").write_text(json.dumps(out, indent=1, default=lambda o: o.item() if isinstance(o, np.generic) else str(o)))
    print("train:", out["sub"], out["twins"], out["cells"])


def E_bundle_tlds():
    import joblib
    return joblib.load(ROOT / "models/url_head.joblib")["top_tld"]


# ------------------------------------------------------------------ statistics
def share_ci(flags, groups):
    """95% interval of a share, resampling whole registered domains: E.cluster_diff_ci against an all-zero 'before'."""
    return E.cluster_diff_ci([0] * len(flags), flags, groups)


def cell_text(flags, groups):
    n, k = len(flags), sum(flags)
    if not n:
        return "0 rows"
    lo, hi = share_ci(flags, groups)
    return f"{k}/{n} = {100 * k / n:.1f}% [{100 * lo:.1f}, {100 * hi:.1f}]"


def worst_end_ok(flags, groups, limit=3.0, tries=12, reps=600):
    """Largest measured drop (points) for which the interval's worst end stays at or below `limit` in at least 80% of `tries` simulated losses. Whole flagged
    registered domains lose their flag at random, which is how a changed host score behaves. Answers: can this sample pass the interval part of L4 at all?"""
    by = {}
    for i, (f, g) in enumerate(zip(flags, groups)):
        if f:
            by.setdefault(g, []).append(i)
    n, best = len(flags), 0.0
    for step in range(1, 13):
        target, ok, sizes = step * 0.25 * n / 100, 0, []
        for t in range(tries):
            after, lost = list(flags), 0
            for g in random.Random(f"{step}|{t}").sample(sorted(by), len(by)):
                if lost + len(by[g]) > target + 0.5:
                    continue
                for i in by[g]:
                    after[i] = 0
                lost += len(by[g])
            sizes.append(100 * lost / n)
            ok += -100 * E.cluster_diff_ci(flags, after, groups, reps=reps)[0] <= limit
        if ok < 0.8 * tries:
            break
        best = max(best, sum(sizes) / tries)
    return best


def third_fall(flags, groups, draws=40):
    """(median change, median interval) in points when whole flagged domains, drawn at random, lose their flag until one third of the flags are gone."""
    by, out = {}, []
    for i, (f, g) in enumerate(zip(flags, groups)):
        if f:
            by.setdefault(g, []).append(i)
    for t in range(draws):
        after, lost = list(flags), 0
        for g in random.Random(f"third|{t}").sample(sorted(by), len(by)):
            if lost >= sum(flags) / 3:
                break
            for i in by[g]:
                after[i] = 0
            lost += len(by[g])
        out.append((-100 * lost / len(flags), *(100 * v for v in E.cluster_diff_ci(flags, after, groups, reps=600))))
    a, lo, hi = (sorted(v)[draws // 2] for v in zip(*out))
    return f"{a:.1f}", f"{lo:.1f} to {hi:.1f}"


def part_tables(work):
    import numpy as np
    d, t = json.loads((work / "links.json").read_text()), json.loads((work / "train.json").read_text())
    got, src, base = d["got"], d["src"], d["base"]
    usable = {s: [(u, g) for u, g in rows if got[u][2] == "ok"] for s, rows in src.items()}
    dropped = {s: Counter(got[u][2] for u, _ in rows if got[u][2] != "ok") for s, rows in src.items()}
    head = lambda u: int(got[u][1] >= 1)
    link = lambda u: int(got[u][3] in E.FLAGGED)
    DET = (("URL head", head), ("Link check", link))
    NEUTRAL = {"model.url", "link.popular", "link.gov_zone", "link.brand_owned", "link.bank_in"}
    model_only = lambda u: bool(link(u) and head(u) and not set(got[u][4]) - NEUTRAL)
    J, L = {}, []
    say = L.append
    tab = lambda h, r: say(E.md_table(h, r) + "\n")
    g_of = {u: group_of(u) for rows in src.values() for u, _ in rows}

    say("### Row accounting\n")
    tab(["source", "label", "use", "rows"], d["acct"]["table"] + [["**total**", "", "", d["acct"]["rows in urls.csv"]]])
    tab(["step 1 source", "rows", "measured", "left out", "reason"], [[s, len(src[s]), len(usable[s]), len(src[s]) - len(usable[s]), ", ".join(f"{v} x {k} (the Link check does not read it as an address)" for k, v in dropped[s].items()) or "-"] for s in src])

    def by_group(sources, title):
        rows = []
        for s in sources:
            for g in (*GROUPS, "any subdomain", "all"):
                x = [(u, r) for u, r in usable[s] if g == "all" or (g_of[u] != GROUPS[0] if g == "any subdomain" else g_of[u] == g)]
                if x:
                    gr = [r for _, r in x]
                    rows.append([s, g, len(set(gr)), *(cell_text([f(u) for u, _ in x], gr) for _, f in DET)])
                    J[f"{s}|{g}"] = [len(x), sum(head(u) for u, _ in x), sum(link(u) for u, _ in x), len(set(gr))]
        say(title)
        tab(["source", "subdomain (www ignored)", "registered domains", "URL head flagged", "Link check flagged"], rows)

    by_group(GOOD, "### 1.1 Real good addresses\n")
    by_group(BAD, "### 1.3 Bad addresses\n")
    ips = {s: sum(is_ip(u) for u, _ in usable[s]) for s in BAD}
    say(f"IP addresses count as no subdomain: {ips}. Pooled bad addresses with a subdomain:\n")
    pool = [(u, r) for s in BAD for u, r in usable[s]]
    tab(["set", "URL head", "Link check"], [[g, *(cell_text([f(u) for u, _ in x], [r for _, r in x]) for _, f in DET)] for g, x in
                                          (("pooled, all", pool), ("pooled, with subdomain", [(u, r) for u, r in pool if g_of[u] != GROUPS[0]]), ("pooled, no subdomain", [(u, r) for u, r in pool if g_of[u] == GROUPS[0]]))])
    J["pooled"] = [len(pool), sum(head(u) for u, _ in pool), sum(link(u) for u, _ in pool)]

    say("### 1.2 Real good addresses by popularity of the registered domain (local Tranco list)\n")
    def band(u):
        r = base[u][0]
        return "not in the list" if r is None else "top 10k" if r <= 10_000 else "10k to 100k" if r <= 100_000 else "100k to 1M"
    BANDS = ("top 10k", "10k to 100k", "100k to 1M", "in the list, any rank", "not in the list")
    in_band = lambda u, b: band(u) != "not in the list" if b == "in the list, any rank" else band(u) == b
    rows = []
    for g in ("no subdomain", "any subdomain"):
        for b in BANDS:
            x = [(u, r) for u, r in usable[GOOD_E] if (g_of[u] == GROUPS[0]) == (g == GROUPS[0]) and in_band(u, b)]
            if x:
                rows.append([g, b, *(cell_text([f(u) for u, _ in x], [r for _, r in x]) for _, f in DET)])
    tab(["ealvaradob val good", "registered domain is", "URL head", "Link check"], rows)
    rows = []
    for b in BANDS:
        x = [(u, r) for u, r in d["good_bare"][GOOD_T] if in_band(u, b)]
        if x:
            fl = [[f(E.add_subdomain(u, l)) for l in OLD_LABELS for u, _ in x] for _, f in DET]
            rows.append([b, len(x), *(f"{100 * sum(v) / len(v):.1f}%" for v in fl)])
    say("The same split for the SYNTHETIC Tranco addresses (mean of the eight published labels):\n")
    tab(["Tranco val domain is", "domains", "URL head", "Link check"], rows)

    say("### 1.4 Synthetic good addresses (label added to a bare good domain)\n")
    pub = published_rows()
    rows, diffs = [], []
    for lab in LABELS:
        r = [lab + "."]
        for s in GOOD:
            urls = [E.add_subdomain(u, lab) for u, _ in d["good_bare"][s]]
            gr = [g for _, g in d["good_bare"][s]]
            r += [cell_text([f(u) for u in urls], gr) for _, f in DET]
            ks = [sum(f(u) for u in urls) for _, f in DET]
            J[f"synthetic|{s}|{lab}"] = [len(urls), *ks]
            if lab in pub:
                assert ks[0] == pub[lab][s][0], f"URL head, {lab} {s}: {ks[0]} here, {pub[lab][s][0]} published"      # depends on no list: must be equal
                saved = sum(f and not l for f, l in ((head(u), link(u)) for u in urls))
                diffs.append([lab + ".", s, ks[0], pub[lab][s][1], ks[1], ks[1] - pub[lab][s][1], saved])
        r.append("-" if lab not in pub else "same" if all(x[5] == 0 for x in diffs if x[0] == lab + ".") else "head same; Link check differs, see below")
        rows.append(r)
    tab(["label", "Tranco, URL head", "Tranco, Link check", "ealvaradob, URL head", "ealvaradob, Link check", "reports/url_www_v1.md"], rows)
    J["reproduction"] = diffs
    say("Reproduction of reports/url_www_v1.md. The URL head reads no list and is equal in all 16 cells:\n")
    tab(["label", "source", "URL head, both", "Link check published", "Link check here", "difference", "head flags the Link check drops here"], diffs)
    ranks = {u: base[u][0] for u, _ in d["good_bare"][GOOD_T]}
    import pandas as pd
    old = pd.read_csv(ROOT / "data/raw/tranco_2026-10-05.csv", usecols=["rank", "url"]).set_index("url")["rank"].to_dict()
    was, now10 = {u for u in ranks if old.get(u, 10**9) <= 10_000}, {u for u in ranks if ranks[u] and ranks[u] <= 10_000}
    J["churn"] = [len(was), len(now10), len(was - now10), len(now10 - was)]
    say(f"Tranco val domains in the top 10,000: {len(was)} on 5 Oct, {len(now10)} in the file on disk ({len(was - now10)} left, {len(now10 - was)} entered).\n")
    say("What each label changes in the model's input (example.com against <label>.example.com; length, label count and entropy always change and are left out):\n")
    skip = {"host_len", "n_labels", "subdomain_depth", "host_entropy"}
    tab(["label", "other features that change"], [[l + ".", ", ".join(f"{f} {a} -> {b}" for f, (a, b) in e.items() if f not in skip) or "none"] for l, e in t["label effects"].items()])

    say("### 1.5 Evasion: the same labels in front of bad addresses\n")
    rows, agg = [], {}
    for s in (*BAD, "pooled"):
        x = [(u, r) for u, r in (pool if s == "pooled" else usable[s]) if with_label(u, "mail") is not None]
        for kind, sel in (("all with a name", x), ("bare before", [z for z in x if g_of[z[0]] == GROUPS[0]]), ("had a subdomain", [z for z in x if g_of[z[0]] != GROUPS[0]])):
            for name, f in DET:
                b = {u: f(u) for u, _ in sel}
                per = []
                for lab in LABELS:
                    a = {u: f(with_label(u, lab)) for u, _ in sel}
                    per.append((lab, sum(b[u] and not a[u] for u in b), sum(a[u] and not b[u] for u in b)))
                agg[(s, kind, name)] = (len(b), sum(b.values()), per)
                net = [(gain - lost, lab) for lab, lost, gain in per]
                lo, hi = min(net), max(net)
                rows.append([s, kind, name, len(b), sum(b.values()), f"{sum(p[1] for p in per) / len(per):.1f}", f"{sum(p[2] for p in per) / len(per):.1f}",
                             f"{100 * lo[0] / max(1, len(b)):+.1f} ({lo[1]}.)", f"{100 * hi[0] / max(1, len(b)):+.1f} ({hi[1]}.)"])
    J["evasion"] = {"|".join(k): v for k, v in agg.items()}
    tab(["source", "addresses", "detector", "n", "flagged before", "flags lost, mean of 16 labels", "flags gained, mean", "smallest net change, points", "largest net change, points"], rows)
    say("Pooled, per label (flags lost / gained, net points):\n")
    per_l = []
    for i, lab in enumerate(LABELS):
        r = [lab + "."]
        for name, _ in DET:
            n, k, per = agg[("pooled", "all with a name", name)]
            r.append(f"{per[i][1]} / {per[i][2]} ({100 * (per[i][2] - per[i][1]) / n:+.1f})")
        per_l.append(r)
    tab(["label", "URL head", "Link check"], per_l)

    say("### 1.6 The 25 highest-scoring real good hosts with a subdomain\n")
    tab(["#", "host (www removed)", "rows", "score", "Link check", "Tranco rank", "features that push the score up most (effect)"],
        [[i, f"`{x['host']}`", x["rows"], f"{x['score']:.3f}", x["link"], x["rank"] or "-", "; ".join(x["push"])] for i, x in enumerate(d["top"], 1)])

    # ---- what a one-third cut would cost without better ranking
    say("### Price of L1 by moving the cut-off alone (no new model)\n")
    sub = lambda s: [(u, r) for u, r in usable[s] if g_of[u] != GROUPS[0]]
    gs = np.array([got[u][0] for u, _ in sub(GOOD_E)])
    now = float((gs >= 0.662).mean())
    cut = next(x for x in sorted(set(np.round(np.arange(0.662, 1.001, 0.001), 3))) if (gs >= x).mean() <= now * 2 / 3)
    rows = []
    for s in BAD:
        b = np.array([got[u][0] for u, _ in sub(s)])
        a = np.array([got[u][0] for u, _ in usable[s]])
        rows.append([s, len(b), f"{auroc(b, gs):.3f}", f"{100 * (b >= .662).mean():.1f}%", f"{100 * (b >= cut).mean():.1f}%", f"{100 * ((b >= .662).mean() - (b >= cut).mean()):.1f}",
                     f"{100 * ((b >= .662).sum() - (b >= cut).sum()) / len(a):.1f}"])
    say(f"Good addresses with a subdomain: {100 * now:.1f}% flagged at 0.662. The first cut-off that removes a third is {cut:.3f} ({100 * (gs >= cut).mean():.1f}%). If only addresses with a subdomain used that cut-off:\n")
    tab(["bad source", "with subdomain", "AUROC against real good with subdomain", "flagged at 0.662", f"flagged at {cut:.3f}", "loss in this group, points (L5)", "loss over the whole source, points (L4)"], rows)
    J["price"] = {"now": now, "cut": float(cut), "rows": rows}

    # ---- the C3 rule on today's scoring
    good_all = np.sort(np.array([got[u][0] for s in GOOD for u, _ in src[s] if got[u][0] is not None]))
    c3 = next(float(x) for x in np.unique(good_all) if (good_all >= x).mean() <= 0.05)
    J["c3"] = {"today share at 0.662": float((good_all >= .662).mean()), "rule gives": c3, "n": len(good_all),
               "bare tranco at rule": float(np.mean([got[u][0] >= c3 for u, _ in d["good_bare"][GOOD_T]])), "bare tranco now": float(np.mean([got[u][0] >= .662 for u, _ in d["good_bare"][GOOD_T]]))}
    say(f"### The C3 rule on today's scoring\n\nWith www. ignored, 0.662 flags {100 * J['c3']['today share at 0.662']:.2f}% of the {len(good_all)} good validation addresses, not 5%. The same rule run today gives {c3:.3f}, "
        f"and bare Tranco addresses would go from {100 * J['c3']['bare tranco now']:.2f}% to {100 * J['c3']['bare tranco at rule']:.2f}%.\n")

    # ---- option C on paper
    say("### Option C on paper: drop a flag that rests on the URL model alone when the registered domain is in the Tranco top N (not a platform)\n")
    rows = []
    for s, sel in ((GOOD_E + ", with subdomain", sub(GOOD_E)), (GOOD_E + ", no subdomain", [z for z in usable[GOOD_E] if g_of[z[0]] == GROUPS[0]]), *((s, usable[s]) for s in BAD), *((s + ", with subdomain", sub(s)) for s in BAD)):
        now_ = [link(u) for u, _ in sel]
        r = [s, len(sel), sum(now_), sum(model_only(u) for u, _ in sel)]
        for N in (100_000, 1_000_000):
            off = sum(model_only(u) and base[u][0] is not None and base[u][0] <= N and base[u][1] is None for u, _ in sel)
            r.append(f"{off} ({100 * off / len(sel):.1f} points)")
        rows.append(r)
    tab(["addresses", "n", "Link check flags today", "of these, URL model alone", "flags dropped, top 100k", "flags dropped, top 1M"], rows)

    # ---- where the false alarms sit
    say("### Where the false alarms sit\n")
    fl = Counter(r for u, r in sub(GOOD_E) if head(u))
    say(f"The {sum(fl.values())} flagged real good rows with a subdomain sit on {len(fl)} registered domains; the largest: " + ", ".join(f"{a} {k}" for a, k in fl.most_common(6)) + ".\n")
    rows = []
    for name, keep in (("top 10k", lambda u: band(u) == "top 10k"), ("everything else (what a smaller site sees)", lambda u: band(u) != "top 10k")):
        x = [(u, r) for u, r in sub(GOOD_E) if keep(u)]
        z = [u for u, _ in d["good_bare"][GOOD_T] if keep(u)]
        per = {l: 100 * sum(link(E.add_subdomain(u, l)) for u in z) / len(z) for l in LABELS}
        lo, hi = min(per, key=per.get), max(per, key=per.get)
        rows.append([name, *(cell_text([f(u) for u, _ in x], [r for _, r in x]) for _, f in DET), len(z), f"{per[lo]:.1f}% ({lo}.)", f"{per[hi]:.1f}% ({hi}.)"])
    tab(["registered domain", "real good with subdomain, URL head", "same, Link check", "Tranco val domains", "synthetic, Link check, best label", "worst label"], rows)
    tld = lambda u: parse_url(u)[1].rsplit(".", 1)[-1]
    seen = {a for a, _, _ in t["good endings"]["endings with at least 50 good rows"]}
    rows = []
    for name, keep in (("endings with 50 or more good subdomain rows in training: " + ", ".join("." + a for a in sorted(seen)), lambda u: tld(u) in seen), ("every other ending", lambda u: tld(u) not in seen), (".in only", lambda u: tld(u) == "in")):
        z = [u for u, _ in d["good_bare"][GOOD_T] if keep(u)]
        neutral = [l for l in LABELS if l not in ("support", "netbanking")]
        rows.append([name, len(z), f"{100 * sum(map(head, z)) / len(z):.1f}%", f"{100 * sum(head(E.add_subdomain(u, l)) for u in z for l in neutral) / (len(z) * len(neutral)):.1f}%"])
    tab(["Tranco val domains on", "domains", "URL head, bare", "URL head, mean of the 14 labels that touch no word list"], rows)
    rows = []
    for name, keep in (("those seven endings", lambda u: tld(u) in seen), ("of which .com", lambda u: tld(u) == "com"), ("every other ending", lambda u: tld(u) not in seen)):
        g, b = [(u, r) for u, r in sub(GOOD_E) if keep(u)], [(u, r) for u, r in sub(BAD_E) if keep(u)]
        rows.append([name, cell_text([head(u) for u, _ in g], [r for _, r in g]), cell_text([head(u) for u, _ in b], [r for _, r in b]), f"{auroc([got[u][0] for u, _ in b], [got[u][0] for u, _ in g]):.3f}"])
        sg, sbad = np.array([got[u][0] for u, _ in g]), np.array([got[u][0] for u, _ in b])
        c = next(x for x in np.round(np.arange(.662, 1.001, .001), 3) if (sg >= x).sum() <= (sg >= .662).sum() * 2 / 3)
        rows[-1] += [f"{c:.3f}", f"{(sg >= .662).sum()} -> {(sg >= c).sum()}", f"{(sbad >= .662).sum()} -> {(sbad >= c).sum()}"]
        J[f"ending|{name}"] = [len(g), sum(head(u) for u, _ in g), len(b), sum(head(u) for u, _ in b)]
    say("Real ealvaradob validation addresses with a subdomain, URL head, by ending:\n")
    tab(["ending", "good flagged", "bad flagged", "AUROC", "cut-off that removes a third of the good flags here", "good flags then", "bad flags then"], rows)
    com = lambda s: np.array([got[u][0] for u, _ in sub(s) if tld(u) == "com"])
    J["com"] = [len(com(GOOD_E)), len(com(BAD_E)), auroc(com(BAD_E), com(GOOD_E))]
    say(f"Inside .com only (the ending cannot help), validation rows with a subdomain: AUROC {J['com'][2]:.3f} ({J['com'][0]} good, {J['com'][1]} bad).\n")
    say("Bad rows that option C (top 100k) would let through, by domain: " + "; ".join(f"{s}: " + (", ".join(f"{a} {k}" for a, k in Counter(r for u, r in usable[s] if model_only(u) and base[u][0] and base[u][0] <= 100_000 and base[u][1] is None).most_common(8)) or "none") for s in BAD) + ".\n")

    # ---- can the limits be measured
    say("### Can the samples carry the limits?\n")
    rows = []
    for s, x in ((BAD_E, usable[BAD_E]), (BAD_O, usable[BAD_O]), (BAD_U, usable[BAD_U]), ("pooled", pool), ("bad with subdomain, pooled", [z for z in pool if g_of[z[0]] != GROUPS[0]]), (BAD_E + ", with subdomain", sub(BAD_E))):
        gr = [r for _, r in x]
        rows.append([s, len(x), len(set(gr)), *(f"{worst_end_ok([f(u) for u, _ in x], gr):.2f}" for _, f in DET)])
    tab(["bad addresses", "n", "registered domains", "URL head: largest drop that still keeps the worst end at 3.0", "Link check: same"], rows)
    J["power"] = rows
    x = sub(GOOD_E)
    say("If one third of the flagged good rows with a subdomain lost their flag (whole domains at random, 40 draws), the 95% interval of the change would typically be:\n")
    tab(["detector", "flagged now", "registered domains with a flag", "typical change, points", "typical interval, points"], [[n, sum(f(u) for u, _ in x), len({r for u, r in x if f(u)}), *third_fall([f(u) for u, _ in x], [r for _, r in x])] for n, f in DET])
    out = {"tables": J, "provenance": d["provenance"], "sample": d["sample"]}
    (work / "tables.json").write_text(json.dumps(out, indent=1))

    say("### 2.1 Training rows (counting only)\n")
    tab(["source", "class", "subdomain (www ignored)", "rows", "registered domains"], t["counts"])
    say(f"With a subdomain: {t['sub']}. Domains above 2% of a class: " + "; ".join(f"{c}: " + (", ".join(f"{a} {k} rows ({100 * p:.1f}%)" for a, k, p in v) or "none") for c, v in t["big domains"].items()) + ".\n")
    say("### 2.2 Each feature on its own, training rows with a subdomain\n")
    fmt = lambda f, v: [f, f"{v[0]:.3f}", f"{v[1]:.3f}", f"{v[2]:.2f}", f"{v[3]:.2f}"]
    order = lambda dd: sorted(dd.items(), key=lambda kv: -abs(kv[1][0] - .5))
    tab(["feature", "AUROC, per row", "AUROC, each domain counts once", "median good", "median bad"], [fmt(f, v) for f, v in order(t["auroc"])])
    say("Possible new features on the subdomain part only (no model uses them):\n")
    tab(["possible feature", "AUROC, per row", "AUROC, each domain counts once", "median good", "median bad"], [fmt(f, v) for f, v in order(t["auroc_new"])])
    tab(["ending", "good rows", "bad rows"], t["tld"])
    ge = t["good endings"]
    say(f"Good rows with a subdomain by ending: {ge['endings with at least 50 good rows']} (ending, good, bad) are the only endings with 50 or more. `.in`: {ge['in'][0]} good rows on {ge['in'][2]} domains, {ge['in'][1]} bad. "
        f"{ge['endings with bad rows and no good row']} endings have bad rows with a subdomain and not one good row ({ge['bad rows on them']} bad rows). First label on the common-word list: "
        + ", ".join(f"{c} {a} of {b} ({100 * a / b:.1f}%)" for c, (a, b) in t["common first label"].items()) + f". Hosts that start with a stray quote mark: {t['stray quotes']}.\n")
    say("### 2.3 Feature twins and shared regions\n")
    g_, b_ = t["sub"]["good rows"], t["sub"]["bad rows"]
    tab(["question", "rows", "share"], [["good rows with an exact bad twin (all 18 features)", t["twins"]["good with a bad twin"], f"{100 * t['twins']['good with a bad twin'] / g_:.1f}%"],
                                        ["bad rows with an exact good twin", t["twins"]["bad with a good twin"], f"{100 * t['twins']['bad with a good twin'] / b_:.1f}%"],
                                        ["good rows with a bad twin on the 15 whole-number features", t["twins_int"]["good with a bad twin"], f"{100 * t['twins_int']['good with a bad twin'] / g_:.1f}%"],
                                        *([k, v, f"{100 * v / (g_ if k.startswith('good') else b_):.1f}%"] for k, v in t["cells"].items() if k != "cells")])
    tab(["test label", "good training rows that start with it", "bad training rows that start with it"], [[a + ".", b, c] for a, b, c, _ in t["test labels in training"]])
    say("Most common first labels: " + "; ".join(f"{c}: " + ", ".join(f"{a} {k}" for a, k in v) for c, v in t["first labels"].items()) + ".\n")
    say("### 3 Local supply and filters\n")
    say(f"Good training rows dropped as domain_conflict: {t['conflict good']}\n")
    n_reg, n_tenth = t["tranco entries that are registered domains"]
    say(f"Of every 10th entry of the local Tranco list, {n_reg:,} of {n_tenth:,} are plain registered domains, so the file on disk holds no usable subdomains.\n")
    tab(["filter, in this order", "left"], t["filter steps"])
    g0, b0, gs0, bs0 = 31517, 14306, t["sub"]["good rows"], t["sub"]["bad rows"]
    assert t["train rows"] == g0 + b0
    m0, mx = t["tld mix"]["training good, with subdomain"], t["tld mix"]["local Tranco after the filters (proxy for a popular-site list)"]
    rows = [[f"{n:,}", f"{g0 + n:,} / {b0:,}", f"{100 * (g0 + n) / (g0 + b0 + n):.1f}%", f"{100 * (gs0 + n) / (g0 + n):.1f}%", f"{100 * bs0 / b0:.1f}%", *(f"{100 * (gs0 * m0[k] + n * mx[k]) / (gs0 + n):.1f}%" for k in ("com", "edu", "ru", "de", "in", "top"))] for n in (0, 4500, 14500)]
    say("Rows to add, arithmetic only (endings of the added rows assumed as in the last row of the next table):\n")
    tab(["good rows added", "good / bad training rows", "good share", "good rows with a subdomain", "bad rows with a subdomain", *("good subdomain rows on ." + k for k in ("com", "edu", "ru", "de", "in", "top"))], rows)
    keys = list(next(iter(t["tld mix"].values())))
    tab(["share of rows by ending", *("." + k for k in keys)], [[n, *(f"{100 * v[k]:.1f}%" for k in keys)] for n, v in t["tld mix"].items()])
    (work / "tables.md").write_text("\n".join(L))
    print("tables written:", work / "tables.md")


def published_rows():
    """{label: {source: [head count, link count]}} read from the table 'Other subdomains on good addresses' of reports/url_www_v1.md."""
    import re
    out = {}
    for line in (ROOT / "reports/url_www_v1.md").read_text(encoding="utf-8").splitlines():
        c = [x.strip() for x in line.strip("|").split("|")]
        if len(c) == 5 and c[0].rstrip(".") in OLD_LABELS:
            k = [int(re.match(r"(\d+)/", x).group(1)) for x in c[1:]]
            out[c[0].rstrip(".")] = {GOOD_T: k[:2], GOOD_E: k[2:]}
    assert set(out) == set(OLD_LABELS)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--part", choices=("links", "train", "tables"), required=True)
    ap.add_argument("--work", type=Path, required=True, help="folder for the intermediate files (outside the repo)")
    a = ap.parse_args()
    a.work.mkdir(parents=True, exist_ok=True)
    {"links": part_links, "train": part_train, "tables": part_tables}[a.part](a.work)


if __name__ == "__main__":
    main()
