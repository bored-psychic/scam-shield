# W6b B1a backend v1 — B2a acceptance record

Backend status: **READY**. Final scope passed; gate result is recorded below.

This release implements independent offline App lookup and a no-upload
questionnaire. Report schema remains **"6"**. The catalog contains zero entries.
B2a frontend work is separate; B1b/B2b completion and upload functionality are
not dependencies. No upload/parser/worker functionality was introduced.

## API contract

| POST /api/check | Inputs | Result |
|---|---|---|
| `kind="app"` | Required nonblank `text`, at most 512 characters: name, package, supported Play Store syntax or other string | Always `cant_judge`, exact reason and catalog fact **Not in our list yet** |
| `kind="apk"` | Required `delivery_source` and `context`; optional `file_name` (strict string, <=255), or legacy `text` filename alias (<=255); both filenames must agree if present | Its own questionnaire verdict, even without a filename; no bytes or file analysis |
| `kind="qr"` | Existing request contract | Fixed 501 retained |

App reports use `module="apps"`, `input="app"` or `"apk"`, `details.kind="app"`.
No probability, risk meter, submitted links, model claims, link children or pending
checks are produced. The questionnaire always states: **No file was analysed.**
It explains that the app, package, manifest and certificate were not verified.
Lookup says only that a string was checked against the local catalog.

`delivery_source`: `play_store`, `message`, `whatsapp`, `external_link`, `website`,
`unknown`. `context`: existing frontend values `invite`, `bill`, `kyc`, `parcel`,
`reward`, `job`, `other`, `website`, `unknown`. Route and claimed purpose are
independent. Explicit `unknown` completes an answer but does not verify anything.
New App-only fields are rejected on other kinds and on lookup; supplied null is
invalid. Existing message/link requests with these fields absent are unchanged.

Missing/invalid answers and new-field errors return fixed 422:
`Check the App fields and complete both questionnaire answers.`
Lookup text bounds return fixed 422:
`Enter an app name, package name or Play Store link (at most 512 characters).`
No submitted values enter these errors. Apps ignore `live` and `expand`, without
network or automatic expansion. Existing `started` payment-only validation stays.

## Questionnaire decision table

| Precedence / condition | Evidence | Result |
|---|---|---|
| Context invite, bill, kyc, parcel, reward, for every source | `apps.ap11_context` | Likely scam |
| Message, WhatsApp or external-link delivery | `apps.delivery` | At least Suspicious |
| AP11 whole-token filename cue | `apps.ap11_filename` | At least Suspicious; one evidence regardless of cue count |
| Unknown source | `apps.source_unknown` | Informational limitation, never verification |
| Completed answers with no risk condition | `apps.answers_only` | No warning signs, limited to supplied answers |
| Missing/invalid required answer | None | Fixed 422, no fabricated verdict |

All applicable warning evidence remains; the strongest rule wins. Neither
`website` nor `play_store` answers grant exemptions. The no-warning sentence is:
`The supplied answers triggered no warning signs. This result applies only to those answers.`
Unknown-source sentence:
`The delivery source is unknown. Neither the source nor the app has been verified.`

Filename processing discards directory components and the last extension; splits
nonletters/nondigits, camelCase, acronym-to-word and letter/digit boundaries;
then lowercases whole tokens. Unicode letters remain letters. Billing and
Cardiology do not match bill/card. All 18 approved AP11 cues are exercised.
The complete public contract is in [app_checks_v1.md](../docs/app_checks_v1.md).

Lookup handoff has two internal UI targets: `questionnaire` (Questionnaire) and
`upload` (Upload). They are navigation actions, never submitted/extracted URLs.
B2a may show `Upload analysis is not available yet.` for Upload. No new Report
fields are required for these actions. The frontend is unchanged in B1a.

## Environment verification and test setup

Before model runs, the three requested diagnostics were executed:

```sh
rg -n --glob '*.py' 'SHIELD_TEXT_DEVICE' src tests
rg -n --glob '*.py' 'SHIELD_LIVE_CHECKS' src tests
rg -n --glob '*.py' 'HF_HUB_OFFLINE|TRANSFORMERS_OFFLINE|HF_HUB_DISABLE_TELEMETRY|TOKENIZERS_PARALLELISM' src tests
```

Each diagnostic exited 0; they were repeated after implementation with exit 0.
No required environment name is absent from repository source. The four library
variables also existed in pre-task scripts; they are required library settings,
not project flags. A missing repository reference would not mean unsupported.

`src/shield/config.py:68` reads `SHIELD_TEXT_DEVICE` into `TEXT_DEVICE`;
`MurilScorer` uses it to select the model/tensor device and the loader passes it.
`config.py:21` defines `LIVE_CHECKS` as false for `SHIELD_LIVE_CHECKS=0`;
`router.py:142` selects off state using that flag. CPU and live-off values were
used only after these definitions were inspected. Every golden/pytest command
sets all six required values inline. Golden child processes preserve them,
remove inherited SHIELD_TEXT_HEAD for default MuRIL and explicitly set baseline.
No model fallback was accepted. No install, network access or credits were used.

There are no root/test conftest files or pytest collection hooks in the inspected
setup. Only the three named test modules were collected/executed. Loading code
for golden_w1, test_contracts and demo_check was inspected first. The reference
runner reads only pre-phone final fixtures, illustrative demos/examples and
handwritten tricky inputs. Provenance-only scan: 49,931 final rows, all accounted
for by 12 established pre-phone sources, zero phones_pool, zero null/unaccounted
sources. Split map SHA256:
`8263df1c304de7154290f57f648387ddc396cab303630753aa40200619bd4e6c`.
No family-phone/private collected inputs were read or written outside the project.
No input contents were printed. Only selected validation inputs reach inference;
the existing loaders read final-table columns before selecting validation rows.

## Executed acceptance checks

All commands run sequentially from the repository root. Literal golden directory:
`/private/tmp/scam-shield-w6b-b1a-v1-golden-3`.

| Check | Exit | Actual result |
|---|---:|---|
| Golden before | 0 | 5,728 per head; zero network attempts; before application edits |
| Default focused pytest, final | 0 | 211 passed, 1 environment warning; 177.55 s |
| Baseline focused pytest, final | 0 | 211 passed, 1 environment warning; 81.94 s |
| Golden after | 0 | 5,728 per head; zero network attempts |
| Golden compare | 0 | 5,728 per head; zero router differences; zero Report differences |
| Whitespace | 0 | git diff --check |
| Scope | 0 | 14 task files, zero outside task allowlist; 2 initial untracked files and 1 external session change preserved |
| Backend gate | 0 | READY; model-free acceptance and backend fingerprint validation passed |

Exact acceptance commands:

```sh
env HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false SHIELD_TEXT_DEVICE=cpu SHIELD_LIVE_CHECKS=0 .venv/bin/python tests/w6b_checks.py golden-before --out /private/tmp/scam-shield-w6b-b1a-v1-golden-3
env -u SHIELD_TEXT_HEAD HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false SHIELD_TEXT_DEVICE=cpu SHIELD_LIVE_CHECKS=0 .venv/bin/python -m pytest -q tests/test_apps.py tests/test_api.py tests/test_contracts.py
env SHIELD_TEXT_HEAD=baseline HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false SHIELD_TEXT_DEVICE=cpu SHIELD_LIVE_CHECKS=0 .venv/bin/python -m pytest -q tests/test_apps.py tests/test_api.py tests/test_contracts.py
env HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false SHIELD_TEXT_DEVICE=cpu SHIELD_LIVE_CHECKS=0 .venv/bin/python tests/w6b_checks.py golden-after --out /private/tmp/scam-shield-w6b-b1a-v1-golden-3
env HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false SHIELD_TEXT_DEVICE=cpu SHIELD_LIVE_CHECKS=0 .venv/bin/python tests/w6b_checks.py golden-compare --out /private/tmp/scam-shield-w6b-b1a-v1-golden-3
git diff --check
.venv/bin/python /private/tmp/scam-shield-w6b-scope-4gf7ct1i.py
.venv/bin/python tests/w6b_checks.py gate --report reports/w6b_backend_a_v1.md
```

The pytest count is **211 per final head**, not an inflated count of internal
assertions. Separately, test_api executes 26 internal T checks; contract_v6
executes 10 CT checks; test_contracts exercises 17 assertion families with cap off
and on. Earlier successful focused runs had 207 passed per head (default 194.07 s,
baseline 84.25 s). A subsequent Unicode boundary review added four regression
cases, so both final suites were rerun. No test was loosened, skipped or deleted.
An inspected focused collection run exited 0 with 197 tests before the last 14
new cases were added; that is a collection count, not an executed test count.
No unrestricted pytest suite was run, as required by this task's privacy boundary.

Each successful pytest run emitted one joblib/loky physical-core detection warning
and used its logical-core fallback. It did not change the requested text device
or head, and contained no submitted input. Dependencies were left unchanged.

## Golden comparison evidence

| Head | Before | After | Compared | Router differences | Report differences | Freshness normalizations | Timing normalizations |
|---|---:|---:|---:|---:|---:|---:|---:|
| MuRIL | 5,728 | 5,728 | 5,728 | 0 | 0 | 16,908 | 0 |
| Baseline | 5,728 | 5,728 | 5,728 | 0 | 0 | 16,908 | 0 |

Per-head coverage: contract 378, demo 14, tricky 69, validation 5,267. Four
successful passes total **22,912 evaluations**. The before records were never
refreshed after application edits. The original W1 runner and collect() were
reused unchanged; its output, report and optional CT08 destinations were
redirected in memory to the exclusive temporary directory. Existing fixtures
and W1 reports were not overwritten. CT08 fixture generation was not requested.

Complete router and Report JSON is compared, including schema_version, input and
details on parents/children. Only non-null Report meta.ms and `updated N h/days
ago` phrases in internal source fields are normalized; counts include both
before/after router and Report occurrences. Input text, quotes, IDs, reasons and
arbitrary strings are not normalized. Missing records, changed coverage,
model/config/fixture identity differences and output differences fail the harness.

Model prefixes: MuRIL text fc3bdaf1, baseline text cf8bac33, URL a8f6d9cc. Both
heads share ordered input SHA256
`bb61a71dd3c85cebd4a68a5ce4982fd58257e00b8ce224467c50972dbfc48ad5`.
Per-phase metadata records full model/resource/fixture hashes, configuration and
coverage. `comparison.json` contains aggregate executed comparison results.
The structured block below binds acceptance to those artifacts and their hashes.

## Files and assertion replacements

Changed existing files:

- `src/shield/api/main.py`: typed App fields, fixed validation, lookup/questionnaire dispatch.
- `tests/test_api.py`: accepted-feature expectations and retained QR/payment compatibility.
- `tests/test_contracts.py`: actual App Report schema-6 round-trip and limitations.
- `docs/plans/multi_input.md`: relevant W6 scope, implemented AP12/AP16 behavior and B2a handoff.

New files:

- `src/shield/apps/__init__.py`, `catalog.py`, empty `catalog.json`, `context.py`, `engine.py`, `advice.py`.
- `tests/test_apps.py`, `tests/w6b_checks.py`.
- `docs/app_checks_v1.md`, `reports/w6b_backend_a_v1.md`.

`src/shield/contracts.py` did not need changes; schema remains "6".

| Replaced assertion / coverage | New expectation | Reason |
|---|---|---|
| T13 App/APK rows from KINDS_501 | Valid lookup 200/CJ with exact miss copy; answered questionnaire 200/Likely scam; App details/schema checked; invalid/missing fields covered by focused App cases | B1a now implements both independent checks |
| T26 App/APK unconditional 501, with/without text | Filename alone/missing answers fixed 422; ID-shaped lookup CJ; answer-only questionnaires exercise NW/S/L and no-file limitation; QR 501 retained | A filename is not an analysed APK; answers produce the verdict |
| T23 App plus started inherited 501 through KINDS_501 | Existing fixed payment-only-field 422; App with started absent/null reaches lookup | App is now a built kind, but started still belongs only to payments |
| T17 App/APK checks among unsupported kinds | Only QR remains in 501 loop; all 108 valid source/context/filename combinations and startup/exception paths get explicit App network guards | Accepted App behavior needs meaningful zero-network coverage |

Additional tests cover every filename cue, Unicode/whole-token boundaries, source
unknown, precedence, malformed catalogs, bounds, aliases, fixed errors, silent
exceptions, no parser imports at startup/request time, no submitted values in
responses/logs, no file/official-app claims, complete-output comparator behavior,
and rejection of missing/blocked/incomplete/stale acceptance.

## Initial worktree, limitations and deviations

Initial snapshot: `/private/tmp/scam-shield-w6b-initial-wop13sg6.json`, 395
non-data/non-model tracked/untracked files fingerprinted. Tracked worktree was
clean. Two existing untracked files were preserved byte-for-byte:
`codex skill.md` and `Claude outputs/run-all.sh`. During the session `.codex/config.toml` appeared externally (absent from the initial
snapshot). No task command wrote it and its contents were not displayed. Its hash
is recorded below. The first scope diagnostic exited 1 on this addition; the final
scope check pins it separately and exited 0 with 14 task paths and zero other
changes. Protected backend/frontend/instruction source remained unchanged. A report
assembly diagnostic exited 1 (KeyError) when looking for an initial hash of that
new external file; no input data was involved. The gate against the still-BLOCKED
draft exited 1 as required; it is not counted as passing acceptance. No pre-existing failing test
suite was established; acceptance is based on the executed runs listed above.

The first two golden-before attempts exited 1 with PermissionError from a
user-cache lock in installed tldextract. Both contain zero completed records and
remain untouched at `/private/tmp/scam-shield-w6b-b1a-v1-golden` and
`/private/tmp/scam-shield-w6b-b1a-v1-golden-2`. Application code was still unchanged.
Source inspection verified TLDEXTRACT_CACHE="" disables disk caching. The
harness and focused App test setup set it before imports, retaining the same
bundled PSL and suffix_list_urls=() with no network. This environment adjustment
and the two exclusive-path replacements are recorded deviations. The successful
third directory was created exclusively; no reference was overwritten.

Two preliminary CSV provenance diagnostics exited 1 due to CSV field-size limits;
the first diagnostic emitted a standard-library traceback with no row contents.
Subsequent diagnostics print exception classes only. A pandas source-only scan
then exited 0 and fully accounted for all rows, including two established
Hinglish sources omitted from the initial provisional allowlist. A process-list
diagnostic was denied by the sandbox; no processes were killed. An optional
probe for tests/demo_check.py exited 2 because the loader is src/demo_check.py;
the actual loader was read. Optional pytest config filename probes found no such
files (rg exit 2); the inspected pyproject.toml has no pytest setup hooks. Searches
with no matches (for example conftest discovery and LIVE_CHECKS in links/live.py)
were diagnostics, not passing acceptance tests. The actual LIVE_CHECKS consumer
was confirmed in core/router.py. None of these diagnostics count as test passes.

The explicit implementation request overrides codex skill.md's older prompt-only
role. Work stayed in one thread with no agents or concurrent suites. No import-
graph or impact tooling was introduced. No server was started. No documentation
or source paths outside the task allowlist were changed by this task.

No private dataset or frozen real-test evaluation was accessed. No link was
fetched, no dependency downloaded, and no credits spent. Model files were read
only for permitted inference/identity checks. No upload, APK parser, parsing
worker or isolation prerequisite was introduced. Lookup and questionnaire are
independently releasable without upload support. The empty catalog establishes
no legitimacy; questionnaire results describe warning signs in supplied answers,
not observed malware behavior. Hindi/Kannada copy was not introduced.

## B2a gate and structured acceptance

Exact gate command (no models loaded and no tests rerun):

```sh
.venv/bin/python tests/w6b_checks.py gate --report reports/w6b_backend_a_v1.md
```

The gate rejects missing, blocked, incomplete or stale acceptance. Backend/test
source fingerprints deliberately exclude documentation-only files, allowing B2a
to update documentation without invalidating backend acceptance. Golden
artifacts must remain available locally; losing them makes the gate fail closed.
The gate validates recorded evidence/freshness, not external attestation or an
adversarially forged report.

```json
{
  "acceptance": "W6b-B1a-v1",
  "checks": {
    "golden_after": {
      "command": "env HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false SHIELD_TEXT_DEVICE=cpu SHIELD_LIVE_CHECKS=0 .venv/bin/python tests/w6b_checks.py golden-after --out /private/tmp/scam-shield-w6b-b1a-v1-golden-3",
      "executed": true,
      "exit": 0
    },
    "golden_before": {
      "command": "env HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false SHIELD_TEXT_DEVICE=cpu SHIELD_LIVE_CHECKS=0 .venv/bin/python tests/w6b_checks.py golden-before --out /private/tmp/scam-shield-w6b-b1a-v1-golden-3",
      "executed": true,
      "exit": 0
    },
    "golden_compare": {
      "command": "env HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false SHIELD_TEXT_DEVICE=cpu SHIELD_LIVE_CHECKS=0 .venv/bin/python tests/w6b_checks.py golden-compare --out /private/tmp/scam-shield-w6b-b1a-v1-golden-3",
      "executed": true,
      "exit": 0
    },
    "pytest_baseline": {
      "command": "env SHIELD_TEXT_HEAD=baseline HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false SHIELD_TEXT_DEVICE=cpu SHIELD_LIVE_CHECKS=0 .venv/bin/python -m pytest -q tests/test_apps.py tests/test_api.py tests/test_contracts.py",
      "executed": true,
      "exit": 0,
      "failed": 0,
      "passed": 211,
      "warnings": 1
    },
    "pytest_default": {
      "command": "env -u SHIELD_TEXT_HEAD HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false SHIELD_TEXT_DEVICE=cpu SHIELD_LIVE_CHECKS=0 .venv/bin/python -m pytest -q tests/test_apps.py tests/test_api.py tests/test_contracts.py",
      "executed": true,
      "exit": 0,
      "failed": 0,
      "passed": 211,
      "warnings": 1
    },
    "scope": {
      "changed_by_task": 14,
      "command": ".venv/bin/python /private/tmp/scam-shield-w6b-scope-4gf7ct1i.py",
      "executed": true,
      "exit": 0,
      "external_session_changes": 1,
      "outside_task_allowlist": 0,
      "preserved_initial_untracked": 2
    },
    "whitespace": {
      "command": "git diff --check",
      "executed": true,
      "exit": 0
    }
  },
  "comparison_sha256": "5b1eea15d85799f6a53e32b2c605c3a18cbb3c959438773bad6fb952a2a78501",
  "complete": true,
  "external_session_changes": {
    ".codex/config.toml": {
      "current_sha256": "28e174400f37695790d0461b7501801a28c482ec0ec77007dcdf91ce8fadb597",
      "initial_sha256": null,
      "written_by_task": false
    }
  },
  "fingerprints": {
    "src/pii.py": "e5898bdada2fef88bea78ad1db83012a03fb78dacecee36566e87455cf6aff57",
    "src/shield/__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "src/shield/api/__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "src/shield/api/main.py": "411c10277d51acab6e7348fec55711bc85ec0d0ff37da817b2ca541c5cde9cde",
    "src/shield/api/upload.py": "99f57157bb75373f5f97a199e2ec2972c6d4ee413a72dd55c94b730e264d7b7a",
    "src/shield/apps/__init__.py": "b84af5b581ba5ff11d608b22b4fb10e5db02bc64f4e51f4c7ec4e3f76b85069f",
    "src/shield/apps/advice.py": "9855995908b050a0b914a645b86d7d3efa7f2ea42951f97fc629981fec5b5eda",
    "src/shield/apps/catalog.json": "03db69238295d574df1a71809041886de335c52035ac402cc7cc61f41d70bc8c",
    "src/shield/apps/catalog.py": "e68f43f727ea58a72b10b54d73d46358112c2473a777b12eb1cd376adf491fdf",
    "src/shield/apps/context.py": "2dfb738ad4d3445950614f33d9c4f8e77a0840fdb25a5c09042e9d67915557f3",
    "src/shield/apps/engine.py": "f78840882c898201cf56075a854ab1f0d8da4ee76219bcefac41f6e03d10e4b0",
    "src/shield/config.py": "c5d77fbfa7091bd7e9cb3b1b81cd8fef5367087040bbfd180f9cc09a0148cf20",
    "src/shield/contracts.py": "bd3a8273489aac7a4cc1404d1c097665e15529803a71018b5f3eec92461d0294",
    "src/shield/core/__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "src/shield/core/advice.py": "62ece4f30c25d33cc9acc2164a863c0e603b3005ef793a158d1351fa48aa2c40",
    "src/shield/core/fold.py": "caf646074933ceeedce39adb9b499911d315886b6d41a31679751a4c7af3f49f",
    "src/shield/core/intake.py": "2fa9de9e62ef951f647770c4316ed07840128a1a274b687f953cd21482c24cf6",
    "src/shield/core/lang.py": "e4632d2c5a8ab096c7d42196a5aaedcaaf6e6407d3a7dfa362649aace905d5a8",
    "src/shield/core/net.py": "af3421fa726cefca1db0c39581bae1ef461d71c25fd4fb2242ce301e694da768",
    "src/shield/core/report.py": "af41da487dcdd62d216ed04de224c7bc3cb425328e1ac9e4e8fece9af286988a",
    "src/shield/core/risk.py": "a96621c2873f13655f6ea0fd35bc33bac5ce8a257ca0eafadc0d46f3e8737f2e",
    "src/shield/core/router.py": "c49a6c9beac4535355bd5f72327a0becb67f930103f7a2bd801d90632862c159",
    "src/shield/core/sender_rule.py": "7962d185407a96579a2ce1a9cdc786c88ab930cd7f50edef326b9ade03ddd53d",
    "src/shield/core/verdict.py": "5ec6133e86e4649a13d4f2a11fee699681c6f23e0bc04603e1ab274499a686cb",
    "src/shield/examples.py": "129b6dac648e3b7f681c30b8f829c4014bd0e6f05fbf9507ef4d71fbac1f10f3",
    "src/shield/links/__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "src/shield/links/abuse_tlds.json": "e065b161d8c63b893df817bcf9bac72e9b717e67514112c426e3bd00821c0ff4",
    "src/shield/links/brand_tlds.json": "a611ad52c6b5425d81196ebaa1a44064b8206fcdb2cc3d30f14caefb2d737eec",
    "src/shield/links/brands_india.json": "61c2fb374f55dde825d1d656be12587c35666287c4046d036c43de9641613f46",
    "src/shield/links/exact_brands.json": "9b9b2cb4a2e39a6b6185dd575c259c2f21e6060aaa8caa317d7ba6b0d208f87b",
    "src/shield/links/gambling.py": "d010788a38c7e1ae38b5ef86361bbcffc6a1ea6da5d25577114ac3d340e966b3",
    "src/shield/links/lexical.py": "b2657ffdab314cd2e933b937ebc17087ec9cf2ff6704aee703ea7d466ef1da7b",
    "src/shield/links/lists.py": "96de133207931a591cdedbc60c55f4ec26658ef488ed115cf97b253ee3111bf3",
    "src/shield/links/live.py": "e40eb405008b1810e0409e862d747dbf2ddfe4e7472c419434da4e7da8f3e22c",
    "src/shield/links/lookalike.py": "ff6925c033ee904654984c55d2809f95d7ef35bf0957bb20750e82cfcd7d4edf",
    "src/shield/links/platforms.py": "6b24855fb9237fd88cee1b62912c275096b26ef80cae368d8ad7bf2e3ac0a23b",
    "src/shield/links/reputation.py": "2206284596f613d5fb3fa9ea6cdbc93e622aa53336a5f0c3572610c744f1b7cd",
    "src/shield/links/restricted_zones.json": "580c20b76c944b24970ab2e36b9c6f7fd813885361e00e6c6474c0351548d02e",
    "src/shield/messages/__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "src/shield/messages/invest_rules.py": "8908545aaf8de1798006b55cce342bd6ad6e26708bbd91e4b2c4a277d49def80",
    "src/shield/messages/rules.py": "5059ca906a461a0cc55cfa63a7d1870afe08b1ef505da2fb5ee3721e3101e78d",
    "src/shield/messages/sender.py": "6f6d1f21435f05cfb0b291e9dac21a6c2e09a0192bc1f30188a0f11f10af22f2",
    "src/shield/messages/tactics.py": "e0296ba757a43a3ede6420659f3665c54c627c3ee37a7bd318d11bd4a51aad5e",
    "src/shield/messages/text_head.py": "8d2f793c9e5b9c8393398ce2623dfdb0fcfb81cfc39d67c0ebb545136a523492",
    "src/shield/messages/threats.py": "14ffc2895191ecc8d884e7fb790e2ea986f9f0cef72d549e14ac6fd42bcee7fb",
    "src/shield/ocr/__init__.py": "eb59f75e6c5dd3a35ad1a9008624706bf939ad491c3c393b0d63d4878274e0cd",
    "src/shield/ocr/reader.py": "086c07579574b17f92b2d476cac43466669c6a19d54983e9e71d9f57c1555cc4",
    "src/shield/transactions/__init__.py": "a193c64d616a7204cd2cbdb3ace2cca51f3102f269ba6554fd11b5ebcf516ff7",
    "src/shield/transactions/check.py": "34de126752659d65348ad71dad67e446544c6c711b6b66edec042cd905c6d8f9",
    "src/shield/transactions/claims.py": "c10819d19c3fc1d35d975a02f839ecd3290de926a4263e15074b9f424ca09d06",
    "src/shield/transactions/handles.py": "02dea56e278f788dc0288af166f51759a98b590ae78bd6f4ee14e228db949bc5",
    "src/shield/transactions/models.py": "52c9f320a5d5177d442ce6dd980b29f4bffc929d18dd35fb74f2d979a6aadaf1",
    "src/shield/transactions/rules.py": "28b7dfa573b4ef50a28d580ae8927333dddb4053f2446d7327c1cb0df2b18ce2",
    "src/shield/transactions/vpa.py": "216859aa5c1bdd5d26b6383667d53103d75891d7d4075fedcabae74ecf127860",
    "src/textprep.py": "5a487418178faef89a02e2d84fbeeab23a40027e0e40fc0cad5700584ce76e9d",
    "src/url_features.py": "be7ca72632d0c274b3170529eb19ad5f072ced2c6cb80d76ee0d5e23de64ab60",
    "tests/golden_w1.py": "89b19570cd8356af6b6a91d81887c6867b0727866383279a78434c3bdd81f1c2",
    "tests/test_api.py": "56169a6ba149262f261548a4ec1d0c0fb51fb37711fa6349cdadf1b4d5403b7b",
    "tests/test_apps.py": "09e9b2db34681f5c523bb72ca49f602fe3b79b0c4d713e963e17760036de7032",
    "tests/test_contracts.py": "eccae6d8a98f257bcaa263e5ed8dc0249538dc5a5ccd6c41aa7b078c72964054",
    "tests/tricky_inputs.py": "f79a93faa9c9d584afcdc8b92495213ef8a6e29ce4600f1593ca43e3554fd9ff",
    "tests/w6b_checks.py": "bbc2b113d4126d0043ac94b6213408865fe9513c6a4f10888d2535aceaee6dd0"
  },
  "golden": {
    "directory": "/private/tmp/scam-shield-w6b-b1a-v1-golden-3",
    "heads": {
      "baseline": {
        "count": 5728,
        "coverage": {
          "contract": 378,
          "demo": 14,
          "tricky": 69,
          "val": 5267
        },
        "normalizations": {
          "freshness": 16908,
          "timing": 0
        },
        "report_differences": 0,
        "router_differences": 0
      },
      "muril": {
        "count": 5728,
        "coverage": {
          "contract": 378,
          "demo": 14,
          "tricky": 69,
          "val": 5267
        },
        "normalizations": {
          "freshness": 16908,
          "timing": 0
        },
        "report_differences": 0,
        "router_differences": 0
      }
    }
  },
  "golden_directory": "/private/tmp/scam-shield-w6b-b1a-v1-golden-3",
  "schema": "6",
  "status": "READY"
}
```

Nothing committed, nothing pushed.
