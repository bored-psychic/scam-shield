"""Owner-run offline comparison under SMS v2 amendment 3, A3.5–A3.6."""
import os
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    os.environ.update(TLDEXTRACT_CACHE="", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false")

from dataclasses import dataclass, replace
import gc
import io
import json
from pathlib import Path
import tempfile

import numpy as np
import sms_v2_cv as cv
from sms_v2_f1_loan import detect

ROOT = cv.ROOT
OUT = cv.OUT.with_name("sms_v2_a3_v1")
REPORT = cv.REPORT.with_name("sms_v2_a3_v1.md")
REFERENCE = cv.REPORT
FILES = ("docs/plans/sms_v2_prereg_amendment_3.md", "src/sms_v2_f1_loan.py",
         "tests/fixtures/sms_v2_f1_loan_examples.json", "src/sms_v2_a3.py",
         "tests/test_sms_v2_a3.py", "reports/sms_v2_cv_v1.md", "src/sms_v2_cv.py")
COUNTS = ("fa", "likely_fa", "cant_judge", "recall")
METRICS = (*COUNTS, "fa_promotion", "fa_service", "fa_personal", "fa_other", "gambling_flagged")
EXPECTED = {20261110: (302, 6, 7, 15), 20261111: (327, 7, 7, 14), 20261112: (346, 1, 7, 13)}
DENOM = (557, 557, 557, 16)


def frozen_files():
    paths = (*cv.DOCS, *(ROOT / name for name in FILES))
    try:
        hashes = cv.committed_documents(paths, ROOT)
    except (cv.Refusal, ValueError, OSError, cv.r.ReviewError):
        raise cv.Refusal("Required A3 files must match HEAD.") from None
    return {p.relative_to(ROOT).as_posix(): hashes[f"document_{i}"] for i, p in enumerate(paths)}


def guard(event, args):
    """Audit callback for this standalone process. Validate both ends of renames."""
    operations = {"os.mkdir": (0,), "os.remove": (0,), "os.rmdir": (0,), "os.chmod": (0,),
                  "os.truncate": (0,), "os.utime": (0,), "os.rename": (0, 1)}
    if event in ("os.symlink", "os.link", "socket.connect", "socket.getaddrinfo"):
        raise cv.Refusal("Operation outside the A3 access policy.")
    if event not in (*operations, "open", "os.listdir", "os.scandir"):
        return
    for i in operations.get(event, (0,)):
        value = args[i]
        if not isinstance(value, (str, bytes, os.PathLike)):
            continue  # fd opened under this boundary
        name = Path(os.fsdecode(value))
        if not name.is_absolute():
            # CPython's tempfile cleanup uses unlink(name, dir_fd=...). Resolve
            # the descriptor on the owner's Mac before checking either scope.
            slot = {"os.mkdir": 2, "os.remove": 1, "os.rmdir": 1, "os.chmod": 2,
                    "os.utime": 3, "os.rename": 2 + i}.get(event)
            fd = args[slot] if slot is not None and slot < len(args) else None
            if isinstance(fd, int) and fd >= 0:
                import fcntl
                cv.require(hasattr(fcntl, "F_GETPATH"), "Relative descriptor mutation refused.")
                parent = fcntl.fcntl(fd, fcntl.F_GETPATH, bytes(1024)).split(b"\0", 1)[0]
                name = Path(os.fsdecode(parent)) / name
        path = cv.r.lexical_path(name)
        cv.require(path.name not in {"realguard.py", "eval_real.py"})
        if event in ("os.listdir", "os.scandir"):
            continue
        if event == "open" and not (args[2] & (os.O_WRONLY | os.O_RDWR | os.O_TRUNC | os.O_CREAT | os.O_APPEND)):
            continue
        if event == "open" and path == Path(os.devnull):
            continue
        if event == "os.mkdir" and path.is_dir():
            continue  # existing directory, mkdir cannot mutate it
        cv.require(path == OUT or OUT in path.parents or path == REPORT or
                   (path.parent == REPORT.parent and path.name.startswith(".sms-v2-")),
                   "Write outside A3 outputs refused.")
        cv.r.checked_path(path)


def install_guard():
    cv.ignored_output(OUT, ROOT, OUT)
    sys.addaudithook(guard)
    OUT.mkdir(mode=0o700, exist_ok=True)
    scratch = OUT / ".dependency-tmp"
    inductor = scratch / "torchinductor"
    inductor.mkdir(mode=0o700, parents=True, exist_ok=True)
    tempfile.tempdir = str(scratch)
    os.environ.update(TMPDIR=str(scratch), TORCHINDUCTOR_CACHE_DIR=str(inductor),
                      GIT_OPTIONAL_LOCKS="0")


NUMERIC = ("shipped_logit", "run_a_logit", "baseline")


def cached(path, key, fields):
    path = cv.r.checked_path(path)
    if not path.is_file():
        return None
    with np.load(path, allow_pickle=False) as saved:
        if "identity" not in saved or saved["identity"].item() != key or not set(fields) <= set(saved.files):
            return None
        arrays = {field: saved[field] for field in fields}
    cv.require(all(a.ndim == 1 and np.isfinite(a).all() for a in arrays.values()),
               "Invalid cached C2 features.")
    return arrays


def compute_scores(pre, prepared):
    import joblib
    result = {}
    for name in ("shipped", "run_a"):
        tokenizer, model, _ = cv.load_finetuned(getattr(pre.inputs, name))
        result[name + "_logit"] = cv.encode_batches(prepared, tokenizer, model)
        del tokenizer, model
        gc.collect()
    bundle = joblib.load(pre.inputs.baseline)
    cv.require(bundle.get("mask_version", "v2") == "v2" and bundle["textprep"]["url_token"] == "<URL>")
    result["baseline"] = bundle["model"].predict_proba(bundle["vectorizer"].transform(prepared))[:, 1]
    return result


def prepare_c2(pre):
    """Mirror C2 inputs only. Do not call prepare_features: it always computes C3 embeddings."""
    from textprep import model_text
    from shield.links.lexical import load_url_model
    raw = cv.r.csv_rows(cv.r.read_bytes(pre.inputs.pool), {"id", "text"})
    texts = tuple(row["text"] for row in raw)
    prepared = tuple(model_text(t, mask_pii=True, mask_version="v2") for t in texts)
    n = len(texts)
    obs = cv.load_observations(pre.inputs.scored, n)
    scored = cv.r.csv_rows(cv.r.read_bytes(pre.inputs.scored), {"row_id", "head", "language"})
    langs = {int(row["row_id"]): row["language"] for row in scored if row["head"] == "muril"}
    languages = tuple(langs[i] if langs[i] in cv.r.LANGUAGES else "unknown" for i in range(n))
    key = cv.identity(pre.fingerprints)
    target = cv.ignored_output(OUT / "c2_features.npz", ROOT, OUT)
    fields = (*NUMERIC, "floor", "capped", "link")
    values = cached(target, key, fields)
    calibration = json.loads(cv.r.read_bytes(pre.inputs.shipped / "shield_meta.json"))["calibration"]
    cv.require(calibration["fit_on"] == "val" and calibration["temperature"] == cv.SHIPPED_T)
    if values is None:
        values = cached(cv.OUT / "pool_features.npz", key, NUMERIC)
        if values is None:
            values = compute_scores(pre, prepared)
        values["floor"], values["capped"], values["link"] = cv.floor_rows(texts, load_url_model())
        fresh = True
    else:
        fresh = False
    cv.require(len(langs) == n and set(langs) == set(range(n)))
    cv.require(n == len(pre.delta.rows) and all(a.shape == (n,) and np.isfinite(a).all() for a in values.values()))
    cv.require(cv.check_floor(values["floor"], obs, calibration["threshold_suspicious"])[0] == 0)
    if fresh:
        buffer = io.BytesIO()
        np.savez_compressed(buffer, identity=key, **values)
        cv.atomic_bytes(target, buffer.getvalue(), private=False)
    features = cv.Features(np.arange(n), prepared, np.column_stack([values[f] for f in NUMERIC[:2]]),
                           values["baseline"], np.empty((n, 0)), tuple(o["rules"] for o in obs),
                           values["link"], ("unknown",) * n)
    pool = cv.Pool(features, pre.delta.rows, pre.delta.groups, values["floor"], values["capped"],
                   np.array([cv.LEVELS.index(o["level"]) for o in obs]))
    return pool, texts, languages


@dataclass
class Fold:
    train: np.ndarray
    test: np.ndarray
    inner: list
    promo_oof: np.ndarray
    promo_test: np.ndarray


def plans(pool):
    """Identical split and promotional fits for every arm, including all placebos."""
    result = {}
    for seed in cv.SEEDS:
        result[seed] = []
        for tr, te in cv.split_groups(pool, np.arange(len(pool.rows)), 5, seed):
            inner = cv.split_groups(pool, tr, 3, seed)
            promo = np.full(len(tr), np.nan)
            for fit, val in inner:
                promo[np.searchsorted(tr, val)] = cv.fit_promo(pool.training(fit)).predict(pool.features.take(val))
            cv.require(np.isfinite(promo).all())
            outer = cv.fit_promo(pool.training(tr)).predict(pool.features.take(te))
            result[seed].append(Fold(tr, te, inner, promo, outer))
    return result


def augmented(pool, columns):
    # FraudFit.matrix stacks link last. Its row-indexed numeric block therefore
    # appends these two columns after the unchanged C2 matrix in every fit.
    cv.require(columns.shape == (len(pool.rows), 2) and np.isin(columns, (0, 1)).all())
    features = replace(pool.features, link=np.column_stack((pool.features.link, columns)))
    return replace(pool, features=features)


def hard_floor(pool, flags):
    raise_rows = (flags == 1) & np.isin(pool.floor, [cv.NONE, cv.PROMO])
    return replace(pool, floor=np.where(raise_rows, cv.SUSPICIOUS, pool.floor))


def permuted(pool, folds, flags, seed, permutation):
    """Construct a complete null matrix per CV seed, within disjoint outer partitions."""
    columns = np.empty_like(flags)
    gids = pool.row_groups
    for k, fold in enumerate(folds):
        ids, inverse = np.unique(gids[fold.test], return_inverse=True)
        pairs = np.zeros((len(ids), 2), dtype=flags.dtype)
        np.maximum.at(pairs, inverse, flags[fold.test])
        # Independent deterministic substream per permutation, CV seed and fold.
        rng = np.random.default_rng(np.random.SeedSequence([20261114 + permutation, seed, k]))
        columns[fold.test] = pairs[rng.permutation(len(ids))][inverse]
    return columns


@dataclass
class Arm:
    metrics: dict
    choices: dict
    coefficients: list


def run_arm(pool, plan, columns=None):
    result = Arm({}, {}, [])
    ix = np.arange(len(pool.rows))
    for seed, folds in plan.items():
        active = pool if columns is None else augmented(pool, columns[seed])
        levels = np.full(len(ix), -1, np.int8)
        for k, fold in enumerate(folds):
            choice = cv.tune_family(active, None, fold.train, fold.inner, fold.promo_oof, "C2")
            model = cv.fit_fraud("C2", active.training(fold.train), None, choice.c)
            cuts = choice.cuts
            te = fold.test
            levels[te] = cv.verdicts(model.predict(active.features.take(te)), fold.promo_test,
                                     active.floor[te], active.capped[te], cuts.suspicious, cuts.likely, cuts.promo)
            result.choices[seed, k] = (choice.c, cuts.suspicious, cuts.likely, cuts.promo)
            if columns is not None:
                result.coefficients.append(model.model.coef_[0, -2:].copy())
        cv.require(np.all(levels >= 0))
        groups, events = cv.group_events(active, ix, levels)
        by_id = {g.group_id: event for g, event in zip(groups, events)}
        result.metrics[seed] = cv.metric_events(pool.groups, [by_id[g.group_id] for g in pool.groups])
    return result


def counts(arm):
    return {seed: tuple(int(metrics[m].numerator.sum()) for m in COUNTS)
            for seed, metrics in arm.metrics.items()}


def denominators(arm):
    return {seed: tuple(int(metrics[m].denominator.sum()) for m in COUNTS)
            for seed, metrics in arm.metrics.items()}


def table(lines, title, headers, rows):
    lines.extend(["", "## " + title, "", "| " + " | ".join(headers) + " |",
                  "| " + " | ".join(["---"] * len(headers)) + " |"])
    for row in rows:
        lines.append("| " + " | ".join(map(str, row)) + " |")


def report(lines):
    cv.atomic_bytes(REPORT, ("\n".join(lines) + "\n").encode(), private=False)


def verify_r(lines, arm):
    actual, den = counts(arm), denominators(arm)
    table(lines, "Reproduction", ("Seed", "Metric", "Expected", "Got", "Expected denominator", "Got denominator"),
          ((s, name, EXPECTED[s][i], actual[s][i], DENOM[i], den[s][i])
           for s in EXPECTED for i, name in enumerate(COUNTS)))
    if actual != EXPECTED or any(v != DENOM for v in den.values()):
        report(lines)
        raise cv.Refusal("R reproduction failed.")


def mean_difference(arm, ref, name):
    return float(cv.seed_mean([cv.evaluate_metric(arm.metrics[s][name]) - cv.evaluate_metric(ref.metrics[s][name])
                               for s in ref.metrics]))


def intervals(pool, arms):
    rng = np.random.default_rng(cv.BOOT_SEED)
    n = len(pool.groups)
    samples = rng.integers(0, n, size=(2000, n))
    weights = np.stack([np.bincount(sample, minlength=n) for sample in samples]).astype(float)
    out = {}
    for m in METRICS:
        rates = {name: cv.seed_mean([cv.evaluate_metric(metrics[m], weights) for metrics in arm.metrics.values()])
                 for name, arm in arms.items()}
        for name in ("F", "H"):
            out[name, m] = cv.finite_interval(rates[name] - rates["R"])
    return out


def group_flags(pool, flags):
    positions = {unit.group_id: i for i, unit in enumerate(pool.groups)}
    ix = np.array([positions[r.group_id] for r in pool.rows])
    groups = np.zeros((len(pool.groups), 2), dtype=int)
    np.maximum.at(groups, ix, flags)
    return groups


def decisions(genuine_hits, offer_on_fraud, fraud_hits, f_diff, h_diff):
    kc1 = genuine_hits <= 5 and offer_on_fraud <= 1
    def kc2(diff):
        fa, recall = diff
        return fa <= 0 and recall >= 0 and (fa < 0 or recall > 0) and (fraud_hits > 0 or fa < 0)
    f, h = kc2(f_diff), kc2(h_diff)
    return kc1, f, h, "F" if kc1 and f else "H" if kc1 and h else "none"


def language(value):
    return value if value in cv.r.LANGUAGES else "unknown"


def descriptions(pool, flags, langs, groups):
    by_id = {}
    for u, lang in zip(pool.rows, langs):
        by_id.setdefault(u.group_id, set()).add(language(lang))
    group_lang = [next(iter(by_id[u.group_id])) if len(by_id[u.group_id]) == 1 else "mixed" for u in pool.groups]
    for unit, units, pairs, languages in (("row", pool.rows, flags, langs), ("group", pool.groups, groups, group_lang)):
        # Fixed labels only: never copy an arbitrary input string into the report.
        for field, labels in (("stratum", ("Fraud", "Genuine", "Gambling", "Unsure")),
                              ("purpose", cv.delta_module.PURPOSE), ("language", sorted(cv.r.LANGUAGES))):
            for label in labels:
                if field == "language":
                    keep = np.array([language(l) == label for l in languages])
                else:
                    keep = np.array([getattr(u, field) == label and (field != "purpose" or u.stratum == "Genuine")
                                     for u in units])
                yield (unit, field, label, int(keep.sum()), *pairs[keep].sum(axis=0))


def display(x):
    return f"{x:.9f}" if np.isfinite(x) else "NA"


def comparison(pool, texts, langs, hashes, original_choices):
    lines = ["# SMS v2 amendment 3"]
    table(lines, "Fingerprints", ("Input", "SHA-256"), sorted(hashes.items()))
    plan = plans(pool)
    ref = run_arm(pool, plan)
    verify_r(lines, ref)  # No detector call, F/H fit, or permutation before this returns.

    flags = np.array([(d.fraud, d.offer) for d in map(detect, texts)], dtype=np.int8)
    zeros = np.zeros_like(flags)
    def same(cols):
        return dict.fromkeys(plan, cols)
    nulls = (run_arm(pool, plan, same(zeros)), run_arm(hard_floor(pool, zeros[:, 0]), plan))
    checks = [counts(a) == counts(ref) for a in nulls]
    table(lines, "Null-arm checks", ("Arm", "Pass"), zip(("F", "H"), map(int, checks)))
    if not all(checks):
        report(lines)
        raise cv.Refusal("Null-arm integrity failed.")
    arms = {"R": ref, "F": run_arm(pool, plan, same(flags)), "H": run_arm(hard_floor(pool, flags[:, 0]), plan)}
    table(lines, "R fold choices", ("Seed", "Fold", "C", "Suspicious", "Likely", "Promo", "Equal to slice 2"),
          ((*key, *v, int(original_choices.get(key) == v)) for key, v in ref.choices.items()))
    groups = group_flags(pool, flags)
    table(lines, "Detector firings", ("Unit", "Grouping", "Label", "Total", "Fraud flag", "Offer flag"),
          descriptions(pool, flags, langs, groups))
    table(lines, "Original floors among fraud-flag rows", ("Level", "Rows"),
          ((level, int(np.sum((flags[:, 0] == 1) & (pool.floor == i)))) for i, level in enumerate(cv.LEVELS)))
    table(lines, "Paired per-seed count differences", ("Arm minus R", "Seed", *COUNTS),
          ((name, s, *(np.subtract(v, counts(ref)[s]))) for name in ("F", "H") for s, v in counts(arms[name]).items()))
    ci = intervals(pool, arms)
    table(lines, "Paired whole-group bootstrap", ("Arm minus R", "Metric", "Point", "95% low", "95% high", "Valid draws"),
          ((name, m, display(mean_difference(arms[name], ref, m)),
            *(map(display, bounds) if bounds else ("NA", "NA")), valid) for (name, m), (bounds, valid) in ci.items()))
    null_rows = []
    f_fa = sum(v[0] for v in counts(arms["F"]).values())
    at_or_below = 0
    for i in range(20):
        placebo = run_arm(pool, plan, {s: permuted(pool, folds, flags, s, i) for s, folds in plan.items()})
        at_or_below += sum(v[0] for v in counts(placebo).values()) <= f_fa
        null_rows.append((20261114+i, *(display(mean_difference(placebo, ref, m)) for m in COUNTS)))
    table(lines, "N minus R", ("Permutation seed", *COUNTS), null_rows)
    lines.append(f"\nN FA differences at or below F minus R: {at_or_below}/20.")
    coef = np.array(arms["F"].coefficients)
    table(lines, "Outer coefficient signs", ("Flag", "Positive", "Zero", "Negative", "Expected sign share"),
          ((label, sum(x > 0), sum(x == 0), sum(x < 0), display(np.mean(sign*x > 0)))
           for label, x, sign in zip(("fraud", "offer"), coef.T, (1, -1))))
    fraud = np.array([g.stratum == "Fraud" for g in pool.groups])
    genuine = np.array([g.stratum == "Genuine" for g in pool.groups])
    g_hits, o_hits, f_hits = int(groups[genuine, 0].sum()), int(groups[fraud, 1].sum()), int(groups[fraud, 0].sum())
    # Integer sums give exactly the same inequalities as dividing by the shared
    # positive denominators and avoid treating a rounding error as a strict gain.
    def delta_counts(name):
        d = np.subtract(list(counts(arms[name]).values()), list(counts(ref).values())).sum(axis=0)
        return int(d[0]), int(d[3])
    diffs = [delta_counts(name) for name in ("F", "H")]
    kc1, kf, kh, outcome = decisions(g_hits, o_hits, f_hits, *diffs)
    tests = [("KC1 fraud flag on genuine <=5", g_hits, g_hits <= 5),
             ("KC1 offer flag on fraud <=1", o_hits, o_hits <= 1), ("KC1 overall", int(kc1), kc1)]
    for name, (fa, recall), keep in zip(("F", "H"), diffs, (kf, kh)):
        tests.extend([(name+" FA difference <=0", fa, fa <= 0), (name+" recall difference >=0", recall, recall >= 0),
                      (name+" strict improvement", int(fa < 0 or recall > 0), fa < 0 or recall > 0),
                      (name+" fraud firing or strict FA gain", f_hits, f_hits > 0 or fa < 0),
                      (name+" KC2 overall", int(keep), keep)])
    table(lines, "KC conditions (differences in counts summed over seeds)", ("Condition", "Value", "Result"),
          ((label, value, "PASS" if passed else "FAIL") for label, value, passed in tests))
    outcome_line = f"C5 outcome: {outcome} (development decision; release is decided only on the fresh cohort, A3.7)."
    lines.extend(["", outcome_line, "", "## What failed", "", *([label for label, _, passed in tests if not passed] or ["None."]),
                  "", "Release is not decided here."])
    return lines, outcome_line


def reference_choices():
    choices = {}
    for line in REFERENCE.read_text().splitlines():
        cells = [v.strip() for v in line.strip("|").split("|")]
        if len(cells) == 9 and cells[0].isdigit() and cells[2] == "C2":
            choices[int(cells[0]), int(cells[1])] = tuple(map(float, cells[3:7]))
    return choices


def execute(frozen):
    pre = cv.preflight()
    import torch
    torch.set_num_threads(1)
    pool, texts, langs = prepare_c2(pre)
    cv.require(cv.preflight().fingerprints == pre.fingerprints)
    lines, outcome = comparison(pool, texts, langs, {**frozen, **pre.fingerprints}, reference_choices())
    cv.require(cv.preflight().fingerprints == pre.fingerprints and frozen_files() == frozen)
    report(lines)
    return outcome


def main():
    sys.dont_write_bytecode = True
    try:
        frozen = frozen_files()
        install_guard()
        with cv.offline(), cv.silent_dependencies(), cv.threadpool_limits(limits=1):
            line = execute(frozen)
        print(line)
        return 0
    except cv.Refusal as exc:
        # Only report source-defined status, never dependency paths or private strings.
        safe = {"Required A3 files must match HEAD.", "R reproduction failed.", "Null-arm integrity failed."}
        print(str(exc) if str(exc) in safe else "A3 stopped on a local validation failure.", file=sys.stderr)
    except Exception:
        print("A3 stopped on an invalid or unavailable local input.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
