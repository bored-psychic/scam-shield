# Kaggle relabel v1: manual preparation and future evaluation

Status on 2026-11-07: **the package was built and verified locally** after the
user authorized column-only inspection of the public translation-parent maps.
All 1,142 translations map to parents: the previously unresolved 994 retain
their labels, two translations of relabelled parents change, and 146 others
retain their labels. No upload, training or model evaluation occurred.
The preparation report records the checks and retained isolated loader tree.
Kaggle training and local model evaluation below are future work.

## Local preparation gate

Use the existing repository `.venv` and offline settings:

```sh
cd /Users/kiyo/scam-project
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export CUDA_VISIBLE_DEVICES='' PYTHONDONTWRITEBYTECODE=1
.venv/bin/python src/prepare_kaggle_relabel_v1.py build
.venv/bin/python src/prepare_kaggle_relabel_v1.py verify
```

The delivered directory already exists: do not run `build` against it. The build
command above documents reproduction only when its fixed destination is absent.
It refuses collisions; `verify` never rebuilds or repairs files. The resumed
build and verify each exited 0. Both focused test commands passed 37 tests each;
the five-path ignore check and final scope checks also passed.

The only additional mapping reads were the exact, pre-announced paths:

- `data/external/indic/translated/translated_final_2026-10-21.csv`: selected
  `text_hash`, `parent_id`, `parent_hash`, `label`.
- `data/external/indic/translate_in/parents_2026-10-07.csv`: selected
  `parent_id`, `parent_hash`, `label`.

The helper prints these paths before opening them, rejects symlinks and
protected/phone folders before access, and joins exact hashes and IDs. The
source construction selects label-0 English parents only from public
`otp_sms_preview`; parents in the main public cohort resolve directly by hash.
No English-parent or translated message text was retained from either mapping
projection, and no raw preview file was needed. Projection fingerprints cover
selected columns, not whole manifest bytes. Unknown authenticity of a public
source remains distinct from its verified parent mapping. Do not weaken the
gate, infer parents from clusters or delete translations to make it pass.

The intended output is `data/kaggle_upload/relabel_v1/`, containing exactly:

- `messages.csv`
- `messages_aug.csv`
- `messages_adv_test.csv`
- `split_map.csv`
- `build_meta.json`

The trainer consumes `label`, not `label_v2`. Main targets become the verified
`label_v2`, including reliable child corrections; `label_orig` retains the old
binary target and `label_v2` remains synchronized. The local analysis found 979
direct changes and two additional translated changes: **981 main changes**, plus
2,402 training-augmentation changes and 141 adversarial changes. These changes
exist only in the upload copies. Preserve every row, order, text, split,
and other non-label field. Do not regenerate text, augmentations or translations.
Keep `split_map.csv` byte-for-byte, with SHA-256:

```text
8263df1c304de7154290f57f648387ddc396cab303630753aa40200619bd4e6c
```

Packaging metadata must say `mask_version = "v2"`, with accurate rows,
`split_map_rows`, `pool_rows = 0`, current CSV hashes and label-change accounting.
It describes already stored v2-masked text, not a fresh masking/build run. The
shipped bundle lacks an explicit mask-version field; `pii.py`, `textprep.py` and
project documentation establish the historical v2 interpretation. Do not invent
historical build flags. Record metadata's own hash outside the upload directory.

Successful future verification must include the unchanged trainer in a fresh,
external, symlink-free temporary tree. The only first-party code is unchanged
`finetune.py`, `realguard.py`, `pii.py`, `textprep.py`, `url_features.py`, plus any
additional dependency proved necessary by inspection. Copy only the verified
five upload files. Use the repository `.venv` interpreter and installed
third-party dependencies without copying or linking the environment. Exclude
repository source/editable imports, deny network and unauthorized file access,
and keep caches in the temporary tree. Do not create private-data directories,
download a tokenizer, train, predict or iterate DataLoaders. Verify mask metadata,
`load_data` with and without augmentation, train/val lists and DataLoader dataset
pairs, and the adversarial file strictly for integrity.

The real-test overlap guard did not run in this check because the isolated copy
contained no private test dataset. It is not reported as passed. Upload text and
split columns are byte-identical to the originals, and only labels changed apart
from audit/metadata fields, so real-test overlap cannot have changed. This
supports low incremental overlap risk; it does not prove zero existing overlap.

The successful load-only tree is retained at
`/private/tmp/scam-shield-kaggle-loadcheck-x715_dxy/`; its complete inventory,
module hashes and path-containment evidence are in the report. Upload-field
equality was verified. Absent probe files also prevented probe-text overlap
checking; path guards are not evidence of text-overlap checking. Do not claim
private or probe text overlap passed.

## Manual Kaggle upload, after all local gates pass

These UI labels are instructions based on the checked-in
`notebooks/kaggle_finetune.ipynb`, not live-verified Kaggle UI. No Kaggle access,
upload, network or training occurred during this preparation.

1. Manually create a new version of the private dataset, or a new **private**
   dataset. Confirm its privacy before and after saving. Upload only the five
   verified files at the dataset root; do not wrap them in a `final/` directory.
   Do not upload the repository, source inputs, reports, pool or phone data.
2. Attach only that exact dataset version to the notebook. Remove older and
   duplicate dataset inputs. Cell 1 searches recursively under `/kaggle/input`
   and requires exactly one copy of every filename, all with the same parent.
   Verify the displayed inventory contains all five files. Removing duplicates
   is necessary even if an old attachment has the same content.
3. `DATA_DIR` is automatically discovered by **cell 1**. Do not add a hardcoded
   dataset path. Keep `EXPECTED_SPLIT_MAP_SHA256` equal to the tripwire above and
   `EXPECTED_MASK_VERSION = "v2"`.
4. For the primary label-only comparison, set the existing cell-1 settings to:

   ```python
   SMOKE = True
   USE_AUG = False
   MAX_LENS = [128]
   LOSO_SOURCES = []
   ```

   The notebook defaults instead use augmentation and lengths `[128, 256]`.
   Those defaults change both the training population and token length and
   would confound this primary comparison. Leave LOSO and held-out scoring off.
5. Select **Settings → Accelerator → GPU T4 x2**. The trainer uses one selected
   CUDA device; the notebook does not implement distributed two-GPU training.
   T4 compute capability 7.5 selects fp16 autocast with GradScaler. A future run
   requires **Internet on** for the repository clone and model download; these
   local offline preparation settings are not Kaggle training settings.
6. Add and attach `GH_TOKEN` through **Add-ons → Secrets**: a fine-grained,
   read-only Contents token for the private repository. Never paste it in code,
   print it, put it in a URL, or store it in `.git/config`. The checked-in clone
   cell obtains it through Kaggle Secrets and passes temporary authentication
   through environment variables. Record the cloned commit and dirty status.
7. Run the notebook cells in order for a future smoke run. Cell 1 should produce
   the argument string `--model muril --max-len 128 --smoke`; cell 5 constructs
   `[sys.executable, "-u", "src/finetune.py", *parts, "--data-dir", DATA_DIR,
   "--out", run_dir]`. The smoke run uses one epoch, 2,000 train rows and capped
   validation; it is a setup check, not an evaluation candidate. Do not add
   `--score-held-out`, `--exclude-source`, `--aug` or a pool input.
8. After a successful smoke run, set `SMOKE = False`, retaining the other three
   settings above, and run all cells for the full candidate. The generated
   argument string is then `--model muril --max-len 128`. Use a fresh output run
   directory. No smoke output can become the primary candidate.
9. Match the shipped recipe: `google/muril-base-cased`, max length 128, three
   epochs, batch 16, learning rate `2e-5`, training seed **42**, warmup 0.06,
   AdamW, weight decay 0.01, gradient clipping 1.0, linear warmup then linear
   decay, class-balanced cross-entropy, and no augmentation. Select the best
   epoch by validation F1 at 0.5; ties retain the earlier epoch. The fold seeds
   below are evaluation grouping seeds, not changes to this training seed.
   Inputs use unchanged `textprep.model_text`: stored-text processing, `<URL>`
   token and 2,000-character model-input cap.
10. Preserve actual dependency versions in the run metadata. The notebook keeps
    Kaggle's torch and most already installed versions, installing missing
    requirements and enforcing the tldextract pin. The shipped run recorded
    torch 2.11.0+cu128, transformers 5.16.1, tokenizers 0.23.1, tldextract 5.4.0,
    scikit-learn 1.6.1, pandas 2.3.3 and NumPy 2.1.3. A future mismatch must be
    disclosed as a recipe/environment limitation, not called an exact label-only
    causal comparison. Do not change notebook code in Kaggle.
11. Download cell 6's zip, which excludes `epoch_*` checkpoints, and the training
    log. Later extract to a **new candidate location**, for example a new
    `models/finetune/candidates/` child selected at that time. This path was not
    created now. Verify settings, input hashes, commit, precision, smoke/limit
    flags, absence of held-out predictions and all recorded versions before
    any scoring. Never replace the shipped bundle, score the private final
    test, or change app model selection automatically.

## Pre-registered future evaluation

This plan is written before any candidate fitting or scoring in this task.
Training, scoring, pool access and candidate adoption require a future task.

**Comparison and cohort.** Compare candidate **MuRIL-relabel** against **shipped
MuRIL v2**, text-head probabilities, on the same local dev-pool cohort, ordered
row identities, original groups, transitive merged groups and fold assignments
used by `reports/relabel_retrain_v1.md`. That report describes 985 rows, 87 fraud,
898 genuine and 579 merged groups; these are historical report counts, not a
new inspection of the pool. No pool data is accessed or uploaded now.

Later reuse the fingerprint-verified existing `cohorts.json`, `folds.json` and
plan identities from the prior experiment. Verify order, labels, fingerprints,
merged identities and assignments before scoring. Do not silently regenerate
folds using changed data, grouping code or library versions; a mismatch blocks
this comparison until explicitly resolved. Use five StratifiedGroupKFold folds
for each seed **20261106, 20261107, 20261108**, preserving original groups and
transitive **normalized character-5 Jaccard ≥ 0.70** merges. The inspected
implementation preserves short nonempty exact strings and does not connect
empty normalized strings. These folds organize the same local evaluation;
neither public-only model trains on a pool fold.

Public-only models may produce each pool prediction once and reuse it across
all fold seeds. Repeated predictions and identical per-seed metrics are not
independent trials. Do not present three copies as three trained models.

**Score spaces, locked before scoring.** Use full-precision candidate softmax
fraud probability from the selected epoch, uncalibrated as in the trainer.
For the shipped comparator use its recorded temperature-calibrated probability
`sigmoid(logit(softmax_P_fraud) / T)`, with
`T = 1.5065782143289785`. Its recorded calibrated Suspicious threshold is
**0.1031542739774774**; calibrated Likely threshold is 0.43649304384109705.
Do not substitute its raw Suspicious threshold, baseline threshold **0.423**,
router risk meter or rounded router scores. Do not calibrate on the pool or
search pool thresholds. Record these score definitions and thresholds with the
future results. This full-precision comparison does not reuse the prior
TF-IDF experiment's three-decimal score rounding.

**Candidate operating threshold.** Before any pool scoring, apply exactly
`finetune.thresholds` to the candidate's **relabelled public validation** labels
and softmax scores. Form
`grid = np.unique(np.quantile(scores, np.linspace(0.01, 0.99, 197)))`, ascending.
Choose Likely at the first maximum of validation F1 over that grid
(`np.argmax`, so equal F1 keeps the lowest grid threshold). Choose the highest
grid threshold whose fraud recall is at least **0.95**; if none qualifies, use
the lowest grid value. The returned Suspicious threshold is the **minimum of
that value and Likely**. Comparisons are `score >= threshold`, so equal-score
rows enter together. This is the trainer's quantile-grid rule and cap, not an
unrestricted search over every observed score. Record achieved validation recall
and the fallback, if used. Lock the exact returned float and the validation/input
fingerprints before pool scoring. Never inherit baseline 0.423 or select a
threshold on the pool.

**Primary metric and PASS.** The primary metric is overall **false-positive
rate at 90% fraud recall (FPR90)**. Use the empirical ROC with equal-score ties
entering together, and linear interpolation between the adjacent TPR/FPR points
that bracket 0.90 (an exact target uses its first attaining point). The
interpolated value need not be achievable by one deterministic threshold.
PASS requires **both**:

- The paired candidate-minus-shipped FPR90 **upper 95% CI bound is < 0**.
- Candidate pool fraud recall at the locked public-validation operating
  threshold is **≥ 0.85**, averaged over the prescribed seed metrics, with
  every seed also reported.

No effect-size minimum, subgroup rescue, post-hoc threshold or additional model
search is added to this rule.

**Bootstrap.** Use **2,000 paired whole-merged-group draws**, random seed
**20261110**. Sample merged groups with replacement, retaining all their rows
and multiplicities. Use identical draws for both heads and all three seeds.
Recompute each seed's metric within each draw, **then average the seed metrics
inside that draw**, and calculate candidate-minus-shipped differences. Do not
pool repeated rows or evaluate an averaged-score ensemble. Use percentile
2.5/97.5 bounds and report valid draws per metric and paired difference.
Undefined one-class metrics are **NA**, never zero-filled; preserve the prior
metric's denominator-based handling for recall/FPR/F1 and NA for undefined ROC
metrics. No candidate or comparator refitting occurs inside these intervals.

**Required reporting.** Report overall FPR90, recall, FPR, F1, AUROC, TP/FP/TN/FN,
row/fraud/genuine/merged-group denominators, valid bootstrap draws, per-seed
metrics, paired differences and PASS/FAIL. Retain the existing subgroup summaries
by keyword bucket, sender kind (including **dlt_header**), language and label
priority. Explicitly discuss loan and registered-sender results without selecting
on them. State coverage and missing predictions. Report undefined metrics as NA
with the reason and denominator. Keep diagnostic output aggregate-only; do not
publish messages, links, names or other phone-derived fields.

**Limitations fixed in advance.** Intervals condition on fitted models and
folds and omit refitting uncertainty. The pool is exploratory, selectively
sampled, single-annotator and previously analyzed after the final-test evaluation;
it is not a clean final-test estimate. Subgroups have small scam denominators,
multiple comparisons and possible grouping error. The prior baseline experiment
removed **six pool-neighbor public training rows** (38,947 of 38,953 retained).
This package must preserve the complete frozen public cohort, including those
six rows. Disclose that training-cohort difference and resulting overlap
limitation; do not silently remove those rows. Neither the unchanged public split
map nor an isolated loader check proves zero existing private or probe overlap.
The relabel audit has no independent historical text-hash anchor. Hindi and
Kannada translations are experimental, not native-speaker-validated guarantees.
No `real_test_v1.csv` access, no final-test claim, and no automatic app switch.
