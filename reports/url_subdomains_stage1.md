# URL head and subdomains, stage 1: baseline, data audit and options

Measured on 2026-12-26 on branch `url-subdomains-v1` (code at `8fa9c59`). Nothing was trained or downloaded, and no app, model or data file was changed. Addresses are strings; none was opened. Flagged means Suspicious or Likely scam. Square brackets hold 95% intervals that resample whole registered domains. **Inference** marks a conclusion that is not a direct count.

## In plain English

**The problem.** The URL head scores only the host part of a link. It treats "something in front of the domain name" as a warning sign. That catches many scams, and it also flags genuine addresses such as `history.navy.mil`.

**How big it is, on real addresses.**

| Real addresses (ealvaradob validation) | URL head flags | Link check flags |
|---|---|---|
| Good, no subdomain (1,725) | 1.6% | 1.7% |
| Good, with a subdomain (437) | 14.2% | 12.4% |
| Bad, no subdomain (1,050) | 31.0% | 31.3% |
| Bad, with a subdomain (615) | 87.0% | 86.8% |

**Small sites see more of it.** The Link check clears every flag that rests on the URL head alone when the domain is in the Tranco top 10,000. With a subdomain, it flags 0 of 190 real good addresses on those domains and 54 of 247 (21.9%, interval 12.0 to 37.1) on all others. The published Tranco figures mix the two groups, so they understate what a small genuine business sees by about half.

**Is it the data or the features? Both, in different places.**

- **Data, on most endings.** Training has 50 or more good subdomain rows on only seven endings (.com, .org, .edu, .gov, .net, .ca, .uk). When a harmless label is added to a good Tranco domain, 12.1% are flagged on those seven and 62.3% on every other ending. `.in` has 5 good rows, on 4 domains.
- **Features, on .com.** Inside `.com`, where the ending cannot help, the head separates good from bad subdomain addresses much less well (AUROC 0.813, against 0.935 over all endings). Good examples are plentiful there (2,162 rows), so more of them are unlikely to help much (inference).
- **Features, for two words.** `support.` and `netbanking.` are the worst labels because "support" and "bank" are on the head's list of suspicious words. More data does not change that list.

**Why this matters for your limit L1.** L1 asks for a third fewer false alarms: 21 of today's 62. Of those 62, 43 are on the seven well-covered endings and 19 on the rest. Fixing all 19 would still miss L1, so some gain must come from the endings where the features are the limit.

**What a simple cut-off change would cost.** Raising the cut-off only for addresses with a subdomain reaches L1 but loses 3.1 points of ealvaradob and 4.9 points of OpenPhish detection in that group. L5 allows 3.0. A retrain has to rank addresses better, not just flag fewer.

**Recommendation: option A (retrain on real good subdomain addresses), but only as far as stage 2 for now, and only with the limit changes below.** My judgement, not a measurement: about 1 chance in 3 that a candidate passes with those changes, and about 1 in 10 with the limits exactly as drafted. If you prefer to keep the limits as drafted, choose D (leave it as it is).

## Facts 1 to 8

| # | Verdict | Evidence |
|---|---|---|
| 1 | Confirmed | The shipped model was fitted on 15,726 Tranco and 15,885 ealvaradob good rows (`reports/url_head.md`). Today's file has 15,636 and 15,881. Every Tranco row is a bare domain. After www stripping, 3,470 ealvaradob good rows (21.9%) have a subdomain |
| 2 | Confirmed, with a caveat | `reports/url_experiments.md`, variant A: 0.211 good, 0.906 bad. That is a refit at its own threshold, 0.550. The shipped setup (0.662, www ignored) flags 14.2% and 87.0% |
| 3 | Confirmed | Variant B, same table: 0.211 to 0.201 |
| 4 | Confirmed, with an addition | `src/url_features.py` lines 23 and 57. The list matches parts of words, so "bank" also hits `netbanking.`, which is worse than `support.` (Link check 38.8% against 28.2% on Tranco) |
| 5 | Confirmed | `src/url_head.py` line 35 reads the host as stored; `src/shield/links/lexical.py` line 41 strips www. when scoring |
| 6 | Confirmed, but the operating point has moved | 0.662 was chosen with www. counted. With www. ignored it flags 4.17% of the 4,195 good validation rows, and the same rule would now give 0.640 |
| 7 | Confirmed | `.gitignore` line 5 (`models/*`). Rerunning `url_head.py` would not restore it either: `urls.csv` has changed since the fit |
| 8 | Confirmed, with a detail | `tests/golden/email_golden.py` lines 77 and 95 leave out only `meta.ms`; the digest also normalises list ages and one renamed advice line. 775 rows per head, 2,325 over three heads, would change |

## Things you should know before deciding

1. **The C3 rule and L3 conflict.** Running the C3 rule again on the unchanged model lowers the threshold to 0.640 and raises false alarms on bare Tranco domains from 86 to 97 of 2,033 (+0.54 points). That alone breaks L3 (0.5). The rule spends up to 5%, while the shipped setup now uses 4.17%.
2. **The link lists changed after D63 and the manifest does not show it.** The Tranco, OpenPhish and IP files were rewritten on 26 December at 04:59, but `manifest.json` still has the hashes and dates of 20 December. `src/update_link_lists.py` writes the manifest last, so an interrupted run leaves it stale (inference). The app then shows a wrong list age. Not fixed here.
   **Update:** the stale manifest was fixed on master on 26 December, and later list updates may move Link check numbers by a few rows.
3. **Reproduction.** All 16 URL head counts equal `reports/url_www_v1.md`. The Link check is equal in 9 of 16 cells and 2 to 4 rows lower in the other 7, all on Tranco. The code between the two runs differs only by D63 itself. The Tranco list decides which domains are in the top 10,000, and 208 of the 2,033 domains crossed that line between 5 October and now, so a few crossing in six days fits. The 20 December file is gone, so I could not name the exact domains.
4. **OpenPhish and URLhaus are smaller here than in D63.** 25 and 156 of their rows belong to the public TEST split, so they were dropped: 275 and 844 rows instead of 300 and 1,000.
5. **"Labels never used in training" is already untrue.** Of the 16 labels, only `netbanking.` and `student.` start no training row at all. `en.`, `news.` and `blog.` start 151 good rows, and `mail.` starts 71 bad ones.
6. **Some of the "good" rows may not be good.** `103.ip-144-217-81.net` and `web10016.vs.netbenefit.co.uk` look like server names, and `the-borgias.c0sm.org` looks odd. Judged by eye from the string only (inference). No label was changed.
7. **Training rows with a stray quote mark.** 10 good and 138 bad training hosts start with a quote mark, and 33 of the bad ones read `'www.`, so www stripping misses them. Any retrain should clean this in both classes.

## Step 3: where real good subdomain addresses could come from

Everything about b) to e) that is not on this Mac is from general knowledge and **UNVERIFIED**.

| Source | Licence | Usable rows | Real websites or machines? | Risk of bad entries |
|---|---|---|---|---|
| a) Good rows already in `urls.csv` | already in use | **0 new.** 3,470 are already in training. Another 717 were dropped as domain_conflict, 537 of them on listed platforms (400 on blogspot.com). Each of their domains has a bad row, so the first filter removes all of them | websites | n/a |
| b) Tranco list with subdomains | none stated for the list; its parts are non-commercial (local manifest) | UNVERIFIED: up to 1M names; many would fail a machine-host filter. The file on this Mac has registered domains only | mixed: partly built from DNS traffic | low to medium |
| c) **Chrome UX Report (CrUX)** | CC BY-SA 4.0 (local manifest; to be checked) | UNVERIFIED: 1M or more website origins, far more than needed. A per-country list for India may exist | **websites that people opened in Chrome** | low, not zero: popular piracy, adult and some scam sites |
| d) Cisco Umbrella top 1M | free to use (local manifest); exact terms UNVERIFIED | UNVERIFIED: 1M DNS names, few usable | mostly machines (telemetry, CDN, API) | medium: malware domains get DNS traffic too |
| e) Common Crawl index (`tools/build_fresh_url_eval.py` already queries it) | Common Crawl terms; to be checked | UNVERIFIED: large, slow to query | websites | medium: anything crawled |

**Proposed source: CrUX**, because its entries are web pages opened by people, which is what users paste.

**Proposed filters, in this order**

1. **Split rule first.** Keep only registered domains whose hash bucket (`build_urls.py`) is below 80. No validation or TEST domain can enter, and TEST rows never need to be read.
2. **No known-bad domain.** Drop any registered domain with a bad row in `urls.csv` or an entry in the local OpenPhish or URLhaus lists.
3. **No shared platforms.** Drop free hosting, site builders, shorteners, user-content and dynamic-DNS domains (`platforms.py`), plus every private-section entry of the bundled Public Suffix List. A good row on such a platform would teach the model to trust scam pages hosted there. `platforms.py` alone is not enough: `gotdns.ch` and `cpanel.site` are in the bad data and only the Public Suffix List knows them. `wasmer.app`, `myddns.me`, `cloud-ip.cc` and `on-forge.com` are on neither list, so stage 2 also needs a hand check of the domains with the most different subdomains.
4. **No machine hosts, by name only.** CrUX removes most of them. Also drop fixed service labels (`ns1`, `mx`, `smtp`, `vpn`, `edge`). **Do not** filter by digits or random look: that would leave only tidy good hosts and teach "digits = bad" even more strongly.
5. **Hold out the 16 test labels.** Drop every added row that has one of them anywhere left of the domain.
6. **Caps.** At most 2 rows per registered domain, 2% of the added rows per first label, and 45% on .com. Today six domains supply 22.7% of the good subdomain rows (yahoo.com alone 8.0%).
7. **An India quota.** At least 10% of the added rows on `.in`, if the source has them.

On the local Tranco list, filters 1 to 3 (without the extra Public Suffix entries) keep 798,663 of 1,000,000 domains, so supply is not the constraint.

**How many rows.** 4,500 added rows bring the good class to 22.1% with a subdomain, the share inside ealvaradob alone. 14,500 bring it to 39.1%, the same as the bad class (39.2%). The good share of training rows goes from 68.8% to 71.6% or 76.3%; `class_weight="balanced"` offsets that. The effect on endings is in the last tables and assumes CrUX looks like Tranco (inference); quotas 6 and 7 would change it.

## Step 4: options

| | A) Retrain, more real good rows | B) A plus two features | C) Rule in the Link check | D) Leave it |
|---|---|---|---|---|
| What changes | model file, both thresholds, www stripping in training | A plus `sub_len` (length of the subdomain part) and `sub_first_label_is_common` (first label is on a fixed list of ordinary words) | a flag from the URL head alone is dropped when the domain is in the Tranco top 100,000 and not a known platform | nothing |
| Expected gain | fewer false alarms on endings without good examples; little on .com (inference) | little more than A: `sub_len` ranks 0.708 alone but `host_len` already gives 0.733; the word list covers only 16.5% of good rows (6.0% of bad) | Link check on real good subdomain addresses 54 to 29 of 437 (-5.7 points); URL head unchanged, so L1 fails for it | none |
| Expected loss | some detection on bad subdomain addresses. Size unknown without training | as A | ealvaradob -0.7 points, **OpenPhish -3.6 (breaks L4)**, OpenPhish with a subdomain -5.4 | none |
| Abuse | use a subdomain on an ending that now looks normal | name the host `mail.` or keep the label short: free and instant | host the scam on a popular platform we do not list; 6 of the 10 lost OpenPhish rows are on `wasmer.app` | today's gap stays: drop the subdomain (D62) |
| Locked tests | all 2,325 golden rows by hash; at most 53 of the 378 contract inputs hold a link the head scores, so few can change beyond the hash; CT08 only if a level or reason moves; the 0.662 checks; 96 hashes in one frontend fixture | same | no hash change; golden and link-check rows with such a link | 0 |
| Undo | one switch, old file untouched | same, plus feature code | one switch | n/a |

C's gain on the Tranco rows is not shown because it would be circular: those rows come from the Tranco list.

**Why adding "mail." to bare Tranco domains in training would prove nothing.** The features see little more than length, label count and letter mix. A model trained on `mail.` + Tranco learns "Tranco-shaped name plus one short label = good". Testing it with `mail.`, or any label of similar length, on other Tranco domains asks the same question again. The score would look excellent and say nothing about real subdomains or real scams. If synthetic rows are ever used, the test labels must not appear in them, and real addresses (L1, L5) must decide.

**Confidence and what would change my mind**

- About 75% sure that missing data explains the errors outside the seven endings; about 60% sure that A is worth a stage 2.
- I would switch to D if CrUX cannot supply about 300 `.in` rows and 4,500 rows in total after the filters, if L2 must hold for `support.` and `netbanking.`, or if you plan to start the full-URL model (D8) soon, since it would replace this head.
- I would switch to C if platform coverage were much better and you accepted a fix for the Link check only.
- **How much it matters.** Since D45 the URL head alone cannot raise an English message of three or more words. The benefit is mainly for links checked on their own, where the harm today is a false "Suspicious", never "Likely scam".

## Step 5: plan for the later stages

**5.1 Choosing without peeking.** Use five folds inside the training split, grouped by registered domain. Each candidate scores every training row while that row's domain is held out. Variants and thresholds are chosen on those scores, on the **original** ealvaradob and Tranco rows only, so the added rows cannot flatter the result. A control (today's recipe, no added rows, www. stripped) goes through the same folds; it separates the effect of the data from the effect of retraining and cannot ship. Validation is used once, for pass or fail.

**Validation is not fresh.** It chose 0.662, was used in D62 and D63, and again here. Fresh checks, best first:

1. CrUX rows whose domain falls in the validation bucket (80 to 89), set aside in stage 2 and never trained on (good addresses).
2. An OpenPhish pull made after the candidates are frozen (bad addresses).
3. The three files in `data/fresh/url_eval_v3/`, built for D8. They exist but have no seal file; I did not open them. Using them here would spend them for D8.

**5.2 Candidates, named now**

| Name | Rows added | Features |
|---|---|---|
| K0 (control, cannot ship) | 0 | same 18 |
| K1 | 4,500 | same 18 |
| K2 | 14,500 | same 18 |
| K3 (optional, not recommended) | 4,500 | 18 + the two of option B |

Model settings stay those of `url_head.py`. No tuning.

**5.3 Thresholds.** Flag threshold: the lowest value at which at most 5% of the original good rows are flagged on the held-out fold scores (C3). I recommend 4.2% instead of 5%, see point 1 above. Higher threshold: the `url_head.py` rule, the lowest score on its 300-point grid at which precision reaches 0.95, on the same fold scores.

**5.4 Proving that a golden row changed only because of the hash.** For each of the 2,325 rows, take the new Report, put the old string `hgb-host a8f6d9cc` back into `meta.models.url`, and compute the digest with the existing function. If it equals the digest locked today, the hash is the only change. Every other row is printed in full, before and after, and you read it before anything is recorded. No test, mask or digest function changes. `eval_url_www.py --rows` already captures these Reports.

**5.5 Rollback.** The old file stays at `models/url_head.joblib`, SHA-256 `a8f6d9ccf7db2a23cc4b89c66733351d0672c4d526ce59af039a5e4c4fd1ae76`, and is never overwritten. Stage 2 makes two copies named `url_head_v1_a8f6d9cc.joblib`: one in `models/archive/`, one outside this Mac. A new switch, `SHIELD_URL_MODEL=v1`, restores the old file **and** its thresholds (0.662 / 0.903) together. A permanent rollback must also revert the recorded golden rows.

**5.6 Files per stage**

| Stage | Creates | Changes |
|---|---|---|
| 2 | `src/pull_subdomain_goods.py` and its test, `data/raw/` download (git-ignored), `data/final/url_subdomain_goods_v1.csv` with a SHA-256, a frozen copy of the link lists, the two copies of the old model, the final pre-registration | `data/sources.yaml`, `net.py` allowlist for the one download host |
| 3 | `src/train_url_subdomains.py` and its test, `models/candidates/url_sub_K0.joblib` to `K3`, `reports/url_subdomains_v1.md` | nothing in the app |
| 4, only if all limits pass | `models/url_head_v2.joblib` | `config.py`, `lexical.py`, the golden reviewed file, `tests/test_links_live.py` (L19 names 0.662), `tests/test_pool_url_whatif_v1.py` (three `skipif` marks would **silently skip** tests once the default is not 0.662, so they must pin the old setup instead), `src/eval_url_evasion.py` (asserts 0.662), the frontend fixture, D64, `BUGS.md`, `TODO.md` |

`data/final/urls.csv` is not changed in any stage: the added rows live in their own file.

## What I could not verify

- Sizes, contents and licences of CrUX, Umbrella, Common Crawl and the Tranco subdomain list (no network).
- Which domains moved the Link check counts by 2 to 4 rows (the 20 December Tranco file was overwritten).
- What any retrain would gain or lose: no model was fitted.
- Whether the "good" and "bad" labels of ealvaradob are right.
- `.in`: validation has only 17 Tranco domains on it, too few for a conclusion about Indian sites.

## Method and limits

- Commands (DIR is any folder outside the repo; the first two can run side by side; 71 s, 24 s and 9 s):
  - `SHIELD_LIVE_CHECKS=0 .venv/bin/python src/eval_url_subdomains.py --part links --work DIR`
  - `SHIELD_LIVE_CHECKS=0 .venv/bin/python src/eval_url_subdomains.py --part train --work DIR`
  - `SHIELD_LIVE_CHECKS=0 .venv/bin/python src/eval_url_subdomains.py --part tables --work DIR`
  - `.venv/bin/python -m pytest tests/test_eval_url_subdomains.py`
- 95,631 addresses were scored. For speed, scores are computed in batches and the display-only explanation is skipped. 1,200 random addresses were scored again through the untouched code: 0 differences.
- Two counts in this page came from one-off checks, not the script: 53 of 378 contract inputs with a link the head scores, and 96 model hashes in `frontend/src/lib/__fixtures__/reports.json`.
- The endings' AUROC in 2.2 orders endings by their own bad share in the same rows. It is counting, not a fitted model, and it is optimistic.
- The "price of L1" and option C tables use validation rows. They describe today's setup and chose nothing.
- An audit hook blocked sockets and the protected folders: 0 attempts.
- `src/url_head.py`, `src/url_experiments.py` and `src/build_urls.py` were not run.

## File hashes

| file | SHA-256 | note |
|---|---|---|
| `models/url_head.joblib` | `a8f6d9ccf7db2a23cc4b89c66733351d0672c4d526ce59af039a5e4c4fd1ae76` | same before and after |
| `data/final/urls.csv` | `666e58197439d1f2b78747111646942a27d2e3010365b7db1bcaf23c66269e6c` | same before and after |
| link list `ip2asn` | `54dd2d2a11bdd9847d988b9b5bdcff0c938da2db57a6bcef88c47dbf3c6eeb5b` | file time 2026-12-26T04:59; manifest claims `b881d19d4918...`: **stale** |
| link list `openphish` | `e52859c0388f71d2f7c8d66aa09fbc6b31aafe2b03dd118fc86e55915edb88d7` | file time 2026-12-26T04:59; manifest claims `5226ce3419d4...`: **stale** |
| link list `rdap_bootstrap` | `18cbb40fc575062599a4be8e1fdecd84717cf512cab3b31dfdc785023020926c` | file time 2026-12-26T04:59; manifest agrees |
| link list `shorteners` | `09a674b4fcf37d5e0c15f767451205114e60fafe0ce3e70660e190cb9a878b78` | file time 2026-10-23T05:48; manifest agrees |
| link list `tranco` | `9d7a549ce68a4a437ff522a05c938b1e8013762f87f5ca30fc1f9a8628ca93ab` | file time 2026-12-26T04:59; manifest claims `8b453256869a...`: **stale** |
| link list `urlhaus` | `1c023c3ec1b3956846bc14d9c80f9e8f770e2d65c96265d17ae2373b11831895` | file time 2026-12-17T15:22; manifest agrees |

Blocklist clock pinned to 2026-12-20T13:26:45+00:00 (from the manifest). Thresholds 0.662 / 0.903.

## Tables

Written by `--part tables`.

### Row accounting

| source | label | use | rows |
|---|---|---|---|
| (any) | (not looked at) | dropped: public TEST split | 9302 |
| ealvaradob | benign | dropped: domain with both good and bad rows (domain_conflict) | 1498 |
| ealvaradob | benign | dropped: gambling review pending | 1 |
| ealvaradob | benign | training split (steps 2 and 3) | 15881 |
| ealvaradob | benign | validation split (step 1) | 2162 |
| ealvaradob | gambling_spam | dropped: gambling class, not in this task | 6 |
| ealvaradob | phishing | dropped: domain with both good and bad rows (domain_conflict) | 1601 |
| ealvaradob | phishing | training split (steps 2 and 3) | 14306 |
| ealvaradob | phishing | validation split (step 1) | 1677 |
| openphish | phishing | feed, never trained on (step 1) | 275 |
| tranco | benign | dropped: domain with both good and bad rows (domain_conflict) | 201 |
| tranco | benign | dropped: gambling review pending | 1 |
| tranco | benign | training split (steps 2 and 3) | 15636 |
| tranco | benign | validation split (step 1) | 2033 |
| tranco | gambling_spam | dropped: gambling class, not in this task | 100 |
| urlhaus | malware | feed, never trained on (step 1) | 844 |
| ut1_blp_gambling | gambling_spam | dropped: gambling class, not in this task | 23294 |
| **total** |  |  | 88818 |

| step 1 source | rows | measured | left out | reason |
|---|---|---|---|---|
| Tranco val good | 2033 | 2033 | 0 | - |
| ealvaradob val good | 2162 | 2162 | 0 | - |
| ealvaradob val phishing | 1677 | 1665 | 12 | 12 x not_a_link (the Link check does not read it as an address) |
| OpenPhish (no TEST rows) | 275 | 275 | 0 | - |
| URLhaus (no TEST rows) | 844 | 844 | 0 | - |

### 1.1 Real good addresses

| source | subdomain (www ignored) | registered domains | URL head flagged | Link check flagged |
|---|---|---|---|---|
| Tranco val good | no subdomain | 2033 | 86/2033 = 4.2% [3.4, 5.1] | 77/2033 = 3.8% [3.0, 4.6] |
| Tranco val good | all | 2033 | 86/2033 = 4.2% [3.4, 5.1] | 77/2033 = 3.8% [3.0, 4.6] |
| ealvaradob val good | no subdomain | 960 | 27/1725 = 1.6% [1.0, 2.3] | 30/1725 = 1.7% [1.1, 2.6] |
| ealvaradob val good | one extra label | 182 | 56/405 = 13.8% [8.1, 22.5] | 50/405 = 12.3% [7.2, 20.5] |
| ealvaradob val good | two or more | 13 | 6/32 = 18.8% [5.4, 53.0] | 4/32 = 12.5% [2.3, 38.9] |
| ealvaradob val good | any subdomain | 191 | 62/437 = 14.2% [8.7, 22.8] | 54/437 = 12.4% [7.5, 20.3] |
| ealvaradob val good | all | 1118 | 89/2162 = 4.1% [2.9, 5.7] | 84/2162 = 3.9% [2.7, 5.5] |

### 1.3 Bad addresses

| source | subdomain (www ignored) | registered domains | URL head flagged | Link check flagged |
|---|---|---|---|---|
| ealvaradob val phishing | no subdomain | 976 | 326/1050 = 31.0% [28.1, 33.9] | 329/1050 = 31.3% [28.3, 34.3] |
| ealvaradob val phishing | one extra label | 340 | 321/398 = 80.7% [75.7, 85.3] | 320/398 = 80.4% [75.4, 85.1] |
| ealvaradob val phishing | two or more | 197 | 214/217 = 98.6% [97.1, 100.0] | 214/217 = 98.6% [97.1, 100.0] |
| ealvaradob val phishing | any subdomain | 532 | 535/615 = 87.0% [83.7, 90.0] | 534/615 = 86.8% [83.6, 89.8] |
| ealvaradob val phishing | all | 1504 | 861/1665 = 51.7% [48.8, 54.5] | 863/1665 = 51.8% [48.9, 54.7] |
| OpenPhish (no TEST rows) | no subdomain | 67 | 28/91 = 30.8% [20.2, 43.8] | 48/91 = 52.7% [37.5, 67.1] |
| OpenPhish (no TEST rows) | one extra label | 37 | 153/177 = 86.4% [65.7, 94.3] | 32/177 = 18.1% [7.4, 40.0] |
| OpenPhish (no TEST rows) | two or more | 5 | 7/7 = 100.0% [100.0, 100.0] | 3/7 = 42.9% [9.1, 100.0] |
| OpenPhish (no TEST rows) | any subdomain | 42 | 160/184 = 87.0% [68.7, 94.2] | 35/184 = 19.0% [7.7, 42.0] |
| OpenPhish (no TEST rows) | all | 108 | 188/275 = 68.4% [47.3, 80.8] | 83/275 = 30.2% [18.5, 48.2] |
| URLhaus (no TEST rows) | no subdomain | 430 | 754/820 = 92.0% [84.9, 97.1] | 757/820 = 92.3% [85.4, 97.4] |
| URLhaus (no TEST rows) | one extra label | 10 | 10/20 = 50.0% [18.5, 89.5] | 14/20 = 70.0% [35.3, 100.0] |
| URLhaus (no TEST rows) | two or more | 3 | 4/4 = 100.0% [100.0, 100.0] | 1/4 = 25.0% [0.0, 100.0] |
| URLhaus (no TEST rows) | any subdomain | 13 | 14/24 = 58.3% [29.0, 91.3] | 15/24 = 62.5% [31.8, 90.0] |
| URLhaus (no TEST rows) | all | 442 | 768/844 = 91.0% [83.6, 96.3] | 772/844 = 91.5% [84.3, 96.5] |

IP addresses count as no subdomain: {'ealvaradob val phishing': 30, 'OpenPhish (no TEST rows)': 0, 'URLhaus (no TEST rows)': 725}. Pooled bad addresses with a subdomain:

| set | URL head | Link check |
|---|---|---|
| pooled, all | 1817/2784 = 65.3% [62.1, 68.4] | 1718/2784 = 61.7% [57.8, 65.4] |
| pooled, with subdomain | 709/823 = 86.1% [82.1, 89.5] | 584/823 = 71.0% [59.9, 81.8] |
| pooled, no subdomain | 1108/1961 = 56.5% [52.4, 60.2] | 1134/1961 = 57.8% [54.1, 61.5] |

### 1.2 Real good addresses by popularity of the registered domain (local Tranco list)

| ealvaradob val good | registered domain is | URL head | Link check |
|---|---|---|---|
| no subdomain | top 10k | 0/504 = 0.0% [0.0, 0.0] | 0/504 = 0.0% [0.0, 0.0] |
| no subdomain | 10k to 100k | 1/298 = 0.3% [0.0, 1.2] | 2/298 = 0.7% [0.0, 2.0] |
| no subdomain | 100k to 1M | 2/254 = 0.8% [0.0, 2.1] | 4/254 = 1.6% [0.0, 3.8] |
| no subdomain | in the list, any rank | 3/1056 = 0.3% [0.0, 0.7] | 6/1056 = 0.6% [0.1, 1.3] |
| no subdomain | not in the list | 24/669 = 3.6% [2.2, 5.2] | 24/669 = 3.6% [2.2, 5.2] |
| any subdomain | top 10k | 10/190 = 5.3% [1.8, 11.1] | 0/190 = 0.0% [0.0, 0.0] |
| any subdomain | 10k to 100k | 25/74 = 33.8% [16.9, 49.4] | 26/74 = 35.1% [18.5, 50.7] |
| any subdomain | 100k to 1M | 6/113 = 5.3% [1.2, 22.0] | 7/113 = 6.2% [1.7, 25.0] |
| any subdomain | in the list, any rank | 41/377 = 10.9% [5.6, 19.9] | 33/377 = 8.8% [4.2, 16.5] |
| any subdomain | not in the list | 21/60 = 35.0% [22.4, 49.2] | 21/60 = 35.0% [22.4, 49.2] |

The same split for the SYNTHETIC Tranco addresses (mean of the eight published labels):

| Tranco val domain is | domains | URL head | Link check |
|---|---|---|---|
| top 10k | 956 | 29.4% | 1.1% |
| 10k to 100k | 1021 | 29.4% | 30.0% |
| 100k to 1M | 20 | 48.1% | 48.1% |
| in the list, any rank | 1997 | 29.6% | 16.3% |
| not in the list | 36 | 72.2% | 72.2% |

### 1.4 Synthetic good addresses (label added to a bare good domain)

| label | Tranco, URL head | Tranco, Link check | ealvaradob, URL head | ealvaradob, Link check | reports/url_www_v1.md |
|---|---|---|---|---|---|
| mail. | 588/2033 = 28.9% [26.9, 30.8] | 335/2033 = 16.5% [14.9, 18.1] | 126/1473 = 8.6% [5.5, 13.0] | 121/1473 = 8.2% [5.4, 12.6] | head same; Link check differs, see below |
| blog. | 623/2033 = 30.6% [28.6, 32.6] | 349/2033 = 17.2% [15.5, 18.7] | 133/1473 = 9.0% [6.1, 12.8] | 128/1473 = 8.7% [5.9, 12.5] | head same; Link check differs, see below |
| support. | 1013/2033 = 49.8% [47.6, 52.0] | 574/2033 = 28.2% [26.2, 30.2] | 532/1473 = 36.1% [26.3, 47.8] | 477/1473 = 32.4% [23.7, 43.2] | head same; Link check differs, see below |
| app. | 526/2033 = 25.9% [24.0, 27.8] | 303/2033 = 14.9% [13.5, 16.4] | 94/1473 = 6.4% [4.3, 9.0] | 89/1473 = 6.0% [4.1, 8.5] | same |
| m. | 388/2033 = 19.1% [17.3, 20.8] | 234/2033 = 11.5% [10.1, 12.9] | 56/1473 = 3.8% [2.4, 5.7] | 53/1473 = 3.6% [2.2, 5.4] | head same; Link check differs, see below |
| docs. | 587/2033 = 28.9% [26.9, 30.8] | 334/2033 = 16.4% [14.9, 18.0] | 99/1473 = 6.7% [4.7, 9.3] | 94/1473 = 6.4% [4.4, 8.7] | head same; Link check differs, see below |
| shop. | 602/2033 = 29.6% [27.6, 31.5] | 341/2033 = 16.8% [15.2, 18.4] | 129/1473 = 8.8% [6.0, 12.6] | 124/1473 = 8.4% [5.8, 12.2] | head same; Link check differs, see below |
| news. | 604/2033 = 29.7% [27.7, 31.7] | 348/2033 = 17.1% [15.5, 18.8] | 131/1473 = 8.9% [6.0, 12.7] | 126/1473 = 8.6% [5.8, 12.3] | head same; Link check differs, see below |
| netbanking. | 1423/2033 = 70.0% [68.0, 71.9] | 789/2033 = 38.8% [36.7, 40.9] | 902/1473 = 61.2% [46.5, 74.7] | 709/1473 = 48.1% [35.4, 61.8] | - |
| portal. | 680/2033 = 33.4% [31.3, 35.5] | 388/2033 = 19.1% [17.4, 20.8] | 195/1473 = 13.2% [9.1, 19.3] | 190/1473 = 12.9% [8.9, 18.9] | - |
| student. | 687/2033 = 33.8% [31.7, 35.9] | 399/2033 = 19.6% [17.9, 21.3] | 191/1473 = 13.0% [8.8, 18.7] | 186/1473 = 12.6% [8.6, 18.4] | - |
| results. | 678/2033 = 33.3% [31.3, 35.4] | 388/2033 = 19.1% [17.4, 20.8] | 175/1473 = 11.9% [8.1, 17.5] | 170/1473 = 11.5% [7.8, 17.0] | - |
| careers. | 660/2033 = 32.5% [30.3, 34.5] | 384/2033 = 18.9% [17.2, 20.5] | 193/1473 = 13.1% [9.1, 18.2] | 188/1473 = 12.8% [8.9, 17.8] | - |
| api. | 534/2033 = 26.3% [24.3, 28.1] | 314/2033 = 15.4% [14.0, 17.0] | 91/1473 = 6.2% [4.2, 8.7] | 86/1473 = 5.8% [4.0, 8.2] | - |
| cdn. | 543/2033 = 26.7% [24.7, 28.7] | 317/2033 = 15.6% [14.0, 17.2] | 88/1473 = 6.0% [4.1, 8.4] | 83/1473 = 5.6% [3.9, 7.9] | - |
| en. | 470/2033 = 23.1% [21.3, 24.9] | 272/2033 = 13.4% [12.0, 14.8] | 80/1473 = 5.4% [3.6, 7.8] | 78/1473 = 5.3% [3.5, 7.6] | - |

Reproduction of reports/url_www_v1.md. The URL head reads no list and is equal in all 16 cells:

| label | source | URL head, both | Link check published | Link check here | difference | head flags the Link check drops here |
|---|---|---|---|---|---|---|
| mail. | Tranco val good | 588 | 339 | 335 | -4 | 265 |
| mail. | ealvaradob val good | 126 | 121 | 121 | 0 | 6 |
| blog. | Tranco val good | 623 | 352 | 349 | -3 | 284 |
| blog. | ealvaradob val good | 133 | 128 | 128 | 0 | 6 |
| support. | Tranco val good | 1013 | 578 | 574 | -4 | 447 |
| support. | ealvaradob val good | 532 | 477 | 477 | 0 | 56 |
| app. | Tranco val good | 526 | 303 | 303 | 0 | 236 |
| app. | ealvaradob val good | 94 | 89 | 89 | 0 | 6 |
| m. | Tranco val good | 388 | 237 | 234 | -3 | 168 |
| m. | ealvaradob val good | 56 | 53 | 53 | 0 | 4 |
| docs. | Tranco val good | 587 | 337 | 334 | -3 | 265 |
| docs. | ealvaradob val good | 99 | 94 | 94 | 0 | 6 |
| shop. | Tranco val good | 602 | 343 | 341 | -2 | 273 |
| shop. | ealvaradob val good | 129 | 124 | 124 | 0 | 6 |
| news. | Tranco val good | 604 | 351 | 348 | -3 | 267 |
| news. | ealvaradob val good | 131 | 126 | 126 | 0 | 6 |

Tranco val domains in the top 10,000: 992 on 5 Oct, 956 in the file on disk (122 left, 86 entered).

What each label changes in the model's input (example.com against <label>.example.com; length, label count and entropy always change and are left out):

| label | other features that change |
|---|---|
| mail. | none |
| blog. | none |
| support. | n_suspicious_host 0 -> 1 |
| app. | none |
| m. | none |
| docs. | none |
| shop. | none |
| news. | none |
| netbanking. | longest_label 7 -> 10, n_suspicious_host 0 -> 1 |
| portal. | none |
| student. | none |
| results. | none |
| careers. | none |
| api. | none |
| cdn. | none |
| en. | none |

### 1.5 Evasion: the same labels in front of bad addresses

| source | addresses | detector | n | flagged before | flags lost, mean of 16 labels | flags gained, mean | smallest net change, points | largest net change, points |
|---|---|---|---|---|---|---|---|---|
| ealvaradob val phishing | all with a name | URL head | 1635 | 831 | 13.9 | 328.1 | +10.6 (m.) | +40.9 (netbanking.) |
| ealvaradob val phishing | all with a name | Link check | 1635 | 833 | 13.8 | 320.8 | +10.2 (m.) | +40.2 (netbanking.) |
| ealvaradob val phishing | bare before | URL head | 1020 | 296 | 5.2 | 273.2 | +13.0 (m.) | +58.3 (netbanking.) |
| ealvaradob val phishing | bare before | Link check | 1020 | 299 | 5.2 | 268.4 | +12.6 (m.) | +57.6 (netbanking.) |
| ealvaradob val phishing | had a subdomain | URL head | 615 | 535 | 8.7 | 54.9 | +5.4 (results.) | +12.4 (support.) |
| ealvaradob val phishing | had a subdomain | Link check | 615 | 534 | 8.6 | 52.4 | +5.0 (results.) | +12.2 (support.) |
| OpenPhish (no TEST rows) | all with a name | URL head | 275 | 188 | 0.3 | 41.1 | +5.1 (m.) | +24.7 (netbanking.) |
| OpenPhish (no TEST rows) | all with a name | Link check | 275 | 83 | 0.7 | 30.3 | +4.0 (m.) | +59.3 (support.) |
| OpenPhish (no TEST rows) | bare before | URL head | 91 | 28 | 0.0 | 33.7 | +7.7 (m.) | +57.1 (netbanking.) |
| OpenPhish (no TEST rows) | bare before | Link check | 91 | 48 | 0.6 | 17.2 | +5.5 (m.) | +30.8 (netbanking.) |
| OpenPhish (no TEST rows) | had a subdomain | URL head | 184 | 160 | 0.3 | 7.4 | +2.2 (app.) | +8.7 (netbanking.) |
| OpenPhish (no TEST rows) | had a subdomain | Link check | 184 | 35 | 0.1 | 13.1 | +1.6 (app.) | +73.9 (support.) |
| URLhaus (no TEST rows) | all with a name | URL head | 119 | 43 | 0.0 | 45.2 | +10.1 (en.) | +56.3 (netbanking.) |
| URLhaus (no TEST rows) | all with a name | Link check | 119 | 47 | 6.2 | 40.6 | +0.0 (en.) | +46.2 (netbanking.) |
| URLhaus (no TEST rows) | bare before | URL head | 95 | 29 | 0.0 | 37.9 | +4.2 (en.) | +65.3 (netbanking.) |
| URLhaus (no TEST rows) | bare before | Link check | 95 | 32 | 2.8 | 38.3 | +1.1 (en.) | +62.1 (netbanking.) |
| URLhaus (no TEST rows) | had a subdomain | URL head | 24 | 14 | 0.0 | 7.3 | +12.5 (support.) | +37.5 (blog.) |
| URLhaus (no TEST rows) | had a subdomain | Link check | 24 | 15 | 3.4 | 2.3 | -16.7 (netbanking.) | +4.2 (blog.) |
| pooled | all with a name | URL head | 2029 | 1062 | 14.2 | 414.5 | +11.1 (m.) | +39.6 (netbanking.) |
| pooled | all with a name | Link check | 2029 | 963 | 20.6 | 391.8 | +10.1 (m.) | +37.1 (netbanking.) |
| pooled | bare before | URL head | 1206 | 353 | 5.2 | 344.8 | +14.2 (m.) | +58.8 (netbanking.) |
| pooled | bare before | Link check | 1206 | 379 | 8.6 | 323.9 | +13.4 (m.) | +56.0 (netbanking.) |
| pooled | had a subdomain | URL head | 823 | 709 | 9.0 | 69.7 | +5.6 (results.) | +11.4 (netbanking.) |
| pooled | had a subdomain | Link check | 823 | 584 | 12.0 | 67.8 | +4.0 (results.) | +25.5 (support.) |

Pooled, per label (flags lost / gained, net points):

| label | URL head | Link check |
|---|---|---|
| mail. | 18 / 378 (+17.7) | 24 / 347 (+15.9) |
| blog. | 17 / 397 (+18.7) | 21 / 363 (+16.9) |
| support. | 2 / 667 (+32.8) | 14 / 764 (+37.0) |
| app. | 17 / 321 (+15.0) | 23 / 297 (+13.5) |
| m. | 19 / 245 (+11.1) | 25 / 230 (+10.1) |
| docs. | 14 / 378 (+17.9) | 21 / 362 (+16.8) |
| shop. | 13 / 393 (+18.7) | 19 / 360 (+16.8) |
| news. | 14 / 384 (+18.2) | 21 / 347 (+16.1) |
| netbanking. | 3 / 806 (+39.6) | 10 / 762 (+37.1) |
| portal. | 18 / 431 (+20.4) | 22 / 393 (+18.3) |
| student. | 15 / 429 (+20.4) | 22 / 393 (+18.3) |
| results. | 12 / 429 (+20.6) | 19 / 391 (+18.3) |
| careers. | 10 / 423 (+20.4) | 17 / 385 (+18.1) |
| api. | 18 / 332 (+15.5) | 24 / 301 (+13.7) |
| cdn. | 16 / 339 (+15.9) | 22 / 313 (+14.3) |
| en. | 21 / 280 (+12.8) | 26 / 260 (+11.5) |

### 1.6 The 25 highest-scoring real good hosts with a subdomain

| # | host (www removed) | rows | score | Link check | Tranco rank | features that push the score up most (effect) |
|---|---|---|---|---|---|---|
| 1 | `burbank.los-angeles.ca.foreclosuredatabank.com` | 1 | 0.997 | suspicious | - | subdomain_depth = 3 (+0.113); host_len = 46 (+0.057); host_entropy = 3.96 (+0.029); n_suspicious_host = 1 (+0.004) |
| 2 | `103.ip-144-217-81.net` | 1 | 0.995 | suspicious | - | n_digits = 11 (+0.136); host_len = 21 (+0.015); digit_ratio = 0.52 (+0.013); subdomain_depth = 1 (+0.004) |
| 3 | `lancement2011-2012.eventbrite.com` | 1 | 0.995 | no_warning_signs | 528 | n_digits = 8 (+0.074); host_len = 33 (+0.030); n_hyphens = 1 (+0.004); digit_ratio = 0.24 (+0.003) |
| 4 | `family.zillah.wa-k12.net` | 1 | 0.980 | suspicious | 36092 | subdomain_depth = 2 (+0.182); host_len = 24 (+0.137); reg_label_entropy = 2.58 (+0.021); n_hyphens = 1 (+0.010) |
| 5 | `vincennes.in.house.info` | 1 | 0.975 | suspicious | - | subdomain_depth = 2 (+0.290); tld_code = .info (+0.165); host_len = 23 (+0.012); reg_label_entropy = 2.32 (+0.011) |
| 6 | `web.mta.info` | 1 | 0.963 | suspicious | 13452 | tld_code = .info (+0.933); subdomain_depth = 1 (+0.360); reg_label_len = 3 (+0.071); host_entropy = 3.42 (+0.021) |
| 7 | `galleri.hms-mc.no` | 1 | 0.956 | suspicious | - | subdomain_depth = 1 (+0.090); host_entropy = 3.73 (+0.080); tld_code = (other) (+0.079); n_hyphens = 1 (+0.055) |
| 8 | `en-americas-support.nintendo.com` | 1 | 0.935 | no_warning_signs | 731 | host_len = 32 (+0.554); n_hyphens = 2 (+0.203); host_entropy = 3.83 (+0.075); subdomain_depth = 1 (+0.018) |
| 9 | `the-borgias.c0sm.org` | 1 | 0.929 | suspicious | - | host_len = 20 (+0.324); host_entropy = 3.82 (+0.192); subdomain_depth = 1 (+0.171); n_digits = 1 (+0.138) |
| 10 | `gypbigu.007webs.com` | 1 | 0.921 | suspicious | - | n_digits = 3 (+0.328); subdomain_depth = 1 (+0.099); host_len = 19 (+0.063); n_labels = 3 (+0.053) |
| 11 | `forum-narutoen.oasgames.com` | 1 | 0.918 | suspicious | 72895 | host_len = 27 (+0.523); n_hyphens = 1 (+0.414); reg_label_entropy = 2.50 (+0.145); subdomain_depth = 1 (+0.053) |
| 12 | `ahs1981.talkspot.com` | 1 | 0.902 | suspicious | - | n_digits = 4 (+0.376); host_len = 20 (+0.260); subdomain_depth = 1 (+0.107); digit_ratio = 0.20 (+0.056) |
| 13 | `xbox360.gamespy.com` | 3 | 0.902 | suspicious | 26521 | n_digits = 3 (+0.365); subdomain_depth = 1 (+0.099); host_len = 19 (+0.075); n_labels = 3 (+0.064) |
| 14 | `securebanking.barclaysus.com` | 1 | 0.901 | suspicious | 39119 | n_suspicious_host = 2 (+0.595); host_len = 28 (+0.382); reg_label_entropy = 2.92 (+0.137); longest_label = 13 (+0.053) |
| 15 | `jerewhitehouse.remax-alabama.com` | 1 | 0.898 | suspicious | - | host_len = 32 (+0.399); n_hyphens = 1 (+0.289); reg_label_entropy = 2.65 (+0.080); subdomain_depth = 1 (+0.058) |
| 16 | `edutechwiki.unige.ch` | 1 | 0.897 | no_warning_signs | 6911 | tld_code = (other) (+0.551); host_len = 20 (+0.128); subdomain_depth = 1 (+0.111); n_labels = 3 (+0.085) |
| 17 | `harperwhitehouse.remax-alabama.com` | 1 | 0.896 | suspicious | - | host_len = 34 (+0.434); n_hyphens = 1 (+0.256); reg_label_entropy = 2.65 (+0.080); reg_label_len = 13 (+0.066) |
| 18 | `web10016.vs.netbenefit.co.uk` | 1 | 0.888 | suspicious | 676433 | n_digits = 5 (+0.783); host_len = 28 (+0.612); reg_label_entropy = 2.45 (+0.301); host_entropy = 3.88 (+0.129) |
| 19 | `biphome.spray.se` | 1 | 0.883 | suspicious | 114386 | tld_code = (other) (+0.400); subdomain_depth = 1 (+0.236); host_entropy = 3.50 (+0.158); host_len = 16 (+0.122) |
| 20 | `ftb2codes.darkbb.com` | 1 | 0.870 | suspicious | 135645 | n_digits = 1 (+0.413); host_len = 20 (+0.191); subdomain_depth = 1 (+0.166); n_labels = 3 (+0.046) |
| 21 | `fs1.freecodesource.com` | 1 | 0.866 | suspicious | - | host_len = 22 (+0.442); n_digits = 1 (+0.310); subdomain_depth = 1 (+0.099); n_labels = 3 (+0.046) |
| 22 | `blog.oracle48.nl` | 1 | 0.864 | suspicious | - | subdomain_depth = 1 (+0.284); host_len = 16 (+0.271); n_digits = 2 (+0.224); reg_label_entropy = 3 (+0.167) |
| 23 | `history.navy.mil` | 2 | 0.860 | no_warning_signs | 3031 | tld_code = (other) (+0.391); subdomain_depth = 1 (+0.274); host_entropy = 3.62 (+0.201); host_len = 16 (+0.084) |
| 24 | `personalcomputerneeds.blogspot.ru` | 1 | 0.851 | suspicious | 14394 | tld_code = .ru (+0.417); reg_label_entropy = 2.75 (+0.283); host_len = 33 (+0.273); longest_label = 21 (+0.083) |
| 25 | `springvalley.usd475.org` | 1 | 0.849 | suspicious | - | n_digits = 3 (+0.466); digit_ratio = 0.13 (+0.405); host_len = 23 (+0.339); reg_label_entropy = 2.58 (+0.157) |

### Price of L1 by moving the cut-off alone (no new model)

Good addresses with a subdomain: 14.2% flagged at 0.662. The first cut-off that removes a third is 0.773 (9.4%). If only addresses with a subdomain used that cut-off:

| bad source | with subdomain | AUROC against real good with subdomain | flagged at 0.662 | flagged at 0.773 | loss in this group, points (L5) | loss over the whole source, points (L4) |
|---|---|---|---|---|---|---|
| ealvaradob val phishing | 615 | 0.935 | 87.0% | 83.9% | 3.1 | 1.1 |
| OpenPhish (no TEST rows) | 184 | 0.916 | 87.0% | 82.1% | 4.9 | 3.3 |
| URLhaus (no TEST rows) | 24 | 0.795 | 58.3% | 45.8% | 12.5 | 0.4 |

### The C3 rule on today's scoring

With www. ignored, 0.662 flags 4.17% of the 4195 good validation addresses, not 5%. The same rule run today gives 0.640, and bare Tranco addresses would go from 4.23% to 4.77%.

### Option C on paper: drop a flag that rests on the URL model alone when the registered domain is in the Tranco top N (not a platform)

| addresses | n | Link check flags today | of these, URL model alone | flags dropped, top 100k | flags dropped, top 1M |
|---|---|---|---|---|---|
| ealvaradob val good, with subdomain | 437 | 54 | 52 | 25 (5.7 points) | 31 (7.1 points) |
| ealvaradob val good, no subdomain | 1725 | 30 | 27 | 1 (0.1 points) | 3 (0.2 points) |
| ealvaradob val phishing | 1665 | 863 | 779 | 11 (0.7 points) | 51 (3.1 points) |
| OpenPhish (no TEST rows) | 275 | 83 | 36 | 10 (3.6 points) | 13 (4.7 points) |
| URLhaus (no TEST rows) | 844 | 772 | 14 | 1 (0.1 points) | 5 (0.6 points) |
| ealvaradob val phishing, with subdomain | 615 | 534 | 504 | 11 (1.8 points) | 51 (8.3 points) |
| OpenPhish (no TEST rows), with subdomain | 184 | 35 | 20 | 10 (5.4 points) | 13 (7.1 points) |
| URLhaus (no TEST rows), with subdomain | 24 | 15 | 6 | 1 (4.2 points) | 4 (16.7 points) |

### Where the false alarms sit

The 62 flagged real good rows with a subdomain sit on 47 registered domains; the largest: gamespy.com 7, sun-sentinel.com 4, remax-alabama.com 2, eventbrite.com 2, optusnet.com.au 2, pornstarsblogs.net 2.

| registered domain | real good with subdomain, URL head | same, Link check | Tranco val domains | synthetic, Link check, best label | worst label |
|---|---|---|---|---|---|
| top 10k | 10/190 = 5.3% [1.8, 11.1] | 0/190 = 0.0% [0.0, 0.0] | 956 | 0.9% (app.) | 1.4% (support.) |
| everything else (what a smaller site sees) | 52/247 = 21.1% [11.4, 35.8] | 54/247 = 21.9% [12.0, 37.1] | 1077 | 20.9% (m.) | 72.1% (netbanking.) |

| Tranco val domains on | domains | URL head, bare | URL head, mean of the 14 labels that touch no word list |
|---|---|---|---|
| endings with 50 or more good subdomain rows in training: .ca, .com, .edu, .gov, .net, .org, .uk | 1360 | 0.4% | 12.1% |
| every other ending | 673 | 11.9% | 62.3% |
| .in only | 17 | 17.6% | 30.3% |

Real ealvaradob validation addresses with a subdomain, URL head, by ending:

| ending | good flagged | bad flagged | AUROC | cut-off that removes a third of the good flags here | good flags then | bad flags then |
|---|---|---|---|---|---|---|
| those seven endings | 43/406 = 10.6% [5.8, 18.0] | 139/212 = 65.6% [57.7, 73.2] | 0.849 | 0.775 | 43 -> 28 | 139 -> 124 |
| of which .com | 31/304 = 10.2% [4.7, 19.8] | 112/177 = 63.3% [54.8, 71.8] | 0.813 | 0.775 | 31 -> 20 | 112 -> 99 |
| every other ending | 19/31 = 61.3% [41.4, 78.1] | 396/403 = 98.3% [96.9, 99.3] | 0.962 | 0.768 | 19 -> 12 | 396 -> 392 |

Inside .com only (the ending cannot help), validation rows with a subdomain: AUROC 0.813 (304 good, 177 bad).

Bad rows that option C (top 100k) would let through, by domain: ealvaradob val phishing: gotdns.ch 3, almostmy.com 2, fr.nf 2, uniandes.edu.co 1, 0catch.com 1, myddns.me 1, dynalias.com 1; OpenPhish (no TEST rows): wasmer.app 6, cloud-ip.cc 2, cpanel.site 1, on-forge.com 1; URLhaus (no TEST rows): pipedream.net 1.

### Can the samples carry the limits?

| bad addresses | n | registered domains | URL head: largest drop that still keeps the worst end at 3.0 | Link check: same |
|---|---|---|---|---|
| ealvaradob val phishing | 1665 | 1504 | 1.98 | 1.98 |
| OpenPhish (no TEST rows) | 275 | 108 | 0.73 | 1.09 |
| URLhaus (no TEST rows) | 844 | 442 | 1.30 | 1.30 |
| pooled | 2784 | 2051 | 1.51 | 2.01 |
| bad with subdomain, pooled | 823 | 584 | 1.46 | 1.46 |
| ealvaradob val phishing, with subdomain | 615 | 532 | 1.46 | 1.46 |

If one third of the flagged good rows with a subdomain lost their flag (whole domains at random, 40 draws), the 95% interval of the change would typically be:

| detector | flagged now | registered domains with a flag | typical change, points | typical interval, points |
|---|---|---|---|---|
| URL head | 62 | 47 | -4.8 | -8.5 to -2.4 |
| Link check | 54 | 41 | -4.1 | -8.1 to -1.8 |

### 2.1 Training rows (counting only)

| source | class | subdomain (www ignored) | rows | registered domains |
|---|---|---|---|---|
| ealvaradob | good | no subdomain | 12411 | 7709 |
| ealvaradob | good | one extra label | 3166 | 1199 |
| ealvaradob | good | two or more | 304 | 134 |
| ealvaradob | bad | no subdomain | 8691 | 7917 |
| ealvaradob | bad | one extra label | 3699 | 2660 |
| ealvaradob | bad | two or more | 1916 | 1529 |
| tranco | good | no subdomain | 15636 | 15636 |

With a subdomain: {'good rows': 3470, 'bad rows': 5615, 'good domains': 1267, 'bad domains': 4167}. Domains above 2% of a class: good: yahoo.com 276 rows (8.0%), ietf.org 151 rows (4.4%), wikia.com 113 rows (3.3%), wordpress.com 98 rows (2.8%), genealogy.com 77 rows (2.2%), about.com 72 rows (2.1%); bad: 000webhostapp.com 363 rows (6.5%).

### 2.2 Each feature on its own, training rows with a subdomain

| feature | AUROC, per row | AUROC, each domain counts once | median good | median bad |
|---|---|---|---|---|
| tld_code (endings ordered by their bad share, in-sample) | 0.821 | 0.842 | 0.50 | 0.84 |
| host_len | 0.733 | 0.688 | 18.00 | 25.00 |
| host_entropy | 0.730 | 0.682 | 3.46 | 3.73 |
| longest_label | 0.689 | 0.618 | 8.00 | 11.00 |
| n_digits | 0.678 | 0.637 | 0.00 | 0.00 |
| digit_ratio | 0.676 | 0.635 | 0.00 | 0.00 |
| n_hyphens | 0.659 | 0.634 | 0.00 | 0.00 |
| subdomain_depth | 0.634 | 0.652 | 1.00 | 1.00 |
| reg_label_entropy | 0.632 | 0.565 | 2.32 | 2.72 |
| n_labels | 0.630 | 0.633 | 3.00 | 3.00 |
| reg_label_len | 0.627 | 0.553 | 6.00 | 7.00 |
| n_suspicious_host | 0.564 | 0.569 | 0.00 | 0.00 |
| brand_substr_offsite | 0.550 | 0.548 | 0.00 | 0.00 |
| brand_token_offsite | 0.535 | 0.542 | 0.00 | 0.00 |
| brand_min_dist | 0.485 | 0.484 | 3.00 | 3.00 |
| punycode | 0.501 | 0.501 | 0.00 | 0.00 |
| has_ip | 0.500 | 0.500 | 0.00 | 0.00 |
| non_ascii | 0.500 | 0.500 | 0.00 | 0.00 |

Possible new features on the subdomain part only (no model uses them):

| possible feature | AUROC, per row | AUROC, each domain counts once | median good | median bad |
|---|---|---|---|---|
| sub_len | 0.708 | 0.697 | 7.00 | 12.00 |
| sub_entropy | 0.681 | 0.673 | 2.52 | 3.00 |
| sub_longest_label | 0.654 | 0.632 | 6.00 | 9.00 |
| sub_hyphens | 0.632 | 0.610 | 0.00 | 0.00 |
| sub_digits | 0.585 | 0.561 | 0.00 | 0.00 |
| sub_suspicious_words | 0.559 | 0.560 | 0.00 | 0.00 |
| sub_first_label_is_common | 0.448 | 0.427 | 0.00 | 0.00 |

| ending | good rows | bad rows |
|---|---|---|
| com | 2162 | 2183 |
| cn | 0 | 1154 |
| (other) | 111 | 588 |
| top | 0 | 310 |
| shop | 0 | 171 |
| net | 89 | 152 |
| ci | 0 | 116 |
| xyz | 0 | 110 |
| info | 2 | 79 |
| ru | 33 | 73 |
| icu | 0 | 63 |
| org | 324 | 63 |
| club | 0 | 60 |
| mx | 0 | 55 |

Good rows with a subdomain by ending: [['ca', 88, 10], ['com', 2162, 2183], ['edu', 359, 0], ['gov', 103, 0], ['net', 89, 152], ['org', 324, 63], ['uk', 63, 20]] (ending, good, bad) are the only endings with 50 or more. `.in`: 5 good rows on 4 domains, 24 bad. 127 endings have bad rows with a subdomain and not one good row (2623 bad rows). First label on the common-word list: good 572 of 3470 (16.5%), bad 338 of 5615 (6.0%). Hosts that start with a stray quote mark: {'good rows': 10, 'bad rows': 138, "bad rows starting 'www.": 33}.

### 2.3 Feature twins and shared regions

| question | rows | share |
|---|---|---|
| good rows with an exact bad twin (all 18 features) | 112 | 3.2% |
| bad rows with an exact good twin | 63 | 1.1% |
| good rows with a bad twin on the 15 whole-number features | 1476 | 42.5% |
| good in cells mostly good (bad share < 25%) | 2463 | 71.0% |
| good in mixed cells (25 to 75%) | 839 | 24.2% |
| good in cells mostly bad (> 75%) | 168 | 4.8% |
| good alone in their cell | 58 | 1.7% |
| bad in cells mostly bad (> 75%) | 4581 | 81.6% |
| bad in mixed cells (25 to 75%) | 597 | 10.6% |

| test label | good training rows that start with it | bad training rows that start with it |
|---|---|---|
| mail. | 2 | 71 |
| blog. | 36 | 4 |
| support. | 17 | 12 |
| app. | 0 | 6 |
| m. | 3 | 9 |
| docs. | 10 | 0 |
| shop. | 2 | 1 |
| news. | 40 | 0 |
| netbanking. | 0 | 0 |
| portal. | 8 | 3 |
| student. | 0 | 0 |
| results. | 0 | 1 |
| careers. | 2 | 0 |
| api. | 0 | 7 |
| cdn. | 0 | 1 |
| en. | 75 | 6 |

Most common first labels: good: tools 150, music 77, en 75, genforum 56, cs 49, answers 42, dictionary 41, news 40, movies 38, sports 36, blog 36, espn 34, uk 28, local 26, english 24, itunes 24, web 24, ca 24, names 24, home 23; bad: paypal 157, '9d345009-a-62cb3a1a-s-sites 77, mail 71, amazon 64, secure 52, eki-net 49, etc 47, us 43, rakuten 39, 'www 33, cox 29, service 25, jp 22, allegro 21, aiu 21, apple 20, smbc-card 20, connecct-login 20, sndc-crad-nem-inedx 19, anazno 19.

### 3 Local supply and filters

Good training rows dropped as domain_conflict: {'train rows': 1659, 'with subdomain': 717, 'of these on a listed platform or shortener': 537, 'registered domains': 37, 'largest': [['blogspot.com', 400], ['linkedin.com', 88], ['tripod.com', 72], ['google.com', 48], ['facebook.com', 31], ['tumblr.com', 15], ['webs.com', 7], ['free.fr', 5]]}

Of every 10th entry of the local Tranco list, 100,000 of 100,000 are plain registered domains, so the file on disk holds no usable subdomains.

| filter, in this order | left |
|---|---|
| entries in the local Tranco list | 1000000 |
| split rule: hash bucket below 80 (training) | 799780 |
| no bad row in urls.csv (TEST rows never needed: the split rule already removed their domains) | 799217 |
| not on the local OpenPhish / URLhaus lists | 799153 |
| not a listed platform, shortener or dynamic-DNS domain | 798663 |

Rows to add, arithmetic only (endings of the added rows assumed as in the last row of the next table):

| good rows added | good / bad training rows | good share | good rows with a subdomain | bad rows with a subdomain | good subdomain rows on .com | good subdomain rows on .edu | good subdomain rows on .ru | good subdomain rows on .de | good subdomain rows on .in | good subdomain rows on .top |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 31,517 / 14,306 | 68.8% | 11.0% | 39.2% | 62.3% | 10.3% | 0.9% | 0.6% | 0.1% | 0.0% |
| 4,500 | 36,017 / 14,306 | 71.6% | 22.1% | 39.2% | 50.9% | 4.7% | 2.2% | 2.1% | 0.6% | 0.3% |
| 14,500 | 46,017 / 14,306 | 76.3% | 39.1% | 39.2% | 46.0% | 2.2% | 2.8% | 2.8% | 0.9% | 0.4% |

| share of rows by ending | .com | .org | .net | .ru | .de | .uk | .in | .edu | .gov | .top | .xyz | .shop | .cn |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| training good, all | 61.4% | 6.3% | 5.7% | 1.9% | 1.1% | 1.8% | 0.6% | 2.1% | 1.0% | 0.1% | 0.1% | 0.0% | 0.6% |
| training good, with subdomain | 62.3% | 9.3% | 2.6% | 0.9% | 0.6% | 1.8% | 0.1% | 10.3% | 3.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| training bad, all | 43.1% | 2.2% | 3.3% | 2.0% | 0.6% | 0.8% | 0.9% | 0.0% | 0.0% | 3.2% | 1.8% | 1.5% | 9.4% |
| training bad, with subdomain | 38.9% | 1.1% | 2.7% | 1.3% | 0.2% | 0.4% | 0.4% | 0.0% | 0.0% | 5.5% | 2.0% | 3.0% | 20.5% |
| local Tranco after the filters (proxy for a popular-site list) | 42.1% | 4.1% | 4.5% | 3.2% | 3.3% | 3.6% | 1.0% | 0.3% | 0.2% | 0.5% | 0.8% | 0.5% | 1.2% |

