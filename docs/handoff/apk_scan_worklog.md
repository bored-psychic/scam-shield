# APK / App checker expansion: worklog

Read `docs/handoff/apk_scan_handoff_2026-11-08.md` first. Keep the STATE block current. Append one entry per slice below it, newest last, using the entry format in section 9 of the handoff. No secrets, keys, message text or private data in this file.

## STATE (update after every slice)
- Integration rehearsal, 30 November 2026 IST. Combined `apk-levels` at `549668b` with `apk-lv6a` at `2bb3795` in a scratch checkout. Lv6b is integrated locally. The combined Lv6a candidate passed the offline 500-title catalogue check. See the integration entry for cumulative verification.
- Branch snapshot, 2026-11-24 — `apk-levels` at `24be2af` includes Lv5a-1. Lv5a-2 is reviewed at `7f6f23d` on `apk-lv5a2`, merge pending. Lv1c `8460483`, Lv3b `ae27c9c`, Lv4a `16ab13c` and Lv4b `dfc052d` (merge `4bc5daf`) are integrated. APK work is local and `demo-v3` is untagged.
- Latest gates — Lv5a-1 and the Lv5a-2 MuRIL run each recorded the L18 failure. The Lv5a-2 baseline-head result is pending. See the slice entries below.
- Earlier Lv4b verification — the owner reported 3,405 pytest passes on each text head, `npm test` 955 passed across 26 files, axe 282 audits with zero violations, and contrast 264 audits with all 7,240 text elements passing. A real-browser check confirmed that closing a tab cancelled a running scan. The [Lv4b entry](#lv4b-client-disconnect-cancellation-build-history) records the earlier build checks.
- Merged preparation — requirements pins `54f806c` and docs audit `486c7e4` via `93b1e9b`, [Lv5 readiness](../../reports/lv5_data_readiness.md) via `9e9ddad`, [Lv4c evidence inventory](../../reports/lv4c_evidence_inventory.md) via `8500a52`, [Lv6a impersonation inventory](../../reports/lv6a_impersonation_inventory.md) via `3330fdf`, and [Lv7 freeze checklist](../../reports/lv7_freeze_checklist.md) via `ee68980`.
- Open limits — directory-only split APK coverage, two Lv1c copy questions, and the remaining Lv3b and Lv4b issues in BUGS.md. The development-page manual checklist and `apps.mjs` have no newly recorded post-merge result here.
- Next Level 5a slice — Lv5a-3 tuning.
- Blockers and approvals — Lv5a-2 merge pending. OD6 requires the owner to commit and hash the amendment before tuning.

## Level 7 schedule revision

- Owner decision L7-D15 · 1 December 2026 IST. All APK levels were merged and validated early. Cutoff and build finish move to Wed 2 Dec, freeze and tag to Thu 3 Dec, first owner-only evaluation to Fri 4 Dec, and the conditional first-attempt fallback to Sat 5 Dec. Lv7c analysis starts from 5 Dec. The Lv6b export and viewer are blocked for all of 4–5 Dec IST.
- The owner records the actual cutoff, build-finish, freeze, tag and run times. The freeze must be on a later IST day than the build and product commit. The protected evaluation must be on a later IST day than the freeze and tag. The fallback requires an unspent first attempt and the owner's slip receipt.
- Bank coverage for the cutoff checklist comes from `cbcafc1`. Inclusion and fresh proof receipts are pending the committed cutoff tip.

## Entries

The entries preserve each build session's observations and action items. Dated follow-ups record later integration and verification.

### P1 RBI recognition and optional source date
- Finished (UTC): 2026-11-08 11:59
- Agent / model / effort: Codex, current configured model, requested medium; no model switch or subagents
- Prompt designed by: not identified in the supplied prompt
- Files changed: src/shield/apps/advice.py; src/shield/apps/apk.py; src/shield/apps/engine.py; tests/test_apps.py; tests/test_apk.py; frontend/src/components/Result.tsx; frontend/src/components/VerdictPanel.tsx; frontend/src/lib/__fixtures__/apps.json; frontend/src/lib/__fixtures__/apk.json; frontend/src/lib/apps.test.tsx; docs/apk_checks.md; docs/decisions/README.md; docs/handoff/apk_scan_worklog.md (pre-existing untracked file)
- Files created: no repository files; temporary fixture-generation helper and check logs under /tmp only
- Commands run and exit codes:
  - Shared regression environment: HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false SHIELD_LIVE_CHECKS=0 SHIELD_TEXT_DEVICE=cpu; TLDEXTRACT_CACHE=$(mktemp -d)/tldextract fresh for each invocation.
  - .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apps.py tests/test_apk.py -k 'rbi or recognition or package_input': exit 0, 65 passed, 314 deselected (earlier targeted check).
  - .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apps.py tests/test_api.py tests/test_apk.py: exit 0, 380 passed, 1 warning in 76.34 s.
  - SHIELD_TEXT_HEAD=baseline .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apps.py tests/test_api.py tests/test_apk.py: exit 0, 380 passed, 1 warning in 52.25 s.
  - .venv/bin/python /tmp/apk_golden.py after: exit 1, 69 inputs, 7 differences, 0 network attempts (older reference).
  - .venv/bin/python /tmp/name_rbi_golden.py after: exit 0, 69 inputs, 0 differences, 0 network attempts.
  - SHIELD_TEXT_HEAD=baseline .venv/bin/python /tmp/name_rbi_golden.py after: exit 0, 69 inputs, 0 differences, 0 network attempts.
  - From frontend, npm test: exit 0, 755 tests in 15 files; npm run build: exit 0, existing large-chunk warning.
  - Initial npm run build from repository root: exit 254, package.json absent there; corrected frontend build passed.
  - .venv/bin/python /tmp/p1-fixtures.py: exit 0, synthetic fixtures regenerated without accessing real data.
  - git diff --check: exit 0.
- Test counts: backend 380 per head (baseline 340, +40); Vitest 755 (baseline 750, +5); P1 e2e NOT RUN; golden 69 inputs per head, 0 differences, 0 network attempts against the newer documented reference.
- Behaviour added (plain English, 3 to 6 lines)
  - Exact typed package recognition gives No warning signs found; exact normalised names remain Can't judge with publisher advice and a package hint.
  - Both lookup and uploads use the agreed Recognised line; unmatched and unchecked copies use the agreed separate wording.
  - Upload recognition is a fact only; warning levels, signer limitations and questionnaire escalation remain intact.
  - The source shows the validated UTC built_utc calendar date from updater metadata or a fixed copy fallback; unchecked lists show no stamp.
  - Source reads are capped at 4 KiB; no arbitrary metadata text or filesystem dates are displayed. Schema remains 6.
- Final scope check: exit 0; starting tracked diff empty, exactly 12 intended tracked files changed plus this pre-existing untracked worklog. Git metadata confirms no forbidden-path tracked changes. Runtime AST scan found only the new datetime import and no execution/extraction calls. Unrelated untracked items preserved; protected data was not accessed. Final HEAD unchanged.
- Signals added/changed: apps.rbi_package is neutral typed-lookup evidence; uploaded warning IDs/tiers unchanged; no later-slice signals.
- Deviations from the brief: handoff starting-state description was stale (no tracked changes at actual start); frontend summary required a lookup-specific sentence to avoid referring to answers; tests respect the supplied temporary TLD cache. Initial build directory mistake corrected. Older golden reference mismatched link-list ages/live-check settings; newer documented references passed untouched. No scope expansion.
- Limits found: built_utc is the local copy build date, not an RBI publication date; P1 browser/layout/accessibility checks remain unverified. Existing joblib physical-core fallback and frontend chunk-size warnings.
- Needs Prajval: run from frontend: node e2e/axe.mjs && node e2e/contrast.mjs && node e2e/tabs.mjs. Then stage only the explicit files above with git add and use git commit -m "P1: distinguish RBI package recognition and show source date". No commit, merge or push was executed; do NOT merge or push.
- Open questions for Claude/Prajval: none for P1. P0 browser passes are user-reported only, counts unavailable; do not substitute them for P1 checks.
- Next slice: L1a (not started)


### L1a bounded manifest structure and warning signals
- Starting HEAD: bc9c317438fd7b4c328c68830113320f60d11f24; no branch switch, worktree, commit, merge or push.
- Starting tracked changes: docs/apk_checks.md; docs/decisions/README.md; frontend/src/components/Result.tsx; frontend/src/components/VerdictPanel.tsx; frontend/src/lib/__fixtures__/apk.json; frontend/src/lib/__fixtures__/apps.json; frontend/src/lib/apps.test.tsx; src/shield/apps/advice.py; src/shield/apps/apk.py; src/shield/apps/engine.py; tests/test_apk.py; tests/test_apps.py. Starting diff: 12 files, 498 insertions, 57 deletions; saved outside the repo for comparison.
- Starting untracked: .codex/; .hallmark/; Claude outputs/; codex skill.md; docs/handoff/. These are preserved.
- P1 browser status correction from the current user prompt: user-reported passes, counts unavailable. The historical P1 entry above records the earlier agent's NOT RUN status; no executed browser run/count is attributed to this L1a session.
- Agent / model / effort: Codex, current configured model, requested high; one thread, no subagents.
- Prompt designed by: ChatGPT.
- Finished (UTC): 2026-11-08 14:31
- Files changed relative to this session's start: src/shield/apps/apk_format.py; src/shield/apps/apk.py; tests/test_apk.py; frontend/src/lib/__fixtures__/apk.json; frontend/src/lib/apk.test.tsx; docs/apk_checks.md; docs/decisions/README.md; docs/handoff/apk_scan_worklog.md (pre-existing untracked file).
- Files created: src/shield/apps/manifest_signals.py; tests/test_apk_l1a.py. Temporary edit/scope helpers and reconstructed allowed starting-file snapshots live only under /tmp; no APK bytes were persisted.
- Commands run and exit codes:
  - All Python test/golden invocations used HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 and TLDEXTRACT_CACHE=$(mktemp -d)/tldextract fresh per invocation. Complete suites/goldens additionally used HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false SHIELD_LIVE_CHECKS=0 SHIELD_TEXT_DEVICE=cpu.
  - .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apk.py: initial exit 1, 2 failed and 149 passed; both failures were the unchanged fixture's stale one-reason expectations. This is not counted as a passing run.
  - .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apk.py tests/test_apk_l1a.py: exit 0, 406 passed in 1.75 s; later exit 0, 425 passed in 1.85 s after additional review boundaries. These precede the final two negative-SDK export cases.
  - .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apps.py tests/test_api.py tests/test_apk.py tests/test_apk_l1a.py: final exit 0, 656 passed, 1 warning in 65.98 s. Earlier complete default runs: exit 0, 635 passed in 68.72 s; exit 0, 654 passed in 67.88 s. Counts grew as cases were added.
  - SHIELD_TEXT_HEAD=baseline .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apps.py tests/test_api.py tests/test_apk.py tests/test_apk_l1a.py: final exit 0, 656 passed, 1 warning in 45.40 s. Earlier complete baseline run: exit 0, 654 passed in 44.57 s.
  - .venv/bin/python /tmp/name_rbi_golden.py after: final exit 0, 69 inputs, 0 differences, 0 network attempts. An earlier run had the same passing result. References were never overwritten.
  - SHIELD_TEXT_HEAD=baseline .venv/bin/python /tmp/name_rbi_golden.py after: final exit 0, 69 inputs, 0 differences, 0 network attempts. An earlier run had the same passing result. References were never overwritten.
  - .venv/bin/python frontend/scripts/dump_apk_fixture.py: exit 0, 4 synthetic Report fixtures, no APK persisted. Final in-memory reproduction against those fixtures: exit 0, exact equality, no output write.
  - From frontend, npm test: final exit 0, 755 tests in 15 files (1.32 s); npm run build: final exit 0, TypeScript and Vite, 493 modules. Earlier frontend test/build also exited 0, same counts.
  - .venv/bin/python /tmp/l1a-scope-review.py: exit 0; 7 unmodified P1 tracked files byte-for-byte preserved; only the 5 expected overlaps changed; no forbidden-path Git changes; runtime AST review found no new network imports, execution, extraction or upload-writing operations. Existing P1 helper functions and tests remain intact apart from the intentional readable-fixture assertion.
  - Existing-test/fixture preservation review: exit 0; same original test definitions and fixture labels/levels; every old fixture evidence ID remains; unreadable fixture unchanged as JSON. Review diff -u commands returned 1 because expected differences were present, not a failed test.
  - git diff --check: exit 0, repeated after final documentation update.
- Test counts: backend 656 per head vs P1 380 (+276, no decrease); Vitest 755 in 15 files vs P1 755 (unchanged); L1a e2e NOT RUN; P1 browser passes user-reported only, counts unavailable; final golden 69 inputs, 0 differences, 0 network attempts per head.
- Behaviour added (plain English, 3 to 6 lines)
  - The checker retains component/filter structure, typed flags and metadata presence without resolving resources or reading new archive members.
  - It explains launcher absence, misleading literal labels, package visibility/removal, old targets, boot/service persistence, alias/icon metadata, notification and SMS access, exposed components, debugging, debug-CN metadata and cleartext declarations.
  - INFO findings remain neutral and keep No warning signs found; all new explanations are visible in existing details rows without changing layout.
  - Explicit accessibility/overlay-or-READ_SMS, admin/no-launcher and notification/SMS combinations can raise Likely scam. Declarations are warning signs, not observed behaviour.
  - Unknown values cannot establish false booleans, zero SDKs, hiding or effective export. Parser-budget exhaustion returns the existing fixed Can't-judge report; answers and RBI recognition do not cancel warnings.
- Signals added/changed: H1–H14 exactly as mapped in docs/apk_checks.md; existing apps.accessibility, apps.device_admin, apps.sms and other legacy warning IDs/meanings preserved; stronger combinations use separate evidence IDs. H5 is INFO only. Three uncertainty explanations are INFO only.
- Parser budgets: retained components 1024; filters 2048; actions/categories combined 8192 including duplicates; DER node visits 8192 and cumulative byte visits 16 MiB shared across containers; subject attributes 64; subject CN 1024 bytes. Existing 2 MiB manifest, 32768 chunks/strings, 256 attributes/element, depth 64 and archive/signature/DER per-level limits remain.
- Intentional expectation/behaviour changes:
  - test_readable[True/False]: old exact single No warning signs found reason becomes that first reason plus neutral H1/H6 evidence and details. All original package/version/SDK/signer/RBI/schema checks remain.
  - Existing apk-no-warning fixture: same level plus H1/H6 INFO. apk-suspicious: same SMS level/evidence plus INFO. apk-likely: same loan/questionnaire level/evidence plus INFO. apk-unreadable: unchanged. No capability removed.
  - The unchanged old receiver/BIND_DEVICE_ADMIN fixture has no launcher: old Suspicious now Likely scam with explicit H1/H8 combinations. Its original ID assertion remains; new H8 tests assert both tier boundaries.
- Deviations from the brief: none in scope or safety. Prompt refinements supersede underspecified handoff wording: H5 has no invented automatic Likely escalation; H13 is exact subject CN metadata only, not a claim that an authentic debug key signed the APK. The handoff's historical 340/750 baselines are superseded by the prompt's P1 380/755 baselines. The prompt explicitly requests the current Codex model instead of the handoff's suggested Sonnet; no switch attempted. P1 browser status is updated only as a user report.
- Interpretations: H2 uses the five listed system names, exact case/whitespace-normalised literals; H4/H9 explicit permission sets are documented; H6 missing own alias icon may inherit; unresolved/disabled alias targets do not establish hiding; H7–H10 remain declaration checks on disabled components; H11 uses inherited/provider operation guards and known SDK defaults only, never negative/unresolved SDKs; H12 unresolved testOnly is neutral uncertainty. Unreadable/ambiguous signature metadata preserves the existing signer-not-readable fallback, while new DER work exhaustion makes the whole APK Can't judge. All new INFO explanations use existing neutral details values to remain visible without the F1 redesign.
- Limits found: no resource resolution, APK signature authenticity verification, code/dynamic analysis, Android installability validation, process isolation or hard wall-clock watchdog. Synthetic tests do not measure detection accuracy on real APKs. Existing joblib physical-core fallback and Vite large-chunk warnings remain. Browser/layout/accessibility acceptance is unverified for L1a.
- Needs Prajval: from frontend: npm run build && node e2e/axe.mjs && node e2e/contrast.mjs && node e2e/tabs.mjs. Review INFO-only details, strong warning combinations and long details rows in both themes/phone and desktop. Shared files contain uncommitted P1 work: review/stage only intended hunks or deliberately include P1 before committing. Suggested explicit commands are in the verification section of docs/apk_checks.md. No command here authorises a merge/push.
- Open questions for Claude/Prajval: no implementation blocker; L1a browser acceptance remains. Classifier dataset/licence and hash-provider/key/live-call approvals remain later-slice questions, untouched.
- Ending HEAD: bc9c317438fd7b4c328c68830113320f60d11f24, identical to start. No stage, commit, merge, push, branch switch, worktree, subagent, install, credits or external network call. Protected data was never read, listed or changed. do NOT merge or push.
- Next slice: L1b after review/acceptance, not begun.

### L1b gambling wording and optional deposit / advance-fee answers
- Finished (UTC): 2026-11-08 17:40
- Agent / model / effort: Codex, current configured model; no model override, subagents or delegation. The handoff suggests Sonnet high; no Sonnet switch was attempted.
- Prompt designed by: direct user instruction to continue L1b, using the existing APK handoff.
- Starting and ending HEAD: 5d552d96f75e7d0264e1964d67ea2b3751152020. Starting tracked diff was empty. The old STATE block was stale: P0 and P1/L1a had already been committed before this session.
- Files changed: docs/apk_checks.md; docs/decisions/README.md; docs/handoff/apk_scan_worklog.md; frontend/src/api.ts; frontend/src/lib/apk.test.tsx; frontend/src/lib/apps.test.tsx; src/shield/api/main.py; src/shield/apps/apk.py; src/shield/apps/context.py; src/shield/apps/engine.py; tests/test_apps.py.
- Files created: src/shield/apps/gambling.py; src/shield/apps/gambling_terms.py; tests/test_apk_l1b.py.
- Commands run and exit codes:
  - Python checks used .venv/bin/python, HF_HUB_OFFLINE=1, TRANSFORMERS_OFFLINE=1 and a fresh TLDEXTRACT_CACHE=$(mktemp -d)/tldextract for each invocation. Complete regressions/goldens also used HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false SHIELD_LIVE_CHECKS=0 SHIELD_TEXT_DEVICE=cpu.
  - .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apk_l1b.py tests/test_apk.py tests/test_apk_l1a.py: exit 0, 854 passed in 2.56 s (initial focused check).
  - .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apps.py tests/test_api.py tests/test_apk.py tests/test_apk_l1a.py tests/test_apk_l1b.py: exit 0, 1101 passed, 1 warning in 70.91 s.
  - SHIELD_TEXT_HEAD=baseline .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apps.py tests/test_api.py tests/test_apk.py tests/test_apk_l1a.py tests/test_apk_l1b.py: exit 0, 1101 passed, 1 warning in 45.77 s.
  - .venv/bin/python /private/tmp/name_rbi_golden.py after: exit 0, 69 inputs, 0 differences, 0 network attempts. An earlier reference check also passed. Existing reference files were not rewritten.
  - SHIELD_TEXT_HEAD=baseline .venv/bin/python /private/tmp/name_rbi_golden.py after: exit 0, 69 inputs, 0 differences, 0 network attempts. Existing reference file unchanged.
  - From frontend, npm test: exit 0, 758 tests in 15 files (1.72 s); npm run build: exit 0, TypeScript and Vite, 493 modules (existing large-chunk warning).
  - From frontend, node e2e/axe.mjs: exit 1 before browser/audit execution, listen EPERM 127.0.0.1:4179; 0 audits executed, NOT a pass. Contrast and tabs NOT RUN because they require the same blocked local listener capability.
  - Inline tracked-scope and new-module AST review: exit 0. New imports are re, unicodedata and the data-only local terms module; no new runtime network, execution, extraction or upload-writing operation. Existing synthetic guards and the new code-member guard passed.
  - git diff --check: exit 0; protected-runtime-path quiet diff: exit 0. Only explicitly intended files were changed. Protected data was never read, listed or modified.
- Test counts: backend 1101 per head versus L1a 656 (+445: 427 new L1b cases and 18 additional Telegram questionnaire combinations); Vitest 758 versus 755 (+3); browser acceptance pending; golden 69 inputs per head, 0 differences, 0 network attempts.
- Behaviour added (plain English, 3 to 6 lines)
  - Typed names/packages and uploaded manifest labels/packages can trigger Suspicious for bounded, complete gambling tokens or phrases; no code or URLs are opened.
  - Gambling wording together with a supplied WhatsApp, Telegram or direct-link source produces Likely scam. Telegram also receives the existing source-only questionnaire warning.
  - Optional deposit_to_play and advance_fee answers are accepted by JSON and multipart requests. Each yes raises the strongest combined result once, capped at Likely scam; no/not_sure/omitted answers never lower it.
  - Unreadable files keep the fixed Can't-judge result. RBI recognition remains a fact and cannot remove warnings. Report schema 6 is unchanged.
  - Frontend API types and multipart transport support the new answers; visible controls, the Telegram option and grouped findings remain F1.
- Signals added/changed: G1 = apps.gambling_keywords (Suspicious); G3 = apps.deposit_answer (one-step raise); G4 = apps.gambling_source (Likely scam with G1 and the specified source); L-extra = apps.advance_fee_answer (one-step raise). Existing loan_access, loan profiles and H1–H14 retained. G2 awaits L2 evidence and is not inferred from INTERNET alone.
- Intentional test expectation change: the existing source/purpose/filename matrix now treats the newly accepted telegram source as risky, growing from 108 to 126 cases. Every prior case/assertion remains. The frontend source-contract loop also adds Telegram. No test was removed, loosened, skipped or deleted.
- Deviations from the brief: both web-search routes failed with HTTP 401 token_revoked, so official gaming-law verification could not be completed; no legal sentence was added. The user expressly requested L1b while the earlier browser gate remained unverified; browser acceptance is still pending. Current Codex was used rather than the handoff's suggested model. No other scope deviation.
- Interpretations: G1 applies to typed name/package lookup as well as uploads; arbitrary URL paths and questionnaire filenames do not establish app identity. Rummy requires cash/earn, as in the explicit G1 rule: Rummy Culture book app stays a near-miss, while Rummy Cash is Suspicious only. Bare message delivery keeps its earlier warning but G4 uses only WhatsApp/Telegram/external_link. Terms are a small data-only Python module, avoiding runtime file I/O and packaging changes.
- Limits found: unresolved resource labels and obfuscated/unlisted wording may not match; keyword-only false positives remain possible. No claim of observed behaviour, legal eligibility or real-malware accuracy. Existing joblib physical-core fallback and Vite chunk-size warnings remain. Browser acceptance is unverified.
- Needs Prajval: run from frontend: node e2e/axe.mjs && node e2e/contrast.mjs && node e2e/tabs.mjs. Review the explicit file list above. No staging or commit performed; commit only after review/authorisation. Later dataset/licence and hash-provider/key/live-call approvals remain unchanged.
- Open questions for Claude/Prajval: no L1b implementation blocker; browser acceptance and any future legal wording need the checks above. No new dataset, provider, API key or paid call was used.
- Next slice: L2a, after review/gates; F1 later exposes the new questions. No L2/F1 implementation started. do NOT merge or push.

### L2a bounded standalone DEX string-table reader
- Finished (UTC): 2026-11-08 18:06
- Agent / model / effort: Codex, current configured model; no model override, subagents or delegation. The handoff's model suggestion was not switched to.
- Prompt designed by: direct user instruction “next”, continuing the established handoff order.
- Starting and ending HEAD: 5d552d96f75e7d0264e1964d67ea2b3751152020. L1b was already uncommitted at the start; no branch/worktree/stage/commit/merge/push operation was performed.
- Files changed during L2a: src/shield/apps/apk_format.py; src/shield/apps/apk.py; tests/test_apk.py; tests/test_apk_l1a.py; tests/test_apk_l1b.py (pre-existing untracked L1b file); frontend/src/lib/__fixtures__/apk.json; docs/apk_checks.md; docs/decisions/README.md; docs/handoff/apk_scan_worklog.md.
- Files created: src/shield/apps/dex_strings.py; tests/dex_helpers.py; tests/test_dex_strings.py.
- Commands run and exit codes:
  - Python test invocations used .venv/bin/python, HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 and a fresh TLDEXTRACT_CACHE=$(mktemp -d)/tldextract. Complete regression/golden runs also used HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false SHIELD_LIVE_CHECKS=0 SHIELD_TEXT_DEVICE=cpu.
  - Initial original APK suites (test_apk.py, test_apk_l1a.py, test_apk_l1b.py): exit 0, 854 passed in 2.72 s.
  - Initial new unit suite test_dex_strings.py: exit 0, 131 passed in 1.43 s; two regex-literal SyntaxWarnings were corrected with raw string literals before final runs.
  - Intermediate APK-focused run including the new file: exit 0, 989 passed in 3.26 s.
  - Intermediate complete focused runs: exit 0, 1236 passed per head (default 70.03 s; baseline 44.80 s), before the final flag/inflater boundary cases were added.
  - Added boundary cases exposed a real buffered-output bug: focused run exit 1, 1 failed and 1002 passed. Two full runs already using that pre-fix reader also exited 1, each 1 failed and 1249 passed (default 73.62 s; baseline 51.24 s). None is counted as a passing gate.
  - The reader was fixed to drain buffered output with bounded empty-input decompress calls; no test was weakened or removed. Corrected focused APK run: exit 0, 1003 passed in 3.55 s.
  - Final .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apps.py tests/test_api.py tests/test_apk.py tests/test_apk_l1a.py tests/test_apk_l1b.py tests/test_dex_strings.py: exit 0, 1250 passed, 1 warning in 70.56 s.
  - Final SHIELD_TEXT_HEAD=baseline with the same explicit pytest file list: exit 0, 1250 passed, 1 warning in 48.31 s.
  - .venv/bin/python /private/tmp/name_rbi_golden.py after: exit 0, 69 inputs, 0 differences, 0 network attempts. Existing reference unchanged.
  - SHIELD_TEXT_HEAD=baseline .venv/bin/python /private/tmp/name_rbi_golden.py after: exit 0, 69 inputs, 0 differences, 0 network attempts. Existing reference unchanged.
  - .venv/bin/python frontend/scripts/dump_apk_fixture.py: exit 0, 4 synthetic fixtures regenerated without persisting any APK.
  - From frontend, npm test: exit 0, 758 tests in 15 files (1.62 s); npm run build: exit 0, 493 modules, existing large-chunk warning.
  - From frontend, node e2e/axe.mjs: exit 1, listen EPERM 127.0.0.1:4179 before browser/audit execution, 0 audits. Contrast/tabs NOT RUN because they require the same blocked listener capability.
  - New-reader AST/import review: exit 0; codecs/dataclasses/re/struct/zlib only, no network, execution, extraction or upload-writing code.
  - Fixture/test-preservation review: exit 0; all four existing fixture Reports differ only in their scope note; every existing APK/L1a test definition retained.
  - Tracked-scope review: exit 0, exactly the expected 15 combined L1b/L2a tracked files. Protected-runtime quiet diff and git diff --check: exit 0.
- Test counts: backend 1250 per head versus L1b 1101 (+149 new DEX cases); final APK-focused 1003; Vitest 758 unchanged; golden 69 inputs per head, 0 differences, 0 network attempts; browser acceptance pending.
- Behaviour added (plain English, 3 to 6 lines)
  - Reads only supported root DEX string tables in memory with limits of 8 files, 32 MiB each, 96 MiB total, 500000 strings, 4 KiB retained prefixes, 32 MiB repeated string-byte work and 128 map items per file.
  - Independently limits actual inflated bytes, checks ZIP/local headers, supported flags, stream completion/CRC, classic DEX headers/tables/maps and Modified UTF-8 length/encoding.
  - Oversized strings retain a capped prefix while the remainder is validated. Malformed/unsupported/budget-exhausted DEX gives the existing fixed Can't-judge Report, regardless of questionnaire answers.
  - Retains fixed marker counts and up to three canonical labels only. Raw strings, tokens, keys, phones, UPI IDs and arbitrary URL excerpts never enter summaries, responses or logs.
  - Adds neutral DEX statistics and honest scope wording. No instruction decoding, execution, new behaviour verdict or Report schema change; L2b will interpret hits.
- Signals added/changed: none. Existing L1a/L1b manifest/questionnaire/recognition rules preserved. DEX markers are extraction metadata only, not D1-D10 or packing verdict rules.
- Intentional test/fixture changes: old arbitrary classes.dex bytes are replaced by readable synthetic DEX in the no-I/O safety fixtures so their original warning assertions remain meaningful. The original malformed-DEX case remains and now expects Can't judge, alongside a new readable branch. Resource/asset/traversal members remain ignored. Four frontend fixtures keep the exact same verdicts/evidence/facts and change only their scope note.
- Deviations from the brief: added protective work/map limits; selected explicit classic-version support with unsupported/container formats failing closed. Raw excerpts are dropped entirely; canonical markers serve as the bounded examples. Workflow correction: two full runs started before the added focused failure was inspected; both failures were retained in this record, then a successful focused run preceded final full reruns. No scope expansion into L2b/F1.
- Source verification: official AOSP DEX format was read successfully in this session; source linked in docs/apk_checks.md and the new reader. No message/dataset URL was opened and no paid API/credits were used.
- Limits found: no full bytecode/installability verification, DEX header authentication, resource resolution, dynamic execution, hard wall-clock watchdog or process isolation. Unsupported 041 containers/compact DEX/reverse-endian input stays unreadable. Only synthetic fixtures were used; no real-malware detection accuracy is claimed. Existing joblib/Vite warnings remain.
- Needs Prajval: from frontend run node e2e/axe.mjs && node e2e/contrast.mjs && node e2e/tabs.mjs in Terminal, then review the explicit L1b/L2a files. No commit/stage performed. Future hash-provider/key/live-call and classifier-dataset/licence approvals remain unchanged.
- Open questions for Claude/Prajval: no L2a implementation blocker; browser acceptance remains outstanding. F1 will expose the optional questions and Telegram source control.
- Next slice: L2b code-string combinations and ZIP-layout packing clues, after review/gates. No L2b, F1, hash lookup or classifier implementation begun here. do NOT merge or push.

### L2b code-string and archive-layout warning combinations
- Finished (UTC): 2026-11-08 18:47
- Agent / model / effort: Codex, current configured model; one agent/thread, no model override or subagents.
- Prompt designed by: direct user instruction to implement all remaining work, following the established handoff.
- Files changed: src/shield/apps/dex_strings.py; src/shield/apps/apk_format.py; src/shield/apps/apk.py; tests/dex_helpers.py; tests/test_dex_strings.py; docs/apk_checks.md; docs/decisions/README.md; docs/handoff/apk_scan_worklog.md.
- Files created: src/shield/apps/behaviour_terms.py; src/shield/apps/behaviour_signals.py; tests/test_apk_l2b.py.
- Commands run and exit codes: focused L2b/optional suite final exit 0 (99 tests); complete combined suites exit 0 (1349 per head); full commands and browser/golden exits in the shared final verification block below.
- Test counts: 55 new L2b cases; combined backend 1349 per head versus L2a 1250 (+99 including 44 optional-feature cases). Frontend 771, axe 124 audits/0 violations, contrast 3158/3158, tabs 612/612, golden 69/0 differences/0 attempts per head.
- Behaviour added (plain English, 3 to 6 lines)
  - D1–D10 combine canonical string hits with manifest declarations, keeping INFO-only clues neutral and stronger combinations monotonic.
  - IPv4/IPv6/shortener clues are text-only and use the 36 hand-written hosts, never the downloaded list.
  - Z1/Z2 use directory names/sizes only. Protected-looking files without warnings give Can't judge; existing warnings remain.
  - Four exact library basenames were verified against primary APKiD source; no rules/tools or malware were downloaded/executed.
- Signals added/changed: apps.dex_telegram, dex_destination, dex_loading, dex_sms, dex_clipboard_upi, dex_accessibility_overlay, dex_control, dex_shell, dex_webview, dex_contacts_network; packed_library, packed_assets and code_visibility. Tiers and thresholds are in docs/apk_checks.md.
- Deviations from the brief: user explicitly authorised all remaining slices in one run. libexec.so was not verified in the primary source and is not asserted; the other four example names are supported. Native/storage and Runtime API clues support both separate DEX symbols and literal combined strings.
- Limits found: independent strings can come from libraries and do not establish actual calls or exfiltration; packed-file names are not authenticated packer identity. No real APK accuracy measured.
- Needs Prajval: review; no commit/stage performed. Rehearsal files are listed below.
- Open questions for Claude/Prajval: none for L2b.
- Next slice: F1 (implemented in this batch).

### F1 usable controls, grouped findings and browser coverage
- Finished (UTC): 2026-11-08 18:47
- Agent / model / effort: Codex, current configured model; one agent/thread, no subagents.
- Prompt designed by: user's all-remaining-work instruction and existing handoff.
- Files changed: frontend/src/components/AppBox.tsx; Result.tsx; VerdictPanel.tsx; WhyPanel.tsx; frontend/src/lib/tabs.ts; frontend/src/api.ts; frontend/src/styles/apps.css; frontend/src/lib/__fixtures__/apk.json; frontend/src/lib/apk.test.tsx; frontend/scripts/dump_apk_fixture.py; frontend/e2e/apps.mjs; axe.mjs; contrast.mjs; tabs.mjs; shared docs/worklog.
- Files created: frontend/src/lib/appFindings.ts; frontend/src/lib/appExpansion.test.tsx; scripts/make_demo_apk.py.
- Commands run and exit codes: npm test exit 0 (771 tests/16 files); npm run build exit 0 (494 modules); axe exit 0 (124 audits/0 violations); contrast exit 0 (3158/3158); tabs exit 0 (612/612). Synthetic mobile screenshots captured and visually inspected; no clipping/overlap was found.
- Test counts: frontend 771 versus 758 (+13, including four additional APK fixtures); backend 1349/head; browser and golden shared gates passed.
- Behaviour added (plain English, 3 to 6 lines)
  - Optional deposit/advance-fee questions and Telegram are exposed, with unanswered fields omitted from requests.
  - All App evidence is grouped under the six specified headings with 14 px minimum detail text; other tabs keep their existing rendering.
  - Protected code has its own accurate result summary rather than claiming the entire file was unreadable.
  - Hash consent is upload-only and resets on a different file or cleared result; optional network attempts are disclosed in the result.
  - Eight synthetic frontend fixtures now include gambling, hidden, protected and code-clue results; A15's exact one-422 console rule is unchanged.
- Signals added/changed: display-only grouping; no frontend verdict logic added.
- Deviations from the brief: local browser gates were completed through approved elevated execution rather than requiring the user to run them. An interrupted initial audit had no completion claim; a fresh final audit passed. A generic empty-evidence display regression was fixed in production rendering without weakening its test.
- Limits found: browser API responses are mocked; they validate UI contracts/layout/accessibility, not a live VirusTotal call. Synthetic backend API tests and direct-engine demo checks cover actual local analysis.
- Needs Prajval: optional rehearsal. Five non-installable synthetic ZIP fixtures are in /private/tmp/scam-shield-demo.1rprDi/. Real engine results: benign no_warning_signs; loan/gambling/hidden likely_scam; protected cant_judge. No real malware or APK binaries used.
- Open questions for Claude/Prajval: none for F1.
- Next slice: L2c (implemented in this batch).

### L2c default-off hash-only reputation integration
- Finished (UTC): 2026-11-08 18:47
- Agent / model / effort: Codex, current configured model; no subagents.
- Prompt designed by: user's all-remaining-work instruction and handoff L2c.
- Files changed: src/shield/core/net.py; src/shield/apps/context.py; src/shield/api/main.py; src/shield/apps/apk.py; frontend/src/api.ts; frontend/src/lib/tabs.ts; frontend/src/components/AppBox.tsx; frontend/src/components/Result.tsx; shared docs/tests/worklog.
- Files created: src/shield/apps/hash_reputation.py; tests/test_apk_optional.py (shared with L3).
- Commands run and exit codes: all provider interactions used MockTransport or a mocked net.request. Optional-feature tests passed; combined backend exit 0 (1349/head); existing L7 allowlist/no-redirect/no-update checks exit 0 with 0 actual network attempts. No live provider API call executed.
- Test counts: 44 optional-feature cases shared with L3; 1349 combined backend tests/head; all frontend/browser/golden gates passed as recorded below.
- Behaviour added (plain English, 3 to 6 lines)
  - VirusTotal file-report GET receives only SHA-256, through the separate exact-host/path apk_hash kind; uploads, redirects, extra parameters and other methods/endpoints are refused.
  - Server enablement, an environment key, explicit live-approval flag and per-file/check consent are all required. Defaults are off.
  - Missing configuration, timeout, rate limits and malformed responses leave static analysis intact. Unknown/zero-detection reports never lower or reassure.
  - A matching report with positive malicious count raises Likely scam. No provider filenames, key or extracted strings enter output/logs.
- Signals added/changed: apps.hash_malicious (Likely scam); optional neutral/failure hash_reputation fact with narrow sent-data disclosure.
- Deviations from the brief: added an explicit SHIELD_HASH_LIVE_APPROVED gate to prevent accidental first use before approval, and local per-process rolling 4/minute and 500/day throttles. JSON answer-only checks reject hash flags; unreadable uploads do not trigger a provider request.
- Limits found: first live lookup remains unrun, since key configuration and explicit approval are still needed. Provider/account quota and availability remain external. Public API terms restrict commercial/business use; current terms and official references are in docs/apk_checks.md.
- Needs Prajval: configure SHIELD_HASH_API_KEY locally (environment only) and explicitly approve a first live hash-only check if desired. SHIELD_HASH_LOOKUP_ENABLED and SHIELD_HASH_LIVE_APPROVED remain off. Do not paste a key into chat or reports.
- Open questions for Claude/Prajval: enable/test the optional live feature, or keep it off? All code and mocked checks are complete.
- Next slice: L3 (implemented and evaluated in this batch).

### L3 approved public-data permission classifier
- Finished (UTC): 2026-11-08 18:47
- Agent / model / effort: Codex, current configured model; local CPU training only, no subagents/GPU/cloud/private data.
- Prompt designed by: user approved all implementation, then explicitly approved UCI TUNADROMD feature CSV (CC BY 4.0) download and local training in this chat.
- Files changed: src/shield/apps/apk.py; src/shield/core/net.py; tests/test_apk.py; shared docs/worklog.
- Files created: src/shield/apps/permission_classifier.py; scripts/fetch_apk_features.py; scripts/train_apk_classifier.py; reports/apk_classifier_v1.md; approved ignored artifacts data/reference/apk_classifier/TUANDROMD.csv and source.json; models/apk/permission_classifier_v1.json and .meta.json. tests/test_apk_optional.py is shared with L2c.
- Commands run and exit codes:
  - Initial approved feature download under the default sandbox failed offline (exit 1), without opening any archive member. The fixed CSV-only helper then ran with approved elevated network permission: exit 0. Its archive contained exactly TUANDROMD.csv; no APK requested/read.
  - SHIELD_APK_DATA_DOWNLOAD_APPROVED=1 .venv/bin/python scripts/fetch_apk_features.py: exit 0, approved public table/provenance saved locally.
  - .venv/bin/python scripts/train_apk_classifier.py: exit 0, accepted model/report produced. Held-out predictions computed once; no later tuning/rescoring.
  - Frozen --rebuild-model-only to a temporary model path: exit 0; reconstructed JSON exactly equals the shipped bundle without validation/test prediction calls.
  - Combined runtime/unit/integration gates: exit 0, 1349 tests/head; schema 6 preserved and source/model malformed-input tests passed.
- Test counts: 1349 backend/head, 771 frontend, axe 124/0, contrast 3158/3158, tabs 612/612, golden 69/0 differences/0 attempts/head.
- Behaviour added (plain English, 3 to 6 lines)
  - Raw source has 4465 rows; one empty row dropped. 4464 labelled rows reduce to 482 feature/label pairs across 479 permission profiles, with three conflicting profiles kept together.
  - 209 permission features are aligned to requested Android permissions; 27 API features and five ambiguous namespace columns are excluded. At least two aligned permissions are required for assessment.
  - Train/validation/test are split by exact profile. C and threshold use validation only; group-weighted held-out metrics beat the predeclared trivial baseline gate.
  - Model output adds only one Suspicious signal, never lowers a rule or claims observed behaviour. Loading uses bounded JSON, not pickle or executable model content.
  - Fresh checkouts can rebuild the ignored bundle from the frozen report recipe without re-evaluating held-out data.
- Signals added/changed: apps.permission_profile, Suspicious at most, with local-public-data provenance. No raw probability or new response field.
- Deviations from the brief: exact permission-profile groups substitute for unavailable malware-family IDs; limitation is stated. One metadata arithmetic error (conflicting profiles 1 vs correct 3; duplicates 3982) was corrected without retraining/rescoring. Optional-model paths are isolated in tests so old manifest-policy assertions do not depend on workstation artifacts; eligibility rejects sparse profiles before any model file read.
- Limits found: held-out ROC AUC 0.86797 (95% group-bootstrap 0.74390–0.96430); AP 0.75084 (0.52946–0.91454); operating recall 0.32258 and FPR 0.01770. AP-minus-prior lower CI is positive. These global data metrics do not measure Indian loan/betting/KYC-scam accuracy; exact-group separation cannot establish family separation. Full provenance/counts/CI in reports/apk_classifier_v1.md.
- Needs Prajval: review report and rehearse. Public data/model artifacts are deliberately Git-ignored; no force-add/stage/commit performed. No further dataset approval needed.
- Open questions for Claude/Prajval: none for the implemented classifier; only optional first live hash setup/approval remains.
- Next slice: implementation complete; first live hash check waits for the user. do NOT merge or push.

## Shared final verification for L2b / F1 / L2c / L3

All Python regressions used .venv, offline model hubs, disabled live link checks,
CPU text inference and a fresh temporary TLD cache per invocation. Final commands:

- .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apps.py tests/test_api.py tests/test_apk.py tests/test_apk_l1a.py tests/test_apk_l1b.py tests/test_dex_strings.py tests/test_apk_l2b.py tests/test_apk_optional.py: exit 0, 1349 passed, 1 existing joblib warning, 128.14 s.
- SHIELD_TEXT_HEAD=baseline with the same exact pytest file list: exit 0, 1349 passed, 1 existing warning, 82.69 s.
- .venv/bin/python /private/tmp/name_rbi_golden.py after and the same command with SHIELD_TEXT_HEAD=baseline: each exit 0, 69 inputs, 0 differences, 0 network attempts; references were not replaced.
- From frontend: npm test (exit 0, 771/16 files); npm run build (exit 0, 494 modules, existing Vite chunk-size warning).
- From frontend, elevated local mocked browser runs: node e2e/axe.mjs (exit 0, 124 audits/0 violations); node e2e/contrast.mjs (exit 0, 3158/3158 text elements); node e2e/tabs.mjs --shots /private/tmp/scam-shield-final-shots (exit 0, 612/612 checks). A15 self-check still rejects extra console errors/500s/excess 422s.
- Logs: /private/tmp/scam-shield-axe-final2.log; /private/tmp/scam-shield-contrast-final.log; /private/tmp/scam-shield-tabs-final.log. Browser API responses were mocked; no live provider/backend E2E claim.
- Two synthetic mobile previews captured and inspected: /private/tmp/scam-shield-controls.png and /private/tmp/scam-shield-protected.png. No clipping/overlap observed; no real/private data pictured.
- scripts/make_demo_apk.py and real-engine checks on all five output files: exit 0, expected levels matched. No installable/executable APK or malware used.
- Existing L7 network allowlist/no-redirect/no-update checks under socket guard: exit 0, 0 attempts. App runtime AST review: exit 0, no direct network/execution/extraction imports/calls. Protected message/link/router/text-preparation/PII/config runtime diff: empty. git diff --check: exit 0.
- Intermediate failures were not counted as passes: a synthetic DEX class-table builder omitted its table bytes from declared file size (46 new cases failed; builder fixed, parser assertions unchanged); one optional-test parenthesis error was fixed; one empty-evidence UI fallback regression was fixed in production code. Intermediate passing 1343/1345 runs preceded added verified library/transport cases; 1349 is the final count.
- Combined changed source scope is 27 tracked modified files + 18 new source/test/report/script files, plus explicitly approved ignored public-data/model artifacts. Pre-existing untracked tooling/handoff preserved. Protected real/family data was never read, listed, changed or transferred. No eval_real run/import, install, paid credits, stage, commit, merge or push.

## APK upload limit increase — 2026-11-09 (Asia/Kolkata)

- User request: increase the APK upload size to 100; interpreted as 100 MiB, preserving the existing binary units (104,857,600 bytes).
- Updated backend file cap (also consumed by the multipart reader), frontend validation/help/error copy, oversized browser fixture, existing size-error assertion and the current limits table. Archive expansion, entry-count, manifest and DEX analysis budgets remain unchanged. No other implementation changes.
- Checks: tests/test_apk.py exited 0 with 151 passed on the default head (1.96 s), and 151 passed with SHIELD_TEXT_HEAD=baseline (1.15 s); frontend npm test exited 0 with 771 passed, and npm run build exited 0 (existing bundle-size warning). Browser suite was not rerun for this limit/copy change.
- Direct in-memory synthetic multipart boundary check exited 0: exactly 100 MiB was accepted and its manifest parsed; 100 MiB + 1 byte was refused with the updated fixed size explanation. Sockets were denied; no network request, real APK, installation or execution was involved.
- No deviations requiring user input. No commit, merge or push.

## Running-app upload failure — 2026-11-09 (Asia/Kolkata)

- User reported the generic App failure for a 55 MB APK. Local health and a small synthetic upload returned HTTP 200, but a 100 MiB synthetic upload against the running backend returned the old 50 MiB size-error report. The backend process was about nine hours old and had not reloaded the source change.
- Restarted the local app with offline model hubs and --skip-update. The frontend process stopped during the combined restart and was started separately; both services were then verified healthy through the Vite proxy. No production code or timeout was changed.
- Final running-app check: exactly 100 MiB of harmless synthetic ZIP data returned HTTP 200 in 0.151 s through port 5173, with the expected synthetic manifest package parsed. This verifies the new cap is loaded; the user's file was not inspected or copied. No external requests, downloads, install/execution, commit or push.

## Clean APK interface — 2026-11-09 (Asia/Kolkata)

- User asked for a clean APK checker. App file mode now shows the upload control, static-analysis notice and Analyse APK action. Questions and explicit hash opt-in are grouped in a native Optional information disclosure, initially closed. Its summary marks incomplete paired answers or retained answers/hash selection. Duplicate bottom navigation actions were removed; the three mode controls remain.
- APK App file facts and the complete scope note are under Technical details, initially closed. Verdict, grouped findings and advice remain visible. Actual off-device hash disclosures stay outside the collapsed content. Other result panels retain their existing markup. No backend, classifier, gambling rule, upload cap or API contract change.
- Updated existing browser journeys to open optional controls before using them, retain their exact multipart-body assertions, open technical facts before checking them, and exercise both disclosures with the keyboard. Added expanded-options and expanded-details audit fixtures. The A15 exact expected-422 allowance and its rejection self-checks remain unchanged.
- Checks exited 0: frontend npm test, 771/16 files; final npm run build, 494 modules (existing bundle-size warning); node e2e/tabs.mjs --only F, 166/166; node e2e/axe.mjs, 132 audits/0 violations; final node e2e/contrast.mjs, 2888/2888 visible text elements. Logs: /private/tmp/scam-shield-clean-unit-final.log, /private/tmp/scam-shield-clean-build-final.log, /private/tmp/scam-shield-clean-tabs-final.log, /private/tmp/scam-shield-clean-axe.log, /private/tmp/scam-shield-clean-contrast-final.log.
- Initial contrast run exited 1 (3532/3544): Chrome retained text-range geometry for content hidden by native closed details. Production CSS now explicitly applies display:none to closed disclosure content. No contrast thresholds, audit filters, assertions or tests were loosened; expanded states are audited too. The final rerun exited 0.
- Inspected mobile dark upload and desktop light result previews; no clipping/overflow observed. Four additional local synthetic browser scenarios (390/1440, light/dark) verified file-only submission, hash opt-in summary, collapsed facts, keyboard expansion and no overflow/external requests. A separate mocked hash-result check verified the off-device notice remains visible while facts are closed. Previews: /private/tmp/scam-shield-clean-preview/.
- No backend suite rerun for this frontend-only change. No real APK, message, private dataset, external provider, installation, credits, commit, merge or push involved. No further user input needed for this layout change.

## Removed questionnaire mode tab — 2026-11-09 (Asia/Kolkata)

- Removed the How did you get it? mode button at the user's request. The App mode row has exactly Look up an app and App file. Existing lookup follow-up/sample routes to the answer-only form and optional upload answers remain available. No backend policy or contract change.
- Existing frontend assertions now require the removed label to be absent; browser journeys use existing sample/follow-up navigation to preserve questionnaire coverage. No test was deleted, skipped or loosened.
- npm test exited 0, 771 tests/16 files; npm run build exited 0, 494 modules (existing bundle warning); git diff --check exited 0. Full local mocked browser run exited 0 with 628/628 checks passed; log: /private/tmp/scam-shield-two-app-tabs-browser.log. The user subsequently requested a plan for gambling detection; no gambling implementation has been started. No commit, merge or push.

## Gambling-content checker implemented — 2026-11-09 (Asia/Kolkata)

- Added gambling_content.py, bounded resource/default-label and selected text-asset parsing, DEX clue collection and canonical assessment facts; added the compact frontend card and regenerated eight synthetic frontend fixtures. Existing security tiers are retained. No model change or paid AI service was needed.
- Added 20 synthetic tests: neutral identities with gambling content, direct default resource labels, DEX-only caution, duplicated/separate units, generic payment and free-game/news/review/disclaimer near misses, Unicode normalization, malformed resources, unsupported resource encoding, invalid text encoding and extraction/work limits.
- Final explicit backend suite (test_apps, test_api, test_apk, test_apk_l1a, test_apk_l1b, test_dex_strings, test_apk_l2b, test_apk_optional, test_gambling_content): default exit 0, 1369 passed/1 existing warning, 85.14 s; baseline exit 0, 1369 passed/1 existing warning, 51.60 s. Logs /private/tmp/gambling-final-default.log and /private/tmp/gambling-final-baseline.log.
- Frontend exit 0: 771 tests/16 files and build (494 modules, existing bundle-size warning). Sixteen local mocked browser/accessibility scenarios passed (strong/no-clear/partial/unreadable, both themes, 390/1440 widths), with no overflow or external requests. Mobile light screenshot inspected at /private/tmp/gambling-light-390.png.
- Restarted local app with offline model hubs and --skip-update. A synthetic resource-label APK through the live local Vite/API returned HTTP 200, resolved the expected label and reported Strong gambling clues. This was not the user's real APK and establishes no real-world detection accuracy.
- Initial regression run failed because numbered gambling fact keys violated the schema's letters/underscores constraint. Fixed production keys to alphabetic suffixes; retained all tests. Subsequent checks exited 0.
- Limits/deviations: deliberately supports a bounded resource-format subset, with partial coverage for other configurations; no runtime/remote/opaque-code recovery and no hard wall-clock process termination. No raw source strings are retained as findings. Heuristic false positives remain possible for embedded content. No real APK downloaded, installed or executed; no protected data touched, credit spend, commit, merge or push.

## Rummy name false negative corrected — 2026-11-09

- The user reported a resolved Rummy Go X label with No clear gambling clues. The first implementation matched money-qualified rummy phrases only. Added a separate weak identity clue for rummy labels/packages, with educational/free-game/disclaimer exclusions. No package, certificate or brand-specific allow/block entry was added.
- Added 12 synthetic regression cases covering literal/resource labels, camel/case variants, educational near misses and unrelated DEX strings. Existing tests retained. Relevant tests/test_gambling_content.py, tests/test_apk_l1b.py and tests/test_apk.py exited 0: default 610 passed (2.00 s), baseline 610 passed (1.94 s). Logs /private/tmp/rummy-fix-default.log and /private/tmp/rummy-fix-baseline.log.
- Restarted local app with offline model hubs and list updates disabled. The user's actual file was not accessed; the live check uses a harmless synthetic resource-label fixture. No model change, data download, paid service, commit, merge or push.

### Lv1a APK label resolution, identity and whole-app text

Built on apk-levels, uncommitted. The original 64-member selection omitted a 152,708-byte standard resource table. Reading the table first resolves its dense default label. Web files have second priority. Other text candidates retain archive order. The eight core lending words apply only to the disguise finding. The separate loan profile and directory checks use the full vocabulary. The loader tier and package-only directory lookup remain open limits.

#### Owner runs

Each input was read once for a timed in-memory static check. The times exclude reading the input from disk. Both owner reports were Suspicious, with Possible gambling clues and complete text coverage.

| Input | Seconds | Text scanned / eligible | Binary skipped | Canonical clues |
|---|---:|---:|---:|---|
| yonoarcade_test1.apk | 1.067 | 1,696 / 1,696 | 249 | Betting or money-game wording · Deposit or winnings-withdrawal wording |
| feelthe.antiques.rightnow_local.apk | 0.143 | 0 / 0 | 1,987 | Rummy-related app name; real-money play is unconfirmed. |
| Synthetic 1,500 JSON members | 0.038 | 1,500 / 1,500 | 2 | Betting or money-game wording · Deposit or winnings-withdrawal wording |

The broader sniff identifies additional text beyond the previous 1,390 file candidates. Resources and DEX contribute separately to the gambling assessment. The synthetic report had Strong gambling clues and a No warning signs security level.

**yonoarcade_test1.apk** evidence in order: apps.dex_loading, apps.exported_unguarded, apps.cleartext, apps.dex_destination.

1. The code strings suggest loading code or native libraries later.
2. An enabled component is exported without a declared permission guard.
3. The application explicitly allows cleartext network traffic.

**feelthe.antiques.rightnow_local.apk** evidence in order: apps.gambling_disguised, apps.overlay, apps.dex_loading, apps.dex_shell, apps.label_package_mismatch, apps.gambling_name_weak, apps.exported_unguarded, apps.cleartext.

1. The gambling-related app label shares no word with the package name.
2. The manifest requests drawing over other apps.
3. The code strings suggest loading code or native libraries later.

#### Synthetic level comparison

Baseline dc09c67 and the working tree produced 1,295 paired reports. Seventeen rose from No warning signs to Suspicious and two rose from Suspicious to Likely scam. The old 19 + 2 tally included Cash Ledger and Quick Cash. Both now retain the baseline level. Call numbers distinguish separate invocations of the same fixture. In the monotonicity test, call 1 is the file alone, call 2 includes website/other questionnaire answers and call 5 includes only the loan-access answer.

| Test ID and call | Label | Package | Level change | Evidence |
|---|---|---|---|---|
| `tests/test_apk.py::test_rbi[absent]` #1 | Quick Loan | `com.example.client` | No warning signs → Suspicious | `apps.loan_disguised` |
| `tests/test_apk.py::test_rbi[malformed]` #1 | Quick Loan | `com.example.client` | No warning signs → Suspicious | `apps.loan_disguised` |
| `tests/test_apk.py::test_rbi[listed]` #1 | Quick Loan | `com.example.client` | No warning signs → Suspicious | `apps.loan_disguised` |
| `tests/test_apk.py::test_monotonic[permissions0-yes]` #1 | Loan | `com.example.client` | No warning signs → Suspicious | `apps.loan_disguised` |
| `tests/test_apk.py::test_monotonic[permissions0-yes]` #2 | Loan | `com.example.client` | Suspicious → Likely scam | `apps.loan_disguised + apps.loan_answer` |
| `tests/test_apk.py::test_monotonic[permissions0-yes]` #5 | Loan | `com.example.client` | Suspicious → Likely scam | `apps.loan_disguised + apps.loan_answer` |
| `tests/test_apk.py::test_monotonic[permissions0-no]` #1 | Loan | `com.example.client` | No warning signs → Suspicious | `apps.loan_disguised` |
| `tests/test_apk.py::test_monotonic[permissions0-no]` #2 | Loan | `com.example.client` | No warning signs → Suspicious | `apps.loan_disguised` |
| `tests/test_apk.py::test_monotonic[permissions0-no]` #5 | Loan | `com.example.client` | No warning signs → Suspicious | `apps.loan_disguised` |
| `tests/test_apk.py::test_monotonic[permissions0-not_sure]` #1 | Loan | `com.example.client` | No warning signs → Suspicious | `apps.loan_disguised` |
| `tests/test_apk.py::test_monotonic[permissions0-not_sure]` #2 | Loan | `com.example.client` | No warning signs → Suspicious | `apps.loan_disguised` |
| `tests/test_apk.py::test_monotonic[permissions0-not_sure]` #5 | Loan | `com.example.client` | No warning signs → Suspicious | `apps.loan_disguised` |
| `tests/test_gambling_content.py::test_resource_label_resolution` #1 | Casino deposit to play | `com.example.client` | No warning signs → Suspicious | `apps.gambling_disguised + apps.gambling_keywords` |
| `tests/test_gambling_content.py::test_rummy_name_is_possible_not_confirmed[False-Rummy Go X]` #1 | Rummy Go X | `com.example.client` | No warning signs → Suspicious | `apps.gambling_disguised` |
| `tests/test_gambling_content.py::test_rummy_name_is_possible_not_confirmed[False-RummyGoX]` #1 | RummyGoX | `com.example.client` | No warning signs → Suspicious | `apps.gambling_disguised` |
| `tests/test_gambling_content.py::test_rummy_name_is_possible_not_confirmed[False-RUMMY GO X]` #1 | RUMMY GO X | `com.example.client` | No warning signs → Suspicious | `apps.gambling_disguised` |
| `tests/test_gambling_content.py::test_rummy_name_is_possible_not_confirmed[True-Rummy Go X]` #1 | Rummy Go X | `com.example.client` | No warning signs → Suspicious | `apps.gambling_disguised` |
| `tests/test_gambling_content.py::test_rummy_name_is_possible_not_confirmed[True-RummyGoX]` #1 | RummyGoX | `com.example.client` | No warning signs → Suspicious | `apps.gambling_disguised` |
| `tests/test_gambling_content.py::test_rummy_name_is_possible_not_confirmed[True-RUMMY GO X]` #1 | RUMMY GO X | `com.example.client` | No warning signs → Suspicious | `apps.gambling_disguised` |

#### Changed test expectations

| Test or control | Previous working-tree expectation | Final expectation and reason |
|---|---|---|
| Keyword matrix | Cash Ledger exception to the warning flag | Original HEAD assertion exactly, with the warning flag as the sole selector |
| CashKaro and Ruby Credit | Loan disguise present, Suspicious for Ruby Credit | Absent, ordinary financial wording alone does not trigger disguise |
| Literal and resolved vocabulary matrix | Every matched lending word could trigger disguise | Only matched core words qualify. The package-only RBI expectation retains the full vocabulary |
| Six rummy name variants | All Suspicious with unrelated package | Matching package equals the neutral control, has weak name evidence and lacks disguise. Unrelated package remains Suspicious with disguise. Both retain the label, assessment and canonical clue assertions |
| Late resource table | Partial in every case | Complete for a valid table, partial for each of the three damaged tables |
| 256 KiB + 1 asset and 65 text members | Both partial | Complete with 1/1 and 65/65, respectively |
| Collector exhaustion | 8 MiB precharged caused partial with no hit | 250 MiB precharged causes the same assertions to hold at the new ceiling |
| Invalid UTF-8 | A bad first byte was partial | A bad prefix is binary. Invalid data after an accepted 4 KiB prefix is partial. Separate tests cover both |
| Guarded archive reads | Exactly two DEX reads and zero network attempts | Exactly two DEX reads plus the manifest sniff and the synthetic text member named ../../payload.py. Zero network attempts and all execution, write and extraction guards remain |

#### Verification

The main repository metadata was read-only. A local shared bare repository supplied worktree metadata for the detached baseline at /tmp/lv1a_base. Its optional APK model was linked to the same local artifact for the comparison. Both the link and the worktree were removed. The historical fixture capture intentionally exercised HEAD expectations on the new code. Eleven historical cases failed there. The current unresolved-label and guarded-reader fixtures supplied the two missing or obsolete calls. The comparison checked identical test keys and per-key call counts, including malformed archive cases whose ZIP timestamps changed.

Frontend Vitest passed 861 tests across 24 files. The production build passed. The local listener probe failed with EPERM. Browser apps, axe and contrast checks were NOT RUN. The deadline is cooperative and covers the content pass only. The browser allows 75 seconds from the POST. Existing archive admission can refuse a file before its eligible text count is known.

A separate real-clock synthetic check with SHIELD_APK_SCAN_SECONDS=0.01 retained the early strong clue, completed 1,480 members and left 21 awaiting classification. The deterministic test advances a synthetic monotonic clock to exercise the same condition on faster or slower hosts. When time expires, the denominator counts members already identified as text. The separate pending count records the remaining candidates.

The scope audit parsed all ten affected Python files and inspected new or changed AST nodes. No added network imports, command execution, extraction or upload writes were found. Existing guard tests import subprocess to forbid calls and the DEX URL marker parser already imports urllib.parse. The keyword-matrix file matches HEAD byte for byte. Git status has only the intended path changes compared with preflight. The current repository has only its main worktree.

| Final command or gate | Exit | Result |
|---|---:|---|
| Focused pytest on the nine requested modules, default head | 0 | 1,429 passed in 92.00 s, one existing core-count warning |
| Same pytest command, SHIELD_TEXT_HEAD=baseline | 0 | 1,429 passed in 51.75 s, same warning |
| Focused pytest on test_dex_strings.py and test_gambling_content.py | 0 | 196 passed in 2.74 s |
| golden_w1.run('after', False) with connection counter, both heads | 0 each | 5,733 inputs each, zero attempts |
| golden_w1.compare() using the existing before captures, output under /tmp | 0 | Zero router or report differences |
| npm test / npm run build | 0 / 0 | 861 tests, 24 files / 505 modules |
| Named owner and synthetic timing script | 0 | Three successful checks, times above |
| git diff HEAD -- tests/test_apk_l1b.py | 0 | Empty |
| Python AST scope audit / git diff --check | 0 / 0 | Passed |
| git worktree list | 0 | Main worktree only |

An initial Vitest mock returned an app-lookup report for an upload. Using an APK fixture corrected the schema error. An initial comparison run mixed imports from both test directories. Selecting the baseline fixture builders explicitly corrected collection. The focused application test counts above include only successful runs.

### Lv1a-F6 — gambling content in visible reasons

Each canonical clue retains its own sources. Bundled and resource hits for both phrase families raise Suspicious across files. Betting-only app text and DEX-only betting strings are Noted. The Gambling card retains the Lv1a summary and coverage rules. The delivery-source escalation still checks gambling name keywords. Schema 6 applies.

The two authorised offline owner checks produced these results. Evidence IDs below omit the common `apps.` prefix.

| File | Level and time | Ordered evidence IDs | Gambling assessment and coverage | Canonical clues |
|---|---|---|---|---|
| yonoarcade_test1.apk | Suspicious, 1.053 s | gambling_content, dex_loading, exported_unguarded, cleartext, dex_destination | Possible gambling clues. Complete, 1,696/1,696 text, 249 binary. | Betting or money-game wording · Deposit or winnings-withdrawal wording |
| feelthe.antiques.rightnow_local.apk | Suspicious, 0.141 s | gambling_disguised, overlay, dex_loading, dex_shell, label_package_mismatch, gambling_name_weak, exported_unguarded, cleartext | Possible gambling clues. Complete, 0/0 text, 1,987 binary. | Rummy-related app name; real-money play is unconfirmed. |

The first file showed these reasons in order.

1. The app's own text contains betting wording and deposit or withdrawal wording.
2. The code strings suggest loading code or native libraries later.
3. An enabled component is exported without a declared permission guard.

The second file showed these reasons in order.

1. The gambling-related app label shares no word with the package name.
2. The manifest requests drawing over other apps.
3. The code strings suggest loading code or native libraries later.

#### Synthetic level changes

Of 1,553 paired synthetic reports, 14 moved from No warning signs to Suspicious. All 14 had package `com.example.client` and gained `apps.gambling_content`. Each row identifies one report. Parameter descriptions identify long pytest byte-string IDs by their fixture values.

| Test ID | Label |
|---|---|
| test_gambling_content.py::test_local_content_combination_and_privacy | Example |
| test_gambling_content.py::test_malformed_resource_preserves_other_findings[empty] | Example |
| test_gambling_content.py::test_malformed_resource_preserves_other_findings[bad] | Example |
| test_gambling_content.py::test_malformed_resource_preserves_other_findings[resources() truncated by one byte] | Example |
| test_gambling_content.py::test_malformed_resource_preserves_other_findings[24 zero bytes] | Example |
| test_gambling_content.py::test_unknown_resource_encoding_does_not_invent_label | Not readable |
| test_gambling_content.py::test_late_json_clue | Example |
| test_gambling_content.py::test_large_script | Example |
| test_gambling_content.py::test_sniffed_members | Example |
| test_gambling_content.py::test_short_deadline | Example |
| test_gambling_content.py::test_character_split_at_sniff_boundary[utf-8] | Example |
| test_gambling_content.py::test_character_split_at_sniff_boundary[utf-16] | Example |
| test_apk_lv1.py::test_content_sources[same-window] | Example |
| test_apk_lv1.py::test_content_sources[resource-money] | Example |

One existing assertion changed in `test_local_content_combination_and_privacy`. It previously required equality with the empty control's level. It now requires Suspicious because both qualifying phrases occur in bundled text. The Strong summary and both privacy checks still run. The unchanged control previously yielded No warning signs. The cross-file priority fixture already had a Suspicious loader clue before F6.

The comparison used the Lv1a source and synthetic tests exported from `bbd7f74` under `/tmp`, with the local optional permission model available to both runs. The fixture harness captured 1,331 passing baseline cases and 1,351 passing current cases. Replaying the 20 new cases on old code supplied their prior reports. That diagnostic replay exited 1 on 13 expected F6-only assertions and is excluded from the pass counts. The temporary baseline tree was removed.

The requested nine-module Lv1a count of 1,429 and the two-module count of 196 shared 47 gambling-content cases. Adding 20 F6 cases gives 1,598 distinct cases per head. Tests used the project virtual environment, CPU and offline environment specified for the slice.

| Final check | Exit | Result |
|---|---:|---|
| Ten requested focused pytest modules, MuRIL | 0 | 1,598 passed in 69.86 s, one joblib core-count warning |
| Same command, baseline | 0 | 1,598 passed in 46.34 s, same warning |
| Golden W1 after replay with socket-attempt counter, each head | 0 each | 5,733 inputs per head, zero network attempts |
| Golden W1 comparison against existing before captures | 0 | Zero router and report differences on both heads |
| AST and changed-line inspection of four Python files, git diff --check | 0 | Nine intended tracked paths changed |

Codex ran this slice in one thread. The requested Sonnet model was unavailable in this session. The scanner still counts a member with a failed 4 KiB sniff as binary. BUGS.md tracks this for Lv3d.

### Lv1b — threat categories, evidence records and coverage

- Agent / model / effort: Claude Code, Sonnet 5.5, high; one thread, no subagents. Built from `docs/plans/apk_lv1b_design.md` with the owner answers Q1 = (b), Q2 = complete with a zero count, Q3 and Q4 as recommended.
- Files created: `src/shield/apps/threat_labels.py`, `src/shield/apps/evidence.py`, `tests/test_apk_lv1b.py`. Files changed: `src/shield/apps/apk.py` (`analyse_apk`, `ApkAnalysis`; `check_apk` is a one-line wrapper; no `Evidence(...)` is built directly any more), `src/shield/apps/gambling_content.py` (`Clues.resource_status` and one `finally`), `docs/plans/apk_levels.md`, `docs/apk_checks.md`, `docs/decisions/README.md`, `BUGS.md`, this file. The design file `docs/plans/apk_lv1b_design.md` is still untracked.
- Result: every Report is byte-identical to before. Coverage and the category summary exist only inside `ApkAnalysis`. Schema 6 unchanged.

| Check | Exit | Result |
|---|---:|---|
| `tests/test_apk_lv1b.py` alone | 0 | 138 passed |
| Eleven gate modules, default head | 0 | 1,736 passed in 65.7 s |
| Same, `SHIELD_TEXT_HEAD=baseline` | 0 | 1,736 passed in 44.6 s |
| Existing ten modules with a recording plugin, before and after | 0 / 0 | 1,598 passed each; 1,733 APK Reports captured each; 1,731 identical by key, 2 paired by report hash (the test id embeds a zip timestamp); 0 different |
| Golden W1 replay with socket counter, both heads | 0 | 5,733 inputs each, 0 router and 0 Report differences, 0 network attempts |
| Owner files, `check_apk` before and `analyse_apk` after | 0 | Report JSON and reasons identical for both |
| AST scan of the four Python files against HEAD, `git diff --check` | 0 | No new subprocess, exec, extraction, write or network construct |

Owner files (no string from them printed): yonoarcade_test1.apk, Suspicious, 1.03 s (1.03 s before): gambling_content, dex_loading, exported_unguarded, cleartext, dex_destination; categories gambling_real_money, dropper_loader. feelthe.antiques.rightnow_local.apk, Suspicious, 0.14 s: gambling_disguised, overlay, dex_loading, dex_shell, label_package_mismatch, gambling_name_weak, exported_unguarded, cleartext; categories gambling_real_money, banking_overlay, dropper_loader, device_control. Both have certificate and resources coverage `complete`, native libraries and signature verification `not_assessed`. The dropper and device-control entries come from SDK-common DEX strings (F2).

Deviations from the design: (1) the golden recording plugin buffers in memory and writes at session end, because the design's version appended to a file during each test and three existing "no writes" tests failed on that; (2) the golden compare pairs two parametrized test ids that embed a zip timestamp by report hash. The new `test_only_c4_is_unreadable` replaces a skip in L14 so that no case is skipped. Evidence id `apps.ap11_filename` was not seen in the existing suites; the new tests cover it (L2, L8). Two mutations of the new code were caught by the new tests and reverted. Frontend untouched; no Vitest or e2e run was needed.

### 2026-11-22 — Lv2a public APK feature dataset audit

Audited the six requested releases and MH-1M against the upload parser and Level 3 plan. Recommend KronoDroid real-device v1 for local research, with family and archive-modification splits subject to release checks. Owner approval pending. [Audit and proposed fetch targets](../../reports/apk_dataset_audit_v1.md). Documentation only. No dataset payload fetched, no tests or training run. Codex completed the work in one thread. The requested Opus model was unavailable.

### 2026-11-22 — Lv2b KronoDroid schema and aligned feature recipe v2

- Agent / model / effort: Claude Code, Sonnet 5.5, high; one thread, no subagents. Preflight first stopped on an uncommitted O3 approval line; the owner committed it (`a1e39f9`) and the slice then ran.
- Fetched only the two approved zips (revision `c6ec3421…`) through `net.py`'s `apk_training_data` kind, which now allows exactly those two (host, path) pairs besides TUNADROMD, still behind `SHIELD_APK_DATA_DOWNLOAD_APPROVED=1`. Zips stay in git-ignored `data/reference/apk_kronodroid/`; zip and CSV SHA-256 are in `data/sources.yaml`; a mismatch on a later run fails. CSVs were read in memory only (member and 400 MB decompressed cap enforced).
- Result: 41,382 malware and 36,755 benign rows, 484 columns, 160 permission features in recipe v2. Excluded and why: 289 dynamic columns, VirusTotal, dates, sizes, hashes, package, label, family, permission summary counts, intent-filter counts, `Activities` / `NrServices` (definition unmatchable), six permission columns of unproven namespace. No SDK column exists in the released tables.
- Findings for the owner: the same package appears in 23,802 rows (several builds), so Lv2c must group by package as well as profile and family; 28,554 rows share a permission profile with a row of the other class; L3 maps the three voicemail permissions as `android.permission.*` (not changed here).
- Not changed: `check_apk`, every signal, schema "6", every verdict. `features_v2` is imported by nothing in `src/shield` (test-enforced).

| Check | Exit | Result |
|---|---:|---|
| `tests/test_apk_lv2b.py` alone | 0 | 49 passed; 48 passed and 1 skipped (data-dependent) with the zips moved aside |
| Twelve gate modules, default head | 0 | 1,785 passed in 71.9 s |
| Same, `SHIELD_TEXT_HEAD=baseline` | 0 | 1,785 passed in 45.8 s |
| Fetch rerun | 0 | both zips present, hashes match `data/sources.yaml`, nothing downloaded |

### 2026-11-22 — Lv2c candidate splits

The retry uses malware families and benign packages for initial assignment, followed by removal of minority-side package rows. All three evaluation sides passed the removal gate. The two candidate maps share protected rows across roles. Family validation contains 3,113 time dev-test rows. Time validation contains 3,456 family final-holdout rows and 307 family dev-test rows. No model fit or scoring occurred. The benchmark freeze and pre-registration are pending.

### Lv2c draft 1 after the cross-split decision

Globally removed 11,187 family final-holdout keys before computing the time cuts. Both protocols fitted and scored their own validation baselines. Count-only ROC AUC triggered the source/size warning on both. Two fresh builds produced identical digests for all eight files. The guarded loader verifies registered bytes and rejects protected keys on every time side. No Level 5 model trained. The pre-registration and split digests are in [the protocol](../plans/apk_benchmark_prereg_v1.md).

Final checks used the offline environment and section 12 APK modules plus Lv2b and Lv2c. Focused pytest exited 0 with 62 passed. Full APK gates exited 0 on both heads with 1,798 passed, zero skipped and one warning per head. The intended files contained zero exact dataset package tokens and zero unregistered SHA-256 values. Git ignores the benchmark directory. No staging, commit or push.


### Lv2c draft 2 before commit

After the redraw and post-de-duplication top-up, validation retained 19 families, dev-test 20 and final holdout 24. The time split excluded all 5,829 retained family final-holdout keys. The two validation-only baseline runs triggered the registered permission-count warning. The [pre-registration](../plans/apk_benchmark_prereg_v1.md) records the split hashes, validation intervals and per-family table. Two ZIP builds matched byte for byte on all eight files. The focused suite passed 67 tests and the Section 12 APK suite passed 1,803 tests on each head. No existing Lv2c test assertion changed.

### Lv2d India APK fixture suite

- Finished (UTC): 2026-11-22 08:41
- Agent / model / effort: Codex, one thread. Sonnet unavailable.
- Prompt designed by: unspecified.
- Files changed: `docs/apk_checks.md`, `docs/plans/apk_levels.md`, `docs/handoff/apk_scan_worklog.md`.
- Files created: `tests/fixtures_apk_india.py`, `tests/test_apk_india_suite.py`, `reports/apk_india_suite_v1.md`.
- Commands run and exit codes: Preflight passed on `apk-levels` at `6025b62`. Project venv `python -m pytest -q -p no:cacheprovider tests/test_apk_india_suite.py` exited 0 on MuRIL and baseline. The cumulative Section 12 command, including Lv2b, Lv2c and Lv2d, exited 1 on each head. `git diff --check` exited 0.
- Test counts: focused suite 21 passed per head. The cumulative gate collected 1,824 per head. Each run reported 2 failures, 165 setup errors and 2 existing data-dependent skips. Neither gate qualifies as a passing count. No frontend or golden run was requested. Owner rerun on the real tree with data/ present (2026-11-22): 1,824 passed on each head, exit 0; the earlier failures came from Codex's data-less temporary checkout.
- Behaviour added: 21 non-installable in-memory APKs exercise the public verdict against the recorded policy. Tests also pin Lv1b categories, evidence IDs and two fixture facts. The synthetic RBI list and per-case catalogue use temporary paths. The [case report](../../reports/apk_india_suite_v1.md) records 18 policy passes, one gap and two known limits.
- Signals added/changed: none.
- Deviations from the brief: Both heads ran offline in a temporary checkout with the project's models and without the data directory. API startup requires the local gambling-domain table. The Lv2b and Lv2c benchmark checks skip automatically without their ZIPs and freeze. Unrelated pre-existing untracked files also appear in the worktree status.
- Limits found: P1 bank-label impersonation (Lv6a), L6 bookkeeping false alarm (D38 limit 1), C1 clean verdict without DEX (Lv3a).
- Needs Prajval: Resolve the Section 12 data-access constraint before accepting the gate. Changes remain uncommitted.
- Open questions: none about the fixture expectations.
- Next slice: Lv3a follows Level 2. Lv1c remains open.

**2026-11-24 follow-up.** The 22 November owner rerun resolved the gate-access issue with 1,824 passes per head (exit 0). Lv2d was committed as `2ad3e67`. Lv3e-2 (`5fc0f91`) resolved India C1 for missing DEX, and Lv1c was integrated as `8460483`.

### Lv3a bounded DEX structure

Codex worked in one thread on the committed Lv2d tree. The requested Sonnet model was unavailable. The parser resolves descriptor and method-name indices during the existing bounded string pass and records exact framework owner/name matches with their prototypes. Counts for individual findings and structure coverage stay internal. Only counts from completed DEX members are retained.

The Yonoarcade owner file had 2,175 defined classes (0 inside and 2,175 outside), 13,742 method references, and 4 matching rows (2 loading, 1 clipboard, 1 WebView). Its Report findings had 5 string hits and 2 method references for loading, and 3 and 0 for destination. The scan took 1.90 seconds. The second owner file had 770 classes (331 inside and 439 outside), 21,982 method references, and 2 matching rows (1 shell, 1 WebView). Its loading finding had 2 string hits and 0 method references, and shell had 3 and 1. The scan took 0.30 seconds. Both scans had complete structure coverage.

An existing Lv1b assertion required empty counts on every record. It now checks the precise new counts of the two affected fixture findings and retains the empty-count assertion on the rest. The scratch no-DEX experiment failed 202 cases on each head, detailed in BUGS.md. Its first diagnostic run also lacked a frontend fixture. After supplying that fixture, both heads reported the same 202 failures.

Verification on the real tree used the offline Section 12 environment and CPU text inference. The focused command `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apk_lv3a.py` exited 0 with 38 cases. The Section 12 command with `tests/test_apk_lv3a.py` appended exited 0 on MuRIL (1,862 tests, 116.89 s) and baseline (1,862 tests, 86.32 s). A recorder at the analysis entry point hashed the serialized Report and compared each test case and call position with committed Lv2d. All 1,797 synthetic Reports and both owner Reports matched on each head. A complete passing run identified 262 distinct otherwise-clean no-DEX fixtures and 471 distinct fixtures whose verdict would change under an unconditional readable no-DEX override. Fingerprints normalised ZIP timestamps only.

The broader experiment forced every readable no-DEX verdict to Can't judge after the existing findings were collected. It affected 471 fixture archives and produced 546 failing cases per head (exit 1). This includes files with manifest or questionnaire warnings. The earlier 202-case figure describes the BUGS entry's narrower clean-verdict fallback. Both measurements count parametrized test cases.

Golden W1 used fresh before captures from committed Lv2d and after captures from the real tree. `golden_w1.run` and `golden_w1.compare` exited 0, with 5,733 inputs per head, zero router or Report differences and zero observed network attempts. The aggregate comparison was written under the temporary directory. The runtime AST and grep scope checks and `git diff --check` passed. No staging, commit, merge or push.

### Lv3c DEX source attribution
- Finished (UTC): 2026-11-22 14:25
- Agent / model / effort: Codex, GPT-6.2 Sol High requested, one thread
- Prompt designed by: Claude, with the owner's decisions in design section 9
- Files changed: BUGS.md, docs/apk_checks.md, docs/handoff/apk_scan_worklog.md, docs/plans/apk_levels.md, pyproject.toml, src/shield/apps/apk.py, src/shield/apps/apk_format.py, src/shield/apps/dex_strings.py, src/shield/apps/dex_structure.py, src/shield/apps/evidence.py, src/shield/apps/threat_labels.py, tests/dex_helpers.py, tests/test_apk_lv1b.py, tests/test_apk_lv3a.py
- Files created: src/shield/apps/dex_opcodes.py, src/shield/apps/sdk_namespaces.json, tests/test_apk_lv3c.py. The explicit owner staging list also includes the pre-existing untracked docs/plans/apk_lv3c_design.md.
- Commands run and exit codes: `.venv/bin/python -m pytest -q -p no:cacheprovider` exited 0 for the final Lv3c and Lv3a runs. The same pytest options with Section 12 and both Level 3 test files exited 0 on each head. The owner's static scans, seven new SDK fixture replays, corrected owner Report comparison, Golden W1 before/after and comparison, AST check and `git diff --check` exited 0. The prohibited-additions grep exited 1 with zero matches.
- Test counts: Lv3c 53, Lv3a 38. Section 12 plus both files 1,915 per head, up from 1,862. All 1,839 pre-existing synthetic APK Reports matched on each head. India remains 18 pass, two known limits and one gap. Golden W1 compared 5,733 inputs per head with zero differences and zero attempts. Frontend checks were outside this backend slice.
- Behaviour added: Class data locates the code bodies and a bounded instruction walk counts selected invokes and string references. A complete walk assigns scope using the 34 cited SDK prefixes. Partial coverage keeps observed counts and the original tiers. Noted is the lowest tier, and the separate 15-second clock preserves the content scan's deadline.
- Signals added/changed: Yonoarcade `dex_loading` moved from Suspicious to Noted (four SDK sites, Cocos2d-x and Google Play services). `dex_destination` stays Noted and names Google Play services (three SDK sites). Its level remains Suspicious. The other owner Report is byte-identical. Seven new SDK-only fixtures changed as specified, including three answer tiers that move from Likely scam to Suspicious after the DEX downgrade.
- Deviations from the brief: Added packaging metadata for the runtime SDK catalogue. Paytm, PhonePe and Juspay were left out because the checked official material did not establish their Android code prefixes. The owner created the branch after the initial sandbox refusal. The first focused Lv3c run exited 1 on two incorrectly constructed WebView permissions. The initial owner comparison exited 1 because its verifier omitted the tier-derived evidence tag from the reversal. The fixture input and verifier were corrected before their successful runs.
- Limits found: Namespace attribution cannot establish who wrote a class. Unreferenced loader findings retain their old tier. Existing Report copy still says executable instructions are outside the check.
- Needs Prajval: Review and commit the explicit file list, including the design. Follow the plan's merge order.
- Open questions for Claude/Prajval: Update the existing public Report limitations note when that copy change is approved.
- Next slice: Lv3b on its own branch per the plan.

### Lv3d Certificate metadata and native libraries

- Finished (UTC) — 2026-11-22 19:57.
- Agent / model / effort — Codex, GPT-6.2 Sol High requested, one thread.
- Prompt designed by — owner brief with Claude session attribution.
- Files changed — `src/shield/apps/apk.py`, `src/shield/apps/apk_format.py`, `src/shield/apps/evidence.py`, `tests/test_apk.py`, `tests/test_apk_lv1b.py`, `tests/test_apk_lv3c.py`, `docs/apk_checks.md`, `docs/plans/apk_levels.md`, `docs/handoff/apk_scan_worklog.md`.
- Files created — `tests/test_apk_lv3d.py`. The comparison index and captures are temporary files outside the repository.
- Commands run and exit codes — `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apk_lv3d.py tests/test_apk_lv3c.py tests/test_apk_lv3a.py` exited 0 on each text head with 138 passed. The capture reruns of `tests/test_apk.py tests/test_apk_l1a.py tests/test_apk_lv1b.py tests/test_apk_india_suite.py` each exited 0 with 586 passed. The Report comparison and `git diff --check` exited 0.
- Test counts — 47 new cases. Before and after, 1,045 pre-existing synthetic Reports, six modern-signing controls and two owner Reports were paired. Section 12 full gates and golden are pending owner runs. Frontend checks are outside this backend slice.
- Behaviour added — Read certificate metadata from v2, v3 and v3.1 Signing Block entries. The certificate fact lists unique SHA-256 fingerprints with scheme labels. The existing catalogue comparison and exact debug subject check use readable metadata. An unreadable Signing Block gets partial coverage. The native library listing retains directory entries and computes file, ABI, basename and byte counts. Only the file and ABI summary is public.
- Report differences — 666 pre-existing synthetic Reports gained the neutral **Native libraries** fact and the new certificate explanation. Another 84 also gained a `(v1)` fingerprint suffix. The new native fact showed **None** in 730 of those Reports and a count with ABIs in 20. The other 295 pre-existing synthetic Reports matched. Three new scheme-only controls gained certificate metadata (v2, v3 and v3.1) and two mixed controls gained v1/v2 attribution. A fourth scheme-only control also gained the existing `apps.debug_certificate` finding and moved from No warning signs found to Suspicious.
- Owner Reports — Both stayed Suspicious with the same three reasons. Yonoarcade had one unique certificate from v1 and v2, two native files across arm64-v8a and armeabi-v7a and no debug finding. The second file had one unique certificate from v1, v2 and v3, zero native files and no debug finding. Both retained their original fingerprint and gained scheme attribution, the new explanation and the native library fact.
- Existing expectations updated — the v1 fingerprint test now checks the exact suffix. The Level 3 coverage test now checks exact native counts and complete status while verification remains unassessed. The Lv3c clean Report snapshot now pins the complete Report with the revised certificate explanation and the new fact.
- Deviations and check corrections — the listing uses a separate 1,024-entry cap and groups unrecognized ABI directories by count. The initial focused run failed on the stale Report snapshot and a new guard that also blocked a supported manifest read. Both were corrected. The initial temporary baseline capture lacked three source files needed by the AST test. The comparison then normalized two timestamp-bearing synthetic pytest IDs and accounted for the replaced no-warning finding in the debug control before passing.
- Limits found — Certificate metadata may contain copied certificates. The native listing reports names and sizes declared in the central directory. Its partial coverage is internal. The existing archive-wide entry and size limits still apply.
- Needs Prajval — run Section 12 on both heads with all three Level 3 test modules appended, run golden, and review and commit the explicit file list above.
- Open questions for Claude/Prajval — none for Lv3d.
- Next slice — Lv3e remains pending. Lv3b is postponed to a later Claude session.

### Lv3e-1 App bundles and disguised app files

- Finished (UTC) — 2026-11-22 20:25.
- Agent / model / effort — Codex, GPT-6.2 Sol High requested, one thread.
- Prompt designed by — Claude, with the owner's decisions recorded in design section 9.
- Files changed — `docs/apk_checks.md`, `docs/handoff/apk_scan_worklog.md`, `docs/plans/apk_levels.md`, `frontend/e2e/apps.mjs`, `frontend/e2e/tabs.mjs`, `frontend/src/api.ts`, `frontend/src/components/AppBox.tsx`, `frontend/src/lib/apk.test.tsx`, `frontend/src/lib/appExpansion.test.tsx`, `frontend/src/lib/apps.test.tsx`, `frontend/src/lib/tabs.test.tsx`, `src/shield/api/main.py`, `src/shield/apps/apk.py`, `src/shield/apps/apk_format.py`, `src/shield/apps/evidence.py`, `src/shield/apps/threat_labels.py`, `tests/test_apk.py`, `tests/test_apk_l1a.py`, `tests/test_apk_l1b.py`, `tests/test_apk_lv1b.py`, `tests/test_apk_optional.py`.
- Files created — `src/shield/apps/apk_bundle.py` and `tests/test_apk_lv3e1.py`. The pre-existing untracked design, `docs/plans/apk_lv3e1_design.md`, belongs in the owner staging list.
- Commands run and exit codes — The requested focused backend command exited 0 with 316 passed. A separate run of `tests/test_apk_l1b.py tests/test_apk_optional.py tests/test_apk_lv3d.py` exited 0 with 518 passed. `npm test` exited 0 with 871 passed and `npm run build` exited 0 with a chunk-size warning. The four capture modules passed 586 tests each before and after. The comparison and `git diff --check` exited 0. Both edited browser scripts passed `node --check`.
- Test counts — 160 new backend cases. The capture compared 1,019 analysis Reports, 20 HTTP Reports and two owner Reports. One measured HTTP latency was excluded. Section 12, golden and browser e2e are pending owner runs.
- Behaviour added — Choose the main APK by conventional name, bundle manifest or single-entry fallback. The existing member reader inflates only the selected base and any needed bundle manifest. The fact lists parts by count, and the base gets its own APK budgets. The browser sends the two declarations with a fixed multipart filename and MIME type. The existing reputation opt-in covers the uploaded bundle hash.
- Signals added or changed — `apps.disguised_name` is Suspicious and maps to `phishing_impersonation`. `apps.unexpected_name` is Noted and supporting. With no identifiable base, a disguise warning can make the result Suspicious and the neutral reason explains that the base was not checked.
- Report changes — The old APK read error became the non-app reason in 12 calls from `test_apk.py`, 16 from `test_apk_l1a.py`, and 9 from `test_apk_lv1b.py`. Only `reasons[0]` and the first evidence title changed. All India suite and HTTP results matched, apart from the measured latency. Both owner Reports matched in full with the APK declaration, including their Suspicious levels and all three reasons.
- Existing expectations updated — The non-app fixtures use the new reason and malformed ZIPs keep the old reason. The threat mapping grows from 65 entries to 67. The picker assertions now expect no extension filter. Multipart assertions now include the two declarations, including file-only and hash-opt-in uploads. The browser invalid-file fixture uses an empty upload and its assertions still require the check button to stay disabled.
- Deviations from the brief — Updated the existing browser scripts and additional backend and frontend test assertions because they pinned the former extension filter, multipart body or unreadable wording. A browser-selected MIME type is normalized to protect against leaking an extra name-derived value. The first focused run found a shadowed record variable and a test spy that intercepted valid base reads. Both were corrected. Initial frontend and comparison runs exposed stale assertions that were updated to the new contract.
- Limits found — Bundles with more than 64 eligible APK entries are refused. The base is capped at 100 MiB. The outer archive retains its 250 MiB cap. Bundle JSON is capped at 64 KiB and depth 8. A base is analysed at one level.
- Needs Prajval — Run Section 12 on both heads, golden, and `apps.mjs`, `axe.mjs` and `contrast.mjs` with the API running. Stage the explicit list with the design and use the supplied commit message.
- Open questions for Claude/Prajval — None for Lv3e-1.
- Next slice — Lv3e-2 on its own branch.

### Lv3e-2 Missing app code

- Finished (UTC) — 2026-11-22 21:26 after the approved fixture changes and regression reruns.
- Agent / model / effort — Codex, GPT-6.2 Sol High requested in the prompt. One thread.
- Prompt designed by — the supplied implementation brief.
- Files changed — `BUGS.md`, `docs/apk_checks.md`, `docs/handoff/apk_scan_worklog.md`, `docs/plans/apk_levels.md`, `reports/apk_india_suite_v1.md`, `scripts/make_demo_apk.py`, `src/shield/apps/apk.py`, `src/shield/apps/evidence.py`, `tests/dex_helpers.py`, `tests/fixtures_apk_india.py`, `tests/test_apk.py`, `tests/test_apk_l1b.py`, `tests/test_apk_lv1b.py`, `tests/test_apk_lv3a.py`, `tests/test_apk_lv3c.py`, `tests/test_apk_lv3d.py`, `tests/test_dex_strings.py`, `tests/test_gambling_content.py`.
- Files created — `tests/test_apk_lv3e2.py`. Capture tooling and outputs stayed in a local scratch directory.
- Commands run and exit codes — Requested focused pytest run exited 0 with 203 passed. The seven-module synthetic baseline capture exited 0 with 841 passed. The initial seven-module after capture and the related APK and DEX regression run exited 1 on the two fixture conflicts. After the owner-approved changes, the same commands exited 0 with 841 and 971 passed, respectively. The separate five-module capture exited 0 with 750 passed. Synthetic Report comparison, owner Report byte comparisons, demo comparison and `git diff --check` exited 0.
- Test counts — 1,214 paired synthetic Reports in the five requested modules. 497 identical, 714 gaining only the DEX fact and an increment to the binary-member count, one Lv1b no-code coverage Report that changes to Can't judge and two calls for India C1 that change to Can't judge. The supplementary Lv3a capture has one no-code verdict change. Both owner Reports are byte-identical. India has 19 passes, one known limit and one gap. Section 12, golden and frontend checks remain owner-run.
- Behaviour added — A readable otherwise-clean APK or bundle base without DEX gives Can't judge. Existing warning levels retain the no-code reason as Noted information. Both DEX coverage rows are `not_assessed` for absent DEX. The protected-code rule takes precedence for an otherwise-clean protected file. Report schema remains `"6"`.
- Signals added/changed — The neutral no-code reason reuses `apps.code_visibility` at the info tier. The minimal default DEX has empty string and class tables and brings no additional warning findings.
- Owner-approved follow-up — The Lv3c full-Report hash was re-pinned from `d4c324442f580b442c263d43b2ae308e6aebd4d417973854358819eb202a710a` to `a378d072cf4123decedc91014a1cad4901afc1d903a741abb69ca6965a8aedea` after confirming the only differences were the added DEX fact and the binary count increasing from 1 to 2. The test still hashes the entire Report. The Lv3d fixture uses `dex=None` and retains both manifest-only guards. That test has no level assertion.
- Limits found — `synthetic-benign.apk` gains the default DEX to keep its clean verdict. The other four demo archives keep their member names and contents. All five keep their intended verdicts.
- Needs Prajval — Run the Section 12 commands and golden, then commit the explicit file list.
- Open questions for Claude/Prajval — None for the verified fixture changes.
- Next slice — pending completion of Lv3e-2 verification.

**2026-11-24 follow-up.** Lv3e-2 was committed as `5fc0f91` on 23 November. The approved fixture changes passed both regression reruns recorded above. Those are the slice build results. Later cumulative Section 12 and golden checks are recorded in the Lv3b and Lv4b entries below.

### Lv1c category summary, coverage facts and layout D

- Finished (UTC) — 2026-11-23.
- Agent / model / effort — Claude Code, Opus 5.5, high. One thread, no subagents.
- Prompt designed by — the supplied Phase B brief and the owner decisions of 2026-11-23.
- Files changed — `BUGS.md`, `docs/apk_checks.md`, `docs/handoff/apk_scan_worklog.md`, `docs/plans/apk_levels.md`, `frontend/e2e/apps.mjs`, `frontend/scripts/dump_apk_fixture.py`, `frontend/src/components/DetailsPanel.tsx`, `frontend/src/components/Result.tsx`, `frontend/src/components/VerdictPanel.tsx`, `frontend/src/lib/__fixtures__/apk.json`, `frontend/src/lib/apk.test.tsx`, `src/shield/apps/apk.py`, `tests/test_apk_lv3a.py`, `tests/test_apk_lv3c.py`.
- Files created — `src/shield/apps/apk_summary.py`, `tests/test_apk_lv1c.py`, `frontend/src/components/AppFileLayout.tsx`, `frontend/src/lib/apkCopy.ts`, `frontend/src/lib/apkLayout.test.tsx`, `frontend/src/styles/apk-result.css`. Capture tooling stayed in the session scratchpad.
- Test counts — Section 12 2,225 per head (was 2,132 before Lv1c tests; +93 in `test_apk_lv1c.py`); vitest 945 (was 877; +68); apps.mjs 2,091 assertions.
- Behaviour added — category facts, `category_none` fallback, eight `coverage_<part>` facts on readable files, permission order, the 808-character note, V-NOCODE headline, layout D for the App file result.
- Needs Prajval — answer the two copy questions (`PERM-MORE` text, singular `COV-NAT-C`), rerun the browser suites, commit the explicit file list.

**2026-11-24 follow-up.** Lv1c was committed as `8460483` and is integrated on `apk-levels`. The copy questions remain open. See STATE for the later browser checks on the integrated branch.

### Lv4a isolated App file workers

- Finished (UTC) — 2026-11-23.
- Agent / model / effort — Codex, configured session model, one thread.
- Prompt designed by — Claude, using `docs/plans/apk_lv4a_design.md`.
- Files changed — `src/shield/api/main.py`, `docs/plans/apk_levels.md`, `docs/apk_checks.md`, `BUGS.md`, `docs/handoff/apk_scan_worklog.md`.
- Files created — `src/shield/apps/worker.py`, `src/shield/apps/pool.py`, `tests/conftest.py`, `tests/test_apk_lv4a.py`, `tests/worker_faults.py`.
- Commands run and exit codes — `.venv/bin/python -m pytest -q tests/test_apk_lv4a.py tests/test_api.py` exited 0 with 13 passed. The Lv1c, Lv3a and Lv3c command exited 0 with 184 passed. The 20 existing Section 12 modules exited 0 with 2,225 passed on MuRIL before and after. A baseline run combining the two focused commands exited 0 with 197 passed and zero active worker children. `git diff --check`, the protected-path diff and the APK pool/API AST scope check exited 0. `git add` exited 128 with `Operation not permitted` creating `.git/index.lock`.
- Test counts — 12 new test cases. The default and baseline runs had no skips. The four synthetic parity cases cover an ordinary app, enabled questionnaire options, a bundle and a disguised name. The owner HTTP measurements added two byte-identical Report pairs. The full Section 12 gate and browser suites remain owner-run.
- Behaviour added — Two workers start on the first multipart App file check. Jobs wait in FIFO order. The API supervises the deadline and the workers enforce peak resident memory. A failed worker is replaced and a failed file gets a single attempt. Development mode exposes integer counters. Existing tests default to in-process analysis.
- Signals added/changed — Four fixed schema-6 Can't judge outcomes for timeout, memory exit, worker or pipe failure, and queue full.
- Implementation choices — Framed pipe messages carry JSON options, raw upload bytes and a JSON Report with a 16 MiB receive cap. Dedicated parent transfer threads let the event loop supervise both sending and receiving. Startup and reply-time RSS checks supplement the watchdog, Linux preserves any stricter inherited limit, and an uncaught `MemoryError` uses the reserved memory exit. The lazy worker import and spawn suppress bytecode cache writes during the request. A missing lifespan with the pool configured returns the fixed crash Report.
- Deviations from the brief — The detailed design takes precedence over the older Level 4 table's 20-second default and parent RSS watchdog. The initial timing run exposed a completion-wait bug, and the broader check caught an eager worker import. Both were corrected. The focused run used `TLDEXTRACT_CACHE=''` after the sandbox denied a write to the user cache. The commit is blocked by the Git filesystem permission above.
- Limits found — Real worker and memory-watchdog verification ran on macOS. Linux `RLIMIT_AS` runtime verification remains open. Timing used local `TestClient`, with disk reads and API lifespan startup outside the timed request.
- Owner measurements — Input 1 median in-process 1.259 s and warm pool 1.198 s across three requests each. The first pooled request took 1.494 s, 0.296 s above the warm median. Input 2 took 0.309 s in-process and 0.316 s warm. The watchdog's post-analysis peak sample was 96.78 MiB for input 1 and 130.53 MiB for input 2, each in a fresh worker. Zero worker children remained after measurement.
- Needs Prajval — Commit the ten files with `Lv4a: isolated worker pool for the App file check`, run all of Section 12 on both text heads, then run `apps.mjs`, `axe.mjs` and `contrast.mjs` with `./run.sh`.
- Open questions for Claude/Prajval — Lv1c copy questions remain in the previous entry.
- Next slice — Lv4b.

**2026-11-24 follow-up.** The Git lock error above occurred during the 23 November build. Lv4a was later committed as `16ab13c` and is integrated on `apk-levels`. The focused runs above are from the build session. STATE records the later integrated gates through Lv4b.

### Lv3b static APK signature verification

- Finished (UTC) — 2026-11-24 03:40.
- Agent / model / effort — Claude Code, Opus 5.5, xhigh; one session, no subagents.
- Prompt designed by — Claude, using `docs/plans/apk_lv3b_design.md` (`e2c6fa5`); every OWNER DECISION OD1-OD13 recommendation followed.
- Files changed — `src/shield/apps/apk.py`, `apk_format.py`, `apk_summary.py`, `dex_strings.py`, `evidence.py`, `threat_labels.py`; `requirements.txt`, `pyproject.toml`; `frontend/src/lib/__fixtures__/apk.json` (regenerated, script unchanged); deliberate test updates in `tests/test_apk_lv1b.py`, `test_apk_lv1c.py`, `test_apk_lv3c.py`, `test_apk_lv3d.py`; `docs/apk_checks.md`, `docs/plans/apk_levels.md`, `docs/plans/apk_lv1b_design.md`, `docs/plans/apk_lv1c_copy.md`, `BUGS.md`, this worklog.
- Files created — `src/shield/apps/apk_signature.py`, `tests/apk_signing.py` (test-only signer, throwaway keys generated in memory, independent of the verifier), `tests/test_apk_lv3b.py` (B1-B27 in 29 functions, 113 cases).
- Dependency — `pip install --only-binary=:all: 'cryptography==50.0.2'` (newest stable on 2026-11-24, `cp311-abi3-macosx_11_0_arm64` wheel): "Successfully installed cffi-2.1.1 cryptography-50.0.2 pycparser-3.12". Exactly those three lines were added to `requirements.txt`; `pyproject.toml` lists `cryptography` only.
- Commands run and exit codes — Section 12 (21 modules) on `apk-levels` code before any change: exit 0, 2,237 passed, zero skips, on each head. After: the same list plus `tests/test_apk_lv3b.py`, exit 0, 2,350 passed, zero skips, on each head. `tests/test_apk_lv3b.py` alone: 113 passed. `frontend: npm test` 945 passed (25 files); `npm run build` exit 0 (existing chunk-size warning). `git diff --check` exit 0. Before the deliberate edits, the changed code failed exactly the 9 expected cases (the five design sites, four parameters of one Lv3d assertion, and the `apk.json` lock).
- Test environment — the worktree has no git-ignored model or data files, so the API tests could not load a text head. Symlinks to `~/scam-project` were added under the ignored `models/` and `data/` paths (`text_baseline.joblib`, `url_head.joblib`, the MuRIL bundle, the permission model, `data/final` gambling and link lists, `data/reference`); `data/real/` was never touched. With them the base gate had zero skips. `frontend/node_modules` was linked to the main checkout for vitest and removed afterwards, with the `dist/` build output.
- Golden — G1: every App file Report the Section 12 modules produce, captured before and after with a scratch pytest plugin. 2,267 Reports per head compared (2 more are the same `test_unreadable` cases under timestamped ids, equal apart from the note): D1 note 2,267; D2 Signature check value 1,726, of which 42 also changed status `skipped` -> `ok`, all in `tests/test_apk_lv3d.py` block fixtures (38 malformed, 4 budget); D3 certificate value 1,726; 0 other differences, on both heads. G3: the 69 tricky inputs through `/api/check`, 0 differences once the relative list age ("updated 37 h ago" vs "38 h ago") is masked, 0 network attempts, per head. `apk.json`: note on 11 fixtures, certificate and Signature check values on the 10 readable ones, nothing else.
- Pins — `tests/test_apk_lv3c.py`: full Report `529fc992d6ad420b8289d1d3c6fff28e93b6400c8c9d6b0b47c8761f6a667f94` -> `14a00d7d7a51251b8ad21929e407edab308dd4edd40132467ee881705da78388` (old kept in a comment); `a378d072cf4123decedc91014a1cad4901afc1d903a741abb69ca6965a8aedea` unchanged. `test_apk_lv1c.py`: note length 808 -> 916, with `LV1C_NOTE` kept and the replacement asserted; three certificate literals lost "The signature was not verified." (old texts in a comment). `test_apk_lv3d.py:83`: `not_assessed` -> `('partial', 'malformed')`. `test_apk_lv1b.py`: `signature_invalid` supporting, 67 -> 68 ids, 20 -> 21 supporting, 47 categorised.
- Owner files (structural facts only) — both verify: file 1 with v2 and v3, file 2 with v2; forcing v1 alone and each block scheme alone also verifies on both. Level, reasons and evidence unchanged; only the note, the signer `why`, the certificate line and the Signature check line changed. apksigner 0.9 (build-tools 36.0.0, OpenJDK 21) agrees: file 1 verifies with v1, v2 and v3, file 2 with v1 and v2.
- apksigner cross-check — 54 cases, 52 agree. Disagreements: the two RSA-PSS fixtures (`0x0101`, `0x0102`), where apksigner throws `NoSuchAlgorithmException: SHA256withRSA/PSS` on desktop OpenJDK before deciding; the OpenSSL 4.1 CLI verifies both with salt = hash length and MGF1 with the same hash. apksigner's API-level rules needed min SDK 19 for v1 signed attributes, 21 for v1 ECDSA SHA-256 and 21 for its own DSA v1 signing. With a block present, apksigner also reports v1, which Lv3b does not check (OD3). A raw byte flip in a v1-only file breaks the entry CRC and is not supported (U10); with the CRC kept consistent it does not verify, as apksigner says.
- Timing (signature step, M2, AC power) — 100 MiB stored v2 file with a SHA-256 and a SHA-512 signer: 0.125 s max; v1 only with 10,000 entries and 249.7 MiB declared (about 248 MiB inflated): 0.654 s max; owner files 0.037 s and 0.012 s. Worst case is under OD11's 2.5 s, so the deadline stays 5 s.
- Memory — peak worker RSS (Lv4a watchdog sample, fresh worker): owner file 1 167.9 MiB (132.5 MiB with `verify` stubbed), owner file 2 121.1 MiB (98.8 MiB). The design estimated 10-20 MiB for the import; the import is about 4 MiB, and most of the rest is the content digest reading every page of the upload once (a stub that only hashes the upload reaches 162.1 / 115.5 MiB).
- Mutations (in memory, disk untouched) — `verify` always verified: B5-B9 fail. Any exception counted as a failure: B10, B11 and B23 fail. Digest compared before the covering signature: B6 fails on the failure kind.
- Behaviour added — A provable signature, digest or key failure gives `apps.signature_invalid` (Likely scam, always the first reason, supporting information, record source `signature`). Verified, not supported and no signature only change the Signature check line. A verified signature never lowers a level or reads as a good sign. The note is NOTE-3B (916 characters).
- Implementation choices the design left open — `base64` (JAR digest values), `re` and `sys` (the OD10 stderr line) are imported besides the design's list. `signers_checked` counts signature verifications performed. A record key or certificate key must pass the full key checks before F3 can apply; an unsupported certificate key is `unsupported`. RSA-PSS whose salt cannot fit the modulus is `unsupported`. Duplicate algorithm ids in one signer are `malformed`. A wrong-length `messageDigest` or JAR digest value is `malformed`, like B7. v1 files whose names are not under the exact `META-INF/` prefix are `unsupported`; two `MANIFEST.MF` names differing only in case are `malformed`; block files of other base names are ignored. JAR lines are decoded as strict UTF-8 per logical line, because a continuation can split a character; a manifest that starts with a blank line is malformed. Entry names without the UTF-8 flag are matched as their raw UTF-8 bytes (Android's rule); an undecodable name is `unsupported`. Within the v1 signer, an unsupported `.SF` section or entry does not block a provable mismatch elsewhere; malformed does. Failure kinds are recorded in the order found.
- Deviations from the brief — B23: random flips rarely land in the padding pair, so one flip of every padding id/value byte and every v2 id byte was added to the 300 seeded flips; a flip in the v2 pair id makes v1 decide and verify (4.1 and OD6), which the design's B23 sentence did not cover; and a provable property (a flip in either high byte of any v2 length prefix is malformed) was added so that B23 catches the second mutation. B25: a does-not-verify file is Likely scam, where Lv1c adds `category_none`, so the fact keys equal the unsigned ones except that Lv1c category fact. Plan rule 9 says agents do not commit; the build prompt asked for a commit, so it was made on `apk-lv3b` with explicit file names, not merged or pushed.
- Limits found — see BUGS.md "APK Lv3b". Not verified (design section 14): v3 lineage, v3.1 stripping protection, the source stamp, v4 and verity, more than one v1 signer, certificate chains, dates and revocation.
- Needs Prajval — review the commit; run Section 12 on both heads from `~/scam-project`; `npm test && npm run build`; then `node e2e/apps.mjs && node e2e/axe.mjs && node e2e/contrast.mjs` with `./run.sh` (pool on).
- Open questions for Claude/Prajval — whether `analyse_apk` should re-raise `MemoryError` (BUGS.md), and whether a v1 rollback should become more than a fact after Lv7 (OD6).
- Next slice — Lv3e or Lv5a per plan section 15.

**2026-11-24 follow-up.** Lv3b was committed as `ae27c9c` and is integrated on `apk-levels`. The 2,350 passes per head above are the slice build gate. STATE records later owner verification through Lv4b. Lv4b also resolves the `analyse_apk` MemoryError item.

### Lv4b client-disconnect cancellation (build history)

**2026-11-24 follow-up.** The original build used the `apk-lv4b` worktree at `~/scam-light`. Lv4b was committed as `dfc052d` and merged into `apk-levels` in `4bc5daf`. The owner reported 3,405 pytest passes per text head, 955 npm tests across 26 files, 282 axe audits with zero violations, 264 contrast audits with all 7,240 text elements passing, and a real-browser check that closing a tab cancelled a running scan. The development-page manual checklist and `apps.mjs` results are unrecorded for that post-merge run.

Progress notes, newest last, so another session can continue if this one is cut short. Spec: `docs/plans/apk_lv4b_design.md` (`4806b8e`). Run tests with `PYTHONPATH=~/scam-light/src` (the shared `.venv`'s editable install points at `~/scam-project/src`; `tests/test_api.py` also puts the worktree's `src` first).

- 2026-11-24, fix 1 done (Claude Code, Opus). `src/shield/api/main.py`: the `except MemoryError` clause returned the memory Report for every MemoryError, including the API process's own (from `pool.submit` or the awaited result). It now returns `failure_report(MEMORY)` only when `in_process`, else `failure_report(CRASH)`. New test K21b `test_parent_failure_gives_crash_report[submit|result x MemoryError|RuntimeError]` in `tests/test_apk_lv4b.py` (a stand-in pool set on `app.state`; no worker). Mutation on a scratch copy: the old line fails exactly K21b's two MemoryError cases; K20 and K21 pass on both versions.
- 2026-11-24, dev page done (OD1 A). New `frontend/dev.html`, `frontend/src/dev/main.tsx`, `poolStatus.ts` (pure logic: `ROWS`, `COPY`, `poolRows`, `readPoolStatus`), `PoolStatus.tsx` (view + loader, no StrictMode so load sends one request), `poolStatus.test.tsx` (K23, 10 vitest cases). `PoolStatus.tsx` and `poolStatus.ts` differ only in case before the extension, so the imports name the extension (`./PoolStatus.tsx`, `./poolStatus.ts`): on the Mac's case-insensitive disk `./PoolStatus` resolves `poolStatus.ts` first. `tsc --noEmit` exit 0; K22 passes (it reads `ROWS` from `poolStatus.ts`). Vite dev on a spare loopback port served `/dev.html`; a headless Chrome render with the endpoint answered by the page route (no API asked) showed the ten rows in both themes, one request on load and one per Refresh, and DEV-OFF on a 404. No file under `frontend/src/components`, `src/lib` or `styles.css` changed.
- 2026-11-24, tests and comparison done. Section 12 + `tests/test_apk_lv4b.py`: 2,381 passed on each head (2,350 + 31), zero skips, no worker child left. K18 bound 127.0.0.1 normally. Report comparison (scratch scripts outside the repo): the gate modules' App file inputs captured once to disk (3,810 distinct inputs, 1,731 distinct byte strings; plugin buffers in memory so the no-write tests still pass), scored with a `git archive` of `4806b8e` (src identical to `apk-levels`; `63e6160` adds reports only) and with the finished tree, `check_apk` and `analyse_apk().report`: 7,620 Reports per head, 0 differences, 0 network attempts. All 3,810 through the real pool vs in-process: 0 differences; memory case identical bytes. Messages and links (69 tricky inputs, JSON `/api/check`): 0 differences per head once `meta.ms` (elapsed time) is masked, 0 network attempts.
- Finished (UTC) — 2026-11-24 08:11.
- Agent / model / effort — Claude Code, Opus 5.5 (the pasted prompt named Sonnet high; the design says the build runs with Opus), one session, no subagents. An earlier session built most of the slice; this one finished it.
- Prompt designed by — Claude, using `docs/plans/apk_lv4b_design.md` (`4806b8e`); every OWNER DECISION OD1-OD5 recommendation followed (OD1 A, OD2, OD3 499, OD4 two counters, OD5 logged only).
- Files changed — `src/shield/api/main.py`, `src/shield/apps/pool.py`, `src/shield/apps/apk.py`, `src/shield/apps/hash_reputation.py`, `tests/worker_faults.py`, `tests/test_apk_lv4a.py` (only the two OD4 dicts), `docs/apk_checks.md`, `docs/plans/apk_levels.md`, `BUGS.md`, this worklog.
- Files created — `tests/test_apk_lv4b.py` (K1-K22 and K21b, 31 cases), `frontend/dev.html`, `frontend/src/dev/main.tsx`, `poolStatus.ts`, `PoolStatus.tsx`, `poolStatus.test.tsx` (K23, 10 cases).
- Test counts — Section 12 (23 modules): 2,381 passed per head, 0 skipped. Focused (`test_apk_lv4b`, `test_apk_lv4a`, `test_api`): 44 passed per head. Vitest 955 passed (945 + 10). Mutations (design 13.5, scratch copies): all nine caught by the predicted tests, plus fix 1's.
- Timing (M2, uvicorn on 127.0.0.1, 2 workers, owner file `yonoarcade_test1.apk`, 30.2 MiB) — before `4806b8e`: cold 1.989 s, warm median 1.185 s; after: cold 1.986 s, warm median 1.190 s; Report bytes equal. Disconnect to `cancelled_running` (replacement launched): 0.017 s; the next upload then took 1.918 s (it pays the new worker's start-up). K18 (fault job): 0.018-0.020 s, next job 0.171-0.244 s.
- Memory — peak worker RSS (the worker's own `peak_rss_bytes`, fresh worker): yonoarcade 120.8 / 120.8 MiB, feelthe 167.5 / 167.6 MiB before / after, matching Lv3b's 121.1 / 167.9. A first reading of 220.6 MiB was an artifact of the scratch script (its spawned worker re-imported the script's module-level API imports).
- Deviations — `PoolStatus.tsx` and `poolStatus.ts` (the design's names) collide on a case-insensitive disk without the extension, so imports name it. K21b added for fix 1. The dev page test also checks that no colour literal or inline style is in `src/dev` and `dev.html` (vitest Y5 scans only `components` and `lib`).
- Needs Prajval — review the commit; merge into `apk-levels`; Section 12 on both heads; `npm run build`, then `node e2e/apps.mjs && node e2e/axe.mjs && node e2e/contrast.mjs` with `./run.sh`; `SHIELD_DEV_ENDPOINTS=1 ./run.sh` and `http://127.0.0.1:5173/dev.html` (zeros, then started 2 / finished 2 after the two owner files; DEV-OFF without the flag).
- Next slice — Lv4c or Lv5a per plan section 15.

### Lv5a-1 permission-model loader and parity

- Finished — 2026-11-24. Build `dba617f` and review fixes `24be2af` on `apk-lv5a`. Merged into `apk-levels` on 24 Nov.
- Files changed — `requirements.txt`, `pyproject.toml`, `docs/plans/apk_lv5a_design.md`. Files created — `src/shield/apps/permission_model.py`, `tests/test_apk_lv5a.py`.
- Behaviour added — a standalone loader validates metadata and artifact bytes before library loading. The wrapper checks manifest eligibility. Synthetic LR, HGB and LightGBM fits exercise save/load parity in process and in a spawned worker. L3 still supplies the app signal.
- Independent review — **SAFE after three fixes.** B13 now detects removal of the scikit-learn thread limit. The skops helper dependencies are pinned. The loader checks the finite raw log-odds cutoff against the stored A-validation range, `validation_raw_min < threshold_raw <= validation_raw_max`. Lv5a-3 writes both bounds.
- Test counts — 64 tests in `tests/test_apk_lv5a.py`. The owner reported 3,468 passed per text head alongside the known L18 failure. Both full gate runs failed.
- Limits and next slice — real-model parity belongs to Lv5a-3. The metadata trust assumption, exact LightGBM header and remaining loader checks are recorded in the [review carry-forward](../plans/apk_lv5a_design.md#lv5a-1-review-carry-forward). Next slice was Lv5a-2.

### Lv5a-2 data harness, folds and trial lists

- Build and review — 2026-11-24, `apk-lv5a2`, build `798ba22` and review fixes `7f6f23d`. The harness report identifies Claude (Opus, high effort). Merge pending.
- Files changed — `src/apk_splits.py`, `docs/plans/apk_lv5a_design.md`. Files created — `src/apk_models.py`, `scripts/apk_lv5_fit.py`, `tests/test_apk_lv5a2.py`, `reports/apk_lv5a2_harness.md`.
- Behaviour added — the absolute data-root route checks memberships, archives and pre-registration. The harness reproduced 287 of 287 registered comparisons, then wrote the A and B folds and trial lists. Repeat generation matched byte for byte. The K1 guard was the only holdout read. Neither dev-test was opened. No candidate tuning or app signal change.
- Independent review — **SAFE TO MERGE.** The report now distinguishes parsed reference values from the 12 hand-checked literals and includes the pre-guard requirements read. A synthetic CLI test verifies the mismatch path (only a `STOPPED` summary, first difference, exit 1) and all four outputs on success. A second test checks all 287 expected values and rejects a missing row in each registered table. Both targeted mutations were caught.
- Design follow-up — the gate list includes the new test file. D8–D11 move to Lv5a-3. The design records cross-fold packages and family concentration on A, spanning packages on B, the inline data-root rule, the LR penalty mapping and the redundant B date check. [Harness review](../../reports/apk_lv5a2_harness.md#review-of-24-nov)
- Test counts — 43 tests in `tests/test_apk_lv5a2.py` after review. Owner-reported MuRIL gate output was 3,510 passed, 1 skipped, 1 failed (L18). Baseline head result — pending. [L18 analysis](../../reports/l18_link_list_drift.md)
- Needs Prajval — record the baseline-head result, merge the reviewed slice, then commit and hash the [OD6 amendment](../plans/apk_benchmark_prereg_v1_amendment_1.md) before Lv5a-3.

### Lv6a brand coverage and upload warning

- Date and starting point · 29 November 2026 IST. The Lv6a worktree started at `8d83831`, with the signed-off Lv4c base already integrated.
- Owner approvals · Defer the HDFC Bank, YES BANK and IndusInd Bank groups, use a public catalogue for the 500 ordinary-title controls, add the exact PNB One BIZ and IPPB Merchant IDs, and commit the verified saved-report changes.
- Reference scope · 26 of 29 groups ready and 33 exact ready IDs. Both legitimate-title replays now emit zero brand warnings with their published IDs. Replacing either ID with an unrelated one triggers one Likely scam warning.
- Pipeline and checks · One verified brand/package miss raises the result to Likely scam after questionnaire scoring. One record carries every missed ready brand. Schema 6 represents Partial coverage through the existing `ok` status and the Partial sentence. The tests cover pure matching, direct and guarded HTTP uploads, spawned worker parity, and the Lv7 source proof.
- Report comparison · 3,206 paired APK reports per text head. After removing the exact neutral coverage row, the only changed case was P1 on its direct and analysis routes. Ten existing readable frontend fixtures gained just the neutral row. The unreadable fixture stayed identical, and the new P1 fixture carries the new warning.
- Verification · Both text heads matched all 69 pinned message/link reports with zero network attempts. Frontend Vitest passed 969 tests and the build completed. Browser App checks passed 2,203 assertions. Axe completed 288 audits with zero violations.
- D9 validation readout · 5,837 validation rows joined one-to-one. The 3,180 benign rows included 2,728 distinct package IDs, zero exact overlaps and zero titles. All 3,180 package-only replays abstained. The readout covers validation eligibility and abstention.
- Ordinary-title gate · Passed offline against the owner-provided F-Droid index dated 29 November 2026 IST. The checker selected 500 eligible titles and found zero matches across ready and deferred groups. The checker and brand references matched `2bb3795`. The source SHA-256 is `e91928897bf34aeb6ef311c0f8ddb89e62d98487dc785f1468c82e52bfa3d7bc`.
- Release verification · Collect cumulative release receipts on the exact combined commit. The catalogue check used only the local metadata export.

### Lv6b private APK research export

- Session date · 29 November 2026 IST. Build model · Codex GPT-6 session default. Base · `47a5aff` on `apk-lv6b`, following the owner-authorized merge of `3934fc4`. The approved design already had unstaged owner decisions.
- Capture · `apk.py::_finish_apk_assessment` retains ranked IDs and fold relationships internally. `permission_classifier.capture_diagnostics` exposes the cutoff to the research caller through its opt-in. `permission_model.PermissionModel.score` records the cutoff at its existing comparison.
- Private flow · `apk_research.py` builds a closed projection and validates the worker reply. `apk_research_store.py` reads local input by directory descriptor and writes bounded, owner-only JSON records with a lock and atomic publish. `pool.py` carries the bounded decoder and reply cap. The private ASGI factory and terminal command admit one analysis per invocation. `/.apk-research/` is ignored.
- Viewer · `scripts/apk_lv6b_view.html` validates and displays a saved local record, with the exam-window interlock and restrictive content security policy. `frontend/e2e/apk-research.mjs` checked 390 px and 1,440 px layouts, keyboard file selection, forged JSON refusal, exam blackout and contrast. Both layouts had zero axe violations and zero HTTP requests. The public frontend build passed and its assets omit the viewer and route.
- Verification · 89 focused tests per text head, including the spawned synthetic permission model, public worker regressions and private export tests. The default-head retry used local model inputs, CPU and thread caps after a native crash. Compared 35 paired public APK reports per head, byte-identical. The 69 pinned message/link reports matched on both heads with zero network attempts. The terminal smoke exercised one spawned analysis using a synthetic file. Style lint found zero issues. Its separate render tier lacked Puppeteer, so the renderer check used the project’s installed Chrome and Playwright.
- Scope · Preliminary interlock tests set the protected flag to `0` or an empty string in isolated pytest processes to exercise refusal. The current tests use an injected environment mapping. Verification used synthetic fixtures and left the owner-only exam untouched.
- Proof and handoff · The public proof lists already cover the shared APK, model and pool modules. Private imports are outside the public and exam child graphs. Regenerate source receipts on the eventual committed product. Review the viewer vocabulary against the integrated evidence registry if Lv6a lands first. The cumulative gates and Git integration remain owner steps.

### Lv6a and Lv6b integration rehearsal

- 30 November 2026 IST. Base `549668b`; incoming Lv6a `2bb3795`. The runtime APK and pool changes combined cleanly. The worklog history was reconciled in scratch.
- Updated the offline viewer's fixed vocabulary and content security policy hash for `apps.brand_package_mismatch`. Added an integration test that drives the actual spawned worker with a matching SBI package fixture and an unrelated package fixture. The private record agrees with the public verdict and preserves the brand evidence ID while omitting the fixture title and package.
- Focused checks passed 199 tests on each text head. An offline browser check rendered the brand finding with zero HTTP requests. Lv7a's synthetic manifest-builder checks passed 16 tests against the combined draft.
- The offline catalogue gate passed on this combined draft. Finish the cumulative review on the combined tree before the owner merge and collect release receipts for the exact landed commit.

### Lv6a activation of HDFC Bank, YES BANK and IndusInd Bank

- 30 November 2026 IST, based on `8edb934`. The owner reconfirmed the three current Play listings. Refresh those CSV rows and remove the three provisional legacy rows. The CSV goes from 33 rows to 30 verified rows. With the pinned RBI snapshot the comparison goes from 26 ready groups and 33 distinct IDs to 29 ready groups and 36 distinct IDs. [Listings and legacy limit](../plans/apk_lv6a_design.md#d3-verification-on-30-november-2026-ist)
- The generated map removes the three legacy package assignments and the `yes mobile` alias. `yes bank` and `iris by yes bank` retain the bank qualifier. The other aliases and the overlapping HDFC RBI anchor are preserved. The 500-title test tool now requires 29 ready groups and 36 IDs. It found zero matches in the same offline F-Droid input.
- SHA-256 for the owner CSV is `cacaccd4eced0ce8b68d01b9fbb0ccc6490ced927f3837c921264070cd22462a`. SHA-256 for the generated alias map is `45cbfb46f99ff7c2e58a63e09794da3635389cb1e3bace521cc5657a432832dd`. The RBI and F-Droid input digests match their previous pins.
- Both heads matched all 12 saved frontend APK Reports and 21 India Reports. The synthetic replay changed 22 of 27 Reports per head. The three published titles with their exact IDs and the `Yes Mobile` control changed only the brand coverage fact. Each of the three bank titles moved from No warning signs found to Likely scam with an unrelated ID, either of the other two banks' IDs, or its unverified legacy ID. The three look-alike labels also moved from No warning signs found to Likely scam with an unrelated ID. The three unrelated-ID replays with `loan_access=yes` moved from Suspicious to Likely scam and retained the answer warning. All 22 coverage facts changed from “Not checked. The local references for the listed brands in the app name are incomplete.” to “Completed. The comparison covers selected bank, payment and lending app names.” The fixture files were preserved.
- Per head, the focused Lv4c, Lv6a, Lv6b, Lv6ab and India tests plus the frontend APK golden lock passed 318 tests. The four tagged wiring tests and 11 in-process upload proof cases also passed. The broad wiring run hit the protected-file guard in three additional synthetic membership cases and is outside these counts. The offline comparator passed on both heads with 69 message/link Reports, zero differences and zero network attempts per head.
- Refresh the Lv7 checklist scope and the tracked reference pins at the committed candidate, then regenerate the three tagged receipts. The proof lists already include both brand references and the India route includes the changed Lv6a test. On the uncommitted worktree, all three tagged collectors refused the source mismatch on both heads. Upload case K18 requires a local TCP connection and was left unrun under the no-network rule.
