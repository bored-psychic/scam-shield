# Scam Shield project report facts sheet

**Scope.** Run from `/Users/kiyo/scam-factsheet` on `codex-factsheet` (`pwd && git branch --show-current`). The checkout had no local `.venv`. The read-only commands below use the project virtual environment in `/Users/kiyo/scam-project`. That checkout also supplied the git-ignored CSVs identified below. The tracked split map and prediction caches came from this checkout.

**Evidence.** **Verified** means reproduced from a local artifact or Git. **Quoted from a report** means a checked record supplies the result. **Not verified** identifies a missing result or evidence needed to confirm a claim. The replay commands aggregate existing data and scores. No model was trained or run, no test suite was run, and the locked real-message evaluation is quoted exclusively from its reports. Counts in the summary refer to fact rows across all tables with a Status column.

## Facts table summary

| Status | Fact rows |
|---|---:|
| verified | 53 |
| quoted from a report | 39 |
| not verified | 5 |

Recount the table rows with this command.

```sh
awk -F' *[|] *' 'NF >= 2 && $NF == "" && $(NF-1) ~ /^(verified|quoted from a report|not verified)$/ { n[$(NF-1)]++ } END { for (status in n) print status, n[status] }' reports/report_facts_sheet.md | sort
```

## Datasets and frozen splits

| Claim | Number | Source file | Reproduction or citation | Status |
|---|---|---|---|---|
| The earlier frozen text split map | 48,790 rows, SHA-256 `89eec6f1104bc671c034b7a9c66ce3f25d67d3dde1e6c809592a300487f838c5` | `splits-v1:data/final/split_map.csv`, `reports/splits_v2.md` | `git show splits-v1:data/final/split_map.csv \| shasum -a 256` and `git show splits-v1:data/final/split_map.csv \| awk 'END {print NR-1}'` | verified |
| Frozen splits-v2 text membership | 49,931 rows, 38,953 train, 5,267 validation, 5,711 test, SHA-256 `8263df1c304de7154290f57f648387ddc396cab303630753aa40200619bd4e6c` | `data/final/split_map.csv` | [Dataset counts](#dataset-counts) | verified |
| The assembled splits-v2 text corpus | 49,931 rows, 12,649 scam (25.3%), 37,282 benign, 30,048 clusters (11 mixed-label) | `data/final/messages.csv` (parent checkout), `reports/sanity.md`, `reports/splits_v2.md` | [Dataset counts](#dataset-counts) | verified |
| Text source counts across all splits | `phishing_email` 17,499, `fake_job_postings` 15,966, `uci_sms_spam` 5,141, `india_fraud_final` 3,200, `scam_ham_india` 2,240, `scam_dialogue` 1,598, `synth_india` 1,577, `translated_indic` 1,142, `ealvaradob_phishing` 573, `hinglish_conversations` 500, `cmu_hinglish_dog` 478, `web_scams` 17 | `data/final/messages.csv` (parent checkout), `reports/sanity.md` §1 | [Dataset counts](#dataset-counts) | verified |
| Text language counts across all splits | English 46,629, Hinglish 1,372, Hindi 975, Kannada 955 | `data/final/messages.csv` (parent checkout), `reports/sanity.md` §2 | [Dataset counts](#dataset-counts) | verified |
| Indic machine translations are training augmentation | 1,142 train only, Hindi 581 (73 scam), Kannada 561 (69 scam) | `data/final/messages.csv` (parent checkout), `reports/splits_v2.md` | [Dataset counts](#dataset-counts) | verified |
| The rebuild preserved validation and test membership | 26 validation/test hashes re-keyed, 1 near-duplicate train row dropped, 0 split moves and 0 violations under the build audit rule | `reports/splits_v2.md` | From report `splits_v2.md` | quoted from a report |
| A looser similarity threshold still finds training twins | 360 validation/test rows (3.3%) at Jaccard ≥ 0.6 | `reports/splits_v2.md` | From report `splits_v2.md` | quoted from a report |
| Adversarial training variants | 20,022 rows from 6,841 train parents | `data/final/messages_aug.csv` (parent checkout) | [Dataset counts](#dataset-counts) | verified |
| Held-out character and URL obfuscation variants | 1,862 rows from 1,189 test parents, 746 variant rows with non-synthetic parents | `data/final/messages_adv_test.csv` (parent checkout) | [Dataset counts](#dataset-counts) | verified |
| Web excerpts before deduplication and the resulting text-corpus contribution | 20 extracted (13 illustrative, 5 real-circulating, 2 generic scripts), 17 corpus rows | `data/extracted/web_scams.csv`, `data/final/messages.csv` (parent checkout) | [Dataset counts](#dataset-counts) | verified |
| The assembled URL corpus includes a gambling category | 88,818 rows, 42,089 benign, 19,757 phishing, 1,000 malware, 25,972 gambling | `data/final/urls.csv` (parent checkout), `reports/urls_gambling.md` | [Dataset counts](#dataset-counts) | verified |
| The gambling update added rows and relabelled existing ones | 25,849 new rows, 123 relabelled existing rows across 122 domains | `reports/urls_gambling.md` | From report `urls_gambling.md` | quoted from a report |
| The separate app-permissions data table | 7,299 rows, 4,771 label zero and 2,528 label one | `data/final/apps.csv` (parent checkout) | [Dataset counts](#dataset-counts) | verified |
| The generated lookalike-domain candidates | 975 rows | `data/final/typosquat_candidates.csv` (parent checkout) | [Dataset counts](#dataset-counts) | verified |

## Text head

Pairs are **TF-IDF baseline / MuRIL**. Except where specified, threshold metrics use each head’s own validation-selected Likely scam cut-off. The internal “real-only” slice filters out rows flagged synthetic and belongs to the assembled corpus. The independently collected inbox test is listed below. Test error counts here are text-head decisions at the Likely scam cut-offs.

| Claim | Number | Source file | Reproduction or citation | Status |
|---|---|---|---|---|
| Suspicious and Likely scam cut-offs for the cached comparison | Suspicious 0.456 / 0.037, Likely scam 0.661 / 0.405 | `reports/eval_muril_v2.md`, per-head `scored.json` | [Text score replay](#text-score-replay) | verified |
| Internal validation F1 at the Likely scam cut-offs | 0.930 / 0.951 (MuRIL 0.9514 to four decimals), n = 5,267 | `reports/eval_muril_v2.md` §1, cached validation predictions | [Text score replay](#text-score-replay) | verified |
| Internal comparison at the fixed probability cut-off used in the rebuild | At 0.5, baseline validation F1 0.923, test F1 0.900, non-synthetic test F1 0.894 | `reports/splits_v2.md`, `reports/sanity.md` §4, cached baseline predictions | [Text score replay](#text-score-replay) | verified |
| Full internal test | n = 5,711, 1,623 scam, F1 0.897 / 0.918, precision 0.945 / 0.929, recall 0.854 / 0.908, AUROC 0.980 / 0.986 | `reports/eval_muril_v2.md` §2, cached test predictions | [Text score replay](#text-score-replay) | verified |
| Internal test errors and Suspicious recall | False alarms 81 / 112, missed scams 237 / 150 at Likely scam, recall 0.921 / 0.917 at Suspicious or above | `reports/eval_muril_v2.md` §2, cached test predictions | [Text score replay](#text-score-replay) | verified |
| Internal test filtered to non-synthetic rows | n = 4,396, 942 scam, F1 0.885 / 0.906, precision 0.956 / 0.948, recall 0.824 / 0.867, AUROC 0.980 / 0.986 | `reports/eval_muril_v2.md` §2, cached test predictions and corpus metadata | [Text score replay](#text-score-replay) | verified |
| Held-out obfuscation variants, all scam examples | n = 1,862, Likely scam recall 0.879 / 0.941 | `reports/eval_muril_v2.md` §5, cached adversarial predictions | [Text score replay](#text-score-replay) | verified |
| Augmented MuRIL scored lower on the internal test than plain MuRIL | Validation F1 0.955, test F1 0.891, adversarial recall 0.885 | `reports/eval_muril_aug_v2.md`, cached augmented predictions | [Text score replay](#text-score-replay) | verified |
| The project retained the plain MuRIL bundle as default | Plain model, no augmentation, 128-token input limit | `reports/eval_muril_aug_v2.md` decision, `reports/eval_muril_v2.md` §1, `CLAUDE.md` Current status | From reports `eval_muril_aug_v2.md` and `eval_muril_v2.md` | quoted from a report |
| English-only RoBERTa candidate comparison uses corrected English validation labels | n = 5,165, RoBERTa F1 0.9582, MuRIL F1 0.9378 | `roberta-prep:reports/roberta_prep/REPORT.md`, `CLAUDE.md` Current status | From report `REPORT.md` on `roberta-prep` (English validation comparison) | quoted from a report |

### Internal test by source

Numbers give rows/scam, F1 and AUROC. For benign-only sources the table gives the benign flag rate. A perfect F1 on the one-row web slice has no generalisation value.

| Claim | Number | Source file | Reproduction or citation | Status |
|---|---|---|---|---|
| `cmu_hinglish_dog` (all benign) | 47/0, FPR 0.021 / 0.000 | `reports/eval_muril_v2.md` §3 and caches | [Text score replay](#text-score-replay) | verified |
| `ealvaradob_phishing` | 49/31, F1 0.893 / 0.949, AUROC 0.996 / 0.995 | `reports/eval_muril_v2.md` §3 and caches | [Text score replay](#text-score-replay) | verified |
| `fake_job_postings` | 1,848/98, F1 0.205 / 0.259, AUROC 0.891 / 0.880, recall 0.122 / 0.184 | `reports/eval_muril_v2.md` §3 and caches | [Text score replay](#text-score-replay) | verified |
| `hinglish_conversations` (synthetic, all benign) | 54/0, FPR 0.000 / 0.000 | `reports/eval_muril_v2.md` §3 and caches | [Text score replay](#text-score-replay) | verified |
| `india_fraud_final` (mixed synthetic and non-synthetic) | 310/153, F1 0.957 / 0.964, AUROC 0.970 / 0.994 | `reports/eval_muril_v2.md` §3 and caches | [Text score replay](#text-score-replay) | verified |
| `phishing_email` | 1,680/677, F1 0.935 / 0.959, AUROC 0.990 / 0.996 | `reports/eval_muril_v2.md` §3 and caches | [Text score replay](#text-score-replay) | verified |
| `scam_dialogue` (synthetic) | 172/72, F1 1.000 / 1.000, AUROC 1.000 / 1.000 | `reports/eval_muril_v2.md` §3 and caches | [Text score replay](#text-score-replay) | verified |
| `scam_ham_india` | 205/74, F1 0.958 / 0.980, AUROC 0.998 / 0.998 | `reports/eval_muril_v2.md` §3 and caches | [Text score replay](#text-score-replay) | verified |
| `synth_india` (synthetic) | 821/477, F1 0.885 / 0.917, AUROC 0.935 / 0.933 | `reports/eval_muril_v2.md` §3 and caches | [Text score replay](#text-score-replay) | verified |
| `uci_sms_spam` | 524/40, F1 0.914 / 0.951, AUROC 0.997 / 0.999 | `reports/eval_muril_v2.md` §3 and caches | [Text score replay](#text-score-replay) | verified |
| `web_scams` (single positive) | 1/1, F1 1.000 / 1.000, AUROC unavailable | `reports/eval_muril_v2.md` §3 and caches | [Text score replay](#text-score-replay) | verified |

### Internal test by language

| Claim | Number | Source file | Reproduction or citation | Status |
|---|---|---|---|---|
| English internal test | 4,995 rows, 1,266 scam, F1 0.905 / 0.919 | `reports/eval_muril_v2.md` §4 and caches | [Text score replay](#text-score-replay) | verified |
| Hinglish internal test includes synthetic scams | 306 rows, 119 scam, F1 0.889 / 0.935 | `reports/eval_muril_v2.md` §4 and caches, `reports/sanity.md` §3 | [Text score replay](#text-score-replay) | verified |
| Hindi template tests | 0 validation rows, 205 synthetic test rows, F1 0.908 / 0.941, benign FPR 0.000 / 0.081 | `reports/eval_muril_v2.md` §4 and caches, `reports/sanity.md` §2 | [Dataset counts](#dataset-counts) and [Text score replay](#text-score-replay) | verified |
| Kannada template tests | 0 validation rows, 205 synthetic test rows, F1 0.809 / 0.871, AUROC 0.930 / 0.878, benign FPR 0.140 / 0.244 | `reports/eval_muril_v2.md` §4 and caches, `reports/sanity.md` §2 | [Dataset counts](#dataset-counts) and [Text score replay](#text-score-replay) | verified |

### Leave-one-source-out (LOSO)

The cluster-strict folds remove the held-out source’s clusters from train and validation, including near copies from other sources. Each fold scores the held-out source’s validation and test rows. F1 pairs below use a probability cut-off of 0.5 for both models. For the TF-IDF fold cache this means a decision value of zero. The older source-only method in `sanity.md` removed only that source’s own rows.

| Claim | Number | Source file | Reproduction or citation | Status |
|---|---|---|---|---|
| Cluster-strict holdout of `uci_sms_spam` | n = 1,032, F1 0.490 / 0.697, AUROC 0.901 / 0.974 | `reports/eval_muril_v2.md` §9, `reports/eval_preds/loso_*/uci_sms_spam/` | [Text score replay](#text-score-replay) | verified |
| Cluster-strict holdout of `india_fraud_final` | n = 660, F1 0.683 / 0.648, AUROC 0.766 / 0.768, MuRIL benign accuracy 0.116 | `reports/eval_muril_v2.md` §9, `reports/eval_preds/loso_*/india_fraud_final/` | [Text score replay](#text-score-replay) | verified |
| Cluster-strict holdout of `scam_ham_india` | n = 428, F1 0.870 / 0.864, AUROC 0.969 / 0.960 | `reports/eval_muril_v2.md` §9, `reports/eval_preds/loso_*/scam_ham_india/` | [Text score replay](#text-score-replay) | verified |
| Cluster-strict holdout of `synth_india` | n = 821, F1 0.822 / 0.741, AUROC 0.921 / 0.875 | `reports/eval_muril_v2.md` §9, `reports/eval_preds/loso_*/synth_india/` | [Text score replay](#text-score-replay) | verified |
| Earlier TF-IDF source-only LOSO results for additional sources | `phishing_email` F1 0.377/AUROC 0.599, `fake_job_postings` 0.083/0.570, `scam_dialogue` 0.127/0.812, `ealvaradob_phishing` 0.919/0.982 | `reports/sanity.md` §5, generated table | From report `sanity.md` §5 | quoted from a report |
| Source and language shortcuts are predictive inside this corpus | Source-only F1 0.611, language-only F1 0.383 on the internal test | `reports/sanity.md` §4 | From report `sanity.md` §4 | quoted from a report |

## Once-only real-message evaluation

The frozen inbox run was offline. A router result counted as flagged at Suspicious or Likely scam. F1, recall and false-alarm rate describe the router. AUROC describes only the text score. The comparison TF-IDF model was the app’s splits-v1 fit. The real-message reports record that these scores were excluded from model, rule and threshold selection.

| Claim | Number | Source file | Reproduction or citation | Status |
|---|---|---|---|---|
| The ledger records the completed frozen test | 1 run, exit 0, 2026-11-04 16:08 UTC, commit `3bd7004`, SHA-256 `bcf4b14f62fadbb697388c02aa892e2fc8a4e432829036a3e6ec1958ba1f38ab` | `reports/real_eval_ledger.md`, `reports/real_eval_v1_notes.md` | From reports `real_eval_ledger.md` and `real_eval_v1_notes.md` | quoted from a report |
| Frozen inbox test population | 988 messages in 583 groups, 98 scam, 890 genuine, 7 overlap-marked rows, 13 without a router level for each head | `reports/real_eval_v1.md`, `reports/real_eval_v1_notes.md` | From reports `real_eval_v1.md` and `real_eval_v1_notes.md` | quoted from a report |
| MuRIL result on the frozen inbox test | F1 **0.224** (0.19–0.26), recall 0.918 (0.85–0.96), false alarms **0.690** (0.66–0.72), text AUROC 0.678 (0.63–0.72) | `reports/real_eval_v1.md`, `reports/real_eval_ledger.md` | From report `real_eval_v1.md`, all rows | quoted from a report |
| TF-IDF result on the frozen inbox test | F1 **0.212** (0.18–0.25), recall 0.959 (0.90–0.98), false alarms **0.781** (0.75–0.81), text AUROC 0.658 (0.61–0.71) | `reports/real_eval_v1.md`, `reports/real_eval_ledger.md` | From report `real_eval_v1.md`, all rows | quoted from a report |
| Removing overlap-marked rows changes the headline little | n = 981, MuRIL F1 0.226/FPR 0.687, TF-IDF F1 0.214/FPR 0.779 | `reports/real_eval_v1.md` | From report `real_eval_v1.md`, overall without overlap | quoted from a report |
| Real-message evidence for Hindi and Kannada is sparse | English 929 rows, Hindi 3 with 0 scams, Kannada 56 with 10 scams; MuRIL Kannada recall 0.800 (0.49–0.94) | `reports/real_eval_v1.md`, `reports/real_eval_v1_notes.md` | From reports `real_eval_v1.md` and `real_eval_v1_notes.md` | quoted from a report |
| Annotation and sampling limit inference | 1 annotator, up to 3 messages per group; bucket 2 deliberately scam-enriched (62 scam / 239 genuine) | `reports/real_eval_v1_notes.md` | From report `real_eval_v1_notes.md` | quoted from a report |
| The later English-only router and any candidate replacement lack a comparable real-message result here | No separate result for the new guard or for RoBERTa; the recorded run used the older language cap | `reports/real_eval_v1_notes.md`, `CLAUDE.md` Current status, `TODO.md` | Not verified because the recorded run predates those changes and the fresh gate is pending | not verified |

## URL head

| Claim | Number | Source file | Reproduction or citation | Status |
|---|---|---|---|---|
| The original URL benchmark snapshot predates the expanded gambling corpus | 62,969 rows, of which 58,176 for phishing vs benign (45,917 train, 5,886 validation, 6,373 test) | `data/final/url_preds.csv` (parent checkout), `reports/url_head.md` | [URL score replay](#url-score-replay) | verified |
| Host-only gradient boosting on registered-domain-grouped phishing vs benign | Validation AUROC 0.845, test AUROC 0.859, test AP 0.760, test F1 0.670 at validation cut-off 0.537, within-source ealvaradob AUROC 0.853 | `data/final/url_preds.csv` (parent checkout), `reports/url_head.md` | [URL score replay](#url-score-replay) | verified |
| Host-only class performance at its original validation cut-off | Benign FPR 0.083 for Tranco and 0.091 for ealvaradob; ealvaradob phishing recall 0.618 | `data/final/url_preds.csv` (parent checkout), `reports/url_head.md` | [URL score replay](#url-score-replay) | verified |
| Held-out feeds have positives only | OpenPhish n = 300, recall 0.767; URLhaus n = 1,000, recall 0.927 at the original host-only cut-off | `data/final/url_preds.csv` (parent checkout), `reports/url_head.md` | [URL score replay](#url-score-replay) | verified |
| Full-URL benchmark with path/query features | Validation AUROC 0.944, test AUROC 0.939, test F1 0.799 at 0.556 | `data/final/url_preds.csv` (parent checkout), `reports/url_head.md` | [URL score replay](#url-score-replay) | verified |
| The app uses the host-only model with the later default flag threshold | 0.662, with 4.97% benign validation FPR and 0.537 phishing recall after rounding scores as the app does | `src/shield/config.py`, `reports/eval_live_links.md`, `data/final/url_preds.csv` (parent checkout) | [URL score replay](#url-score-replay) and [App defaults and plan](#app-defaults-and-plan) | verified |
| The lexical URL model alone can raise the app result to Suspicious at most | Suspicious | `docs/decisions/README.md` C2/D8, `src/shield/config.py`, `README.md` Architecture | From decision record C2/D8 and [App defaults and plan](#app-defaults-and-plan) | quoted from a report |
| The domain-age model comparison was blocked at the original benchmark | 0.0% training coverage at that run | `reports/url_head.md` Domain age coverage | From report `url_head.md` | quoted from a report |
| The path/query model remains an experimental comparison and candidate | No shipped full-URL head recorded | `docs/decisions/README.md` D8, `reports/url_full_gates_v3.md`, `README.md` Architecture | From decision record D8 and report `url_full_gates_v3.md` | quoted from a report |

## APK work and recorded tests

The APK scanner performs bounded static analysis. The plan uses **Lv** for the research levels and the worklog uses **L** for earlier implementation slices. Test-suite counts below measure regression coverage. Detection performance requires a separate benchmark. “Per head” refers to separate MuRIL-default and baseline runs. Where an exit status is missing, the count is included as a reported figure with that limitation.

| Claim | Number | Source file | Reproduction or citation | Status |
|---|---|---|---|---|
| App lookup and static APK upload are in the checked branch ancestry | `93ddf10`; later early APK and QR work `09c29ed` | Git history, `CLAUDE.md` Current status | [Git references](#git-references) | verified |
| Lv1 added whole-app text scanning, evidence categories, and visible coverage | Lv1a `bbd7f74`, Lv1a-F6 `5afc33e`, Lv1b `991e546`, Lv1c `8460483` | Git history, `docs/plans/apk_levels.md` Progress, `docs/apk_checks.md` | [Git references](#git-references) | verified |
| Lv2 added dataset audit, feature recipe, preregistered splits and India fixtures | Lv2a `ab75a4d`, Lv2b `6714f5c`, Lv2c `6025b62`, Lv2d `2ad3e67` | Git history, `docs/plans/apk_levels.md` Progress | [Git references](#git-references) | verified |
| Lv3 added bounded DEX structure, static signature verification, SDK attribution, signer and library facts, bundle and missing-code handling | Lv3a `6cb7dca`, Lv3b `ae27c9c`, Lv3c `48197c7`, Lv3d `3a10029`, Lv3e-1 `f20f0f5`, Lv3e-2 `5fc0f91` | Git history, `docs/apk_checks.md`, `docs/plans/apk_levels.md` Progress | [Git references](#git-references) | verified |
| Lv4 implements worker isolation and disconnect cancellation | Lv4a `16ab13c`, Lv4b `dfc052d` integrated by `4bc5daf` | Git history, `docs/apk_checks.md`, `docs/plans/apk_levels.md` Progress | [Git references](#git-references) | verified |
| Earlier static APK prototype gates, using original L designations | L1a 656 per head, L1b 1,101 per head, L2a 1,250 per head, L2b/F1/L2c/L3 shared 1,349 per head, all recorded exit 0 | `docs/handoff/apk_scan_worklog.md` early slices, `docs/apk_checks.md` Completion verification | From APK worklog early-slice and shared final verification records | quoted from a report |
| Lv1a, Lv1a-F6 and Lv1b focused backend gates | 1,429, 1,598 and 1,736 per head, respectively, exit 0; Lv1b individually 138 | `docs/handoff/apk_scan_worklog.md`, `docs/apk_checks.md` Lv1b verification | From APK worklog Lv1a, Lv1a-F6 and Lv1b verification | quoted from a report |
| Lv1c cumulative backend and frontend results are reported | 2,225 per head, 945 Vitest, 2,091 apps.mjs assertions reported | `docs/handoff/apk_scan_worklog.md` Lv1c | Not verified as an exit-0 Lv1c run because that entry lists counts without exit codes. See the explicit later MuRIL exit under Lv4a. | not verified |
| Lv2b gate and first Lv2c draft run | Lv2b 49 focused and 1,785 per head; Lv2c draft 1 had 62 focused and 1,798 per head; exit 0 | `docs/handoff/apk_scan_worklog.md` Lv2b and Lv2c draft 1 | From APK worklog Lv2b and Lv2c draft 1 records | quoted from a report |
| The revised Lv2c draft has reported counts | 67 focused and 1,803 cumulative per head reported | `docs/handoff/apk_scan_worklog.md` Lv2c draft 2 | Not verified as an exit-0 run because the draft 2 entry records counts without an exit code | not verified |
| The owner’s Lv2d rerun passed on the checkout containing the needed data | 21 focused per head and 1,824 cumulative per head, each exit 0; earlier cumulative collection of 1,824 per head exited 1 | `docs/handoff/apk_scan_worklog.md` Lv2d | From APK worklog Lv2d verification and owner follow-up | quoted from a report |
| Lv3a and Lv3c static parser gates | Lv3a 38 focused and 1,862 cumulative per head; Lv3c 53 focused and 1,915 cumulative per head; exit 0 | `docs/handoff/apk_scan_worklog.md` Lv3a and Lv3c | From APK worklog Lv3a and Lv3c verification | quoted from a report |
| Lv3d, Lv3e-1 and Lv3e-2 static parser gates | Lv3d 138 focused per head; Lv3e-1 316 focused; Lv3e-2 203 focused, 841 and 971 on corrected regression reruns; exit 0 | `docs/handoff/apk_scan_worklog.md` Lv3d and Lv3e | From APK worklog Lv3d, Lv3e-1 and Lv3e-2 records | quoted from a report |
| Lv3b cumulative static-signature gate | 2,350 per head, exit 0, 0 skips; 113 in the signature module reported | `docs/handoff/apk_scan_worklog.md` Lv3b, `docs/plans/apk_levels.md` Progress | From APK worklog Lv3b verification | quoted from a report |
| Lv4a isolated-worker gates | 13 default-head focused, 197 on the combined baseline-focused run, 2,225 in the existing MuRIL gate; exit 0 | `docs/handoff/apk_scan_worklog.md` Lv4a | From APK worklog Lv4a verification | quoted from a report |
| Lv4b cumulative build and post-merge owner runs report different counts | Build reported 2,381 pytest per head (44 focused) and 955 Vitest. Owner reported 3,405 pytest per head and 955 npm tests across 26 files after merge. | `docs/handoff/apk_scan_worklog.md` Lv4b, `docs/plans/apk_levels.md` Progress | Not verified as exit-0 counts because the cited entries do not record exit codes for these runs | not verified |
| Lv4b post-merge browser checks were reported separately | 282 axe audits with 0 violations, 264 contrast audits covering 7,240 passing text elements; live browser tab-close cancellation reported | `docs/handoff/apk_scan_worklog.md` Lv4b, `docs/plans/apk_levels.md` Progress | From APK worklog owner follow-up and APK plan; developer checklist and apps.mjs unrecorded after merge | quoted from a report |
| India synthetic fixture outcomes after missing-code handling | 21 cases, 19 pass, 1 known limit, 1 gap | `reports/apk_india_suite_v1.md`, `docs/plans/apk_levels.md` Progress | From report `apk_india_suite_v1.md` | quoted from a report |
| The earlier optional L3 permission-only model was evaluated on a public feature table | 4,465 raw rows, 482 deduplicated feature-label pairs across 479 permission profiles; test 73 pairs, AUROC 0.868, AP 0.751, recall 0.323, FPR 0.018 | `reports/apk_classifier_v1.md` | From report `apk_classifier_v1.md` (rounded to three decimals) | quoted from a report |
| APK benchmark readiness uses public KronoDroid real-device data | Raw 41,382 malware and 36,755 benign; after label/eligibility filtering 41,217 malware and 31,898 benign before protocol filtering | `reports/lv5_data_readiness.md` Files and label balance | From report `lv5_data_readiness.md` | quoted from a report |
| APK benchmark family-grouped and time-grouped memberships | Family train/val/dev-test/final 51,164 / 5,837 / 5,698 / 5,829. Time train/val/dev-test 39,838 / 8,471 / 14,821. | `reports/lv5_data_readiness.md` Files and label balance | From report `lv5_data_readiness.md` | quoted from a report |
| APK benchmark time validation is substantially malware-enriched | Malware 42.79% in time train, 92.56% in time validation, 75.29% in time dev-test; 630 benign validation rows | `reports/lv5_data_readiness.md` Readiness gaps | From report `lv5_data_readiness.md` | quoted from a report |
| APK benchmark final family holdout shares some identities with time training | 0 shared row keys, 0 shared APK hashes, 35 shared packages, 13 shared malware families | `reports/lv5_data_readiness.md` Groups and leakage checks | From report `lv5_data_readiness.md` | quoted from a report |
| The current APK benchmark recipe specifies aligned permission request features | v2.1, 166 features, SHA-256 `d912eda09b044d94bef44b4c64a42f233fad2e33e0f7049e054d4dc5383ce21e` | `src/shield/apps/features_v2.py`, `src/shield/apps/features_v2_columns.json`, `reports/lv5_data_readiness.md` | [APK recipe](#apk-recipe) | verified |

## What is explicitly pending

| Claim | Number | Source file | Reproduction or citation | Status |
|---|---|---|---|---|
| The default demo text scope is English and the default head is MuRIL | D31/D32; guard commit `893022d` | `src/shield/config.py`, `CLAUDE.md` Current status, `docs/decisions/README.md` | [App defaults and plan](#app-defaults-and-plan) and [Git references](#git-references) | verified |
| The RoBERTa integration and a completed splits-v3 production replacement remain pending in the project record | — | `CLAUDE.md` Current status, `TODO.md`, `README.md`, `reports/real_eval_v1_notes.md` | From the project status files and report `real_eval_v1_notes.md` | quoted from a report |
| Rules-only control, joint rules/text/URL/fused ablation and expected calibration error report are pending | — | `README.md` Evaluation and Status, `TODO.md` | From `README.md` and `TODO.md`. The score analyses in `eval_muril_v2.md` cover narrower questions. | quoted from a report |
| The planned user study has no result in the cited project records | — | `README.md` Status, `TODO.md` | Not verified because the user study is listed as pending and no study results are supplied there | not verified |
| Combined APK assessment has an inventory and awaits implementation | Lv4c | `docs/plans/apk_levels.md` Progress, `reports/lv4c_evidence_inventory.md` | From APK plan Progress and the evidence inventory report | quoted from a report |
| APK benchmark model comparison, calibration, and category models are pending | Lv5a–Lv5c | `docs/plans/apk_levels.md` Progress, `reports/lv5_data_readiness.md` | From APK plan Progress and report `lv5_data_readiness.md` | quoted from a report |
| APK research indicators and evidence explorer/export await implementation | Lv6a–Lv6b | `docs/plans/apk_levels.md` Progress, `reports/lv6a_impersonation_inventory.md` | From APK plan Progress and the impersonation inventory report | quoted from a report |
| APK candidate freeze, independent unseen-family/time scoring and error analysis remain pending | Lv7a–Lv7c | `docs/plans/apk_levels.md` Progress, `reports/lv7_freeze_checklist.md` | From APK plan Progress and the freeze checklist | quoted from a report |
| The advanced APK research work has not started | Lv8a–Lv8e | `docs/plans/apk_levels.md` Progress and Level 8 | From APK plan Progress | quoted from a report |
| A tagged release of the integrated APK work is absent under the planned demo tag | `demo-v3` absent locally | Git tag list, `CLAUDE.md` Current status | [Git references](#git-references) | verified |

## Conflicting numbers and scope differences

| Figures that differ | Sources | Which figure to quote |
|---|---|---|
| Text baseline validation F1 **0.923 vs 0.930**; test **0.900 vs 0.897**; non-synthetic test **0.894 vs 0.885** | `reports/splits_v2.md`, `reports/sanity.md` §4 and `reports/eval_muril_v2.md` §§1–2 | For the head-to-head report use 0.930, 0.897 and 0.885 at the validation-selected Likely scam cut-off. The former values use fixed 0.5. [Text score replay](#text-score-replay) |
| Older baseline test F1 **0.895 vs 0.893** | `CLAUDE.md` baseline history, `reports/sanity.md` stale interpretation, `reports/url_token.md` Headline, `reports/splits_v2.md` | Both are splits-v1: 0.895 before link tokenisation, 0.893 after. Use splits-v2 numbers for the current comparison. From report `url_token.md`. |
| Cluster totals **29,702 vs 30,048** and mixed-label totals **8 vs 11** | `CLAUDE.md` earlier clustering snapshot and `reports/splits_v2.md` Downstream files | Quote 30,048 clusters and 11 mixed-label clusters for the current splits-v2 corpus. [Dataset counts](#dataset-counts) |
| Text rows **48,790 vs 49,931** | `CLAUDE.md`, `reports/splits_v2.md`, frozen split maps | Earlier and later splits. Both split-map counts and hashes are verified in the dataset table. |
| UCI baseline LOSO **0.523/0.944 vs 0.490/0.901** (F1/AUROC) `india_fraud_final` **0.701/0.776 vs 0.683/0.766**, and `scam_ham_india` **0.860/0.968 vs 0.870/0.969** | `reports/sanity.md` §5 and `reports/eval_muril_v2.md` §9 | Use the cluster-strict pair for the MuRIL comparison. The earlier protocol left cross-source twins in train/validation. From report `sanity.md` for old figures and [Text score replay](#text-score-replay) for strict ones. |
| README says **no** Hinglish scams in test; the split has **119** | `README.md` Status, `reports/sanity.md` §3 and `reports/eval_muril_v2.md` §4 | Quote 119 synthetic scam rows. The non-synthetic Hinglish test slice is benign-only. [Dataset counts](#dataset-counts) and [Text score replay](#text-score-replay) |
| MuRIL F1 **0.918** internal vs **0.224** on the inbox test | `reports/eval_muril_v2.md` and `reports/real_eval_v1.md` | Quote both with their populations and measurement layers. The former is a text-head result and the latter is a router result. From reports `eval_muril_v2.md` and `real_eval_v1.md`. |
| URL corpus **62,969 vs 88,818**; gambling **25,849 vs 25,972** | `reports/url_head.md`, `reports/urls_gambling.md`, `CLAUDE.md` | The former total is the benchmark snapshot; the latter is the expanded corpus. New gambling rows alone number 25,849. Including relabelled existing rows gives 25,972. [Dataset counts](#dataset-counts) and [URL score replay](#url-score-replay) |
| URL threshold **0.537 vs 0.662** and validation FPR **9.4% / 4.99% vs 9.53% / 4.97%** | `reports/url_head.md`, `src/shield/config.py` comments and `reports/eval_live_links.md` Edition 4 | Use 0.537 for the original benchmark and 0.662 for the app default. The rounded-score replay reproduces the report’s 9.53% / 4.97% at those thresholds. The comments’ percentages are not verified by that procedure. [URL score replay](#url-score-replay) |
| APK recipe **160 vs 166** permission features | `docs/plans/apk_levels.md` Progress, `docs/apk_checks.md` Recipe v2, `reports/lv5_data_readiness.md` | 160 was the Lv2b v2 recipe. Quote 166 for the current v2.1 recipe. From APK plan Lv2b and [APK recipe](#apk-recipe). |
| India fixture outcomes **18 pass / 2 known limits / 1 gap vs 19 / 1 / 1** | `docs/handoff/apk_scan_worklog.md` Lv3c, `reports/apk_india_suite_v1.md` | Quote 19 / 1 / 1 after Lv3e-2 resolved the missing-code case. From report `apk_india_suite_v1.md` and APK worklog Lv3c/Lv3e-2. |
| APK pytest **1,824 collected on exit 1 vs 1,824 passed per head on exit 0** | `docs/handoff/apk_scan_worklog.md` Lv2d | Quote the owner’s successful recorded rerun and identify the earlier failed data-less run separately. From APK worklog Lv2d. |
| APK pytest **2,350 vs 2,381 vs 3,405** per head | `docs/handoff/apk_scan_worklog.md` Lv3b/Lv4b and `docs/plans/apk_levels.md` Progress | 2,350 is the documented exit-0 Lv3b gate. 2,381 is the Lv4b build count. 3,405 is the post-merge owner-reported count. The last two have no exit code in the cited records. From APK worklog Lv3b/Lv4b. |
| APK work branch snapshot **`ee68980` vs `5fcc41c`** | `CLAUDE.md` Current status, `docs/plans/apk_levels.md` and local Git | The former is the documented integration snapshot. The latter is the locally observed `apk-levels` tip and checkout HEAD at this audit. [Git references](#git-references) |
| QR browser coverage **24 vs 36** | `CLAUDE.md` Current status and `reports/docs_consistency_audit.md` | 24 belongs to the earlier passing record. 36 is the expanded suite’s scenario count; a passing expanded run is not verified here because these sources do not supply one. From `CLAUDE.md` and report `docs_consistency_audit.md`. |

The README still lists the real-message run as pending and excludes APK analysis in its original scope. Use the ledger for the completed offline run and the APK plan for current static analysis. Older references to a multilingual language cap describe that evaluated router. The current default is the English-only guard.

## Limits to state plainly

- **The real-message router produced frequent false alarms.** MuRIL flagged 69.0% of genuine messages and got F1 0.224 despite recall 0.918. TF-IDF flagged 78.1% and got F1 0.212. The sample was offline and used the earlier language cap. Current-router, live-link, payment, and APK performance were outside that measurement. [Real-message results](real_eval_v1.md) and [evaluation notes](real_eval_v1_notes.md).
- **One person annotated the inbox sample.** There was no independent agreement check. Sampling deliberately enriched one label-priority bucket with scams. Several rows can come from one template group, so row-level intervals are optimistic and the sample’s mix does not establish an inbox-wide base rate. [Evaluation notes](real_eval_v1_notes.md).
- **Hindi and Kannada results are experimental.** Their internal test rows are synthetic templates and neither language had validation rows; the translations were training augmentation. Hindi had no scam examples in the inbox test. Kannada had only 10, with MuRIL recall interval 0.49–0.94. The current demo defaults to English text-head scoring. Other-language inputs can still receive a higher warning from rules or links. [Internal text evaluation](eval_muril_v2.md), [inbox evaluation](real_eval_v1.md) and [current status](../CLAUDE.md).
- **Text scores transfer unevenly across sources.** On held-out `india_fraud_final`, MuRIL AUROC was 0.768 and benign accuracy was 0.116 at probability 0.5, so most genuine rows in that fold were flagged. On the standard job-posting slice, MuRIL F1 was 0.259 and scam recall 0.184 at Likely scam. It also missed fewer scams but raised more false alarms overall than TF-IDF at the respective Likely scam cut-offs. [Text score replay](#text-score-replay) and [text evaluation](eval_muril_v2.md).
- **The URL evidence has bounded scope.** The shipped head uses host features, and a gambling label establishes category membership only. OpenPhish and URLhaus measure recall on their positive feeds. The live-link rule adjustments in the historical report were evaluated on the same sample used to devise them. [URL head report](url_head.md), [gambling data report](urls_gambling.md) and [live-link evaluation](eval_live_links.md).
- **The APK checker reports static clues and coverage.** Bundles receive base-only analysis, with split APKs counted from the directory. A verified signature is a structural integrity fact. The fixture suite has a known false positive and a remaining impersonation gap. The earlier permission model’s held-out recall was 0.323 on its public corpus. Independent evaluation on unseen families or a later time window has yet to be reported. The KronoDroid benchmark covers binary malware labels without a curated Indian loan, betting, or KYC cohort. [APK checks](../docs/apk_checks.md), [India fixtures](apk_india_suite_v1.md), [permission classifier](apk_classifier_v1.md) and [benchmark readiness](lv5_data_readiness.md).

## Commands

These commands were executed from the repository root. The tables link to these exact read-only commands or name the report that supplies a result. Any shell pipeline used to retrieve a source value reads aggregate text or tracked metadata only.

### Dataset counts

```sh
/Users/kiyo/scam-project/.venv/bin/python - <<'PY'
from collections import Counter
from hashlib import sha256
from pathlib import Path
import csv, sys

csv.field_size_limit(sys.maxsize)

parent = Path('/Users/kiyo/scam-project')
for rel, fields in {
    'data/final/split_map.csv': ('split',),
    'data/final/messages.csv': ('split', 'label', 'source', 'language'),
    'data/final/messages_aug.csv': ('split',),
    'data/final/messages_adv_test.csv': ('split', 'parent_is_synthetic'),
    'data/final/urls.csv': ('label',),
    'data/final/apps.csv': ('label',),
    'data/final/typosquat_candidates.csv': (),
    'data/extracted/web_scams.csv': ('provenance',),
}.items():
    path = Path(rel)
    if not path.is_file():
        path = parent / path
    path = path.resolve(strict=True)
    assert 'real' not in path.parts and 'phones' not in path.parts
    with path.open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    print(path, len(rows), {field: dict(sorted(Counter(r[field] for r in rows).items())) for field in fields})
    if path.name in ('split_map.csv', 'messages.csv'):
        print('sha256', sha256(path.read_bytes()).hexdigest())
    if path.name == 'messages.csv':
        print('scam %', f"{100 * sum(r['label'] == '1' for r in rows) / len(rows):.1f}%")
        cluster_labels = {}
        for row in rows:
            cluster_labels.setdefault(row['cluster_id'], set()).add(row['label'])
        print('clusters', len(cluster_labels), 'mixed labels', sum(len(labels) > 1 for labels in cluster_labels.values()))
        print('test language/synthetic', Counter((r['language'], r['is_synthetic']) for r in rows if r['split']=='test'))
        print('translations', Counter((r['language'], r['split'], r['label']) for r in rows if r['source']=='translated_indic'))
        print('all language/split', Counter((r['language'], r['split']) for r in rows))
    if path.name in ('messages_aug.csv','messages_adv_test.csv'):
        print('distinct parents', len(set(r['parent_hash'] for r in rows)))
PY
```

### Text score replay

```sh
/Users/kiyo/scam-project/.venv/bin/python - <<'PY'
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import csv, json, sys

from sklearn.metrics import average_precision_score, roc_auc_score

csv.field_size_limit(sys.maxsize)
parent = Path('/Users/kiyo/scam-project')
root = Path('reports/eval_preds')

def locate(path):
    path = path if path.is_file() else parent/path
    path = path.resolve(strict=True)
    assert 'real' not in path.parts and 'phones' not in path.parts
    return path

def rows(path):
    with locate(path).open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))

def digest(path):
    return sha256(locate(path).read_bytes()).hexdigest()

def metrics(label, predictions, cut, suspicious=None):
    y = [int(r['label']) for r in predictions]
    score = [float(r['score']) for r in predictions]
    flags = [s >= cut for s in score]
    fp = sum(flag and not target for flag, target in zip(flags, y))
    tp = sum(flag and target for flag, target in zip(flags, y))
    n1, n0 = sum(y), len(y) - sum(y)
    def ratio(a, b):
        return f'{a / b:.3f}' if b else 'n/a'
    print(label, 'N', len(y), 'scam', n1, 'cut', f'{cut:.3f}',
          'F1', ratio(2*tp, n1+tp+fp) if n1 else 'n/a',
          'precision', ratio(tp, tp+fp) if n1 else 'n/a',
          'recall', ratio(tp, n1), 'FPR', ratio(fp, n0), 'FP', fp, 'FN', n1-tp,
          'AUROC', f'{roc_auc_score(y, score):.3f}' if n0 and n1 else 'n/a',
          'AP', f'{average_precision_score(y, score):.3f}' if n0 and n1 else 'n/a',
          'benign_accuracy', ratio(n0-fp, n0),
          'recall_suspicious', ratio(sum(t and s >= suspicious for t, s in zip(y, score)), n1) if suspicious is not None else 'n/a')
    if label == 'muril val':
        print('MuRIL validation F1, four decimals', f'{2*tp/(n1+tp+fp):.4f}')

corpus = {r['text_hash']: r for r in rows(Path('data/final/messages.csv'))}
data_hash = digest(Path('data/final/messages.csv'))
split_hash = digest(Path('data/final/split_map.csv'))
adv_hash = digest(Path('data/final/messages_adv_test.csv'))
for name, folder in {
    'baseline': 'baseline_splits_v2',
    'muril': 'muril_len128_20261021T135255Z',
    'augmented': 'muril_len128_20261021T153223Z',
}.items():
    path = root/folder
    meta = json.loads((path/'scored.json').read_text())
    assert meta['data_sha256'] == dict(zip(('messages.csv', 'split_map.csv', 'messages_adv_test.csv'), (data_hash, split_hash, adv_hash)))
    cut, sus = meta['threshold_likely'], meta['threshold_suspicious']
    for split in ('val', 'test', 'adv_test'):
        filename = f'predictions_{split}.csv'
        assert meta['prediction_sha256'][filename] == digest(path/filename)
        preds = rows(path/filename)
        metrics(f'{name} {split}', preds, cut, sus)
        if split == 'adv_test' or name == 'augmented':
            continue
        assert len(preds) == len({r['text_hash'] for r in preds})
        assert {r['text_hash'] for r in preds} == {key for key, r in corpus.items() if r['split'] == split}
        assert all(corpus[r['text_hash']]['label'] == r['label'] for r in preds)
        metrics(f'{name} {split} at 0.5', preds, 0.5)
        if split != 'test':
            continue
        nonsynthetic = [r for r in preds if corpus[r['text_hash']]['is_synthetic'] == 'False']
        metrics(f'{name} non-synthetic test', nonsynthetic, cut, sus)
        metrics(f'{name} non-synthetic test at 0.5', nonsynthetic, 0.5)
        for field in ('source', 'language'):
            groups = defaultdict(list)
            for r in preds:
                groups[corpus[r['text_hash']][field]].append(r)
            for key, group in sorted(groups.items()):
                metrics(f'{name} {field} {key}', group, cut, sus)

in_distribution = {
    row['text_hash']: row
    for split in ('val', 'test')
    for row in rows(root/'muril_len128_20261021T135255Z'/f'predictions_{split}.csv')
}
sources = ('uci_sms_spam','india_fraud_final','scam_ham_india','synth_india')
for source in sources:
    for name, folder in (('baseline','loso_baseline_cluster_strict'), ('muril','loso_muril')):
        path = root/folder/source
        preds = rows(path/'predictions_loso.csv')
        assert len(preds) == len({r['text_hash'] for r in preds})
        assert {r['text_hash'] for r in preds} == {key for key, r in corpus.items() if r['split'] in ('val','test') and r['source'] == source}
        assert all(corpus[r['text_hash']]['label'] == r['label'] for r in preds)
        metrics(f'LOSO {name} {source} at 0.5 probability', preds, 0.0 if name == 'baseline' else 0.5)
        if name == 'muril':
            meta = json.loads((path/'shield_meta.json').read_text())
            assert meta['loso_rule'] == 'cluster-strict-v1' and meta['exclude_source'] == source
            assert meta['data_sha256']['messages.csv'] == data_hash
            metrics(f'LOSO {name} {source} likely', preds, meta['threshold_likely'])
            metrics(f'In-distribution {name} {source}', [in_distribution[r['text_hash']] for r in preds], 0.5)
        else:
            meta = json.loads((path/'meta.json').read_text())
            assert meta['rule'] == 'cluster-strict-v1' and meta['exclude_source'] == source
            assert meta['messages_sha256'] == data_hash and meta['split_map_sha256'] == split_hash
PY
```

### URL score replay

```sh
/Users/kiyo/scam-project/.venv/bin/python - <<'PY'
from pathlib import Path
from collections import Counter
import csv

import numpy as np
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score

path = Path('data/final/url_preds.csv')
if not path.is_file():
    path = Path('/Users/kiyo/scam-project') / path
path = path.resolve(strict=True)
assert 'real' not in path.parts and 'phones' not in path.parts
with path.open(encoding='utf-8-sig', newline='') as stream:
    rows = list(csv.DictReader(stream))
print('snapshot', len(rows), Counter(r['task'] for r in rows))
base = [r for r in rows if r['task'] == 'phishing_vs_benign']
print('phishing_vs_benign splits', Counter(r['split'] for r in base))
val = [r for r in base if r['split'] == 'val']
test = [r for r in base if r['split'] == 'test']
eal = [r for r in test if r['source'] == 'ealvaradob']
op = [r for r in rows if r['task'] == 'openphish_heldout']
uh = [r for r in rows if r['task'] == 'urlhaus_heldout']

def scores(group, column):
    return np.array([float(r[column]) for r in group])

def labels(group):
    return np.array([r['label'] == 'phishing' for r in group])

for col, display_cut in (('score_host', 0.537), ('score_full', 0.556)):
    sv, st = scores(val,col), scores(test,col)
    yv, yt = labels(val), labels(test)
    grid = np.unique(np.quantile(sv, np.linspace(0.01, 0.99, 197)))
    cut = max(grid, key=lambda t: f1_score(yv, sv >= t))
    print(col, 'threshold', f'{cut:.3f}', 'display threshold', display_cut,
          'val AUROC', f'{roc_auc_score(yv,sv):.3f}',
          'test AUROC', f'{roc_auc_score(yt,st):.3f}',
          'test AP', f'{average_precision_score(yt,st):.3f}',
          'test F1', f'{f1_score(yt, st >= cut):.3f}',
          'within-source AUROC', f'{roc_auc_score(labels(eal), scores(eal,col)):.3f}')
    for label, group in (('OpenPhish',op), ('URLhaus',uh)):
        print(label, len(group), 'recall', f'{(scores(group,col) >= cut).mean():.3f}')
    if col == 'score_host':
        for name, group in (
            ('Tranco', [r for r in test if r['source'] == 'tranco']),
            ('ealvaradob benign', [r for r in eal if r['label'] == 'benign']),
            ('ealvaradob phish', [r for r in eal if r['label'] == 'phishing']),
        ):
            print(name, f'{(scores(group,col) >= cut).mean():.3f}')
        rounded = np.round(sv, 3)
        c3 = next(float(t) for t in np.unique(rounded[~yv]) if (rounded[~yv] >= t).mean() <= 0.05)
        print('lowest rounded threshold at <=5% benign flags', f'{c3:.3f}')
        for threshold in (display_cut, 0.662, c3):
            print('C3 validation', threshold,
                  'benign FPR', f'{100*(rounded[~yv] >= threshold).mean():.2f}%',
                  'phishing recall', f'{(rounded[yv] >= threshold).mean():.3f}')
PY
```

### APK recipe

```sh
/Users/kiyo/scam-project/.venv/bin/python -B - <<'PY'
from pathlib import Path
import importlib.util
import json

path = Path('src/shield/apps/features_v2.py')
spec = importlib.util.spec_from_file_location('features_v2', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
recipe = json.loads(Path('src/shield/apps/features_v2_columns.json').read_text())['recipe']
assert (module.RECIPE_VERSION, len(module.FEATURES), module.recipe_hash()) == (
    recipe['version'], len(recipe['features']), recipe['hash'])
print('KronoDroid recipe', module.RECIPE_VERSION, len(module.FEATURES), module.recipe_hash())
PY
```

### Git references

```sh
git rev-parse --short HEAD && git rev-parse --short apk-levels && git rev-parse --short 'eval-real-v1^{commit}'
for ref in ee68980 93ddf10 09c29ed 893022d bbd7f74 5afc33e 991e546 8460483 ab75a4d 6714f5c 6025b62 2ad3e67 6cb7dca ae27c9c 48197c7 3a10029 f20f0f5 5fc0f91 16ab13c dfc052d 4bc5daf 5ea6e0a d323140 54f806c 0cbcac9 458a63c; do
  git show -s --format='%h %s' "$ref" && git merge-base --is-ancestor "$ref" HEAD && printf 'ancestor\n'
done
git tag -l 'demo-v3'
```

### App defaults and plan

```sh
rg -n '^(_url_flag|URL_ALONE_MAX_LEVEL|ENGLISH_ONLY|TEXT_HEAD) ?=' src/shield/config.py
rg -n -o 'Lv4c.*implementation pending|Lv[5678][a-z].* (implementation pending|freeze and evaluation pending|not started)' docs/plans/apk_levels.md
```
