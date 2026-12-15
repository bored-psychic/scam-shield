# RoBERTa vs MuRIL on the internal public TEST split (D31 item 1)

**Verdict: PASS** (rule in `reports/roberta_test_prereg.md`, committed as `d10c7f4` before scoring).

Rows: 4995 English TEST rows of splits-v2, 1187 scam / 3808 genuine (corrected labels, which decide). Text head alone, `score(model_text(text))`, device mps. Suspicious cut-offs: RoBERTa 0.4163, MuRIL 0.1032.

## Verdict metrics (corrected labels)

| head | F1 | precision | recall | false-alarm rate | AUROC | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|---|
| RoBERTa | 0.9283 | 0.9404 | 0.9166 | 1.81% | 0.9857 | 1088 | 69 | 99 | 3739 |
| MuRIL | 0.8822 | 0.8661 | 0.8989 | 4.33% | 0.9760 | 1067 | 165 | 120 | 3643 |

## Checks

| check | RoBERTa | required | result |
|---|---|---|---|
| (a) RoBERTa F1 >= MuRIL F1 | 0.9283 | >= 0.8822 | holds |
| (b) RoBERTa false-alarm rate <= MuRIL + 1.0 pp | 1.81% | <= 5.33% | holds |
| (c) RoBERTa recall >= MuRIL - 2.0 pp | 91.66% | >= 87.89% | holds |

## Report-only (none of this is part of the verdict)

### Original labels (`data/final/messages.csv`, 1266 scam)

| head | F1 | precision | recall | false-alarm rate | AUROC | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|---|
| RoBERTa | 0.9063 | 0.9490 | 0.8673 | 1.58% | 0.9673 | 1098 | 59 | 168 | 3670 |
| MuRIL | 0.9151 | 0.9278 | 0.9028 | 2.39% | 0.9872 | 1143 | 89 | 123 | 3640 |

Of the 79 rows that the corrected package moved from scam to genuine, RoBERTa flags 10 and MuRIL flags 76.

### Per source (corrected labels; F1 is n/a where a source has no scam row)

| source | rows | scam | F1 RoBERTa | F1 MuRIL | recall RoBERTa | recall MuRIL | false alarms RoBERTa | false alarms MuRIL |
|---|---|---|---|---|---|---|---|---|
| fake_job_postings | 1848 | 98 | 0.3625 | 0.2667 | 0.2959 | 0.2041 | 1.89% | 1.83% |
| phishing_email | 1680 | 677 | 0.9784 | 0.9581 | 0.9719 | 0.9468 | 1.00% | 1.99% |
| uci_sms_spam | 524 | 25 | 0.8727 | 0.7143 | 0.9600 | 1.0000 | 1.20% | 4.01% |
| india_fraud_final | 310 | 153 | 1.0000 | 0.9613 | 1.0000 | 0.9739 | 0.00% | 5.10% |
| synth_india | 206 | 120 | 0.9412 | 0.9195 | 1.0000 | 1.0000 | 17.44% | 24.42% |
| scam_ham_india | 205 | 10 | 0.6000 | 0.2381 | 0.6000 | 1.0000 | 2.05% | 32.82% |
| scam_dialogue | 172 | 72 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.00% | 0.00% |
| ealvaradob_phishing | 49 | 31 | 0.8772 | 0.9667 | 0.8065 | 0.9355 | 5.56% | 0.00% |
| web_scams | 1 | 1 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | n/a | n/a |

### Per channel (corrected labels)

| channel_group | rows | scam | F1 RoBERTa | F1 MuRIL | recall RoBERTa | recall MuRIL | false alarms RoBERTa | false alarms MuRIL |
|---|---|---|---|---|---|---|---|---|
| other | 2292 | 349 | 0.8341 | 0.8190 | 0.7851 | 0.7650 | 1.75% | 1.85% |
| email | 1744 | 697 | 0.9791 | 0.9572 | 0.9727 | 0.9469 | 0.96% | 2.10% |
| sms | 959 | 141 | 0.9007 | 0.7216 | 0.9645 | 0.9929 | 3.06% | 13.08% |

### Non-synthetic rows only (corrected labels; 4349 rows, 863 scam)

| head | F1 | precision | recall | false-alarm rate | AUROC | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|---|
| RoBERTa | 0.9090 | 0.9340 | 0.8853 | 1.55% | 0.9828 | 764 | 54 | 99 | 3432 |
| MuRIL | 0.8540 | 0.8439 | 0.8644 | 3.96% | 0.9717 | 746 | 138 | 117 | 3348 |

"Non-synthetic" is the `is_synthetic` flag. These are public datasets, not messages collected from real people for this project.

App rounding: comparing at 3 decimals, as the router does, would change the flag on 0 RoBERTa rows and 0 MuRIL rows.

## Caveats

- **The verdict depends on the label choice.** On the original labels (report-only above), checks (a) and (c) would not hold: F1 0.9063 vs 0.9151,
  and recall 86.73% against a floor of 88.28%. The corrected labels were chosen, with the reason written down, before any score existed.
  (Sentence added by hand after the run; every number is the script's.)
- **Leave-one-source-out is not done** (D31 item 2, the `india_fraud_final` fold). Both heads were trained on other rows of these same sources, so these numbers do not show how either behaves on an unseen source.
- **The fresh real-message gate is not done** (D31 item 3). Public-test results say little about false alarms on real phone SMS.
- The corrected labels are kinder to RoBERTa: it was trained and calibrated on them, the shipped MuRIL on the original ones.
- This is the text head alone, not the app's final verdict (rules, link model and guards are not applied).
- No threshold, calibration, rule or model was changed after seeing these numbers.
