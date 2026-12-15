# Open bugs by APK roadmap level

**82 open entries.** The original top-level list mixes live issues with expressly fixed entries. The follow-up subsections also record completed changes in past tense. F2 remains open for its residual string-only warning behaviour. The resolved D38 substring item is excluded, and its continuing package-only limitation is captured by the main D38 row. Within each level, entries follow their order in `BUGS.md`. [Bug register](../BUGS.md#open)

The permission recipe and legacy-signal decision are the design dependency for Lv5. Lv6a needs cited APK identity references and clear coverage for each string source it uses. Lv4c needs to settle warning floors, scope, and the APK lending near-miss before the candidate is frozen. These assignments and priorities are triage judgments. The roadmap already names the impersonation gap and records the lending case as a known limit. [APK roadmap](../docs/plans/apk_levels.md) · [Decision log](../docs/decisions/README.md) · [Lv4c evidence inventory](lv4c_evidence_inventory.md#open-questions-for-lv4c) · [Lv6a impersonation inventory](lv6a_impersonation_inventory.md#open-questions-for-lv6a) · [Freeze checklist](lv7_freeze_checklist.md#after-level-6)

Severity covers warning and abstention changes, user-facing copy or presentation, and developer, data, or validation work. A compound entry takes its highest applicable severity. A file identifies the affected implementation or the closest documented owner. Dates come from the entry or its dated subsection. A date marked **Git** is the author date of the change currently attributed to that line. The original issue date is **not verified** for those rows because the register leaves it unstated.

## Count and date commands

```sh
awk '
/^## Open[[:space:]]*$/ {in_open=1; next}
/^## / {in_open=0}
!in_open || !/^- / {next}
{
  if (/^- \*\*/) {
    title=$0; sub(/^- \*\*/, "", title); sub(/\*\*.*/, "", title)
    active=(title !~ /[,;] fixed([,; )]|$)/)
  } else {
    active=(/^- Open,/ || /^- F2 \(/)
  }
  if (active) {open++; printf "%s%d", (open==1 ? "" : " "), NR}
  else closed++
}
END {printf "\nopen=%d excluded=%d total=%d\n", open, closed, open+closed}
' BUGS.md
```

```text
12 13 14 15 16 17 18 19 20 21 22 23 25 26 28 29 30 31 32 33 34 36 38 39 40 41 42 43 44 45 46 47 48 49 50 51 52 53 54 55 56 57 58 59 60 61 62 63 64 65 66 67 68 69 70 71 72 73 74 75 76 77 78 79 80 81 82 83 84 85 86 87 88 89 108 109 116 126 130 131 135 136
open=82 excluded=12 total=94
```

The output lists the `BUGS.md` line for each open entry, followed by counts. The same lines are linked in the table.

```sh
awk '/^### / || /^- / {s=$0; if (match(s,/[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]/)) print NR, substr(s,RSTART,RLENGTH)}' BUGS.md
git blame --date=short -- BUGS.md | awk '/\) - / && match($0,/[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] +[0-9]+\) - /) {d=substr($0,RSTART,RLENGTH); sub(/\) - /,"",d); print d}'
```

## Triage

| Open entry | Date | File or files | Severity | Fix level | Before Lv7 freeze | Reason |
|---|---|---|---|---|---|---|
| [Broad lending cues and package-only RBI lookup](../BUGS.md#L19) | 2026-11-21 | `src/shield/apps/lending.py`, `src/shield/apps/engine.py`, `src/shield/apps/apk.py` | affects verdicts | Lv4c | Yes (APK path) | Settle when lending wording and access evidence should establish a warning for an unrecognised package. Pin the bookkeeping near-miss and a genuine lender with name-only coverage without turning names into identity proof. Standalone lookup cleanup can wait. |
| [String-only DEX findings retain warning tiers](../BUGS.md#L116) | 2026-11-22 | `src/shield/apps/behaviour_signals.py`, `src/shield/apps/dex_structure.py` | affects verdicts | Lv4c | Yes | Specify how unknown and unreferenced scope affects ranking and coverage in the combiner. Pin cases with full and partial attribution, preserving the current warning floors and the approved adjustment for SDK-only findings. |
| [Bundled text sniff can overstate coverage](../BUGS.md#L126) | 2026-11-22 | `src/shield/apps/gambling_content.py`, `src/shield/apps/apk_summary.py` | affects verdicts | Lv4c | Yes | A member with readable text beyond an unrecognised prefix can hide evidence while coverage says Complete. Resolve the parser follow-up within its budgets and pin the coverage consumed by the combiner. Any Lv6 indicator that consumes sniffed archive text inherits this limitation. |
| [Legacy permission model misnames Android permissions](../BUGS.md#L108) | 2026-11-22 | `scripts/train_apk_classifier.py`, `src/shield/apps/permission_classifier.py`, `src/shield/apps/features_v2.py` | affects verdicts | Lv5 | Yes | The replacement recipe already maps the namespaces. Apply it consistently to fitting and runtime scoring, and explicitly retire or disable the legacy signal for the candidate, including if the comparison produces no shippable model. |
| [Empty app identity catalogue](../BUGS.md#L17) | 2026-11-21 | `src/shield/apps/catalog.json`, `src/shield/apps/apk.py` | affects verdicts | Lv6 | Yes | Lv6a should close the documented bank-impersonation gap with cited official package or namespace bindings and near-miss fixtures. Freeze the legacy catalogue's disposition and keep signer-mismatch claims tied to sourced certificate bindings. |
| [App file coverage is shown twice](../BUGS.md#L109) | 2026-11-23 | `src/shield/apps/apk_summary.py`, `src/shield/apps/apk.py`, `frontend/src/components/AppFileLayout.tsx` | affects only wording | Lv6 | No | Lv6b is a convenient point to review the older display facts against the coverage block. Treat any rewording or removal as a deliberate Report snapshot change. The duplicated copy leaves scoring intact. |
| [RBI directory is a dated snapshot](../BUGS.md#L18) | 2026-11-21 | `data/reference/rbi_digital_lending_apps.json`, `scripts/update_rbi_list.py` | affects verdicts | Lv7 prerequisite | Yes | Resolve the exact directory and metadata the candidate will load, including their provenance. Pin an approved snapshot and its hashes, or register deliberate absence and the resulting coverage. A name or package absent from a dated copy is weak evidence. |
| [Full candidate regression gate still due](../BUGS.md#L20) | 2026-11-21 | `docs/plans/apk_levels.md`, `docs/handoff/apk_scan_worklog.md` | dev-only | Lv7 prerequisite | Yes | Later Lv4b results are owner-reported for an earlier integration. Verify the final integrated candidate on both text heads and the applicable browser gates before locking it. |
| [Browser suites use stale result selectors](../BUGS.md#L12) | 2026-11-21 | `frontend/e2e/overlap.mjs`, `frontend/e2e/tabs.mjs` | dev-only | no level, backlog | No | These suites target the old shared result layout and sit outside the APK roadmap gates. |
| [Helpline link lost its urgency hint](../BUGS.md#L13) | 2026-11-21 | `frontend/src/components/Result.tsx` | affects only wording | no level, backlog | No | Restore the accessible timing hint in the shared result UI. The APK verdict is independent of the link copy. |
| [Hinglish heuristic rejects some mixed English SMS](../BUGS.md#L14) | 2026-11-21 | `src/shield/core/lang.py`, `src/shield/core/router.py` | affects verdicts | no level, backlog | No | The message language guard can abstain on English messages with Hindi terms. Revisit it with the English-only text policy. |
| [No dedicated lock for guarded Hinglish Reports](../BUGS.md#L15) | 2026-11-21 | `tests/test_lang.py` | dev-only | no level, backlog | No | Add message-specific coverage if the English-only guard remains part of the product contract. |
| [Link reputation lists reported stale](../BUGS.md#L16) | 2026-11-21 | `src/update_link_lists.py`, `run.sh` | affects verdicts | no level, backlog | No | List freshness affects link warnings and is a demo task. Record startup dependencies if the APK scorer uses the API. The lists are outside direct APK verdict computation. |
| [Genuine railway booking email gets a scam verdict](../BUGS.md#L21) | 2026-11-21 | `src/shield/core/router.py`, `src/pii.py`, `src/shield/messages/tactics.py` | affects verdicts | no level, backlog | No | The text head drives the false positive and masking adds a misleading payment reason. Both belong to the text and email path. |
| [Official-channel notices get scam verdicts](../BUGS.md#L22) | 2026-11-21 | `src/shield/core/router.py` | affects verdicts | no level, backlog | No | Use these documented false alarms in text-head validation. The in-app observation is not verified here because the messages were not replayed. |
| [Job-offer opener receives no warning](../BUGS.md#L23) | 2026-11-21 | `src/shield/core/router.py` | affects verdicts | no level, backlog | No | Early lures are a text recall gap. The in-app observation is not verified here because the message was not replayed. |
| [Betting deposit QR demo example cannot be attributed](../BUGS.md#L25) | 2026-11-21 | `src/shield/qr/payload.py`, `docs/demo/samples_by_level_v3.json` | affects verdicts | no level, backlog | No | The remaining issue is a payment payload without gambling-site identity. The QR engine abstains, and the APK gambling evidence path is separate. |
| [OTP request shows a payment reason](../BUGS.md#L26) | 2026-11-21 | `src/shield/messages/tactics.py` | affects only wording | no level, backlog | No | The OTP token creates an unrelated message rationale. Fix the tactic copy or predicate with the existing Report locks in mind. |
| [Text training labels conflate fraud, promotions and genuine notices](../BUGS.md#L28) | 2026-11-07 | `data/final/messages.csv`, `src/baseline_retrain_experiment.py` | affects verdicts | no level, backlog | No | Correct labels in a new versioned text corpus and evaluate there. The APK model protocols use a separate permission dataset. |
| [UPI masking handles lack provenance](../BUGS.md#L29) | 2026-10-30 | `src/pii.py`, `src/shield/transactions/handles.py` | dev-only | no level, backlog | No | Source any replacement list through a versioned mask. The payments engine already uses a separate sourced reference list. |
| [Folded text misses some disguises](../BUGS.md#L30) | 2026-10-28 | `src/shield/core/fold.py`, `src/shield/messages/rules.py` | affects verdicts | no level, backlog | No | Separator and script gaps can hide message rules. The APK roadmap uses bounded static evidence and specifies model preprocessing separately. |
| [Rules-only text baseline and ablation are missing](../BUGS.md#L31) | 2026-10-29 | `src/baseline.py`, `reports/calibration_muril_v2.md` | dev-only | no level, backlog | No | Fulfil the message evaluation commitments alongside the text baseline. Lv5 has its own APK comparison and calibration protocol. |
| [Dev server is exposed on the local network](../BUGS.md#L32) | 2026-10-28 | `run.sh` | dev-only | no level, backlog | No | The owner deferred changing the local demo binding. The candidate can score through the direct local checker. |
| [OCR is unreliable on real public screenshots](../BUGS.md#L33) | 2026-10-25 | `src/shield/ocr/reader.py`, `src/intake_screens.py` | affects verdicts | no level, backlog | No | Poor reads can alter the text sent for scoring. Improve screenshot input separately from static APK scanning. |
| [Phone-message collection conflicts with held-out data](../BUGS.md#L34) | 2026-10-25 | `docs/plans/data_acquisition.md` | dev-only | no level, backlog | No | Keep the message train and test boundary during any new collection. The APK protocol uses different memberships. |
| [Legacy Kaggle text dataset lacks build metadata](../BUGS.md#L36) | 2026-10-29 | `notebooks/kaggle_finetune.ipynb`, `src/finetune.py` | dev-only | no level, backlog | No | Affects reproducibility of legacy text training. APK fitting uses its own loader and recipe. |
| [Investment messages show both false alarms and missed lures](../BUGS.md#L38) | 2026-10-24 | `src/shield/messages/invest_rules.py`, `docs/plans/investment_scams.md` | affects verdicts | no level, backlog | No | Resolve the message labelling, raw token context and model errors in the text project. |
| [Investment-rule validation has optimistic estimates](../BUGS.md#L39) | 2026-10-25 | `src/eval_invest_rules.py`, `src/shield/messages/invest_rules.py` | affects verdicts | no level, backlog | No | The proxy, validation tuning and raise-only rules leave uncertain generalisation and known message false positives. |
| [MuRIL misses short scams and flags benign credential contexts](../BUGS.md#L40) | 2026-10-21 | `src/shield/core/router.py`, `reports/eval_muril_v2.md` | affects verdicts | no level, backlog | No | Credential-context errors and generic model explanations belong to the message head and its operating point. |
| [Account-like numbers can escape the shipped text mask](../BUGS.md#L41) | 2026-10-21 | `src/pii.py` | dev-only | no level, backlog | No | A privacy and data-versioning issue. A newer mask exists, while the shipped text models retain the older mask. |
| [Translation protection misses some URL suffixes](../BUGS.md#L42) | 2026-10-21 (Git) | `src/protect.py`, `src/build_text.py` | dev-only | no level, backlog | No | The text builder already excluded the known broken translations. Fix protection before the next translation build. |
| [Link parser absorbs adjacent script letters](../BUGS.md#L43) | 2026-10-21 | `src/textprep.py` | affects verdicts | no level, backlog | No | A misparsed host can alter message link checks. Current Lv6 resource indicator work has no dependency on host scoring. |
| [Benign translations share clusters with scam labels](../BUGS.md#L44) | 2026-10-21 (Git) | `src/build_text.py`, `reports/splits_v2.md` | dev-only | no level, backlog | No | Resolve the conflicting labels in the text data. The affected clusters are within a split. |
| [Safe-link checks still have coverage and explanation gaps](../BUGS.md#L45) | 2026-10-18 | `src/shield/links/`, `src/update_link_lists.py` | affects verdicts | no level, backlog | No | Brand domain coverage, suffix parsing and other gaps affect link checks. Carry forward the unresolved issues, including the missing popular-site lowering reason. |
| [Sender/content mismatch rule is unbuilt](../BUGS.md#L46) | 2026-10-18 (Git) | `src/shield/core/sender_rule.py` | affects verdicts | no level, backlog | No | Validate the proposed SMS sender safeguard with representative messages. It has no APK caller. |
| [Sender hints can soften scam messages](../BUGS.md#L47) | 2026-10-18 | `src/shield/core/sender_rule.py` | affects verdicts | no level, backlog | No | The dormant API sender path still has parser and hard-risk gaps. Reassess it if sender input returns. |
| [Screenshot OCR can lose links and change amounts](../BUGS.md#L48) | 2026-10-17 | `src/shield/ocr/reader.py` | affects verdicts | no level, backlog | No | User review mitigates OCR noise, which can still remove inputs to message and link rules. |
| [PIN-to-receive evidence has narrow coverage](../BUGS.md#L49) | 2026-10-17 | `src/shield/messages/rules.py`, `src/shield/messages/tactics.py` | affects verdicts | no level, backlog | No | The open cases affect credential evidence and can leave message verdicts wrong. Revisit with independent text validation. |
| [Credential-request rule misses wording and flags some delivery instructions](../BUGS.md#L50) | 2026-10-17 (Git) | `src/shield/messages/rules.py` | affects verdicts | no level, backlog | No | Verb, delivery and negation gaps can change message rule floors. Retain the already fixed controls when revisiting this entry. |
| [Harmless free-hosting subdomains can trigger brand warnings](../BUGS.md#L51) | 2026-10-09 (Git) | `src/shield/links/lookalike.py`, `reports/url_head.md` | affects verdicts | no level, backlog | No | The shared-host link predicate is separate from the official-package namespace indicator. |
| [Host-only URL head has weak brand discrimination](../BUGS.md#L52) | 2026-10-17 | `src/url_head.py`, `src/url_experiments.py` | affects verdicts | no level, backlog | No | Revisit feature quality in a URL-head experiment. The APK malware models do not read URL-model scores. |
| [Text head learns amount and date formatting](../BUGS.md#L53) | 2026-10-17 | `src/text_shortcuts.py`, `reports/text_shortcuts.md` | affects verdicts | no level, backlog | No | The entry documents a small text-model shortcut and records the decision to defer masking changes. |
| [URL token remains a synthetic scam shortcut](../BUGS.md#L54) | 2026-10-21 (Git) | `src/build_text.py`, `reports/url_token.md` | affects verdicts | no level, backlog | No | Rebalance synthetic text examples in a future dataset version. APK permission features are independent. |
| [Sanity report interpretation predates the URL token](../BUGS.md#L55) | 2026-10-09 (Git) | `reports/sanity.md` | dev-only | no level, backlog | No | Refresh the text evaluation explanation when its report next changes. |
| [Message tactic tags use untuned keywords](../BUGS.md#L56) | 2026-10-09 (Git) | `src/shield/messages/tactics.py` | affects only wording | no level, backlog | No | These tags determine explanatory copy on the message path. Lv4c orders APK evidence records. |
| [Linkless betting messages receive no warning](../BUGS.md#L57) | 2026-10-09 | `src/shield/messages/tactics.py`, `src/shield/core/router.py` | affects verdicts | no level, backlog | No | The APK gambling rules and built link lookup leave the linkless text case unresolved. |
| [Gambling URL training contains shortcuts](../BUGS.md#L58) | 2026-10-10 (Git) | `src/build_urls.py`, `reports/gambling_url_head.md` | affects verdicts | no level, backlog | No | Handle the shortcuts at the next URL-head retrain. The APK model uses aligned permission features. |
| [Some gambling review rows remain unresolved](../BUGS.md#L59) | 2026-10-10 | `reports/gambling_manual_review.csv`, `src/build_urls.py` | dev-only | no level, backlog | No | The unresolved rows are excluded from URL training. Their review is separate from APK labels and fixtures. |
| [Gambling domain lookup has coverage gaps](../BUGS.md#L60) | 2026-10-23 | `src/shield/links/gambling.py`, `src/gambling_lists.py` | affects verdicts | no level, backlog | No | This is URL feed and host matching coverage. APK gambling checks use bundled terms and local file evidence. |
| [Gambling domain scan leaves lower-ranked sites uncovered](../BUGS.md#L61) | 2026-10-17 | `src/gambling_app_check.py`, `reports/gambling_app_check.md` | affects verdicts | no level, backlog | No | The residual risk concerns the long tail of link domains. Keep it with link-reputation maintenance. |
| [Benign safety advisories can still be flagged](../BUGS.md#L62) | 2026-10-17 | `src/shield/config.py`, `src/otp_advisory.py` | affects verdicts | no level, backlog | No | The advisory cap is deliberately off. Reassess on the text validation corpus before changing it. |
| [App privacy checks lack full verification](../BUGS.md#L63) | 2026-10-28 | `src/shield/core/router.py`, `docs/decisions/README.md` | dev-only | no level, backlog | No | This item tracks verification of shared product privacy. The Lv6a privacy profile concerns permissions and outbound-channel evidence in the submitted file. |
| [URL head lacks benign free-hosting examples](../BUGS.md#L64) | 2026-10-09 | `src/url_head.py`, `reports/url_head.md` | affects verdicts | no level, backlog | No | The training coverage gap can over-flag benign links. Resolve it with representative URL data. |
| [Text pipeline lacks general person-name masking](../BUGS.md#L65) | 2026-10-21 | `src/pii.py`, `src/build_text.py` | dev-only | no level, backlog | No | This is an important privacy gap in message data handling. It has no demonstrated verdict effect and is independent of the APK freeze. |
| [Near-duplicate message templates still cross splits](../BUGS.md#L66) | 2026-10-21 (Git) | `src/build_text.py`, `reports/splits_v2.md` | dev-only | no level, backlog | No | The message evaluation may overstate generalisation. The APK preregistration separately controls families and package overlap. |
| [Job-post company grouping requires a profile](../BUGS.md#L67) | 2026-10-21 | `src/company_key.py`, `src/build_text.py` | dev-only | no level, backlog | No | Tighten the text-data grouping before a new job-post evaluation. APK grouping uses package and malware-family keys. |
| [Fraud message splits lack stratification](../BUGS.md#L68) | 2026-10-07 (Git) | `src/build_text.py` | dev-only | no level, backlog | No | Text category representation is a split-design issue separate from the registered APK memberships. |
| [Held-out message attacks have few real parents](../BUGS.md#L69) | 2026-10-09 | `src/build_text.py`, `data/final/messages_adv_test.csv` | dev-only | no level, backlog | No | Expand future independent text probes and document uncertainty. The APK candidate has separate holdouts. |
| [Synthetic India text source lacks validation rows](../BUGS.md#L70) | 2026-10-21 | `src/build_text.py`, `reports/eval_muril_v2.md` | dev-only | no level, backlog | No | The imbalance limits text validation by source. It is outside the APK benchmark. |
| [Text validation and test sets have uneven composition](../BUGS.md#L71) | 2026-10-07 (Git) | `src/build_text.py` | dev-only | no level, backlog | No | Report the imbalance or address it in a future text split version. |
| [Text baseline omits augmented data](../BUGS.md#L72) | 2026-10-07 (Git) | `src/baseline.py` | dev-only | no level, backlog | No | A candidate text experiment. APK model comparisons use their own feature table and split rules. |
| [Scam-page extractor lacks an end-to-end run](../BUGS.md#L73) | 2026-10-07 (Git) | `src/extract_scams.py` | dev-only | no level, backlog | No | Validate the text acquisition pipeline separately and keep its output away from protected evaluation data. |
| [Extractor drops multiline blockquotes](../BUGS.md#L74) | 2026-10-07 (Git) | `src/extract_scams.py` | dev-only | no level, backlog | No | This loses potential text training inputs. It has no connection to APK resource coverage. |
| [Extractor relies on its model to mask victim names](../BUGS.md#L75) | 2026-10-07 (Git) | `src/extract_scams.py` | dev-only | no level, backlog | No | An acquisition privacy issue. A separate redaction check would protect text data before retention. |
| [Local extractor can silently clip long pages](../BUGS.md#L76) | 2026-10-07 (Git) | `src/extract_scams.py` | dev-only | no level, backlog | No | Make truncation visible in the text acquisition workflow. The APK scanner has its own budgets. |
| [Local extractor has not been validated with a model](../BUGS.md#L77) | 2026-10-07 (Git) | `src/extract_scams.py` | dev-only | no level, backlog | No | Its local-model integration is unverified text acquisition tooling. |
| [Extractor repeats completed pages on each run](../BUGS.md#L78) | 2026-10-07 (Git) | `src/extract_scams.py` | dev-only | no level, backlog | No | This is acquisition cost and runtime overhead with no APK scoring dependency. |
| [Stock-group scam lures carry benign training labels](../BUGS.md#L79) | 2026-10-22 (Git) | `src/build_text.py`, `docs/opportunities/probe_results.md` | affects verdicts | no level, backlog | No | Version corrected text labels and use independent probes to assess missed early lures. |
| [Theme-switch animation is choppy on phones](../BUGS.md#L80) | 2026-10-23 | `frontend/src/lib/themeSwitch.ts` | affects only wording | no level, backlog | No | A user-facing presentation issue in the shared shell. It leaves verdicts and evidence intact. |
| [Exact-brand link rule has reference coverage gaps](../BUGS.md#L81) | 2026-10-23 | `src/shield/links/exact_brands.json`, `src/shield/links/lookalike.py` | affects verdicts | no level, backlog | No | Audit web-domain rules in the links track. The Lv6a APK list needs its own official package bindings. |
| [Real-message intake still needs manual checks](../BUGS.md#L82) | 2026-10-25 | `src/intake_real.py` | dev-only | no level, backlog | No | Intake and masking limits affect message-data hygiene. The APK held-out procedure uses a separate loader. |
| [Free-coupon messages trigger a payment-ask rule](../BUGS.md#L83) | 2026-10-30 | `src/shield/transactions/rules.py`, `src/shield/core/router.py` | affects verdicts | no level, backlog | No | Resolve the message payment cue and validate the negative cases in its own path. APK questionnaire answers are separate. |
| [Shipped text model performed poorly on the real-message evaluation](../BUGS.md#L84) | 2026-11-21 | `reports/real_eval_v1.md`, `reports/real_eval_v1_notes.md` | affects verdicts | no level, backlog | No | High priority for the English text release under the documented fresh-batch gate. The spent evaluation is distinct from APK evaluation. |
| [Payments checker has known verification limits](../BUGS.md#L85) | 2026-11-04 | `src/shield/transactions/` | affects verdicts | no level, backlog | No | Missing recipient, handle and payment context can limit payment assessments. APK warnings use separate evidence. |
| [Theme-switch browser case flakes](../BUGS.md#L86) | 2026-11-04 | `frontend/e2e/switch.mjs` | dev-only | no level, backlog | No | Stabilise the shared frontend test. It is outside the APK gate named in the roadmap. |
| [Browser favicon request fails](../BUGS.md#L87) | 2026-11-04 | `frontend/index.html` | affects only wording | no level, backlog | No | A tab presentation issue with no analysis dependency. |
| [URLhaus key is named differently in two scripts](../BUGS.md#L88) | 2026-11-04 | `src/pull_urls.py`, `src/update_link_lists.py` | dev-only | no level, backlog | No | Align configuration in URL tooling. The direct APK candidate does not use URLhaus. |
| [Root project instructions exceed a documented reader limit](../BUGS.md#L89) | 2026-11-04 | `CLAUDE.md` | dev-only | no level, backlog | No | The current file still exceeds the documented limit. Reader behaviour is not verified because the audit checked the file size only. |
| [Signature rollback is displayed as a fact](../BUGS.md#L130) | 2026-11-24 | `src/shield/apps/apk_signature.py`, `docs/plans/apk_lv3b_design.md` | affects verdicts | no level, backlog | No | A warning could change package assessments, but owner decision OD6 keeps the current fact-only policy through the freeze. |
| [Desktop signing oracle cannot verify RSA-PSS fixtures](../BUGS.md#L131) | 2026-11-24 | `tests/test_apk_lv3b.py`, `docs/handoff/apk_scan_worklog.md` | dev-only | no level, backlog | No | The build record documents an alternate synthetic OpenSSL check. Real-file cross-check coverage remains not verified because the recorded sample had no RSA-PSS example. |
| [Optional hash lookup rate limits reset per worker](../BUGS.md#L135) | 2026-11-24 | `src/shield/apps/hash_reputation.py`, `src/shield/apps/pool.py` | affects verdicts | no level, backlog | No | Separate budgets can change when a hash warning is available. OD5 deferred the fix, and the freeze checklist requires this lookup to be off. |
| [Repeated upload cancellations churn the worker pool](../BUGS.md#L136) | 2026-11-24 | `src/shield/apps/pool.py`, `docs/plans/apk_lv4b_design.md` | affects verdicts | no level, backlog | No | Repeated worker replacement can impair the interactive service. Use the registered scorer entry point and record pool settings. The direct checker is independent of disconnects. |

## Before the Level 7 freeze

- **Lv4c**. Lock scope, coverage and warning-floor behaviour for string-only DEX findings. [String-only DEX findings retain warning tiers](../BUGS.md#L116)
- **Lv4c**. Correct or qualify the scanner’s Complete coverage when eligible text may have been missed. [Bundled text sniff can overstate coverage](../BUGS.md#L126)
- **Lv4c**. Resolve the APK lending false-positive policy and update its positive and near-miss fixtures. [Broad lending cues and package-only RBI lookup](../BUGS.md#L19)
- **Lv5**. Use the corrected permission recipe and record the legacy classifier’s disposition. [Legacy permission model misnames Android permissions](../BUGS.md#L108)
- **Lv6**. Close the bank-impersonation gap and freeze the cited identity references. [Empty app identity catalogue](../BUGS.md#L17)
- **Lv7 prerequisite**. Register the exact RBI copy and metadata, or the deliberate absence and its effect. [RBI directory is a dated snapshot](../BUGS.md#L18)
- **Lv7 prerequisite**. Complete and record the applicable gates on the final merged candidate. [Full candidate regression gate still due](../BUGS.md#L20)

The freeze checklist pins the scoring entry point, effective configuration and evidence schema. Optional hash lookup is disabled for candidate scoring. External signing-oracle parity, the owner-deferred signature policy, shared copy work and interactive worker churn can remain documented limits. The APK-specific gates apply even though this audit did not run tests. [Freeze checklist](lv7_freeze_checklist.md#after-level-6)

## Local verification

The directory and legacy model were Git-ignored and absent in `scam-bugs`. The directory, its metadata and the legacy model were read at the same paths in `/Users/kiyo/scam-project`, read-only. The checks printed aggregate counts and model feature identifiers.

```sh
jq -r '"catalog apps=\(.apps|length)"' src/shield/apps/catalog.json
for artifact in data/reference/rbi_digital_lending_apps.json data/reference/rbi_digital_lending_apps.meta.json models/apk/permission_classifier_v1.json; do
  chosen="./$artifact"
  [ -f "$chosen" ] || chosen="/Users/kiyo/scam-project/$artifact"
  printf '%s\n' "$chosen"
  case "$artifact" in
    *.meta.json) jq '{built_at, source_date, source_export_date, rows, row_count, packages, names} | with_entries(select((.value | type) == "number" or ((.value | type) == "string" and (.value | test("^[0-9T:.+Z-]+$")))))' "$chosen" ;;
    *rbi*) jq 'to_entries | map(select((.value|type) == "array") | {key, value:(.value|length)}) | from_entries' "$chosen" ;;
    *classifier*) jq '{accepted, namespace_features:[.features[] | select(test("VOICEMAIL|SHORTCUT|SET_ALARM"))]}' "$chosen" ;;
  esac
done
jq -r '.built_utc // empty' /Users/kiyo/scam-project/data/reference/rbi_digital_lending_apps.meta.json
```

The catalogue contains **0** entries. The fallback RBI copy contains **441** package records and **1,183** names. Its sidecar reported `built_utc` as `2026-11-19T14:36:13+00:00`, earlier than the D38 rebuild date in the bug register. The reason for the date discrepancy is **not verified** because the fallback files do not establish the rebuild history. Current RBI publication freshness is **not verified** because this was an offline audit. The accepted legacy model includes unqualified voicemail features. The replacement recipe declares the corrected namespaces. [RBI updater](../scripts/update_rbi_list.py) · [Permission recipe](../src/shield/apps/features_v2.py)

```sh
rg -n 'VOICEMAIL|SHORTCUT|SET_ALARM|full pytest|owner reported.*pytest' src/shield/apps/features_v2.py src/shield/apps/permission_classifier.py scripts/train_apk_classifier.py docs/plans/apk_levels.md | cut -c 1-220
wc -c CLAUDE.md
```

Runtime behaviour, past benchmark results and final gate status are **not verified** in this audit because execution was outside scope. The triage reflects the repository’s recorded observations and static inspection.

The Git-ignored text dataset files named in the table were also absent here. Only their headers were checked at the corresponding fallback paths. The CSV records were outside this audit.

```sh
for artifact in data/final/messages.csv data/final/messages_adv_test.csv; do
  awk 'NR == 1 {printf "%s: header readable\n", FILENAME; exit}' "/Users/kiyo/scam-project/$artifact"
done
```

```sh
pwd && git branch --show-current
git status --short
```

```text
/Users/kiyo/scam-bugs
codex-bugs
?? reports/bugs_triage_by_level.md
```

## Most urgent entries

1. **Legacy permission model namespace bug.** Align the model used for comparison and shipping with the corrected permission recipe before Lv5 selects a candidate. [BUGS.md](../BUGS.md#L108)
2. **Empty app identity catalogue.** Establish sourced package or namespace bindings so Lv6a can flag the documented impersonation case and distinguish legitimate near-misses. [BUGS.md](../BUGS.md#L17)
3. **Bundled text coverage can be overstated.** Fix the ambiguity before Lv4c and Lv6a rely on evidence from the same scan. [BUGS.md](../BUGS.md#L126)
4. **String-only DEX warning tiers.** Define how incomplete attribution affects evidence ranking before the combiner’s decisions and explanations are frozen. [BUGS.md](../BUGS.md#L116)
5. **Broad lending cues and package-only RBI lookup.** Resolve what warrants a lending warning so the India fixture suite captures the intended treatment of non-lenders and name-only lenders. [BUGS.md](../BUGS.md#L19)
