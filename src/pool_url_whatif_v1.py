"""Report-only what-if: the router on the real phone pool with the URL model allowed to flag more.

Pre-registration: reports/pool_url_whatif_v1_prereg.md (committed before the pool was opened). Nothing here ships.
  S0  the shipped router
  S1  D45 fix 1 off (router.overrule_url_model replaced by a no-op, in this process only)
  S2  S1 and the URL model's flag threshold set to the model file's own value (0.537)

  .venv/bin/python src/pool_url_whatif_v1.py --selftest   (loads the models, runs invented messages, never opens the pool)
  .venv/bin/python src/pool_url_whatif_v1.py --run        (once: a second run is refused)

Per-row levels stay in the git-ignored private folder OUT; the report holds numbers only. Offline: network calls and any
open under data/real/ are blocked and counted. The shield modules are imported inside functions, so that importing this file
changes no setting.
"""
import argparse
import contextlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).absolute().parents[1]
sys.path[:0] = [str(ROOT / "src")]

import numpy as np  # noqa: E402

import pool_cv_roberta_v1 as P  # noqa: E402  (cohort, groups, bootstrap weights, pool SHA; never its realguard check)

require = P.require

OUT = ROOT / "data/collected/phones/experiments/pool_url_whatif_v1"
REPORT = ROOT / "reports/pool_url_whatif_v1.md"
PREREG = "reports/pool_url_whatif_v1_prereg.md"
PREREG_COMMIT = "fd40af7"
SELF = ["src/pool_url_whatif_v1.py", "tests/test_pool_url_whatif_v1.py"]
FROZEN_COMMIT = "2e4c1fb"
FROZEN_PATHS = ["src/shield", "src/textprep.py", "src/url_features.py", "src/pii.py"]
URL_MODEL_SHA = "a8f6d9ccf7db2a23cc4b89c66733351d0672c4d526ce59af039a5e4c4fd1ae76"
MANIFEST_SHA = "1a981a0d3f8ccafaa184cfe7bef922c51cf46f9ddeb1d94b16322aba97ab0713"

# name -> (D45 fix 1 on, URL flag threshold: None = shipped, "bundle" = the model file's own)
SETTINGS = {"S0": (True, None), "S1": (False, None), "S2": (False, "bundle")}
SCORE_TOL, DISAGREE_MAX = 0.002, 3
BAND = dict(recall=(0.39, 0.60), fa=(0.05, 0.18))
FA_RISE_MAX = 0.05
METRICS = ("recall", "FA", "precision", "F1", "likely_recall", "likely_FA")
KINDS = ("model >= 0.662", "model 0.537 to 0.662", "model below 0.537", "shortener", "free hosting", "model link not scored")
ASSOC = ("Text-associated only", "Rule-associated", "Link-associated", "Rule-and-link-associated", "Other/unresolved")
LABELS = ((1, "scam"), (0, "genuine"))


# ------------------------------------------------------------------ offline and data/real guard
REAL_DIR = os.path.realpath(ROOT / "data" / "real").lower()
NET_EVENTS = {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto", "socket.sendmsg"}
ATTEMPTS = {"network": 0, "data_real": 0}


def forbidden(event, args):
    """"network", "data_real" or None: what an audit event tries to do."""
    if event in NET_EVENTS:
        return "network"
    if event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, os.PathLike)):
        path = os.path.realpath(os.fsdecode(args[0])).lower()
        if path == REAL_DIR or path.startswith(REAL_DIR + os.sep):
            return "data_real"
    return None


def install_guard():
    """Permanent for this process: only main() calls it."""
    def hook(event, args):
        kind = forbidden(event, args)
        if kind:
            ATTEMPTS[kind] += 1
            raise PermissionError(kind)
    sys.addaudithook(hook)


# ------------------------------------------------------------------ settings and one message
class Once:
    """The text head, scoring each prepared message one time: S0, S1 and S2 then differ only on the link side."""

    def __init__(self, head):
        self.head, self.cache = head, {}
        self.mask_version, self.thresholds, self.meter_ends = head.mask_version, head.thresholds, getattr(head, "meter_ends", None)

    def score(self, text):
        if text not in self.cache:
            self.cache[text] = self.head.score(text)
        return self.cache[text]

    def explain(self, text, k=8):
        return []


@contextlib.contextmanager
def setting(name, url_model):
    """Applies one setting in this process and always puts the shipped values back."""
    from shield.core import router
    d45_on, threshold = SETTINGS[name]
    rule, t_flag = router.overrule_url_model, url_model.t_flag
    try:
        if not d45_on:
            router.overrule_url_model = lambda r: None
        if threshold == "bundle":
            url_model.t_flag = url_model.t_bundle
        yield
    finally:
        router.overrule_url_model, url_model.t_flag = rule, t_flag


def observe(text, text_model, url_model):
    """One message through the router, offline, no sender. Keeps levels, scores and kinds only: no text, no link."""
    from shield.contracts import Level
    from shield.core import router
    from shield.core.report import to_report
    r = router.analyse(text, text_model, url_model, live=False)
    require(r["level"] in (None, 0, 1, 2), "unexpected router level")
    report = to_report(text, r, input="message")
    ids = {e.id for part in [report, *report.children] for e in part.evidence}
    return dict(level=r["level"], text_score=r["text_score"], text_level=r["text_level"],
                rule=bool(r["cred_request"] or r["pin_to_receive"] or r["invest_rules"] or r["shop_rules"]),
                adverse_rule=any(i.startswith("rule.") and i != "rule.safety_advice" for i in ids),
                text_evidence="model.text" in ids,
                flagged_link=any(c.level in (Level.SUSPICIOUS, Level.LIKELY_SCAM) for c in report.children),
                links=[dict(kind=l["kind"], score=l["score"]) for l in r["links"]])


def flagged(rows):
    return np.asarray([o["level"] is not None and o["level"] >= 1 for o in rows], dtype=bool)


def likely(rows):
    return np.asarray([o["level"] == 2 for o in rows], dtype=bool)


# ------------------------------------------------------------------ S0 checks and descriptive counts
def harness_checks(s0, y, a0):
    """Prereg section 6, checks 1 and 2."""
    y, a0 = np.asarray(y), np.asarray(a0, dtype=float)
    require(len(s0) == len(y) == len(a0), "row counts differ")
    scored = [i for i, o in enumerate(s0) if o["text_score"] is not None]
    require(scored, "the text head read no row")
    diff = [abs(s0[i]["text_score"] - a0[i]) for i in scored]
    disagree = sum((s0[i]["text_level"] >= 1) != bool(a0[i] >= P.SHIPPED_CUT) for i in scored)
    tp, fp, tn, fn = P.counts(y, flagged(s0), np.ones(len(y)))
    recall, fa = tp / (tp + fn), fp / (fp + tn)
    out = dict(rows=len(y), text_scored=len(scored), max_score_diff=float(max(diff)), rows_over_tolerance=int(sum(d > SCORE_TOL for d in diff)),
               level_disagreements=int(disagree), recall=float(recall), fa=float(fa))
    out["score_ok"] = out["rows_over_tolerance"] == 0 and out["level_disagreements"] <= DISAGREE_MAX
    out["band_ok"] = bool(BAND["recall"][0] <= recall <= BAND["recall"][1] and BAND["fa"][0] <= fa <= BAND["fa"][1])
    out["ok"] = bool(out["score_ok"] and out["band_ok"])
    return out


def link_kind(links):
    """The first of KINDS that applies to any link of one message (prereg section 7)."""
    found = set()
    for l in links:
        if l["kind"] == "shortener":
            found.add("shortener")
        elif l["kind"] == "free":
            found.add("free hosting")
        elif l["score"] is None:
            found.add("model link not scored")
        elif l["score"] >= 0.662:
            found.add("model >= 0.662")
        elif l["score"] >= 0.537:
            found.add("model 0.537 to 0.662")
        else:
            found.add("model below 0.537")
    return next(k for k in KINDS if k in found)


def headroom(s0, y):
    out = {}
    for label, name in LABELS:
        rows = [o for o, v in zip(s0, y) if v == label]
        linked = [o for o in rows if o["links"]]
        c = dict(messages=len(rows), with_link=len(linked), by_text=0, by_rule=0, by_link=0, not_flagged=0, kinds=dict.fromkeys(KINDS, 0))
        for o in linked:
            if o["level"] is None or o["level"] < 1:
                c["not_flagged"] += 1
                c["kinds"][link_kind(o["links"])] += 1
            elif o["text_level"] is not None and o["text_level"] >= 1:
                c["by_text"] += 1
            elif o["rule"]:
                c["by_rule"] += 1
            else:
                c["by_link"] += 1
        out[name] = c
    return out


def association(o):
    """pool_diagnosis.attribution on one flagged row."""
    rule, link = o["adverse_rule"], o["flagged_link"]
    return ASSOC[3] if rule and link else ASSOC[1] if rule else ASSOC[2] if link else ASSOC[0] if o["text_evidence"] else ASSOC[4]


# ------------------------------------------------------------------ metrics and intervals
def ratio(a, b):
    return float(a / b) if b > 0 else None


def stats(y, flags, strong, w):
    tp, fp, tn, fn = P.counts(y, flags, w)
    ltp, lfp, ltn, lfn = P.counts(y, strong, w)
    return dict(recall=ratio(tp, tp + fn), FA=ratio(fp, fp + tn), precision=ratio(tp, tp + fp), F1=ratio(2 * tp, 2 * tp + fp + fn),
                likely_recall=ratio(ltp, ltp + lfn), likely_FA=ratio(lfp, lfp + ltn))


def new_flags(y, base, flags, w):
    """(how many flags are new against base, how many of them are scams), weighted."""
    new = w * (flags & ~base)
    return float(new.sum()), float(new[y == 1].sum())


def bootstrap(y, groups, flags, strong, reps=P.REPS, seed=P.BOOT_SEED):
    """Paired whole-group bootstrap: every setting is read with the same weights in each draw."""
    y = np.asarray(y)
    ones = np.ones(len(y))
    point = {a: stats(y, flags[a], strong[a], ones) for a in SETTINGS}
    draws = {a: {m: [] for m in METRICS} for a in SETTINGS}
    diffs = {a: {m: [] for m in METRICS} for a in ("S1", "S2")}
    added = {a: [] for a in ("S1", "S2")}
    rng = np.random.default_rng(seed)
    for _ in range(reps):
        w = P.group_weights(groups, rng)
        st = {a: stats(y, flags[a], strong[a], w) for a in SETTINGS}
        for a in SETTINGS:
            for m in METRICS:
                if st[a][m] is not None:
                    draws[a][m].append(st[a][m])
        for a in diffs:
            for m in METRICS:
                if st[a][m] is not None and st["S0"][m] is not None:
                    diffs[a][m].append(st[a][m] - st["S0"][m])
            n, scam = new_flags(y, flags["S0"], flags[a], w)
            if n > 0:
                added[a].append(scam / n)
    newly = {}
    for a in ("S1", "S2"):
        n, scam = new_flags(y, flags["S0"], flags[a], ones)
        newly[a] = dict(n=int(n), scam=int(scam), precision=ratio(scam, n), **P.interval(added[a]))
    return dict(
        point=point,
        ci={a: {m: P.interval(draws[a][m]) for m in METRICS} for a in SETTINGS},
        diff={a: {m: dict(value=(point[a][m] - point["S0"][m]) if point[a][m] is not None and point["S0"][m] is not None else None,
                          **P.interval(diffs[a][m])) for m in METRICS} for a in diffs},
        newly=newly, reps=reps, seed=seed)


def decide(res, a):
    """Prereg section 8."""
    low = res["diff"][a]["F1"]["ci"][0]
    r1, r0 = res["point"][a]["recall"], res["point"]["S0"]["recall"]
    rise = res["diff"][a]["FA"]["value"]
    f1_ok = low is not None and low > 0
    recall_ok = r1 is not None and r0 is not None and r1 >= r0
    fa_ok = rise is not None and rise <= FA_RISE_MAX
    return dict(verdict="worth a fresh-batch test" if f1_ok and recall_ok and fa_ok else "not shown",
                f1_lower_bound_positive=bool(f1_ok), recall_not_below=bool(recall_ok), fa_rise_within=bool(fa_ok))


def analyse(y, groups, rows):
    y = np.asarray(y)
    flags = {a: flagged(rows[a]) for a in SETTINGS}
    strong = {a: likely(rows[a]) for a in SETTINGS}
    require(not (flags["S0"] & ~flags["S1"]).any() and not (flags["S1"] & ~flags["S2"]).any(), "a setting removed a flag")
    res = bootstrap(y, np.asarray(groups), flags, strong)
    res["confusion"] = {a: dict(zip(("TP", "FP", "TN", "FN"), (int(v) for v in P.counts(y, flags[a], np.ones(len(y)))))) for a in SETTINGS}
    s0 = rows["S0"]
    false_alarms = [association(o) for o, v, f in zip(s0, y, flags["S0"]) if v == 0 and f]
    res.update(association={k: false_alarms.count(k) for k in ASSOC}, headroom=headroom(s0, y), rows=int(len(y)), scam=int(y.sum()),
               groups=int(len(set(np.asarray(groups).tolist()))))
    res["decision"] = {a: decide(res, a) for a in ("S1", "S2")}
    return res


# ------------------------------------------------------------------ the experiment
def run_experiment(texts, y, groups, a0, text_model, url_model, out, log=print):
    """S0, then its checks, and only if they pass S1 and S2. Refuses to start when S0 rows are already stored."""
    require(not (out / "s0.json").exists(), "S0 rows already stored: this experiment has run; a rerun needs the owner's OK")
    head = Once(text_model)
    rows = {}
    with setting("S0", url_model):
        rows["S0"] = [observe(t, head, url_model) for t in texts]
    P.dump(out, "s0.json", rows["S0"])
    checks = harness_checks(rows["S0"], y, a0)
    log(json.dumps(dict(stage="S0 checks", **checks)))
    if not checks["ok"]:
        return dict(stopped="an S0 harness check failed; S1 and S2 were not computed", checks=checks)
    for name in ("S1", "S2"):
        with setting(name, url_model):
            rows[name] = [observe(t, head, url_model) for t in texts]
    P.dump(out, "s1_s2.json", dict(S1=rows["S1"], S2=rows["S2"]))
    res = analyse(y, groups, rows)
    res["checks"] = checks
    return res


# ------------------------------------------------------------------ report (numbers only)
def interval_text(c):
    return P.ci(c)


def render(res, meta):
    L = []
    w = L.append
    f = P.f
    w("# Pool what-if: the router with the URL model allowed to flag more (report-only)\n")
    w("Pre-registration: `reports/pool_url_whatif_v1_prereg.md` (commit `%s`, committed %s). Nothing here ships. Numbers only: no message "
      "text, sender, link, domain or group identifier appears below.\n" % (meta["prereg_commit"], meta["prereg_time"]))
    w("Settings: **S0** shipped router. **S1** D45 suppression off. **S2** S1 and URL flag threshold 0.537. Flagged = Suspicious or Likely scam.\n")
    w("## Provenance\n")
    for k, v in meta["provenance"].items():
        w(f"- {k}: {v}")
    w(f"\nPool: {res['rows']} rows, {res['scam']} scam, {res['groups']} merged groups. Bootstrap: {res['reps']} paired whole-group draws, "
      f"seed {res['seed']}, percentile 2.5/97.5.\n")
    c = res["checks"]
    w("## S0 harness checks (all passed)\n")
    w(f"- Text head against the stored RoBERTa pool run, {c['text_scored']} of {c['rows']} rows scored by the router: largest score difference "
      f"{c['max_score_diff']:.4f}; rows above {SCORE_TOL}: {c['rows_over_tolerance']}; level disagreements: {c['level_disagreements']} (limit {DISAGREE_MAX}).")
    w(f"- Band: recall {f(c['recall'])} in {BAND['recall'][0]} to {BAND['recall'][1]}; false-alarm rate {f(c['fa'])} in {BAND['fa'][0]} to {BAND['fa'][1]}.")
    w("- Monotonic: no setting removed a flag.\n")
    h = res["headroom"]
    w("## Link headroom (S0)\n")
    w("| Messages | Scam | Genuine |")
    w("|---|---|---|")
    for key, title in (("messages", "All"), ("with_link", "With at least one link"), ("by_text", "Of those: flagged by the text head"),
                       ("by_rule", "Of those: not by the text head, flagged by a rule"), ("by_link", "Of those: flagged from the link side only"),
                       ("not_flagged", "Of those: not flagged")):
        w(f"| {title} | {h['scam'][key]} | {h['genuine'][key]} |")
    for k in KINDS:
        w(f"| Not flagged, kind of link: {k} | {h['scam']['kinds'][k]} | {h['genuine']['kinds'][k]} |")
    total = sum(res["association"].values())
    w("\n## What S0's false alarms are associated with (co-occurrence, not cause)\n")
    w("| Association | Rows | Share of false alarms |")
    w("|---|---|---|")
    for k in ASSOC:
        w(f"| {k} | {res['association'][k]} | {f(ratio(res['association'][k], total))} |")
    names = dict(recall="Recall", FA="False-alarm rate", precision="Precision", F1="F1", likely_recall="Recall", likely_FA="False-alarm rate")

    def table(metrics):
        w("| Metric | S0 | S1 | S2 |")
        w("|---|---|---|---|")
        for m in metrics:
            w(f"| {names[m]} | " + " | ".join(f"{f(res['point'][a][m])} {interval_text(res['ci'][a][m]['ci'])}" for a in SETTINGS) + " |")

    def differences(metrics):
        w("\n| Difference | S1 minus S0 | S2 minus S0 |")
        w("|---|---|---|")
        for m in metrics:
            w(f"| {names[m]} | " + " | ".join(f"{f(res['diff'][a][m]['value'])} {interval_text(res['diff'][a][m]['ci'])} "
                                              f"(draws {res['diff'][a][m]['valid']})" for a in ("S1", "S2")) + " |")

    w("\n## Results (95% interval in brackets)\n")
    table(("recall", "FA", "precision", "F1"))
    w("| TP / FP / TN / FN | " + " | ".join("{TP} / {FP} / {TN} / {FN}".format(**res["confusion"][a]) for a in SETTINGS) + " |")
    differences(("recall", "FA", "precision", "F1"))
    w("\n## Secondary: Likely scam only\n")
    table(("likely_recall", "likely_FA"))
    differences(("likely_recall", "likely_FA"))
    bar = res["point"]["S0"]["F1"]
    bar = None if bar is None else bar / 2
    w("\n## Newly flagged messages against the F1 / 2 bar\n")
    w(f"Adding flags raises F1 only if their precision is above S0's F1 / 2 = {f(bar)}.\n")
    w("| Setting | Newly flagged | Of them scams | Their precision | Above the bar |")
    w("|---|---|---|---|---|")
    for a in ("S1", "S2"):
        n = res["newly"][a]
        above = "NA" if n["precision"] is None or bar is None else ("yes" if n["precision"] > bar else "no")
        w(f"| {a} | {n['n']} | {n['scam']} | {f(n['precision'])} {interval_text(n['ci'])} | {above} |")
    w("\n## Decision (rule fixed in the pre-registration)\n")
    w(f"A setting is worth a fresh-batch test only if the lower bound of the paired F1 difference is above 0, recall is not below S0's, and the "
      f"false-alarm rate rises by at most {FA_RISE_MAX}.\n")
    for a in ("S1", "S2"):
        d = res["decision"][a]
        w(f"- **{a}: {d['verdict']}.** F1 lower bound above 0: {d['f1_lower_bound_positive']}; recall not below S0: {d['recall_not_below']}; "
          f"false-alarm rise within {FA_RISE_MAX}: {d['fa_rise_within']}.")
    w("\n## Limits (from the pre-registration)\n")
    w("Nothing about new phones or scams outside the pool; 87 scams, one annotator, a pool earlier analyses have seen. No live link checks, "
      "shortener destinations or lists as they were when each message arrived. Nothing about a full-URL model (D8). No shipping decision.")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ guards and I/O (main only)
def check_prereg_and_code():
    blob = P.git("show", f"{PREREG_COMMIT}:{PREREG}")
    require((ROOT / PREREG).read_bytes() == blob, "pre-registration file differs from its committed version")
    require(P.git("status", "--porcelain", "--", *SELF).decode().strip() == "", "script or tests not committed")
    require(all(P.git("ls-files", p).decode().strip() for p in SELF), "script or tests not tracked")
    P.git("diff", "--quiet", FROZEN_COMMIT, "--", *FROZEN_PATHS)   # raises when app code differs
    require(P.git("status", "--porcelain", "--", *FROZEN_PATHS).decode().strip() == "", "app code has uncommitted or new files")
    return dict(prereg_commit=PREREG_COMMIT, prereg_time=P.git("show", "-s", "--format=%cI", PREREG_COMMIT).decode().strip(),
                script_commit=P.git("rev-parse", "--short", "HEAD").decode().strip())


def clean_environment():
    """Before any shield import: no SHIELD_* override survives; CPU text head; no Safe Browsing key."""
    for key in [k for k in os.environ if k.startswith("SHIELD_") or k == "SAFE_BROWSING_KEY"]:
        del os.environ[key]
    os.environ["SHIELD_TEXT_DEVICE"] = "cpu"


def load_models():
    """The shipped text and URL heads, with every frozen value asserted."""
    from shield import config
    from shield.links.lexical import load_url_model
    from shield.messages.text_head import load_text_model
    require(config.TEXT_HEAD == "roberta" and config.ROBERTA_DIR == P.BUNDLE, "text head is not the default bundle")
    require(config.URL_ALONE_MAX_LEVEL == 1 and config.URL_FLAG_THRESHOLD == 0.662 and config.ENGLISH_ONLY and config.FOLD_RULES
            and config.INVEST_RULES and config.EXACT_BRAND_CHECK and not config.SAFETY_ADVICE_CAP, "a router setting is not the shipped one")
    require(P.sha256(config.URL_MODEL_PATH) == URL_MODEL_SHA, "URL model changed")
    require(P.sha256(config.LINKLISTS_DIR / "manifest.json") == MANIFEST_SHA, "link lists changed")
    text_model, url_model = load_text_model(), load_url_model()
    require(text_model.device == "cpu" and abs(text_model.T - P.TEMPERATURE) < 1e-12 and abs(text_model.thresholds[0] - P.SHIPPED_CUT) < 1e-12,
            "text calibration is not the one the stored pool run used")
    require(url_model.t_flag == 0.662 and url_model.t_high == 0.903 and url_model.t_bundle == 0.537, "URL thresholds differ")
    return text_model, url_model


INVENTED = ["Your parcel is waiting, confirm the address at http://qvxz-invented-host.com/a today",
            "Lunch is at one, see you there",
            "http://qvxz-invented-host.com/b"]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--selftest", action="store_true")
    mode.add_argument("--run", action="store_true")
    args = ap.parse_args()
    t_start = time.time()
    clean_environment()
    code = check_prereg_and_code() if args.run else None
    install_guard()
    text_model, url_model = load_models()
    for name in SETTINGS:                                  # the whole path, on invented messages, before the pool is touched
        with setting(name, url_model):
            for text in INVENTED:
                observe(text, text_model, url_model)
    require(not any(ATTEMPTS.values()), "a blocked access was attempted during start-up")
    if args.selftest:
        print(json.dumps(dict(stage="selftest", ok=True, attempts=ATTEMPTS)), flush=True)
        return 0

    from shield import config
    from shield.links.lists import load_lists
    require(not REPORT.exists(), "the report exists: this experiment has run")
    first_access = P.utc()                                 # logged before anything opens the pool
    OUT.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not (OUT / "s0.json").exists(), "this experiment already ran; a rerun needs the owner's OK")
    print(json.dumps(dict(stage="start", first_pool_access=first_access)), flush=True)
    require(P.sha256(P.POOL) == P.POOL_SHA, "pool.csv SHA-256 differs from the frozen value: stopping")
    rows = P.read_pool()
    y, merged, _ = P.check_cohort(rows)
    a0_path = P.OUT / "a0_scores.json"
    a0 = json.loads(a0_path.read_text())
    res = run_experiment([r["text"] for r in rows], y, merged, a0, text_model, url_model, OUT, log=lambda m: print(m, flush=True))
    require(not any(ATTEMPTS.values()), "a blocked access was attempted")
    if "stopped" in res:
        print(json.dumps(dict(stage="stopped", why=res["stopped"])), flush=True)
        return 3
    from importlib.metadata import version
    lists = {k: v or "used" for k, v in load_lists().status.items()}
    meta = dict(prereg_commit=code["prereg_commit"], prereg_time=code["prereg_time"], provenance={
        "script and tests committed at": code["script_commit"],
        "first pool access (UTC, logged before pool.csv was opened)": first_access,
        "assertions passed": "pool SHA-256 equals the frozen value; cohort, groups and composition equal the frozen chain; app code equals "
                             f"{FROZEN_COMMIT}; URL model and link-list manifest hashes equal the registered ones",
        "text head": config.model_versions()["text"] + " (CPU)",
        "stored A0 scores SHA-256": P.sha256(a0_path),
        "link lists": "; ".join(f"{k}: {v}" for k, v in sorted(lists.items())),
        "blocked access attempts": f"network {ATTEMPTS['network']}, data/real {ATTEMPTS['data_real']}",
        "libraries": ", ".join(f"{p} {version(p)}" for p in ("torch", "transformers", "numpy", "scikit-learn")),
        "wall time (s)": f"{time.time() - t_start:.0f}"})
    text = render(res, meta)
    REPORT.write_text(text, encoding="utf-8")
    P.dump(OUT, "run_complete.json", dict(finished=P.utc()))
    print(text, flush=True)
    return 0


if __name__ == "__main__":
    try:
        code_ = main()
    except Exception as e:                                  # never print an exception message: it could echo input
        tb = e.__traceback__
        while tb.tb_next:
            tb = tb.tb_next
        print(json.dumps(dict(stage="blocked", error=type(e).__name__, line=tb.tb_lineno, why=str(e) if isinstance(e, P.CheckError) else "")), flush=True)
        code_ = 1
    sys.exit(code_)
