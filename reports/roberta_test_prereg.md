# Pre-registration: RoBERTa vs MuRIL on the internal public TEST split (D31 item 1)

Written and committed on 2026-12-10, **before either head scored any TEST row in this run**. The code that scores and computes the verdict
is `reports/roberta_test_run.py`, committed in the same commit. The TEST split is scored once.

## Rule (owner's wording)

- Rows: every TEST row with language == english. Label = the label column.
- "Flagged" = the head's calibrated score >= its Suspicious cut-off (the level the app shows as Suspicious or higher).
- PASS only if ALL three hold:
  - (a) RoBERTa F1 (flagged vs label) >= MuRIL F1 on the same rows;
  - (b) RoBERTa false-alarm rate on genuine rows <= MuRIL's + 1.0 percentage point;
  - (c) RoBERTa recall on scam rows >= MuRIL's - 2.0 percentage points.
- Otherwise FAIL. Report-only, not part of the verdict: AUROC, per-source F1, per-channel (sms / email / other) F1, and the
  leave-one-source-out caveat (not done).
- If FAIL, RoBERTa is not made the default today.

## Which labels decide (owner's decision, 2026-12-10, before scoring)

**The corrected labels decide:** the label column of `data/kaggle_upload/relabel_v1/messages.csv` (4,995 English TEST rows, **1,187 scam**).

Reason: the project counts spam as not fraud, and the validation comparison (RoBERTa 0.9582 vs MuRIL 0.9378) used these same corrected
labels. The corrected package moved 79 English TEST rows from scam to genuine (none the other way); text, source and channel are identical.

The **original labels** (`data/final/messages.csv`, 1,266 scam) are also reported, **report-only, not part of the verdict**.

Known asymmetry, stated in advance: the shipped MuRIL was trained and calibrated on the original labels, RoBERTa on the corrected ones.
The corrected labels are therefore the choice kinder to RoBERTa. (The 0.9378 validation MuRIL was a MuRIL retrained on the corrected
labels, not the shipped one compared here.)

## Fixed details

| item | value |
|---|---|
| split_map.csv SHA-256 (splits-v2) | `8263df1c304de7154290f57f648387ddc396cab303630753aa40200619bd4e6c` |
| verdict labels file SHA-256 | `d013e93cfc8058c36cf4e6617aa2e1a77b2dadd95c2b4e56b5275426711b5f07` |
| original labels file SHA-256 | `1390562409576bd3bb369bce27d9d6709b856c2809f89f0c3f40d112a1588700` |
| RoBERTa bundle | `models/finetune/roberta_len128_b64_20261117T121457883495Z`, weights `e3df7bfdc468b7cbed68df1ab5be650c5f7f3af389a497f28aad150fff02bb21` |
| RoBERTa calibration | T 1.5222, Suspicious cut-off 0.4163, Likely cut-off 0.7797 |
| MuRIL bundle | `models/finetune/muril_len128_20261021T135255Z`, weights `fc3bdaf17cbb11483daa33745d1a01b766aed1c7a5ddc3f81b54f321201c8cf9` |
| MuRIL calibration | T 1.5066, Suspicious cut-off 0.1032, Likely cut-off 0.4365 |
| input | `head.score(textprep.model_text(text))`; stored text is already PII-masked, so no second masking |
| loading | `RobertaScorer` / `MurilScorer` from `shield.messages.text_head`, device `auto` (mps on this Mac) |

- The score and cut-off are compared **unrounded**. The router rounds both to 3 decimals; the number of rows where that would change a flag
  is reported for each head (report-only).
- This tests the **text head alone**, not the router (no rules, link model, language guard or minimum-word gate).
- Precision, recall and F1 treat "scam" as the positive class. False-alarm rate = flagged genuine rows / genuine rows.
- Channel groups: `sms` = channel "sms", `email` = channel "email", `other` = every other channel value.
- Additional report-only tables: non-synthetic rows only (CLAUDE.md rule 4), and how many of the 79 relabelled rows each head flags.
- MuRIL has been scored on this split before (`reports/eval_muril_v2.md`). The RoBERTa bundle has no recorded test score.
- No threshold, calibration, rule or model change follows from any test number. A rerun is allowed only after a crash before any metric is
  printed, and is then logged in `reports/roberta_test_ledger.md`.
- `data/real/` is not part of this test and is not read (the script denies it).
- Not done by this run: the `india_fraud_final` leave-one-source-out fold (D31 item 2) and the pre-registered real-message gate on a fresh
  consented batch (D31 item 3).
