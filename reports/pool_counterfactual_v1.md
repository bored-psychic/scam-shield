# Development-pool counterfactual v1 — P1

## Methodology

A. Current no-sender router/report result. B. Proposed sender_kind-only ceiling applied to A.

B changes only likely_scam to suspicious when sender_kind=dlt_header, canonical model.text evidence exists, no rule.* evidence exists anywhere in the message/descendant Reports (including reassuring rule.safety_advice), and no child/descendant Report is suspicious or likely_scam. Tactic/fold cues are not automatically rule hits. Complete empty evidence/child lists establish absence; missing observations are unresolved, never eligible. Unknown/unscored links are not bad-link levels by this predicate; their presence and pending checks are counted separately.

Each CSV row is passed once to router.analyse(text, text_model, url_model, live=False), then report.to_report(text, result, input="message"). No sender argument is supplied. The ordinary D22 sender=None branch remains a no-op; no sender-dependent D22 branch is evaluated on pool text. B is stored as a separate categorical value and never changes a router result, Report, score, rule or model prediction. The default head has SHIELD_TEXT_HEAD unset in a fresh process; baseline has SHIELD_TEXT_HEAD=baseline in a second fresh process. Both run sequentially on CPU. Each worker loads its text head and URL model once, verifies the concrete classes and refuses fallback.

LOKY_MAX_CPU_COUNT=1 prevents joblib from probing physical CPU count with an external sysctl process. An invented example.invalid fixture initializes the URL path before pool access; its link is never requested.

Schema (validated before these names were printed once): id, text, label, language, category, overlap, source_row_hash, source, source_type, sender_kind, group_id, group_size, label_priority, kw_bucket, provenance, is_synthetic.
Required: text, label, sender_kind. Optional present: group_id, kw_bucket, label_priority, language; absent: none.
Parsed rows=985; genuine=898; scam=87; complete observed groups=580; missing-group rows=0.
Labels must be 0=genuine or 1=scam; invalid labels block completion. Metadata values are source-allowlisted. Unknown values are represented only by counts and unknown_value, empty values by missing. Optional metadata is never inferred from text. Original group IDs are mapped in first-occurrence order to local integers without emitting the mapping. Group sizes come from observed pool rows, not the stored group_size. Any missing group makes all group analyses unavailable.

Flagged=suspicious or likely_scam. promotional, no_warning_signs and cant_judge are unflagged. A scoring failure is a failure, not cant_judge; any failed row prevents report publication. Precision=TP/(TP+FP); recall=TP/(TP+FN); F1=2TP/(2TP+FP+FN); false-alarm rate=FP/(FP+TN). Undefined denominators are NA. Likely-only rates are separate severity measures, using all rows of the relevant label as denominator.

Uncertainty: Wilson 95% intervals use z=1.96 for row-level flagged, Likely-only and eligible proportions; these ignore template dependence. Group-balanced row weight=1/observed full-group size, including mixed-label groups. Paired whole-group percentile bootstrap uses 2000 replicates, NumPy default_rng seed=20261105, sampling the same number of complete observed groups with replacement. A and B share each draw; fixed observed-size weights are multiplied by group multiplicity. Intervals are 2.5th/97.5th percentiles with valid replicate counts; no inference occurs during bootstrap. Transition mass is the changed group-balanced weight; transition share divides it by weighted label mass. Mean within-group rates use each group's label-specific denominator and are reported separately from weighted-confusion rates.

## Existing sender policy

D22 apply_sender takes the completed router dict, a parsed SenderID and the message; it mutates the dict level and attaches parsed sender/rule/previous-level/hard-risk metadata. It runs last, after models, rules, gambling, positive-link handling, language and safety caps. Hard-risk blockers are credential requests (OTP/PIN/CVV/password), PIN-to-receive, URL-model phishing level before the URL-alone cap (except P1/P2 positive links), link red flags, free-host lookalikes, gambling, legal/secrecy/cutoff/earning fear families, selected payment-demand cues and investment-rule hits. Any blocker prevents DLT softening. Without blockers, a parsed DLT suffix P sets Promotional at any starting level, including Cannot judge; S/T/G/no suffix and bare headers only cap Likely scam at Suspicious. Mobile senders never change level and add a reason only at a flagged level. Other senders change no level and add no rule reason. None, empty and whitespace senders are a no-op. The parser classifies format; it does not verify registration. report.py renders the router result, sender evidence and advice; it accepts neither pool sender_kind nor an independent sender_kind ceiling. Promotional neutralizes the message text warning and uses marketing advice.

Source-inspected existing coverage: tests/test_sender.py P1 (parser), D1–D13 (decision table), H1–H2 (hard risks and payment-cue truncation), E1 (empty-sender identity), F1–F4 (fear families, benign promotional wording, password requests), R1 (reason slots); tests/test_contracts.py A16/A17 (empty-sender and sender invariants); tests/test_api.py T10/T11/T12 and /api/check T18 cover sender acceptance, identity and privacy. These tests were inspected, not executed. The golden_w1.py calling convention was inspected; its corpus and workflow were not run.

The pool has no raw sender strings. sender_rule.py cannot be evaluated with the original senders on this pool. sender_kind does not recover the legacy parser result or promotional suffix.

intake_real.sender_kind accepts broad alphanumeric formats with at least two letters; parse_sender accepts specific prefixed or six-character bare header formats, plus a stricter Indian-mobile format. Neither verifies registration. report.py renders D22 and does not recover raw sender identity from pool metadata. Legacy raw-sender effect is NA in every table, never measured as zero. B does not identify the full legacy-plus-new-policy effect.

### Category validation

| field | unknown value rows | missing value rows |
|---|---|---|
| label | 0 | 0 |
| sender_kind | 0 | 0 |
| kw_bucket | 0 | 0 |
| label_priority | 0 | 0 |
| language | 0 | 0 |

## muril


### Rows, groups, labels and coverage

| rows | groups | genuine | scam | attempted | successful | failed |
|---|---|---|---|---|---|---|
| 985 | 580 | 898 | 87 | 985 | 985 | 0 |

### Scoring exceptions

| exception class | count |
|---|---|
| none | 0 |

### Denied audit events (all were blocked)

| phase | protected path | network/socket | persistent write | child process |
|---|---|---|---|---|
| startup | 0 | 1 | 1 | 0 |
| scoring | 0 | 0 | 0 | 0 |

### Loaded models and policy settings

| setting | value |
|---|---|
| text_sha256 | fc3bdaf17cbb11483daa33745d1a01b766aed1c7a5ddc3f81b54f321201c8cf9 |
| url_sha256 | a8f6d9ccf7db2a23cc4b89c66733351d0672c4d526ce59af039a5e4c4fd1ae76 |
| metadata_sha256 | b3fc51aeabda9d76c03894d4c866a2215b503de0c97e1073a1b3e4c15d02586a |
| head | muril |
| loaded_kind | muril |
| device | cpu |
| mask_version | v2 |
| text_thresholds | 0.103154, 0.436493 |
| url_thresholds | 0.662000, 0.903000 |
| url_alone_max | 1 |
| lang_cap | True |
| safety_cap | False |
| fold | True |
| invest_rules | True |

### Five-level distributions by label and sender_kind

| label | sender_kind | level | A n | B n |
|---|---|---|---|---|
| 0 | all | no_warning_signs | 321 | 321 |
| 0 | all | suspicious | 50 | 440 |
| 0 | all | likely_scam | 519 | 129 |
| 0 | all | cant_judge | 8 | 8 |
| 0 | all | promotional | 0 | 0 |
| 0 | dlt_header | no_warning_signs | 207 | 207 |
| 0 | dlt_header | suspicious | 44 | 434 |
| 0 | dlt_header | likely_scam | 425 | 35 |
| 0 | dlt_header | cant_judge | 0 | 0 |
| 0 | dlt_header | promotional | 0 | 0 |
| 0 | mobile_number | no_warning_signs | 111 | 111 |
| 0 | mobile_number | suspicious | 6 | 6 |
| 0 | mobile_number | likely_scam | 89 | 89 |
| 0 | mobile_number | cant_judge | 8 | 8 |
| 0 | mobile_number | promotional | 0 | 0 |
| 0 | n/a | no_warning_signs | 0 | 0 |
| 0 | n/a | suspicious | 0 | 0 |
| 0 | n/a | likely_scam | 0 | 0 |
| 0 | n/a | cant_judge | 0 | 0 |
| 0 | n/a | promotional | 0 | 0 |
| 0 | other | no_warning_signs | 0 | 0 |
| 0 | other | suspicious | 0 | 0 |
| 0 | other | likely_scam | 2 | 2 |
| 0 | other | cant_judge | 0 | 0 |
| 0 | other | promotional | 0 | 0 |
| 0 | short_code | no_warning_signs | 3 | 3 |
| 0 | short_code | suspicious | 0 | 0 |
| 0 | short_code | likely_scam | 3 | 3 |
| 0 | short_code | cant_judge | 0 | 0 |
| 0 | short_code | promotional | 0 | 0 |
| 1 | all | no_warning_signs | 4 | 4 |
| 1 | all | suspicious | 4 | 28 |
| 1 | all | likely_scam | 79 | 55 |
| 1 | all | cant_judge | 0 | 0 |
| 1 | all | promotional | 0 | 0 |
| 1 | dlt_header | no_warning_signs | 0 | 0 |
| 1 | dlt_header | suspicious | 0 | 24 |
| 1 | dlt_header | likely_scam | 27 | 3 |
| 1 | dlt_header | cant_judge | 0 | 0 |
| 1 | dlt_header | promotional | 0 | 0 |
| 1 | mobile_number | no_warning_signs | 2 | 2 |
| 1 | mobile_number | suspicious | 0 | 0 |
| 1 | mobile_number | likely_scam | 52 | 52 |
| 1 | mobile_number | cant_judge | 0 | 0 |
| 1 | mobile_number | promotional | 0 | 0 |
| 1 | n/a | no_warning_signs | 0 | 0 |
| 1 | n/a | suspicious | 0 | 0 |
| 1 | n/a | likely_scam | 0 | 0 |
| 1 | n/a | cant_judge | 0 | 0 |
| 1 | n/a | promotional | 0 | 0 |
| 1 | other | no_warning_signs | 0 | 0 |
| 1 | other | suspicious | 0 | 0 |
| 1 | other | likely_scam | 0 | 0 |
| 1 | other | cant_judge | 0 | 0 |
| 1 | other | promotional | 0 | 0 |
| 1 | short_code | no_warning_signs | 2 | 2 |
| 1 | short_code | suspicious | 4 | 4 |
| 1 | short_code | likely_scam | 0 | 0 |
| 1 | short_code | cant_judge | 0 | 0 |
| 1 | short_code | promotional | 0 | 0 |

### Full A to B level transition matrix: label 0

| A / B | no_warning_signs | suspicious | likely_scam | cant_judge | promotional |
|---|---|---|---|---|---|
| no_warning_signs | 321 | 0 | 0 | 0 | 0 |
| suspicious | 0 | 50 | 0 | 0 | 0 |
| likely_scam | 0 | 390 | 129 | 0 | 0 |
| cant_judge | 0 | 0 | 0 | 8 | 0 |
| promotional | 0 | 0 | 0 | 0 | 0 |

### Full A to B level transition matrix: label 1

| A / B | no_warning_signs | suspicious | likely_scam | cant_judge | promotional |
|---|---|---|---|---|---|
| no_warning_signs | 4 | 0 | 0 | 0 | 0 |
| suspicious | 0 | 4 | 0 | 0 | 0 |
| likely_scam | 0 | 24 | 55 | 0 | 0 |
| cant_judge | 0 | 0 | 0 | 0 | 0 |
| promotional | 0 | 0 | 0 | 0 | 0 |

### Existing sender handling (starting level is no-sender router level)

| label | sender_kind | router start | rows | router -> Report A destinations (n) | A -> B transitions (n) | legacy raw-sender effect |
|---|---|---|---|---|---|---|
| 0 | dlt_header | no_warning_signs | 207 | no_warning_signs:207; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | no_warning_signs->no_warning_signs:207 | NA |
| 0 | dlt_header | suspicious | 44 | no_warning_signs:0; suspicious:44; likely_scam:0; cant_judge:0; promotional:0 | suspicious->suspicious:44 | NA |
| 0 | dlt_header | likely_scam | 425 | no_warning_signs:0; suspicious:0; likely_scam:425; cant_judge:0; promotional:0 | likely_scam->suspicious:390; likely_scam->likely_scam:35 | NA |
| 0 | dlt_header | cant_judge | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | dlt_header | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | mobile_number | no_warning_signs | 111 | no_warning_signs:111; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | no_warning_signs->no_warning_signs:111 | NA |
| 0 | mobile_number | suspicious | 6 | no_warning_signs:0; suspicious:6; likely_scam:0; cant_judge:0; promotional:0 | suspicious->suspicious:6 | NA |
| 0 | mobile_number | likely_scam | 89 | no_warning_signs:0; suspicious:0; likely_scam:89; cant_judge:0; promotional:0 | likely_scam->likely_scam:89 | NA |
| 0 | mobile_number | cant_judge | 8 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:8; promotional:0 | cant_judge->cant_judge:8 | NA |
| 0 | mobile_number | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | n/a | no_warning_signs | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | n/a | suspicious | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | n/a | likely_scam | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | n/a | cant_judge | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | n/a | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | other | no_warning_signs | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | other | suspicious | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | other | likely_scam | 2 | no_warning_signs:0; suspicious:0; likely_scam:2; cant_judge:0; promotional:0 | likely_scam->likely_scam:2 | NA |
| 0 | other | cant_judge | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | other | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | short_code | no_warning_signs | 3 | no_warning_signs:3; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | no_warning_signs->no_warning_signs:3 | NA |
| 0 | short_code | suspicious | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | short_code | likely_scam | 3 | no_warning_signs:0; suspicious:0; likely_scam:3; cant_judge:0; promotional:0 | likely_scam->likely_scam:3 | NA |
| 0 | short_code | cant_judge | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | short_code | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | dlt_header | no_warning_signs | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | dlt_header | suspicious | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | dlt_header | likely_scam | 27 | no_warning_signs:0; suspicious:0; likely_scam:27; cant_judge:0; promotional:0 | likely_scam->suspicious:24; likely_scam->likely_scam:3 | NA |
| 1 | dlt_header | cant_judge | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | dlt_header | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | mobile_number | no_warning_signs | 2 | no_warning_signs:2; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | no_warning_signs->no_warning_signs:2 | NA |
| 1 | mobile_number | suspicious | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | mobile_number | likely_scam | 52 | no_warning_signs:0; suspicious:0; likely_scam:52; cant_judge:0; promotional:0 | likely_scam->likely_scam:52 | NA |
| 1 | mobile_number | cant_judge | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | mobile_number | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | n/a | no_warning_signs | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | n/a | suspicious | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | n/a | likely_scam | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | n/a | cant_judge | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | n/a | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | other | no_warning_signs | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | other | suspicious | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | other | likely_scam | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | other | cant_judge | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | other | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | short_code | no_warning_signs | 2 | no_warning_signs:2; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | no_warning_signs->no_warning_signs:2 | NA |
| 1 | short_code | suspicious | 4 | no_warning_signs:0; suspicious:4; likely_scam:0; cant_judge:0; promotional:0 | suspicious->suspicious:4 | NA |
| 1 | short_code | likely_scam | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | short_code | cant_judge | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | short_code | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |

### Eligibility and eligible unknown/pending links

| label | all label n | header n | header A Likely n | eligible n | unknown link n | pending link n | both n |
|---|---|---|---|---|---|---|---|
| 0 | 898 | 676 | 425 | 390 | 75 | 222 | 0 |
| 1 | 87 | 27 | 27 | 24 | 1 | 14 | 0 |

### Eligible counts with explicit denominators and Wilson 95% intervals

| label | denominator scope | eligible | denominator | rate | lo | hi |
|---|---|---|---|---|---|---|
| 0 | all label rows | 390 | 898 | 0.434298 | 0.402227 | 0.466930 |
| 0 | header label rows | 390 | 676 | 0.576923 | 0.539348 | 0.613629 |
| 0 | header A Likely label rows | 390 | 425 | 0.917647 | 0.887619 | 0.940192 |
| 1 | all label rows | 24 | 87 | 0.275862 | 0.192942 | 0.377740 |
| 1 | header label rows | 24 | 27 | 0.888889 | 0.719418 | 0.961480 |
| 1 | header A Likely label rows | 24 | 27 | 0.888889 | 0.719418 | 0.961480 |

### Exclusions: overlapping counts

| label | scope | blocker | rows | scope denominator |
|---|---|---|---|---|
| 0 | all | non_header | 222 | 898 |
| 0 | all | non_likely | 379 | 898 |
| 0 | all | missing_model | 9 | 898 |
| 0 | all | rule_hit | 3 | 898 |
| 0 | all | bad_link | 42 | 898 |
| 0 | all | unresolved | 0 | 898 |
| 0 | header_A_likely | non_header | 0 | 425 |
| 0 | header_A_likely | non_likely | 0 | 425 |
| 0 | header_A_likely | missing_model | 0 | 425 |
| 0 | header_A_likely | rule_hit | 0 | 425 |
| 0 | header_A_likely | bad_link | 35 | 425 |
| 0 | header_A_likely | unresolved | 0 | 425 |
| 1 | all | non_header | 60 | 87 |
| 1 | all | non_likely | 8 | 87 |
| 1 | all | missing_model | 0 | 87 |
| 1 | all | rule_hit | 0 | 87 |
| 1 | all | bad_link | 5 | 87 |
| 1 | all | unresolved | 0 | 87 |
| 1 | header_A_likely | non_header | 0 | 27 |
| 1 | header_A_likely | non_likely | 0 | 27 |
| 1 | header_A_likely | missing_model | 0 | 27 |
| 1 | header_A_likely | rule_hit | 0 | 27 |
| 1 | header_A_likely | bad_link | 3 | 27 |
| 1 | header_A_likely | unresolved | 0 | 27 |

### Exact blocker combinations (disjoint; exposes overlaps)

| label | scope | combination | rows |
|---|---|---|---|
| 0 | all | eligible | 390 |
| 0 | all | non_header | 92 |
| 0 | all | non_likely | 243 |
| 0 | all | non_header+non_likely | 119 |
| 0 | all | non_header+non_likely+missing_model | 9 |
| 0 | all | non_header+rule_hit | 1 |
| 0 | all | non_likely+rule_hit | 2 |
| 0 | all | bad_link | 35 |
| 0 | all | non_header+bad_link | 1 |
| 0 | all | non_likely+bad_link | 6 |
| 0 | header_A_likely | eligible | 390 |
| 0 | header_A_likely | bad_link | 35 |
| 1 | all | eligible | 24 |
| 1 | all | non_header | 50 |
| 1 | all | non_header+non_likely | 8 |
| 1 | all | bad_link | 3 |
| 1 | all | non_header+bad_link | 2 |
| 1 | header_A_likely | eligible | 24 |
| 1 | header_A_likely | bad_link | 3 |

### Sequential exclusions in listed blocker order (disjoint)

| label | first blocker or eligible | rows |
|---|---|---|
| 0 | non_header | 222 |
| 0 | non_likely | 251 |
| 0 | missing_model | 0 |
| 0 | rule_hit | 0 |
| 0 | bad_link | 35 |
| 0 | unresolved | 0 |
| 0 | eligible | 390 |
| 1 | non_header | 60 |
| 1 | non_likely | 0 |
| 1 | missing_model | 0 |
| 1 | rule_hit | 0 |
| 1 | bad_link | 3 |
| 1 | unresolved | 0 |
| 1 | eligible | 24 |

Missing model means an observed complete evidence list without model.text. Unresolved means required sender/evidence/link/level observations are missing or unknown; it can overlap known blockers. A valid cant_judge child is observed unknown, rather than missing child observations.

### Binary performance (flagged = Suspicious or Likely scam)

| metric | A | B | B-A |
|---|---|---|---|
| TP | 83 | 83 | +0.000000 |
| FP | 569 | 569 | +0.000000 |
| TN | 329 | 329 | +0.000000 |
| FN | 4 | 4 | +0.000000 |
| precision | 0.127301 | 0.127301 | +0.000000 |
| recall | 0.954023 | 0.954023 | +0.000000 |
| F1 | 0.224628 | 0.224628 | +0.000000 |
| false_alarm_rate | 0.633630 | 0.633630 | +0.000000 |

### Binary row proportions: Wilson 95% intervals (identical A/B)

| measure | numerator | denominator | rate | lo | hi |
|---|---|---|---|---|---|
| precision | 83 | 652 | 0.127301 | 0.103881 | 0.155087 |
| recall | 83 | 87 | 0.954023 | 0.887668 | 0.981978 |
| false_alarm_rate | 569 | 898 | 0.633630 | 0.601610 | 0.664512 |

### Likely-only severity measures (distinct from binary detection)

| measure | label denominator | A n | B n | A rate | B rate | B-A |
|---|---|---|---|---|---|---|
| genuine Likely-only rate | 898 | 519 | 129 | 0.577951 | 0.143653 | -0.434298 |
| scam Likely-only recall | 87 | 79 | 55 | 0.908046 | 0.632184 | -0.275862 |

### Row proportions with Wilson 95% intervals (template dependent)

| label | scenario | event | n | denominator | rate | lo | hi |
|---|---|---|---|---|---|---|---|
| 0 | A | flagged | 569 | 898 | 0.633630 | 0.601610 | 0.664512 |
| 0 | A | likely_scam | 519 | 898 | 0.577951 | 0.545383 | 0.609855 |
| 0 | A | eligible | 390 | 898 | 0.434298 | 0.402227 | 0.466930 |
| 0 | B | flagged | 569 | 898 | 0.633630 | 0.601610 | 0.664512 |
| 0 | B | likely_scam | 129 | 898 | 0.143653 | 0.122229 | 0.168112 |
| 0 | B | eligible | 390 | 898 | 0.434298 | 0.402227 | 0.466930 |
| 1 | A | flagged | 83 | 87 | 0.954023 | 0.887668 | 0.981978 |
| 1 | A | likely_scam | 79 | 87 | 0.908046 | 0.828913 | 0.952668 |
| 1 | A | eligible | 24 | 87 | 0.275862 | 0.192942 | 0.377740 |
| 1 | B | flagged | 83 | 87 | 0.954023 | 0.887668 | 0.981978 |
| 1 | B | likely_scam | 55 | 87 | 0.632184 | 0.527273 | 0.725915 |
| 1 | B | eligible | 24 | 87 | 0.275862 | 0.192942 | 0.377740 |

### kw_bucket label-specific eligibility

| category | genuine n | genuine eligible | genuine rate | genuine reliability | scam n | scam eligible | scam rate | scam reliability |
|---|---|---|---|---|---|---|---|---|
| delivery | 20 | 4 | 0.200000 | n>=10 | 0 | 0 | NA | unreliable (<10) |
| investment | 1 | 0 | 0.000000 | unreliable (<10) | 1 | 0 | 0.000000 | unreliable (<10) |
| kyc-bank | 220 | 64 | 0.290909 | n>=10 | 18 | 3 | 0.166667 | n>=10 |
| loan | 187 | 110 | 0.588235 | n>=10 | 30 | 9 | 0.300000 | n>=10 |
| other | 468 | 210 | 0.448718 | n>=10 | 36 | 10 | 0.277778 | n>=10 |
| task | 2 | 2 | 1.000000 | unreliable (<10) | 2 | 2 | 1.000000 | unreliable (<10) |

### label_priority label-specific eligibility

| category | genuine n | genuine eligible | genuine rate | genuine reliability | scam n | scam eligible | scam rate | scam reliability |
|---|---|---|---|---|---|---|---|---|
| 1 | 409 | 213 | 0.520782 | n>=10 | 26 | 17 | 0.653846 | n>=10 |
| 2 | 224 | 9 | 0.040179 | n>=10 | 57 | 3 | 0.052632 | n>=10 |
| 3 | 265 | 168 | 0.633962 | n>=10 | 4 | 4 | 1.000000 | unreliable (<10) |

### language label-specific eligibility

| category | genuine n | genuine eligible | genuine rate | genuine reliability | scam n | scam eligible | scam rate | scam reliability |
|---|---|---|---|---|---|---|---|---|
| en | 845 | 390 | 0.461538 | n>=10 | 81 | 24 | 0.296296 | n>=10 |
| hi | 2 | 0 | 0.000000 | unreliable (<10) | 0 | 0 | NA | unreliable (<10) |
| kn | 51 | 0 | 0.000000 | n>=10 | 6 | 0 | 0.000000 | unreliable (<10) |

### Observed group sizes

| observed rows/group | group count |
|---|---|
| 1 | 345 |
| 2 | 65 |
| 3 | 170 |

### Group-balanced binary performance

| metric | A | B | B-A |
|---|---|---|---|
| TP | 50.333333 | 50.333333 | +0.000000 |
| FP | 318.333333 | 318.333333 | +0.000000 |
| TN | 208.666667 | 208.666667 | +0.000000 |
| FN | 2.666667 | 2.666667 | +0.000000 |
| precision | 0.136528 | 0.136528 | +0.000000 |
| recall | 0.949686 | 0.949686 | +0.000000 |
| F1 | 0.238735 | 0.238735 | +0.000000 |
| false_alarm_rate | 0.604048 | 0.604048 | +0.000000 |

### Group-balanced five-level distributions

| label | sender_kind | level | weighted label denominator | A weight | B weight | A share | B share |
|---|---|---|---|---|---|---|---|
| 0 | all | no_warning_signs | 527.000000 | 201.666667 | 201.666667 | 0.382669 | 0.382669 |
| 0 | all | suspicious | 527.000000 | 24.333333 | 239.166667 | 0.046173 | 0.453827 |
| 0 | all | likely_scam | 527.000000 | 294.000000 | 79.166667 | 0.557875 | 0.150221 |
| 0 | all | cant_judge | 527.000000 | 7.000000 | 7.000000 | 0.013283 | 0.013283 |
| 0 | all | promotional | 527.000000 | 0 | 0 | 0.000000 | 0.000000 |
| 0 | dlt_header | no_warning_signs | 345.833333 | 90.666667 | 90.666667 | 0.262169 | 0.262169 |
| 0 | dlt_header | suspicious | 345.833333 | 19.000000 | 233.833333 | 0.054940 | 0.676145 |
| 0 | dlt_header | likely_scam | 345.833333 | 236.166667 | 21.333333 | 0.682892 | 0.061687 |
| 0 | dlt_header | cant_judge | 345.833333 | 0 | 0 | 0.000000 | 0.000000 |
| 0 | dlt_header | promotional | 345.833333 | 0 | 0 | 0.000000 | 0.000000 |
| 0 | mobile_number | no_warning_signs | 175.000000 | 108.000000 | 108.000000 | 0.617143 | 0.617143 |
| 0 | mobile_number | suspicious | 175.000000 | 5.333333 | 5.333333 | 0.030476 | 0.030476 |
| 0 | mobile_number | likely_scam | 175.000000 | 54.666667 | 54.666667 | 0.312381 | 0.312381 |
| 0 | mobile_number | cant_judge | 175.000000 | 7.000000 | 7.000000 | 0.040000 | 0.040000 |
| 0 | mobile_number | promotional | 175.000000 | 0 | 0 | 0.000000 | 0.000000 |
| 0 | n/a | no_warning_signs | 0 | 0 | 0 | NA | NA |
| 0 | n/a | suspicious | 0 | 0 | 0 | NA | NA |
| 0 | n/a | likely_scam | 0 | 0 | 0 | NA | NA |
| 0 | n/a | cant_judge | 0 | 0 | 0 | NA | NA |
| 0 | n/a | promotional | 0 | 0 | 0 | NA | NA |
| 0 | other | no_warning_signs | 0.666667 | 0 | 0 | 0.000000 | 0.000000 |
| 0 | other | suspicious | 0.666667 | 0 | 0 | 0.000000 | 0.000000 |
| 0 | other | likely_scam | 0.666667 | 0.666667 | 0.666667 | 1.000000 | 1.000000 |
| 0 | other | cant_judge | 0.666667 | 0 | 0 | 0.000000 | 0.000000 |
| 0 | other | promotional | 0.666667 | 0 | 0 | 0.000000 | 0.000000 |
| 0 | short_code | no_warning_signs | 5.500000 | 3.000000 | 3.000000 | 0.545455 | 0.545455 |
| 0 | short_code | suspicious | 5.500000 | 0 | 0 | 0.000000 | 0.000000 |
| 0 | short_code | likely_scam | 5.500000 | 2.500000 | 2.500000 | 0.454545 | 0.454545 |
| 0 | short_code | cant_judge | 5.500000 | 0 | 0 | 0.000000 | 0.000000 |
| 0 | short_code | promotional | 5.500000 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | all | no_warning_signs | 53.000000 | 2.666667 | 2.666667 | 0.050314 | 0.050314 |
| 1 | all | suspicious | 53.000000 | 1.333333 | 14.666667 | 0.025157 | 0.276730 |
| 1 | all | likely_scam | 53.000000 | 49.000000 | 35.666667 | 0.924528 | 0.672956 |
| 1 | all | cant_judge | 53.000000 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | all | promotional | 53.000000 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | dlt_header | no_warning_signs | 14.333333 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | dlt_header | suspicious | 14.333333 | 0 | 13.333333 | 0.000000 | 0.930233 |
| 1 | dlt_header | likely_scam | 14.333333 | 14.333333 | 1.000000 | 1.000000 | 0.069767 |
| 1 | dlt_header | cant_judge | 14.333333 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | dlt_header | promotional | 14.333333 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | mobile_number | no_warning_signs | 36.666667 | 2.000000 | 2.000000 | 0.054545 | 0.054545 |
| 1 | mobile_number | suspicious | 36.666667 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | mobile_number | likely_scam | 36.666667 | 34.666667 | 34.666667 | 0.945455 | 0.945455 |
| 1 | mobile_number | cant_judge | 36.666667 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | mobile_number | promotional | 36.666667 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | n/a | no_warning_signs | 0 | 0 | 0 | NA | NA |
| 1 | n/a | suspicious | 0 | 0 | 0 | NA | NA |
| 1 | n/a | likely_scam | 0 | 0 | 0 | NA | NA |
| 1 | n/a | cant_judge | 0 | 0 | 0 | NA | NA |
| 1 | n/a | promotional | 0 | 0 | 0 | NA | NA |
| 1 | other | no_warning_signs | 0 | 0 | 0 | NA | NA |
| 1 | other | suspicious | 0 | 0 | 0 | NA | NA |
| 1 | other | likely_scam | 0 | 0 | 0 | NA | NA |
| 1 | other | cant_judge | 0 | 0 | 0 | NA | NA |
| 1 | other | promotional | 0 | 0 | 0 | NA | NA |
| 1 | short_code | no_warning_signs | 2.000000 | 0.666667 | 0.666667 | 0.333333 | 0.333333 |
| 1 | short_code | suspicious | 2.000000 | 1.333333 | 1.333333 | 0.666667 | 0.666667 |
| 1 | short_code | likely_scam | 2.000000 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | short_code | cant_judge | 2.000000 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | short_code | promotional | 2.000000 | 0 | 0 | 0.000000 | 0.000000 |

### Group-balanced estimates and paired whole-group bootstrap 95% intervals

| measure | estimate | lo | hi | valid replicates |
|---|---|---|---|---|
| A_TP | 50.333333 | 37.666667 | 64.000000 | 2000 |
| A_FP | 318.333333 | 295.000000 | 343.333333 | 2000 |
| A_TN | 208.666667 | 185.333333 | 231.666667 | 2000 |
| A_FN | 2.666667 | 0.333333 | 5.666667 | 2000 |
| A_precision | 0.136528 | 0.102388 | 0.172420 | 2000 |
| A_recall | 0.949686 | 0.890900 | 0.994444 | 2000 |
| A_F1 | 0.238735 | 0.185141 | 0.292760 | 2000 |
| A_false_alarm_rate | 0.604048 | 0.561737 | 0.647804 | 2000 |
| B_TP | 50.333333 | 37.666667 | 64.000000 | 2000 |
| B_FP | 318.333333 | 295.000000 | 343.333333 | 2000 |
| B_TN | 208.666667 | 185.333333 | 231.666667 | 2000 |
| B_FN | 2.666667 | 0.333333 | 5.666667 | 2000 |
| B_precision | 0.136528 | 0.102388 | 0.172420 | 2000 |
| B_recall | 0.949686 | 0.890900 | 0.994444 | 2000 |
| B_F1 | 0.238735 | 0.185141 | 0.292760 | 2000 |
| B_false_alarm_rate | 0.604048 | 0.561737 | 0.647804 | 2000 |
| delta_TP | 0.000000 | 0.000000 | 0.000000 | 2000 |
| delta_FP | 0.000000 | 0.000000 | 0.000000 | 2000 |
| delta_TN | 0.000000 | 0.000000 | 0.000000 | 2000 |
| delta_FN | 0.000000 | 0.000000 | 0.000000 | 2000 |
| delta_precision | 0.000000 | 0.000000 | 0.000000 | 2000 |
| delta_recall | 0.000000 | 0.000000 | 0.000000 | 2000 |
| delta_F1 | 0.000000 | 0.000000 | 0.000000 | 2000 |
| delta_false_alarm_rate | 0.000000 | 0.000000 | 0.000000 | 2000 |
| A_likely_0 | 0.557875 | 0.516001 | 0.602013 | 2000 |
| B_likely_0 | 0.150221 | 0.120368 | 0.181415 | 2000 |
| delta_likely_0 | -0.407653 | -0.450925 | -0.366085 | 2000 |
| transition_share_0 | 0.407653 | 0.366085 | 0.450925 | 2000 |
| transition_mass_0 | 214.833333 | 192.829167 | 238.166667 | 2000 |
| A_likely_1 | 0.924528 | 0.850728 | 0.984127 | 2000 |
| B_likely_1 | 0.672956 | 0.552191 | 0.789116 | 2000 |
| delta_likely_1 | -0.251572 | -0.375000 | -0.145046 | 2000 |
| transition_share_1 | 0.251572 | 0.145046 | 0.375000 | 2000 |
| transition_mass_1 | 13.333333 | 6.995833 | 20.500000 | 2000 |
| transition_row_count_0 | 390.000000 | 344.000000 | 439.025000 | 2000 |
| transition_row_share_0 | 0.434298 | 0.388194 | 0.483297 | 2000 |
| transition_row_count_1 | 24.000000 | 12.000000 | 38.000000 | 2000 |
| transition_row_share_1 | 0.275862 | 0.153827 | 0.419753 | 2000 |

### Mean within-group label-specific rates

| label | event | groups containing label | mean rate |
|---|---|---|---|
| 0 | flagged | 527 | 0.604048 |
| 0 | likely_A | 527 | 0.557875 |
| 0 | likely_B | 527 | 0.150221 |
| 0 | eligible | 527 | 0.407653 |
| 1 | flagged | 53 | 0.949686 |
| 1 | likely_A | 53 | 0.924528 |
| 1 | likely_B | 53 | 0.672956 |
| 1 | eligible | 53 | 0.251572 |

### Changed-row group concentration

| label | changed rows | changed groups | top k | top-k changed rows | share |
|---|---|---|---|---|---|
| all | 414 | 233 | 5 | 15 | 0.036232 |
| all | 414 | 233 | 10 | 30 | 0.072464 |
| 0 | 390 | 218 | 5 | 15 | 0.038462 |
| 0 | 390 | 218 | 10 | 30 | 0.076923 |
| 1 | 24 | 15 | 5 | 14 | 0.583333 |
| 1 | 24 | 15 | 10 | 19 | 0.791667 |

### Top changed groups (safe local integer IDs only)

| label | rank | safe group ID | observed full group size | changed rows |
|---|---|---|---|---|
| all | 1 | 6 | 3 | 3 |
| all | 2 | 10 | 3 | 3 |
| all | 3 | 13 | 3 | 3 |
| all | 4 | 15 | 3 | 3 |
| all | 5 | 18 | 3 | 3 |
| all | 6 | 20 | 3 | 3 |
| all | 7 | 22 | 3 | 3 |
| all | 8 | 23 | 3 | 3 |
| all | 9 | 26 | 3 | 3 |
| all | 10 | 28 | 3 | 3 |
| 0 | 1 | 6 | 3 | 3 |
| 0 | 2 | 10 | 3 | 3 |
| 0 | 3 | 13 | 3 | 3 |
| 0 | 4 | 15 | 3 | 3 |
| 0 | 5 | 18 | 3 | 3 |
| 0 | 6 | 20 | 3 | 3 |
| 0 | 7 | 22 | 3 | 3 |
| 0 | 8 | 23 | 3 | 3 |
| 0 | 9 | 26 | 3 | 3 |
| 0 | 10 | 28 | 3 | 3 |
| 1 | 1 | 126 | 3 | 3 |
| 1 | 2 | 133 | 3 | 3 |
| 1 | 3 | 134 | 3 | 3 |
| 1 | 4 | 137 | 3 | 3 |
| 1 | 5 | 136 | 2 | 2 |
| 1 | 6 | 17 | 1 | 1 |
| 1 | 7 | 118 | 1 | 1 |
| 1 | 8 | 129 | 1 | 1 |
| 1 | 9 | 229 | 3 | 1 |
| 1 | 10 | 268 | 2 | 1 |

### Synthetic D22 audit (invented only; text head is a stub)

| case ID | stub status | no-sender A | claimed-sender result | relevant canonical IDs |
|---|---|---|---|---|
| S-LINK-WARM | high_text_stub | likely_scam | likely_scam | model.text |
| S-P-HIGH | high_text_stub | likely_scam | promotional | model.text, sender.registered |
| S-T-HIGH | high_text_stub | likely_scam | suspicious | model.text, sender.registered |
| S-P-CREDENTIAL | high_text_stub | likely_scam | likely_scam | model.text, rule.otp_request, sender.registered_misused, tactic.payment |
| S-P-PAYMENT | high_text_stub | likely_scam | likely_scam | model.text, sender.registered_misused, tactic.payment |
| S-P-SHORT | high_text_stub | cant_judge | promotional | sender.registered |

## baseline


### Rows, groups, labels and coverage

| rows | groups | genuine | scam | attempted | successful | failed |
|---|---|---|---|---|---|---|
| 985 | 580 | 898 | 87 | 985 | 985 | 0 |

### Scoring exceptions

| exception class | count |
|---|---|
| none | 0 |

### Denied audit events (all were blocked)

| phase | protected path | network/socket | persistent write | child process |
|---|---|---|---|---|
| startup | 0 | 1 | 1 | 0 |
| scoring | 0 | 0 | 0 | 0 |

### Loaded models and policy settings

| setting | value |
|---|---|
| text_sha256 | cf8bac33cc68c709d884aef59242dbd2c9460b9a1534c93774741ce2b96304ea |
| url_sha256 | a8f6d9ccf7db2a23cc4b89c66733351d0672c4d526ce59af039a5e4c4fd1ae76 |
| metadata_sha256 | NA |
| head | baseline |
| loaded_kind | tfidf-lr |
| device | cpu |
| mask_version | v2 |
| text_thresholds | 0.422626, 0.656107 |
| url_thresholds | 0.662000, 0.903000 |
| url_alone_max | 1 |
| lang_cap | True |
| safety_cap | False |
| fold | True |
| invest_rules | True |

### Five-level distributions by label and sender_kind

| label | sender_kind | level | A n | B n |
|---|---|---|---|---|
| 0 | all | no_warning_signs | 216 | 216 |
| 0 | all | suspicious | 184 | 558 |
| 0 | all | likely_scam | 490 | 116 |
| 0 | all | cant_judge | 8 | 8 |
| 0 | all | promotional | 0 | 0 |
| 0 | dlt_header | no_warning_signs | 109 | 109 |
| 0 | dlt_header | suspicious | 153 | 527 |
| 0 | dlt_header | likely_scam | 414 | 40 |
| 0 | dlt_header | cant_judge | 0 | 0 |
| 0 | dlt_header | promotional | 0 | 0 |
| 0 | mobile_number | no_warning_signs | 105 | 105 |
| 0 | mobile_number | suspicious | 29 | 29 |
| 0 | mobile_number | likely_scam | 72 | 72 |
| 0 | mobile_number | cant_judge | 8 | 8 |
| 0 | mobile_number | promotional | 0 | 0 |
| 0 | n/a | no_warning_signs | 0 | 0 |
| 0 | n/a | suspicious | 0 | 0 |
| 0 | n/a | likely_scam | 0 | 0 |
| 0 | n/a | cant_judge | 0 | 0 |
| 0 | n/a | promotional | 0 | 0 |
| 0 | other | no_warning_signs | 1 | 1 |
| 0 | other | suspicious | 1 | 1 |
| 0 | other | likely_scam | 0 | 0 |
| 0 | other | cant_judge | 0 | 0 |
| 0 | other | promotional | 0 | 0 |
| 0 | short_code | no_warning_signs | 1 | 1 |
| 0 | short_code | suspicious | 1 | 1 |
| 0 | short_code | likely_scam | 4 | 4 |
| 0 | short_code | cant_judge | 0 | 0 |
| 0 | short_code | promotional | 0 | 0 |
| 1 | all | no_warning_signs | 4 | 4 |
| 1 | all | suspicious | 10 | 32 |
| 1 | all | likely_scam | 73 | 51 |
| 1 | all | cant_judge | 0 | 0 |
| 1 | all | promotional | 0 | 0 |
| 1 | dlt_header | no_warning_signs | 0 | 0 |
| 1 | dlt_header | suspicious | 2 | 24 |
| 1 | dlt_header | likely_scam | 25 | 3 |
| 1 | dlt_header | cant_judge | 0 | 0 |
| 1 | dlt_header | promotional | 0 | 0 |
| 1 | mobile_number | no_warning_signs | 2 | 2 |
| 1 | mobile_number | suspicious | 4 | 4 |
| 1 | mobile_number | likely_scam | 48 | 48 |
| 1 | mobile_number | cant_judge | 0 | 0 |
| 1 | mobile_number | promotional | 0 | 0 |
| 1 | n/a | no_warning_signs | 0 | 0 |
| 1 | n/a | suspicious | 0 | 0 |
| 1 | n/a | likely_scam | 0 | 0 |
| 1 | n/a | cant_judge | 0 | 0 |
| 1 | n/a | promotional | 0 | 0 |
| 1 | other | no_warning_signs | 0 | 0 |
| 1 | other | suspicious | 0 | 0 |
| 1 | other | likely_scam | 0 | 0 |
| 1 | other | cant_judge | 0 | 0 |
| 1 | other | promotional | 0 | 0 |
| 1 | short_code | no_warning_signs | 2 | 2 |
| 1 | short_code | suspicious | 4 | 4 |
| 1 | short_code | likely_scam | 0 | 0 |
| 1 | short_code | cant_judge | 0 | 0 |
| 1 | short_code | promotional | 0 | 0 |

### Full A to B level transition matrix: label 0

| A / B | no_warning_signs | suspicious | likely_scam | cant_judge | promotional |
|---|---|---|---|---|---|
| no_warning_signs | 216 | 0 | 0 | 0 | 0 |
| suspicious | 0 | 184 | 0 | 0 | 0 |
| likely_scam | 0 | 374 | 116 | 0 | 0 |
| cant_judge | 0 | 0 | 0 | 8 | 0 |
| promotional | 0 | 0 | 0 | 0 | 0 |

### Full A to B level transition matrix: label 1

| A / B | no_warning_signs | suspicious | likely_scam | cant_judge | promotional |
|---|---|---|---|---|---|
| no_warning_signs | 4 | 0 | 0 | 0 | 0 |
| suspicious | 0 | 10 | 0 | 0 | 0 |
| likely_scam | 0 | 22 | 51 | 0 | 0 |
| cant_judge | 0 | 0 | 0 | 0 | 0 |
| promotional | 0 | 0 | 0 | 0 | 0 |

### Existing sender handling (starting level is no-sender router level)

| label | sender_kind | router start | rows | router -> Report A destinations (n) | A -> B transitions (n) | legacy raw-sender effect |
|---|---|---|---|---|---|---|
| 0 | dlt_header | no_warning_signs | 109 | no_warning_signs:109; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | no_warning_signs->no_warning_signs:109 | NA |
| 0 | dlt_header | suspicious | 153 | no_warning_signs:0; suspicious:153; likely_scam:0; cant_judge:0; promotional:0 | suspicious->suspicious:153 | NA |
| 0 | dlt_header | likely_scam | 414 | no_warning_signs:0; suspicious:0; likely_scam:414; cant_judge:0; promotional:0 | likely_scam->suspicious:374; likely_scam->likely_scam:40 | NA |
| 0 | dlt_header | cant_judge | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | dlt_header | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | mobile_number | no_warning_signs | 105 | no_warning_signs:105; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | no_warning_signs->no_warning_signs:105 | NA |
| 0 | mobile_number | suspicious | 29 | no_warning_signs:0; suspicious:29; likely_scam:0; cant_judge:0; promotional:0 | suspicious->suspicious:29 | NA |
| 0 | mobile_number | likely_scam | 72 | no_warning_signs:0; suspicious:0; likely_scam:72; cant_judge:0; promotional:0 | likely_scam->likely_scam:72 | NA |
| 0 | mobile_number | cant_judge | 8 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:8; promotional:0 | cant_judge->cant_judge:8 | NA |
| 0 | mobile_number | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | n/a | no_warning_signs | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | n/a | suspicious | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | n/a | likely_scam | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | n/a | cant_judge | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | n/a | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | other | no_warning_signs | 1 | no_warning_signs:1; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | no_warning_signs->no_warning_signs:1 | NA |
| 0 | other | suspicious | 1 | no_warning_signs:0; suspicious:1; likely_scam:0; cant_judge:0; promotional:0 | suspicious->suspicious:1 | NA |
| 0 | other | likely_scam | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | other | cant_judge | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | other | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | short_code | no_warning_signs | 1 | no_warning_signs:1; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | no_warning_signs->no_warning_signs:1 | NA |
| 0 | short_code | suspicious | 1 | no_warning_signs:0; suspicious:1; likely_scam:0; cant_judge:0; promotional:0 | suspicious->suspicious:1 | NA |
| 0 | short_code | likely_scam | 4 | no_warning_signs:0; suspicious:0; likely_scam:4; cant_judge:0; promotional:0 | likely_scam->likely_scam:4 | NA |
| 0 | short_code | cant_judge | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 0 | short_code | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | dlt_header | no_warning_signs | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | dlt_header | suspicious | 2 | no_warning_signs:0; suspicious:2; likely_scam:0; cant_judge:0; promotional:0 | suspicious->suspicious:2 | NA |
| 1 | dlt_header | likely_scam | 25 | no_warning_signs:0; suspicious:0; likely_scam:25; cant_judge:0; promotional:0 | likely_scam->suspicious:22; likely_scam->likely_scam:3 | NA |
| 1 | dlt_header | cant_judge | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | dlt_header | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | mobile_number | no_warning_signs | 2 | no_warning_signs:2; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | no_warning_signs->no_warning_signs:2 | NA |
| 1 | mobile_number | suspicious | 4 | no_warning_signs:0; suspicious:4; likely_scam:0; cant_judge:0; promotional:0 | suspicious->suspicious:4 | NA |
| 1 | mobile_number | likely_scam | 48 | no_warning_signs:0; suspicious:0; likely_scam:48; cant_judge:0; promotional:0 | likely_scam->likely_scam:48 | NA |
| 1 | mobile_number | cant_judge | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | mobile_number | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | n/a | no_warning_signs | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | n/a | suspicious | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | n/a | likely_scam | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | n/a | cant_judge | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | n/a | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | other | no_warning_signs | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | other | suspicious | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | other | likely_scam | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | other | cant_judge | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | other | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | short_code | no_warning_signs | 2 | no_warning_signs:2; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | no_warning_signs->no_warning_signs:2 | NA |
| 1 | short_code | suspicious | 4 | no_warning_signs:0; suspicious:4; likely_scam:0; cant_judge:0; promotional:0 | suspicious->suspicious:4 | NA |
| 1 | short_code | likely_scam | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | short_code | cant_judge | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |
| 1 | short_code | promotional | 0 | no_warning_signs:0; suspicious:0; likely_scam:0; cant_judge:0; promotional:0 | none | NA |

### Eligibility and eligible unknown/pending links

| label | all label n | header n | header A Likely n | eligible n | unknown link n | pending link n | both n |
|---|---|---|---|---|---|---|---|
| 0 | 898 | 676 | 414 | 374 | 72 | 222 | 0 |
| 1 | 87 | 27 | 25 | 22 | 1 | 13 | 0 |

### Eligible counts with explicit denominators and Wilson 95% intervals

| label | denominator scope | eligible | denominator | rate | lo | hi |
|---|---|---|---|---|---|---|
| 0 | all label rows | 374 | 898 | 0.416481 | 0.384660 | 0.449014 |
| 0 | header label rows | 374 | 676 | 0.553254 | 0.515580 | 0.590327 |
| 0 | header A Likely label rows | 374 | 414 | 0.903382 | 0.871103 | 0.928243 |
| 1 | all label rows | 22 | 87 | 0.252874 | 0.173331 | 0.353318 |
| 1 | header label rows | 22 | 27 | 0.814815 | 0.633009 | 0.918194 |
| 1 | header A Likely label rows | 22 | 25 | 0.880000 | 0.700438 | 0.958333 |

### Exclusions: overlapping counts

| label | scope | blocker | rows | scope denominator |
|---|---|---|---|---|
| 0 | all | non_header | 222 | 898 |
| 0 | all | non_likely | 408 | 898 |
| 0 | all | missing_model | 9 | 898 |
| 0 | all | rule_hit | 3 | 898 |
| 0 | all | bad_link | 42 | 898 |
| 0 | all | unresolved | 0 | 898 |
| 0 | header_A_likely | non_header | 0 | 414 |
| 0 | header_A_likely | non_likely | 0 | 414 |
| 0 | header_A_likely | missing_model | 0 | 414 |
| 0 | header_A_likely | rule_hit | 0 | 414 |
| 0 | header_A_likely | bad_link | 40 | 414 |
| 0 | header_A_likely | unresolved | 0 | 414 |
| 1 | all | non_header | 60 | 87 |
| 1 | all | non_likely | 14 | 87 |
| 1 | all | missing_model | 0 | 87 |
| 1 | all | rule_hit | 0 | 87 |
| 1 | all | bad_link | 5 | 87 |
| 1 | all | unresolved | 0 | 87 |
| 1 | header_A_likely | non_header | 0 | 25 |
| 1 | header_A_likely | non_likely | 0 | 25 |
| 1 | header_A_likely | missing_model | 0 | 25 |
| 1 | header_A_likely | rule_hit | 0 | 25 |
| 1 | header_A_likely | bad_link | 3 | 25 |
| 1 | header_A_likely | unresolved | 0 | 25 |

### Exact blocker combinations (disjoint; exposes overlaps)

| label | scope | combination | rows |
|---|---|---|---|
| 0 | all | eligible | 374 |
| 0 | all | non_header | 74 |
| 0 | all | non_likely | 259 |
| 0 | all | non_header+non_likely | 137 |
| 0 | all | non_header+non_likely+missing_model | 9 |
| 0 | all | non_header+rule_hit | 1 |
| 0 | all | non_likely+rule_hit | 2 |
| 0 | all | bad_link | 40 |
| 0 | all | non_header+bad_link | 1 |
| 0 | all | non_likely+bad_link | 1 |
| 0 | header_A_likely | eligible | 374 |
| 0 | header_A_likely | bad_link | 40 |
| 1 | all | eligible | 22 |
| 1 | all | non_header | 46 |
| 1 | all | non_likely | 2 |
| 1 | all | non_header+non_likely | 12 |
| 1 | all | bad_link | 3 |
| 1 | all | non_header+bad_link | 2 |
| 1 | header_A_likely | eligible | 22 |
| 1 | header_A_likely | bad_link | 3 |

### Sequential exclusions in listed blocker order (disjoint)

| label | first blocker or eligible | rows |
|---|---|---|
| 0 | non_header | 222 |
| 0 | non_likely | 262 |
| 0 | missing_model | 0 |
| 0 | rule_hit | 0 |
| 0 | bad_link | 40 |
| 0 | unresolved | 0 |
| 0 | eligible | 374 |
| 1 | non_header | 60 |
| 1 | non_likely | 2 |
| 1 | missing_model | 0 |
| 1 | rule_hit | 0 |
| 1 | bad_link | 3 |
| 1 | unresolved | 0 |
| 1 | eligible | 22 |

Missing model means an observed complete evidence list without model.text. Unresolved means required sender/evidence/link/level observations are missing or unknown; it can overlap known blockers. A valid cant_judge child is observed unknown, rather than missing child observations.

### Binary performance (flagged = Suspicious or Likely scam)

| metric | A | B | B-A |
|---|---|---|---|
| TP | 83 | 83 | +0.000000 |
| FP | 674 | 674 | +0.000000 |
| TN | 224 | 224 | +0.000000 |
| FN | 4 | 4 | +0.000000 |
| precision | 0.109643 | 0.109643 | +0.000000 |
| recall | 0.954023 | 0.954023 | +0.000000 |
| F1 | 0.196682 | 0.196682 | +0.000000 |
| false_alarm_rate | 0.750557 | 0.750557 | +0.000000 |

### Binary row proportions: Wilson 95% intervals (identical A/B)

| measure | numerator | denominator | rate | lo | hi |
|---|---|---|---|---|---|
| precision | 83 | 757 | 0.109643 | 0.089325 | 0.133903 |
| recall | 83 | 87 | 0.954023 | 0.887668 | 0.981978 |
| false_alarm_rate | 674 | 898 | 0.750557 | 0.721229 | 0.777750 |

### Likely-only severity measures (distinct from binary detection)

| measure | label denominator | A n | B n | A rate | B rate | B-A |
|---|---|---|---|---|---|---|
| genuine Likely-only rate | 898 | 490 | 116 | 0.545657 | 0.129176 | -0.416481 |
| scam Likely-only recall | 87 | 73 | 51 | 0.839080 | 0.586207 | -0.252874 |

### Row proportions with Wilson 95% intervals (template dependent)

| label | scenario | event | n | denominator | rate | lo | hi |
|---|---|---|---|---|---|---|---|
| 0 | A | flagged | 674 | 898 | 0.750557 | 0.721229 | 0.777750 |
| 0 | A | likely_scam | 490 | 898 | 0.545657 | 0.512965 | 0.577960 |
| 0 | A | eligible | 374 | 898 | 0.416481 | 0.384660 | 0.449014 |
| 0 | B | flagged | 674 | 898 | 0.750557 | 0.721229 | 0.777750 |
| 0 | B | likely_scam | 116 | 898 | 0.129176 | 0.108809 | 0.152703 |
| 0 | B | eligible | 374 | 898 | 0.416481 | 0.384660 | 0.449014 |
| 1 | A | flagged | 83 | 87 | 0.954023 | 0.887668 | 0.981978 |
| 1 | A | likely_scam | 73 | 87 | 0.839080 | 0.747828 | 0.901654 |
| 1 | A | eligible | 22 | 87 | 0.252874 | 0.173331 | 0.353318 |
| 1 | B | flagged | 83 | 87 | 0.954023 | 0.887668 | 0.981978 |
| 1 | B | likely_scam | 51 | 87 | 0.586207 | 0.481214 | 0.683909 |
| 1 | B | eligible | 22 | 87 | 0.252874 | 0.173331 | 0.353318 |

### kw_bucket label-specific eligibility

| category | genuine n | genuine eligible | genuine rate | genuine reliability | scam n | scam eligible | scam rate | scam reliability |
|---|---|---|---|---|---|---|---|---|
| delivery | 20 | 4 | 0.200000 | n>=10 | 0 | 0 | NA | unreliable (<10) |
| investment | 1 | 0 | 0.000000 | unreliable (<10) | 1 | 0 | 0.000000 | unreliable (<10) |
| kyc-bank | 220 | 84 | 0.381818 | n>=10 | 18 | 3 | 0.166667 | n>=10 |
| loan | 187 | 106 | 0.566845 | n>=10 | 30 | 9 | 0.300000 | n>=10 |
| other | 468 | 178 | 0.380342 | n>=10 | 36 | 8 | 0.222222 | n>=10 |
| task | 2 | 2 | 1.000000 | unreliable (<10) | 2 | 2 | 1.000000 | unreliable (<10) |

### label_priority label-specific eligibility

| category | genuine n | genuine eligible | genuine rate | genuine reliability | scam n | scam eligible | scam rate | scam reliability |
|---|---|---|---|---|---|---|---|---|
| 1 | 409 | 215 | 0.525672 | n>=10 | 26 | 16 | 0.615385 | n>=10 |
| 2 | 224 | 8 | 0.035714 | n>=10 | 57 | 3 | 0.052632 | n>=10 |
| 3 | 265 | 151 | 0.569811 | n>=10 | 4 | 3 | 0.750000 | unreliable (<10) |

### language label-specific eligibility

| category | genuine n | genuine eligible | genuine rate | genuine reliability | scam n | scam eligible | scam rate | scam reliability |
|---|---|---|---|---|---|---|---|---|
| en | 845 | 374 | 0.442604 | n>=10 | 81 | 22 | 0.271605 | n>=10 |
| hi | 2 | 0 | 0.000000 | unreliable (<10) | 0 | 0 | NA | unreliable (<10) |
| kn | 51 | 0 | 0.000000 | n>=10 | 6 | 0 | 0.000000 | unreliable (<10) |

### Observed group sizes

| observed rows/group | group count |
|---|---|
| 1 | 345 |
| 2 | 65 |
| 3 | 170 |

### Group-balanced binary performance

| metric | A | B | B-A |
|---|---|---|---|
| TP | 50.833333 | 50.833333 | +0.000000 |
| FP | 369.666667 | 369.666667 | +0.000000 |
| TN | 157.333333 | 157.333333 | +0.000000 |
| FN | 2.166667 | 2.166667 | +0.000000 |
| precision | 0.120888 | 0.120888 | +0.000000 |
| recall | 0.959119 | 0.959119 | +0.000000 |
| F1 | 0.214713 | 0.214713 | +0.000000 |
| false_alarm_rate | 0.701455 | 0.701455 | +0.000000 |

### Group-balanced five-level distributions

| label | sender_kind | level | weighted label denominator | A weight | B weight | A share | B share |
|---|---|---|---|---|---|---|---|
| 0 | all | no_warning_signs | 527.000000 | 150.333333 | 150.333333 | 0.285262 | 0.285262 |
| 0 | all | suspicious | 527.000000 | 98.833333 | 297.166667 | 0.187540 | 0.563884 |
| 0 | all | likely_scam | 527.000000 | 270.833333 | 72.500000 | 0.513915 | 0.137571 |
| 0 | all | cant_judge | 527.000000 | 7.000000 | 7.000000 | 0.013283 | 0.013283 |
| 0 | all | promotional | 527.000000 | 0 | 0 | 0.000000 | 0.000000 |
| 0 | dlt_header | no_warning_signs | 345.833333 | 49.333333 | 49.333333 | 0.142651 | 0.142651 |
| 0 | dlt_header | suspicious | 345.833333 | 75.166667 | 273.500000 | 0.217349 | 0.790843 |
| 0 | dlt_header | likely_scam | 345.833333 | 221.333333 | 23.000000 | 0.640000 | 0.066506 |
| 0 | dlt_header | cant_judge | 345.833333 | 0 | 0 | 0.000000 | 0.000000 |
| 0 | dlt_header | promotional | 345.833333 | 0 | 0 | 0.000000 | 0.000000 |
| 0 | mobile_number | no_warning_signs | 175.000000 | 99.666667 | 99.666667 | 0.569524 | 0.569524 |
| 0 | mobile_number | suspicious | 175.000000 | 22.333333 | 22.333333 | 0.127619 | 0.127619 |
| 0 | mobile_number | likely_scam | 175.000000 | 46.000000 | 46.000000 | 0.262857 | 0.262857 |
| 0 | mobile_number | cant_judge | 175.000000 | 7.000000 | 7.000000 | 0.040000 | 0.040000 |
| 0 | mobile_number | promotional | 175.000000 | 0 | 0 | 0.000000 | 0.000000 |
| 0 | n/a | no_warning_signs | 0 | 0 | 0 | NA | NA |
| 0 | n/a | suspicious | 0 | 0 | 0 | NA | NA |
| 0 | n/a | likely_scam | 0 | 0 | 0 | NA | NA |
| 0 | n/a | cant_judge | 0 | 0 | 0 | NA | NA |
| 0 | n/a | promotional | 0 | 0 | 0 | NA | NA |
| 0 | other | no_warning_signs | 0.666667 | 0.333333 | 0.333333 | 0.500000 | 0.500000 |
| 0 | other | suspicious | 0.666667 | 0.333333 | 0.333333 | 0.500000 | 0.500000 |
| 0 | other | likely_scam | 0.666667 | 0 | 0 | 0.000000 | 0.000000 |
| 0 | other | cant_judge | 0.666667 | 0 | 0 | 0.000000 | 0.000000 |
| 0 | other | promotional | 0.666667 | 0 | 0 | 0.000000 | 0.000000 |
| 0 | short_code | no_warning_signs | 5.500000 | 1.000000 | 1.000000 | 0.181818 | 0.181818 |
| 0 | short_code | suspicious | 5.500000 | 1.000000 | 1.000000 | 0.181818 | 0.181818 |
| 0 | short_code | likely_scam | 5.500000 | 3.500000 | 3.500000 | 0.636364 | 0.636364 |
| 0 | short_code | cant_judge | 5.500000 | 0 | 0 | 0.000000 | 0.000000 |
| 0 | short_code | promotional | 5.500000 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | all | no_warning_signs | 53.000000 | 2.166667 | 2.166667 | 0.040881 | 0.040881 |
| 1 | all | suspicious | 53.000000 | 5.000000 | 16.833333 | 0.094340 | 0.317610 |
| 1 | all | likely_scam | 53.000000 | 45.833333 | 34.000000 | 0.864780 | 0.641509 |
| 1 | all | cant_judge | 53.000000 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | all | promotional | 53.000000 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | dlt_header | no_warning_signs | 14.333333 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | dlt_header | suspicious | 14.333333 | 1.500000 | 13.333333 | 0.104651 | 0.930233 |
| 1 | dlt_header | likely_scam | 14.333333 | 12.833333 | 1.000000 | 0.895349 | 0.069767 |
| 1 | dlt_header | cant_judge | 14.333333 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | dlt_header | promotional | 14.333333 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | mobile_number | no_warning_signs | 36.666667 | 1.500000 | 1.500000 | 0.040909 | 0.040909 |
| 1 | mobile_number | suspicious | 36.666667 | 2.166667 | 2.166667 | 0.059091 | 0.059091 |
| 1 | mobile_number | likely_scam | 36.666667 | 33.000000 | 33.000000 | 0.900000 | 0.900000 |
| 1 | mobile_number | cant_judge | 36.666667 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | mobile_number | promotional | 36.666667 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | n/a | no_warning_signs | 0 | 0 | 0 | NA | NA |
| 1 | n/a | suspicious | 0 | 0 | 0 | NA | NA |
| 1 | n/a | likely_scam | 0 | 0 | 0 | NA | NA |
| 1 | n/a | cant_judge | 0 | 0 | 0 | NA | NA |
| 1 | n/a | promotional | 0 | 0 | 0 | NA | NA |
| 1 | other | no_warning_signs | 0 | 0 | 0 | NA | NA |
| 1 | other | suspicious | 0 | 0 | 0 | NA | NA |
| 1 | other | likely_scam | 0 | 0 | 0 | NA | NA |
| 1 | other | cant_judge | 0 | 0 | 0 | NA | NA |
| 1 | other | promotional | 0 | 0 | 0 | NA | NA |
| 1 | short_code | no_warning_signs | 2.000000 | 0.666667 | 0.666667 | 0.333333 | 0.333333 |
| 1 | short_code | suspicious | 2.000000 | 1.333333 | 1.333333 | 0.666667 | 0.666667 |
| 1 | short_code | likely_scam | 2.000000 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | short_code | cant_judge | 2.000000 | 0 | 0 | 0.000000 | 0.000000 |
| 1 | short_code | promotional | 2.000000 | 0 | 0 | 0.000000 | 0.000000 |

### Group-balanced estimates and paired whole-group bootstrap 95% intervals

| measure | estimate | lo | hi | valid replicates |
|---|---|---|---|---|
| A_TP | 50.833333 | 38.166667 | 64.333333 | 2000 |
| A_FP | 369.666667 | 347.333333 | 393.341667 | 2000 |
| A_TN | 157.333333 | 137.000000 | 178.333333 | 2000 |
| A_FN | 2.166667 | 0.333333 | 5.004167 | 2000 |
| A_precision | 0.120888 | 0.090979 | 0.152122 | 2000 |
| A_recall | 0.959119 | 0.908724 | 0.994152 | 2000 |
| A_F1 | 0.214713 | 0.166311 | 0.262867 | 2000 |
| A_false_alarm_rate | 0.701455 | 0.660940 | 0.740672 | 2000 |
| B_TP | 50.833333 | 38.166667 | 64.333333 | 2000 |
| B_FP | 369.666667 | 347.333333 | 393.341667 | 2000 |
| B_TN | 157.333333 | 137.000000 | 178.333333 | 2000 |
| B_FN | 2.166667 | 0.333333 | 5.004167 | 2000 |
| B_precision | 0.120888 | 0.090979 | 0.152122 | 2000 |
| B_recall | 0.959119 | 0.908724 | 0.994152 | 2000 |
| B_F1 | 0.214713 | 0.166311 | 0.262867 | 2000 |
| B_false_alarm_rate | 0.701455 | 0.660940 | 0.740672 | 2000 |
| delta_TP | 0.000000 | 0.000000 | 0.000000 | 2000 |
| delta_FP | 0.000000 | 0.000000 | 0.000000 | 2000 |
| delta_TN | 0.000000 | 0.000000 | 0.000000 | 2000 |
| delta_FN | 0.000000 | 0.000000 | 0.000000 | 2000 |
| delta_precision | 0.000000 | 0.000000 | 0.000000 | 2000 |
| delta_recall | 0.000000 | 0.000000 | 0.000000 | 2000 |
| delta_F1 | 0.000000 | 0.000000 | 0.000000 | 2000 |
| delta_false_alarm_rate | 0.000000 | 0.000000 | 0.000000 | 2000 |
| A_likely_0 | 0.513915 | 0.472794 | 0.557569 | 2000 |
| B_likely_0 | 0.137571 | 0.110156 | 0.166979 | 2000 |
| delta_likely_0 | -0.376344 | -0.418390 | -0.336755 | 2000 |
| transition_share_0 | 0.376344 | 0.336755 | 0.418390 | 2000 |
| transition_mass_0 | 198.333333 | 177.162500 | 221.004167 | 2000 |
| A_likely_1 | 0.864780 | 0.771232 | 0.948276 | 2000 |
| B_likely_1 | 0.641509 | 0.523799 | 0.764892 | 2000 |
| delta_likely_1 | -0.223270 | -0.339750 | -0.124241 | 2000 |
| transition_share_1 | 0.223270 | 0.124241 | 0.339750 | 2000 |
| transition_mass_1 | 11.833333 | 6.162500 | 18.500000 | 2000 |
| transition_row_count_0 | 374.000000 | 329.000000 | 423.000000 | 2000 |
| transition_row_share_0 | 0.416481 | 0.372139 | 0.463608 | 2000 |
| transition_row_count_1 | 22.000000 | 11.000000 | 36.000000 | 2000 |
| transition_row_share_1 | 0.252874 | 0.134819 | 0.391753 | 2000 |

### Mean within-group label-specific rates

| label | event | groups containing label | mean rate |
|---|---|---|---|
| 0 | flagged | 527 | 0.701455 |
| 0 | likely_A | 527 | 0.513915 |
| 0 | likely_B | 527 | 0.137571 |
| 0 | eligible | 527 | 0.376344 |
| 1 | flagged | 53 | 0.959119 |
| 1 | likely_A | 53 | 0.864780 |
| 1 | likely_B | 53 | 0.641509 |
| 1 | eligible | 53 | 0.223270 |

### Changed-row group concentration

| label | changed rows | changed groups | top k | top-k changed rows | share |
|---|---|---|---|---|---|
| all | 396 | 218 | 5 | 15 | 0.037879 |
| all | 396 | 218 | 10 | 30 | 0.075758 |
| 0 | 374 | 204 | 5 | 15 | 0.040107 |
| 0 | 374 | 204 | 10 | 30 | 0.080214 |
| 1 | 22 | 14 | 5 | 13 | 0.590909 |
| 1 | 22 | 14 | 10 | 18 | 0.818182 |

### Top changed groups (safe local integer IDs only)

| label | rank | safe group ID | observed full group size | changed rows |
|---|---|---|---|---|
| all | 1 | 6 | 3 | 3 |
| all | 2 | 10 | 3 | 3 |
| all | 3 | 13 | 3 | 3 |
| all | 4 | 15 | 3 | 3 |
| all | 5 | 18 | 3 | 3 |
| all | 6 | 20 | 3 | 3 |
| all | 7 | 22 | 3 | 3 |
| all | 8 | 23 | 3 | 3 |
| all | 9 | 26 | 3 | 3 |
| all | 10 | 28 | 3 | 3 |
| 0 | 1 | 6 | 3 | 3 |
| 0 | 2 | 10 | 3 | 3 |
| 0 | 3 | 13 | 3 | 3 |
| 0 | 4 | 15 | 3 | 3 |
| 0 | 5 | 18 | 3 | 3 |
| 0 | 6 | 20 | 3 | 3 |
| 0 | 7 | 22 | 3 | 3 |
| 0 | 8 | 23 | 3 | 3 |
| 0 | 9 | 26 | 3 | 3 |
| 0 | 10 | 28 | 3 | 3 |
| 1 | 1 | 126 | 3 | 3 |
| 1 | 2 | 133 | 3 | 3 |
| 1 | 3 | 134 | 3 | 3 |
| 1 | 4 | 137 | 3 | 3 |
| 1 | 5 | 17 | 1 | 1 |
| 1 | 6 | 118 | 1 | 1 |
| 1 | 7 | 129 | 1 | 1 |
| 1 | 8 | 136 | 2 | 1 |
| 1 | 9 | 229 | 3 | 1 |
| 1 | 10 | 268 | 2 | 1 |

### Synthetic D22 audit (invented only; text head is a stub)

| case ID | stub status | no-sender A | claimed-sender result | relevant canonical IDs |
|---|---|---|---|---|
| S-LINK-WARM | high_text_stub | likely_scam | likely_scam | model.text |
| S-P-HIGH | high_text_stub | likely_scam | promotional | model.text, sender.registered |
| S-T-HIGH | high_text_stub | likely_scam | suspicious | model.text, sender.registered |
| S-P-CREDENTIAL | high_text_stub | likely_scam | likely_scam | model.text, rule.otp_request, sender.registered_misused, tactic.payment |
| S-P-PAYMENT | high_text_stub | likely_scam | likely_scam | model.text, sender.registered_misused, tactic.payment |
| S-P-SHORT | high_text_stub | cant_judge | promotional | sender.registered |

## Promotional risk audit

Reproduced: S-P-HIGH uses a controlled high text-score stub with no D22 hard-risk blocker. A claimed suffix-P header changes Likely scam to Promotional and neutralizes model.text evidence. If such a message were a scam missed by the hard-risk patterns, this would hide its warning and change binary flagged status. This establishes a possible suppression path, not the frequency of real scams. S-T-HIGH instead retains flagged status at Suspicious. S-P-CREDENTIAL and S-P-PAYMENT reproduce blockers. S-P-SHORT reproduces cant_judge to Promotional. All fixtures are invented; none is a confirmed real scam or a pool reconstruction.

Static potential bypasses, not separately reproduced: the parser trusts a claimed syntactic header/suffix without authentication; a high model.text score is not itself a hard-risk blocker; hard-risk patterns are finite and do not prove a message safe; unknown/shortened/unscored links without any listed hard risk do not themselves block Promotional. The Promotional adapter neutralizes text/tactic warnings and supplies marketing advice. A scam outside those blockers could therefore lose its warning. This audit measures no real-world bypass prevalence. D22, advice and all app code remain unchanged.

## Source identifiers


### SHA-256 of implementation sources at measurement

| source | sha256 |
|---|---|
| src/pool_counterfactual.py | ffc6cbe22ed896e2fdbc406ed983c538673ddfa526f84474def629f295632790 |
| src/shield/core/sender_rule.py | 7962d185407a96579a2ce1a9cdc786c88ab930cd7f50edef326b9ade03ddd53d |
| src/shield/messages/sender.py | 6f6d1f21435f05cfb0b291e9dac21a6c2e09a0192bc1f30188a0f11f10af22f2 |
| src/shield/core/router.py | c49a6c9beac4535355bd5f72327a0becb67f930103f7a2bd801d90632862c159 |
| src/shield/core/report.py | af41da487dcdd62d216ed04de224c7bc3cb425328e1ac9e4e8fece9af286988a |
| src/shield/core/advice.py | 62ece4f30c25d33cc9acc2164a863c0e603b3005ef793a158d1351fa48aa2c40 |
| src/shield/contracts.py | bd3a8273489aac7a4cc1404d1c097665e15529803a71018b5f3eec92461d0294 |
| src/shield/config.py | c5d77fbfa7091bd7e9cb3b1b81cd8fef5367087040bbfd180f9cc09a0148cf20 |
| src/shield/messages/text_head.py | 8d2f793c9e5b9c8393398ce2623dfdb0fcfb81cfc39d67c0ebb545136a523492 |
| src/shield/links/lexical.py | b2657ffdab314cd2e933b937ebc17087ec9cf2ff6704aee703ea7d466ef1da7b |
| src/textprep.py | 5a487418178faef89a02e2d84fbeeab23a40027e0e40fc0cad5700584ce76e9d |
| src/pii.py | e5898bdada2fef88bea78ad1db83012a03fb78dacecee36566e87455cf6aff57 |
| src/shield/core/fold.py | caf646074933ceeedce39adb9b499911d315886b6d41a31679751a4c7af3f49f |
| src/shield/core/lang.py | e4632d2c5a8ab096c7d42196a5aaedcaaf6e6407d3a7dfa362649aace905d5a8 |
| src/shield/messages/rules.py | 5059ca906a461a0cc55cfa63a7d1870afe08b1ef505da2fb5ee3721e3101e78d |
| src/shield/messages/invest_rules.py | 8908545aaf8de1798006b55cce342bd6ad6e26708bbd91e4b2c4a277d49def80 |
| src/shield/links/reputation.py | 2206284596f613d5fb3fa9ea6cdbc93e622aa53336a5f0c3572610c744f1b7cd |

## Privacy, verification and scope

Only the two authorized files are added. The initial tracked tree was clean; the unrelated untracked codex skill.md was preserved. Each worker suppresses Python/native stdout/stderr, warnings and tracebacks before app imports and before pool input. Offline environment settings disable downloads, telemetry and bytecode. A local Python audit hook refuses protected-path opens/enumeration, network audit events, subprocesses and persistent writes. Denied import-time socket/tempfile probes occur before private input and are counted separately; any new denied attempt during pool processing invalidates completion. The guard never permits those probes to perform network access or write a file. Existing-directory mkdir probes receive FileExistsError; tempfile discovery and compiler cache paths point at an existing directory under the write guard. os.write is limited to discarded stdout/stderr and the inherited in-memory pipe. This is a trusted-library audit boundary, not a kernel-level network/filesystem sandbox. No pool text, URL, name, phone, UPI ID, raw group ID or sample is printed or persisted. Only validated numeric/categorical records cross the local pipe; only aggregate tables reach this file. Full router/Report objects remain in worker memory. No scored CSV was read. No private temporary file, cache, log or per-row output is created.

Protected data and the real evaluator are not opened, listed, imported or run. intake_real.py was inspected as source only, never imported or run. No link was requested, no credits were spent, and no installation, training, tuning, threshold recommendation or app change occurred. No broad pytest suite, existing sender/contract/API tests, golden corpus, intake or training workflow was run. These are disclosed coverage restrictions, not passing-test claims. Unavailable: actual legacy raw-sender effects and the incremental effect after D22. The report is published exclusively only after full coverage and aggregate reconciliation. --verify validates the embedded payload and exact rendered tables without reopening the pool or importing models. It cannot independently reproduce inference or bootstrap draws from an aggregate-only report. During development, the first --self-test exited 1 with a SyntaxError before any pool access; the interpreter printed a source line as well as the exception class, a deviation from class-only failure output. The syntax was corrected before inference. One initial measurement command then exited 1 with AssertionError because it rejected blocked startup probes; no report was published and its attempted-row count was not retained. Two startup-only probes exited 1 at that same strict assertion, with zero pool attempts; their fixed categories identified urllib3 capability checking and an import-time tempfile write probe. A second measurement attempt returned successful results on all 985 MuRIL rows, then exited 1 because a lazily initialized joblib CPU-count probe attempted a blocked sysctl subprocess during scoring. No report was published. The final implementation sets LOKY_MAX_CPU_COUNT=1 to avoid that external probe, initializes the URL path using invented input before pool access, retains all access blocks, and passed a final startup-only check (exit 0, zero pool attempts). It counts denied startup probes, and requires zero new denied events during pool processing. The successful measurement below scores each pool row once per head in its own run; the first failed MuRIL run may have made additional attempts, whose coverage is unavailable, and the second failed run made 985 additional successful attempts. This repeat-attempt uncertainty is a disclosed deviation from a single-attempt execution. The final self-test exited 0. Exact external command exit statuses and the final scope comparison are reported in the session response.

## What the numbers say

muril: the recorded dlt_header bucket has 676 genuine and 27 scam rows. Of its 425 genuine and 27 scam Likely-scam results under A, 390 genuine and 24 scam results meet every ceiling condition and become Suspicious under B. The other 35 genuine and 3 scam header Likely-scam results remain at that level. These are severity reductions for both labels; the scam transitions still carry a warning.

muril: binary false-alarm rate stays 0.633630, scam recall stays 0.954023, and F1 stays 0.224628. TP/FP/TN/FN and precision are identical. Suspicious and Likely scam both count as flagged, so fewer genuine Likely-scam verdicts do not mean fewer binary false alarms. Likely-only genuine rate and scam recall fall by the separately reported amounts.

baseline: the recorded dlt_header bucket has 676 genuine and 27 scam rows. Of its 414 genuine and 25 scam Likely-scam results under A, 374 genuine and 22 scam results meet every ceiling condition and become Suspicious under B. The other 40 genuine and 3 scam header Likely-scam results remain at that level. These are severity reductions for both labels; the scam transitions still carry a warning.

baseline: binary false-alarm rate stays 0.750557, scam recall stays 0.954023, and F1 stays 0.196682. TP/FP/TN/FN and precision are identical. Suspicious and Likely scam both count as flagged, so fewer genuine Likely-scam verdicts do not mean fewer binary false alarms. Likely-only genuine rate and scam recall fall by the separately reported amounts.

The pool has no raw sender strings. sender_rule.py cannot be evaluated with the original senders on this pool. sender_kind does not recover the legacy parser result or promotional suffix. B is a conditional projection of the current no-sender result, not a replay of the sender API and not an estimate of the incremental effect after legacy D22. With original senders, some rows might already become Suspicious or Promotional; their identities and frequency are unknown.

sender_kind is format classification, not registration verification. Its intake definition differs from the legacy parser; a claimed header or suffix is not proof of an authenticated sender.

Labels come from one annotator. Selective label-priority sampling, repeated templates and recorded-group dependence limit generalization. Wilson row intervals ignore that dependence; the whole-group bootstrap only addresses the recorded groups. Label-specific cells below 10 are unreliable, and the development pool does not estimate population prevalence or the frequency of Promotional bypasses. No threshold or policy fix is recommended.

P1 complete; P2 was not run.

Nothing committed, nothing pushed.

Completion marker: P1_COUNTERFACTUAL_COMPLETE_V1

<!-- POOL_COUNTERFACTUAL_AGGREGATES_V1_BEGIN -->
```json
{"completion":"P1_COUNTERFACTUAL_COMPLETE_V1","heads":[{"binary_intervals":[["precision",83,652,0.1273006134969325,0.10388083063730205,0.15508657856638372],["recall",83,87,0.9540229885057471,0.8876680217351718,0.9819776031767629],["false_alarm_rate",569,898,0.6336302895322939,0.6016096721672123,0.6645124495002733]],"blocker_signatures":[[0,"dlt_header","likely_scam",0,390],[0,"dlt_header","likely_scam",16,35],[0,"dlt_header","no_warning_signs",2,207],[0,"dlt_header","suspicious",2,36],[0,"dlt_header","suspicious",10,2],[0,"dlt_header","suspicious",18,6],[0,"mobile_number","cant_judge",7,8],[0,"mobile_number","likely_scam",1,87],[0,"mobile_number","likely_scam",9,1],[0,"mobile_number","likely_scam",17,1],[0,"mobile_number","no_warning_signs",3,110],[0,"mobile_number","no_warning_signs",7,1],[0,"mobile_number","suspicious",3,6],[0,"other","likely_scam",1,2],[0,"short_code","likely_scam",1,3],[0,"short_code","no_warning_signs",3,3],[1,"dlt_header","likely_scam",0,24],[1,"dlt_header","likely_scam",16,3],[1,"mobile_number","likely_scam",1,50],[1,"mobile_number","likely_scam",17,2],[1,"mobile_number","no_warning_signs",3,2],[1,"short_code","no_warning_signs",3,2],[1,"short_code","suspicious",3,4]],"coverage":[985,985,0],"eligibility":[[0,898,676,425,390,75,222,0],[1,87,27,27,24,1,14,0]],"exceptions":{},"groups":{"concentration":[["all",414,233,5,15,0.036231884057971016],["all",414,233,10,30,0.07246376811594203],[0,390,218,5,15,0.038461538461538464],[0,390,218,10,30,0.07692307692307693],[1,24,15,5,14,0.5833333333333334],[1,24,15,10,19,0.7916666666666666]],"estimates":{"A_F1":0.2387351778656126,"A_FN":2.6666666666666714,"A_FP":318.33333333333337,"A_TN":208.66666666666663,"A_TP":50.33333333333333,"A_false_alarm_rate":0.6040480708412398,"A_likely_0":0.5578747628083491,"A_likely_1":0.9245283018867925,"A_precision":0.1365280289330922,"A_recall":0.9496855345911949,"B_F1":0.2387351778656126,"B_FN":2.6666666666666714,"B_FP":318.33333333333337,"B_TN":208.66666666666663,"B_TP":50.33333333333333,"B_false_alarm_rate":0.6040480708412398,"B_likely_0":0.1502213788741303,"B_likely_1":0.6729559748427674,"B_precision":0.1365280289330922,"B_recall":0.9496855345911949,"delta_F1":0.0,"delta_FN":0.0,"delta_FP":0.0,"delta_TN":0.0,"delta_TP":0.0,"delta_false_alarm_rate":0.0,"delta_likely_0":-0.4076533839342188,"delta_likely_1":-0.25157232704402505,"delta_precision":0.0,"delta_recall":0.0,"transition_mass_0":214.83333333333337,"transition_mass_1":13.333333333333334,"transition_row_count_0":390.0,"transition_row_count_1":24.0,"transition_row_share_0":0.43429844097995546,"transition_row_share_1":0.27586206896551724,"transition_share_0":0.4076533839342189,"transition_share_1":0.25157232704402516},"groups":580,"intervals":{"A_F1":[0.18514145093678283,0.29276013472053664,2000],"A_FN":[0.3333333333333286,5.666666666666671,2000],"A_FP":[295.0,343.3333333333333,2000],"A_TN":[185.33333333333337,231.66666666666663,2000],"A_TP":[37.666666666666664,64.0,2000],"A_false_alarm_rate":[0.5617367620597806,0.6478040223411246,2000],"A_likely_0":[0.5160007293469623,0.6020128471545771,2000],"A_likely_1":[0.8507276119402986,0.9841269841269841,2000],"A_precision":[0.10238822834743039,0.17241964614201138,2000],"A_recall":[0.8909000452284034,0.9944444444444444,2000],"B_F1":[0.18514145093678283,0.29276013472053664,2000],"B_FN":[0.3333333333333286,5.666666666666671,2000],"B_FP":[295.0,343.3333333333333,2000],"B_TN":[185.33333333333337,231.66666666666663,2000],"B_TP":[37.666666666666664,64.0,2000],"B_false_alarm_rate":[0.5617367620597806,0.6478040223411246,2000],"B_likely_0":[0.1203677398989899,0.1814153944020356,2000],"B_likely_1":[0.5521906974561157,0.7891156462585035,2000],"B_precision":[0.10238822834743039,0.17241964614201138,2000],"B_recall":[0.8909000452284034,0.9944444444444444,2000],"delta_F1":[0.0,0.0,2000],"delta_FN":[0.0,0.0,2000],"delta_FP":[0.0,0.0,2000],"delta_TN":[0.0,0.0,2000],"delta_TP":[0.0,0.0,2000],"delta_false_alarm_rate":[0.0,0.0,2000],"delta_likely_0":[-0.4509254949419723,-0.366084632667136,2000],"delta_likely_1":[-0.375,-0.1450462962962963,2000],"delta_precision":[0.0,0.0,2000],"delta_recall":[0.0,0.0,2000],"transition_mass_0":[192.82916666666668,238.16666666666669,2000],"transition_mass_1":[6.995833333333334,20.5,2000],"transition_row_count_0":[344.0,439.02499999999986,2000],"transition_row_count_1":[12.0,38.0,2000],"transition_row_share_0":[0.3881942992412928,0.48329669328564134,2000],"transition_row_share_1":[0.1538265306122449,0.41975308641975306,2000],"transition_share_0":[0.3660846326671359,0.45092549494197226,2000],"transition_share_1":[0.1450462962962963,0.375,2000]},"metrics_A":{"F1":0.23873517786561277,"FN":2.6666666666666665,"FP":318.33333333333314,"TN":208.66666666666674,"TP":50.33333333333334,"false_alarm_rate":0.6040480708412395,"precision":0.1365280289330923,"recall":0.949685534591195},"metrics_B":{"F1":0.23873517786561277,"FN":2.6666666666666665,"FP":318.33333333333314,"TN":208.66666666666674,"TP":50.33333333333334,"false_alarm_rate":0.6040480708412395,"precision":0.1365280289330923,"recall":0.949685534591195},"observed_size_distribution":[[1,345],[2,65],[3,170]],"top":[["all",1,6,3,3],["all",2,10,3,3],["all",3,13,3,3],["all",4,15,3,3],["all",5,18,3,3],["all",6,20,3,3],["all",7,22,3,3],["all",8,23,3,3],["all",9,26,3,3],["all",10,28,3,3],[0,1,6,3,3],[0,2,10,3,3],[0,3,13,3,3],[0,4,15,3,3],[0,5,18,3,3],[0,6,20,3,3],[0,7,22,3,3],[0,8,23,3,3],[0,9,26,3,3],[0,10,28,3,3],[1,1,126,3,3],[1,2,133,3,3],[1,3,134,3,3],[1,4,137,3,3],[1,5,136,2,2],[1,6,17,1,1],[1,7,118,1,1],[1,8,129,1,1],[1,9,229,3,1],[1,10,268,2,1]],"weighted_labels":[527.0,53.0],"weighted_strata":[[0,"dlt_header","likely_scam","likely_scam","likely_scam",21.333333333333332],[0,"dlt_header","likely_scam","likely_scam","suspicious",214.83333333333314],[0,"dlt_header","no_warning_signs","no_warning_signs","no_warning_signs",90.6666666666668],[0,"dlt_header","suspicious","suspicious","suspicious",19.000000000000004],[0,"mobile_number","cant_judge","cant_judge","cant_judge",7.0],[0,"mobile_number","likely_scam","likely_scam","likely_scam",54.666666666666664],[0,"mobile_number","no_warning_signs","no_warning_signs","no_warning_signs",108.0],[0,"mobile_number","suspicious","suspicious","suspicious",5.333333333333333],[0,"other","likely_scam","likely_scam","likely_scam",0.6666666666666666],[0,"short_code","likely_scam","likely_scam","likely_scam",2.5],[0,"short_code","no_warning_signs","no_warning_signs","no_warning_signs",3.0],[1,"dlt_header","likely_scam","likely_scam","likely_scam",1.0],[1,"dlt_header","likely_scam","likely_scam","suspicious",13.33333333333333],[1,"mobile_number","likely_scam","likely_scam","likely_scam",34.666666666666664],[1,"mobile_number","no_warning_signs","no_warning_signs","no_warning_signs",2.0],[1,"short_code","no_warning_signs","no_warning_signs","no_warning_signs",0.6666666666666666],[1,"short_code","suspicious","suspicious","suspicious",1.3333333333333333]],"within":[[0,"flagged",527,0.6040480708412397],[0,"likely_A",527,0.5578747628083491],[0,"likely_B",527,0.15022137887413028],[0,"eligible",527,0.4076533839342188],[1,"flagged",53,0.9496855345911949],[1,"likely_A",53,0.9245283018867925],[1,"likely_B",53,0.6729559748427673],[1,"eligible",53,0.25157232704402516]]},"guard":{"scoring":{"network":0,"process":0,"protected":0,"write":0},"startup":{"network":1,"process":0,"protected":0,"write":1}},"head":"muril","metadata":{"kw_bucket":[["delivery",0,false,16],["delivery",0,true,4],["investment",0,false,1],["investment",1,false,1],["kyc-bank",0,false,156],["kyc-bank",0,true,64],["kyc-bank",1,false,15],["kyc-bank",1,true,3],["loan",0,false,77],["loan",0,true,110],["loan",1,false,21],["loan",1,true,9],["other",0,false,258],["other",0,true,210],["other",1,false,26],["other",1,true,10],["task",0,true,2],["task",1,true,2]],"label_priority":[["1",0,false,196],["1",0,true,213],["1",1,false,9],["1",1,true,17],["2",0,false,215],["2",0,true,9],["2",1,false,54],["2",1,true,3],["3",0,false,97],["3",0,true,168],["3",1,true,4]],"language":[["en",0,false,455],["en",0,true,390],["en",1,false,57],["en",1,true,24],["hi",0,false,2],["kn",0,false,51],["kn",1,false,6]]},"metrics_A":{"F1":0.22462787550744248,"FN":4,"FP":569,"TN":329,"TP":83,"false_alarm_rate":0.6336302895322939,"precision":0.1273006134969325,"recall":0.9540229885057471},"metrics_B":{"F1":0.22462787550744248,"FN":4,"FP":569,"TN":329,"TP":83,"false_alarm_rate":0.6336302895322939,"precision":0.1273006134969325,"recall":0.9540229885057471},"models":{"device":"cpu","fold":true,"head":"muril","invest_rules":true,"lang_cap":true,"loaded_kind":"muril","mask_version":"v2","metadata_sha256":"b3fc51aeabda9d76c03894d4c866a2215b503de0c97e1073a1b3e4c15d02586a","safety_cap":false,"text_sha256":"fc3bdaf17cbb11483daa33745d1a01b766aed1c7a5ddc3f81b54f321201c8cf9","text_thresholds":[0.1031542739774774,0.43649304384109705],"url_alone_max":1,"url_sha256":"a8f6d9ccf7db2a23cc4b89c66733351d0672c4d526ce59af039a5e4c4fd1ae76","url_thresholds":[0.662,0.903]},"proportions":[[0,"A","flagged",569,898,0.6336302895322939,0.6016096721672123,0.6645124495002733],[0,"A","likely_scam",519,898,0.5779510022271714,0.545382968458996,0.6098549358470372],[0,"A","eligible",390,898,0.43429844097995546,0.4022267676694512,0.4669298558440349],[0,"B","flagged",569,898,0.6336302895322939,0.6016096721672123,0.6645124495002733],[0,"B","likely_scam",129,898,0.14365256124721604,0.12222881738745578,0.1681121914992489],[0,"B","eligible",390,898,0.43429844097995546,0.4022267676694512,0.4669298558440349],[1,"A","flagged",83,87,0.9540229885057471,0.8876680217351718,0.9819776031767629],[1,"A","likely_scam",79,87,0.9080459770114943,0.8289125711515433,0.952667674022474],[1,"A","eligible",24,87,0.27586206896551724,0.19294158124476965,0.37773969253288286],[1,"B","flagged",83,87,0.9540229885057471,0.8876680217351718,0.9819776031767629],[1,"B","likely_scam",55,87,0.632183908045977,0.5272733007011118,0.7259146660454009],[1,"B","eligible",24,87,0.27586206896551724,0.19294158124476965,0.37773969253288286]],"schema":{"columns":["id","text","label","language","category","overlap","source_row_hash","source","source_type","sender_kind","group_id","group_size","label_priority","kw_bucket","provenance","is_synthetic"],"groups":580,"labels":[898,87],"missing":{"kw_bucket":0,"label_priority":0,"language":0,"sender_kind":0},"missing_group_rows":0,"optional_absent":[],"optional_present":["group_id","kw_bucket","label_priority","language"],"rows":985,"unknown":{"kw_bucket":0,"label":0,"label_priority":0,"language":0,"sender_kind":0}},"strata":[[0,"dlt_header","likely_scam","likely_scam","likely_scam",35],[0,"dlt_header","likely_scam","likely_scam","suspicious",390],[0,"dlt_header","no_warning_signs","no_warning_signs","no_warning_signs",207],[0,"dlt_header","suspicious","suspicious","suspicious",44],[0,"mobile_number","cant_judge","cant_judge","cant_judge",8],[0,"mobile_number","likely_scam","likely_scam","likely_scam",89],[0,"mobile_number","no_warning_signs","no_warning_signs","no_warning_signs",111],[0,"mobile_number","suspicious","suspicious","suspicious",6],[0,"other","likely_scam","likely_scam","likely_scam",2],[0,"short_code","likely_scam","likely_scam","likely_scam",3],[0,"short_code","no_warning_signs","no_warning_signs","no_warning_signs",3],[1,"dlt_header","likely_scam","likely_scam","likely_scam",3],[1,"dlt_header","likely_scam","likely_scam","suspicious",24],[1,"mobile_number","likely_scam","likely_scam","likely_scam",52],[1,"mobile_number","no_warning_signs","no_warning_signs","no_warning_signs",2],[1,"short_code","no_warning_signs","no_warning_signs","no_warning_signs",2],[1,"short_code","suspicious","suspicious","suspicious",4]],"synthetic":[["S-LINK-WARM","high_text_stub","likely_scam","likely_scam",["model.text"]],["S-P-HIGH","high_text_stub","likely_scam","promotional",["model.text","sender.registered"]],["S-T-HIGH","high_text_stub","likely_scam","suspicious",["model.text","sender.registered"]],["S-P-CREDENTIAL","high_text_stub","likely_scam","likely_scam",["model.text","rule.otp_request","sender.registered_misused","tactic.payment"]],["S-P-PAYMENT","high_text_stub","likely_scam","likely_scam",["model.text","sender.registered_misused","tactic.payment"]],["S-P-SHORT","high_text_stub","cant_judge","promotional",["sender.registered"]]]},{"binary_intervals":[["precision",83,757,0.1096433289299868,0.08932549371423892,0.13390309946468296],["recall",83,87,0.9540229885057471,0.8876680217351718,0.9819776031767629],["false_alarm_rate",674,898,0.7505567928730512,0.7212290760910329,0.7777499020355028]],"blocker_signatures":[[0,"dlt_header","likely_scam",0,374],[0,"dlt_header","likely_scam",16,40],[0,"dlt_header","no_warning_signs",2,109],[0,"dlt_header","suspicious",2,150],[0,"dlt_header","suspicious",10,2],[0,"dlt_header","suspicious",18,1],[0,"mobile_number","cant_judge",7,8],[0,"mobile_number","likely_scam",1,70],[0,"mobile_number","likely_scam",9,1],[0,"mobile_number","likely_scam",17,1],[0,"mobile_number","no_warning_signs",3,104],[0,"mobile_number","no_warning_signs",7,1],[0,"mobile_number","suspicious",3,29],[0,"other","no_warning_signs",3,1],[0,"other","suspicious",3,1],[0,"short_code","likely_scam",1,4],[0,"short_code","no_warning_signs",3,1],[0,"short_code","suspicious",3,1],[1,"dlt_header","likely_scam",0,22],[1,"dlt_header","likely_scam",16,3],[1,"dlt_header","suspicious",2,2],[1,"mobile_number","likely_scam",1,46],[1,"mobile_number","likely_scam",17,2],[1,"mobile_number","no_warning_signs",3,2],[1,"mobile_number","suspicious",3,4],[1,"short_code","no_warning_signs",3,2],[1,"short_code","suspicious",3,4]],"coverage":[985,985,0],"eligibility":[[0,898,676,414,374,72,222,0],[1,87,27,25,22,1,13,0]],"exceptions":{},"groups":{"concentration":[["all",396,218,5,15,0.03787878787878788],["all",396,218,10,30,0.07575757575757576],[0,374,204,5,15,0.040106951871657755],[0,374,204,10,30,0.08021390374331551],[1,22,14,5,13,0.5909090909090909],[1,22,14,10,18,0.8181818181818182]],"estimates":{"A_F1":0.21471312917986626,"A_FN":2.1666666666666714,"A_FP":369.66666666666663,"A_TN":157.33333333333337,"A_TP":50.83333333333333,"A_false_alarm_rate":0.7014547754585705,"A_likely_0":0.5139152435167615,"A_likely_1":0.8647798742138365,"A_precision":0.12088783194609592,"A_recall":0.9591194968553458,"B_F1":0.21471312917986626,"B_FN":2.1666666666666714,"B_FP":369.66666666666663,"B_TN":157.33333333333337,"B_TP":50.83333333333333,"B_false_alarm_rate":0.7014547754585705,"B_likely_0":0.13757115749525617,"B_likely_1":0.6415094339622641,"B_precision":0.12088783194609592,"B_recall":0.9591194968553458,"delta_F1":0.0,"delta_FN":0.0,"delta_FP":0.0,"delta_TN":0.0,"delta_TP":0.0,"delta_false_alarm_rate":0.0,"delta_likely_0":-0.3763440860215053,"delta_likely_1":-0.22327044025157236,"delta_precision":0.0,"delta_recall":0.0,"transition_mass_0":198.33333333333334,"transition_mass_1":11.833333333333332,"transition_row_count_0":374.0,"transition_row_count_1":22.0,"transition_row_share_0":0.41648106904231624,"transition_row_share_1":0.25287356321839083,"transition_share_0":0.3763440860215054,"transition_share_1":0.2232704402515723},"groups":580,"intervals":{"A_F1":[0.1663110724804165,0.26286730875481606,2000],"A_FN":[0.3333333333333286,5.004166666666644,2000],"A_FP":[347.3333333333333,393.34166666666664,2000],"A_TN":[137.0,178.33333333333337,2000],"A_TP":[38.16666666666667,64.33333333333333,2000],"A_false_alarm_rate":[0.6609400549791611,0.7406722187082718,2000],"A_likely_0":[0.47279421877865396,0.5575691643638934,2000],"A_likely_1":[0.7712316176470588,0.9482758620689655,2000],"A_precision":[0.09097921461449943,0.15212194002366541,2000],"A_recall":[0.9087243230625583,0.9941520467836257,2000],"B_F1":[0.1663110724804165,0.26286730875481606,2000],"B_FN":[0.3333333333333286,5.004166666666644,2000],"B_FP":[347.3333333333333,393.34166666666664,2000],"B_TN":[137.0,178.33333333333337,2000],"B_TP":[38.16666666666667,64.33333333333333,2000],"B_false_alarm_rate":[0.6609400549791611,0.7406722187082718,2000],"B_likely_0":[0.11015648172965246,0.16697943612958857,2000],"B_likely_1":[0.5237990810359232,0.7648915816326529,2000],"B_precision":[0.09097921461449943,0.15212194002366541,2000],"B_recall":[0.9087243230625583,0.9941520467836257,2000],"delta_F1":[0.0,0.0,2000],"delta_FN":[0.0,0.0,2000],"delta_FP":[0.0,0.0,2000],"delta_TN":[0.0,0.0,2000],"delta_TP":[0.0,0.0,2000],"delta_false_alarm_rate":[0.0,0.0,2000],"delta_likely_0":[-0.4183899643364463,-0.336754737423394,2000],"delta_likely_1":[-0.33975,-0.12424093879976225,2000],"delta_precision":[0.0,0.0,2000],"delta_recall":[0.0,0.0,2000],"transition_mass_0":[177.16250000000002,221.00416666666663,2000],"transition_mass_1":[6.1625,18.5,2000],"transition_row_count_0":[329.0,423.0,2000],"transition_row_count_1":[11.0,36.0,2000],"transition_row_share_0":[0.37213916052336377,0.46360763408776634,2000],"transition_row_share_1":[0.13481888311252724,0.3917525773195876,2000],"transition_share_0":[0.33675473742339396,0.4183899643364463,2000],"transition_share_1":[0.12424093879976232,0.33974999999999994,2000]},"metrics_A":{"F1":0.21471312917986618,"FN":2.1666666666666665,"FP":369.66666666666686,"TN":157.33333333333331,"TP":50.83333333333334,"false_alarm_rate":0.7014547754585706,"precision":0.12088783194609587,"recall":0.9591194968553459},"metrics_B":{"F1":0.21471312917986618,"FN":2.1666666666666665,"FP":369.66666666666686,"TN":157.33333333333331,"TP":50.83333333333334,"false_alarm_rate":0.7014547754585706,"precision":0.12088783194609587,"recall":0.9591194968553459},"observed_size_distribution":[[1,345],[2,65],[3,170]],"top":[["all",1,6,3,3],["all",2,10,3,3],["all",3,13,3,3],["all",4,15,3,3],["all",5,18,3,3],["all",6,20,3,3],["all",7,22,3,3],["all",8,23,3,3],["all",9,26,3,3],["all",10,28,3,3],[0,1,6,3,3],[0,2,10,3,3],[0,3,13,3,3],[0,4,15,3,3],[0,5,18,3,3],[0,6,20,3,3],[0,7,22,3,3],[0,8,23,3,3],[0,9,26,3,3],[0,10,28,3,3],[1,1,126,3,3],[1,2,133,3,3],[1,3,134,3,3],[1,4,137,3,3],[1,5,17,1,1],[1,6,118,1,1],[1,7,129,1,1],[1,8,136,2,1],[1,9,229,3,1],[1,10,268,2,1]],"weighted_labels":[527.0,53.0],"weighted_strata":[[0,"dlt_header","likely_scam","likely_scam","likely_scam",22.999999999999996],[0,"dlt_header","likely_scam","likely_scam","suspicious",198.33333333333317],[0,"dlt_header","no_warning_signs","no_warning_signs","no_warning_signs",49.3333333333333],[0,"dlt_header","suspicious","suspicious","suspicious",75.16666666666671],[0,"mobile_number","cant_judge","cant_judge","cant_judge",7.0],[0,"mobile_number","likely_scam","likely_scam","likely_scam",46.0],[0,"mobile_number","no_warning_signs","no_warning_signs","no_warning_signs",99.66666666666666],[0,"mobile_number","suspicious","suspicious","suspicious",22.333333333333336],[0,"other","no_warning_signs","no_warning_signs","no_warning_signs",0.3333333333333333],[0,"other","suspicious","suspicious","suspicious",0.3333333333333333],[0,"short_code","likely_scam","likely_scam","likely_scam",3.5],[0,"short_code","no_warning_signs","no_warning_signs","no_warning_signs",1.0],[0,"short_code","suspicious","suspicious","suspicious",1.0],[1,"dlt_header","likely_scam","likely_scam","likely_scam",1.0],[1,"dlt_header","likely_scam","likely_scam","suspicious",11.83333333333333],[1,"dlt_header","suspicious","suspicious","suspicious",1.5],[1,"mobile_number","likely_scam","likely_scam","likely_scam",33.0],[1,"mobile_number","no_warning_signs","no_warning_signs","no_warning_signs",1.5],[1,"mobile_number","suspicious","suspicious","suspicious",2.1666666666666665],[1,"short_code","no_warning_signs","no_warning_signs","no_warning_signs",0.6666666666666666],[1,"short_code","suspicious","suspicious","suspicious",1.3333333333333333]],"within":[[0,"flagged",527,0.7014547754585706],[0,"likely_A",527,0.5139152435167615],[0,"likely_B",527,0.13757115749525617],[0,"eligible",527,0.3763440860215053],[1,"flagged",53,0.9591194968553458],[1,"likely_A",53,0.8647798742138364],[1,"likely_B",53,0.6415094339622641],[1,"eligible",53,0.2232704402515723]]},"guard":{"scoring":{"network":0,"process":0,"protected":0,"write":0},"startup":{"network":1,"process":0,"protected":0,"write":1}},"head":"baseline","metadata":{"kw_bucket":[["delivery",0,false,16],["delivery",0,true,4],["investment",0,false,1],["investment",1,false,1],["kyc-bank",0,false,136],["kyc-bank",0,true,84],["kyc-bank",1,false,15],["kyc-bank",1,true,3],["loan",0,false,81],["loan",0,true,106],["loan",1,false,21],["loan",1,true,9],["other",0,false,290],["other",0,true,178],["other",1,false,28],["other",1,true,8],["task",0,true,2],["task",1,true,2]],"label_priority":[["1",0,false,194],["1",0,true,215],["1",1,false,10],["1",1,true,16],["2",0,false,216],["2",0,true,8],["2",1,false,54],["2",1,true,3],["3",0,false,114],["3",0,true,151],["3",1,false,1],["3",1,true,3]],"language":[["en",0,false,471],["en",0,true,374],["en",1,false,59],["en",1,true,22],["hi",0,false,2],["kn",0,false,51],["kn",1,false,6]]},"metrics_A":{"F1":0.1966824644549763,"FN":4,"FP":674,"TN":224,"TP":83,"false_alarm_rate":0.7505567928730512,"precision":0.1096433289299868,"recall":0.9540229885057471},"metrics_B":{"F1":0.1966824644549763,"FN":4,"FP":674,"TN":224,"TP":83,"false_alarm_rate":0.7505567928730512,"precision":0.1096433289299868,"recall":0.9540229885057471},"models":{"device":"cpu","fold":true,"head":"baseline","invest_rules":true,"lang_cap":true,"loaded_kind":"tfidf-lr","mask_version":"v2","metadata_sha256":null,"safety_cap":false,"text_sha256":"cf8bac33cc68c709d884aef59242dbd2c9460b9a1534c93774741ce2b96304ea","text_thresholds":[0.42262629170904636,0.656106763620982],"url_alone_max":1,"url_sha256":"a8f6d9ccf7db2a23cc4b89c66733351d0672c4d526ce59af039a5e4c4fd1ae76","url_thresholds":[0.662,0.903]},"proportions":[[0,"A","flagged",674,898,0.7505567928730512,0.7212290760910329,0.7777499020355028],[0,"A","likely_scam",490,898,0.5456570155902004,0.5129649880320953,0.5779600702042956],[0,"A","eligible",374,898,0.41648106904231624,0.3846600559616817,0.44901361799613965],[0,"B","flagged",674,898,0.7505567928730512,0.7212290760910329,0.7777499020355028],[0,"B","likely_scam",116,898,0.1291759465478842,0.10880857595817683,0.15270253641455023],[0,"B","eligible",374,898,0.41648106904231624,0.3846600559616817,0.44901361799613965],[1,"A","flagged",83,87,0.9540229885057471,0.8876680217351718,0.9819776031767629],[1,"A","likely_scam",73,87,0.8390804597701149,0.747827723662026,0.9016544519051152],[1,"A","eligible",22,87,0.25287356321839083,0.17333087433749278,0.3533177095712012],[1,"B","flagged",83,87,0.9540229885057471,0.8876680217351718,0.9819776031767629],[1,"B","likely_scam",51,87,0.5862068965517241,0.4812140531159266,0.6839085338926685],[1,"B","eligible",22,87,0.25287356321839083,0.17333087433749278,0.3533177095712012]],"schema":{"columns":["id","text","label","language","category","overlap","source_row_hash","source","source_type","sender_kind","group_id","group_size","label_priority","kw_bucket","provenance","is_synthetic"],"groups":580,"labels":[898,87],"missing":{"kw_bucket":0,"label_priority":0,"language":0,"sender_kind":0},"missing_group_rows":0,"optional_absent":[],"optional_present":["group_id","kw_bucket","label_priority","language"],"rows":985,"unknown":{"kw_bucket":0,"label":0,"label_priority":0,"language":0,"sender_kind":0}},"strata":[[0,"dlt_header","likely_scam","likely_scam","likely_scam",40],[0,"dlt_header","likely_scam","likely_scam","suspicious",374],[0,"dlt_header","no_warning_signs","no_warning_signs","no_warning_signs",109],[0,"dlt_header","suspicious","suspicious","suspicious",153],[0,"mobile_number","cant_judge","cant_judge","cant_judge",8],[0,"mobile_number","likely_scam","likely_scam","likely_scam",72],[0,"mobile_number","no_warning_signs","no_warning_signs","no_warning_signs",105],[0,"mobile_number","suspicious","suspicious","suspicious",29],[0,"other","no_warning_signs","no_warning_signs","no_warning_signs",1],[0,"other","suspicious","suspicious","suspicious",1],[0,"short_code","likely_scam","likely_scam","likely_scam",4],[0,"short_code","no_warning_signs","no_warning_signs","no_warning_signs",1],[0,"short_code","suspicious","suspicious","suspicious",1],[1,"dlt_header","likely_scam","likely_scam","likely_scam",3],[1,"dlt_header","likely_scam","likely_scam","suspicious",22],[1,"dlt_header","suspicious","suspicious","suspicious",2],[1,"mobile_number","likely_scam","likely_scam","likely_scam",48],[1,"mobile_number","no_warning_signs","no_warning_signs","no_warning_signs",2],[1,"mobile_number","suspicious","suspicious","suspicious",4],[1,"short_code","no_warning_signs","no_warning_signs","no_warning_signs",2],[1,"short_code","suspicious","suspicious","suspicious",4]],"synthetic":[["S-LINK-WARM","high_text_stub","likely_scam","likely_scam",["model.text"]],["S-P-HIGH","high_text_stub","likely_scam","promotional",["model.text","sender.registered"]],["S-T-HIGH","high_text_stub","likely_scam","suspicious",["model.text","sender.registered"]],["S-P-CREDENTIAL","high_text_stub","likely_scam","likely_scam",["model.text","rule.otp_request","sender.registered_misused","tactic.payment"]],["S-P-PAYMENT","high_text_stub","likely_scam","likely_scam",["model.text","sender.registered_misused","tactic.payment"]],["S-P-SHORT","high_text_stub","cant_judge","promotional",["sender.registered"]]]}],"replicates":2000,"seed":20261105,"sources":[["src/pool_counterfactual.py","ffc6cbe22ed896e2fdbc406ed983c538673ddfa526f84474def629f295632790"],["src/shield/core/sender_rule.py","7962d185407a96579a2ce1a9cdc786c88ab930cd7f50edef326b9ade03ddd53d"],["src/shield/messages/sender.py","6f6d1f21435f05cfb0b291e9dac21a6c2e09a0192bc1f30188a0f11f10af22f2"],["src/shield/core/router.py","c49a6c9beac4535355bd5f72327a0becb67f930103f7a2bd801d90632862c159"],["src/shield/core/report.py","af41da487dcdd62d216ed04de224c7bc3cb425328e1ac9e4e8fece9af286988a"],["src/shield/core/advice.py","62ece4f30c25d33cc9acc2164a863c0e603b3005ef793a158d1351fa48aa2c40"],["src/shield/contracts.py","bd3a8273489aac7a4cc1404d1c097665e15529803a71018b5f3eec92461d0294"],["src/shield/config.py","c5d77fbfa7091bd7e9cb3b1b81cd8fef5367087040bbfd180f9cc09a0148cf20"],["src/shield/messages/text_head.py","8d2f793c9e5b9c8393398ce2623dfdb0fcfb81cfc39d67c0ebb545136a523492"],["src/shield/links/lexical.py","b2657ffdab314cd2e933b937ebc17087ec9cf2ff6704aee703ea7d466ef1da7b"],["src/textprep.py","5a487418178faef89a02e2d84fbeeab23a40027e0e40fc0cad5700584ce76e9d"],["src/pii.py","e5898bdada2fef88bea78ad1db83012a03fb78dacecee36566e87455cf6aff57"],["src/shield/core/fold.py","caf646074933ceeedce39adb9b499911d315886b6d41a31679751a4c7af3f49f"],["src/shield/core/lang.py","e4632d2c5a8ab096c7d42196a5aaedcaaf6e6407d3a7dfa362649aace905d5a8"],["src/shield/messages/rules.py","5059ca906a461a0cc55cfa63a7d1870afe08b1ef505da2fb5ee3721e3101e78d"],["src/shield/messages/invest_rules.py","8908545aaf8de1798006b55cce342bd6ad6e26708bbd91e4b2c4a277d49def80"],["src/shield/links/reputation.py","2206284596f613d5fb3fa9ea6cdbc93e622aa53336a5f0c3572610c744f1b7cd"]],"version":1}
```
<!-- POOL_COUNTERFACTUAL_AGGREGATES_V1_END -->
