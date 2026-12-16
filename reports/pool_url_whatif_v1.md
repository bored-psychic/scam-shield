# Pool what-if: the router with the URL model allowed to flag more (report-only)

Pre-registration: `reports/pool_url_whatif_v1_prereg.md` (commit `fd40af7`, committed 2026-12-16T18:40:15+05:30). Nothing here ships. Numbers only: no message text, sender, link, domain or group identifier appears below.

Settings: **S0** shipped router. **S1** D45 suppression off. **S2** S1 and URL flag threshold 0.537. Flagged = Suspicious or Likely scam.

## Provenance

- script and tests committed at: 2395dc7
- first pool access (UTC, logged before pool.csv was opened): 2026-12-16T13:14:45+00:00
- assertions passed: pool SHA-256 equals the frozen value; cohort, groups and composition equal the frozen chain; app code equals 2e4c1fb; URL model and link-list manifest hashes equal the registered ones
- text head: roberta e3df7bfd (CPU)
- stored A0 scores SHA-256: d976ced072c843aaedc433bfcc6191fc9c16d013a4a0af7b3f09b0d2d3a6baf4
- link lists: openphish: used; rdap_bootstrap: used; tranco: used; urlhaus: list out of date
- blocked access attempts: network 0, data/real 0
- libraries: torch 2.14.1, transformers 5.19.0, numpy 2.5.3, scikit-learn 1.9.1
- wall time (s): 128

Pool: 985 rows, 87 scam, 579 merged groups. Bootstrap: 2000 paired whole-group draws, seed 20261110, percentile 2.5/97.5.

## S0 harness checks (all passed)

- Text head against the stored RoBERTa pool run, 911 of 985 rows scored by the router: largest score difference 0.0005; rows above 0.002: 0; level disagreements: 0 (limit 3).
- Band: recall 0.471 in 0.39 to 0.6; false-alarm rate 0.099 in 0.05 to 0.18.
- Monotonic: no setting removed a flag.

## Link headroom (S0)

| Messages | Scam | Genuine |
|---|---|---|
| All | 87 | 898 |
| With at least one link | 69 | 495 |
| Of those: flagged by the text head | 29 | 34 |
| Of those: not by the text head, flagged by a rule | 0 | 0 |
| Of those: flagged from the link side only | 0 | 1 |
| Of those: not flagged | 40 | 460 |
| Not flagged, kind of link: model >= 0.662 | 0 | 68 |
| Not flagged, kind of link: model 0.537 to 0.662 | 2 | 20 |
| Not flagged, kind of link: model below 0.537 | 33 | 270 |
| Not flagged, kind of link: shortener | 5 | 102 |
| Not flagged, kind of link: free hosting | 0 | 0 |
| Not flagged, kind of link: model link not scored | 0 | 0 |

## What S0's false alarms are associated with (co-occurrence, not cause)

| Association | Rows | Share of false alarms |
|---|---|---|
| Text-associated only | 83 | 0.933 |
| Rule-associated | 3 | 0.034 |
| Link-associated | 3 | 0.034 |
| Rule-and-link-associated | 0 | 0.000 |
| Other/unresolved | 0 | 0.000 |

## Results (95% interval in brackets)

| Metric | S0 | S1 | S2 |
|---|---|---|---|
| Recall | 0.471 [0.322, 0.628] | 0.471 [0.322, 0.628] | 0.494 [0.353, 0.643] |
| False-alarm rate | 0.099 [0.074, 0.125] | 0.143 [0.110, 0.174] | 0.165 [0.133, 0.199] |
| Precision | 0.315 [0.209, 0.426] | 0.243 [0.158, 0.335] | 0.225 [0.147, 0.308] |
| F1 | 0.378 [0.260, 0.486] | 0.320 [0.214, 0.418] | 0.309 [0.213, 0.401] |
| TP / FP / TN / FN | 41 / 89 / 809 / 46 | 41 / 128 / 770 / 46 | 43 / 148 / 750 / 44 |

| Difference | S1 minus S0 | S2 minus S0 |
|---|---|---|
| Recall | 0.000 [0.000, 0.000] (draws 2000) | 0.023 [0.000, 0.057] (draws 2000) |
| False-alarm rate | 0.043 [0.024, 0.065] (draws 2000) | 0.066 [0.043, 0.091] (draws 2000) |
| Precision | -0.073 [-0.116, -0.038] (draws 2000) | -0.090 [-0.141, -0.046] (draws 2000) |
| F1 | -0.058 [-0.089, -0.031] (draws 2000) | -0.069 [-0.111, -0.027] (draws 2000) |

## Secondary: Likely scam only

| Metric | S0 | S1 | S2 |
|---|---|---|---|
| Recall | 0.414 [0.268, 0.565] | 0.414 [0.268, 0.565] | 0.414 [0.268, 0.565] |
| False-alarm rate | 0.070 [0.049, 0.093] | 0.070 [0.049, 0.093] | 0.070 [0.049, 0.093] |

| Difference | S1 minus S0 | S2 minus S0 |
|---|---|---|
| Recall | 0.000 [0.000, 0.000] (draws 2000) | 0.000 [0.000, 0.000] (draws 2000) |
| False-alarm rate | 0.000 [0.000, 0.000] (draws 2000) | 0.000 [0.000, 0.000] (draws 2000) |

## Newly flagged messages against the F1 / 2 bar

Adding flags raises F1 only if their precision is above S0's F1 / 2 = 0.189.

| Setting | Newly flagged | Of them scams | Their precision | Above the bar |
|---|---|---|---|---|
| S1 | 39 | 0 | 0.000 [0.000, 0.000] | no |
| S2 | 61 | 2 | 0.033 [0.000, 0.089] | no |

## Decision (rule fixed in the pre-registration)

A setting is worth a fresh-batch test only if the lower bound of the paired F1 difference is above 0, recall is not below S0's, and the false-alarm rate rises by at most 0.05.

- **S1: not shown.** F1 lower bound above 0: False; recall not below S0: True; false-alarm rise within 0.05: True.
- **S2: not shown.** F1 lower bound above 0: False; recall not below S0: True; false-alarm rise within 0.05: False.

## Limits (from the pre-registration)

Nothing about new phones or scams outside the pool; 87 scams, one annotator, a pool earlier analyses have seen. No live link checks, shortener destinations or lists as they were when each message arrived. Nothing about a full-URL model (D8). No shipping decision.

## Run notes

- One run. No rerun and no setting changed after the first score. Script and tests were committed (`2395dc7`) before the pool was opened, and the run used that code.
- The pre-registration replaced the pool-diagnosis comparison (no diagnosis exists for the current default router) with the row-by-row check against the stored RoBERTa pool run. It passed.
- URLhaus was more than 7 days old, so the app treated it as out of date. All three settings used the same lists.
- Scoring was on CPU; the app on this Mac normally uses the GPU. The S0 check above is against CPU scores.

## Reading (written after the run)

**Neither setting helps: S1 and S2 are both "not shown" under the fixed rule.** Letting the URL model flag more made the router worse on this pool. S1 added 39 flags and none was a scam: recall stayed 0.471, false alarms rose from 0.099 to 0.143, and F1 fell by 0.058 (interval -0.089 to -0.031). S2 added 61 flags, 2 of them scams: recall rose to 0.494 (difference +0.023, interval 0.000 to +0.057), false alarms rose to 0.165, and F1 fell by 0.069 (-0.111 to -0.027). The precision of the added flags (0.000 and 0.033) is far below the 0.189 needed to help F1. Both F1 intervals lie wholly below zero.

**Why.** Most missed scams do carry a link: 40 of the 46. But the host-only model scores 33 of those 40 below 0.537 and 2 between 0.537 and 0.662, the other 5 have only shortened links, and none scores 0.662 or more. Meanwhile 68 unflagged genuine messages have a link it scores 0.662 or more. S1 flagged 39 of those messages; by the router's code, the known-brand / popular-site override (D23) is what kept the rest clear.

**What this says about a full-URL model (D8).** At most 35 of the missed scams have a link that a URL model reads at all; 5 are behind shorteners and 6 have no link. This experiment does not show whether a full-URL model would catch any of the 35.

The limits above apply: one development pool, 87 scams, one annotator, no new phones, no live checks.
