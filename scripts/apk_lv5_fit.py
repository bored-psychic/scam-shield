"""Lv5 trainer entry point: --reproduce-baselines (Lv5a-2), --tune (Lv5a-3), --synthetic (Lv5a-3 tests).

--reproduce-baselines refits the three registered validation baselines (P:82) through the Lv5 harness and
compares every registered validation number (P:84-91, P:97-99, P:108-134) at three decimals. Only if every
number matches are the fold assignments (OD3) and the trial lists (OD4) written to the git-ignored
models/apk/lv5/ and their SHA-256 values printed for the amendment (OD6).

--tune is the Lv5a-3 real run (src/apk_lv5_train.py): preflight (K2, data root, pins, clean tracked tree,
amendment digest, baseline reproduction, fold and trial digests), then cross-validation inside train, refits,
designation, thresholds, calibration, bundles with loader parity, determinism and memory checks, and the
freeze record. Dev-test remains unopened. The time loader's K1 guard checks the final-holdout membership
digest and keys. Lv5a-4 writes the acceptance record on a pass. --synthetic runs the same pipeline on
generated data into --out (tests and timing only).

For --tune and --synthetic, exit code 0 means locked. Code 2 means stopped for an owner decision or a
failed build check. Code 1 means an uncaught or preflight failure. Argument errors also exit 2.
For --reproduce-baselines, exit code 0 means reproduced and 1 means failure or mismatch.

Run: SHIELD_APK_DATA_ROOT=/abs/checkout PYTHONPATH=src .venv/bin/python scripts/apk_lv5_fit.py --reproduce-baselines
     SHIELD_APK_DATA_ROOT=/abs/checkout PYTHONPATH=src .venv/bin/python scripts/apk_lv5_fit.py --tune --workers 6
     PYTHONPATH=src .venv/bin/python scripts/apk_lv5_fit.py --synthetic --out /tmp/lv5a3-synthetic
"""
import argparse
import json
import os
from pathlib import Path
import sys

import numpy as np

import apk_models as models
import apk_splits as splits


def reproduce(out_dir):
    root, versions = models.check_environment()
    observed, folds, counts, train_bits, x8_headers, flood_sides = {}, {}, {}, {}, None, {}
    with models.guarded(root) as guard:
        registered = models.registered_tables()
        registered_counts = models.registered_counts()
        for protocol in ("A", "B"):
            (train, x), (val, v), headers = models.load_protocol(protocol)
            score = models.fit_baselines(train, x)
            scores = score(v)
            observed[protocol] = {
                "val_prior": float(val.label.mean()),
                "pooled": models.pooled_readout(val, scores),
                "overlap": models.profile_overlap(x, v, val),
                "train_counts": (int(train.label.sum()), int((1 - train.label).sum())),
                "val_counts": (int(val.label.sum()), int((1 - val.label).sum())),
                "packages": (int(train.group_id.nunique()), int(val.group_id.nunique())),
            }
            if protocol == "A":
                observed[protocol]["family"] = models.family_readout(val, scores)
                folds["A"] = models.build_a_folds(train)
                counts["A"] = models.fold_counts(folds["A"], train, "A")
            else:
                folds["B"], cuts = models.build_b_blocks(train)
                counts["B"] = models.fold_counts(folds["B"], train, "B")
                counts["B"]["cuts"] = [str(np.datetime_as_string(c, unit="D")) for c in cuts]
            train_bits[protocol] = x
            x8_headers = headers
            flood_sides[f"{protocol} train"] = train
            flood_sides[f"{protocol} validation"] = val
        opened = list(guard.opened)
        refused = list(guard.refused)

    rows = models.compare(observed, registered)
    for protocol in ("A", "B"):
        want = registered_counts[protocol]
        got = observed[protocol]
        if protocol == "B":
            rows.append({"metric": "B train packages", "expected": str(want["train"][0]),
                         "observed": str(got["packages"][0])})
            rows.append({"metric": "B validation packages", "expected": str(want["validation"][0]),
                         "observed": str(got["packages"][1])})
            want = {side: value[1:] for side, value in want.items()}
        for side, key in (("train", "train_counts"), ("validation", "val_counts")):
            rows.append({"metric": f"{protocol} {side} malware / benign rows",
                         "expected": "{} / {}".format(*want[side]), "observed": "{} / {}".format(*got[key])})
    for row in rows:
        row["match"] = row["expected"] == row["observed"]

    summary = {"versions": versions, "rows": rows, "fold_counts": counts,
               "x8": models.x8_counts(x8_headers, train_bits),
               "flood": {" | ".join(k): v for k, v in models.flood_counts(flood_sides).items()},
               "files_opened": opened, "refused": refused}
    mismatches = [row for row in rows if not row["match"]]
    if mismatches:
        summary["verdict"] = "STOPPED"
        summary["first_difference"] = mismatches[0]
        return summary

    fold_files = {f"folds_{protocol}.csv": models.fold_bytes(folds[protocol]) for protocol in ("A", "B")}
    trials = models.trial_bytes(models.draw_trials())
    outputs = {**fold_files, "trials_lv5.json": trials}
    summary["outputs"] = {}
    for name, raw in outputs.items():
        state = models.write_once(out_dir / name, raw)
        summary["outputs"][name] = {"sha256": models.sha256(raw), "bytes": len(raw), "state": state}
    summary["data_digests"] = {
        "memberships (P:11-18)": {name: digest for name, digest in _membership_digests().items()
                                  if name in models.ALLOWED_SPLITS},
        "sources (P:28-29)": {name: {"zip": z, "csv": c} for name, (z, c) in splits.prereg_source_digests().items()},
        "prereg": models.sha256(splits.PREREG.read_bytes()),
    }
    summary["verdict"] = "BASELINES REPRODUCED"
    return summary


def _membership_digests():
    import re

    return dict(re.findall(r"^\| `([a-z_]+)\.csv` \| `([0-9a-f]{64})` \|$", splits.PREREG.read_text(), re.MULTILINE))


def _stamp(log):
    def stamped(message):
        log(message)
        sys.stdout.flush()
    return stamped


def _check_tune_outputs(root, out_dir, reports_dir):
    guard = models.FileGuard(root)
    message = "run --tune from the worktree, not from the checkout used as SHIELD_APK_DATA_ROOT"

    def check_write(path):
        if path.resolve().is_relative_to(guard.data_root):
            raise models.HarnessError(message)
        try:
            guard.check(path, "w", None)
        except models.ForbiddenRead as error:
            raise models.HarnessError(message) from error

    freeze = reports_dir / "apk_lv5_freeze.md"
    for path in (out_dir, reports_dir, freeze, reports_dir / "apk_models_v2.md", out_dir / "lv5a3_summary.json"):
        check_write(path)
    if freeze.exists():
        raise models.HarnessError("reports/apk_lv5_freeze.md already exists; a second Lv5a-3 run needs the owner "
                                  "to remove it deliberately (selection creep, design section 15 item 5)")
    for name in ("folds_A.csv", "folds_B.csv", "trials_lv5.json"):
        check_write(out_dir / name)
        check_write(out_dir / (name + ".tmp"))
    for path in sorted(out_dir.glob("*")):
        if path.name.startswith(("A_", "B_")) and path.name.endswith((".skops", ".lgbm.txt", ".meta.json", ".sha256")):
            check_write(path)
            raise models.HarnessError(f"{path.name} already exists; the owner must resolve existing Lv5a-3 bundles")
        if path.name.startswith("cv_") and path.name.endswith((".json", ".json.tmp")):
            check_write(path)  # resuming is allowed, but a cache path cannot point into the data root


def tune(workers, log=print):
    """The Lv5a-3 real run. Every stop raises before anything is published."""
    import apk_lv5_train as trainer

    root, _ = models.check_environment()  # K2, data root, version pins
    reports_dir = splits.ROOT / "reports"
    _check_tune_outputs(root, models.OUT_DIR, reports_dir)
    inputs = trainer.RealInputs(root, models.OUT_DIR, reproduce)  # clean tree, amendment, baselines, digests

    def still_clean():
        if trainer.clean_commit() != inputs.commit:
            raise models.HarnessError("The commit changed during the run")

    with models.guarded(inputs.root) as guard:
        summary = trainer.run(inputs, models.OUT_DIR, workers=workers, draws=2000, log=_stamp(log),
                              before_publish=still_clean)
        opened, refused = list(guard.opened), list(guard.refused)
    if refused:
        raise models.HarnessError(f"The file guard refused {refused}")
    summary["files_opened"] = opened
    summary["preflight_files_opened"] = inputs.preflight_files_opened
    (models.OUT_DIR / "lv5a3_summary.json").write_text(json.dumps(summary, indent=1, default=str) + "\n")
    return summary, trainer.write_reports(summary, reports_dir)


def synthetic(out, rows, trials, draws, workers, seed=7, log=print):
    import apk_lv5_train as trainer

    if splits.DATA_ROOT_ENV in os.environ:
        raise models.HarnessError(f"--synthetic never uses real data; unset {splits.DATA_ROOT_ENV}")
    out = Path(out).resolve()
    for protected in (splits.ROOT / "models", splits.ROOT / "reports"):
        if out.is_relative_to(protected.resolve()):
            raise models.HarnessError("--out must not be inside models/ or reports/ (synthetic bundles stay apart)")
    inputs = trainer.SyntheticInputs(rows=rows, seed=seed, trials_per_model=trials)
    summary = trainer.run(inputs, out / "models", workers=workers, draws=draws, log=_stamp(log))
    return summary, trainer.write_reports(summary, out / "reports")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--reproduce-baselines", action="store_true")
    mode.add_argument("--tune", action="store_true", help="Lv5a-3 real run (needs SHIELD_APK_DATA_ROOT)")
    mode.add_argument("--synthetic", action="store_true", help="Lv5a-3 pipeline on generated data, into --out")
    parser.add_argument("--workers", type=int, default=1, help="parallel single-threaded CV fits (results do not depend on it)")
    parser.add_argument("--out", help="--synthetic: output folder outside models/ and reports/")
    parser.add_argument("--rows", type=int, default=1200, help="--synthetic: training rows per protocol")
    parser.add_argument("--trials", type=int, default=3, help="--synthetic: trials per model (the real run uses all 30)")
    parser.add_argument("--draws", type=int, default=200, help="--synthetic: bootstrap draws (the real run uses 2,000)")
    args = parser.parse_args(argv)
    try:
        if args.reproduce_baselines:
            return _reproduce_cli()
        if args.tune:
            summary, written = tune(args.workers)
        else:
            if not args.out:
                parser.error("--synthetic needs --out")
            summary, written = synthetic(args.out, args.rows, args.trials, args.draws, args.workers)
    except models.StopForOwner as stop:
        print("STOPPED (owner decides; nothing was published):", stop)
        return 2
    except models.ForbiddenRead as error:
        print("STOPPED:", " ".join(str(error).splitlines()))
        return 1
    except (models.HarnessError, splits.DataRootError) as error:
        print("STOPPED:", error)
        return 1
    print(summary["verdict"], "designated:", summary["designation"]["designated"])
    print("records:", *map(str, written))
    return 0


def _reproduce_cli():
    summary = reproduce(models.OUT_DIR)
    out = models.OUT_DIR / "lv5a2_summary.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=1, default=str) + "\n")
    print(summary["verdict"])
    if summary["verdict"] != "BASELINES REPRODUCED":
        print("first difference:", summary["first_difference"])
    width = max(len(row["metric"]) for row in summary["rows"])
    for row in summary["rows"]:
        print(f"{row['metric']:<{width}}  {row['expected']:>14}  {row['observed']:>14}  "
              f"{'match' if row['match'] else 'DIFFERS'}")
    print("matches:", sum(row["match"] for row in summary["rows"]), "of", len(summary["rows"]))
    print("files opened:", *(f"{path} [{role}]" for path, role in summary["files_opened"]), sep="\n  ")
    for name, info in summary.get("outputs", {}).items():
        print(name, info)
    return 0 if summary["verdict"] == "BASELINES REPRODUCED" else 1


if __name__ == "__main__":
    sys.exit(main())
