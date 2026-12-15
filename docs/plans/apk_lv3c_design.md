# Lv3c design: source attribution (app code vs known library code)

Written by Claude (design role, docs/plans/apk_levels.md section 15) on 2026-11-22, on top of Lv3a (`6cb7dca`). Codex builds from this file. Owner approval is the build prompt itself.

## 1. Problem

The ten `dex_*` findings (`dex_loading`, `dex_sms`, `dex_shell`, `dex_control`, `dex_clipboard_upi`, `dex_accessibility_overlay`, `dex_contacts_network`, `dex_webview`, `dex_telegram`, `dex_destination`) fire on strings in the DEX string table, and since Lv3a each also records how many framework method references (`method_ids`) support it. Neither tells us **which class** uses the string or calls the method. Ordinary advertising, analytics and game-engine libraries contain loader, WebView and shell strings, so a clean app with a common SDK can show "Hidden-installer signs" (live-check finding F2, section 4.1 of the plan).

Lv3a established that the caller of a method cannot be found from `class_defs` alone: the DEX format only links a class to the methods it **defines**. Finding the **users** of a method or a string needs the instruction stream (`code_item.insns`).

Measured on the owner files (Lv3a): yonoarcade defines 2,175 classes and **none** sits under its manifest package, so "inside the manifest package = app code" is not a usable rule. Apps put their own code under other names (engine packages, obfuscated `a.b.c` names).

## 2. Decision

Lv3c reads a **narrow, bounded slice of the instruction stream**: only the opcodes that name a method or a string. Nothing is executed, decompiled or followed; control flow is ignored. This brings forward a small part of Lv8a (bounded code paths) because it is the only correct way to attribute a finding.

Scope rule (conservative): a finding is `sdk_code` only when **every** site that supports it lies in a class under a **known, cited library namespace**. Anything else (own package, engine, obfuscated, unknown) is `app_code`. A finding with no referencing site at all is `unreferenced`. Unknown never counts as library: renamed or obfuscated SDKs stay `app_code` until Lv8b.

Effect rule: an `sdk_code` finding is shown one tier weaker (Suspicious becomes Noted, Likely scam becomes Suspicious), never removed, and its detail says which library. `app_code` and `unreferenced` keep today's tier. No other finding changes. Rule 6 of the plan holds: signals still never lower a level below what the non-DEX evidence gives; only the DEX findings themselves are weakened.

## 3. Reading the instructions (bounded)

### 3.1 What is read
For every class in `class_defs` with a non-zero `class_data_off`:
- `class_data_item`: ULEB128 counts of static fields, instance fields, direct methods and virtual methods; skip the encoded fields (two ULEB128 each); for each encoded method read `method_idx_diff`, `access_flags`, `code_off` (ULEB128).
- For each method with `code_off != 0`: the `code_item` header (`registers_size`, `ins_size`, `outs_size`, `tries_size` u16; `debug_info_off`, `insns_size` u32) and the `insns` array of `insns_size` 16-bit units. Try blocks, handlers and debug info are not read.

### 3.2 Instruction walk
Walk `insns` linearly using the official opcode-to-format table (source.android.com/docs/core/runtime/dalvik-bytecode and instruction-formats). Every one of the 256 opcodes must have a width in a versioned table in `src/shield/apps/dex_opcodes.py`; unused opcodes are marked invalid.
- Record **method references** from `invoke-virtual/super/direct/static/interface` (0x6e–0x72, format 35c), their `/range` forms (0x74–0x78, format 3rc), `invoke-polymorphic` (0xfa, 45cc; 0xfb, 4rcc) and `invoke-custom` (0xfc, 35c; 0xfd, 3rc: call-site index, recorded as a count only).
- Record **string references** from `const-string` (0x1a, 21c) and `const-string/jumbo` (0x1b, 31c).
- Skip the three payload pseudo-instructions inside `nop` (0x00) by their identifiers: packed-switch-payload `0x0100`, sparse-switch-payload `0x0200`, fill-array-data-payload `0x0300`, using their own size fields, each checked against the remaining units.
- An invalid opcode, a width running past `insns_size`, or a payload size overflow stops that method and marks the structure partial. Other methods continue.

Only references whose method index is in the Lv3a framework match set, or whose string index is one of the string hits behind a `dex_*` finding, are kept, as `(finding group, defining class descriptor)` pairs. Nothing else is stored.

### 3.3 Budgets (new rows in the docs/apk_checks.md limits table)
| Budget | Value |
|---|---:|
| Classes with class data walked, per DEX | 65,536 |
| Encoded methods per DEX | 262,144 |
| Code units walked, all DEX files | 64 Mi units (128 MiB of instructions) |
| Code units per method | 1 Mi units |
| Kept reference sites, all files | 65,536 |
| ULEB128 bytes | existing 5-byte rule |

Exceeding a budget stops the walk, keeps what was attributed, and marks `dex_structure` coverage partial with reason `budget`. The existing 30-second content deadline (`SHIELD_APK_SCAN_SECONDS`) is checked between methods. Every offset is validated against the member length before reading.

## 4. Known library namespaces

File: `src/shield/apps/sdk_namespaces.json` (tracked, small). Each row: `prefix` (descriptor form, for example `Lcom/google/android/gms/`), `library`, `vendor`, `kind` (`ads`, `analytics`, `payments`, `framework`, `engine`, `networking`), `source` (official documentation or repository URL that shows the package name). At most 80 rows. Match on package boundaries only (`Lcom/google/firebase/` matches `Lcom/google/firebase/x;` but not `Lcom/google/firebaseX/`).

Starting candidates (each row must be verified and cited before it is added): AndroidX and the support library, Kotlin and kotlinx, Google Play services and Firebase, Google Mobile Ads, Facebook / Meta Audience Network, AppLovin, Unity Ads and the Unity engine, ironSource, Pangle (ByteDance), Mintegral, Vungle / Liftoff, Chartboost, AppsFlyer, Adjust, Branch, OneSignal, OkHttp, Okio, Retrofit, Gson, Glide, Picasso, Fresco, Bugsnag, Sentry, Razorpay, Paytm all-in-one SDK, PhonePe SDK, Cashfree, Juspay, Cocos2d-x (`org/cocos2dx/`), Tencent Bugly. Game engines are kind `engine`: their code is a library, but a gambling wrapper built on an engine still keeps every non-DEX finding (gambling wording, mismatch, answers).

## 5. Evidence and Report

- `EvidenceRecord.scope` is set for every `dex_*` record: `app_code`, `sdk_code` or `unreferenced`; non-DEX records stay `unknown` (scope does not apply).
- `EvidenceRecord.counts` gains `app_sites`, `sdk_sites`, `sdk_libraries` (number of distinct libraries); integers only.
- For `sdk_code` findings: tier lowered one step; the Report evidence keeps the same id and title with the suffix " (in a known library)", and the detail gains one sentence: "These clues occur only in <library name(s)>, a widely used library; they are weaker evidence about this app." Library names come from `sdk_namespaces.json`, never from the file.
- The Lv1b category summary (internal until Lv1c) counts a category only from records whose tier after this rule is Suspicious or Likely scam.
- Report schema stays "6". Owner files and fixtures are expected to change only where a `dex_*` finding becomes `sdk_code`.

## 6. Tests (tests/test_apk_lv3c.py)

All synthetic DEX built in `tests/dex_helpers.py` (extend it to emit `class_data_item`, `code_item` and instructions):
1. A `const-string` of a loader marker inside `Lcom/google/android/gms/...` only gives `sdk_code`, one tier lower, title suffix, library named.
2. The same marker referenced from `Lcom/example/app/Main;` and from the SDK gives `app_code`, tier unchanged.
3. An `invoke-static` of `Ldalvik/system/DexClassLoader;-><init>` from an obfuscated class `La/b/c;` gives `app_code`.
4. A marker string with no `const-string` site gives `unreferenced`, tier unchanged.
5. Each invoke format (35c, 3rc, 45cc, 4rcc) and both const-string formats is recognised; a method index outside the framework set is ignored.
6. Payload pseudo-instructions are skipped correctly (a payload whose bytes look like an invoke is not counted).
7. Malformed input: invalid opcode, width past `insns_size`, payload size overflow, `code_off` past the end, ULEB overflow, class data counts over budget. Each marks partial and never raises out of `analyse_apk`; the rest of the Report is produced.
8. Budget and deadline: units cap, sites cap, and a 0.01 s deadline give partial with the right reason.
9. Prefix matching respects package boundaries.
10. Every `sdk_namespaces.json` row has a non-empty `source` URL and a known `kind`; no duplicate or overlapping prefixes unless the longer one is intended (test lists them).
11. Report for a fixture with no DEX findings is byte-identical to Lv3a.

## 7. Verification the build must report

- Section 12 gate plus `tests/test_apk_lv3a.py` and `tests/test_apk_lv3c.py` on both heads (real tree, `data/` present).
- Golden W1: 0 differences, 0 network attempts.
- Before/after capture of every synthetic Report and both owner files against Lv3a: list **every** Report that changes (test id, finding, old tier, new tier, scope, library). Any change that is not a `dex_*` finding moving to `sdk_code` is a bug.
- Owner files: per `dex_*` finding, `app_sites`, `sdk_sites`, libraries matched (names from the cited list only), scope, old and new tier, level, three reasons, seconds.
- India suite: report any status change (none expected; G2's wrapper keeps its gambling evidence).

## 8. Not in Lv3c

- No change to non-DEX findings, the questionnaire, gambling, loan or RBI logic.
- No library detection by code fingerprints (Lv8b), no data-flow (Lv8a), no native-library reading (Lv3d).
- The no-DEX verdict fix is not part of Lv3c (planned with the test-helper change in Lv3e).

## 9. Decisions after the build preflight (2026-11-22)

These answer the four questions Codex raised before implementation. They override anything earlier in this file that conflicts.

1. **Findings already at Noted.** The tier floor is Noted. An `sdk_code` finding that is already Noted (for example `dex_destination`, or `dex_webview` at its info tier) keeps Noted and gets the same title suffix " (in a known library)" and detail sentence. A `dex_webview` at its Likely-scam tier that becomes `sdk_code` drops to Suspicious, like any other finding (ad SDKs use WebView, so the wrapper pattern is weaker evidence); the separate gambling findings are unaffected.
2. **Partial walks.** "Only in a known library" may be claimed only when the instruction walk covered every class with code in every selected DEX file. If the walk is partial for any reason (budget, deadline, malformed method, unsupported opcode) no finding is downgraded: every `dex_*` record keeps its tier, its scope is `unknown`, and the counts still record the sites seen. The coverage row gives the reason.
3. **Loan and payment answers.** The downgrade is applied before the questionnaire answers are scored, so `loan_answer`, the deposit answer and the advance-fee answer use the level after the downgrade. An answer never lowers anything; it raises from the evidence that remains. Example: a file whose only warning is a library-only loader clue, with `loan_access = yes`, goes from Likely scam (today) to Suspicious (the answer alone). Every such change is listed in the before/after comparison.
4. **Deadline.** The DEX walk has its own clock: `SHIELD_APK_DEX_WALK_SECONDS`, default 15, same parsing rules as `SHIELD_APK_SCAN_SECONDS` (finite positive number, invalid values fall back to the default). It does not share the gambling-content clock, so gambling coverage is unchanged. Worst case is about 15 s + 30 s plus parsing, inside the 75 s browser wait for APK uploads. Expiry counts as a partial walk (rule 2 above).
