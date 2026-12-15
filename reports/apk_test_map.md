# APK test map

Scope is `tests/test_apk_*.py` in `/Users/kiyo/scam-testmap` on `codex-testmap`, verified with `pwd && git branch --show-current`. The glob contains **18 files, 322 test functions and 1,787 static cases**. The case count expands stacked decorators and includes the locally data-dependent cases. See [count commands](#count-commands). Runtime collection, skip outcomes and pass results are **not verified** because the audit used source inspection only. The related `test_apk.py`, `test_dex_strings.py` and `test_gambling_content.py` contribute helpers or adjacent coverage outside this glob.

Level names follow the [roadmap](../docs/plans/apk_levels.md) and [APK checks reference](../docs/apk_checks.md). Uppercase `L` denotes the earlier implementation slices. Lowercase `Lv` denotes the roadmap. In the source column, bare application filenames are relative to `src/shield/apps/`. The column lists the production entry points and direct source or fixture reads relevant to each test file.

## Per-file coverage

The **Defs** and **Cases** columns come from the two commands in [Count commands](#count-commands).

| Test file | Level | Defs | Cases | What it pins | Source and fixture inputs |
|---|---|---:|---:|---|---|
| [test_apk_l1a.py](../tests/test_apk_l1a.py) | Legacy L1a, foundation for Lv1 | 47 | 276 | Manifest findings and floors, including `apps.hidden_sensitive`, `apps.sms_interception`, accessibility, admin, notification and export tiers. Typed manifest data, malformed input, parser caps, answer monotonicity, RBI recognition, formal copy and an upload with no network, extraction, writes or execution. | `apk.py`, `apk_format.py`, `manifest_signals.py`, `catalog.py`, `context.py`, `src/shield/api/main.py`, `src/shield/contracts.py`. Helpers in `test_apk.py`, `test_api.py`, `dex_helpers.py`. |
| [test_apk_l1b.py](../tests/test_apk_l1b.py) | Legacy L1b, also extended in Lv1a | 13 | 427 | Gambling vocabulary boundaries and privacy, `apps.gambling_keywords`, `apps.gambling_source`, delivery, loan/deposit/advance-fee stacking and RBI monotonicity. Strict request field validation, JSON and multipart parity for answers, and fixed non-app response. | `apk.py`, `gambling.py`, `context.py`, `engine.py`, `advice.py`, `src/shield/api/main.py`, `src/shield/contracts.py`. Helpers in `test_apk.py`, `test_apk_l1a.py`, `test_api.py`, `dex_helpers.py`. |
| [test_apk_lv1.py](../tests/test_apk_lv1.py) | Lv1a and Lv1a-F6 | 13 | 202 | Lending whole words, label/package mismatch, core loan and weak rummy distinctions, late/broken resources, gambling app-text versus DEX evidence, exclusions and coverage copy. Exact gambling verdicts and selected reasons, including the delivery combination. | `apk.py`, `lending.py`, `gambling.py`, `gambling_content.py`, `apk_format.py`. Helpers in `test_apk.py`, `test_apk_l1b.py`, `test_apk_l2b.py`, `test_gambling_content.py`. |
| [test_apk_lv1b.py](../tests/test_apk_lv1b.py) | Lv1b, updated by later static slices | 25 | 138 | Exact evidence registry, categories and DEX-WebView tier override. Record projection, ordered reasons, schema, coverage by part, privacy, fixed unreadable results and API parity across the synthetic corpus. | `apk.py`, `manifest_signals.py`, `behaviour_signals.py`, `engine.py` read as AST. Exercises `evidence.py`, `threat_labels.py`, `apk_format.py`, `gambling_content.py`, `context.py`, `src/shield/api/main.py`, `src/shield/contracts.py`. Fixtures from `test_apk.py`, `test_apk_l1a.py`, `test_gambling_content.py`, `dex_helpers.py`. |
| [test_apk_lv1c.py](../tests/test_apk_lv1c.py) | Lv1c, updated by Lv3b | 30 | 93 | Category facts, fallback, source and DEX-scope copy, coverage order/values, note length and permission order. Full frontend fixture JSON equality, fixed fixture verdict/reasons subset, and the pre-Lv1c projection helper. | `apk.py`, `apk_summary.py`, `evidence.py`, `threat_labels.py`, `apk_format.py`, `context.py`, `src/shield/contracts.py`. Reads `frontend/scripts/dump_apk_fixture.py`, `frontend/src/lib/__fixtures__/apk.json`, `frontend/src/lib/apkCopy.ts`. Helpers from `test_apk.py`, `test_apk_lv1b.py`, `test_apk_lv3c.py`, `test_apk_lv3e1.py`, `dex_helpers.py`. |
| [test_apk_l2b.py](../tests/test_apk_l2b.py) | Legacy L2b and F1 | 10 | 55 | Exact DEX finding IDs and floors for SMS, Telegram/destination, contacts/network, accessibility/overlay, WebView, loader, clipboard, control and shell. Packing and visibility, asset-size/class boundaries and monotonicity. | `apk.py`, `behaviour_signals.py`, `behaviour_terms.py`, `dex_strings.py`, `context.py`, `src/shield/contracts.py`. Reads `src/shield/links/platforms.py` as AST. Helpers in `test_apk.py`, `test_apk_l1a.py`, `dex_helpers.py`. |
| [test_apk_optional.py](../tests/test_apk_optional.py) | Legacy L2c and L3, direct Level 5 replacement surface | 11 | 44 | Opt-in exact-file hash, request shape, allowlist, timeout/fail-closed behavior and API validation. Permission LR JSON validation, eligible vector, `apps.permission_profile` floor, benign/off behavior and shipped metadata. | `apk.py`, `hash_reputation.py`, `permission_classifier.py`, `src/shield/api/main.py`, `src/shield/core/net.py`, `src/shield/contracts.py`. Helpers in `test_apk.py`, `test_apk_l1a.py`. Conditional local model and metadata read. |
| [test_apk_lv2b.py](../tests/test_apk_lv2b.py) | Lv2b, recipe revised in Lv2c | 26 | 54 | Exact recipe digest and ordered permission vector, excluded columns, namespace and parser bounds, runtime isolation before model integration, inert extractor, narrow data transport and offline archive integrity/header gates. | `features_v2.py`, `features_v2_columns.json`, `apk_format.py`, `src/shield/core/net.py`, reads `src/shield/**/*.py` for isolation, loads `scripts/fetch_apk_features.py`. Conditional KronoDroid feature ZIP read. Helpers in `test_apk.py`, `test_apk_l1a.py`. |
| [test_apk_lv2c.py](../tests/test_apk_lv2c.py) | Lv2c | 13 | 13 | Recipe digest, deterministic group/date membership, de-duplication, per-family cap and floors, protected loader, preregistered split hashes, and byte-identical same-seed CSVs. | `src/apk_splits.py`, `features_v2.py`, `docs/plans/apk_benchmark_prereg_v1.md`, conditional `data/reference/apk_benchmark/v1/*.csv`. |
| [test_apk_india_suite.py](../tests/test_apk_india_suite.py) | Lv2d | 1 | 21 | Exact public level, internal category tuple, exact required evidence set, forbidden IDs and policy status for loan, gambling, identity and clean/no-code cases. P1 documents the Lv6a gap. | `apk.py`, `catalog.py`, `src/shield/contracts.py`, `tests/fixtures_apk_india.py`, `tests/test_apk.py`. |
| [test_apk_lv3a.py](../tests/test_apk_lv3a.py) | Lv3a | 11 | 38 | Bounded DEX table parsing, framework refs and counts, malformed/sibling behavior, internal `apps.dex_shell` attribution and a pre-Lv1c byte-equality check under a changed structure budget. | `apk.py`, `dex_structure.py`, `dex_strings.py`, `framework_apis.py`, `src/shield/contracts.py`. Helpers in `dex_helpers.py`, `test_apk.py`, `test_apk_l1a.py`, `test_apk_lv1c.py`. |
| [test_apk_lv3b.py](../tests/test_apk_lv3b.py) | Lv3b | 29 | 113 | Static signature schemes and failure outcomes, budgets and malformed input, `apps.signature_invalid` Likely floor and reason position, coexistence with signer mismatch, no reassurance on verification, corpus deltas, copy lengths, worker parity and crypto import scope. | `apk.py`, `apk_format.py`, `apk_signature.py`, `apk_summary.py`, `evidence.py`, `threat_labels.py`, `catalog.py`, `permission_classifier.py`, `pool.py`, `worker.py`, `src/shield/contracts.py`. Reads all `src/**/*.py` for crypto imports and `tests/apk_signing.py` for signer isolation. Uses the Lv1b corpus, Lv1c copy guard, Lv3d block and Lv3e-1 bundle helpers. One pool test restores local RBI/catalogue/model paths. |
| [test_apk_lv3c.py](../tests/test_apk_lv3c.py) | Lv3c, full snapshot updated in Lv3b | 23 | 53 | DEX opcode and attribution scope, app/SDK site tallies, SDK weakening, deadline and catalogue policy, answer stacking and gambling tier. Two fixed Report digests, including full serialized JSON. | `apk.py`, `dex_structure.py`, `dex_opcodes.py`, `sdk_namespaces.json`, `behaviour_signals.py`, `src/shield/contracts.py`. Helpers in `dex_helpers.py`, `test_apk.py`, `test_apk_l1a.py`, `test_apk_lv1c.py`. |
| [test_apk_lv3d.py](../tests/test_apk_lv3d.py) | Lv3d, signature coverage updated in Lv3b | 16 | 47 | Signer metadata and digest display/deduplication, signer mismatch and debug evidence, modern-block budgets and fallback, directory-only native summary, known ABI privacy and packer behavior. | `apk.py`, `apk_format.py`, `apk_signature.py`, `catalog.py`, `src/shield/contracts.py`. Helpers in `test_apk.py`, `test_apk_l1a.py`. |
| [test_apk_lv3e1.py](../tests/test_apk_lv3e1.py) | Lv3e-1 | 17 | 164 | Base selection, no split inspection, bundle coverage and bounds, content classification, `apps.disguised_name` and `apps.unexpected_name`, outer-file reputation hash, strict multipart metadata and filename invariance. | `apk.py`, `apk_bundle.py`, `dex_strings.py`, `hash_reputation.py`, `context.py`, `src/shield/api/main.py`, `src/shield/contracts.py`, helpers in `test_apk.py`. |
| [test_apk_lv3e2.py](../tests/test_apk_lv3e2.py) | Lv3e-2 | 5 | 6 | Missing-code gate, neutral `apps.code_visibility` after existing warnings, minimal-DEX clean result, protected-code reason precedence and base-only DEX coverage. | `apk.py`, `apk_bundle.py`, `evidence.py`, `src/shield/contracts.py`. Helpers from `test_apk.py`, `test_apk_l1a.py`, `test_apk_lv3e1.py`. |
| [test_apk_lv4a.py](../tests/test_apk_lv4a.py) | Lv4a | 9 | 12 | Byte-identical in-process/pool/API Reports, fixed failure Reports, lazy spawn, queue/FIFO, timeout/recovery/replacement, configuration, health and counter contracts, no text-stack imports or file writes. | `pool.py`, `worker.py`, `apk.py`, `context.py`, `src/shield/api/main.py`, `src/shield/contracts.py`; helpers from `test_apk.py`, `test_apk_lv3e1.py`. |
| [test_apk_lv4b.py](../tests/test_apk_lv4b.py) | Lv4b | 23 | 31 | Waiting/running cancellation, reply/cancel races, FIFO and reclamation, ASGI and socket disconnects, memory/crash semantics, exact HTTP response bytes and dev counter names/order. | `pool.py`, `worker.py`, `apk.py`, `apk_format.py`, `apk_signature.py`, `hash_reputation.py`, `src/shield/core/net.py`, `src/shield/api/main.py`, `src/shield/contracts.py`. Reads `frontend/src/dev/poolStatus.ts`. Helpers in `apk_signing.py`, `test_apk.py`, `test_apk_lv3e1.py`, `test_apk_lv4a.py`. |

## Pin list

Line references below are relative to `tests/` unless a different path is shown. The [source inspection commands](#source-inspection-commands) produced the line references and test literals. Limits are included where fixture values assert a boundary. Test inputs used only to construct a fixture are outside the pin list.

### Fixed hashes and serialized Report values

| Pin | Exact expectation and location |
|---|---|
| Lv3c projected Report SHA-256 | `test_apk_lv3c.py:255–256` hashes UTF-8 `model_dump_json()` after `without_lv1c`. **`a378d072cf4123decedc91014a1cad4901afc1d903a741abb69ca6965a8aedea`**. Projection restores the old note when the current one matches, removes category/coverage facts and sorts permission lines. It retains level, reasons, evidence and the remaining Report fields. See `test_apk_lv1c.py:34–48,451–459`. |
| Lv3c full Report SHA-256 | `test_apk_lv3c.py:257–258` hashes the complete JSON for the same default synthetic archive. **`14a00d7d7a51251b8ad21929e407edab308dd4edd40132467ee881705da78388`**. `test_apk_lv3c.py:253` preserves the inactive pre-Lv3b hash **`529fc992d6ad420b8289d1d3c6fff28e93b6400c8c9d6b0b47c8761f6a667f94`**. The fixture has no DEX *findings* and does contain the default minimal DEX. |
| Frontend Report snapshot | `test_apk_lv1c.py:23,423–448` compares generated Report dictionaries with tracked `frontend/src/lib/__fixtures__/apk.json` as parsed JSON. It independently asserts level/reasons for selected clean/unreadable fixtures and the no-code and fallback levels, facts or effects. The lock compares parsed values, so a changed Report requires updated fixture values. |
| Aligned feature recipe | `test_apk_lv2c.py:12` fixes **`d912eda09b044d94bef44b4c64a42f233fad2e33e0f7049e054d4dc5383ce21e`**. `test_apk_lv2b.py:49–60` recomputes the canonical recipe hash, matches the runtime and checks sensitivity to recipe changes. `test_apk_lv2b.py:28` separately fixes the upstream revision **`c6ec342167bc449967a802824d068900ac8120c5`** for the transport tests. |
| Split digests | `test_apk_lv2c.py:84–91` checks every frozen CSV against the digest table in `docs/plans/apk_benchmark_prereg_v1.md:11–18`. The command output is reproduced under [registered split digests](#registered-split-digests). Synthetic protected-loader digest checks are `test_apk_lv2c.py:63–104`, and same-seed CSV byte equality is at `173–182`. |
| Synthetic mismatch or request hashes | `test_apk_lv2b.py:245–246,269` uses `'0' * 64` for a wrong ZIP SHA and `'1' * 64` for a wrong CSV SHA with generated correct controls. `test_apk_lv3b.py:551–557` uses generated certificate SHA and `'0' * 64` for catalogue mismatch. `test_apk_optional.py:50–60,90–103` uses generated APK SHA for the request and `'a' * 64` for transport shape. `test_apk_lv3d.py:81,95–110,252` compares the displayed or resolved certificate SHA to a digest of synthetic DER. `test_apk_lv3e1.py:251–259` compares the sole opted-in fingerprint to SHA-256 of the outer file. These values describe fixtures or request shape. |

### Full Report and response parity

These assertions compute a reference from a second path or a fixture-defined failure, so a policy update must produce consistent results across paths.

| File and lines | Comparison |
|---|---|
| `test_apk_l1a.py:116–118,472,500,523,534–546,591,624` | Fixed clean reasons and JSON round-trip, fixed unreadable Report objects and successful API classification. |
| `test_apk_l1b.py:55,105,139–140,155–177,196` | JSON round-trip, strict validation/status payloads and exact unreadable object, including multipart. |
| `test_apk_lv1b.py:225–232,423–441,503–510` | Evidence projection and first three record titles, serialized `check_apk` vs `analyse_apk`, exact unreadable JSON with budget-case coverage text, API JSON vs engine and schema `6`. |
| `test_apk_lv1c.py:430–459` | Full parsed JSON fixture lock and selected explicit reasons/levels. Projected versus full JSON must hash differently while level, reasons and evidence agree. |
| `test_apk_lv3a.py:88–111,119–123` | Complete vs budget-limited DEX structure gives identical projected Report bytes and public level/reasons/evidence. Scope/coverage fact changes are enumerated. An unreadable fixture equals the failure constructor. |
| `test_apk_lv3b.py:533–578,581–598,727–763` | Signed vs unsigned Report fields and allowed fact changes, tampered evidence delta, base/direct parity, fixed first/last evidence positions and schema facts, plus exact pool/direct bytes. |
| `test_apk_lv3e1.py:72–89,98–102,110–211,217–228,273–309` | Base/direct reasons and evidence, exact unreadable/disguise reasons, metadata response status/body shape, and full parsed JSON equality for filename changes. |
| `test_apk_lv3e2.py:21–29,36–56,59–72` | Exact no-code/protected reasons and selected evidence lists, append-only neutral missing-code information on an already-warned file, and schema `6`. |
| `test_apk_lv4a.py:46–49,65–74,90–105,123,168,194,206–229,254–283` | Fixed failure bytes and worker sentinel reason. Direct vs pool/API bytes and Report objects, with the fixture-derived reference computed in process. |
| `test_apk_lv4b.py:197–198,218,250–252,283–285,312–315,330,380–383,401–405,419–429,444–449,466,508,524–533,570,597,657–658,694,741–744,751–772,797–810` | Cancelled requests return synthetic internal status `499` with empty body. Normal/tie/in-process responses match baseline Reports or exact JSON bodies. Truncated uploads and memory/crash branches have their own fixed failure Report or bytes. |
| `test_apk_optional.py:72–73,111–114,149–150` | Invalid/non-app reports stay equal to the unreadable constructors. Reputation metadata is accepted only in the specified multipart cases, with HTTP `200` or `422`. |

### Counts, thresholds and ordered collections

| File and lines | Pinned values |
|---|---|
| `test_apk_l1a.py:112,129,202–224,277–294,332–340,460–478` | Typed fixture SDK `35`, retained priority `999`, old-target cutoff with `22/23` controls and documented dangerous-permission set, receiver threshold `999`, export behavior across `30/31` for components and `16/17` for providers. One loan-answer step, capped at rank `2`. |
| `test_apk_l1a.py:489–501,504–546,617–624` | Manifest retention `1,024/1,025` components, `2,048/2,049` filters and `8,192/8,193` filter items. Actions and categories share `8,192`. The mixed fixture supplies `4,096` actions. Existing over-limit controls include `64` nested wrappers before adding the manifest, `257` attributes, `32,768` added chunks, `32,769` strings, and oversize/truncated manifest data. DER work/node checks use measured usage and usage minus one, testing one versus two blocks. Subject exhaustion fixtures use `65` attributes or `1,025` bytes. |
| `test_apk_l1b.py:69–75,91–121,134–177,192–197` | Keyword input boundary at `8,192`. Exact answer stacking by affirmative answer count capped at rank `2`. Strict status and fixed errors for accepted/invalid/partial requests and non-app uploads. |
| `test_apk_lv1.py:120–141,150–165,168–181` | One exact matching content ID from the content-signal set and its effect/assessment. Coverage copy pins scanned/eligible `1/1` twice and `0/1` once with `2` binary skips, plus `0/0` and `3` binary skips on the junk-prefix control. Delivery/name variants pin the resulting floor. |
| `test_apk_l2b.py:46–51,58–109` | Exact set of DEX evidence under each row, with no unexpected DEX IDs. SMS, overlay and contact combinations pin warning tiers. WebView classes `0, 1, 3, 4` straddle the inclusive `1–3` condition. Opaque assets use `1,024 × 1,024` bytes and one byte below, with visibility preserving warning floors. |
| `test_apk_lv1b.py:91–106,165–199,214–219,225–248,267` | Fixed category table and tier override. `3` nonliteral `signal(key, ...)` sites and zero raw `Evidence` constructors in the scanned APK module. The exact registry has **68 mapped upload IDs, 21 supporting, 47 categorised**. Exactly `1` WebView finding in each qualifying fixture. Reasons take the first `3` record titles. Private-input fixture must produce more than `3` records. WebView counts have `3` string hits and Telegram `1`; both pin the other attribution counters at `0`. |
| `test_apk_lv1b.py:289–309,341–388,407–441,453–456,479–500` | Evidence rejects oversized or invalid count tuples (the rejection fixture has `9` keys), invalid count values, and invalid record/copy fields. Manifest counts are `1` permission and `2` components. Certificate count is `1`, DEX files `0/1` with truncation `1`, resource tables `1`, and bundled text `0/0` or `1/1`. Native fixtures pin all counts at `0` or `1`; signature verification counts empty for those fixtures. One unreadable record with all coverage unassessed, and just C4 unreadable in the corpus. Category reduction deduplicates repeated records and pins the exact order/tuples. |
| `test_apk_lv1c.py:67–117,126–171,213–270,288–314,332–336,379–413,443–448,468` | Category fact order and one fallback fact for a raised uncategorised report. Basis length is `146`. Coverage facts match `evidence.PARTS` minus bundle with no coverage facts on unreadable paths; literal per-count coverage sentences for manifest, signer, DEX, bundled text and native rows. Notes `808` historical and `916` current, with exact replacement check. At least `50` copy strings and labels `1–40` chars. Reasons drive permission priority from the first `3` records; membership remains the declared permissions. Frontend no-code copy `76` chars. |
| `test_apk_lv2b.py:49–51,66–105,111–158,161–178,245–255,275–297,305–316` | Recipe `v2.1`, `484` unique released columns, `166` unique features and ordered vector entries, `289` dynamic syscall columns excluded. Exact `0/1` bit behavior and order across input types. Permission cap tested by a declared permission just inside/outside `MAX_PERMISSIONS`. Zero production source users of `features_v2` outside the extractor today. `2` present-file messages for the synthetic archives, a single flat CSV per archive, decompression cap exercised with `10` vs `100` bytes, no output files without approval, and real-header binary bits and exact order when the optional ZIPs are present. |
| `test_apk_lv2c.py:28–33,42,54–60,118–147,163–170,182` | Exactly `1` observed side at maximum per package and per malware family in family splits. Exact dedup winners and date-cut outcomes. Family draw eligibility inclusive `20–1,500`, cap `400`. Top-up counters are `1/0/0` or `0/1/0` in final/dev/validation order. Minima `15` malware families and `2,500` malware rows; a targeted recheck gives exactly `2,599` dev malware rows. |
| `test_apk_india_suite.py:21–37`, `tests/fixtures_apk_india.py:149–190` | Each fixture pins evidence cardinality implicitly through an exact set, the ordered category tuple and exact current verdict. Policy status and required/forbidden IDs are pinned in the fixture table. P1 currently has the clean outcome with `apk_no_signals` and `label_package_mismatch`, empty categories and a Suspicious target. |
| `test_apk_lv3a.py:26–35,65–69,93–94,119–122,142–147` | Classes/methods/inside/outside `4/3/2/2`, namespace counts `2,2`, WebView refs `1` or `2`, contact ref count `0/1`, and `1` parsed file at the shared resolution limit. Shell counts app/method/library/SDK/string = `0/1/0/0/2`. The overload fixture has `2` classes and `2` methods. A five-ID table succeeds at a cap of `5` and is partial at `4`. |
| `test_apk_lv3b.py:121,167,367,384,418–426,466–487,498–523,555–561,664–677` | Verified signer counts `1` and `2`, empty unsigned coverage counts, `0` proven failures in unsupported/budget/deadline cases, scheme stripping mask and zero stripping control. Verification budget controls set record/attribute/verification/JAR-file/section/line caps to `1/0/1/64/2/16`, and inflation to prior bytes plus `100`. Default signature timeout `5.0` s and override `2.5` s. Fallback fixture key size `2,048`. Missing crypto warns once. Evidence order explicitly fixes the first `2` IDs for the coexistence fixture. Fuzz pins expected verified subset, at least `50` failures and `26` length changes. |
| `test_apk_lv3b.py:690–724` | Signature masks `1, 2, 4, 8` and combinations. Copy lengths in source order at `707–711` are `916, 100, 144, 19, 159, 115, 94, 28, 152, 155, 98, 100, 89, 57, 30, 23, 41, 123`; combined values `122` and `149`. Successful signature coverage uses counts/mask `0/0/0/6/2` for failed/stripped/unchecked/verified/signers. Unsigned counts are empty. |
| `test_apk_lv3c.py:43–97,101–211,218,231–242,280,284–289` | All `assert_sites` calls pin app/SDK/library counts. Loader triples include `0/1/1`, `1/1/1`, `0/3/2` and zero-reference controls. Method refs `1` in both applicable fixtures, `2` custom invokes, SDK WebView `0/3/1`. Walk/method/site/class limit fixtures use `2/2/1/1`. An explicit `0.01` s deadline preserves partial counts. Default walk time `15` s. SDK catalogue size `1–80` with unique prefixes and a fixed overlap set. The table has `256` opcode widths with values `0–5` and exact invalid slots. |
| `test_apk_lv3d.py:81–86,95–103,132,164–181,262–264,283–302,311–325` | Signer counts `1`, `3` or unique generated digests. Modern block boundary `2` MiB, `64` pairs and `10` each for signers/certificates, with one-over controls. Native sample sizes `64/96/128`, coverage ABI/names/files/bytes `2/2/3/288`, empty values `0/0/0/0`, at/over limit counts `1/1,024/1,024/1,024` and distinct budget status. |
| `test_apk_lv3e1.py:79–89,110–117,150,155–160,170–190,257–260` | XAPK display `5` parts, `4` others, `3` configuration splits and `1` data file. Coverage APK/split/data counts `4/3/1` or `1/0/0`. APK count cap `64`, single fallback base `1`, manifest at `64` KiB and nested at-limit fixture, refusal beyond compression ratio/size bounds including a `100` MiB discriminator and ratio `200`. Zero hash calls without opt-in, one with opt-in. |
| `test_apk_lv3e2.py:14–29,36–64,67–72` | DEX file count `0` absent and `1` minimal, zero strings/truncations, exact coverage strings/status and singleton evidence for clean/no-code controls. Appended warning-path information is last. |
| `test_apk_lv4a.py:65–74,95–105,124–125,140,145–161,218–228,260–283` | Lazy worker count `0 → 2`, completed count equals the four fixtures. Replacement is `1`, started/finished `3/2`, and failure counter `1`. Busy/started is `1/2` and FIFO order is `[0,1,2]`. Explicit config workers/queue/timeout/memory `0/1/0.5/256.5`, fallback defaults, warning once per setting. Dev fields initially all `0`, then started/finished/size `1/1/2`. API recovery totals started/finished/timeout/memory/crash/cancelled-running/cancelled-waiting/busy/restarts/size `7/4/1/1/1/0/0/1/3/1`, with one live child before shutdown and no leaked child. |
| `test_apk_lv4b.py:139–145,191–221,244–253,283,312,340–341,354–361,377–384,405–406,452–453,468,526–534,555–558,572,651–662,705,728,743–745,807,821–834` | Exact counters and accounting equations for waiting/running cancellation, reply/cancel and timeout/cancel races, mass/FIFO recovery and transport disconnect. Mass snapshot started/cancelled-running/cancelled-waiting/busy/restarts/size `2/2/4/1/2/2`; API body-only read count `1`, reputation attempts `3`, parent fault call `1`. Dev payload exactly `10` integer keys in frontend row order. |
| `test_apk_optional.py:43–65,76–103,118–165` | Reputation matrix pins exact outcomes, one GET, no query/body, and `4` attempts across `6` timed-out lookups, with no additional attempt when the daily bucket is seeded with `500` entries. Legacy synthetic artifact version `1`, two specific permission features, coefficients/intercept, threshold `0.8`, invalid boundary inputs and vectors. Shipped metadata pins `209` features, `479` unique profiles, acceptance and positive AP-difference lower bound. |

#### Lv4b exact counter values

Tuple values follow the key order in each cited assertion. The counter search under [source inspection commands](#source-inspection-commands) prints these assertions directly.

| Location | Key order and expected values |
|---|---|
| `test_apk_lv4b.py:191,200–202` | Waiting cancellation `1`. Started `3`. Waiting/running/finished `1/1/2` after `4` submissions. |
| `test_apk_lv4b.py:216–221,247–253` | Before dispatch started/size `0/1`, then waiting/started/finished `1/1/1`. Running cancellation restarts `1`, and started/finished/running/timeout `2/1/1/0`. Each balances `2` submissions. |
| `test_apk_lv4b.py:283,312–316,340–341,354–361` | Reply first finished/running/restarts `1/0/0`. Cancel first running/restarts/finished `1/1/0`. Late/repeated snapshot started/finished/running/waiting/restarts/size `2/1/1/1/1/1`, other counters zero. Timeout is initially `0`. Final timeout/running/restarts `1/1/2`. |
| `test_apk_lv4b.py:377–384,405–406` | Mass-cancel snapshot values above, with size/finished `2/2` after recovery and `9` total submissions. FIFO after middle cancellation started/waiting/finished/timeout `3/1/2/1`, with `4` submissions. |
| `test_apk_lv4b.py:421,430,452–453,468,526–534,555–558,572` | Upload-disconnect and truncated upload leave all counters at zero. Waiting disconnect started/finished/restarts `1/0/1`. Running disconnect or handler cancellation restarts `1`. Busy/waiting `1/1`. Failed watcher finished/running/waiting `1/0/0`. |
| `test_apk_lv4b.py:651–662,705,728,743–745,807,821–834` | Socket close restarts/finished `1/0` before recovery, then started/finished/running `2/1/1`. Unsupported signature fails `0` schemes in the error control. Reputation requests `3`. Worker memory killed/restarts/finished `1/1/0`. Parent calls `1` and the dev endpoint exposes `10` counters. |

### Precedent from Lv3b

The [Lv3b worklog](../docs/handoff/apk_scan_worklog.md#lv3b-static-apk-signature-verification) records the exact edits. The full Lv3c digest changed from the historical hash listed above to the current hash. The projected digest stayed byte-identical. Lv1b added `signature_invalid` as supporting, moving mapping size `67 → 68` and supporting `20 → 21`, with categorised still `47`. Lv1c revised the note `808 → 916`, revised the certificate copy and regenerated `apk.json`. Lv3d changed the modern-signer fixture from `not_assessed` to `('partial', 'malformed')`. The worklog demonstrates how to document the exact old and new assertions for an intentional contract change.

## Predicted deliberate updates

**Expected** means a documented policy change can legitimately move the pin. **Would be a regression** means the assertion should still hold under the current roadmap. Which future builds actually fail is **not verified** because the implementations and their policy decisions are pending.

### Lv4c combined assessment

| Classification | Pins and decision |
|---|---|
| **Expected** | `test_apk_lv1b.py:229–232` currently equates reasons with the first three record titles. Replace that equality with assertions for the approved category-based ordering and top-three limit, while still asserting full evidence projection and Report parity. Review `test_apk_lv1c.py:379–401,443–448` where the first reason drives displayed permission order and frontend fixture reasons are fixed. |
| **Expected** | `test_apk_lv1c.py:430–448` requires regeneration for changed Report JSON, plus matching explicit verdict/reason assertions for affected fixture rows. `test_apk_lv3c.py:255–258` full digest moves if that fixture changes. Its projected digest moves only if retained fields such as level, reasons or evidence change. The ordinary clean fixture may retain both digests if its Report stays byte-identical. |
| **Expected** | Reason selection candidates include `test_apk_lv1.py:48–52,76–80,131–141` (gambling explanation placement), `test_apk_lv3b.py:99,545,561,570,598` (signature priority/evidence position), and `test_apk_lv3e1.py:98–102` (no base plus disguise). Update exact positions only where the approved ordering applies. If the policy merges or retiers existing public evidence, review the exact India fixture sets (`test_apk_india_suite.py:21–37`), in particular L3 and G2/G3/G7, and overlap controls in `test_apk_l1a.py:195–307`, `test_apk_l1b.py:77–121`, and `test_apk_l2b.py:46–109`. Current shared inputs and unresolved policy are recorded in the [evidence inventory](lv4c_evidence_inventory.md#possible-double-counting). |
| **Expected** | `test_apk_lv1b.py:165–199` only needs a registry or producer-shape edit if the approved implementation actually adds, removes, reclassifies, or relocates an emitter. Moving presentation and reason ranking alone leaves the evidence counts applicable. `test_apk_lv1b.py:479–500` and `test_apk_lv1c.py:67–117` need exact updates only if category eligibility or presentation order changes. |
| **Would be a regression** | Lowering a hard warning through coverage or deduplication, double credit for the same observation, or treating an informational SDK finding as an unconditional warning. Preserve signature failure, answer escalation and DEX floors, no-code/protected-code behavior (`test_apk_lv3e2.py:21–72`, `test_apk_l2b.py:95–109`, `test_apk_lv3b.py:95–110,533–603)) and readable/unreadable posture. Current answer stacking and coverage precedence remain the reference pending an explicit policy decision. |
| **Would be a regression** | Direct/pool/API parity or cancellation failures, schema drift, loss of signature/hash evidence, parser/budget changes or a different benchmark recipe/split. `test_apk_lv3a.py:103–111` must still isolate verdict-neutral structure changes unless the design explicitly makes that coverage distinction assessment-relevant. |

### Level 5 model replacement

| Classification | Pins and decision |
|---|---|
| **Expected** | Lv5a comparison alone need not cause runtime pin edits. If an accepted model ships in Lv5b, update `test_apk_optional.py:117–165` for the actual safe model loader, new eligibility/vector/metadata contract, `apps.malware_model` and accepted/absent/rejected behavior. The old `209/479` values describe the legacy artifact. A no-winner outcome needs an explicit test of the shipped-off policy. Preserve historical baseline assertions if the legacy scorer remains a supported comparator. |
| **Expected** | `test_apk_lv1b.py:165–199,488–492` currently records `apps.permission_profile` as supporting. A direct supporting-ID replacement can leave `68/21/47` unchanged while still requiring exact name/source/producer checks to change. Retaining both IDs, retiring the old ID without a replacement, or shipping category evidence can change those counts. Category model output can also affect `test_apk_lv1c.py:67–117,156–161`, since the category copy currently rejects source `model`. |
| **Expected** | If serving code begins consuming `features_v2`, deliberately update the zero-runtime-consumer expectation at `test_apk_lv2b.py:161–168` to the approved callers and preserve extractor isolation at `172–178`. The actual winner, threshold, artifact digest and callers are **not verified** because they depend on selection and the shipped loader. |
| **Expected** | The frontend fixture lock, Lv3c digests and India fixture expectations move only if the tested profile or harness changes. `tests/test_apk.py:95–98` isolates the legacy model path, and `frontend/scripts/dump_apk_fixture.py:57–61` disables the optional model. Carry that isolation forward. Review the signed pool parity setup at `test_apk_lv3b.py:746–763` if its restored artifact path changes. |
| **Would be a regression** | Changing the locked recipe digest, ordered feature vector or frozen split memberships to accommodate a model result, raising a model-only result above Suspicious, suppressing a rule floor, or making the scanner depend on an accepted artifact to produce a Report. Preserve opt-in reputation behavior at `test_apk_optional.py:32–114`, no execution on model load, protected-holdout gating and direct/pool/API parity. |

### Level 6 impersonation and research export

| Classification | Pins and decision |
|---|---|
| **Expected** | P1 in `tests/fixtures_apk_india.py:175–177` is the deliberately pinned gap. A supported brand claim outside its official namespace should meet the existing Suspicious floor target. Update the current level, exact evidence sets, category tuple and status together at the fixture. `test_apk_india_suite.py:21–37` then checks the new outcome. If the new rule fires in P2/P3/P4, account for any new ID in the exact sets while retaining catalogue-copycat, signer-mismatch and existing hidden-app evidence. The final brand list and new finding ID are **not verified** because the approved rule is pending. [Impersonation inventory](lv6a_impersonation_inventory.md#open-questions-for-lv6a) |
| **Expected** | New upload IDs or attributed sources require exact edits to `test_apk_lv1b.py:165–199,235–248,479–500` and possibly Lv1c basis/source/fallback expectations (`test_apk_lv1c.py:67–117,126–171`). Loader combinations may change exact DEX/report ID sets where their predicates truly match (`test_apk_l2b.py:46–109`, `test_apk_lv3c.py:48–80,247–280`). Frontend JSON and Report hashes move only for fixtures that gain evidence or change other serialized fields. |
| **Would be a regression** | Promoting a generic mismatch or an ordinary brand mention without the approved identity claim, removing existing copycat or signer-mismatch protection, or treating a privacy profile as a verdict by itself. Keep benign controls, including B2 in `tests/fixtures_apk_india.py:187`, and the signer integrity guarantees in `test_apk_lv3b.py:533–578` and `test_apk_lv3d.py:89–110`. |
| **Would be a regression** | Lv6b changing public Report schema or embedding raw strings in research output. The [roadmap owner decision](../docs/plans/apk_levels.md#13-open-owner-decisions) keeps the export separate. API, pool, coverage and frozen benchmark pins still apply. |

## Count commands

Run from the workspace root. The syntax-only count used the existing read-only fallback virtual environment because this worktree has no `.venv/bin/python`. It parses source ASTs and imports standard-library modules only. It parses tests as text.

```sh
rg -c '^\s*(async )?def test_' tests/test_apk_*.py | sort
rg --files tests -g 'test_apk_*.py' | wc -l
```

```sh
/Users/kiyo/scam-project/.venv/bin/python -B - <<'PY'
import ast
from math import prod
from pathlib import Path

def tree(path):
    return ast.parse(Path(path).read_text())

def assignment(path, name):
    return next(n.value for n in tree(path).body if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == name for t in n.targets))

def size(node):
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return len(node.elts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return size(node.left) + size(node.right)
    if isinstance(node, (ast.Name, ast.Attribute)):
        return sizes[ast.unparse(node)]
    if isinstance(node, ast.Call):
        if ast.unparse(node.func) in {'list', 'sorted', 'get_args'}:
            return size(node.args[0])
        if ast.unparse(node.func) == 'itertools.product':
            return prod(map(size, node.args)) ** ast.literal_eval(node.keywords[0].value)
    raise ValueError(ast.dump(node))

sizes = {
    'CASES': size(assignment('tests/fixtures_apk_india.py', 'CASES')),
    'DeliverySource': size(assignment('src/shield/apps/context.py', 'DeliverySource').slice),
    'terms.PACKER_LIBRARIES': size(assignment('src/shield/apps/behaviour_terms.py', 'PACKER_LIBRARIES').args[0]),
}
sizes['CORPUS'] = size(assignment('tests/test_apk_lv1b.py', 'CORPUS'))
sizes['READABLE'] = sizes['CORPUS'] - sum(
    isinstance(row.elts[0], ast.Constant) and row.elts[0].value == 'C4-unreadable'
    for row in assignment('tests/test_apk_lv1b.py', 'CORPUS').elts)
for path, names in {
    'l1b': ('CHOICES',), 'lv3b': ('MALFORMED', 'UNSUPPORTED'),
    'lv3e1': ('APP_TYPES', 'UNEXPECTED_TYPES', 'DOC_TYPES'),
}.items():
    for name in names:
        sizes[name] = size(assignment(f'tests/test_apk_{path}.py', name))

def factor(d):
    name = ast.unparse(d)
    if name in {'corpus', 'readable_corpus'}:
        return sizes['CORPUS' if name == 'corpus' else 'READABLE']
    if isinstance(d, ast.Call) and ast.unparse(d.func) == 'pytest.mark.parametrize':
        if isinstance(d.args[1], ast.Attribute):
            return sizes[ast.unparse(d.args[1])]
        return size(d.args[1])
    if isinstance(d, ast.Call) and ast.unparse(d.func) == 'pytest.mark.skipif':
        return 1  # marks do not change case count
    raise ValueError(ast.dump(d))

total = [0, 0]
for path in sorted(Path('tests').glob('test_apk_*.py')):
    root = tree(path)
    defs = [n for n in root.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            and n.name.startswith('test_')]
    assert not any(isinstance(n, ast.ClassDef) and n.name.startswith('Test') for n in root.body)
    weights = [(n.lineno, prod(map(factor, n.decorator_list))) for n in defs]
    cases = sum(count for _, count in weights)
    print(path.name, len(defs), cases, ', '.join(f'{line}×{n}' for line, n in weights if n != 1))
    total[0] += len(defs)
    total[1] += cases
print('total', *total, 'corpus', sizes['CORPUS'], 'readable', sizes['READABLE'])
PY
```

## Source inspection commands

The source locations in each table identify what to read for exact copy, evidence sets or ordered collections. The following searches and AST extraction were used to locate count, hash and byte assertions without importing the checker. The AST pass redacts strings.

```sh
rg -n -o -i '\b[0-9a-f]{32,128}\b|(?<=\x27)[0-9a-f](?=\x27 \* 64)' --pcre2 tests/test_apk_*.py
rg -n '^#{1,5} .*(Lv3b|Lv4c|Level 5|Lv5|Level 6|Lv6)|test_apk_lv3[abc]\.py|evidence.hash|pin edit|digest pin|bytes pin' docs/handoff/apk_scan_worklog.md | tail -65
rg -n '^#|Lv4c|Lv5|Lv6' docs/plans/apk_levels.md
rg -n '^def test_|^\s*assert' tests/test_apk_lv4b.py | rg -n 'stats|snapshot|receive_calls|calls ==|len\(|schema|^.*def test_dev' | cut -c 1-220
```

```sh
/Users/kiyo/scam-project/.venv/bin/python -B - <<'PY'
import ast
from pathlib import Path

class Redact(ast.NodeTransformer):
    def visit_Constant(self, node):
        if isinstance(node.value, (str, bytes)):
            return ast.copy_location(ast.Constant('_'), node)
        return node

def numeric(node):
    return any(isinstance(n, ast.Constant) and type(n.value) in {int, float} for n in ast.walk(node))

for p in sorted(Path('tests').glob('test_apk_*.py')):
    print(p.name)
    t = ast.parse(p.read_text())
    for f in (n for n in t.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")):
        hits = []
        for n in sorted(ast.walk(f), key=lambda x: getattr(x, 'lineno', 0)):
            if isinstance(n, ast.Assert) and (numeric(n.test) or
                any(isinstance(a, ast.Attribute) and a.attr in {
                    'model_dump','model_dump_json','content','body','read_bytes','hexdigest','reason','reasons'
                } for a in ast.walk(n.test))):
                hits.append(f'{n.lineno} {ast.unparse(Redact().visit(n.test))}')
        if hits:
            print(f.name, '\n ', '\n  '.join(hits))
PY
```

### Registered split digests

Command run against the tracked preregistration and output of the digest literals. The fallback verification below independently compared raw bytes to these pins.

```sh
rg -n '^\| `[^`]+\.csv` \| `[a-f0-9]{64}` \|' docs/plans/apk_benchmark_prereg_v1.md
```

```text
11:| `dev_test.csv` | `343116251fa5c495c4fd78b915072c7b0246d268b833341b690b29eef6881066` |
12:| `families.csv` | `2fabc38678af9debd9caebab9d8e73305f6114bace1e0fd1bf0bba870884ca89` |
13:| `final_holdout.csv` | `62dea32bcdfe338479231eaefe60b2c25b5bf64e99ca0f7c031c5c72d04d920f` |
14:| `time_dev_test.csv` | `ce0663036f89b970d823db8944493d8e054b8082f6a2e34c2480c7ae00db8fbd` |
15:| `time_train.csv` | `f9c391e918ce60d364c27347b8c31256f840d8abf0dbe9c64c2af283a4f591cd` |
16:| `time_validation.csv` | `eef9ce92d3bb7043feab1e90e2ee9678141ec64c068e5df71e5bba916dd68e26` |
17:| `train.csv` | `bc15a76476e84cba53b73538cd1f0679e03f65d5710ab98d4a53ba95f24b2250` |
18:| `validation.csv` | `e34993dca8fc6db9d16fd70ce2c510fd0b5ce2abdd3c354530d67650ddf05d3c` |
```

### Read-only fallback

The ignored benchmark split CSVs, KronoDroid feature ZIPs, RBI list, permission-model JSON and its metadata are absent in the worktree. They were read at the same paths under `/Users/kiyo/scam-project`. All split digest comparisons matched, including byte integrity for the final membership file. The digest check streamed the files without parsing or scoring membership rows. Both feature archive SHA-256 values were present in the tracked source registry. Inner CSV digests and header/bit checks are **not verified** because archive members were left unopened in this audit. The RBI and model JSON parse as objects and the old model metadata assertions match. Model scoring, live API and pool behavior, and recomputed Report digests are **not verified** because no checker or test code was executed.

```sh
/Users/kiyo/scam-project/.venv/bin/python -B - <<'PY'
from hashlib import file_digest
import json
from pathlib import Path
import re

root = Path('/Users/kiyo/scam-project')
def location(path):
    local = Path(path)
    return local if local.is_file() else root / local
def sha(path):
    with location(path).open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()

prereg = Path('docs/plans/apk_benchmark_prereg_v1.md').read_text()
for name, expected in re.findall(r'^\| \x60([^ \x60]+\.csv)\x60 \| \x60([a-f0-9]{64})\x60 \|$', prereg, re.M):
    path = 'data/reference/apk_benchmark/v1/' + name
    print(location(path), 'digest_matches_prereg', sha(path) == expected)
for name in ('real_malware_v1.zip', 'real_legitimate_v1.zip'):
    path = 'data/reference/apk_kronodroid/' + name
    sources = Path('data/sources.yaml').read_text()
    actual = sha(path)
    print(location(path), 'archive_digest_in_sources_yaml', actual in sources)
path = 'data/reference/rbi_digital_lending_apps.json'
print(location(path), 'json_type', type(json.loads(location(path).read_text())).__name__)
path = 'models/apk/permission_classifier_v1.json'
print(location(path), 'json_type', type(json.loads(location(path).read_text())).__name__)
path = 'models/apk/permission_classifier_v1.meta.json'
meta = json.loads(location(path).read_text())
print(location(path), {k: meta[k] for k in ('accepted', 'features', 'unique_permission_profiles')},
      'positive_ap_lower_bound', meta['confidence_intervals']['ap_minus_prior'][0] > 0)
PY
```

## Working tree

```sh
git status --short
git diff --exit-code -- . ':(exclude)reports/apk_test_map.md'
git diff --cached --exit-code -- . ':(exclude)reports/apk_test_map.md'
```

Both diff commands returned no output and exited successfully.

```text
?? reports/apk_test_map.md
```
