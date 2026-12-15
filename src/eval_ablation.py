"""Ablation of the message checker and calibration of the text heads, on val only -> reports/ablation_v1.md (README "Evaluation"; BUGS.md
"Rules-only baseline and ablation table not built").

    .venv/bin/python src/eval_ablation.py            # runs the arms not cached yet, then writes the report
    .venv/bin/python src/eval_ablation.py --arms rules_only,fused     # only these arms (each is cached as it finishes)
    .venv/bin/python src/eval_ablation.py --report-only               # rebuild the report from the cached arms

What it reads, and nothing else:
  data/final/messages.csv, streamed; a row whose split (data/final/split_map.csv, splits-v2) is not "val" is skipped before its text is used (rule 1).
  The MuRIL val scores the app's cut-offs were chosen on: reports/eval_preds/muril_len128_20261021T135255Z/predictions_val.csv (column score_mac, the
  Mac re-score; SHA-256 checked against scored.json), calibrated with the bundle's temperature (models/calibration/muril_len128_20261021T135255Z.json).
  So MuRIL is never run here and torch is not needed; models/text_baseline.joblib (the app's TF-IDF head) and models/url_head.joblib are run.
  The offline link lists in data/final/linklists/ (their manifest SHA-256 is recorded in the report). No network: live=False and LIVE_CHECKS off (rule 8).
  data/real/ is never read (rule 12).

Arms (each row gets one level per arm; "flagged" = Suspicious or Likely scam; Can't judge and Promotional count as not flagged):
  rules_only      the hand-written message rules alone: OTP / PIN / CVV request, PIN-to-receive (R2), investment rules A1-A12, shop rules S1 / S2.
  rules_lists     rules_only + the link checks that need no model: offline lists, look-alike and platform rules, gambling lookup (URL model scores 0).
  text_only       the text head alone at its cut-offs, on every row (no prose-word gate, no English-only guard).
  url_only        the link side alone: URL model + link checks + gambling floor; a message without a link is not flagged.
  fused_no_rules  the app without the message rules (text head + link side, the max rule, positives, English-only guard).
  fused           the app as shipped (router.analyse, live=False), MuRIL text head.
  fused_baseline  the app with the TF-IDF head (SHIELD_TEXT_HEAD=baseline).
"""
import argparse, contextlib, csv, hashlib, json, math, sys, time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
csv.field_size_limit(sys.maxsize)

import numpy as np
import pandas as pd

from shield import config
from shield.core import router
from shield.core.verdict import level_of, r3

MESSAGES = ROOT / "data" / "final" / "messages.csv"
SPLIT_MAP = ROOT / "data" / "final" / "split_map.csv"
SPLIT_MAP_SHA256 = "8263df1c304de7154290f57f648387ddc396cab303630753aa40200619bd4e6c"
RUN = "muril_len128_20261021T135255Z"
PREDS = ROOT / "reports" / "eval_preds" / RUN / "predictions_val.csv"
SCORED = ROOT / "reports" / "eval_preds" / RUN / "scored.json"
CALIB = ROOT / "models" / "calibration" / f"{RUN}.json"
LISTS_MANIFEST = ROOT / "data" / "final" / "linklists" / "manifest.json"
OUT_DIR = ROOT / "reports" / "eval_preds" / "ablation_v1"
REPORT = ROOT / "reports" / "ablation_v1.md"
FIGURE = ROOT / "reports" / "figures" / "reliability_val_v1.png"
ARMS = ["rules_only", "rules_lists", "text_only", "url_only", "fused_no_rules", "fused", "fused_baseline"]
CANT, PROMO = -1, 3   # stored level codes: -1 Can't judge (None), 0 No warning signs, 1 Suspicious, 2 Likely scam, 3 Promotional
SEED, BOOT = 20261208, 1000


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def split_rows(path, split, want):
    """Rows of a messages.csv-style file whose frozen split is `want`. Every other row is dropped on its text_hash, before its text is used."""
    with open(path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if split.get(r["text_hash"]) != want:   # test and train rows stop here
                continue
            yield {"text_hash": r["text_hash"], "text": r["text"], "label": int(r["label"]), "source": r["source"],
                   "cluster_id": r["cluster_id"], "language": r["language"]}


def val_rows():
    """The val rows of messages.csv: text, label, source, cluster. A row of any other split is dropped before its text is touched."""
    if "data/real" in str(MESSAGES):
        raise SystemExit("refusing to read data/real/ (rule 12)")
    if sha256(SPLIT_MAP) != SPLIT_MAP_SHA256:
        raise SystemExit("split_map.csv is not splits-v2")
    split = dict(pd.read_csv(SPLIT_MAP, dtype=str).itertuples(index=False, name=None))
    rows = list(split_rows(MESSAGES, split, "val"))
    if len(rows) != 5267:
        raise SystemExit(f"expected the 5,267 val rows of splits-v2, found {len(rows)}")
    return rows


def calibration():
    cal = json.load(open(CALIB))["calibration"]
    return cal["temperature"], (cal["threshold_suspicious"], cal["threshold_likely"])


def muril_scores():
    """Raw (T = 1) MuRIL probabilities per val text_hash, the Mac re-score of the shipped bundle."""
    want = json.load(open(SCORED))["prediction_sha256"]["predictions_val.csv"]
    if sha256(PREDS) != want:
        raise SystemExit("predictions_val.csv does not match scored.json")
    df = pd.read_csv(PREDS, dtype={"text_hash": str})
    return dict(zip(df.text_hash, df.score_mac.astype(float)))


def logit(p):
    p = np.clip(np.asarray(p, dtype=float), 1e-7, 1 - 1e-7)
    return np.log(p / (1 - p))


def calibrate(p, T):
    return 1 / (1 + np.exp(-logit(p) / T))


class CachedMuril:
    """The shipped MuRIL head, replayed from its cached val scores: score() returns sigmoid(logit(p) / T) for the row being analysed."""
    name, mask_version, meter_ends = "MuRIL (cached val scores)", "v2", None
    def __init__(self, raw, T, thresholds):
        self.raw, self.T, self.thresholds, self.current = raw, T, thresholds, None
        cal = json.load(open(CALIB))["calibration"]
        self.meter_ends = (cal["meter_p0"], cal["meter_p100"])
    def score(self, prepared):
        return float(calibrate(self.raw[self.current], self.T))
    def explain(self, prepared, k=14):
        return []


class Never:
    """A text head that never flags (score 0): the arms without a text head."""
    name, mask_version, meter_ends, thresholds = "none", "v2", None, (0.5, 0.9)
    current = None
    def score(self, prepared):
        return 0.0
    def explain(self, prepared, k=14):
        return []


class ZeroUrl:
    """A URL head that scores every link 0: the link checks run, the model adds nothing."""
    t_flag, t_high = 0.5, 0.8
    def score_many(self, urls):
        from url_features import parse_url
        scored = pd.DataFrame({"url": urls, "host": [parse_url(u)[0] for u in urls], "score": [0.0] * len(urls), "level": [0] * len(urls)})
        return scored, pd.DataFrame({"x": range(len(urls))})
    def breakdown(self, row):
        return pd.DataFrame()


@contextlib.contextmanager
def no_message_rules():
    saved = router.cred_requests, router.pin_to_receive, router.shop_rule_hits, config.INVEST_RULES
    router.cred_requests, router.pin_to_receive, router.shop_rule_hits = (lambda t: []), (lambda t: False), (lambda t: [])
    config.INVEST_RULES = False
    try:
        yield
    finally:
        router.cred_requests, router.pin_to_receive, router.shop_rule_hits, config.INVEST_RULES = saved


@contextlib.contextmanager
def no_links():
    saved = router.assess_links
    router.assess_links = lambda urls, url_model, live=False, expand=(), offline_only=False: {"links": [], "url_level": None, "top_score": None,
                                                                                         "breakdown": None, "notes": []}
    try:
        yield
    finally:
        router.assess_links = saved


def causes(r, raw, T, thresholds):
    """The parts of router.analyse that raised one message: rule codes, link check flags, the URL model, the gambling floor, the language guard."""
    from shield.links.lexical import load_url_model
    head = CachedMuril(raw, T, thresholds); head.current = r["text_hash"]
    res = router.analyse(r["text"], head, _url_model(load_url_model), live=False)
    out = []
    if res["cred_request"]:
        out.append("rule.otp_request")
    if res["pin_to_receive"]:
        out.append("rule.pin_to_receive")
    out += [f"rule.invest.{h['code']}" for h in res["invest_rules"]]
    out += [f"rule.shop.{h['code']}" for h in res["shop_rules"]]
    for l in res["links"]:
        out += [f"link.flag.{f}" for f in l.get("flags", [])]
        if l.get("gambling"):
            out.append("link.gambling")
        if (l.get("model_level") or 0) >= 1 and l.get("kind") == "model":
            out.append("link.url_model")
        if l.get("kind") not in ("model", None) and (l.get("base_level") or 0) >= 1:
            out.append(f"link.rule.{l['kind']}")
    return sorted(set(out)) or ["other"]


_URLM = []
def _url_model(loader):
    if not _URLM:
        _URLM.append(loader())
    return _URLM[0]


def code(level):
    return CANT if level is None else PROMO if level == "promotional" else int(level)


def run_arm(arm, rows, raw, T, thresholds):
    from shield.links.lexical import load_url_model
    out = []
    if arm == "text_only":
        for r in rows:
            out.append(level_of(r3(float(calibrate(raw[r["text_hash"]], T))), *thresholds))
        return out
    head, urlm, ctx = CachedMuril(raw, T, thresholds), None, contextlib.nullcontext()
    if arm == "fused_baseline":
        from shield.messages.text_head import load_baseline
        head = load_baseline()
    if arm in ("rules_only", "rules_lists", "url_only"):
        head = Never()
    if arm in ("rules_lists", "url_only", "fused", "fused_no_rules", "fused_baseline"):
        urlm = ZeroUrl() if arm == "rules_lists" else load_url_model()
    if arm == "rules_only":
        ctx = no_links()
    elif arm in ("url_only", "fused_no_rules"):
        ctx = no_message_rules()
    with ctx:
        for r in rows:
            head.current = r["text_hash"]
            res = router.analyse(r["text"], head, urlm, live=False)
            out.append(code(res["level"]))
    return out


def counts(y, flag):
    tp = int(((flag == 1) & (y == 1)).sum()); fp = int(((flag == 1) & (y == 0)).sum()); fn = int(((flag == 0) & (y == 1)).sum())
    return tp, fp, fn


def f1(tp, fp, fn):
    return 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else float("nan")


def metrics(y, levels, at=1):
    flag = np.isin(levels, [1, 2]).astype(int) if at == 1 else (levels == 2).astype(int)
    tp, fp, fn = counts(y, flag)
    neg = int((y == 0).sum())
    return {"f1": f1(tp, fp, fn), "precision": tp / (tp + fp) if tp + fp else float("nan"), "recall": tp / (tp + fn) if tp + fn else float("nan"),
            "false_alarm": fp / neg if neg else float("nan"), "tp": tp, "fp": fp, "fn": fn, "flagged": int(flag.sum())}


def cluster_ci(y, levels, clusters, at=1):
    """95% interval of F1 by a cluster bootstrap (near-duplicates move together, as in the splits)."""
    rng = np.random.default_rng(SEED)
    flag = np.isin(levels, [1, 2]).astype(int) if at == 1 else (levels == 2).astype(int)
    ids, inv = np.unique(clusters, return_inverse=True)
    stats = np.zeros((len(ids), 3))
    np.add.at(stats, inv, np.stack([(flag == 1) & (y == 1), (flag == 1) & (y == 0), (flag == 0) & (y == 1)], 1).astype(float))
    vals = []
    for _ in range(BOOT):
        tp, fp, fn = stats[rng.integers(0, len(ids), len(ids))].sum(0)
        vals.append(f1(tp, fp, fn))
    return float(np.nanpercentile(vals, 2.5)), float(np.nanpercentile(vals, 97.5))


def reliability(y, p, bins=10, equal_mass=False):
    """Bins (n, mean score, scam rate) and the expected calibration error: equal-width bins, or equal-mass bins (the scores are bimodal)."""
    p, y = np.asarray(p, float), np.asarray(y, float)
    if equal_mass:
        edges = np.quantile(p, np.linspace(0, 1, bins + 1)); edges[0], edges[-1] = -np.inf, np.inf
    else:
        edges = np.linspace(0, 1, bins + 1); edges[0], edges[-1] = -np.inf, np.inf
    idx = np.clip(np.searchsorted(edges, p, side="right") - 1, 0, bins - 1)
    rows, ece = [], 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            rows.append((b, int(m.sum()), float(p[m].mean()), float(y[m].mean())))
            ece += m.mean() * abs(p[m].mean() - y[m].mean())
    return rows, float(ece)


def fit_T(y, p):
    from scipy.optimize import minimize_scalar
    z = logit(p)
    def nll(logT):
        q = np.clip(1 / (1 + np.exp(-z / math.exp(logT))), 1e-7, 1 - 1e-7)
        return -np.mean(y * np.log(q) + (1 - y) * np.log(1 - q))
    return math.exp(minimize_scalar(nll, bounds=(-3, 3), method="bounded").x)


def crossfit_ece(y, p, clusters):
    """Two-fold cross-fitting on val: T is fitted on the clusters of one half and the ECE is read on the other, so the number is not the
    in-sample ECE of a T fitted on the same rows (reports/calibration_muril_v2.md section 1 is in-sample)."""
    fold = np.array([int(hashlib.sha256(c.encode()).hexdigest(), 16) % 2 for c in clusters])
    out = []
    for k in (0, 1):
        T = fit_T(y[fold != k], p[fold != k])
        out.append((T, reliability(y[fold == k], calibrate(p[fold == k], T))[1], reliability(y[fold == k], calibrate(p[fold == k], T), equal_mass=True)[1],
                    int((fold == k).sum())))
    return out


def plot(y, curves):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    FIGURE.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(5.2, 5.2), dpi=150)
    ax.plot([0, 1], [0, 1], color="#888888", lw=1, ls="--", label="perfect calibration")
    for (name, p), colour, marker in zip(curves, ["#2a6fdb", "#d1495b", "#3a9d5d"], ["o", "s", "^"]):
        rows, ece = reliability(y, p)
        xs, ys, ns = [r[2] for r in rows], [r[3] for r in rows], [r[1] for r in rows]
        ax.plot(xs, ys, marker=marker, color=colour, lw=1.4, label=f"{name} (ECE {ece:.3f})")
        for x, yy, n in zip(xs, ys, ns):
            if n < 20:
                ax.annotate(f"n={n}", (x, yy), textcoords="offset points", xytext=(4, -10), fontsize=6, color=colour)
    ax.set_xlabel("mean predicted scam probability (bin)"); ax.set_ylabel("observed share of scams (bin)")
    ax.set_title("Text heads on val (5,267 messages), 10 equal-width bins", fontsize=9)
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.grid(alpha=0.3); ax.legend(fontsize=7, loc="upper left")
    fig.tight_layout(); fig.savefig(FIGURE); plt.close(fig)


def fmt(x, d=3):
    return "-" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{d}f}"


def write_report(rows, levels, raw, T, thresholds, baseline_p, seconds):
    y = np.array([r["label"] for r in rows]); clusters = np.array([r["cluster_id"] for r in rows])
    src = np.array([r["source"] for r in rows])
    L = [f"# Ablation and calibration on val ({REPORT.stem.split('_')[-1]})", "",
         f"Generated by `python src/eval_ablation.py` on {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}. **Val only** (splits-v2, 5,267 messages: "
         f"{int((y == 0).sum()):,} genuine, {int(y.sum()):,} scam). No test row and nothing under `data/real/` was read; no network call was made. "
         "Nothing here was used to choose a threshold, rule or model.", "",
         "Inputs: MuRIL is replayed from its cached val scores (`" + str(PREDS.relative_to(ROOT)) + "`, column `score_mac`, SHA-256 checked) with the "
         f"bundle's temperature T = {T:.4f} and cut-offs {thresholds[0]:.4f} / {thresholds[1]:.4f}; the TF-IDF head (`models/text_baseline.joblib`) and the "
         f"URL head (`models/url_head.joblib`) are run. Link lists: `data/final/linklists/manifest.json` SHA-256 `{sha256(LISTS_MANIFEST)[:16]}...`.", "",
         "**Limits.** (1) The stored text is PII-masked, so investment rule A1 (a UPI id with the @valid handle) cannot fire on val, and a phone number or "
         "UPI id reads as a mask token. (2) Val has 0 Hindi / Kannada rows and 81 Hinglish rows (all genuine). (3) T and the cut-offs were fitted on this same "
         "val set, so the in-sample calibration numbers are optimistic; section 3 adds a cross-fitted ECE. (4) The real-phone test (`reports/real_eval_v1.md`, "
         "F1 0.224) shows that val numbers overstate real-world performance by a wide margin; this table compares parts of the system, it does not "
         "measure the product." + ("" if REPORT.stem.endswith("v1") else
         " (5) **This version is after the 2026-12-08 false-alarm fixes, which were chosen by reading the v1 results on this same val set** "
         "(`reports/ablation_v1.md`), so its gain over v1 is optimistic; it needs fresh data before it is claimed."), "",
         "## 1. Ablation (flagged = Suspicious or Likely scam)", "",
         "| arm | what it uses | F1 | 95% CI (cluster bootstrap) | precision | recall | false alarms on genuine | flagged | Can't judge |",
         "|---|---|---|---|---|---|---|---|---|"]
    what = {"rules_only": "message rules only (OTP / PIN / CVV, R2, A1-A12, shop S1 / S2)",
            "rules_lists": "message rules + link checks without a model (lists, look-alikes, platforms, gambling)",
            "text_only": "MuRIL text head alone at its cut-offs", "url_only": "link side alone (URL model + link checks)",
            "fused_no_rules": "MuRIL + link side, no message rules", "fused": "**the app as shipped** (MuRIL + links + rules)",
            "fused_baseline": "the app with the TF-IDF head"}
    for arm in ARMS:
        if arm not in levels:
            continue
        lv = np.array(levels[arm]); m = metrics(y, lv); lo, hi = cluster_ci(y, lv, clusters)
        L.append(f"| `{arm}` | {what[arm]} | {fmt(m['f1'])} | {fmt(lo)}-{fmt(hi)} | {fmt(m['precision'])} | {fmt(m['recall'])} | "
                 f"{m['false_alarm']:.2%} ({m['fp']}) | {m['flagged']:,} | {int((lv == CANT).sum()):,} |")
    L += ["", "Same arms, Likely scam only:", "", "| arm | F1 | precision | recall | false alarms on genuine |", "|---|---|---|---|---|"]
    for arm in ARMS:
        if arm in levels:
            m = metrics(y, np.array(levels[arm]), at=2)
            L.append(f"| `{arm}` | {fmt(m['f1'])} | {fmt(m['precision'])} | {fmt(m['recall'])} | {m['false_alarm']:.2%} ({m['fp']}) |")
    if "fused" in levels and "fused_no_rules" in levels:
        a, b = np.isin(levels["fused"], [1, 2]), np.isin(levels["fused_no_rules"], [1, 2])
        L += ["", f"What the message rules add to the app: {int((a & ~b & (y == 1)).sum())} scams flagged only because of a rule, "
              f"{int((a & ~b & (y == 0)).sum())} genuine messages flagged only because of a rule."]
    if "fused" in levels and "text_only" in levels:
        a, b = np.isin(levels["fused"], [1, 2]), np.isin(levels["text_only"], [1, 2])
        L += [f"App vs text head alone: the app flags {int((a & ~b & (y == 1)).sum())} scams the text head misses and misses "
              f"{int((~a & b & (y == 1)).sum())} it catches; it adds {int((a & ~b & (y == 0)).sum())} and removes {int((~a & b & (y == 0)).sum())} false alarms. "
              "Misses against the text head come from the prose-word gate (a bare link gets no text score), the English-only guard and the link positives (D23 P1 / P2)."]
    if "fused" in levels and "text_only" in levels:
        extra = [r for r, f, t, lab in zip(rows, levels["fused"], levels["text_only"], y) if f in (1, 2) and t not in (1, 2) and lab == 0]
        cause = Counter(c for r in extra for c in causes(r, raw, T, thresholds))
        L += ["", f"Why the app flags the {len(extra)} genuine val messages that the text head alone leaves unflagged (a message can have several causes; "
              "codes only, no text):", "", "| cause | genuine messages |", "|---|---|"]
        L += [f"| `{c}` | {n} |" for c, n in cause.most_common()]
    if "url_only" in levels:
        has_link = np.array([bool(router.extract_urls(r["text"], router.MAX_URLS)) for r in rows])
        m = metrics(y[has_link], np.array(levels["url_only"])[has_link])
        L += ["", f"Link side on the {int(has_link.sum()):,} val messages that contain a link ({int(y[has_link].sum()):,} scam): F1 {fmt(m['f1'])}, "
              f"precision {fmt(m['precision'])}, recall {fmt(m['recall'])}, false alarms {m['false_alarm']:.2%} ({m['fp']})."]
    L += ["", "## 2. Per source (F1 at Suspicious, flagged / rows)", "",
          "| source | rows | scam | " + " | ".join(f"`{a}`" for a in ARMS if a in levels) + " |", "|---|---|---|" + "---|" * sum(a in levels for a in ARMS)]
    for s in sorted(set(src), key=lambda s: -int((src == s).sum())):
        m_ = src == s
        cells = []
        for arm in ARMS:
            if arm in levels:
                mm = metrics(y[m_], np.array(levels[arm])[m_])
                cells.append(fmt(mm["f1"]) if y[m_].sum() and (y[m_] == 0).sum() else f"fa {mm['false_alarm']:.1%}" if not y[m_].sum() else f"rec {fmt(mm['recall'])}")
        L.append(f"| {s} | {int(m_.sum()):,} | {int(y[m_].sum()):,} | " + " | ".join(cells) + " |")
    L += ["", "A source with only genuine rows shows its false-alarm rate (`fa`), one with only scams its recall (`rec`).", ""]
    # 3. calibration
    p_raw = np.array([raw[r["text_hash"]] for r in rows]); p_cal = calibrate(p_raw, T)
    L += ["## 3. Calibration of the text heads", "", f"![Reliability diagram]({FIGURE.relative_to(REPORT.parent)})", "",
          "| text head | Brier | ECE, 10 equal-width bins | ECE, 10 equal-mass bins |", "|---|---|---|---|"]
    for name, p in [("MuRIL raw (T = 1)", p_raw), (f"MuRIL calibrated (T = {T:.3f}, fitted on this val)", p_cal), ("TF-IDF head (app joblib, no temperature)", baseline_p)]:
        L.append(f"| {name} | {np.mean((p - y) ** 2):.4f} | {reliability(y, p)[1]:.4f} | {reliability(y, p, equal_mass=True)[1]:.4f} |")
    cf = crossfit_ece(y, p_raw, clusters)
    L += ["", "Cross-fitted (T fitted on one half of the val clusters, ECE read on the other half):", "",
          "| held-out half | rows | T fitted on the other half | ECE, equal-width | ECE, equal-mass |", "|---|---|---|---|---|"]
    for k, (Tk, e1, e2, n) in enumerate(cf):
        L.append(f"| {k} | {n:,} | {Tk:.3f} | {e1:.4f} | {e2:.4f} |")
    L.append(f"| mean | | | {np.mean([c[1] for c in cf]):.4f} | {np.mean([c[2] for c in cf]):.4f} |")
    L += ["", "Reliability, MuRIL calibrated, 10 equal-width bins:", "", "| bin | rows | mean score | scam share |", "|---|---|---|---|"]
    for b, n, ms, sr in reliability(y, p_cal)[0]:
        L.append(f"| {b / 10:.1f}-{(b + 1) / 10:.1f} | {n:,} | {ms:.3f} | {sr:.3f} |")
    L += ["", "The scores are bimodal: almost every message sits below 0.1 or above 0.9, so the equal-width ECE mostly measures the two end bins. "
          "The equal-mass version spreads the bins over the rows. The risk meter shown in the app is a warning-sign meter, not a probability (D24).", "",
          "## 4. Reproduce", "", "```", ".venv/bin/python src/eval_ablation.py --report-only   # from the cached arms in reports/eval_preds/ablation_v1/",
          ".venv/bin/python src/eval_ablation.py --force          # re-run every arm (about " + f"{max(1, round(seconds / 60))}" + " min here)", "```", ""]
    REPORT.write_text("\n".join(L))
    plot(y, [("MuRIL raw", p_raw), ("MuRIL calibrated", p_cal), ("TF-IDF head", baseline_p)])


def baseline_probs(rows):
    from shield.messages.text_head import load_baseline
    from textprep import model_text
    head = load_baseline()
    return np.array([head.score(model_text(r["text"], mask_pii=True)) for r in rows])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--version", default="v1", help="v1 = before the 2026-12-08 false-alarm fixes (kept as the record), v2 = after them")
    a = ap.parse_args()
    config.LIVE_CHECKS = False   # rule 8: nothing in this script may reach the network (set here, not at import, so importing it changes nothing)
    global OUT_DIR, REPORT, FIGURE
    OUT_DIR = ROOT / "reports" / "eval_preds" / f"ablation_{a.version}"
    REPORT, FIGURE = ROOT / "reports" / f"ablation_{a.version}.md", ROOT / "reports" / "figures" / f"reliability_val_{a.version}.png"
    rows, raw = val_rows(), muril_scores()
    missing = [r["text_hash"] for r in rows if r["text_hash"] not in raw]
    if missing:
        raise SystemExit(f"{len(missing)} val rows have no cached MuRIL score")
    T, thresholds = calibration()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    seconds = 0.0
    if not a.report_only:
        for arm in [x for x in a.arms.split(",") if x]:
            if arm not in ARMS:
                raise SystemExit(f"unknown arm {arm}")
            path = OUT_DIR / f"{arm}.csv"
            if path.exists() and not a.force:
                continue
            t0 = time.time()
            lv = run_arm(arm, rows, raw, T, thresholds)
            seconds += time.time() - t0
            pd.DataFrame({"text_hash": [r["text_hash"] for r in rows], "level": lv}).to_csv(path, index=False)
            print(f"{arm}: {time.time() - t0:.0f} s", flush=True)
    levels = {}
    for arm in ARMS:
        path = OUT_DIR / f"{arm}.csv"
        if path.exists():
            df = pd.read_csv(path, dtype={"text_hash": str})
            if list(df.text_hash) != [r["text_hash"] for r in rows]:
                raise SystemExit(f"{path} is from a different row order; rerun with --force")
            levels[arm] = df.level.tolist()
    bpath = OUT_DIR / "tfidf_val_scores.csv"
    if not bpath.exists() or a.force:
        pd.DataFrame({"text_hash": [r["text_hash"] for r in rows], "score": baseline_probs(rows)}).to_csv(bpath, index=False)
    baseline_p = pd.read_csv(bpath, dtype={"text_hash": str}).score.to_numpy()
    write_report(rows, levels, raw, T, thresholds, baseline_p, seconds)
    print(f"wrote {REPORT.relative_to(ROOT)} ({len(levels)} arms)")


if __name__ == "__main__":
    main()
