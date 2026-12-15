# Pre-registration: real-message gate v2 (phone_4), D31 item 3

Written and committed on 2026-12-10, before `phone_4.xml` was run through intake and before any score on it existed.

Amended on 2026-12-10, also before any intake or score: definition 5 (non-English messages). The pre-registered text itself is unchanged.

Amended on 2026-12-11, before any freeze or score: the test set is 400 template groups of the batch, not the whole batch (last section).

Amended on 2026-12-12, before any freeze or score: a false-alarm-only gate, with no scam minimum and no recall criterion (the section after the order file line).

## Pre-registered text

- Batch: phone_4 (owner's consent note kept privately, dated before intake). Masked at intake; grouped by template; stored only under data/real/ on the Mac. Any message whose hash or near-duplicate group overlaps real_test_v1.csv, pool.csv or any training file is dropped before scoring.
- Minimum to run: 300 genuine and 30 scam template groups (English). Below that, top up with new consented messages; no score is computed before the minimum is met.
- Labels: owner labels every message before scoring. Scam = tries to take money, credentials or data by deception; promotional spam and genuine alerts are not scam. Unsure = excluded before scoring. The labelled file is frozen by SHA-256 before scoring. Single annotator unless a second labeller's kappa on 100 random messages is added before scoring.
- Scoring: full app pipeline (analyse + to_report) with SHIELD_LIVE_CHECKS=0, once with the default head (RoBERTa) and once with SHIELD_TEXT_HEAD=muril, in one run. Flagged = Suspicious or Likely scam. Promotional = not flagged. Can't judge (non-English) excluded from the primary numbers, its count reported. Unit = message, with 95% intervals by bootstrap over template groups; group-level numbers reported too.
- Decision: RoBERTa stays the default only if (a) its false-alarm rate on genuine messages is at most MuRIL's + 2.0 percentage points and (b) its scam recall is at least MuRIL's - 5.0 percentage points. Otherwise the default rolls back to MuRIL, recorded as a new decision.
- Health floors (report-only, do not change the default): false-alarm rate <= 20%, scam recall >= 85%. If the default misses either floor, the app is recorded as not yet reliable on real phone messages, and training on real genuine messages (splits-v3 POOL) becomes the next work item.
- One run, one line in reports/real_gate_ledger.md. No threshold, rule or model change after any number is seen. A crash before any metric is printed may be rerun and is logged.

## Frozen artefacts

Code base: commit `e43662c` (D51). `src/real_gate_v2.py --final` checks these hashes and refuses to score if one differs.

| artefact | path | SHA-256 |
|---|---|---|
| RoBERTa weights | `models/finetune/roberta_len128_b64_20261117T121457883495Z/model/model.safetensors` | `e3df7bfdc468b7cbed68df1ab5be650c5f7f3af389a497f28aad150fff02bb21` |
| RoBERTa calibration and cut-offs | `models/finetune/roberta_len128_b64_20261117T121457883495Z/shield_meta.json` | `71f717b97e7d680c431159401c4917da3d8cc325dcadab4fb936a79ec5934ab9` |
| MuRIL weights | `models/finetune/muril_len128_20261021T135255Z/model/model.safetensors` | `fc3bdaf17cbb11483daa33745d1a01b766aed1c7a5ddc3f81b54f321201c8cf9` |
| MuRIL calibration and cut-offs | `models/finetune/muril_len128_20261021T135255Z/shield_meta.json` | `b3fc51aeabda9d76c03894d4c866a2215b503de0c97e1073a1b3e4c15d02586a` |
| URL head | `models/url_head.joblib` | `a8f6d9ccf7db2a23cc4b89c66733351d0672c4d526ce59af039a5e4c4fd1ae76` |

The batch file, the reference files used for the overlap drop and the labelled file are hashed by intake and by `--freeze` into `data/real/real_gate_v2_manifest.json`; the labelled file's hash is also written to the ledger.

## Definitions fixed with this pre-registration

These settle points the text above leaves open; definition 5 also widens one of its exclusions. All were fixed before intake.

1. **Rows.** Received SMS of 10 characters or more. Exact duplicates (after masking) count once and each template group keeps at most 3 messages, as in `real_test_v1.csv`.
2. **Overlap drop.** The whole template group is dropped if any of its messages matches: a template key of a `real_test_v1.csv` or `pool.csv` group, or an exact or near-duplicate (`src/neardup.py`) of a row of `real_test_v1.csv`, of any CSV with a `text` column under `data/collected/` (which holds `pool.csv`), or of any such CSV in `data/final/`.
3. **Text scored.** The intake-masked text, as in v1. The app's own PII masks are applied on top, as for any input.
4. **English.** The app's language detector returns `en`. The minimum counts template groups holding at least one English message with that label; unsure messages count for neither.
5. **Primary numbers and the a/b decision** (amended). Only labelled (not unsure) English messages, as in definition 4. Every other message is excluded, whatever its verdict: this replaces "Can't judge (non-English) excluded" above, so a non-English message that a rule or link check flags is excluded too. "Non-English" is any detector result other than `en`, including `unknown` (no letters, such as a bare link or only digits). The excluded messages are reported in a separate table by language and true label: the count, and how many each head flagged. An English message with Can't judge (for example, too little text) stays in and counts as not flagged.
6. **Decision arithmetic.** (a) and (b) compare unrounded message-level point estimates; equality passes. Intervals do not enter the decision.
7. **Intervals.** Percentile bootstrap, 2,000 resamples of template groups, seed 0.
8. **Group-level numbers.** Each template group weighs 1: the mean, over groups with a genuine (or scam) message, of the share of those messages flagged.
9. **Health floors** are read for the head that is the default after the decision, and shown for both.
10. **App settings.** The defaults of the code. The run refuses if a `SHIELD_*` variable that changes a verdict is set, or if `src/` has uncommitted changes. The link lists on disk are used as they are; no network call is made.

## Amendment of 2026-12-11: the TEST is 400 template groups, the rest is training material

Decided by the owner on 2026-12-11. Written before the batch was frozen: **nothing has been scored** and the gate ledger has no line. The decision rule, the minimums and the floors above are unchanged. Where the text or definitions above treat the whole labelled batch as the test set, this section replaces them.

11. **One fixed order.** `src/real_gate_v2.py --make-order` orders all English template groups (definition 4: a group with at least one English message) once, with seed `20261211`. The groups are put into strata by three label-independent features: the sheet's `label_priority` bucket, the group's most common `sender_kind` and its keyword bucket (`intake_real.kw_bucket`). Each stratum is shuffled with the seed and the strata are interleaved in proportion to their size, so any start of the order holds each stratum in about its share. (The batch intake gives every row `label_priority` 1, so that feature separates nothing.) The order file `data/real/gate_order_v2.txt` holds group ids only. The command appends its SHA-256 at the end of this file, which is committed again before the freeze.
12. **TEST.** The shortest start of the order that holds 400 groups with an English message labelled genuine or scam, among them at least 300 genuine and 30 scam groups (definition 4). Every group in that start must have every message labelled; no group is skipped over. If a minimum is not met at 400, the owner labels the next groups down the same order until both are met, and all of them are in the TEST. If the whole order holds fewer than 400 such groups, the TEST is the whole order. Nothing else changes the TEST except rule 15.
13. **Unsure.** Unsure messages are never scored. A group with no English message labelled genuine or scam counts towards neither the 400 nor the minimums, so the next group in order takes its place; its rows stay in the TEST file marked `unsure` and are never training material.
14. **POOL.** Every other labelled group goes to `data/collected/phones/pool_v2.csv` (genuine and scam messages only). Groups with an unlabelled message go to `data/real/label_later_v2.csv`, to be labelled later and used for training only. A group with no English message is not in the order and belongs to the POOL.
15. **Near-duplicates.** No template group is on both sides. A group outside the TEST with a near-duplicate of a TEST message (`src/neardup.py` on the masked text, with links replaced and with digits collapsed) is moved whole into the TEST, repeatedly until no such group is left, and must then be labelled. This applies to a group without English too. The two sides are checked again with a seed the move did not use; the freeze stops if a pair is left.
16. **Fixed membership.** A group that appears after the order was written (a later top-up, or a group that becomes English after a name edit) is never in the TEST. A group no longer in the batch when it is taken in again (a name-review DROP, or the overlap rule) is skipped. If the order is used up before the minimums are met, nothing is frozen; a top-up then needs a further dated amendment, committed before the freeze.
17. **Hashes.** `--freeze` records the SHA-256 of the TEST file, the label sheet, the order file, `pool_v2.csv` and this pre-registration in `data/real/real_gate_v2_manifest.json`; `--final` refuses if the TEST file, the sheet, the order file or this file differs.

Order file `data/real/gate_order_v2.txt`: 874 group ids, seed 20261211, SHA-256 `8d254e6b8758a5431f871ba6eb54e47d5640904b5c1776ac48d877ceeae757ad`.

## Amendment of 2026-12-12: a false-alarm-only gate

Decided by the owner on 2026-12-12, from label counts only. Written and committed before any freeze: **nothing has been scored**, no score of either head on this batch has been seen, and the gate ledger has no line. This section replaces the parts of the text above that it names; everything it does not name is unchanged.

18. **What was seen (counts only).** `--size-check` showed 874 English template groups in the fixed order, labelled without a gap down to position 415. The TEST so far holds 414 groups: genuine 410 (minimum 300, met) and scam 4 (minimum 30, not met). More labelling cannot fix this. The scam templates were removed by the overlap drop before labelling, because `real_test_v1.csv`, the pool or the training files already contain them (778 messages overlapped the pool, 472 overlapped `real_test_v1.csv`, 7 overlapped training files). The batch holds 1,168 registered-header SMS, 22 phone-number SMS and 16 short-code SMS (1,206 messages). The phone-number messages are almost all missed-call reminders, which collapse into a few template groups, so recall on real phone messages cannot be measured with 4 scam groups.
19. **Minimums.** The scam minimum of 30 template groups is dropped for this run: `MIN_SCAM_GROUPS` is 0 for `--size-check` and `--freeze`. The genuine minimum stays at 300 English template groups. This replaces the scam minimum in "Minimum to run" and in rule 12.
20. **TEST.** Unchanged: the first 400 groups of the fixed order that are labelled (the shortest start that also holds 300 genuine groups), plus the near-duplicate rule 15, as written.
21. **Recall is not measured by this gate.** The report says "recall not measured" and shows the scam-template-group count only as a count: no recall, precision or F1 number, no scam row in any table, and no recall in the ledger line or on screen. (If a TEST ever held 30 or more English scam template groups, the report would print recall as report-only, never in the decision.)
22. **The only decision rule.** RoBERTa stays the default if its false-alarm rate on genuine messages is at most MuRIL's + 2.0 percentage points. Otherwise the default rolls back to MuRIL, recorded as a new decision. This replaces "Decision" (a) and (b) in the pre-registered text and definition 6: equality at the margin passes, the comparison uses unrounded message-level point estimates, and intervals do not enter the decision. The old recall criterion (MuRIL - 5.0 pp) is dropped for this run.
23. **Report.** For both heads: the false-alarm rate with a 95% interval (percentile bootstrap over template groups, as in definition 7), and the paired difference RoBERTa minus MuRIL with its interval, from the same resamples. The decision text follows only rule 22.
24. **Health floors.** The 20% false-alarm floor stays report-only (definition 9). The 85% recall floor is not evaluated while recall is not measured.
25. **Limitation, stated in the report.** Dropping the recall criterion means a head could pass this gate by missing scams. Recall evidence for RoBERTa remains the pre-registered public test (`reports/roberta_test_v1.md`) and the leave-one-source-out fold (D31 item 2); this gate adds none.
26. **Scope, stated in the report.** The TEST is about 97% registered-header SMS (1,168 of the 1,206 messages in the batch; 22 from phone numbers, 16 from short codes). The false-alarm result therefore describes registered-sender SMS and says nothing about scams sent from ordinary phone numbers. The report prints the sender-kind counts of the scored messages.
27. **Guards unchanged.** One run and one ledger line (written before scoring), hash checks of the TEST file, the label sheet, the order file and this file, this file committed before the freeze and unedited after it, no uncommitted change under `src/`, no `SHIELD_*` override, offline scoring with both heads through the app, and the frozen model hashes above.
