# Pre-registration: URL-head what-if on the real phone pool (v1, report-only)

Written 2026-12-16, before `data/collected/phones/pool.csv` was opened or hashed for this experiment. Nothing here ships. No app source, config default, model, test or decision log changes. The what-if settings exist only inside the experiment process.

## 1. Question

If the URL head were allowed to flag more messages, how would the router's recall, false-alarm rate and F1 change on the pool?

## 2. What the URL head can and cannot do in the shipped router

"Flagged" means Suspicious or Likely scam.

**Which links it reads.** Up to 10 links are taken from the first 20,000 characters. The URL model reads only the host name, not the path or query. It does not rate two kinds of link:

- **Link shorteners:** always "can't verify", no level.
- **Free-hosting sites:** rated by a fixed rule (brand or scam word in the subdomain gives Suspicious, otherwise no level).

**Its own limits.**

- A score of 0.662 or more gives the link Suspicious (C3). 0.903 or more would give Likely scam.
- **C2:** with no link-check red flag, a model-rated link stops at Suspicious. This changes Likely scam to Suspicious, so it never changes whether a message is flagged.

**How it combines with the text head.** The message level is the higher of the text level and the link level. If both are at least Suspicious, the message is Likely scam.

**D45 fix 1.** If the text head read the message and found nothing, a link rated only by the URL model (no red flag, no gambling hit) is set back to no warning.

**What follows from this.** For an English message with 3 or more words besides its links, the URL model cannot change whether the message is flagged:

- text head Suspicious or higher: the message is already flagged (the link can only raise it to Likely scam);
- text head clean: D45 removes the link's rating.

So today the URL model alone adds flags only where the text head does not read the message: a bare link (fewer than 3 words), or a non-English message. Lowering the URL threshold while D45 stays on could not change the flag for any other message.

**Link checks are different from the URL model.** A red flag (scam list, look-alike brand, look-alike letters, raw IP, a brand's exact name on a wrong domain) raises the link on its own, is not suppressed by D45, and is not capped by C2. With `live=False`, the Safe Browsing, registration-age, certificate and shared-server checks do not run. A known brand or top-site link can be set back to no warning (D23 P1 / P2) when the message has no hard-risk signal. A gambling link floors the message at Suspicious. None of these are changed by any setting.

## 3. Settings (fixed now, three in total, one run each)

| setting | D45 fix 1 | URL-model flag threshold | everything else |
|---|---|---|---|
| S0 | on | 0.662 | shipped router |
| S1 | **off** | 0.662 | as S0 |
| S2 | **off** | **0.537** | as S0 |

- **Shipped router:** RoBERTa head (default), `live=False`, no sender passed, C2 cap on, high URL threshold 0.903, English-only guard, investment rules, folding, exact-brand rule, safety cap off.
- **S1** replaces `router.overrule_url_model` with a function that does nothing.
- **S2** is S1 plus `url_model.t_flag = url_model.t_bundle` (asserted to equal 0.537).

**Evidence for the thresholds (public URL data only, no pool data).**

- 0.662 is the lowest threshold with at most 5% of benign URLs flagged on the URL head's own validation split (C3: 4.97%). `reports/url_full_gates_v3.md`, val: benign flagged 4.3% (Tranco) and 5.6% (ealvaradob), phishing recall 53.7%.
- 0.537 is the value stored in the model file (val max-F1) and shipped before C3. It flags about 9.4% of benign URLs on that validation split (C3). `reports/url_experiments.md`, val: benign flagged 7.6% (Tranco) and 11.1% (ealvaradob), phishing recall 62.4%.

So S2's stated benign flag rate is about 9.4% of public validation URLs, against about 5% today. No new threshold was computed or searched for. The public data is web URLs, not links from Indian SMS, so these rates need not hold on the pool.

## 4. What was already known about the pool before this file

Stated so the reader can judge it. The settings follow from the router code (section 2) and the public data (section 3), not from these numbers.

- Text head alone (`reports/pool_cv_roberta_v1.md`, A0): 41 of 87 scams and 95 of 898 genuine messages flagged; recall 0.471, false alarms 0.106, F1 0.368.
- `reports/pool_counterfactual_v1.md` (MuRIL run, an older router): a link rated Suspicious or higher on 5 of 87 scams and 42 of 898 genuine messages.

If those link counts still roughly hold, S1 can add at most about 5 scams and about 42 false alarms, so **S1 is expected to come out "not shown"**. S2 has not been measured in any form.

## 5. Data and guards

- **Pool:** `data/collected/phones/pool.csv`, 985 rows, 87 scam, 580 recorded groups, 579 merged groups. SHA-256 must equal `6738b16b5c5220dc24ee36a085a61e40cd38b7fbf26fecdb87e59770c3425ff9`, checked before the rows are parsed. Anything else: stop.
- **Groups:** the merged groups and composition checks of `src/pool_cv_roberta_v1.py` (`check_cohort`), imported, not rewritten.
- **`data/real/`:** never read, listed or hashed. `realguard` is **not** called, because it opens the real-test file. Separation from that set rests on the freeze design recorded in `CLAUDE.md` (no shared template group or near-duplicate).
- **Offline:** `live=False`, HuggingFace offline, links are handled as strings and never opened. The process blocks network connections and name lookups, and any file open under `data/real/`, and counts attempts (must be 0).
- **Frozen code and models:** `src/shield`, `src/textprep.py`, `src/url_features.py`, `src/pii.py` unchanged from `2e4c1fb`. URL model SHA-256 `a8f6d9ccf7db2a23cc4b89c66733351d0672c4d526ce59af039a5e4c4fd1ae76`. Text bundle: the RoBERTa default, its version string recorded in the report. CPU scoring.
- **Link lists:** as on disk, not updated (manifest SHA-256 `1a981a0d3f8ccafaa184cfe7bef922c51cf46f9ddeb1d94b16322aba97ab0713`). URLhaus is already more than 7 days old, so the app treats it as out of date; OpenPhish becomes so after 2026-12-18 14:21 UTC. The report records which lists were used. All three settings use the same lists in the same process.
- **Text head:** each message is scored once and the score is reused, so S0, S1 and S2 differ only on the link side.

## 6. Harness checks for S0 (run before S1 or S2 is computed)

The requested comparison with the pool diagnosis is **not possible**: `reports/pool_diagnosis_v1.md` covers the MuRIL and TF-IDF heads on an older router, not the current default. These checks replace it:

1. **Row by row against the committed RoBERTa pool run.** For every message the router sends to the text head, its score differs from the stored A0 score (`data/collected/phones/experiments/pool_cv_roberta_v1/a0_scores.json`) by at most 0.002, and "text level is Suspicious or higher" disagrees with "A0 score ≥ 0.4163" on at most 3 rows.
2. **Aggregate band** (wide, to catch harness errors only): S0 recall between 0.39 and 0.60, S0 false-alarm rate between 0.05 and 0.18. The router differs from the text head alone because rules and links add flags and non-English messages skip the text head.
3. **Monotonic:** every message flagged in S0 is flagged in S1, and every message flagged in S1 is flagged in S2.

A failed check stops the run, with no report of S1 or S2. Any rerun needs the owner's OK.

## 7. What is reported (counts and rates only)

No message text, sender, URL, domain or group identifier.

**Link headroom (first).** A message "has a link" if the app's own extraction finds one. Separately for scam and genuine:

- messages with at least one link;
- of those, flagged in S0 by the text head;
- of those, not flagged by the text head but flagged by a rule (OTP / PIN, PIN-to-receive, investment, shop or job);
- of those, flagged only from the link side (red flag, gambling, free-hosting rule or URL model);
- of those, not flagged in S0, split by the kind of link: URL-model link scoring 0.662 or more, 0.537 to 0.662, below 0.537, shortener, free hosting. A message with several links counts once, in the first of these that applies.

**Link association of S0 false alarms,** using the definition of `reports/pool_diagnosis_v1.md`: co-occurrence with a link rated Suspicious or higher, and / or with adverse rule evidence.

**Main metrics** for S0, S1, S2 (flagged = Suspicious or Likely scam): TP, FP, TN, FN, recall, false-alarm rate, precision, F1.

**Secondary:** recall and false-alarm rate counting Likely scam only. S1 cannot change these (a clean text head plus a capped link gives Suspicious at most).

**Intervals:** paired whole-group bootstrap over the merged groups, 2,000 draws, seed 20261110, percentile 2.5 / 97.5, for each setting and for S1 − S0 and S2 − S0. Undefined draws are skipped and counted.

**Newly flagged messages.** For S1 and S2 against S0: how many are new, how many of them are scams, and their precision. Adding flags raises F1 only if the precision of the added flags is above S0's F1 / 2 (S0 as measured in this run), so the two are printed side by side.

## 8. Decision rule (fixed now)

A setting is **"worth a fresh-batch test"** only if all three hold:

1. the lower bound of the paired F1 difference (setting − S0) is above 0;
2. recall (point estimate) is not below S0's;
3. the false-alarm rate (point estimate) rises by at most 0.05.

Otherwise it is **"not shown"**. Condition 2 holds automatically, because the settings only add flags; conditions 1 and 3 decide.

## 9. What this cannot show

- Nothing about new phones, or about scams that are not in the pool. 87 scams, one annotator, and a pool that earlier analyses have already seen.
- Nothing about live link checks (domain age, Safe Browsing), shortener destinations, or the lists as they were when each message arrived.
- Nothing about a full-URL model (D8). It only shows what the current host-only model adds when its limits are removed. A better model could score differently.
- No shipping decision. "Worth a fresh-batch test" means only that.

## 10. Order of work

1. Commit this file.
2. Owner's OK.
3. Commit `src/pool_url_whatif_v1.py` and `tests/test_pool_url_whatif_v1.py` (invented rows only).
4. One run. Log the time of first pool access before the file is opened. Per-row results stay in the git-ignored `data/collected/phones/experiments/pool_url_whatif_v1/`; a completion marker there refuses a second run.
5. Write and commit `reports/pool_url_whatif_v1.md`.
