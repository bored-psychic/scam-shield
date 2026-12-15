# APK benchmark pre-registration v1

## Draft history

Draft 1, SHA-256 `3c56cbd4a6da2a75bf2c9ce3d9c955f40280db76f22d64df9fb60199d303f8a2`, was replaced before commit. Its dev-test and final holdout had only six and five families respectively. Only validation baselines had been computed. Neither protocol’s dev-test nor the family final holdout had been scored as an evaluation side.

## Frozen membership files

| File | SHA-256 |
|---|---|
| `dev_test.csv` | `343116251fa5c495c4fd78b915072c7b0246d268b833341b690b29eef6881066` |
| `families.csv` | `2fabc38678af9debd9caebab9d8e73305f6114bace1e0fd1bf0bba870884ca89` |
| `final_holdout.csv` | `62dea32bcdfe338479231eaefe60b2c25b5bf64e99ca0f7c031c5c72d04d920f` |
| `time_dev_test.csv` | `ce0663036f89b970d823db8944493d8e054b8082f6a2e34c2480c7ae00db8fbd` |
| `time_train.csv` | `f9c391e918ce60d364c27347b8c31256f840d8abf0dbe9c64c2af283a4f591cd` |
| `time_validation.csv` | `eef9ce92d3bb7043feab1e90e2ee9678141ec64c068e5df71e5bba916dd68e26` |
| `train.csv` | `bc15a76476e84cba53b73538cd1f0679e03f65d5710ab98d4a53ba95f24b2250` |
| `validation.csv` | `e34993dca8fc6db9d16fd70ce2c510fd0b5ce2abdd3c354530d67650ddf05d3c` |

Membership is frozen under `data/reference/apk_benchmark/v1/`. Each membership CSV records source filename, zero-based CSV data-row index, side and an integer split-unit ID. The local families table records family, side and retained row count. No family names or row identifiers are published here.

## Population and recipe

KronoDroid global real-device v1, research use, repository revision `c6ec342167bc449967a802824d068900ac8120c5`. Scope is the 2008–2020 collection. The benchmark has no curated Indian loan, betting or KYC cohort and cannot estimate Indian-scam accuracy. HighestModDate measures file modification and serves as a release-time proxy.

| Source | ZIP SHA-256 | CSV SHA-256 |
|---|---|---|
| Malware | `03aa36a9c3aa3430523fcf87042659562e5af3219688562087107817095cb8cd` | `157b1f7745a229ecca776e799fef59381c04cbb36c9aa83ef3c956f98edbf049` |
| Benign | `21f6d507321856eefa6c40a31f484d3e532b5dea23144e3c2a9470161bd5f782` | `607bd44e494b1a230f999f65314361eed9105e799a8ac29ab8f079e4be462347` |

Recipe v2.1 uses 166 requested permission bits, SHA-256 `d912eda09b044d94bef44b4c64a42f233fad2e33e0f7049e054d4dc5383ce21e`. Exact full manifest names and references for the six exceptional namespaces are in `src/shield/apps/features_v2_columns.json`. Neither split identifiers nor dates are predictors.

The source file supplies the class. The malware and benign collection sources differ, so source characteristics can predict the label. Of 41,382 malware rows, 41,217 had a positive detection ratio and a family. The 165 exclusions include all familyless malware, leaving zero train-only familyless rows. Of 36,755 benign rows, 31,898 had zero detection ratio. The 4,857 benign exclusions bring indefinite exclusions to 5,022. All 2,959 benign-source family values were ignored.

## A. Family split

Seed 20261122, Python Random. Sort the names of the 67 definite malware families with 20–1,500 source rows inclusive, shuffle once, then consume from the front. The 166 smaller families and seven larger families start in train. Draw in rounds of final holdout, dev-test, validation, passing over sides provisionally filled with 15 families and 2,500 capped rows. Use the same generator to shuffle the sorted 27,163 benign packages and pop units from the end until each evaluation side reaches 10% of benign rows, in the same side order as draft 1.

Keep at most 400 rows per evaluation family. Use a fresh generator with the registered seed, visit initial families in name order, sort rows by source and row index, then sample the surplus for exclusion from A. Apply both targets to **retained** rows and families after package de-duplication. While any side falls short, give the next family in the original shuffled order to the next deficient side in cyclic final holdout, dev-test, validation order. For each addition, cap the new family alone with the registered seed, preserve earlier cap draws, recompute all package winners from scratch and reassess every side. Final holdout received two extra families, dev-test two and validation zero. Exhaustion of eligible families is a stop condition.

Among definite rows, 525 packages occur in multiple malware families (4,158 malware rows and 8 benign rows with those packages). Across both classes, 175 shared packages account for 244 malware and 210 benign rows. Count rows per package and side across classes. Keep rows only on the side with the largest count, resolving ties in train, validation, dev-test, final-holdout order. Drop other rows from A. No row moves. Retained families and packages each occupy one side. Repackaged apps whose package appears in training are excluded from A's test sides by design. A therefore does not measure detection of repackaged copies of training apps.

| Side | Assigned families | Retained families | Malware before cap | Cap drops | De-duplication drops | Malware kept | Benign before | Benign kept |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Train | 176 | 172 | 28,961 | 0 | 121 | 28,840 | 22,328 | 22,324 |
| Validation | 19 | 19 | 4,343 | 1,552 | 134 | 2,657 | 3,190 | 3,180 |
| Dev-test | 20 | 20 | 4,560 | 1,929 | 116 | 2,515 | 3,190 | 3,183 |
| Final holdout | 25 | 24 | 3,353 | 443 | 259 | 2,651 | 3,190 | 3,178 |

Known biases include the exclusion of the seven largest families (27,610 source rows) from family-held-out evaluation, and the 400-row cap, which downweights larger eligible families. All evaluation sides retained at least 15 families, 2,500 malware and 2,000 benign. Maximum evaluation malware loss from de-duplication was 259/2,910 (8.90%) against a 30% limit. Across all sides, cap plus de-duplication removed 4,554/41,217 definite malware rows (11.05%) against a 25% limit.

## B. Time split and cross-split protection

Start again from definite rows. Globally exclude all 5,829 retained A final-holdout row keys (2,651 malware and 3,178 benign) before computing any dates or cuts. A's other memberships and A-specific removals do not constrain B. Each split fits and evaluates its own models. Dev-test rows from one split may occur in training or validation of the other. A model fitted on one split is never scored on the other's dev-test. Nothing is fitted or scored on the family final holdout before Lv7b.

Use valid HighestModDate from 2008-01-01 through 2020-12-31 inclusive. Exclude 379 malware and 696 benign epoch placeholders, 9 malware and 32 benign other out-of-window dates, and zero other parse failures. Sort 50,407 dated packages by earliest valid date. Select dates at zero-based floor(0.65 N) and floor(0.80 N). Equal dates enter the later side together. These cuts are deterministic without random tie-breaking. Exclude all valid rows of the 552 packages whose latest valid date falls on a later side than their earliest (2,131 malware and 909 benign). No package crosses a cut.

| Side | Earliest package date | Packages | Malware | Benign | Malware families | Malware prior |
|---|---|---:|---:|---:|---:|---:|
| Train | Before 2014-01-15 | 32,361 | 17,047 | 22,791 | 165 | 42.79% |
| Validation | 2014-01-15 through 2015-10-19 | 7,409 | 7,841 | 630 | 84 | 92.56% |
| Dev-test | From 2015-10-20 | 10,085 | 11,159 | 3,662 | 86 | 75.29% |

Validation and dev-test exceed the 15-percentage-point imbalance warning relative to train (+49.77 and +32.50 points).

Time performance is reported only. Primary time readouts are ROC AUC and recall at FPR 1% and 5%. Always show PR AUC next to that side's malware prior.

## Level 5 evaluation and acceptance

Use malware as positive and give each retained row unit weight for point estimates. Report ROC AUC, PR AUC (average precision), and recall at FPR targets 1% and 5% on each protocol's dev-test. Select hyperparameters and operating thresholds only on that protocol's validation set. For each FPR ceiling, choose the validation threshold giving greatest recall within the ceiling, breaking ties by lower FPR then higher threshold. Include an all-negative operating point. Apply those locked thresholds to dev-test and report achieved FPR alongside recall.

Repeat the readouts for the novel-profile subset whose exact v2.1 vector never appeared in that protocol's training set. Report every retained evaluation family, including support and recall at both locked thresholds. For a per-family ranking comparison, use that family's positives and the evaluation side's benign negatives, with the resulting prior stated. Report both pooled and equal-family macro averages for ROC AUC, AP and the two recalls on A. Average over families with at least 20 retained positives on the side (or subset for subset readouts). Report the contributing count. Family-macro dev-test ROC AUC is required and carries no acceptance threshold. Mark metrics undefined for one-class subsets.

For all metrics, report percentile 95% group-bootstrap intervals using 2,000 draws with replacement of validation or test units as appropriate, seed 20261122. A units are malware families and benign packages, B units are packages. Keep every selected unit's rows together and count repeated units with multiplicity. For subsets restrict to contributing units. Omit undefined draws and disclose the valid draw count. A per-family recall backed by one family unit cannot quantify between-family uncertainty; explicitly identify such degenerate intervals.

A Level 5 candidate passes only if its pooled family dev-test average precision exceeds both the fixed recipe logistic baseline (c) and the permission-count baseline (b), and the lower 95% bound of each paired difference in average precision exceeds zero. Use the same sampled units for candidate and comparator in every paired draw. Report family recall at 1% FPR and time results without additional gates. Freeze candidate specification, thresholds and baseline fits before unlocking dev-test.

Score each locked model on its own dev-test once. Cache predictions locally and append a ledger line with model, split and recipe digests, time, thresholds, cache reference and reason. Compute comparisons from the cache. The final holdout is scored once in Level 7 slice Lv7b with a ledger line. Any rerun requires a written reason and a new ledger entry. Its loader requires SHIELD_APK_FINAL_HOLDOUT=1 and a nonblank reason. Time loaders verify both digests and reject any shared protected row key.

## Validation sanity measurements

Each protocol uses separate fits on its train side only. Baseline (a) is the training malware prior. Baselines (b) and (c) are balanced L2 logistic regressions on permission count and the full vector respectively, with the L3 frozen C=10, liblinear, seed 42 and 2,000 maximum iterations. This benchmark evaluates continuous scores on all retained rows without L3's app eligibility threshold or profile weighting. All six fits or prior estimates were evaluated only on their corresponding validation memberships. No Level 5 candidate has been trained.

| Protocol | Validation malware prior | Baseline | ROC AUC [95% CI] | PR AUC [95% CI] |
|---|---:|---|---|---|
| A | 45.52% | Prior | .500 [.500, .500] | .455 [.276, .578] |
| A | 45.52% | Count | .884 [.835, .924] | .817 [.641, .896] |
| A | 45.52% | Recipe | .954 [.927, .975] | .950 [.881, .976] |
| B | 92.56% | Prior | .500 [.500, .500] | .926 [.918, .934] |
| B | 92.56% | Count | .916 [.891, .938] | .987 [.982, .991] |
| B | 92.56% | Recipe | .965 [.955, .973] | .996 [.994, .997] |

All 2,000 draws were valid per protocol. **Source/size shortcut warning.** Permission count alone exceeded the registered .85 ROC AUC threshold on both validation sides (.884 and .916). Collection effects could contribute to performance because the source determines the label.

| Validation cohort | Malware with exact training profile | Benign with exact training profile |
|---|---:|---:|
| A, all | 1,508 / 2,657 (56.76%) | 2,608 / 3,180 (82.01%) |
| A, shared-class package | 0 / 2 | 3 / 9 |
| B, all | 4,577 / 7,841 (58.37%) | 404 / 630 (64.13%) |
| B, shared-class package | 0 / 3 | 1 / 1 |

Shared-class packages occurred in both definite classes before de-duplication. An exact match means the identical 166-bit vector appeared in any training row of the same protocol.

## Per-family results

The table uses the local integer split-unit ID. Validation columns show baseline (c). Each ranking metric compares the family with all 3,180 validation negatives, so the malware prior is support divided by (support + 3,180). Recall uses the two pooled validation thresholds. Eighteen of 19 validation families meet the macro support floor. Brackets give percentile 95% intervals. Each macro estimate had 2,000 valid draws. Each individual family’s recall interval collapses to the reported point because its positives form one bootstrap unit. The last column gives valid ranking draws out of 2,000. Draws with zero sampled positives are undefined. In each macro draw, weight eligible family metrics by their sampled multiplicities.

| Validation baseline | Family-macro ROC AUC | Family-macro AP | Macro recall at 1% FPR | Macro recall at 5% FPR |
|---|---:|---:|---:|---:|
| Prior | 0.500 [0.500, 0.500] | 0.043 [0.038, 0.136] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |
| Count | 0.865 [0.820, 0.907] | 0.215 [0.185, 0.431] | 0.050 [0.017, 0.089] | 0.381 [0.259, 0.520] |
| Recipe | 0.933 [0.895, 0.968] | 0.578 [0.501, 0.778] | 0.523 [0.394, 0.660] | 0.710 [0.563, 0.835] |

| Evaluation side | Family ID | Retained positives | ROC AUC | AP | Recall at 1% FPR | Recall at 5% FPR | Valid draws |
|---|---:|---:|---:|---:|---:|---:|---:|
| validation | 7 | 58 | 0.983 [0.979, 0.987] | 0.422 [0.354, 0.733] | 0.328 | 0.948 | 1261 |
| validation | 24 | 397 | 0.995 [0.994, 0.996] | 0.986 [0.979, 0.995] | 0.965 | 0.992 | 1261 |
| validation | 46 | 66 | 0.972 [0.969, 0.974] | 0.711 [0.642, 0.871] | 0.712 | 0.924 | 1261 |
| validation | 75 | 291 | 0.995 [0.992, 0.998] | 0.927 [0.882, 0.984] | 0.935 | 1.000 | 1261 |
| validation | 78 | 10 | 0.895 [0.890, 0.900] | 0.703 [0.702, 0.709] | 0.700 | 0.700 | 1261 |
| validation | 85 | 43 | 0.946 [0.942, 0.950] | 0.539 [0.475, 0.715] | 0.535 | 0.721 | 1261 |
| validation | 105 | 390 | 0.946 [0.940, 0.951] | 0.720 [0.688, 0.885] | 0.338 | 0.662 | 1261 |
| validation | 108 | 83 | 0.994 [0.991, 0.996] | 0.762 [0.663, 0.934] | 0.940 | 0.988 | 1261 |
| validation | 123 | 45 | 0.765 [0.748, 0.780] | 0.069 [0.066, 0.177] | 0.022 | 0.022 | 1261 |
| validation | 130 | 26 | 0.923 [0.916, 0.930] | 0.388 [0.357, 0.484] | 0.385 | 0.423 | 1261 |
| validation | 137 | 140 | 0.975 [0.972, 0.979] | 0.723 [0.672, 0.875] | 0.579 | 0.757 | 1261 |
| validation | 145 | 60 | 0.723 [0.717, 0.729] | 0.296 [0.248, 0.458] | 0.333 | 0.483 | 1261 |
| validation | 162 | 198 | 0.926 [0.923, 0.929] | 0.781 [0.753, 0.870] | 0.636 | 0.803 | 1261 |
| validation | 175 | 22 | 0.821 [0.809, 0.832] | 0.049 [0.040, 0.152] | 0.182 | 0.227 | 1261 |
| validation | 180 | 59 | 0.962 [0.959, 0.966] | 0.599 [0.529, 0.780] | 0.661 | 0.797 | 1261 |
| validation | 187 | 220 | 0.965 [0.959, 0.971] | 0.633 [0.586, 0.845] | 0.350 | 0.545 | 1261 |
| validation | 192 | 124 | 0.966 [0.960, 0.973] | 0.494 [0.442, 0.766] | 0.258 | 0.927 | 1261 |
| validation | 230 | 29 | 0.997 [0.994, 0.999] | 0.682 [0.545, 0.921] | 1.000 | 1.000 | 1261 |
| validation | 237 | 396 | 0.938 [0.931, 0.944] | 0.621 [0.582, 0.844] | 0.250 | 0.553 | 1261 |
| dev_test | 22 | 24 | — | — | — | — | — |
| dev_test | 32 | 62 | — | — | — | — | — |
| dev_test | 33 | 29 | — | — | — | — | — |
| dev_test | 45 | 234 | — | — | — | — | — |
| dev_test | 52 | 73 | — | — | — | — | — |
| dev_test | 54 | 133 | — | — | — | — | — |
| dev_test | 56 | 29 | — | — | — | — | — |
| dev_test | 58 | 375 | — | — | — | — | — |
| dev_test | 62 | 90 | — | — | — | — | — |
| dev_test | 63 | 54 | — | — | — | — | — |
| dev_test | 64 | 393 | — | — | — | — | — |
| dev_test | 73 | 84 | — | — | — | — | — |
| dev_test | 74 | 380 | — | — | — | — | — |
| dev_test | 77 | 150 | — | — | — | — | — |
| dev_test | 92 | 21 | — | — | — | — | — |
| dev_test | 135 | 76 | — | — | — | — | — |
| dev_test | 169 | 20 | — | — | — | — | — |
| dev_test | 195 | 93 | — | — | — | — | — |
| dev_test | 203 | 34 | — | — | — | — | — |
| dev_test | 235 | 161 | — | — | — | — | — |
| final_holdout | 5 | 22 | — | — | — | — | — |
| final_holdout | 6 | 22 | — | — | — | — | — |
| final_holdout | 11 | 291 | — | — | — | — | — |
| final_holdout | 47 | 106 | — | — | — | — | — |
| final_holdout | 68 | 23 | — | — | — | — | — |
| final_holdout | 82 | 20 | — | — | — | — | — |
| final_holdout | 86 | 36 | — | — | — | — | — |
| final_holdout | 102 | 68 | — | — | — | — | — |
| final_holdout | 106 | 91 | — | — | — | — | — |
| final_holdout | 112 | 54 | — | — | — | — | — |
| final_holdout | 114 | 19 | — | — | — | — | — |
| final_holdout | 118 | 85 | — | — | — | — | — |
| final_holdout | 121 | 151 | — | — | — | — | — |
| final_holdout | 138 | 368 | — | — | — | — | — |
| final_holdout | 148 | 51 | — | — | — | — | — |
| final_holdout | 158 | 125 | — | — | — | — | — |
| final_holdout | 161 | 149 | — | — | — | — | — |
| final_holdout | 166 | 87 | — | — | — | — | — |
| final_holdout | 170 | 134 | — | — | — | — | — |
| final_holdout | 193 | 300 | — | — | — | — | — |
| final_holdout | 204 | 71 | — | — | — | — | — |
| final_holdout | 205 | 45 | — | — | — | — | — |
| final_holdout | 221 | 79 | — | — | — | — | — |
| final_holdout | 229 | 254 | — | — | — | — | — |

Dashes reserve results for the registered dev-test and Level 7 evaluations.

## Reproduction

From the project root, run `.venv/bin/python -c "import apk_splits as s; print(s.write_build(s.OUTPUT))"` for an initial freeze. To verify an existing freeze, supply a fresh local directory under the ignored benchmark root and compare all eight digests. The builder refuses an existing destination. Run `.venv/bin/python scripts/apk_validation_baselines.py` for the validation-only aggregates. Baseline reproduction requires the registered local freeze. The default loader names are train, validation, dev_test and final_holdout for A, with time_train, time_validation and time_dev_test for B.
