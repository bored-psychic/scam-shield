# NOT USED: stopped after stage 1 (D64) - pre-registration: URL head and subdomains

**Status: NOT USED: stopped after stage 1 (D64), 2026-12-26.** It was never in force and nothing was trained. The text below, including the owner's limits, is kept as written. Baselines come from `reports/url_subdomains_stage1.md`.

## Question

Can a retrained host-only URL head stop flagging good addresses because they have a subdomain, without catching fewer bad ones?

## Fixed in advance

- **Compared:** the new model with its own thresholds against the shipped setup (`models/url_head.joblib`, SHA-256 `a8f6d9cc...`, 0.662 / 0.903, www. ignored). Same addresses, same frozen copy of the link lists, live checks off.
- **Candidates, at most three:** K1 (4,500 added real good rows), K2 (14,500), K3 (K1 plus two features, optional). K0 is a control without added rows and cannot ship. Model settings are those of `src/url_head.py`. No tuning.
- **Choice of candidate and thresholds:** five folds inside the training split, grouped by registered domain, scored on the original rows only. Among candidates that meet L1 to L6 on the fold scores, the one with the fewest false alarms on good addresses with a subdomain; ties go to the lower number.
- **Flag threshold:** the C3 rule on the fold scores: the lowest value at which at most 5% of the original good rows are flagged. **Higher threshold:** the lowest score on the 300-point grid of `url_head.py` with precision of at least 0.95.
- **Validation is used once,** on the chosen candidate, for pass or fail. It is not fresh: it chose 0.662 and was used in D62, D63 and stage 1.
- **Never used:** the public TEST split (including the 25 OpenPhish and 156 URLhaus rows in it), `data/real/`, `data/collected/phones/`.
- The URL head and the Link check are judged separately, on unrounded numbers. **One failure means it does not ship.**

## Limits (the owner's draft numbers, unchanged)

Row counts are the allowance on the stage 1 samples. "Head" is the URL head, "Link" the Link check.

| Limit | Baseline today | Allowance in rows | Can the data measure it? | Change I recommend |
|---|---|---|---|---|
| **L1.** Real good addresses with a subdomain: false alarms fall by at least one third, for the head and for the Link check | Head 62/437 = 14.2%; Link 54/437 = 12.4% | Head at most 41, Link at most 36 | **Partly.** The flagged rows sit on 47 (Head) and 41 (Link) domains. A one-third fall would show an interval of about -8.5 to -2.4 points, so it can show a fall but not that the fall is a third | Keep. Also report domains outside the Tranco top 10,000 (Link 54/247 = 21.9%) |
| **L2.** Synthetic labels never used in training: Link check false alarms at most 10% for every label | Tranco 11.5% (`m.`) to 38.8% (`netbanking.`): all 16 labels fail. ealvaradob 3.6% to 48.1%: 6 of 16 fail | at most 203 of 2,033 per label | **Yes** (intervals about 1.5 to 2 points either side) | (1) Read "never used" as "not in the added rows": 14 of the 16 already start some training rows. (2) Judge `support.` and `netbanking.` separately, as "not worse than today": they are on the suspicious-word list, which option A does not change. (3) Add a limit outside the top 10,000, where today's range is 20.9% to 72.1%; inside it is about 1% whatever the model does |
| **L3.** Good bare addresses: false alarms rise by at most 0.5 points per source | Tranco: Head 86/2,033 = 4.2%, Link 77/2,033 = 3.8%. ealvaradob: Head 27/1,725 = 1.6%, Link 30/1,725 = 1.7% | Tranco +10, ealvaradob +8 | **As a point value only** | Keep the limit, change the threshold rule from 5% to **4.2%** (today's real level). With 5%, the unchanged model alone goes to 97/2,033 (+0.54 points) and fails |
| **L4.** Bad addresses: detection falls by at most 2.0 points on each of ealvaradob validation, OpenPhish and URLhaus, and pooled, AND the 95% interval's worst end is at most 3.0 points | ealvaradob: Head 861/1,665, Link 863/1,665. OpenPhish: Head 188/275, Link 83/275. URLhaus: Head 768/844, Link 772/844. Pooled: Head 1,817/2,784, Link 1,718/2,784 | 2.0 points = 33, 5, 16 and 55 rows | **Point part yes. Interval part not on OpenPhish:** the worst end stays within 3.0 only for a drop of up to about 0.7 (Head) or 1.1 points (Link), 2 or 3 rows. About 2.0 on ealvaradob, 1.3 on URLhaus, 1.5 to 2.0 pooled | Apply the interval part to ealvaradob and pooled only; keep the 2.0 points everywhere. URLhaus is a weak guard: 725 of its 844 rows are IP addresses, which subdomains cannot affect |
| **L5.** Bad addresses WITH a subdomain: detection falls by at most 3.0 points | ealvaradob: Head 535/615, Link 534/615. Pooled: Head 709/823, Link 584/823 | ealvaradob 18, pooled 24 | **Yes on ealvaradob and pooled.** No on URLhaus alone (24 rows) | State that it applies to ealvaradob and pooled |
| **L6.** Evasion: putting a common label in front of a bad address loses at most 2.0 points of detection against the same address without it | Every label **gains** today, pooled: Head +11.1 (`m.`) to +39.6 (`netbanking.`), Link +10.1 to +37.1 | 40 of 2,029 | **Yes** | It will almost surely pass, because gains hide losses. Also limit flags lost, not counting gains, to 2.0 points (today at most 1.0 Head, 1.3 Link) |
| **L7.** Total loss since before D63 on ealvaradob validation phishing: at most 3.5 points | Before D63: Head 893, Link 895 of 1,665. Now 861 and 863 (-1.92 each) | **26 more rows** (1.56 points) for each | **Yes** | Keep. Note that it is stricter than L4 on ealvaradob (33 rows) |

## Fresh checks (reported next to validation; the owner decides whether they can block)

1. Good: added-source rows whose registered domain falls in the validation bucket (80 to 89), set aside in stage 2 before any training.
2. Bad: an OpenPhish pull made after the candidates are frozen.

## Open points for the owner

The recommended changes to L2, L3 (threshold rule), L4 (interval) and L6; whether K3 is trained; whether the fresh checks can block shipping.
