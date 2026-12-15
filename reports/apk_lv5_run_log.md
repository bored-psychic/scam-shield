# Lv5a-3 real-run log

Every real `scripts/apk_lv5_fit.py --tune` run, in order, including runs that stopped. A stopped run publishes
nothing, and the next run re-derives every number from scratch. No number from a stopped run is carried forward.

## Run 1 — stopped at the loader parity check

- **Commit:** `52541aa` (clean tree). **Date:** 25 Nov 2026. **Command:** `scripts/apk_lv5_fit.py --tune --workers 6`. It took about 15 minutes.
- Tuning and refits finished in 14m20s. Best trials: A lr 29, hgb 4, lightgbm 17; B lr 7, hgb 9, lightgbm 9.
- Validation was then read. The run printed `Designated A candidate: lightgbm (decided by f1)` and the readouts ran.
- The run stopped at the first bundle's parity check:
  `STOPPED (owner decides; nothing was published): Parity difference for A_lr (in_process): max 7.105427357601002e-15, flips 1`.
  Exit code 2.
- **Nothing was published:** no bundle, no freeze record, no `lv5a3_summary.json`. The staging folder was removed.
  The designation line above is not a locked result.
- The stop was correct. Section 10.4 requires a maximum difference of 0 and zero flips, and no tolerance applies.

### Cause

The validation matrix had a different memory layout on the two sides of the parity comparison. The analysis below was done on synthetic data only. No real, validation, dev-test or holdout rows were read.

1. **The real load route returns an F-ordered matrix.** `apk_models._select` ends with `DataFrame.to_numpy()` on 166 `uint8` columns stored as one block, which gives a column-major (F-ordered) array. A synthetic CSV read through the same code gives `C False, F True`.
2. **The two sides used different layouts.** The trainer scored validation with `raw_margin`, which makes a C-ordered `float64` copy (`as_matrix`) and calls `decision_function` once on the whole matrix. The parity probe gave the same F-ordered matrix to the Lv5a-1 loader. The loader's `raw_scores` converts with `np.asarray(rows, dtype=np.float64)`, which keeps F order.
3. **The two layouts round differently.** Both sides make one BLAS matrix-vector product under `threadpool_limits(1)`. Here numpy's BLAS is Apple Accelerate, which threadpoolctl does not list or limit. Accelerate adds the 166 products in a different order for each layout, so many rows differ in the last bits.
4. **A cutoff row can flip.** The best-F1 cutoff (OD8) and the 1% and 5% points (P:70) are validation raw scores. A last-bit change on a cutoff row can flip it, and Run 1 had one flip. Any non-zero difference stops the build, even without a flip.
5. **Why synthetic runs passed.** The synthetic generator built its matrices with `np.vstack`, which gives C order on both sides. Parity was 0 for every model.

**Reproduction on synthetic data.** LR trial 29 (C 15.907, l1) and the fixed liblinear settings were fitted on 45,000 × 166 rows, scored on 8,471 rows, with four constant-zero columns:

| Comparison with the trainer's scores (C-ordered, one call) | rows differing | max \|Δ\| |
|---|---|---|
| loader, F-ordered `uint8` (what the parity check passed) | 5,259 | 2.1e-14 |
| loader, F-ordered `float64` | 5,259 | 2.1e-14 |
| loader, C-ordered `uint8` | 0 | 0 |
| loader, one row per call (the app's `PermissionModel.score`) | 3,480 | 1.4e-14 |
| loader, C-ordered, batches of 100 rows | 3,492 | 1.4e-14 |
| loader, C-ordered, rows reversed | 2,823 | 1.4e-14 |

What the measurements show:

- The dtype does not change the result. The layout, the batch size and the row's position all do.
- In one C-ordered call, 201 identical vectors got two different scores.
- One row per call gives a score that depends on the vector alone. The result is the same for buffer offsets of 0 to 56 bytes, for both source layouts, and for both the list and the slice construction.
- HGB and LightGBM gave identical scores under every route: F or C, batches of 100, and one row per call.
- The `--synthetic` pipeline on the old code, with its matrices made F-ordered, stops the same way as Run 1: `Parity difference for A_lr (in_process): max 1.4210854715202004e-14, flips 0`.

**Bundles affected.** Before the fix, the parity check stopped at the first failing bundle, and `A_lr` is checked first. The other 166-column LR bundles would almost certainly have failed the same way: `A_baseline_recipe`, `B_lr` and `B_baseline_recipe`. The count baselines have one column, so each score is one product with no summation, and they would have passed. So would HGB and LightGBM. This was not checked on the real data.

### Fix (commit e96c864)

- **LR validation scores use the app's route (`apk_models.app_margin`).** Each LR-family validation row is scored in its own call, through the loader's own `PermissionModel.raw_scores`, from a 1 × 166 `float64` matrix built from the row's values. This is exactly what `PermissionModel.score` does for one APK. The count baseline goes through the same three steps on its single column. HGB and LightGBM keep `raw_margin`, unchanged.
- **One source for every validation score.** `locked_scores` uses this function for the OD8 cutoffs, the P:70 points, the designation F1, AP and ROC AUC, the Platt and ECE inputs, the readouts, the parity expectation and the determinism re-score. Cross-validation scoring is unchanged.
- **Parity.** The check calls the loader once per row for LR-family models, in process and in a spawned worker, and once on the whole matrix for tree models. Difference 0 and zero flips are still required. Every bundle is checked, and one stop lists every failing bundle (exit 2, nothing published). Determinism failures are listed in the same stop. The meta `score` field records the per-row route.
- **Synthetic data.** The synthetic matrices are now F-ordered, like the real route's.
- **Unchanged:** the CV code, trial selection, designation rule, cutoff and operating-point rules, calibration logic, folds, trials, the loader and the amendment.
- **Effect on the default `--synthetic` run** (old code vs new code):
  - Designation, every threshold, every F1, AP and ROC AUC, the operating points, coverage, tuning, and every HGB, LightGBM and count-baseline number are identical.
  - Only LR-family numbers moved, all by at most 8.4e-14:
    - Platt a and b, ECE, Brier and reliability means;
    - the recorded `validation_raw_max` of `A_baseline_recipe` (3.6e-15) and `B_lr` (1.4e-14);
    - four bootstrap re-selection percentiles (at most 3.6e-15).
  - The new code gives identical numbers on F- and C-ordered inputs.
  - The skops file hashes differ between any two serialisations, before and after the fix alike. skops names its array members by object id. The fitted LR coefficients are bitwise equal.

### Independent review of the fix

- **Verdict: safe to commit and run, no blockers.** The corruption experiments all stopped the build, except one: a threshold moved inside the validation range. The loader only refuses a threshold outside that range, and parity did not compare the threshold in the metadata. That gap existed before this fix.
- **Follow-ups applied after the review** (the same uncommitted tree):
  - **Guard A.** `guard_app_route` compares every LR-family validation score with the batch route (`raw_margin`) in the run. Both routes agree to about 1e-14 (7.1e-15 on 3,000 real-sized rows). If the difference exceeds `APP_ROUTE_MAX_DIFF` = 1e-9, the build stops with exit 2 and the model, protocol, the difference and the row index. This closes the blind spot where `app_margin` fed both the scores and the parity expectation. The batch result is used only for this comparison.
  - **Check C.** Parity reads `threshold_raw` from the metadata file on disk, in process and in the spawned worker, and the staged published file is read back. All must equal the shipped threshold exactly. A mismatch is collected with the other parity failures.
  - **Wording.** The bundle `score` text now says that LR and `baseline_recipe` are scored one row per call through the loader's route, and `baseline_count` one row per call with skops plus `decision_function` (the loader cannot load a 1-column model).
- **Run 2 consistency note.** Run 2 should land on the same best trials as Run 1, because cross-validation scoring is unchanged. This is a consistency note only. It is never used for selection.

### Facts for the next steps

- **A stale CV cache stops with exit 1**, early, at the first lookup (A/lr), before any cross-validation. Delete the Run 1 caches (see below) before Run 2.
- **A spawned parity worker that crashes before sending a result** gives an uncaught `EOFError` and exit 1. This fails closed (nothing is published) and is unchanged.
- **Lv5a-4 and Lv7b must score LR-family bundles one row per call**, and **must run on this same Mac.** Bit-equality of the per-row route was verified only on this machine. Apple Accelerate is not controlled by `threadpoolctl`: per-row scores were identical with and without the limit, but another machine's BLAS may round differently.

### Before Run 2

- **Run 2 starts from scratch on the new commit.** It re-derives every number: cross-validation, refits, designation, thresholds, calibration and bundles. Nothing from Run 1 is reused.
- **The owner deliberately removes the Run 1 CV caches.** These are `models/apk/lv5/cv_*.json`. They are keyed on commit `52541aa` and the code digest, so the trainer refuses them on a new commit. `folds_*.csv` and `trials_lv5.json` stay; their digests are registered in the amendment.
- **Extra time.** Scoring one row per call through the loader takes about 1.2 ms per row. Run 2 should take a few minutes longer than Run 1.

## Run 2 — locked

- **Commit:** `e96c864` (clean tree). **Date:** 25 Nov 2026. **Run from:** `/Users/kiyo/scam-lv5a3`, with `SHIELD_APK_DATA_ROOT=/Users/kiyo/scam-project` set inline for that one command. **Command:** `scripts/apk_lv5_fit.py --tune --workers 6`.
- **Before the run:** full gate on `e96c864` on both text heads.
  - MuRIL head: 1 failed, 3590 passed, 1 skipped (958 s).
  - Baseline head: 1 failed, 3590 passed, 1 skipped (827 s).
  - The one failure on both is the known L18 test (`tests/test_links_live.py::test_links_live`, roblox.ly on the refreshed OpenPhish list; see `reports/l18_link_list_drift.md`).
- **Before the run (caches):** the owner removed only the six Run 1 caches (`models/apk/lv5/cv_*.json`). `folds_*.csv`, `trials_lv5.json` and `lv5a2_summary.json` were kept.
- **Result:** exit code 0. **LOCKED designated `lightgbm`** (decided by F1).
- **Time:** tuning and refits 13m58s; total 19m25s.
- **Best trials** (the same as Run 1; a consistency note only, never used for selection): A lr 29, hgb 4, lightgbm 17; B lr 7, hgb 9, lightgbm 9.
- **Designation** (A validation F1, exact):

| Model | Best trial (A) | A validation F1 (exact) | F1 |
|---|---|---|---|
| lightgbm | 17 | 2522/2715 | 0.9289 |
| hgb | 4 | 5038/5431 | 0.9276 |
| lr | 29 | 4744/5299 | 0.8953 |

- **Margin over hgb:** 0.0013.
- **Exploratory paired intervals:** F1 difference hgb − lightgbm is [-0.0045, 0.0029]; AP difference interval is [-0.0056, 0.0006]. Both include 0, so lightgbm and hgb are a statistical tie and the registered F1 rule decided.
- **Original best-F1 threshold (OD8, superseded on 26 Nov):** `threshold_raw` -1.1193580359482234. A validation: F1 0.9289, precision 0.9095, recall 0.9492, FPR 0.0789 (TP 2522, FP 251, FN 135, TN 2929).
- **Caveat:** A validation is 45.52% malware, so real uploads will have more false alarms (as stated in the freeze record).
- **Build checks:**
  - All 10 bundles: parity 0 in process and in the worker, 0 flips, deterministic.
  - Worker peak memory 195 to 379 MiB (limit 1,536 MiB).
  - `app_eligible` is True only for `A_lightgbm`.
  - The in-run app-route guard (Guard A) and the published-threshold check (Check C) did not trip.
- **Files read:** the train, validation, time_train and time_validation membership files and the two source archives. The final holdout was read only for the K1 digest and key check. No dev-test file was opened.
- **Outputs:** `reports/apk_lv5_freeze.md` and `reports/apk_models_v2.md`; the ten bundles in `models/apk/lv5/` (git-ignored). The owner verified all 20 `.sha256` files (20 OK) and copied the bundles, summary and both reports to `~/lv5a3-run2-backup` (43 files).
- **Disclosure:** Run 1 printed a designation (lightgbm) and best trials before it stopped, and no freeze record was written. Run 2 re-derived everything from scratch, and its designation comes from the registered rule applied to its own validation scores. No Run 1 number was used.
- **Next:**
  - The owner commits the freeze record, the models report and this log (no bundles).
  - Then Lv5a-4 (dev-test scoring once). Lv5a-4 and Lv7b must score LR-family bundles one row per call and run on this same Mac.
  - Merge of `apk-lv5a3` into `apk-levels` only on the owner's word.

## Lv5a-4 build (dev-test scorer; synthetic data only, nothing real was scored)

- **Branch and base:** `apk-lv5a4` at `cd5836a` (Lv5a-3 run 2 locked, freeze record committed). **Date:** 25 Nov 2026. No real dev-test, final-holdout or `data/real/` file was opened. `SHIELD_APK_DATA_ROOT` and `SHIELD_APK_FINAL_HOLDOUT` were never set, and neither `--tune` nor `--reproduce-baselines` was run.
- **Built:** `scripts/apk_lv5_score_devtest.py` (S1–S5, K2, K3, the ledger, the cache, the dev-test half of `reports/apk_models_v2.md` and the OD15 acceptance gate) and `tests/test_apk_lv5a4.py`. `src/apk_splits.py`, `src/shield/`, the amendment and the trainer's selection, designation, threshold and calibration code are unchanged.
- **Ambiguities and how they were resolved (smallest action):**
  - *Which bundles are "the baselines".* The freeze lists ten bundles: `lr`, `hgb`, `lightgbm`, `baseline_count` and `baseline_recipe` for each protocol. Baseline (b) is `baseline_count` and (c) is `baseline_recipe`. Baseline (a), the training prior, has no locked bundle, so it is not scored or invented.
  - *Where the acceptance record goes.* The loader reads `<base>.accept.json`, so the record is written beside the locked bundle as `A_<designated>.accept.json`, only on a pass. The copy to `models/apk/permission_model_v2.*` is left to Lv5b (the design assigns only the record to Lv5a-4).
  - *How dev-test is unlocked.* No `apk_splits.py` edit was needed: `NAMES` already holds `dev_test` and `time_dev_test`, and `load_split` gates only `final_holdout`. The scorer calls `load_split` through a `FileGuard` subclass that adds those two files and still refuses `final_holdout.csv` (except the time loader's own digest and key check), `families.csv` and `data/real/`.
  - *One ledger line per run.* The line covers all ten bundles (digests and thresholds in two cells), is appended as `reserved` before scoring and rewritten in place as `complete` with the cache digest. A rerun, even after an incomplete reservation, needs `--again "reason"` and a committed tree; the owner must commit each run's ledger line and report before the next.
  - *Order of the refusals:* K2, S2 (ledger), then S1 (git and freeze), so a plain rerun gets the S2 message instead of a dirty-tree message.
- **Synthetic checks:** the end-to-end `--synthetic --out <folder>` run scored each of the ten bundles once, wrote one ledger line and refused a second run. Details of the test counts and the broken-scorer proofs are in the Lv5a-4 build report.


## Lv5a-4 audit fixes and owner commands

Baseline (a) now uses the malware share of each protocol's training rows. The ledger digest covers the exact cache manifest and every row and score file. Cached binary64 margins retain ties at the frozen cutoffs. The dev-test report includes the pooled, novel, seen, per-family, calibration, shortcut and app-effective readouts.

On the Run 2 Mac, use the clean, committed `apk-lv5a4` worktree. Run the first command and check that all five A confusion matrices match the freeze. Then run the second command once.

```sh
cd /Users/kiyo/scam-lv5a4 && OMP_NUM_THREADS=1 SHIELD_APK_DATA_ROOT=/Users/kiyo/scam-project PYTHONPATH=src /Users/kiyo/scam-project/.venv/bin/python scripts/apk_lv5_score_devtest.py --preflight-only --bundles /Users/kiyo/scam-lv5a3/models/apk/lv5
cd /Users/kiyo/scam-lv5a4 && OMP_NUM_THREADS=1 SHIELD_APK_DATA_ROOT=/Users/kiyo/scam-project PYTHONPATH=src /Users/kiyo/scam-project/.venv/bin/python scripts/apk_lv5_score_devtest.py --real --bundles /Users/kiyo/scam-lv5a3/models/apk/lv5
```

Preflight loads all ten frozen bundles, scores generated inputs, and checks A validation at each locked cutoff. The real run repeats the smoke test in a fresh interpreter. A second fresh interpreter loads and probes the estimators it will use before taking the ledger lock. Both workers start with one OpenMP, OpenBLAS, MKL and Accelerate thread. The real bootstrap uses 2,000 draws and seed 20261122.

S1 verifies the bytes of the registration and amendment against their pins. The reservation records the scoring commit and the scorer SHA-256. The report includes per-family AP minus prior with a paired bootstrap interval. Its Declared gaps section carries forward the validation omissions from the freeze and identifies undefined dev-test readouts.

After writing the report, PASS atomically replaces the designated acceptance file. FAIL removes that file even if it is malformed or references a different ledger. The ledger records the readable entry reference when present. A pending removal can be replayed after interruption.

If publication stops after ledger completion, use the following command on the same Mac. It verifies the scorer, reporting helpers and completed cache, then republishes the report and sidecar from the cached scores.

```sh
cd /Users/kiyo/scam-lv5a4 && OMP_NUM_THREADS=1 PYTHONPATH=src /Users/kiyo/scam-project/.venv/bin/python scripts/apk_lv5_score_devtest.py --publish-only --bundles /Users/kiyo/scam-lv5a3/models/apk/lv5
```

Use the scorer revision recorded in the ledger. Recovery verifies the bundles against the freeze at the recorded commit. It reads the validation half of `reports/apk_models_v2.md` from the recorded commit and compares the working validation bytes before publication. If the check fails, restore those validation bytes from that commit and repeat recovery. Keep the completed ledger and cache intact. A `reserved` line records an incomplete scoring attempt.

For an intentional new scoring attempt, commit the previous ledger and its report, then supply a written `--again` reason. Under the ledger lock, the scorer checks that both files are tracked and their working bytes match HEAD before reserving a new line.

### Synthetic review verification

Scratch scorers with each review defect restored failed their targeted tests. The failures covered a surviving stale acceptance record, an erroneous INCOMPLETE marker after ledger replacement, changed scorer bytes, changed validation bytes, an uncommitted prior run, a missing per-family AP difference, omitted frozen gaps, and bundle loading before registration and amendment verification. Recovery also has a regression for a later commit that annotates the freeze.

The standalone synthetic CLI scored all ten bundles once and exited 0. Its scratch ledger contained one completed entry. A second invocation without a reason exited 1 at S2.

### Owner decisions before the one-shot run (25 Nov 2026)
- If the scoring worker dies after "Ledger line N reserved" and before the line is completed (no cache), no score or metric has been seen. Commit the ledger and report, then rerun with --again "crash after reservation, before cache; no result seen". Scoring is deterministic on this Mac, so the rerun produces the same cache.
- If the report step crashes on real data after the ledger line is complete and before any ACCEPTANCE line prints, --publish-only refuses a changed scorer by design. Fix the report code in a reviewed commit, commit the ledger and report, then rerun with --again "report crash before verdict; no result seen".
- "Files opened" in the real run lists final_holdout.csv. That is the Lv5a-2 K1 digest and key-overlap check of the time split; no model scores it.

### Owner decision after the dev-test result (25 Nov 2026): ship LightGBM
- The pre-registered OD15 gate, as written, returned FAIL: lightgbm beat baseline_count (dF1 0.0962, 95% CI [0.0497, 0.1838]) and had a higher point F1 than baseline_recipe (dF1 0.0108) but the lower bound was -0.0003. The ledger line and the dev-test report are unchanged and still record FAIL.
- Owner clarification, made after seeing the result and disclosed as a deviation: the owner's intent for OD15 was to drop the designated model only if another model beat it on F1, not to retire it when superiority could not be proven. On A dev-test F1 at locked cutoffs no model beat lightgbm (lightgbm 0.8926, hgb 0.8859, lr 0.8833, baseline_recipe 0.8818, baseline_count 0.7965).
- Decision: Lv5b ships A_lightgbm at its locked threshold_raw -1.1193580359482234 (OD8, unchanged), replacing L3, with SHIELD_APK_MODEL=0 as the off switch. No threshold, model, or metric is changed in light of the dev-test. The acceptance sidecar is not hand-written as passed: Lv5b records an explicit owner-override acceptance that names this deviation and ledger line 1.
- Write-ups must state both facts: the strict gate failed by a hair, and the model was shipped by owner decision because it was the best model on F1 and far better than no model.

- **Lv5a-5 (26 Nov 2026).** Registered Protocol A LightGBM tuning at the 5% false-alarm ceiling. Synthetic checks only. Real validation and any deployment are owner actions. See [pre-registration](../docs/plans/apk_lv5a5_prereg.md) and [tuning report](apk_lv5a5_tuning.md).

Superseded on 26 Nov 2026: the app runs at the locked 5% threshold -0.41229120681306813; see 'Operating point (26 Nov 2026)'.

- **Operating point (26 Nov 2026):** The owner selected A_lightgbm's validation-locked 5% cutoff (`-0.41229120681306813`) for deployment because real uploads are mostly benign. Dev-test readouts at the locked point were recall 0.8509, FPR 0.0355 and F1 0.8977. The owner-reported Lv5a-5 outcome was `KEEP_CURRENT`.

The dev-test readouts at the 5% point were seen before this choice, so they are not clean estimates for it; the Level 7 final holdout gives the clean estimate.
