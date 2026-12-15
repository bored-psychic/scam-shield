# Lv5a-2 harness: data root, folds, trial lists and baseline reproduction

Written by Claude (Opus, high effort) on 2026-11-24, in the worktree `/Users/kiyo/scam-lv5a2` on branch `apk-lv5a2` at `24be2af`, uncommitted. Spec: `docs/plans/apk_lv5a_design.md` section 13 (Lv5a-2 row), OD3, OD4, OD6, OD16, sections 4, 11 (X8) and 12.3. Train and validation sides only. Nothing was tuned or selected. No model bundle was written. No dev-test was opened, and the final holdout was opened only by the K1 guard (section 8). Nothing under `data/real/` was opened. There were no network calls.

Command (one run, about 32 s; a second run gave byte-identical outputs):

```zsh
cd /Users/kiyo/scam-lv5a2 && SHIELD_APK_DATA_ROOT=/Users/kiyo/scam-project PYTHONPATH=src \
  /Users/kiyo/scam-project/.venv/bin/python scripts/apk_lv5_fit.py --reproduce-baselines
```

## 1. Verdict

**BASELINES REPRODUCED.** All 287 expected values match, including the interval bounds. The script compares 224 numbers at three decimals and 63 values as exact strings. It writes the fold and trial files only after every value matches.

The installed versions equal the `requirements.txt` pins: numpy 2.5.3, scikit-learn 1.9.1, lightgbm 4.7.0, threadpoolctl 3.7.0.

## 2. What was compared

All but 12 of the 287 expected values are parsed at run time from the tracked pre-registration (`docs/plans/apk_benchmark_prereg_v1.md`, SHA-256 `265b3a37d4bfd8025aeb6e41b665c376b2e847b4b272537905af6b6e2c1e1556`, PL:252). The 12 literals in `src/apk_models.py` were checked by hand against the pre-registration text. They comprise nine draw counts of 2,000, six pooled (P:93) and three macro (P:106), and three contributing-family values of "18 of 19" (P:106). [Pooled draws at line 622](../src/apk_models.py#L622), [macro draws and contributing families at lines 635–636](../src/apk_models.py#L635-L636).

The script formats both sides of decimal comparisons with `format(x, ".3f")`. Every comparison requires exact string equality.

| Source | Numbers | Count |
|---|---|---:|
| P:84–91 | Validation malware prior; ROC AUC and PR AUC with both 95% bounds, for baselines (a) prior, (b) count and (c) recipe, A and B | 2 + 36 |
| P:93 | "All 2,000 draws were valid per protocol" (pooled valid draws, per baseline) | 6 |
| P:97, P:99 | Validation rows with an exact training profile, "all" rows, malware and benign, A and B | 4 |
| P:108–112 | Family macro ROC AUC, AP and recall at 1% and 5% FPR, with both bounds, for the three baselines | 36 |
| P:106 | Macro valid draws (2,000) and contributing families (18 of 19), per baseline | 6 |
| P:116–134 | Baseline (c) per family: support, ROC AUC and AP with bounds, recall at 1% and 5% FPR, valid draws (19 families × 10) | 190 + 1 |
| P:45–46, P:60–61 | Train and validation malware and benign rows (A and B); B packages | 6 |
| **Total** | | **287** |

**Not compared.** The "shared-class package" rows (P:98, P:100) were not compared. Their package set is computed over all definite rows, including final-holdout rows, so computing them would be an exploratory count on the final holdout (K7).

## 3. Reproduction table

### 3.1 Pooled validation (P:84–93)

| Metric | Expected | Observed | Match |
|---|---:|---:|---|
| A validation malware prior | 45.52% | 45.52% | match |
| A Prior ROC AUC | 0.500 | 0.500 | match |
| A Prior ROC AUC low | 0.500 | 0.500 | match |
| A Prior ROC AUC high | 0.500 | 0.500 | match |
| A Prior PR AUC | 0.455 | 0.455 | match |
| A Prior PR AUC low | 0.276 | 0.276 | match |
| A Prior PR AUC high | 0.578 | 0.578 | match |
| A Prior valid draws | 2000 | 2000 | match |
| A Count ROC AUC | 0.884 | 0.884 | match |
| A Count ROC AUC low | 0.835 | 0.835 | match |
| A Count ROC AUC high | 0.924 | 0.924 | match |
| A Count PR AUC | 0.817 | 0.817 | match |
| A Count PR AUC low | 0.641 | 0.641 | match |
| A Count PR AUC high | 0.896 | 0.896 | match |
| A Count valid draws | 2000 | 2000 | match |
| A Recipe ROC AUC | 0.954 | 0.954 | match |
| A Recipe ROC AUC low | 0.927 | 0.927 | match |
| A Recipe ROC AUC high | 0.975 | 0.975 | match |
| A Recipe PR AUC | 0.950 | 0.950 | match |
| A Recipe PR AUC low | 0.881 | 0.881 | match |
| A Recipe PR AUC high | 0.976 | 0.976 | match |
| A Recipe valid draws | 2000 | 2000 | match |
| B validation malware prior | 92.56% | 92.56% | match |
| B Prior ROC AUC | 0.500 | 0.500 | match |
| B Prior ROC AUC low | 0.500 | 0.500 | match |
| B Prior ROC AUC high | 0.500 | 0.500 | match |
| B Prior PR AUC | 0.926 | 0.926 | match |
| B Prior PR AUC low | 0.918 | 0.918 | match |
| B Prior PR AUC high | 0.934 | 0.934 | match |
| B Prior valid draws | 2000 | 2000 | match |
| B Count ROC AUC | 0.916 | 0.916 | match |
| B Count ROC AUC low | 0.891 | 0.891 | match |
| B Count ROC AUC high | 0.938 | 0.938 | match |
| B Count PR AUC | 0.987 | 0.987 | match |
| B Count PR AUC low | 0.982 | 0.982 | match |
| B Count PR AUC high | 0.991 | 0.991 | match |
| B Count valid draws | 2000 | 2000 | match |
| B Recipe ROC AUC | 0.965 | 0.965 | match |
| B Recipe ROC AUC low | 0.955 | 0.955 | match |
| B Recipe ROC AUC high | 0.973 | 0.973 | match |
| B Recipe PR AUC | 0.996 | 0.996 | match |
| B Recipe PR AUC low | 0.994 | 0.994 | match |
| B Recipe PR AUC high | 0.997 | 0.997 | match |
| B Recipe valid draws | 2000 | 2000 | match |

### 3.2 Family macro, A validation (P:106–112)

| Metric | Expected | Observed | Match |
|---|---:|---:|---|
| A Prior macro ROC AUC | 0.500 | 0.500 | match |
| A Prior macro ROC AUC low | 0.500 | 0.500 | match |
| A Prior macro ROC AUC high | 0.500 | 0.500 | match |
| A Prior macro AP | 0.043 | 0.043 | match |
| A Prior macro AP low | 0.038 | 0.038 | match |
| A Prior macro AP high | 0.136 | 0.136 | match |
| A Prior macro recall 1% FPR | 0.000 | 0.000 | match |
| A Prior macro recall 1% FPR low | 0.000 | 0.000 | match |
| A Prior macro recall 1% FPR high | 0.000 | 0.000 | match |
| A Prior macro recall 5% FPR | 0.000 | 0.000 | match |
| A Prior macro recall 5% FPR low | 0.000 | 0.000 | match |
| A Prior macro recall 5% FPR high | 0.000 | 0.000 | match |
| A Prior macro valid draws | 2000 | 2000 | match |
| A Prior macro contributing families | 18 of 19 | 18 of 19 | match |
| A Count macro ROC AUC | 0.865 | 0.865 | match |
| A Count macro ROC AUC low | 0.820 | 0.820 | match |
| A Count macro ROC AUC high | 0.907 | 0.907 | match |
| A Count macro AP | 0.215 | 0.215 | match |
| A Count macro AP low | 0.185 | 0.185 | match |
| A Count macro AP high | 0.431 | 0.431 | match |
| A Count macro recall 1% FPR | 0.050 | 0.050 | match |
| A Count macro recall 1% FPR low | 0.017 | 0.017 | match |
| A Count macro recall 1% FPR high | 0.089 | 0.089 | match |
| A Count macro recall 5% FPR | 0.381 | 0.381 | match |
| A Count macro recall 5% FPR low | 0.259 | 0.259 | match |
| A Count macro recall 5% FPR high | 0.520 | 0.520 | match |
| A Count macro valid draws | 2000 | 2000 | match |
| A Count macro contributing families | 18 of 19 | 18 of 19 | match |
| A Recipe macro ROC AUC | 0.933 | 0.933 | match |
| A Recipe macro ROC AUC low | 0.895 | 0.895 | match |
| A Recipe macro ROC AUC high | 0.968 | 0.968 | match |
| A Recipe macro AP | 0.578 | 0.578 | match |
| A Recipe macro AP low | 0.501 | 0.501 | match |
| A Recipe macro AP high | 0.778 | 0.778 | match |
| A Recipe macro recall 1% FPR | 0.523 | 0.523 | match |
| A Recipe macro recall 1% FPR low | 0.394 | 0.394 | match |
| A Recipe macro recall 1% FPR high | 0.660 | 0.660 | match |
| A Recipe macro recall 5% FPR | 0.710 | 0.710 | match |
| A Recipe macro recall 5% FPR low | 0.563 | 0.563 | match |
| A Recipe macro recall 5% FPR high | 0.835 | 0.835 | match |
| A Recipe macro valid draws | 2000 | 2000 | match |
| A Recipe macro contributing families | 18 of 19 | 18 of 19 | match |

### 3.3 Per family, baseline (c), A validation (P:116–134)

All 190 values and the family count match. The table shows the observed values, which are identical to the registered row at three decimals.

| Family ID | Support | ROC AUC [95% CI] | AP [95% CI] | Recall 1% | Recall 5% | Valid draws | All 10 match |
|---:|---:|---|---|---:|---:|---:|---|
| 7 | 58 | 0.983 [0.979, 0.987] | 0.422 [0.354, 0.733] | 0.328 | 0.948 | 1261 | yes |
| 24 | 397 | 0.995 [0.994, 0.996] | 0.986 [0.979, 0.995] | 0.965 | 0.992 | 1261 | yes |
| 46 | 66 | 0.972 [0.969, 0.974] | 0.711 [0.642, 0.871] | 0.712 | 0.924 | 1261 | yes |
| 75 | 291 | 0.995 [0.992, 0.998] | 0.927 [0.882, 0.984] | 0.935 | 1.000 | 1261 | yes |
| 78 | 10 | 0.895 [0.890, 0.900] | 0.703 [0.702, 0.709] | 0.700 | 0.700 | 1261 | yes |
| 85 | 43 | 0.946 [0.942, 0.950] | 0.539 [0.475, 0.715] | 0.535 | 0.721 | 1261 | yes |
| 105 | 390 | 0.946 [0.940, 0.951] | 0.720 [0.688, 0.885] | 0.338 | 0.662 | 1261 | yes |
| 108 | 83 | 0.994 [0.991, 0.996] | 0.762 [0.663, 0.934] | 0.940 | 0.988 | 1261 | yes |
| 123 | 45 | 0.765 [0.748, 0.780] | 0.069 [0.066, 0.177] | 0.022 | 0.022 | 1261 | yes |
| 130 | 26 | 0.923 [0.916, 0.930] | 0.388 [0.357, 0.484] | 0.385 | 0.423 | 1261 | yes |
| 137 | 140 | 0.975 [0.972, 0.979] | 0.723 [0.672, 0.875] | 0.579 | 0.757 | 1261 | yes |
| 145 | 60 | 0.723 [0.717, 0.729] | 0.296 [0.248, 0.458] | 0.333 | 0.483 | 1261 | yes |
| 162 | 198 | 0.926 [0.923, 0.929] | 0.781 [0.753, 0.870] | 0.636 | 0.803 | 1261 | yes |
| 175 | 22 | 0.821 [0.809, 0.832] | 0.049 [0.040, 0.152] | 0.182 | 0.227 | 1261 | yes |
| 180 | 59 | 0.962 [0.959, 0.966] | 0.599 [0.529, 0.780] | 0.661 | 0.797 | 1261 | yes |
| 187 | 220 | 0.965 [0.959, 0.971] | 0.633 [0.586, 0.845] | 0.350 | 0.545 | 1261 | yes |
| 192 | 124 | 0.966 [0.960, 0.973] | 0.494 [0.442, 0.766] | 0.258 | 0.927 | 1261 | yes |
| 230 | 29 | 0.997 [0.994, 0.999] | 0.682 [0.545, 0.921] | 1.000 | 1.000 | 1261 | yes |
| 237 | 396 | 0.938 [0.931, 0.944] | 0.621 [0.582, 0.844] | 0.250 | 0.553 | 1261 | yes |

### 3.4 Row counts and exact-profile overlap

| Metric | Expected | Observed | Match |
|---|---:|---:|---|
| A malware with exact training profile | 1508 / 2657 | 1508 / 2657 | match |
| A benign with exact training profile | 2608 / 3180 | 2608 / 3180 | match |
| B malware with exact training profile | 4577 / 7841 | 4577 / 7841 | match |
| B benign with exact training profile | 404 / 630 | 404 / 630 | match |
| A Recipe per-family rows | 19 | 19 | match |
| A train malware / benign rows | 28840 / 22324 | 28840 / 22324 | match |
| A validation malware / benign rows | 2657 / 3180 | 2657 / 3180 | match |
| B train packages | 32361 | 32361 | match |
| B validation packages | 7409 | 7409 | match |
| B train malware / benign rows | 17047 / 22791 | 17047 / 22791 | match |
| B validation malware / benign rows | 7841 / 630 | 7841 / 630 | match |

## 4. Folds (OD3)

The fold files are git-ignored, in `models/apk/lv5/`. Each lists the A train or B train membership rows in membership order, sorted by file and row index. They hold row keys and unit IDs only, with no features, labels or scores.
- `folds_A.csv`: `file,row_index,group_id,fold`, with fold 1–5.
- `folds_B.csv`: `file,row_index,group_id,block,in_cv`, with block 1–10. `in_cv` is 0 for a package whose latest date falls in a later block than its earliest.

### 4.1 A: family-grouped 5-fold on A train

Rule (OD3, as specified): each class is assigned separately. Units (`group_id`: malware family or benign package) are sorted by row count, largest first, with ties going to the lower `group_id`. Each unit goes to the fold holding the fewest rows of its class, with ties going to the lower fold. Asserted: every unit holds one class, and no unit straddles two folds. The counts below add up to A train.

| Fold | Malware rows | Benign rows | Rows | Malware families | Benign packages |
|---:|---:|---:|---:|---:|---:|
| 1 | 7,765 | 4,465 | 12,230 | 1 | 3,797 |
| 2 | 5,198 | 4,465 | 9,663 | 67 | 3,797 |
| 3 | 5,198 | 4,465 | 9,663 | 100 | 3,798 |
| 4 | 5,423 | 4,465 | 9,888 | 2 | 3,798 |
| 5 | 5,256 | 4,464 | 9,720 | 2 | 3,797 |
| **Total** | **28,840** | **22,324** | **51,164** | **172** | **18,987** |

Totals match A train: 28,840 malware and 22,324 benign, 172 families and 19,159 units (R:47).

**Observations for the owner (no change made):**
- **Fold 1's malware is one family (7,765 rows), and folds 4 and 5 have two families each.** This is risk 17 of the design: the seven largest families start in train, so the per-class greedy rule gives a few folds whose whole malware side is one or two families. Each fold's AP will then mostly measure one or two families, and the five per-fold values will vary a lot. The design already reports the per-fold values (6.4).
- **191 packages in A train have rows in two or more folds.** The fold unit is `group_id`, as the design specifies. P:41 resolves each package to one side, not to one unit, so on the same side a package can sit in two malware families, or in a family and as a benign package. These are different rows of the same package (repackaged copies), and they end up on both sides of a cross-validation cut. The design's rule allows this. Report it, or choose a package-aware rule before the amendment.

### 4.2 B: time-ordered folds on B train

Rule (OD3, as specified): the 32,361 B train packages are sorted by earliest valid `HighestModDate` (parsed as in `apk_splits.time_sides`). Cut dates are taken at zero-based floor(k × N / 10), k = 1–9. A package goes to the block given by the number of cut dates at or before its earliest date, so equal dates enter the later block together. A package whose latest date falls in a later block is left out of cross-validation (`in_cv = 0`). Fold j trains on blocks 1 to 4 + j and is scored on block 5 + j.

Asserted:
- no retained package spans two blocks;
- blocks are strictly time ordered (the latest row date of block k is before the earliest of block k + 1);
- no fold's training rows have a date at or after its test block's first row date.

Every B train row has a valid date. Cut dates: 2010-09-29, 2011-02-07, 2011-04-12, 2011-05-28, 2011-06-27, 2011-07-15, 2011-10-09, 2012-09-04, 2013-07-24.

| Block | Malware rows | Benign rows | Malware packages | Benign packages |
|---:|---:|---:|---:|---:|
| 1 | 641 | 2,755 | 444 | 2,743 |
| 2 | 96 | 3,091 | 81 | 3,090 |
| 3 | 49 | 3,108 | 44 | 3,108 |
| 4 | 74 | 3,072 | 57 | 3,072 |
| 5 | 96 | 2,827 | 83 | 2,824 |
| 6 | 49 | 2,923 | 37 | 2,859 |
| 7 | 620 | 2,960 | 478 | 2,784 |
| 8 | 3,765 | 95 | 3,014 | 74 |
| 9 | 3,555 | 175 | 3,049 | 124 |
| 10 | 3,433 | 89 | 3,160 | 79 |
| Left out (`in_cv = 0`) | 4,669 | 1,696 | 451 | 828 |
| **Total** | **17,047** | **22,791** | | |

Totals match B train: 17,047 malware and 22,791 benign.

| Fold | Train blocks | Test block | Train malware | Train benign | Test malware rows (packages) | Test benign rows (packages) |
|---:|---|---:|---:|---:|---:|---:|
| 1 | 1–5 | 6 | 956 | 14,853 | 49 (37) | 2,923 (2,859) |
| 2 | 1–6 | 7 | 1,005 | 17,776 | 620 (478) | 2,960 (2,784) |
| 3 | 1–7 | 8 | 1,625 | 20,736 | 3,765 (3,014) | 95 (74) |
| 4 | 1–8 | 9 | 5,390 | 20,831 | 3,555 (3,049) | 175 (124) |
| 5 | 1–9 | 10 | 8,945 | 21,006 | 3,433 (3,160) | 89 (79) |

**Observations for the owner (no change made):**
- **The B folds are very unbalanced over time.** Folds 1 and 2 test on blocks with 49 and 620 malware rows (37 and 478 packages). Folds 3 to 5 test on blocks with 95, 175 and 89 benign rows. Fold 1's ROC AUC therefore rests on 37 malware packages, and folds 3–5 rest on 74–124 benign packages. The early training folds are about 6% malware. This is the B prior shift (P:60–64) seen inside train.
- **6,365 B train rows (1,279 packages, 16.0%) are left out of cross-validation** because their dates span blocks. They stay in the final fit, as OD3 says.

## 5. Trial lists (OD4)

The file `models/apk/lv5/trials_lv5.json` is git-ignored. It holds the seed, the draw rules, the fixed parameters of each model and 30 trials each for LR, HGB and LightGBM. It is canonical JSON (`indent=1`, sorted keys, LF), and floats are stored as their exact round-trip `repr`. No trial was run.

The design fixes the generator and the ranges. It does not fix the draw order or how an integer log-uniform value is formed. These rules are proposed here and are recorded in the file, for the amendment:
1. One `numpy.random.default_rng(42)`. LR trials 1–30 are drawn first, then the shared GBM trials 1–30.
2. Within a trial, parameters are drawn in the order of the OD4 table.
3. Log-uniform on [lo, hi]: `exp(rng.uniform(log lo, log hi))`.
4. Integer log-uniform on [a, b]: `min(b, floor(exp(rng.uniform(log a, log(b + 1)))))`. Both ends are reachable.
5. Uniform: `rng.uniform(lo, hi)`. Penalty: `('l1', 'l2')[rng.integers(2)]`.
6. LightGBM reuses the GBM draws, renamed: `learning_rate`→`learning_rate`, `max_leaf_nodes`→`num_leaves`, `max_iter`→`n_estimators`, `min_samples_leaf`→`min_child_samples`, `l2_regularization`→`reg_lambda`, `max_features`→`colsample_bynode`.

Fixed parameters (from the OD4 table):
- LR: `liblinear`, balanced, `random_state=42`, `max_iter=2000`.
- HGB: `early_stopping=False`, balanced, `random_state=42`, `max_depth=None`.
- LightGBM: `objective='binary'`, balanced, `subsample=1`, `colsample_bytree=1`, `max_depth=-1`, `deterministic=True`, `force_col_wise=True`, `num_threads=1`, `seed=42`, `verbose=-1`.

**Note for Lv5a-3.** In scikit-learn 1.9.1, `LogisticRegression(penalty=...)` is deprecated (removed in 1.10). The L1 or L2 choice is expressed as `l1_ratio` = 1.0 or 0.0, and the default `l1_ratio=0.0` is L2, which is how baseline (c) gets L2. Lv5a-3 should map `penalty` to `l1_ratio` and record that mapping in the amendment. Checked by inspecting the signature, with no fit.

### 5.1 LR trials

| Trial | C | penalty |
|---:|---:|---|
| 1 | 44.02874346669274 | l2 |
| 2 | 141.7710381103998 | l1 |
| 3 | 15.282984560029114 | l1 |
| 4 | 714.0590204667271 | l1 |
| 5 | 36.88401686611544 | l2 |
| 6 | 0.00587059061632863 | l2 |
| 7 | 0.5038666653302235 | l2 |
| 8 | 363.57158464469734 | l1 |
| 9 | 7.297779219740473 | l1 |
| 10 | 0.45759913302484856 | l2 |
| 11 | 0.02309044648709163 | l1 |
| 12 | 0.0024149243836288073 | l2 |
| 13 | 92.42448343433196 | l1 |
| 14 | 35.36115488569461 | l2 |
| 15 | 0.1340157400042114 | l1 |
| 16 | 228.41610834181873 | l2 |
| 17 | 46.805941171978695 | l2 |
| 18 | 0.6314311783487491 | l1 |
| 19 | 0.0018315660917405199 | l2 |
| 20 | 12.53988978568029 | l1 |
| 21 | 29.415276526364963 | l1 |
| 22 | 0.09014718067142277 | l2 |
| 23 | 0.1670160607628392 | l1 |
| 24 | 0.01370339430808289 | l1 |
| 25 | 0.006019064982095856 | l2 |
| 26 | 0.02298561320787307 | l1 |
| 27 | 10.444411351196589 | l2 |
| 28 | 99.09897815599513 | l1 |
| 29 | 15.907085376082929 | l1 |
| 30 | 98.52780515323208 | l1 |

### 5.2 HGB and LightGBM trials (the same draws)

| Trial | learning_rate | max_leaf_nodes / num_leaves | max_iter / n_estimators | min_samples_leaf / min_child_samples | l2_regularization / reg_lambda | max_features / colsample_bynode |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0.15443101913824767 | 15 | 118 | 62 | 0.003622512847791625 | 0.5999541012375542 |
| 2 | 0.010253566800545517 | 61 | 366 | 67 | 1.3271381209008228 | 0.72945788776917 |
| 3 | 0.06919898255218529 | 6 | 70 | 59 | 0.07662752960683013 | 0.7826180532405944 |
| 4 | 0.13489506822685748 | 36 | 262 | 39 | 0.01643616120887586 | 0.5154089172839698 |
| 5 | 0.044165640996929656 | 8 | 170 | 116 | 0.008624976957027764 | 0.529151370844533 |
| 6 | 0.026039828981319985 | 11 | 363 | 39 | 1.3664471413649368 | 0.8321567701636938 |
| 7 | 0.03983663722161394 | 67 | 82 | 5 | 0.0022918777219894304 | 0.8611796752982251 |
| 8 | 0.04811147524182623 | 7 | 224 | 8 | 0.6099321139745852 | 0.7230781377870154 |
| 9 | 0.03654387120154073 | 11 | 330 | 19 | 0.0022418145176583866 | 0.5590029510602577 |
| 10 | 0.26353571802887915 | 93 | 407 | 13 | 7.528448942550654 | 0.8893754519828974 |
| 11 | 0.1145338173360641 | 19 | 113 | 7 | 4.07764662233947 | 0.7278881449168055 |
| 12 | 0.01990284804799867 | 11 | 283 | 9 | 2.6696672655581555 | 0.879259764917605 |
| 13 | 0.11554044189792134 | 17 | 327 | 43 | 0.3975451012379536 | 0.5422221605699445 |
| 14 | 0.041133716604383676 | 4 | 219 | 16 | 0.0037852690645872665 | 0.5517014838612758 |
| 15 | 0.07379420999917059 | 7 | 799 | 42 | 0.024405022823263723 | 0.7954577457407084 |
| 16 | 0.01080647573392536 | 111 | 212 | 90 | 0.002142495900907414 | 0.7433291654190801 |
| 17 | 0.05306812350536794 | 103 | 277 | 28 | 0.011692372756973133 | 0.6657844986712761 |
| 18 | 0.05876195989482202 | 18 | 53 | 105 | 3.8427584600236435 | 0.5701245444993054 |
| 19 | 0.06582313509640496 | 5 | 374 | 14 | 0.4342007194932407 | 0.8634973071434413 |
| 20 | 0.136579509185986 | 5 | 778 | 11 | 0.001411400362706845 | 0.7774262346957417 |
| 21 | 0.035309957053420285 | 71 | 563 | 16 | 6.480336835889807 | 0.6454589190700593 |
| 22 | 0.05765033469544373 | 9 | 826 | 9 | 0.0015123157584674867 | 0.717548530001519 |
| 23 | 0.2923203421480638 | 88 | 471 | 134 | 3.7478876083754282 | 0.7594291801932245 |
| 24 | 0.029286368148972824 | 58 | 363 | 19 | 0.002387078340945938 | 0.873394805674513 |
| 25 | 0.024416645993365148 | 103 | 102 | 7 | 2.110817511694799 | 0.576642158312247 |
| 26 | 0.01839928846184205 | 32 | 687 | 10 | 0.017429891818596086 | 0.8887024191205888 |
| 27 | 0.272587207040513 | 22 | 76 | 5 | 0.00829132845971217 | 0.5659111088932605 |
| 28 | 0.10022683822535883 | 6 | 228 | 64 | 0.21108940555349773 | 0.5998878258300289 |
| 29 | 0.15409531291165635 | 48 | 457 | 8 | 0.003126188884712962 | 0.9637812755032538 |
| 30 | 0.03866083239963325 | 11 | 216 | 57 | 6.644970055250355 | 0.6432231134410276 |

## 6. Digests for the amendment (OD6)

| File | SHA-256 | Bytes |
|---|---|---:|
| `models/apk/lv5/folds_A.csv` | `7f41b2662d2074e4313cc79f9b53afde3b95b915f18972fe330a750801663133` | 1,698,459 |
| `models/apk/lv5/folds_B.csv` | `98461f18996ff664ffee8b46698dc4d1e55a7a6a7b523fe39f0443677c4759f6` | 1,486,951 |
| `models/apk/lv5/trials_lv5.json` | `3b32b153c4595043cbf3d12bdc98246ee6dad5092021f20dee15cac6c9719f76` | 17,346 |

A second run regenerated all three files with the same bytes (`write_once` compared each digest and reported `unchanged`). The script refuses to overwrite a file whose bytes differ.

Data digests verified by the harness on every run, against the tracked pre-registration:

| Membership | SHA-256 (P:11–18) |
|---|---|
| `time_train.csv` | `f9c391e918ce60d364c27347b8c31256f840d8abf0dbe9c64c2af283a4f591cd` |
| `time_validation.csv` | `eef9ce92d3bb7043feab1e90e2ee9678141ec64c068e5df71e5bba916dd68e26` |
| `train.csv` | `bc15a76476e84cba53b73538cd1f0679e03f65d5710ab98d4a53ba95f24b2250` |
| `validation.csv` | `e34993dca8fc6db9d16fd70ce2c510fd0b5ce2abdd3c354530d67650ddf05d3c` |

| Source archive / CSV | SHA-256 (P:28–29; also equal to `data/sources.yaml`) |
|---|---|
| `real_malware_v1.zip` / `real_malware_v1.csv` | `03aa36a9c3aa3430523fcf87042659562e5af3219688562087107817095cb8cd` / `157b1f7745a229ecca776e799fef59381c04cbb36c9aa83ef3c956f98edbf049` |
| `real_legitimate_v1.zip` / `real_legitimate_v1.csv` | `21f6d507321856eefa6c40a31f484d3e532b5dea23144e3c2a9470161bd5f782` / `607bd44e494b1a230f999f65314361eed9105e799a8ac29ab8f079e4be462347` |

Pre-registration SHA-256: `265b3a37d4bfd8025aeb6e41b665c376b2e847b4b272537905af6b6e2c1e1556`. Load route, for the amendment:
- `SHIELD_APK_DATA_ROOT` (absolute path, no fallback) → `apk_splits.load_split` for `train`, `validation`, `time_train` and `time_validation` only. Each membership digest is checked against P:11–18. The time loads run the K1 guard.
- `apk_splits.read_source` → each archive and member CSV digest is checked against both P:28–29 and `data/sources.yaml`.
- Rows are selected by `(file, row_index)`. Each selected row must be a definite source row (malware: positive ratio and a family; benign: zero ratio).
- The 166 recipe v2.1 columns are read as `uint8` in `features_v2.NAMES` order.

## 7. X8 and the permission totals above 4,096

**X8 (section 11).** All six namespaced columns are present in both source headers. Set counts on the training sides:

| Column | A train rows set | B train rows set |
|---|---:|---:|
| `ADD_VOICEMAIL` | 11 | 2 |
| `READ_VOICEMAIL` | 0 | 0 |
| `WRITE_VOICEMAIL` | 0 | 0 |
| `INSTALL_SHORTCUT` | 36 | 10 |
| `UNINSTALL_SHORTCUT` | 4 | 2 |
| `SET_ALARM` | 14 | 10 |

**`READ_VOICEMAIL` and `WRITE_VOICEMAIL` are never 1 in A train or B train.** No model can learn a weight for them from this data, so their bits carry no signal in any Lv5 fit. `ADD_VOICEMAIL` (11 and 2 rows), the two shortcut permissions and `SET_ALARM` are rare, too.

**Released permission totals above 4,096 (section 12.3, item 1), train and validation sides only.** The release's definition of these columns is unverified (R:76), so a zero is an indication, not parity.

| Side | Column | Class | Rows | Above 4,096 | Not numeric | Max |
|---|---|---|---:|---:|---:|---:|
| A train | `nr_permissions` | malware | 28,840 | 0 | 0 | 97 |
| A train | `nr_permissions` | benign | 22,324 | 0 | 0 | 63 |
| A train | `total_perm` | malware | 28,840 | 0 | 0 | 124 |
| A train | `total_perm` | benign | 22,324 | 0 | 0 | 93 |
| A validation | `nr_permissions` | malware | 2,657 | 0 | 0 | 38 |
| A validation | `nr_permissions` | benign | 3,180 | 0 | 0 | 40 |
| A validation | `total_perm` | malware | 2,657 | 0 | 0 | 42 |
| A validation | `total_perm` | benign | 3,180 | 0 | 0 | 48 |
| B train | `nr_permissions` | malware | 17,047 | 0 | 0 | 97 |
| B train | `nr_permissions` | benign | 22,791 | 0 | 0 | 35 |
| B train | `total_perm` | malware | 17,047 | 0 | 0 | 124 |
| B train | `total_perm` | benign | 22,791 | 0 | 0 | 53 |
| B validation | `nr_permissions` | malware | 7,841 | 0 | 0 | 60 |
| B validation | `nr_permissions` | benign | 630 | 0 | 0 | 39 |
| B validation | `total_perm` | malware | 7,841 | 0 | 0 | 74 |
| B validation | `total_perm` | benign | 630 | 0 | 0 | 49 |

There are zero rows above 4,096 on every side, and the largest value is 124. This matches the expected result in section 12.3.

## 8. Files opened

The version check reads `worktree/requirements.txt` before the file guard starts. Within the guard, an audit hook (`sys.addaudithook`, event `open`) checks every `open` and records each data file and tracked input that is opened.
- Under `$SHIELD_APK_DATA_ROOT/data/`, it allows only the two source archives and the four train and validation memberships.
- It allows `final_holdout.csv` only when the call stack is `load_split('time_*')` → `_verified_membership('final_holdout')`, which is the K1 guard.
- It refuses everything else under the data root's `data/`, any path with a `data/real` component anywhere, and any write under the data root. The interpreter's own `.venv` inside the data root is exempt from the write refusal, because Python may write `.pyc` files there.

The guard recorded the following files in first-open order.

| # | File | Role |
|---:|---|---|
| 1 | `worktree/docs/plans/apk_benchmark_prereg_v1.md` | tracked input |
| 2 | `$SHIELD_APK_DATA_ROOT/data/reference/apk_benchmark/v1/train.csv` | membership |
| 3 | `$SHIELD_APK_DATA_ROOT/data/reference/apk_benchmark/v1/validation.csv` | membership |
| 4 | `worktree/data/sources.yaml` | tracked input |
| 5 | `$SHIELD_APK_DATA_ROOT/data/reference/apk_kronodroid/real_malware_v1.zip` | source archive |
| 6 | `$SHIELD_APK_DATA_ROOT/data/reference/apk_kronodroid/real_legitimate_v1.zip` | source archive |
| 7 | `$SHIELD_APK_DATA_ROOT/data/reference/apk_benchmark/v1/time_train.csv` | membership |
| 8 | `$SHIELD_APK_DATA_ROOT/data/reference/apk_benchmark/v1/final_holdout.csv` | K1 guard read through load_split (digest and key check only) |
| 9 | `$SHIELD_APK_DATA_ROOT/data/reference/apk_benchmark/v1/time_validation.csv` | membership |

Refused during the run: 0.
- No `dev_test.csv` or `time_dev_test.csv` was opened.
- `families.csv` was not opened.
- Nothing under `data/real/` was opened.
- `final_holdout.csv` appears only as the K1 guard read. The guard checks the file's digest against P:13 and compares its row keys with each time membership. It returns nothing, and only its pass or fail reaches the harness. Both time loads passed. No count, key or other value from the file appears in any output.

## 9. Tests

The initial slice added 41 tests in `tests/test_apk_lv5a2.py` using synthetic inputs or tracked project files. The review checks are recorded below.

| Design id | Test |
|---|---|
| D1 | A changed membership byte raises `Split digest mismatch`, and nothing is fitted (spy) |
| D2 / K2 | `SHIELD_APK_FINAL_HOLDOUT` set to `"0"`, `"1"` or `""` stops the harness before the data root is resolved |
| D3 / K1 | A spy on `_verified_membership` during the A load sees only `train` and `validation` |
| D4 | A protected key in a time membership: the guard's `ValueError` reaches the trainer (`apk_lv5_fit.reproduce`), and no output directory is created |
| D5 / K5 | `dev_test`, `final_holdout`, `time_dev_test`, `families` or an unknown name is refused, and so is an unknown protocol |
| D6 | The data root is unset, empty, relative or missing a directory: refused, naming the variable. The unresolved stand-in never guesses a location. |
| D7 | Version pin mismatch refused (fake version function) |
| D12 | A package split across blocks; a block-1 date after block 2 starts; a training date after a test block starts: each raises its assertion. Also equal dates join the later block, a package spanning blocks leaves cross-validation, fold j trains on blocks 1 to 4 + j, and a row with no valid date is refused. |
| D13 | A unit moved to a second fold raises the assertion. The greedy rule is checked on a worked example, and units holding both classes are refused. |
| Guard | K1 read allowed only through `load_split('time_*')`; direct opens of `final_holdout.csv`, `dev_test.csv`, `time_dev_test.csv` and `families.csv` refused; `load_split('final_holdout')` refused even with the flag set to `1`; `data/real` paths and writes under the data root refused |
| Sources | Archive digest mismatch refused; the pre-registration and `sources.yaml` must agree |
| OD4 | The trial list is identical across draws, inside every range, the same between HGB and LightGBM, and changes with the seed |
| Outputs | `write_once` never overwrites different bytes |
| Comparison | The registered tables parse to 6 + 3 + 19 rows, and 281 comparison rows built from them all match. One value moved by 0.001 gives exactly one mismatch. |
| X8 / 12.3 | Aggregate-only counts, and a missing header column is detected |

Mutation checks were run in memory on a scratch copy, never committed. Each mutation made at least one new test fail:
- the guard-frame check removed;
- the A straddle check removed;
- the B split check removed;
- the B block-order check removed;
- K2 accepting only `"1"`;
- the comparison loosened to two decimals;
- the split allow-list loosened;
- the `data/real` check removed;
- equal dates moved to the earlier block;
- the write refusal removed;
- fold ties going to the higher fold.

Results:
- `tests/test_apk_lv5a.py`, `tests/test_apk_lv2b.py`, `tests/test_apk_lv2c.py` and `tests/test_apk_lv5a2.py`: **170 passed, 2 skipped** (`test_apk_lv2b.py:305`, KronoDroid zips are not in the worktree; `test_apk_lv2c.py:86`, the freeze is not in the worktree). Those two tests already skipped in this worktree before the change.
- `tests/test_apk_lv5a2.py` alone: 41 passed.

**pytest runs without `SHIELD_APK_DATA_ROOT`.** The existing test `test_local_freeze_matches_preregistration` (`tests/test_apk_lv2c.py:84`) hashes all eight membership files when `apk_splits.OUTPUT` exists. That includes `dev_test.csv`, `time_dev_test.csv` and `final_holdout.csv`. With the variable set, it would open the dev-tests, which this slice forbids. It was not edited (rule 5).

## 10. Decisions and deviations

1. **The final holdout and the K1 guard are a clarification of the prompt, not a design deviation.** The prompt said the harness must never open the holdout. Design K1 and D4 keep the time loader's guard. The owner decided (2026-11-24): follow K1 and D4. `final_holdout.csv` may be opened only by the `load_split` guard. The guard returns no rows, labels or scores, fails closed, and its error reaches the trainer (test D4). The file is listed only as "K1 guard read". Every other open of the holdout, and any open at all of a dev-test, is refused (section 8).
2. **The tests are in a new file, `tests/test_apk_lv5a2.py`, not in `tests/test_apk_lv5a.py`.** Design section 12 names `test_apk_lv5a.py`, but the prompt says not to touch existing tests. The new file should be added to the section 12 gate list (PL:218).
3. **D8, D9, D10 and D11 are not built.** This slice writes no bundle, there is no amendment yet, and nothing is tuned. They belong to Lv5a-3, once the owner commits the amendment with the digests in section 6.
4. **`apk_splits.read_source` also checks the archives against the pre-registration (P:28–29), not only against `data/sources.yaml`.** The two must agree.
5. **The unset data root returns a stand-in, not an error at import.** With the variable unset or invalid, `apk_splits.INPUT` and `OUTPUT` are an object that reports `exists() == False` and raises `DataRootError`, naming the variable, on any path use. This keeps the existing skip test working without a fallback location. The harness calls `use_data_root()` strictly at start, so it raises at once.
6. **The trial-list draw rules are proposed** (section 5). The design fixes only the generator and the ranges.
7. **The fold file formats are proposed** (section 4).
8. **Not done here (open carry-forward).** The Lv5a-1 carry-forward item "B12 tests the version mismatch on LR only; no test covers a missing `meta.json` or model file" belongs to `permission_model` tests. This slice does not touch app code or existing tests (rules 5 and 6), so it stays open for Lv5b.
9. **Two side notes for the owner.**
   - The pre-registration's reproduction command (`write_build(s.OUTPUT)`) and `scripts/apk_validation_baselines.py` now need `SHIELD_APK_DATA_ROOT`.
   - `apk_validation_baselines.py` computes its shared-class package rows over all definite rows, including final-holdout rows (section 2). It was not run.

## Review of 24 Nov

**SAFE TO MERGE.** The review found no blockers.

- The expected-value description now identifies the literals and their sources, and the file inventory includes the version check's `requirements.txt` read before the guard.
- The earlier “write NO summary file” instruction was corrected. On a mismatch the CLI writes the `STOPPED` summary with the first difference, exits with status 1, and writes no folds or trial files. A synthetic test checks both that outcome and the matching run, which writes all four files. [Mismatch and success test](../tests/test_apk_lv5a2.py#L529).
- A second test counts all 287 expected values and checks that the parser rejects a missing row in each registered table. Both tests failed under their targeted mutations and passed after the source files were restored byte for byte. [Comparison coverage and parser test](../tests/test_apk_lv5a2.py#L563).
- The design now lists the Lv5a-2 tests in the gates, moves D8–D11 to Lv5a-3, and records the fold, data-root and logistic regression decisions for the amendment and the owning slices. [Design carry-forward](../docs/plans/apk_lv5a_design.md#lv5a-2-review-carry-forward).
