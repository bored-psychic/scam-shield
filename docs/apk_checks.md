# Static APK backend — 7 November 2026

The App file check uses Report schema `"6"`, `module="apps"`, `input="apk"`, and
`details.kind="app"`. It assesses APKs and supported bundles by their contents.

## Request contract

`POST /api/check?kind=apk`, `multipart/form-data`:

- One required `apk` file part, streamed into bounded memory.
- One optional `metadata` part containing a JSON object, at most 4,096 bytes.
  Allowed keys are `delivery_source`, `context`, `file_name`, `loan_access`,
  `deposit_to_play`, `advance_fee`, `hash_lookup`, `declared_type`, and
  `double_extension`.
  Source/context use the existing B1a literals. If either source/context or a
  filename is supplied, both source and context are required. The filename is
  optional, at most 255 characters, and only influences questionnaire cues.
- `declared_type` accepts `apk`, `xapk`, `apks`, `zip`, `pdf`, `jpg`,
  `jpeg`, `png`, `webp`, `doc`, `docx`, `xls`, `xlsx`, `ppt`, `pptx`,
  `txt`, `mp3`, `mp4`, `other`, or `none`. `double_extension` is a strict
  boolean. Both keys are optional for API callers. The browser includes them
  on every upload, derives them locally, and uses the fixed multipart
  filename `upload.apk` and MIME type `application/octet-stream`. It omits the original name and the questionnaire
  `file_name` field from file uploads.
- The three optional answers can be supplied alone or together without
  source/context. Values: `yes`, `no`, `not_sure`. `loan_access` question:
  **Did the app request your contacts, SMS or photos before approving a loan?**
  `deposit_to_play`: **Were you asked to deposit money to play, earn or withdraw?**
  `advance_fee`: **Were you asked to pay an advance or processing fee before receiving a loan?**
- Explicit nulls, unknown fields, duplicate parts and extra query parameters
  are rejected. Multipart filenames and MIME types are not identity evidence.
  Neither answers nor filenames belong in the URL or ordinary access logs.
  With explicit `hash_lookup: true`, the existing optional reputation check
  uses the uploaded file's SHA-256, including when the upload is a bundle.

Existing JSON `/api/check` requests retain their dispatch and validation rules.
JSON `kind="apk"` remains answer-only, with both existing answers required;
`loan_access`, `deposit_to_play` and `advance_fee` are optional. It rejects
`declared_type`, `double_extension`, and `hash_lookup`. App-only fields are
rejected for other kinds. The upload route never uses `live` or link expansion.

Uploads within the multipart contract return HTTP 200 with a Report. A
readable non-app file gives `cant_judge` with the reason “This file is not an
Android app, so the App file check cannot assess it.” Unreadable and over-budget
files retain the fixed `Could not read this file...` reason. Invalid metadata
keys or values return the fixed App HTTP 422 error without submitted values.

## Intake and parsing limits

| Bound | Limit |
|---|---:|
| Uploaded file | 100 MiB (104,857,600 bytes) |
| Entire multipart body | File cap + 64 KiB |
| Multipart header bytes | 8 KiB total |
| Boundary | 200 bytes |
| ZIP entries | 10,000 |
| ZIP central directory | 4 MiB, validated before constructing ZipInfo objects |
| Sum of declared uncompressed sizes | 250 MiB |
| Per-entry compression ratio | 200:1 above a 1 MiB small-entry allowance |
| `.apk` entries in an app bundle | 64 at depth 0 or 1. A larger bundle is refused. |
| Decompressed base APK | 100 MiB, the upload cap |
| Bundle nesting | One level. The selected base is analysed as an APK only. |
| Decompressed bytes for bundle unwrapping | Charged to the outer archive's 250 MiB cap |
| Bundle `manifest.json` | 64 KiB and JSON depth 8 |
| Manifest read | 2 MiB |
| v1 signature containers | At most 8, up to 1 MiB each |
| APK Signing Block | 2 MiB including both size fields and the magic |
| APK Signing Block ID–value pairs | 64 per block, including unknown IDs and padding |
| APK Signing Block signers | 10 per supported scheme |
| APK Signing Block certificates | 10 per signer |
| Lv3b signature and digest records | 16 each per signer; additional attributes 64 per signer |
| Lv3b signature verifications | 32 per file |
| Lv3b content digests | At most two algorithms (SHA-256, SHA-512), each computed once over the upload in 1 MiB chunks |
| Lv3b v1 `MANIFEST.MF` and `.SF` | 4 MiB each; 10,001 sections, 64 headers per section, 64 KiB per logical line |
| Lv3b v1 entry digests | 250 MiB actually inflated, 64 KiB of output per inflate call |
| Lv3b signature deadline | `SHIELD_APK_SIGNATURE_SECONDS`, default 5 s, on its own clock |
| Native library entries retained | 1,024 matching central-directory entries |
| Root DEX members | At most 8; 32 MiB each; 96 MiB total declared and actually inflated |
| DEX string IDs | 500,000 across all selected DEX files |
| Retained DEX string prefix | First 4 KiB of encoded input; remainder still validated |
| DEX string byte visits | 32 MiB across all files, including repeated offsets, ULEB bytes and terminators |
| DEX map entries | At most 128 per file |
| DEX type IDs / prototype IDs (each) | Previously 65,535 header entries per file. Lv3a allows 65,536 per table per file. |
| DEX method IDs / class definitions (each) | Previously bounded by member size. Lv3a reads up to 65,536 per table per file. |
| Resolved descriptor and method-name strings | Previously none retained by index. Lv3a retains up to 262,144 distinct indices cumulatively, counting each file separately. The existing string pass supplies their values. |
| Parameter and interface type lists | Previously unread. Lv3a allows 65,536 lists and 262,144 combined type indices per file. Shared lists are parsed once. |
| DEX classes with class data walked | 65,536 per DEX |
| DEX encoded methods walked | 262,144 per DEX |
| DEX instruction units | 64 Mi code units (128 MiB of instructions) across selected DEX files |
| DEX instruction units per method | 1 Mi code units |
| Kept DEX reference sites | 65,536 across selected DEX files |
| DEX ULEB128 | 5 bytes per value (existing rule, also used for class data) |
| DEX instruction-walk deadline | 15 seconds by default, independent of the bundled-content clock. A finite positive `SHIELD_APK_DEX_WALK_SECONDS` overrides it. |
| Binary XML strings / chunks / attributes / depth | 32,768 / 32,768 / 256 per element / 64 |
| Per pooled string | 8,192 UTF-16 code units; 32,768 encoded bytes |
| Aggregate decoded string-pool characters | 2,097,152 (including repeated offsets) |
| Local catalogue or RBI JSON | 1 MiB, at most 5,000 rows |

Only stored or deflated ZIPs are supported. Multi-volume ZIPs, ZIP64 directories,
encrypted entries, duplicate entry names, unsupported binary XML and invalid
lengths are refused. No extraction method is called. The scanner reads
`AndroidManifest.xml`, top-level `META-INF/*.RSA`, `*.DSA`, `*.EC`, and supported
root `classes.dex`, `classes2.dex`, ... members in memory. It also reads the resource table and selected bundled text within the content budgets. DEX analysis examines string tables, descriptor metadata and bounded instruction references. Bundled URLs are never opened.
No APK content is installed, executed, persisted, sent out or logged. Request
buffers are released after analysis; secure erasure of Python memory is not claimed.

The small standard-library binary XML reader obtains package, version name or
code, min/target SDK, literal label, requested permissions and relevant component
permission declarations. The resource reader can resolve dense default-configuration direct string labels. XML strings are bounded and display values use the
existing PII masker, with controls and bidi characters removed. Name masking is
limited to the existing masker; arbitrary personal names cannot be identified
reliably in app labels.

The DER reader locates issuer/serial signer certificates in PKCS#7 SignedData and
reads certificate metadata from APK Signing Block schemes v2, v3 and v3.1.
The scanner hashes each readable certificate using SHA-256 and shows
**Signer not readable here** when no certificate is readable.
Since Lv3b the check also verifies v1, v2, v3 and v3.1 signatures in memory (see
[Lv3b](#lv3b-apk-signature-verification)). A verified signature shows only that the
signed contents are unchanged; it does not identify the publisher.
An attacker can copy certificate bytes. Therefore this implementation never says
**Matches the known app**, even when the fingerprint matches. It says
`Certificate fingerprint matches the local catalogue; APK identity is not verified.`

## Signals and combination

All findings carry plain reasons. Requested access is not proof of access being
granted or of subsequent behaviour.

- A known package with differing readable certificate metadata: `likely_scam`.
  No stored signer or unreadable signer: comparison explicitly not performed.
- A label matching/containing a catalogue name, a label similarity of at least
  0.88, or package similarity of at least 0.90 within the same namespace:
  `suspicious`. Names are NFKC-normalised and compared as bounded strings.
  This is a new matcher: B1a had no copycat function to reuse. It does not cover
  every script-confusable spelling and may flag legitimate similarly named apps.
- SMS read/receive, accessibility declarations, overlay permission, device-admin
  declarations, package installation, and contacts plus SMS: `suspicious`.
- Contacts + SMS + call-log, storage/photos, camera or location: `suspicious`.
  With `loan`, `cash`, `credit`, `rupee`, `lend`, `udhaar` or `karz` in package or
  readable label: `likely_scam`. Copy states that this profile is a warning sign,
  **not proof of data theft**. Broad keywords can produce false positives.
- A loan keyword or the above permission profile with a package absent from a
  readable user-supplied RBI list: `suspicious`.

The strongest finding sets the level. Questionnaire findings are combined using
the maximum level. `loan_access=yes` raises that combined level by one step,
capped at `likely_scam`; `no` and `not_sure` do not lower it. An unreadable APK
always remains `cant_judge`, regardless of answers. A readable APK without
warning signals normally returns **No warning signs found**. The protected-code
and [Lv3e-2 missing-code rules](#lv3e-2-missing-app-code) turn an otherwise clean
result into **Can't judge**. Matches never waive warnings.

## Optional local lists

Expected RBI path: **`data/reference/rbi_digital_lending_apps.json`**. No file is
created or fetched. Only the fixed path is read; clients cannot select a path.
The file is a user-supplied transcription, not independently authenticated RBI
data. Format (the example is synthetic):

```json
{"version": 1, "apps": [{"package": "org.example.lender", "label": "Example Lender"}]}
```

Matches display exactly:
**Recognised: listed in RBI's directory of lending apps deployed by regulated entities.**
An uploaded package match is a fact only: copied package text does not verify
identity or signer, and never cancels a permission, catalogue, loan or
questionnaire warning. A label-only upload match retains its copied-label
explanation and cannot establish a package listing.

An absent, malformed, oversized or invalid list reports **RBI list not checked**
and analysis continues without a source stamp. Empty valid lists are checked
lists, not missing lists.

The optional sibling `rbi_digital_lending_apps.meta.json` is read only after
complete list validation, with a **4,096-byte cap** (one extra byte detects
oversize). The offline updater writes `built_utc` as
`YYYY-MM-DDTHH:MM:SS+00:00`. A valid calendar timestamp no later than the
current UTC time produces **Source: RBI directory, updated YYYY-MM-DD**.
Missing, unreadable, malformed, oversized or unusable metadata produces
**Source: RBI directory copy**. Other metadata text is never displayed; file
modification times are not used. This date is the local copy's build date,
not a claim that RBI published an update on that day. The source uses the
existing RBI Fact.source field; Report schema remains `6`.

The existing `src/shield/apps/catalog.json` remains empty and unmodified. The
upload-specific local reader accepts the same versioned envelope, with rows
`{"package": "org.example.app", "label": "Example App", "signers_sha256": []}`.
`signers_sha256` is optional; each value must be 64 hexadecimal characters.
Only user-supplied reference values belong here, never guessed identities.
Duplicate packages or malformed rows invalidate the entire list. Complete signer
sets must match exactly; key rotation/history is not resolved by this slice.
The App tab name lookup also checks this fixed RBI path using the same bounded
reader and complete-file validation as uploads. Typed lookup also reads D38's
names list, which includes directory entries without a Play Store package.
Name queries compare the normalised full names and brand prefixes before a colon
or spaced dash on both sides. Normalisation uses NFKC, case folding and
alphanumeric characters, bounded to 255 characters. Empty normalised labels
do not match. Supported Play Store strings are parsed locally for their package.
Substrings and fuzzy names do not match.

Typed lookup adds an `rbi` fact:

- Exact package match (including locally parsed supported store strings):
  the recognition line above and **No warning signs found**. No identity
  verification or exemption from other warnings is implied.
- Normalised name-only match: the recognition line and **Can't judge**,
  with **Confirm that the publisher name on the Play Store matches the lender
  before installing.** and **Entering the package name gives a stronger check
  than the app name alone.**
- Lending lookup miss with a valid names list (D38): **Likely scam**, a danger
  fact and the reason **Not found in RBI's directory of digital lending apps.**
  The check requires a whole-word lending cue in the parsed name or package.
- Other lookup misses on a valid copy: a neutral fact,
  **Not found in the supplied RBI copy. RBI's directory lists digital lending apps only; an unlisted loan app is a major warning sign.**
  The base result remains **Can't judge**. An absent or invalid names list
  disables the D38 raise while package and label checks can still use valid app rows.
- Absent or invalid list: **RBI list not checked** (status `skipped`).

Package comparison is exact and case-sensitive; package-shaped queries never
fall back to labels. D38 applies to typed lookup. Uploads use the package,
label and permission-profile rules above. Reports retain null
scores. The separate empty app catalogue still says **Not in our list yet**,
with source **This app is not in the list held on this device**. The limitation
explains that names can be copied and no file was analysed.

## Modified-app wording (typed lookup, 16 December 2026)

Cracked and modded app files are a well-known way malware is spread. The App tab
name lookup therefore warns when the typed name, package or supported Play Store
string contains such wording. It is a risk warning, not a scam verdict. The rule
is in `src/shield/apps/piracy.py`: static phrases only, with no list download,
network call or file read. **The App file check (uploads) does not use it.**

| Item | Value |
|---|---|
| Evidence ID | `apps.piracy_wording` (tag **Modified-app wording**, effect caution, source **Supplied lookup string**) |
| Reason | **The app name or package contains cracked or modified app wording.** |
| Detail | **Pirated, cracked or modified software is a common way malware is spread. Install apps only from the official app store. This wording is a warning sign, not proof that the app is harmful.** |
| Level | Can't judge or No warning signs found becomes **Suspicious**. It never gives Likely scam on its own and never lowers a level. |

The D38 lending rule and the D50 takedown list can still raise the same lookup to
**Likely scam**. A package listed in the RBI copy is also raised to Suspicious,
and keeps its directory fact. A match replaces the **Not in our list yet**
reason, as gambling wording does, so the result page does not offer its
lookup-miss buttons.

Matching uses whole words after NFKC and case folding, with camel case, digits,
punctuation and package segments split.

| Phrases | Effect of guide wording (`guide`, `guides`, `tutorial`, `tutorials`, `wiki`) |
|---|---|
| `mod apk`, `modapk`, `premium unlocked`, `unlimited coins`, `unlimited gems`, `free premium` | Still match |
| `modded`, `cracked`, `hack` | Do not match |

A phrase does not count when it shares a word with an allowed phrase. Other words
in the same string still count.

| Allowed phrases | Reason |
|---|---|
| `cracked screen`, `cracked glass` | Prank and screen-repair apps |
| `hack and slash`, `hack n slash`, `hack slash` | A game genre |
| `life hack`, `growth hack` | Everyday tips; a marketing term |
| `hack the box`, `hack club` | Security-learning and coding groups |
| `ethical hack`, `anti hack` | Security training and protection |
| `hack a thon`, `hack athon` | Split spellings of "hackathon" |
| `premium calculator` | Insurance premium calculators |
| `ad free premium`, `ads free premium` | An ordinary paid tier |

Limits:

- A cracked app often keeps the original name and package, so most cracked copies
  have no such wording. No match says nothing about the app.
- Other forms (`hacked`, `hacking`, `hacks`, `crack`, `mods`, `unlimited money`,
  run-together package words such as `premiumunlocked`) are not matched.
- An ordinary app can use one of these words in its own name and will be shown as
  Suspicious.
- The rule cannot tell which store an app came from.

The phrases and allowances have not been measured on real app names. Tests
(`tests/test_piracy_wording.py`) use synthetic strings only.

## Scope differences from older plans

The cooperative content-scan and DEX deadlines preserve partial analysis. Lv4a adds a separate wall-clock deadline from dispatch to the worker result. Multipart intake retains its file and body limits.

This explicit standard-library slice replaces the older D29 androguard design.
Archive and manifest parsing run in isolated workers by default. The in-process
debug mode relies on the structural budgets and cooperative deadlines. The
deployed empty v1 catalogue envelope has a documented upload-only row format.

Lv3b verifies that the signed contents are unchanged and that the signing key
matches the first certificate, but a certificate does not identify the publisher.
The requested verified-app line is intentionally withheld, and neither a
certificate match nor a verified signature produces an exemption or lowers a level. No real APK or malware
fixture is used. Synthetic tests establish supported parsing and policy cases,
not compatibility with all Android releases or real-world detection accuracy.
The product scope is English only (D31 and D32, reaffirmed 2026-11-23).

## Verification record

All tests used the existing `.venv`, no local listener and offline model hubs.
Shared environment for the focused suites:

```sh
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export TOKENIZERS_PARALLELISM=false SHIELD_LIVE_CHECKS=0 SHIELD_TEXT_DEVICE=cpu
export TLDEXTRACT_CACHE=''
```

Commands and observed results:

```sh
.venv/bin/python -m pytest -q tests/test_apk.py tests/test_apps.py tests/test_api.py tests/test_payments.py tests/test_contracts.py
# Default MuRIL: 382 passed, 1 warning in 182.54 s; exit 0.

SHIELD_TEXT_HEAD=baseline .venv/bin/python -m pytest -q tests/test_apk.py tests/test_apps.py tests/test_api.py tests/test_payments.py tests/test_contracts.py
# Baseline: 382 passed, 1 warning in 84.02 s; exit 0.

.venv/bin/python -m pytest -q tests/test_apk.py
# Final targeted recheck: 112 passed in 0.96 s; exit 0.
```

The default full run preceded the final APK-only wording correction: uploaded
reports must not inherit the answer-only sentence saying that no file contents
were examined. The final 112-test recheck includes that correction; the baseline
full run also includes it. Both full-run warnings are the existing joblib
physical-core detection fallback. No test was removed, weakened or skipped.
Earlier focused runs also exited 0; only the final coverage is tabulated here.

Golden snapshots were captured **before implementation** with the existing 69
`tests/tricky_inputs.py` inputs through the actual `/api/check` TestClient, under
both heads. The local runner is `/tmp/apk_golden.py`; snapshots are
`/tmp/apk_golden_muril.json` and `/tmp/apk_golden_baseline.json`. These contain
permitted test-fixture reports only and stay on this Mac. It compares the full
Report, excluding only `meta.ms`, with sockets and DNS calls blocked and counted.
The after checks ran after the final runtime changes:

```sh
.venv/bin/python /tmp/apk_golden.py after
# Default: 69 inputs, 0 differences, 0 network attempts; exit 0.
SHIELD_TEXT_HEAD=baseline .venv/bin/python /tmp/apk_golden.py after
# Baseline: 69 inputs, 0 differences, 0 network attempts; exit 0.
```

Each head covers 65 message and 4 bare-link inputs, including child link reports.
This is a scoped fixture comparison, **not** the older 5,728-input W6b validation
comparison. No source, schema or fact field was dropped from this comparison;
no list-freshness normalisation was necessary.

Synthetic APK tests cover binary XML in UTF-8/UTF-16, literal and resource labels,
ZIP and streaming bounds, malformed structures, certificate parsing/comparison,
permission and loan profiles, all RBI-list states, copycat names, monotonic
answers, generated copy and API errors. Guards block network/DNS calls,
`builtins.open`/`io.open` writes, low-level `os.open` writes and temporary-file
creation. They also assert that only permitted ZIP members are read. These are
Python-level checks after imports, not an operating-system sandbox audit.

`git diff --check` exited 0. Regex and AST scans found zero new network imports,
file-execution calls or extraction calls in the changed App/upload implementation.
The API's pre-existing network-module import remains unchanged. A metadata-only
Git diff check confirmed no tracked changes to message/link code, router, network
module, text preprocessing, PII code, configuration or models. Protected data was
never opened, listed or changed; no APK payload was written to disk.

This task changed exactly these paths (the working tree already had unrelated
tracked and untracked work, which was left in place):

- `src/shield/apps/apk.py`, `apk_format.py`, `context.py`, `engine.py`
- `src/shield/api/main.py`, `upload.py`
- `tests/test_apk.py`
- `docs/apk_checks.md`, `docs/app_checks_v1.md`, `docs/decisions/README.md`

The two existing documentation files received appended sections, preserving the
pre-existing edits. No instruction file, frontend file, dependency manifest,
model or data file was changed. No credits, installation, commit, merge, push,
local listener, agent or subagent was used. The session model was not switched.
A read-only `ps` diagnostic was denied by the sandbox (exit 1); it did not affect
the test runs. The implementation differences from the older plan and the
withheld verified-app claim are documented above.

## Name-lookup follow-up verification — 8 November 2026

The focused command, using the offline environment above:

```sh
.venv/bin/python -m pytest -q tests/test_apps.py tests/test_api.py tests/test_apk.py
# 340 passed, 1 warning in 102.82 s; exit 0.
SHIELD_TEXT_HEAD=baseline .venv/bin/python -m pytest -q tests/test_apps.py tests/test_api.py tests/test_apk.py
# 340 passed, 1 warning in 82.95 s; exit 0.
```

Both warnings are the existing joblib physical-core detection fallback. The new tests exercise the actual API,
exact labels/packages, NFKC/case/punctuation handling, near misses, empty labels,
missing/invalid/oversized/duplicate/over-row-limit lists, neutral effects and
unchanged levels. Frontend fixtures are checked against the engine using only a
synthetic temporary RBI copy.

Fresh before/after snapshots used `/tmp/name_rbi_golden.py`, adapted from the
existing runner above before implementation. Each head compared 69 inputs
(65 messages and 4 bare links), including complete child reports and excluding
only `meta.ms`: **0 differences, 0 network attempts, exit 0** for each head.

`cd frontend && npm test`: **750 passed in 15 files, exit 0**.
`npm run typecheck`: **exit 0**. Its first run exited 1 on a nullable fact value
in the new test; an explicit non-null assertion guard fixed it and both checks
were rerun successfully. A discovery search also exited 2 because it included a
nonexistent `tests/conftest.py`; the corrected search used the three actual
focused test files. No test was loosened, removed or skipped.

No browser/e2e listener was started under the no-network constraint; no e2e pass
is claimed. The session model could not be switched to the requested Sonnet.
Work stayed in one thread with no agents, network access, credits, commit or push.
Only the seven intended source/test/fixture/documentation files changed; existing
untracked workspace items were left alone. Protected data was never opened,
listed or changed, and no data or model file was edited.

## P1 verification — 8 November 2026

The P1 regression commands used the existing virtual environment:
```sh
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export TOKENIZERS_PARALLELISM=false SHIELD_LIVE_CHECKS=0 SHIELD_TEXT_DEVICE=cpu
export TLDEXTRACT_CACHE="$(mktemp -d)/tldextract"
.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apps.py tests/test_api.py tests/test_apk.py
# exit 0: 380 passed, 1 warning in 76.34 s
SHIELD_TEXT_HEAD=baseline .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apps.py tests/test_api.py tests/test_apk.py
# exit 0: 380 passed, 1 warning in 52.25 s
.venv/bin/python /tmp/name_rbi_golden.py after
SHIELD_TEXT_HEAD=baseline .venv/bin/python /tmp/name_rbi_golden.py after
# each exit 0: 69 inputs, 0 differences, 0 network attempts
cd frontend
npm test
# exit 0: 755 tests, 15 files
npm run build
# exit 0; existing large-chunk warning
git diff --check
# exit 0
```

Each backend/golden invocation received a fresh temporary TLD cache. The two
App test modules now respect an explicitly supplied cache instead of replacing
it with an empty string. The backend count increased from 340 to 380 per head;
Vitest increased from 750 to 755. Both backend runs retain the existing joblib
physical-core fallback warning. Targeted P1 tests initially passed 65 tests
(314 deselected), exit 0.

An initial `/tmp/apk_golden.py after` run exited 1: 69 inputs, 7 differences,
0 network attempts. The older reference differs from the newer documented
name-lookup reference in link-list ages and live-check settings. The newer
references were available and were not overwritten; both complete-report
comparisons passed without filtering fields beyond the runner's existing
`meta.ms` exclusion. No golden pass is claimed for the older reference.
An initial `npm run build` from the repository root exited 254 (no package.json);
the corrected frontend command above exited 0.

Stale expectations changed deliberately: typed package matches previously stayed
`cant_judge` with `Not in our list yet`; now they use `no_warning_signs` with
`No warning signs found`. Old listing-guarantee/out-of-date assertions now
check the exact recognition line and source stamp/fallback. Unchecked upload
fixtures now use exactly `RBI list not checked` and no RBI source. Name-only
levels, neutral fact effects, unlisted-loan detection, copied-label explanation,
warning evidence, questionnaire monotonicity and schema assertions remain.

P0 axe, contrast and tabs checks are **user-reported passes; counts unavailable**.
P1 browser checks are **NOT RUN**. Prajval should run:
```sh
cd ~/scam-project/frontend
node e2e/axe.mjs && node e2e/contrast.mjs && node e2e/tabs.mjs
```
Review App screens for name/package recognition, dated/fallback source text,
unchecked lists and warning uploads. Unit rendering tests do not establish
browser layout or accessibility acceptance. No later slice was started.

## L1a: bounded manifest structure — 8 November 2026

Prompt design: **ChatGPT**. This implements L1a only. Gambling, DEX/code-string
analysis, reputation, classifiers and the F1 frontend redesign remain outside
this slice. Report schema `6`, P1 recognition/source stamps, existing warning
IDs and questionnaire rules are preserved.

The reader now retains activities, aliases, services, receivers and providers;
component names, enabled/exported flags, permission guards (including provider
read/write guards), alias targets/icons; intent-filter actions, categories and
signed priority; application enabled, permission, icon/label presence and types,
debuggable, testOnly, usesCleartextTraffic and allowBackup; and typed min/target
SDK values. `allowBackup` is retained without inventing another warning.
No resource table or additional archive member is read.

Values retain their absent, literal string, numeric, boolean, null or unresolved
resource status. The raw string accompanying a compiled resource reference is
not treated as a resolved value. Resource labels never trigger the blank-label
case. Unresolved booleans and SDKs are not false or zero. Unknown launcher,
export or test-only configuration is explained through neutral evidence.

Every new finding has a fixed explanation that describes a warning sign rather
than proven behaviour. Subjects, arbitrary component names and component guard
strings are not displayed. INFO evidence has `effect=neutral` and never raises
the verdict. An INFO-only report retains `apps.apk_no_signals` and **No warning
signs found** as its first reason. All new findings also appear in existing
App details rows: informational explanations are included in neutral row values
because the current frontend hides neutral `why` fields. This makes findings
beyond the three-reason limit visible without changing frontend layout. Warning
rows carry the matching caution/danger effect and explanation. No F1 grouping
or new UI is introduced.

### H-ID to evidence-ID and tier mapping

All evidence IDs below have prefix `apps.`. INFO = neutral; SUSP = suspicious;
LIKELY = likely_scam. Strongest warning wins, even when RBI recognition is present.

| H | Detection and interpretation | Evidence suffix and tier |
|---|---|---|
| H1 | No enabled activity/alias with MAIN and LAUNCHER in the **same filter**. A background app can legitimately omit a launcher. | `no_launcher` INFO; with declared H7–H10, `hidden_sensitive` SUSP. Uncertain launchability instead uses `launcher_unknown` INFO and does not trigger hiding combinations. |
| H2 | Explicit literal label trimmed to zero/one character, or exact case/whitespace-normalised System Update, Google Services, Settings, Android System, Play Services. No substring matching. | `unusual_label` SUSP. Missing/null/resource label is not an explicitly blank literal. |
| H3 | REQUEST_DELETE_PACKAGES or QUERY_ALL_PACKAGES. | `package_management` INFO; with a declared accessibility service, `accessibility_packages` SUSP. |
| H4 | Known nonnegative numeric **declared target** below 23; absent, preview-name and unresolved target do not qualify. | `old_target_sdk` INFO; with the dangerous-permission set below, `old_target_dangerous` SUSP. |
| H5 | RECEIVE_BOOT_COMPLETED requested plus any service declaration, including disabled declarations. No service start-up is claimed. | `boot_service` INFO. Adds context; no automatic likely-scam escalation. |
| H6 | Disabled alias, alias without its own icon, or application missing icon/label metadata (including an explicitly empty icon). Alias icon omission may inherit a target/application icon. | `icon_label_metadata` INFO; no claim of an effectively iconless app. |
| H7 | Service explicitly guarded by BIND_ACCESSIBILITY_SERVICE. Existing permission-only/declaration signal is retained. | Existing `accessibility` SUSP; explicit service + SYSTEM_ALERT_WINDOW or READ_SMS adds `accessibility_sensitive` LIKELY. RECEIVE_SMS alone does not meet that combination. |
| H8 | Receiver explicitly guarded by BIND_DEVICE_ADMIN. Existing permission-only/declaration signal is retained. | Existing `device_admin` SUSP; receiver + established H1 adds `admin_hidden` LIKELY. |
| H9 | Service explicitly guarded by BIND_NOTIFICATION_LISTENER_SERVICE. | `notification_listener` SUSP; with any SMS permission listed below, `notification_sms` LIKELY. Notifications may expose verification messages; no observed OTP theft is claimed. |
| H10 | RECEIVE_SMS requested and an SMS_RECEIVED receiver filter with known priority >=999; alternatively SEND_SMS + READ_SMS. Action and priority must share a filter. | `sms_interception` SUSP. Existing `sms` remains SUSP for READ_SMS/RECEIVE_SMS, including priority 998. |
| H11 | Demonstrably enabled/exported component with no effective declared permission guard, considering application, alias-target and provider read/write inheritance. | `exported_unguarded` INFO; unresolved state/guard uses `export_unknown` INFO rather than an effective-export claim. |
| H12 | Known debuggable=true with absent/known-false testOnly. Does not infer developer intent. | `debuggable` INFO; unresolved testOnly uses `debug_configuration_unknown` INFO. |
| H13 | Exactly one supported subject CN equal, case-sensitively and without trimming, to Android Debug in a matched signer certificate. | `debug_certificate` SUSP; certificate metadata does not verify signature authenticity or publisher identity. |
| H14 | Known explicit usesCleartextTraffic=true. | `cleartext` INFO; no traffic is observed. |

H9's SMS set is READ_SMS, RECEIVE_SMS, SEND_SMS, RECEIVE_MMS and RECEIVE_WAP_PUSH.
H4's deliberately explicit dangerous-permission set is those five plus:
READ_CONTACTS, WRITE_CONTACTS, GET_ACCOUNTS, READ_CALENDAR, WRITE_CALENDAR,
READ_CALL_LOG, WRITE_CALL_LOG, PROCESS_OUTGOING_CALLS, READ_PHONE_STATE,
READ_PHONE_NUMBERS, CALL_PHONE, ANSWER_PHONE_CALLS, ACCEPT_HANDOVER,
ADD_VOICEMAIL, USE_SIP, CAMERA, RECORD_AUDIO, BODY_SENSORS,
BODY_SENSORS_BACKGROUND, ACTIVITY_RECOGNITION, ACCESS_FINE_LOCATION,
ACCESS_COARSE_LOCATION, ACCESS_BACKGROUND_LOCATION, READ_EXTERNAL_STORAGE,
WRITE_EXTERNAL_STORAGE, READ_MEDIA_IMAGES, READ_MEDIA_VIDEO, READ_MEDIA_AUDIO,
READ_MEDIA_VISUAL_USER_SELECTED, BLUETOOTH_SCAN, BLUETOOTH_CONNECT,
BLUETOOTH_ADVERTISE, NEARBY_WIFI_DEVICES and POST_NOTIFICATIONS.
This is a declaration heuristic across Android API generations, not a claim
that each permission exists or is granted on an old device. INTERNET, overlay
and package-management permissions do not independently satisfy H4.

### Conservative inheritance and uncertainty

Application and component enabled values combine; known false prevents an
effective-export claim. An alias requires a uniquely identifiable activity
target with known enabled state before this checker establishes launchability.
Missing/ambiguous/unresolved targets and disabled/uncertain target states are
reported as unknown rather than proof of hiding: this deliberately avoids
assuming every Android release handles aliases identically. A known disabled
alias cannot provide a launcher. Missing or unresolved component names cannot
establish effective launchability or export. A known launcher wins over other unknown ones.
H7–H10 detect **declarations**, even on disabled components, without claiming
that the capability is active or has been granted.

A component's nonempty literal permission is a guard. Explicit empty literal
permission removes the inherited guard; absent permission inherits application
permission. An alias with absent permission first inherits its target's guard.
Provider readPermission/writePermission override the general guard per
operation; H11 can fire when either operation is demonstrably unguarded.
Resource/null/unsupported guard values remain unknown. Other Android access
restrictions and code-level checks are not established by this reader.

Explicit exported booleans take precedence. For absent exported values,
activities/aliases/services/receivers without filters are not inferred exported;
with filters, export is inferred only with a known effective target below 31.
At target 31+ a missing explicit exported flag is left uncertain rather than
assuming the package can be installed. Providers default exported only at a
known effective target <=16. For export-default inference only, an absent target
may use a known min SDK; an unresolved target never falls back. Missing both
SDK values, or a negative SDK value, stays unknown rather than being assigned a
numeric zero/default.
This is supported metadata parsing, not Android installability validation.

### DER and retention budgets

Existing archive, byte, chunk, string, per-element attribute and depth limits
remain unchanged. The additions apply across the entire manifest/upload:

| Added bound | Limit |
|---|---:|
| Retained components (all five kinds combined) | 1,024 |
| Retained intent filters (all components combined) | 2,048 |
| Actions + categories (including duplicate declarations) | 8,192 |
| DER node visits (including repeated fixed-depth parsing, across every signature container) | 8,192 |
| DER cumulative input bytes visited (including repeated layers, across every signature container) | 16 MiB |
| Subject attributes per examined signer subject | 64 |
| Bytes per examined subject CN | 1,024 |

Existing DER bounds remain 256 children per parsed level, 16 certificates and
8 signer records per container, at most 8 containers of 1 MiB each; DER uses
fixed-depth traversal and no recursive descent. Only certificates selected by
the existing issuer+serial matching logic have their subject CN examined.
Supported CN encodings: UTF8String, PrintableString, IA5String, BMPString and
UniversalString, decoded strictly. Duplicate CNs (even identical), malformed or
unsupported subjects do not trigger H13. Issuer CN, unrelated certificate CN,
signature payload text and arbitrary archive bytes are never H13 evidence.
An unreadable signature container invalidates the complete signer set and
withholds H13, preserving the existing signer-not-readable fallback. A malformed
manifest/ZIP or **new DER/retention budget exhaustion** returns the existing
fixed Can't-judge report; questionnaire answers cannot change that report.
This distinguishes unreadable certificate metadata from an unreadable APK,
preserving the existing signature fallback tests.

Manifest parsing is a single chunk traversal. Policy makes a fixed number of
bounded component/filter passes and builds one activity index for alias lookup;
there are no repeated whole-manifest scans. Retained values refer to the bounded
string pool; counters include duplicate declarations so sets cannot bypass limits.
Synthetic tests exercise actual component/filter/action limits, structural
limits and exact/shared DER work boundaries.

### Intentional expectation changes

- `tests/test_apk.py::test_readable[True/False]`: previously one reason and one
  neutral no-signals evidence item. The unchanged minimal synthetic manifest
  has no launcher and no application icon, so it now also has H1/H6 INFO
  evidence and detail rows. It keeps No warning signs found and every original
  identity, SDK, signer, RBI and schema assertion.
- The four existing frontend APK fixtures are regenerated from the same builders.
  `apk-no-warning` gains H1/H6 INFO and retains its level; `apk-suspicious`
  retains its SMS warning/level and gains INFO; `apk-likely` retains its loan
  profile and questionnaire warnings/level and gains INFO; `apk-unreadable`
  is unchanged. No declared capability was removed to preserve a verdict.
- The unchanged old device-admin receiver fixture in `test_component_permissions`
  previously returned Suspicious. Its receiver plus absent launcher now returns
  Likely scam with explicit H1/H8 combination evidence; its original ID check
  remains, and new H8 tier tests assert the stronger result.
- New combinations can strengthen an existing warning: declared accessibility
  plus overlay/READ_SMS, admin receiver plus established H1, notification
  listener plus SMS become Likely scam. Existing isolated warning IDs retain
  their original suspicious meaning. These combinations have new evidence IDs.

### L1a verification and handoff

Final commands used the existing virtual environment, offline hubs and a fresh
TLD cache **for each invocation**:

```sh
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export TOKENIZERS_PARALLELISM=false SHIELD_LIVE_CHECKS=0 SHIELD_TEXT_DEVICE=cpu
TLDEXTRACT_CACHE="$(mktemp -d)/tldextract" .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apps.py tests/test_api.py tests/test_apk.py tests/test_apk_l1a.py
# exit 0: 656 passed, 1 warning, 65.98 s
SHIELD_TEXT_HEAD=baseline TLDEXTRACT_CACHE="$(mktemp -d)/tldextract" .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apps.py tests/test_api.py tests/test_apk.py tests/test_apk_l1a.py
# exit 0: 656 passed, 1 warning, 45.40 s
TLDEXTRACT_CACHE="$(mktemp -d)/tldextract" .venv/bin/python /tmp/name_rbi_golden.py after
SHIELD_TEXT_HEAD=baseline TLDEXTRACT_CACHE="$(mktemp -d)/tldextract" .venv/bin/python /tmp/name_rbi_golden.py after
# each exit 0: 69 inputs, 0 differences, 0 network attempts
cd frontend
npm test
# exit 0: 755 tests in 15 files
npm run build
# exit 0: TypeScript + Vite, 493 modules; existing large-chunk warning
git diff --check
# exit 0
```

Backend counts increased from P1's 380 to 656 per head (+276); no decrease,
skip or test removal. Frontend counts stay 755. Both backend warnings are the
existing joblib physical-core fallback. The initial APK-only run exited 1 on
the two superseded exact-reason assertions (2 failed, 149 passed); it is not
counted as a passing run. Corrected and intermediate passing checks, final
commands and starting/ending state are recorded in the current worklog.
Golden references were available and never overwritten. Final fixture
reproduction matched all four Report fixtures without writing output.

The seven untouched starting P1 files were verified byte-for-byte against the
recorded starting diff. All five overlapping tracked files contain only intended
L1a additions relative to that start. Git metadata confirms no forbidden-path
changes; runtime source review and synthetic API guards cover no new network,
execution, extraction or upload-content writes. These are Python-level checks,
not a claim of operating-system isolation. No private data was inspected.

**L1a browser checks: NOT RUN.** P1 browser checks are user-reported passes,
counts unavailable, distinct from L1a. Prajval should run:

```sh
cd ~/scam-project/frontend
npm run build && node e2e/axe.mjs && node e2e/contrast.mjs && node e2e/tabs.mjs
```

Review the neutral information rows and long details with strong combinations
on phone/desktop in both themes. Unit rendering tests do not establish browser
layout, accessibility or contrast acceptance. No later slice was begun.

Suggested staging after review (not executed). Shared files contain uncommitted
P1 edits, so select intended L1a hunks or deliberately include P1; review the
staged diff before the commit:

```sh
cd ~/scam-project
git add -p src/shield/apps/apk.py tests/test_apk.py frontend/src/lib/__fixtures__/apk.json docs/apk_checks.md docs/decisions/README.md
git add src/shield/apps/apk_format.py src/shield/apps/manifest_signals.py tests/test_apk_l1a.py frontend/src/lib/apk.test.tsx docs/handoff/apk_scan_worklog.md
git diff --cached --check
git diff --cached
git commit -m "L1a: parse bounded manifest structure and explain H1-H14"
```

Starting and ending HEAD: `bc9c317438fd7b4c328c68830113320f60d11f24`.
No stage or commit was executed. **do NOT merge or push**.

## L1b: gambling wording and optional money-request answers — 8 November 2026

G1 checks a supplied app name/package (including the package parsed from supported
Play Store syntax) or an uploaded manifest's literal label/package. No link is
opened. `gambling_terms.py` is a small, data-only module shipped with the Python
package; it avoids a new runtime file read or dependency. Matching normalises
NFKC/case, separates camel case, digits and punctuation, and checks complete
tokens/phrases. Inputs are capped at 8,192 characters before normalisation.
Phrases stay within one input; the rummy-plus-money combination may span label
and package. Code strings, resources and arbitrary filenames are not searched.

| Plan signal | Evidence ID | Behaviour |
|---|---|---|
| G1 | `apps.gambling_keywords` | Suspicious for betting/bet, satta, matka, teen patti, colour/color prediction, casino, jackpot, lottery, aviator, crash game, or rummy with cash/earn. |
| G2 | Not implemented in L1b | Requires the later DEX/payment-intent or tiny-code evidence from L2. INTERNET alone does not establish a wrapper. |
| G3 | `apps.deposit_answer` | `deposit_to_play=yes` raises the combined level one step, capped at Likely scam. |
| G4 | `apps.gambling_source` | G1 plus supplied `whatsapp`, `telegram` or `external_link` source raises Suspicious to Likely scam. |
| L-extra | `apps.advance_fee_answer` | `advance_fee=yes` raises the combined level one step, capped at Likely scam. |

Both new answers accept `yes`, `no`, `not_sure`, or omission. Explicit nulls and
other values remain fixed 422 errors. Each yes is applied **once after** the
strongest manifest/questionnaire finding, together with the existing loan-access
escalation. No, not-sure and omission add no warning and never lower a result.
Unreadable uploads still return the exact fixed Can't-judge report regardless
of answers. The Report stays schema 6 with no score or new response fields.

`telegram` is a new delivery-source literal in the existing answer envelope.
It has the same questionnaire delivery warning as WhatsApp. A generic `message`
source keeps its existing Suspicious warning but does not independently trigger
G4; G4 uses only the three sources explicitly specified above. A source alone
does not invent gambling evidence. File-only uploads still need no questionnaire.
JSON answer-only requests still require the existing source and context fields.

Keyword-only results are at most Suspicious. A coincidental match such as an
ordinary app named Aviator can therefore be a false positive. Rummy alone is
deliberately insufficient: `Rummy Culture book app` and `Rummy Rules` do not match
without cash/earn; `Rummy Cash` does match, at Suspicious only. Alphabet, Beta,
Better, Betty and Crash Reporter are tested near-misses. This is a transparent
wording heuristic, not verified gambling behaviour, malware detection or a legal
determination. Resource labels remain unresolved. Obfuscated words, unlisted
translations and arbitrary lower-case compound words may not match.

An RBI package/name match remains a directory fact and never removes G1/G4 or
answer warnings. A recognised package with G1 no longer includes the contradictory
neutral evidence title “No warning signs found”; its directory fact remains.
Existing loan-permission profiles, H1–H14 and parser budgets are unchanged.

The handoff's gaming-law/commencement statement was not used in product copy.
Both available web-search routes returned HTTP 401 (`token_revoked`), so this
session could not verify it against an official source. Verify the current Act,
commencement notification and rules before adding any legal sentence later.

Frontend work in this slice is limited to client types and multipart transport
for the optional fields, plus tests. **Visible deposit/advance-fee controls,
the Telegram option and grouped findings remain F1**, as scheduled in the
handoff. There are no new translations or layout changes in L1b.

The old exhaustive questionnaire test retains every prior assertion and adds
Telegram to its independent risky-source expectation: its 108 cases grow to 126.
No tests are removed, skipped or weakened. `tests/test_apk_l1b.py` adds synthetic
keyword/near-miss cases, all 64 combinations of optional answers across benign,
suspicious, likely and unreadable uploads, JSON/multipart validation, RBI
non-exemption, source combinations, code-member read guards and schema checks.

L1b verification: focused APK suites **854 passed** (exit 0); complete focused
backend suites **1,101 passed on each head** (exit 0), up from 656 (+445).
Frontend **758 tests** in 15 files and production build passed (exit 0).
The existing 69-input message/link golden comparison passed on each head with
**0 differences and 0 network attempts**; reference files were not overwritten.
`git diff --check` and tracked-scope/import reviews passed. Existing joblib
physical-core fallback and Vite large-chunk warnings remain.

Browser gates are **not passed**: `node e2e/axe.mjs` exited 1 before starting an
audit because the sandbox refused `listen` on 127.0.0.1:4179 (EPERM, 0 audits).
Contrast and tabs were not run under that same restriction. Run in Terminal:

```sh
cd ~/scam-project/frontend
node e2e/axe.mjs && node e2e/contrast.mjs && node e2e/tabs.mjs
```

The full command/exit/count record is in `docs/handoff/apk_scan_worklog.md`.
L1b is uncommitted; HEAD remains `5d552d9`. Nothing was staged, merged or pushed.

## L2a: bounded DEX string-table reader — 8 November 2026

**2026-11-24 status note.** This section preserves the 8 November build record.
The gambling and loan changes from L1b and the DEX reader from L2a were
committed in `09c29ed` on 9 November.

The reader follows the [AOSP DEX format](https://source.android.com/docs/core/runtime/dex-format)
for standalone little-endian versions 035, 037, 038, 039 and 040. The newer 041
container layout, compact DEX and byte-swapped formats are explicitly unsupported
and return Can't judge. It reads headers, map metadata and Modified UTF-8 string
items; it does not decode instructions or establish method calls.

The existing `read_apk` pair remains unchanged: its Manifest now carries an
in-memory `StringHits` summary for the next slice. It contains file/string/class
counts, a truncated-string count and a fixed vocabulary of marker counts.
Markers such as SmsManager are counted once per string entry. At most three
example labels are selected from that same canonical vocabulary. No raw string,
URL, phone, UPI ID, token, key or arbitrary excerpt is retained in the summary,
Report or log. L2a adds **no behaviour verdict rules**. L2b will interpret the
marker combinations; all existing manifest/questionnaire rules remain.

The Report stays schema 6. Uploads with selected DEX files gain one neutral
statistics fact describing files/strings examined and capped prefixes. Fixed
scope wording now mentions string-table analysis, including in the four
regenerated synthetic frontend fixtures. Their labels, verdicts, evidence and
other fields are unchanged; only their scope note changed.

### Bounds and failure behaviour

- Only exact root names `classes.dex` and `classesN.dex` for N >= 2 are selected.
  Names with leading zeros, `classes1.dex`, nested/traversal names and suffixes
  are ignored. At most eight selected files; gaps in numbering are allowed.
- Directory preflight enforces 32 MiB per DEX and 96 MiB total. The inflater
  independently enforces actual output limits in chunks of at most 64 KiB.
  It checks local-header/central-directory agreement, compressed extents,
  complete deflate termination, trailing data, exact inflated size and CRC.
  It deliberately reads compressed memory ranges instead of relying on
  ZipExtFile, which may stop at a false declared uncompressed length.
- Header sizes, endian tag, standalone file size, size/offset pairs, table
  widths, alignment and non-overlap are checked. Map items are bounded,
  ordered, unique by type and checked against the header where applicable.
  String offsets/terminators must stay inside the mapped string-data section.
  ID order need not equal physical string-data order.
- Up to 500,000 string IDs are processed across the entire upload. A separate
  32 MiB work counter covers ULEB bytes, string bytes and terminators, including
  every repeated visit to shared/overlapping offsets. Work exhaustion rejects
  the upload, even when the directory and file-size budgets would permit it.
- Only a 4 KiB encoded prefix is retained for matching. Oversized strings are
  truncated rather than rejected, while their remainder is still decoded and
  length-validated in small chunks. The five-byte ULEB32 length and UTF-16 unit
  count are checked. Encoded NULs and surrogate code units are supported;
  malformed sequences and ordinary four-byte UTF-8 are rejected.
- Regexes are precompiled fixed literal alternatives and fixed character-boundary
  tests. Inputs are capped and no user-provided pattern is compiled.

Any selected DEX failure returns the same fixed unreadable-APK Can't-judge Report;
partial hits are discarded and affirmative questionnaire answers cannot override
it. An APK without selected DEX files retains its existing manifest-only result.
Header hash/checksum authentication, full DEX/Android installability validation,
resource resolution, dynamic analysis, process isolation and a hard wall-clock
watchdog are outside this reader. ZIP CRC checks are integrity checks, not proof
of identity. No real-APK detection accuracy is claimed.

### Synthetic tests and intentional contract updates

`tests/dex_helpers.py` builds only header/table/map/string bytes in memory;
there are no executable instructions or installable APKs. The new test suite
covers supported/unsupported formats, UTF-16/MUTF-8 boundaries, table/map bounds,
truncation, shared count/work/byte budgets, multidex, directory-size lies,
inflate termination/CRC, privacy, fixed errors and no network/disk writes/
extraction/subprocesses. The original safety tests retain their assertions but
now use readable synthetic DEX bytes instead of arbitrary garbage where a
readable APK is required. The original ignored-malformed-DEX case is retained
and now explicitly expects Can't judge, alongside the readable case. Asset,
resource and traversal payloads remain ignored.

The handoff's 32/96 MiB, 500,000-string and 4 KiB-prefix proposals are adopted;
the 32 MiB repeated-work and 128-map-item limits are additional protective
budgets. No dependency, network path, hash lookup, classifier, packing verdict,
L2b rule or F1 UI control is added. Earlier L1b edits are preserved and remain
uncommitted together with L2a.

An added 64 KiB boundary regression exposed a buffered-output case in zlib:
the compressed input could be consumed while one output byte remained buffered.
The reader now drains empty-input decompression with the same output/aggregate
limits, then requires EOF. The boundary test is retained. Unsupported encryption,
patching and masked-header flags are rejected even when a local header agrees
with the directory. The final focused APK run passed 1,003 tests, including all
149 new DEX cases. Earlier runs that failed the newly added boundary case are
not counted as passing gates; the worklog records both the failures and reruns.

Final L2a gates: complete focused backend **1,250 passed per head** (exit 0;
default 70.56 s, baseline 48.31 s), versus L1b's 1,101 (+149). Frontend **758
passed** in 15 files and production build passed (exit 0). The 69-input
message/link comparison passed on both heads with **0 differences and 0 network
attempts**, using unchanged references. Fixture/test preservation, scope/import
reviews and git diff --check passed. Existing joblib/Vite warnings remain.

Browser acceptance remains pending: axe exited 1 before any audit because the
sandbox refused its listener on 127.0.0.1:4179 (EPERM, 0 audits); contrast/tabs
were not run under the same restriction. Run the Terminal command above.
L1b and L2a remain uncommitted; no stage/commit/merge/push was performed.

## L2b and F1: code clues, visibility and usable controls

The supported DEX prefixes now contribute fixed marker combinations. No URL is
fetched and no code is disassembled or run. All explanations say that the clues
are warning signs rather than proof of behaviour.

| Plan ID | Evidence ID | Tier and required context |
|---|---|---|
| D1 | apps.dex_telegram | Suspicious for a bot endpoint; Likely scam with SMS/contact permissions. |
| D2 | apps.dex_destination | INFO for an IP-literal URL or hand-written shortener; Suspicious with D1 or H10. |
| D3 | apps.dex_loading | Suspicious for dynamic loaders, or path/native loaders paired with storage-path clues. |
| D4 | apps.dex_sms | Likely scam only with H10 and SMS API strings. |
| D5 | apps.dex_clipboard_upi | Suspicious for clipboard plus UPI strings. |
| D6 | apps.dex_accessibility_overlay | Likely scam for declared accessibility plus service/event/overlay strings. |
| D7 | apps.dex_control | Suspicious for enumeration/component-control strings, or device-policy plus lock/wipe strings. |
| D8 | apps.dex_shell | Suspicious for root/shell strings or Runtime plus exec strings. |
| D9 / G2 | apps.dex_webview | INFO for 1–3 declared classes, INTERNET only, WebView/loadUrl and an HTTPS URL; Likely scam with gambling wording. |
| D10 | apps.dex_contacts_network | Suspicious for contacts/network-client strings in a loan-style app; Likely scam with the invasive loan profile. |
| Z1 | apps.packed_library | INFO for a verified exact library basename in the directory. |
| Z2 | apps.packed_assets | INFO for <=3 classes, >=1 MiB opaque .dat/.bin entries, and opaque size >=4 times DEX size. |

Shortener matching uses the 36 hand-written entries only, independently of the
list merged at runtime by the Link engine. IPv4/IPv6 URLs are parsed as text;
hosts and private strings are discarded. Z1 recognises libjiagu.so,
libmobisec.so, libDexHelper.so and libprotectClass.so, verified as filename facts
against [APKiD's source](https://github.com/rednaga/APKiD/blob/master/apkid/rules/apk/packers.yara).
No YARA rules are copied, installed or run. The handoff's libexec.so example was
not verified in that source and is not asserted. A filename alone does not
identify a packer or establish malware.

A protected-looking file with no warning remains **Can't judge**, with the
explicit code-visibility explanation. Any Suspicious/Likely scam finding remains
at its existing or higher tier. The result summary distinguishes protected code
from an unreadable file. Directory-only clues never read the opaque member.

The App UI now exposes the two optional money-request questions and Telegram,
omits unanswered fields and preserves drafts across modes. Six existing-style
groups show all App evidence: Identity, Access requested, Hiding and persistence,
Data leaving the device, Gambling or loan signs, Source of the file. Other tabs
retain their original reasons rendering. Detail text is at least 14 px, group
headings 16 px, with no new animation or theme changes. New synthetic fixtures
cover gambling, hidden, protected and code-string results. The exact A15 console
422 allowance remains unchanged; additional errors still fail.

## L2c: optional VirusTotal hash report

This feature is **off by default**, file-upload only, and opt-in per selected
file/check. Choosing a different file or clearing the result resets consent.
Only the SHA-256 is sent; the file, answers, names and extracted strings are
never submitted. The UI states the provider and payload; a result that attempted
a hash lookup does not claim the whole check stayed on the device.

Runtime prerequisites are three environment variables:

- SHIELD_HASH_LOOKUP_ENABLED=1
- SHIELD_HASH_LIVE_APPROVED=1 (set only after the user's first-live-call approval)
- SHIELD_HASH_API_KEY (server environment only; never paste a key into a report)

The per-upload metadata flag is the strict boolean hash_lookup=true. It is
rejected on JSON answer-only checks and on other kinds. No flag means no call.
A missing server prerequisite, local rate limit, timeout, invalid response, 429
or other provider failure adds “Reputation lookup not available” and leaves the
static findings intact. Unknown hashes and reports without detections never
lower a level or provide a reassuring verdict. A matching report with a positive
malicious count raises Likely scam; this is attributed to the provider, not a
claim of observed execution.

Only GET to the exact www.virustotal.com/api/v3/files/<64 lowercase hex> path is
allowed by the separate apk_hash kind in core/net.py. No query parameters,
redirects, uploads or other endpoints/methods are accepted. Response size is
capped at 256,000 bytes and timeout at two seconds. There are no retries or stored
hash caches. In-memory per-process throttles permit at most four requests per
rolling minute and 500 per rolling 24 hours; provider/account limits remain
independent. Unit tests use MockTransport only; no live provider call has run.

Provider references checked for this student/non-commercial use:
[API restrictions](https://docs.virustotal.com/reference/public-vs-premium-api)
and [file report by hash](https://docs.virustotal.com/reference/file-info).
The public API documents 4 requests/minute and 500/day, and excludes commercial
products/services and non-contributing business workflows. This implementation
does not upload files to gain quota and does not select a paid API.

## Lv5b permission-profile model

The optional local model uses the designated A LightGBM 4.7.0 bundle and the
166-bit permission recipe v2.1. The owner override selects the cutoff locked
on A validation at the registered 5% operating point (`-0.41229120681306813`).
The loader checks the model digests and requires an exact match between the
override's cutoff and the metadata at the named operating point. The override
records the strict OD15 gate's FAIL result. A genuine PASS record uses the
locked best-F1 cutoff. The model files are local and git-ignored:
`models/apk/permission_model_v2.lgbm.txt`, `.meta.json` and `.accept.json`.

To install the current owner override or replace an earlier record, run:

```sh
cd /Users/kiyo/scam-lv5b
PYTHONPATH=src /Users/kiyo/scam-project/.venv/bin/python scripts/apk_lv5b_install.py \
  --from /Users/kiyo/scam-lv5a3/models/apk/lv5 --to models/apk \
  --operating-point '5%' --replace
```

The installer verifies the frozen model and metadata hashes, then prints the
selected operating point and cutoff. Its default operating point is `5%`.

Set `SHIELD_APK_MODEL=0` to disable the model. Any value of
`SHIELD_APK_CLASSIFIER` other than `1` also disables it. Both default to enabled.
A missing or rejected bundle, more than 4,096 distinct permission names, or
fewer than two set recipe bits cause the model to abstain. A flagged profile
adds `apps.permission_profile` at Suspicious at most. An assessed profile adds
the existing `permission_model` fact. The Report shows neither raw scores nor
the threshold.

The independent `apps.permission_flood` rule raises a manifest with more than
4,096 distinct permission names to at least Suspicious. Repeated declarations
count once. The rule runs regardless of model availability or settings.

## Historical L3 permission-only classifier

The user explicitly approved UCI's pre-extracted TUNADROMD CSV (CC BY 4.0) and
local training. The approved archive contained one CSV and no APKs. It was fetched
through a separate, exact-host/path training-data kind in core/net.py. The
approval environment switch is set only for that download command. No family
messages, frozen real set or malware binaries were accessed or transferred.

The source has 4,465 rows: one entirely blank row is dropped; the 4,464 labelled
rows contain 3,565 label-1 and 899 label-0 records. Exact permission/label
features collapse to 482 pairs across 479 permission profiles, including three
conflicting profiles. All records of a profile stay in one split. API features
and five ambiguous permission namespaces are excluded, leaving 209 aligned
requested-permission features. At least two aligned permissions are required
before the model is assessed. Missing, disabled or malformed JSON models add no
model signal. Runtime JSON loading is bounded and never unpickles or executes
model content.

Logistic regression, hyperparameter selection and operating threshold use
training/validation only. On the profile-weighted held-out partition, ROC AUC is
0.868 (95% group-bootstrap interval 0.744–0.964), average precision 0.751
(0.529–0.915), recall 0.323 and false-positive rate 0.0177. The AP-minus-prior
lower confidence bound is positive; the model passes its stated trivial-baseline
gate. These are global public-data results, not Indian loan/betting/KYC-scam
accuracy, and family separation cannot be established without family IDs.

L3 added apps.permission_profile at Suspicious at most. Local historical
artifacts are models/apk/permission_classifier_v1.json and its
.meta.json; the source CSV and provenance are under data/reference/apk_classifier/.
The reproducible trainer refuses to overwrite an existing evaluation; the
held-out partition was scored once for this report. A metadata arithmetic
correction (three conflicting profiles, 3,982 duplicates) did not retrain/rescore.
See reports/apk_classifier_v1.md for the complete report and attribution.

## Synthetic rehearsal files

scripts/make_demo_apk.py --out <new directory> writes five harmless,
non-installable ZIP fixtures (no executable instructions): benign, loan-style,
gambling wrapper, hidden-accessibility and protected-looking. Output uses
exclusive creation and cannot overwrite an existing file. All five were checked
with the real local engine and produced the expected levels. No real malware
is needed for the rehearsal.

Paper/demo wording: “Signal-based static analysis; not validated on live malware;
no code is executed; the optional reputation lookup sends only a file hash.”

On a fresh checkout with the committed evaluation report but no ignored model,
run the approved fetch helper, then:

```sh
.venv/bin/python scripts/train_apk_classifier.py --rebuild-model-only
```

This checks the source fingerprint and feature recipe, fits training rows only,
and uses the recorded threshold. It does not select hyperparameters, rescore
validation/held-out rows or replace the evaluation report. A temporary rebuild
was verified to match the shipped model JSON exactly.

The former sandbox browser restriction was resolved for this completion run by
using approved elevated execution for local mocked audits. Accessibility passed
124 audits with zero violations; contrast passed all 3,158 measured text elements
in both themes. These include the new controls and code/packing result groups.
There are no live backend/provider calls in the browser mocks. First live hash
lookup is still unapproved/unrun; that is separate from local browser acceptance.

## Completion verification

Final combined gates passed: **1,349 backend tests per text head**, **771 frontend
tests** in 16 files, and production build. Both 69-input message/link comparisons
have **zero differences and zero network attempts**. Browser runs completed with
local-listener permission: **124 axe audits, zero violations**; **3,158/3,158**
contrast measurements; **612/612** tab/layout/keyboard/file-flow checks. A15's
exact one-422 allowance remains enforced. Synthetic mobile control/result views
were inspected, and all five rehearsal files matched their expected real-engine
verdicts. Current worklog entries supersede the historical NOT RUN records.

All feature code and local evaluation are complete. The optional **first live
VirusTotal call remains unrun**: no key is configured and the approval/enablement
flags remain off. This requires the user's local environment setup and explicit
approval; it is not covered by the mocked network/browser passes. Nothing was
staged, committed, merged or pushed.

Public feature-data reproduction, only with the user's dataset approval:

```sh
SHIELD_APK_DATA_DOWNLOAD_APPROVED=1 .venv/bin/python scripts/fetch_apk_features.py
.venv/bin/python scripts/train_apk_classifier.py --rebuild-model-only
```

## Clean upload and results presentation — 9 November 2026

The App file form allows file-only submission. Optional questions and hash-reputation consent are grouped under Optional information, closed by default. The existing source/purpose pairing rule remains; an incomplete pair is identified in the disclosure summary. Hash consent remains explicit, starts off and resets when the selected file changes. Mode navigation is kept in one row rather than duplicated below the form.

APK results show verdict, findings and advice directly. The complete facts sheet (including permissions, SDK versions, certificate metadata and DEX counts) and its full scope note remain available under Technical details, closed by default. Any actual off-device hash disclosure stays visible outside that section. Other report types retain their existing presentation. This change does not improve gambling detection or change any verdict.

## Automatic gambling-content assessment — 9 November 2026

Uploaded APKs now receive a separate gambling-content assessment. It uses fixed phrase families in bounded DEX strings, package/literal or supported resolved app labels, the global resource value string pool and bundled text throughout the archive. Text is neither rendered nor executed; URLs remain text. Generic payment wording alone does not classify an app as gambling.

Possible gambling clues require betting/game wording. Strong clues require specific game and deposit/winnings-withdrawal phrases within the same bounded text window in resources or bundled text. DEX strings alone remain possible because library/example provenance is uncertain. Disclaimer/news/review/free-chip/virtual-coin phrases suppress a matching window. These conservative heuristics are not calibrated probabilities, behavioural confirmation or a fraud determination; embedded advertising can still create false positives. Repetition does not escalate confidence. The existing security tier is not changed by the new assessment.

Resource support resolves standard dense, direct-string entries for the default configuration only. Sparse, offset16, compact, alias and unresolved configurations are reported as partial. Resolved names are displayed and considered by this new assessment; they do not grant catalogue/RBI recognition. Existing bounded ZIP validation is reused, including local/central agreement, CRC and complete decompression. The limits table below covers bundled text. Resource traversal retains its 4,096-chunk limit and existing string-pool bounds (32,768 strings, 8,192 UTF-16 units per string, 2 MiB cumulative text). Existing DEX budgets and the 100 MiB upload cap remain in force. Findings already obtained remain available. Runtime/remote content is always outside coverage.

The schema-6 fact keys gambling_assessment, gambling_coverage and gambling_clue_* feed a compact Gambling check card. Full technical facts remain expandable. Unreadable APKs report that gambling content could not be assessed. Raw APK text, URLs, tokens and payment identifiers are not added to the report or logs. The new parser has work/size bounds; it does not add process isolation or a hard wall-clock kill.

### Rummy app-name clue correction — 9 November 2026

A literal/resolved app label or package containing the whole word rummy now contributes a weak name clue: Rummy-related app name; real-money play is unconfirmed. This yields Possible gambling clues without changing the security tier. It cannot establish strong evidence alone. Book/review/rules/tutorial/guide/scorekeeper names and the existing exclusion phrases suppress this weak clue; incidental DEX strings do not qualify as app names. Identity clues use their own small collector so exhausting a bundled-text budget does not suppress a resolved name.

## Level 1 (Lv1a)

Read resources.arsc first for default label resolution, then JavaScript and HTML, then other candidates in directory order. Exclude directories, lib/ and META-INF/ contents, and known binary extensions (images, media, fonts, native libraries, DEX, ARSC, BIN, DAT, ZIP, JAR and APK). Sniff at most 4 KiB of decompressed output. Accept strict UTF-8 with optional BOM or BOM-marked UTF-16, allowing a character to cross the prefix boundary. A failed sniff counts as binary. For accepted members, finish validating the stream, size, headers and CRC before collecting clues. Decode and examine text in bounded overlapping windows. Schema 6 coverage reports scanned and identified text members, binary skips, pending classifications and any budget, deadline or decode failure. The resource table and the separate DEX pass are outside the text-member count.

APK loan wording uses the App lookup vocabulary after NFKC, camel-case and letter tokenisation. A cashback brand can still contain the whole word “cash”. The APK RBI check compares packages only.

For label/package comparison, dots delimit package segments. Both names drop tokens shorter than three letters and the tokens com, org, net, in, co, app, apps, android, mobile and www. A shared word or a word contained in a word on the other side counts as a match. Only readable labels are assessed.

A mismatch is Noted. Gambling wording or a qualifying rummy label adds a Suspicious gambling-disguise finding. Only loan, loans, lend, lender, lenders, lending, udhaar or karz in the label adds a Suspicious loan-disguise finding. A weak rummy name alone is Noted and uses the content scanner’s educational and context exclusions. Identity and category findings take precedence within their effect when choosing three reasons.

| Bound | Limit |
|---|---|
| Identity token inputs | Two names, each capped at 8,192 input characters before normalization by the shared tokenizer. Package syntax is ASCII with a 255-character limit. |
| Identity comparisons | At most one containment comparison in both directions for each retained label/package token pair. At most 85 package tokens of three or more letters fit in a valid package. |


| Limit | Before | Lv1a |
|---|---|---|
| Bundled members | 64 selections including resources | All text candidates within the 10,000-entry archive limit |
| Text member | 256 KiB | Remaining archive budget |
| Actual output for resource and text scan | 24 MiB | 250 MiB, including binary sniff output |
| Resource table | 16 MiB | 16 MiB, read first |
| Collector work | 100,000 additions and 8 MiB of characters | 250 MiB of input characters per collector, with overlap charged once |
| Individual string | First 8,192 characters per collector call | Whole supported string in 768-character windows every 512 characters |
| Content deadline | None | 30 s by default, configurable with a finite positive SHIELD_APK_SCAN_SECONDS |
| Browser POST timeout | 30 s for all check requests | 75 s for multipart APK, 30 s for other checks |

Archive admission retains the 250 MiB declared total and the existing ratio check (200:1 with a 1 MiB floor). Archive-level rejection reports an unknown eligible count.

### Lv1a-F6 gambling content reasons

The following evidence IDs map to `gambling_real_money` and use the source label “Supported APK content”. The first matching row applies. Each phrase must survive the existing exclusions in its own window.

| Evidence ID | Tier | Qualifying sources |
|---|---|---|
| `apps.gambling_content` | Suspicious, priority reason | Both betting and deposit or winnings-withdrawal wording occur in bundled or resource text. Each phrase can come from a different file, window or source. |
| `apps.gambling_content_partial` | Noted | Betting wording occurs in bundled or resource text. Deposit or withdrawal wording has no qualifying app-text source. |
| `apps.gambling_code_strings` | Noted | Betting wording occurs in DEX strings and has no qualifying app-text source. Bundled libraries can supply these strings. |

Label and package hits are handled by the identity rules. The Gambling check card still requires both phrases in one qualifying window for Strong gambling clues. The message-service and direct-link escalation still requires gambling name keywords. Content alone reaches Suspicious at most.

## Level 1 (Lv1b)

Every finding the APK check makes is held first as an `EvidenceRecord` (`src/shield/apps/evidence.py`) with a threat category from `src/shield/apps/threat_labels.py` (or none, which is supporting information), a tier, a fixed source and a coverage status. The Report's evidence and reasons are built from the records. Nothing new is serialised: schema 6, every title, detail, tag, effect and source string, the level logic and the order of evidence are unchanged. `analyse_apk()` returns the Report, the records and the coverage rows; `check_apk()` returns its Report. The category table and the id mapping are in `docs/plans/apk_levels.md` section 3.1; the full id table with file and line is in `docs/plans/apk_lv1b_design.md` section 2.

Record fields at Lv1b: `id`, `category`, `tier` (info, suspicious, likely), `source` (manifest, certificate, dex_strings, resources, bundled_text, archive_layout, answers, rbi_list, catalogue, model, hash_reputation), `title`, `detail`, `tag`, `effect`, `shown_source` (today's free-text source string, kept byte for byte), `scope` (always `unknown` until Lv3c), `coverage` and `counts` (integer pairs only). A record holds fixed copy and integers, never text taken from the file. Construction validates the id, the tier against the effect, the category against the mapping and the source against the ids it may have. An id with no mapping raises `UnknownEvidenceId`; `tests/test_apk_lv1b.py` L2 compares every id literal in `apk.py`, `manifest_signals.py`, `behaviour_signals.py` and `engine.py` with the mapping, so a new unmapped id fails a test before it can reach a user. `dex_webview` has a category only at its Likely tier (gambling wording).

**Later record additions.** Lv3c adds the `app_code`, `sdk_code` and `unreferenced` scopes for attributed DEX findings. Lv3b (`ae27c9c`) adds the `signature` source for `apps.signature_invalid`. See the [current record format](plans/apk_levels.md#32-evidence-record).

Category summary: `threat_labels.categories_found(records)` returns each category that has at least one Suspicious or Likely record, once, in the fixed category order. Noted records never count. It is computed and tested in Lv1b (`ApkAnalysis.categories`) and shown in Lv1c.

### Coverage rows

Coverage rows use `complete`, `partial` or `not_assessed`. A row marked `complete` means the reader finished its supported work within budget.

| Part | Complete | Partial | Not assessed | Counts |
|---|---|---|---|---|
| `manifest` | otherwise | a manifest-unknown evidence id fired (`launcher_unknown`, `export_unknown`, `debug_configuration_unknown`), or the minimum or target SDK is an unresolved resource or null | never on a readable file | components, permissions |
| `certificate` | at least one readable certificate from v1, v2, v3 or v3.1 and no partial reason | malformed or over-budget APK Signing Block, or readable Signing Block certificates with an unreadable v1 signer set | no readable hash and no partial reason | unique certificates |
| `dex_strings` | otherwise, including zero DEX files | a string was limited to its 4 KiB prefix | never on a readable file | files, strings, truncated |
| `resources` | `resources.arsc` read in full (`Clues.resource_status`) | the table failed, hit a limit or had an unsupported encoding | no `resources.arsc` | tables |
| `bundled_text` | otherwise, including zero text candidates | a text member failed after classification, or members stayed unclassified (failure before classification, time limit or budget) | never on a readable file | binary, eligible, scanned, unclassified |
| `native_libraries` | all matching directory entries recorded, including zero matches | the 1,024-entry listing cap omitted a match | unreadable file | ABIs, distinct basenames, files, total declared uncompressed bytes |
| `signature_verification` | deciding schemes checked | at least one scheme unchecked, or verification stopped or unsupported | no signature | see [Lv3b](#lv3b-apk-signature-verification) |
| `dex_structure` | bounded descriptor and instruction reads completed | budget, deadline, malformed data or unsupported opcode | structure unavailable | see Lv3a and Lv3c |

An unreadable file has `not_assessed` rows, with a partial `dex_structure` row when a DEX failure supplies a reason. A readable file with no DEX files has a zero DEX-string file count. Since Lv3e-2, its two DEX coverage rows are `not_assessed`. A readable file with no native libraries has a zero count for that entry. "No warning signs found" requires manifest and DEX coverage of `complete` or `partial`. Each record carries the coverage of its source, or `complete` for answers, local lists, catalogue, model, hash report and archive-directory findings. The resource-table row uses `Clues.resource_status`. The content scan is partial when resource, bundled text, DEX string or label resolution coverage is partial. A file with no warning signs has no `code_not_visible` record.

### Lv1b verification (2026-11-22)

| Check | Result |
|---|---|
| `tests/test_apk_lv1b.py` (L1 to L17; 138 cases) | 138 passed |
| The eleven gate modules, default head and `SHIELD_TEXT_HEAD=baseline` | 1,736 passed each (1,598 before + 138 new) |
| Every APK Report produced by the ten existing modules, before and after the change | 1,733 reports, 0 different (two parametrized cases whose test id embeds a zip timestamp were paired by report hash) |
| Golden W1 replay with a socket-attempt counter, both heads | 5,733 inputs each, 0 router and 0 Report differences, 0 network attempts |
| The two owner files | Level, ordered evidence ids, reasons and Report JSON identical to before |
| Two mutations of the new code (resource status always `complete`; `dex_webview` category at every tier) | caught by the new tests, then reverted |

The categories of the two owner files come from SDK-common DEX strings in part (`dex_loading`, `dex_shell`, live-check finding F2), which is why Lv1c withholds or weakens DEX-only categories.

## Recipe v2 (Lv2b, 22 November 2026)

**Original Lv2b recipe.** See the Level 2 benchmark below for the current revision.

`src/shield/apps/features_v2.py` lists the features that both the KronoDroid real-device tables and our parser provide: 160 requested standard permissions (`android.permission.<column>` in the manifest's requested permissions, exact and case-sensitive), as 0 / 1 in a fixed order, with a recipe version (`v2`) and hash over the ordered list and both definitions. `extract_v2(manifest)` reads only the parsed permission set, is bounded, does no I/O and returns zeros for anything unreadable (zeros mean "none seen", not "observed absent"). It is **not wired into the app**: no verdict, signal or Report changes. Left out: the 289 run-time columns, VirusTotal fields, dates, sizes, hashes, package, label and family, permission summary and intent-filter counts, the `Activities` / `NrServices` counts (their definition cannot be matched to our parser) and six permission columns whose namespace the released bare names do not prove. The released tables have no SDK-level column. Numbers, the column-by-column table and the overlap with slice L3 (114 shared, 46 only in v2, 95 only in L3) are in `reports/kronodroid_schema_v1.md`.

Reproduce (the data stays in git-ignored `data/reference/apk_kronodroid/`; download only with the owner's approval, decision O3):

```sh
SHIELD_APK_DATA_DOWNLOAD_APPROVED=1 .venv/bin/python scripts/fetch_apk_features.py --source kronodroid_real_v1
.venv/bin/python scripts/kronodroid_schema.py
```

Citation (research use): Guerra-Manzanares, Bahsi and Nõmm, *KronoDroid: Time-based Hybrid-featured Dataset for Effective Android Malware Detection and Characterization*, Computers & Security 110, 102399 (2021). Data from the KronoDroid repository, revision `c6ec342167bc449967a802824d068900ac8120c5`. No commercial use without a new review.

### Level 2 benchmark

Lv2c freezes the KronoDroid family and time memberships and reserves the family final holdout globally for Lv7b. It updates the research-only recipe to v2.1 with 166 requested permissions by adding the six columns with documented namespaces. See the [recipe digest](plans/apk_benchmark_prereg_v1.md#population-and-recipe) and the [Level 5 acceptance rule](plans/apk_benchmark_prereg_v1.md#level-5-evaluation-and-acceptance).

## India fixture suite

The [Lv2d suite report](../reports/apk_india_suite_v1.md) compares the policy level with the current verdict for 21 synthetic, non-installable files. Tests pin the current level, Lv1b categories and evidence IDs. After Lv3e-2, there are 19 passes, one known limit and one gap.

## Lv3a DEX structure

`analyse_apk().dex_structure` counts defined classes by the first two package segments, counts those inside and outside the manifest package's first two segments, and totals the method IDs. Its reference map records the return and parameter descriptors for each matching row, including overloads. The fixed class-and-name list and Android reference pages are in `src/shield/apps/framework_apis.py` (version 1). A contacts query also requires a ContactsContract type, including a nested type, in the same DEX.

Each existing DEX finding carries two internal integer counts. `string_hits` sums the occurrence counts of its marker vocabulary. A single string can contribute several different markers. `method_refs` counts matching method-ID rows across completed files, including overloads and matches in separate files. The Telegram and destination groups have only string evidence. A method ID identifies a declared method. It supplies neither an invocation count nor the calling class.

**Referencing classes: not determinable in Lv3a.** Class data lists the methods defined by each class. The reader does not follow code offsets. Namespace totals therefore describe defined classes only, and finding scope remains unknown. [Android DEX class data](https://source.android.com/docs/core/runtime/dex-format#class-data-item)

The internal `dex_structure` coverage row is complete when all selected members pass descriptor inspection. An invalid table, index, required string or exhausted budget gives partial coverage. Only whole, successfully parsed members contribute counts. An absent DEX or an archive rejected before DEX assessment gives `not_assessed`. Existing string findings and schema-6 Report construction retain their previous policy. The no-DEX verdict experiment is recorded in BUGS.md.

## Lv3c DEX source attribution

The reader uses each class's encoded methods to locate its instructions. It walks instructions in order and counts framework invokes and constant-string references that support DEX findings. Both normal and jumbo string indices are checked against their tables. Switch and array payloads are skipped as data. Custom invokes contribute a count only. The walk resolves neither control flow nor runtime behaviour. See the [DEX instruction table](https://source.android.com/docs/core/runtime/dalvik-bytecode) and [instruction formats](https://source.android.com/docs/core/runtime/instruction-formats).

Every DEX finding carries the additional internal integer counts `app_sites`, `sdk_sites` and `sdk_libraries`. A complete walk sets `app_code` when any supporting site is outside the cited library namespaces, `sdk_code` when all sites are in a listed namespace, and `unreferenced` when there are zero sites. The SDK catalogue matches whole package prefixes, with the longest match winning. Unknown and obfuscated namespaces count as app code. A namespace match cannot establish which party wrote the code. [SDK catalogue](../src/shield/apps/sdk_namespaces.json)

An SDK finding stays visible and drops one tier, with a floor of Noted. Evidence and the technical fact name the libraries using the catalogue's fixed names. The category summary uses the resulting tiers. Loan, deposit and advance-fee answers raise the level from the already adjusted evidence. The Report schema remains `"6"`.

A partial instruction walk retains observed counts and sets every DEX finding's scope to `unknown` at its original tier. The internal `dex_structure` row records `budget`, `deadline`, `malformed` or `unsupported_opcode`. An invalid instruction stops its method. Exhausting a walk budget stops the instruction pass. The bundled-content scan has its own deadline. [Lv3c design and owner decisions](plans/apk_lv3c_design.md)

The public Report's limitations note still describes the earlier string-table scanner. The Lv3c comparison preserves that copy for byte stability.

## Lv3d Certificate metadata and native libraries

The ZIP reader validates the End of Central Directory and supplies the central-directory offset. Lv3d checks the APK Signing Block footer, both little-endian sizes and each nested field boundary. It reads certificate sequences for v2 (`0x7109871a`), v3 (`0xf05368c0`) and v3.1 (`0x1b93ad61`). Other IDs, including padding and source stamps, are skipped by their bounded lengths. The DER reader shares its existing node, byte and subject budgets across v1 and the Signing Block. [Android APK Signature Scheme v2](https://source.android.com/docs/security/features/apksigning/v2), [v3](https://source.android.com/docs/security/features/apksigning/v3)

**Certificate SHA-256** lists one row per unique fingerprint with its schemes in parentheses. The catalogue compares the merged fingerprint set. The existing exact Android Debug subject check applies to each readable Signing Block certificate. A malformed or over-budget block contributes zero fingerprints and no debug finding, and the certificate row is partial with reason `malformed` or `budget`. Readable v1 metadata can still contribute. Since Lv3b the `signature_verification` row reports the signature outcome (see [Lv3b](#lv3b-apk-signature-verification)); Lv3d metadata, its budgets and its outputs are unchanged.

The native library listing retains basenames and declared uncompressed sizes for `lib/<abi>/<name>.so` from the ZIP directory. Coverage counts files, processor types, distinct basenames and total declared uncompressed bytes for the entries retained. The neutral **Native libraries** fact shows file and processor-type counts with recognized Android ABI names. Unrecognized ABI directories are grouped by count. Zero entries are shown as **None**. The existing packer check continues to scan central-directory basenames in all paths, including entries past the listing cap. Native library payloads are outside the read.

Report schema remains `"6"`. This slice adds native library metadata and extends the certificate fact. Default resource handling follows Lv1a; the plan records the Lv3d scope in section 14.

## Lv3e-1 App bundles and disguised app files

The picker accepts files up to 100 MiB regardless of extension. A ZIP with a
root `AndroidManifest.xml` takes the APK path. Otherwise, a bounded ZIP with
one or more `.apk` entries at depth 0 or 1 takes the bundle path. The base is
selected in this order:

1. `base.apk`, `base-master.apk`, or `splits/base-master.apk`, in that order.
2. A root `manifest.json` whose `split_apks` list names an eligible entry in
   `file` on an item with `id: "base"`.
3. The only eligible APK entry, if there is exactly one.

The bounded member reader checks the local and central headers, CRC, and actual
inflated size of the selected base and any bundle manifest it reads. The base
gets the normal APK analysis budgets. The **App bundle** fact counts parts,
including configuration splits with a `config.` basename prefix and data
files. Directory entries and the root bundle manifest are excluded from the
part count. The internal `bundle` coverage row describes the directory
listing. Split APKs and data entries are never decompressed for analysis.

For an APK or bundle, a document, image or media extension or a documented
double extension produces the Suspicious `apps.disguised_name` finding
(`phishing_impersonation`). `zip`, `other`, and `none` produce
`apps.unexpected_name`, a Noted finding. The Report uses fixed type words and
counts. A bundle with no identifiable base has a separate reason explaining
what could be checked. A disguise warning can make that result Suspicious. The
optional reputation check uses only the outer upload hash when requested.
See [the Lv3e-1 design and owner decisions](plans/apk_lv3e1_design.md).

## Lv3e-2 Missing app code

A readable APK without a supported root `classes*.dex` member receives
**Can't judge** if it would otherwise receive No warning signs found. The
reason is “This file contains no app code to inspect, so the absence of warning
signs cannot be confirmed.” Suspicious and Likely scam retain their levels
and include that reason as Noted information. The protected-code rule takes
precedence when it supplies the Can't judge reason.

For a bundle, this rule uses the selected base APK. Both `dex_strings` and
`dex_structure` coverage are `not_assessed` when no DEX member is present.
A minimal readable DEX member with zero strings is assessed normally. The
Report schema remains `"6"`.

## Lv1c category summary and coverage

Built 2026-11-23 from the owner-approved copy (`docs/plans/apk_lv1c_copy.md`). Report schema stays `"6"`; no level, reason or
evidence changes (field-level diff of 2,115 Reports from the section 12 modules, before and after: only the additions below).

- **Category facts.** At Suspicious and Likely scam, one fact per category in `threat_labels.categories_found()` order:
  `category_<id>`, label = the approved category name, value = "Based on {sources}." (the record origins, in a fixed order) or,
  when every raising record of the category comes from DEX strings, one of four weaker sentences chosen by the Lv3c scope
  (`app_code` > `unknown` > `sdk_code` > `unreferenced`). Effect danger when the category has a Likely record, else caution.
  A raised Report with no category gets `category_none` (the fallback line). Also on the failed-read path (disguised name, hash
  report). An origin with no approved phrase raises (`apk_summary.phrases_of`).
- **Coverage facts.** Readable files only: eight `coverage_<part>` facts in `evidence.PARTS` order without `bundle`, neutral,
  status `skipped` for a part that was not assessed. Values are fixed templates filled with integer counts. A file with no code
  files says so for both DEX parts.
- **Permission order.** The `permissions` fact lists the permissions named in the condition behind the shown reasons first, then
  those behind other Suspicious or Likely findings, then the rest alphabetically (`apk.PERMISSIONS_BEHIND`, `apk.permission_order`).
  Only the order changes.
- **Small print.** `apk.LIMITATION` was the approved 808-character note (v1 and Signing Block certificate details, the bounded
  invoke / const-string instruction reading, native library listing, bundles; the signature is not verified). Lv3b replaced its
  signature sentence with two sentences (916 characters, `NOTE-3B` in `docs/plans/apk_lv3b_design.md` section 10).
- **Frontend.** The App file result uses layout D (`AppFileLayout.tsx`): verdict, App file block (first three permissions and
  "+N more"), Why; then a tablist "What it shows", "What was read", "Permissions (N)", "About this check". A file with no code at
  Can't judge has its own headline (V-NOCODE). `apk.json` is regenerated by `frontend/scripts/dump_apk_fixture.py` and locked by
  `tests/test_apk_lv1c.py`.

## Lv4a App file worker pool

Multipart App file checks use two spawned processes by default. The workers
start on the first valid upload request and stop at API shutdown. The API
validates multipart metadata, passes the bytes and options over a pipe and
rebuilds the schema-6 Report from the worker response. Upload bytes remain in
memory. Hash lookup keeps its existing opt-in and uses `net.py` in the worker.

| Environment variable | Default | Meaning |
|---|---:|---|
| `SHIELD_APK_WORKERS` | 2 | Process count. Use `0` for in-process analysis. |
| `SHIELD_APK_QUEUE` | 4 | Maximum waiting jobs. Workers take these in arrival order. |
| `SHIELD_APK_WORKER_TIMEOUT` | 60 | Seconds from dispatch. |
| `SHIELD_APK_WORKER_MEMORY_MB` | 1536 | Peak resident memory per worker, in MiB. |

An invalid setting uses its default and logs the variable name once. Workers
sample peak resident memory every 100 ms. Linux also caps address space at the
configured limit plus 512 MiB, subject to stricter host limits. A failed worker
is replaced, and the file gets a single attempt. The API sends `terminate` and
uses `kill` if the process is still alive after two seconds.

| Outcome | HTTP 200, Can't judge reason |
|---|---|
| Timeout | The file could not be analysed in time. |
| Memory limit | The file needed more memory than the check allows. |
| Worker or pipe failure | The file could not be analysed. |
| Full queue | The App file check is busy. Please try again in a moment. |

`SHIELD_DEV_ENDPOINTS=1` enables `GET /api/dev/apk-pool`. It shows integer
counts for started and finished jobs, each of the four failure outcomes,
worker restarts and the current live pool size. The endpoint otherwise returns
404. Existing API and APK tests default to in-process analysis so their
monkeypatches still apply. The Lv4a tests use real worker processes.

### Lv4b client-disconnect cancellation

Lv4b is committed as `dfc052d` and merged into `apk-levels` in `4bc5daf`. The [worklog](handoff/apk_scan_worklog.md#lv4b-client-disconnect-cancellation-build-history) records the build checks and the owner’s post-merge verification, including cancellation when a real browser tab closed during a scan.

Design: [Lv4b design](plans/apk_lv4b_design.md). After the upload body is read, the API watches the connection with one
task. When the client goes (a closed or reloaded tab, or the page's own 75 s limit, which closes the API socket through the
Vite proxy), the API cancels the job's result future. That is the pool's only cancel signal; the pool never cancels a
future itself.

- **Waiting job:** removed from the queue at once, its bytes released, never dispatched; no worker is touched, and the
  freed place admits the next upload.
- **Running job:** its worker is retired exactly as after a timeout (`terminate`, `kill` after 2 s) and replaced. No job
  gets a second run.
- **Same moment:** a result that exists wins. The handler sends a done Report even if it also saw the disconnect, and a
  complete worker reply keeps its worker even if the cancellation arrived at the same time.
- **The answer to a client that has gone** is HTTP 499 with an empty body (OD3). No Report is built for it, and uvicorn
  never writes it. A disconnect during the upload also gets the 499 instead of the unreadable Report. Every client that is
  still connected gets HTTP 200 with a Report, as in Lv4a.
- **In-process mode** (`SHIELD_APK_WORKERS=0`) has no cancellation: a thread cannot be stopped, so the Report is computed
  and dropped by the server.
- Nothing inside the analysis changed: the Lv3b 5 s signature deadline, the 15 s DEX walk, the 30 s content scan and the
  60 s hard limit are as before. Cancellation is a process kill.

`GET /api/dev/apk-pool` gains `cancelled_waiting` (no worker time spent) and `cancelled_running` (a worker was replaced),
so it has ten integer keys. With no job in flight, `started` equals the finished, timed-out, memory, crashed and
cancelled-running counts together, and every submitted job is counted once as busy, started or cancelled while waiting.

**MemoryError (OD2).** A `MemoryError` raised while parsing (signature step included) or in the optional hash lookup is
no longer turned into the unreadable Report or "Reputation lookup not available". It leaves `check_apk`, the worker takes
its memory exit, and the user gets the memory Report ("The file needed more memory than the check allows."), counted as
`memory_killed`. In in-process mode the API returns the same Report bytes. A `MemoryError` in the API process itself (in
`pool.submit` or while waiting for the result) is the API's failure, not the file's, so it gets the crash Report ("The
file could not be analysed."), like any other error there. A `MemoryError` inside `net.request` still reads as
"Reputation lookup not available" (shared rule 8 module, unchanged).

**Development page (OD1 A).** `frontend/dev.html` (`frontend/src/dev/`) shows the ten counters at
`http://127.0.0.1:5173/dev.html` with `./run.sh`. It is served by the Vite dev server only: `vite build` builds
`index.html` alone, so the built app has no development page, and nothing in the app links to it. It sends one GET to
`/api/dev/apk-pool` on load and one per Refresh (no timer, 5 s timeout) and shows integers only. Without
`SHIELD_DEV_ENDPOINTS=1` it says the development endpoints are off. Users still see only the busy Report; no counter
reaches the user UI, the Report or `/api/health`.

## Lv3b APK signature verification

`src/shield/apps/apk_signature.py` verifies APK signatures statically and in memory, inside the Lv4a worker, straight after
the Lv3d certificate metadata and before the DEX pass (`apk_format.read_open_apk`). Nothing is installed, run, extracted,
written or sent. Design: [Lv3b design](plans/apk_lv3b_design.md). Specifications:
[v2](https://source.android.com/docs/security/features/apksigning/v2),
[v3](https://source.android.com/docs/security/features/apksigning/v3), the JAR file specification and RFC 5652.

**Which scheme decides.** If the APK Signing Block holds a v2, v3 or v3.1 pair, those schemes decide and v1 is not checked
(Android 7.0 and later). v1 decides only when no such pair exists. A damaged or oversized block footer is not supported.

**Outcomes.**

| Outcome | When | Level | Shown |
|---|---|---|---|
| Verified | every deciding scheme verified, or one verified and the others unsupported | unchanged | Signature check line only (`COV-SIG-V`, with `COV-SIG-X` for an unchecked scheme and `COV-SIG-S1` / `-S2` for a stripped one) |
| Does not verify | the structure parses cleanly and a signature or digest provably fails (F1-F7) | at least Likely scam | evidence `apps.signature_invalid`, always the first reason; Signature check `COV-SIG-F` |
| Signature scheme not supported here | anything unparseable, truncated, over a limit, past the deadline, or outside the supported set | unchanged | Signature check `COV-SIG-U` with the reason |
| No signature | no `.SF` and no v2 / v3 / v3.1 pair | unchanged | Signature check `COV-SIG-N` |

Only four kinds of check give "does not verify": a signature fails over its signed data (F1 block, F4 v1); a digest
differs after the signature that covers it verified (F2 block content, F5 messageDigest, F6 `.SF` against `MANIFEST.MF`,
F7 entry digest); the first certificate's key differs from the signing key (F3); or a v1 entry outside `META-INF/` is not
listed in both `MANIFEST.MF` and the `.SF` (F7). A failure counts only when nothing in the deciding set was malformed and no
budget or deadline stopped the check; a stop discards any failure seen before it. Every other exception is "not supported"
(`malformed`); `MemoryError` propagates (since Lv4b through `analyse_apk` to the worker's memory exit).

**Supported set.** Block algorithms `0x0101`-`0x0104` (RSA PSS and PKCS#1 v1.5 with SHA-256 / SHA-512), `0x0201`, `0x0202`
(ECDSA) and `0x0301` (DSA); verity ids are skipped. Keys: RSA 1,024-8,192 bits with an odd exponent 3 <= e < 2^64; EC P-256,
P-384, P-521 (named curves); DSA (1024, 160), (2048, 224), (2048, 256), (3072, 256). v1: one signer, detached PKCS#7 with one
SignerInfo of version 1, SHA-1 / SHA-256 / SHA-384 / SHA-512 with RSA PKCS#1 v1.5, ECDSA or DSA. Not verified: v3
proof-of-rotation lineage, v3.1 stripping protection, the source stamp, v4 and verity digests, more than one v1 signer,
certificate chains, dates and revocation.

**Dependency.** `cryptography==50.0.2` (owner decision O4; pip also installed `cffi==2.1.1` and `pycparser==3.12`). It is used
only in `apk_signature.py`, to load public keys (`load_der_public_key`) and verify RSA, ECDSA and DSA signatures; every
content, chunk, manifest and `.SF` digest uses `hashlib`. `tests/test_apk_lv3b.py` B27 enforces the import and attribute
allowlist with an AST check. If the package cannot be imported, one stderr line names it and every signature is not
supported.

**What changed in the Report.** Schema stays `"6"` and the fact keys are unchanged. `details.note` is the 916-character
NOTE-3B on every App file Report. The `coverage_signature_verification` value states the outcome; the three
`coverage_certificate` values lost "The signature was not verified."; the `signer` fact's `why` is `CERTIFICATE_NOTE_VERIFIED`
or `CERTIFICATE_NOTE_FAILED` for the two decided outcomes. A verified signature never lowers a level, adds no reassuring
effect and does not change the catalogue comparison.
