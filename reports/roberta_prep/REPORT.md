# RoBERTa candidate: preparation report for a possible post-demo freeze

Branch `roberta-prep`, HEAD `9bc3dcffbac5e13eeeaadb71bf10ea5a4f621c42` ("Implement the v3 result page with accessible detail dialogs"). Written 17 Nov 2026. **Preparation only: nothing is integrated and no protected path was changed.**

**Labelling rule.** Every model number below is **validation (development)**: the corrected-label validation split (5,267 rows) already chose the epoch and the saved cut-offs, so it is not independent evidence, and any T or cut-off fitted on it reuses that data. *Lock impact* numbers come from hand-written illustrative messages and are not accuracy. **No number in this report is a test result; the public test split and the real-message test set were not scored or opened for this model.** The pool gate was **not run**.

Files in this folder: see `README.md`. Detailed findings live in `INTEGRATION_PROPOSAL.md` and `POOL_GATE_PROTOCOL.md`; every number comes from a JSON file here (`10_`, `20_`, `30_`, `40_`, `45_`, `50_`, `52_`, `55_`, `60_`, `61_`, `80_`).

## Bottom line

* The candidate is exactly what the owner described: same ZIP, same hashes, the quoted validation numbers reproduce to the last digit, and a fresh local CPU FP32 re-score agrees with Colab on every decision.
* It fits the app's text-head contract **unchanged in code** (the app's own `MurilScorer` loads it and scores it), but the bundle has **no calibration block** and the class refuses it until one is added. I computed a proposed block with the project's own procedure (T = 1.5222, cut-offs 0.4163 / 0.7797). It is a proposal only.
* The validation lead over the corrected-label MuRIL is statistically distinguishable (English F1 +0.020, 95% interval [+0.008, +0.034]) but sits in long-text sources; **on SMS-like sources there is no advantage** (F1 -0.010, [-0.085, +0.056]), and validation says nothing about the real weakness, false alarms on phone SMS.
* RoBERTa is English-only in practice. On invented sentences it gave No warning for a Hinglish scam (0.005) and uninformative mid-range scores for Hindi and Kannada, where the shipped MuRIL says Likely scam. Recommended scope if ever used: English only, shipped MuRIL for everything else.
* An identical gate already failed for the relabelled MuRIL trained on the same package, on recall at its locked cut-off (57/87 against the required 85%). That failure mode applies to RoBERTa too. **Recommendation: do not integrate on validation evidence; run the pre-registered gate after the demo, and if it passes add the head opt-in only.**

## 1. Verified candidate identity and recipe

| Check | Result |
|---|---|
| ZIP `/Users/kiyo/Downloads/roberta_len128_b64_20261117T121457883495Z.zip` (459,600,203 bytes) | SHA-256 `3dae9e4bdde048f183e98c534d7d7849b0a06f3a2d8f73c92ce388c575fa0ef6` **= expected**; CRC test passes; 8 members, none unexpected, no symlinks, no path escapes |
| extraction | into a new empty directory; read with `python -I -B`; extracted tree never on `sys.path`; no candidate code executed |
| architecture | `RobertaForSequenceClassification`, 12 layers, hidden 768, 12 heads, vocab 50,265, 201 tensors, 124,647,170 parameters, all F32; **no `auto_map` or custom-code hook** |
| tokenizer | byte-level BPE `tokenizer.json` only (no `vocab.json` / `merges.txt`), class `RobertaTokenizer`, specials `<s>`=0 `<pad>`=1 `</s>`=2 `<unk>`=3 `<mask>`=50264 (verified from the file) |
| epochs | no `epoch_*` directories; no `predictions_test.csv`; no `predictions_adv_test.csv`; `rows.test = null`, `score_held_out = false` |
| calibration | **absent** from `shield_meta.json` |

Candidate files (all from this extraction):

| file | bytes | SHA-256 |
|---|---|---|
| `model/model.safetensors` | 498,612,824 | `e3df7bfdc468b7cbed68df1ab5be650c5f7f3af389a497f28aad150fff02bb21` |
| `model/config.json` | 690 | `066aad7a8369b147b1a1e765ff5834e2adb21a6ec342bccb1b9dc54796a75ff3` |
| `model/tokenizer.json` | 3,558,895 | `93f8057d63d5c9940810b86a78ea0560ee6c1222ad855f1eddb2b8ea4a28334f` |
| `model/tokenizer_config.json` | 388 | `aa6a8a3f069d2d98c09444ee3f9671d64c29ce647473dccd78169b10c490d359` |
| `predictions_val.csv` | 273,004 | `4331963524eae2802c3d61c0afbe0870a70b25ad42f6b37280aaaeabc4d6d29c` |
| `shield_meta.json` | 3,343 | `9d60716d8b0a523e32635b8ab051cc327c16c54a7b7af08c00281414035963ed` |
| `train_log.txt` | 3,986 | `580c67e632274db9ffb8b353814fb27f2575af0533d998f08e9dab2bdb716591` |
| `val_metrics.csv` | 901 | `e46f7271d466afb115f4f0e7dfacc7cd5b3373e67c4254faf44c70ce9ba685b5` |

Recipe (from the bundle's own `shield_meta.json`, matches the owner's brief): `FacebookAI/roberta-base`, max length 128, batch 64, lr 3e-5, 3 epochs (best epoch 3, selected by validation F1 at 0.5), seed 42, warmup 0.06, AdamW weight decay 0.01, clip 1.0, linear warmup and decay, class-weighted CE (weights 0.6516 / 2.149), fp16 autocast with GradScaler on a Tesla T4 (compute capability 7.5), augmentation off, 38,953 train rows (9,063 scam), 5,267 validation rows (1,061 scam), 868 s of training. Colab environment: torch 2.14.1+cu130, transformers 5.20.2, tokenizers 0.23.3, scikit-learn 1.6.1.

**Trainer code is pinned although `git_commit` is `"unknown"` and `git_dirty` is `null`.** The Colab notebook (`notebooks/colab_roberta_base_len128_batch64.ipynb`, **untracked**, SHA-256 `2a7010f1...a252c0`) embeds the five trainer source files. Each equals the repo file **and** `git show 3bd7004a:src/<file>` once trailing newlines are ignored (`finetune.py`, `textprep.py`, `pii.py`, `url_features.py`, `realguard.py`); the repo hashes of the first four equal those Run A froze. Limit: this shows what the notebook contained, not that Colab ran an unedited copy.

**Independent reproduction (fixed weights, validation (development)):**

* Owner's English numbers at 0.5 reproduce exactly: TN 4,068, FP 36, FN 52, TP 1,009, F1 0.9582, AUROC 0.9965. Job posts at 0.5: 35 caught, 21 missed, 13 genuine flagged. Reference MuRIL (same corrected labels): English F1 0.9378, AUROC 0.9938.
* Saved cut-offs 0.3741382420063062 / 0.8723811852931983 are reconstructed **exactly** (difference 0.0) by `finetune.thresholds` on the float32-restored validation scores.
* Local CPU FP32 re-score of all 5,267 rows (127 s, 4 threads, transformers 5.19.0 / tokenizers 0.23.2): maximum probability difference **0.006287** from Colab, mean 2.0e-05; **0 decisions differ** at 0.5, at the saved Suspicious cut-off and at the saved Likely cut-off; English AUROC 0.99654 both. Softmax equals sigmoid of the logit difference to 8.8e-08.

## 2. Data provenance and the family-data verdict

**Verdict: no family-phone, `data/collected`, pool or `real_group` data was in the package that went to Colab.** I did not open `data/collected/`; the evidence is metadata, hashes and the build record:

* The three files Colab verified before training (`messages.csv` `d013e93c...`, `split_map.csv` `8263df1c...`, `build_meta.json` `5c10bc7d...`) equal the on-disk package, equal their members in `scam-shield-relabel-v1.zip`, and equal the hashes the bundle recorded at training time.
* `build_meta.json`: `pool_rows = 0`; `phone_derived_rows = 0` for all three CSVs; `real_group_column = false`; `unresolved_public_origin_rows = 0`. `messages.csv` has no `real_group` column.
* All 12 `source` values and all `dup_sources` origins are public sources (list below); 0 rows match `phone|collected|pool|family|intake|screens` in any metadata column.
* The trainer in the notebook would have refused a `phones_pool` row without a `real_group` column (its own guard, cell 7).

Package counts (the trainer loaded train and validation only; the log says "test and adv_test rows: not loaded, not scored"):

| split | rows | scam |
|---|---|---|
| train | 38,953 | 9,063 |
| val | 5,267 | 1,061 |
| test (in the file, never loaded) | 5,711 | not cited |

| source | rows | | source | rows |
|---|---|---|---|---|
| phishing_email | 17,499 | | scam_dialogue | 1,598 |
| fake_job_postings | 15,966 | | synth_india | 1,577 |
| uci_sms_spam | 5,141 | | translated_indic | 1,142 |
| india_fraud_final | 3,200 | | ealvaradob_phishing | 573 |
| scam_ham_india | 2,240 | | hinglish_conversations / cmu_hinglish_dog / web_scams | 500 / 478 / 17 |

Total 49,931. 7,554 rows are synthetic; 1,142 translated rows have provenance `unknown`.

**Relabel (what "corrected labels" means).** 981 labels differ from the original package, **all 1 to 0** (spam no longer counted as fraud): `scam_ham_india` 589 train / 60 val / 64 test, `uci_sms_spam` 220 / 31 / 15, `translated_indic` 2 train. **Validation: 91 labels changed**, validation scams fall from 1,152 to 1,061, training scams from 9,874 to 9,063. Consequence: **validation numbers here are not comparable with the shipped MuRIL's original-label validation numbers.** The right comparator is the corrected-label reference MuRIL.

Caveats: (a) six public training rows near-duplicate pool rows and remain in the package (disclosed by Run A; not recomputed, because that would need the pool); (b) the pool diagnosis report (5 Nov) predates the relabel package (7 Nov), and I did not establish whether pool observations motivated the relabel policy; (c) `reports/roberta_job_training_sample.csv` and `colab_roberta_job_data_pilot.ipynb` are a different, untracked experiment, not this checkpoint, and were not opened.

## 3. Calibration, thresholds and the recommended verdict policy

All validation (development), in-sample unless said. Procedure = `src/calibrate_text_head.py` reimplemented without its `realguard` call (see section 8 for why it was not run).

| | value |
|---|---|
| T, all 5,267 rows (the app's procedure) | **1.5221619148695178**; English-only 1.5266; router-English 1.5261; from exact local logits 1.5221 |
| log loss, raw to calibrated | all val 0.0674 to **0.0556**; English 0.0688 to 0.0566; job posts 0.0767 to 0.0640; SMS sources 0.1101 to 0.0867 |
| Brier, raw to calibrated | all val 0.01435 to 0.01367 |
| ECE (10 bins) | all val 0.0118 to **0.0039** |
| cross-fitted T (5 cluster-disjoint folds, T from 1.46 to 1.56) | log loss 0.0560: 96.6% of the in-sample gain survives |
| reliability, all val, calibrated | bin [0, 0.1): 4,159 rows, mean 0.0083, scam rate 0.0087; bin [0.9, 1.0]: 986 rows, mean 0.9928, scam rate 0.9868; the 0.1-0.9 bins hold 122 rows in total and are noise |
| calibrated cut-offs (rule on calibrated val) | Suspicious **0.4162737537764253**, Likely **0.779665041492746**; raw pair mapped through T gives 0.41629 / 0.77951; val levels differing from the raw pair: **0** (also 0 after the app's 3-decimal rounding) |
| flag policy (2026-10-21) | **not triggered**: 43 of 4,206 val benign flagged (1.02%) against the baseline's 254 (6.04%) |
| meter ends | 0.0037332754500681983 / 0.9968869324797455; meter bands 0-29 / 30-69 / 70-100 = 4,210 / 56 / 1,001 rows |
| local FP32 scores through the same cut-offs | 0 rows change level |

Only temperature scaling exists in the app's contract (`MurilScorer` takes T), so isotonic regression was not evaluated. A single temperature cannot remove the class-weighted training's base-rate shift (validation is 20.1% scam, training 23.3%): the scores are not probabilities.

**Recommended verdict policy: the project's existing rule, unchanged, with no new tuning** (T and cut-offs above; proposal files `proposed_calibration_block.json`, `proposed_models_calibration_backup.json`).

| English (5,165 rows, 1,061 scam) | missed scams | false alarms |
|---|---|---|
| recommended pair, **Suspicious or above** (S 0.4163 = raw 0.3741) | 50 | 43 |
| recommended pair, **Likely scam** (L 0.7797 = raw 0.8725) | 74 | 14 |
| single cut-off 0.5 | 52 | 36 |
| single cut-off 0.5711837 (development-only) | 53 | 31 |

| Job posts (2,042 rows, 56 scam) | missed scams | false alarms |
|---|---|---|
| recommended pair, Suspicious or above | 21 | 17 |
| recommended pair, Likely scam | 26 | 3 |
| single 0.5 | 21 | 13 |
| single 0.5711837 | 21 | 11 |

Per-level verdicts, English: No warning 4,061 genuine / 50 scam; Suspicious 29 / 24; Likely 14 / 987. How the cut-offs interact is in `INTEGRATION_PROPOSAL.md` section 5 (S sets the false-alarm rate, L sets how strongly it is said; only 53 English rows fall between them). **0.5711837 is development-only:** it is the F1 argmax over all 1,617 distinct English validation scores; F1 0.9600 against 0.9582 at 0.5; paired cluster-bootstrap difference +0.0018, 95% [-0.0001, +0.0041].

Where the errors sit at the recommended pair (English, Suspicious or above, missed / false alarms): fake_job_postings 21 / 17, phishing_email 17 / 7, ealvaradob_phishing 5 / 0, scam_ham_india 4 / 3, uci_sms_spam 2 / 15, india_fraud_final 1 / 1, scam_dialogue 0 / 0.

## 4. Inference contract and language scope

Summary only; the full table (with file:line for the tokenizer, `model_text`, URL replacement, 2,000-character cap, 128-token truncation, calibration, thresholds and meter mapping) is `INTEGRATION_PROPOSAL.md` section 4.

* **Fits unchanged:** tokenizer load, model class, `model_text(mask_pii=True, mask_version="v2")` (app-path text equals training-path text on 5,267 of 5,267 rows), `<URL>` replacement, 2,000-character cap, 128-token window, mask version, score formula, `explain()`, cut-off and meter code (anchors valid: 0.0037 < 0.416 < 0.780 < 0.9969), MPS (max difference 8.0e-07 from CPU, 0 level differences on 300 rows), latency (41.6 ms CPU, 20.0 ms MPS per message, the same as the shipped head).
* **Does not fit unchanged:** the missing calibration block (class refuses the bundle); the hard-coded `muril` kind and display name (a RoBERTa Report would say `muril <sha>`); `calibrate_text_head.py`.
* **Language:** the validation split has 102 Hinglish rows (all benign) and no Hindi or Kannada rows. Training has 775 real-chat Hinglish rows, all benign. RoBERTa's byte-level BPE spends 100 tokens on a 65-character Hindi sentence and 207 on a 76-character Kannada one (MuRIL 19 and 23). **Proposal:** route `en` to RoBERTa; `hinglish`, `hi`, `kn`, `unknown` to the shipped MuRIL with the language cap unchanged. 21 of 102 Hinglish validation rows (20.6%) would read as `en`; that leak cannot be bounded without Hinglish scam data.
* **Files the routing touches:** `src/shield/config.py`, `src/shield/messages/text_head.py`, `src/shield/core/router.py` (L185-192), `src/shield/core/report.py` (L238), `src/calibrate_text_head.py`; `src/shield/core/lang.py` is read, not changed. **Tests that change:** `tests/test_demo.py` (new lock row), `tests/test_lang.py` Z7 (unchanged expected with routing, derived not measured), `tests/test_risk.py`, `tests/test_contracts.py`, `tests/test_sender.py`, `tests/w6b_checks.py`, `tests/test_sample_chips.py`, `tests/golden/*`, `tests/golden_w1.py`, `frontend/src/lib/__fixtures__/*`.
* **Lock impact (full router, offline, CPU; control = shipped reproduces all 23 demo locks and all 15 chip locks):** RoBERTa everywhere moves demo **g03 and g06** (genuine; today known misses; both become No warning) and **d16** (Kannada scam, Suspicious to No warning, a regression); English-only routing moves only g03 and g06. d14 (Hinglish), d15 (Hindi) are unchanged either way. No chip changes level; three message chips change a pinned score or risk number; 12 chips are byte-identical.

## 5. The pool-gate protocol

`POOL_GATE_PROTOCOL.md`: the identical protocol (same cohort, folds, seeds, bootstrap, comparator, boundary), the edit list for a RoBERTa copy of Run A's MuRIL-specific script, locked values (candidate score = raw softmax, locked Suspicious cut-off **0.3741382420063062**), exact `--preflight` / `--run` / `--verify` commands, outputs, and PASS (FPR90 lower than the shipped 0.523385301, paired upper bound below 0, recall at the locked cut-off at least 0.85). It also lists four decisions the owner must take first (gate object, threshold space, comparator, forking-path disclosure). **Not run; the pool was not opened, hashed or scored.**

## 6. Integration blast radius and work estimate

`INTEGRATION_PROPOSAL.md` section 6: 15 areas with files, measured effect and hours. Headline: about **4-5 working days** to an opt-in head (default unchanged, so no existing lock moves), **5-6** to a default switch with all locks flipped, plus about 1.5-2 days for the gate itself (script port, 56 tests, review, one run). These are estimates by reading the code, not by doing it.

## 7. Freeze manifest

`freeze_manifest.json` (built by `90_build_manifest.py` from the evidence files): candidate files and ZIP with SHA-256, recipe, trainer-source pin, data hashes and counts, proposed calibration and threshold decision, contract findings, gate protocol hashes, protected-file hashes at preparation time (so drift is detectable), the SHA-256 of every file in this folder, test outcomes and limitations.

## 8. Commands, exit codes and outcomes; unresolved limitations

All with `/Users/kiyo/scam-project/.venv/bin/python -I -B` (isolated, no bytecode), offline environment, fresh temporary `TLDEXTRACT_CACHE`, and an audit hook in every script that denies `data/real`, `data/collected`, `data/probe`, `eval_real.py`, sockets, imports of `realguard` / `eval_real` / `finetune` / `calibrate_text_head` / `intake_*`, and any write inside the repository outside `reports/roberta_prep`.

| Step | Command (script) | Exit | Outcome |
|---|---|---|---|
| branch, status, HEAD | `git branch --show-current`, `git status --short`, `git log -1` | 0 | `roberta-prep`; 5 modified frontend files and untracked notebooks (pre-existing); HEAD 9bc3dcf |
| ZIP hash | `shasum -a 256` | 0 | equals expected |
| identity | `10_extract_inspect.py` | 0 | 8 files, hashes recorded |
| provenance | `20_data_provenance.py` | **1**, then 0 | first run stopped by **my own** audit hook (it blocked reading `realguard.py` as text); the hook now bans importing it instead; rerun passed |
| re-score + contract | `30_rescore_and_contract.py` | 0 | 127 s; 0 decision changes |
| calibration, thresholds | `40_calibration_thresholds.py` | **1**, then 0 | first run: a syntax error in **my** script (generator unpacking); fixed; rerun passed |
| reference comparison | `45_compare_reference.py` | **1**, then 0 | first run: a lambda bug in **my** script; fixed; rerun passed |
| app-class dry run | `50_app_contract_dry_run.py` | 0 | delivered bundle refused; proposed copy loads and scores |
| invented-sentence control | `55_invented_vs_shipped.py` | 0 | |
| lock impact, demo + chips | `60_lock_impact.py`, `61_chip_lock_impact_api.py` | 0, 0 | controls reproduce all locks |
| device, latency | `52_device_and_latency.py` | 0 | |
| Run A drift | `80_runA_fingerprint_drift.py` | 0 | 31 of 34 hashable entries match |
| existing tests, 1st attempt | `70_safe_test_runner.py` | **4** (both heads) | **pytest usage error: zsh passed the file list as one string, 0 tests ran. Not a pass** |
| existing tests, rerun | same, six files explicit | 0 / 0 | **25 passed, default head, 199 s; 25 passed, `SHIELD_TEXT_HEAD=baseline`, 91 s** |
| manifest | `90_build_manifest.py` | see `90_manifest.log` | |

Tests run: `test_demo`, `test_lang`, `test_risk`, `test_contracts`, `test_fold`, `test_sample_chips` (each first grep-checked to contain no reference to `data/real`, `data/collected`, `real_test_v1`, `eval_real`, `realguard`, `pool.csv`, `data/probe`, `intake_real`, `label_me`). My hook logged one denied `socket.bind` event on each head and all 25 tests still passed, so none depended on it; no protected-path event occurred. **Not run:** the 17 files that reference protected data or guarded modules (`pool_fixture.py`, `test_apk_l1a`, `test_apk`, `test_double_label`, `test_intake_fresh`, `test_intake_screens`, `test_invest_rules`, `test_kaggle_relabel_prep_v1`, `test_masks`, `test_pool_relabel_delta`, `test_real_intake`, `test_review_modes`, `test_review_pool`, `test_score_pool_muril_relabel_v1`, `test_shortcut_checks`, `test_sms_v2_cv`, `test_splits_v3_b0b`), a bare `pytest`, `test_api` and the rest of the suite, the golden harness, and the frontend tests. A passing subset does not prove the rest.

**data/real was never accessed.** Never opened, listed, hashed or read; no script imported `realguard`, `eval_real` or `finetune`; `calibrate_text_head.py` (it calls `realguard.guard_inputs`, which opens `data/real/real_test_v1.csv`) was read, never run or imported, and its pure logic was reimplemented; `thresholds` was taken from `finetune.py` by AST. The two guarded source files were read as text only. This is an audit-hook plus discipline boundary, not an OS sandbox; native libraries are trusted.

**Unresolved limitations**

1. Single training seed (42); the bootstrap covers data sampling only, not training variance.
2. The validation split is development data; the winner may be the best of several runs; the public test split is **unopened** for this model, so there is no test-based evidence at all.
3. Validation has no Hindi, no Kannada and no Hinglish scam rows: non-English recall is unmeasured for both models. Invented-sentence results are single illustrations.
4. Phone-SMS behaviour is unmeasured. SMS-like validation sources show no RoBERTa advantage; the pool gate is the only planned evidence and an identical gate already failed once.
5. Colab versus local library versions differ (transformers 5.20.2 against 5.19.0, tokenizers 0.23.3 against 0.23.2); the re-score showed no decision change on validation.
6. The notebook is untracked and `git_commit` is `unknown`; the code pin shows what the notebook embedded, not that Colab ran it unedited.
7. Not measured: leave-one-source-out behaviour (MuRIL's `india_fraud_final` fold failed), robustness to the held-out attack families, memory use (the RSS readings were unreliable), batch throughput on the Mac.
8. The relabel policy may be pool-aware (chronology only); six pool-neighbour public rows remain in training.
9. `calibrate_text_head.py` cannot run for RoBERTa without a code change or a test evaluation first; the proposed calibration block was therefore computed by a faithful reimplementation, not by the project script.
10. An earlier pass left `inspect_candidate.py`, `analyse_validation.py`, `inspection.*`, `validation_*` in this folder; I kept them untouched. Its mapped cut-offs used the English-only T; this report follows the app's all-validation procedure.

## 9. Final state

`git status --short`, `git diff --stat` on protected paths, and HEAD are recorded at the end of `README.md` and in `freeze_manifest.json`. No commit, merge, push, force-add, reset or clean was run.
