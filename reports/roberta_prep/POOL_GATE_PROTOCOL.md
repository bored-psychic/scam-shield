# RoBERTa pool-gate protocol (pre-registration DRAFT, NOT RUN)

Status: **draft for the owner to review and sign before any pool access.** Nothing in this file has been executed. `data/collected/phones/pool.csv` was not opened, hashed, listed or scored while preparing it, and no pool-gate script was run (task hard rule 3). Everything below is derived by reading `src/score_pool_muril_relabel_v1.py` (Run A's evaluator), `docs/kaggle_relabel_v1.md` (its pre-registration) and `reports/muril_relabel_pool_eval_v1.md` (its report).

Every model number quoted here from this preparation is labelled **validation (development)**. No number is a test result.

## 1. What Run A showed (the bar this protocol inherits)

Run A (relabelled MuRIL, batch 16) against the shipped MuRIL v2 on the frozen development pool (985 rows, 87 fraud, 898 genuine, 580 original groups, 579 merged groups):

| | Run A (candidate) | shipped MuRIL v2 |
|---|---|---|
| FPR at 90% fraud recall (FPR90) | 0.560133630 | 0.523385301 |
| recall at the locked Suspicious cut-off | 57/87 = 0.655172414 | 83/87 = 0.954022989 |
| false-alarm rate at that cut-off | 0.195991091 (176/898) | 0.625835189 (562/898) |
| AUROC | 0.807720861 | 0.723958733 |

Paired FPR90 difference (candidate minus shipped): +0.036748330, 95% CI [-0.263050634, +0.348995631]. **FAIL** on two of three conditions. Run A had fewer false alarms but missed 30 fraud rows against 4: its validation-chosen Suspicious cut-off (0.00524) transferred badly from public data to phone SMS. RoBERTa's cut-off is chosen by the *same rule* on the *same corrected-label package*, so the same failure mode is possible. The gate exists to find that out without any tuning.

## 2. What stays identical (do not change any of it)

* Cohort: `data/collected/phones/pool.csv`, 985 rows (87 fraud / 898 genuine), 580 original groups, 579 after transitive normalised char-5 Jaccard >= 0.70 merging. Pool SHA-256 recorded by Run A: `6738b16b5c5220dc24ee36a085a61e40cd38b7fbf26fecdb87e59770c3425ff9` (checked by the script's preflight; **not** re-hashed in this preparation).
* Frozen chain reused as-is: `experiments/baseline_retrain_v1/{plan,cohorts,folds,run_started}.json`, `experiments/relabel_retrain_v1/{plan,cohorts,folds,run_started,execution_amendment,corrected_run_started}.json`. `cohorts.json` SHA-256 `fd98a3160fde47f4bc846be33d6b58b1703f614ca331312a857822bdc888bef2`, `folds.json` `eadb01e4571f0c05aeb7fe0f2da0d93fbd1b80e2be8659dfe4330329016f982e`. Folds are **not** regenerated; a mismatch means BLOCKED.
* Five-fold StratifiedGroupKFold assignments for seeds 20261106, 20261107, 20261108. The public-only model scores each pool row once; the three seeds re-organise the same predictions and are not three independent trials.
* 2,000 paired whole-merged-group bootstrap draws, RNG seed 20261110, percentile 2.5 / 97.5, per-seed metrics recomputed inside each draw and then averaged, candidate-minus-shipped differences.
* Metrics: FPR90 (empirical ROC, equal scores enter together, linear interpolation, first attaining point for an exact 0.90), recall, FPR, F1, AUROC, TP/FP/TN/FN, with undefined metrics NA (never zero-filled). Subgroups by keyword bucket, sender kind (including `dlt_header`), language and label priority, descriptive only.
* Comparator: the **shipped** MuRIL v2 bundle `models/finetune/muril_len128_20261021T135255Z`, temperature-calibrated probability `sigmoid(logit_diff / 1.5065782143289785)`, locked Suspicious cut-off `0.1031542739774774`. Its Run A metrics (table above) must be reproduced **exactly** by the new run (zero tolerance), which also checks the harness.
* Inference: CPU, float32 weights, eval + inference mode, deterministic algorithms, one intra-op and one inter-op thread, seed 42, batch 32, `max_length=128`, dynamic padding, `local_files_only=True`, `trust_remote_code=False`, `textprep.model_text(mask_pii=True, mask_version="v2")`, bundled public-suffix data only, no disk cache for private text.
* Boundary: audit-hook allow-list of inputs, protected-path rejection (`data/real`, `real_test_v1.csv`, `eval_real.py`, `intake_*`, `realguard.py`), symlink rejection, no network, no subprocess, exclusive-create outputs (directory 0700, files 0400), fixed-schema progress output only.
* No threshold, cohort, fold, seed, bootstrap or metric definition is changed after the first pool access. A FAIL does not authorise a threshold search, a second run or a different candidate on this cohort.

## 3. What must change (RoBERTa is not a drop-in for the MuRIL script)

`score_pool_muril_relabel_v1.py` is hard-wired to MuRIL. These are the edits a RoBERTa copy needs (line numbers refer to the Run A file as hashed `9e37434e6933bb12b26c1eba70df38a9a281792e90789320cac4460720c8a9e6`, which is unchanged today):

| Run A line(s) | What it says | RoBERTa version |
|---|---|---|
| 21 | `OUT = .../muril_relabel_pool_eval_v1` | `.../roberta_pool_eval_v1` |
| 26-29 | `BUNDLES['candidate']` = the Run A MuRIL bundle | the extracted RoBERTa bundle at its final candidate location (see section 6.1) |
| 30 | `THRESHOLDS['candidate'] = 0.005240996591746827` | **`0.3741382420063062`** |
| 31 | `LIKELY = 0.5543430083990194` | **`0.8723811852931983`** (reported only; the gate uses the Suspicious cut-off) |
| 39-45 | `SOURCES` hashed into the plan | replace the Run A script / test / report with the RoBERTa ones; add the pre-registration file |
| 530-532, 540 | one recipe dict (batch 16, lr 2e-5) checked against **both** bundles | split per head: candidate batch 64, lr 3e-5 (rest identical: epochs 3, max_len 128, seed 42, warmup 0.06, weight decay 0.01, clip 1.0, AdamW, linear warmup/decay, aug false, smoke false, limit null); shipped stays batch 16, lr 2e-5 |
| 537 | `model_name == 'google/muril-base-cased'` | per head: candidate `FacebookAI/roberta-base` |
| 541-544 | config checks: `BertForSequenceClassification`, `bert`, vocab 197285 | candidate: `RobertaForSequenceClassification`, `roberta`, hidden 768, 12 layers, 12 heads, vocab 50265, dtype float32, `max_position_embeddings` 514 |
| 547 | `git_commit == 3bd7004a...` and `git_dirty is False` | the bundle records `git_commit "unknown"`, `git_dirty null`. Replace by the **source pin** in section 5 (five trainer files equal to commit 3bd7004a) and the ZIP hash |
| 551 | candidate cut-offs equal the metadata | same check, with the two numbers above |
| 560-566 | candidate tokenizer must equal the shipped tokenizer | wrong for RoBERTa (different vocabulary by design). Replace by a pin: `tokenizer.json` SHA-256 `93f8057d63d5c9940810b86a78ea0560ee6c1222ad855f1eddb2b8ea4a28334f`, vocab 50265, special ids `<s>`=0 `<pad>`=1 `</s>`=2 `<unk>`=3 `<mask>`=50264 (byte-level BPE; verified from the file) |
| 604-614 | `protocol()` record | add `candidate_threshold_space = "raw softmax P(scam), float32, unrounded"` and the locked numbers |
| new | n/a | diagnostic, not a gate: count of pool rows whose decision differs between the raw cut-off 0.3741382420063062 and the app's calibrated cut-off (section 4, expected 0) |
| new | n/a | check that the re-scored shipped metrics equal Run A's `aggregates.json` (hash `463c000d9be661b3c77f3dc3a04bd32301aa737ba67b2185399bdc8581773355`, private) exactly |

Everything else (the boundary, `metric`, `thresholds`, `bootstrap`, `decision`, `folds`, `check_folds`, `aggregate`, `run`, `verify`) is reused unchanged. The test file `tests/test_score_pool_muril_relabel_v1.py` (56 focused tests, Run A) needs the same parameter changes; it also has one disclosed drift since the report (section 8).

The edit set is about 60-90 changed lines of a 760-line script, but every line is a pre-registration line and needs a review pass. A draft script was **not** written into `src/` here (task rule 8).

## 4. Locked values (to be written into `plan.json` before the first pool access)

| Quantity | Value | Source |
|---|---|---|
| candidate score | float32 softmax P(scam), unrounded, **uncalibrated** | same treatment as Run A's candidate |
| candidate operating threshold | `0.3741382420063062` (bundle `threshold_suspicious`) | reconstructed exactly from the float32 validation scores by `finetune.thresholds` (difference 0.0), validation (development) |
| candidate validation recall at that cut-off | 1,011/1,061 = 0.9529 | validation (development) |
| shipped score / threshold | `sigmoid(logit_diff / 1.5065782143289785)`, `0.1031542739774774` | shipped `shield_meta.json` calibration block |
| proposed app calibration (for the diagnostic only) | T = 1.5221619148695178, calibrated cut-offs 0.4162737537764253 / 0.779665041492746 | `40_calibration.json`; validation (development), in-sample |

Calibration is monotone, so FPR90 and AUROC are independent of it and the gate decision does not depend on temperature scaling. Only the operating-point numbers depend on the cut-off, which is why the raw bundle value is locked.

## 5. Inputs, with hashes (all verified in this preparation unless stated)

| Input | SHA-256 |
|---|---|
| candidate ZIP | `3dae9e4bdde048f183e98c534d7d7849b0a06f3a2d8f73c92ce388c575fa0ef6` |
| `model/model.safetensors` | `e3df7bfdc468b7cbed68df1ab5be650c5f7f3af389a497f28aad150fff02bb21` |
| `model/config.json` | `066aad7a8369b147b1a1e765ff5834e2adb21a6ec342bccb1b9dc54796a75ff3` |
| `model/tokenizer.json` | `93f8057d63d5c9940810b86a78ea0560ee6c1222ad855f1eddb2b8ea4a28334f` |
| `model/tokenizer_config.json` | `aa6a8a3f069d2d98c09444ee3f9671d64c29ce647473dccd78169b10c490d359` |
| `predictions_val.csv` | `4331963524eae2802c3d61c0afbe0870a70b25ad42f6b37280aaaeabc4d6d29c` |
| `shield_meta.json` | `9d60716d8b0a523e32635b8ab051cc327c16c54a7b7af08c00281414035963ed` |
| `train_log.txt` | `580c67e632274db9ffb8b353814fb27f2575af0533d998f08e9dab2bdb716591` |
| `val_metrics.csv` | `e46f7271d466afb115f4f0e7dfacc7cd5b3373e67c4254faf44c70ce9ba685b5` |
| package `messages.csv` | `d013e93cfc8058c36cf4e6617aa2e1a77b2dadd95c2b4e56b5275426711b5f07` |
| package `split_map.csv` | `8263df1c304de7154290f57f648387ddc396cab303630753aa40200619bd4e6c` |
| package `build_meta.json` | `5c10bc7d911c6fbef485ce98bf6d2eaf6c05a8e3254888bec98b9f128e0e88e5` |
| trainer source pin (equal to the repo files and to git `3bd7004a`, trailing newline aside) | `finetune.py` ef57651e..., `textprep.py` 5a487418..., `pii.py` e5898bda..., `url_features.py` be7ca726...; `realguard.py` is embedded in the notebook but is never read by the gate (forbidden path) |
| pool, frozen chain | as in section 2; verified by the script's own preflight, not here |

Source drift check (`80_runA_fingerprint_drift.json`): of the 34 non-private files Run A froze, 31 match today; `CLAUDE.md` and `docs/decisions/README.md` changed (documentation), and `tests/test_score_pool_muril_relabel_v1.py` changed in commit `3c5f5a0`. The five files the script cross-checks against the *prior* plans (`textprep.py`, `pii.py`, `neardup.py`, `baseline_retrain_experiment.py`, `relabel_retrain_experiment.py`) are unchanged, so source drift will not block a RoBERTa preflight.

## 6. Exact commands (to run only after the owner approves; **not run here**)

### 6.1 One-time placement (post-demo, owner action; `models/` is a protected path)

Extract the verified ZIP into a **new** git-ignored location, never over an existing bundle:

```sh
cd /Users/kiyo/scam-project
mkdir -p models/finetune/candidates
unzip -n /Users/kiyo/Downloads/roberta_len128_b64_20261117T121457883495Z.zip -d models/finetune/candidates/
shasum -a 256 models/finetune/candidates/roberta_len128_b64_20261117T121457883495Z/model/model.safetensors   # must equal e3df7bfd...fb02bb21
```

### 6.2 Gate (three commands, each must exit 0)

```sh
cd /Users/kiyo/scam-project
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 CUDA_VISIBLE_DEVICES='' PYTHONDONTWRITEBYTECODE=1 TOKENIZERS_PARALLELISM=false
mkdir -m 700 /private/tmp/roberta-pool-eval-$$           # must be a direct child of /private/tmp (the script refuses /tmp, a symlink)
export TLDEXTRACT_CACHE=/private/tmp/roberta-pool-eval-$$/tld
.venv/bin/python src/score_pool_roberta_v1.py --preflight   # freezes plan.json: every input hash, environment, protocol
.venv/bin/python src/score_pool_roberta_v1.py --run         # 985 predictions per head, 2,000 paired draws, writes aggregates.json
.venv/bin/python src/score_pool_roberta_v1.py --verify      # independent second inference; must be exactly equal, zero tolerance
```

Run order matters: `--preflight` before `--run` before `--verify`; none may be repeated (each refuses to overwrite). Focused tests first, on both heads, as Run A did: `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_score_pool_roberta_v1.py`, then the same with `SHIELD_TEXT_HEAD=baseline`.

### 6.3 Outputs

* Private, git-ignored, owner-only: `data/collected/phones/experiments/roberta_pool_eval_v1/{plan,preflight_success,run_started,predictions,aggregates,run_success,verify_started,verify_success}.json`. Row-level predictions never leave this Mac.
* Public aggregate report: `reports/roberta_pool_eval_v1.md`, built from the guarded aggregate projection only: counts, rates, intervals, hashes, exit codes. No message text, link, name or per-row score.

## 7. What PASS means

PASS requires **all three** (this is the script's `decision()`; `docs/kaggle_relabel_v1.md` states the second and third as "both", the first is implied by the second):

1. candidate overall FPR90 < shipped overall FPR90 (shipped must reproduce **0.523385301**),
2. the **upper** bound of the paired 95% interval of (candidate FPR90 - shipped FPR90) is **< 0**,
3. candidate pool fraud recall at the locked Suspicious cut-off 0.3741382420063062 is **>= 0.85**, averaged over the three seed metrics (every seed also reported).

* **FAIL**: any condition not met with all inputs verified.
* **BLOCKED**: any hash, count, fold, cohort or environment check fails, or a required metric is undefined. Not a statistical result.
* No subgroup (loan, `dlt_header`, language, bucket) can rescue an overall FAIL, and no overall PASS is overturned by a subgroup.
* A PASS means **only** that RoBERTa is not worse than the shipped head on this exploratory development pool under the pre-registered rule. It is **not** a clean test estimate, it does not authorise deployment, and it does not substitute for the one-time public-test evaluation or the final real-message evaluation (both unspent for this model).

## 8. Decisions the owner must make before the first run

| ID | Decision | Recommendation |
|---|---|---|
| D-r1 | **Gate object.** (A) RoBERTa scores all 985 rows (identical protocol). (B) The routed system the app would ship: RoBERTa for English rows, shipped MuRIL for the rest. | **(A) as the PASS rule.** Report (B) descriptively at operating points. The pool has 926 English, **57 Kannada** (6 fraud), 2 Hindi rows. RoBERTa is English-only, so under (A) it is *expected* to be unreliable on the 59 non-English rows (an invented Kannada sentence scored 0.566, above its Suspicious cut-off; this is one example, not a result). A FAIL under (A) that comes only from those rows would not be a rescue case under the rules, so decide now. (B) cannot reuse FPR90 without choosing how to put two heads' scores on one scale (integration proposal, option A), which would be a new pre-registration. |
| D-r2 | **Threshold space.** Raw saved cut-off versus the app's calibrated cut-off. | **Raw `0.3741382420063062`**, as Run A did; the calibrated cut-off is a reported diagnostic (expected 0 differing pool rows; the two differ by about 3e-5 in raw space). |
| D-r3 | **Comparator.** Shipped MuRIL v2 (original labels, calibrated) as in Run A. | Keep. It is the object the demo ships; the relabelled Run A MuRIL is not the comparator. |
| D-r4 | **Forking paths.** The pool has already been used by baseline V0-V5, the relabel experiments and Run A. The pool diagnosis report (`reports/pool_diagnosis_v1.md`, 5 Nov) predates the relabel package (7 Nov); I did not establish whether pool observations motivated the "fraud-only" relabel policy, so treat the corrected labels as possibly pool-aware. | State in the report that the pool is a **development** set that several analyses have seen. If a new phone batch is collected before the decision, keep it **unseen** as a separate confirmation set; do not fold it into this cohort. |

## 9. Reported either way

Overall FPR90, recall, FPR, F1, AUROC, TP/FP/TN/FN, denominators, valid draws, per-seed metrics, paired differences, PASS / FAIL / BLOCKED; subgroup tables (keyword bucket, sender kind including `dlt_header`, language, label priority) with loan and registered-sender results discussed but not selected on; the raw-versus-calibrated decision-equality count; the English-only and non-English operating-point breakdown (descriptive); coverage (985 of 985, zero missing); environment comparison (local torch 2.14.1 / transformers 5.19.0 / tokenizers 0.23.2 against the Colab training run's 5.20.2 / 0.23.3); every command with its exit code.

## 10. Limitations fixed in advance

* Exploratory, selectively sampled, single-annotator, previously analysed development pool; not a clean estimate (Run A's list applies verbatim).
* Six public training rows that are near neighbours of pool rows remain in the package that trained RoBERTa (the same limitation as Run A's candidate). They are not removed and not re-counted here.
* Bootstrap intervals condition on the fitted models and the frozen folds; they omit training-seed variance (RoBERTa has one seed, 42).
* The candidate was trained on Colab with fp16 autocast; the gate scores on CPU float32 with different library versions. A local re-score of the validation split agreed with Colab on every decision at 0.5, the saved Suspicious cut-off and the saved Likely cut-off (maximum probability difference 0.00629), validation (development).
* Hindi and Kannada results are experimental and not native-speaker validated.
* `real_test_v1.csv`: **not checked** and never read. No claim about it is made.

## 11. Disclosed drift in Run A's own test

`tests/test_score_pool_muril_relabel_v1.py` differs from the version Run A froze. Commit `3c5f5a0` (11 Nov) changed `test_import_does_not_import_old_entrypoints` to run its module-set assertion in a fresh subprocess instead of inside the shared pytest process. The asserted set (`eval_real`, `realguard`, `finetune`, `baseline_retrain_experiment`, `relabel_retrain_experiment`) is unchanged and the check is now isolated from other tests' imports. I read this as neutral-to-stricter, not a weakening. The evaluator script itself is byte-identical to what Run A hashed.

## 12. Before-run checklist

1. Owner decides D-r1 to D-r4 and signs this file (date, hash).
2. `src/score_pool_roberta_v1.py` and `tests/test_score_pool_roberta_v1.py` written from the table in section 3, reviewed by a second session (Opus, high), focused tests green on both heads.
3. Candidate extracted to its candidate path, hashes equal to `freeze_manifest.json`.
4. No other process holds the pool; `git status` recorded; this protocol's SHA-256 written into `plan.json`.
5. Then, and only then, section 6.2.
