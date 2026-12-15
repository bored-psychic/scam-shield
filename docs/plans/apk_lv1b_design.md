# Lv1b design: threat categories, evidence records and coverage for the APK file check

Design only, written 2026-11-22 on branch `apk-levels` at `5afc33e` (Lv1a-F6). Input: `docs/plans/apk_levels.md` sections 1, 3.1–3.3, 4 and 4.1. No code, test or other document was changed to write it. A Sonnet high-effort build run implements it. Everything the build needs to decide is decided here, apart from the four owner questions in section 3.3. Where the owner has not answered, the build uses the recommended answer.

**Schema 6 unchanged.** No new dependency. No verdict changes. Every Report the APK path returns today is returned byte for byte after Lv1b. That covers level, evidence and its order, reasons, advice, facts and note. Signals stay monotonic, because the level logic is not touched.

## 0. Summary

- The APK upload path (`check_apk`) can emit **65 evidence ids**. 46 map to a threat category and 19 are supporting information. By category: `loan_predatory` 6, `gambling_real_money` 9 (one of them, `dex_webview`, only at its Likely tier), `phishing_impersonation` 3, `sms_otp_theft` 5, `spyware_data_theft` 4, `banking_overlay` 5, `dropper_loader` 4, `device_control` 7, `adware_riskware` 0 and `code_not_visible` 3.
- The name-lookup path (`engine.lookup`) emits 4 ids, and the answers-only questionnaire path emits 8 ids. Both lists are recorded in section 2.2 for later. Lv1b maps the APK upload path only.
- New modules: `src/shield/apps/threat_labels.py`, with the categories, the mapping and the category summary, and `src/shield/apps/evidence.py`, with `EvidenceRecord`, its constructors, the source vocabulary and the coverage rows. `apk.py` gains `analyse_apk()`, which returns the Report, the records and the coverage rows. `check_apk()` becomes a one-line wrapper. `gambling_content.py` gains one field and one `finally` block, so that resource-table coverage can be told apart from bundled-text coverage.
- Coverage recommendation: **option (b)**. Coverage is computed and tested in Lv1b and stays internal. Lv1c adds the `coverage_<part>` facts together with the UI work. See section 7.3. The plan's Lv1b row says (a), so this is owner question Q1.
- Finding for the build and for Lv1c: `frontend/src/lib/__fixtures__/apk.json` is already stale against HEAD. 7 of its 8 reports differ from what `frontend/scripts/dump_apk_fixture.py` produces today, because of Lv1a wording, order and evidence changes (section 7.3). No test locks it. The build records this in BUGS.md and does not regenerate the file.

## 1. Scope

In scope:
1. Threat categories as data (`threat_labels.py`).
2. One internal `EvidenceRecord` per finding. The Report's evidence and reasons are built from the records.
3. Seven coverage rows per analysis, derived from existing parser state plus one new resource-table field.
4. A pure category-summary function, computed and tested but not displayed.
5. Tests, a golden comparison of every APK report produced by the existing test suites, and an owner-file check.

Not in scope: any change visible in a Report or the UI; Report facts for coverage or categories (Lv1c); the lookup and questionnaire-only paths; DEX structure, SDK scope and signature verification (Level 3); BUGS.md fixes.

## 2. Evidence ids

### 2.1 Table A: every evidence id the APK upload path can emit, with its mapping

Each id appears exactly once. The `apps.` prefix is omitted in the id column; the code uses `apps.<id>`.

- "Emitted at" gives the file and line of the call that creates the finding. `ms` is `src/shield/apps/manifest_signals.py`, reached through `apk.py:246-247`. `bs` is `src/shield/apps/behaviour_signals.py`, reached through `apk.py:281-283`. `engine` is `src/shield/apps/engine.py`.
- "Tier" is the record tier: `info` for NEUTRAL or UNKNOWN effect, `suspicious` for CAUTION, `likely` for DANGER.
- "Evidence.source today" is the free-text string in today's Report, kept unchanged. DMM stands for `"Declared manifest metadata"`, the default of `signal()` at `apk.py:185`. DEXM stands for `"DEX string tables and manifest/directory metadata"`, set at `apk.py:284`. SA stands for `"Supplied answers"` (`engine.py:10`). SAC stands for `"Supported APK content"`.
- "Category" is the threat category. "supporting" means supporting information, category `None`.
- "Record source" is the section 3.2 source value, with `bundled_text` added (section 5.3).

| # | id | Emitted at | Tier | Evidence.source today | Category | Record source |
|---|---|---|---|---|---|---|
| 1 | `apk_unreadable` | `apk.py:141` (`unreadable()`; returned at `apk.py:174`, `178`, `183`, and by the API directly) | info (unknown) | none | supporting | `archive_layout` |
| 2 | `signer_mismatch` | `apk.py:217` | likely | DMM | `phishing_impersonation` | `catalogue` |
| 3 | `copycat` | `apk.py:221` | suspicious | DMM | `phishing_impersonation` | `catalogue` |
| 4 | `label_package_mismatch` | `apk.py:231` | info | DMM | supporting | `manifest` |
| 5 | `gambling_disguised` | `apk.py:234` | suspicious | DMM | `gambling_real_money` | `manifest` |
| 6 | `loan_disguised` | `apk.py:237` | suspicious | DMM | `loan_predatory` | `manifest` |
| 7 | `gambling_name_weak` | `apk.py:240` | info | DMM | `gambling_real_money` | `manifest` |
| 8 | `gambling_keywords` | `apk.py:243` | suspicious | DMM | `gambling_real_money` | `manifest` |
| 9 | `no_launcher` | `ms:136` | info | DMM | `device_control` | `manifest` |
| 10 | `hidden_sensitive` | `ms:139` | suspicious | DMM | `device_control` | `manifest` |
| 11 | `launcher_unknown` | `ms:142` | info | DMM | supporting | `manifest` |
| 12 | `unusual_label` | `ms:146` | suspicious | DMM | `phishing_impersonation` | `manifest` |
| 13 | `package_management` | `ms:150` | info | DMM | `dropper_loader` | `manifest` |
| 14 | `accessibility_packages` | `ms:153` | suspicious | DMM | `banking_overlay` | `manifest` |
| 15 | `old_target_sdk` | `ms:156` | info | DMM | supporting | `manifest` |
| 16 | `old_target_dangerous` | `ms:159` | suspicious | DMM | supporting | `manifest` |
| 17 | `boot_service` | `ms:162` | info | DMM | `device_control` | `manifest` |
| 18 | `icon_label_metadata` | `ms:166` | info | DMM | supporting | `manifest` |
| 19 | `accessibility_sensitive` | `ms:169` | likely | DMM | `banking_overlay` | `manifest` |
| 20 | `admin_hidden` | `ms:172` | likely | DMM | `device_control` | `manifest` |
| 21 | `notification_listener` | `ms:175` | suspicious | DMM | `sms_otp_theft` | `manifest` |
| 22 | `notification_sms` | `ms:178` | likely | DMM | `sms_otp_theft` | `manifest` |
| 23 | `sms_interception` | `ms:181` | suspicious | DMM | `sms_otp_theft` | `manifest` |
| 24 | `exported_unguarded` | `ms:184` | info | DMM | supporting | `manifest` |
| 25 | `export_unknown` | `ms:187` | info | DMM | supporting | `manifest` |
| 26 | `debuggable` | `ms:191` | info | DMM | supporting | `manifest` |
| 27 | `debug_configuration_unknown` | `ms:194` | info | DMM | supporting | `manifest` |
| 28 | `debug_certificate` | `ms:197` | suspicious | `"Readable v1 signer-certificate metadata"` (`apk.py:248`) | supporting | `certificate` |
| 29 | `cleartext` | `ms:200` | info | DMM | supporting | `manifest` |
| 30 | `sms` | `apk.py:259` | suspicious | DMM | `sms_otp_theft` | `manifest` |
| 31 | `accessibility` | `apk.py:261` (loop tuple; `signal` at `apk.py:267`) | suspicious | DMM | `banking_overlay` | `manifest` |
| 32 | `overlay` | `apk.py:262` (same loop) | suspicious | DMM | `banking_overlay` | `manifest` |
| 33 | `device_admin` | `apk.py:263` (same loop) | suspicious | DMM | `device_control` | `manifest` |
| 34 | `install` | `apk.py:264` (same loop) | suspicious | DMM | `dropper_loader` | `manifest` |
| 35 | `privileged_install` | `apk.py:265` (same loop) | suspicious | DMM | `dropper_loader` | `manifest` |
| 36 | `contacts_sms` | `apk.py:269` | suspicious | DMM | `spyware_data_theft` | `manifest` |
| 37 | `loan_profile` | `apk.py:278` | suspicious; likely with loan wording | DMM | `loan_predatory` | `manifest` |
| 38 | `dex_telegram` | `bs:21` | suspicious; likely with SMS or contacts permissions | DEXM | `spyware_data_theft` | `dex_strings` |
| 39 | `dex_destination` | `bs:25` | info; suspicious with `dex_telegram` or `sms_interception` | DEXM | `spyware_data_theft` | `dex_strings` |
| 40 | `dex_loading` | `bs:31` | suspicious | DEXM | `dropper_loader` | `dex_strings` |
| 41 | `dex_sms` | `bs:34` | likely | DEXM | `sms_otp_theft` | `dex_strings` |
| 42 | `dex_clipboard_upi` | `bs:37` | suspicious | DEXM | `spyware_data_theft` | `dex_strings` |
| 43 | `dex_accessibility_overlay` | `bs:41` | likely | DEXM | `banking_overlay` | `dex_strings` |
| 44 | `dex_control` | `bs:45` | suspicious | DEXM | `device_control` | `dex_strings` |
| 45 | `dex_shell` | `bs:48` | suspicious | DEXM | `device_control` | `dex_strings` |
| 46 | `dex_webview` | `bs:53` | info; likely with a gambling name | DEXM | `gambling_real_money` **at likely only**; supporting at info | `dex_strings` |
| 47 | `dex_contacts_network` | `bs:57` | suspicious; likely with the loan profile | DEXM | `loan_predatory` | `dex_strings` |
| 48 | `packed_library` | `bs:61` | info | DEXM | `code_not_visible` | `archive_layout` |
| 49 | `packed_assets` | `bs:65` | info | DEXM | `code_not_visible` | `archive_layout` |
| 50 | `rbi_unlisted` | `apk.py:298` | suspicious | DMM | `loan_predatory` | `rbi_list` |
| 51 | `ap11_context` | `engine:113`, through `apk.py:306-315` (detail replaced at `apk.py:313`) | likely | SA | supporting | `answers` |
| 52 | `delivery` | `engine:121`, through `apk.py:306-315` | suspicious | SA | supporting | `answers` |
| 53 | `ap11_filename` | `engine:125`, through `apk.py:306-315` | suspicious | SA | supporting | `answers` |
| 54 | `source_unknown` | `engine:138`, through `apk.py:306-315` | info (unknown) | SA | supporting | `answers` |
| 55 | `gambling_source` | `apk.py:317` | likely | `"Declared manifest metadata and supplied answers"` (`apk.py:318`) | `gambling_real_money` | `answers` |
| 56 | `loan_answer` | `apk.py:320` | suspicious; likely when the level is already Suspicious or higher | SA (`apk.py:323`) | `loan_predatory` | `answers` |
| 57 | `deposit_answer` | `engine:91` (appended at `engine:98`), through `apk.py:324-327` | suspicious; likely when the level was already Suspicious or higher | SA | `gambling_real_money` | `answers` |
| 58 | `advance_fee_answer` | `engine:93` (appended at `engine:98`), through `apk.py:324-327` | as for #57 | SA | `loan_predatory` | `answers` |
| 59 | `permission_profile` | `apk.py:333` | suspicious | `"Local public-data permission classifier"` (`apk.py:335`) | supporting | `model` |
| 60 | `hash_malicious` | `apk.py:347` | likely | `"VirusTotal file-hash report"` (`apk.py:348`) | supporting | `hash_reputation` |
| 61 | `gambling_content` | `apk.py:357` | suspicious | SAC | `gambling_real_money` | `resources` or `bundled_text` (section 6.2) |
| 62 | `gambling_content_partial` | `apk.py:360` | info | SAC | `gambling_real_money` | `resources` or `bundled_text` |
| 63 | `gambling_code_strings` | `apk.py:363` | info | SAC | `gambling_real_money` | `dex_strings` |
| 64 | `code_visibility` | `apk.py:379` | info (unknown) | `"Archive directory metadata"` | `code_not_visible` | `archive_layout` |
| 65 | `apk_no_signals` | `apk.py:383` | info (neutral) | none | supporting | `archive_layout` |
| 66 | `signature_invalid` | `apk.py` (Lv3b, before the catalogue comparison) | likely | `"APK signature check"` | supporting (OWNER DECISION OD4, docs/plans/apk_lv3b_design.md) | `signature` |

Totals: 46 categorised plus 19 supporting, 65 in all.

Ids in the code that the APK upload path never emits:
- `answers_only` (`engine:136`): dropped at `apk.py:310`.
- The questionnaire's own `loan_answer` (`engine:130`) cannot fire through `check_apk`. `apk.py:306` passes only the delivery source, context and file name, so `loan_access` is `None` there. The id is still emitted, by `signal()` at `apk.py:320` (#56). For the same reason, `questionnaire()` never reaches `payment_answers` with answers through this path; #57 and #58 come from `apk.py:324`.

### 2.2 Other app paths (recorded for later; not mapped in Lv1b)

Name lookup, `engine.lookup` (`src/shield/api/main.py:211`):

| id | Emitted at | Effect |
|---|---|---|
| `catalog_miss` | `engine:52` | unknown |
| `rbi_package` | `engine:52` | neutral |
| `gambling_keywords` | `engine:63` | caution |
| `rbi_unlisted_lending` | `engine:72` | danger |

Answers-only questionnaire, `engine.questionnaire` called by the API without a file (`main.py:211-213`): `ap11_context` (113), `delivery` (121), `ap11_filename` (125), `loan_answer` (130), `deposit_answer` and `advance_fee_answer` (91, 93, through 133), `answers_only` (136), `source_unknown` (138).

When these paths get records, `rbi_unlisted_lending` belongs with `loan_predatory` and `rbi_package` and `catalog_miss` with supporting information. That is for a later slice.

### 2.3 Reasoning for the Lv1a ids and the ids that section 3.1 does not name

- `label_package_mismatch` (Lv1a, F3): supporting. On its own the finding is Noted, because ordinary apps can put a brand label on an older package name. It says nothing about which threat. Its combinations that do carry a threat have their own ids, `gambling_disguised` and `loan_disguised`. See Q4.
- `gambling_disguised` (Lv1a, F3 and F4): `gambling_real_money`. Plan F4 names this category.
- `loan_disguised` (Lv1a, F3): `loan_predatory`. It is the loan counterpart of `gambling_disguised`. It fires only on core lending words in the label (`lending.core_words`). See Q4.
- `gambling_name_weak` (Lv1a, F4): `gambling_real_money` at info tier. A rummy-name clue points at real-money rummy. Its info tier keeps it out of the category summary.
- `gambling_content` (Lv1a-F6): `gambling_real_money`. Betting wording together with deposit or withdrawal wording in the app's own text is the category's definition.
- `gambling_content_partial` (Lv1a-F6): `gambling_real_money` at info tier. It is betting wording without money wording: a weaker sign of the same category.
- `gambling_code_strings` (Lv1a-F6): `gambling_real_money` at info tier. Its detail already says the strings can come from bundled libraries. Lv3c can later set `scope = sdk_code`.
- `old_target_sdk` and `old_target_dangerous`: the `old_target_*` entry under supporting information in section 3.1.
- `deposit_answer` and `advance_fee_answer`: section 3.1 names them in prose ("deposit-to-play answer", "advance-fee answer").
- `ap11_context`, `delivery`, `ap11_filename` and `source_unknown` (not in 3.1): supporting. They describe how the file arrived, from the user's answers, not what the file contains. No approved category describes delivery, and Lv1b may not add one (hard rule 4). See Q3.
- `permission_profile` (not in 3.1): supporting. The local classifier was trained on malware-or-benign labels with no category (`reports/apk_classifier_v1.md`). The dataset note in 3.1 says such malware "counts for the general malware model only". See Q3.
- `hash_malicious` (not in 3.1): supporting. The provider reports detections without a category this project can map. See Q3.
- `apk_no_signals` and `apk_unreadable` (not in 3.1): supporting. They are status records, not findings.
- `dex_webview`: section 3.1 says "with gambling wording". `behaviour_signals.py:55` makes the tier `likely` exactly when `gambling` (the name keywords) is true and `info` otherwise. The category therefore follows the tier: `gambling_real_money` at `likely`, supporting at `info`. No owner question; this is the plan's rule written in code.
- Entries in section 3.1 that are not evidence ids: `gambling_assessment` is a Fact key (`apk.py:365`) that summarises #61–#63. `su` is a DEX marker (`dex_strings.py:280-281`) that feeds `dex_shell`. Neither is emitted as Evidence, so the replacement rows in section 11 drop them.

### 2.4 Owner questions

**OWNER QUESTION Q1: keep coverage internal in Lv1b.** The plan's Lv1b row says "Add a coverage list as Report facts with keys `coverage_<part>`". This design recommends option (b): compute and test the coverage in Lv1b and add the facts in Lv1c with the UI work. Reasons in section 7.3. **Recommended answer: (b).** If the owner chooses (a), the build follows section 7.4 instead of section 7.3, and the golden check expects exactly the seven appended facts as differences.

**OWNER QUESTION Q2: a part with zero members counts as `complete`.** When an APK has no `classes*.dex`, the DEX-strings row is `complete` with `files = 0`, not `not_assessed`. The same applies to bundled text with zero text candidates. Section 3.3 says "No warning signs found" may only be shown when manifest and DEX coverage are `complete` or `partial`, and calls this "the existing rule, now written down". If zero DEX members counted as `not_assessed`, that rule would turn today's No warning signs found into Can't judge for every DEX-less file, a verdict change Level 1 does not allow. **Recommended answer: `complete` with a zero count.** Lv1c's wording must say that the file contained no code files, never "code examined". Lv3a revisits DEX-less files, for example code shipped in assets.

**OWNER QUESTION Q3: level-raising ids that map to supporting information.** These raise the level but have no category: `ap11_context` (Likely), `ap11_filename` and `delivery` (Suspicious), `permission_profile` (Suspicious) and `hash_malicious` (Likely). `debug_certificate` and `old_target_dangerous` (Suspicious) are already supporting in section 3.1. As a result, the Lv1c "What this file shows" summary can be empty, or can leave out the main reason, for a Suspicious or Likely file. Those findings still appear under the existing headings ("Source of the file", "Access requested" and others). **Recommended answer: keep them as supporting information.** No new category is added in Level 1. Lv1c shows no summary line for a file whose raising findings are all supporting, and a later category for "delivery pretext" would be a separate owner decision.

**OWNER QUESTION Q4: two Lv1a ids.** `label_package_mismatch` maps to supporting information, not to `phishing_impersonation` or `device_control`. `loan_disguised` maps to `loan_predatory`, although the category definition ("unlisted, asks for invasive access, or asks for fees first") does not name disguise. **Recommended answer: as stated.** The threat is carried by the combination ids (`gambling_disguised` to gambling, `loan_disguised` to loan). A bare mismatch is Noted and threat-neutral.

## 3. Category constants (`threat_labels.py`)

The values are verbatim from section 3.1, in its order. Every category starts at stage `indicator`.

| id | name | definition |
|---|---|---|
| `loan_predatory` | Predatory loan app signs | Loan app that is unlisted, asks for invasive access, or asks for fees first |
| `gambling_real_money` | Real-money gambling signs | Betting, satta, colour prediction or real-money rummy, with deposit or withdrawal |
| `phishing_impersonation` | Impersonation signs | Copies a known app's name or identity |
| `sms_otp_theft` | SMS or OTP interception signs | Reads, intercepts or forwards SMS or notifications |
| `spyware_data_theft` | Personal-data collection signs | Collects contacts, call logs or media and has an outbound channel |
| `banking_overlay` | Screen-control signs | Accessibility or overlay abuse that can read or cover other apps |
| `dropper_loader` | Hidden-installer signs | Loads or installs code after installation |
| `device_control` | Device-control signs | Hides itself, persists, administers the device, or uses root or a shell |
| `adware_riskware` | Adware or riskware (model only) | Dataset category only; no runtime rule |
| `code_not_visible` | Code could not be inspected | Protected or opaque code |

## 4. `src/shield/apps/threat_labels.py`

Pure data and lookups. Imports: `dataclasses`, `types.MappingProxyType` and `typing` only. No I/O, and no import of other `shield` modules, so that `evidence.py` can import it without a cycle.

```python
"""Lv1b: the approved APK threat categories (docs/plans/apk_levels.md 3.1) and the evidence-id mapping. Pure data; no I/O."""
from dataclasses import dataclass
from types import MappingProxyType
from typing import Iterable, Literal

Stage = Literal['indicator', 'detector']
RAISING_TIERS = frozenset(('suspicious', 'likely'))


@dataclass(frozen=True)
class Category:
    id: str
    name: str
    definition: str
    stage: Stage = 'indicator'


CATEGORIES: tuple[Category, ...] = (...)          # the 10 rows of section 3, in that order, stage 'indicator'
IDS: tuple[str, ...] = tuple(c.id for c in CATEGORIES)


class UnknownEvidenceId(KeyError):
    """An evidence id, or a tier of a tier-dependent id, with no mapping."""


# Every id of Table A, keyed 'apps.<id>'. Value: a category id, or None for supporting information.
MAPPING: MappingProxyType   # 65 entries; 'apps.dex_webview' -> 'gambling_real_money' (TIER_RULES decides)
TIER_RULES = MappingProxyType({
    'apps.dex_webview': MappingProxyType({'likely': 'gambling_real_money', 'info': None}),
})


def category_of(evidence_id: str, tier: str) -> str | None:
    """Raises UnknownEvidenceId for an id not in MAPPING, or a tier a TIER_RULES entry does not list."""

def name_of(category_id: str) -> str: ...           # KeyError for an unknown category id
def names() -> tuple[tuple[str, str], ...]: ...     # ((id, name), ...) in IDS order
def supporting_ids() -> frozenset[str]: ...        # ids whose MAPPING value is None (dex_webview is not among them)
def categories_found(records: Iterable) -> tuple[str, ...]:
    """Section 8."""
```

`category_of` logic: if `evidence_id not in MAPPING`, raise `UnknownEvidenceId(evidence_id)`. If the id has a `TIER_RULES` entry, return `rule[tier]`, or raise `UnknownEvidenceId` when the tier is missing. Otherwise return `MAPPING[evidence_id]`. The exception message holds only the id and the tier, both code literals and never input text.

## 5. `src/shield/apps/evidence.py`

Imports: `dataclasses` (`dataclass`, `replace`, `fields`), `re`, `types.MappingProxyType`, `typing` (`Literal`, `get_args`), `shield.apps.threat_labels`, and `shield.contracts` (`Effect`, `Evidence`). It must not import `apk`, `apk_format` or `gambling_content`; it reads the manifest and the content object through attributes only.

### 5.1 Vocabularies

```python
Tier = Literal['info', 'suspicious', 'likely']
Source = Literal['manifest', 'certificate', 'dex_strings', 'resources', 'bundled_text', 'archive_layout',
                 'answers', 'rbi_list', 'catalogue', 'model', 'hash_reputation']
Scope = Literal['app_code', 'sdk_code', 'unknown']
CoverageStatus = Literal['complete', 'partial', 'not_assessed']
TIERS, SOURCE_VALUES, SCOPES, COVERAGE_STATUSES = (get_args(t) for t in (Tier, Source, Scope, CoverageStatus))
PARTS = ('manifest', 'certificate', 'dex_strings', 'resources', 'bundled_text', 'native_libraries', 'signature_verification')
TIER_OF_EFFECT = MappingProxyType({Effect.DANGER: 'likely', Effect.CAUTION: 'suspicious',
                                   Effect.NEUTRAL: 'info', Effect.UNKNOWN: 'info'})   # REASSURING never occurs here
SOURCE_PART = MappingProxyType({'manifest': 'manifest', 'certificate': 'certificate', 'dex_strings': 'dex_strings',
                                'resources': 'resources', 'bundled_text': 'bundled_text', 'archive_layout': None,
                                'answers': None, 'rbi_list': None, 'catalogue': None, 'model': None,
                                'hash_reputation': None})
MANIFEST_UNKNOWN_IDS = frozenset(('apps.launcher_unknown', 'apps.export_unknown', 'apps.debug_configuration_unknown'))
ID_SOURCES: MappingProxyType   # 'apps.<id>' -> frozenset of allowed Source values, from Table A's last column;
                               # {'resources', 'bundled_text'} for gambling_content and gambling_content_partial, singletons elsewhere
```

### 5.2 `EvidenceRecord`

```python
@dataclass(frozen=True)
class EvidenceRecord:
    id: str                         # 'apps.<key>', ^apps\.[a-z0-9_]+$
    category: str | None            # threat_labels id, or None = supporting information
    tier: Tier
    source: Source
    title: str                      # fixed copy: the existing Evidence.title (1-120 characters)
    detail: str                     # fixed copy: the existing Evidence.detail ('' allowed)
    tag: str                        # the existing Evidence.tag (1-24 characters)
    effect: Effect                  # the existing Evidence.effect
    shown_source: str | None        # the existing Evidence.source string, byte for byte
    scope: Scope = 'unknown'        # always 'unknown' in Lv1b (Lv3c sets it)
    coverage: CoverageStatus | None = None   # None only while analyse_apk is still building; see with_coverage
    counts: tuple[tuple[str, int], ...] = ()  # sorted (key, integer) pairs; empty for every Lv1b record
```

Why the fields go beyond section 3.2: `tag`, `effect` and `shown_source` are needed to rebuild today's `Evidence` byte for byte. Today's `shown_source` strings are partly inaccurate (`copycat` says "Declared manifest metadata"). They are kept so that the Report does not change, and `source` holds the accurate value. `counts` is a tuple of pairs rather than a dict so that the record stays frozen and hashable; `dict(record.counts)` gives the plan's dict.

`__post_init__` checks, raising `ValueError` unless noted:
1. `id` fully matches `^apps\.[a-z0-9_]+$`.
2. `effect` is a key of `TIER_OF_EFFECT`, and `tier == TIER_OF_EFFECT[effect]`.
3. `category == threat_labels.category_of(id, tier)`. This raises `UnknownEvidenceId` for an unknown id.
4. `source in SOURCE_VALUES` and `source in ID_SOURCES[id]`.
5. `scope in SCOPES`. `coverage is None or coverage in COVERAGE_STATUSES`.
6. `counts` is a tuple of 2-tuples, sorted by key, with unique keys matching `^[a-z_]+$`. Each value satisfies `type(v) is int and v >= 0`, so `bool` is rejected. At most 8 pairs.
7. `title` is a `str` of 1–120 characters, `detail` a `str`, `tag` a `str` of 1–24 characters, and `shown_source` is `None` or a `str`. These mirror the `Evidence` limits, so a bad record fails where it is made.

Constructors. They are the only way `apk.py` creates records.

```python
def from_signal(key, title, detail, *, strong, info, shown_source, origin=None) -> EvidenceRecord:
    """Mirrors apk.py signal(): info wins over strong."""
    # effect = Effect.NEUTRAL if info else Effect.DANGER if strong else Effect.CAUTION
    # tag    = 'APK information' if info else 'APK warning'

def from_answer(item: Evidence) -> EvidenceRecord:
    """An engine questionnaire / payment_answers Evidence. Raises ValueError unless item.module == 'apps' and
    item.quote, item.span and item.sent are all None. Copies id, title, detail, tag, effect; shown_source = item.source."""

def direct(key, title, detail, *, tag, effect, shown_source, coverage=None) -> EvidenceRecord:
    """apk_unreadable, code_visibility and apk_no_signals."""
```

All three call a private `_make(evidence_id, title, detail, tag, effect, shown_source, origin, coverage)`:
- `tier = TIER_OF_EFFECT[effect]`
- `category = threat_labels.category_of(evidence_id, tier)`, called first, so that an unknown id raises `UnknownEvidenceId` before anything else.
- `source = origin` if `origin` is not `None`. Otherwise use the single member of `ID_SOURCES[evidence_id]`, and raise `ValueError("origin required")` when the set has more than one member.
- Return `EvidenceRecord(...)`.

`from_signal` and `direct` build `evidence_id = 'apps.' + key`. `from_answer` uses `item.id` as it is.

Conversion back:

```python
    def to_evidence(self) -> Evidence:
        return Evidence(id=self.id, module='apps', effect=self.effect, title=self.title,
                        detail=self.detail, tag=self.tag, source=self.shown_source)
```

This is byte-identical to today's objects. Today `signal()` (`apk.py:190-192`), `engine._evidence` (`engine.py:9-10`) and the three direct constructions (`apk.py:141`, `379`, `383`) set exactly these fields. `quote`, `span` and `sent` keep their `None` defaults, and `Evidence` serialises fields in model order, not argument order. The later `ev[-1].source = ...` mutations at `apk.py:249`, `284`, `318`, `323`, `335` and `348` become a `source=` argument to `signal()` (section 6). The final string is the same.

### 5.3 Source vocabulary: today's strings to section 3.2 values

Section 3.2 lists 10 values. This design adds `bundled_text`, because section 3.3 already has a separate "bundled text" part and the gambling-content records come from it. The replacement line is in section 11.

```python
SHOWN_SOURCES = MappingProxyType({            # today's Evidence.source -> default record source
    'Declared manifest metadata': 'manifest',
    'Readable v1 signer-certificate metadata': 'certificate',
    'DEX string tables and manifest/directory metadata': 'dex_strings',
    'Supplied answers': 'answers',
    'Declared manifest metadata and supplied answers': 'answers',
    'Local public-data permission classifier': 'model',
    'VirusTotal file-hash report': 'hash_reputation',
    'Supported APK content': 'bundled_text',
    'Archive directory metadata': 'archive_layout',
    None: 'archive_layout',
})
# Ids whose record source differs from SHOWN_SOURCES[shown_source] (the string is kept; the record is accurate):
SOURCE_OVERRIDES = frozenset(('apps.signer_mismatch', 'apps.copycat',     # catalogue
                              'apps.rbi_unlisted',                          # rbi_list
                              'apps.packed_library', 'apps.packed_assets',  # archive_layout
                              'apps.gambling_code_strings',                 # dex_strings
                              'apps.gambling_content', 'apps.gambling_content_partial'))  # resources or bundled_text
```

`SHOWN_SOURCES` and `SOURCE_OVERRIDES` are read only by test L11. Records take their source from `ID_SOURCES` or `origin`.

### 5.4 Coverage rows

```python
@dataclass(frozen=True)
class CoverageRow:
    part: str                                  # one of PARTS
    status: CoverageStatus
    counts: tuple[tuple[str, int], ...] = ()   # same rules as EvidenceRecord.counts

def coverage_rows(manifest, hashes, records) -> tuple[CoverageRow, ...]:   # 7 rows, PARTS order (section 7.1)
def unreadable_rows() -> tuple[CoverageRow, ...]:                        # 7 rows, all 'not_assessed', no counts
def with_coverage(records, rows) -> tuple[EvidenceRecord, ...]:
    """replace(r, coverage=status of SOURCE_PART[r.source]) or 'complete' when the part is None (a source outside the
    file that was consulted in full: answers, lists, catalogue, model, hash report, archive directory)."""
```

`with_coverage` asserts `tuple(r.part for r in rows) == PARTS`. Records keep their order.

## 6. Restructure of `apk.py` (smallest diff), plus one change in `gambling_content.py`

The level logic, every string, `PRIORITY_IDS`, the sort key, the facts and their order, and the `code_visibility` and `apk_no_signals` rules stay as they are. Only the container changes, from `Evidence` objects to records.

### 6.1 `apk.py`

1. Imports. Add `from dataclasses import dataclass`. Add `evidence` and `threat_labels` to the `from shield.apps import (...)` list; `threat_labels` is needed only for `ApkAnalysis.categories`.

2. `unreadable()`. Its Evidence comes from a record:
   ```python
   def _unreadable_record(reason):
       return evidence.direct('apk_unreadable', reason, '', tag='File not read', effect=Effect.UNKNOWN,
                              shown_source=None, coverage='not_assessed')

   def unreadable(reason=READ_ERROR):
       return Report(module='apps', input='apk', level=Level.CANT_JUDGE,
                     reasons=[reason], evidence=[_unreadable_record(reason).to_evidence()],
                     advice=advice.advice_for(Level.CANT_JUDGE),
                     details=...)   # unchanged
   ```
   The API keeps calling `unreadable()` directly (`main.py:282`, `285`, `305`) and gets the same Report.

3. The result object and the wrapper:
   ```python
   @dataclass(frozen=True)
   class ApkAnalysis:
       """Lv1b: the Report and the internal records and coverage rows it was built from. Not serialised in Level 1."""
       report: Report
       records: tuple
       coverage: tuple

       @property
       def categories(self):
           return threat_labels.categories_found(self.records)


   def _failed(report, reason):
       return ApkAnalysis(report, (_unreadable_record(reason),), evidence.unreadable_rows())


   def check_apk(data, answers: Answers | None = None, loan_access=None, deposit_to_play=None, advance_fee=None, hash_lookup=False):
       """All parser failures become fixed reports; raw input never enters errors."""
       return analyse_apk(data, answers, loan_access, deposit_to_play, advance_fee, hash_lookup).report


   def analyse_apk(data, answers: Answers | None = None, loan_access=None, deposit_to_play=None, advance_fee=None, hash_lookup=False):
       """check_apk's body: records first, then the Report from them. All parser failures become fixed reports."""
   ```
   `check_apk` keeps its exact signature. The API (`main.py:300`) calls it with `data, answers` positionally and the rest by keyword.

4. The body of `analyse_apk` is today's body of `check_apk` with these edits only:

| Today (line) | After |
|---|---|
| `return unreadable(SIZE_ERROR)` (174) | `return _failed(unreadable(SIZE_ERROR), SIZE_ERROR)` |
| `return report` after the budget fact (181) | `return _failed(report, READ_ERROR)` |
| `return unreadable()` (183) | `return _failed(unreadable(), READ_ERROR)` |
| `ev = []; level = ...` (184) | `records = []; level = ...` |
| `def signal(key, title, detail, strong=False, info=False, source="Declared manifest metadata"):` (185) | add a trailing parameter `origin=None` |
| `ev.append(Evidence(...))` (190-192) | `records.append(evidence.from_signal(key, title, detail, strong=strong, info=info, shown_source=source, origin=origin))` |
| manifest loop (246-249): `signal(...)`, then `source = ...`, then `ev[-1].source = source` | compute `source = ...` first, then `signal(key, title, detail, strong=tier == 'likely', info=tier == 'info', source=source)`; delete the mutation |
| `effect=ev[-1].effect` (254) | `effect=records[-1].effect` |
| `{e.id for e in ev}` (282) | `{r.id for r in records}` |
| behaviour loop (283-284): `signal(...)`, then `ev[-1].source = 'DEX string tables and manifest/directory metadata'` | `signal(key, title, detail, strong=tier == 'likely', info=tier == 'info', source='DEX string tables and manifest/directory metadata')`; delete the mutation |
| `effect=ev[-1].effect, status='ok', source=ev[-1].source` (286) | `effect=records[-1].effect, status='ok', source=records[-1].shown_source` |
| `ev.append(finding)` (315) | `records.append(evidence.from_answer(finding))` |
| gambling_source (317-318) | `signal('gambling_source', gambling.SOURCE_TITLE, gambling.SOURCE_DETAIL, strong=True, source='Declared manifest metadata and supplied answers')`; delete the mutation |
| loan_answer (320-323) | add `source='Supplied answers'` to the call; delete the mutation. `strong=level in (...)` is still evaluated before the call raises the level, as today |
| `ev.extend(extra)` (327) | `records.extend(evidence.from_answer(e) for e in extra)` |
| permission_profile (333-335) | add `source='Local public-data permission classifier'`; delete the mutation |
| hash_malicious (347-348) | add `source='VirusTotal file-hash report'`; delete the mutation |
| content block (349-364) | after `money = ...`, add `origin = 'resources' if 'Resource text' in (betting \| money) & gambling_content.APP_TEXT else 'bundled_text'`. Pass `origin=origin` to the `gambling_content` and `gambling_content_partial` signals. `gambling_code_strings` gets no origin |
| `ev.sort(key=lambda e: ({...}.get(e.effect, 2), e.id not in PRIORITY_IDS))` (375) | `records.sort(key=lambda r: ({Effect.DANGER: 0, Effect.CAUTION: 1}.get(r.effect, 2), r.id not in PRIORITY_IDS))` |
| `ev.insert(0, Evidence(id='apps.code_visibility', ...))` (379-381) | `records.insert(0, evidence.direct('code_visibility', title, 'Archive-layout clues limit the static check. Protection is not proof of harmful behaviour.', tag='Code visibility', effect=Effect.UNKNOWN, shown_source='Archive directory metadata'))` |
| `ev.insert(0, Evidence(id='apps.apk_no_signals', ...))` (383-384) | `records.insert(0, evidence.direct('apk_no_signals', 'No warning signs found', 'Only the supported static checks were performed.', tag='Static checks', effect=Effect.NEUTRAL, shown_source=None))` |
| `return Report(... evidence=ev, reasons=[e.title for e in ev[:3]] ...)` (385-386) | see below |

The end of `analyse_apk`:
```python
    rows = evidence.coverage_rows(manifest, hashes, records)
    final = evidence.with_coverage(records, rows)
    ev = [r.to_evidence() for r in final]
    report = Report(module='apps', input='apk', level=level, evidence=ev, reasons=[e.title for e in ev[:3]],
                    advice=advice.advice_for(level), details=Details(kind='app', title='App file', facts=facts, note=LIMITATION))
    return ApkAnalysis(report, final, rows)
```

Precedence in the `origin` line: `|` and `&` bind before `in`, so the expression is `'Resource text' in ((betting | money) & APP_TEXT)`. For `gambling_content_partial`, `money & APP_TEXT` is empty, so the same expression looks at betting only.

Ordering is preserved. The sort key reads the same effect and id values, Python's sort is stable, the records are appended in the same order as today's Evidence, and the two `insert(0, ...)` calls follow the sort as today.

After the build, `apk.py` constructs no `Evidence(...)` directly. Test L2 checks this.

### 6.2 `gambling_content.py` (two edits, about four lines)

Section 3.3 needs separate rows for the resource table and for bundled text. Today's `Clues.partial` mixes the resource table, bundled text, DEX truncation (merged at `gambling_content.py:279`) and label resolution (`:275-278`). Nothing records whether `resources.arsc` existed or failed.

1. Add one field to `Clues`, after `hit_sources`:
   ```python
       resource_status: str = 'absent'   # Lv1b coverage only: 'absent' | 'complete' | 'partial'; never in coverage() or summary()
   ```
2. In `scan_archive`, add a `finally` to the per-member `try` (`gambling_content.py:236-274`):
   ```python
           finally:
               if resource:
                   clues.resource_status = 'partial' if clues.partial else 'complete'
   ```

This is correct because `resources.arsc` is processed first (`resources + web + other`, `:224`). Member names are unique (`apk_format.py:410`), so there is at most one such member, and `clues.partial` is still `False` when it starts: the object is fresh (`:197`) and nothing before the loop sets the flag. Every partial outcome of the resource member sets `clues.partial`: `resource_text` at `:139`, `:155`, `:163` and `:168-169`, and the exception handlers at `:266-272`, which include the time limit before its `break`. A `finally` that only assigns an attribute cannot change control flow. `coverage()`, `summary()`, `merge()` and every existing field and string are unchanged, so every Report is unchanged.

## 7. Coverage (section 3.3)

### 7.1 Derivation per part

These rules apply on the success path. The unreadable path uses `unreadable_rows()`: all seven parts `not_assessed`.

| Part | `complete` | `partial` | `not_assessed` | Parser state read (code location) | `counts` |
|---|---|---|---|---|---|
| `manifest` | otherwise | a record id is in `MANIFEST_UNKNOWN_IDS` (`ms:142`, `ms:187`, `ms:194`), **or** `manifest.min_sdk_value.kind` or `manifest.target_sdk_value.kind` is `'resource'` or `'null'` (`apk_format.py:233-234`, kinds from `:215-218`) | never on the success path: a manifest that fails to parse makes the whole report unreadable (`apk_format.py:432`) | records; `Manifest.min_sdk_value`, `target_sdk_value` | `components` = `len(manifest.components)`, `permissions` = `len(manifest.permissions)` |
| `certificate` | `hashes` is non-empty | never (see note) | `hashes` is empty: no v1 container, or a container that could not be read | `hashes` from `read_apk` (`apk_format.py:436-453`: `sorted(found) if not unreadable else []`) | `certificates` = `len(hashes)` |
| `dex_strings` | otherwise, **including zero DEX files** (Q2) | `manifest.dex.truncated > 0` or `manifest.dex.gambling.partial` (a string limited to its 4 KiB prefix: `dex_strings.py:214`, `274`, `276-278`) | never on the success path: any DEX failure or budget makes the whole report unreadable (`apk_format.py:443-450`) | `manifest.dex` (`StringHits`) | `files`, `strings`, `truncated` |
| `resources` | `content.resource_status == 'complete'` | `content.resource_status == 'partial'` | `content.resource_status == 'absent'` (no `resources.arsc`), or `content is None` | new `Clues.resource_status` (section 6.2) | `tables` = 0 or 1 |
| `bundled_text` | otherwise, **including zero text candidates** (Q2) | `content.scanned < content.eligible` (a text member failed after classification) or `content.unclassified > 0` (a member failed before classification, or the loop stopped on the time limit or budget) | `content is None` | `Clues.scanned` (`gambling_content.py:262`), `eligible` (`:233`), `unclassified` (`:223`, `:234`, `:265`), `binary` (`:217`, `:264`) | `binary`, `eligible`, `scanned`, `unclassified` |
| `native_libraries` | – | – | always, until Lv3d | none | none |
| `signature_verification` | – | – | always, until Lv3b | none | none |

Counts tuples are sorted by key.

Notes:
- Certificate. With today's state, "no v1 container" and "container present but unreadable" cannot be told apart, and both give `hashes = []` and the existing `signer` fact "Signer not readable here" with status `skipped`. Lv1b maps both to `not_assessed` and does not change `apk_format.py`. Lv3b, which parses the containers anyway, may split out `partial`.
- `manifest.gambling_content` is set by `read_apk` on every successful read (`apk_format.py:452`). The `content is None` branch is defensive.
- An application label that is an unresolved resource reference shows as `resources = partial` when the table exists (`resource_text` sets partial at `:168-169`). It shows as `resources = not_assessed` when no table exists. It is not counted against the manifest.
- The bundled-text rule needs no new state. Every member that is read in full is classified, either by `sniff`, which fires once the first `min(4096, size)` bytes are produced (`dex_strings.py:127-128`; empty members at `gambling_content.py:249-250`), or by `BinaryPrefix`. So `unclassified > 0` means a failure or an early stop.

Invariants. Tests L14 and L15 check them on every corpus case.
- I-1: `content.partial` is true exactly when resources is `partial`, or bundled text is `partial`, or DEX strings is `partial`, or the label is an unresolved resource reference (`manifest.application.label.kind == 'resource' and not manifest.resolved_label`).
- I-2, the section 3.3 rule as written: when the level is No warning signs found, `manifest` and `dex_strings` are `complete` or `partial`, and no record has category `code_not_visible`. Today this holds by construction: `packed_library` and `packed_assets` fire on exactly the two clauses of `behaviour_signals.protected()`.

### 7.2 How the frontend shows facts today

- `Result.tsx:65` treats a Report whose `details.title` is "App file" as a file. The tile preview (`Result.tsx:69-70`) shows only the facts `label`, `package`, `version`, `permissions` and `signer`.
- `DetailsPanel.tsx` with `collapsible` set (APK files) renders a Gambling check card from the keys `gambling_assessment`, `gambling_coverage` and `gambling_clue_*` (`:13-28`). Inside the collapsed "Technical details" disclosure it then renders **every** fact through `FactRows` (`:29-32`).
- `FactRows` shows the label, the effect icon and the value. It shows `why` only for non-neutral effects, and the source only when the status is `ok`.
- Frontend tests and e2e read the static `frontend/src/lib/__fixtures__/apk.json`, written by `frontend/scripts/dump_apk_fixture.py`:
  - `apk.test.tsx:108-140` renders every fixture and asserts that the HTML contains every fact value.
  - `appExpansion.test.tsx`, `appHeadline.test.tsx` and `lendingRights.test.tsx` import the fixture.
  - `e2e/apps.mjs` drives every `apk-*` state; `apk-details` opens Technical details. It asserts reasons, Why counts and copy, but no fact count.
  - `e2e/axe.mjs:45-57` and `e2e/contrast.mjs:96-109` audit every `APP_STATES` screen, including `apk-details`.
  - `e2e/tabs.mjs:780`, `:1162` and `:1208` (A8c) use the fixture and the collapsed state.
- The fixture is stale. Rebuilding the 8 cases in memory today gives different `gambling_coverage` values in 7 reports ("Supported text scanned; runtime and remote content are not assessed." became "Complete. Text members scanned: 0/0. Binary members skipped: 1."). `apk-gambling` gains `apps.gambling_disguised` and `apps.label_package_mismatch`, so its reasons change. `apk-packed`'s gambling assessment changes from "Could not fully assess gambling content" to "No clear gambling clues in supported content". Unlike `apps.json`, which `tests/test_apps.py::test_lookup_frontend_fixtures_match_engine` locks, nothing locks `apk.json`.

### 7.3 Option (a) or (b): recommendation (b)

| | (a) coverage facts now | (b) internal now, facts in Lv1c |
|---|---|---|
| Report | 7 facts appended to every readable APK Report (and an all-`not_assessed` set, or none, on unreadable Reports). Schema 6 still holds | byte-identical |
| UI | 7 new rows in Technical details for every file; "Not assessed" rows for native libraries and signature verification | none |
| Copy | 7 labels and their values are new user-facing copy that the owner has not approved (rule 7: formal, no "safe") | none until Lv1c |
| Fixture | `apk.json` must be regenerated, which also brings in the Lv1a drift above (reasons change on `apk-gambling`), so one review mixes two changes | untouched; Lv1c regenerates it once and records the drift |
| Tests to rerun | backend golden with 7 expected differences per report; vitest (`apk.test.tsx` fact loop and the three fixture consumers); owner-run `e2e/apps.mjs`, `axe.mjs`, `contrast.mjs` (more audited rows, new counts) | backend only; the golden expects 0 differences |
| Duplication | the bundled-text and resources rows repeat what the Gambling card's "Content coverage" already says, in different words | Lv1c designs one coverage presentation and the category summary together |
| Demo (23 Nov, live APK upload) | new rows the owner has not seen | nothing changes |

**Recommendation: (b).** Keep coverage internal in Lv1b, as records, `evidence.coverage_rows()` and tests, and expose it in Lv1c with the frontend work. Option (a) adds seven user-facing rows with unapproved copy, and it forces a regeneration of an `apk.json` that is already stale since Lv1a, so the Lv1b review would mix old drift with new rows. With (b), the golden check is exact byte identity on every report, the demo-day UI is untouched, and Lv1c makes one reviewed UI change with fixture regeneration, e2e, axe and contrast.

### 7.4 If the owner chooses (a) (fallback, not recommended)

- Append after the last `gambling_clue_*` fact, in `PARTS` order, the facts `coverage_manifest`, `coverage_certificate`, `coverage_dex_strings`, `coverage_resources`, `coverage_bundled_text`, `coverage_native_libraries` and `coverage_signature_verification`.
- Labels: "Manifest coverage", "Certificate coverage", "DEX strings coverage", "Resources coverage", "Bundled text coverage", "Native libraries coverage", "Signature verification coverage", all at most 40 characters.
- Values: "Complete", "Partial" or "Not assessed". `effect` NEUTRAL; `status` `'ok'`, or `'skipped'` for `not_assessed`; `source` `'Static APK metadata'`. The keys match `^[a-z_]+$`.
- Unreadable Reports get no coverage facts.
- The build then regenerates `apk.json`, lists every fixture difference (the Lv1a drift separately), and hands the three e2e suites to the owner.

## 8. Category summary

```python
def categories_found(records) -> tuple[str, ...]:
    found = {r.category for r in records if r.tier in RAISING_TIERS and r.category is not None}
    return tuple(i for i in IDS if i in found)
```

- The function is pure and duck-typed: it reads `.category` and `.tier`. Each category appears at most once, in the fixed section 3 order.
- Info-tier records never count. This includes `no_launcher`, `dex_destination` at info, `gambling_content_partial` and all `code_not_visible` records.
- `apk-packed` therefore has an empty summary while its level is Can't judge. The VerdictPanel's existing protected-code headline covers it.
- Lv1b only computes and tests the summary, through `ApkAnalysis.categories`. Lv1c displays it.

## 9. The Report before and after

**Before and after: identical.** For every input, `check_apk(...).model_dump_json()` is the same string as at `5afc33e`. The new information exists only inside `ApkAnalysis`.

Internal view of the 8 `dump_apk_fixture.py` cases. These were measured on HEAD with a read-only probe, using the derivations of section 7.1 applied to today's parser state. In every readable case the coverage is: manifest `complete`, certificate `not_assessed` (no `META-INF`), DEX strings `complete` (0 or 1 files, nothing truncated), resources `not_assessed` (no `resources.arsc`), bundled text `complete` (0/0 text members), native libraries and signature verification `not_assessed`. `apk-unreadable` has all seven `not_assessed`.

| Fixture | Level | Records in Report order: id (tier, category) | `categories_found` |
|---|---|---|---|
| apk-no-warning | No warning signs | apk_no_signals (info, –), no_launcher (info, device_control), icon_label_metadata (info, –) | `()` |
| apk-suspicious | Suspicious | sms (suspicious, sms_otp_theft), no_launcher (info, device_control), icon_label_metadata (info, –) | `('sms_otp_theft',)` |
| apk-likely | Likely scam | loan_profile (likely, loan_predatory), loan_answer (likely, loan_predatory), sms (suspicious, sms_otp_theft), contacts_sms (suspicious, spyware_data_theft), no_launcher, icon_label_metadata | `('loan_predatory', 'sms_otp_theft', 'spyware_data_theft')` |
| apk-unreadable | Can't judge | apk_unreadable (info, –; coverage `not_assessed`) | `()` |
| apk-gambling | Likely scam | dex_webview (likely, gambling_real_money), gambling_disguised (suspicious, gambling_real_money), gambling_keywords (suspicious, gambling_real_money), label_package_mismatch (info, –), no_launcher, icon_label_metadata | `('gambling_real_money',)` |
| apk-hidden | Likely scam | accessibility_sensitive (likely, banking_overlay), hidden_sensitive (suspicious, device_control), sms (suspicious, sms_otp_theft), accessibility (suspicious, banking_overlay), overlay (suspicious, banking_overlay), no_launcher, icon_label_metadata | `('sms_otp_theft', 'banking_overlay', 'device_control')` |
| apk-packed | Can't judge | code_visibility (info, code_not_visible), no_launcher, icon_label_metadata, packed_library (info, code_not_visible) | `()` |
| apk-code | Likely scam | dex_telegram (likely, spyware_data_theft), sms (suspicious, sms_otp_theft), no_launcher, icon_label_metadata | `('sms_otp_theft', 'spyware_data_theft')` |

Owner files. The Lv1a-F6 worklog recorded their ordered evidence. They should be unchanged, with these categories:
- `yonoarcade_test1.apk`: Suspicious. Evidence: gambling_content, dex_loading, exported_unguarded, cleartext, dex_destination. Categories `('gambling_real_money', 'dropper_loader')`.
- `feelthe.antiques.rightnow_local.apk`: Suspicious. Evidence: gambling_disguised, overlay, dex_loading, dex_shell, label_package_mismatch, gambling_name_weak, exported_unguarded, cleartext. Categories `('gambling_real_money', 'banking_overlay', 'dropper_loader', 'device_control')`.

In both files, the `dropper_loader` and `device_control` entries come from SDK-common DEX strings (F2). This is an input for Lv1c; see section 13.

## 10. Test plan

### 10.1 New committed file: `tests/test_apk_lv1b.py`

The name is deliberately distinct from the existing `tests/test_apk_l1b.py`, the 8 Nov handoff slice.

The file imports the existing synthetic builders: `archive`, `manifest`, `certificate_block`, `ids` and the autouse `local_lists` fixture from `test_apk`; `xml`, `component`, `intent`, `launcher`, `service`, `REF` and `TRUE` from `test_apk_l1a`; `resources`, `result` and `many_members` from `test_gambling_content`; and `dex` from `dex_helpers`. No new binary builders and no real APK bytes.

`CORPUS` is a module-level list of `(name, data, kwargs)` built in test code:
- C1–C8: the eight `dump_apk_fixture.py` cases, with their `loan_access` values.
- C9: `archive(manifest(permissions=('READ_SMS',)))` with `answers=Answers(delivery_source='whatsapp', context='kyc', file_name='invite.apk', deposit_to_play='yes', advance_fee='yes')`.
- C10: `archive()` with `answers=Answers(delivery_source='unknown', context='unknown')`.
- C11: `archive(extras=[('META-INF/CERT.RSA', certificate_block()[0])])`.
- C12: `archive(extras=[('META-INF/CERT.RSA', b'invalid')])`.
- C13: `result(extra=[('assets/a.json', b'casino minimum deposit')])`.
- C14: `result(extra=[('resources.arsc', resources())], label=(1, 0x7f010000))`.
- C15: `result(extra=[('resources.arsc', b'bad'), ('assets/game.txt', b'place bet minimum deposit')])`.
- C16: `result(extra=[('assets/a.txt', b'a'*4096 + b'\xff\xff')])`.
- C17: `archive(extras=[('classes.dex', dex(['a'*5000]))])`.
- C18: `result(label=(1, 0x7f010000))`.
- C19: `archive(xml(sdk=REF))`.
- C20: `archive(extras=[('lib/arm64-v8a/libjiagu.so', b'x')])` with `answers=Answers(delivery_source='play_store', context='other')`.

C14 has a resolvable label and a resource-text clue. C15 has a damaged table and a valid asset. C16 has invalid UTF-8 after the sniff. C17 has a truncated DEX string. C18 has an unresolved label and no table. C19 has a target SDK given as a resource.

| Test | Fixture | Assertion |
|---|---|---|
| L1 `test_category_list_is_the_approved_table` | none | `threat_labels.CATEGORIES` equals the 10 rows of section 3 exactly (id, name, definition, order), every `stage == 'indicator'`, and `IDS` follows that order |
| L2 `test_mapping_covers_exactly_the_emitted_literals` | AST of `apk.py`, `manifest_signals.py`, `behaviour_signals.py`, `engine.py` | Collect: (i) the first positional `Constant` of every call to the name `signal` in `apk.py`; (ii) the first `Constant` of every call to `evidence.direct` in `apk.py`; (iii) in every `for` loop of `apk.py` and of `engine.payment_answers` whose target is a tuple containing the name `key` and whose iterable is a literal tuple of tuples, the constant at `key`'s position; (iv) the first `Constant` of every call to `item` inside `findings` in `manifest_signals.py` and `behaviour_signals.py`; (v) the first `Constant` of every call to `_evidence` inside `engine.questionnaire` and `engine.payment_answers`. Prefix each with `apps.`. Assert `collected - {'apps.answers_only'} == set(threat_labels.MAPPING) == set(evidence.ID_SOURCES)` and `'apps.answers_only' in collected`. Guards: in `apk.py`, exactly 3 calls to `signal` have a non-constant first argument, each `Name('key')` (the manifest, permission and behaviour loops); `apk.py` contains no call to the name `Evidence`. The test fails on any new, unmapped or stale id |
| L3 `test_mapping_values` | none | A literal dict in the test, `category -> set of ids`, copied from the section 11 replacement rows, plus the 19 supporting ids, equals what `MAPPING` gives. `TIER_RULES == {'apps.dex_webview': {'likely': 'gambling_real_money', 'info': None}}`. `len(MAPPING) == 65` |
| L4 `test_unknown_id_and_tier_raise` | none | `category_of('apps.not_a_finding', 'info')` and `category_of('apps.dex_webview', 'suspicious')` raise `UnknownEvidenceId`; `evidence.from_signal('not_a_finding', 'T', '', strong=False, info=False, shown_source=None)` raises `UnknownEvidenceId` |
| L5 `test_dex_webview_category_follows_tier` | C5 (gambling label) and the same DEX with `manifest(permissions=('INTERNET',))` (label "Example Client") | In C5 the dex_webview record is likely with category `gambling_real_money`; in the second case it is info with category `None`, and `categories_found` does not include `gambling_real_money` |
| L6 `test_report_is_built_from_records` | every `CORPUS` case | `res = apk.analyse_apk(data, **kw)`: `[r.to_evidence() for r in res.records] == res.report.evidence`; `res.report.reasons == [r.title for r in res.records[:3]]`; `apk.check_apk(data, **kw).model_dump_json() == res.report.model_dump_json()`; `res.report.schema_version == '6'` |
| L7 `test_records_follow_the_mapping` | every `CORPUS` case | For every record: `r.category == category_of(r.id, r.tier)`, `r.source in ID_SOURCES[r.id]`, `r.tier == TIER_OF_EFFECT[r.effect]`, `r.scope == 'unknown'`, `r.coverage in COVERAGE_STATUSES`, `r.counts == ()` |
| L8 `test_records_hold_no_input_text` | two cases, A and B, identical except for the marker `privatemarkera` or `privatemarkerb`: `archive(manifest(package='com.<m>.bet', label='<M> Casino', permissions=('READ_SMS', '<M>')), extras=[('classes.dex', dex(['<M> https://api.telegram.org/bot<M>', 'casino <M>'])), ('assets/x.json', b'<M> casino minimum deposit')])` with `answers=Answers(delivery_source='whatsapp', context='other', file_name='<M>-invite.apk')` | (1) `[f.name for f in dataclasses.fields(EvidenceRecord)] == ['id', 'category', 'tier', 'source', 'title', 'detail', 'tag', 'effect', 'shown_source', 'scope', 'coverage', 'counts']`; (2) every `str` field of every record and coverage row is free of `privatemarker` when casefolded, and counts are int pairs; (3) A and B give the same ids in the same order and the same title, detail, tag and shown_source per record, so record text does not depend on input text; (4) the same holds for `res.coverage` |
| L9 `test_record_validation_rejects` | direct `EvidenceRecord(...)` construction | `ValueError` for: a tier and effect mismatch; `Effect.REASSURING`; an unknown source; a source outside `ID_SOURCES[id]`; a category that differs from `category_of`; counts with a `bool`, negative, `str` or unsorted value; an id without `apps.`; a title over 120 characters. `from_signal('gambling_content', ...)` without `origin` raises `ValueError` |
| L10 `test_from_answer_rejects_quoted_evidence` | `Evidence` with `quote` and `span` set, one with `sent`, one with `module='messages'` | `ValueError` each time |
| L11 `test_shown_sources_are_known` | every `CORPUS` case | `r.shown_source in SHOWN_SOURCES`, and `r.source == SHOWN_SOURCES[r.shown_source]` or `r.id in SOURCE_OVERRIDES` |
| L12a `test_coverage_manifest` | C1 complete; C19 partial (SDK resource); `xml` with an alias whose target is ambiguous (the case in `test_apk_l1a::test_ambiguous_alias_target_remains_unknown`) partial; `xml(app={'debuggable': TRUE, 'testOnly': REF})` partial (debug_configuration_unknown) | the `manifest` row status; counts `components` and `permissions` |
| L12b `test_coverage_certificate` | C11 complete with `certificates == 1`; C1 not_assessed; C12 not_assessed | the `certificate` row |
| L12c `test_coverage_dex_strings` | C1 complete with `files == 0`; C5 complete with `files == 1`; C17 partial with `truncated == 1` | the `dex_strings` row |
| L12d `test_coverage_resources` | C1 not_assessed; C14 complete; each of `b''`, `b'bad'`, `resources()[:-1]`, `b'\0'*24` as `resources.arsc` partial; the flags-modified table of `test_gambling_content::test_unknown_resource_encoding_does_not_invent_label` partial; C18 not_assessed | the `resources` row and `content.resource_status` |
| L12e `test_coverage_bundled_text` | C1 complete (0/0); C13 complete (1/1); C16 partial; `result(extra=many_members())` (1,500 members) complete or partial matching `'Partial' in gambling_coverage`; `test_short_deadline`'s fake clock (copy its monkeypatch) partial | the `bundled_text` row; C15 is resources partial **and** bundled text complete (the parts are separated) |
| L12f `test_level3_parts_not_assessed` | C11 (v1 signature) and C20 (`lib/*.so`) | `native_libraries` and `signature_verification` are `not_assessed` with empty counts |
| L12g `test_unreadable_paths` | `b'not a zip'`; `archive(b'invalid manifest')`; the size path (monkeypatch `apk.MAX_BYTES` to 10 and pass 11 bytes); the budget path (the `ArchiveBudgetExceeded` case from `test_gambling_content::test_archive_budget_refusals`) | `res.records` holds exactly one `apps.apk_unreadable` record (coverage `not_assessed`, source `archive_layout`, title = `READ_ERROR` or `SIZE_ERROR`); all 7 rows `not_assessed`; `res.report.model_dump_json()` equals today's (`unreadable(reason)`, plus the budget fact on the budget path) |
| L13 `test_record_coverage_follows_source_part` | every `CORPUS` case | each record's coverage is the status of `SOURCE_PART[r.source]`, or `complete` when the part is `None` |
| L14 `test_content_partial_is_explained_by_parts` | every readable `CORPUS` case | invariant I-1 (section 7.1); read `content` from `apk_format.read_apk(data)[0].gambling_content` |
| L15 `test_no_warning_requires_visible_code` | every `CORPUS` case | invariant I-2 |
| L16 `test_categories_found` | `SimpleNamespace` records plus C1–C8 | empty gives `()`; info-only gives `()`; supporting suspicious records (`debug_certificate`, `permission_profile`) give `()`; duplicates collapse; order follows `IDS`, not input order (feed records in reverse); C1–C8 give the last column of the section 9 table |
| L17 `test_api_upload_unchanged` | C2 posted through `TestClient(api.app)` as in `test_apk.py::test_upload_api` | response JSON equals `apk.check_apk(C2).model_dump(mode='json')`; `contracts.SCHEMA_VERSION == '6'` |

### 10.2 Golden comparison: every APK Report from the existing suites (scratchpad, not committed)

This follows the Lv1a-F6 method (worklog), with records by test node id and call number. All files live in the session scratchpad, never in the repo. The reports contain synthetic data only.

1. **Before any edit.** Check that `git status --short src tests` prints nothing. Write `<scratch>/lv1b_golden/apk_golden_plugin.py`:
   ```python
   import hashlib, json, os, sys, threading
   from pathlib import Path
   ROOT = Path(os.environ['LV1B_ROOT']); OUT = Path(os.environ['LV1B_OUT'])
   sys.path.insert(0, str(ROOT / 'src'))
   _local = threading.local(); _calls = {}; _node = {'id': None}

   def pytest_configure(config):
       from shield.apps import apk
       assert Path(apk.__file__).resolve().is_relative_to((ROOT / 'src').resolve()), apk.__file__
       check, unread = apk.check_apk, apk.unreadable
       def record(kind, report):
           key = (_node['id'], kind); n = _calls[key] = _calls.get(key, 0) + 1
           text = report.model_dump_json()
           with OUT.open('a') as f:
               f.write(json.dumps({'test': _node['id'], 'kind': kind, 'n': n,
                                   'sha256': hashlib.sha256(text.encode()).hexdigest(), 'json': text}) + '\n')
       def wrapped_check(*a, **k):
           _local.depth = getattr(_local, 'depth', 0) + 1
           try:
               report = check(*a, **k)
           finally:
               _local.depth -= 1
           record('check_apk', report); return report
       def wrapped_unreadable(*a, **k):
           report = unread(*a, **k)
           if getattr(_local, 'depth', 0) == 0:
               record('unreadable', report)
           return report
       apk.check_apk, apk.unreadable = wrapped_check, wrapped_unreadable

   def pytest_runtest_setup(item):
       _node['id'] = item.nodeid
   ```
2. Capture "before" with the gate environment, in the default text head. The APK path does not read the text head. The ten modules are the Lv1a-F6 set:
   ```
   export TLDEXTRACT_CACHE="$(mktemp -d)/tldextract" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 SHIELD_LIVE_CHECKS=0 SHIELD_TEXT_DEVICE=cpu
   LV1B_ROOT="$PWD" LV1B_OUT=<scratch>/lv1b_golden/before.jsonl PYTHONPATH=<scratch>/lv1b_golden \
     .venv/bin/python -m pytest -q -p no:cacheprovider -p apk_golden_plugin \
     tests/test_apps.py tests/test_api.py tests/test_apk.py tests/test_apk_l1a.py tests/test_apk_l1b.py \
     tests/test_dex_strings.py tests/test_apk_l2b.py tests/test_apk_optional.py tests/test_gambling_content.py tests/test_apk_lv1.py
   ```
   It must exit 0. Record the line count.
3. Build (section 14). Then capture "after" with the same command and `LV1B_OUT=.../after.jsonl`. Do not add `tests/test_apk_lv1b.py` to this command.
4. Compare with `<scratch>/lv1b_golden/compare.py`. Load both files keyed by `(test, kind, n)` and print the counts: before, after, identical, different, only-before, only-after. Exit 1 unless different, only-before and only-after are all 0. Then print the evidence ids seen in "after" (union over all reports) against `threat_labels.MAPPING`, as `seen N of 65`, and list the unseen ids. This is information only; the unseen ids are expected to be covered by L2 and the `CORPUS`.
5. Pass: both runs exit 0, and `identical == before == after` with 0 different. Under option (a), the only allowed difference is the 7 appended facts per readable report; `compare.py` strips facts whose key starts with `coverage_` from "after" and then requires identity.
6. All APK tests are deterministic. Randomness in `test_apk.py:353` is seeded with `random.Random(19)`, and `test_short_deadline` uses a fake clock. A difference is therefore a real difference: stop and report it, and do not relax the comparison.

### 10.3 Owner files (scratchpad script, local only)

Rule 1 of the plan allows the static parser to run locally on the owner's two files. Write `<scratch>/lv1b_golden/owner_check.py`:
- It opens exactly `data/demo_apks/yonoarcade_test1.apk` and `data/demo_apks/feelthe.antiques.rightnow_local.apk` by full path. It never lists the folder and never touches `data/real/`.
- It calls `apk.check_apk(data)` with no answers, under the gate environment (`SHIELD_LIVE_CHECKS=0`, no hash lookup).
- Mode `before` (run with step 1 of section 10.2) writes `<scratch>/lv1b_golden/owner_before.json` with, per file, the SHA-256 of `model_dump_json()`, the level, the ordered evidence ids and the reasons.
- Mode `after` recomputes these and prints, per file: level; ordered ids without `apps.`; "reasons identical: yes/no"; "Report JSON identical: yes/no"; the 7 coverage statuses; and `analyse_apk(data).categories`.
- It prints no fact, package, label or string from the files. Reasons are fixed copy and are not printed, only compared.
- A missing file prints `absent` and is not an error.
- Pass: both files report "identical: yes". Expected levels, ids and categories are in section 9.

### 10.4 Gates (section 12 of the plan), both text heads

```
export TLDEXTRACT_CACHE="$(mktemp -d)/tldextract" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 SHIELD_LIVE_CHECKS=0
.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_apps.py tests/test_api.py tests/test_apk.py tests/test_apk_l1a.py \
  tests/test_apk_l1b.py tests/test_dex_strings.py tests/test_apk_l2b.py tests/test_apk_optional.py tests/test_gambling_content.py \
  tests/test_apk_lv1.py tests/test_apk_lv1b.py
SHIELD_TEXT_HEAD=baseline <same command>
```

- Both runs exit 0. Count per head is at least 1,598 (the Lv1a-F6 count for the first ten modules) plus the number of new cases.
- Messages and links golden: as for Lv1a-F6, the Golden W1 replay with the socket-attempt counter on each head gives 0 differences and 0 network attempts.
- No frontend command, because no frontend file changes.
- Scope: an AST check that the four changed or new Python files contain no `subprocess`, `os.system`, `eval`, `exec`, `extractall`/`extract`, file writes or network imports. Then `git diff --check`, and `git status --short` shows only the files of section 12.

## 11. Plan text updates the build applies to `docs/plans/apk_levels.md`

The build applies these with the owner's answers to Q1–Q4. Where the owner accepted the recommendation, use the text as written.

**Section 3.1 table, replacing the ten category rows (the header is unchanged):**

```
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
```

**The supporting-information paragraph under the table, replaced by:**

```
Supporting information that maps to no category: `debuggable`, `debug_certificate`, `cleartext`, `exported_unguarded`, `old_target_sdk`, `old_target_dangerous`, `icon_label_metadata`, `launcher_unknown`, `export_unknown`, `debug_configuration_unknown`, `label_package_mismatch`, `delivery`, `ap11_context`, `ap11_filename`, `source_unknown`, `permission_profile`, `hash_malicious`, `apk_no_signals`, `apk_unreadable`, and `dex_webview` below Likely. Lv1b checks that every evidence id `check_apk` can emit is either mapped or listed here (`tests/test_apk_lv1b.py` L2). A test fails on any id that is neither. The full id table with file and line is in `docs/plans/apk_lv1b_design.md` section 2.
```

**Section 3.2, the `source` line and one new line in the code block:**

```
  source        'manifest' | 'certificate' | 'dex_strings' | 'resources' | 'bundled_text' | 'archive_layout'
                | 'answers' | 'rbi_list' | 'catalogue' | 'model' | 'hash_reputation'
  ...
  tag, effect, shown_source   the existing Evidence fields, kept so that the Report is rebuilt byte for byte
```

The rules sentence becomes: "The Report built from the records must match today's Report byte for byte for every existing fixture (golden check, section 12). Coverage facts are added in Lv1c."

**Section 3.3, sentence appended (Q2):** "A part with no members (no `classes*.dex`, no text candidates) is `complete` with a zero count, so the rule above keeps today's verdicts. Level 3 revisits files without DEX code."

**Section 4, Lv1b row (Q1 = b):**

```
| Lv1b | **Threat categories and evidence records.** Add `threat_labels.py` (section 3.1) and `evidence.py` (the `EvidenceRecord` of section 3.2 and the coverage rows of section 3.3). `analyse_apk` builds records first, then the Report from them, and returns the Report, the records and the coverage rows; `check_apk` returns its Report. Coverage and the category summary stay internal (no new Report fact). Add a mapping test (every emitted id is mapped or listed) and a golden check (every Report byte-identical to before). Design: `docs/plans/apk_lv1b_design.md`. | new `src/shield/apps/threat_labels.py`, new `src/shield/apps/evidence.py`, `apk.py`, `gambling_content.py` (one field), new `tests/test_apk_lv1b.py` | Opus xhigh design check, then Sonnet high build |
```

**Section 4, Lv1c row, "What" column gains:** "Also add the coverage rows as Report facts `coverage_<part>` (backend `apk.py`; copy approved by the owner), regenerate `apk.json` with `dump_apk_fixture.py` and list the Lv1a drift it brings in separately, and add a backend test that locks `apk.json` to the engine, as `test_lookup_frontend_fixtures_match_engine` does for `apps.json`." Its "Files" column gains `apk.py` and `tests/test_apk_lv1b.py`.

**Section 12, the gate command:** replace the module list with the eleven modules of section 10.4. The current list omits `tests/test_dex_strings.py` and `tests/test_apk_lv1.py`.

**Section 14:** tick Lv1b ("built, uncommitted", the files). Correct the Lv1a-F6 row, which still says "built, uncommitted" although it is commit `5afc33e`.

## 12. Files the build touches

New:
- `src/shield/apps/threat_labels.py`
- `src/shield/apps/evidence.py`
- `tests/test_apk_lv1b.py`

Changed:
- `src/shield/apps/apk.py` (section 6.1)
- `src/shield/apps/gambling_content.py` (section 6.2: one field and one `finally`)
- `docs/plans/apk_levels.md` (section 11)
- `docs/apk_checks.md`: a new "Level 1 (Lv1b)" section covering the category table pointer, the record fields, the coverage derivation table of section 7.1 and the verification record
- `docs/handoff/apk_scan_worklog.md`: the slice entry (plan rule 11) with golden counts, owner-file results and test counts per head
- `BUGS.md`: one new entry. "`frontend/src/lib/__fixtures__/apk.json` is stale against the backend since Lv1a (7 of 8 reports differ: `gambling_coverage` wording, `apk-gambling` gains `gambling_disguised` and `label_package_mismatch`, `apk-packed` assessment). No test locks it. Fix in Lv1c by regenerating it and adding a lock test." Use the existing BUGS.md format.

Scratchpad only, never in the repo: `lv1b_golden/apk_golden_plugin.py`, `compare.py`, `owner_check.py`, `before.jsonl`, `after.jsonl` and `owner_before.json`.

Not touched: `src/shield/contracts.py`, `apk_format.py`, `manifest_signals.py`, `behaviour_signals.py`, `engine.py`, `dex_strings.py`, `src/shield/api/main.py`, every file under `frontend/` (including `apk.json` and `dump_apk_fixture.py`), every existing test file, `CLAUDE.md`, `TODO.md` and `data/`.

## 13. Risks and what the build run must not do

Must not:
1. Change any title, detail, tag, effect or source string, the level logic, `PRIORITY_IDS`, the sort key, the order or content of facts, `LIMITATION`, or the `code_visibility` and `apk_no_signals` rules.
2. Add a Report fact, field or schema change. Schema 6 stays unchanged, and under Q1 = (b) no coverage or category fact is added.
3. Edit `apk_format.py`, the signal modules, `engine.py`, the API, contracts, any frontend file or any existing test. Do not regenerate `apk.json`.
4. Change `Clues.partial`, `coverage()`, `summary()` or `merge()`, or move the resource member out of first position in `scan_archive`.
5. Catch `UnknownEvidenceId` inside `analyse_apk`, or default an unknown id to supporting information.
6. Relax the golden comparison, skip a test or loosen an assertion (plan rule 10). Any difference stops the build and is reported.
7. Read, list or change `data/real/`, or list `data/demo_apks/`. Open only the two owner files by full path. Print no string from them.
8. Commit, merge, push or `git add` (plan rule 9).

Risks:
- **An unmapped id becomes "Could not read this file".** `main.py:302-303` turns any exception from `check_apk` into the fixed unreadable Report. An id missing from `MAPPING` would therefore lower a verdict to Can't judge rather than return a 500. L2 makes this impossible for literal ids, and the static set equality runs in the gates. Tier-dependent ids (`dex_webview`) are covered by L4 and L5. If `behaviour_signals.py:55` ever gains a `suspicious` tier for `dex_webview`, `TIER_RULES` must be updated in the same change.
- **The `finally` placement.** It must attach to the per-member `try` inside the loop, not to the loop. L12d (C15: resources partial, bundled complete) and L12e (the reverse) catch a misplacement.
- **Closures and rebinding.** `signal()` appends to `records`. The final tuple is bound to a new name (`final`), so nothing appends to a tuple.
- **Test-name confusion.** `tests/test_apk_l1b.py` (8 Nov handoff) and `tests/test_apk_lv1b.py` (this slice) differ by one letter. Both are in the gate list.
- **Categories from SDK-common strings.** The category summary inherits F2. On the owner files it would list "Hidden-installer signs" and "Device-control signs" from `dex_loading` and `dex_shell`, which ordinary ad and analytics SDKs also contain. Lv1b does not display the summary. Lv1c should decide, with the owner, whether DEX-only categories are shown before Lv3c attributes scope.
- **Empty summaries.** Q3 means a Likely-scam file can have no category line (answers-driven, model or hash). Lv1c must handle an empty summary.
- **Inaccurate shown sources.** `copycat`, `signer_mismatch` and `rbi_unlisted` show "Declared manifest metadata", and `packed_*` show the DEX string. They are kept to preserve the Report; fixing them is a visible change for a later slice.
- **Coverage is about parsing, not detection.** `complete` means that every supported member was read within budget. It does not mean that the file was fully analysed. Bytecode, native code, v2/v3 signatures and runtime behaviour stay out of scope. Lv1c's copy must say so.

## 14. Build order (Sonnet high)

1. Preconditions. `git status --short src tests` prints nothing. Run the "before" golden capture (section 10.2, steps 1–2) and the owner-file "before" capture (section 10.3).
2. Write `threat_labels.py` (section 4) from Table A.
3. Write `evidence.py` (section 5).
4. Edit `gambling_content.py` (section 6.2).
5. Edit `apk.py` (section 6.1), line by line from the table.
6. Write `tests/test_apk_lv1b.py` (section 10.1). Run it alone until it passes.
7. Run the "after" golden capture and `compare.py`; the result must be 0 differences. Run the owner-file "after" check; both must be identical.
8. Run the gates on both heads (section 10.4) and the messages and links golden.
9. Apply the doc updates: section 11 in the plan, plus `docs/apk_checks.md`, BUGS.md and the worklog entry.
10. Report: the files changed (only those in section 12), counts per head, golden counts (before / after / identical), the unseen ids from `compare.py`, the owner-file results and any deviation from this design.

## 15. Checks on this design

1. Only this file was created; `git status --short` shows it as the only new path.
2. Every id from section 2.1 appears exactly once in Table A (65 rows): 46 categorised and 19 supporting.
3. Schema 6 unchanged, and every file the build touches is listed in section 12.
