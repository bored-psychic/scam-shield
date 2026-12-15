# APK research platform: Levels 1–8 specification

Draft for owner review, written 2026-11-22. Branch `apk-levels`, cut from `codex/weekend` at `8ddb680`.

See [section 15](#15-schedule-and-roles) for current schedule targets and [section 14](#14-progress) for implementation status. The original estimates are in section 2, `TODO.md` and the Project doc `apk-research-timeline.md`. This file defines each level: what it is, what already exists in the repo, what "done" means, and what it needs from the owner. Codex / Claude Code prompts are written from this file, one slice per prompt. Nothing here changes a verdict until a slice is built and its gates pass.

## 0. Names

- **Level N**: this roadmap (Levels 1–8).
- **Slice L1a … L3**: the 8 Nov handoff slices (`docs/handoff/apk_scan_handoff_2026-11-08.md`, `docs/apk_checks.md`). They are inputs to Levels 1–3, not the same thing.
- **Slice ids in this file** are `Lv<level><letter>`, for example `Lv1a`. They never reuse `L1a`.
- Existing evidence ids keep their names (`apps.no_launcher`, `apps.dex_telegram`, …). The Link tab's `G1` (gambling links) is unrelated to the APK `gambling_*` ids.

## 1. Rules for every level (copy into every prompt)

1. Static analysis only. Never download, install or run an APK. No real APK or malware in any test: fixtures are synthetic and built in test code (`scripts/make_demo_apk.py` style). The owner's files in `data/demo_apks/` are git-ignored. An agent may run the existing static parser on them locally to report structural facts (resource-table format, counts, which budget was hit). Their strings, names and bytes never go into a test, a commit, a fixture or a report quote; a regression fixture rebuilds the same structure synthetically.
2. No network except through `src/shield/core/net.py`. Strings found in an APK are data and are never fetched.
3. Datasets are pre-extracted feature tables only. The owner approves each one (dataset, version, licence, URL) before it is downloaded. Each is recorded in `data/sources.yaml` and fetched through the existing exact-host training-data kind in `net.py` (the `scripts/fetch_apk_features.py` pattern).
4. No new dependency without the owner's OK. `requirements.txt` pins scikit-learn 1.9.1, numpy and cryptography 50.0.2 (Lv3b, O4, with cffi 2.1.1 and pycparser 3.12). O5 approved LightGBM, pinned at 4.7.0 in `54f806c`. Lv5a model comparison is pending.
5. Report schema `"6"` stays unless the owner approves a bump. O6 keeps the Lv6b research view separate, using its own development-only endpoint and export.
6. Signals and models can raise the level. The protected-code rule and the Lv3e-2 missing-code rule can turn No warning signs found into Can't judge. A model adds at most **Suspicious** until a Level 7 evaluation approves more for its category.
7. Wording: "static evidence", "warning sign, not proof", "predicted threat category". Never "safe", "genuine", "approved", "malware-free" or "detects malware". Formal copy, no contractions.
8. Never read, list or change `data/real/`. Use specific paths only (`data/reference/…`).
9. Agents do not commit, merge or push. The owner commits with explicit file names. Never `git add .`, `git add -f` or `git clean -x`.
10. Never loosen, skip or delete a test to make it pass. A stale assertion after a deliberate contract change is updated, and the report states old vs new.
11. After each slice, append a worklog entry to `docs/handoff/apk_scan_worklog.md` (format in section 9 of the handoff) and tick the slice in section 14 below.

## 2. Levels at a glance

The dates and milestones below are original estimates. [Section 15](#15-schedule-and-roles) records the current targets.

| Level | Name | Goal | Status on 24 Nov 2026 (`apk-levels` at `ee68980`) | Original date estimates |
|---|---|---|---|---|
| 1 | Reliable baseline | Rule fixes, threat categories, one evidence-record format | Lv1a–Lv1c committed on `apk-levels`. Lv1a and Lv1a-F6 improve the baseline rules, Lv1b adds threat categories and evidence records, and Lv1c (`8460483`) adds the category summary and coverage facts. | 9–22 Nov, slips to 23 Nov–1 Dec |
| 2 | Benchmark protocol | Dataset audit, aligned features, family and date splits, metrics, India fixture suite | Lv2a–Lv2d committed. KronoDroid real-device v1 approved, recipe v2.1 aligned, splits and metrics [pre-registered](apk_benchmark_prereg_v1.md), and the [India fixture suite](../../reports/apk_india_suite_v1.md) added. | Same as Level 1 |
| 3 | Richer static analysis | Resource and code features, real signature verification, source attribution | Lv3a–Lv3e-2 committed on `apk-levels`. Bounded DEX structure and app/SDK attribution, static signature verification in Lv3b (`ae27c9c`), signer metadata, native library listing, base-only bundle analysis and missing-code handling. See [coverage limits](../apk_checks.md#lv3a-dex-structure). | 23 Nov–13 Dec |
| 4 | Stable prototype | Worker process, hard limits, timeout, cancellation, recovery; one combined assessment | Lv4a (`16ab13c`) and Lv4b (`dfc052d`, merge `4bc5daf`) committed on `apk-levels`. The worker pool isolates uploads by default and cancels jobs on client disconnect. Lv4c combined assessment is pending. | 14–27 Dec |
| 5 | Detection models | General malware model on aligned features, model comparison, calibration | The slice L3 permission-only logistic regression can raise the result to Suspicious at most. [Level 5 data readiness](../../reports/lv5_data_readiness.md) and dependency pins are committed. Level 5 model comparison is pending. | Part with Level 3, rest 28 Dec–17 Jan |
| 6 | Indicators and evidence explorer | Phishing / impersonation, privacy, loader indicators; research view and export | Some indicators exist as single signals. The [Lv6a impersonation inventory](../../reports/lv6a_impersonation_inventory.md) is committed. The Lv6 indicators and research view are pending. | 28 Dec–17 Jan |
| 7 | Independent evaluation | Freeze a candidate; score unseen families and later dates once; error analysis | The [freeze checklist](../../reports/lv7_freeze_checklist.md) is committed. Candidate freeze and evaluation are pending. | 18–31 Jan |
| 8 | Advanced analysis | Bounded code paths, SDK attribution, version comparison, targeted OCR | Not started | Mar–Apr 2027 |

Original milestones: **31 Dec 2026** prototype (Levels 1–4 plus the first Level 5 model). **28 Feb 2027** evaluated first release (Levels 5–7 for the categories with enough labels). **Mar–Aug 2027** Level 8 and the paper.

## 3. Shared definitions (built in Level 1, used by every later level)

### 3.1 Threat categories

**Approved by the owner on 2026-11-22.** A fixed list in a new module, `src/shield/apps/threat_labels.py`. Do not name it `threats.py`: `src/shield/messages/threats.py` already uses that name. Every category has an id, a formal user-facing name, a one-line definition, and a **stage**:

- `indicator`: rules only, not evaluated. This is the start stage for every category.
- `detector`: a model or rule set evaluated under Level 7 for this category. Only a Level 7 report can promote a category to `detector`.

| id | Name shown | Definition | Existing evidence that maps to it |
|---|---|---|---|
| `loan_predatory` | Predatory loan app signs | Loan app that is unlisted, asks for invasive access, or asks for fees first | `loan_profile`, `rbi_unlisted`, `dex_contacts_network`, `loan_answer`, `advance_fee_answer`, `loan_disguised` |
| `gambling_real_money` | Real-money gambling signs | Betting, satta, colour prediction or real-money rummy, with deposit or withdrawal | `gambling_keywords`, `gambling_source`, `deposit_answer`, `dex_webview` (Likely tier only, that is with gambling wording; at Noted it is supporting information), `gambling_disguised`, `gambling_name_weak`, `gambling_content`, `gambling_content_partial`, `gambling_code_strings` (the `gambling_assessment` fact summarises the last three) |
| `phishing_impersonation` | Impersonation signs | Copies a known app's name or identity | `copycat`, `signer_mismatch`, `unusual_label` |
| `sms_otp_theft` | SMS or OTP interception signs | Reads, intercepts or forwards SMS or notifications | `sms`, `sms_interception`, `notification_listener`, `notification_sms`, `dex_sms` |
| `spyware_data_theft` | Personal-data collection signs | Collects contacts, call logs or media and has an outbound channel | `contacts_sms`, `dex_telegram`, `dex_destination`, `dex_clipboard_upi` |
| `banking_overlay` | Screen-control signs | Accessibility or overlay abuse that can read or cover other apps | `accessibility`, `overlay`, `accessibility_sensitive`, `dex_accessibility_overlay`, `accessibility_packages` |
| `dropper_loader` | Hidden-installer signs | Loads or installs code after installation | `install`, `privileged_install`, `dex_loading`, `package_management` |
| `device_control` | Device-control signs | Hides itself, persists, administers the device, or uses root or a shell | `no_launcher`, `hidden_sensitive`, `device_admin`, `admin_hidden`, `boot_service`, `dex_control`, `dex_shell` (root and shell strings, including the `su` marker) |
| `adware_riskware` | Adware or riskware (model only) | Dataset category only; no runtime rule | none |
| `code_not_visible` | Code could not be inspected | Protected or opaque code | `packed_library`, `packed_assets`, `code_visibility` |

Supporting information that maps to no category: `debuggable`, `debug_certificate`, `cleartext`, `exported_unguarded`, `old_target_sdk`, `old_target_dangerous`, `icon_label_metadata`, `launcher_unknown`, `export_unknown`, `debug_configuration_unknown`, `label_package_mismatch`, `delivery`, `ap11_context`, `ap11_filename`, `source_unknown`, `permission_profile`, `hash_malicious`, `apk_no_signals`, `apk_unreadable`, `signature_invalid` (Lv3b, OWNER DECISION OD4), and `dex_webview` below Likely. Lv1b checks that every evidence id `check_apk` can emit is either mapped or listed here (`tests/test_apk_lv1b.py` L2). A test fails on any id that is neither. The full id table with file and line is in `docs/plans/apk_lv1b_design.md` section 2.

Dataset label mapping (used in Level 2, verified against each dataset's own documentation before use):
- CICMalDroid 2020: Banking → `banking_overlay`; SMS malware → `sms_otp_theft`; Adware, Riskware → `adware_riskware`; Benign → benign.
- CCCS-CIC-AndMal-2020: Trojan-Banker → `banking_overlay`; Trojan-SMS → `sms_otp_theft`; Trojan-Spy → `spyware_data_theft`; Trojan-Dropper → `dropper_loader`; Ransomware → `device_control`; Adware, Riskware, PUA, Scareware → `adware_riskware`; Backdoor, Trojan, File Infector, No Category, Zero-day → malware with no category (they count for the general malware model only).
- No public dataset covers `loan_predatory`, `gambling_real_money` or `phishing_impersonation` for India. Those three stay `indicator` and are measured only on the India fixture suite (section 5, Lv2d) and the owner's permitted examples.

### 3.2 Evidence record

One internal record per finding. It is the single source for Report evidence, facts, the category summary and (from Level 6) the research view.

```
EvidenceRecord:
  id            'apps.<key>'                      # unchanged ids
  category      threat_labels id or None
  tier          'info' | 'suspicious' | 'likely'
  source        'manifest' | 'certificate' | 'dex_strings' | 'resources' | 'bundled_text' | 'archive_layout'
                | 'answers' | 'rbi_list' | 'catalogue' | 'model' | 'hash_reputation' | 'signature'   # 'signature' since Lv3b
  scope         'app_code' | 'sdk_code' | 'unreferenced' | 'unknown'
  coverage      'complete' | 'partial' | 'not_assessed'
  title, detail formal copy (existing strings)
  tag, effect, shown_source   the existing Evidence fields, kept so that the Report is rebuilt byte for byte
  counts        small dict of integers only, e.g. {'dex_hits': 3}; never raw strings
```

Rules: the record holds no raw APK text, URL, token, phone number or UPI id. `counts` holds integers only. The Report built from the records must match today's Report byte for byte for every existing fixture (golden check, section 12). Coverage facts are added in Lv1c. In Level 1 the records are internal only: schema 6 carries them through the existing `Evidence` and `Fact` fields.

### 3.3 Coverage

Every analysis returns internal coverage rows for manifest, certificate, DEX strings, resources, bundled text, native libraries, signature verification, DEX structure and bundle layout. Each row is `complete`, `partial` (a budget was hit or something was unsupported) or `not_assessed`. "No warning signs found" requires manifest and DEX-string coverage of `complete` or `partial` and no protection clue. Since Lv3e-2, both DEX rows are `not_assessed` when the APK or the bundle's base has no DEX member. Bundled text with no candidates is `complete` with a zero count.

## 4. Level 1: reliable baseline

**Goal.** Fix known rule failures, add the threat categories and the evidence record, and change no verdict except the documented fixes.

| Slice | What | Files | Model / effort |
|---|---|---|---|
| Lv1a | **Rule fixes.** (1) The APK check uses the substring regex `loan\|cash\|credit\|rupee\|lend\|udhaar\|karz` (`apk.py`), while the lookup uses whole words (`lending.py`, D38). Make the APK check use `lending.words()`. Record the CashKaro-style false flag and the package-only RBI limit from BUGS.md (D38 limits 1–3) as tests. (2) Fix F1, F3 and F4 from the live check (section 4.1) and record F2; each fix gets a synthetic regression fixture with the same structure, never the file itself. (3) Write each fix in BUGS.md with before / after. | `apk.py`, `lending.py`, `tests/test_apk_l1b.py`, new `tests/test_apk_lv1.py`, BUGS.md | Sonnet high |
| Lv1b | **Threat categories and evidence records.** Add `threat_labels.py` (section 3.1) and `evidence.py` (the `EvidenceRecord` of section 3.2 and the coverage rows of section 3.3). `analyse_apk` builds records first, then the Report from them, and returns the Report, the records and the coverage rows; `check_apk` returns its Report. Coverage and the category summary stay internal in Lv1b (owner decision Q1 = option b, 2026-11-22): no new Report fact; Lv1c adds the `coverage_<part>` facts with the frontend work. Add a mapping test (every emitted id is mapped or listed) and a golden check (every Report byte-identical to before). Design: `docs/plans/apk_lv1b_design.md`. | new `src/shield/apps/threat_labels.py`, new `src/shield/apps/evidence.py`, `apk.py`, `gambling_content.py` (one field), new `tests/test_apk_lv1b.py` | Opus xhigh design check, then Sonnet high build |
| Lv1c | **Category summary in the result.** A short "What this file shows" line per category with at least one Suspicious or Likely finding, under the existing findings and inside Technical details. No new animation, 14 px minimum text, both themes, axe and contrast clean. Also add the coverage rows as Report facts `coverage_<part>` (backend `apk.py`; copy approved by the owner; the copy says what was parsed, never "code examined", and a file with no code files says so), regenerate `apk.json` with `dump_apk_fixture.py` and list the Lv1a drift it brings in separately, and add a backend test that locks `apk.json` to the engine, as `test_lookup_frontend_fixtures_match_engine` does for `apps.json`. **Owner decisions recorded 2026-11-22 (Lv1b Q3 and F2):** (1) findings that raise the level but map to supporting information (`ap11_context`, `ap11_filename`, `delivery`, `permission_profile`, `hash_malicious`, `debug_certificate`, `old_target_dangerous`) are not a category; when the category summary is empty but the level is Suspicious or Likely scam, Lv1c shows a fallback line instead of an empty list. (3) Since Lv3c the check reads invoke and const-string instructions, so the APK limitation note that says executable instructions are outside the check must be rewritten in Lv1c (owner approves the copy). (2) Categories supported only by DEX-string evidence (for example `dropper_loader` from `dex_loading`, `device_control` from `dex_shell`) must be shown as weaker or withheld until Lv3c attributes code to the app or to an SDK (live-check finding F2, section 4.1). | `frontend/src/components/Result.tsx` or `VerdictPanel.tsx`, `apk.py`, `frontend/src/lib/__fixtures__/apk.json`, `tests/test_apk_lv1b.py`, e2e `apps.mjs`, `axe.mjs`, `contrast.mjs` | Sonnet medium |

**Lv1b Q2:** The owner chose `complete` with zero files for absent DEX strings to preserve verdicts during Lv1b. Lv3e-2 reverses that holding decision and records `not_assessed` for both DEX rows when no DEX member is present.

**Done when:** all gates pass (section 12); every evidence id is mapped or listed; the golden check shows no difference except the listed fixes; BUGS.md has the before / after for each fix; `docs/apk_checks.md` has a "Level 1" section.

**Needs from the owner:** nothing more for Level 1 (O1 and O2 done on 2026-11-22).

### 4.1 Live check results, 2026-11-22 (input to Lv1a)

Both files were uploaded in App tab > App file by the owner. Both returned **Suspicious**. The level is acceptable (G1 policy: gambling alone is Suspicious, not Likely scam), but the reasons shown are generic code clues, not what the files actually show.

| # | File | What the check showed | What went wrong | Fix |
|---|---|---|---|---|
| F1 | `yonoarcade_test1.apk` (package `com.arcade.games.yo`) | App label "Not readable"; gambling check "Could not fully assess gambling content" (partial) | The label is a resource reference that was not resolved, so the name-based gambling check had nothing to read, and the content scan stopped partway. | Lv1a: find which resource-table format or budget caused it (static parser, structural facts only) and support it, or add the budget; synthetic fixture with the same structure. |
| F2 | same | The only Caution is `dex_loading` (loader strings); `exported_unguarded`, `cleartext` and `dex_destination` are Noted | Loader strings are common in ordinary ad and analytics SDKs, so the verdict rests on a weak clue. | No tier change in Level 1. Lv3c (SDK scope) fixes it properly; Lv1a records it in BUGS.md. |
| F3 | `feelthe.antiques.rightnow_local.apk` (label "Rummy Go X") | No finding about the name | The label and the package share no word. A disguised package is a common way to hide a gambling app, but no rule compares them. | Lv1a: new `label_package_mismatch`, Noted alone (ordinary apps can differ, for example a brand label on an older package name); Suspicious with gambling or loan wording. Near-miss tests required. |
| F4 | same | "Rummy-related app name; real-money play is unconfirmed" appears only in the Gambling check card | The weak rummy clue never reaches "What looks wrong", so the user sees overlay and shell clues instead of "this looks like a rummy app". | Lv1a: show the rummy name clue as a Noted reason; with F3 it becomes Suspicious (`gambling_disguised`, category `gambling_real_money`). |
| F5 | both | The App file tile lists permissions | The tile is cut at 8 lines (`.rv-facts`, `-webkit-line-clamp: 8`, `frontend/src/styles/result.css`) with no "more" cue. In file 2 the hidden part includes `SYSTEM_ALERT_WINDOW`, the permission behind warning 1, and in both files the signer row is hidden. | Lv1c: a visible "+N more" line that opens the full list, and the permissions behind the shown warnings listed first. |
| F6 | yonoarcade, found after the Lv1a full scan | Both gambling wording families appeared in the card, outside the three reasons. | Content clues lacked per-hit sources and produced no evidence. | Fixed in Lv1a-F6. Bundled or resource hits across files produce a priority Suspicious reason. Betting-only and DEX-only hits are Noted. |

## 5. Level 2: benchmark protocol

**Goal.** Fix in writing, before any new model is trained, how every APK detector will be measured. This is the APK version of the splits-v3 pre-registration.

| Slice | What | Output | Model / effort |
|---|---|---|---|
| Lv2a | **Dataset audit (desk research, no downloads).** For each candidate, record: owner and URL, licence and terms, row count, label definition, family ids (yes/no), dates (yes/no), feature types, how many features our parser can produce, known problems. Candidates: TUNADROMD (already used, CC BY 4.0), NATICUSdroid (UCI, 29,333 apps from 2010–2019, 86 permission features), KronoDroid (timestamps, 240 families on the real-device set, 200 static features; licence to verify), CICMalDroid 2020 (5 categories; static features include intents, permissions, file-type counts, obfuscation; terms to verify), CCCS-CIC-AndMal-2020 (14 categories, 191 families, static manifest and API features; terms to verify), Drebin feature vectors (families, older than 2013; access terms to verify). Pick at most two for the owner to approve. | `reports/apk_dataset_audit_v1.md` | Opus xhigh |
| Lv2b | **Aligned feature recipe.** A versioned list of features our parser extracts from an uploaded APK **and** the dataset provides: permissions, intent actions, component counts by type, SDK levels, and API or string markers only where they exist on both sides. Shipped as `src/shield/apps/features_v2.py`, with a feature-recipe hash like slice L3's. A test checks that the extractor's output on synthetic fixtures matches the recipe. Lv2b shipped v2 with 160 requested-permission features. Lv2c updated it to [v2.1 with 166 requested-permission features and a new digest](apk_benchmark_prereg_v1.md#population-and-recipe). | code + tests | Sonnet high |
| Lv2c | **Splits and metrics, frozen before training.** Per approved dataset: (1) a **family-held-out** split: draw eligible whole families in seeded order, cap evaluation support at 400 rows per family and top up each evaluation side to 15 families and 2,500 malware rows after package de-duplication; (2) a **time** split: train before a cut date, test after it (KronoDroid dates); (3) duplicate and identical-profile grouping as in slice L3. Metrics: ROC AUC, PR AUC, recall at FPR 1% and 5%, per category and per family bucket, with 95% group-bootstrap intervals. A pre-set acceptance rule per model (beats the permission-only LR from slice L3 on PR AUC, lower interval bound above it). Written as a pre-registration, committed and hashed before Level 5 trains. | `docs/plans/apk_benchmark_prereg_v1.md`, `src/apk_splits.py`, split files under `data/reference/apk_benchmark/` (git-ignored) with SHA-256 in the prereg | Sonnet high |
| Lv2d | **India fixture suite.** Synthetic, non-installable fixtures built by code for the three India-only categories: loan (listed, unlisted, unlisted with invasive access, advance-fee answer), gambling (keyword only, wrapper, deposit wording in resources, rummy educational near-miss), impersonation (bank-like label, copycat package). Each fixture has an expected level and expected categories. This suite measures rule behaviour, not real-world accuracy, and the reports say so. | `tests/fixtures_apk_india.py`, `tests/test_apk_india_suite.py`, `reports/apk_india_suite_v1.md` | Sonnet high |

**Done when:** the audit is written; the owner has approved at most two datasets; the prereg is committed with its hash recorded in this file and in TODO.md; the India suite runs in the gates.

**Needs from the owner:** dataset and licence approval (rule 3); a second person to review the category mapping on a sample of 50 rows, if one is available (otherwise single-annotator, stated).

## 6. Level 3: richer static analysis

**Goal.** See more of the file, statically and within budgets, and say where each clue came from.

| Slice | What | Notes | Model / effort |
|---|---|---|---|
| Lv3a | **DEX structure beyond strings.** Read `type_ids`, `method_ids`, `class_defs` (descriptors only, no bytecode). Output: class and package namespace counts, framework API references by method id (for example `SmsManager.sendTextMessage` as a method reference, not a string), and the number of app classes. These replace string-only matches where possible: a method reference is stronger evidence than a string. | Reuse `dex_strings.Budget`; new caps for type, method and class ids, recorded in the `docs/apk_checks.md` limits table | Sonnet high |
| Lv3b | **Signature verification.** Lv3b uses `cryptography` (O4) to verify v1 (JAR), v2, v3 and v3.1 signatures statically. A provable signature, digest or signing-key failure gives **Likely scam**. A verified signature is a fact only and never lowers a level. See [supported schemes, outcomes and limits](../apk_checks.md#lv3b-apk-signature-verification). | [Lv3b design](apk_lv3b_design.md) | Opus xhigh design, Sonnet high build |
| Lv3c | **Source attribution.** The cited SDK catalogue is `src/shield/apps/sdk_namespaces.json`. A complete instruction walk assigns `app_code` when a matching site is in app code, `sdk_code` when all sites are in known SDK code, and `unreferenced` when there are no matching sites. Incomplete or unavailable attribution is `unknown`. Findings only in SDK code are shown one tier weaker with a floor of Noted. | Never infer scope from strings alone | Sonnet high |
| Lv3d | **Resources and native libraries.** Resolve the label and strings for the default configuration (exists for gambling) and reuse that for every rule. List `lib/<abi>/*.so` names and sizes (names only, no ELF parsing in Level 3) for packer and loader clues. | Coverage rows for both | Sonnet medium |
| Lv3e | **App bundles and disguised files.** Accept `.xapk` and `.apks` containers, unwrap one level and analyse only the selected base APK with the existing reader and budgets. Count split APKs from the ZIP directory without opening them. Recognise an Android app by content, not name, and add a warning when the file name claims another type (for example `invoice.pdf.apk`, or an APK renamed `.zip` or `.pdf`). `.apkm` only after its layout is verified. `.aab` and `.ipa` out of scope. | Shared wrapper and inner APK budgets. See [bundle coverage](../apk_checks.md#lv3e-1-app-bundles-and-disguised-app-files). | Sonnet high |

**Done when:** each slice has synthetic fixtures (including malformed and over-budget cases), the limits table is updated, and the golden check shows only the intended changes.

## 7. Level 4: stable prototype

**Goal.** A hostile file cannot hang, crash or exhaust the API. One combined, explainable result.

| Slice | What | Model / effort |
|---|---|---|
| Lv4a | **Worker process.** Run `check_apk` in a lazy `spawn` pool (default 2 workers, 4 FIFO waiting jobs). The parent enforces a 60-second dispatch deadline. Each worker samples peak RSS against 1,536 MiB and sets a secondary `RLIMIT_AS` on Linux. Uploads move through in-memory pipes. A full queue, timeout, crash or memory kill returns its fixed schema-6 `cant_judge` Report with HTTP 200. Failed workers are replaced and the development endpoint exposes integer counters. [Lv4a design](apk_lv4a_design.md) | Opus xhigh design, Sonnet high build |
| Lv4b | **Cancellation and health display.** A client disconnect removes a waiting job or replaces the worker running it. Cancellation counters appear on the development-only pool status page. [Implemented behaviour](../apk_checks.md#lv4b-client-disconnect-cancellation) and [design](apk_lv4b_design.md). | Sonnet high |
| Lv4c | **Combined assessment.** One function joins the rule tiers, the gambling assessment, the model signal (Level 5) and the coverage into the final level and an ordered list of the top three reasons by category. Same monotonic rules (section 1, rule 6). | Sonnet high |

**Done when:** the four failure tests pass on both text heads, the upload path never returns 500 in the e2e suite, and `docs/apk_checks.md` "Scope differences" no longer says "no process isolation".

## 8. Level 5: detection models

**Goal.** A general malware likelihood model trained on aligned features, compared fairly against simpler models.

| Slice | What | Model / effort |
|---|---|---|
| Lv5a | **Model comparison on the Level 2 splits.** Compare logistic regression, scikit-learn `HistGradientBoostingClassifier` and LightGBM (approved in O5 and pinned in `54f806c`). Tune hyperparameters and threshold on validation only. Report every metric in the prereg, per split, with intervals. | Sonnet high |
| Lv5b | **Wire and ship the designated LightGBM model.** Replace L3 at the same call site with the validation-locked A LightGBM bundle and require a genuine PASS or the explicit owner-override acceptance record in the [Lv5a design](apk_lv5a_design.md#10-what-the-trained-bundle-records). Retain `apps.permission_profile` at Suspicious at most (OD14). `SHIELD_APK_MODEL=0` or a `SHIELD_APK_CLASSIFIER` value other than `1` disables the model. Independently, `apps.permission_flood` raises more than 4,096 distinct permission names to at least Suspicious (OD11). The owner installs the bundle and runs the memory, benchmark and demo checks. | Sonnet high |
| Lv5c | **Category models (only where labels allow).** One-vs-rest per category with at least 300 training rows across at least 5 families. Otherwise the category stays `indicator`. | Sonnet high |

**Done when:** the comparison report exists (`reports/apk_models_v2.md`), the test split has been scored once per model (cached, like `reports/eval_preds/`), and the shipped model passes its pre-set rule.

## 9. Level 6: indicators and evidence explorer

| Slice | What | Model / effort |
|---|---|---|
| Lv6a | **Indicators.** Phishing / impersonation: bank, UPI or government brand words in the label or resolved strings, combined with a package outside the brand's namespace (a cited brand list, no guessed identities). Privacy: count of sensitive data permissions plus outbound-channel references, shown as a profile, not a verdict. Loader: `dex_loading` with an install permission or a downloaded-file path pattern. A text classifier on resource strings only if Lv2d shows a gap that rules cannot fix; it reuses `textprep.model_text` (rule 11 in CLAUDE.md) and stays at Suspicious at most. | Sonnet high |
| Lv6b | **Research view.** A development-only page (not in the user tabs) that lists every evidence record with category, tier, source, scope and coverage, and exports one JSON file per analysis with no raw strings. **Owner decision:** keep it outside the Report (schema 6), or bump to schema 7 with an `evidence_records` field. | Opus xhigh contract, Sonnet medium build |

**Done when:** each new indicator has positive and near-miss fixtures, axe and contrast pass on the research view, and the export contains no raw APK text (asserted by a test).

## 10. Level 7: independent evaluation

**Goal.** One honest, single-use measurement of the frozen candidate.

| Slice | What | Model / effort |
|---|---|---|
| Lv7a | **Freeze.** Tag `apk-candidate-v1`; record model, recipe, rule-file and split hashes in `reports/apk_eval_ledger.md`. | Haiku low |
| Lv7b | **Score once.** Held-out families and the time split from Lv2c, plus the India fixture suite. One ledger line per run; a second run needs a written reason, like `eval_real.py --again`. | Sonnet high |
| Lv7c | **Error analysis.** False alarms and misses by category, family, SDK scope and coverage; abstain (Can't judge) rate; interval widths. Categories that pass their prereg rule become `detector`; the others stay `indicator`. A second reviewer checks a sample of 50 errors if one is available. | Opus xhigh |

**Done when:** `reports/apk_eval_v1.md` exists, every category has a stage with its reason, and the copy for `detector` categories is approved by the owner.

## 11. Level 8: advanced analysis (research)

Each item is an experiment with its own short plan and report. Nothing ships without the gates and a Level 7-style evaluation.

| Slice | What |
|---|---|
| Lv8a | **Bounded code paths.** Read `code_item` instructions for `invoke-*` and `const-string` only (no execution, no full decompiler), within new budgets, to link a sensitive API call to the method that holds it and to the strings it uses (for example a Telegram endpoint used in the same method as an SMS read). |
| Lv8b | **SDK attribution v2.** Library detection by class-hierarchy fingerprints, so an SDK is recognised even when its namespace is renamed. |
| Lv8c | **Version comparison.** Two uploads of the same package: differences in permissions, components, signer and SDK level, shown as a change list ("This version adds SMS reading"). |
| Lv8d | **Targeted OCR.** Local Tesseract on a bounded number of bundled images (names matching splash, banner or offer patterns) to find gambling or loan wording drawn as images. Reuses the screenshot OCR path; images are never stored or sent. |
| Lv8e | **Temporal and family benchmarks, evidence graphs, counterfactuals.** For the paper: drift over time, "which single finding would change the level", and an independent reproduction of Lv7b. |

## 12. Gates for every slice

Backend (both text heads), from `~/scam-project`:
```
export TLDEXTRACT_CACHE="$(mktemp -d)/tldextract" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 SHIELD_LIVE_CHECKS=0
.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apps.py tests/test_api.py tests/test_apk.py tests/test_apk_l1a.py tests/test_apk_l1b.py tests/test_dex_strings.py tests/test_apk_l2b.py tests/test_apk_optional.py tests/test_gambling_content.py tests/test_apk_lv1.py tests/test_apk_lv1b.py tests/test_apk_lv2b.py tests/test_apk_lv2c.py tests/test_apk_india_suite.py tests/test_apk_lv3a.py tests/test_apk_lv3c.py tests/test_apk_lv3d.py tests/test_apk_lv3e1.py tests/test_apk_lv3e2.py tests/test_apk_lv1c.py tests/test_apk_lv4a.py tests/test_apk_lv3b.py tests/test_apk_lv4b.py
SHIELD_TEXT_HEAD=baseline <same command>
```
- Both runs exit 0. Counts never drop below the last recorded baseline (check the worklog STATE block). Every new slice test file is appended to this list; never drop a file from it. In zsh, put the file list in a variable and expand it with `${=T}`.
- The existing APK and API tests default to `SHIELD_APK_WORKERS=0` so their in-process patches exercise the analysis. `tests/test_apk_lv4a.py` opts in and covers process isolation and recovery.
- Golden: messages and links 69 inputs per head, 0 differences, 0 network attempts. APK fixtures: only the differences the slice lists.
- Frontend (when touched): `cd frontend && npm test && npm run build`; the owner runs `node e2e/apps.mjs && node e2e/axe.mjs && node e2e/contrast.mjs` with the API running.
- Scope: `git status --short` shows only the intended files; no `subprocess`, `os.system`, `eval` / `exec` of file content, `extractall` / `extract`, or upload bytes written to disk (an AST check, as in earlier slices); no new network imports.

## 13. Open owner decisions

| # | Decision | Needed by |
|---|---|---|
| O1 | Approve the category names and mapping (section 3.1) | Lv1b, **approved 2026-11-22** |
| O2 | Run the live check on the two demo APK files and paste the results | Lv1a, **done 2026-11-22, see section 4.1** |
| O3 | Approve at most two datasets after the Lv2a audit | Lv2b, **approved 2026-11-22: KronoDroid real-device v1 only** (repository revision `c6ec342167bc449967a802824d068900ac8120c5`, `real_device/real_malware_v1.zip` and `real_device/real_legitimate_v1.zip`). Terms: research use, cite Guerra-Manzanares, Bahsi and Nõmm (Computers & Security 110, 2021). Conditions: data stays in git-ignored `data/reference/`, the trained model stays local and is never published, no commercial use without a new review. Second slot reserved (NATICUSdroid is the candidate comparator). Download is a separate step and needs the owner's go-ahead. |
| O4 | Signature verification: pure-Python RSA only, or add `cryptography` | Lv3b, **decided 2026-11-22: add `cryptography`** (audited, fast, covers RSA PKCS#1 v1.5 and PSS, ECDSA and DSA as used by APK signing schemes v1–v3). Install a pinned version in `.venv`, refreeze `requirements.txt`, record it in docs/apk_checks.md; used for verification only. **2026-11-24 update.** Lv3b (`ae27c9c`) implemented O4, pinned `cryptography==50.0.2`, and documented the [supported schemes and limits](../apk_checks.md#lv3b-apk-signature-verification). |
| O5 | LightGBM: install it, or use scikit-learn HGB only | Lv5a, **decided 2026-11-22: install LightGBM (pinned) and let the benchmark designate the candidate.** The designated A LightGBM ships at its locked threshold with the disclosed owner-override acceptance record. Its native text model uses LightGBM 4.7.0 at runtime. |
| O6 | Research view: outside the Report, or schema 7 | Lv6b, **decided 2026-11-22: keep it separate.** Report schema stays 6; the research view reads evidence records through its own development-only endpoint and export. |
| O7 | A second reviewer for the category mapping and the Level 7 errors, if anyone is available | Lv2, Lv7c |
| O8 | Allow the Lv3c exception to rule 6. A DEX finding attributed only to known SDK code is displayed one tier weaker, with a floor of Noted, and remains visible. | Lv3c, **approved 2026-11-22** |

**2026-11-24 update on O5.** `54f806c` pins `lightgbm==4.7.0` and `matplotlib==3.11.2` in `requirements.txt`. Lv5a comparison and selection remain pending.

## 14. Progress

| Slice | Status | Deliverable and verification |
|---|---|---|
| Lv1a | committed, `bbd7f74` | Whole-app text coverage, core lending controls, paired rummy controls and the upload timeout are implemented. |
| Lv1a-F6 | committed, `5afc33e` | Per-clue sources and gambling content reasons. |
| Lv1b | committed, `991e546` | `threat_labels.py`, `evidence.py`, `analyse_apk` and `ApkAnalysis`, one field in `gambling_content.py`, `tests/test_apk_lv1b.py`. Every Report byte-identical to before; coverage internal (Q1 = b). |
| Lv1c | committed on `apk-levels`, `8460483` | Category summary, `coverage_<part>` facts, permission order, new small print, V-NOCODE, layout D for the App file result, `apk.json` regenerated and locked. See [copy](apk_lv1c_copy.md) and [APK checks](../apk_checks.md#lv1c-category-summary-and-coverage). |
| Lv2a | committed, `ab75a4d`; O3 approval recorded in `a1e39f9` | [APK feature dataset audit](../../reports/apk_dataset_audit_v1.md). KronoDroid real-device v1 approved 2026-11-22. |
| Lv2b | committed, `6714f5c` | KronoDroid real-device v1 fetched (two zips, hashes in `data/sources.yaml`), [schema report](../../reports/kronodroid_schema_v1.md), `src/shield/apps/features_v2.py` recipe **v2 = 160 requested-permission features** (hash prefix `cb7c071d`), `features_v2_columns.json`, `tests/test_apk_lv2b.py` (49 tests, 1 data-dependent). Not wired into any verdict. Deviations from the slice text: no component-count, intent-action or SDK features (the released tables have no SDK or intent-action column; `Activities` / `NrServices` definitions cannot be matched to our parser, 642 rows are `None`), and 6 of the 166 permission columns left out (namespace unproven). **Later revision.** Lv2c (`6025b62`) added the six permissions with documented namespaces. [Recipe v2.1 has 166 features and its own SHA-256](apk_benchmark_prereg_v1.md#population-and-recipe). |
| Lv2c | committed, `6025b62` | [Benchmark pre-registration](apk_benchmark_prereg_v1.md), SHA-256 `265b3a37d4bfd8025aeb6e41b665c376b2e847b4b272537905af6b6e2c1e1556`. Draft 2 family and time memberships frozen locally. Report pooled and family-macro metrics. Global family final holdout protected. |
| Lv2d | committed, `2ad3e67` | [India fixture suite](../../reports/apk_india_suite_v1.md). After Lv3e-2, 19 pass (including C1), 1 known limit (L6) and 1 gap (P1, Lv6a). |
| Lv3a | committed, `6cb7dca` | Bounded descriptor tables, defined-class namespace counts, framework references and internal evidence counts. See [APK checks](../apk_checks.md#lv3a-dex-structure). |
| Lv3b | committed on `apk-levels`, `ae27c9c` | Static v1, v2, v3 and v3.1 signature verification, `apps.signature_invalid`, new small print. The 24 Nov build gate passed 2,350 tests per head. See the [APK checks](../apk_checks.md#lv3b-apk-signature-verification) and [build record](../handoff/apk_scan_worklog.md#lv3b-static-apk-signature-verification) for verification at that slice. |
| Lv3c | committed, `48197c7` | Bounded instruction attribution, cited SDK namespaces and the one-tier SDK rule. See [APK checks](../apk_checks.md#lv3c-dex-source-attribution). |
| Lv3d | committed, `3a10029` | APK Signing Block v2, v3 and v3.1 certificate metadata and a ZIP-directory native library listing. See [APK checks](../apk_checks.md#lv3d-certificate-metadata-and-native-libraries). |
| Lv3e-1 | committed, `f20f0f5` | APK bundle unwrapping, content-based classification, disguised-name findings, and the App file picker and metadata change. See [design](apk_lv3e1_design.md) and [APK checks](../apk_checks.md#lv3e-1-app-bundles-and-disguised-app-files). |
| Lv3e-2 | committed, `5fc0f91` | No-DEX verdict policy and default synthetic DEX. Lv1b Q2 reversed. India C1 passes. The Lv3c Report snapshot and Lv3d fixture were updated with owner approval. Both regression reruns passed. See the [worklog](../handoff/apk_scan_worklog.md#lv3e-2-missing-app-code). |
| Lv4a | committed on `apk-levels`, `16ab13c` | [Worker pool](../apk_checks.md#lv4a-app-file-worker-pool). The [23 Nov build record](../handoff/apk_scan_worklog.md#lv4a-isolated-app-file-workers) gives the focused runs and MuRIL gate. The later Lv4b results cover the integrated pool. |
| Lv4b | committed on `apk-levels`, `dfc052d` (merge `4bc5daf`) | Client-disconnect cancellation, development-only counters and worker memory-exit handling. The owner reported 3,405 pytest passes per head, 955 npm tests across 26 files, 282 axe audits with zero violations, 264 contrast audits with all 7,240 text elements passing, and a real-browser check confirming that closing a tab cancelled a running scan. See [APK checks](../apk_checks.md#lv4b-client-disconnect-cancellation) and the [worklog](../handoff/apk_scan_worklog.md#lv4b-client-disconnect-cancellation-build-history). |
| Lv4c | implementation pending | [Evidence inventory](../../reports/lv4c_evidence_inventory.md) committed, `5ea6e0a`. |
| Lv5a-1 | [x] merged into `apk-levels` | Loader, wrapper and synthetic parity checks. Build `dba617f`, review fixes `24be2af`. |
| Lv5a–Lv5c | Lv5a-2 built, reviewed, merge pending. Later slices pending. | [Data readiness](../../reports/lv5_data_readiness.md) committed, `d323140`. Level 5 requirements pinned in `54f806c`. |
| Lv6a–Lv6b | implementation pending | [Impersonation inventory](../../reports/lv6a_impersonation_inventory.md) committed, `0cbcac9`. |
| Lv7a–Lv7c | freeze and evaluation pending | [Freeze checklist](../../reports/lv7_freeze_checklist.md) committed, `458a63c`. |
| Lv8a–Lv8e | not started | |

Prompt order: Lv1a → Lv1b → Lv2a (can run alongside Lv1b; it is desk research) → Lv1c → Lv2b → Lv2c → Lv2d → Level 3 … One slice per prompt.

## 15. Schedule and roles

The 1 Dec 2026 owner decision sets the Level 7 IST schedule: cutoff and build finish on 2 Dec, freeze on 3 Dec, first owner-only evaluation on 4 Dec, conditional fallback on 5 Dec and Lv7c analysis from 5 Dec. Level 8 stays Mar–Apr 2027. [L7-D15](apk_lv7_design.md#7-owner-decisions)

The weekly table preserves the original build assignments. See [section 14](#14-progress) for completed slices.

Roles:
- **Claude (chat):** designs (written directly as docs/plans/apk_<slice>_design.md before the build), Codex prompts, review of every Codex report, upkeep of this plan, BUGS.md, TODO.md and the worklog.
- **Codex A and Codex B:** every build and every test run, each on its own branch (`apk-<slice>`) cut from `apk-levels`. Each prompt names its branch.
- **Owner:** decisions (section 13), commits, merges into `apk-levels` one slice at a time in the order below, the section 12 gate after each merge, browser e2e checks.

| Week | Claude designs | Codex A | Codex B |
|---|---|---|---|
| 23–29 Nov | Lv3c, Lv4a | Lv3a, then Lv3c | Lv1c (after the demo), then Lv4a |
| 30 Nov – 6 Dec | Lv3b, Lv5a, Lv3e | Lv3b, then Lv3e | Lv4b, then Lv5a |
| 7–13 Dec | Lv6a, Lv6b, Lv4c | Lv3d, then Lv6a | Lv4c, then Lv5b–Lv5c, then Lv6b |

The owner handles the cutoff, final gates and build-finish record on 2 Dec, the freeze and tag on 3 Dec, and the one-shot evaluation on 4 Dec or authorized unspent fallback on 5 Dec.

Rules: one slice per branch and per prompt; merges in table order with the section 12 gate after each; decisions O4, O5 and O6 were made on 2026-11-22 (section 13); Level 7 is never run on the same day a build finishes.

Codex model mapping (owner decision 2026-11-22; the "Model / effort" columns above use Claude names, Codex runs use this table):

| Plan says | Codex setting | Use for |
|---|---|---|
| Haiku low | GPT-6.2 Sol, Light | reruns, doc syncs, small fully specified edits |
| Sonnet medium | GPT-6.2 Sol, Medium | clear-spec coding, frontend |
| Sonnet high | GPT-6.2 Sol, High | parsers of untrusted files, splits, evaluation, calibration, training |
| Opus xhigh | GPT-6.2 Astra, High | the hardest builds only (Lv3b signature verification, Lv4a worker isolation), confusing bugs |

Never Max or Ultra (Ultra runs subagents; both use quota fast). Designs are written by Claude, not Codex.

**Tool split (owner decision 2026-11-23, replaces the Codex A / Codex B assignment above where they conflict):** heavy builds and anything that needs a flagship model (Opus, Astra or high effort: parsers of untrusted files, worker isolation, signature verification, model training and evaluation, confusing bugs) run in **Claude Code** with Opus. **Codex** runs only light work: reruns, doc syncs, small fully specified edits and simple frontend changes (Sol Light or Medium). Claude (chat) keeps writing designs and prompts and reviewing reports. Prompts state the tool and model on their first line.
