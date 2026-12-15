# Lv5a design: permission-model comparison and the replacement of the frozen L3 scorer

Written by Claude (design role, `docs/plans/apk_levels.md` section 15) on 2026-11-24, on branch `apk-lv5a` at `5fcc41c` (`apk-levels` at `ee68980` plus the 24 Nov status sync). Revised the same day, on top of `932dc4b`, to record the owner's answers to OD1–OD19. Design only: no code, test, model, data file or dependency has changed, and nothing was fitted or scored for this document. The fitting and scoring slices run in Claude Code with Opus (tool split of 2026-11-23, PL:302). The build prompt is the owner's approval.

**Status of the decisions.** The owner answered all 19 decisions on 2026-11-24. Eleven were accepted as recommended (OD1, OD5, OD6, OD7, OD9, OD10, OD12, OD14, OD16, OD17, OD19). Seven were changed or extended (OD2, OD3, OD4, OD8, OD11, OD13, OD15), and OD18 was accepted with one exception, set by OD11. Section 2.1 gives each of these eight in full: the owner's decision first, then the superseded recommendation, then the reason. The owner subsequently resolved the scikit-learn format (OD13), confirmed HGB early stopping is off (OD4), and changed the acceptance metric to F1 (OD15).

Scope: Lv5a, the three-way model comparison (PL:174), plus the parts of Lv5b that the comparison cannot be designed without: calibration, the shipping rule and the app contract (PL:175). Lv5c, the category models (PL:176), is out of scope.

**Source tags.** Every quoted number carries a tag:
- `R:n` is line n of `reports/lv5_data_readiness.md`.
- `P:n` is line n of `docs/plans/apk_benchmark_prereg_v1.md`.
- `PL:n` is line n of `docs/plans/apk_levels.md`.
- `F:n` is line n of `reports/lv7_freeze_checklist.md`.
- `I:n` is line n of `reports/lv4c_evidence_inventory.md`.
- `K:n` is line n of `reports/apk_classifier_v1.md`.
- `TM:n` is line n of `reports/apk_test_map.md` and `BT:n` is line n of `reports/bugs_triage_by_level.md`. Both files are read from `apk-levels` at `834e2e2`, because neither is on this branch (C9).
- A `path:n` tag is that source file and line.
- `Cn` is command n in section 17, run for this design.

A number without a tag is a value this design proposes (a search range, a cap, a fold count). Each such value sits in an owner decision or in a table marked "proposed". Arithmetic on tagged numbers is shown inline.

## 1. What Level 5a replaces

**Today.**
- `analyse_apk` calls `permission_classifier.score(manifest)` (`src/shield/apps/apk.py:590`). A `True` result adds `apps.permission_profile`, a fixed Suspicious floor with no threat category (I:100, I:157, `src/shield/apps/threat_labels.py:62`). A `True` or `False` result adds the fact `permission_model` (`apk.py:591–597`). `None` adds nothing. The failure path `_failed` (`apk.py:341`) never calls the scorer.
- The model is the slice L3 logistic regression in the git-ignored `models/apk/permission_classifier_v1.json`. That file is absent from this worktree and present only in the main checkout (C1). Its SHA-256 is `5a3d68c9…6f1b` (R:89, F:11, C3). It uses C = 10 (K:39) and threshold 0.9039 (K:38, C3) over 209 features (K:24, C3). It was fitted on TUNADROMD: 4,465 raw rows (K:15) collapsed to 479 unique profiles (K:22), each profile weighted equally, with the threshold set at validation FPR ≤ 5% (`scripts/train_apk_classifier.py:104`).
- It scores only when the manifest has at least two `android.permission.*` names and at least two of its own features are set (`src/shield/apps/permission_classifier.py:19`, `:37`).

**Why it is replaced.**
1. **Wrong namespaces.** `vector()` builds every name as `android.permission.` plus the suffix (`permission_classifier.py:13`). A correct declaration can never set its three voicemail features. The two launcher shortcut features and `SET_ALARM` are absent from it altogether (R:93–98, C3, `BUGS.md:108`).
2. **It cannot be measured on the registered benchmark.** 92 of its 209 suffixes have no KronoDroid column. 117 are shared, and 114 of those have the same exact name (R:89, C3). Level 7 cannot score L3 on KronoDroid rows.
3. **Different protocol.** L3 was evaluated on a random split of another dataset, grouped by profile, with neither families nor time held out. The registered comparators are refits on KronoDroid (R:100, P:82).

**What Lv5a builds.**
- Three candidates: logistic regression (LR), scikit-learn `HistGradientBoostingClassifier` (HGB) and LightGBM.
- Each is fitted on recipe v2.1: 166 requested-permission bits, SHA-256 `d912eda0…e21e` (R:71, P:31, C2).
- Hyperparameters are tuned by cross-validation inside each protocol's training side, with 30 random-search trials per model (OD3, OD4). Validation is never used for tuning. It compares the three tuned models, sets the threshold and fits calibration.
- They follow the registered protocol (P:70–78) and are compared on equal terms (section 6). One candidate is designated before any dev-test is opened: the one with the highest F1 on A validation (OD2).
- Lv5b ships the designated A LightGBM bundle at its locked threshold through the same call site, replacing L3 (OD13, OD14). The runtime requires a genuine PASS or an explicit owner-override acceptance record (sections 10.3 and 10.6). Set `SHIELD_APK_MODEL=0` to turn the model off (OD15).

## 2. Decision summary

The pre-registration fixes the following. They are not open:
1. Malware is the positive class, and each row has unit weight for point estimates. The readouts are ROC AUC, AP and recall at the locked 1% and 5% FPR thresholds, with the achieved FPR. They are repeated on the novel-profile subset, per family and as a family macro on A. Intervals use a 2,000-draw group bootstrap with seed 20261122 (P:70–74).
2. Operating thresholds are chosen on each protocol's own validation side only (P:70). P:70 also says hyperparameters are selected only on validation. OD3 replaces that with cross-validation inside train, which uses neither validation nor dev-test. The amendment records this as a declared deviation (section 16, item 10). Each protocol fits its own models. A model fitted on one protocol is never scored on the other protocol's dev-test. Nothing is fitted or scored on the family final holdout before Lv7b (P:54).
3. OD15 supersedes the registered AP gate (P:76) with pooled A dev-test F1. The two registered comparators and the positive lower 95% bound for each paired difference are kept. Family recall at 1% FPR and time results remain report-only (P:66, P:76).
4. Candidate specification, thresholds and baseline fits are frozen before dev-test is unlocked. Each locked model scores its own dev-test once, the scores are cached, and a ledger line is appended (P:76, P:78).

This document decides the following:

5. Only the A-protocol fit of the designated candidate can ship or reach the final holdout (OD1). B fits are research output.
6. Each model is saved in its own library's format and run by that library in the app: LightGBM's text model file, and skops for both scikit-learn models (section 16, item 9). There is no custom evaluator and no model format of our own (OD13). Nothing is pickled (PL:175, PL:235).
7. The model can raise a result to Suspicious at most and never lowers one. It abstains on unreadable, empty, sparse or over-cap input, and the Report shows no probability (section 9). Report schema stays `"6"`, with no new fact key and no new Report field. One new evidence id, `apps.permission_flood`, raises a manifest with more than 4,096 distinct permission names to at least Suspicious (OD11).
8. Every Lv5a choice that a dev-test result could pressure goes into a pre-registration amendment, committed before the first candidate fit (OD6). That includes the cross-validation folds, the 30 trial configurations per model, the winner rule and the threshold rule.
9. `SHIELD_APK_MODEL=0` turns the model off with no code change (OD15).

**Owner decisions** (answered 2026-11-24):

| OD | Question | Options | Owner decision | Reason |
|---|---|---|---|---|
| OD1 | Which fit may reach the family final holdout, and which file ships? | (a) Only the designated A-protocol candidate, exactly as locked in Lv5a-3, with no refit. Lv7b scores it together with the A baselines (b) and (c). B fits never reach it. (b) Refit the designated specification on A train + validation before shipping. (c) Rebuild B without the shared packages so that a B fit becomes eligible. | **(a)**, accepted as recommended. | B train shares 35 packages and 13 malware families with the final holdout (R:63). (b) would ship a model that neither the dev-test nor Lv7 measured, and it would use up the validation set that calibration and thresholds need. (c) changes a frozen membership and needs a new pre-registration version. |
| OD2 | How is one candidate chosen out of three before the dev-test opens? | (a) Pooled A validation AP, with a preference for the simpler model within noise. (b) Dev-test all three and ship the passing one with the highest dev-test AP. (c) Dev-test only the designated candidate. (d) The highest F1 on A validation. | **Changed to (d)** (section 2.1). All three are still dev-tested once for the report. The F1 margins are reported as plain numbers. | Superseded: (a). One plain rule, fixed before any dev-test is opened. |
| OD3 | How are hyperparameters chosen? | (a) On validation: A by pooled AP, B by ROC AUC. (b) AP on both. (c) Cross-validation inside train only. | **Replaced by (c)** (section 2.1): family-grouped 5-fold on A train by AP, time-ordered folds on B train by ROC AUC. Validation is never used for tuning. | Superseded: (a). Validation stays clean for the comparison, the threshold and calibration. |
| OD4 | Tuning budget | (a) 12 fixed configurations per model. (b) Library defaults. (c) Random search with an equal budget. | **Replaced by (c)** (section 2.1): 30 random-search trials per model, declared in advance. HGB early stopping is off in every fit. | Superseded: (a) and the allowance for fold-only early stopping. An equal, pre-declared trial count. |
| OD5 | Training weights and repeated profiles | (a) Unit row weight and `class_weight='balanced'` for every candidate and baseline. (b) Collapse identical (vector, label) rows with 1/n weights, as L3 did. (c) Unit weight without class balancing. | **(a)**, accepted as recommended. | This matches the registered baselines (b) and (c): balanced, unit weight, no profile weighting (P:82). A paired difference then reflects the model, not the weighting. Memorisation is measured instead (section 8). |
| OD6 | Where the Lv5a choices are recorded | (a) In a pre-registration amendment, `docs/plans/apk_benchmark_prereg_v1_amendment_1.md`, committed and hashed before the first candidate fit. The trainer refuses to run if its hash differs. (b) In this design only. | **(a)**, accepted as recommended. | The pre-registration is frozen by hash (PL:252). The search spaces and trial lists, the folds, the selection metrics, the winner rule, the threshold rule and the gate are all choices that a later result could pressure. The repository already handles this with amendments (`docs/plans/sms_v2_prereg_amendment_1.md`). |
| OD7 | Calibration | (a) Platt scaling on the raw score, fitted on A validation, for reporting only: ECE, Brier score and a reliability table on A dev-test from the cache. Validation ECE comes from 2-fold group cross-fitting. The verdict uses the raw-score threshold. B gets its own Platt fit, also for reporting. (b) Isotonic regression. (c) No calibration. | **(a)**, accepted as recommended. | The app shows no probability (section 9), so calibration is a measurement, not an input. Platt scaling is monotone, so it leaves the ranking metrics and thresholds unchanged. Isotonic regression is piecewise constant, so it creates ties, and with 630 benign rows on B validation (R:18) it overfits. |
| OD8 | Shipped operating point | (a) The locked 1% FPR threshold. (b) The 5% threshold, as L3 used. (c) The highest-F1 cutoff on A validation. | **Replaced by (c)** (section 2.1). No false-positive cap. The report states the FPR at the cutoff and that A validation is close to balanced. | Superseded: (a). One operating rule that balances misses and false alarms, with the cost stated in the report. |
| OD9 | Shortcut and repeated-profile readouts beyond the pre-registration | (a) Add the section 8 readouts, labelled exploratory and not used as gates. (b) Add a gate, which means amending acceptance. (c) Registered readouts only. | **(a)**, accepted as recommended. | Permission count alone already reaches validation ROC AUC .884 on A and .916 on B (P:87, P:90). An exact training profile exists for 56.76% to 82.01% of validation rows (R:105, P:97, P:99). The reader needs to see how much of any gain survives within count strata and on unseen profiles. Changing acceptance after the baselines' validation numbers are known is weaker than reporting the extra readouts. |
| OD10 | Eligibility: how few permissions are too few to score | (a) Score only when at least 2 of the 166 recipe bits are set. An all-zero vector is never scored. (b) At least 1 bit. (c) At least 3 bits. | **(a)**, accepted as recommended. | This keeps L3's gate size (`permission_classifier.py:37`), now counted on the recipe. `extract_v2` returns all zeros for missing manifest data, so zero means "nothing seen", not "nothing requested" (`src/shield/apps/features_v2.py:7–8`, R:85). Lv5a-3 reports the share of validation rows under the gate. The app-effective readout counts those rows as not flagged. |
| OD11 | Manifests with more than 4,096 permission declarations | (a) The model abstains, and `extract_v2` stays as it is. (b) Change `extract_v2` to check the 166 names directly against the set. (c) (a), plus a visible Suspicious floor. | **Extended to (c)** (section 2.1): the model skips the file, and the new evidence id `apps.permission_flood` raises the result to at least Suspicious. Built in Lv5b. | Superseded: (a) alone. Padding a manifest past the cap must not make a file disappear from the model without a trace. |
| OD12 | SDK-qualified permission tags | (a) Keep our definition: `uses-permission`, `uses-permission-sdk-23` and `uses-permission-sdk-m` all set the bit (`features_v2.py` `OUR_DEFINITION`, `tests/test_apk_lv2b.py:122`). Record KronoDroid's unknown handling as a limit. (b) Count `uses-permission` only. | **(a)**, accepted as recommended: all three tag variants set the bit. | KronoDroid's handling of these tags is unverified (R:106) and cannot be checked without APKs. (b) would change a recipe definition on a guess. |
| OD13 | Model file format and runtime dependency | (a) One JSON format for all three types, run by one pure-Python evaluator. (b) O5 as first written: LightGBM's text model at runtime, HGB as a JSON export of its trees. (c) The real library of whichever model wins, with no format of our own. | **Replaced by (c)** (section 2.1). LightGBM text and skops for both scikit-learn models. No custom evaluator or model format of our own. Lv5a-1 becomes a loader, a wrapper and a parity test. | Superseded: (a). The library's tested code runs the prediction, and a parity test checks the save-and-load path. |
| OD14 | Evidence id, fact and copy | (a) Keep `apps.permission_profile`, the fact key `permission_model` and all current copy. The new model replaces L3 at the same call site. Edit the plan's Lv5b row to match. (b) Add a new id, `apps.malware_model`, as the plan's Lv5b row says (PL:175). | **(a)**, accepted as recommended. | The evidence is still a permission profile. Replacing the model keeps the mapping count at 68 (`threat_labels.py:67`). OD11's new supporting id then moves it to 69 (section 12.2). The existing monotonicity tests keep their meaning. An id containing "malware" sits badly with wording rule 7 (PL:22). With the copy unchanged, a fixture Report changes only where the model's answer changes. |
| OD15 | Acceptance gate and deployment | Apply the amended F1 gate at the locked A-validation thresholds. | **Owner decision after the result:** ship designated LightGBM at its locked threshold with a genuine PASS or an explicit owner-override acceptance record (section 10.6). It replaces L3. | The gate result stays on record. `SHIELD_APK_MODEL=0` turns the model off, and the Lv5b demo check measures behaviour at the shipped threshold. |
| OD16 | How the trainer finds the git-ignored data | (a) `SHIELD_APK_DATA_ROOT`: an absolute path to a checkout that holds `data/reference/apk_kronodroid/` and `data/reference/apk_benchmark/v1/`. Digests are checked against the tracked pre-registration, as now. There is no fallback search. (b) Run Lv5a-2 to Lv5a-4 in the main checkout. (c) Copy the data into the worktree. | **(a)**, accepted as recommended. | The data exists only in the main checkout (C1). (b) disturbs whatever branch that checkout has checked out. (c) makes more copies of licensed data (O3, PL:233). |
| OD17 | Dev-test prediction caches and their ledger | (a) Per-row caches stay git-ignored under `data/reference/apk_benchmark/cache_lv5/`. A tracked ledger, `reports/apk_devtest_ledger.md`, records the cache digests. `reports/apk_models_v2.md` holds aggregates only. (b) Commit the caches under `reports/eval_preds/`, as the plan's "Done when" line suggests (PL:178). | **(a)**, accepted as recommended. | Under O3 the data stays local and the model is never published (PL:233). The Lv7 checklist also keeps raw rows and predictions in a local cache (F:166). A separate ledger keeps Lv7's "refuse a second final-holdout attempt" check simple. |
| OD18 | Should an abstention be visible in the Report? | (a) No Report fact, which is today's behaviour when L3 returns `None`. The reason for abstaining is kept on the internal `ApkAnalysis` only, not as a coverage row. (b) A new Report fact: "Permission model: not assessed". | **(a)**, accepted with one exception (section 2.1): the over-cap case is visible through `apps.permission_flood` (OD11). | Since Lv1c, coverage rows become Report facts (PL:106), so a coverage row would change Reports. The Lv6b research view can read the internal reason (O6, PL:236). |
| OD19 | What evidence future claims need: Indian scam categories, or added static features | (a) No Lv5 result is quoted as accuracy on an Indian category. A claim about an Indian category needs a labelled India cohort that the owner permits, evaluated once under its own pre-registration. An added feature needs four things before any fit: a column in an approved dataset whose definition matches our parser, parity tests, a new recipe version and a pre-registration amendment. (b) Treat the India fixture suite as evidence. | **(a)**, accepted as recommended. | The benchmark has no Indian loan, betting or KYC cohort (P:24, R:106). The India suite measures rule behaviour on synthetic fixtures, not accuracy (PL:136). |

Where the readiness report's open questions (R:333–341) are answered:

| Question | Answer |
|---|---|
| Which family-trained artifact is eligible for the final holdout? | OD1, section 4 |
| How are calibration and threshold stability quantified under the prior shift and the small negative class? | OD7, OD8, section 7 |
| How are repeated profiles and the count shortcut read next to the novel-profile and family-macro results? | OD5, OD9, section 8 |
| What does the app do with an unreadable manifest, an all-zero vector or very few permissions? | OD10, OD11, OD18, section 9 |
| What evidence establishes extraction parity (namespaces, SDK tags, bundle base manifests)? | OD12, section 11 |
| How does the trainer locate the ignored files, and what does the bundle record? | OD16, OD17, section 10 |
| What would support claims about Indian categories or new features? | OD19, section 14 |

### 2.1 Changed and extended decisions

Each entry gives the owner's decision first, then the superseded recommendation, then the reason.

#### OD2. Winner rule

**Owner decision.**
- The designated candidate is the model with the highest F1 on A validation. There is no preference for the simpler model.
- F1 is computed at each model's own shipped threshold, which OD8 sets at its highest-F1 cutoff on A validation. Each model's value is therefore its maximum A validation F1.
- All three candidates are still scored once on A dev-test for the report (Lv5a-4). Only the designated one can ship or reach the final holdout (OD1).
- The report gives the F1 margin between the designated model and each other candidate as a plain number, for example "0.912 − 0.905 = 0.007" (illustration only).
- A paired group-bootstrap interval for each margin may be shown as an exploratory readout. It uses the registered units, 2,000 draws and seed 20261122 (P:74), with the thresholds held fixed. It is never a gate and never changes the designation.
- Exact ties (proposed). F1 is a ratio of integer counts, 2TP / (2TP + FP + FN), so equality is checked exactly, not within a tolerance. An exact tie goes to the higher pooled A validation AP, then the higher ROC AUC. If all three are still equal, the first model in the amendment's fixed list (LR, HGB, LightGBM) is designated. This rule applies only to exact equality, not to differences within noise.

**Superseded.** Designate on pooled A validation AP. The simplest candidate (LR, then HGB, then LightGBM) whose paired validation AP difference from the best had a 95% interval containing 0 would have been designated.

**Reason.** The owner wants one plain rule that needs no judgement about noise. F1 at the shipped threshold describes the behaviour the app will have. The rule is still fixed in the amendment before any dev-test is opened, so the designated model's dev-test estimate is not selected on dev-test. OD15 uses the same F1 metric on A dev-test, with the thresholds locked on A validation.

#### OD3. How settings are chosen

**Owner decision.**
- Hyperparameters are tuned only inside each protocol's training side, by cross-validation. The validation set is never used for tuning.
- Validation is used only to compare the three tuned models (OD2), set the threshold (OD8) and fit calibration (OD7). The registered 1% and 5% FPR thresholds and the registered readouts are still computed on validation (P:70–74). They are measurements, not tuning.
- **Protocol A: family-grouped 5-fold cross-validation on A train.**
  - The group is the A split unit (`group_id`): a malware family or a benign package (R:43). A train has 19,159 units (R:47).
  - Fold assignment (proposed, deterministic, no random draw). Each class is assigned separately. Its units are sorted by row count, largest first, with ties broken by `group_id`. Each unit goes to the fold that holds the fewest rows of that class so far, with ties going to the lower fold number. This is GroupKFold's rule applied per class, so each fold holds about a fifth of each class.
  - Metric: pooled AP on the held-out fold, averaged over the five folds.
- **Protocol B: time-ordered folds on B train** (32,361 packages, R:51).
  - Packages are sorted by their earliest valid `HighestModDate`, as the registered B construction does (P:56). They are cut into ten blocks of equal package count at zero-based floor(k × N / 10), and equal dates enter the later block together (proposed: 10 blocks, 5 folds).
  - Fold j (j = 1 to 5) trains on blocks 1 to 4 + j and is scored on block 5 + j. No fold trains on data newer than its test fold. The smallest fold trains on half of B train.
  - A package whose latest valid date falls in a later block than its earliest is left out of the cross-validation, with all of its rows, as P:56 does at the registered cuts. It is still used in the final fit.
  - Dates build the folds only and are never a predictor (P:31).
  - Metric: ROC AUC on the held-out block, averaged over the five folds.
- Every fold fit uses the same weights as the final fit: unit row weight and `class_weight='balanced'` (OD5).
- The best trial is the one with the highest mean cross-validation metric. A tie goes to the lower trial number. The chosen configuration is then refitted once on the whole training side, and that refit is the locked model. OD1 forbids any later refit.
- Lv5a-2 computes the fold assignments, and the amendment records their SHA-256 values (OD6).

**Superseded.** Select each model's configuration on its protocol's validation side: A by pooled validation AP, B by validation ROC AUC.

**Reason.** Selecting on validation, then setting thresholds, calibration and the designation on the same rows, would use validation for four jobs. With tuning moved into train, validation stays a clean comparison set for the three tuned models. The tuning metrics remain AP for A and ROC AUC for B. OD15 sets the separate A dev-test acceptance rule. B validation is 92.56% malware (R:18), where AP barely separates models, and ROC AUC is the registered primary time readout (P:66). P:70's sentence "Select hyperparameters … only on that protocol's validation set" is not met to the letter. The amendment records the stricter procedure as a declared deviation (section 16, item 10).

#### OD4. Tuning budget

**Owner decision.**
- Every model gets the same number of tuning trials, declared in advance: 30 random-search trials each, evaluated by the OD3 cross-validation.
- HGB early stopping stays off in every fit, including cross-validation and the full refit.
- The trial count and the search spaces go into the amendment (OD6).

**Proposed search spaces.** The draws are made once in Lv5a-2 with `numpy.random.default_rng(42)`, listed in the amendment and hashed. HGB and LightGBM use the same 30 draws, mapped parameter for parameter.

| Model | Sampled (30 trials) | Fixed |
|---|---|---|
| LR | `C` log-uniform on [10⁻³, 10³]; `penalty` `l1` or `l2` with equal probability | `liblinear`, balanced, `random_state=42`, `max_iter=2000`: baseline (c)'s solver settings (P:82) |
| HGB | `learning_rate` log-uniform on [0.01, 0.3]; `max_leaf_nodes` integer log-uniform on [4, 128]; `max_iter` integer log-uniform on [50, 1,000]; `min_samples_leaf` integer log-uniform on [5, 200]; `l2_regularization` log-uniform on [10⁻³, 10]; `max_features` uniform on [0.5, 1.0] | `early_stopping=False`, balanced, `random_state=42`, `max_depth=None`, other parameters at their defaults |
| LightGBM | The same 30 draws as HGB, mapped to `learning_rate`, `num_leaves`, `n_estimators`, `min_child_samples`, `reg_lambda` and `colsample_bynode` | `objective='binary'`, balanced, `subsample=1`, `colsample_bytree=1`, `max_depth=-1`, `deterministic=True`, `force_col_wise=True`, `num_threads=1`, `seed=42`, `verbose=-1` |

Why the spaces are equal in spirit:
1. Each space covers the model's main capacity and regularisation controls. The range runs from strongly regularised (close to a constant, or a few splits) to weakly regularised (able to memorise exact profiles, which cover up to 82.01% of validation rows, P:97).
2. HGB and LightGBM get identical draws. The only difference between them is the implementation.
3. LR has fewer sampled parameters because it has fewer real controls. Strength (six decades of C) and type (L1 or L2) are its whole regularisation. Thirty trials sample its two dimensions densely. That is a property of the model, not a larger budget. C = 10 with L2 lies inside the space, so the search can reach baseline (c).
4. Neither GBM subsamples rows, because HGB has no such parameter (C8). Per-split column sampling is included because both libraries implement it in the same way (`max_features` and `colsample_bynode`, C8).
5. **Owner decision.** Early stopping stays off in every fit. **Superseded.** The earlier allowance for HGB early stopping inside folds. **Reason.** The iteration count is a sampled dimension. HGB's default `early_stopping='auto'` turns on above 10,000 rows with an ungrouped random 10% split (C6), so set `early_stopping=False` explicitly.
6. Every fit is deterministic given its seeds, so the trial list and the fold digests reproduce every number.

**Superseded.** A fixed grid of 12 configurations per model and the exclusion of per-split column sampling.

**Reason.** The owner chose an equal trial count with random search. With the same number of fits, random search covers more values of the parameters that matter than a 12-point grid does. The count and the draws are fixed before any fit, so no model gets more chances than another.

#### OD8. Threshold

**Owner decision.**
- The shipped threshold is the cutoff with the highest F1 on A validation for the designated model. There is no false-positive cap.
- The candidate cutoffs are the distinct raw scores on A validation, and a file is flagged when raw ≥ cutoff. Among cutoffs with equal F1, the higher one is taken, because it flags fewer files (proposed).
- The threshold is fixed in the freeze record before dev-test is unlocked. Dev-test never adjusts it.
- The report states the false-positive rate, precision and recall at that cutoff on A validation and, after unlock, on A dev-test.
- The report also says, in these words or close to them: "A validation is 45.52% malware (R:14), close to balanced. A cutoff chosen for the best F1 on a nearly balanced set suits that set. Real uploads contain a much smaller share of malware, so a larger part of the flags on real traffic will be false alarms. The false-positive rate itself may also differ, because the benchmark covers 2008–2020 apps (P:24)."
- The registered 1% and 5% FPR thresholds (P:70) are still computed on validation and reported. They are readouts, not the shipped point.

**Superseded.** Ship the designated A candidate's locked 1% FPR threshold.

**Reason.** The owner chose one operating rule that balances misses and false alarms on the benchmark. The false-positive rate is stated next to it, so the trade-off is visible. The model only ever raises a result to Suspicious (section 9).

#### OD11. More than 4,096 permission declarations

**Owner decision.**
1. **The model skips the file.** `extract_v2` stays unchanged, and the model returns `None` (section 9.2, row 4).
2. **The app flags the file strictly.** A new evidence id raises the result to at least Suspicious when the manifest declares more than 4,096 distinct permission names. It has its own formal reason line. This is the one exception to OD18.

The details below are proposed. They are built in Lv5b.
- **Id:** `apps.permission_flood`. It names the observation, an abnormally long permission list, and not a threat, so it fits wording rule 7 (PL:22). It is supporting information with no threat category, like `apps.signature_invalid` (TM:106). Its record source is the declared manifest. `evidence.py:54` assigns `manifest` to every id that its source table does not list, so that table needs no edit.
- **Rule:** `len(manifest.permissions) > features_v2.MAX_PERMISSIONS`, where the constant is 4,096 (`features_v2.py:16`).
  - `Manifest.permissions` is a set of the names from `uses-permission`, `uses-permission-sdk-23` and `uses-permission-sdk-m` (`apk_format.py:161`, `:284–287`).
  - The count is the size of that set. It counts distinct names and does not depend on iteration order. A name declared twice counts once. Exactly 4,096 names do not fire the rule.
- **Effect:** a Suspicious floor through `signal(...)` with `strong=False` (`apk.py:425–428`). It never lowers a level and never gives Likely scam. It does not depend on the model. It fires with `SHIELD_APK_MODEL=0`, with no bundle present, and after a failed acceptance.
- **Place:** emitted at the head of the permission findings, before `sms` (`apk.py:516`). Reason ordering otherwise stays as it is (section 9.6).
- **Copy** (formal, no contractions):
  - Title: "The manifest declares more than 4,096 distinct permission names."
  - Detail: "A permission list this long can be used to hinder automated checks, so the permission-profile model does not assess this file. This is a warning sign, not proof of behaviour."
- **Report:** schema stays `"6"`. There is no new fact key and no new Report field. The Report gains one possible evidence id value, as Lv3b did with `signature_invalid` (TM:106).
- **Tests:** the pinned tests it changes on purpose are in section 12.2. The checks of the threshold on the benchmark and on the demo APKs are in section 12.3. The BUGS.md note for Lv4c is in section 9.6.

**Superseded.** The model abstains, and nothing else happens.

**Reason.** Padding a manifest past the cap is a cheap way to make the model skip a file. With an abstention alone, the skip leaves no trace in the Report. A visible floor that does not depend on set order removes the incentive. The count is the size of the set, not a read of its first 4,096 elements, so two workers always agree (R:85, `features_v2.py:142`).

#### OD13. Runtime

**Owner decision.**
- There is no custom pure-Python evaluator and no model format of our own. The app loads and runs the real library of whichever model wins.
- **LightGBM** uses its own text model file. It is loaded with `lightgbm.Booster(model_str=...)` from bytes that have already passed the size and SHA-256 checks (C8 shows `model_str` in the 4.7.0 signature). This is the format O5 names (PL:235).
- **LR and HGB** are run by scikit-learn 1.9.1. Both use skops with an explicit trusted-type list. The owner approved the `skops==0.16.0` pin in both dependency files (section 16, item 9).
- **If LightGBM does not win**, it leaves the app's runtime requirements. Lv5b moves `lightgbm==4.7.0` from `requirements.txt:38` to a training-only file (proposed name `requirements-apk-train.txt`). `requirements-dev.txt` includes that file, so the trainer and the Lv5a tests still run. The app imports a model library only when the loaded bundle names it.
- **If LightGBM wins**, it stays a runtime dependency of the API, as O5 says (PL:235). Its pinned version is then part of the Level 7 freeze, both as an installed package (F:145) and through `requirements.txt` (F:97). The same holds for scikit-learn 1.9.1 if LR or HGB wins.
- **Changing the runtime library version later requires a re-score.** Every reported number describes predictions from that exact version. A change needs a new dev-test scoring run with a ledger line and a written reason (P:78), and a final-holdout re-run if Lv7b has already run. The loader refuses a bundle whose recorded library version differs from the installed one (B12), so a version change cannot pass silently.
- **Lv5a-1 becomes a loader and wrapper plus a parity test.** The app's predictions must equal the training-time predictions on the same rows (B9 on synthetic fits; section 10.4 on every validation row).
- **Prediction is single-threaded and deterministic.** LightGBM predicts with `num_threads=1`. scikit-learn predicts under `threadpoolctl.threadpool_limits(1)` (`threadpoolctl==3.7.0`, `requirements.txt:79`, C11). Two calls on the same vector give bit-identical raw scores (B13).
- **Memory.** Lv5a-1 measures the peak RSS of a spawned worker that imports the library and loads the largest model the OD4 space allows. Lv5b repeats the measurement with the real bundle. Both are compared with the 1,536 MiB per-worker watchdog (`src/shield/apps/pool.py:64`, PL:162) and recorded with the headroom. A result above the watchdog stops the slice.

**Superseded.** One JSON format for all three model types: LR as coefficients, and HGB and LightGBM exported to flat tree arrays run by one pure-Python evaluator. LightGBM and scikit-learn would have been needed for training only.

**Reason.** The owner prefers the libraries' tested prediction code to a hand-written evaluator that would need its own proof of correctness. A parity test against the training-time predictions checks the whole save-and-load path instead. O5's runtime-dependency sentence stands as written (PL:235).

#### OD15. Acceptance and fallback

**Owner decision.** The amendment changes P:76 from AP to F1. On pooled A dev-test, the designated model's F1 at its threshold fixed on A validation must strictly exceed the F1 of both refitted registered baselines (b) and (c) from P:82. Each comparator uses its own highest-F1 A validation threshold, with ties going to the higher cutoff (OD8). The lower bound of each paired percentile 95% F1 difference must also strictly exceed zero. Use the same sampled units for the candidate and its comparator in every draw and hold the thresholds fixed. AP and paired AP differences are reported. Family recall at 1% FPR and time results remain report-only. Freeze the candidate specification, thresholds and baseline fits before unlocking dev-test.

Lv5b ships the designated A LightGBM model at its validation-locked threshold, replacing L3 at the same call site. The app requires either a genuine PASS record or the explicit owner-override record in section 10.6. The recorded gate result is FAIL. The owner decision below authorizes deployment with the override and keeps the gate result intact.
1. **Environment switch.** `SHIELD_APK_MODEL=0` turns the model off with no code change.
   - It follows the project's existing switches: on by default, and exactly `"0"` turns it off. It is read as `os.environ.get("SHIELD_APK_MODEL", "1") != "0"`, like `SHIELD_FOLD` and `SHIELD_LANG_CAP` (`src/shield/config.py:49`, `:57`, C11).
   - With the model off, there is no `permission_model` fact and no `apps.permission_profile` record. Every rule still runs, including `apps.permission_flood`.
   - The existing `SHIELD_APK_CLASSIFIER` switch stays honoured as a second off switch: any value other than `"1"` turns the model off, as it did for L3. Scripts and docs that set it (`docs/apk_checks.md:943`, F:109) keep their meaning (section 16, item 11).
   - The Lv7 settings table records both switches (F:109).
2. **Behaviour check on the local demo APKs** (Lv5b).
   - It records the score the model gives each file. It is a sanity check, not an accuracy claim.
   - It uses only the app's existing static analysis: `check_apk` on each file in `data/demo_apks/`. Nothing is installed or run (PL:16, rule 1).
   - Per file, it records whether the file was eligible or why the model abstained, the raw score, whether it was flagged, and the permission-name count. These rows go to a git-ignored file under `models/apk/lv5/` (`.gitignore:5`).
   - The worklog gets counts and the score range only. File names, strings and bytes never enter a commit, a test or a report (PL:16, rule 1).
   - The check records abstentions when the bundle is unavailable or the switches disable scoring.

**Superseded.** The AP gate in P:76 and the earlier deployment decision based solely on the strict gate result.

**Reason.** The F1 gate measures the deployed decision at a threshold chosen before dev-test. The paired bounds retain the registered uncertainty requirement. The switch gives an immediate rollback if the model misbehaves during a demo. The demo check shows how the shipped threshold behaves on the files the owner will show, without treating a handful of files as evidence of accuracy.

#### OD18. Abstentions in the Report

**Owner decision.** (a) is accepted, with one exception: the over-cap case is visible through `apps.permission_flood` (OD11). Every other abstention stays invisible in the Report and is kept on the internal `ApkAnalysis` only.

**Superseded.** (a) with no exception.

**Reason.** Section 2.1, OD11.

## 3. Data and splits each fit may use

Row counts: R:13–19.

| Fit | Fitted on | Hyperparameters | Comparison, thresholds, calibration | Scored once in Lv5a-4 | Final holdout in Lv7b | App |
|---|---|---|---|---|---|---|
| A candidates: LR, HGB, LightGBM | A train: 51,164 rows (28,840 malware, 22,324 benign) | Family-grouped 5-fold cross-validation inside A train (OD3) | A validation: 5,837 rows (2,657 / 3,180) | A dev-test: 5,698 rows (2,515 / 3,183) | The designated candidate only (OD1) | The designated candidate only, if it passes (OD15) |
| A baselines: (a) prior, (b) count, (c) recipe LR | A train | Fixed settings of P:82, no tuning | Thresholds on A validation | A dev-test | (b) and (c), for paired reference | Never |
| B candidates: LR, HGB, LightGBM | B train: 39,838 rows (17,047 / 22,791) | Time-ordered cross-validation inside B train (OD3) | B validation: 8,471 rows (7,841 / 630) | B dev-test: 14,821 rows (11,159 / 3,662) | Never | Never |
| B baselines (a), (b), (c) | B train | Fixed settings of P:82, no tuning | Thresholds on B validation | B dev-test | Never | Never |

No fit ever uses:
- a validation side for tuning (OD3);
- a dev-test side;
- the final holdout;
- the source archives read directly (F:134);
- TUNADROMD;
- the India fixture suite;
- any message data. The real-message test set of CLAUDE.md rule 12 has nothing to do with this work, and no Lv5 code reads message data.

The trainer reads rows only through `apk_splits.load_split` with the names `train`, `validation`, `time_train` and `time_validation`. During tuning, it requests only `train` and `time_train` (D11).

## 4. Keeping the final holdout and the Level 7 data untouched

"Level 7 data" in this design means three things:
- **The family final holdout:** 5,829 rows (2,651 malware, 3,178 benign, 24 families; R:16, R:50, F:127).
- **The time dev-test.** This is a Level 5 side. Lv7 reuses the predictions cached when Lv5 scores it (F:128).
- **The India fixture suite:** 21 synthetic cases (F:130).

Rules for the build:

- **K1.** No Lv5 module calls `load_split('final_holdout')`. The only read of that membership is the existing guard in the time loader (`src/apk_splits.py:206–209`). The guard compares row keys and returns nothing from the protected file. Lv5 adds no other read.
- **K2.** The trainer, the scorer and the report script refuse to start if `SHIELD_APK_FINAL_HOLDOUT` is set to any value. The loader's own gate needs the value `"1"` plus a written reason (`apk_splits.py:202–204`), so Lv5 is stricter.
- **K3.** The scorer accepts only `dev_test` for A bundles and `time_dev_test` for B bundles.
- **K4.** Bundle metadata copies the final-holdout digest from the pre-registration text. No Lv5 code hashes or opens that file.
- **K5.** Rows are read only through memberships. There is never a fit over a whole archive (F:134).
- **K6.** The freeze record names the A bundles that Lv7b may score: the designated candidate and baselines (b) and (c). Every other bundle carries `final_holdout_eligible: false`.
- **K7.** No exploratory analysis touches the final holdout: no overlap counts, no profile lookups, no permission counts and no per-family numbers. The pre-registration's final-holdout rows stay as dashes.
- **K8.** The India fixtures are never used to choose a search range, a trial, a threshold, the gate or the designation. Every test that loads a model redirects it to a path inside the fixture (F:130).
- **K9.** Lv7 runs after the 3 December freeze (F:3) and on a later day than any Lv5 build (PL:289).

## 5. The shared-package overlap

| A final holdout overlaps with | Row keys | APK SHA-256 | Packages | Malware families |
|---|---:|---:|---:|---:|
| B train | 0 | 0 | 35 | 13 |
| B validation | 0 | 0 | 0 | 4 |
| B dev-test | 0 | 0 | 11 | 6 |

Source: R:61–65.

The dev-test sides are also reused across protocols:
- A dev-test shares 4,015 rows with B train and 402 with B validation.
- B dev-test shares 11,694 rows with A train and 795 with A validation (R:67).

B is built from every definite row except the 5,829 retained final-holdout row keys (P:54). The likely route for the shared packages and families is rows that A dropped from final-holdout families: 443 by the per-family cap and 259 by package de-duplication on that side (P:48). B may use those rows. This route is an inference and was not verified separately.

How the overlap is handled:
- **H1.** A B fit never reaches the final holdout and never ships (K3, K6, section 10.3). This rule holds by construction, so B's registered membership can stay as it is (OD1 (c) rejected).
- **H2.** An A fit is never scored on B dev-test, and a B fit is never scored on A dev-test. The scorer checks that the bundle's `protocol` matches the protocol of the split (P:54). An A fit has seen 11,694 rows of B dev-test in training (R:67).
- **H3.** The Lv7 time readout comes from the B dev-test cache of the B fit of the designated model type (F:128). It measures how the *model type, tuned on B train*, behaves over time, not how the shipped file behaves. Reports must say so.
- **H4.** A is the only protocol that measures unseen families. A excludes from its test sides any repackaged app whose package appears in training (P:41). The A results therefore say nothing about repackaged copies of training apps.

## 6. Fair-comparison protocol

### 6.1 Features

All six fits per protocol (three candidates, plus baselines (b) and (c)) read the same matrix. It has 166 columns of 0/1 values in `features_v2.NAMES` order, read from the source CSV by the same column names (the `scripts/apk_validation_baselines.py:96` pattern). Nothing else enters:
- no count column (baseline (b) derives it);
- no identifiers, dates, sizes or VirusTotal fields (P:31, R:73–83). B's dates build the time folds only (OD3).

### 6.2 Rows and weights

Each candidate uses every training row of its protocol, with unit row weight and `class_weight='balanced'` (OD5). The cross-validation fold fits use the same weights. The seed is 42 wherever a library takes one, as in the baselines (P:82).

### 6.3 Search spaces (OD4)

The three search spaces and the reasons they are equal in spirit are in section 2.1, OD4. Each model gets 30 trials, drawn once and listed in the amendment.

The HGB and LightGBM spaces mirror each other draw for draw. Both libraries fit histogram gradient-boosted trees, so their results are expected to be close. Their comparison tests implementation details more than modelling ideas, and the report says so.

Baseline (c) is the point C = 10 with L2 in the LR space. If the LR search lands at or near that point, the LR candidate is nearly baseline (c). An exact match to baseline (c) gives a paired F1 difference of zero and fails acceptance (OD15).

### 6.4 Tuning (OD3)

1. For each model and protocol, every one of the 30 trials is fitted on each training fold and scored on its held-out fold: A by pooled AP over five family-grouped folds, B by ROC AUC over five time-ordered folds.
2. The trial with the highest mean is chosen. A tie goes to the lower trial number.
3. The chosen configuration is refitted on the whole training side. That refit is the locked model.
4. The report gives every trial's mean and per-fold values, so the spread across folds is visible.

Validation is not read in steps 1 to 3 (D11).

### 6.5 Thresholds

For each locked model, on its own validation side:
- **Registered readout thresholds (P:70).** The pre-registration's rule gives the 1% and 5% FPR thresholds: the greatest recall within the ceiling, with ties broken by the lower FPR and then the higher threshold, and with an all-negative point included. They are reported for every model and never shipped.
- **Shipped threshold (OD8), A only.** The highest-F1 cutoff on A validation, with ties going to the higher cutoff. It is computed for all three A candidates, because OD2 compares their maximum F1. Only the designated candidate's cutoff ships. Baselines (b) and (c) each lock their own highest-F1 A validation cutoff by the same tie rule for the OD15 comparison.

All thresholds are on the raw score that the app's loader computes through the library (section 10).

### 6.6 Designation (OD2)

Designation happens on A validation only, after tuning and before any dev-test is read. The designated candidate is the one with the highest F1 at its shipped threshold, with exact ties settled as in section 2.1. The freeze record states the designated candidate, the rule that chose it, every candidate's validation F1 with the margins as plain numbers, and every candidate's validation AP. The exploratory bootstrap interval of each F1 margin, if computed, is labelled as not a gate.

### 6.7 Readouts

Unless a cell says otherwise, every row covers every model, with the readout computed on each side marked "yes".

| Readout | A validation (Lv5a-3) | A dev-test (Lv5a-4) | B validation (Lv5a-3) | B dev-test (Lv5a-4) |
|---|---|---|---|---|
| ROC AUC, AP beside the side's malware prior, recall and achieved FPR at the locked 1% and 5% thresholds | yes | yes | yes | yes |
| F1, precision, recall and FPR at each A candidate's shipped (highest-F1) threshold | yes | yes | — | — |
| Novel-profile subset (vector never seen in that protocol's training set) | yes | yes | yes | yes |
| Per family: support, recall at both thresholds, ROC AUC and AP against the side's benign rows, with the resulting prior | yes | yes | — | — |
| Family macro over families with ≥ 20 positives, with the contributing count (P:72) | yes | yes, with macro ROC AUC required and not gated (P:72) | — | — |
| Paired AP difference against baselines (b) and (c) | reported | reported | reported | reported |
| Paired F1 differences against baselines (b) and (c) at the respective locked thresholds | reported | **acceptance (OD15)** | — | — |
| F1 margins among the three candidates, as plain numbers | **used for designation (OD2)** | reported | — | — |
| Paired AP differences among the three candidates | reported | reported | reported | reported |
| Calibration: ECE, Brier score, reliability table (section 7) | cross-fitted | yes | cross-fitted | yes |
| Threshold stability (section 7) | yes | achieved FPR at every locked threshold | yes | achieved FPR against the ceiling |
| Shortcut readouts (section 8) | yes | yes | yes | yes |
| App-effective readout: gate applied, shipped threshold, ineligible rows counted as not flagged | designated candidate | designated candidate | — | — |
| Cross-validation results: every trial's mean and per-fold metric (OD3) | from A train | — | from B train | — |

Every row carries percentile 95% group-bootstrap intervals: 2,000 draws with seed 20261122. A's units are malware families and benign packages; B's units are packages. The same draws are used for every model, so all differences are paired. Undefined draws are left out and counted, and degenerate single-unit intervals are flagged (P:74, P:76). Validation F1 margins among candidates have exploratory intervals (OD2). The paired A dev-test F1 bounds against baselines (b) and (c) gate acceptance (OD15). The cross-validation rows carry no intervals. Family names and row identifiers never appear in a report; families are named by their integer split-unit ID (P:20).

### 6.8 Order of locking

1. Lv5a-2 computes the fold assignments and draws the trial lists. The owner commits the amendment with their SHA-256 values (OD6).
2. Every trial of every candidate is cross-validated inside its training side.
3. The best trial of each model is refitted on the whole training side. The baselines are fitted with their fixed settings.
4. The registered 1% and 5% thresholds and the A highest-F1 thresholds for candidates and acceptance comparators are set on validation.
5. The A candidate is designated by validation F1 (OD2).
6. Calibrators are fitted on validation.
7. Each model is saved in its library's format and reloaded through the app's loader, with the parity, determinism and memory checks (section 10).
8. Bundles and the freeze record are written.
9. **Stop: the owner reviews and commits the freeze record.**
10. Only then are the dev-tests unlocked (Lv5a-4).

## 7. Calibration and thresholds with 630 benign validation rows

**7.1 The negative sample.**
- A validation has 3,180 benign rows (R:14) spread over 2,728 benign package units (2,747 group IDs − 19 families, R:48).
- B validation has 630 benign rows (R:18).
- For the registered readout thresholds, at most floor(ceiling × benign) validation false positives are allowed under the pre-registration's rule:

  | Registered readout ceiling | A validation | B validation |
  |---|---:|---:|
  | 1% | 31 | 6 |
  | 5% | 159 | 31 |

A B readout threshold at 1% rests on six benign rows. The shipped threshold (OD8) has no ceiling. Its validation FPR is whatever the highest-F1 cutoff gives, and the report states it.

**7.2 Stability readouts**, for every locked model and threshold (the two registered ones, plus the shipped one on A):
1. Benign support at the locked threshold: the validation benign rows and units with score ≥ threshold.
2. A re-selection bootstrap. In each of the 2,000 validation draws, the threshold is chosen again by its own rule: P:70 for the registered ones, highest F1 for the shipped one. The report gives the 2.5–97.5 percentile range of the re-selected threshold.
3. The FPR and recall (and, for the shipped threshold, F1) of the *locked* threshold across the same draws.
4. The achieved dev-test FPR at every locked threshold, against the ceiling where there is one (P:70).

A registered ceiling that allows fewer than 10 validation false positives (proposed) is labelled "thin". B at 1% is thin; A is not. B never ships, so the label only helps the reader.

**7.3 Prior shift.**
- B's malware share moves from 42.79% in train to 92.56% in validation and 75.29% in dev-test (R:104, P:64).
- AP is always shown next to the side's prior, together with AP minus prior.
- ROC AUC is the primary time readout (P:66).
- Calibration-in-the-large (mean calibrated score minus the observed malware share) on B dev-test, using B's validation Platt fit, shows the shift directly.
- No prior correction is applied to anything that ships, because no B fit ships.
- The A shipped threshold is chosen at A validation's 45.52% malware share (R:14). The report says that real traffic will behave differently (OD8).

**7.4 Calibration (OD7).**
- A Platt fit (two parameters, unit weights) is made on the raw score of each locked model, on its own validation side. OD3 allows calibration on validation.
- ECE uses 10 equal-mass bins (proposed). It is reported with the Brier score and a reliability table, all computed from the cache, with intervals from the same bootstrap.
- Validation ECE uses 2-fold cross-fitting split by unit (seed 20261122): fit on one half, measure on the other, then swap. A Platt fit measured on its own fitting data looks too good.
- The calibrated value is never used in the verdict and never shown. The bundle records the Platt parameters for the research view only.
- The prior of KronoDroid A (about 45% malware, R:14–15) has no meaning for an upload, so a "probability of malware" would mislead.

## 8. The permission-count shortcut and repeated profiles

What is already known:
- **Count alone.** Validation ROC AUC .884 on A and .916 on B; AP .817 and .987 (P:87, P:90). On A, family-macro ROC AUC is .865 for count and .933 for the recipe LR (P:111–112).
- **Exact training profiles.** 56.76% of A validation malware and 82.01% of A benign have one; on B, 58.37% and 64.13% (P:97, P:99).
- **Source.** The source decides the label, so collection effects can stand in for it (P:33, P:93).

Readouts (exploratory and never gates, OD9; identical for every model):
- **S1.** Baseline (b) appears beside every candidate in every table. It is registered.
- **S2.** Count-stratified ROC AUC. Strata are exact counts of set recipe bits, and only pairs within the same stratum are compared, weighted by pair count. A stratum with one class contributes nothing. Baseline (b) scores exactly 0.5 here, because every pair inside a stratum is a tie, so the reference is clean.
- **S3.** Spearman correlation between score and count, per class and per side.
- **S4.** The seen-profile subset, which is the complement of the registered novel-profile subset. It carries the same readouts, including the paired AP difference against baseline (c) on both subsets.
- **S5.** Concentration of training profiles: distinct vectors, the share of rows in the 10 largest profiles, and how many vectors appear with both labels. These are aggregate counts on training rows only.

Interpretation rules (written into the amendment):
1. The summary quotes the pooled, novel-profile and family-macro numbers side by side, never the pooled number alone.
2. A "gain on unseen profiles" is claimed only if the lower bound of the novel-subset paired AP difference against baseline (c) is above zero.
3. Each model's S2 value is quoted next to baseline (c)'s. A candidate whose overall gain over (c) vanishes within strata is described as ranking mainly by count.
4. Every result applies to KronoDroid only. Even with the count held fixed, a collection effect can remain, because the source decides the label (P:33).

## 9. App contract

**9.1 Input.** The model sees only the selected base APK's manifest (base-only bundle analysis, PL:152), as the vector `extract_v2(manifest)` (`features_v2.py:138`). The interface stays `permission_classifier.score(manifest) -> True | False | None`, so `apk.py:590–596` keeps its shape. Behind it, the new `permission_model` module loads the bundle with its library and computes the raw score (OD13).

**9.2 Model outcomes, checked in this order:**

| # | Condition | Result |
|---|---|---|
| 1 | `SHIELD_APK_MODEL` is `"0"`, or `SHIELD_APK_CLASSIFIER` is set to a value other than `"1"` (OD15) | `None` |
| 2 | No loadable bundle passes section 10.3: missing, invalid, a SHA-256 mismatch, a library version that differs from the installed one, `protocol` other than A, not `app_eligible`, or no matching acceptance record | `None`, with one stderr line per process when it loads |
| 3 | Unreadable APK or manifest, or no identifiable bundle base | Never called (the failure path, `apk.py:341`) |
| 4 | More than 4,096 distinct permission names | `None` (OD11). The flood rule adds `apps.permission_flood` separately (section 9.3). |
| 5 | Fewer than 2 recipe bits set, including all zero | `None` (OD10) |
| 6 | Loading or prediction raises an exception other than `MemoryError` | `None`. `MemoryError` propagates so that the worker takes its memory exit (Lv4b OD2). |
| 7 | raw score ≥ locked raw threshold | `True` |
| 8 | Otherwise | `False` |

**9.3 Effect on the level.** `True` adds the existing `apps.permission_profile` record through `signal(...)` (`apk.py:425`). That record is a Suspicious floor and never Likely scam (PL:21). `False` adds the fact only. `None` adds nothing. A model result never lowers, removes or changes another record. `False` is never a good sign and never contributes to "No warning signs found".

The flood rule (OD11) is not part of the model. Whenever the manifest declares more than 4,096 distinct permission names, it adds `apps.permission_flood`, which is also a Suspicious floor. That happens whatever the model returns and whether or not a model is loaded. Its effect on the level is the `True` column below.

| Level before the model | `None` / `False` | `True` (or `apps.permission_flood`) |
|---|---|---|
| No warning signs found (DEX present, not protected) | unchanged | Suspicious |
| Would be No warning signs found, protected layout → Can't judge (`apk.py:636–641`) | Can't judge | Suspicious. The model signal comes before the coverage gate, which acts only at No warning signs (existing behaviour, kept). |
| Would be No warning signs found, no DEX → Can't judge (`apk.py:642–647`) | Can't judge | Suspicious, plus the Noted no-code record (`apk.py:648–649`) |
| Suspicious | Suspicious | Suspicious, plus the record |
| Likely scam | Likely scam | Likely scam, plus the record |
| Failure path | Can't judge | not called |

**9.4 Never shown.** The Report shows no probability, raw score or threshold. Schema stays `"6"` and no fact key is added. The model's copy stays as it is (OD14). The only new copy is the `apps.permission_flood` title and detail (OD11).

**9.5 Cost.** The bundle is loaded once per worker process by its own library, which is imported only when the bundle names it, and reloaded if the file's size or modification time changes. Prediction is single-threaded (OD13). Lv5a-1 and Lv5b measure import, load and prediction time and the peak worker RSS against the 1,536 MiB watchdog (`pool.py:64`, PL:162), and record them. The 60-second worker deadline (PL:162) is unchanged.

**9.6 Lv4c.** The model record stays supporting information with no category. The double counting between the model and the permission rules is for Lv4c to decide (I:142, I:171). Lv5 does not change how reasons are ordered.

The flood rule adds one more shared input. Proposed BUGS.md entry for Lv5b to add under Open, ready to paste:

> - **The permission-flood floor and the permission rules count the same declarations (2026-11-24, Lv5b design OD11, for Lv4c).** A manifest that declares more than 4,096 distinct permission names gets `apps.permission_flood`. The permission rules (`sms`, `contacts_sms`, `loan_profile`, `accessibility`, `overlay`, `install` and the behaviour findings, `src/shield/apps/apk.py:479`, `:514–517`, `:519–545`) still read the whole set, so one padded list can supply several Suspicious records. The level is unchanged, because floors do not add up. But a combiner that counts records, or credits each observation once (`reports/lv4c_evidence_inventory.md`, possible double counting), must treat them as one observation. Because the flood record is emitted first among the permission findings, it can also push a specific permission reason out of the top three. The model abstains above the cap, so it adds no third record. Fix in Lv4c: decide how the flood floor and the permission rules share the declaration list, and where the flood reason ranks.

## 10. What the trained bundle records

**10.1 Files** (proposed names; all git-ignored by `.gitignore:5` (C7), kept local under O3).
- **Designated A model:** `models/apk/permission_model_v2.<ext>` in its library's own format: `.lgbm.txt` for LightGBM, and `.skops` for scikit-learn (section 16, item 9). Beside it are `permission_model_v2.meta.json` and `permission_model_v2.accept.json`. Lv5a-4 writes a PASS record only when the model passes. The owner installer writes the explicit override for the designated LightGBM bundle.
- **Every other fit:** `models/apk/lv5/<protocol>_<model>.<ext>`, plus a `.meta.json`.
- The meta and acceptance files are JSON metadata. The model itself is never stored in a format of our own (OD13).

**10.2 Model-description fields in the meta file.**
- `model_type` (`lr`, `hgb` or `lightgbm`), `model_format` (`lightgbm-text` or `skops`), `library` and `library_version`.
- `protocol` (`A` or `B`), `app_eligible`, `final_holdout_eligible`.
- `recipe`: version, hash, `names` and `full_names` in order.
- `positive_class`: `malware` = 1.
- `eligibility`: `min_set_bits` = 2, `max_declarations` = 4,096.
- `score`: the library's raw margin (log-odds) for class 1. That is `Booster.predict(raw_score=True)` for LightGBM (C8) and `decision_function` for scikit-learn.
- `decision`: `threshold_raw`, the rule "highest F1 on A validation" (OD8), and `raw >= threshold`.
- `decision.validation_raw_min` and `decision.validation_raw_max` hold the lowest and highest raw scores on A validation. The trainer writes both fields.
- `calibration`: Platt `a` and `b`, for reporting only.

**10.3 Runtime validation.** Anything that fails gives `None` (proposed caps):
- The model file is at most 32 MiB, read with a bounded read before anything parses it. Lv5a-1 measures the size of the largest synthetic model the OD4 space allows (1,000 trees of 128 leaves). It confirms or raises the cap before the amendment is committed.
- The SHA-256 of the bytes equals the meta file's `model_sha256` and the acceptance record's. This is checked before the bytes reach the library, and the library parses those same bytes, with no second read.
- Each JSON sidecar is capped at 256 KiB. Digests rely on the provenance of the local trainer metadata and acceptance record.
- `model_type` and `model_format` are known. `library_version` equals the installed version, read with `importlib.metadata`. A different version means a re-score is needed (OD13).
- The native formats are LightGBM text v4 and skops protocol 2 written by skops 0.16.0. The skops archive also has a 32 MiB uncompressed cap and a per-estimator schema type allowlist.
- `protocol` is `A` and `app_eligible` is true.
- The recipe hash equals `features_v2.RECIPE_HASH`, and `names` and `full_names` equal the recipe's, in order.
- Lv5a-1 passes the canonical recipe module into the standalone loader explicitly, preserving Lv2b's source-level isolation check until Lv5b wiring.
- After loading, the model takes exactly 166 features (LightGBM `num_feature()`, scikit-learn `n_features_in_`). For LightGBM, its stored feature names equal the recipe names in order. For LR, the coefficients and intercept are finite.
- `threshold_raw` must satisfy `validation_raw_min < threshold_raw <= validation_raw_max`, with both bounds recorded in the bundle. The threshold and bounds must be finite integers or floats. The score is a raw log-odds margin. A cutoff above the highest A-validation score flags nothing, and one at or below the lowest flags everything.
- The acceptance file names the same model SHA-256 and carries either a genuine `passed: true` or the explicit owner-override fields in section 10.6. ~~An override must match a complete ledger row and its cache SHA-256 when the ledger is readable. An unreadable ledger permits loading and emits one stderr line per process.~~ Superseded by the [26 November owner decision](#owner-decision-26-nov-2026-p1-a-fail-closed).

#### Owner decision, 26 Nov 2026: P1-A, fail closed

The loader pins the approved model SHA-256, ledger row ID, cache SHA-256 and deviation commit in code. It refuses to load an owner override if the ledger is unreadable or the record and ledger do not match the pinned approval. The deviation section receives a format check only. The Level 7 freeze must establish that the scored model is the one the owner approved.

**10.4 Meta fields.**
- **Hashes of the inputs.**
  - `model_sha256`.
  - The pre-registration SHA-256 (`265b3a37…1556`, PL:252) and the amendment's SHA-256.
  - The eight membership digests, copied from the pre-registration text (P:11–18).
  - The source archive and CSV digests (P:28–29).
  - The recipe version, the recipe hash and the upstream revision `c6ec3421…`. All three are recorded in `features_v2_columns.json` (C2). The revision is also given at R:71.
- **Build environment.**
  - The git commit. A clean tracked tree is required.
  - Python version and platform.
  - numpy 2.5.3, scikit-learn 1.9.1, lightgbm 4.7.0 (`requirements.txt:46`, `:69`, `:38`, C4) and threadpoolctl 3.7.0 (`requirements.txt:79`, C11). These are read with `importlib.metadata`, and the trainer refuses to fit unless they equal the pins.
- **Fitting choices.**
  - The seeds.
  - The trial list and its SHA-256, and the fold-assignment digests.
  - Every trial's mean and per-fold cross-validation metric.
  - The chosen configuration, the tuning metric and its value.
  - Whether the model was designated, every candidate's validation F1, and the margins.
  - Training counts.
- **Locked operating points.**
  - The shipped threshold (A only), with its validation F1, precision, recall and FPR.
  - The registered 1% and 5% thresholds, with their validation FPR and recall.
  - The threshold-stability summary.
  - The Platt parameters.
- **Build checks.**
  - Parity: the raw scores from the app's loader equal the training-time raw scores on every validation row exactly (maximum absolute difference 0), with zero threshold flips, both in process and in a spawned worker. Any difference stops the build.
  - Determinism: two fits from scratch give identical raw scores on every validation row. The LightGBM text file must also be byte-identical.
  - Worker memory: the peak RSS of a spawned worker with the bundle loaded, and the headroom under 1,536 MiB (`pool.py:64`).
  - The UTC build time.

**10.5 Freeze record.** `reports/apk_lv5_freeze.md` (tracked) lists, for every bundle:
- the model and meta SHA-256;
- the thresholds;
- the designation, with the F1 values and margins, and the final-holdout eligibility.

It also records the amendment and pre-registration hashes, the trial-list and fold digests, and the commit. The owner commits it. The dev-test scorer refuses to run unless the committed file at `HEAD` lists the exact bundle hashes.

**10.6 Acceptance record.** The Lv5a-4 report step writes this record only for the designated A bundle and only if the amended P:76 rule passes (OD15). It holds:
- both paired F1 differences, with their lower bounds;
- the references to the ledger lines.

The app requires that genuine PASS record or an explicit owner override. The Lv5b installer verifies the frozen LightGBM model and meta SHA-256s from the freeze at HEAD, copies both files byte-for-byte and writes `permission_model_v2.accept.json` with these values:

| Field | Value |
|---|---|
| `acceptance` | `owner_override` |
| `gate_passed` | `false` |
| `model_sha256` | SHA-256 of the frozen A_lightgbm model |
| `ledger_path` | `reports/apk_devtest_ledger.md` |
| `ledger_line` | `1` |
| `ledger_cache_sha256` | `bed2ba735c61c08b5bcb27f89a2e5f3f7edd86bfb6881515dad8b34354c28c48` |
| `deviation_commit` | `077619af7664a137819f63ed1cfb88162b5f8d9f` |
| `deviation_section` | Owner decision after the dev-test result (25 Nov 2026): ship LightGBM; Operating point (26 Nov 2026) |
| `dF1_vs_baseline_count` | `[0.0962, 0.0497]` |
| `dF1_vs_baseline_recipe` | `[0.0108, -0.0003]` |
| `operating_point` | `5%` by default. The installer also accepts `best_f1` and `1%`. |
| `threshold_raw` | The selected cutoff from the verified model metadata |

For the deployed cutoff and the timing of its selection, see [Operating point (26 Nov 2026)](#operating-point-26-nov-2026). The override carries the gate's actual outcome. The loader checks that the override's raw cutoff equals the metadata's locked cutoff for the named operating point and is within the recorded validation range. A genuine PASS record uses `decision.threshold_raw` (OD8). The switch `SHIELD_APK_MODEL=0` disables scoring (OD15).

## 11. Extraction parity for the six corrected namespaces

The six namespaced permissions in the recipe are three `com.android.voicemail.permission.*`, two `com.android.launcher.permission.*` and one `com.android.alarm.permission.SET_ALARM`. The other 160 are `android.permission.*` (C2).

Tests that already exist all work at the `parse_manifest` → `extract_v2` level, on synthetic binary manifests:
- `tests/test_apk_lv2b.py:116`: each of the six exact names sets its bit, and the `android.permission.` form does not.
- `:122`: all three tags set a bit, checked for `READ_SMS` only.
- `:136`: an unreadable manifest gives zeros.
- `:147`: the read is bounded.

New checks:

| Id | Slice | Check |
|---|---|---|
| X1 | Lv5b | Each of the six names, in each of the three tags, sets its bit. This extends `:122` beyond `READ_SMS` (OD12). |
| X2 | Lv5b | End to end: a synthetic APK built in test code declares all six names. It goes through `check_apk` with a spy model that records the vector it receives. The six bits are 1, and the other 160 match the declarations. |
| X3 | Lv5b | Worker path: the same file with `SHIELD_APK_WORKERS=1` gives the same vector and the same verdict, in a spawned process with a different hash seed. |
| X4 | Lv5b | Bundle base: `.apks` and `.xapk` wrappers around the same base give the identical vector. Split APKs are not opened (PL:152), so a permission declared only in a split never reaches the vector. |
| X5 | Lv5b | Near misses set nothing: a lowercase name, a trailing space, `android.permission.ADD_VOICEMAIL`, `com.android.voicemail.permission.add_voicemail`. |
| X6 | Lv5a-1 | A bundle whose meta `full_names` maps any of the six to `android.permission.*` is refused (section 10.3). |
| X7 | Lv5b | L3 is out of the path: no code calls `permission_classifier.vector` (spy), and the L3 file is never opened. |
| X8 | Lv5a-2 | Training side, aggregate only: the six columns exist in both source headers (already asserted against the column manifest, R:71), and their set counts in A train and B train are reported. A column that is never 1 is then visible. |

Limits that are recorded but cannot be tested without APKs: KronoDroid's own handling of SDK-qualified tags and `maxSdkVersion`, and how merged split manifests appear in its rows (R:106).

## 12. Test plan with deliberate breaks

Test files for the section 12 gates

- `tests/test_apk_lv5a.py` checks the bundle loader, wrapper and prediction parity with synthetic models in `tmp_path`.
- `tests/test_apk_lv5a2.py` checks the harness, folds, trial list and baseline reproduction guards with synthetic inputs and the tracked pre-registration.
- `tests/test_apk_lv5a3.py` checks the trainer, preflight, stability re-selection and freeze reporting with synthetic inputs.
- `tests/test_apk_lv5b.py` checks the app contract, the switch and the flood rule.

Include these files in the section 12 gates (PL:218, PL:221). The last recorded gate count is 3,405 passes per head (PL:261), and it must not drop. Checks that need the ignored data are items for the build report, not tests.

### 12.1 Breaks and expected results

| Id | Break | Expected |
|---|---|---|
| D1 | Change one byte of a synthetic membership | `Split digest mismatch`, and nothing is fitted |
| D2 | `SHIELD_APK_FINAL_HOLDOUT` set to any value, including `"0"` | The trainer, scorer and report script exit before any read (K2) |
| D3 | Load the A protocol with a spy on `_verified_membership` | `final_holdout` is never requested (K1) |
| D4 | A synthetic time membership containing a protected key | The existing `ValueError`, raised through the trainer |
| D5 | Request a split other than `train`, `validation`, `time_train` or `time_validation`, or an archive-wide fit | Refused (K5) |
| D6 | `SHIELD_APK_DATA_ROOT` missing, relative, or pointing at a tree without the data | Refused with a message that names the variable. There is no fallback search. |
| D7 | An installed package version differs from its pin (monkeypatched metadata) | The trainer refuses |
| D8 | Tracked tree dirty | The trainer writes no bundle |
| D9 | Amendment hash differs from the recorded one | The trainer refuses (OD6) |
| D10 | A trial list or a fold assignment whose SHA-256 differs from the amendment's | The trainer refuses (OD3, OD4) |
| D11 | Tuning run with a spy on `load_split` | Only `train` and `time_train` are requested while trials are scored; validation is never read for tuning (OD3) |
| D12 | Synthetic B dates: a fold whose training rows include a date later than its test block's first date, or a package split across blocks | The fold builder's assertion fails (OD3) |
| D13 | Synthetic A units: a family or package split across two folds | The fold builder's assertion fails (OD3) |
| S1 | No committed freeze record, or one listing other hashes | The scorer refuses |
| S2 | A second dev-test scoring run without `--again "reason"` | Refused. With a reason, a new ledger line references the first. |
| S3 | An A bundle on `time_dev_test`, a B bundle on `dev_test`, or any bundle on `final_holdout` | Refused (H2, K3) |
| S4 | The ledger write fails after scoring | The cache is marked incomplete, and the report refuses it (reserve first, then complete) |
| S5 | The cache digest differs from the ledger | The report refuses to compute |
| B1 | Recipe hash changed in the meta file | `None` and one stderr line |
| B2 | Feature order permuted in the meta file, one of the six remapped to `android.permission.*`, or LightGBM's stored feature names differing from the recipe | `None` (X6) |
| B3 | `protocol: "B"` or `app_eligible: false` | `None` |
| B4 | Acceptance record missing, failing, or naming another SHA-256 | `None` |
| B5 | Unknown `model_type` or `model_format` | `None` |
| B6 | Model bytes that differ from the meta file's SHA-256 | `None`, and the library's load function is never called (spy) |
| B7 | File over the size cap | `None`, without parsing |
| B8 | Invalid threshold or missing, invalid, equal, or reversed validation bounds | `None` and one stderr line for invalid metadata. `threshold_raw` must satisfy `validation_raw_min < threshold_raw <= validation_raw_max`, with both bounds recorded in the bundle. The score is a raw log-odds margin. A cutoff above the highest A-validation score flags nothing, and one at or below the lowest flags everything. |
| B9 | Parity: tiny synthetic LR, HGB and LightGBM fits, saved by their own routes and loaded by the app's loader | Raw scores exactly equal to the in-memory fitted models' on the same rows, in process and in a spawned worker; zero threshold flips (OD13) |
| B10 | `MemoryError` while loading or predicting; any other exception | `MemoryError` propagates; anything else gives `None` |
| B11 | Two calls in one process; then the file changes | One load; a reload after the change |
| B12 | The installed library version differs from the meta file's `library_version` (monkeypatched metadata) | `None` and one stderr line (OD13) |
| B13 | Single thread and determinism: prediction with a spy on the thread limit, then two calls on the same vector | LightGBM gets `num_threads=1`, scikit-learn runs under `threadpool_limits(1)`, and the two raw scores are bit-identical (OD13) |
| A1 | Unreadable APK, manifest or bundle base | Scorer never called (spy count 0). The Report equals today's unreadable Report. |
| A2 | Zero recipe bits set | `None`, no fact |
| A3 | Exactly 1 bit set, then exactly 2 | `None`, then scored |
| A4 | 4,097 distinct names that include a set recipe bit, in two spawned workers | The model gives `None` in both; both Reports carry `apps.permission_flood` at Suspicious and are identical (OD11) |
| A5 | Every row of the section 9.3 matrix, with the model forced to `None`, `False` and `True` | The levels and records in the matrix. A level never drops. `False` adds no record. |
| A6 | `SHIELD_APK_MODEL=0`; `SHIELD_APK_CLASSIFIER=0`; neither set | No model fact and no model record in the first two cases; the model runs in the third (OD15) |
| A7 | After Lv5b, a spy on opening the old L3 path | Never opened (X7) |
| A8 | Report shape | Schema `"6"`. Fact keys unchanged. No score or probability field. |
| A9 | The India suite and the golden check, with the bundle present and with it absent | Identical results, because tests redirect the model path (K8) |
| A10 | Exactly 4,096 distinct names; 4,097; 4,097 declarations that hold only 4,096 distinct names (one repeated across tags) | No flood record; flood record; no flood record (OD11) |
| A11 | 4,097 distinct names with `SHIELD_APK_MODEL=0`, with no bundle, and on a file that is otherwise Likely scam | The flood record in all three; the level is Suspicious, Suspicious and Likely scam (it never lowers) |
| A12 | The flood record's copy | Title and detail as in section 2.1, formal, no contractions, no banned words (PL:22); supporting, no category; source `manifest` |

Mutation checks, in memory during the build and never committed (the Lv4b practice). Each mutation must make at least one test fail:
- `>=` changed to `>` at the threshold;
- the gate removed;
- the score negated, which swaps the class order;
- the recipe-hash check removed;
- the acceptance check skipped;
- the SHA-256 check moved after parsing;
- the library-version check removed;
- the thread limit removed;
- the over-cap abstention replaced by reading the first 4,096 declarations;
- the flood rule's `>` changed to `>=`, or the rule removed;
- the flood count taken from the first 4,096 elements of the set instead of its size;
- the protocol check removed from the scorer;
- the switch default flipped to off;
- a tuning fit given validation rows.

### 12.2 Pinned tests that change on purpose (Lv5b)

Rule 10 applies (PL:25): a stale assertion after a deliberate contract change is updated, and the report states old against new. Every row below is **expected**.

| Pin | Old | New | Why |
|---|---|---|---|
| `src/shield/apps/threat_labels.py:59–63`, `_SUPPORTING` | 21 ids | 22: `permission_flood` added | OD11, new supporting id |
| `src/shield/apps/threat_labels.py:67`, `assert len(_mapping) == 68` | 68 | 69 | OD11 |
| `tests/test_apk_lv1b.py:188–192`, the `supporting` set in `test_mapping_values` | 21 names; comment "before Lv3b: 67 ids, 20 supporting" | `permission_flood` added; comment extended with "Lv5b (OD11); before Lv5b: 68 ids, 21 supporting" | OD11 |
| `tests/test_apk_lv1b.py:196` | `68`, `21`, `47` (TM:74) | `69`, `22`, `47` | OD11. Same pattern as Lv3b's 67 → 68 and 20 → 21 (TM:106). Categorised ids stay at 47. |
| `tests/test_apk_lv1b.py:165–172`, `test_mapping_covers_exactly_the_emitted_literals` | — | No edit. The new literal joins `collected`, `MAPPING` and `ID_SOURCES` together, and the count of non-literal `signal` sites stays at 3. | Expected to pass unchanged. A failure means the id was passed through a variable. |
| `tests/test_apk_lv2b.py:163–168`, `test_features_v2_is_not_wired_into_the_app` | `users == []` | `users == ['apps/apk.py', 'apps/permission_model.py']`: `apk.py` reads `MAX_PERMISSIONS` for the flood rule, and `permission_model.py` calls `extract_v2` | TM:129. The isolation test at `:172–178` stays unchanged. |
| `tests/test_apk_optional.py:117–165`, the L3 tests | L3 JSON model, metadata `209` / `479`, `SHIELD_APK_CLASSIFIER` | The v2 loader with accepted, absent and rejected bundles, and both switches | TM:127, already planned for Lv5b. Both off switches are covered. |
| `frontend/src/lib/appFindings.ts:21`, `:44` | No tag, so the heading falls back to "Identity" (`:46`) | A tag (proposed "Very long permission list") and the heading "Access requested" through the regex, with a new vitest case beside `appExpansion.test.tsx:71` | OD11. Without it, the flood record would sit under "Identity". |
| `docs/apk_checks.md:942–943` | L3 described; `SHIELD_APK_CLASSIFIER=0` | The v2 model, both switches and the flood rule | Documentation |

These pins must **not** move. A change would be a regression:
- `tests/test_apk_lv2b.py:147–150`: the bounded read, because `extract_v2` is unchanged (OD11).
- `tests/test_apk_lv2c.py:12`: the recipe digest (TM:43).
- `tests/test_apk_lv1b.py:479–500`: category reduction. The new id is supporting, so it gives no category.
- The frontend fixture JSON (`tests/test_apk_lv1c.py:430–448`), the Lv3c digests (`tests/test_apk_lv3c.py:255–258`) and the India suite (`tests/test_apk_india_suite.py:21–37`). No fixture declares more than 4,096 names: the only over-cap list in `tests/` is at `tests/test_apk_lv2b.py:148`, which calls `extract_v2` directly, not `check_apk` (C10). These Reports change only where the model's answer changes (TM:130).
- Direct, pool and API parity (`tests/test_apk_lv4a.py`), and schema `"6"` everywhere (TM:131).

The Lv7 freeze rows that name L3 or the edited modules (F:11–12, F:67, F:72, F:97, F:109) are updated at the 3 December freeze, not in Lv5b.

### 12.3 Checks of the 4,096 threshold and the demo APKs (Lv5b)

These are read-only build-report items, not tests.
1. **Benchmark metadata.** A count of rows whose released permission totals (`nr_permissions` and, separately, `total_perm`, R:76) are above 4,096, by side and class. It runs through the Lv5a-2 harness, on the train and validation sides of both protocols only. The final holdout is never read (K1, K7).
   - The release's definition of these columns is unverified (R:76), so a zero is an indication, not parity.
   - The 166 recipe bits cannot show this, because their sum is at most 166.
   - These columns never enter a fit (section 6.1).
2. **Local demo APKs.** The same count from the existing parser's result for each file in `data/demo_apks/`: how many files exceed 4,096 distinct names, and the largest count. It reports counts only (PL:16, rule 1).
3. **Expected result.** Zero in both. A non-zero count among benign benchmark rows means the rule fires on benign files. It goes to the owner before Lv5b merges.
4. **Demo behaviour check (OD15).** Run on the same files. The per-file rows stay local, and the worklog gets aggregates only (section 2.1, OD15).

## 13. Build plan in slices

Each slice gets its own branch cut from `apk-levels`, its own worklog entry and a tick in plan section 14 (PL:26). The owner commits and merges.

| Slice | What | Files | Stop point: what the owner checks |
|---|---|---|---|
| Before Lv5a-1 | Record the owner's decisions on skops, HGB early stopping and F1 acceptance (OD4, OD13, OD15). | this design | The choices also go into the amendment. |
| Lv5a-1 | **Loader and wrapper plus parity test.** Synthetic data only, not wired into `apk.py`. The loader does the bounded read, checks the SHA-256 before parsing, checks the meta, acceptance and library version, loads with the real library from the verified bytes, and predicts single-threaded. The wrapper applies the gate (OD10) and the over-cap abstention (OD11). Parity: tiny LR, HGB and LightGBM fits, saved and reloaded through the loader, give exactly the in-memory predictions, in process and in a spawned worker. Measures the size of the largest model the OD4 space allows and the worker's peak RSS against 1,536 MiB. | new `src/shield/apps/permission_model.py`, `tests/test_apk_lv5a.py` (B1–B13, X6) | Section 12 gates on both heads. Zero Report differences, because L3 is still the scorer. Mutation checks, size and memory reported. |
| Lv5a-2 | **Data harness, folds, trial lists and baseline reproduction** on train and validation only. Implements `SHIELD_APK_DATA_ROOT` (OD16), K1–K5, D1–D7, D12 and D13, and reports X8 counts. D8–D11 move to Lv5a-3. Builds the A and B folds (OD3) and reports per-fold counts by class. Draws the 30 trials per model (OD4). Refits baselines (a), (b) and (c) and compares the registered values, including interval bounds (P:84–91, P:108–112). | `src/apk_splits.py` (data root only), new `src/apk_models.py`, new `scripts/apk_lv5_fit.py --reproduce-baselines` | **The baseline numbers must match exactly at the reported precision.** A difference produces a `STOPPED` summary and blocks the fold and trial files. The owner then writes and commits the amendment (OD6), with the fold and trial-list digests and the load route, before Lv5a-3. |
| Lv5a-3 | **Tune, refit, compare, set thresholds, calibrate, save.** Implements D8–D11, carried forward from Lv5a-2. Cross-validation inside train (30 trials per model), refit of the best trial, designation by A validation F1 (OD2), the shipped highest-F1 threshold (OD8) and the registered 1% and 5% thresholds (P:70), Platt fits (OD7), stability readouts. Saves each model in its library's format, with the parity, determinism and memory checks. When writing `meta.json`, the trainer must record `validation_raw_min` and `validation_raw_max` from the A-validation raw scores. Writes the bundles (ignored), `reports/apk_lv5_freeze.md` and the validation half of `reports/apk_models_v2.md` (sections 6–8). | `scripts/apk_lv5_fit.py`, `src/apk_models.py` | **The owner reviews the designation, the F1 margins, the shipped threshold with its FPR and the stability readouts, then commits the freeze record.** No dev-test is read in this slice. |
| Lv5a-4 | Unlock the dev-tests. Each locked model is scored once on its own dev-test: 2 protocols × (3 candidates + 3 baselines). Caches and the ledger (OD17). The dev-test half of the report. Apply the amended P:76 gate (OD15). Compare the designated A model's pooled dev-test F1 with both registered refits at their respective locked highest-F1 validation thresholds. Both differences and both paired lower 95% bounds must exceed zero. Report AP and write a genuine PASS acceptance record only on a pass. | new `scripts/apk_lv5_score_devtest.py`, `reports/apk_devtest_ledger.md`, `reports/apk_models_v2.md` | **The owner reads the acceptance result.** The designated LightGBM's gate returned FAIL, which stays recorded. Lv5b ships under the disclosed owner override. |
| Lv5b | **Wiring and app-side checks.** Ship the designated A LightGBM at its locked threshold through `permission_classifier.score` and `permission_model`, replacing L3 at the same call site (OD14). Require a genuine PASS or an explicit owner-override record. Keep LightGBM 4.7.0 at runtime, both off switches and the independent `apps.permission_flood` rule (OD11, OD13, OD15). Update the pinned tests in section 12.2, the app docs and BUGS.md, including the Lv4c note. | App wiring, synthetic tests, frontend tag and grouping, docs, and owner-run installer and checks scripts | X1–X5, X7, A1–A12 and the golden check. Report each pin change old against new. The golden check shows which Reports change with the model's answer. The owner installs the frozen bundle and runs worker memory, demo behaviour, benchmark counts and frontend checks. |

**Original estimate (superseded by L7-D15: cutoff 2 Dec, freeze 3 Dec, exam 4 Dec 2026 IST).** The Lv5a build was estimated to fall in the week of 30 Nov to 6 Dec, and Lv5b to Lv5c in 7–13 Dec (PL:284–285). L7-D15 sets the Level 7 cutoff and build finish on 2 Dec, freeze on 3 Dec, first evaluation on 4 Dec, and conditional fallback and Lv7c analysis from 5 Dec IST.

## 14. What this design does not do

- No category models (Lv5c) and no category promotion. That is Lv7c's job (PL:197).
- No features beyond the 166 recipe v2.1 bits: no component, intent-filter, SDK-level, DEX, signer, size or date features (R:73–83). Each would first need the OD19 (a) evidence.
- No claim about Indian loan, betting or KYC accuracy (P:24, OD19).
- No use of the family final holdout, and no change to any membership, the pre-registration's frozen text or recipe v2.1. The amendment adds to the pre-registration and changes none of its text. It declares the OD3 deviation from P:70's hyperparameter sentence (section 16, item 10).
- No tuning on any validation side (OD3).
- No custom evaluator and no model format of our own (OD13).
- No change to the Report schema or the reason ordering, and no probability shown. The only new copy and frontend change is the `apps.permission_flood` title, detail, tag and heading (OD11).
- No Lv4c combiner work, and no change to how model and rule evidence share permissions. The flood rule's overlap with the permission rules is logged for Lv4c (section 9.6).
- No retraining or rescoring of L3, and no TUNADROMD use.
- No second dataset (NATICUSdroid stays the reserved comparator, PL:233).
- No publishing of any model or prediction cache (O3).
- No change to `extract_v2` (OD11).

## 15. Risks

1. **Source shortcut.** The collection source decides the label (P:33). Every benchmark number can include collection effects that no static rule would reproduce on uploads. The mitigation is reporting only (section 8).
2. **Memorisation.** Exact training profiles cover up to 82.01% of validation rows (P:97). Pooled metrics flatter models that memorise. The novel-profile readout is the honest one.
3. **Thin temporal negatives.** B validation has 630 benign rows (R:18), and the registered 1% readout threshold there rests on 6 rows (section 7.1). B is reporting-only, but a reader may still over-read its recall at 1%.
4. **Population shift.** The data covers 2008–2020 global apps (P:24), and the recipe lacks newer permissions (C5). On modern uploads, false alarms and misses can differ from every number in the report. Lv7's final holdout is the same population and cannot measure this.
5. **Selection creep.** The risk is re-running after the dev-tests are seen. The mitigations are the amendment with the trial-list and fold digests (OD6, D10), the committed freeze record (10.5), the ledger with `--again` (S2), and designation before unlock (OD2).
6. **Runtime version drift.** The shipped score depends on the exact library version. The mitigations are the loader's version check (B12), the parity check at build (10.4), the version's place in the Level 7 freeze (F:97, F:145), and the rule that a version change needs a re-score (OD13).
7. **A native parser in the worker.** LightGBM's text parser, or the scikit-learn load route, runs inside the upload worker. The file is local, written by our build, size-capped and hash-checked before parsing (10.3), and memory is measured against 1,536 MiB (`pool.py:64`).
8. **Near-identical GBMs.** HGB and LightGBM may differ by a very small F1 margin. OD2 designates the higher one however small the margin is, and the report states the margin as a number. When the margin is tiny, the choice between them says little about which is better; both are dev-tested and reported.
9. **An LR candidate equal to baseline (c).** If the LR search lands near C = 10 with L2, it fails acceptance almost by construction (section 6.3). This is correct, but it can read as a defect.
10. **Replacing L3 (OD14)** can change which files receive a Suspicious floor from the model. The golden check lists those changes.
11. **Single data copy.** The registered data exists only in the main checkout (C1). Digests make it verifiable but not recoverable. Fetching it again is a separate step that needs the owner's approval (PL:233).
12. **Schedule.** Level 7 measures the installed designated bundle after the owner installs it with a genuine PASS or the owner-override record.
13. **Label noise.** Malware means a positive detection ratio with a family, and benign means a zero ratio (R:39). Rows near the boundary may be mislabelled. This is not measured.
14. **Validation designation may fail dev-test acceptance.** OD2 designates by A validation F1 and OD15 tests pooled A dev-test F1 at the locked threshold. A designated candidate can miss either paired bound or lose to a refit on dev-test. OD15 applies without a second designation. The report shows all three candidates' dev-test results. **Superseded.** The risk that designation and acceptance use different metrics.
15. **A shipped threshold chosen at a balanced prior.** A validation is 45.52% malware (R:14). On real uploads, with a much lower malware share, a larger part of the model's flags will be false alarms, and the false-positive rate is not capped (OD8). The report states the rate and says this plainly.
16. **Reusing validation for comparison and threshold.** The highest-F1 cutoff and the F1 comparison use the same validation rows, so every candidate's validation F1 is optimistic. The bias is the same for all three, so the comparison stays fair. The dev-test F1 at the locked threshold is the honest number.
17. **Few large families dominate A's folds.** The seven largest families start in train (P:37) and hold up to 95% of its malware: at most 27,610 of the 28,961 rows before de-duplication (P:45, P:50). The 27,610 counts source rows, so this share is an upper bound. With five family-grouped folds, each fold's malware rests on one or two of them, so the cross-validation metric is noisy, and 30 trials can partly fit that noise. The per-fold values are reported (6.4).
18. **Flood rule false alarms.** Whether ordinary apps ever declare more than 4,096 distinct permission names is not measured yet. Section 12.3 counts it on the benchmark and on the demo APKs before Lv5b merges.
19. **A switch left off.** `SHIELD_APK_MODEL=0` in the frozen settings would remove the model from Level 7 without any code change. The Lv7 settings table records both switches (F:109).

## 16. Contradictions and stale statements found in the references

1. **The pre-registration has no designation rule.** P:76 defines a pass rule. OD2 fills the gap with the highest A validation F1, recorded in the amendment. The disclosed owner decision and section 10.6 govern deployment.
2. **Comparator.** The plan's Lv2c row says each model must beat "the permission-only LR from slice L3" (PL:135). The frozen pre-registration compares against KronoDroid refits, baseline (b) count and baseline (c) recipe (P:76, P:82). OD15 keeps both registered refits and changes the comparison metric to F1. L3 cannot even be scored on KronoDroid (section 1).
3. **Evidence id.** The plan's Lv5b row names `apps.malware_model` (PL:175), and the test map expects it (TM:127). The current evidence is `apps.permission_profile` (`apk.py:595`, I:100). OD14 keeps `apps.permission_profile`. Lv5b edits the plan row, and the test-map row is stale on this point.
4. **Cache location.** The plan's "Done when" says the dev-test is cached "like `reports/eval_preds/`" (PL:178). The text pipeline commits that folder. The Lv7 checklist keeps predictions in a local cache (F:166), and O3 keeps data local (PL:233). OD17 keeps the caches local.
5. **LightGBM pin.** The readiness report says this branch's requirements lack LightGBM (R:107). It was written on another worktree. `apk-lv5a` pins `lightgbm==4.7.0` (`requirements.txt:38`, C4) through `54f806c` (PL:240).
6. **Stale BUGS.md text.** The L3 namespace entry still says "Recipe v2 (Lv2b) excludes these six until the namespaces are verified" (`BUGS.md:108`). Recipe v2.1 includes all six with verified names (R:93–98, `features_v2.py:55–62`). Lv5b should update the entry (BT:49, BT:134).
7. **Missing model file.** The task's reference `models/apk/permission_classifier_v1.json` does not exist in this worktree. It exists only in the main checkout (C1, C3), as R:5 records for the preparation worktree.
8. **Who scores the time split.** The plan's Lv7b row says Lv7 scores "the time split" (PL:196). The pre-registration has each locked model scored on its own dev-test once in Level 5 (P:78), and the Lv7 checklist reuses that cache for the time readout (F:128). This design follows the pre-registration and the checklist.
9. **OD13 and the no-pickle rule (conflict 3a).** **Owner decision.** Use skops for both scikit-learn models as an approved pinned dependency, with an explicit trusted-type list. LightGBM keeps its own text format. No pickle anywhere in the model workflow. Record the format and pin in the amendment. **Superseded.** The conditional choice between skops and reconstructing fitted estimators from arrays. **Reason.** This satisfies the no-pickle constraint (PL:175, PL:235) and keeps prediction in the original library.
10. **OD3 against P:70 and PL:174.** P:70 says "Select hyperparameters and operating thresholds only on that protocol's validation set", and the plan's Lv5a row says "Tune hyperparameters and threshold on validation only" (PL:174). OD3 tunes by cross-validation inside train. **Resolution:** the amendment declares the deviation. Hyperparameters see neither validation nor dev-test, which is stricter than P:70. P:70's threshold rule and the registered readouts are kept as written. Lv5b edits the plan's Lv5a row together with the Lv5b row.
11. **OD15's new switch and the existing L3 switch.** `SHIELD_APK_CLASSIFIER` turns L3 off for any value other than `"1"` (`permission_classifier.py:17`). The project's other switches turn off only on `"0"` (`config.py:21`, `:36`, `:49`, `:52`, `:57`, C11). It is used in `tests/test_apk_optional.py:122`, `docs/apk_checks.md:943` and F:109. **Resolution:** `SHIELD_APK_MODEL` follows the project pattern, and `SHIELD_APK_CLASSIFIER` stays honoured with its current meaning as a second off switch. The model runs only when neither says off. A6 tests both.
12. **OD14's stated count against OD11's new id.** OD14 (accepted) gave "the mapping count stays at 68" as a reason. OD11 adds a supporting id, so the count becomes 69, with 22 supporting and 47 categorised (section 12.2). **Resolution:** OD14's decision stands. Its reason now says that replacing the model keeps 68, and that the move to 69 comes from OD11.
13. **The first draft's "no copy or frontend change".** The first draft's section 14 and OD14 kept all copy and the frontend unchanged. OD11 adds one reason line and needs one frontend tag and heading. **Resolution:** section 14 now names that single exception. The copy of `apps.permission_profile` and the `permission_model` fact are unchanged (OD14).

14. **OD15 against the AP gate in P:76.** **Owner decision.** Declare the switch to F1 at validation-locked thresholds in the planned amendment. Retain the registered baselines from P:82, both strictly positive point differences and paired lower 95% bounds, shared bootstrap draws, report-only family recall at 1% FPR and time results, and the freeze before dev-test. **Superseded.** AP as the gated metric. AP remains a readout.

## 17. Commands run for this design

All commands ran from `/Users/kiyo/scam-lv5` on `apk-lv5a`. Nothing was fitted, and nothing under `data/` or `models/` was written. The final holdout was not opened, and no membership file was read. C8 to C11 were added for the 24 Nov revision. They import libraries without fitting anything, read tracked files, or read two reports from another branch into the session scratchpad.

```zsh
# C0: location and branch
pwd && git branch --show-current && git log -1 --format='%h %s'

# C1: where the ignored files are
for d in data/reference/apk_benchmark/v1 data/reference/apk_kronodroid models/apk; do test -e "$d" && echo "present $d" || echo "absent $d"; done
for d in /Users/kiyo/scam-project/data/reference/apk_benchmark/v1 /Users/kiyo/scam-project/data/reference/apk_kronodroid; do test -d "$d" && echo "present $d" || echo "absent $d"; done

# C2: recipe version, hash, size, namespaces and cap, recomputed from code and the column manifest
python3 -B -c "
from runpy import run_path
from collections import Counter
f = run_path('src/shield/apps/features_v2.py')
print(f['RECIPE_VERSION'], f['RECIPE_HASH'], len(f['FEATURES']), f['MAX_PERMISSIONS'])
print(Counter(x['full_name'].rsplit('.', 1)[0] for x in f['FEATURES']))"
python3 -c "import json; m = json.load(open('src/shield/apps/features_v2_columns.json')); r = m['recipe']; print(r['version'], r['hash'], len(r['features']), len(m['columns']), m.get('repository_revision'))"
# -> v2.1 d912eda0...e21e 166 4096; android.permission 160, voicemail 3, launcher 2, alarm 1; 484 columns; c6ec3421...

# C3: frozen L3 model, read-only in the main checkout (aggregates only)
shasum -a 256 /Users/kiyo/scam-project/models/apk/permission_classifier_v1.json
python3 -B -c "
import json
from runpy import run_path
f = run_path('src/shield/apps/features_v2.py')
v2 = {r['name']: r['full_name'] for r in f['FEATURES']}
m = json.load(open('/Users/kiyo/scam-project/models/apk/permission_classifier_v1.json'))
old = set(m['features']); common = old & v2.keys()
print(len(old), m['threshold'], len(common), sum(v2[n] == 'android.permission.' + n for n in common), len(old - v2.keys()), len(v2.keys() - old))
print([n for n in m['features'] if 'VOICEMAIL' in n], [n for n in m['features'] if n in ('INSTALL_SHORTCUT', 'UNINSTALL_SHORTCUT', 'SET_ALARM')])"
# -> 5a3d68c9...6f1b; 209 features, threshold 0.9038880219922376; 117 shared, 114 exact, 92 L3-only, 49 v2.1-only; 3 voicemail present, 0 shortcut/alarm

# C4: pins on this branch
grep -n -i -E 'lightgbm|scikit|numpy|matplotlib' requirements*.txt
git merge-base --is-ancestor 54f806c HEAD && echo "54f806c is ancestor"

# C5: newer permissions absent from the recipe
python3 -B -c "
from runpy import run_path
f = run_path('src/shield/apps/features_v2.py')
for n in ('POST_NOTIFICATIONS', 'READ_MEDIA_IMAGES', 'READ_MEDIA_VIDEO', 'SCHEDULE_EXACT_ALARM', 'USE_EXACT_ALARM'): print(n, n in f['NAMES'])"
# -> all False

# C6: HGB early-stopping default and installed versions (import only, no fit)
/Users/kiyo/scam-project/.venv/bin/python -I -B -c "
import inspect, sklearn, lightgbm
from sklearn.ensemble import HistGradientBoostingClassifier as H
print(sklearn.__version__, inspect.signature(H).parameters['early_stopping'].default, lightgbm.__version__)
src = inspect.getsource(__import__('sklearn.ensemble._hist_gradient_boosting.gradient_boosting', fromlist=['x']))
print([l.strip() for l in src.splitlines() if 'n_samples > 10_000' in l])"
# -> 1.9.1 auto 4.7.0 ['self.do_early_stopping_ = n_samples > 10_000']

# C7: ignore rules for the proposed bundle and cache paths; the ledger stays tracked
git check-ignore -v data/reference/apk_benchmark/cache_lv5/x.csv models/apk/permission_model_v2.json reports/apk_devtest_ledger.md
# -> .gitignore:5 is `models/*`, so the revised names (.lgbm.txt, .meta.json, .accept.json, models/apk/lv5/*) are ignored too

# C8: estimator and loader signatures, and whether skops is installed (import only, no fit)
/Users/kiyo/scam-project/.venv/bin/python -I -B -c "
import inspect, sklearn, lightgbm
from sklearn.ensemble import HistGradientBoostingClassifier as H
print('HGB init:', sorted(inspect.signature(H).parameters))
print('HGB fit:', list(inspect.signature(H.fit).parameters))
print('Booster init:', list(inspect.signature(lightgbm.Booster.__init__).parameters))
print('Booster.predict:', list(inspect.signature(lightgbm.Booster.predict).parameters))
import importlib.util as u; print('skops', u.find_spec('skops'))"
# -> HGB has max_features and no row-subsampling parameter; HGB fit takes X_val, y_val, sample_weight_val;
#    Booster takes model_file and model_str; Booster.predict takes raw_score; skops None (not installed)

# C9: the two reference reports that exist only on apk-levels, copied to the session scratchpad (read only)
git show apk-levels:reports/apk_test_map.md > "$SCRATCH/refs/apk_test_map.md"
git show apk-levels:reports/bugs_triage_by_level.md > "$SCRATCH/refs/bugs_triage_by_level.md"
git log --oneline -1 apk-levels   # -> 834e2e2

# C10: tests and code that touch the 4,096 cap and the pinned registry counts
grep -rn -E '4096|4_096|MAX_PERMISSIONS' tests/*.py src/shield/apps/*.py
grep -n -E 'assert len\(threat_labels.MAPPING\) == 68|signature_invalid.\}   # Lv3b|def test_mapping_values|def test_mapping_covers|def test_features_v2_is_not_wired|def test_the_permission_read_is_bounded|assert users == \[\]' tests/test_apk_lv1b.py tests/test_apk_lv2b.py
grep -n -E "assert len\(_mapping\) == 68|'hash_malicious', 'apk_no_signals'" src/shield/apps/threat_labels.py
grep -rn 'permission_profile' src tests frontend/src frontend/scripts docs/apk_checks.md
# -> the only over-cap permission list in tests/ is tests/test_apk_lv2b.py:148 (extract_v2 called directly)

# C11: switch patterns, the L3 switch, the worker memory default and the thread-control pin
grep -n -E 'os.environ.get\("SHIELD_' src/shield/config.py
grep -rn 'SHIELD_APK_CLASSIFIER' src tests frontend/scripts scripts docs/apk_checks.md docs/plans/apk_levels.md
grep -n -E 'memory_mb|SHIELD_APK_WORKER_MEMORY_MB' src/shield/apps/pool.py
grep -n -i -E 'threadpoolctl|joblib|lightgbm|scikit' requirements*.txt
# -> config.py:21,36,49,52,57 use != "0"; permission_classifier.py:17 uses != '1'; pool.py:64 memory_mb 1536.0; requirements.txt:79 threadpoolctl==3.7.0

# Line lookups behind the R:, P:, PL:, F:, I:, K:, TM:, BT: and path:n tags
grep -n -E 'Seed 20261122|27,610|Validation and dev-test exceed|Time performance is reported|A Level 5 candidate passes|Score each locked|C=10|\.884|\.916|\.954|\.965|1,508|4,577' docs/plans/apk_benchmark_prereg_v1.md
sed -n '9,18p;24p;26,29p;37p;43,48p;56p;70p;85,91p;109,112p' docs/plans/apk_benchmark_prereg_v1.md
grep -n -E 'permission_profile|permission_model|lower|Fixed Suspicious floor' reports/lv4c_evidence_inventory.md
grep -n -E 'final_holdout|FINAL_HOLDOUT|Level 5 cache|after Level 6|ledger|SHIELD_APK_CLASSIFIER|requirements.txt|installed packages' reports/lv7_freeze_checklist.md
grep -n -E '"(features|unique_permission_profiles|chosen_C|operating_threshold|raw_rows)"' reports/apk_classifier_v1.md
grep -n -E '<= \.05' scripts/train_apk_classifier.py
grep -n -E 'LEVEL_RANK' src/shield/contracts.py
grep -n -E 'permissions' src/shield/apps/apk_format.py
grep -n -E '^def _failed|^    def signal|^def analyse_apk|    permissions = ' src/shield/apps/apk.py
sed -n '423,432p;505,545p;570,620p;628,652p;336,372p' src/shield/apps/apk.py
sed -n '195,225p' src/apk_splits.py
sed -n '30,56p' src/shield/apps/evidence.py
grep -n -E 'def test_verified_permission_requires_exact_namespace|def test_our_definition_takes_every|def test_the_permission_read_is_bounded|def test_unreadable_or_minimal' tests/test_apk_lv2b.py
grep -n -E 'assert len\(_mapping\)|_SUPPORTING = ' src/shield/apps/threat_labels.py
grep -n -E 'export|return|apps\.permission' frontend/src/lib/appFindings.ts
grep -n -E 'O5|1,536|runtime dependenc|pickle' docs/plans/apk_levels.md
grep -n -E 'Lv5|68|permission_profile|apps.malware_model|features_v2' "$SCRATCH/refs/apk_test_map.md"
grep -n -E 'Lv5|permission' "$SCRATCH/refs/bugs_triage_by_level.md"
grep -n -i 'namespace' BUGS.md
```

`$SCRATCH` is this session's scratchpad directory. It is outside the repository and is not kept.

## Lv5a-1 review carry-forward

- **Accepted risk (10.3).** The loader trusts the digests in `meta.json` and `accept.json` without independently verifying those files. The schema allowlist limits which types skops can deserialize.
- **Lv5a-3.** The skops type allowlist was built from synthetic fits. A trial setting that stores a new type, for example HGB `categorical_features` or `monotonic_cst`, would be refused. Run the section 10.4 parity check on each real model.
- **Lv5a-3 note.** The LightGBM header must match exactly, including `objective=binary sigmoid:1` and LF line endings. A CRLF copy is refused.
- **Lv5b.** The loader does not compare the metadata values `min_set_bits`, `max_declarations` or `positive_class` with the code constants. Decide whether to compare them.
- **Lv5b.** Every failure uses the same single stderr line and discards the specific reason. Consider retaining the reason on `ApkAnalysis`.
- **Lv5a-2 or Lv5b (low risk).** B12 tests the version mismatch on LR only. No explicit test covers a missing `meta.json` or model file.
- The trainer computes the range from the A-validation data, and the loader uses the stored bounds solely to check the threshold. (accepted, Lv5a-3 writes them)

## Lv5a-2 review carry-forward

- **Lv5a-3.** In A, 191 packages cross folds, covering 2,133 rows (4.17% of A train, with 2,053 malware and 80 benign). Merging families that share a package puts 47 families and 98.3% of A malware in one group. Keep the registered folds and declare the limitation in the amendment. Report each trial's cross-validation score as registered and after excluding those rows from the test folds, plus per-fold scores.
- **Lv5a-3.** A fold 1 contains malware from a single family. Folds 4 and 5 each contain malware from two families. Report per-fold scores.
- **Lv5a-3.** B cross-validation excludes 6,365 rows (4,669 malware and 1,696 benign across 1,279 packages) because their dates span blocks. Keep them in the final fit and report B per-fold scores. B never ships.
- **Lv5b / Level 7 checklist.** Set `SHIELD_APK_DATA_ROOT` inline per command and keep it out of shell profiles. `test_local_freeze_matches_preregistration` skips without it and hashes the dev-test and holdout files when it points to the freeze. Run that test once deliberately with the variable set during the Level 7 freeze. `scripts/apk_validation_baselines.py` and the pre-registration's reproduction command also require it.
- **Lv5a-3.** Map `LogisticRegression` penalties `l1` and `l2` to `l1_ratio=1.0` and `l1_ratio=0.0`, respectively. Verify with one tiny fit per setting that the coefficients match the old penalty path and record the mapping in the amendment.
- **Lv5a-3 note.** The per-fold date check in `apk_models.py` lines 310–313 is redundant with the block-order check. No action.

## Lv5a-3 review carry-forward

- The review found no leakage or selection rule errors. Preflight tests now use temporary report paths so a committed freeze record does not affect the test gate.
- The trainer refuses outputs in the data-root checkout before reading benchmark data. The CLI reports residual file-guard errors on one line.
- Reporting-only stability re-selection now follows the P:70 all-negative tie rule. The family readout records and counts omissions allowed by P:72 and P:74. Unexpected readout errors stop the run before bundling.
- Preflight refuses a prior freeze or bundle before cross-validation and allows resume caches. The publish-time check still applies.
- The freeze record includes registered seeds, baseline-reproduction reads labelled as verdict-only, and the declared readout gaps. The trainer and CLI document the validation read order and exit codes.
- Bundles are locked at `models/apk/lv5/<protocol>_<model>.*`. Lv5a-4/Lv5b copies the designated file to `models/apk/permission_model_v2.*` with the same SHA-256. B bundles record their own time-validation raw-score range.
- The declared readout gaps cover novel-profile point metrics and the missing paired AP difference against baseline (c), designated-only per-family rows, missing S2/S3/app-effective/ECE/Brier intervals, the reliability table in the ignored summary JSON, and missing paired validation F1 differences against baselines (b) and (c). Any follow-up uses the locked bundles on validation before dev-test scoring.
- **Lv5a-3 run 1 parity stop (25 Nov, `52541aa`).** The run stopped correctly at `A_lr` parity (max 7.1e-15, 1 flip). Nothing was published.
  - **Cause:** for LR the trainer scored a C-ordered copy of validation, while the loader probe received the F-ordered matrix the real load route returns. BLAS rounds the two layouts differently in the last bit. A whole-matrix `decision_function` also depends on batch size and row position.
  - **Fix:** LR-family validation scores and their parity now use the app's one-row-per-call route (`apk_models.app_margin`, as `PermissionModel.score` scores one APK). HGB and LightGBM are unchanged. One stop lists every failing bundle.
  - **Lv5a-4 and Lv7b** must score LR-family bundles through the same per-row route, one row per call, on this same Mac: bit-equality was verified only here, and Apple Accelerate is not controlled by `threadpoolctl`.
  - **Guard A:** every LR-family validation score is also compared with the batch route (`raw_margin`) in the run. A difference above `APP_ROUTE_MAX_DIFF` = 1e-9 stops the build (exit 2, nothing published). This catches a bug inside `app_margin`, which would otherwise match itself.
  - **Check C:** parity compares the `threshold_raw` in the metadata file on disk, in process and in a spawned worker, and the staged published file, with the shipped threshold, exactly. The loader alone only checks that the threshold lies inside the validation range.
  - **Run 2** re-derives everything on the new commit.
  - Details: [run log](../../reports/apk_lv5_run_log.md).

## Lv5a-4 build (the dev-test scorer)

- **What exists.** `scripts/apk_lv5_score_devtest.py` and `tests/test_apk_lv5a4.py`, built and tested on synthetic data only. No real dev-test, final-holdout or `data/real/` file was opened, and `apk_splits.py` is unchanged (the dev-test names are already in its `NAMES`; only `apk_models.load_membership` refuses them, and the scorer calls `splits.load_split` through its own guard).
- **What it does.** It refuses to start (K2, S2, S1) unless `reports/apk_lv5_freeze.md` is committed at `HEAD`, the tracked tree is clean and the freeze record lists the SHA-256 of every bundle's model and meta file (a swapped bundle is refused). It reserves a ledger line, scores each locked bundle once on its own dev-test (A on `dev_test`, B on `time_dev_test`, S3), scoring LR-family bundles one row per call through `apk_models.app_margin`, writes the git-ignored cache and completes the line with the cache digest (S4). The report is computed from the cache alone and refuses an incomplete or changed cache (S4, S5). It writes the dev-test half of `reports/apk_models_v2.md` after the validation half, which it never edits, and applies the OD15 gate on pooled A dev-test. The acceptance record `A_<designated>.accept.json` is written beside the locked bundle only on a pass. Copying the designated bundle and the record to `models/apk/permission_model_v2.*` is left to Lv5b.
- **Baseline (a).** Each protocol caches its own training malware prior. The report uses that constant for every evaluation row. OD15 uses the two locked logistic baselines.

### Owner commands for the one-shot run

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

### Owner decision after the dev-test result (25 Nov 2026): ship LightGBM
- The pre-registered OD15 gate, as written, returned FAIL: lightgbm beat baseline_count (dF1 0.0962, 95% CI [0.0497, 0.1838]) and had a higher point F1 than baseline_recipe (dF1 0.0108) but the lower bound was -0.0003. The ledger line and the dev-test report are unchanged and still record FAIL.
- Owner clarification, made after seeing the result and disclosed as a deviation: the owner's intent for OD15 was to drop the designated model only if another model beat it on F1, not to retire it when superiority could not be proven. On A dev-test F1 at locked cutoffs no model beat lightgbm (lightgbm 0.8926, hgb 0.8859, lr 0.8833, baseline_recipe 0.8818, baseline_count 0.7965).
- Decision: Lv5b ships A_lightgbm at its locked threshold_raw -1.1193580359482234 (OD8, unchanged), replacing L3, with SHIELD_APK_MODEL=0 as the off switch. No threshold, model, or metric is changed in light of the dev-test. The acceptance sidecar is not hand-written as passed: Lv5b records an explicit owner-override acceptance that names this deviation and ledger line 1.
- Write-ups must state both facts: the strict gate failed by a hair, and the model was shipped by owner decision because it was the best model on F1 and far better than no model.

Superseded on 26 Nov 2026: the app runs at the locked 5% threshold -0.41229120681306813; see 'Operating point (26 Nov 2026)'.

#### Operating point (26 Nov 2026)

The app runs A_lightgbm at its locked, registered 5% threshold `-0.41229120681306813`. The owner chose this point because real uploads are mostly benign and had noted it as open in the handoff before the dev-test. Lv5a-3 locked the cutoff on A validation before the dev-test. The reported dev-test readouts at that cutoff are recall 0.8509, FPR 0.0355 and F1 0.8977. The owner-reported Lv5a-5 tuning outcome was `KEEP_CURRENT`.

The dev-test readouts at the 5% point were seen before this choice, so they are not clean estimates for it; the Level 7 final holdout gives the clean estimate.
