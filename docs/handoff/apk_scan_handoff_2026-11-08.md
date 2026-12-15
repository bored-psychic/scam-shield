# Scam Shield: APK / App checker expansion. Handoff for the designing and executing agents

Date written: 8 Nov 2026 (UTC). Evaluation and demo: **20 Nov 2026**.
Written by Claude (interpreter) for ChatGPT / Astra (prompt designer) and Codex (executor).
Owner: Prajval S Bandi. Repo: `~/scam-project` on his Mac, private GitHub `bored-psychic/scam-shield`, branch `master`.

---

## 0. How to use this file

1. Read sections 1 to 4 fully before designing anything.
2. Run the read-only commands in section 8 to confirm the repo state matches section 3.
3. Work the slices in section 6 in order. One slice per Codex run.
4. After EVERY slice, append an entry to `docs/handoff/apk_scan_worklog.md` (format in section 9). The user will paste or upload that file to Claude after the session resets. Claude reads it to continue. If the worklog is missing or stale, the handoff is broken.
5. Never skip a gate in section 7.

Roles:
- **Prajval** decides and runs commits and pushes. He pastes agent output to Claude for review.
- **Claude** explains results at beginner level, reviews prompts and reports, and does not code unless asked.
- **Astra / ChatGPT** designs Codex prompts from this file.
- **Codex** executes. Its sandbox cannot start local servers, so browser e2e checks (axe, contrast, tabs) must be run by Prajval in his Terminal.

Prompt format for every Codex prompt (project standard):
- First line: `do NOT use the Agent tool or any subagents.`
- Then `Model: ...  Effort: ...  Estimated time: ...`
- Sections in this order: REQUIREMENT, OBJECTIVE, PROBLEM TO SOLVE, REFERENCES, HARD RULES, INSTRUCTIONS, CHECKS, REQUIRED OUTPUT, then a plain-English explanation for Prajval.
- Model plan: Haiku low = reruns and doc syncs; Sonnet medium = clear-spec coding; Sonnet high = untrusted files, splits, leakage, eval, calibration, GPU; Opus xhigh = design, confusing bugs, contracts; Opus max = final review only. Codex often reports "Sonnet unavailable"; record that as a deviation, do not stop.

---

## 1. Mission

Scam Shield is an India-specific scam awareness and detection web app (VTU 1BCP308 Community Project, topic #19). Four tabs: SMS/Email, Link, Payment/UPI, App/APK. Answers use four levels: **Likely scam**, **Suspicious**, **No warning signs found**, **Can't judge**. It never claims "safe".

This handoff covers expanding the **App / APK tab** into a usable static checker that can:
- say whether an app (by name, package or uploaded APK file) looks like a scam;
- cover **loan apps** (RBI rules) and **gambling / betting apps** (new);
- flag **malware-like behaviour that can be seen statically**: stealing data, intercepting SMS/OTP, hiding itself, persisting, sending data out, loading code later;
- optionally add a **hash reputation lookup** and a **trained classifier** (Levels 2 and 3 below).

The user answered **yes** to all of these: Level 1, Level 2, Level 3, gambling scope, the optional hash lookup, and the "Recognised in RBI directory" wording change.

User's standing instruction: he wants things that work. Never propose "mention it as a limitation" instead of solving a problem that can be solved. Limits that cannot be solved (for example running real malware) must be stated plainly once, then work on what can be done.

---

## 2. Hard rules (verbatim from the project; they apply to every agent)

1. Never read, open, list or change `data/real/`; never change `data/real/real_test_v1.csv`. (Avoid `ls data/`; use specific paths such as `data/reference/`.)
2. Family-phone SMS data never leaves the Mac: not Kaggle, not GitHub, not another laptop without consent.
3. Never open or fetch a link from a message; never visit malicious URLs. Strings found inside an APK are data only; never fetch them.
4. Never download, install or run APKs or malware; **static analysis only**. No test may use a real APK or real malware. All fixtures are synthetic and built in test code.
5. Keys only in environment variables; mask PII.
6. `eval_real.py --final` runs once (already spent on 4 Nov); never re-run it; never import `src/eval_real.py`.
7. Ask before spending credits (Firecrawl, paid APIs, any API key use).
8. No merge or push without Prajval's word; never `git clean -x` or `git add -f`. Use explicit file names with `git add`, never `git add .`.
9. Never loosen, skip or delete a test to make it pass. If a test is stale because the contract changed on purpose, update its assertion to the new contract, keep its other checks, and state old vs new in the report.
10. Never suggest "Ask someone first" or the Chakshu copy flow.
11. App copy is formal and professional, no contractions; Hindi/Kannada copy is marked experimental. Never use the words "safe", "genuine" or "approved" as a verdict.

Extra project rules learned this session:
- The app makes no network calls except through `src/shield/core/net.py` (DNS, RDAP, Tranco etc. for the Link tab). The suspect link itself is never opened.
- The shortener list used for link expansion is the hand-written list only.
- Keep Report schema 6 unchanged unless Prajval approves a bump.
- Use `.venv/bin/python`; install nothing without asking.
- Codex sandbox: no local listeners; run focused pytest only (never bare `pytest`; `tests/test_real_intake` invokes `eval_real.py`); set `TLDEXTRACT_CACHE` to a fresh temp dir; `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`.
- A test count only counts if the run exited 0.

---

## 3. Current state (8 Nov 2026)

Git (local, nothing pushed; master is 18 commits ahead of origin):
- `93ddf10` Payment slice 1 and App tab: lookup, questionnaire, APK upload
- `9241b70` Relabel retrain, Kaggle package builder and MuRIL pool evaluation (Run A: FAIL)
- Uncommitted: about seven files from the "RBI list in name lookup" change (Codex run, tests passed, **e2e not run yet**), plus `scripts/update_rbi_list.py` (new, written by Claude).
- Untracked tooling folders to leave alone: `.codex/`, `.hallmark/`, `Claude outputs/`, `codex skill.md`.

Baselines that must not regress (recorded 8 Nov):
- Backend focused: `tests/test_apps.py tests/test_api.py tests/test_apk.py` = 340 passed per head (default and `SHIELD_TEXT_HEAD=baseline`).
- Golden comparison (messages and links): 69 inputs per head, 0 differences, 0 network attempts.
- Frontend: `npm test` 750 passed (15 files); axe 0 violations; contrast all pass (2,398/2,398 at last full run); `node e2e/tabs.mjs` 608/608 before the lookup change.

What exists in the App tab (read `docs/apk_checks.md` and `docs/app_checks_v1.md` for full detail):
- Backend: `src/shield/apps/apk.py` (analysis + RBI list reader), `apk_format.py` (stdlib ZIP and binary-XML reader, bounded), `engine.py`, `context.py`, `catalog.py`; API: `src/shield/api/main.py`, `src/shield/api/upload.py`. Multipart `POST /api/check?kind=apk`, 50 MiB cap, parsed in-memory in the API thread (no process isolation, no wall-clock watchdog; structural budgets only).
- The reader opens only `AndroidManifest.xml` and top-level `META-INF/*.RSA|*.DSA|*.EC`. It ignores code, resources and every other member. It does not extract to disk.
- Signals today: permission combinations (SMS read/receive, accessibility, overlay, device admin, install packages, contacts+SMS, contacts+SMS+call log/storage/camera/location), copycat names (new matcher: label similarity >= 0.88 or package similarity >= 0.90), catalogue signer mismatch, loan-style keyword + permission profile, RBI list lookup.
- Certificate metadata is parsed (SHA-256 of cert bytes); v2/v3-only files show "Signer not readable here". "Matches the known app" is deliberately **withheld**: certificate bytes can be copied and no signature verification is done. Do not add that line.
- Questionnaire: source of download, permissions asked, optional name, and `loan_access` (yes/no/not_sure). `loan_access=yes` raises the combined level one step (cap likely_scam); no / not_sure never lower it. An unreadable APK stays `cant_judge` regardless of answers.
- Frontend: `frontend/src/components/AppBox.tsx`, `Result.tsx`, `VerdictPanel.tsx`, `Checking.tsx`, `Home.tsx`; `frontend/src/lib/*` (api, tabs, levels, tests, fixtures `__fixtures__/apk.json`, `apps.json`); styles `frontend/src/styles/apps.css`; e2e `frontend/e2e/tabs.mjs`, `axe.mjs`, `contrast.mjs`, `apps.mjs`.
- Name-lookup path (typed app name) was changed on 8 Nov to also check the RBI list (exact normalised label or exact package). Level stays Can't judge. Not yet committed or e2e-checked.
- RBI list installed at `data/reference/rbi_digital_lending_apps.json` (git-ignored because `data/` is ignored): `{"version": 1, "apps": [{"package", "label"}]}`, **432 apps**, built from RBI's official export "DLAs deployed by Regulated Entities" (3,038 rows, 474 regulated entities, 1,205 app names; only Play Store links contain package ids, so 432 packages). Grievance-officer personal details were dropped on purpose. Loader limits: 1 MiB, at most 5,000 rows, unique packages, package regex `[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+`, label 1 to 255 chars.
- `scripts/update_rbi_list.py` rebuilds that file from a downloaded `.xlsx` or `.csv` (offline, validates, backs up, refuses a list under half the old size, writes `rbi_digital_lending_apps.meta.json` and `.changes.txt`). Prajval refreshes it by hand: `python3 scripts/update_rbi_list.py "$HOME/Downloads/Digital Lending App.xlsx" --dry-run`. RBI's export page produces a `blob:` download, so a fully automatic daily download is NOT possible without fragile browser automation; do not build that.
- Source facts: RBI's Digital Lending Apps directory has been live since 1 July 2025 (PIB). RBI's 2 Sept 2022 digital lending guidelines bar lending apps from accessing contacts, call logs, files and media; camera, microphone and location only once, with explicit consent, for onboarding/KYC (verify exact wording in the official RBI document before quoting it in app copy). The directory is reported by lenders without validation by RBI and is not an RBI approval.

Other open tracks (not part of this plan, listed so nothing is lost):
- **Text-model false alarms.** Shipped MuRIL v2 scored F1 0.22 on the frozen real set (recall 0.918, false alarms 0.690, AUROC 0.678). Cause is a label mix (promos and genuine notices labelled "scam") plus missing real genuine Indian SMS. A relabelled retrain ("Run A") **failed** the pre-registered pool gate (FPR90 0.560 vs shipped 0.523, paired difference +0.037 CI [-0.263, +0.349]; recall at its operating threshold 65.5% vs required 85%). Next idea: a pool-aware layer trained locally on the dev pool with grouped CV, and the ma'am's consented data when it arrives. Design brief not yet written.
- Payment tab: slice 1 done and committed; the UPI handle list is a placeholder until the official NPCI list; QR/screenshot not built.
- `BUGS.md` has the open "dangerous label mix" entry; keep it open.
- Queued small tasks: favicon 404, URLhaus key name (`URLHAUS_KEY` vs `URLHAUS_AUTH_KEY`), shortener list, trim root `CLAUDE.md` (over 40k limit), W7 email-lite, W8 docs.
- Cloud workspace `GH_TOKEN` is invalid (not the Mac's login). Kaggle clones the repo with a Kaggle secret that must be attached in the notebook.
- Demo rehearsal with made-up examples only (never family SMS).

---

## 4. Decisions already made (do not re-ask)

1. Build Levels 1, 2 and 3 plus the gambling scope.
2. Result wording for RBI listing:
   - Exact **package** match: level "No warning signs found" plus the line "Recognised: listed in RBI's directory of lending apps deployed by regulated entities."
   - **Name-only** match: level stays "Can't judge", same "Recognised" line, plus advice "Confirm that the publisher name on the Play Store matches the lender before installing." and a hint that entering the package name gives a stronger check.
   - Not listed: "Not found in the supplied RBI copy. This is not proof of a problem."
   - List absent or invalid: "RBI list not checked".
   - Never the words "safe", "genuine" or "approved". A match never waives other warnings.
3. The long "listing is not a guarantee / may be out of date" note: Prajval asked to remove it. Default decision: replace it with ONE line, "Source: RBI directory, updated <date>", with the date read from `rbi_digital_lending_apps.meta.json`. If that file is missing, show "Source: RBI directory copy". Ask Prajval only if he wants the line gone entirely.
4. Optional hash reputation lookup: approved in principle, **opt-in, default OFF**, key in an environment variable, only the SHA-256 is sent (never the file), goes through `src/shield/core/net.py`, tests use a mocked client only. Ask Prajval before the first live call (rule 7). Check the provider's current terms and rate limits before choosing (VirusTotal v3 file report by hash, or abuse.ch MalwareBazaar).
5. Level 3 classifier: allowed only on **public pre-extracted feature datasets** (permission/API-call feature tables), never by downloading APKs (rule 4). Prajval must approve the specific dataset and licence before download.

---

## 5. Strategy: how the checker decides an app is a scam

Evidence in layers; the strongest finding sets the level (existing rule), questionnaire answers can only raise it.

1. **Identity.** RBI directory by package or name; catalogue; copycat of a listed or known name.
2. **Provenance** (questionnaire). Link in a message, WhatsApp, Telegram, direct download versus the Play Store.
3. **Access requested** (manifest). Loan profile: contacts + SMS + any of call log, photos/storage, camera, location. Conflicts with RBI's 2022 rule.
4. **Behaviour clues** (manifest structure and, in Level 2, code strings): hiding, persistence, interception, outbound channels, dynamic code loading.
5. **Promises** (questionnaire and visible text): "no CIBIL", advance fee, guaranteed winnings, deposit to play or withdraw.
6. **Reputation** (optional hash lookup, Level 2c).
7. **Similarity to known malware** (optional classifier, Level 3): can only add a "similar permission profile" signal, never lowers a level.

Honest ceilings (state once in docs and the paper, do not dwell):
- Static analysis shows capability and clues, not proven behaviour. Packed or encrypted apps hide their code from it.
- No dynamic analysis (rule 4). No real malware for testing, so real detection accuracy cannot be measured; claim "flags warning signs commonly seen in scam and spyware apps", never "detects malware".
- The platform's behaviour on old target SDK versions changes by Android release; treat that signal as a clue, not proof. (Android 14 and later reportedly refuse to install apps targeting below API 23; verify before stating it in copy.)

---

## 6. Plan: slices in order

Target dates (Prajval is limited by Codex quota, so each slice is one run; dates move if quota resets late):

| Slice | What | Model / effort | Target |
|---|---|---|---|
| P0 | Housekeeping (Prajval): e2e for lookup change, commits | none | 9 Nov |
| P1 | Recognised wording + source stamp | Sonnet medium | 9 Nov |
| L1a | Manifest structure signals (hiding, persistence, interception) | Sonnet high | 10 to 11 Nov |
| L1b | Gambling + loan scope, questionnaire additions, copy | Sonnet high | 11 Nov |
| L2a | Bounded DEX string reader | Sonnet high (Opus xhigh if design unclear) | 12 to 13 Nov |
| L2b | Code-string signals + zip-layout packer clues | Sonnet high | 13 to 14 Nov |
| F1 | Frontend: grouped findings, new question, copy, e2e updates | Sonnet medium | 14 to 15 Nov |
| L2c | Optional hash lookup (default off) | Sonnet high | 15 Nov |
| L3 | Permission-feature classifier (optional) | Sonnet high | 16 to 18 Nov |
| FREEZE | No new features after 18 Nov. Rehearse 19 Nov. Demo 20 Nov. | | |

The text-model false-alarm work competes for the same Codex quota. If quota runs short, drop L3 first, then L2c; never drop the gates.

### P0: housekeeping (Prajval does these in his Terminal)
```
cd ~/scam-project/frontend && node e2e/axe.mjs && node e2e/contrast.mjs && node e2e/tabs.mjs
cd ~/scam-project && git status --short
```
Then commit the lookup change (explicit file names) and `scripts/update_rbi_list.py`. If an e2e check fails on the old "Empty local catalog v1" wording, that is a stale assertion: update to the new wording, keep the rest.

### P1: "Recognised" wording and source stamp
- Implement decision 2 and 3 in section 4. Read `rbi_digital_lending_apps.meta.json` for the date (optional file; absent is fine).
- Applies to both name lookup and APK upload paths. For APK upload, an exact package match must NOT lower any warning raised by other signals ("matches never waive warnings"), and a package match found in a sideloaded APK proves nothing about identity, so for uploads keep the level logic as is and show the "Recognised" line as a fact only.
- Update `docs/apk_checks.md`, fixtures, tests, frontend wording. Checks: section 7.

### L1a: manifest structure signals
Extend `apk_format.py` / `apk.py` to read, from `AndroidManifest.xml` only: components (activities, activity-aliases, services, receivers, providers), their `enabled`, `exported`, permission attributes, intent filters, `android:priority`, `application` flags (`debuggable`, `usesCleartextTraffic`, `allowBackup`), `targetSdkVersion`. Also certificate subject for debug-signed detection (reuse the existing DER reader; read the subject common name only).

Signals (tiers: INFO = reason shown, level unchanged; SUSP = suspicious; LIKELY = likely_scam). A signal's reason text must be plain and say "warning sign, not proof".

| ID | Detection | Tier |
|---|---|---|
| H1 | No activity with MAIN + LAUNCHER (app has no home-screen icon) | INFO alone; SUSP with any of H7 to H10 |
| H2 | Empty, whitespace or one-character label, or label mimicking system names (for example "System Update", "Google Services", "Settings", "Android System", "Play Services") | SUSP |
| H3 | `REQUEST_DELETE_PACKAGES` or `QUERY_ALL_PACKAGES` | INFO alone; SUSP with H7 |
| H4 | `targetSdkVersion` below 23 | INFO alone; SUSP with dangerous permissions |
| H5 | `RECEIVE_BOOT_COMPLETED` plus a service | INFO alone; strengthens other findings |
| H6 | `activity-alias` that is disabled or has no icon, or `application` without icon and label resource | INFO |
| H7 | Accessibility service declared (`BIND_ACCESSIBILITY_SERVICE`) | SUSP (existing); LIKELY with overlay permission or SMS read |
| H8 | Device-admin receiver (`BIND_DEVICE_ADMIN`) | SUSP; LIKELY with H1 |
| H9 | Notification-listener service (`BIND_NOTIFICATION_LISTENER_SERVICE`) | SUSP (OTP reading); LIKELY with SMS permissions |
| H10 | SMS: `RECEIVE_SMS` receiver with `android:priority` at or above 999 on `SMS_RECEIVED`; or `SEND_SMS` together with `READ_SMS` | SUSP |
| H11 | Exported components without a permission guard | INFO |
| H12 | `debuggable="true"` on an app that is not a test build | INFO |
| H13 | Signed with the Android debug certificate (subject "Android Debug") | SUSP (no real publisher identity) |
| H14 | `usesCleartextTraffic="true"` | INFO |

Keep existing signals unchanged. Reuse the bounded reader: every new parse must respect existing budgets in the `docs/apk_checks.md` limits table; add counters for any new loop. Tests: synthetic manifests only, one test per row of the table, plus combination and tier-boundary tests, plus a "benign app" fixture that must still return "No warning signs found".

### L1b: gambling and loan scope, questionnaire
Context: India's Promotion and Regulation of Online Gaming Act, 2025 prohibits real-money online games and came into effect in late 2025; app stores and banks were reportedly ordered to cut such games off, so betting apps now spread mostly by Telegram/WhatsApp links with UPI deposits. Verify the Act's name and wording against an official source (PRS, MeitY, India Code) before using any legal sentence in app copy.

New signals:
| ID | Detection | Tier |
|---|---|---|
| G1 | Gambling keywords in package or label: betting, bet, satta, matka, teen patti/teenpatti, colour/color prediction, rummy + cash/earn, casino, jackpot, lottery, "aviator", "crash game" (keep the list in a small data file with tests) | SUSP |
| G2 | G1 together with UPI/payment-intent clues (Level 2) or INTERNET-only tiny app (see D9) | LIKELY |
| G3 | Questionnaire: "Were you asked to deposit money to play, earn or withdraw?" = yes | raises combined level one step (cap likely_scam), same monotonic rule as `loan_access` |
| G4 | Questionnaire: source = Telegram / WhatsApp / direct link (existing `source` answer) combined with G1 | raises one step |
| L-extra | Loan keywords already exist; add "advance fee / processing fee before loan" questionnaire answer (`advance_fee` yes) | raises one step |

Keep questionnaire answers optional, monotonic (they never lower a level) and never required to see a result. Backend fields stay inside the existing envelope; schema 6 unchanged. Copy is formal; Hindi/Kannada experimental. Tests: keyword matrix with benign near-misses (for example "Rummy Culture book app" is a known false-positive risk: document and keep tier SUSP, not LIKELY, for keyword-only).

### L2a: bounded DEX string reader (the riskiest slice, design carefully)
Goal: read the string table of `classes*.dex` in memory, bounded, without executing or extracting anything.
- Only members named `classes.dex`, `classes2.dex`, ... at the ZIP root. At most 8 files; set per-file and total uncompressed budgets (propose 32 MiB per file, 96 MiB total) and enforce them from the ZIP directory sizes AND while streaming (a lying directory entry must not be trusted).
- Parse the DEX header (magic `dex\n0xx\0`, `header_size`, `endian_tag`, `string_ids_size/off`); validate every offset and length against the file length; reject anything inconsistent. Read string data as MUTF-8 with a hard per-string cap (propose 4 KiB; truncate, do not fail) and a cap on total strings scanned (propose 500,000). Count operations and abort with "could not read this file" on budget exhaustion (a clean Can't-judge result, never a crash).
- Pattern matching runs only on strings, with precompiled non-backtracking-safe patterns (no nested quantifiers) and length-capped inputs.
- No code is decoded, disassembled or run. Nothing is written to disk. Memory is released after the request.
- Output of this slice is a bounded set of "string hits" (counts and a few masked examples), not raw dumps. Mask or drop anything that looks like a token, key, phone number or UPI ID before it reaches a response or log.
- Tests: synthetic DEX built in test code (minimal valid header plus string table), malformed headers, offset out of range, oversized string, many strings, many dex files, directory-size lie, truncated file, ReDoS-style long strings. Assert no file writes, no network, no subprocess.

### L2b: code-string signals and zip-layout clues
Signals computed from string hits (D) and from the ZIP directory only (Z, no content read):
| ID | Detection | Tier |
|---|---|---|
| D1 | `api.telegram.org/bot` (Telegram bot endpoint used for exfiltration) | SUSP; LIKELY with SMS/contacts permissions |
| D2 | Raw IPv4/IPv6 URLs or hard-coded hosts on shorteners (use the hand-written shortener list only) | INFO; SUSP with D1 or H10 |
| D3 | Dynamic code loading: `DexClassLoader`, `InMemoryDexClassLoader`, `PathClassLoader` with external path, `System.loadLibrary` of a file from storage | SUSP |
| D4 | SMS interception/sending API strings: `SmsManager`, `sendTextMessage`, `Telephony$Sms`, `SMS_RECEIVED` | with H10: LIKELY |
| D5 | Clipboard reading (`ClipboardManager`) together with UPI strings (`upi://`, `upi.pay`) (UPI ID hijack) | SUSP |
| D6 | `AccessibilityService` event handling strings with overlay (`TYPE_APPLICATION_OVERLAY`, `SYSTEM_ALERT_WINDOW`) | LIKELY with H7 |
| D7 | `getInstalledPackages`, `PackageManager.setComponentEnabledSetting`, `DevicePolicyManager.lockNow`/`wipeData` | SUSP |
| D8 | `su`, `/system/bin/sh`, `Runtime.exec` (root or shell use) | SUSP |
| D9 | Webview wrapper pattern: tiny code (very few classes), `INTERNET` only, `WebView.loadUrl` with an https URL | INFO alone; with G1: LIKELY |
| D10 | Contact-upload patterns: `ContactsContract` + network client strings in a loan-style app | SUSP; with H-loan profile: LIKELY |
| Z1 | Known packer library names in the ZIP directory (examples to verify before use: `libjiagu.so`, `libDexHelper.so`, `libprotectClass.so`, `libmobisec.so`, `libexec.so`) | INFO ("code appears protected; static analysis may miss behaviour"); never lowers other findings |
| Z2 | Almost no code but large opaque assets/`.dat`/`.bin` entries, judged from names, sizes and compression ratio in the directory only | INFO |

Rule: packing makes the result **weaker evidence of safety**, so a packed APK with no other signals must return "Can't judge" instead of "No warning signs found". Make this explicit in the combination logic and the copy ("The code in this file appears protected; the check cannot see inside it").

### F1: frontend
- Group findings in the existing reasons list under plain headings: Identity, Access requested, Hiding and persistence, Data leaving the device, Gambling or loan signs, Source of the file. Keep layout, glass style, 14 px minimum text, dark and light themes, no new animation.
- Add the new questions (deposit to play; advance fee) to the questionnaire, optional, sent only when answered.
- Update `frontend/src/lib/*.test.tsx`, fixtures, and `e2e/tabs.mjs` / `axe.mjs` / `contrast.mjs` / `apps.mjs`. Keep the A15 rule (exactly one expected 422 console message in the rejection scenario, anything else fails).

### L2c: optional hash reputation lookup (default OFF)
- Compute SHA-256 of the uploaded bytes (already in memory). If the feature flag is on AND the key env var is set, query the provider through `src/shield/core/net.py` (no new network imports). Only the hash is sent. UI copy must say so, and the toggle is opt-in per check.
- Failure, timeout or rate-limit never blocks analysis; result shows "Reputation lookup not available".
- A "known malicious" hit raises to likely_scam; "not found" changes nothing and must not be shown as reassurance.
- Tests use a mocked client only. No real call in tests. Ask Prajval before the first live call (rule 7); record provider terms and rate limits in `docs/apk_checks.md`. Key name suggestion: `SHIELD_HASH_API_KEY` (env var only, never in code, config or logs).

### L3: permission-feature classifier (optional, last)
- Data: public, pre-extracted feature tables only (permission and API-call features). Prajval approves the dataset and licence before download. Do not download APK files (rule 4). Record source, licence, row counts, label definitions and duplicates.
- Features must be limited to what our parser can extract from an uploaded APK (requested permissions, declared components, SDK versions). Train on this aligned feature set, with a group-aware or family-aware split if the data allows, and report ROC/PR with confidence intervals. Use a simple model first (logistic regression, then gradient boosting if justified). Pick the operating threshold on validation data only.
- Mismatch warning: public malware datasets are global; Indian loan, betting and KYC-scam apps are different. State this limit and do not claim Indian-scam accuracy.
- Integration: the classifier adds ONE signal ("permission profile similar to known malware"), tier SUSP at most, never lowers a level, never overrides rules. Model file, thresholds and feature list live under `models/` with a metadata file; load locally with no network.
- Acceptance: unit tests on the feature extractor and the monotonic fusion; a report in `reports/apk_classifier_v1.md` with numbers, data provenance and limits. If the classifier does not beat a trivial baseline on held-out data, do not ship it; say so and stop.

---

## 7. Gates (every slice)

Run from `~/scam-project`. Codex runs what its sandbox allows; Prajval runs the browser checks.

Backend (Codex):
```
export TLDEXTRACT_CACHE="$(mktemp -d)/tldextract"
.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apps.py tests/test_api.py tests/test_apk.py
SHIELD_TEXT_HEAD=baseline .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apps.py tests/test_api.py tests/test_apk.py
```
Both must exit 0 and the counts must not drop below the baselines in section 3 (new tests add to them). Add any new test file by name.

Golden comparison (messages and links must show 0 differences, 0 network attempts): find the exact command with
```
grep -n -i golden CLAUDE.md docs/decisions/README.md | head -20
ls tests | grep -i golden
```
Frontend (Codex):
```
cd frontend && npm test && npm run build && git diff --check
```
Browser (Prajval, Terminal, ports 8000, 5173 and 4183 free, Mac on charger):
```
cd ~/scam-project/frontend && node e2e/axe.mjs && node e2e/contrast.mjs && node e2e/tabs.mjs
```
Targets: axe 0 violations, contrast all pass, tabs all pass (608/608 plus any new checks). If a check fails, paste only the FAIL lines to Claude.

Scope and safety checks for every slice:
- `git status --short` shows only intended files; `data/real/` never touched.
- No new network imports; no file-execution calls (`subprocess`, `os.system`, `eval/exec` of file content); no extraction methods (`extractall`, `extract`) on uploaded archives; no writes of upload content to disk.
- No commit, merge or push by agents. Prajval commits with explicit file names.

Commit pattern for Prajval: `git add <explicit files>` then `git commit -m "<slice id>: <summary>"`. Never `git add .`.

---

## 8. Commands to read the app and understand the mission (read-only)

Run from `~/scam-project`. None of these touch `data/real/`.

```
# where things stand
git log --oneline -15
git status --short
git branch --show-current

# mission and rules (root CLAUDE.md is long; read the status section and the rules)
grep -n -i "Current status" CLAUDE.md
sed -n '1,80p' CLAUDE.md
grep -n -i -E "hard rules|never|rule " CLAUDE.md | head -60
tail -120 docs/decisions/README.md

# the App tab design and its limits
cat docs/apk_checks.md
cat docs/app_checks_v1.md
ls docs docs/decisions

# backend code for the App tab
ls src/shield/apps src/shield/api src/shield/transactions src/shield/core
wc -l src/shield/apps/*.py src/shield/api/*.py
sed -n '1,200p' src/shield/apps/apk.py
sed -n '1,200p' src/shield/apps/apk_format.py
sed -n '1,120p' src/shield/apps/engine.py
sed -n '1,120p' src/shield/apps/context.py
sed -n '1,60p'  src/shield/apps/catalog.py
sed -n '1,160p' src/shield/api/upload.py
grep -n -E "kind|apk|multipart" src/shield/api/main.py | head -60

# tests
ls tests | head -80
sed -n '1,120p' tests/test_apk.py
ls tests | grep -i golden

# frontend
ls frontend/src/components frontend/src/lib frontend/src/styles frontend/e2e
sed -n '1,140p' frontend/src/components/AppBox.tsx
sed -n '1,120p' frontend/src/lib/tabs.ts
sed -n '1,80p'  frontend/src/lib/levels.ts
cat frontend/package.json | head -40

# the RBI list, its updater and its meta (public data only)
ls -l data/reference
python3 -c "import json;d=json.load(open('data/reference/rbi_digital_lending_apps.json'));print(len(d['apps']),'apps');print(d['apps'][:3])"
sed -n '1,40p' scripts/update_rbi_list.py

# the other open track (text model)
ls reports | head -60
sed -n '1,60p' reports/muril_relabel_pool_eval_v1.md
sed -n '1,60p' BUGS.md

# what the previous worklog said (if it exists)
tail -80 docs/handoff/apk_scan_worklog.md
```

How to run the app by hand (Prajval): `./run.sh --skip-update` from `~/scam-project`, then open the App / APK tab. Synthetic test files: `printf 'not an apk' > ~/Desktop/fake.apk`, `touch ~/Desktop/empty.apk`, `mkfile 51m ~/Desktop/big.apk`.

---

## 9. Worklog (mandatory) and how Claude resumes

File: `docs/handoff/apk_scan_worklog.md`. It is committed to the repo (it contains no private data, no message text, no keys). A starter file with the STATE block already exists; keep the STATE block at the top current and append one entry per slice below it, newest last.

Entry format (copy exactly):
```
### <slice id> <short title>
- Finished (UTC): <YYYY-MM-DD HH:MM>
- Agent / model / effort: <as reported; note "Sonnet unavailable" if it fell back>
- Prompt designed by: <Astra/ChatGPT/other>
- Files changed: <explicit paths>
- Files created: <explicit paths>
- Commands run and exit codes: <command: exit N, with counts>
- Test counts: backend <n> per head; vitest <n>; e2e <status or NOT RUN (sandbox)>; golden <n inputs, differences>
- Behaviour added (plain English, 3 to 6 lines)
- Signals added/changed: <IDs and tiers>
- Deviations from the brief: <list or "none">
- Limits found: <list or "none">
- Needs Prajval: <commit commands, browser checks, approvals, data downloads>
- Open questions for Claude/Prajval: <list>
- Next slice: <id>
```
STATE block fields: current slice, last completed slice, last commit hash, uncommitted files, next action, blockers, approvals still needed (dataset, hash provider, API key, first live call).

Rule for agents: never write secrets, keys, hashes of private data, message text, or anything from `data/real/` or `data/collected/` into the worklog or any report.

Resuming after a Claude session reset: the new Claude session should (1) read this handoff from the Project doc `claude/handoff-2026-11-08-apk-scan.md` (or the repo copy), (2) ask Prajval to paste `tail -120 docs/handoff/apk_scan_worklog.md` and `git log --oneline -10`, (3) continue from the STATE block, (4) never re-ask the decisions in section 4.

---

## 10. Acceptance for the whole plan (what "usable" means)

Before the 18 Nov freeze, from Prajval's Mac with `./run.sh --skip-update`:
1. Upload of a harmless fake file gives "Can't judge" with a plain message; empty, wrong type and over-50-MiB files are refused before upload.
2. A synthetic loan-style APK (contacts + SMS + call log + camera, loan keyword, no RBI listing) gives **Suspicious or Likely scam** with plain reasons. Built by test helpers; the demo needs one such file, produced by a script that writes a harmless zip with a synthetic manifest (not installable, no code). Add that script as a small slice if time permits: `frontend/scripts/` or `scripts/make_demo_apk.py`, output to a git-ignored path.
3. A synthetic gambling wrapper gives Suspicious or Likely scam; a synthetic hider (no launcher icon, accessibility + overlay + SMS) gives Likely scam.
4. A synthetic benign app (few ordinary permissions, launcher activity, real label) returns "No warning signs found" and never "safe".
5. A packed-looking synthetic file with no other signals returns "Can't judge" with the "code appears protected" wording.
6. Name lookup: a name or package from the RBI list shows the "Recognised" line; an invented name shows "Not found in the supplied RBI copy."
7. All gates in section 7 pass; baselines not regressed; docs (`docs/apk_checks.md`, decisions log) updated; worklog current.
8. Paper wording: "signal-based static analysis; not validated on live malware; no code is executed; the optional reputation lookup sends only a file hash."

If time runs out, the minimum shippable set is: P1, L1a, L1b, F1. L2 and L3 are additive.

---

## 11. Things that already went wrong (do not repeat)

- Treating "document it as a limitation" as the answer. The user rejected this firmly. Solve what can be solved.
- A smoke run left on leave-one-source-out mode because a setting was non-empty. Always verify the `runs:`-style echo lines in logs.
- Stale test assertions after an intentional contract change (F20) and a Playwright 50 MB buffer limit (A3): fix the test to the new contract, keep other assertions, report old vs new.
- Console-error checks: a 422 from a deliberately injected rejection logs a browser error; the allowance must be exact (one, matching URL and status), not a blanket pass.
- Pasting the same Codex report twice. Read once.
- Codex claiming browser e2e passed when the sandbox could not start a listener: "exit 1, 0 checks executed" means NOT RUN.
