# RoBERTa integration proposal (PROPOSAL ONLY, nothing applied)

Authority: preparation only. No file under `models/`, `src/shield/`, `config`, `tests/`, `frontend/`, `docs/` or `data/` was changed. Per `AGENTS.md` rule 10, every file named below is protected: **a later task must say so explicitly before any of it is edited.** Master is frozen as `demo-v1` on 18 Nov; none of this is for before the 20 Nov demo.

Numbers labelled *validation (development)* come from the corrected-label validation split that already selected the epoch and the saved cut-offs. Numbers labelled *lock impact* come from the hand-written illustrative demo and chip messages, measured on this Mac, CPU, offline; they show which locks would move and say nothing about accuracy.

## 1. Recommendation in one paragraph

Do **not** replace MuRIL with RoBERTa. If the owner wants RoBERTa in the app after the demo, add it as an **opt-in third head that serves English messages only** (`detect_lang == "en"`), keep the shipped MuRIL (plus the language cap) for Hindi, Kannada, Hinglish and unknown text, and keep MuRIL the default until the pre-registered pool gate (`POOL_GATE_PROTOCOL.md`) and the one-time public-test evaluation are done. Reasons: the validation gain is real but narrow (long-text sources, none on SMS-like sources), the thing the app is weakest at (false alarms on real phone SMS) is not measured by validation at all, an identical gate already failed once for a model trained on the same package, and RoBERTa is English-only.

## 2. Evidence summary, validation (development)

| | RoBERTa (batch 64, lr 3e-5) | reference MuRIL, same corrected labels (batch 16, lr 2e-5) | difference, 95% paired cluster-bootstrap interval |
|---|---|---|---|
| English F1 at 0.5 | 0.9582 | 0.9378 | +0.0204 [+0.0075, +0.0338] |
| English AUROC | 0.9965 | 0.9938 | +0.0027 [+0.0007, +0.0052] |
| English missed scams / false alarms at 0.5 | 52 / 36 | 81 / 49 | -28.9 [-51, -10] / -12.8 [-34, +7] |
| English non-job F1 (3,123 rows, 1,005 scam) | 0.9730 | 0.9598 | +0.0132 [+0.0035, +0.0250] |
| job posts F1 (2,042 rows, 56 scam) | 0.6731 | 0.5000 | +0.1731 [+0.0523, +0.3294] |
| **SMS sources** `uci_sms_spam` + `scam_ham_india` (731 rows, 55 scam) F1 | 0.7966 | 0.8067 | **-0.0101 [-0.0852, +0.0560]** |
| SMS sources AUROC | 0.9839 | 0.9900 | -0.0062 [-0.0200, +0.0028] |

Caveats that bound this table: the two recipes differ in batch size and learning rate (so it compares recipes, not architectures); one seed each; several other training notebooks exist untracked in the working tree (`colab_roberta_lr_comparison`, `colab_roberta_nov6_batch16_lr2e5`, `colab_muril_len256_batch64`, ...). I did not check which of them were run; if several were, the winner is the best of several on this split (winner's curse); the intervals cover data sampling only, not training-seed variance; the 91 validation labels that the relabel flipped (60 `scam_ham_india`, 31 `uci_sms_spam`) are all in SMS sources, so **numbers on the corrected split are not comparable with the shipped MuRIL's original-label validation numbers** (for example validation scams fall from 1,152 to 1,061).

## 3. Language scope: what the app does for Hinglish, Hindi and Kannada

Facts (validation (development) unless stated):

* The validation split has **102 Hinglish rows, all benign, and no Hindi or Kannada rows**. Non-English recall is unmeasurable; only false alarms are. RoBERTa flags none of the 102 Hinglish rows, and neither does the shipped MuRIL.
* In the **training** package every one of the 775 real-chat Hinglish rows (`cmu_hinglish_dog`, `hinglish_conversations`) is benign; Hinglish scams exist only as 112 synthetic template rows. Hindi and Kannada have 184 and 180 scam rows (112 synthetic template + 72 / 68 machine translations each). A Latin-script Hindi message is therefore at risk of being learned as "chat, benign".
* Byte-level BPE makes Indic text expensive: an invented 65-character Hindi sentence is **100** RoBERTa tokens against **19** for MuRIL; a 76-character Kannada sentence is **207** against **23**. The 128-token window holds roughly one Kannada sentence. 88.4% of the training translations were cut by that window.
* On five **invented** sentences (illustration, n = 1 per language, written for this report), the shipped MuRIL returns Likely scam for English scam, Hinglish (0.963), Hindi (0.983) and Kannada (0.988) and No warning for the English genuine one; RoBERTa returns Likely scam for English scam (0.997), No warning for the genuine one, **No warning for the Hinglish scam (0.005)** and mid-range scores for Hindi (0.576) and Kannada (0.566).
* `detect_lang` gives the same answer on the raw text and on the prepared text for all 5,267 validation rows (0 differences). It labels 5,157 of 5,165 English-labelled rows `en` (8 `unknown`) and 81 of 102 Hinglish rows `hinglish`: **21 Hinglish rows (20.6%) would be routed to the English head**. All 21 are benign in validation and stay No warning; Hinglish scams that the detector misses cannot be measured here.
* Lock impact on the 23 demo messages with the full router: RoBERTa everywhere changes **g03, g06 (both genuine, today known misses, both become No warning) and d16 (Kannada scam: Suspicious becomes No warning, a regression)**. With English-only routing d16 is unchanged and only g03 and g06 move. Of the 15 chips, no level changes; three message chips change a pinned number (see section 6).

**Proposed behaviour**

| Language (`shield.core.lang.detect_lang`) | Text head | Language cap |
|---|---|---|
| `en` | RoBERTa (calibrated, own cut-offs and meter ends) | n/a |
| `hinglish`, `hi`, `kn` | shipped MuRIL, unchanged | unchanged (Likely from the text head alone shows as Suspicious) |
| `unknown` (no letters, or another script) | shipped MuRIL | unchanged |

Open risk to carry: Hinglish text that `detect_lang` reads as `en` goes to RoBERTa, which scored an invented Hinglish scam at 0.005. A conservative mitigation to *evaluate* (not adopt blind): for `en` text that contains at least one word of the Hinglish list, run both heads and take the higher level. There is no Hinglish scam validation data to test it; the data-collection plan would have to supply it first.

**Two ways to build the routing**

* **Option B (recommended): head selection in `router.analyse`.** Each head keeps its own calibration, so every shown score stays a calibrated probability of the head that produced it. Cost: a small change in a protected file.
* **Option A (lower touch, less honest): one wrapper object that exposes a single threshold pair.** Map the MuRIL log-odds piecewise-linearly so its cut-offs and meter ends land on RoBERTa's, then expose one pair. Measured on the 5,267 validation rows: levels identical (0 differences), meter differs by exactly 1 on 1,006 rows (3-decimal rounding after the map). Shown "scores" would no longer be either model's probability, and Details would have to say so.

## 4. Inference contract: where each piece lives, and whether RoBERTa fits unchanged

| Piece | Where | Fits RoBERTa unchanged? | Evidence |
|---|---|---|---|
| tokenizer | `text_head.py:90` `AutoTokenizer.from_pretrained(run_dir/"model")` | **Yes** (loads from `tokenizer.json` alone; class `RobertaTokenizer`, vocab 50,265) | loaded under transformers 5.19.0 offline; Colab used 5.20.2 |
| model class | `text_head.py:91` `AutoModelForSequenceClassification` | **Yes** (`RobertaForSequenceClassification`, 201 F32 tensors, 124,647,170 parameters) | `50_app_contract.json` |
| input text | `router.py:187` `model_text(text, mask_pii=True, mask_version=head.mask_version)`; `textprep.py:24,91,115` | **Yes** | app-path text equals training-path text on **5,267 of 5,267** validation rows; bundle `textprep` block equals the app's (`text_head.py:79`) |
| `<URL>` replacement, 2,000-character cap | `textprep.replace_urls`, `MAX_CHARS` | **Yes** (training used the same five source files, equal to git `3bd7004a`) | 656 validation inputs contain `<URL>`; 2,061 are cut by the 2,000-character cap |
| 128-token truncation | `text_head.py:97` `max_length=self.max_len` from `settings.max_len` | **Yes** (128) | 65.3% of validation inputs exceed 128 tokens (MuRIL 65.9%); job posts 97.5% |
| mask version | `text_head.py:26`, `router.py:187` | **Yes** (`v2`) | bundle declares `mask_version v2` |
| score | `text_head.py:103` `sigmoid(logit_diff / T)` | **Yes** | equals softmax P(scam) at T = 1 (max error 8.8e-08); the app class matches an independent computation to 2.6e-06 on 400 rows |
| calibration block | `text_head.py:76-86` | **No block in the bundle**; the class **refuses** it ("not calibrated"). A block must be added (proposal in `proposed_calibration_block.json`) | refusal reproduced in `50_app_contract.json` |
| cut-offs, levels | `router.py:188,191`; `verdict.py:r3, level_of` | Yes, after the block exists | validation: 0 level differences between raw and calibrated pair, also after 3-decimal rounding |
| risk meter | `risk.py:35 curve`, `56 risk_score` | Yes (needs `0 < p0 < lo < hi < p100 < 1`: 0.00373 < 0.416 < 0.780 < 0.9969) | meter bands on validation: 4,210 / 56 / 1,001 |
| `explain()` | `text_head.py:105` | Yes | returns pairs on an invented message |
| device | `config.TEXT_DEVICE` auto = MPS | **Yes** | MPS against CPU on 300 validation rows: max score difference 8.0e-07, 0 level differences. Single-message latency, median: 41.6 ms CPU / 20.0 ms MPS, against 41.9 / 20.2 ms for the shipped head (one machine, one run, nothing else running). Weights on disk 499 MB against 951 MB. Memory not reliably measured |
| model labelling | `config.py:59,100-107`; `text_head.py:68` `name`; `report.py:238` | **No (cosmetic but visible)**: kind is hard-coded `muril`, so a RoBERTa Report would say `muril <sha>` | `frontend/src/lib/__fixtures__/reports.json` holds the string `muril fc3bdaf1` **96** times |
| language cap | `router.py:97` | unchanged; applies to the head that served the text | |
| `calibrate_text_head.py` | L153, L177-181 | **Cannot run unchanged for RoBERTa**: it reads `data/final/messages.csv` (original labels) and the cached **test** predictions `reports/eval_preds/<run>/predictions_test.csv` + `scored.json`, which do not exist for RoBERTa because test was never scored. It would stop before writing anything | needs a `--no-test-section` option or the public-test evaluation first |

## 5. Verdict and calibration policy (recommended)

Keep the project's existing rule, applied to RoBERTa, with **no new tuning**. All values validation (development), in-sample:

| | value |
|---|---|
| temperature T (all 5,267 val rows, the app's procedure) | **1.5221619148695178** (English-only 1.5266; router-English 1.5261; from local exact logits 1.5221) |
| calibrated Suspicious / Likely cut-offs | **0.4162737537764253 / 0.779665041492746** (raw equivalent 0.3741 / 0.8725; the saved raw pair is 0.3741382420063062 / 0.8723811852931983) |
| Suspicious flag policy (benign flags must not exceed the TF-IDF baseline's) | not triggered: RoBERTa flags 43 of 4,206 val benign (1.02%), the baseline 254 (6.04%) |
| meter ends (1st / 99th percentile) | 0.0037332754500681983 / 0.9968869324797455 |
| log loss / Brier / ECE, all validation, raw to calibrated | 0.0674 to 0.0556 / 0.01435 to 0.01367 / 0.0118 to 0.0039 |
| same, cross-fitted over cluster-disjoint folds | log loss 0.0560 (in-sample 0.0556, raw 0.0674): 96.6% of the in-sample gain survives |

This reuses validation that already chose the epoch and cut-offs, so these are development values and not independent evidence. Not recommended: a single cut-off of 0.5 (the app has two levels), the **0.5711837 F1 cut-off** (below), or any new pair tuned on validation.

**How the two cut-offs interact.** Level 0 below the Suspicious cut-off S, Suspicious from S up to the Likely cut-off L, Likely scam from L (`verdict.level_of`, at 3 decimals). S is the highest cut-off that keeps validation recall at 0.95 or above (catch-oriented), L is the maximum-F1 cut-off (precision-oriented), S is capped at L. "Flagged" means S or above, so **S decides the false-alarm rate; L only decides how strongly it is said**, and where the language cap and the meter anchors (S to 30, L to 70) sit. The text head is bimodal: only 53 English validation rows (29 genuine, 24 scam) fall between S and L, 56 of 5,267 in the meter's 30-69 band. The final level also fuses the URL head (both heads at Suspicious or above give Likely scam), rule floors, the language cap and the D23 positives, so S is not the whole story.

English (5,165 rows, 1,061 scam), validation (development):

| cut-offs | level | missed scams | false alarms | recall | F1 |
|---|---|---|---|---|---|
| saved raw pair 0.3741 / 0.8724 = recommended pair (identical decisions on all 5,267 rows) | Suspicious or above | 50 | 43 | 0.9529 | 0.9560 |
| | Likely scam | 74 | 14 | 0.9303 | 0.9573 |
| single 0.5 | flagged | 52 | 36 | 0.9510 | 0.9582 |
| single 0.5711837 (dev-only) | flagged | 53 | 31 | 0.9500 | 0.9600 |

Job posts (2,042 rows, 56 scam), validation (development):

| cut-offs | level | missed scams | false alarms | recall | precision |
|---|---|---|---|---|---|
| recommended pair | Suspicious or above | 21 | 17 | 0.6250 | 0.6731 |
| | Likely scam | 26 | 3 | 0.5357 | 0.9091 |
| single 0.5 | flagged | 21 | 13 | 0.6250 | 0.7292 |
| single 0.5711837 | flagged | 21 | 11 | 0.6250 | 0.7609 |

**0.5711837 is development-only.** It is exactly the English F1 argmax over all 1,617 distinct validation scores (F1 0.9600), the best of 1,617 in-sample choices. Its F1 gain over 0.5 is +0.0018, paired cluster-bootstrap 95% interval [-0.0001, +0.0041] (job posts +0.0129 [0.0000, 0.0330]): indistinguishable from zero. It is a single cut-off, so it does not map onto the app's two-level contract either.

Job posts are 21 of the 50 English misses at S whatever the cut-off: 97.5% of them exceed 128 tokens and the model only reads the start (same as MuRIL). Validation also cannot say anything about phone SMS false alarms: SMS-like validation sources show 2.7% false alarms at S (18 of 676 genuine) while the pool showed 62.6% (shipped) and 19.6% (Run A) false alarms.

## 6. Blast radius: every lock integration would move

Measured where marked; the rest read from the code. Hours are rough working estimates for one person who knows the repository, **by reading, not by doing**; the largest uncertainty is review time on protected files.

| # | Area | Files | What changes | Measured / expected effect | Estimate |
|---|---|---|---|---|---|
| 1 | gate | new `src/score_pool_roberta_v1.py`, `tests/test_score_pool_roberta_v1.py`, pre-registration under `docs/plans/` | port of Run A, 60-90 changed lines plus 56 tests | see `POOL_GATE_PROTOCOL.md` | 1.5-2 days incl. review and one gate run |
| 2 | calibration | `src/calibrate_text_head.py` (RUN, REPORT, test cache at L177-181, original-label read at L153) | parametrise; `--no-test-section`; report path per run | writes the calibration block into the **extracted bundle copy** and `models/calibration/<run>.json` | 2-3 h |
| 3 | head selection | `src/shield/config.py` (kinds L59, dirs L66, `text_head_choice` L71, `model_versions` L99) | third kind, e.g. `roberta-routed`; `ROBERTA_DIR` | default stays `muril` | 1.5-2 h |
| 4 | scorer | `src/shield/messages/text_head.py` (`MurilScorer` L64, `load_text_model` L132) | keep the class and the name `MurilScorer` (imported by `pool_diagnosis.py:154` and `pool_counterfactual.py:370`); add a small routed wrapper and a generic display name | RoBERTa loads in the existing class once it has a calibration block | 2-3 h |
| 5 | router | `src/shield/core/router.py` L185-192 | choose the head from `r["lang"]` before `model_text`, thresholds, meter ends and `score` | **no-op for the default head** (must be proven by the golden harness) | 1-2 h |
| 6 | report meta | `src/shield/core/report.py:238`, `contracts.py:81` | `models` is `dict[str, str]`, so extra keys such as `text_en` need no schema change; decide the label | the frontend report fixture contains `muril fc3bdaf1` 96 times | 1 h + contract tests |
| 7 | demo lock | `tests/test_demo.py` L20-29 (`LOCKED = LOCKS[kind]` raises `KeyError` for a new kind), `reports/demo_check.md` via `src/demo_check.py:64` | new lock row | **RoBERTa everywhere: g03, g06, d16 change; routed: g03, g06 only** (control: shipped on CPU reproduces all 23 locks). Meets-expectation 22/23 against 21/23 | 1-2 h |
| 8 | language-cap lock | `tests/test_lang.py` Z7 L193-195 | none expected with routing (d14, d15, d16 are served by MuRIL); would change with RoBERTa everywhere | derived, not measured | 0.5 h to confirm |
| 9 | meter / cut-off locks | `tests/test_risk.py:53,60` (`CUT_OFFS[kind]`) | new entry | RoBERTa meter ends and cut-offs as in section 5 | 0.5 h |
| 10 | contract / sender / w6b | `tests/test_contracts.py:183,403`, `tests/test_sender.py:191` (dict keyed by kind), `tests/w6b_checks.py:22,107-145` (`HEADS`, kind and file identity) | new kind in each | KeyError only when the new head is active | 2-3 h |
| 11 | chips | `tests/test_sample_chips.py:19` (`HEAD`), `docs/demo/samples_by_level_{default,baseline}_results.json`, overlay, `frontend/src/lib/__fixtures__/samples_by_level.json`; regenerate via `docs/demo/score_sample_candidates.py` | third head column | **all 15 chips keep their level.** Pinned numbers move on 3 message chips: no-warning 0.014 to 0.004 (risk 0 to 0), likely-scam 0.988 to 0.997 (100 to 100), email chip 0.988 to 0.996 (risk 100 to 98). The other 12 chips (link, payment, app) are byte-identical. Control: shipped reproduces all 15 locked level / score / risk values | 2-3 h |
| 12 | golden | `tests/golden/{capture_reference,run,email_golden}.py`, `tests/golden/email_reference.json`, `tests/golden_w1.py` | recapture for the new head; heads are `default`, `baseline` today | email golden levels depend on the head | 3-4 h incl. review of every diff |
| 13 | frontend | `frontend/src/lib/__fixtures__/reports.json` via `frontend/scripts/dump_fixture.py`; vitest and e2e that read the model label | regenerate | none in behaviour | 2-3 h |
| 14 | docs | `docs/decisions/README.md` (new D28), `CLAUDE.md` status, `reports/calibration_roberta_*.md`, `reports/eval_roberta_*.md` | write-up | | 3-4 h |
| 15 | test matrix | pytest on every head (today `muril` and `baseline`; CLAUDE.md says "run pytest on both heads") | a third run | I ran six files on the shipped head: 25 passed, 199 s (see `70_tests_*.log`) | +1 full run per change |

**Stage plan.** (1) Owner decisions and the gate (rows 1, 2). (2) If the gate passes, or the owner overrides it knowingly, add the head **opt-in only** (rows 3-6): `SHIELD_TEXT_HEAD=routed` selects it, default stays `muril`, so no existing lock moves; the new head gets its own lock rows (7-12) under its own env value. (3) The public-test evaluation once (`eval_text_head.py`, which scores test; RoBERTa's test split is still unopened) and the `india_fraud_final` leave-one-source-out fold, which MuRIL failed (AUROC drop 0.227). (4) Only then flip the default and the locks (rows 7-15). **Rollback** is `SHIELD_TEXT_HEAD=muril` plus the untouched shipped bundle. Total after the demo: about 4-5 working days to an opt-in head, 5-6 to a default switch, excluding the gate run and any new data collection.

Unchanged by any of this: the URL head, the link checks, the investment and OTP rules, fold, the risk meter code, payments, apps, OCR. Only the text score feeding the existing fusion changes.

## 7. Questions only the owner can answer

1. Gate object: all 985 rows with RoBERTa (identical protocol) or the routed system (needs a new pre-registration)? Recommendation in `POOL_GATE_PROTOCOL.md` section 8.
2. Is a clean, unseen phone batch going to be collected before any default switch? The current pool has been seen by several analyses.
3. English-only head acceptable for the demo story ("English messages use a stronger model")? The app then has two text models to explain, test and keep in sync.
4. Is Hinglish scam coverage worth building a validation set for before routing? Without it the leak (20.6% of validation Hinglish reads as English) cannot be bounded.
