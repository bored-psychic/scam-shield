"""The URL model without a leading www label: switch off against switch on (config.URL_STRIP_WWW; report reports/url_www_v1.md).

Same sources, helpers, offline Link check and pinned list clock as src/eval_url_evasion.py. Validation rows and the saved out-of-source files only; the
public TEST split, data/real/ and data/collected/phones/ are not used (an audit hook blocks the last two and every socket call). Addresses are strings.

    export SHIELD_LIVE_CHECKS=0;  .venv/bin/python src/eval_url_www.py --measure core --work DIR    -> DIR/measure_core.json
                                  .venv/bin/python src/eval_url_www.py --measure sub --work DIR     -> DIR/measure_sub.json
    unset SHIELD_LIVE_CHECKS;     [SHIELD_TEXT_HEAD=..] SHIELD_URL_STRIP_WWW=0|1 .venv/bin/python src/eval_url_www.py --rows --work DIR
                                  (six runs: three heads x two switch values)                       -> DIR/rows_<head>_<0|1>.json
    .venv/bin/python src/eval_url_www.py --report --work DIR                                        -> reports/url_www_v1.md

--rows captures the Reports behind the golden and CT08 locks. It records nothing in the lock files."""
import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("OMP_NUM_THREADS", "1")   # one address at a time: more threads only add overhead (the scores do not depend on it)
import eval_url_evasion as E

ROOT = E.ROOT
REPORT = ROOT / "reports/url_www_v1.md"
MAX_FA_RISE, MAX_DROP = 1.0, 2.0     # points, fixed by the owner before the run
TRANCO, EALV_GOOD = "Tranco val benign", "ealvaradob val benign"
BAD = ("ealvaradob val phishing", "OpenPhish 2026-10-05 (all)", "URLhaus 2026-10-05 (malware)")
SUBDOMAINS = ("mail", "blog", "support", "app", "m", "docs", "shop", "news")
WWW_HOST = re.compile(r"^www[1-9]?\.")
HEADS = ("roberta", "muril", "tfidf-lr")


def strips(url):
    """True when the switch changes the host the URL model reads."""
    from url_features import parse_url
    return parse_url(url)[0] != parse_url(url, "strip_www")[0]


# ------------------------------------------------------------------ measurement
WORKERS = 3     # per part; the two parts may run side by side
_CHK = None


def _start_worker():
    global _CHK
    E.install_guard()
    _CHK = E.Checker()


def _link_chunk(job):
    """The Link check of some addresses with the switch off or on: (on, {cache key: result}, blocked attempts of this worker)."""
    from shield import config
    on, urls = job
    with patch.object(config, "URL_STRIP_WWW", on):
        _CHK.cache = {}
        for u in urls:
            _CHK.link(u)
        return on, _CHK.cache, dict(E.ATTEMPTS)


def fill_caches(urls):
    """{switch value: {("l", address): Link check result}}, computed in WORKERS processes. Same calls as Checker.link in one process. An address whose
    host the switch does not change gives the model the same input either way, so its switch-on result is its switch-off result. The Link check extracts
    its links from the text itself (a feed row in stray quotes, "'www.x.com/..", has no www host as a string but does as a link), so both are tested."""
    from textprep import extract_urls
    size, moved = 200, [u for u in urls if strips(u) or any(strips(x) for x in extract_urls(u, 50))]
    jobs = [(on, todo[i:i + size]) for on, todo in ((False, urls), (True, moved)) for i in range(0, len(todo), size)]
    caches = {False: {}, True: {}}
    with ProcessPoolExecutor(WORKERS, mp_context=get_context("spawn"), initializer=_start_worker) as pool:
        for on, got, attempts in pool.map(_link_chunk, jobs):
            assert attempts == {"network": 0, "private_data": 0}, attempts
            caches[on].update(got)
    caches[True] = {**caches[False], **caches[True]}
    return caches


def measure(work, part):
    """part "core": the acceptance limits and the www. rows (about a minute). part "sub": other subdomains on good addresses (report only, slower)."""
    from shield import config
    E.install_guard()
    chk = E.Checker()
    bad, good, _, counts = E.load_sources()
    todo = [u for src in BAD for u, _ in bad[src]] if part == "core" else []
    for src in (TRANCO, EALV_GOOD):
        plain = [u for u, _ in good[src]]
        bare = [u for u in plain if E.add_www(u) is not None]
        todo += plain + [E.add_www(u) for u in bare] if part == "core" else [E.add_subdomain(u, s) for u in bare for s in SUBDOMAINS]
    todo = list(dict.fromkeys(todo))
    caches = fill_caches(todo)
    assert all(len(c) == len(todo) for c in caches.values())

    def flags(urls, on):
        """{"head": [flagged], "link": [flagged]} for the addresses, with the switch off or on."""
        with patch.object(config, "URL_STRIP_WWW", on):
            chk.cache = caches[on]
            h = chk.head(urls)
            return {"head": [h[u][1] >= 1 for u in urls], "link": [chk.link(u)[1] in E.FLAGGED for u in urls]}

    def cell(urls):
        """{head|link: {off, on, lost, gained}} on the same addresses, plus n."""
        off, on = flags(urls, False), flags(urls, True)
        return {"n": len(urls), **{k: {"off": sum(off[k]), "on": sum(on[k]), "lost": sum(b and not a for b, a in zip(off[k], on[k])),
                                       "gained": sum(a and not b for b, a in zip(off[k], on[k]))} for k in ("head", "link")}}

    def with_ci(rows):
        """cell() plus the 95% interval of the change, resampling whole registered domains (E.cluster_diff_ci), in points."""
        urls, groups = [u for u, _ in rows], [g for _, g in rows]
        off, on, c = flags(urls, False), flags(urls, True), cell(urls)
        for k in ("head", "link"):
            c[k]["ci"] = [100 * x for x in E.cluster_diff_ci(off[k], on[k], groups)]
        return c

    def accepted(rows):
        with patch.object(config, "URL_STRIP_WWW", False):
            chk.cache = caches[False]
            return [(u, g) for u, g in rows if chk.link(u)[0] == "ok"]

    if part == "sub":   # every bare good address (the core part's accepted / bare filter keeps the same ones; checked by the report)
        out = {src: {s: cell([E.add_subdomain(u, s) for u, _ in good[src] if E.add_www(u) is not None]) for s in SUBDOMAINS} for src in (TRANCO, EALV_GOOD)}
        assert E.ATTEMPTS == {"network": 0, "private_data": 0}, E.ATTEMPTS
        (work / "measure_sub.json").write_text(json.dumps(out, indent=1))
        return
    out = {"counts": counts, "bad": {}, "bad_all_rows": {}, "bad_www": {}, "good_plain": {}, "good_www": {}, "good_has_www": {}}
    pool = []
    for src in BAD:
        rows_ = accepted(bad[src])
        pool += rows_
        out["bad"][src], out["bad_all_rows"][src] = with_ci(rows_), cell([u for u, _ in bad[src]])
        out["bad_www"][src] = cell([u for u, _ in rows_ if strips(u)])
    out["bad"]["pooled"] = with_ci(pool)
    out["bad_all_rows"]["pooled"] = cell([u for s in BAD for u, _ in bad[s]])
    out["bad_www"]["pooled"] = cell([u for u, _ in pool if strips(u)])
    out["pool_repeats"] = len(pool) - len({u for u, _ in pool})
    for src in (TRANCO, EALV_GOOD):
        urls = [u for u, _ in accepted(good[src])]
        bare = [u for u in urls if E.add_www(u) is not None]     # registered domains without a subdomain, as M3 h1
        out["good_plain"][src] = {"all": cell(urls), "bare": cell(bare)}
        out["good_www"][src] = cell([E.add_www(u) for u in bare])
        out["good_has_www"][src] = cell([u for u in urls if strips(u)])
    out["provenance"] = {"model_sha": E.sha256(ROOT / "models/url_head.joblib"), "t_flag": chk.um.t_flag, "t_high": chk.um.t_high,
                         "lists": chk.list_sha, "clock": chk.pinned.isoformat(), "list_status": chk.list_status, "blocked": dict(E.ATTEMPTS)}
    assert E.ATTEMPTS == {"network": 0, "private_data": 0}, E.ATTEMPTS
    (work / "measure_core.json").write_text(json.dumps(out, indent=1))


# ------------------------------------------------------------------ the Reports behind the locks
def rows(work):
    """The full Reports the golden test captures (its own run, its frozen lists) and the CT08 inputs, for this process's head and switch value."""
    os.chdir(ROOT)
    sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tests" / "golden")]
    E.install_guard()
    import pytest
    from shield import config
    from shield.core.lang import detect_lang
    from shield.core.report import to_report
    from shield.core.router import analyse
    import test_contracts as tc
    tm, um = tc.load_text_model(), tc.load_url_model()
    ct = {}
    for eo in (False, True):
        with patch.object(config, "ENGLISH_ONLY", eo):
            for _, name, text in tc.inputs() + [("probe", n, t) for n, t in tc.PROBES]:
                if eo and detect_lang(text) not in ("en", "unknown"):
                    continue
                ct[f"{'english-only' if eo else 'all languages'}|{name}"] = to_report(text, analyse(text, tm, um)).model_dump(mode="json", exclude={"meta": {"ms"}})
    import email_golden as eg
    code = pytest.main(["-q", "-p", "no:cacheprovider", "-p", "email_golden",
                        "tests/golden/test_email_golden.py::test_non_email_reports_match_pre_email_reference"])
    golden = {f"{g}|{r[-2]}": r[-1] for g, data in eg.cases.items() for r in (data if g == "demo" else data["rows"])}
    assert E.ATTEMPTS == {"network": 0, "private_data": 0}, E.ATTEMPTS
    head, on = config.text_head_choice()[0], int(config.URL_STRIP_WWW)
    (work / f"rows_{head}_{on}.json").write_text(json.dumps({"golden": golden, "ct08": ct, "golden_test_exit": int(code)}, ensure_ascii=False))


def digest(rep):
    """What CT08 locks: level, reasons, advice, risk_score."""
    return hashlib.sha256(json.dumps([rep["level"], rep["reasons"], rep["advice"], rep["risk_score"]], ensure_ascii=False).encode()).hexdigest()


def hosts(rep):
    return [c["link"]["host"] for c in rep["children"] if c.get("link")]


def wording(rep):
    """Every sentence the user can read in a Report, in order: reasons, advice, evidence and facts of the message and of each link. Numbers that are the
    URL model's score live in the children's score field, not here."""
    out = [f"reason: {x}" for x in rep["reasons"]] + [f"advice: {x}" for x in rep["advice"]]
    for r, who in [(rep, "message")] + [(c, "link") for c in rep["children"]]:
        out += [f"{who} evidence: {e['title']}" + (f" ({e['detail']})" if e["detail"] else "") for e in r["evidence"]]
        out += [f"{who} fact: {f}" for f in ((r.get("link") or {}).get("facts") or [])]
    if rep.get("lowered"):
        out.append("lowered: " + rep["lowered"]["text"])
    return out


def changed(off, on, kind):
    """[(id, before Report, after Report)]: golden rows compare the whole Report, CT08 rows only what the lock hashes."""
    assert off[kind].keys() == on[kind].keys()
    same = (lambda a, b: a == b) if kind == "golden" else (lambda a, b: digest(a) == digest(b))
    return [(k, off[kind][k], on[kind][k]) for k in off[kind] if not same(off[kind][k], on[kind][k])]


def row_view(before, after):
    """The before / after of one row: links whose host starts with www, scores, levels, meter, wording lines that differ."""
    kids = [(b, a) for b, a in zip(before["children"], after["children"]) if b != a]
    wb, wa = wording(before), wording(after)
    return {"hosts": [b["link"]["host"] for b, _ in kids], "all_hosts": hosts(before),
            "score": [(b["score"], a["score"]) for b, a in kids], "link_level": [(b["level"], a["level"]) for b, a in kids],
            "level": (before["level"], after["level"]), "risk": (before["risk_score"], after["risk_score"]),
            "gone": sorted((Counter(wb) - Counter(wa)).elements()), "new": sorted((Counter(wa) - Counter(wb)).elements()),
            "reordered": wb != wa and sorted(wb) == sorted(wa)}


# ------------------------------------------------------------------ report (reads only the JSON files in the work folder)
DETECTORS = (("head", "URL head"), ("link", "Link check"))
HEAD_NAMES = {"roberta": "RoBERTa (default)", "muril": "MuRIL", "tfidf-lr": "TF-IDF"}
LEVEL_NAMES = {"no_warning_signs": "No warning signs", "suspicious": "Suspicious", "likely_scam": "Likely scam", "cant_judge": "Can't judge",
               "promotional": "Promotional"}


def points(k, n):
    return 100 * k / n if n else float("nan")


def off_on(c, k):
    """'893/1665 = 53.6336%' for off and on, and the change in points."""
    n, off, on = c["n"], c[k]["off"], c[k]["on"]
    if not n:
        return ["-", "-", "-"]
    return [f"{off}/{n} = {points(off, n):.4f}%", f"{on}/{n} = {points(on, n):.4f}%", f"{points(on - off, n):+.4f}"]


def acceptance(m):
    """[(limit, detector, measured points, max, PASS / FAIL, counts, interval)] on unrounded numbers (exact fractions, compared as integers)."""
    out = []
    plain, www = m["good_plain"][TRANCO]["bare"], m["good_www"][TRANCO]
    assert plain["n"] == www["n"]
    for k, name in DETECTORS:
        n, rise = plain["n"], www[k]["on"] - plain[k]["on"]
        out.append(("(a) false-alarm rise when www. is added, Tranco val", name, 100 * rise / n, MAX_FA_RISE, "PASS" if 100 * rise <= MAX_FA_RISE * n else "FAIL",
                    f"{plain[k]['on']}/{n} -> {www[k]['on']}/{n}", None))
    for src in (*BAD, "pooled"):
        c = m["bad"][src]
        for k, name in DETECTORS:
            n, drop = c["n"], c[k]["off"] - c[k]["on"]
            out.append((f"(b) detection drop, untouched bad addresses, {src}", name, 100 * drop / n, MAX_DROP, "PASS" if 100 * drop <= MAX_DROP * n else "FAIL",
                        f"{c[k]['off']}/{n} -> {c[k]['on']}/{n}", [-x + 0.0 for x in reversed(c[k]["ci"])]))
    return out


def arrow(b, a):
    return f"{b} -> {a}"


def link_words(rep, i):
    """The URL model's sentence for link i, as the user reads it."""
    return next((e["title"] for e in rep["children"][i]["evidence"] if e["id"] in ("model.url", "link.unscored")), "-")


def golden_table(runs):
    """One table for the three heads: asserts that rows, hosts, link scores, link levels and wording agree; the message level and meter are shown per head."""
    ch = {h: {k: (b, a) for k, b, a in changed(*runs[h], "golden")} for h in HEADS}
    first = ch[HEADS[0]]
    views = {h: {k: row_view(*v) for k, v in ch[h].items()} for h in HEADS}
    shared = ("hosts", "score", "link_level", "gone", "new", "reordered")
    for h in HEADS:
        assert list(ch[h]) == list(first) and all(views[h][k][f] == views[HEADS[0]][k][f] for k in first for f in shared), f"{h} differs: use one table per head"
    rows_ = []
    for key, (b, a) in first.items():
        group, name = key.split("|")
        idx = [i for i, (x, y) in enumerate(zip(b["children"], a["children"])) if x != y]
        cell = lambda fn: "<br>".join(fn(i) for i in idx)
        per = {h: (LEVEL_NAMES[views[h][key]["level"][0]], LEVEL_NAMES[views[h][key]["level"][1]], *views[h][key]["risk"]) for h in HEADS}
        def side(j):
            lv = {h: per[h][j] for h in HEADS}
            txt = lv[HEADS[0]] if len(set(lv.values())) == 1 else "; ".join(f"{HEAD_NAMES[h].split(' ')[0]}: {v}" for h, v in lv.items())
            return f"{txt} ({' / '.join(str(per[h][j + 2]) for h in HEADS)})"
        reasons = "reasons unchanged" if b["reasons"] == a["reasons"] else \
            f"reasons before: {'; '.join(b['reasons'])}<br>reasons after: {'; '.join(a['reasons'])}"
        rows_.append([group, name, cell(lambda i: f"`{b['children'][i]['link']['host']}`"),
                      cell(lambda i: arrow(f"{b['children'][i]['score']:.3f}", f"{a['children'][i]['score']:.3f}")),
                      cell(lambda i: arrow(LEVEL_NAMES[b["children"][i]["level"]], LEVEL_NAMES[a["children"][i]["level"]])), side(0), side(1),
                      cell(lambda i: arrow(link_words(b, i), link_words(a, i)) if link_words(b, i) != link_words(a, i) else f"{link_words(b, i)} -> same"),
                      reasons])
    return ch, views, E.md_table(["group", "id", "link host", "URL score, before -> after", "link level, before -> after", "message level (meter) before",
                                  "message level (meter) after", "link wording, before -> after", "message reasons"], rows_)


def report(work):
    load = lambda name: json.loads((work / name).read_text())
    m, sub = load("measure_core.json"), load("measure_sub.json")
    runs = {h: (load(f"rows_{h}_0.json"), load(f"rows_{h}_1.json")) for h in HEADS}
    for h in HEADS:
        assert runs[h][0]["golden_test_exit"] == 0, f"{h}: the golden test must pass with the switch off, or 'before' is not the locked state"
    acc = acceptance(m)
    ch, views, table = golden_table(runs)
    ct = {h: changed(*runs[h], "ct08") for h in HEADS}
    level_changes = sum(v["level"][0] != v["level"][1] for h in HEADS for v in views[h].values()) + sum(b["level"] != a["level"] for h in HEADS for _, b, a in ct[h])
    link_level_changes = sum(x != y for v in views[HEADS[0]].values() for x, y in v["link_level"])
    no_www = [(h, k) for h in HEADS for k, v in views[h].items() if not v["hosts"] or not all(WWW_HOST.match(x) for x in v["hosts"])]
    no_www += [(h, k) for h in HEADS for k, b, _ in ct[h] if not any(WWW_HOST.match(x) for x in hosts(b))]
    first = views[HEADS[0]]
    messages = list(dict.fromkeys(k.split("|")[1] for k in first))
    worded = [k for k, v in first.items() if v["gone"] or v["new"] or v["reordered"]]
    pv = m["provenance"]
    dirty = [l.split(None, 1)[1] for l in E.git("status", "--porcelain").splitlines() if not l.endswith("reports/url_www_v1.md")]
    L = ["# URL model without a leading www label (locks recorded under D63)\n",
         "Generated by `src/eval_url_www.py`. The URL model now reads the host without one leading `www.` (or `www1.` to `www9.`) label. The model file, the "
         "thresholds, the address shown, the blocklists, the brand rules and RDAP are unchanged, and nothing was retrained. "
         "Switch: `SHIELD_URL_STRIP_WWW` (default on, `0` = the old scores). Every address is a string: nothing was opened or resolved.\n",
         f"**Result: {sum(a[4] == 'PASS' for a in acc)} of {len(acc)} acceptance checks pass. Overall level changes in the locked rows: {level_changes}. "
         f"Changed rows without a www. link host: {len(no_www)}.**\n",
         "The 37 changed golden rows below were recorded in the lock file under D63 after this report was generated. This wording was then changed by hand; the script was not rerun, and no number changed.\n",
         "## Acceptance\n",
         f"Limits fixed before the run: (a) at most {MAX_FA_RISE} point, (b) at most {MAX_DROP} points. PASS / FAIL uses the exact counts. (a) compares X with www.X, "
         "both with the switch on. (b) compares the same untouched addresses, switch off against on. The interval is a 95% group bootstrap (registered domains).\n",
         E.md_table(["limit", "detector", "counts", "measured, points", "95% interval", "limit, points", "result"],
                    [[a[0], a[1], a[5], repr(a[2]), "-" if a[6] is None else f"{a[6][0]:.2f} to {a[6][1]:.2f}", a[3], a[4]] for a in acc])]
    e = m["bad"][BAD[0]]
    L += [f"\n**The ealvaradob result is close to the limit.** The measured drop is {points(e['head']['off'] - e['head']['on'], e['n']):.2f} points for both detectors, "
          f"but the interval reaches {-e['head']['ci'][0]:.2f} (URL head) and {-e['link']['ci'][0]:.2f} (Link check), above {MAX_DROP}. The limit is met on this sample; "
          "the sample does not show that the true drop is below it.\n",
          "## What the change fixes\n",
          "Good registered domains with www. added, switch off against on:\n",
          E.md_table(["source", "detector", "without www. (both settings)", "www. added, switch off", "www. added, switch on"],
                     [[src, name, f"{m['good_plain'][src]['bare'][k]['on']}/{c['n']} = {points(m['good_plain'][src]['bare'][k]['on'], c['n']):.4f}%", *off_on(c, k)[:2]]
                      for src, c in m["good_www"].items() for k, name in DETECTORS]),
          "\nGood addresses as they are in the source, switch off against on (ealvaradob has "
          f"{m['good_has_www'][EALV_GOOD]['n']} that already start with www., Tranco has {m['good_has_www'][TRANCO]['n']}):\n",
          E.md_table(["source", "detector", "false alarms, off", "false alarms, on", "change, points"],
                     [[src, name, *off_on(c["all"], k)] for src, c in m["good_plain"].items() for k, name in DETECTORS]),
          "\n## Report only (no limit)\n", "### Bad addresses that start with www.\n",
          E.md_table(["source", "detector", "flagged, off", "flagged, on", "change, points", "lost / gained"],
                     [[src, name, *off_on(c, k), f"{c[k]['lost']} / {c[k]['gained']}"] for src, c in m["bad_www"].items() for k, name in DETECTORS])]
    w = m["bad_www"]["pooled"]
    L += [f"\n**This is the cost.** The old model partly caught these addresses because of the www. label. Pooled, the URL head now flags {points(w['head']['on'], w['n']):.1f}% of them "
          f"instead of {points(w['head']['off'], w['n']):.1f}%, and the Link check {points(w['link']['on'], w['n']):.1f}% instead of {points(w['link']['off'], w['n']):.1f}%. "
          "The rows are picked by the address string itself. Two ealvaradob rows are wrapped in stray quotes, so they are not in this table, but the Link check "
          "still finds the www. link inside them; one of them loses its flag, which is why the ealvaradob row of (b) counts one more loss for the Link check.\n",
          "### Other subdomains on good addresses\n",
          "The switch does not touch these labels, so off and on are the same. The false alarms remain: the model still reads any other subdomain as a sign of phishing.\n",
          E.md_table(["added label", *(f"{'Tranco' if src == TRANCO else 'ealvaradob'}, {name}" for src in sub for _, name in DETECTORS)],
                     [["(none)", *(f"{points(m['good_plain'][src]['bare'][k]['on'], m['good_plain'][src]['bare']['n']):.2f}%" for src in sub for k, _ in DETECTORS)]]
                     + [[s + ".", *(f"{sub[src][s][k]['on']}/{sub[src][s]['n']} = {points(sub[src][s][k]['on'], sub[src][s]['n']):.2f}%" for src in sub for k, _ in DETECTORS)]
                        for s in SUBDOMAINS])]
    assert all(sub[src][s][k]["off"] == sub[src][s][k]["on"] and sub[src][s]["n"] == m["good_plain"][src]["bare"]["n"] for src in sub for s in SUBDOMAINS for k, _ in DETECTORS)
    L += ["\n## Changed golden rows\n",
          "Changed rows per head: " + ", ".join(f"{HEAD_NAMES[h]} {len(ch[h])}" for h in HEADS) + ". \"Before\" is the switch-off run; the golden test passes on it for every "
          f"head, so it is the locked state. **The three heads agree** on the rows, hosts, URL scores, link levels and wording, so there is one table. The message level and the 0-100 meter "
          f"depend on the text head and are given as RoBERTa / MuRIL / TF-IDF. They do not change in any row.\n",
          f"The {len(first)} rows are {len(messages)} different messages: the contract messages appear in both cap groups. Overall level changes: {level_changes}. Link level changes: "
          f"{link_level_changes}. Rows with changed wording: {len(worded)} ({', '.join('`' + k.replace('|', ' / ') + '`' for k in worded)}).\n", table,
          "\n## Changed CT08 rows\n",
          "Changed rows per head: " + ", ".join(f"{HEAD_NAMES[h]} {len(ct[h])}" for h in HEADS) + ".\n"]
    if any(ct.values()):
        L += [E.md_table(["head", "id", "link hosts", "URL scores before", "URL scores after", "level", "reasons before", "reasons after", "also a golden row"],
                         [[HEAD_NAMES[h], k, ", ".join(f"`{x}`" for x in hosts(b)), str([c["score"] for c in b["children"]]), str([c["score"] for c in a["children"]]),
                           arrow(LEVEL_NAMES[b["level"]], LEVEL_NAMES[a["level"]]), "; ".join(b["reasons"]), "; ".join(a["reasons"]), "yes" if k.split("|")[1] in messages else "no"]
                          for h in HEADS for k, b, a in ct[h]])]
    else:
        inner = {h: {k.split("|")[1] for k in runs[h][0]["ct08"] if runs[h][0]["ct08"][k] != runs[h][1]["ct08"][k]} for h in HEADS}
        assert all(v == inner[HEADS[0]] for v in inner.values()) and inner[HEADS[0]] <= set(messages)
        L += [f"No table: there is no changed row. CT08 locks the level, reasons, advice and meter. {len(inner[HEADS[0]])} CT08 messages do get a new URL score on a link, all of them "
              "golden rows above, but nothing CT08 locks changes. So nothing was recorded for CT08.\n"]
    L += ["\n## Provenance\n",
          f"- code at {E.git('rev-parse', '--short', 'HEAD')}, branch {E.git('rev-parse', '--abbrev-ref', 'HEAD')}, with uncommitted changes: {', '.join(dirty) or 'none'}",
          f"- URL model `models/url_head.joblib` SHA-256 {pv['model_sha'][:16]}..., thresholds {pv['t_flag']} / {pv['t_high']}",
          "- link lists (sha256 prefix): " + ", ".join(f"{k} {v}" for k, v in sorted(pv["lists"].items())) + f"; clock pinned to {pv['clock']}",
          f"- the lists are newer than those of `reports/url_evasion_v1.md`, so some Link check numbers differ slightly from it (Tranco with www., switch off: {m['good_www'][TRANCO]['link']['off']} "
          "false alarms here, 274 there). The URL head numbers are the same (474).",
          f"- acceptance and report-only rows: `SHIELD_LIVE_CHECKS=0`; changed rows: `SHIELD_LIVE_CHECKS` unset. Blocked attempts: network {pv['blocked']['network']}, protected folders {pv['blocked']['private_data']}",
          "- data: validation rows of `data/final/urls.csv`, " + f"`{E.OPENPHISH_FILE}`, `{E.URLHAUS_FILE}`. The public TEST split was not scored. As in `eval_url_evasion.py`, "
          "addresses the Link check refuses as not a link are left out (12 of 1,677 ealvaradob phishing rows); keeping them in gives a drop of "
          f"{points(m['bad_all_rows'][BAD[0]]['head']['off'] - m['bad_all_rows'][BAD[0]]['head']['on'], m['bad_all_rows'][BAD[0]]['n']):.4f} (URL head) and "
          f"{points(m['bad_all_rows'][BAD[0]]['link']['off'] - m['bad_all_rows'][BAD[0]]['link']['on'], m['bad_all_rows'][BAD[0]]['n']):.4f} (Link check) points there",
          "\n## Limits\n",
          "- The good www. addresses are made by adding www. to Tranco domains; they are not a sample of real www. pages.",
          "- `src/eval_url_evasion.py` runs only with `SHIELD_URL_STRIP_WWW=0`, because its feature tables call `host_row` without the switch and would still show the www. label. "
          "`reports/url_evasion_v1.md` was not regenerated and describes the old behaviour."]
    REPORT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"wrote {REPORT.relative_to(ROOT)}: level changes {level_changes}, rows without a www. host {len(no_www)}, "
          + ", ".join(f"{h} golden {len(ch[h])} CT08 {len(ct[h])}" for h in HEADS))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    step = ap.add_mutually_exclusive_group(required=True)
    step.add_argument("--measure", choices=("core", "sub"))
    for s in ("rows", "report"):
        step.add_argument("--" + s, action="store_true")
    ap.add_argument("--work", type=Path, required=True, help="folder for the intermediate JSON files (outside the repo)")
    a = ap.parse_args()
    a.work.mkdir(parents=True, exist_ok=True)
    measure(a.work, a.measure) if a.measure else rows(a.work) if a.rows else report(a.work)


if __name__ == "__main__":
    main()
