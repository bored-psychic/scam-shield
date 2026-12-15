# Real-message evaluation v1 (once-only)

*2026-11-04 16:08 UTC, commit 3bd7004, file SHA-256 `bcf4b14f62fadbb697388c02aa892e2fc8a4e432829036a3e6ec1958ba1f38ab`, 988 rows (98 scam, 890 genuine; 7 overlap=True). Live link checks: off (offline link analysis). Numbers only; no message text.*

Flagged = router level Suspicious or Likely scam. AUROC = the text head's score. 95% intervals in brackets (Wilson for recall and false alarms, bootstrap for F1 and AUROC). This set was never used to train, tune or calibrate anything; do not use these numbers to choose a threshold, rule or model.

Rows per label_priority bucket (scam / genuine): 1: 28 / 389; 2: 62 / 239; 3: 8 / 262. **Bucket 2 is scam-enriched by design** (groups with a mobile_number sender were labelled on purpose, so its scam share is not the inbox base rate, and its precision-like numbers are not comparable with the other buckets).

## MuRIL

Not judged by the router (no level): 13.

| group | rows | n scam / genuine | F1 | recall | false alarms | AUROC |
|---|---:|---|---|---|---|---|
| all rows, overall | 988 | 98 / 890 | 0.224 (0.19-0.26) | 0.918 (0.85-0.96) | 0.690 (0.66-0.72) | 0.678 (0.63-0.72) |
| all rows, lang=en | 929 | 88 / 841 | 0.216 (0.18-0.26) | 0.932 (0.86-0.97) | 0.703 (0.67-0.73) | 0.689 (0.64-0.74) |
| all rows, lang=hi | 3 | 0 / 3 | 0.000 | n/a | 1.000 (0.44-1.00) | n/a |
| all rows, lang=kn | 56 | 10 / 46 | 0.421 (0.22-0.61) | 0.800 (0.49-0.94) | 0.435 (0.30-0.58) | 0.713 (0.58-0.84) |
| all rows, label_priority=1 | 417 | 28 / 389 | 0.139 (0.09-0.19) | 0.821 (0.64-0.92) | 0.722 (0.68-0.76) | 0.526 (0.43-0.62) |
| all rows, label_priority=2 | 301 | 62 / 239 | 0.488 (0.41-0.57) | 0.952 (0.87-0.98) | 0.506 (0.44-0.57) | 0.806 (0.76-0.85) |
| all rows, label_priority=3 | 270 | 8 / 262 | 0.070 (0.03-0.12) | 1.000 (0.68-1.00) | 0.809 (0.76-0.85) | 0.728 (0.64-0.81) |
| without overlap rows, overall | 981 | 98 / 883 | 0.226 (0.19-0.27) | 0.918 (0.85-0.96) | 0.687 (0.66-0.72) | 0.679 (0.64-0.72) |
| without overlap rows, lang=en | 922 | 88 / 834 | 0.218 (0.18-0.26) | 0.932 (0.86-0.97) | 0.700 (0.67-0.73) | 0.690 (0.64-0.74) |
| without overlap rows, lang=hi | 3 | 0 / 3 | 0.000 | n/a | 1.000 (0.44-1.00) | n/a |
| without overlap rows, lang=kn | 56 | 10 / 46 | 0.421 (0.22-0.61) | 0.800 (0.49-0.94) | 0.435 (0.30-0.58) | 0.713 (0.58-0.84) |
| without overlap rows, label_priority=1 | 411 | 28 / 383 | 0.141 (0.09-0.19) | 0.821 (0.64-0.92) | 0.718 (0.67-0.76) | 0.528 (0.43-0.62) |
| without overlap rows, label_priority=2 | 301 | 62 / 239 | 0.488 (0.41-0.57) | 0.952 (0.87-0.98) | 0.506 (0.44-0.57) | 0.806 (0.76-0.85) |
| without overlap rows, label_priority=3 | 269 | 8 / 261 | 0.070 (0.03-0.12) | 1.000 (0.68-1.00) | 0.808 (0.76-0.85) | 0.729 (0.63-0.80) |

## baseline

Not judged by the router (no level): 13.

| group | rows | n scam / genuine | F1 | recall | false alarms | AUROC |
|---|---:|---|---|---|---|---|
| all rows, overall | 988 | 98 / 890 | 0.212 (0.18-0.25) | 0.959 (0.90-0.98) | 0.781 (0.75-0.81) | 0.658 (0.61-0.71) |
| all rows, lang=en | 929 | 88 / 841 | 0.210 (0.17-0.25) | 0.977 (0.92-0.99) | 0.768 (0.74-0.80) | 0.681 (0.63-0.73) |
| all rows, lang=hi | 3 | 0 / 3 | 0.000 | n/a | 1.000 (0.44-1.00) | n/a |
| all rows, lang=kn | 56 | 10 / 46 | 0.250 (0.13-0.40) | 0.800 (0.49-0.94) | 1.000 (0.92-1.00) | 0.241 (0.08-0.43) |
| all rows, label_priority=1 | 417 | 28 / 389 | 0.123 (0.08-0.17) | 0.893 (0.73-0.96) | 0.907 (0.87-0.93) | 0.464 (0.36-0.58) |
| all rows, label_priority=2 | 301 | 62 / 239 | 0.500 (0.42-0.58) | 0.984 (0.91-1.00) | 0.506 (0.44-0.57) | 0.822 (0.77-0.87) |
| all rows, label_priority=3 | 270 | 8 / 262 | 0.068 (0.03-0.11) | 1.000 (0.68-1.00) | 0.844 (0.79-0.88) | 0.780 (0.69-0.87) |
| without overlap rows, overall | 981 | 98 / 883 | 0.214 (0.18-0.25) | 0.959 (0.90-0.98) | 0.779 (0.75-0.81) | 0.659 (0.61-0.71) |
| without overlap rows, lang=en | 922 | 88 / 834 | 0.212 (0.17-0.25) | 0.977 (0.92-0.99) | 0.766 (0.74-0.79) | 0.683 (0.63-0.74) |
| without overlap rows, lang=hi | 3 | 0 / 3 | 0.000 | n/a | 1.000 (0.44-1.00) | n/a |
| without overlap rows, lang=kn | 56 | 10 / 46 | 0.250 (0.13-0.40) | 0.800 (0.49-0.94) | 1.000 (0.92-1.00) | 0.241 (0.08-0.43) |
| without overlap rows, label_priority=1 | 411 | 28 / 383 | 0.125 (0.08-0.17) | 0.893 (0.73-0.96) | 0.906 (0.87-0.93) | 0.467 (0.36-0.59) |
| without overlap rows, label_priority=2 | 301 | 62 / 239 | 0.500 (0.42-0.58) | 0.984 (0.91-1.00) | 0.506 (0.44-0.57) | 0.822 (0.77-0.87) |
| without overlap rows, label_priority=3 | 269 | 8 / 261 | 0.068 (0.03-0.12) | 1.000 (0.68-1.00) | 0.843 (0.79-0.88) | 0.783 (0.68-0.87) |

