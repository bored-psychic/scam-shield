"""Offline, exclusive-create relabel experiment; private models never ship.

Interfaces: --preflight, --run (one CPU training pass), --verify.
Reuses fingerprint-checked baseline_retrain_v1 cohorts, duplicate exclusions and
grouped folds. Its audit hook denies network, protected data, and outside writes.
"""
import baseline_retrain_experiment as b
import json
import sys
from build_relabel_dataset import verify as verify_dataset, read_csv, OUTPUT

ROOT = b.ROOT
PRIOR = ROOT / "data/collected/phones/experiments/baseline_retrain_v1"
OUT = ROOT / "data/collected/phones/experiments/relabel_retrain_v1"
REPORT = ROOT / "reports/relabel_retrain_v1.md"
HEADS = ("V0", "V1", "V4", "V5")
METRICS = ("FPR90", "recall", "FPR", "F1", "AUROC")
PREREG = """# Relabel retraining v1

## Pre-registration (written before this experiment scores any model)

V4 passes if its development-pool false-alarm rate at 90% fraud recall is
lower than V1 and the paired 95% whole-group bootstrap interval for
V4 minus V1 excludes zero (upper bound < 0), AND its fraud recall at the
unchanged operating threshold is at least 0.85. No effect-size minimum is added.
Recall is the mean over three seeded evaluations; every seed is also reported.
The fixed threshold is the shipped baseline Suspicious threshold rounded to
three decimals; scores use the existing experiment's Python round to 3 decimals.
The criterion is evaluated on the overall pool. Loan and registered-sender
(dlt_header) effects are reported separately, without selecting a model on them.

V0 = shipped TF-IDF baseline; V1 = current public training rows, original labels;
V4 = identical public rows and recipe, label_v2; V5 = V4 plus each pool training
fold with weight 1 (the existing V2-w1 method). No weight-3 variant is selected.
Five StratifiedGroupKFold folds, seeds 20261106/07/08; groups include transitive
normalized char-5 Jaccard >= 0.70 merges. V1/V4/V5 share the existing experiment's
ordered public cohort with six pool-neighbor public rows removed.

Use 2,000 paired merged-group bootstrap draws, seed 20261110, with the same
draws across heads and CV seeds. Average seed metrics inside each draw; do not
pool repeated rows or evaluate an averaged-score ensemble. FPR90 linearly
interpolates the empirical ROC, entering score ties together; this may not be
an attainable deterministic threshold. Bootstrap intervals condition on fitted
folds and do not include refitting uncertainty. Undefined one-class metrics are
NA and the number of valid draws is reported. All intervals are exploratory.

For public validation, all four heads score the identical val rows against both
original and label_v2 targets. V5 uses one additional all-pool fit, excluding
validation neighbors using the existing dedicated regression cohort. No pool
row is used to train the model that produces its OOF prediction. No threshold
is fitted, no shipped model is replaced, and no test score is produced.

The relabel target definition implies 979 binary changes: 868 promo + 111 genuine;
545 fraud rows retain 1. The requested check of 1,524 binary changes is
incompatible with that definition; the user approved enforcing 979 changes.
All 1,524 rows are audited. The audit CSV
contains no historical text hashes; sampled positional hashes can establish
current CSV/copy/split-map alignment, but cannot prove historical annotation
identity independently. This limitation is not reported as a passed check.

"""


def configure():
    b.OUT, b.REPORT = OUT, REPORT
    priorfiles = [PRIOR / n for n in ("plan.json", "cohorts.json", "folds.json", "run_started.json")]
    b.INPUTS = ["data/collected/phones/pool.csv", "data/collected/phones/pool_scored_v1.csv",
                "data/final/messages.csv", "data/final/split_map.csv",
                "data/final/relabel_v1_sms.csv", str(OUTPUT.relative_to(ROOT)),
                "models/text_baseline.joblib", *[str(p.relative_to(ROOT)) for p in priorfiles]]
    for path in (OUT / "candidate.joblib", OUTPUT):
        assert b.git("check-ignore", "-q", str(path.relative_to(ROOT))).returncode == 0
    b.guard()
    b.libraries()
    global np
    np = b.np


def jread(path):
    return json.loads(path.read_text())


def preflight():
    assert not OUT.exists() and not REPORT.exists()
    OUT.mkdir(mode=0o700, parents=True)
    # Write the decision rule before inspecting input counts or model scores.
    with REPORT.open("x") as stream:
        stream.write(PREREG)
    integrity = verify_dataset()
    prior = jread(PRIOR / "plan.json")
    for n in ("cohorts.json", "folds.json"):
        assert b.sha(PRIOR / n) == prior["private_input_fingerprints"][n]
    assert b.sha(ROOT / "src/baseline_retrain_experiment.py") == jread(PRIOR / "run_started.json")["script_sha"]
    for n in ("data/final/messages.csv", "data/final/split_map.csv", "data/collected/phones/pool.csv",
              "src/textprep.py", "src/pii.py", "src/neardup.py", "models/text_baseline.joblib"):
        assert b.sha(ROOT / n) == prior["fingerprints"][n]
    c, f = jread(PRIOR / "cohorts.json"), jread(PRIOR / "folds.json")
    rows, y, original, _ = b.load_data()
    merged, pairs = b.merge_groups(original, [b.shingles(r["text"]) for r in rows])
    assert merged.tolist() == f["merged"] and pairs == f["pairs"]
    assert y.tolist() == f["y"] and original.tolist() == f["original"]
    assert b.folds(y, merged) == f["assignments"]
    _, public = read_csv(OUTPUT)
    for key, split in (("public", "train"), ("val", "val")):
        ids = c[key + "_ids"]
        assert len(ids) == len(set(ids))
        assert all(public[i]["split"] == split for i in ids)
        assert b.preprocess([public[i]["text"] for i in ids], prior["mask_version"]) == c[key + "_text"]
        assert [int(public[i]["label_orig"]) for i in ids] == c[key + "_y"]
    assert len(c["regression_public_keep"]) == len(c["public_ids"])
    assert len(c["regression_pool_keep"]) == len(rows)
    assert {public[i]["cluster_id"] for i in c["public_ids"]}.isdisjoint(
        {public[i]["cluster_id"] for i in c["val_ids"]})
    assert all(prior["public"][k] == 0 for k in ("validation_pool_exact", "validation_pool_near",
                                                "validation_train_exact", "validation_train_near"))
    import joblib, sklearn, scipy
    tm = joblib.load(ROOT / "models/text_baseline.joblib")
    vec, clf = b.constructors()
    assert tm["vectorizer"].get_params() == vec.get_params()
    assert tm["model"].get_params() == clf.get_params()
    thresholds = [round(float(tm[k]), 3) for k in ("threshold_suspicious", "threshold_likely")]
    assert thresholds == prior["implemented_thresholds"]
    plan = dict(seeds=b.SEEDS, bootstrap_seed=20261110, replicates=2000,
                mask_version=prior["mask_version"], implemented_thresholds=thresholds,
                fingerprints={n: b.sha(ROOT / n) for n in b.INPUTS + [
                    "src/relabel_retrain_experiment.py", "src/build_relabel_dataset.py",
                    "src/baseline_retrain_experiment.py", "src/textprep.py", "src/pii.py", "src/neardup.py"]},
                public=prior["public"], groups=prior["merged"], integrity=integrity,
                versions=dict(python=sys.version.split()[0], numpy=np.__version__,
                              sklearn=sklearn.__version__, scipy=scipy.__version__, joblib=joblib.__version__),
                prereg_sha256=b.sha(REPORT), fits=18)
    b.dump("plan.json", plan, True)
    b.dump("cohorts.json", c, True)
    b.dump("folds.json", f, True)
    b.progress("preflight", completed=1, rows=len(rows))


def frozen(p):
    amendment_path = OUT / "execution_amendment.json"
    amendment = jread(amendment_path) if amendment_path.exists() else None
    if amendment:
        assert amendment["plan_sha256"] == b.sha(OUT / "plan.json")
        assert amendment["old_script_sha256"] == p["fingerprints"]["src/relabel_retrain_experiment.py"]
    for n, h in p["fingerprints"].items():
        if amendment and n == "src/relabel_retrain_experiment.py":
            h = amendment["corrected_script_sha256"]
        assert b.sha(ROOT / n) == h


def evaluate(y, scores, thresholds, w=None):
    ms = [b.metric(y, s, thresholds, w) for s in scores]
    return {k: float(np.mean([m[k] for m in ms])) if all(m[k] is not None for m in ms) else None
            for k in METRICS}


def stats(y, groups, scores, p):
    point = {h: evaluate(y, a, p["implemented_thresholds"]) for h, a in scores.items()}
    draws = {h: {k: [] for k in METRICS} for h in HEADS}
    delta = {h: {k: [] for k in METRICS} for h in ("V4", "V5")}
    unique, inv = np.unique(groups, return_inverse=True)
    rng = np.random.default_rng(p["bootstrap_seed"])
    for _ in range(p["replicates"]):
        w = np.bincount(rng.integers(len(unique), size=len(unique)), minlength=len(unique))[inv]
        m = {h: evaluate(y, a, p["implemented_thresholds"], w) for h, a in scores.items()}
        for h in HEADS:
            for k in METRICS:
                if m[h][k] is not None:
                    draws[h][k].append(m[h][k])
        for h in delta:
            for k in METRICS:
                if m[h][k] is not None and m["V1"][k] is not None:
                    delta[h][k].append(m[h][k] - m["V1"][k])
    def ci(values):
        return dict(ci=np.percentile(values, [2.5, 97.5]).tolist() if values else [None, None],
                    valid=len(values))
    return dict(estimates={h: {k: dict(value=point[h][k], **ci(draws[h][k])) for k in METRICS}
                           for h in HEADS},
                differences={h: {k: dict(value=point[h][k] - point["V1"][k]
                                              if point[h][k] is not None and point["V1"][k] is not None else None,
                                         **ci(delta[h][k])) for k in METRICS} for h in delta})


def pattern(row):
    # Structural patterns contain NO words, numbers, hosts, names or input spans.
    text = row["text"]
    length = len(text)
    return "; ".join(("length=" + ("<80" if length < 80 else "80-159" if length < 160 else "160-319" if length < 320 else ">=320"),
                       "link=" + str(bool(b.re.search(r"https?[:/]|hxxp|www\.|<URL>|\[Link\]", text, b.re.I))).lower(),
                       "digits=" + str(any(c.isdigit() for c in text)).lower(),
                       "masked_fields=" + str(bool(b.re.search(r"<[A-Z_]+>", text))).lower()))


def run(resume_before_fit=False):
    p = b.read("plan.json")
    frozen(p)
    assert b.sha(REPORT) == p["prereg_sha256"]
    if resume_before_fit:
        assert {x.name for x in OUT.iterdir()} == {
            "plan.json", "cohorts.json", "folds.json", "run_started.json", "execution_amendment.json"}
        b.dump("corrected_run_started.json", dict(started=True, no_prior_fits=True), True)
    else:
        b.dump("run_started.json", dict(started=True), True)
    c, f = b.read("cohorts.json"), b.read("folds.json")
    rows, y, _, cache = b.load_data()
    pooltext = b.preprocess([r["text"] for r in rows], p["mask_version"])
    _, public = read_csv(OUTPUT)
    py = np.array(c["public_y"])
    v2y = np.array([int(public[i]["label_v2"]) for i in c["public_ids"]])
    vy2 = np.array([int(public[i]["label_v2"]) for i in c["val_ids"]])
    import joblib
    tm = joblib.load(ROOT / "models/text_baseline.joblib")
    both = pooltext + c["val_text"]
    raw0 = tm["model"].predict_proba(tm["vectorizer"].transform(both))[:, 1]
    cached = np.isfinite(cache["baseline"])
    assert np.array_equal(b.rounded(raw0[:len(y)])[cached], cache["baseline"][cached])
    assert np.isfinite(raw0).all()  # Direct V0 scoring covers missing cache rows.
    records, pool, val = [], {}, {}
    pool["V0"] = np.tile(raw0[:len(y)], (3, 1))
    val["V0"] = raw0[len(y):]
    for h, labels in (("V1", py), ("V4", v2y)):
        raw = b.fit_one(h, c["public_text"], labels, np.ones(len(labels)), both,
                        dict(variant=h, public_rows=len(labels)), records)
        assert np.isfinite(raw).all() and records[-1]["converged"]
        pool[h] = np.tile(raw[:len(y)], (3, 1))
        val[h] = raw[len(y):]
    pool["V5"] = np.full((3, len(y)), np.nan)
    coverage = np.zeros((3, len(y)), dtype=int)
    for si, assignment in enumerate(f["assignments"]):
        a, g = np.array(assignment), np.array(f["merged"])
        for k in range(5):
            tr, te = np.flatnonzero(a != k), np.flatnonzero(a == k)
            assert set(g[tr]).isdisjoint(g[te])
            labels = np.r_[v2y, y[tr]]
            raw = b.fit_one(f"V5_{p['seeds'][si]}_{k}", c["public_text"] + [pooltext[i] for i in tr],
                            labels, np.ones(len(labels)), [pooltext[i] for i in te],
                            dict(variant="V5", seed=p["seeds"][si], fold=k, public_rows=len(v2y),
                                 pool_train=len(tr), heldout=len(te), heldout_fraud=int(y[te].sum())), records)
            assert np.isfinite(raw).all() and records[-1]["converged"]
            pool["V5"][si, te] = raw
            coverage[si, te] += 1
    assert (coverage == 1).all()
    labels = np.r_[v2y, y]
    val["V5"] = b.fit_one("V5_validation", c["public_text"] + pooltext, labels, np.ones(len(labels)),
                               c["val_text"], dict(variant="V5", validation_only=True), records)
    assert len(records) == 18 and all(r["status"] == "ok" and r["converged"] for r in records)
    assert all(np.isfinite(a).all() for a in list(pool.values()) + list(val.values()))
    b.dump("predictions.json", dict(pool={h:a.tolist() for h,a in pool.items()},
                                    val={h:a.tolist() for h,a in val.items()}, coverage=coverage.tolist()), True)
    frozen(p)
    summarize(p, rows, y, c, f, public, pool, val, vy2, records)


def summarize(p, rows, y, c, f, public, rawpool, rawval, vy2, records):
    scores = {h: b.rounded(a.ravel()).reshape(3, -1) for h,a in rawpool.items()}
    vs = {h:b.rounded(a)[None, :] for h,a in rawval.items()}
    g = np.array(f["merged"])
    scopes = {"all": np.ones(len(y), dtype=bool)}
    for col in ("kw_bucket", "sender_kind", "language", "label_priority"):
        for value in sorted({r[col] for r in rows}):
            scopes[f"{col}={value}"] = np.array([r[col] == value for r in rows])
    results = {}
    for scope, mask in scopes.items():
        results[scope] = dict(rows=int(mask.sum()), fraud=int(y[mask].sum()),
                              genuine=int((y[mask] == 0).sum()), groups=len(set(g[mask])),
                              **stats(y[mask], g[mask], {h:a[:, mask] for h,a in scores.items()}, p))
        b.progress("bootstrap", completed=len(results))
    perseed = {h:[b.metric(y,s,p["implemented_thresholds"]) for s in a] for h,a in scores.items()}
    valmetrics = {labelset:{h:b.metric(labels, a[0], p["implemented_thresholds"]) for h,a in vs.items()}
                  for labelset,labels in (("original", np.array(c["val_y"])), ("label_v2", vy2))}
    valgroups = np.array([public[i]["cluster_id"] for i in c["val_ids"]])
    valci = {labelset:stats(labels,valgroups,vs,p)
             for labelset,labels in (("original",np.array(c["val_y"])),("label_v2",vy2))}
    d = results["all"]["differences"]["V4"]["FPR90"]
    e = results["all"]["estimates"]["V4"]["recall"]
    passed = bool(d["value"] < 0 and d["ci"][1] < 0 and e["value"] >= .85)
    # Examples are from the first pre-specified seed, deterministic row order.
    fixed = p["implemented_thresholds"][0]
    oldbad = (scores["V1"][0] >= fixed) != y
    newbad = (scores["V4"][0] >= fixed) != y
    examples = {}
    for title, mask in (("now_correct",oldbad & ~newbad),("still_wrong",oldbad & newbad)):
        ids = np.flatnonzero(mask)
        examples[title] = dict(available=len(ids), rows=[dict(
            example=n+1, label=int(y[i]), kw_bucket=rows[i]["kw_bucket"], sender_kind=rows[i]["sender_kind"],
            pattern=pattern(rows[i]), V1=float(scores["V1"][0,i]), V4=float(scores["V4"][0,i]),
            error="false_alarm" if y[i] == 0 else "missed_fraud") for n,i in enumerate(ids[:10])])
    valbreakdown = []
    for column in ("source", "language"):
        if column not in public[0]:
            continue
        for value in sorted({public[i][column] for i in c["val_ids"]}):
            mask = np.array([public[i][column] == value for i in c["val_ids"]])
            for labels, targets in (("original", np.array(c["val_y"])), ("label_v2", vy2)):
                for h in HEADS:
                    valbreakdown.append(dict(column=column, value=value, labels=labels, head=h,
                        rows=int(mask.sum()), fraud=int(targets[mask].sum()),
                        **b.metric(targets[mask], vs[h][0,mask], p["implemented_thresholds"])))
    result = dict(pool=results, perseed=perseed, validation=valmetrics, validation_ci=valci,
                  validation_breakdown=valbreakdown,
                  passed=passed, examples=examples, records=records,
                  val_counts=dict(rows=len(vy2), original_fraud=sum(c["val_y"]), v2_fraud=int(vy2.sum())),
                  train_counts=dict(rows=len(c["public_ids"]), original_fraud=int(sum(c["public_y"])),
                                    v2_fraud=sum(int(public[i]["label_v2"]) for i in c["public_ids"])))
    b.dump("aggregates.json",result,True)
    write_report(p,result)
    frozen(p)
    b.dump("manifest.json",dict(files={x.name:b.sha(x) for x in OUT.iterdir() if x.is_file()},
                                report_sha256=b.sha(REPORT)),True)
    b.progress("run",completed=1)


def table(lines, title, columns, rows):
    lines.extend(["", "### " + title, "", "| " + " | ".join(columns) + " |",
                  "| " + " | ".join(["---"] * len(columns)) + " |"])
    lines.extend("| " + " | ".join(b.fmt(v) for v in row) + " |" for row in rows)


def write_report(p, r):
    lines = ["## Results", "", "Pre-registered V4 result: **" + ("PASS" if r["passed"] else "FAIL") + "**.", "",
             "Development-pool analysis obtained after the real-test evaluation. This run is local and offline.",
             "All four models score every pool row (985/985) and every validation row (5267/5267).",
             "Recipe: TF-IDF char_wb, (2,4), min_df=3, max_features=200000, sublinear_tf=True;",
             "LogisticRegression(max_iter=2000, class_weight=balanced), installed defaults otherwise.",
             f"model_text(mask_pii=True, mask_version={p['mask_version']}); fixed Suspicious threshold {p['implemented_thresholds'][0]}.",
             "All 18 fits converged. V0 remains the historical splits-v1 baseline and may have validation overlap;",
             "its public-validation result is a reference, not a clean independent estimate.",
             "V1 and V4 are public-only fits, reused across seeds; their identical seed numbers are not independent trials."]
    table(lines,"Dataset integrity",["check","result"],[[k,v] for k,v in p["integrity"].items()
          if k in ("rows","audited","changed","retained_fraud","original_fields_byte_identical","historical_hash_anchor_available")])
    table(lines,"Audited rows by split and new class",["split/class","rows"],p["integrity"]["ledger"].items())
    table(lines,"Frozen input SHA-256",["file","before = after"],p["integrity"]["fingerprints"].items())
    table(lines,"Cohort counts",["cohort","rows","original fraud","v2 fraud"],
          [[name,d["rows"],d["original_fraud"],d["v2_fraud"]] for name,d in (("public train",r["train_counts"]),("public val",r["val_counts"]))])
    table(lines,"Public duplicate exclusions",["measure","rows"],p["public"].items())
    table(lines,"Versions",["library","version"],p["versions"].items())
    table(lines,"Pool per seed",["head","seed","TP","FP","TN","FN",*METRICS],
          [[h,s,*[m[k] for k in ("TP","FP","TN","FN",*METRICS)]] for h in HEADS for s,m in zip(p["seeds"],r["perseed"][h])])
    for scope,d in r["pool"].items():
        title=f"Pool {scope}: {d['rows']} rows, {d['fraud']} fraud, {d['genuine']} genuine, {d['groups']} groups"
        table(lines,title,["head","metric","estimate","95% low","95% high","valid draws"],
              [[h,k,v["value"],*v["ci"],v["valid"]] for h in HEADS for k,v in d["estimates"][h].items()])
        table(lines,"Paired change versus V1, " + scope,["candidate","metric","candidate minus V1","95% low","95% high","valid draws"],
              [[h,k,v["value"],*v["ci"],v["valid"]] for h in ("V4","V5") for k,v in d["differences"][h].items()])
    for labels in ("original","label_v2"):
        table(lines,"Validation scored against " + labels + " labels (same targets for every head)",
              ["head","TP","FP","TN","FN",*METRICS],
              [[h,*[r["validation"][labels][h][k] for k in ("TP","FP","TN","FN",*METRICS)]] for h in HEADS])
        table(lines,"Validation cluster-bootstrap CIs, " + labels,["head","metric","estimate","95% low","95% high","valid draws"],
              [[h,k,d["value"],*d["ci"],d["valid"]] for h in HEADS for k,d in r["validation_ci"][labels]["estimates"][h].items()])
    for title,d in r["examples"].items():
        table(lines,f"{title}: first 10 of {d['available']} rows, first seed, V4 versus V1",
              ["example","true label","bucket","sender kind","masked structural pattern","V1","V4","former/current error"],
              [[x[k] for k in ("example","label","kw_bucket","sender_kind","pattern","V1","V4","error")] for x in d["rows"]])
    table(lines,"Validation per source and language, both common label sets",
          ["column","value","targets","head","rows","fraud","FPR90","recall","FPR","F1"],
          [[x[k] for k in ("column","value","labels","head","rows","fraud","FPR90","recall","FPR","F1")]
           for x in r["validation_breakdown"]])
    table(lines,"Fit audit",["variant","seed","fold","training rows","fraud","held-out fraud","iterations","converged","seconds"],
          [[x.get(k) for k in ("variant","seed","fold","train_rows","train_scam","heldout_fraud","iterations","converged","seconds")] for x in r["records"]])
    lines += ["", "## Interpretation and limitations", "",
              "The binary target changes the meaning of spam-positive SMS to fraud-only. Promo is treated as non-fraud, not independently verified safe.",
              "The relabel pass uses regex rules and manual overrides; it is not a fully independent hand annotation of every row.",
              "No pool text, identifiers, vocabulary, coefficients or input spans appear here. Examples disclose counts, broad metadata and structural patterns only.",
              "Small fraud denominators make subgroup FPR90 and recall unstable; one-class subsets correctly show NA. Nominal intervals are not corrected for multiple comparisons.",
              "The pool has one annotator and selective sampling. Grouping is a heuristic; intervals condition on these folds. No clean new final-test result is claimed.",
              "Public validation includes both source/language distributions inherited from the frozen split; Hindi/Kannada coverage remains limited and experimental.",
              "Deviations: 979 binary changes replace the impossible 1,524-change assertion; historical positional identity cannot be independently proven because the relabel CSV lacks text hashes.",
              "Fingerprint-verified prior cohorts/folds are reused to preserve the existing V1 comparison. V5 is explicitly V2-w1; no pool weight search was run.",
              "Execution deviation: the first run stopped before any fit because a cache-equality assertion incorrectly included nine missing cached V0 scores. All 976 available cached scores matched. The assertion was corrected to compare finite cache entries; V0 was directly scored on all 985 pool rows. The original immutable plan and failed-start marker were preserved; execution_amendment.json pins the corrected script before the sole training pass. The pre-registered rule, folds, labels, threshold and bootstrap method did not change.",
              "All private fitted models, predictions, hash samples, manifests and aggregates remain under the ignored experiment directory on this Mac.",
              "No network, Kaggle, paid calls, commits, merges or pushes. No shipped model or original data file was modified.",
              "The full project pytest suite was not run: existing tests invoke eval_real.py and inspect protected real-data paths, which this task expressly prohibits. No test was changed or bypassed to claim a passing suite.",
              "Focused invented-data tests: .venv/bin/python -B -m pytest -q tests/test_relabel_retrain.py exited 0, 7 passed; SHIELD_TEXT_HEAD=baseline with the same command also exited 0, 7 passed (both before preflight). Tests cover original-field preservation, Unicode/newline CSV values, tampering, duplicate indices, source/split/old-label alignment, paired bootstrap ties, undefined metrics and structural-pattern privacy.",
              "No additional LOSO training was run: the authorized comparison holds public rows fixed across label policies. Per-source validation metrics are reported instead.",
              "Run --verify to reproduce primary bootstrap arithmetic and check all input/artifact fingerprints; its observed exit status is reported with delivery."]
    with REPORT.open("a") as stream:
        stream.write("\n".join(lines) + "\n")


def verify():
    p,r = b.read("plan.json"),b.read("aggregates.json")
    frozen(p)
    manifest=b.read("manifest.json")
    assert b.sha(REPORT)==manifest["report_sha256"]
    for n,h in manifest["files"].items():
        assert b.sha(OUT/n)==h
    assert verify_dataset()==p["integrity"]
    pred,c,f=b.read("predictions.json"),b.read("cohorts.json"),b.read("folds.json")
    assert np.array(pred["coverage"]).shape==(3,985) and (np.array(pred["coverage"])==1).all()
    y,g=np.array(f["y"]),np.array(f["merged"])
    for assignment in f["assignments"]:
        a=np.array(assignment)
        for k in range(5):
            assert set(g[a==k]).isdisjoint(g[a!=k])
        assert all(a[i]==a[j] for i,j in f["pairs"])
    scores={h:b.rounded(np.array(pred["pool"][h]).ravel()).reshape(3,-1) for h in HEADS}
    # Recompute every primary bootstrap estimate and paired difference.
    primary=stats(y,g,scores,p)
    assert primary["estimates"]==r["pool"]["all"]["estimates"]
    assert primary["differences"]==r["pool"]["all"]["differences"]
    assert len(r["records"])==18 and all(x["status"]=="ok" and x["converged"] for x in r["records"])
    assert all(len(x["rows"])==10 for x in r["examples"].values())
    b.progress("verify",completed=1)


def main():
    assert len(sys.argv)==2 and sys.argv[1] in ("--preflight","--run","--resume-before-fit","--verify")
    configure()
    try:
        {"--preflight":preflight,"--run":run,"--resume-before-fit":lambda:run(True),"--verify":verify}[sys.argv[1]]()
    except BaseException as error:
        b.progress("run",error=type(error).__name__ if type(error).__name__ in b.ERRORS else "Exception")
        return 1
    return 0


if __name__=="__main__":
    sys.exit(main())
