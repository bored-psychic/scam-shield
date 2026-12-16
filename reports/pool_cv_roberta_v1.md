# Pool CV: RoBERTa cut-off re-choice and fine-tuning (report-only)

Pre-registration: `reports/pool_cv_roberta_v1_prereg.md` (commit `e41bc20`, committed 2026-12-16T06:43:21+05:30). Nothing here ships; the fresh-batch gate is still required. Numbers only: no message text, sender, single-message hash or group identifier appears below.

## Provenance

- script and tests committed at: 2d747af
- first pool access (UTC, logged before pool.csv was opened): 2026-12-16T01:17:38+00:00
- pre-registration commit time (earlier than the first pool access): 2026-12-16T06:43:21+05:30
- assertions passed: pool SHA-256 equals the frozen value; folds equal the frozen seed-20261106 assignment; no merged group shared by a training and a held-out part (outer and inner); public rows from TRAIN only (checked in the package and in split_map.csv); realguard found no pool or public row equal to a real_test_v1 row
- device (training) / scoring: mps / cpu fp32
- libraries: torch 2.14.1, transformers 5.19.0, tokenizers 0.23.2, numpy 2.5.3, scikit-learn 1.9.1
- wall time of the last invocation (s): 2663

Pool: 985 rows, 87 scam, 579 merged groups; 5 folds (seed 20261106); bootstrap 2000 paired whole-group draws, seed 20261110, percentile 2.5/97.5. Score = sigmoid(logit difference / 1.5221619148695178); text head only, not the router.

## A0 harness check

A0 at the shipped cut-off 0.4163: recall 0.471, false-alarm rate 0.106. Registered band (harness-error check only): recall 0.39 +/- 0.15 (0.081 away), false alarms 0.13 +/- 0.06 (0.024 away): inside. The reference is the owner's quoted `real_test_v1` result, not an earlier pool measurement.

## Results by arm (pooled out-of-fold; 95% interval in brackets)

| Metric | A0 shipped | A1 cut-off re-chosen | A2 fine-tuned |
|---|---|---|---|
| AUROC | 0.813 [0.739, 0.879] | 0.813 [0.739, 0.879] | 0.872 [0.795, 0.937] |
| Recall at 10% false alarms | 0.471 [0.313, 0.635] | 0.471 [0.313, 0.635] | 0.655 [0.495, 0.827] |
| Recall at 5% false alarms | 0.356 [0.192, 0.512] | 0.356 [0.192, 0.512] | 0.586 [0.398, 0.739] |
| Recall at own cut-off | 0.471 [0.322, 0.628] | 0.954 [0.874, 1.000] | 0.874 [0.757, 0.983] |
| False-alarm rate at own cut-off | 0.106 [0.079, 0.134] | 0.731 [0.689, 0.771] | 0.483 [0.435, 0.530] |
| F1 at own cut-off | 0.368 [0.253, 0.478] | 0.201 [0.152, 0.255] | 0.255 [0.191, 0.318] |
| TP / FP / TN / FN | 41 / 95 / 803 / 46 | 83 / 656 / 242 / 4 | 76 / 434 / 464 / 11 |

A1 has A0's weights and scores, so its AUROC and its recall at 10% and 5% false alarms are **identical to A0 by construction**.

## Paired differences (arm minus A0)

| Metric | A1 minus A0 | A2 minus A0 |
|---|---|---|
| AUROC | 0.000 [0.000, 0.000] (n=2000) | 0.059 [0.010, 0.111] (n=2000) |
| Recall at 10% false alarms | 0.000 [0.000, 0.000] (n=2000) | 0.184 [0.024, 0.369] (n=2000) |
| Recall at 5% false alarms | 0.000 [0.000, 0.000] (n=2000) | 0.230 [0.054, 0.400] (n=2000) |
| Recall at own cut-off | 0.483 [0.329, 0.636] (n=2000) | 0.402 [0.256, 0.552] (n=2000) |
| False-alarm rate at own cut-off | 0.625 [0.578, 0.667] (n=2000) | 0.378 [0.330, 0.423] (n=2000) |
| F1 at own cut-off | -0.167 [-0.268, -0.064] (n=2000) | -0.113 [-0.211, -0.012] (n=2000) |

## Decision (rules fixed in the pre-registration)

- **A2: helps.** Rule: lower bound of paired recall@10%FA (A2-A0) > 0. Lower bound 0.024.
- **A1: not shown.** Rule: lower bound of paired F1 (A1-A0) > 0 AND A1 recall >= A0 recall. F1 lower bound -0.268 (positive: False); recall 0.954 against A0 0.471 (not below: True).
- A1 on the literal recall-at-10% rule: identical to A0 by construction.
- Secondary, not a decision metric: A2 F1 difference -0.113 [-0.211, -0.012].

## Folds (counts and chosen cut-offs only)

| Fold | Held-out rows (scam) | Train rows (scam) | A1 cut-off | A2 cut-off | A2 fit rows + public rows | A2 inner-val rows (scam) |
|---|---|---|---|---|---|---|
| 0 | 197 (17) | 788 (70) | 0.0051 | 0.0142 | 591 + 591 | 197 (17) |
| 1 | 197 (17) | 788 (70) | 0.0058 | 0.0065 | 591 + 591 | 197 (17) |
| 2 | 197 (17) | 788 (70) | 0.0050 | 0.0146 | 591 + 591 | 197 (17) |
| 3 | 197 (18) | 788 (69) | 0.0050 | 0.0145 | 591 + 591 | 197 (17) |
| 4 | 197 (18) | 788 (69) | 0.0050 | 0.0079 | 591 + 591 | 197 (18) |

A2 recipe: shipped weights, lr 1e-05, 2 epochs, batch 16, seed 42, fp32, final-epoch weights. Summed fold time (fit + scoring): 2610 s.

## Limits (from the pre-registration)

Development pool that earlier analyses have seen; 87 scams; one annotator; one seed; no new phones; A2's pooled scores come from five different fold models on one assumed scale; intervals condition on fitted models and cut-offs. A "helps" here would justify collecting a fresh batch, not shipping.

## Run notes

- One run per arm, no rerun, no setting changed after the first score. Script and tests were committed (`2d747af`) before the pool was opened; the run used that exact code.
- The last log line `{"stage": "blocked", "error": "SystemExit"}` is cosmetic: the script's outer handler caught the normal exit after the report and `run_complete.json` were written. No result is affected; the code was left as run.
- Fold 4 took 1,724 s against 175 to 273 s for folds 0 to 3. The recipe and seeds are identical across folds; the cause was not investigated (the run is not repeated).
- The two fitted cut-off rules are the pre-registered app rule, not tuned. In every fold the "recall >= 0.95" cut-off was lower than the F1-maximising one, so `min(...)` selected it. That is why A1 and A2 flag many genuine messages (73% and 48%) while catching 95% and 87% of scams.
- A0 at the shipped cut-off gave recall 0.471 and false alarms 0.106 on the pool, against the quoted `real_test_v1` values 0.39 and 0.13: inside the harness band, 0.081 and 0.024 away.

## Reading

- **A2 (fine-tuning) helps, under the fixed rule.** At a fixed 10% false-alarm rate it finds 0.655 of scams against 0.471 for the shipped model (paired difference +0.184, interval +0.024 to +0.369). AUROC rises from 0.813 to 0.872 (+0.059, +0.010 to +0.111). The lower bound is barely above zero, with 87 scams, so the size of the gain is uncertain.
- **A1 (cut-off only) is not shown.** The rule needed F1 to improve. F1 fell from 0.368 to 0.201, because the app's cut-off rule trades a recall of 0.954 for a 0.731 false-alarm rate. A1 cannot change the ranking, so its recall at 10% false alarms is identical to A0's by construction.
- **At their own cut-offs, neither arm is better on F1.** A2's own cut-off also lands at a high false-alarm rate (0.483), so at the cut-offs the rule chose, both arms trade false alarms for recall. A2's gain is in the ranking (the 10% and 5% points), not in the operating points the rule picked.
