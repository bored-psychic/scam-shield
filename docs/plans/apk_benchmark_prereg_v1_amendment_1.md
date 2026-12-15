# Level 5a pre-registration amendment

**DRAFT until the owner commits it; Lv5a-3 must not start before it is committed.**

## Scope and load route

The frozen [benchmark pre-registration](apk_benchmark_prereg_v1.md) retains its population, recipe, memberships, baselines, readouts, bootstrap units and holdout protections. Its SHA-256 is `265b3a37d4bfd8025aeb6e41b665c376b2e847b4b272537905af6b6e2c1e1556`. This amendment replaces validation tuning with cross-validation inside train and changes the acceptance metric from AP to F1. It fixes the trial lists, folds, designation, operating points and load route before any candidate fit. The owner commits the amendment and records its digest before tuning. The trainer refuses a digest mismatch. [Design OD3, OD6 and OD15](apk_lv5a_design.md) · [Harness §§1–2](../../reports/apk_lv5a2_harness.md)

The reviewed harness state is `7f6f23d` on `apk-lv5a2`. The report describes generation in the then-uncommitted worktree, followed by the implementation and review commits. Set `SHIELD_APK_DATA_ROOT` inline to the absolute checkout path (the recorded run used `/Users/kiyo/scam-project`). Require both `data/reference/apk_kronodroid/` and `data/reference/apk_benchmark/v1/`. There is no fallback search. Verify the tracked pre-registration digest before loading. Refuse to start if `SHIELD_APK_FINAL_HOLDOUT` is set to any value. [Design OD16 and §4](apk_lv5a_design.md) · [Harness §§6 and 8](../../reports/apk_lv5a2_harness.md)

Use `apk_splits.load_split` only for the four train and validation memberships below. Verify each against the frozen pre-registration. For a time load only, the existing K1 guard verifies the holdout membership digest and checks for protected row keys. A collision stops the trainer. Only pass or failure leaves the guard. Neither dev-test opens in Lv5a-2 or Lv5a-3. Use `apk_splits.read_source` to verify each archive and CSV against both the pre-registration and `data/sources.yaml`. Select definite rows by `(file, row_index)` and read the 166 recipe v2.1 bits in `features_v2.NAMES` order. [Design §4](apk_lv5a_design.md) · [Harness §§6 and 8](../../reports/apk_lv5a2_harness.md)

## Frozen inputs and reproduction

All 287 of 287 baseline comparisons matched, including interval bounds. The harness compared 224 numbers to three decimals and 63 values as exact strings. A mismatch produces a `STOPPED` summary with the first difference and blocks both fold files and the trial list. The recorded second run produced identical bytes. These are validation baseline results. [Harness §§1–3, 6 and review of 24 Nov](../../reports/apk_lv5a2_harness.md)

| File | SHA-256 | Bytes |
|---|---|---:|
| `models/apk/lv5/folds_A.csv` | `7f41b2662d2074e4313cc79f9b53afde3b95b915f18972fe330a750801663133` | 1,698,459 |
| `models/apk/lv5/folds_B.csv` | `98461f18996ff664ffee8b46698dc4d1e55a7a6a7b523fe39f0443677c4759f6` | 1,486,951 |
| `models/apk/lv5/trials_lv5.json` | `3b32b153c4595043cbf3d12bdc98246ee6dad5092021f20dee15cac6c9719f76` | 17,346 |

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

## Cross-validation folds

Both assignment files preserve membership order by file and row index. The A columns are `file,row_index,group_id,fold`. The B columns are `file,row_index,group_id,block,in_cv`, with `in_cv = 0` for spanning packages. [Harness §4](../../reports/apk_lv5a2_harness.md)

**A.** Assign each class separately. Sort malware families and benign package units by descending row count, breaking ties by lower `group_id`. Place each whole unit in the fold with the fewest rows of that class, breaking ties by lower fold number. [Design OD3](apk_lv5a_design.md) · [Harness §4.1](../../reports/apk_lv5a2_harness.md)

| Fold | Malware rows | Benign rows | Rows | Malware families | Benign packages |
|---:|---:|---:|---:|---:|---:|
| 1 | 7,765 | 4,465 | 12,230 | 1 | 3,797 |
| 2 | 5,198 | 4,465 | 9,663 | 67 | 3,797 |
| 3 | 5,198 | 4,465 | 9,663 | 100 | 3,798 |
| 4 | 5,423 | 4,465 | 9,888 | 2 | 3,798 |
| 5 | 5,256 | 4,464 | 9,720 | 2 | 3,797 |
| **Total** | **28,840** | **22,324** | **51,164** | **172** | **18,987** |

**B.** Order packages by earliest valid `HighestModDate`. Take the zero-based cut at floor(kN/10) for k = 1–9. Equal dates go together into the later block. Exclude whole packages whose latest date crosses a block boundary from cross-validation. Fold j trains on blocks 1 to 4+j and tests on block 5+j. Every retained training date must precede the first test date. Here N is the count of B train packages. Dates serve only to build folds. [Design OD3](apk_lv5a_design.md) · [Harness §4.2](../../reports/apk_lv5a2_harness.md)

| Fold | Train blocks | Test block | Train malware | Train benign | Test malware rows (packages) | Test benign rows (packages) |
|---:|---|---:|---:|---:|---:|---:|
| 1 | 1–5 | 6 | 956 | 14,853 | 49 (37) | 2,923 (2,859) |
| 2 | 1–6 | 7 | 1,005 | 17,776 | 620 (478) | 2,960 (2,784) |
| 3 | 1–7 | 8 | 1,625 | 20,736 | 3,765 (3,014) | 95 (74) |
| 4 | 1–8 | 9 | 5,390 | 20,831 | 3,555 (3,049) | 175 (124) |
| 5 | 1–9 | 10 | 8,945 | 21,006 | 3,433 (3,160) | 89 (79) |

### Declared limitations and review decisions

The following decisions are reproduced from the [Lv5a-2 review carry-forward](apk_lv5a_design.md#lv5a-2-review-carry-forward).

- **Lv5a-3.** In A, 191 packages cross folds, covering 2,133 rows (4.17% of A train, with 2,053 malware and 80 benign). Merging families that share a package puts 47 families and 98.3% of A malware in one group. Keep the registered folds and declare the limitation in the amendment. Report each trial's cross-validation score as registered and after excluding those rows from the test folds, plus per-fold scores.
- **Lv5a-3.** A fold 1 contains malware from a single family. Folds 4 and 5 each contain malware from two families. Report per-fold scores.
- **Lv5a-3.** B cross-validation excludes 6,365 rows (4,669 malware and 1,696 benign across 1,279 packages) because their dates span blocks. Keep them in the final fit and report B per-fold scores. B never ships.
- **Lv5b / Level 7 checklist.** Set `SHIELD_APK_DATA_ROOT` inline per command and keep it out of shell profiles. `test_local_freeze_matches_preregistration` skips without it and hashes the dev-test and holdout files when it points to the freeze. Run that test once deliberately with the variable set during the Level 7 freeze. `scripts/apk_validation_baselines.py` and the pre-registration's reproduction command also require it.
- **Lv5a-3.** Map `LogisticRegression` penalties `l1` and `l2` to `l1_ratio=1.0` and `l1_ratio=0.0`, respectively. Verify with one tiny fit per setting that the coefficients match the old penalty path and record the mapping in the amendment.
- **Lv5a-3 note.** The per-fold date check in `apk_models.py` lines 310–313 is redundant with the block-order check. No action.

## Trial specification

Use the same 30 configurations per model on each protocol. The following strings come verbatim from `draw_rules` in the digest-locked trial file. The tables below specify the ranges, fixed parameters and individual draws. [Design OD4](apk_lv5a_design.md) · [Harness §5](../../reports/apk_lv5a2_harness.md)

1. One numpy.random.default_rng(42). LR trials 1-30 are drawn first, then the shared GBM trials 1-30.
2. Within a trial, parameters are drawn in the order of the design's OD4 table.
3. Log-uniform on [lo, hi]: exp(rng.uniform(log lo, log hi)).
4. Integer log-uniform on [a, b]: min(b, floor(exp(rng.uniform(log a, log(b + 1))))).
5. Uniform on [lo, hi]: rng.uniform(lo, hi). l1 or l2: ('l1', 'l2')[rng.integers(2)].
6. LightGBM uses the GBM draws unchanged, renamed by gbm_to_lightgbm.

| Model | Sampled (30 trials) | Fixed |
|---|---|---|
| LR | `C` log-uniform on [10⁻³, 10³]; `penalty` `l1` or `l2` with equal probability | `liblinear`, balanced, `random_state=42`, `max_iter=2000`: baseline (c)'s solver settings (P:82) |
| HGB | `learning_rate` log-uniform on [0.01, 0.3]; `max_leaf_nodes` integer log-uniform on [4, 128]; `max_iter` integer log-uniform on [50, 1,000]; `min_samples_leaf` integer log-uniform on [5, 200]; `l2_regularization` log-uniform on [10⁻³, 10]; `max_features` uniform on [0.5, 1.0] | `early_stopping=False`, balanced, `random_state=42`, `max_depth=None`, other parameters at their defaults |
| LightGBM | The same 30 draws as HGB, mapped to `learning_rate`, `num_leaves`, `n_estimators`, `min_child_samples`, `reg_lambda` and `colsample_bynode` | `objective='binary'`, balanced, `subsample=1`, `colsample_bytree=1`, `max_depth=-1`, `deterministic=True`, `force_col_wise=True`, `num_threads=1`, `seed=42`, `verbose=-1` |

### LR trials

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

### Shared HGB and LightGBM trials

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

## Tuning, designation and thresholds

- **OD3 and OD5.** “The best trial is the one with the highest mean cross-validation metric.” On A compute pooled average precision within each family-grouped held-out fold. On B compute ROC AUC within each held-out time block. Average the five values equally. Use unit row weights and balanced class weights in every fit. A tie goes to the lower trial number. Use the registered folds for selection and report the A sensitivity analysis and per-fold values specified above. Refit the chosen configuration once on the entire training side for that protocol, without consulting validation. [Design §2.1 and §6.4](apk_lv5a_design.md)
- **OD4.** “Early stopping stays off in every fit.” This includes HGB cross-validation and the full refit. [Design §2.1](apk_lv5a_design.md)
- **OD2.** “The designated candidate is the model with the highest F1 on A validation. There is no preference for the simpler model.” Compare each candidate at its own maximum-F1 cutoff. Compare F1 ratios exactly. For exact equality use higher pooled A validation AP, then higher ROC AUC. If the candidates are still tied, the build stops without choosing and the owner decides; no fixed model order is applied, so that no model type is preferred. Record every F1, AP and F1 margin before dev-test. [Design §2.1 and §6.6](apk_lv5a_design.md)
- **OD8.** “The shipped threshold is the cutoff with the highest F1 on A validation for the designated model.” Consider distinct raw validation scores. Flag raw ≥ cutoff, take the higher cutoff for equal F1, and apply no FPR ceiling. Lock before dev-test. Report precision, recall and achieved FPR on A validation and, after unlock, A dev-test. A validation is 45.52% malware. A lower malware share in real uploads can increase the share of flags that are false alarms. [Design §2.1 and §7](apk_lv5a_design.md)
- **Registered operating points.** For each model on its own validation side, at both 1% and 5% FPR choose “the greatest recall within the ceiling, with ties broken by the lower FPR and then the higher threshold, and with an all-negative point included.” Report recall and achieved FPR at those locked points. For stability report benign support, bootstrap re-selection ranges and performance at the locked threshold. [Design §§6.5 and 7.2](apk_lv5a_design.md)
- **OD7.** Fit Platt scaling to each locked model's raw scores on its own validation side “for reporting only”. Use two-fold group cross-fitting for validation ECE. Report ECE, Brier score and a reliability table from cached dev-test scores. The app uses the raw cutoff. [Design §7.4](apk_lv5a_design.md)
- **OD15.** “The lower bound of each paired percentile 95% F1 difference must also strictly exceed zero.” Freeze the designation, candidate specification, baseline fits and thresholds before unlock. On pooled A dev-test compare designated F1 separately with registered count-only (b) and recipe LR (c) refits. Each of the three uses its own best-F1 A validation threshold. Require both point differences and both paired lower bounds above zero. Pair the same sampled units and hold thresholds fixed across the registered 2,000 draws (seed 20261122). Report AP and paired AP differences, family recall at 1% FPR and time results separately from acceptance. Score each locked model once on its own dev-test after owner freeze approval. Only the accepted designated A fit ships, without refit. On failure retire L3 and abstain. [Design OD1, OD15 and §§2, 6](apk_lv5a_design.md)
- **OD10 and OD11.** “Score only when at least 2 of the 166 recipe bits are set.” Skip unreadable or empty manifests and fewer than 2 set bits. Report sparse validation coverage and count abstentions as unflagged for the app-effective readout. Above 4,096 distinct permission names skip the model and raise the Suspicious floor through `apps.permission_flood` in Lv5b. [Design §§2 and 9](apk_lv5a_design.md)

## Bundle and freeze record

Write the library-native artifact (skops for LR and HGB, text for LightGBM). Record the library and exact version, protocol and eligibility, ordered recipe names, score definition, thresholds, calibration and training counts in the metadata. Store finite `decision.validation_raw_min` and `decision.validation_raw_max` from A validation. Require `validation_raw_min < threshold_raw <= validation_raw_max`. [Design OD13, §§10.1–10.3 and Lv5a-1 review carry-forward](apk_lv5a_design.md)

Record the model digest, both registration digests, all eight membership digests copied from the frozen text, archive and member CSV digests, recipe hash/version/upstream revision, trial list and digest, and fold digests. Record the clean git commit, Python version, platform, UTC build time and installed library versions. Refuse a pin mismatch (numpy 2.5.3, scikit-learn 1.9.1, lightgbm 4.7.0, threadpoolctl 3.7.0). Record seeds, all trial means and per-fold scores, selection and margins, operating-point statistics, stability, parity, determinism and worker memory. Check save/load parity on every real model, including spawned-worker scores. The owner commits the freeze record before dev-test. Lv5a-4 writes the acceptance sidecar only on a pass, with the same model SHA-256 and `passed: true`. [Design §§10.2–10.5 and 13](apk_lv5a_design.md) · [Harness §1](../../reports/apk_lv5a2_harness.md)

### Loader review carry-forward

The [Lv5a-1 review](apk_lv5a_design.md#lv5a-1-review-carry-forward) assigns the following items to their owning slices.

- **Accepted risk (10.3).** The loader trusts the digests in `meta.json` and `accept.json` without independently verifying those files. The schema allowlist limits which types skops can deserialize.
- **Lv5a-3.** The skops type allowlist was built from synthetic fits. A trial setting that stores a new type, for example HGB `categorical_features` or `monotonic_cst`, would be refused. Run the section 10.4 parity check on each real model.
- **Lv5a-3 note.** The LightGBM header must match exactly, including `objective=binary sigmoid:1` and LF line endings. A CRLF copy is refused.
- **Lv5b.** The loader does not compare the metadata values `min_set_bits`, `max_declarations` or `positive_class` with the code constants. Decide whether to compare them.
- **Lv5b.** Every failure uses the same single stderr line and discards the specific reason. Consider retaining the reason on `ApkAnalysis`.
- **Lv5a-2 or Lv5b (low risk).** B12 tests the version mismatch on LR only. No explicit test covers a missing `meta.json` or model file.
- The trainer computes the range from the A-validation data, and the loader uses the stored bounds solely to check the threshold. (accepted, Lv5a-3 writes them)

## Owner decisions at commit (24 Nov 2026)

| Item | Decision |
|---|---|
| Best-F1 cutoff equal to the minimum A-validation raw score (including constant scores) | Lv5a-3 stops, writes no bundle, and reports the validation scores and the cutoff. The owner decides in a new amendment version. No alternative cutoff is chosen automatically. |
| Fold-file formats (harness section 4) and draw conventions (harness section 5) | Confirmed as written in this amendment. |
| OD2 exact-tie order | Higher pooled A validation AP, then higher ROC AUC, then stop and the owner decides (no fixed model order). |

## Signature

Committed by ____________________

Date ____________________

Commit ____________________
