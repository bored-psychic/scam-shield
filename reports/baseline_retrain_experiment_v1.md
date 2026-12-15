# Baseline retraining experiment v1

Development-pool results obtained after the real-test evaluation.

Offline development-pool experiment. Nothing ships. No threshold is selected or recommended.
The hypothesis that insufficient genuine Indian SMS caused false alarms is not established.

The immutable private plan records source/input fingerprints, initial working-tree state, installed versions, effective parameters, folds and fixed cohorts.
Frozen plan: seeds 20261106, 20261107, 20261108; five StratifiedGroupKFold folds each; 2,000 whole-merged-group bootstrap replicates, seed 20261109. Exactly 45 sequential candidate fits.
Primary comparisons use Python-rounded three-decimal scores and thresholds. Rounding creates ties and may change fixed-point classifications. Raw candidate predictions remain private.
AUROC/ROC paired differences use matched scored rows; missing scores are excluded, never zero or ordinary negatives. Recall-target FPR is linearly interpolated between adjacent attainable ROC points, with tied scores entering together; it need not be a deployable deterministic threshold.
Each seed is evaluated using its pooled OOF predictions; the primary estimate averages the three seed metrics. Predictions are not concatenated or replaced with an averaged-score ensemble.
Paired bootstrap uses identical merged-group multiplicities for all heads and seeds, recalculates ROC interpolation, and averages seed metrics inside each replicate. Percentile intervals condition on fitted folds and omit some retraining/model-selection uncertainty.
Recipe: char_wb TF-IDF, ngram_range=(2,4), min_df=3, max_features=200000, sublinear_tf=True; LogisticRegression(max_iter=2000, class_weight="balanced"). All remaining parameters equal installed constructor defaults and shipped estimator parameters, checked before fitting.
Identical model_text(mask_pii=True, shipped mask version) is used at training and inference. Scores are uncalibrated logistic-regression outputs; no calibration or threshold refit was performed.
V2 classifier sample weights multiply inverse-frequency balanced class weights computed on the combined training labels. TF-IDF sees each row once, including w3; no row replication or weighted document-frequency adjustment.
Short normalized nonempty texts match only identical short strings; empty normalized strings never connect by similarity. Original groups are always retained. Complete pair checks merge groups transitively; public neighbors use a complete inverted index and exact Jaccard verification with safe size pruning.
Public train/validation rows are selected by split_map membership before text preprocessing. Public test text is not analysed. One globally filtered, ordered public cohort is used by V1 and every V2 pool-CV fit.
Optional unfiltered-public V1 diagnostic omitted as pre-specified. Optional router measurements omitted: report.to_report calls config.model_versions, which fingerprints the default MuRIL weight artifact. That artifact is outside the permitted local inputs and the read allowlist denies it. App settings were not changed to bypass this boundary. No partial router measurement substitutes for text metrics.
MuRIL is the frozen cached reference, never reloaded or rescored. Metadata/position alignment cannot prove unchanged text; no trusted prior text fingerprint is available. V0 cached score agreement checks current baseline consistency only.
V0 remains the splits-v1 fit; V1 is a current-public-only control, not a historical reproduction. Without the splits-v1 snapshot, overlap with current validation cannot be checked; V0 validation performance may be optimistic. This does not excuse any metric.

Recipe and verification

Development-pool results obtained after the real-test evaluation.

| item | value |
| --- | --- |
| mask version | v2 |
| Suspicious threshold | 0.423000 |
| Likely threshold | 0.656000 |
| cache baseline mismatches | 0 |
| pool rows | 985 |
| genuine | 898 |
| scam | 87 |
| joblib | 1.6.0 |
| numpy | 2.5.3 |
| python | 3.13.3 |
| scipy | 1.18.1 |
| sklearn | 1.9.1 |

Effective installed estimator parameters

Development-pool results obtained after the real-test evaluation.

| estimator.parameter | value |
| --- | --- |
| classifier.C | 1.0 |
| classifier.class_weight | "balanced" |
| classifier.dual | false |
| classifier.fit_intercept | true |
| classifier.intercept_scaling | 1 |
| classifier.l1_ratio | 0.0 |
| classifier.max_iter | 2000 |
| classifier.n_jobs | null |
| classifier.penalty | "deprecated" |
| classifier.random_state | null |
| classifier.solver | "lbfgs" |
| classifier.tol | 0.0001 |
| classifier.verbose | 0 |
| classifier.warm_start | false |
| vectorizer.analyzer | "char_wb" |
| vectorizer.binary | false |
| vectorizer.decode_error | "strict" |
| vectorizer.dtype | "float64" |
| vectorizer.encoding | "utf-8" |
| vectorizer.input | "content" |
| vectorizer.lowercase | true |
| vectorizer.max_df | 1.0 |
| vectorizer.max_features | 200000 |
| vectorizer.min_df | 3 |
| vectorizer.ngram_range | [2, 4] |
| vectorizer.norm | "l2" |
| vectorizer.preprocessor | null |
| vectorizer.smooth_idf | true |
| vectorizer.stop_words | null |
| vectorizer.strip_accents | null |
| vectorizer.sublinear_tf | true |
| vectorizer.token_pattern | "(?u)\\b\\w\\w+\\b" |
| vectorizer.tokenizer | null |
| vectorizer.use_idf | true |
| vectorizer.vocabulary | null |

Grouping statistics

Development-pool results obtained after the real-test evaluation.

| view | groups | min | median | max | mixed | scam-bearing | largest share |
| --- | --- | --- | --- | --- | --- | --- | --- |
| original | 580 | 1 | 1.000000 | 3 | 0 | 53 | 0.003046 |
| merged | 579 | 1 | 1.000000 | 6 | 0 | 53 | 0.006091 |

Held-out rows with a training near-duplicate

Development-pool results obtained after the real-test evaluation.

| seed | original groups | merged groups |
| --- | --- | --- |
| 20261106 | 0 | 0 |
| 20261107 | 2 | 0 |
| 20261108 | 0 | 0 |

Public exclusions and overlaps

Development-pool results obtained after the real-test evaluation.

| measure | rows |
| --- | --- |
| additional_near | 6 |
| exact_union | 0 |
| model_exact | 0 |
| public_train_after | 38947 |
| public_train_before | 38953 |
| public_validation | 5267 |
| raw_exact | 0 |
| regression_pool_excluded | 0 |
| regression_public_excluded | 0 |
| validation_pool_exact | 0 |
| validation_pool_near | 0 |
| validation_train_exact | 0 |
| validation_train_near | 0 |

Score coverage per head (same across seeds)

Development-pool results obtained after the real-test evaluation.

| head | label | total | scored | missing |
| --- | --- | --- | --- | --- |
| V0 | 0 | 898 | 898 | 0 |
| V0 | 1 | 87 | 87 | 0 |
| V1 | 0 | 898 | 898 | 0 |
| V1 | 1 | 87 | 87 | 0 |
| V2-w1 | 0 | 898 | 898 | 0 |
| V2-w1 | 1 | 87 | 87 | 0 |
| V2-w3 | 0 | 898 | 898 | 0 |
| V2-w3 | 1 | 87 | 87 | 0 |
| V3 | 0 | 898 | 898 | 0 |
| V3 | 1 | 87 | 87 | 0 |
| MuRIL | 0 | 898 | 889 | 9 |
| MuRIL | 1 | 87 | 87 | 0 |

Per-seed text metrics

Development-pool results obtained after the real-test evaluation.

| head | seed | AUROC | FPR90 | FPR95 | precision | recall | F1 | FPR | likely_genuine | likely_scam |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| V0 | 20261106 | 0.626315 | 0.630290 | 0.721604 | 0.109499 | 0.954023 | 0.196450 | 0.751670 | 0.608018 | 0.885057 |
| V0 | 20261107 | 0.626315 | 0.630290 | 0.721604 | 0.109499 | 0.954023 | 0.196450 | 0.751670 | 0.608018 | 0.885057 |
| V0 | 20261108 | 0.626315 | 0.630290 | 0.721604 | 0.109499 | 0.954023 | 0.196450 | 0.751670 | 0.608018 | 0.885057 |
| V1 | 20261106 | 0.637157 | 0.643987 | 0.768374 | 0.110959 | 0.931034 | 0.198286 | 0.722717 | 0.540089 | 0.781609 |
| V1 | 20261107 | 0.637157 | 0.643987 | 0.768374 | 0.110959 | 0.931034 | 0.198286 | 0.722717 | 0.540089 | 0.781609 |
| V1 | 20261108 | 0.637157 | 0.643987 | 0.768374 | 0.110959 | 0.931034 | 0.198286 | 0.722717 | 0.540089 | 0.781609 |
| V2-w1 | 20261106 | 0.744656 | 0.567149 | 0.614699 | 0.145492 | 0.816092 | 0.246957 | 0.464365 | 0.249443 | 0.586207 |
| V2-w1 | 20261107 | 0.737834 | 0.594655 | 0.745713 | 0.144958 | 0.793103 | 0.245115 | 0.453229 | 0.244989 | 0.563218 |
| V2-w1 | 20261108 | 0.744989 | 0.566036 | 0.651058 | 0.147917 | 0.816092 | 0.250441 | 0.455457 | 0.246102 | 0.609195 |
| V2-w3 | 20261106 | 0.798492 | 0.481236 | 0.630624 | 0.204142 | 0.793103 | 0.324706 | 0.299555 | 0.145880 | 0.459770 |
| V2-w3 | 20261107 | 0.791542 | 0.476615 | 0.672745 | 0.191740 | 0.747126 | 0.305164 | 0.305122 | 0.152561 | 0.517241 |
| V2-w3 | 20261108 | 0.794095 | 0.490312 | 0.692595 | 0.189189 | 0.724138 | 0.300000 | 0.300668 | 0.160356 | 0.517241 |
| V3 | 20261106 | 0.812412 | 0.715256 | 0.749777 | 0.416667 | 0.517241 | 0.461538 | 0.070156 | 0.001114 | 0.195402 |
| V3 | 20261107 | 0.801481 | 0.622383 | 0.699555 | 0.457447 | 0.494253 | 0.475138 | 0.056793 | 0.004454 | 0.149425 |
| V3 | 20261108 | 0.824175 | 0.587194 | 0.764254 | 0.489796 | 0.551724 | 0.518919 | 0.055679 | 0.006682 | 0.172414 |
| MuRIL | 20261106 | 0.718281 | 0.524747 | 0.596175 | 0.128882 | 0.954023 | 0.227086 | 0.631046 | 0.613048 | 0.954023 |
| MuRIL | 20261107 | 0.718281 | 0.524747 | 0.596175 | 0.128882 | 0.954023 | 0.227086 | 0.631046 | 0.613048 | 0.954023 |
| MuRIL | 20261108 | 0.718281 | 0.524747 | 0.596175 | 0.128882 | 0.954023 | 0.227086 | 0.631046 | 0.613048 | 0.954023 |

Mean text metrics, seed range and paired-group bootstrap intervals

Development-pool results obtained after the real-test evaluation.

| head | metric | mean | seed min | seed max | 95% low | 95% high | valid |
| --- | --- | --- | --- | --- | --- | --- | --- |
| V0 | AUROC | 0.626315 | 0.626315 | 0.626315 | 0.561382 | 0.694765 | 2000 |
| V0 | FPR90 | 0.630290 | 0.630290 | 0.630290 | 0.536770 | 0.744192 | 2000 |
| V0 | FPR95 | 0.721604 | 0.721604 | 0.721604 | 0.581147 | 0.818703 | 2000 |
| V0 | precision | 0.109499 | 0.109499 | 0.109499 | 0.079717 | 0.144134 | 2000 |
| V0 | recall | 0.954023 | 0.954023 | 0.954023 | 0.909068 | 0.989474 | 2000 |
| V0 | F1 | 0.196450 | 0.196450 | 0.196450 | 0.147023 | 0.250292 | 2000 |
| V0 | FPR | 0.751670 | 0.751670 | 0.751670 | 0.711053 | 0.787212 | 2000 |
| V0 | likely_genuine | 0.608018 | 0.608018 | 0.608018 | 0.562699 | 0.652269 | 2000 |
| V0 | likely_scam | 0.885057 | 0.885057 | 0.885057 | 0.803899 | 0.958904 | 2000 |
| V1 | AUROC | 0.637157 | 0.637157 | 0.637157 | 0.571094 | 0.709226 | 2000 |
| V1 | FPR90 | 0.643987 | 0.643987 | 0.643987 | 0.510666 | 0.777781 | 2000 |
| V1 | FPR95 | 0.768374 | 0.768374 | 0.768374 | 0.565539 | 0.884322 | 2000 |
| V1 | precision | 0.110959 | 0.110959 | 0.110959 | 0.080160 | 0.146542 | 2000 |
| V1 | recall | 0.931034 | 0.931034 | 0.931034 | 0.864574 | 0.985714 | 2000 |
| V1 | F1 | 0.198286 | 0.198286 | 0.198286 | 0.146644 | 0.253489 | 2000 |
| V1 | FPR | 0.722717 | 0.722717 | 0.722717 | 0.681561 | 0.761313 | 2000 |
| V1 | likely_genuine | 0.540089 | 0.540089 | 0.540089 | 0.492537 | 0.585367 | 2000 |
| V1 | likely_scam | 0.781609 | 0.781609 | 0.781609 | 0.651134 | 0.904784 | 2000 |
| V2-w1 | AUROC | 0.742493 | 0.737834 | 0.744989 | 0.683718 | 0.803198 | 2000 |
| V2-w1 | FPR90 | 0.575947 | 0.566036 | 0.594655 | 0.427056 | 0.674546 | 2000 |
| V2-w1 | FPR95 | 0.670490 | 0.614699 | 0.745713 | 0.531399 | 0.795312 | 2000 |
| V2-w1 | precision | 0.146122 | 0.144958 | 0.147917 | 0.103143 | 0.192948 | 2000 |
| V2-w1 | recall | 0.808429 | 0.793103 | 0.816092 | 0.702602 | 0.904256 | 2000 |
| V2-w1 | F1 | 0.247504 | 0.245115 | 0.250441 | 0.181897 | 0.313292 | 2000 |
| V2-w1 | FPR | 0.457684 | 0.453229 | 0.464365 | 0.413652 | 0.502271 | 2000 |
| V2-w1 | likely_genuine | 0.246845 | 0.244989 | 0.249443 | 0.205401 | 0.285342 | 2000 |
| V2-w1 | likely_scam | 0.586207 | 0.563218 | 0.609195 | 0.441427 | 0.724471 | 2000 |
| V2-w3 | AUROC | 0.794710 | 0.791542 | 0.798492 | 0.742398 | 0.846164 | 2000 |
| V2-w3 | FPR90 | 0.482721 | 0.476615 | 0.490312 | 0.342191 | 0.667814 | 2000 |
| V2-w3 | FPR95 | 0.665321 | 0.630624 | 0.692595 | 0.444089 | 0.760576 | 2000 |
| V2-w3 | precision | 0.195024 | 0.189189 | 0.204142 | 0.136668 | 0.260414 | 2000 |
| V2-w3 | recall | 0.754789 | 0.724138 | 0.793103 | 0.644188 | 0.861119 | 2000 |
| V2-w3 | F1 | 0.309957 | 0.300000 | 0.324706 | 0.227112 | 0.391313 | 2000 |
| V2-w3 | FPR | 0.301782 | 0.299555 | 0.305122 | 0.261118 | 0.341200 | 2000 |
| V2-w3 | likely_genuine | 0.152932 | 0.145880 | 0.160356 | 0.122873 | 0.183222 | 2000 |
| V2-w3 | likely_scam | 0.498084 | 0.459770 | 0.517241 | 0.368613 | 0.622222 | 2000 |
| V3 | AUROC | 0.812689 | 0.801481 | 0.824175 | 0.735270 | 0.884532 | 2000 |
| V3 | FPR90 | 0.641611 | 0.587194 | 0.715256 | 0.352843 | 0.809509 | 2000 |
| V3 | FPR95 | 0.737862 | 0.699555 | 0.764254 | 0.462909 | 0.860777 | 2000 |
| V3 | precision | 0.454636 | 0.416667 | 0.489796 | 0.329299 | 0.587051 | 2000 |
| V3 | recall | 0.521073 | 0.494253 | 0.551724 | 0.390242 | 0.653521 | 2000 |
| V3 | F1 | 0.485199 | 0.461538 | 0.518919 | 0.365409 | 0.594537 | 2000 |
| V3 | FPR | 0.060876 | 0.055679 | 0.070156 | 0.042217 | 0.082143 | 2000 |
| V3 | likely_genuine | 0.004083 | 0.001114 | 0.006682 | 0.000374 | 0.009260 | 2000 |
| V3 | likely_scam | 0.172414 | 0.149425 | 0.195402 | 0.087491 | 0.265975 | 2000 |
| MuRIL | AUROC | 0.718281 | 0.718281 | 0.718281 | 0.661441 | 0.776193 | 2000 |
| MuRIL | FPR90 | 0.524747 | 0.524747 | 0.524747 | 0.450917 | 0.624720 | 2000 |
| MuRIL | FPR95 | 0.596175 | 0.596175 | 0.596175 | 0.494410 | 0.833663 | 2000 |
| MuRIL | precision | 0.128882 | 0.128882 | 0.128882 | 0.094245 | 0.169812 | 2000 |
| MuRIL | recall | 0.954023 | 0.954023 | 0.954023 | 0.904762 | 0.989594 | 2000 |
| MuRIL | F1 | 0.227086 | 0.227086 | 0.227086 | 0.171259 | 0.287690 | 2000 |
| MuRIL | FPR | 0.631046 | 0.631046 | 0.631046 | 0.583715 | 0.674834 | 2000 |
| MuRIL | likely_genuine | 0.613048 | 0.613048 | 0.613048 | 0.565409 | 0.657837 | 2000 |
| MuRIL | likely_scam | 0.954023 | 0.954023 | 0.954023 | 0.904762 | 0.989594 | 2000 |

Paired differences (candidate minus reference); matched scored rows

Development-pool results obtained after the real-test evaluation.

| candidate | reference | metric | difference | 95% low | 95% high | valid | matched rows |
| --- | --- | --- | --- | --- | --- | --- | --- |
| V1 | V0 | AUROC | 0.010841 | -0.005709 | 0.025868 | 2000 | 985 |
| V1 | V0 | FPR90 | 0.013697 | -0.058897 | 0.069372 | 2000 | 985 |
| V1 | V0 | FPR95 | 0.046771 | -0.044354 | 0.088961 | 2000 | 985 |
| V1 | V0 | precision | 0.001460 | -0.002795 | 0.005303 | 2000 | 985 |
| V1 | V0 | recall | -0.022989 | -0.062500 | 0.000000 | 2000 | 985 |
| V1 | V0 | F1 | 0.001837 | -0.005766 | 0.008194 | 2000 | 985 |
| V1 | V0 | FPR | -0.028953 | -0.044907 | -0.014354 | 2000 | 985 |
| V1 | V0 | likely_genuine | -0.067929 | -0.096219 | -0.043575 | 2000 | 985 |
| V1 | V0 | likely_scam | -0.103448 | -0.201837 | -0.023256 | 2000 | 985 |
| V1 | MuRIL | AUROC | -0.083893 | -0.134186 | -0.027413 | 2000 | 976 |
| V1 | MuRIL | FPR90 | 0.123510 | -0.000376 | 0.216906 | 2000 | 976 |
| V1 | MuRIL | FPR95 | 0.177728 | -0.041298 | 0.233371 | 2000 | 976 |
| V1 | MuRIL | precision | -0.017618 | -0.028020 | -0.009542 | 2000 | 976 |
| V1 | MuRIL | recall | -0.022989 | -0.077922 | 0.000000 | 2000 | 976 |
| V1 | MuRIL | F1 | -0.028313 | -0.044371 | -0.015801 | 2000 | 976 |
| V1 | MuRIL | FPR | 0.096738 | 0.057619 | 0.136314 | 2000 | 976 |
| V1 | MuRIL | likely_genuine | -0.068616 | -0.103648 | -0.034172 | 2000 | 976 |
| V1 | MuRIL | likely_scam | -0.172414 | -0.285714 | -0.065217 | 2000 | 976 |
| V2-w1 | V0 | AUROC | 0.116178 | 0.077536 | 0.152449 | 2000 | 985 |
| V2-w1 | V0 | FPR90 | -0.054343 | -0.162305 | 0.032612 | 2000 | 985 |
| V2-w1 | V0 | FPR95 | -0.051114 | -0.156915 | 0.083671 | 2000 | 985 |
| V2-w1 | V0 | precision | 0.036623 | 0.017548 | 0.057297 | 2000 | 985 |
| V2-w1 | V0 | recall | -0.145594 | -0.243420 | -0.059517 | 2000 | 985 |
| V2-w1 | V0 | F1 | 0.051055 | 0.021396 | 0.080234 | 2000 | 985 |
| V2-w1 | V0 | FPR | -0.293987 | -0.334470 | -0.252975 | 2000 | 985 |
| V2-w1 | V0 | likely_genuine | -0.361173 | -0.405893 | -0.317804 | 2000 | 985 |
| V2-w1 | V0 | likely_scam | -0.298851 | -0.430236 | -0.187247 | 2000 | 985 |
| V2-w1 | V1 | AUROC | 0.105336 | 0.064995 | 0.143854 | 2000 | 985 |
| V2-w1 | V1 | FPR90 | -0.068040 | -0.176575 | 0.045615 | 2000 | 985 |
| V2-w1 | V1 | FPR95 | -0.097884 | -0.202386 | 0.098709 | 2000 | 985 |
| V2-w1 | V1 | precision | 0.035163 | 0.017137 | 0.054473 | 2000 | 985 |
| V2-w1 | V1 | recall | -0.122605 | -0.219636 | -0.044439 | 2000 | 985 |
| V2-w1 | V1 | F1 | 0.049218 | 0.021117 | 0.076732 | 2000 | 985 |
| V2-w1 | V1 | FPR | -0.265033 | -0.303440 | -0.225403 | 2000 | 985 |
| V2-w1 | V1 | likely_genuine | -0.293244 | -0.334452 | -0.252693 | 2000 | 985 |
| V2-w1 | V1 | likely_scam | -0.195402 | -0.320000 | -0.086529 | 2000 | 985 |
| V2-w1 | MuRIL | AUROC | 0.022129 | -0.036489 | 0.081275 | 2000 | 976 |
| V2-w1 | MuRIL | FPR90 | 0.055531 | -0.077292 | 0.124944 | 2000 | 976 |
| V2-w1 | MuRIL | FPR95 | 0.078103 | -0.084036 | 0.186400 | 2000 | 976 |
| V2-w1 | MuRIL | precision | 0.017544 | 0.000222 | 0.036296 | 2000 | 976 |
| V2-w1 | MuRIL | recall | -0.145594 | -0.248379 | -0.055539 | 2000 | 976 |
| V2-w1 | MuRIL | F1 | 0.020854 | -0.008025 | 0.049177 | 2000 | 976 |
| V2-w1 | MuRIL | FPR | -0.169854 | -0.212418 | -0.129452 | 2000 | 976 |
| V2-w1 | MuRIL | likely_genuine | -0.363705 | -0.410291 | -0.319921 | 2000 | 976 |
| V2-w1 | MuRIL | likely_scam | -0.367816 | -0.515533 | -0.235520 | 2000 | 976 |
| V2-w3 | V0 | AUROC | 0.168395 | 0.117316 | 0.217133 | 2000 | 985 |
| V2-w3 | V0 | FPR90 | -0.147569 | -0.279706 | 0.021058 | 2000 | 985 |
| V2-w3 | V0 | FPR95 | -0.056282 | -0.257641 | 0.085874 | 2000 | 985 |
| V2-w3 | V0 | precision | 0.085525 | 0.050504 | 0.125278 | 2000 | 985 |
| V2-w3 | V0 | recall | -0.199234 | -0.311357 | -0.096892 | 2000 | 985 |
| V2-w3 | V0 | F1 | 0.113507 | 0.067332 | 0.160794 | 2000 | 985 |
| V2-w3 | V0 | FPR | -0.449889 | -0.493439 | -0.405459 | 2000 | 985 |
| V2-w3 | V0 | likely_genuine | -0.455085 | -0.499284 | -0.409671 | 2000 | 985 |
| V2-w3 | V0 | likely_scam | -0.386973 | -0.512439 | -0.268921 | 2000 | 985 |
| V2-w3 | V1 | AUROC | 0.157553 | 0.101985 | 0.211111 | 2000 | 985 |
| V2-w3 | V1 | FPR90 | -0.161266 | -0.302646 | 0.034489 | 2000 | 985 |
| V2-w3 | V1 | FPR95 | -0.103053 | -0.298385 | 0.092949 | 2000 | 985 |
| V2-w3 | V1 | precision | 0.084065 | 0.049672 | 0.123064 | 2000 | 985 |
| V2-w3 | V1 | recall | -0.176245 | -0.286484 | -0.081748 | 2000 | 985 |
| V2-w3 | V1 | F1 | 0.111670 | 0.066421 | 0.156488 | 2000 | 985 |
| V2-w3 | V1 | FPR | -0.420935 | -0.464932 | -0.377995 | 2000 | 985 |
| V2-w3 | V1 | likely_genuine | -0.387157 | -0.429912 | -0.343197 | 2000 | 985 |
| V2-w3 | V1 | likely_scam | -0.283525 | -0.425644 | -0.149520 | 2000 | 985 |
| V2-w3 | MuRIL | AUROC | 0.074986 | 0.012951 | 0.136279 | 2000 | 976 |
| V2-w3 | MuRIL | FPR90 | -0.038264 | -0.177128 | 0.125446 | 2000 | 976 |
| V2-w3 | MuRIL | FPR95 | 0.071447 | -0.158635 | 0.178300 | 2000 | 976 |
| V2-w3 | MuRIL | precision | 0.066723 | 0.034779 | 0.102402 | 2000 | 976 |
| V2-w3 | MuRIL | recall | -0.199234 | -0.315794 | -0.094593 | 2000 | 976 |
| V2-w3 | MuRIL | F1 | 0.083604 | 0.038356 | 0.129505 | 2000 | 976 |
| V2-w3 | MuRIL | FPR | -0.327334 | -0.374667 | -0.281093 | 2000 | 976 |
| V2-w3 | MuRIL | likely_genuine | -0.458568 | -0.504344 | -0.412571 | 2000 | 976 |
| V2-w3 | MuRIL | likely_scam | -0.455939 | -0.587523 | -0.328429 | 2000 | 976 |
| V3 | V0 | AUROC | 0.186374 | 0.094226 | 0.277449 | 2000 | 985 |
| V3 | V0 | FPR90 | 0.011321 | -0.317894 | 0.208520 | 2000 | 985 |
| V3 | V0 | FPR95 | 0.016258 | -0.289141 | 0.231616 | 2000 | 985 |
| V3 | V0 | precision | 0.345138 | 0.232997 | 0.460396 | 2000 | 985 |
| V3 | V0 | recall | -0.432950 | -0.576931 | -0.285207 | 2000 | 985 |
| V3 | V0 | F1 | 0.288749 | 0.180671 | 0.393787 | 2000 | 985 |
| V3 | V0 | FPR | -0.690794 | -0.729591 | -0.648105 | 2000 | 985 |
| V3 | V0 | likely_genuine | -0.603935 | -0.648031 | -0.559319 | 2000 | 985 |
| V3 | V0 | likely_scam | -0.712644 | -0.825762 | -0.592207 | 2000 | 985 |
| V3 | V1 | AUROC | 0.175533 | 0.080471 | 0.267966 | 2000 | 985 |
| V3 | V1 | FPR90 | -0.002376 | -0.345541 | 0.227420 | 2000 | 985 |
| V3 | V1 | FPR95 | -0.030512 | -0.338594 | 0.246209 | 2000 | 985 |
| V3 | V1 | precision | 0.343678 | 0.231937 | 0.459187 | 2000 | 985 |
| V3 | V1 | recall | -0.409962 | -0.561741 | -0.253777 | 2000 | 985 |
| V3 | V1 | F1 | 0.286912 | 0.178973 | 0.392049 | 2000 | 985 |
| V3 | V1 | FPR | -0.661841 | -0.705232 | -0.619262 | 2000 | 985 |
| V3 | V1 | likely_genuine | -0.536006 | -0.580047 | -0.488505 | 2000 | 985 |
| V3 | V1 | likely_scam | -0.609195 | -0.764489 | -0.443065 | 2000 | 985 |
| V3 | MuRIL | AUROC | 0.094939 | 0.002237 | 0.183885 | 2000 | 976 |
| V3 | MuRIL | FPR90 | 0.113986 | -0.207454 | 0.298679 | 2000 | 976 |
| V3 | MuRIL | FPR95 | 0.139033 | -0.220203 | 0.305974 | 2000 | 976 |
| V3 | MuRIL | precision | 0.330375 | 0.219779 | 0.443926 | 2000 | 976 |
| V3 | MuRIL | recall | -0.432950 | -0.570111 | -0.288269 | 2000 | 976 |
| V3 | MuRIL | F1 | 0.260725 | 0.152479 | 0.367796 | 2000 | 976 |
| V3 | MuRIL | FPR | -0.570679 | -0.615847 | -0.523426 | 2000 | 976 |
| V3 | MuRIL | likely_genuine | -0.608924 | -0.653509 | -0.561935 | 2000 | 976 |
| V3 | MuRIL | likely_scam | -0.781609 | -0.884449 | -0.666667 | 2000 | 976 |

Error-contributing merged groups

Development-pool results obtained after the real-test evaluation.

| head | seed | false alarms | missed scams |
| --- | --- | --- | --- |
| V0 | 20261106 | 372 | 4 |
| V0 | 20261107 | 372 | 4 |
| V0 | 20261108 | 372 | 4 |
| V1 | 20261106 | 360 | 5 |
| V1 | 20261107 | 360 | 5 |
| V1 | 20261108 | 360 | 5 |
| V2-w1 | 20261106 | 252 | 12 |
| V2-w1 | 20261107 | 250 | 13 |
| V2-w1 | 20261108 | 248 | 12 |
| V2-w3 | 20261106 | 175 | 14 |
| V2-w3 | 20261107 | 182 | 17 |
| V2-w3 | 20261108 | 178 | 17 |
| V3 | 20261106 | 38 | 26 |
| V3 | 20261107 | 31 | 26 |
| V3 | 20261108 | 32 | 26 |
| MuRIL | 20261106 | 317 | 4 |
| MuRIL | 20261107 | 317 | 4 |
| MuRIL | 20261108 | 317 | 4 |

V1 versus V0 on public validation

Development-pool results obtained after the real-test evaluation.

| head | F1 | recall | FPR |
| --- | --- | --- | --- |
| V0 | 0.907737 | 0.952257 | 0.040826 |
| V1 | 0.907660 | 0.951389 | 0.040583 |

Public-validation V1 minus V0 F1: -0.000076. The 0.05 caution boundary was not exceeded.

Selected diagnostic candidate: V2-w3. Selection uses lowest mean OOF interpolated FPR90; ties within 1e-6 follow V2-w1, V2-w3, V3. Incomplete candidates are ineligible. Selection does not authorize shipping.

Dedicated clean public-validation regression refits

Development-pool results obtained after the real-test evaluation.

| model | F1 | recall | FPR | F1 minus V0 | recall minus V0 | scored |
| --- | --- | --- | --- | --- | --- | --- |
| candidate | 0.910305 | 0.947049 | 0.037424 | 0.002568 | -0.005208 | 5267.000000 |
| V1 | 0.907660 | 0.951389 | 0.040583 | -0.000076 | -0.000868 | 5267.000000 |
| V0 | 0.907737 | 0.952257 | 0.040826 | 0.000000 | 0.000000 | 5267.000000 |

Pre-registered criteria

Development-pool results obtained after the real-test evaluation.

| candidate | (1) FPR90 vs both controls | (2) recall >=0.85 | (3) validation F1 within 0.03 | earns separate switch decision |
| --- | --- | --- | --- | --- |
| V2-w1 | failed | failed | not evaluated | no |
| V2-w3 | failed | failed | passed | no |
| V3 | failed | failed | not evaluated | no |

Fit audit (small held-out scam denominators flagged below 20)

Development-pool results obtained after the real-test evaluation.

| variant | seed | fold | train rows | train scam | public rows | pool train | held out | held scam | train groups | held groups | small scam denominator | vocabulary size | iterations | converged | status | seconds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| V1 | NA | NA | 38947 | 9868 | NA | NA | NA | NA | NA | NA | NA | 189551 | 55 | True | ok | 31.153576 |
| V2-w1 | 20261106 | 0 | 39735 | 9938 | 38947 | 788 | 197 | 17 | 464 | 115 | True | 191247 | 43 | True | ok | 26.576761 |
| V2-w3 | 20261106 | 0 | 39735 | 9938 | 38947 | 788 | 197 | 17 | 464 | 115 | True | 191247 | 34 | True | ok | 26.042771 |
| V3 | 20261106 | 0 | 788 | 70 | 0 | 788 | 197 | 17 | 464 | 115 | True | 10449 | 11 | True | ok | 0.205209 |
| V2-w1 | 20261106 | 1 | 39735 | 9938 | 38947 | 788 | 197 | 17 | 463 | 116 | True | 191302 | 40 | True | ok | 26.541338 |
| V2-w3 | 20261106 | 1 | 39735 | 9938 | 38947 | 788 | 197 | 17 | 463 | 116 | True | 191302 | 30 | True | ok | 25.599639 |
| V3 | 20261106 | 1 | 788 | 70 | 0 | 788 | 197 | 17 | 463 | 116 | True | 10564 | 19 | True | ok | 0.217174 |
| V2-w1 | 20261106 | 2 | 39735 | 9938 | 38947 | 788 | 197 | 17 | 463 | 116 | True | 191223 | 24 | True | ok | 24.797866 |
| V2-w3 | 20261106 | 2 | 39735 | 9938 | 38947 | 788 | 197 | 17 | 463 | 116 | True | 191223 | 23 | True | ok | 24.768441 |
| V3 | 20261106 | 2 | 788 | 70 | 0 | 788 | 197 | 17 | 463 | 116 | True | 10473 | 12 | True | ok | 0.206899 |
| V2-w1 | 20261106 | 3 | 39735 | 9937 | 38947 | 788 | 197 | 18 | 463 | 116 | True | 191293 | 49 | True | ok | 27.073486 |
| V2-w3 | 20261106 | 3 | 39735 | 9937 | 38947 | 788 | 197 | 18 | 463 | 116 | True | 191293 | 34 | True | ok | 25.767798 |
| V3 | 20261106 | 3 | 788 | 69 | 0 | 788 | 197 | 18 | 463 | 116 | True | 10618 | 9 | True | ok | 0.205566 |
| V2-w1 | 20261106 | 4 | 39735 | 9937 | 38947 | 788 | 197 | 18 | 463 | 116 | True | 191369 | 30 | True | ok | 25.438246 |
| V2-w3 | 20261106 | 4 | 39735 | 9937 | 38947 | 788 | 197 | 18 | 463 | 116 | True | 191369 | 34 | True | ok | 25.885002 |
| V3 | 20261106 | 4 | 788 | 69 | 0 | 788 | 197 | 18 | 463 | 116 | True | 10731 | 12 | True | ok | 0.209787 |
| V2-w1 | 20261107 | 0 | 39735 | 9938 | 38947 | 788 | 197 | 17 | 464 | 115 | True | 191268 | 43 | True | ok | 26.786554 |
| V2-w3 | 20261107 | 0 | 39735 | 9938 | 38947 | 788 | 197 | 17 | 464 | 115 | True | 191268 | 22 | True | ok | 24.768461 |
| V3 | 20261107 | 0 | 788 | 70 | 0 | 788 | 197 | 17 | 464 | 115 | True | 10622 | 17 | True | ok | 0.212933 |
| V2-w1 | 20261107 | 1 | 39735 | 9938 | 38947 | 788 | 197 | 17 | 463 | 116 | True | 191256 | 37 | True | ok | 26.145663 |
| V2-w3 | 20261107 | 1 | 39735 | 9938 | 38947 | 788 | 197 | 17 | 463 | 116 | True | 191256 | 44 | True | ok | 27.120070 |
| V3 | 20261107 | 1 | 788 | 70 | 0 | 788 | 197 | 17 | 463 | 116 | True | 10572 | 10 | True | ok | 0.232235 |
| V2-w1 | 20261107 | 2 | 39735 | 9938 | 38947 | 788 | 197 | 17 | 463 | 116 | True | 191349 | 32 | True | ok | 25.627640 |
| V2-w3 | 20261107 | 2 | 39735 | 9938 | 38947 | 788 | 197 | 17 | 463 | 116 | True | 191349 | 23 | True | ok | 24.744301 |
| V3 | 20261107 | 2 | 788 | 70 | 0 | 788 | 197 | 17 | 463 | 116 | True | 10725 | 13 | True | ok | 0.210292 |
| V2-w1 | 20261107 | 3 | 39735 | 9937 | 38947 | 788 | 197 | 18 | 463 | 116 | True | 191318 | 41 | True | ok | 26.391332 |
| V2-w3 | 20261107 | 3 | 39735 | 9937 | 38947 | 788 | 197 | 18 | 463 | 116 | True | 191318 | 24 | True | ok | 24.873292 |
| V3 | 20261107 | 3 | 788 | 69 | 0 | 788 | 197 | 18 | 463 | 116 | True | 10657 | 12 | True | ok | 0.212988 |
| V2-w1 | 20261107 | 4 | 39735 | 9937 | 38947 | 788 | 197 | 18 | 463 | 116 | True | 191211 | 36 | True | ok | 26.018496 |
| V2-w3 | 20261107 | 4 | 39735 | 9937 | 38947 | 788 | 197 | 18 | 463 | 116 | True | 191211 | 19 | True | ok | 24.466674 |
| V3 | 20261107 | 4 | 788 | 69 | 0 | 788 | 197 | 18 | 463 | 116 | True | 10279 | 17 | True | ok | 0.212650 |
| V2-w1 | 20261108 | 0 | 39735 | 9938 | 38947 | 788 | 197 | 17 | 464 | 115 | True | 191234 | 39 | True | ok | 26.468966 |
| V2-w3 | 20261108 | 0 | 39735 | 9938 | 38947 | 788 | 197 | 17 | 464 | 115 | True | 191234 | 36 | True | ok | 26.150461 |
| V3 | 20261108 | 0 | 788 | 70 | 0 | 788 | 197 | 17 | 464 | 115 | True | 10500 | 12 | True | ok | 0.214306 |
| V2-w1 | 20261108 | 1 | 39735 | 9938 | 38947 | 788 | 197 | 17 | 463 | 116 | True | 191245 | 33 | True | ok | 25.628841 |
| V2-w3 | 20261108 | 1 | 39735 | 9938 | 38947 | 788 | 197 | 17 | 463 | 116 | True | 191245 | 29 | True | ok | 25.634080 |
| V3 | 20261108 | 1 | 788 | 70 | 0 | 788 | 197 | 17 | 463 | 116 | True | 10521 | 13 | True | ok | 0.208317 |
| V2-w1 | 20261108 | 2 | 39735 | 9938 | 38947 | 788 | 197 | 17 | 463 | 116 | True | 191276 | 35 | True | ok | 25.976864 |
| V2-w3 | 20261108 | 2 | 39735 | 9938 | 38947 | 788 | 197 | 17 | 463 | 116 | True | 191276 | 23 | True | ok | 24.852098 |
| V3 | 20261108 | 2 | 788 | 70 | 0 | 788 | 197 | 17 | 463 | 116 | True | 10612 | 9 | True | ok | 0.206567 |
| V2-w1 | 20261108 | 3 | 39735 | 9937 | 38947 | 788 | 197 | 18 | 463 | 116 | True | 191369 | 37 | True | ok | 26.083736 |
| V2-w3 | 20261108 | 3 | 39735 | 9937 | 38947 | 788 | 197 | 18 | 463 | 116 | True | 191369 | 22 | True | ok | 24.789226 |
| V3 | 20261108 | 3 | 788 | 69 | 0 | 788 | 197 | 18 | 463 | 116 | True | 10577 | 12 | True | ok | 0.207614 |
| V2-w1 | 20261108 | 4 | 39735 | 9937 | 38947 | 788 | 197 | 18 | 463 | 116 | True | 191317 | 36 | True | ok | 26.170763 |
| V2-w3 | 20261108 | 4 | 39735 | 9937 | 38947 | 788 | 197 | 18 | 463 | 116 | True | 191317 | 26 | True | ok | 25.224599 |
| V3 | 20261108 | 4 | 788 | 69 | 0 | 788 | 197 | 18 | 463 | 116 | True | 10734 | 10 | True | ok | 0.207271 |
| V2-w3 | NA | NA | 39932 | 9955 | NA | NA | NA | NA | NA | NA | NA | 191622 | 32 | True | ok | 29.282387 |
| V1 | NA | NA | 38947 | 9868 | NA | NA | NA | NA | NA | NA | NA | 189551 | 55 | True | ok | 31.313270 |

Total run seconds: 889.551. Completed evaluation: True. Preflight attempts were not timed; this runtime excludes them.
Regression exclusions are separate from CV: both regression fits share the validation-clean public cohort; the candidate also excludes all validation-neighbor pool rows. V3 necessarily uses only that filtered pool cohort.
Limitations: one annotator, selective pool sampling and limited scam groups; grouping is a heuristic, not proof of independence. Public-training filtering changes the training population. Repeated CV reuses rows; bootstrap conditions on these fitted folds. Selection optimism and multiple comparisons make nominal intervals exploratory evidence, not a clean final-test result.
No clean new final-test result exists and the real test was not rerun. min_df=3 was used but does not anonymize a vocabulary. Vocabulary and coefficients derived from family SMS remain private; any future shipping requires a separate privacy review.
Checks: synthetic self-test and preflight exited 0 before fitting. --verify independently checks frozen fingerprints, manifest, OOF coverage and fold isolation, public-cohort identity, saved metric arithmetic, bootstrap reproduction and criteria; its exit status is reported separately. Broad pytest and historical workflows were not run.
Deviations: six unsuccessful preflight attempts preceded success (one PermissionError, one CSV Error reported as Exception, three KeyboardInterrupt interruptions, one AssertionError). Preflight startup first blocked an absent parent-directory creation (PermissionError), then the CSV default field limit (reported as Exception; reproduced with invented data as Error). Both stopped before fitting or plan/artifact writes. A third preflight was interrupted during slow exact public checks (KeyboardInterrupt). Only empty self-created directories were removed; no existing artifacts were overwritten. Exact prefix pruning and string interning were added and verified against exhaustive invented comparisons before retry. That attempt was also interrupted during public checks, before plan/artifact writes; exact bitset intersections were then verified on invented data and used for the next preflight. That attempt was interrupted before output writes; exact candidate-row bitmasks were then added and equivalence-tested before the final preflight. A subsequent preflight completed duplicate checks but failed before output writes because a callable NumPy dtype descriptor was incorrectly rejected by the safe-parameter serialization assertion; the already-validated dtype was then encoded as float64. System python3 was used for source-text edits and an invented CSV-limit probe; all experiment interfaces and computations used .venv. Initial synthetic protected-path denial tests resolved path metadata before rejecting access; the guard was corrected to reject lexical protected paths before resolution. No protected file contents or directory entries were read. An expanded invented-data report test caught an incorrect caption-counter assertion; separator lines are now counted once each. A process-status monitoring command was denied by the environment. No scientific-plan changes. Optional router measurement omitted for the resource-scope reason above. All source/model/data input fingerprints are checked against the preflight state.
Only this script, this report and ignored private experiment artifacts are added. Features, tokens, vocabulary and coefficients were never displayed. Real-test files, shipped models, configuration and the default head remain unchanged.
Nothing committed, nothing pushed.
