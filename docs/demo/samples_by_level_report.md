# Proposed sample-chip audit

The selected chips are integrated into the sample rows on `samples-by-level`. The frontend fixture preserves the audit JSON byte for byte, including its original proposal status field.

## Reachable levels

| Tab | No warning signs | Suspicious | Likely scam | Cannot judge |
|---|---|---|---|---|
| Message | Yes | Yes | Yes | Yes: fewer than 3 prose words with no other signal |
| Link | Yes | Yes | Yes: additional warning signals | Yes: unresolved/unsupported links |
| Payment | Yes: user-started request without warnings | Yes | Yes | Yes: identity unresolved |
| App | Yes: qualifying lookup/questionnaire | Yes | Yes: questionnaire/file evidence | Yes: unresolved lookup |

Message also has a Promotional API level when supplied with a qualifying registered sender; the present sample UI has no sender input for that route. It is outside the four requested slots. A bare unfamiliar UPI ID does not inherently warrant Suspicious.

Code references: `src/shield/core/router.py`, `src/shield/core/report.py`, `src/shield/transactions/check.py`, `src/shield/apps/engine.py`.

Link chip clicks only fill input. Pressing Check can start the existing automatic live follow-up when `needsLive` is true. This audit uses offline TestClient requests with socket connections blocked; no candidate URL was fetched.

## Frozen selection

Candidate SHA-256 before scoring: `d842f930a8b72efdcfdcbcb5ffc292102847c87d888d6e08133ff674a6b32540`.

Both candidates were frozen before either head was scored. Candidate 1 wins if it matches the target; otherwise candidate 2 may win. Otherwise the slot stays empty. Both candidates were scored for disclosure even when candidate 1 succeeded. Baseline results never influence selection. The fixed screenshot companion uses the same existing fixture in both entries; it has no alternative image. Labels describe the selected content, including “Refund PIN request” for the payment reserve.

All wording is illustrative and masked, adapted from reported patterns and common formats, not a claim that a bank sent the exact text or that a UPI ID identifies a verified merchant. The requested tax email body/subject is retained; sender/display-name/attachment fields are not sent by the current frontend API contract. No candidate wording changed after scoring.

| Tab / slot | Label | Used | Default candidate 1: level / score | Default candidate 2: level / score | Baseline candidate 1 | Baseline candidate 2 |
|---|---|---|---|---|---|---|
| message / no_warning_signs | Bank debit alert | 1 | no_warning_signs / 0.014 | no_warning_signs / 0.014 | no_warning_signs / 0.084 | no_warning_signs / 0.046 |
| message / suspicious | Personal loan offer | empty | likely_scam / 0.988 | likely_scam / 0.988 | likely_scam / 0.855 | likely_scam / 0.767 |
| message / likely_scam | Electricity disconnection SMS | 1 | likely_scam / 0.988 | likely_scam / 0.989 | likely_scam / 0.976 | likely_scam / 0.987 |
| message / cant_judge | Brief acknowledgement | 1 | cant_judge / null | cant_judge / null | cant_judge / null | cant_judge / null |
| message / likely_scam (extra) | Tax refund email | 1 | likely_scam / 0.988 | likely_scam / 0.988 | likely_scam / 0.977 | likely_scam / 0.847 |
| link / no_warning_signs | Income tax website | 1 | no_warning_signs / null | no_warning_signs / null | no_warning_signs / null | no_warning_signs / null |
| link / suspicious | Bank look-alike address | empty | likely_scam / null | likely_scam / null | likely_scam / null | likely_scam / null |
| link / likely_scam | Bank verification link | 2 | suspicious / null | likely_scam / null | suspicious / null | likely_scam / null |
| link / cant_judge | Shortened address | 1 | cant_judge / null | cant_judge / null | cant_judge / null | cant_judge / null |
| payment / no_warning_signs | User-started grocery payment | empty | cant_judge / null | cant_judge / null | cant_judge / null | cant_judge / null |
| payment / suspicious | Refund desk UPI ID | 1 | suspicious / null | suspicious / null | suspicious / null | suspicious / null |
| payment / likely_scam | Refund PIN request | 2 | suspicious / null | likely_scam / null | suspicious / null | likely_scam / null |
| payment / cant_judge | Personal UPI ID | 1 | cant_judge / null | cant_judge / null | cant_judge / null | cant_judge / null |
| payment / suspicious (extra) | UPI ID from a screenshot | 1 | suspicious / null | suspicious / null | suspicious / null | suspicious / null |
| app / no_warning_signs | Official-store installation | 1 | no_warning_signs / null | no_warning_signs / null | no_warning_signs / null | no_warning_signs / null |
| app / suspicious | App download link | 1 | suspicious / null | suspicious / null | suspicious / null | suspicious / null |
| app / likely_scam | Challan APK on WhatsApp | 1 | likely_scam / null | likely_scam / null | likely_scam / null | likely_scam / null |
| app / cant_judge | Unlisted app name | 1 | cant_judge / null | cant_judge / null | cant_judge / null | cant_judge / null |

The missing slots are reachable in code but were not filled by the frozen candidates. They were not replaced with another candidate from a different slot. `null` is the API score, not zero. The raw result files also record `risk_score`.

## Provenance

- Electricity/KYC scam pattern: [DoT advisory, 17 June 2024](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2025970).
- Tax-refund phishing pattern: [Income Tax Department advisory](https://www.pib.gov.in/PressReleasePage.aspx?PRID=1571730).
- YONO/PAN reserve pattern: [PIB Fact Check compilation](https://static.pib.gov.in/WriteReadData/specificdocs/documents/2023/dec/doc2023125278101.pdf).
- Bank-alert starting point and the tax-refund email were supplied by the user; other candidates are synthetic adaptations, not harvested victim messages.

## Regression coverage and pending UI work

`tests/test_sample_chips.py` adds 16 tests: one frozen-selection/hash test and 15 API level locks, including real OCR for the screenshot fixture. Both heads have separate measured expectations. Network connections are blocked. No existing test or assertion was changed, skipped, or removed; `tests/test_demo.py` is unchanged.

The frontend filters samples by active tab. Vitest verifies row order and the request each sample fills. Pytest checks byte equality between the frontend fixture and this audit’s selected-chip JSON. The check totals below document the original audit run.

Sample chips are illustrations chosen to show each result level; accuracy on real phones is reported separately.

## Reproduction

From the repository root, with `.venv`, use `PYTHONDONTWRITEBYTECODE=1` to keep source directories unchanged.

```sh
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python docs/demo/score_sample_candidates.py
PYTHONDONTWRITEBYTECODE=1 SHIELD_TEXT_HEAD=baseline .venv/bin/python docs/demo/score_sample_candidates.py
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python docs/demo/audit_sample_leakage.py
```

## Leakage check

Whole-field exact; NFKC/casefold/defang/digit-run normalization; normalized character 5-gram Jaccard >= 0.85 (minimum 10 characters); short strings require normalized equality. Counts are matching fields, including duplicated exports; no source content leaves this Mac.

Scanned 261 files and 1,099,581 text/URL fields; 18 tabular files had no eligible text fields. Parsing errors: 0. The final split-bearing corpora and existing demo set were included. The scan does not evaluate model accuracy on any corpus.

| Chip | Exact fields | Normalized exact fields | Near-match fields |
|---|---:|---:|---:|
| message_no_warning_signs | 0 | 0 | 0 |
| message_likely_scam | 0 | 0 | 1 |
| message_cant_judge | 0 | 41 | 0 |
| message_likely_scam_extra | 0 | 0 | 0 |
| link_no_warning_signs | 0 | 0 | 0 |
| link_likely_scam | 0 | 0 | 0 |
| link_cant_judge | 0 | 0 | 0 |
| payment_suspicious | 0 | 0 | 0 |
| payment_likely_scam | 0 | 0 | 0 |
| payment_cant_judge | 0 | 0 | 0 |
| payment_suspicious_extra | 0 | 0 | 0 |
| app_no_warning_signs | 0 | 0 | 0 |
| app_suspicious | 0 | 0 | 0 |
| app_likely_scam | 0 | 0 | 0 |
| app_cant_judge | 0 | 0 | 0 |

All hits are retained. Counts include repeated exports and are not counts of unique messages. Short acknowledgement matches are generic, not evidence of model memorization. Full per-file and available split counts are in [the leakage audit](samples_by_level_leakage.json). The audit excludes the forbidden directory before traversal, follows no symlinks, and records no corpus message contents. Near-match results depend on the stated normalization and threshold.

## Checks run

- Temporary frontend copy: Vitest 802 passed (19 files), TypeScript passed, build passed with a bundle-size warning. No repository frontend cache/build files were changed.
- Requested pytest filter, default: 119 passed, 1896 deselected (83.38 s).
- Same filter, baseline: 119 passed, 1896 deselected (67.26 s).
- Existing selected Python tests: 103; new sample tests: 16. No existing test count reduced.
- `tests/test_demo.py` unchanged and passed under both heads.
- No browser suites run. No branch switch, commit, push or merge. Existing frontend changes from the prior task were left intact; their diff hash is unchanged.

2026-11-15: The “Shortened address” chip now uses the owner's short link for a controllable live demo. The offline level remains Can't judge.
2026-11-16: The Tax refund email chip now carries sender metadata through samples_by_level_overlay.json; owner decision 2026-11-16. Historical audit measurements remain unchanged.

## V2: held-out public sample replacements (2026-11-18)

Five slots replaced; 15 shortlisted candidates (three per slot). All new rows are English public-source rows from test or val; no training row is a chip. Message identities use `text_hash` joined to the frozen `split_map.csv`; URL identities use one-based CSV **record** numbers including the header and `urls.csv` domain-grouped splits (owner clarification). No link was fetched. Public source registry: UCI `ucirvine/sms_spam`, ealvaradob `ealvaradob/phishing-dataset`, and Tranco. The provenance script checks the original UTF-8 SHA-256, source, split, exact reversible edits, and URL-domain exclusion from train.

**Selection limitation and correction:** `scam_ham_india` was rejected after finding the explicit “cannot count as real” warning in `docs/plans/data_acquisition.md`; its non-synthetic flag is insufficient. No final chip/candidate comes from that source or `india_fraud_final`. Consequently the message chips are public UCI examples, not specifically Indian banking/electricity messages. The compensation example mentions pounds, unchanged. Validation was selected for the unmasked compensation text and brief reply; test rows were preferred where comparably clear. UCI labels distinguish ham/spam, not independently verified fraud. This hand-picked demonstration is not an accuracy estimate.

**Pass/fail fixed before leakage measurement:** each candidate must match the existing slot level on both real API heads, have TF-IDF cosine **<0.8** and v1 character Jaccard **<0.85** against train, and retain dataset text exactly except URL defanging or documented dataset-style PII masking. The selected rows required no new PII masks. The two alternative compensation candidates retain their pre-existing `<ACCOUNT>` masks. No threshold, model, rule, or test expectation was adjusted to improve a candidate score.

**Both leakage checks:** computed against **109,783 combined public training rows** (38,953 messages + 70,830 URLs), never just a sample. The existing `audit_sample_leakage.py` is byte-unchanged and was not executed because its broad traversal is inappropriate for this task. Its NFKC/casefold/refang/digit-run normalization, character 5-gram Jaccard, >=10-character / >=0.75 length-ratio gates, and normalized equality for short text were reproduced in the allowlisted v2 audit. Jaccard maxima below use those historical eligibility gates. Added TF-IDF: raw unedited dataset text, training-only fit, `char_wb`, n-grams (2,4), `min_df=3`, `max_features=200000`, `sublinear_tf=True`, float32, L2-normalized cosine. No truncation of train rows.

**Measurement:** in-process FastAPI `TestClient`, `live=false`, socket connect/connect_ex/sendto and DNS denied; HF offline. Scores are `Report.score` (null for links and insufficient text), not the separate displayed risk meter. The candidate scan assessed 1,683 short rows; only documented public sources survived final provenance review. Text is short (selected maximum 156 characters); visual line wrapping still needs the requested Mac browser checks, which were not run.

### Current Message/Link chips before replacement

| ID | Label | Intended | Default level / score | Baseline level / score | Source |
|---|---|---|---|---|---|
| message_no_warning_signs | Bank debit alert | no_warning_signs | no_warning_signs / 0.014 | no_warning_signs / 0.084 | Constructed historical audit |
| message_likely_scam | Electricity disconnection SMS | likely_scam | likely_scam / 0.988 | likely_scam / 0.976 | Constructed historical audit |
| message_cant_judge | Brief acknowledgement | cant_judge | cant_judge / None | cant_judge / None | Constructed historical audit |
| message_likely_scam_extra | Tax refund email | likely_scam | likely_scam / 0.988 | likely_scam / 0.977 | Constructed historical audit; owner email-metadata overlay |
| link_no_warning_signs | Income tax website | no_warning_signs | no_warning_signs / None | no_warning_signs / None | Constructed historical audit |
| link_likely_scam | Bank verification link | likely_scam | likely_scam / None | likely_scam / None | Constructed historical audit |
| link_cant_judge | Shortened address | cant_judge | cant_judge / None | cant_judge / None | Owner-supplied address |

### Old versus new (complete selected texts)

| ID / old label | Old text | New label / text | Source / split / row ID | Edits | Default level / score | Baseline level / score | Cosine / Jaccard |
|---|---|---|---|---|---|---|---|
| message_no_warning_signs / Bank debit alert | Rs.2,450.00 debited from A/c XX1234 on 12-11-26 to VPA swiggy@icici (UPI Ref DEMO1234). If not you, call the number on your card. -SBI | Call-back message / I call you later, don't have network. If urgnt, sms me. | uci_sms_spam / test / 417692e32fcc450ced1cbc7929557113 | None | no_warning_signs / 0.014 | no_warning_signs / 0.116 | 0.460829 / 0.106667 |
| message_likely_scam / Electricity disconnection SMS | Dear Consumer, your electricity power will be disconnected tonight at 9:30 PM because your previous month bill was not updated. Please contact our electricity officer: 98765 43210. | Compensation claim SMS / Our records indicate u maybe entitled to 5000 pounds in compensation for the Accident you had. To claim 4 free reply with CLAIM to this msg. 2 stop txt STOP | uci_sms_spam / val / b73e9412ab795e99bd92be567a509c18 | None | likely_scam / 0.988 | likely_scam / 0.987 | 0.733503 / 0.484375 |
| message_cant_judge / Brief acknowledgement | OK | Brief reply / Yup ok... | uci_sms_spam / val / 223f9b1844393ed41bc496ee91ccbcf0 | None | cant_judge / None | cant_judge / None | 0.758277 / 0.000000 |
| link_no_warning_signs / Income tax website | hxxps://www.incometax.gov[.]in/ | LIC website / hxxps://licindia[.]in | tranco / test / 18395 | Defanged URL scheme and dots | no_warning_signs / None | no_warning_signs / None | 0.500410 / 0.263158 |
| link_likely_scam / Bank verification link | hxxps://sbi-login-kyc-refund-demo[.]top/verify | Amazon account link / hxxp://cert-protection-accounts-amazon[.]com/ | ealvaradob / test / 36477 | Defanged URL scheme and dots | likely_scam / None | likely_scam / None | 0.442039 / 0.234375 |

### Three qualifying candidates per slot

Candidate 1 is selected. Full exact scores and reason arrays for both heads are in `samples_by_level_candidates_v2.json` and the two `*_results_v2.json` files.

| Slot / candidate | Text | Source / split / row ID | Default / baseline score | Cosine / Jaccard |
|---|---|---|---|---|
| message_no_warning_signs / 1 | I call you later, don't have network. If urgnt, sms me. | uci_sms_spam / test / 417692e32fcc450ced1cbc7929557113 | 0.014 / 0.116 | 0.460829 / 0.106667 |
| message_no_warning_signs / 2 | Alright, I'll head out in a few minutes, text me where to meet you | uci_sms_spam / test / abc39e08b3705673fcc60b09592321ec | 0.014 / 0.036 | 0.569131 / 0.128440 |
| message_no_warning_signs / 3 | I think i've fixed it can you send a test message? | uci_sms_spam / test / 647eeb8732587c7cfa2806a390d5ee9a | 0.014 / 0.037 | 0.456276 / 0.164384 |
| message_likely_scam / 1 | Our records indicate u maybe entitled to 5000 pounds in compensation for the Accident you had. To claim 4 free reply with CLAIM to this msg. 2 stop txt STOP | uci_sms_spam / val / b73e9412ab795e99bd92be567a509c18 | 0.988 / 0.987 | 0.733503 / 0.484375 |
| message_likely_scam / 2 | Urgent Urgent! We have 800 FREE flights to Europe to give away, call B4 10th Sept & take a friend 4 FREE. Call now to claim on <ACCOUNT>. BA128NNFWFLY150ppm | uci_sms_spam / test / b53f0a733b4b6b08b34d692eaebf00ac | 0.988 / 0.984 | 0.392830 / 0.106195 |
| message_likely_scam / 3 | Please CALL <ACCOUNT> immediately as there is an urgent message waiting for you | uci_sms_spam / test / 37fcc35ff633857a4706d32e8800efc3 | 0.982 / 0.971 | 0.597014 / 0.134328 |
| message_cant_judge / 1 | Yup ok... | uci_sms_spam / val / 223f9b1844393ed41bc496ee91ccbcf0 | None / None | 0.758277 / 0.000000 |
| message_cant_judge / 2 | U 2. | uci_sms_spam / val / 2876a37d7020fdb0ab4a6309f9075708 | None / None | 0.241807 / 0.000000 |
| message_cant_judge / 3 | ringtoneking 84484 | uci_sms_spam / val / 632739c229d1b309aca8e412ca2c50a4 | None / None | 0.256861 / 0.062500 |
| link_no_warning_signs / 1 | hxxps://licindia[.]in | tranco / test / 18395 | None / None | 0.500410 / 0.263158 |
| link_no_warning_signs / 2 | hxxps://nkn[.]in | tranco / test / 17932 | None / None | 0.475725 / 0.333333 |
| link_no_warning_signs / 3 | hxxps://nios[.]ac[.]in | tranco / test / 19432 | None / None | 0.460580 / 0.250000 |
| link_likely_scam / 1 | hxxp://cert-protection-accounts-amazon[.]com/ | ealvaradob / test / 36477 | None / None | 0.442039 / 0.234375 |
| link_likely_scam / 2 | hxxp://www[.]amazonnva[.]xyz/ | ealvaradob / test / 25153 | None / None | 0.578940 / 0.400000 |
| link_likely_scam / 3 | hxxp://recovery-account-production-support-amazon[.]info/ | ealvaradob / test / 42989 | None / None | 0.599051 / 0.338462 |

### Preserved scope and test changes

Payment, App, Tax refund email (including overlay), owner Shortened address, the 23-message demo, historical audit JSON files, and golden reference are unchanged. The Tax refund chip still shows Likely scam on both heads, with the free-gmail sender and risky `.html` attachment reasons locked by its existing test. Owner result-page edits are unchanged.

- Python: all historical candidate-selection, historical audit hash, original 15 per-head verdicts, overlay fields/scope, screenshot OCR, and tax reasons remain checked. Original level-only measurement is strengthened to level **and score**. Frontend deep-equality and overlay scope now compare against v2; added exact preservation against v1 for all untouched slots, v2 hash locks, three-candidate bounds, both-head intended levels, both leakage gates, and 15 v2 measurements (full level/score/risk/reasons for replacements). No old test is removed or skipped.
- Vitest: historical-plus-overlay equality becomes v2-plus-overlay equality, with an additional historical preservation check for Payment/App/Tax/Shortened address. Existing IDs, rendered labels/order, submitted requests, and all other assertions remain.
- E2E: `sample-chips.mjs` already loads labels from the frontend fixture; tabs/apps/overlap use that helper. No hard-coded label edits were needed. Browser suites were not run.

### Reproduce

From the repository root, `.venv/bin/python docs/demo/audit_samples_v2.py` checks all 15 exact sources and both combined-train similarities without traversal or network. Add `--provenance-only` for the fast exact-row/split/edit check. The full method was executed on this shortlist during the audit.

Focused tests: `HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TLDEXTRACT_CACHE=/tmp/shield-tld-cache PYTHONPATH=src:tests:tests/golden .venv/bin/python -m pytest -q tests/test_sample_chips.py tests/test_demo.py tests/test_email.py tests/golden/test_email_golden.py tests/golden/test_relative_age.py`; repeat with `SHIELD_TEXT_HEAD=baseline`. This run additionally installed an external audit guard denying network and protected data paths.

Frontend: `cd frontend`, then `npm test`, `npm run typecheck`, `npm run build`.

Mac browser checks after the build: `node e2e/tabs.mjs`, `node e2e/apps.mjs`, `node e2e/overlap.mjs`, `node e2e/axe.mjs`, `node e2e/contrast.mjs`. All five start their own Vite preview server and mock API responses; **none needs the API server**. They require installed Google Chrome. Run sequentially.

