# Pre-registration: RoBERTa on the real phone pool, cut-off re-choice and fine-tuning (report-only)

Written and committed on 2026-12-16 **before `data/collected/phones/pool.csv` was opened** in this experiment. While writing it I read only code, protocols and bundle metadata (`reports/roberta_prep/POOL_GATE_PROTOCOL.md`, `src/score_pool_muril_relabel_v1.py`, `src/realguard.py`, `src/textprep.py`, `src/shield/messages/text_head.py`, `src/finetune.py` headers, the shipped bundle's `shield_meta.json`). I did not open `data/real/`, the pool, or any file derived from the pool (frozen folds included). The script, its tests and the report come in phase 2, after the owner's OK.

**Nothing from this experiment ships.** No threshold, bundle, config, router, test or app source file is changed. It is a measurement of how much of RoBERTa's weakness on real phones can be recovered, on a development pool that earlier analyses have already seen.

## 1. Question and the three arms

RoBERTa (shipped bundle `models/finetune/roberta_len128_b64_20261117T121457883495Z`) was trained on public data and had its Suspicious cut-off chosen on public validation. On real phones (`real_test_v1`, scored 16 Dec) it flagged 13% of normal messages and caught 39% of scams. Can (a) a cut-off chosen on real data, or (b) fine-tuning on real data, fix this?

| Arm | What it is |
|---|---|
| **A0** | The shipped RoBERTa, weights unchanged, shipped Suspicious cut-off (calibrated 0.4162737537764253). The baseline. |
| **A1** | A0's weights and scores, unchanged. Only the Suspicious cut-off is re-chosen, per fold, on the pool **training folds** (no training). |
| **A2** | The shipped RoBERTa fine-tuned per fold on the pool training folds mixed with an equal-sized random sample of public TRAIN rows. Cut-off chosen on an inner validation split of the training folds. |

**Score scale for every arm:** `sigmoid((logit_scam - logit_benign) / T)` with the shipped `T = 1.5221619148695178`. T is not refitted for A2 (that would need more data; every cut-off is chosen on the arm's own scores, so T only fixes the scale). All metrics come from this text-head score, not the router.

## 2. Data and guards (all asserted in code)

- Pool: `data/collected/phones/pool.csv`, expected 985 rows (87 scam, 898 genuine), 580 original groups, 579 merged groups. If the file has grown or changed since the freeze, the script stops and the owner is told. Pool labels are used as stored.
- Preprocessing: every text goes through `textprep.model_text(text, mask_pii=True, mask_version="v2")`, the mask_version the shipped bundle records (rule 11). Max 128 tokens, dynamic padding.
- **Public rows (A2 only):** drawn from `data/kaggle_upload/relabel_v1/messages.csv` (the corrected-label package RoBERTa trained on, SHA-256 `d013e93c...5f07`), rows with `split == "train"` only, cross-checked against `data/final/split_map.csv` (SHA-256 `8263df1c...e6c`, splits-v2). The code asserts that every sampled row's split is train in both files. Never val, test or adv_test; no augmented rows.
- `realguard.guard_inputs` is run on the pool frame and on every training frame, with `real_path` set to `real_test_v1.csv` only. The file is opened **only inside realguard's own code** (owner's decision, 16 Dec); nothing from it is printed, logged or written, and I do not open, list or hash it myself. The script also asserts (count only, no output) that realguard read a non-empty hash set, so a silent no-op cannot pass. If the `data/real/` sandbox or anything else stops the check from running, the script stops and I report it; no substitute check is used.
- **Second, independent check (owner's decision):** the SHA-256 of `pool.csv` must equal `6738b16b5c5220dc24ee36a085a61e40cd38b7fbf26fecdb87e59770c3425ff9` (the value Run A recorded). If it differs (the pool grew), the script stops before reading rows, and I tell the owner instead of continuing. This check runs first, before any row is parsed.
- No network, no Kaggle, no upload, no other machine (`HF_HUB_OFFLINE=1`). No row-level score, text or group id is written anywhere tracked by git.

## 3. Folds

- 5-fold `StratifiedGroupKFold(shuffle=True, random_state=20261106)` on the **merged groups** (char-5 shingle Jaccard >= 0.70 transitive merge of `group_id`, exactly Run A's `merge_groups`). This is the first seed of the frozen chain (`folds.json`, `assignments[0]`); folds are loaded from the frozen file, recomputed with the same code, and required to be equal. Never regenerated.
- Asserted: no merged group appears in both the training and held-out part of any fold, and both classes are in each part.
- A2 inner split: inside each fold's training part, `StratifiedGroupKFold(4, shuffle=True, random_state=20261106 + k)` (k = outer fold, 0 to 4); its first held-out quarter (about 25% of the training groups, about 15 to 20 scams) is the **inner validation** set. A2 does **not** train on it. The cut-off is chosen there, so it is never chosen on rows the model fitted. The inner split shares no merged group with the fitted part (asserted).
- Cut-offs are never chosen on the held-out fold (asserted by construction: the cut-off function receives only training-side arrays).

## 4. Cut-off rule (A1 and A2, fixed now)

The app's own Suspicious rule, re-run on real-phone data: the exact algorithm of `finetune.thresholds` (a grid of the 197 quantiles from 1% to 99%, de-duplicated; `likely` = the F1-maximising grid point; `uncapped` = the highest grid point with scam recall >= 0.95; **Suspicious = min(uncapped, likely)**; fallback to the lowest grid point if none reaches 0.95). Re-implemented in the new script and tested equal to `finetune.thresholds` on synthetic data (importing `finetune` is not needed).

- A1: applied to A0's scores on the training-part rows of the fold (about 790 rows, about 70 scams).
- A2: applied to the fold model's scores on the inner validation rows.
- A held-out row is flagged when `score >= its fold's cut-off`. A0 uses the one shipped cut-off for every row.
- The rule is not tuned or varied. If it gives a degenerate cut-off (for example very low), that is the result.

## 5. A2 recipe (fixed now; no search)

Start from the shipped weights (fp32). Training rows per fold: the pool training part minus the inner validation rows (about 590 rows), plus **the same number** of public TRAIN rows drawn uniformly at random without replacement (`numpy.random.default_rng(42 + k)`; no stratification). Loss: class-weighted cross-entropy with weights `n / (2 n_c)` on the rows actually trained on, as `finetune.py` does. AdamW, **lr 1e-5**, weight decay 0.01, **2 epochs**, batch 16, linear warmup 6% then linear decay, gradient clip 1.0, max length 128, **seed 42**, fp32 weights. The final-epoch weights are scored (no epoch selection, no early stopping). Training on MPS when available, otherwise CPU; held-out and inner-validation scoring on CPU in fp32, eval mode. MPS is not bit-for-bit deterministic, so a rerun could differ in the last digits; this is stated, not hidden.

A2 is one run: 5 fold fits. No second seed, no other learning rate or epoch count, no change of the public share, whatever the result.

## 6. Metrics (pooled out-of-fold, per arm)

All computed on the 985 held-out predictions assembled in original row order (never an average of per-fold rates). Definitions are Run A's (`POOL_GATE_PROTOCOL.md` section 2): empirical ROC, tied scores enter together, linear interpolation, undefined metrics are NA (never zero-filled).

1. **AUROC.**
2. **Recall and false-alarm rate at the arm's own cut-off** (A0: shipped; A1, A2: per-fold chosen cut-offs, flags pooled), with TP/FP/TN/FN.
3. **F1** at the own cut-off.
4. **Recall at a fixed 10% false-alarm rate (R@10)** and **at 5% (R@5):** read off the pooled out-of-fold ROC at FPR = 0.10 and 0.05 by linear interpolation (the inverse of Run A's FPR90 reading). These are ranking measures: they do not depend on any cut-off. For A2, the five fold models' scores are pooled on one scale; this assumes comparable score scales across folds and is a stated limit.
5. Descriptive only: the cut-off chosen in each fold, and the per-fold scam and genuine counts. No message text, sender, hash or group identifier appears anywhere in the report.

## 7. Intervals and decision rule

- **Paired whole-group bootstrap:** 2000 draws, RNG seed 20261110 (`numpy.random.default_rng`), each draw gives every merged group a multiplicity (Run A's `group_weights`); the same weights are applied to all arms; all metrics are recomputed on the weighted pooled out-of-fold predictions (cut-offs and models are not refitted inside a draw). Percentile 2.5 / 97.5. Intervals for each arm, and for **A1 minus A0** and **A2 minus A0** on every metric.
- **A2 "helps" only if the lower bound of the paired interval for R@10 (A2 minus A0) is above 0.** Anything else is reported as "not shown".
- **A1 and the literal rule:** A1 has the same weights and the same scores as A0, so its ranking measures (R@10, R@5, AUROC) are identical to A0's and the paired difference is exactly 0, interval [0, 0]. The report states this as "identical to A0 by construction"; it is not a finding.
- **A1 decision rule (owner's decision, 16 Dec, replaces my proposal):** A1 "helps" **only if both hold**: (i) the lower bound of the paired interval for **F1 at its own cut-off (A1 minus A0)** is above 0, and (ii) A1's **recall at its own cut-off is not below A0's recall** (point estimate, pooled out-of-fold). Otherwise "not shown". Recall and false-alarm rate of both arms are always shown beside it. The same F1 reading is reported for A2 as a secondary, not a decision metric.
- Two arms are tested against A0 with no multiplicity correction. The 2.5% lower-bound rule is demanding; this is noted, not corrected.

## 8. A0 harness check (a harness-error check only, not a result)

- Code test: on invented rows (no pool text), the new A0 path matches `RobertaScorer` scores to within 1e-4 (different batch padding and device allow small float differences; exact equality is not claimed).
- Sanity band on the pool: there is **no earlier RoBERTa pool number** (`POOL_GATE_PROTOCOL.md` is a draft that was never run; `pool_diagnosis_v1.md` covers MuRIL). The only reference is the owner's quote for `real_test_v1`: recall 0.39, false alarms 0.13 (the pool is the other half of the same grouped split). Registered band for A0 on the pool: recall within 0.39 +/- 0.15 and false-alarm rate within 0.13 +/- 0.06. **The owner accepted this band as a harness-error check only** (16 Dec): it is not evidence about RoBERTa, and a value inside the band does not validate the model. Outside the band, I stop and report; no arm is interpreted. Inside the band, the report states how close A0 came. With 87 scams a recall difference of about 0.10 is plain sampling noise, so the check catches harness errors, not small drift.

## 9. What this experiment cannot show

- Nothing about **new phones**. The pool is family-phone SMS from a few phones; template-group folds stop template leakage, not phone, sender or time similarity.
- **Not a clean test.** The pool is a development set that baseline V0-V5, the relabel experiments, the MuRIL Run A and the pool diagnosis have already used; the corrected-label policy may be pool-aware. Results are exploratory.
- 87 scams (about 17 per fold, about 15 in an A2 inner validation set): every interval will be wide, and an A2 cut-off from about 15 scams is noisy. A1 has more data for its cut-off than A2 (the whole training part against a quarter of it); this favours A1 on cut-off quality and is part of the design.
- Single annotator; labels are the owner's.
- Bootstrap intervals condition on the fitted models and cut-offs; they leave out training-seed variance (one seed) and the effect of re-drawing the public sample.
- English-only head (D32): the pool's 59 non-English rows (57 Kannada, 2 Hindi, per the protocol draft) are scored like the rest. Reported as a count only if they move the picture; not removed.
- Six public TRAIN rows that are near neighbours of pool rows were already in RoBERTa's training (known limitation of the shipped bundle). Not removed.
- **The fresh-batch gate is still required** before any cut-off or fine-tuned model could be considered for shipping. A "helps" here would justify collecting and testing, not shipping.

## 10. Procedure, runtime, storage

1. Owner approved this file on 2026-12-16 with three amendments (A1 rule, pool SHA-256 check and the realguard conditions, A0 band wording), committed before the pool was opened.
2. Phase 2 writes `src/pool_cv_roberta_v1.py` and `tests/test_pool_cv_roberta_v1.py` (synthetic fixture: folds share no group; public rows from train only; the A0 path reproduces `RobertaScorer` on invented rows; the report contains no message text), runs the tests, and **commits script and tests before the first pool access**.
3. The script logs the UTC time of its first pool access and checks that this pre-registration file equals the committed blob and its commit time is earlier. The report quotes both.
4. A0 and A1 scoring (985 rows, CPU fp32): about 2 to 4 minutes. A2: five fits of about 1,200 rows over 2 epochs (about 150 steps each) plus scoring; **about 30 to 60 minutes on MPS** (about 2 hours if it falls back to CPU). Bootstrap: a few minutes. One run per arm.
5. **Fold models are not written to disk** (kept in memory per fold, then freed), so there is nothing to store or delete. Private per-row scores are saved per fold under `data/collected/phones/experiments/pool_cv_roberta_v1/` (git-ignored, mode 0700/0400) so a crash resumes from the next unscored fold. A fold with a stored score is never refitted; a fold that crashed before producing a score is retried with the same code and seeds. No code or setting changes once any pool score exists.
6. Output: `reports/pool_cv_roberta_v1.md`, numbers only. `git status` at the end must show only the new script, test and report.
