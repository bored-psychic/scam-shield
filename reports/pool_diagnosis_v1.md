# Development-pool diagnosis v1

Scope: local development pool only; two fresh children, default head unset then baseline, sequential CPU execution; live=False. Supplied real-test reference: 988 rows, MuRIL F1 0.224, recall 0.918, false-alarm rate 0.690. No reference data were accessed.

## Schema and methodology

Columns: id, text, label, language, category, overlap, source_row_hash, source, source_type, sender_kind, group_id, group_size, label_priority, kw_bucket, provenance, is_synthetic.
Present requested fields: text, label, group_id, kw_bucket, label_priority, sender_kind, language. Missing: none.
CSV-parsed rows: 985; genuine: 898; scam: 87; groups: 580.
Labels validated as 0=genuine, 1=scam. Metadata uses source-defined allowlists; missing and unknown values remain separate safe categories. Unknown counts: label=0, kw_bucket=0, label_priority=0, sender_kind=0, language=0.
All group identifiers are mapped locally to deterministic integers in first-occurrence order; the original mapping is never emitted. Sizes are computed from the full observed pool, never the stored group_size column.
Flagged = Suspicious or Likely scam (router numeric level >=1); successfully returned None / cant_judge is not flagged. Failure is a failed observation. Precision=TP/(TP+FP), recall=TP/(TP+FN), F1=2TP/(2TP+FP+FN), FA=FP/(FP+TN). Zero denominators are NA. AUROC uses observed scam-oriented rounded text scores, tie-aware; missing scores are excluded with explicit coverage, never replaced by zero.
95% intervals: Wilson z=1.96 for row recall and FA (binomial; ignores template dependence); percentile bootstrap for F1, AUROC and precision. Bootstrap replicates=2000, seed=20261105; whole groups resampled with replacement, retaining row multiplicity; undefined replicates skipped. Without groups, row bootstrap is used and cannot account for template dependence. Inference is not rerun.
Group-balanced rows have weight 1/full-pool group size. Group bootstrap multiplies those fixed weights by sampled group multiplicity. Weighted AUROC uses pairwise weight products and half-credit for ties. Within-group means use label-specific denominators and differ from weighted-confusion metrics. Actual n remains unweighted. Balanced distributions use the same full-pool weights within the stated denominator.
Evidence association is co-occurrence, not causation. Text presence means canonical model.text evidence, including neutral evidence; adverse rule evidence means rule.* except reassuring rule.safety_advice. Link association uses final child Report levels, including gambling floors. Tactic and fold evidence are retained but are not adverse rule IDs.
The call follows golden_w1 model loading and router/report adapters, with input="message" supported by the actual signature. No sender metadata is passed as an identity. HF offline settings and a worker audit guard prohibit network and persistent writes; inference stdout/stderr and warnings are discarded. Missing required models cause a stop rather than a fallback.

## muril

Loaded head: muril; device: cpu; mask_version: v2. Expected/attempted/success/failed: 985/985/985/0. Full-pool metrics.
Successful genuine/scam: 898/87; observed groups: 580. Cannot judge: 8.

### Errors

| exception class | count |
| --- | --- |

### Row metrics

| metric | estimate | 95% interval | method | valid replicates |
| --- | --- | --- | --- | --- |
| precision | 0.127 | 0.092–0.164 | group bootstrap | 2000 |
| recall | 0.954 | 0.888–0.982 | Wilson binomial | NA |
| F1 | 0.225 | 0.168–0.281 | group bootstrap | 2000 |
| FA | 0.634 | 0.602–0.665 | Wilson binomial | NA |
| AUROC | 0.718 | 0.659–0.775 | group bootstrap | 2000 |

### Confusion

| TP | FP | TN | FN |
| --- | --- | --- | --- |
| 83.000 | 569.000 | 329.000 | 4.000 |

### Group-balanced metrics

| metric | estimate | 95% interval | valid replicates |
| --- | --- | --- | --- |
| precision | 0.137 | 0.102–0.172 | 2000 |
| recall | 0.950 | 0.891–0.994 | 2000 |
| F1 | 0.239 | 0.185–0.293 | 2000 |
| FA | 0.604 | 0.562–0.648 | 2000 |
| AUROC | 0.728 | 0.674–0.783 | 2000 |

### Weighted confusion

| TP | FP | TN | FN |
| --- | --- | --- | --- |
| 50.333 | 318.333 | 208.667 | 2.667 |

### Within-group means (distinct from weighted confusion metrics)

| metric | contributing groups | mean |
| --- | --- | --- |
| Mean within-group genuine FA | 527 | 0.604 |
| Mean within-group scam recall | 53 | 0.950 |

### Final verdicts

| label | Report level | n | row % | group-balanced % |
| --- | --- | --- | --- | --- |
| 0 | no_warning_signs | 321 | 35.746 | 38.267 |
| 0 | suspicious | 50 | 5.568 | 4.617 |
| 0 | likely_scam | 519 | 57.795 | 55.787 |
| 0 | cant_judge | 8 | 0.891 | 1.328 |
| 0 | promotional | 0 | 0.000 | 0.000 |
| 1 | no_warning_signs | 4 | 4.598 | 5.031 |
| 1 | suspicious | 4 | 4.598 | 2.516 |
| 1 | likely_scam | 79 | 90.805 | 92.453 |
| 1 | cant_judge | 0 | 0.000 | 0.000 |
| 1 | promotional | 0 | 0.000 | 0.000 |

### Evidence association among false alarms

| category | n | row % of FP | group-balanced % of FP |
| --- | --- | --- | --- |
| Text-associated only | 524 | 92.091 | 91.728 |
| Rule-associated | 3 | 0.527 | 0.628 |
| Link-associated | 42 | 7.381 | 7.644 |
| Rule-and-link-associated | 0 | 0.000 | 0.000 |
| Other/unresolved | 0 | 0.000 | 0.000 |

### Every rule ID on flagged genuine rows (overlapping)

| canonical ID | rows | % of FP |
| --- | --- | --- |
| rule.otp_request | 3 | 0.527 |

Rule-removal counterfactual: not identifiable from stored evidence. Report IDs do not encode pre-positive link levels or all hard-risk blockers. Removing rules can change positive-cap eligibility; deleting evidence does not reconstruct that effect. No counterfactual inference was run.

### Rule occurrence on genuine rows

| metric | n | denominator | % |
| --- | --- | --- | --- |
| any adverse rule evidence | 3 | 898 | 0.334 |

### Text-score percentiles

| label | n | score n | missing | P10 | P25 | P50 | P75 | P90 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 898 | 889 | 9 | 0.014 | 0.027 | 0.980 | 0.988 | 0.988 |
| 1 | 87 | 87 | 0 | 0.975 | 0.986 | 0.988 | 0.988 | 0.988 |

### Group-balanced text-score percentiles (weighted inverse CDF)

| label | score n | P10 | P25 | P50 | P75 | P90 |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 889 | 0.014 | 0.021 | 0.973 | 0.988 | 0.988 |
| 1 | 87 | 0.966 | 0.985 | 0.988 | 0.988 | 0.988 |

Scam-oriented score range [0,1]; router rounds scores and cut-offs to 3 decimals. Raw bundle cut-offs: 0.103154274, 0.436493044; implemented text cut-offs: 0.103, 0.436, both >=. Router has no separate scalar text threshold; fusion uses levels. URL cut-offs: 0.662, 0.903; URL-alone maximum level: 1.

### Genuine score >= implemented cut-off (scored genuine denominator)

| level | cut-off | n | denominator | row % | group-balanced % |
| --- | --- | --- | --- | --- | --- |
| Suspicious | 0.103 | 561 | 889 | 63.105 | 60.758 |
| Likely scam | 0.436 | 545 | 889 | 61.305 | 58.831 |

### Descriptive text-score table, not router performance under changed thresholds

| cut-off >= | genuine score n | scam score n | text FPR | text recall | balanced FPR | balanced recall |
| --- | --- | --- | --- | --- | --- | --- |
| 0.000000 | 889 | 87 | 1.000 | 1.000 | 1.000 | 1.000 |
| 0.111111 | 889 | 87 | 0.630 | 0.954 | 0.607 | 0.950 |
| 0.222222 | 889 | 87 | 0.620 | 0.954 | 0.595 | 0.950 |
| 0.333333 | 889 | 87 | 0.615 | 0.954 | 0.590 | 0.950 |
| 0.444444 | 889 | 87 | 0.613 | 0.954 | 0.588 | 0.950 |
| 0.555556 | 889 | 87 | 0.611 | 0.954 | 0.586 | 0.950 |
| 0.666667 | 889 | 87 | 0.611 | 0.954 | 0.586 | 0.950 |
| 0.777778 | 889 | 87 | 0.603 | 0.954 | 0.581 | 0.950 |
| 0.888889 | 889 | 87 | 0.596 | 0.943 | 0.576 | 0.931 |
| 1.000000 | 889 | 87 | 0.000 | 0.000 | 0.000 | 0.000 |

### Template concentration

| groups | size min | median | P90 | max | groups with genuine | groups with FP |
| --- | --- | --- | --- | --- | --- | --- |
| 580 | 1 | 1.000 | 3.000 | 3 | 527 | 321 |

### Top 10 groups by raw false alarms; first 5 form top 5

| rank | safe group ID | total size | genuine n | FP |
| --- | --- | --- | --- | --- |
| 1 | 1 | 3 | 3 | 3 |
| 2 | 6 | 3 | 3 | 3 |
| 3 | 10 | 3 | 3 | 3 |
| 4 | 13 | 3 | 3 | 3 |
| 5 | 14 | 3 | 3 | 3 |
| 6 | 15 | 3 | 3 | 3 |
| 7 | 18 | 3 | 3 | 3 |
| 8 | 19 | 3 | 3 | 3 |
| 9 | 20 | 3 | 3 | 3 |
| 10 | 22 | 3 | 3 | 3 |

### Concentration shares

| top groups | FP | % of all FP |
| --- | --- | --- |
| 5 | 15 | 2.636 |
| 10 | 30 | 5.272 |

### kw_bucket metadata

| category | total n | success n | genuine n | scam n | FP | TP | FA | FA reliability | recall | recall reliability | balanced FA | balanced recall |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| delivery | 20 | 20 | 20 | 0 | 9 | 0 | 0.450 | n>=10 | NA | unreliable | 0.538 | NA |
| investment | 2 | 2 | 1 | 1 | 1 | 1 | 1.000 | unreliable | 1.000 | unreliable | 1.000 | 1.000 |
| kyc-bank | 238 | 238 | 220 | 18 | 97 | 17 | 0.441 | n>=10 | 0.944 | n>=10 | 0.502 | 0.909 |
| loan | 217 | 217 | 187 | 30 | 174 | 30 | 0.930 | n>=10 | 1.000 | n>=10 | 0.952 | 1.000 |
| other | 504 | 504 | 468 | 36 | 286 | 33 | 0.611 | n>=10 | 0.917 | n>=10 | 0.538 | 0.917 |
| task | 4 | 4 | 2 | 2 | 2 | 2 | 1.000 | unreliable | 1.000 | unreliable | 1.000 | 1.000 |

### label_priority metadata

| category | total n | success n | genuine n | scam n | FP | TP | FA | FA reliability | recall | recall reliability | balanced FA | balanced recall |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 435 | 435 | 409 | 26 | 254 | 24 | 0.621 | n>=10 | 0.923 | n>=10 | 0.638 | 0.939 |
| 2 | 281 | 281 | 224 | 57 | 105 | 55 | 0.469 | n>=10 | 0.965 | n>=10 | 0.354 | 0.947 |
| 3 | 269 | 269 | 265 | 4 | 210 | 4 | 0.792 | n>=10 | 1.000 | unreliable | 0.803 | 1.000 |

### sender_kind metadata

| category | total n | success n | genuine n | scam n | FP | TP | FA | FA reliability | recall | recall reliability | balanced FA | balanced recall |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| dlt_header | 703 | 703 | 676 | 27 | 469 | 27 | 0.694 | n>=10 | 1.000 | n>=10 | 0.738 | 1.000 |
| mobile_number | 268 | 268 | 214 | 54 | 95 | 52 | 0.444 | n>=10 | 0.963 | n>=10 | 0.343 | 0.945 |
| other | 2 | 2 | 2 | 0 | 2 | 0 | 1.000 | unreliable | NA | unreliable | 1.000 | NA |
| short_code | 12 | 12 | 6 | 6 | 3 | 4 | 0.500 | unreliable | 0.667 | unreliable | 0.455 | 0.667 |

### language metadata

| category | total n | success n | genuine n | scam n | FP | TP | FA | FA reliability | recall | recall reliability | balanced FA | balanced recall |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| en | 926 | 926 | 845 | 81 | 550 | 79 | 0.651 | n>=10 | 0.975 | n>=10 | 0.615 | 0.961 |
| hi | 2 | 2 | 2 | 0 | 0 | 0 | 0.000 | unreliable | NA | unreliable | 0.000 | NA |
| kn | 57 | 57 | 51 | 6 | 19 | 4 | 0.373 | n>=10 | 0.667 | unreliable | 0.350 | 0.667 |

### Language cap directly observed

| label | flagged | observable n | cap applied | demonstrably lowered 2 -> 1 |
| --- | --- | --- | --- | --- |
| 0 | 0 | 329 | 0 | 0 |
| 0 | 1 | 569 | 23 | 23 |
| 1 | 0 | 4 | 0 | 0 |
| 1 | 1 | 83 | 4 | 4 |

Language cap enabled: 1. Application is directly observable on all successful rows; true means an exact Likely scam -> Suspicious transition. The call supplies no sender, and the safety cap is disabled. This transition preserves flagged status. Metadata language is used as provided; no missing language was inferred. No language-detection ablation was performed.

## baseline

Loaded head: baseline; device: cpu; mask_version: v2. Expected/attempted/success/failed: 985/985/985/0. Full-pool metrics.
Successful genuine/scam: 898/87; observed groups: 580. Cannot judge: 8.

### Errors

| exception class | count |
| --- | --- |

### Row metrics

| metric | estimate | 95% interval | method | valid replicates |
| --- | --- | --- | --- | --- |
| precision | 0.110 | 0.080–0.141 | group bootstrap | 2000 |
| recall | 0.954 | 0.888–0.982 | Wilson binomial | NA |
| F1 | 0.197 | 0.147–0.245 | group bootstrap | 2000 |
| FA | 0.751 | 0.721–0.778 | Wilson binomial | NA |
| AUROC | 0.623 | 0.558–0.692 | group bootstrap | 2000 |

### Confusion

| TP | FP | TN | FN |
| --- | --- | --- | --- |
| 83.000 | 674.000 | 224.000 | 4.000 |

### Group-balanced metrics

| metric | estimate | 95% interval | valid replicates |
| --- | --- | --- | --- |
| precision | 0.121 | 0.091–0.152 | 2000 |
| recall | 0.959 | 0.909–0.994 | 2000 |
| F1 | 0.215 | 0.166–0.263 | 2000 |
| FA | 0.701 | 0.661–0.741 | 2000 |
| AUROC | 0.661 | 0.606–0.718 | 2000 |

### Weighted confusion

| TP | FP | TN | FN |
| --- | --- | --- | --- |
| 50.833 | 369.667 | 157.333 | 2.167 |

### Within-group means (distinct from weighted confusion metrics)

| metric | contributing groups | mean |
| --- | --- | --- |
| Mean within-group genuine FA | 527 | 0.701 |
| Mean within-group scam recall | 53 | 0.959 |

### Final verdicts

| label | Report level | n | row % | group-balanced % |
| --- | --- | --- | --- | --- |
| 0 | no_warning_signs | 216 | 24.053 | 28.526 |
| 0 | suspicious | 184 | 20.490 | 18.754 |
| 0 | likely_scam | 490 | 54.566 | 51.392 |
| 0 | cant_judge | 8 | 0.891 | 1.328 |
| 0 | promotional | 0 | 0.000 | 0.000 |
| 1 | no_warning_signs | 4 | 4.598 | 4.088 |
| 1 | suspicious | 10 | 11.494 | 9.434 |
| 1 | likely_scam | 73 | 83.908 | 86.478 |
| 1 | cant_judge | 0 | 0.000 | 0.000 |
| 1 | promotional | 0 | 0.000 | 0.000 |

### Evidence association among false alarms

| category | n | row % of FP | group-balanced % of FP |
| --- | --- | --- | --- |
| Text-associated only | 629 | 93.323 | 92.876 |
| Rule-associated | 3 | 0.445 | 0.541 |
| Link-associated | 42 | 6.231 | 6.583 |
| Rule-and-link-associated | 0 | 0.000 | 0.000 |
| Other/unresolved | 0 | 0.000 | 0.000 |

### Every rule ID on flagged genuine rows (overlapping)

| canonical ID | rows | % of FP |
| --- | --- | --- |
| rule.otp_request | 3 | 0.445 |

Rule-removal counterfactual: not identifiable from stored evidence. Report IDs do not encode pre-positive link levels or all hard-risk blockers. Removing rules can change positive-cap eligibility; deleting evidence does not reconstruct that effect. No counterfactual inference was run.

### Rule occurrence on genuine rows

| metric | n | denominator | % |
| --- | --- | --- | --- |
| any adverse rule evidence | 3 | 898 | 0.334 |

### Text-score percentiles

| label | n | score n | missing | P10 | P25 | P50 | P75 | P90 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 898 | 889 | 9 | 0.156 | 0.440 | 0.804 | 0.929 | 0.971 |
| 1 | 87 | 87 | 0 | 0.633 | 0.764 | 0.887 | 0.933 | 0.966 |

### Group-balanced text-score percentiles (weighted inverse CDF)

| label | score n | P10 | P25 | P50 | P75 | P90 |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 889 | 0.114 | 0.325 | 0.762 | 0.920 | 0.964 |
| 1 | 87 | 0.613 | 0.781 | 0.887 | 0.942 | 0.972 |

Scam-oriented score range [0,1]; router rounds scores and cut-offs to 3 decimals. Raw bundle cut-offs: 0.422626292, 0.656106764; implemented text cut-offs: 0.423, 0.656, both >=. Router has no separate scalar text threshold; fusion uses levels. URL cut-offs: 0.662, 0.903; URL-alone maximum level: 1.

### Genuine score >= implemented cut-off (scored genuine denominator)

| level | cut-off | n | denominator | row % | group-balanced % |
| --- | --- | --- | --- | --- | --- |
| Suspicious | 0.423 | 673 | 889 | 75.703 | 71.162 |
| Likely scam | 0.656 | 545 | 889 | 61.305 | 56.615 |

### Descriptive text-score table, not router performance under changed thresholds

| cut-off >= | genuine score n | scam score n | text FPR | text recall | balanced FPR | balanced recall |
| --- | --- | --- | --- | --- | --- | --- |
| 0.000000 | 889 | 87 | 1.000 | 1.000 | 1.000 | 1.000 |
| 0.111111 | 889 | 87 | 0.935 | 1.000 | 0.904 | 1.000 |
| 0.222222 | 889 | 87 | 0.857 | 0.989 | 0.809 | 0.981 |
| 0.333333 | 889 | 87 | 0.794 | 0.977 | 0.746 | 0.975 |
| 0.444444 | 889 | 87 | 0.746 | 0.954 | 0.695 | 0.959 |
| 0.555556 | 889 | 87 | 0.685 | 0.920 | 0.629 | 0.921 |
| 0.666667 | 889 | 87 | 0.610 | 0.874 | 0.564 | 0.881 |
| 0.777778 | 889 | 87 | 0.533 | 0.747 | 0.487 | 0.761 |
| 0.888889 | 889 | 87 | 0.350 | 0.471 | 0.316 | 0.478 |
| 1.000000 | 889 | 87 | 0.000 | 0.000 | 0.000 | 0.000 |

### Template concentration

| groups | size min | median | P90 | max | groups with genuine | groups with FP |
| --- | --- | --- | --- | --- | --- | --- |
| 580 | 1 | 1.000 | 3.000 | 3 | 527 | 372 |

### Top 10 groups by raw false alarms; first 5 form top 5

| rank | safe group ID | total size | genuine n | FP |
| --- | --- | --- | --- | --- |
| 1 | 3 | 3 | 3 | 3 |
| 2 | 4 | 3 | 3 | 3 |
| 3 | 5 | 3 | 3 | 3 |
| 4 | 6 | 3 | 3 | 3 |
| 5 | 8 | 3 | 3 | 3 |
| 6 | 10 | 3 | 3 | 3 |
| 7 | 11 | 3 | 3 | 3 |
| 8 | 13 | 3 | 3 | 3 |
| 9 | 14 | 3 | 3 | 3 |
| 10 | 15 | 3 | 3 | 3 |

### Concentration shares

| top groups | FP | % of all FP |
| --- | --- | --- |
| 5 | 15 | 2.226 |
| 10 | 30 | 4.451 |

### kw_bucket metadata

| category | total n | success n | genuine n | scam n | FP | TP | FA | FA reliability | recall | recall reliability | balanced FA | balanced recall |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| delivery | 20 | 20 | 20 | 0 | 11 | 0 | 0.550 | n>=10 | NA | unreliable | 0.615 | NA |
| investment | 2 | 2 | 1 | 1 | 1 | 1 | 1.000 | unreliable | 1.000 | unreliable | 1.000 | 1.000 |
| kyc-bank | 238 | 238 | 220 | 18 | 159 | 17 | 0.723 | n>=10 | 0.944 | n>=10 | 0.771 | 0.955 |
| loan | 217 | 217 | 187 | 30 | 174 | 30 | 0.930 | n>=10 | 1.000 | n>=10 | 0.945 | 1.000 |
| other | 504 | 504 | 468 | 36 | 327 | 33 | 0.699 | n>=10 | 0.917 | n>=10 | 0.608 | 0.917 |
| task | 4 | 4 | 2 | 2 | 2 | 2 | 1.000 | unreliable | 1.000 | unreliable | 1.000 | 1.000 |

### label_priority metadata

| category | total n | success n | genuine n | scam n | FP | TP | FA | FA reliability | recall | recall reliability | balanced FA | balanced recall |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 435 | 435 | 409 | 26 | 326 | 24 | 0.797 | n>=10 | 0.923 | n>=10 | 0.817 | 0.939 |
| 2 | 281 | 281 | 224 | 57 | 111 | 55 | 0.496 | n>=10 | 0.965 | n>=10 | 0.401 | 0.961 |
| 3 | 269 | 269 | 265 | 4 | 237 | 4 | 0.894 | n>=10 | 1.000 | unreliable | 0.884 | 1.000 |

### sender_kind metadata

| category | total n | success n | genuine n | scam n | FP | TP | FA | FA reliability | recall | recall reliability | balanced FA | balanced recall |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| dlt_header | 703 | 703 | 676 | 27 | 567 | 27 | 0.839 | n>=10 | 1.000 | n>=10 | 0.857 | 1.000 |
| mobile_number | 268 | 268 | 214 | 54 | 101 | 52 | 0.472 | n>=10 | 0.963 | n>=10 | 0.390 | 0.959 |
| other | 2 | 2 | 2 | 0 | 1 | 0 | 0.500 | unreliable | NA | unreliable | 0.500 | NA |
| short_code | 12 | 12 | 6 | 6 | 5 | 4 | 0.833 | unreliable | 0.667 | unreliable | 0.818 | 0.667 |

### language metadata

| category | total n | success n | genuine n | scam n | FP | TP | FA | FA reliability | recall | recall reliability | balanced FA | balanced recall |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| en | 926 | 926 | 845 | 81 | 621 | 79 | 0.735 | n>=10 | 0.975 | n>=10 | 0.689 | 0.971 |
| hi | 2 | 2 | 2 | 0 | 2 | 0 | 1.000 | unreliable | NA | unreliable | 1.000 | NA |
| kn | 57 | 57 | 51 | 6 | 51 | 4 | 1.000 | n>=10 | 0.667 | unreliable | 1.000 | 0.667 |

### Language cap directly observed

| label | flagged | observable n | cap applied | demonstrably lowered 2 -> 1 |
| --- | --- | --- | --- | --- |
| 0 | 0 | 224 | 0 | 0 |
| 0 | 1 | 674 | 52 | 52 |
| 1 | 0 | 4 | 0 | 0 |
| 1 | 1 | 83 | 4 | 4 |

Language cap enabled: 1. Application is directly observable on all successful rows; true means an exact Likely scam -> Suspicious transition. The call supplies no sender, and the safety cap is disabled. This transition preserves flagged status. Metadata language is used as provided; no missing language was inferred. No language-detection ablation was performed.

### Supplied MuRIL real-test reference comparison

| pool head | metric | pool | MuRIL reference | signed difference |
| --- | --- | --- | --- | --- |
| muril | F1 | 0.225 | 0.224 | +0.001 |
| muril | recall | 0.954 | 0.918 | +0.036 |
| muril | FA | 0.634 | 0.690 | -0.056 |
| baseline | F1 | 0.197 | 0.224 | -0.027 |
| baseline | recall | 0.954 | 0.918 | +0.036 |
| baseline | FA | 0.751 | 0.690 | +0.061 |

Baseline differences compare against the supplied MuRIL reference, not a baseline real-test result. No real-test AUROC or intervals are available. Numerical resemblance does not establish statistical equivalence or independence.

## Verification, omissions and deviations

Both heads attempted every CSV-parsed row. Coverage, verdict/confusion reconciliation, evidence-category totals, allowlisted field validation and scored-CSV round-trip arithmetic checks completed. Scored CSV written: 1; ignored: 1; tracked before write: 0.
Script syntax and synthetic metric/category checks exited 0. Independent scored-CSV schema, all-row coverage, metadata totals, confusion/verdict/evidence reconciliation and deterministic interval reproduction checks exited 0. No broad test suite was run: collection and execution were not audited for protected-data or network access. No existing tests were changed. No model, rule, cut-off or configuration was changed. No threshold is selected or recommended.
Unavailable measurement: exact rule-removal counterfactual from the retained evidence. Language-cap application and its level transition are observed; a full language-detection counterfactual is unavailable. No additional persistent logs, caches or bytecode are permitted.
Initial working tree was clean. The task adds only this report, src/pool_diagnosis.py and the ignored scored CSV. Existing tracked-file diff remains empty. An unrelated untracked file, codex skill.md, appeared during execution and was left untouched. Seven startup-only worker failures preceded successful inference: three FileNotFoundError and four PermissionError from library write probes. Those probes were blocked; temporary-directory discovery and the unused compiler-cache directory were directed to an existing directory under the write guard. One startup diagnostic emitted framework module identifiers and source line numbers in addition to exception classes; this deviated from the requested failure-output restriction and contained no private data. The completed scoring command exited 1 at its final unrelated-file assertion after both outputs and arithmetic checks completed; independent output verification subsequently exited 0.

## What the numbers say

MuRIL false-alarm evidence associations, ranked by row share: Text-associated only: 524 (92.1%); Link-associated: 42 (7.4%); Rule-associated: 3 (0.5%); Rule-and-link-associated: 0 (0.0%); Other/unresolved: 0 (0.0%). These associations do not establish causal responsibility.

MuRIL pool F1 0.225, recall 0.954, and false-alarm rate 0.634 differ from the supplied reference by +0.001, +0.036, and -0.056. F1 is nearly identical; recall is higher and false alarms are lower. Both sets show high recall and frequent false alarms, with a 5.6 percentage point difference in false-alarm rate. No statistical equivalence or independence is claimed.

Three principal limitations: (1) CLAUDE.md documents one annotator and no second-labeller agreement; pool labels do not independently establish annotation accuracy, and label_priority sampling is selective. (2) The top 5/top 10 groups contain 2.6%/5.3% of MuRIL false alarms; false alarms are dispersed across the recorded groups, whose maximum observed size is 3. Row intervals ignore dependence, while the group bootstrap only addresses the recorded groups. (3) There are 87 scam rows in 53 recorded groups; recall uncertainty and AUROC must be read with that sample size and the reported intervals. The pool cannot establish population prevalence.

The cheapest next diagnostic investigation is a local, blind second-annotator agreement audit of genuine-labelled groups with high MuRIL text scores, without changing the detector.

