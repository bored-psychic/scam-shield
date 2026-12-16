# Real-message evaluation v1 (once-only)

*2026-12-16 00:13 UTC, commit 6586058, file SHA-256 `bcf4b14f62fadbb697388c02aa892e2fc8a4e432829036a3e6ec1958ba1f38ab`, 988 rows (98 scam, 890 genuine; 7 overlap=True). Live link checks: off (offline link analysis). Numbers only; no message text.*

Flagged = router level Suspicious or Likely scam. AUROC = the text head's score. 95% intervals in brackets (Wilson for recall and false alarms, bootstrap for F1 and AUROC). This set was never used to train, tune or calibrate anything; do not use these numbers to choose a threshold, rule or model.

Rows per label_priority bucket (scam / genuine): 1: 28 / 389; 2: 62 / 239; 3: 8 / 262. **Bucket 2 is scam-enriched by design** (groups with a mobile_number sender were labelled on purpose, so its scam share is not the inbox base rate, and its precision-like numbers are not comparable with the other buckets).

## MuRIL

Not judged by the router (no level): 80.

| group | rows | n scam / genuine | F1 | recall | false alarms | AUROC |
|---|---:|---|---|---|---|---|
| all rows, overall | 988 | 98 / 890 | 0.210 (0.17-0.25) | 0.806 (0.72-0.87) | 0.648 (0.62-0.68) | 0.642 (0.59-0.70) |
| all rows, lang=en | 929 | 88 / 841 | 0.212 (0.17-0.25) | 0.898 (0.82-0.95) | 0.686 (0.65-0.72) | 0.693 (0.65-0.74) |
| all rows, lang=hi | 3 | 0 / 3 | n/a | n/a | 0.000 (0.00-0.56) | n/a |
| all rows, lang=kn | 56 | 10 / 46 | 0.000 (0.00-0.00) | 0.000 (0.00-0.28) | 0.000 (0.00-0.08) | 0.500 (0.50-0.50) |
| all rows, label_priority=1 | 417 | 28 / 389 | 0.084 (0.05-0.13) | 0.464 (0.30-0.64) | 0.692 (0.64-0.74) | 0.418 (0.29-0.54) |
| all rows, label_priority=2 | 301 | 62 / 239 | 0.492 (0.41-0.57) | 0.935 (0.85-0.97) | 0.485 (0.42-0.55) | 0.794 (0.74-0.85) |
| all rows, label_priority=3 | 270 | 8 / 262 | 0.077 (0.03-0.13) | 1.000 (0.68-1.00) | 0.733 (0.68-0.78) | 0.744 (0.66-0.82) |
| without overlap rows, overall | 981 | 98 / 883 | 0.212 (0.17-0.25) | 0.806 (0.72-0.87) | 0.646 (0.61-0.68) | 0.643 (0.59-0.69) |
| without overlap rows, lang=en | 922 | 88 / 834 | 0.214 (0.17-0.26) | 0.898 (0.82-0.95) | 0.683 (0.65-0.71) | 0.694 (0.65-0.74) |
| without overlap rows, lang=hi | 3 | 0 / 3 | n/a | n/a | 0.000 (0.00-0.56) | n/a |
| without overlap rows, lang=kn | 56 | 10 / 46 | 0.000 (0.00-0.00) | 0.000 (0.00-0.28) | 0.000 (0.00-0.08) | 0.500 (0.50-0.50) |
| without overlap rows, label_priority=1 | 411 | 28 / 383 | 0.086 (0.04-0.13) | 0.464 (0.30-0.64) | 0.687 (0.64-0.73) | 0.419 (0.29-0.54) |
| without overlap rows, label_priority=2 | 301 | 62 / 239 | 0.492 (0.41-0.57) | 0.935 (0.85-0.97) | 0.485 (0.42-0.55) | 0.794 (0.74-0.85) |
| without overlap rows, label_priority=3 | 269 | 8 / 261 | 0.077 (0.03-0.13) | 1.000 (0.68-1.00) | 0.732 (0.67-0.78) | 0.746 (0.65-0.81) |

## RoBERTa

Not judged by the router (no level): 80.

| group | rows | n scam / genuine | F1 | recall | false alarms | AUROC |
|---|---:|---|---|---|---|---|
| all rows, overall | 988 | 98 / 890 | 0.300 (0.22-0.38) | 0.388 (0.30-0.49) | 0.131 (0.11-0.16) | 0.685 (0.62-0.75) |
| all rows, lang=en | 929 | 88 / 841 | 0.313 (0.24-0.38) | 0.432 (0.33-0.54) | 0.139 (0.12-0.16) | 0.744 (0.69-0.80) |
| all rows, lang=hi | 3 | 0 / 3 | n/a | n/a | 0.000 (0.00-0.56) | n/a |
| all rows, lang=kn | 56 | 10 / 46 | 0.000 (0.00-0.00) | 0.000 (0.00-0.28) | 0.000 (0.00-0.08) | 0.500 (0.50-0.50) |
| all rows, label_priority=1 | 417 | 28 / 389 | 0.094 (0.00-0.20) | 0.107 (0.04-0.27) | 0.085 (0.06-0.12) | 0.413 (0.28-0.55) |
| all rows, label_priority=2 | 301 | 62 / 239 | 0.413 (0.30-0.51) | 0.516 (0.39-0.64) | 0.255 (0.20-0.31) | 0.753 (0.68-0.81) |
| all rows, label_priority=3 | 270 | 8 / 262 | 0.176 (0.00-0.34) | 0.375 (0.14-0.69) | 0.088 (0.06-0.13) | 0.646 (0.48-0.82) |
| without overlap rows, overall | 981 | 98 / 883 | 0.300 (0.23-0.37) | 0.388 (0.30-0.49) | 0.133 (0.11-0.16) | 0.684 (0.62-0.75) |
| without overlap rows, lang=en | 922 | 88 / 834 | 0.313 (0.24-0.39) | 0.432 (0.33-0.54) | 0.140 (0.12-0.17) | 0.743 (0.69-0.80) |
| without overlap rows, lang=hi | 3 | 0 / 3 | n/a | n/a | 0.000 (0.00-0.56) | n/a |
| without overlap rows, lang=kn | 56 | 10 / 46 | 0.000 (0.00-0.00) | 0.000 (0.00-0.28) | 0.000 (0.00-0.08) | 0.500 (0.50-0.50) |
| without overlap rows, label_priority=1 | 411 | 28 / 383 | 0.094 (0.00-0.20) | 0.107 (0.04-0.27) | 0.086 (0.06-0.12) | 0.413 (0.27-0.55) |
| without overlap rows, label_priority=2 | 301 | 62 / 239 | 0.413 (0.30-0.51) | 0.516 (0.39-0.64) | 0.255 (0.20-0.31) | 0.753 (0.68-0.81) |
| without overlap rows, label_priority=3 | 269 | 8 / 261 | 0.176 (0.00-0.35) | 0.375 (0.14-0.69) | 0.088 (0.06-0.13) | 0.647 (0.46-0.83) |

