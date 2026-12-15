# Lv1c copy: category summary, coverage rows, permission preview and small print

Draft for owner approval, written 2026-11-23. Phase A of slice Lv1c (`docs/plans/apk_levels.md` section 4, row Lv1c; findings F2 and F5 in section 4.1; owner decisions of 2026-11-22 recorded in that row). This file holds every new or changed piece of user-facing text for Lv1c, in final form, plus a short build outline (Phase B). Nothing here is built yet. No code, test or frontend file was changed in Phase A.

**Status:** awaiting owner approval of sections 2 to 7 and answers to the open questions in section 9.

## 0. Conventions

- **Id**: short, stable; the build uses it as the constant name (for example `CAT_FALLBACK` for `CAT-F`).
- **Chars**: the length of the string as written. For a template, two numbers: `T / F`, where T counts the template with its `{placeholders}` and F counts one filled example with every number as one digit and plural words (for example "9 strings"). Each extra digit adds one character. Counted with Python `len()` on the exact text.
- **Numbers** are integers from the coverage rows (`evidence.CoverageRow.counts`), never text from the file. Singular and plural forms use the existing helper `_part_count(count, singular, plural)` (`src/shield/apps/apk.py:206`). The singular form is given in each row.
- Every string is formal, has no contractions and avoids "safe", "genuine", "approved", "malware-free", "detects malware", "examined" and "code examined" (checked by script on 2026-11-23: 0 hits). Possessives such as "file's" are not contractions.
- English only. Hindi and Kannada are out of scope (D31, D33).
- Fact limits that apply (`src/shield/contracts.py:101-110`): `key` matches `^[a-z_]+$`, `label` is 1 to 40 characters.

## 1. What each Lv1c element needs from the backend, and what exists

| Element | Needs | Exists today | Missing |
|---|---|---|---|
| "What this file shows" | The categories with at least one Suspicious or Likely record, in fixed order | `threat_labels.categories_found(records)` (`threat_labels.py:105`) and `ApkAnalysis.categories` (`apk.py:272`) | A Report fact per category. Today the summary is internal only (Lv1b Q1 = b) |
| Category names | The approved user-facing names | `threat_labels.CATEGORIES` / `name_of()` (`threat_labels.py:18-34`, `:92`) | Nothing. All 10 names are 19 to 31 characters, within the 40-character label limit |
| Weaker wording for DEX-only categories (decision 2, F2) | Per record: `source` and `scope` | `EvidenceRecord.source` and `.scope`; `DexStructure.scope()` returns `app_code`, `sdk_code`, `unreferenced` or `unknown` (`dex_structure.py:138-143`); Lv3c already drops an SDK-only finding one tier and adds "(in a known library)" to its title (`apk.py:468-472`) | The rule that picks the category line (section 2.4) |
| Fallback line (decision 1, Lv1b Q3) | Level and whether the summary is empty | Level on the Report; supporting ids in `threat_labels._SUPPORTING` | The fallback fact |
| `coverage_<part>` facts | The nine rows in `evidence.PARTS` order, with status, reason and counts | `evidence.coverage_rows()` and `unreadable_rows()` (`evidence.py:196`, `:235`), returned as `ApkAnalysis.coverage` | Facts and copy. Note: `signature_verification` is always `not_assessed` (Lv3b postponed); both DEX rows are `not_assessed` when the file has no DEX member (Lv3e-2) |
| "+N more" permissions (F5) | Permission list, ordered with the permissions behind the shown warnings first | `permissions` fact: requested permissions, sorted alphabetically, one per line (`apk.py:378`); tile preview `Result.tsx:69-70`; clamp `.rv-lower > .rv-tile > .rv-facts { -webkit-line-clamp: 8 }` (`frontend/src/styles/result.css:88`) | The ordering rule (section 5) and the cue |
| Small print | One accurate statement of what is read | `apk.LIMITATION` (`apk.py:22-25`), shown as `details.note` inside Technical details (`DetailsPanel.tsx:16`, `:32`) | Rewrite: it says "readable v1 certificate metadata" (Lv3d reads v2, v3 and v3.1 certificate metadata) and "Executable instructions and v2/v3 signatures are not analysed" (Lv3c reads invoke and const-string instructions) |

Findings from reading the repo for this phase (no file changed):

1. **The fixture generator fails today.** `frontend/scripts/dump_apk_fixture.py` copies `chunk`, `manifest` and `archive` out of `tests/test_apk.py`, but `archive()` now has the default `dex=MINIMAL_DEX` (Lv3e-2 test change), so the copied code raises `NameError: name 'MINIMAL_DEX' is not defined`. Phase B fixes this before regenerating (section 8).
2. **`apk.json` drift before Lv1c** (rebuilt in memory on 2026-11-23 with the generator's own patches, not written): all 8 reports differ from today's engine. Every readable report gains `native_libraries` (Lv3d); 7 gain or keep `dex_strings` because `archive()` now adds a minimal DEX (Lv3e-2); `gambling_coverage` changes from "Supported text scanned; runtime and remote content are not assessed." to "Complete. Text members scanned: 0/0. Binary members skipped: 2." (3 in `apk-packed`); the signer fact's `why` changes (Lv3d `CERTIFICATE_NOTE`); `apk-unreadable` reason becomes "This file is not an Android app, so the App file check cannot assess it." (Lv3e-1); `apk-gambling` gains `apps.gambling_disguised` and `apps.label_package_mismatch`, and its second and third reasons change (Lv1a); `apk-packed` gambling assessment becomes "No clear gambling clues in supported content". No level changes.
3. **Wrong headline for a file with no code (pre-existing, since Lv3e-2).** `Result.tsx:102` sets `appProtected` whenever any evidence has id `apps.code_visibility`. The Lv3e-2 no-code record uses the same id (`apk.py:570`), so a no-DEX file at Can't judge shows "The code appears protected. Only visible static metadata could be assessed." (`VerdictPanel.tsx:41-43`). The two records differ in effect: protected is `unknown` (`apk.py:566-568`), no code is `neutral` (`apk.py:570-571`). A replacement string is in section 7 (open question 4).
4. **e2e constraint.** `frontend/e2e/apps.mjs` asserts that the number of `.reason` elements in `section[aria-label="Why"]` equals the warning count. The new blocks must not use the `.reason` class and must not sit inside that section.

## 2. "What this file shows" (category summary)

### 2.1 Where it appears

Inside the App file panel's **Technical details** disclosure (`DetailsPanel.tsx:29-32`), after the existing fact rows and before "What the check read" (section 4), as the plan row says ("under the existing findings and inside Technical details"). Open question 1 asks whether it should instead be visible without opening the disclosure. The copy below does not depend on the answer.

Shown when the level is Suspicious or Likely scam. Never shown at No warning signs found or Can't judge (no record can be Suspicious or Likely at those levels; `apk-packed` and the no-code case therefore show nothing, as Lv1b section 8 intended).

### 2.2 Heading and introduction

| Id | Condition | Text | Chars |
|---|---|---|---|
| `CAT-H` | The block is shown | What this file shows | 20 |
| `CAT-I` | The block is shown, under `CAT-H` | The threat categories that this file's warning signs point to. A category is a warning sign, not proof of how the app behaves. | 126 |

### 2.3 One line per category

Each line has two parts: the **category name** (the fact label, bold) and one **basis sentence** (the fact value, smaller, at least 14 px). The icon and colour follow the strongest record in the category, as in the fact rows (D4: shape and colour together): Likely gives the danger marker, Suspicious the caution marker.

**Name** (`CAT-N`): exactly `threat_labels.name_of(category_id)`. No new names. `adware_riskware` and `code_not_visible` cannot appear: the first has no runtime rule and the second only has info-tier records.

| Category id | Name shown | Chars |
|---|---|---|
| `loan_predatory` | Predatory loan app signs | 24 |
| `gambling_real_money` | Real-money gambling signs | 25 |
| `phishing_impersonation` | Impersonation signs | 19 |
| `sms_otp_theft` | SMS or OTP interception signs | 29 |
| `spyware_data_theft` | Personal-data collection signs | 30 |
| `banking_overlay` | Screen-control signs | 20 |
| `dropper_loader` | Hidden-installer signs | 22 |
| `device_control` | Device-control signs | 20 |

**Basis sentence, standard** (`CAT-B`): used when at least one Suspicious or Likely record of the category does **not** come from DEX strings.

| Id | Condition | Text | Chars |
|---|---|---|---|
| `CAT-B` | Category has a raising record whose source is not `dex_strings` | Based on {sources}. | 19 / 53 (example "Based on the app's declared details and your answers."; longest possible, all seven phrases: 146) |

`{sources}` lists one phrase per distinct origin among the category's Suspicious and Likely records, in the order below, joined as "A and B" or "A, B and C" (no comma before "and", as elsewhere in the app). The phrase comes from the record's `source`, with two `shown_source` refinements so that a file name is never called an answer:

| Id | Record | Phrase | Chars |
|---|---|---|---|
| `CAT-S1` | `source == 'manifest'`, or `shown_source == 'Declared manifest metadata and supplied answers'` (`gambling_source`) | the app's declared details | 26 |
| `CAT-S3` | `source` is `resources` or `bundled_text` | text inside the file | 20 |
| `CAT-S4` | `source == 'dex_strings'` | code text | 9 |
| `CAT-S8` | `source == 'answers'` and `shown_source == 'Browser file name metadata'` (`disguised_name`) | the file name | 13 |
| `CAT-S5` | `source == 'catalogue'` (`copycat`, `signer_mismatch`) | the local app catalogue | 23 |
| `CAT-S6` | `source == 'rbi_list'` (`rbi_unlisted`) | the local RBI list | 18 |
| `CAT-S7` | any other `source == 'answers'`, and `gambling_source` | your answers | 12 |

(`gambling_source` contributes both `CAT-S1` and `CAT-S7`.) No other source can reach a raising categorised record today: `certificate` (`debug_certificate`), `model`, `hash_reputation` and `archive_layout` (`packed_*`, `code_visibility`) are supporting or info-only. The build makes the function raise on any other source, and a test covers it, so a future id cannot produce an empty phrase. For that reason there is no certificate phrase, and the id `CAT-S2` is not used.

### 2.4 DEX-only categories: weaker wording (decision 2, F2)

A category is **DEX-only** when every Suspicious or Likely record in it has `source == 'dex_strings'` (for example `dropper_loader` from `dex_loading` alone, `device_control` from `dex_shell` alone). Its basis sentence is one of the four below instead of `CAT-B`. Lv3c now attributes each DEX finding, so the line depends on the scope; nothing is withheld (open question 2 offers withholding instead).

Precedence when the category's DEX records have different scopes: `app_code` > `unknown` > `sdk_code` > `unreferenced` (the first that any record has).

| Id | Condition (scope of the DEX-only category) | Text | Chars |
|---|---|---|---|
| `CAT-W-APP` | `app_code`: a complete instruction walk found a supporting site outside the cited library namespaces | Based only on code text. Code outside the known libraries refers to it. | 71 |
| `CAT-W-UNK` | `unknown`: the instruction walk was partial, so no scope was set | Based only on code text. Its source could not be determined, so this is weaker evidence. | 88 |
| `CAT-W-SDK` | `sdk_code`: every site is in a cited library (the finding was already lowered one tier by Lv3c, so it reaches the summary only if it started at Likely) | Based only on code text in a known library. This is weaker evidence about this app. | 83 |
| `CAT-W-UNREF` | `unreferenced`: a complete walk found no instruction that uses the strings | Based only on code text that no code read here refers to. This is weaker evidence. | 82 |

Why `CAT-W-APP` is not called "the app's own code": Lv3c counts unknown and obfuscated namespaces as app code, and a namespace match cannot establish who wrote the code (`docs/apk_checks.md`, Lv3c). The sentence states only what was observed.

Mixed categories (a DEX record plus any other source) use `CAT-B`, with `CAT-S4` ("code text") among the phrases.

### 2.5 Fallback line (decision 1)

| Id | Condition | Text | Chars |
|---|---|---|---|
| `CAT-F` | Level is Suspicious or Likely scam and no category qualifies (every raising finding is supporting: `ap11_context`, `ap11_filename`, `delivery`, `permission_profile`, `hash_malicious`, `debug_certificate`, `old_target_dangerous`) | The warning signs found do not match a specific threat category. Each one is listed under Why. | 94 |
| `CAT-F-L` | Fact label of `CAT-F` (not displayed in the block; seen only by API readers) | Threat category | 15 |

"Under Why" names the existing heading of the findings list in the same panel (`WhyPanel.tsx:39`), so the sentence holds wherever the block is placed.

## 3. Fact contract for the category summary (schema 6 unchanged)

- One fact per category in `categories_found()` order: `key = 'category_' + category_id`, `label = CAT-N`, `value = CAT-B or CAT-W-*`, `effect` = `danger` if the category has a Likely record, else `caution`, `status = 'ok'`, `why = None`, `source = None`.
- Fallback: `key = 'category_none'`, `label = CAT-F-L`, `value = CAT-F`, `effect = 'neutral'`, `status = 'ok'`, `why = None`, `source = None`.
- Added on every APK Report whose level is Suspicious or Likely scam, including the failed-read path `_failed()` (`apk.py:277`), where a disguised file name can give Suspicious (`phishing_impersonation`) and a hash report can give Likely (fallback).
- Appended after the last existing fact, before the coverage facts.

## 4. "What the check read" (`coverage_<part>` facts)

### 4.1 Where it appears and contract

Inside Technical details, after "What this file shows", as its own block. Facts: `key = 'coverage_' + part`, `effect = 'neutral'`, `status = 'ok'` (`'skipped'` for a not-assessed row), `why = None` (neutral facts never show `why`, `FactRows.tsx:20`, so each value is self-contained), `source = 'Static APK metadata'`. Order: `evidence.PARTS` order. **Readable files only**: an unreadable Report already explains itself and gets no coverage facts (as Lv1b section 7.4 proposed). **No `coverage_bundle` fact**: for a readable bundle the existing "App bundle" fact (`apk.py:210-227`) already says what was listed and what was checked, and for a single APK the row only means "not a bundle". So eight coverage facts per readable file.

| Id | Condition | Text | Chars |
|---|---|---|---|
| `COV-H` | Block shown (readable file) | What the check read | 19 |
| `COV-I` | Under `COV-H` | How much of each part of the file was read. The app was not installed or run. | 77 |

### 4.2 Labels

| Id | Part | Label | Chars |
|---|---|---|---|
| `COV-L-MAN` | `manifest` | App manifest | 12 |
| `COV-L-CRT` | `certificate` | Signer certificates | 19 |
| `COV-L-DXS` | `dex_strings` | Code text (DEX) | 15 |
| `COV-L-RES` | `resources` | Resource text | 13 |
| `COV-L-BUN` | `bundled_text` | Bundled text files | 18 |
| `COV-L-NAT` | `native_libraries` | Native library list | 19 |
| `COV-L-SIG` | `signature_verification` | Signature check | 15 |
| `COV-L-DXT` | `dex_structure` | Code references (DEX) | 21 |

### 4.3 Values

Superseded in part by Lv3b: `COV-CRT-C`, `COV-CRT-P`, `COV-CRT-N`, `COV-SIG-N` and `NOTE` changed; the new texts are in `docs/plans/apk_lv3b_design.md` section 10.

| Id | Part and condition | Text | Chars |
|---|---|---|---|
| `COV-MAN-C` | `manifest` complete; `{p}` = `permissions`, `{c}` = `components` count (singular "permission", "component") | Read in full. It requests {p} permissions and declares {c} components. | 70 / 66 |
| `COV-MAN-P` | `manifest` partial | Read in part. Some declared values could not be resolved, so the checks that use them are limited. | 98 |
| `COV-CRT-C` | `certificate` complete; `{n}` = `certificates` (singular "signer certificate") | Read: {n} signer certificates. The signature was not verified. | 62 / 60 |
| `COV-CRT-P` | `certificate` partial; `{reason}` from section 4.4 | Read in part: {reason}. The signature was not verified. | 55 / 83 |
| `COV-CRT-N` | `certificate` not assessed | No readable signer certificate was found. The signature was not verified. | 73 |
| `COV-DXS-C` | `dex_strings` complete; `{f}` = `files` (singular "code file"), `{s}` = `strings` (singular "string") | Read the string tables of {f} code files: {s} strings. | 54 / 50 |
| `COV-DXS-P` | `dex_strings` partial (a string was limited to its 4 KiB prefix) | Read the string tables of {f} code files: {s} strings. Some long strings were read only in their first 4 KiB. | 109 / 105 |
| `COV-NOCODE-S` | `dex_strings` not assessed: **the file has no code files** (Lv3e-2) | This file contains no code files (DEX), so no code text was read. | 65 |
| `COV-RES-C` | `resources` complete | Read the default text and labels in the resource table. | 55 |
| `COV-RES-P` | `resources` partial (the row carries no reason) | Read in part. Some resource text could not be read. | 51 |
| `COV-RES-N` | `resources` not assessed (no `resources.arsc`) | This file has no resource table. | 32 |
| `COV-BUN-C` | `bundled_text` complete, `eligible > 0`; `{s}` = `scanned` (singular "supported text file") | Read {s} supported text files. | 30 / 28 |
| `COV-BUN-C0` | `bundled_text` complete, `eligible == 0` | No supported text files were found. | 35 |
| `COV-BUN-P` | `bundled_text` partial; `{s}` = `scanned`, `{e}` = `eligible` | Read {s} of {e} supported text files. Some files could not be read within the limits. | 85 / 81 |
| `COV-BUN-X` | Appended after `COV-BUN-C`, `-C0` or `-P` when `binary > 0`; `{b}` = `binary` (singular "1 file in a binary format was not read.") | {b} files in binary formats were not read. | 42 / 40 |
| `COV-BUN-N` | `bundled_text` not assessed (no content object) | Bundled text files were not read. | 33 |
| `COV-NAT-C` | `native_libraries` complete, `files > 0`; `{f}` = `files` (singular "library file was") | Names and sizes of {f} library files were listed. Their contents were not read. | 79 / 77 |
| `COV-NAT-C0` | `native_libraries` complete, `files == 0` | No native library files were found. | 35 |
| `COV-NAT-P` | `native_libraries` partial (the 1,024-entry listing cap) | Names and sizes were listed in part: a listing limit was reached. Their contents were not read. | 95 |
| `COV-SIG-N` | `signature_verification` not assessed (always, until Lv3b) | Not performed. The file's integrity and publisher are not confirmed. | 68 |
| `COV-DXT-C` | `dex_structure` complete | Read the class and method lists and the instructions that call methods or load text, within fixed limits. No instruction was run. | 129 |
| `COV-DXT-P` | `dex_structure` partial; `{reason}` from section 4.4 | Read in part: {reason}. Code clues are shown, but whether they come from the app or a known library could not be determined. | 124 / 152 |
| `COV-NOCODE-T` | `dex_structure` not assessed: **the file has no code files** | This file contains no code files (DEX), so no code references were read. | 72 |
| `COV-ANY-N` | Any other not-assessed row on a readable file (unreachable today: `manifest`, `native_libraries`; kept so the function is total; a test asserts it does not occur on the fixtures) | Not read. | 9 |

`COV-DXT-C` and `COV-DXT-P` are the only places that describe the instruction reading, and they name exactly what Lv3c reads (`invoke-*` and `const-string` as "the instructions that call methods or load text"), its limits and that nothing runs. Nothing says the code was examined or inspected in full.

### 4.4 Reason phrases (for `COV-CRT-P` and `COV-DXT-P`)

| Id | `CoverageRow.reason` | Phrase | Chars |
|---|---|---|---|
| `RSN-BUDGET` | `budget` | a size limit was reached | 24 |
| `RSN-DEADLINE` | `deadline` | the time limit was reached | 26 |
| `RSN-MALFORMED` | `malformed` | part of the data could not be parsed | 36 |
| `RSN-OPCODE` | `unsupported_opcode` | some instructions are not supported here | 40 |
| `RSN-NONE` | partial with no reason | some items could not be read | 28 |

## 5. Permission preview: "+N more" (F5)

| Id | Condition | Text | Chars |
|---|---|---|---|
| `PERM-MORE` | App file tile face only, when the `permissions` fact has more than `K` lines; `{n}` = lines − `K` | +{n} more in Technical details | 30 / 28 |

- `K = 3` to start. The tile face shows the first `K` permission lines, then `PERM-MORE` on its own line, so the label, package, version, permissions and the first line of the signer row fit within the existing 8-line clamp. If the e2e check (section 8) shows the signer row hidden at any width, the build lowers `K` to 2 and says so. No new animation.
- "Technical details" is the exact summary text of the disclosure in the App file panel (`DetailsPanel.tsx:30`), which holds the full list. The tile is already a button that opens that panel, so the cue needs no new control.
- The reason-tile detail views and Technical details show the full list.

**Order rule** (the same order in the tile and in Technical details; only the order changes, never the set):
1. Permissions behind the Report's reasons (the up to three shown), in reason order.
2. Then permissions behind any other Suspicious or Likely finding, in evidence order.
3. Then every remaining permission, alphabetically (today's order).

Within one finding, alphabetical. A permission appears once, at its first position. "Behind" means the permission is named in the condition that produced the finding, and only requested permissions (the ones the fact lists) move; component guards such as `BIND_ACCESSIBILITY_SERVICE` are not in the list and are not added. The build writes the map as one constant from the code conditions (`apk.py:441-465`, `manifest_signals.py`), for example `apps.sms` → `READ_SMS`, `RECEIVE_SMS`; `apps.overlay` → `SYSTEM_ALERT_WINDOW`; `apps.accessibility_sensitive` → `SYSTEM_ALERT_WINDOW`, `READ_SMS`; `apps.install` → `REQUEST_INSTALL_PACKAGES`; `apps.contacts_sms` → the contacts and SMS permissions; `apps.loan_profile` → contacts, SMS and the invasive set; `apps.package_management` → `REQUEST_DELETE_PACKAGES`, `QUERY_ALL_PACKAGES`; `apps.boot_service` → `RECEIVE_BOOT_COMPLETED`. In the F5 file 2 case this puts `SYSTEM_ALERT_WINDOW` first. Where the order is computed is open question 3.

## 6. Small print (`apk.LIMITATION`, shown as `details.note`)

Replaces the current text (512 characters) on every APK Report, including `unreadable()`.

| Id | Condition | Text | Chars |
|---|---|---|---|
| `NOTE` | Every App file Report (readable or not), in Technical details | This check reads the file in memory. It does not install or run the app. It reads the declared manifest, signer-certificate details, the supported default resource text, supported bundled text files and the list of native libraries. In code files (DEX) it reads the string tables, the class and method lists, and the instructions that call methods or load text, within fixed limits; no instruction is run. Other instructions, native library contents, images and content loaded while the app runs are not read. For an app bundle, only the main app is read. The signature is not verified, so the file's integrity and publisher are not confirmed. Permissions and text matches do not establish how the app behaves. This check cannot establish ownership, lending authorisation or the absence of harmful behaviour. | 808 |

What changed and why, sentence by sentence:
- "readable v1 certificate metadata" → "signer-certificate details": Lv3d reads v1 and the APK Signing Block (v2, v3, v3.1).
- "Executable instructions ... are not analysed" → the instruction sentence: Lv3c reads `invoke-*` and `const-string`, bounded, never run. "Other instructions ... are not read" keeps the limit honest.
- "v2/v3 signatures are not analysed" and "Certificate metadata does not verify the APK signature or contents" → "The signature is not verified, so the file's integrity and publisher are not confirmed" (Lv3b postponed).
- New: native library list (Lv3d), app bundles (Lv3e-1), images and run-time content.
- Kept in substance: behaviour is not established; ownership, lending authorisation and absence of harmful behaviour cannot be established.

Not changed (other notes): `advice.LIMITATION` (questionnaire, "No file was analysed") and `advice.LOOKUP_LIMITATION` describe paths that read no file and remain accurate.

## 7. Related wording found during review (outside the Lv1c row; open question 4)

| Id | Condition | Text | Chars |
|---|---|---|---|
| `V-NOCODE` | App file headline, level Can't judge, evidence `apps.code_visibility` with effect `neutral` (the Lv3e-2 no-code record). The protected-code headline stays for effect `unknown` | This file contains no app code. Only its declared details could be assessed. | 76 |

## 8. Phase B outline (build, after approval)

Branch `apk-lv1c` cut from `apk-levels` (plan section 15; Codex B). Lv4a is being built in the same working folder now; Phase B starts after it, or on its own branch, and expects a possible `apk.py` merge conflict with Lv4a.

**Backend**
- New `src/shield/apps/apk_summary.py`: every Lv1c string as a named constant (ids above), `category_facts(records, level)` (sections 2 to 3, raises on an unmapped source) and `coverage_facts(rows)` (section 4). Pure, no I/O; imports `threat_labels`, `evidence`, `contracts`.
- `src/shield/apps/apk.py`: new `LIMITATION` (section 6); append category facts and then coverage facts in `analyse_apk()` after `with_coverage()`; append category facts in `_failed()`; permission order (section 5) if open question 3 = backend.
- No change to `threat_labels.py` (names reused), levels, evidence, reasons, tiers or schema `"6"`.

**Fixture**
- Fix `frontend/scripts/dump_apk_fixture.py` (finding 1): also copy `MINIMAL_DEX` from `dex_helpers` into the exec namespace, and move the case list and the patched build into a function (for example `build_reports()`) that the lock test imports; writing stays under `if __name__ == '__main__'`.
- Add cases `apk-no-code` (`archive(..., dex=None)` with `READ_SMS`: Suspicious with `COV-NOCODE-S` and `COV-NOCODE-T`) and `apk-fallback` (a Report raised only by a supporting finding). The generator passes only `loan_access`, so the fallback case either extends the generator with `Answers` (a message delivery source and a non-pretext context give `apps.delivery`, Suspicious, no category) or stays a backend-only test; the build reports which.
- Regenerate `apk.json` once; report the diff in two lists: the pre-Lv1c drift of finding 2, then the Lv1c additions.

**Tests (append to `tests/test_apk_lv1b.py`, after L17)**
- L18 category facts: one per `categories_found()`, same order, label equals `name_of()`, effect follows the strongest tier; none at No warning signs found or Can't judge (protected, no code); `category_none` only at Suspicious or Likely with an empty summary; present on the `_failed()` path with a disguised name.
- L19 basis sentence: each `CAT-S*` phrase, the join rule, `gambling_source` gives two phrases, `disguised_name` gives "the file name" not "your answers"; an unknown source raises.
- L20 DEX-only wording: `app_code`, `sdk_code`, `unreferenced` and a partial walk (`unknown`) give the four `CAT-W-*` strings (builders from `tests/test_apk_lv3c.py`); the precedence rule; a mixed category uses `CAT-B`.
- L21 coverage facts: eight facts in `PARTS` order without `bundle`; value per status and reason; singular forms; no-DEX file gives both `COV-NOCODE-*`; unreadable Reports have none; `COV-ANY-N` never appears on the fixtures.
- L22 note and copy hygiene: `report.details.note == apk.LIMITATION` on readable and unreadable Reports; no new string contains a contraction, "examined", "code examined", "safe", "genuine", "approved", "malware-free" or "detects malware"; every label is 1 to 40 characters; every value matches its template (no file text).
- L23 permission order: reason-linked permissions first; the set equals the sorted manifest list; nothing added.
- L24 lock test, modeled on `tests/test_apps.py::test_lookup_frontend_fixtures_match_engine`: rebuild the `apk.json` cases through the generator's `build_reports()` with the same patches (`apk._local_entries` → None, `permission_classifier.score` → None) and assert equality with the committed file.
- Golden (section 12 of the plan): messages and links 69 inputs per head, 0 differences. APK: the only differences are the appended `category_*` and `coverage_*` facts, the new note, and (if backend ordering) the `permissions` value order. Levels, evidence and reasons identical.

**Frontend**
- `frontend/src/components/DetailsPanel.tsx`: inside Technical details, render the fact rows without `category_*` and `coverage_*`, then the "What this file shows" block (section 2) and the "What the check read" block (section 4), then the note. `section` with `aria-label` equal to the heading, `h3` like the Gambling check card, a list with the fact-row marker (shape and colour); no `.reason` class.
- `frontend/src/components/Result.tsx`: tile-face permission cap and `PERM-MORE` (section 5); `V-NOCODE` routing if approved (with `VerdictPanel.tsx`).
- Styles in `frontend/src/styles/` with tokens only (vitest Y5), 14 px minimum, both themes, no animation.
- `frontend/src/lib/apk.test.tsx`: the blocks render for every fixture that has the facts; fallback; `PERM-MORE` count; no duplicate rows. `appExpansion.test.tsx`, `appHeadline.test.tsx` and `lendingRights.test.tsx` read the regenerated fixture and may need stale values updated (old versus new reported).
- `frontend/e2e/apps.mjs`: in `apk-details`, both block headings present for readable fixtures, the Why `.reason` count unchanged, `PERM-MORE` and the first signer line visible on the tile face at every width.

**Gates**
- Backend: plan section 12 command on both text heads (`tests/test_apk_lv1b.py` is already in the list).
- Frontend: `cd frontend && npm test && npm run build`.
- Owner runs, with the API running: `node e2e/apps.mjs && node e2e/axe.mjs && node e2e/contrast.mjs` (axe and contrast audit `apk-details` through `APP_STATES`).
- Then the worklog entry, the section 14 tick, BUGS.md (close the stale-fixture entry), and a Lv1c section in `docs/apk_checks.md`.

## 9. Open questions for the owner

1. **Placement.** The plan row puts "What this file shows" inside Technical details, which is collapsed by default. Keep that (recommended while every category is at stage `indicator`), or show the block under the Why findings without opening the disclosure?
2. **DEX-only categories.** Recommended: show every DEX-only category with the scope-specific weaker sentence (section 2.4), so the summary never omits a category that a shown reason belongs to. Alternative: withhold `unreferenced` and `sdk_code` categories from the summary (the findings stay in Why).
3. **Where the permission order is computed.** Recommended: in `apk.py`, so the tile and Technical details agree and the map sits next to the conditions it mirrors; this changes the `permissions` value order in every Report with a permission-linked finding (a listed golden difference). Alternative: frontend only, with a TypeScript copy of the map and an unchanged Report.
4. **No-code headline.** Approve `V-NOCODE` (section 7) as part of Lv1c, to replace "The code appears protected..." for files that contain no code?
5. **Scope trims.** Approve together: (a) no `coverage_bundle` fact; (b) keep the existing "DEX string tables" fact ("... string(s) examined ...") and the Gambling check's "Content coverage" unchanged although the coverage block repeats part of them; (c) the new note at 808 characters (was 512).
