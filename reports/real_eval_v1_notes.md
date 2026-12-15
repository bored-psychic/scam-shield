# Real-message evaluation v1: notes

Numbers only, no message text. Full tables: `reports/real_eval_v1.md`. Ledger: `reports/real_eval_ledger.md` (one line).

## What was measured

- Run: `python src/eval_real.py --final` (no other flags), once, 2026-11-04 16:08 UTC, exit code 0.
- Commit: **3bd7004** (tag `eval-real-v1`), checked out detached from branch `w4-payment-tab` (1067147), tracked tree clean, no `+dirty`.
- Test file: `data/real/real_test_v1.csv`, 988 rows / 583 groups (98 scam, 890 genuine), SHA-256 `bcf4b14f62fadbb697388c02aa892e2fc8a4e432829036a3e6ec1958ba1f38ab` (frozen 2026-10-30). 7 rows are flagged `overlap=True`; the report shows every table with and without them (the headline uses all 988).
- Shipped text head: **MuRIL v2**, `models/finetune/muril_len128_20261021T135255Z` (splits-v2, D27).
- Comparison head: TF-IDF baseline (`models/text_baseline.joblib`, the splits-v1 fit).
- Router as shipped at 3bd7004, including the Hindi / Kannada / Hinglish language cap. "Flagged" = router level Suspicious or Likely scam; 13 rows got no level from the router.
- Link checks: **offline** (`live=no`), using the lists on disk. Link-list file dates (checked before the run; the lists are untracked, so the checkout did not change them):
  - `data/final/linklists/openphish.txt`, `tranco_top1m.csv`, `rdap_dns.json`, `ip2asn-v4.tsv.gz`, `urlhaus_recent.csv`, `manifest.json`: 2026-11-04 01:37
  - `data/final/linklists/url_shorteners.txt`: 2026-10-23 05:48
  - `data/final/gambling_domains.tsv`, `gambling_platform_hosts.tsv`, `gambling_india.json`: 2026-10-10 01:19

## What was NOT measured

- The splits-v3 retrain never ran (plan dates 1-4 Nov). The text head measured here is the splits-v2 MuRIL, not a v3 model.
- Live link checks (`--live` was not passed).
- Payments (W3 / W4) and the other non-message engines: the real test set only contains messages, so it never reaches them. Those code paths are not on commit 3bd7004 anyway.
- The Hindi / Kannada language cap is in the router and was measured as shipped. It is not measured separately. The test set has 56 Kannada rows (10 scam), 3 Hindi rows (0 scam) and 929 English rows.

## Known caveats

- Single annotator (the project owner), written rule, no second-labeller kappa.
- `label_priority` bucket 2 is scam-enriched by design (groups with a mobile-number sender were labelled on purpose). Its numbers are not comparable with buckets 1 and 3. Rows per bucket (scam / genuine): 1: 28 / 389, 2: 62 / 239, 3: 8 / 262.
- 988 rows / 583 groups with 98 scam, so intervals on the scam side are wide (recall for Kannada: 10 scam rows, interval 0.49-0.94; bucket 3: 8 scam rows).
- The test set has up to 3 messages per template group, so rows are not independent; the 95% intervals treat them as independent and are therefore somewhat optimistic.

## Headline numbers (copied exactly from the ledger line)

`MuRIL: 0.224 / 0.918 / 0.690; AUROC 0.678 ; baseline: 0.212 / 0.959 / 0.781; AUROC 0.658`

(router F1 / recall / false-alarm rate; text AUROC.)

| head | router F1 | recall | false alarms | text AUROC |
|---|---|---|---|---|
| MuRIL v2 | 0.224 (0.19-0.26) | 0.918 (0.85-0.96) | 0.690 (0.66-0.72) | 0.678 (0.63-0.72) |
| TF-IDF baseline | 0.212 (0.18-0.25) | 0.959 (0.90-0.98) | 0.781 (0.75-0.81) | 0.658 (0.61-0.71) |

All 988 rows, overall. The splits-v2 test set (`reports/eval_muril_v2.md`) gave MuRIL test F1 0.918; the figures above are from a different population (real inbox messages, 90% genuine).

## Use of these numbers

These numbers were not used to choose any threshold, model or rule, and will not be.
