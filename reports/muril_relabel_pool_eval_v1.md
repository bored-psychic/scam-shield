# MuRIL relabel development-pool evaluation v1

**FAIL — completed comparison, independently reproduced.** 2026-11-07.

PASS requires all three conditions: Run A has lower overall FPR at 90% fraud recall than shipped MuRIL v2; the upper bound of the paired candidate-minus-shipped 95% FPR90 interval is strictly below zero; and Run A pool fraud recall at its exact locked validation-selected Suspicious threshold is at least 0.85. No subgroup can rescue the overall gate.

Run A FPR90 is **0.560133630**, versus **0.523385301** for shipped MuRIL. The paired difference is **+0.036748330**, with 95% CI **[-0.263050634, +0.348995631]**. Run A operating recall is **57/87 = 0.655172414**, below 0.85. All three gate conditions fail. This is a statistical FAIL, not a missing-input BLOCKED result.

The candidate has fewer false alarms at its own operating threshold, but misses 30 fraud rows versus four for the shipped model. Its higher AUROC does not establish improvement at the pre-registered 90% recall target. No threshold was adjusted.

## Models, score spaces and locked protocol

- Candidate: `models/finetune/muril_len128_20261106T224613Z/`; full-precision float32 softmax P(fraud), uncalibrated. Suspicious **0.005240996591746827**; Likely **0.5543430083990194**.
- Shipped comparator: `models/finetune/muril_len128_20261021T135255Z/`, identified by CLAUDE.md and D27. Temperature **1.5065782143289785**; calibrated Suspicious **0.1031542739774774**; calibrated Likely **0.43649304384109705**, verified directly from its calibration metadata.
- Shipped probability uses the float32 fraud-minus-genuine logit difference, converted to Python float and passed through a stable float64 sigmoid after division by T. This is the stable logit form of the pre-registered calibration and matches the shipped scorer semantics. No raw shipped threshold, router score, risk meter, rounding, fallback head or fitted calibration was used.
- CPU only, float32 weights, eval mode and inference mode; deterministic algorithms; one intra-op and one inter-op thread; seed 42; batch 32; local tokenizer/weights with `local_files_only=True`, `trust_remote_code=False`.
- Identical unchanged `model_text(mask_pii=True, mask_version="v2")`, max length 128, truncation, dynamic padding. Bundled suffix data only; no private-text disk cache.
- Five frozen StratifiedGroupKFold assignments per seed 20261106, 20261107 and 20261108. The same public-only predictions are reused across seeds. These are not three independently trained models.
- 2,000 paired whole-merged-group bootstrap draws, RNG seed 20261110. Every sampled group retains all rows and multiplicities. Both heads and every seed share each draw. Each seed metric is recomputed before averaging inside the draw, then candidate-minus-shipped differences are calculated.
- Empirical ROC enters equal scores together; FPR90 uses linear interpolation and the first attaining point for exact 0.90 TPR. An interpolated FPR90 need not correspond to a deterministic threshold. Percentile intervals use 2.5/97.5 percentiles.
- Undefined metrics follow denominator-based NA rules; ROC metrics are NA with either class absent. No missing score is dropped or zero-filled.
- All comparisons and reproducibility checks use unrounded numbers. Tables display nine decimal places only.

## Preflight and validation threshold verification

Preflight exited 0 after checking the exact candidate commit `3bd7004a1fe2d8f2efbbf0f8e7b673c9b525619f`, `git_dirty=false`, max_len 128, three epochs, best_epoch 3, selected by validation F1 at 0.5, augmentation false, smoke false, limit null and held-out scoring false. Candidate held-out prediction artifacts were absent. The recipe additionally matched batch 16, learning rate 2e-5, training seed 42, warmup 0.06, AdamW, weight decay 0.01, clipping 1.0 and linear warmup/decay.

Both local configs declare the expected 12-layer BERT/MuRIL classifier, hidden size 768, 12 attention heads and vocabulary 197,285. The complete tokenizer vocabularies, special-token maps, serialized backend tokenizer, padding and truncation sides matched. A supplementary static check after inference verified the exact expected 201 safetensors keys, every tensor shape and float32 dtype in each bundle; no tensors were missing or extra. This supplementary check was not part of the earlier preflight.

Run A messages/build_meta hashes match both its metadata and the prepared-package report. Build metadata says mask_version v2, 49,931 rows and zero pool rows. Saved validation predictions have unique identities, complete validation-only coverage, matching upload labels, finite scores in [0,1], **5,267 rows: 1,061 fraud and 4,206 genuine**.

Threshold reconstruction uses exactly the trainer grid `unique(quantile(scores, linspace(0.01, 0.99, 197)))`, ascending; first maximum F1; highest grid point with fraud recall >= 0.95; lowest-grid fallback if none; then the Suspicious cap at Likely. Saved float32 CSV values are restored to float32 before applying the rule, preserving the trainer array/scalar comparison semantics.

The pre-fixed tolerance was two float32 ULPs at each metadata threshold: Suspicious 9.313225746154785e-10, Likely 1.1920928955078125e-07. **Both reconstructed thresholds equal the metadata exactly: difference 0.0 for each.** No fallback and no cap were needed. Maximum decimal-export-to-restored-float32 difference was 2.9796600298226394e-08; it was not used to tune a pool tolerance.

Validation recall at the exact locked Suspicious threshold is **1,017/1,061 = 0.958529689**. The saved rounded val_metrics summary agrees. No CPU-refitted validation threshold was substituted.

## Frozen cohort and coverage

The verified cohort contains **985 rows: 87 fraud, 898 genuine; 580 original groups and 579 merged groups**. Pool file SHA-256 anchors row identity, order and labels. Original-group mapping, merged identities, near-duplicate pair list and every stored fold assignment matched the prior artifacts. Exact normalized character-5 Jaccard >= 0.70 transitive merging preserved the prior union order, short nonempty exact-string behavior and non-connecting empty strings. Recalculation verified equality and never replaced stored assignments.

The chain verified baseline plan fingerprints for cohorts/folds; relabel plan fingerprints for baseline plan/cohorts/folds/start; equality of baseline and relabel cohorts/folds; baseline source identity against its run-start record; relabel execution amendment against the immutable plan, old source hash and corrected source hash; and the corrected start marker. Shared pool/preprocessing/grouping fingerprints agreed across both plans and current inputs. Historical rounded model scores were not loaded.

Coverage: **985/985 predictions for each head, zero missing**, on both passes. Private predictions store alignment by the frozen row order, labels, original/merged group assignments, folds and score arrays; no raw text was copied into outputs.

## Overall estimates and 95% intervals

| Head | Metric | Estimate | 95% low | 95% high | Valid draws |
| --- | --- | --- | --- | --- | --- |
| candidate | AUROC | 0.807720861 | 0.736499066 | 0.871151788 | 2000 |
| candidate | F1 | 0.356250000 | 0.266211604 | 0.445221839 | 2000 |
| candidate | FPR | 0.195991091 | 0.159481622 | 0.233065665 | 2000 |
| candidate | FPR90 | 0.560133630 | 0.272928035 | 0.861679196 | 2000 |
| candidate | recall | 0.655172414 | 0.523255814 | 0.781526072 | 2000 |
| shipped | AUROC | 0.723958733 | 0.656964753 | 0.789034269 | 2000 |
| shipped | F1 | 0.226775956 | 0.171193047 | 0.287194879 | 2000 |
| shipped | FPR | 0.625835189 | 0.579545455 | 0.671430162 | 2000 |
| shipped | FPR90 | 0.523385301 | 0.443813685 | 0.619427500 | 2000 |
| shipped | recall | 0.954022989 | 0.905654003 | 0.989898990 | 2000 |

## Paired candidate minus shipped differences

| Metric | Difference | 95% low | 95% high | Valid draws |
| --- | --- | --- | --- | --- |
| AUROC | 0.083762128 | 0.008806332 | 0.156400886 | 2000 |
| F1 | 0.129474044 | 0.061982769 | 0.196534876 | 2000 |
| FPR | -0.429844098 | -0.482369734 | -0.379961511 | 2000 |
| FPR90 | 0.036748330 | -0.263050634 | 0.348995631 | 2000 |
| recall | -0.298850575 | -0.434817299 | -0.172794834 | 2000 |

## Each seed and operating confusion counts

| Head | Seed | TP | FP | TN | FN | FPR90 | recall | FPR | F1 | AUROC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| candidate | 20261106 | 57.000000000 | 176.000000000 | 722.000000000 | 30.000000000 | 0.560133630 | 0.655172414 | 0.195991091 | 0.356250000 | 0.807720861 |
| candidate | 20261107 | 57.000000000 | 176.000000000 | 722.000000000 | 30.000000000 | 0.560133630 | 0.655172414 | 0.195991091 | 0.356250000 | 0.807720861 |
| candidate | 20261108 | 57.000000000 | 176.000000000 | 722.000000000 | 30.000000000 | 0.560133630 | 0.655172414 | 0.195991091 | 0.356250000 | 0.807720861 |
| shipped | 20261106 | 83.000000000 | 562.000000000 | 336.000000000 | 4.000000000 | 0.523385301 | 0.954022989 | 0.625835189 | 0.226775956 | 0.723958733 |
| shipped | 20261107 | 83.000000000 | 562.000000000 | 336.000000000 | 4.000000000 | 0.523385301 | 0.954022989 | 0.625835189 | 0.226775956 | 0.723958733 |
| shipped | 20261108 | 83.000000000 | 562.000000000 | 336.000000000 | 4.000000000 | 0.523385301 | 0.954022989 | 0.625835189 | 0.226775956 | 0.723958733 |

## Suspicious-threshold diagnostic — Run A

| Cohort | Threshold | All flagged | All rows | Flagged % | Genuine flagged | Genuine rows | Genuine flagged % |
| --- | --- | --- | --- | --- | --- | --- | --- |
| validation | 0.0052 | 1133 | 5267 | 21.511296753 | 116 | 4206 | 2.757964812 |
| validation | 0.005240996591746827 | 1133 | 5267 | 21.511296753 | 116 | 4206 | 2.757964812 |
| pool | 0.0052 | 234 | 985 | 23.756345178 | 177 | 898 | 19.710467706 |
| pool | 0.005240996591746827 | 233 | 985 | 23.654822335 | 176 | 898 | 19.599109131 |

Literal **0.0052 is a diagnostic only**, not the gate operating threshold. The exact threshold flags 1,133/5,267 validation rows (21.51%) and 233/985 pool rows (23.65%); therefore the low numerical value does not mean almost everything is flagged. The literal rounded value adds one genuine pool false alarm: 177 rather than 176. Validation counts are identical at the two values.

## Subgroup summaries at each locked operating threshold

| Column | Value | Rows | Fraud | Genuine | Groups | Head | TP | FP | TN | FN | FPR90 | recall | FPR | F1 | AUROC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| kw_bucket | delivery | 20 | 0 | 20 | 13 | candidate | 0.000000000 | 9.000000000 | 11.000000000 | 0.000000000 | NA | NA | 0.450000000 | 0.000000000 | NA |
| kw_bucket | delivery | 20 | 0 | 20 | 13 | shipped | 0.000000000 | 9.000000000 | 11.000000000 | 0.000000000 | NA | NA | 0.450000000 | 0.000000000 | NA |
| kw_bucket | investment | 2 | 1 | 1 | 2 | candidate | 1.000000000 | 1.000000000 | 0.000000000 | 0.000000000 | 1.000000000 | 1.000000000 | 1.000000000 | 0.666666667 | 0.000000000 |
| kw_bucket | investment | 2 | 1 | 1 | 2 | shipped | 1.000000000 | 1.000000000 | 0.000000000 | 0.000000000 | 1.000000000 | 1.000000000 | 1.000000000 | 0.666666667 | 0.000000000 |
| kw_bucket | kyc-bank | 238 | 18 | 220 | 120 | candidate | 8.000000000 | 22.000000000 | 198.000000000 | 10.000000000 | 0.386363636 | 0.444444444 | 0.100000000 | 0.333333333 | 0.841161616 |
| kw_bucket | kyc-bank | 238 | 18 | 220 | 120 | shipped | 17.000000000 | 89.000000000 | 131.000000000 | 1.000000000 | 0.354545455 | 0.944444444 | 0.404545455 | 0.274193548 | 0.780303030 |
| kw_bucket | loan | 217 | 30 | 187 | 110 | candidate | 21.000000000 | 84.000000000 | 103.000000000 | 9.000000000 | 0.764705882 | 0.700000000 | 0.449197861 | 0.311111111 | 0.687165775 |
| kw_bucket | loan | 217 | 30 | 187 | 110 | shipped | 30.000000000 | 174.000000000 | 13.000000000 | 0.000000000 | 0.732620321 | 1.000000000 | 0.930481283 | 0.256410256 | 0.581283422 |
| kw_bucket | other | 504 | 36 | 468 | 331 | candidate | 25.000000000 | 58.000000000 | 410.000000000 | 11.000000000 | 0.613247863 | 0.694444444 | 0.123931624 | 0.420168067 | 0.844491928 |
| kw_bucket | other | 504 | 36 | 468 | 331 | shipped | 33.000000000 | 287.000000000 | 181.000000000 | 3.000000000 | 0.559829060 | 0.916666667 | 0.613247863 | 0.185393258 | 0.752196106 |
| kw_bucket | task | 4 | 2 | 2 | 3 | candidate | 2.000000000 | 2.000000000 | 0.000000000 | 0.000000000 | 0.500000000 | 1.000000000 | 1.000000000 | 0.666666667 | 0.750000000 |
| kw_bucket | task | 4 | 2 | 2 | 3 | shipped | 2.000000000 | 2.000000000 | 0.000000000 | 0.000000000 | 1.000000000 | 1.000000000 | 1.000000000 | 0.666666667 | 0.500000000 |
| sender_kind | dlt_header | 703 | 27 | 676 | 363 | candidate | 16.000000000 | 115.000000000 | 561.000000000 | 11.000000000 | 0.912721893 | 0.592592593 | 0.170118343 | 0.202531646 | 0.739809336 |
| sender_kind | dlt_header | 703 | 27 | 676 | 363 | shipped | 27.000000000 | 461.000000000 | 215.000000000 | 0.000000000 | 0.547337278 | 1.000000000 | 0.681952663 | 0.104854369 | 0.708799036 |
| sender_kind | mobile_number | 268 | 54 | 214 | 218 | candidate | 37.000000000 | 61.000000000 | 153.000000000 | 17.000000000 | 0.355140187 | 0.685185185 | 0.285046729 | 0.486842105 | 0.803392177 |
| sender_kind | mobile_number | 268 | 54 | 214 | 218 | shipped | 52.000000000 | 96.000000000 | 118.000000000 | 2.000000000 | 0.350467290 | 0.962962963 | 0.448598131 | 0.514851485 | 0.833939079 |
| sender_kind | other | 2 | 0 | 2 | 1 | candidate | 0.000000000 | 0.000000000 | 2.000000000 | 0.000000000 | NA | NA | 0.000000000 | NA | NA |
| sender_kind | other | 2 | 0 | 2 | 1 | shipped | 0.000000000 | 2.000000000 | 0.000000000 | 0.000000000 | NA | NA | 1.000000000 | 0.000000000 | NA |
| sender_kind | short_code | 12 | 6 | 6 | 8 | candidate | 4.000000000 | 0.000000000 | 6.000000000 | 2.000000000 | 0.166666667 | 0.666666667 | 0.000000000 | 0.800000000 | 0.944444444 |
| sender_kind | short_code | 12 | 6 | 6 | 8 | shipped | 4.000000000 | 3.000000000 | 3.000000000 | 2.000000000 | 0.666666667 | 0.666666667 | 0.500000000 | 0.615384615 | 0.666666667 |
| language | en | 926 | 81 | 845 | 557 | candidate | 53.000000000 | 173.000000000 | 672.000000000 | 28.000000000 | 0.572781065 | 0.654320988 | 0.204733728 | 0.345276873 | 0.804207758 |
| language | en | 926 | 81 | 845 | 557 | shipped | 79.000000000 | 543.000000000 | 302.000000000 | 2.000000000 | 0.514792899 | 0.975308642 | 0.642603550 | 0.224751067 | 0.732208342 |
| language | hi | 2 | 0 | 2 | 1 | candidate | 0.000000000 | 0.000000000 | 2.000000000 | 0.000000000 | NA | NA | 0.000000000 | NA | NA |
| language | hi | 2 | 0 | 2 | 1 | shipped | 0.000000000 | 0.000000000 | 2.000000000 | 0.000000000 | NA | NA | 0.000000000 | NA | NA |
| language | kn | 57 | 6 | 51 | 21 | candidate | 4.000000000 | 3.000000000 | 48.000000000 | 2.000000000 | 0.215686275 | 0.666666667 | 0.058823529 | 0.615384615 | 0.901960784 |
| language | kn | 57 | 6 | 51 | 21 | shipped | 4.000000000 | 19.000000000 | 32.000000000 | 2.000000000 | 0.627450980 | 0.666666667 | 0.372549020 | 0.275862069 | 0.712418301 |
| label_priority | 1 | 435 | 26 | 409 | 161 | candidate | 14.000000000 | 42.000000000 | 367.000000000 | 12.000000000 | 0.914425428 | 0.538461538 | 0.102689487 | 0.341463415 | 0.739608802 |
| label_priority | 1 | 435 | 26 | 409 | 161 | shipped | 24.000000000 | 251.000000000 | 158.000000000 | 2.000000000 | 0.559902200 | 0.923076923 | 0.613691932 | 0.159468439 | 0.642467557 |
| label_priority | 2 | 281 | 57 | 224 | 216 | candidate | 40.000000000 | 70.000000000 | 154.000000000 | 17.000000000 | 0.375000000 | 0.701754386 | 0.312500000 | 0.479041916 | 0.802709900 |
| label_priority | 2 | 281 | 57 | 224 | 216 | shipped | 55.000000000 | 106.000000000 | 118.000000000 | 2.000000000 | 0.361607143 | 0.964912281 | 0.473214286 | 0.504587156 | 0.833098371 |
| label_priority | 3 | 269 | 4 | 265 | 202 | candidate | 3.000000000 | 64.000000000 | 201.000000000 | 1.000000000 | 0.267924528 | 0.750000000 | 0.241509434 | 0.084507042 | 0.881132075 |
| label_priority | 3 | 269 | 4 | 265 | 202 | shipped | 4.000000000 | 205.000000000 | 60.000000000 | 0.000000000 | 0.558490566 | 1.000000000 | 0.773584906 | 0.037558685 | 0.679245283 |

Subgroup entries are descriptive point estimates, not new gates; no subgroup confidence claim is made. An NA recall has zero fraud denominator; an NA FPR has zero genuine denominator; an NA F1 has zero 2TP+FP+FN; an NA ROC metric has a missing class. Empty subgroup categories have no rows and are omitted. The table provides denominators for every reported subgroup.

**Loan:** 217 rows (30 fraud, 187 genuine), 110 groups. Candidate false alarms fall from 174 to 84, but fraud recall falls from 30/30 to 21/30. FPR90 worsens from 0.732620321 to 0.764705882. This does not rescue the gate.

**dlt_header:** 703 rows (27 fraud, 676 genuine), 363 groups. Candidate false alarms fall from 461 to 115, while fraud recall falls from 27/27 to 16/27. FPR90 worsens from 0.547337278 to 0.912721893. Registered-sender improvements at the operating threshold must be read alongside these missed frauds.

## Reproducibility and privacy boundary

`--verify` reloaded both models, independently rescored every one of the 985 rows on CPU and repeated all 2,000 bootstrap draws. It exited 0. Both prediction arrays, alignment/labels/groups/folds, every numerical aggregate and subgroup count, per-seed metrics, all confidence intervals and valid-draw counts, diagnostics and the decision were **exactly equal**. Comparison tolerance was zero; no rounding concealed differences. Runtime/timestamp fields were not included in numerical equality.

Permitted input/source/bundle manifests were rechecked before and after run and verify and once more during report generation. All matched the immutable preflight plan. Existing bundles, data, experiments, source and configuration were not changed.

The evaluator rejects protected path components lexically before metadata resolution, rejects symlinks on every explicit input path, allowlists exact data/model inputs and denies network/socket/listener and subprocess audit events. Python/native stdout and stderr plus warnings are suppressed before data-dependent work; only fixed-schema aggregate progress and safe exception class names reach tools. Private artifacts are owner-only (directory 0700, immutable JSON files 0400), created exclusively and never overwritten.

Dependency startup alone can write temporary library files inside the fresh authorized cache, while all private/model access is denied. Once libraries initialize, cache writes are disabled before any private input is accessed. The suffix cache is disabled and bundled suffix data is used. No private records, texts or predictions were written to /private/tmp. No old experiment entrypoint, eval_real, intake module or realguard was imported or run. No links were requested, no listener opened, no subprocess run during private processing, and no training/download/installation occurred.

These Python audit boundaries supplement the execution sandbox; they are **not an OS security guarantee**, and trusted native libraries are part of the boundary. Synthetic checks establish rejection behavior without probing the actual protected files.

**real_test_v1.csv hash: NOT CHECKED, because reading the file is forbidden.** No hash, stat, listing or other access to data/real was performed. Access-prevention evidence does not prove the bytes remained unchanged. No private final-test text-overlap check was performed. No clean final-test result or deployment approval is claimed.

## Environment comparison

| Component | Local CPU evaluation | Run A Kaggle | Shipped Kaggle |
| --- | --- | --- | --- |
| torch | 2.14.1 | 2.11.0+cu128 | 2.11.0+cu128 |
| transformers | 5.19.0 | 5.16.1 | 5.16.1 |
| tokenizers | 0.23.2 | 0.23.1 | 0.23.1 |
| numpy | 2.5.3 | 2.1.3 | 2.1.3 |
| scikit-learn | 1.9.1 | 1.6.1 | 1.6.1 |
| pandas | 3.0.6 | 2.3.3 | 2.3.3 |
| tldextract | 5.4.0 | 5.4.0 | 5.4.0 |
| safetensors | 0.8.0 | NA | NA |

Local Python: `3.13.3 (v3.13.3:6280bb54784, Apr  8 2025, 10:47:54) [Clang 15.0.0 (clang-1500.3.9.4)]`; architecture `arm64`. Candidate Kaggle Python: `3.13.15`; shipped Kaggle Python: `3.13.15`. Missing historical package versions in the table mean not recorded, not a verified match.

Kaggle used Tesla T4 fp16 autocast with GradScaler and float32 weights. This comparison uses CPU float32 inference under different installed library versions. Both heads share this evaluation environment; exact local rerun equality does not establish numerical equivalence to Kaggle. Training recipe and metadata checks do not establish a causal label-only improvement.

## Frozen file fingerprints (whole-file SHA-256)

| Path | SHA-256 |
| --- | --- |
| AGENTS.md | cc4e56f0c6a8b64be99ee86e8fa4af737a48f92dec8fe75af4d4c949161d023e |
| CLAUDE.md | 3602ea41e02f31256d081d13e7b793e3a32441e248d2b3e2ca3e51a35863f088 |
| data/collected/phones/experiments/baseline_retrain_v1/cohorts.json | fd98a3160fde47f4bc846be33d6b58b1703f614ca331312a857822bdc888bef2 |
| data/collected/phones/experiments/baseline_retrain_v1/folds.json | eadb01e4571f0c05aeb7fe0f2da0d93fbd1b80e2be8659dfe4330329016f982e |
| data/collected/phones/experiments/baseline_retrain_v1/plan.json | 4921c38d5d0752cc595cbc7682a7841f0af0b4826fafe5f95aeffd52359ecd85 |
| data/collected/phones/experiments/baseline_retrain_v1/run_started.json | 25bf5b85aa1c4b602b0d653511d5f6e1c2f8e36c49aac468772f685d616d769c |
| data/collected/phones/experiments/relabel_retrain_v1/cohorts.json | fd98a3160fde47f4bc846be33d6b58b1703f614ca331312a857822bdc888bef2 |
| data/collected/phones/experiments/relabel_retrain_v1/corrected_run_started.json | 6344deee041e7a8b402e6a1d3b9aad89c526f856f3ec3b047ded968eef91666a |
| data/collected/phones/experiments/relabel_retrain_v1/execution_amendment.json | efc8446f77798d0c2e8cbcd98a0aa8628816f74b89684c859548cfcca6ad91ef |
| data/collected/phones/experiments/relabel_retrain_v1/folds.json | eadb01e4571f0c05aeb7fe0f2da0d93fbd1b80e2be8659dfe4330329016f982e |
| data/collected/phones/experiments/relabel_retrain_v1/plan.json | 7460bd4b361a2c59b456e528d77caa5edf5c8ae532afd3d1dc298cdb35846887 |
| data/collected/phones/experiments/relabel_retrain_v1/run_started.json | c16139d763cb71618b909470c158897d6e785ace123f9bdad089865e4a37cf87 |
| data/collected/phones/pool.csv | 6738b16b5c5220dc24ee36a085a61e40cd38b7fbf26fecdb87e59770c3425ff9 |
| data/kaggle_upload/relabel_v1/build_meta.json | 5c10bc7d911c6fbef485ce98bf6d2eaf6c05a8e3254888bec98b9f128e0e88e5 |
| data/kaggle_upload/relabel_v1/messages.csv | d013e93cfc8058c36cf4e6617aa2e1a77b2dadd95c2b4e56b5275426711b5f07 |
| docs/decisions/README.md | f885f11a7108dc4974ab6d18cee94fdbc078a690af759963c08ad310c7e8530e |
| docs/kaggle_relabel_v1.md | 18654363d7a607c8f827c88a7ceec77a68eda068b77b724cec330376557ca09e |
| models/finetune/muril_len128_20261021T135255Z/model/config.json | 019a2d74d39fdcd74365020254b39060f2c67a08b5e12219f4cc651ef0b3ab4c |
| models/finetune/muril_len128_20261021T135255Z/model/model.safetensors | fc3bdaf17cbb11483daa33745d1a01b766aed1c7a5ddc3f81b54f321201c8cf9 |
| models/finetune/muril_len128_20261021T135255Z/model/tokenizer.json | b3c621e032c1a7a96d93873dcd5aafb6e353710b1fe036855bbba938048498cd |
| models/finetune/muril_len128_20261021T135255Z/model/tokenizer_config.json | b76c620d0bbc6bc3ef9a15244aab0a04a535fbbad1e52c4ea9b4618aff79a314 |
| models/finetune/muril_len128_20261021T135255Z/predictions_val.csv | 0bf9b3155d88627b0df683e5a3bc1c401c7a75f3cafbc75a04a293dcb9a6e51b |
| models/finetune/muril_len128_20261021T135255Z/shield_meta.json | b3fc51aeabda9d76c03894d4c866a2215b503de0c97e1073a1b3e4c15d02586a |
| models/finetune/muril_len128_20261021T135255Z/train_log.txt | 9c49f94f5ea214067e046ebdf55b5b3647f2dbc6e08ad974fa8c2664848ef9e4 |
| models/finetune/muril_len128_20261021T135255Z/val_metrics.csv | 4e93d2b990abcacedac72e6b3ea0774a2a5014b780f3a61bce16bd6c60b943cf |
| models/finetune/muril_len128_20261106T224613Z/model/config.json | 019a2d74d39fdcd74365020254b39060f2c67a08b5e12219f4cc651ef0b3ab4c |
| models/finetune/muril_len128_20261106T224613Z/model/model.safetensors | b569737eef445b27c48a6e821400526c76b068fa0f8459c5ded457cba5e5d67f |
| models/finetune/muril_len128_20261106T224613Z/model/tokenizer.json | b3c621e032c1a7a96d93873dcd5aafb6e353710b1fe036855bbba938048498cd |
| models/finetune/muril_len128_20261106T224613Z/model/tokenizer_config.json | b76c620d0bbc6bc3ef9a15244aab0a04a535fbbad1e52c4ea9b4618aff79a314 |
| models/finetune/muril_len128_20261106T224613Z/predictions_val.csv | fac3e4df68b1385aa8c8952deca2dbdbb4fe08293a42db6109b15041f90a8762 |
| models/finetune/muril_len128_20261106T224613Z/shield_meta.json | 48690956f7a9df88a30617eaf7344a40a0690147468164680b721a5fdacd51f1 |
| models/finetune/muril_len128_20261106T224613Z/train_log.txt | 067261479fd093c0ad88973762763377a772383efc1e0f430a3539714baa6c94 |
| models/finetune/muril_len128_20261106T224613Z/val_metrics.csv | 3123fbea598b32b9d4069d7dc7bb6ed0c0d7ab9ff1731ad8bf91ecd085729281 |
| reports/kaggle_relabel_prep_v1.md | a55b1248548e26c3effa00b9eb6ad5322a925577a4a4ebab71fbbb4845b644bb |
| reports/relabel_retrain_v1.md | 028f77be85a0b1b341290a8160f53831a3c00b8c59eb338cb8838d69e0b66ee7 |
| src/baseline_retrain_experiment.py | a5c28040c0fb803af2fd0bbbf0d72f4336bce058874f61bda31a0c39e4878e37 |
| src/finetune.py | ef57651e7f495cbc7d69c28eff81de752aa4535858ba61cdf91b465455cd4e5c |
| src/neardup.py | 1c37c88a66e4ba33ab3eff52274fa77c1c280ed63cd63dfa056c97dc8d77c770 |
| src/pii.py | e5898bdada2fef88bea78ad1db83012a03fb78dacecee36566e87455cf6aff57 |
| src/relabel_retrain_experiment.py | 6fd1be1cdef34f8d7603e6f0a4aba2786a01d6db34eb13a0b2245a9500291bfa |
| src/score_pool_muril_relabel_v1.py | 9e37434e6933bb12b26c1eba70df38a9a281792e90789320cac4460720c8a9e6 |
| src/shield/messages/text_head.py | 8d2f793c9e5b9c8393398ce2623dfdb0fcfb81cfc39d67c0ebb545136a523492 |
| src/textprep.py | 5a487418178faef89a02e2d84fbeeab23a40027e0e40fc0cad5700584ce76e9d |
| src/url_features.py | be7ca72632d0c274b3170529eb19ad5f072ced2c6cb80d76ee0d5e23de64ab60 |
| tests/test_score_pool_muril_relabel_v1.py | ba7e6f0f8b79a2a1cb86412464ae4489ac3774f4dce44aa84f36a06c07b2ddd0 |

## Private output fingerprints

| Artifact | SHA-256 |
| --- | --- |
| plan.json | 9842b9f3ba97fa365fd90bd83f36a260ca60f4bb585697238d8d6d0dc872abb2 |
| aggregates.json | 463c000d9be661b3c77f3dc3a04bd32301aa737ba67b2185399bdc8581773355 |
| predictions.json | c6fde831e1ac7897e7aa2e7402596cbc74b37ae232dce217944385d7fd3e597c |

Fingerprints are whole-file/source/model identities only; no per-message or per-group fingerprint is published. All row-level records remain in the ignored private experiment directory on this Mac.

## Commands and actual exit codes

| Command/check | Exit | Observed result |
| --- | --- | --- |
| Initial scoped git status (excluding data and models) | 0 | Pre-existing changes recorded; no traversal of data/real |
| Focused pytest, first default run | 0 | 56 passed in 2.29s |
| Focused pytest, first SHIELD_TEXT_HEAD=baseline run | 0 | 56 passed in 1.57s |
| --preflight attempt 1 | 1 | libraries: FileNotFoundError; no private inputs or output directory |
| --preflight attempt 2 (import-stage localization) | 1 | libraries: FileNotFoundError; no private inputs or output directory |
| --preflight attempt 3 (explicit cache selection) | 1 | libraries: PermissionError; no private inputs or output directory |
| --preflight attempt 4 (denial localization) | 1 | libraries: PermissionError, denied startup cache directory creation |
| --preflight attempt 5 | 0 | Full model/validation/cohort preflight; immutable plan and success marker |
| Focused pytest, final locked implementation | 0 | 56 passed in 1.87s |
| Focused pytest, final locked implementation with SHIELD_TEXT_HEAD=baseline | 0 | 56 passed in 1.64s |
| --run | 0 | 985 complete scores per head; 2,000 paired bootstrap draws; statistical FAIL |
| --verify | 0 | Independent second inference; exact numerical equality |
| Guarded aggregate projection | 0 | Only approved aggregate fields emitted |
| git check-ignore -q data/collected/phones/experiments/muril_relabel_pool_eval_v1/plan.json | 0 | Ignored |
| git ls-files -- data/collected/phones/experiments/muril_relabel_pool_eval_v1/ | 0 | Empty: no task-private artifact tracked |
| Supplementary guarded safetensors architecture check | 0 | Both bundles: exact 201 keys, shapes and float32 dtype |
| Scoped existing binary diff comparison | 0 | Byte-identical to initial pre-existing diff |
| Pre-report scoped status comparison | 0 | All pre-existing entries intact; source/test are the only new additions |

Focused command form: `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_score_pool_muril_relabel_v1.py`, then the same command with `SHIELD_TEXT_HEAD=baseline`. Synthetic fixtures used separate fresh `--basetemp` directories under the authorized temporary root (first invocation on the command line; later via PYTEST_ADDOPTS). No full suite or bare pytest was run. No failing test was weakened or removed; all four focused runs exited 0.

All commands used /Users/kiyo/scam-project, sequentially, without subagents or parallel work. Offline environment: HF_HUB_OFFLINE=1, TRANSFORMERS_OFFLINE=1, HF_HUB_DISABLE_TELEMETRY=1, CUDA_VISIBLE_DEVICES="", PYTHONDONTWRITEBYTECODE=1, TOKENIZERS_PARALLELISM=false, TLDEXTRACT_CACHE under `/private/tmp/muril-pool-eval-sN6gMGAF/`. No installation or credits were used.

Execution deviations: the requested Sonnet model could not be selected from this Codex session. Four startup failures preceded successful preflight; dependency temporary-directory needs were handled only during an input-inaccessible startup phase. The final focused tests were rerun after that implementation correction. The safetensors-key/shape/dtype check was supplementary after inference; preflight had checked architecture configs, local files, bundle hashes and tokenizer compatibility. No frozen plan, threshold, cohort, fold or existing output was overwritten or amended. No scientific-protocol change was made.

## Files and limitations

New repository files: `src/score_pool_muril_relabel_v1.py`, `tests/test_score_pool_muril_relabel_v1.py`, and this report. Private outputs exist only under `data/collected/phones/experiments/muril_relabel_pool_eval_v1/`: plan.json, preflight_success.json, run_started.json, predictions.json, aggregates.json, run_success.json, verify_started.json and verify_success.json. The source/test/report are the only intended non-ignored additions relative to the initial state. Existing tracked diffs were verified unchanged before exclusive report creation; final scoped status is checked again on delivery.

- This is an exploratory, previously analyzed development pool, obtained after the final-test evaluation, not a clean final-test estimate. Selective sampling and single-annotator labels limit generalization.
- Bootstrap intervals condition on the fitted models and frozen groups/folds. They omit training/refitting uncertainty; grouping error and small fraud denominators make subgroup findings unstable. No multiplicity-adjusted subgroup claim is made.
- Six pool-neighbor public training rows are retained in the MuRIL package but were excluded from the baseline experiment (38,947 of 38,953 retained there). This pre-registered difference remains an overlap limitation; no public rows were removed here.
- The public relabel audit lacks an independent historical text-hash anchor. Preserved split maps and loader/path checks do not prove zero existing private/probe overlap.
- Hindi and Kannada text/translation results are experimental. They are not native-speaker-validated guarantees.
- The failure does not authorize more threshold searching, model replacement, deployment or a repeat final-test evaluation.

**Nothing committed, nothing pushed.**
