# reports/roberta_prep: RoBERTa freeze-preparation evidence

**Status: preparation only.** A verified candidate bundle, a documented calibration and threshold decision, an honest validation report and a concrete integration proposal. **Nothing is integrated.** No file under `models/`, `src/`, `tests/`, `frontend/`, `docs/`, `data/` or any config was changed; no commit, merge, push, force-add, reset or clean was run. Every model number in this folder is **validation (development)** (or marked as lock impact on illustrative messages, or invented text). No number is a test result. The pool gate was **not run** and `data/collected/phones/pool.csv` and `data/real/` were never opened.

## Read in this order

1. `REPORT.md`: identity and recipe, data provenance and the family-data verdict, calibration and the recommended verdict policy, contract and language findings, commands with exit codes, unresolved limitations.
2. `INTEGRATION_PROPOSAL.md`: evidence summary, language scope, the contract table with file:line references, the verdict policy and how the two cut-offs interact, the 15-row blast radius with work estimates, stage plan, owner questions.
3. `POOL_GATE_PROTOCOL.md`: the identical pool-gate protocol for RoBERTa as a pre-registration draft, with the edit list for Run A's MuRIL-specific script, locked values, exact commands, PASS definition and the decisions the owner must make first.
4. `freeze_manifest.json`: candidate files and hashes, recipe, trainer-source pin, data hashes and counts, decision, contract, protected-file hashes at preparation time, the hash of every file here.
5. `proposed_calibration_block.json`, `proposed_models_calibration_backup.json`: the calibration block as a **proposal**; neither is applied to any bundle. The bundle as delivered has no calibration block and the app's own class refuses it.

## Scripts and their evidence (all run with `.venv/bin/python -I -B`)

| step | script | evidence written |
|---|---|---|
| identity | `10_extract_inspect.py <zip> <empty dir> <json>` | `10_identity.json` |
| provenance (counts only, no text) | `20_data_provenance.py <json>` | `20_provenance.json` |
| fixed-weights CPU FP32 re-score, input contract, tokenizer lengths | `30_rescore_and_contract.py` | `30_rescore.json/.log`, `30_local_fp32_val_scores.csv` (hash, label, scores; no text) |
| calibration, cut-offs, flag policy, meter, verdict tables, cluster bootstrap | `40_calibration_thresholds.py` | `40_calibration.json/.log` |
| paired comparison with the corrected-label reference MuRIL; language-by-label counts | `45_compare_reference.py` | `45_compare_reference.json/.log` |
| the app's own `MurilScorer` on a scratch copy with the proposed block; language detector; routing prototype | `50_app_contract_dry_run.py` | `50_app_contract.json/.log` |
| device (MPS against CPU) and latency | `52_device_and_latency.py` | `52_device_and_latency.json/.log` |
| the same invented sentences through the shipped head | `55_invented_vs_shipped.py` | `55_invented_vs_shipped.json` |
| lock impact, 23 demo messages through the real router | `60_lock_impact.py` | `60_lock_impact.json/.log` |
| lock impact, all 15 chips through `/api/check` | `61_chip_lock_impact_api.py` | `61_chip_lock_impact_api.json/.log` |
| existing tests, six files, audit hook | `70_safe_test_runner.py` | `70_tests_default.log`, `70_tests_baseline.log` |
| Run A frozen-file drift | `80_runA_fingerprint_drift.py` | `80_runA_fingerprint_drift.json` |
| manifest | `90_build_manifest.py` (run last) | `freeze_manifest.json`, `90_manifest.log`, the two proposal files |

Each script installs an audit hook that denies `data/real`, `data/collected`, `data/probe`, `eval_real.py`, network sockets, imports of `realguard` / `eval_real` / `finetune` / `calibrate_text_head` / `intake_*`, and any write inside the repository outside this folder. This is Python-level defence in depth, not an OS sandbox.

## Re-running

The ZIP is extracted into a temporary directory outside the repository (a new, empty directory every time; never put it on `sys.path`):

```sh
cd /Users/kiyo/scam-project
D=$(mktemp -d /private/tmp/roberta-extract-XXXXXX)
.venv/bin/python -I -B reports/roberta_prep/10_extract_inspect.py /Users/kiyo/Downloads/roberta_len128_b64_20261117T121457883495Z.zip "$D" reports/roberta_prep/10_identity.json
```

Later steps take the extracted `.../roberta_len128_b64_20261117T121457883495Z` directory and a fresh empty `TLDEXTRACT_CACHE` directory as arguments (see each script's docstring). `50_`, `60_`, `61_` and `52_` also need the scratch copy `candidate_proposed/` that `50_` builds next to the extraction (a symlink to `model/` plus a `shield_meta.json` with the proposed calibration block).

## Earlier-pass files (kept, untouched)

Present when I started and **not produced or modified by this pass**: `inspect_candidate.py`, `analyse_validation.py`, `inspection.json`, `inspection.log`, `validation_development.json`, `validation_run.log`. I re-verified rather than trusted them: their identity hashes and English temperature (1.526618006535079) agree with this pass. They map the saved cut-offs through the **English-only** temperature (calibrated pair 0.4165 / 0.7789); this pass follows the app's own procedure (all 5,267 rows, T 1.5221619148695178; rule-derived pair 0.4163 / 0.7797). Decisions on validation are identical for both.

## Repository state at completion

* Branch `roberta-prep`; HEAD `9bc3dcffbac5e13eeeaadb71bf10ea5a4f621c42`.
* `git status --short` is identical to the state at the start of this task: five modified frontend files (`frontend/e2e/result-v3.mjs`, `frontend/src/components/Globe.tsx`, `Result.tsx`, `VerdictPanel.tsx`, `frontend/src/styles/result.css`, all pre-existing) and the same untracked entries; `reports/roberta_prep/` was already untracked.
* `git diff --stat` on `models`, `src`, `tests`, `docs`, `data`, `AGENTS.md`, `CLAUDE.md`, `pyproject.toml`: empty. No file in those trees, nor in `frontend/src` / `frontend/e2e`, is newer than this session's start.
* The extraction, the scratch calibration copy and the temporary caches live outside the repository (`/private/tmp/...`).
