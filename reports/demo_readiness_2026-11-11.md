# Demo readiness — 20 November evaluation

Assessment dated 2026-11-11. HEAD `2fdf4966ef83758af53fab836708513f86f54879` plus the pre-existing uncommitted QR changes. Report-only task; the C5 freeze was cancelled and no freeze files were created.

## Result

Nine of ten existing browser scripts passed. The theme-switch script exited 1 with four frame-time/globe-continuity failures (145/149 checks). Frontend build and all 776 unit tests passed.

All six requested live workflows rendered a result with HTTP 200 and no captured browser console errors. The interface has four top-level tabs; QR and Screenshot are modes within them. This is a smoke check on synthetic examples, not an accuracy evaluation.

The full backend suites are **not green**. Each exited 1 with 20 failed, 1,855 passed, 98 setup errors and 6 deselected cases. Those passing-case counts are diagnostic pytest output, not a successful full-suite verification. Restricted-data tests were blocked rather than allowed to read or write private data. Isolated checks distinguish sandbox/configuration effects from reproducible test issues.

## Scope, access and deviations

- No source, test, fixture, model, dataset, preregistration or existing documentation was changed. No git add, commit, push, stash or checkout. Existing tracked diff is compared byte-for-byte before and after.
- No data/real, pool, fresh cohort or review input was opened or listed. A Python audit guard refused repository data access except the app lookup assets: the three gambling files and data/final/linklists. These are normal app runtime dependencies. Models were loaded locally.
- The guard also rejected repository writes from test subprocesses and execution of eval_real.py. Some existing tests attempt synthetic writes inside forbidden data directories; they therefore errored before those writes. No such test was altered or silently skipped.
- The six parameterized review-mode cases in test_prereg_amendment_2.py::test_reminder_is_first_output_in_every_mode were explicitly **excluded by rule**. The remaining document tests, including the stale adjudication assertion, ran.
- API/browser startup initially failed with sandbox EPERM on localhost listeners. Local-process permission allowed the repeat. QR tests also needed permission for their worker RSS watchdog (/bin/ps). These repeats used unchanged source/tests.
- External Python connections and browser page requests were blocked. HF/Transformers used offline mode. App live-link checks and hash reputation were disabled. The isolated mocked live-link test enabled its configuration while keeping external sockets blocked; no actual live lookup was authorized.
- The temporary guard initially rejected any subprocess argument containing eval_real.py, including a harmless source-code assertion in the dependency-guard test. Exact executable/module matching corrected this diagnostic-harness false positive, and that unchanged test passed separately.
- Existing E2E scripts mostly use mocked fixture responses. The six additional browser flows use the real local API. qr.mjs also uses the real API.
- The current frontend was built so E2E did not use stale output. Only ignored dist/node_modules build caches were generated. Additional frontend unit tests were run as a readiness check.
- Five harmless non-installable rehearsal ZIPs were generated from the existing scripts/make_demo_apk.py builders into /private/tmp. No APK was installed or executed. A synthetic d02 screenshot and the existing QR fixture were rendered locally for browser input.
- Requested screenshots are untracked under reports/demo_readiness_shots/. No ignore file was edited. Harnesses, raw diagnostic logs and extra E2E screenshots remain in /private/tmp.

## Backend suite results

| Head | Pytest output | Exit | Time |
| --- | --- | --- | --- |
| MuRIL | 20 failed, 1855 passed, 98 errors, 6 deselected, 2 warnings | 1 | 189.63 s |
| Baseline | 20 failed, 1855 passed, 98 errors, 6 deselected, 2 warnings | 1 | 199.43 s |

Identical full-suite failure/error node sets on both heads. Two substantive test-maintenance findings: the adjudication test still requires an empty record, and the global sys.modules import-isolation assertion fails after the whole suite imports earlier test modules. The latter passes in an isolated process; this remains a suite-order issue, not evidence that the application imported a forbidden entrypoint.

| Diagnostic after full-suite failure | MuRIL | Baseline |
| --- | --- | --- |
| QR + mocked live links + isolated import assertion | 37 passed, exit 0, 26.96 s | 37 passed, exit 0, 17.39 s |
| Dependency import/access-guard test with corrected harness matching | 1 passed, exit 0, 6.55 s | Not repeated; head-independent guard check |

The isolated guard run emitted two temporary-directory cleanup warnings. Temporary symlinks that resolve into protected repository locations were refused by the guard. No repository cleanup was attempted.

### Every collected backend test file

P/F/E below are pytest-reported passing calls, failed calls and setup/teardown errors. FAIL/BLOCKED does not establish an app regression when access was denied.

| File | MuRIL P/F/E | Baseline P/F/E | Status |
| --- | --- | --- | --- |
| tests/test_api.py | 1 / 0 / 0 | 1 / 0 / 0 | PASS |
| tests/test_apk.py | 151 / 0 / 0 | 151 / 0 / 0 | PASS |
| tests/test_apk_l1a.py | 276 / 0 / 0 | 276 / 0 / 0 | PASS |
| tests/test_apk_l1b.py | 427 / 0 / 0 | 427 / 0 / 0 | PASS |
| tests/test_apk_l2b.py | 55 / 0 / 0 | 55 / 0 / 0 | PASS |
| tests/test_apk_optional.py | 44 / 0 / 0 | 44 / 0 / 0 | PASS |
| tests/test_apps.py | 246 / 0 / 0 | 246 / 0 / 0 | PASS |
| tests/test_contracts.py | 1 / 2 / 0 | 1 / 2 / 0 | FAIL/BLOCKED |
| tests/test_demo.py | 1 / 0 / 0 | 1 / 0 / 0 | PASS |
| tests/test_dex_strings.py | 149 / 0 / 0 | 149 / 0 / 0 | PASS |
| tests/test_double_label.py | 1 / 0 / 0 | 1 / 0 / 0 | PASS |
| tests/test_fold.py | 1 / 0 / 0 | 1 / 0 / 0 | PASS |
| tests/test_gambling.py | 1 / 0 / 0 | 1 / 0 / 0 | PASS |
| tests/test_gambling_content.py | 32 / 0 / 0 | 32 / 0 / 0 | PASS |
| tests/test_intake.py | 1 / 0 / 0 | 1 / 0 / 0 | PASS |
| tests/test_intake_fresh.py | 8 / 0 / 20 | 8 / 0 / 20 | FAIL/BLOCKED |
| tests/test_intake_screens.py | 1 / 0 / 0 | 1 / 0 / 0 | PASS |
| tests/test_invest_rules.py | 0 / 1 / 0 | 0 / 1 / 0 | FAIL/BLOCKED |
| tests/test_kaggle_relabel_prep_v1.py | 37 / 0 / 0 | 37 / 0 / 0 | PASS |
| tests/test_lang.py | 0 / 1 / 0 | 0 / 1 / 0 | FAIL/BLOCKED |
| tests/test_links_live.py | 0 / 1 / 0 | 0 / 1 / 0 | FAIL/BLOCKED |
| tests/test_loso.py | 0 / 1 / 0 | 0 / 1 / 0 | FAIL/BLOCKED |
| tests/test_masks.py | 0 / 1 / 0 | 0 / 1 / 0 | FAIL/BLOCKED |
| tests/test_ocr.py | 1 / 0 / 0 | 1 / 0 / 0 | PASS |
| tests/test_payments.py | 59 / 0 / 0 | 59 / 0 / 0 | PASS |
| tests/test_pool_relabel_delta.py | 0 / 0 / 23 | 0 / 0 / 23 | FAIL/BLOCKED |
| tests/test_prereg_amendment.py | 2 / 0 / 0 | 2 / 0 / 0 | PASS |
| tests/test_prereg_amendment_2.py | 5 / 1 / 0 | 5 / 1 / 0 | FAIL/BLOCKED |
| tests/test_prereg_amendment_3.py | 2 / 0 / 0 | 2 / 0 / 0 | PASS |
| tests/test_qr.py | 28 / 7 / 0 | 28 / 7 / 0 | FAIL/BLOCKED |
| tests/test_real_intake.py | 0 / 1 / 0 | 0 / 1 / 0 | FAIL/BLOCKED |
| tests/test_relabel_retrain.py | 9 / 0 / 0 | 9 / 0 / 0 | PASS |
| tests/test_review_modes.py | 19 / 0 / 16 | 19 / 0 / 16 | FAIL/BLOCKED |
| tests/test_review_pool.py | 21 / 0 / 39 | 21 / 0 / 39 | FAIL/BLOCKED |
| tests/test_risk.py | 0 / 1 / 0 | 0 / 1 / 0 | FAIL/BLOCKED |
| tests/test_score_pool_muril_relabel_v1.py | 55 / 1 / 0 | 55 / 1 / 0 | FAIL/BLOCKED |
| tests/test_sender.py | 1 / 0 / 0 | 1 / 0 / 0 | PASS |
| tests/test_shortcut_checks.py | 1 / 0 / 0 | 1 / 0 / 0 | PASS |
| tests/test_sms_v2_a3.py | 31 / 0 / 0 | 31 / 0 / 0 | PASS |
| tests/test_sms_v2_cv.py | 79 / 1 / 0 | 79 / 1 / 0 | FAIL/BLOCKED |
| tests/test_sms_v2_f1_loan.py | 108 / 0 / 0 | 108 / 0 / 0 | PASS |
| tests/test_splits_v3_b0b.py | 0 / 1 / 0 | 0 / 1 / 0 | FAIL/BLOCKED |
| tests/test_tricky_inputs.py | 1 / 0 / 0 | 1 / 0 / 0 | PASS |

Test-pattern files with no collected pytest cases: none.

### Every failing or erroring case

All rows below apply to both heads. Original error messages are summarized without private message content.

| Test node | Phase | Error / interpretation |
| --- | --- | --- |
| tests/test_contracts.py::test_contract_v6 | call | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_contracts.py::test_contracts | call | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_masking_name_holdback_review_and_counts_only | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_name_review_drop_and_ok_are_preserved[DROP] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_name_review_drop_and_ok_are_preserved[ok] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_terminal_name_review_and_resume | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_grouping_cap_received_only_overlap_flags_keep_rows | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_sampling_deterministic_probabilities_and_unselected_retained | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_protected_inputs_and_outputs_refused_before_metadata[kw0] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_protected_inputs_and_outputs_refused_before_metadata[kw1] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_protected_inputs_and_outputs_refused_before_metadata[kw2] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_protected_inputs_and_outputs_refused_before_metadata[kw3] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_protected_inputs_and_outputs_refused_before_metadata[kw4] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_symlink_input_is_not_followed_or_opened | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_directories_created_with_private_permissions | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_public_and_private_output_paths_are_constrained | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_sample_guard_refuses_partial_with_nothing_written | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_sample_guard_complete_and_existing_manifest_unchanged | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_sample_guard_refuses_incomplete_variant_coverage | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_fresh_cli_blind_selected_only_separate_labels_and_agreement | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_fresh_snapshot_cannot_change_after_labelling | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_intake_fresh.py::test_requires_operator_confirmation_without_reading_private_data | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_invest_rules.py::test_invest_rules | call | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_lang.py::test_lang | call | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_links_live.py::test_links_live | call | AssertionError: expected live flags R7/R9 absent; “Not checked (live checks are off)”. Mocked configuration check passed separately. |
| tests/test_loso.py::test_loso | call | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. Guard also refused repository mutation via a temporary symlink. |
| tests/test_masks.py::test_masks | call | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_amendment_required_before_any_input_or_output | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_totals_overrides_strata_cross_tabs_and_fingerprints | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_cli_writes_only_counts_no_text_no_row_files_and_changes_no_inputs | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_optional_files_absent_missing_tags_are_not_inferred | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_mixed_variants_keep_row_answers_and_explicit_conservative_group_rule | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_baseline_coverage_alignment_and_errors_are_private[missing] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_baseline_coverage_alignment_and_errors_are_private[duplicate] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_baseline_coverage_alignment_and_errors_are_private[bad_status] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_baseline_coverage_alignment_and_errors_are_private[bad_label] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_baseline_coverage_alignment_and_errors_are_private[bad_group] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_baseline_coverage_alignment_and_errors_are_private[bad_level] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_wrong_snapshot_or_membership_is_refused[labels] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_wrong_snapshot_or_membership_is_refused[adjudicated] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_wrong_snapshot_or_membership_is_refused[gambling] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_partial_adjudication_overrides_only_covered_rows | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_incomplete_prajval_refused | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_protected_paths_checked_before_cohort_reads[pool] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_protected_paths_checked_before_cohort_reads[scored] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_protected_paths_checked_before_cohort_reads[labels] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_protected_paths_checked_before_cohort_reads[adjudicated] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_protected_paths_checked_before_cohort_reads[gambling] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_symlinks_for_optional_inputs_and_report_are_refused | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_pool_relabel_delta.py::test_zero_denominators_are_na_and_wilson_boundary_values | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_prereg_amendment_2.py::test_adjudication_template_is_empty_and_contains_no_fixture_message_text | call | AssertionError: committed adjudication record differs from the expected empty template; stale test. |
| tests/test_qr.py::test_decoder[PNG-0] | call | shield.qr.reader.QrError: The image could not be read.; isolated local-process-permission run passed. |
| tests/test_qr.py::test_decoder[JPEG-90] | call | shield.qr.reader.QrError: The image could not be read.; isolated local-process-permission run passed. |
| tests/test_qr.py::test_decoder[WEBP-180] | call | shield.qr.reader.QrError: The image could not be read.; isolated local-process-permission run passed. |
| tests/test_qr.py::test_multiple_and_coverage | call | shield.qr.reader.QrError: The image could not be read.; isolated local-process-permission run passed. |
| tests/test_qr.py::test_bad_images_and_size | call | AssertionError: Regex pattern did not match.; Expected regex: '12 megapixels'; isolated local-process-permission run passed. |
| tests/test_qr.py::test_worker_timeout_and_memory | call | AssertionError: assert 'unreadable' == 'memory'; ; isolated local-process-permission run passed. |
| tests/test_qr.py::test_api_offline_and_no_logs | call | AssertionError: {"detail":"The image could not be read."}; assert 422 == 200; isolated local-process-permission run passed. |
| tests/test_real_intake.py::test_real_intake | call | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. R8/R9 also refused eval_real.py execution. |
| tests/test_review_modes.py::test_revisit_only_requested_is_blind_and_append_only | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_modes.py::test_revisit_unsure_latest_per_variant_and_union | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_modes.py::test_bad_revisit_ids_refused_without_creating_labels[99999] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_modes.py::test_bad_revisit_ids_refused_without_creating_labels[-1] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_modes.py::test_bad_revisit_ids_refused_without_creating_labels[] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_modes.py::test_bad_revisit_ids_refused_without_creating_labels[0,] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_modes.py::test_bad_revisit_ids_refused_without_creating_labels[0,private] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_modes.py::test_bad_revisit_ids_refused_without_creating_labels[0 1] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_modes.py::test_bad_revisit_ids_refused_without_creating_labels[0,,1] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_modes.py::test_adjudicated_revisit_and_back_append_without_revealing | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_modes.py::test_modes_refuse_fresh_and_second_before_loading[mode0] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_modes.py::test_modes_refuse_fresh_and_second_before_loading[mode1] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_modes.py::test_modes_refuse_fresh_and_second_before_loading[mode2] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_modes.py::test_gambling_candidates_latest_deterministic_and_all_other | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_modes.py::test_gambling_cli_separate_append_only_resumes_and_labels_unchanged | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_modes.py::test_gambling_path_guards_and_invalid_log | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_append_correction_keeps_previous_bytes | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_quit_and_resume_next_unreviewed | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_back_is_a_blind_append_only_correction | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_variants_are_saved_individually_and_group_correction_overrides | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_quit_mid_variant_discards_whole_unsaved_batch | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_eof_and_invalid_keys | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_aliases_save_identical_records[1-q-f-s] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_aliases_save_identical_records[1-w-f-p] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_aliases_save_identical_records[2-q-n-s] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_aliases_save_identical_records[2-w-n-p] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_aliases_save_identical_records[ 1 - Q -F-S] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_aliases_save_identical_records[ 2 - W -N-P] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_x_quits_at_each_prompt_without_saving_partial_answers[keys0] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_x_quits_at_each_prompt_without_saving_partial_answers[keys1] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_x_quits_at_each_prompt_without_saving_partial_answers[keys2] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_x_quits_at_each_prompt_without_saving_partial_answers[keys3] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_x_quits_at_each_prompt_without_saving_partial_answers[keys4] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_x_quits_at_each_prompt_without_saving_partial_answers[keys5] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_q_is_invalid_at_fraud_prompt_and_service_at_purpose_prompt | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_aliases_work_in_variant_loop | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_interruptions_still_pause_without_saving[keys0-EOFError] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_interruptions_still_pause_without_saving[keys0-KeyboardInterrupt] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_interruptions_still_pause_without_saving[keys1-EOFError] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_interruptions_still_pause_without_saving[keys1-KeyboardInterrupt] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_interruptions_still_pause_without_saving[keys2-EOFError] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_interruptions_still_pause_without_saving[keys2-KeyboardInterrupt] | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_old_format_log_resumes_without_rewriting | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_second_sample_deterministic_stratified_and_enriched | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_sample_small_pool_and_scarce_categories | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_sample_is_frozen_after_first_reviewer_corrections | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_session_freezes_inputs_and_sample_option | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_timing_after_thirty_unique_groups | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_symlinks_and_output_escape_are_refused | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_incomplete_or_malformed_log_fails_without_rewrite | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_agreement_known_kappas_latest_wins_and_no_text | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_agreement_variants_receive_equal_total_group_weight | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_agreement_excludes_incomplete_groups_and_handles_na | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_agreement_rejects_same_reviewer_and_different_snapshot | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_review_pool.py::test_cli_uses_only_synthetic_overrides_and_sanitizes_errors | setup | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_risk.py::test_risk | call | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |
| tests/test_score_pool_muril_relabel_v1.py::test_import_does_not_import_old_entrypoints | call | AssertionError: forbidden-module set intersects sys.modules after earlier suite imports; isolated run passed. |
| tests/test_sms_v2_cv.py::test_guard_redirects_real_dependency_imports_and_temporary_writes | call | PermissionError: READINESS GUARD: eval_real execution denied; conservative argument-string false positive, corrected harness diagnostic passed. |
| tests/test_splits_v3_b0b.py::test_splits_v3_b0b | call | PermissionError: READINESS GUARD: repository data access denied; test blocked by task boundary. |

### Explicit exclusions

- `tests/test_prereg_amendment_2.py::test_reminder_is_first_output_in_every_mode[review]` — excluded by rule.
- `tests/test_prereg_amendment_2.py::test_reminder_is_first_output_in_every_mode[second]` — excluded by rule.
- `tests/test_prereg_amendment_2.py::test_reminder_is_first_output_in_every_mode[revisit]` — excluded by rule.
- `tests/test_prereg_amendment_2.py::test_reminder_is_first_output_in_every_mode[revisit-unsure]` — excluded by rule.
- `tests/test_prereg_amendment_2.py::test_reminder_is_first_output_in_every_mode[tag-gambling]` — excluded by rule.
- `tests/test_prereg_amendment_2.py::test_reminder_is_first_output_in_every_mode[fresh]` — excluded by rule.

## Fourteen synthetic demo messages

Both standalone lock checks exited 0: set hash, all 14 locked verdicts and the PIN-rule evidence check passed. Intent-level success is 13/14 MuRIL, 14/14 baseline. A regression lock passing does not erase MuRIL’s known g03 false alarm.

| ID | Intended outcome | MuRIL locked = actual | Baseline locked = actual | Intended outcome met |
| --- | --- | --- | --- | --- |
| d01 | Suspicious or Likely scam | likely_scam | likely_scam | Both |
| d02 | Suspicious or Likely scam | likely_scam | likely_scam | Both |
| d03 | Suspicious or Likely scam | likely_scam | likely_scam | Both |
| d04 | Suspicious or Likely scam | likely_scam | likely_scam | Both |
| d05 | Suspicious or Likely scam | likely_scam | likely_scam | Both |
| d06 | Suspicious or Likely scam | likely_scam | likely_scam | Both |
| d07 | Suspicious or Likely scam | likely_scam | likely_scam | Both |
| d08 | Suspicious or Likely scam | likely_scam | likely_scam | Both |
| d09 | Suspicious or Likely scam | suspicious | suspicious | Both |
| d10 | Suspicious or Likely scam | likely_scam | likely_scam | Both |
| g01 | No warning signs | no_warning_signs | no_warning_signs | Both |
| g02 | No warning signs | no_warning_signs | no_warning_signs | Both |
| g03 | No warning signs | suspicious | no_warning_signs | Baseline only; MuRIL known miss |
| g04 | No warning signs | no_warning_signs | no_warning_signs | Both |

## Real local API browser workflows

MuRIL API, 1440×1000 viewport, reduced motion, synthetic inputs only. Every workflow returned HTTP 200 and zero captured console/page errors. Screenshot performs real local OCR and then /api/check; API responses were not mocked.

| Workflow | Source fixture | Rendered outcome | Result | Screenshot |
| --- | --- | --- | --- | --- |
| message | docs/demo/demo_set.json d02 | Likely scam | PASS | [PNG](demo_readiness_shots/message.png) |
| link | d02 link | Likely scam | PASS | [PNG](demo_readiness_shots/link.png) |
| payment | docs/demo/demo_set.json d03 | Likely scam | PASS | [PNG](demo_readiness_shots/payment.png) |
| qr | frontend/e2e/qr.mjs paid | Cannot verify; ₹500 decoded; recipient identity not verified | PASS | [PNG](demo_readiness_shots/qr.png) |
| app | scripts/make_demo_apk.py synthetic-loan.apk | Likely scam | PASS | [PNG](demo_readiness_shots/app.png) |
| screenshot | rendered synthetic d02 | Likely scam | PASS | [PNG](demo_readiness_shots/screenshot.png) |

## Frontend checks

Screenshot fidelity caveat: the generated synthetic image wraps the original host after `sbi-kyc-`. The OCR API returned `sbi-kyc-\nupdate.top/login`, and the result panel interpreted `update.top/login`. The workflow passes the requested upload/OCR/verdict smoke check, but it does not preserve this wrapped URL. Review and correct extracted text before a demo check. This was confirmed with an additional local POST /api/ocr of the same generated image; no URL was visited.

- Production build: PASS, exit 0. Vite reported a chunk larger than 500 kB; no build error.
- Vitest: PASS, 776 tests, exit 0, 3.61 s.
- API readiness: 8.452 s to HTTP 200 /api/health during the measured permitted launch. An earlier sandbox launch loaded models but could not bind. This is one local warm-start observation, not a cold-start benchmark.

### Existing Playwright scripts

Each script first exited 1 on a sandbox localhost EPERM. The table records the permitted repeat against the current production build. External page requests remained blocked by the temporary Playwright preload.

| Script | Exit | Time | Result |
| --- | --- | --- | --- |
| apps.mjs | 0 | 132.66 s | PASS |
| axe.mjs | 0 | 195.63 s | PASS |
| contrast.mjs | 0 | 239.97 s | PASS |
| fonts.mjs | 0 | 9.62 s | PASS |
| overlap.mjs | 0 | 34.82 s | PASS |
| phoneshots.mjs | 0 | 6.09 s | PASS |
| qr.mjs | 0 | 6.86 s | PASS |
| switch.mjs | 1 | 184.99 s | FAIL |
| tabs.mjs | 0 | 251.69 s | PASS |
| theme.mjs | 0 | 14.53 s | PASS |

#### apps.mjs

```text
ok light 390px apk-options
ok light 390px apk-details
1019 App assertions passed; 112 actual App screenshots in /private/tmp/scam-shield-app-browser-t9QQZl
```

#### axe.mjs

```text
      incomplete li: bgOverlap

132 audits, 0 violation(s), legacy contrast plus full App WCAG/best-practice audits
```

#### contrast.mjs

```text
ok   light 1440px app:apk-details: 72 text elements, lowest 4.87:1

2956/2956 text elements meet WCAG AA
```

#### fonts.mjs

```text

no font CDN and no third-party request: ok
ROWS [{"w":390,"flow":"home","files":4,"kb":"89.9"},{"w":390,"flow":"result","files":8,"kb":"185.8"},{"w":390,"flow":"hindi","files":5,"kb":"139.1"},{"w":390,"flow":"kannada","files":5,"kb":"117.0"},{"w":1440,"flow":"home","files":4,"kb":"89.9"},{"w":1440,"flow":"result","files":8,"kb":"185.8"},{"w":1440,"flow":"hindi","files":5,"kb":"139.1"},{"w":1440,"flow":"kannada","files":5,"kb":"117.0"}]
```

#### overlap.mjs

```text
ok   light 1440x900 invest-vip-group-tips

56/56 theme x viewport x case runs without a layout problem
```

#### phoneshots.mjs

```text
/private/tmp/scam-demo-readiness/phone-shots/readiness_likely_kn_light_390x844.png page height 1620
/private/tmp/scam-demo-readiness/phone-shots/readiness_likely_dark_390x844.png page height 1620
/private/tmp/scam-demo-readiness/phone-shots/readiness_likely_kn_dark_390x844.png page height 1620
```

#### qr.mjs

```text
QR upload/paste/drop, six result cases, keyboard, offline, layout, axe: dark 390
QR upload/paste/drop, six result cases, keyboard, offline, layout, axe: dark 1440
24 QR browser scenarios passed
```

#### switch.mjs

All four failure messages:

```text
FAIL S2 comet 1280x800 run 1: frame time avg 24.5 ms, p95 109.4 ms  target avg <= 17, p95 <= 25
FAIL S9 comet 1280x800 run 1, real time: the globe moved in 103 frames, longest gap 242.8 ms, spin 26.29 mrad/s  
FAIL S2 hole 1280x800 run 1: frame time avg 19.2 ms, p95 17.5 ms  target avg <= 17, p95 <= 25
FAIL S9 hole 1280x800 run 1, real time: the globe moved in 141 frames, longest gap 159.7 ms, spin 31.66 mrad/s  
```

```text
ok   S13 hole 1280x800 at 74.5%: chips (0 light, 22258 dark px) as on the still page: 0.00% over 4/255, max 2/255
ok   S3 comet 390x844 at 24.7%: the edge agrees with the clip, 100.00% of the globe's pixels, 100.00% of the rest
ok   S13 comet 390x844 at 24.7%: hero (10658 light, 19650 dark px) as on the still page: 0.00% over 4/255, max 0/255; dark band by the edge 749 px, max 0/255
ok   S13 comet 390x844 at 24.7%: box (0 light, 113202 dark px) as on the still page: 0.00% over 4/255, max 2/255
ok   S13 comet 390x844 at 24.7%: chips (0 light, 27924 dark px) as on the still page: 0.00% over 4/255, max 2/255
ok   S3 comet 390x844 at 50.0%: the edge agrees with the clip, 100.00% of the globe's pixels, 100.00% of the rest
ok   S3 comet 390x844 at 50%: cone opens 34.2 deg (fit rms 1.4 px, 52 edge points)
ok   S13 comet 390x844 at 50.0%: hero (28419 light, 1873 dark px) as on the still page: 0.00% over 4/255, max 0/255; dark band by the edge 756 px, max 0/255
ok   S13 comet 390x844 at 50.0%: box (100898 light, 8425 dark px) as on the still page: 0.00% over 4/255, max 2/255; dark band by the edge 1677 px, max 29/255
ok   S13 comet 390x844 at 50.0%: chips (466 light, 26289 dark px) as on the still page: 0.00% over 4/255, max 2/255; dark band by the edge 712 px, max 20/255
ok   S3 comet 390x844 at 74.7%: the edge agrees with the clip, 100.00% of the globe's pixels, 100.00% of the rest
ok   S13 comet 390x844 at 74.7%: hero (31806 light, 0 dark px) as on the still page: 0.00% over 4/255, max 0/255
ok   S13 comet 390x844 at 74.7%: box (113202 light, 0 dark px) as on the still page: 0.00% over 4/255, max 1/255
ok   S13 comet 390x844 at 74.7%: chips (27924 light, 0 dark px) as on the still page: 0.00% over 4/255, max 2/255
ok   S3 hole 390x844 at 24.6%: the edge agrees with the clip, 100.00% of the globe's pixels, 100.00% of the rest
ok   S13 hole 390x844 at 24.6%: hero (31806 light, 0 dark px) as on the still page: 0.00% over 4/255, max 0/255
ok   S13 hole 390x844 at 24.6%: box (113202 light, 0 dark px) as on the still page: 0.00% over 4/255, max 0/255
ok   S13 hole 390x844 at 24.6%: chips (27924 light, 0 dark px) as on the still page: 0.00% over 4/255, max 1/255
ok   S3 hole 390x844 at 49.8%: the edge agrees with the clip, 100.00% of the globe's pixels, 100.00% of the rest
ok   S13 hole 390x844 at 49.8%: hero (31806 light, 0 dark px) as on the still page: 0.00% over 4/255, max 0/255
ok   S13 hole 390x844 at 49.8%: box (113202 light, 0 dark px) as on the still page: 0.00% over 4/255, max 0/255
ok   S13 hole 390x844 at 49.8%: chips (23080 light, 2236 dark px) as on the still page: 0.00% over 4/255, max 2/255; dark band by the edge 1133 px, max 30/255
ok   S3 hole 390x844 at 74.5%: the edge agrees with the clip, 100.00% of the globe's pixels, 100.00% of the rest
ok   S13 hole 390x844 at 74.5%: hero (28784 light, 1489 dark px) as on the still page: 0.00% over 4/255, max 0/255; dark band by the edge 761 px, max 0/255
ok   S13 hole 390x844 at 74.5%: box (602 light, 108977 dark px) as on the still page: 0.00% over 4/255, max 2/255; dark band by the edge 2185 px, max 22/255
ok   S13 hole 390x844 at 74.5%: chips (0 light, 27924 dark px) as on the still page: 0.00% over 4/255, max 2/255
ok   S9 comet 1280x800: spin -10%..0% 35.00, 0%..25% 35.00, 25%..50% 35.00, 50%..75% 35.00, 75%..100% 35.00, 100%..+10% 35.00 mrad/s (normal 35)
ok   S11 comet 1280x800: no arc starts during the switch (9 in flight at its start)
ok   S11 comet 1280x800: every arc in flight moves between the 0/25/50/75% frames (9 arc-intervals; still flying across 0-25 / 25-50 / 50-75 %: 6 / 2 / 1)
ok   S11 comet 1280x800: in flight at 1.500-1.500 x the normal speed (9 samples)
ok   S11 comet 1280x800: each lands once, when 1.5 x predicts (9 timed): one ripple, one hit, one footer line (12 lines for 12 hits)
ok   S12 comet 1280x800: arcs start again 359 ms after the switch ends
ok   S9 hole 1280x800: spin -10%..0% 35.00, 0%..25% 35.00, 25%..50% 35.00, 50%..75% 35.00, 75%..100% 35.00, 100%..+10% 35.00 mrad/s (normal 35)
ok   S11 hole 1280x800: no arc starts during the switch (9 in flight at its start)
ok   S11 hole 1280x800: every arc in flight moves between the 0/25/50/75% frames (7 arc-intervals; still flying across 0-25 / 25-50 / 50-75 %: 5 / 2 / 0)
ok   S11 hole 1280x800: in flight at 1.500-1.500 x the normal speed (7 samples)
ok   S11 hole 1280x800: each lands once, when 1.5 x predicts (9 timed): one ripple, one hit, one footer line (13 lines for 13 hits)
ok   S12 hole 1280x800: arcs start again 151 ms after the switch ends
ok   S9 comet 390x844: spin -10%..0% 35.00, 0%..25% 35.00, 25%..50% 35.00, 50%..75% 35.00, 75%..100% 35.00, 100%..+10% 35.00 mrad/s (normal 35)
ok   S11 comet 390x844: no arc starts during the switch (9 in flight at its start)
ok   S11 comet 390x844: every arc in flight moves between the 0/25/50/75% frames (8 arc-intervals; still flying across 0-25 / 25-50 / 50-75 %: 6 / 2 / 0)
ok   S11 comet 390x844: in flight at 1.500-1.500 x the normal speed (8 samples)
ok   S11 comet 390x844: each lands once, when 1.5 x predicts (9 timed): one ripple, one hit, one footer line (12 lines for 12 hits)
ok   S12 comet 390x844: arcs start again 359 ms after the switch ends
ok   S9 hole 390x844: spin -10%..0% 35.00, 0%..25% 35.00, 25%..50% 35.00, 50%..75% 35.00, 75%..100% 35.00, 100%..+10% 35.00 mrad/s (normal 35)
ok   S11 hole 390x844: no arc starts during the switch (9 in flight at its start)
ok   S11 hole 390x844: every arc in flight moves between the 0/25/50/75% frames (6 arc-intervals; still flying across 0-25 / 25-50 / 50-75 %: 4 / 2 / 0)
ok   S11 hole 390x844: in flight at 1.500-1.500 x the normal speed (6 samples)
ok   S11 hole 390x844: each lands once, when 1.5 x predicts (9 timed): one ripple, one hit, one footer line (13 lines for 13 hits)
ok   S12 hole 390x844: arcs start again 151 ms after the switch ends
ok   S10 comet: a 120 px drag at 40% turns the globe 0.600 rad (want 0.600), it keeps turning (0.0166 rad in 2 frames), 1127 globe pixels change; ends in light
ok   S10 hole: a 120 px drag at 40% turns the globe 0.600 rad (want 0.600), it keeps turning (0.0166 rad in 2 frames), 1471 globe pixels change; ends in dark
ok   S4 double click + clicks mid-animation: one switch, ends light
ok   S5 comet: hidden mid-animation -> ended after 7 ms in light, nothing left
ok   S12 comet: arcs start again 223 ms after the tab is back
ok   S6 comet: resize mid-animation -> ended after 21 ms in light, nothing left
ok   S7 comet after a resize: same as a fresh light page
ok   S5 hole: hidden mid-animation -> ended after 6 ms in dark, nothing left
ok   S12 hole: arcs start again 233 ms after the tab is back
ok   S6 hole: resize mid-animation -> ended after 21 ms in dark, nothing left
ok   S7 hole after a resize: same as a fresh dark page
ok   S12 instant switch (no View Transitions): light at once, arcs start 351 ms after
ok   S8 no console error or warning, no page error, no request outside the page

145/149 switch checks pass
```

#### tabs.mjs

```text
ok   A15 self-check light 1440 rejects extra errors, 500s and excess 422s

628/628 checks passed
```

#### theme.mjs

```text
ok   T6 the globe repaints in the other theme

26/26 theme checks pass
```

## Internet dependencies and limits

- The demonstrated message, offline-link, payment, QR, APK static-analysis and screenshot/OCR workflows completed without internet. They require the already installed model files, lookup assets, local fonts, Tesseract and OCR language packs.
- Live RDAP/DNS/other link enrichment, user-triggered short-link expansion, and optional VirusTotal hash reputation require network. They were disabled or never requested. No message destination or short link was opened.
- run.sh normally refreshes stale link lists; it was not used. Start with --skip-update for an offline rehearsal or use the direct guarded launch commands below.
- Browser scripts using fixture responses establish UI behavior, not backend accuracy. Axe “incomplete” findings are not passed accessibility claims; the separate pixel-contrast script addresses additional contrast checks.
- QR identifies decoded contents and explicitly does not verify the recipient. The synthetic APK files are non-installable ZIPs; success is static parsing/checking only.
- The demo guide is stale: it still includes statements that MuRIL is not deployed and real-world accuracy has not been measured. This task neither edits the guide nor repeats any private evaluation.

## Exact verification commands

All paths below are local. Temporary harnesses/logs are under `/private/tmp/scam-demo-readiness`. Repository working directory is `/Users/kiyo/scam-project` unless stated otherwise.

```bash
PYTHONPATH=/private/tmp/scam-demo-readiness READINESS_RUN=muril HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 SHIELD_TEXT_HEAD=muril SHIELD_LIVE_CHECKS=0 SHIELD_HASH_LOOKUP_ENABLED=0 SHIELD_HASH_LIVE_APPROVED=0 .venv/bin/python -m pytest -q tests -p no:cacheprovider -p readiness_plugin --deselect=tests/test_prereg_amendment_2.py::test_reminder_is_first_output_in_every_mode
PYTHONPATH=/private/tmp/scam-demo-readiness READINESS_RUN=baseline HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 SHIELD_TEXT_HEAD=baseline SHIELD_LIVE_CHECKS=0 SHIELD_HASH_LOOKUP_ENABLED=0 SHIELD_HASH_LIVE_APPROVED=0 .venv/bin/python -m pytest -q tests -p no:cacheprovider -p readiness_plugin --deselect=tests/test_prereg_amendment_2.py::test_reminder_is_first_output_in_every_mode
```

The report plugin records outcomes only and does not modify collection or assertions; the six exclusions are specified explicitly above. The audit guard is loaded by sitecustomize through PYTHONPATH. Pytest cache and bytecode writes are disabled.

```bash
PYTHONPATH=/private/tmp/scam-demo-readiness HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 SHIELD_TEXT_HEAD=muril SHIELD_LIVE_CHECKS=0 SHIELD_HASH_LOOKUP_ENABLED=0 .venv/bin/python tests/test_demo.py
PYTHONPATH=/private/tmp/scam-demo-readiness HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 SHIELD_TEXT_HEAD=baseline SHIELD_LIVE_CHECKS=0 SHIELD_HASH_LOOKUP_ENABLED=0 .venv/bin/python tests/test_demo.py
PYTHONPATH=/private/tmp/scam-demo-readiness READINESS_RUN=focused-muril HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 SHIELD_TEXT_HEAD=muril SHIELD_LIVE_CHECKS=1 SHIELD_HASH_LOOKUP_ENABLED=0 .venv/bin/python -m pytest -q -p no:cacheprovider -p readiness_plugin tests/test_qr.py tests/test_links_live.py tests/test_score_pool_muril_relabel_v1.py::test_import_does_not_import_old_entrypoints
PYTHONPATH=/private/tmp/scam-demo-readiness READINESS_RUN=focused-baseline HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 SHIELD_TEXT_HEAD=baseline SHIELD_LIVE_CHECKS=1 SHIELD_HASH_LOOKUP_ENABLED=0 .venv/bin/python -m pytest -q -p no:cacheprovider -p readiness_plugin tests/test_qr.py tests/test_links_live.py tests/test_score_pool_muril_relabel_v1.py::test_import_does_not_import_old_entrypoints
PYTHONPATH=/private/tmp/scam-demo-readiness READINESS_RUN=guard-focused HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 SHIELD_TEXT_HEAD=muril SHIELD_LIVE_CHECKS=0 .venv/bin/python -m pytest -q -p no:cacheprovider -p readiness_plugin tests/test_sms_v2_cv.py::test_guard_redirects_real_dependency_imports_and_temporary_writes
```

Frontend build and unit tests, cwd `/Users/kiyo/scam-project/frontend`:

```bash
npm run build
npm test
```

App lifecycle command: `.venv/bin/python /private/tmp/scam-demo-readiness/serve.py`. The wrapper refused occupied ports, measured health readiness and starts exactly these two children:

```bash
PYTHONPATH=/private/tmp/scam-demo-readiness HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 SHIELD_TEXT_HEAD=muril SHIELD_LIVE_CHECKS=0 SHIELD_HASH_LOOKUP_ENABLED=0 SHIELD_HASH_LIVE_APPROVED=0 .venv/bin/python -m uvicorn shield.api.main:app --host 127.0.0.1 --port 8000 --no-access-log
# frontend working directory, same environment:
node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5173 --strictPort
```

Browser suite runner: `.venv/bin/python /private/tmp/scam-demo-readiness/run-e2e.py`. Each command below ran in frontend with a 600-second safety timeout; unchanged scripts ran sequentially.

```bash
node --import /private/tmp/scam-demo-readiness/browser-guard.mjs e2e/apps.mjs --out /private/tmp/scam-demo-readiness/app-shots
node --import /private/tmp/scam-demo-readiness/browser-guard.mjs e2e/axe.mjs
node --import /private/tmp/scam-demo-readiness/browser-guard.mjs e2e/contrast.mjs
node --import /private/tmp/scam-demo-readiness/browser-guard.mjs e2e/fonts.mjs
node --import /private/tmp/scam-demo-readiness/browser-guard.mjs e2e/overlap.mjs
node --import /private/tmp/scam-demo-readiness/browser-guard.mjs e2e/phoneshots.mjs /private/tmp/scam-demo-readiness/phone-shots readiness
node --import /private/tmp/scam-demo-readiness/browser-guard.mjs e2e/qr.mjs
node --import /private/tmp/scam-demo-readiness/browser-guard.mjs e2e/switch.mjs
node --import /private/tmp/scam-demo-readiness/browser-guard.mjs e2e/tabs.mjs
node --import /private/tmp/scam-demo-readiness/browser-guard.mjs e2e/theme.mjs
```

`apps.mjs` does not consume --out; it selected its own /private/tmp screenshot directory, recorded in its log.

Additional real-API flows and fixture preparation:

```bash
PYTHONPATH=/private/tmp/scam-demo-readiness PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/make_demo_apk.py --out /private/tmp/scam-demo-readiness/apks
PYTHONPATH=/private/tmp/scam-demo-readiness .venv/bin/python /private/tmp/scam-demo-readiness/make-images.py
node --import /private/tmp/scam-demo-readiness/browser-guard.mjs /private/tmp/scam-demo-readiness/manual.mjs
```

## Working tree and shutdown

Pre-existing status (untouched):

```text
 M frontend/CLAUDE.md
 M frontend/e2e/qr.mjs
 M frontend/src/components/QrCheck.tsx
 M frontend/src/components/Result.tsx
 M frontend/src/lib/__fixtures__/payments.json
 M frontend/src/styles/qr.css
 M src/shield/api/main.py
 M src/shield/qr/payload.py
 M src/shield/transactions/CLAUDE.md
 M tests/test_qr.py
?? .codex/
?? .hallmark/
?? "Claude outputs/"
?? "codex skill.md"
?? docs/qr_checks.md
```

New deliverables only: reports/demo_readiness_2026-11-11.md and six PNGs under reports/demo_readiness_shots/. The frontend generated ignored build/cache files. No source/test fixes or commits were made.

Shutdown verification: the task-owned launcher (72964), API (72965), and frontend (72987) are no longer running. Browser preview ports 4178/4179/4180/4183/4187 are closed. Ports 8000 and 5173 now belong to a separate later launch (PIDs 90516 and 90538, started 10:17:48); its frontend uses --host 0.0.0.0 rather than this task’s loopback launch. These replacement processes were left untouched. No task-owned servers remain.

Final git status:

```text
 M frontend/CLAUDE.md
 M frontend/e2e/qr.mjs
 M frontend/src/components/QrCheck.tsx
 M frontend/src/components/Result.tsx
 M frontend/src/lib/__fixtures__/payments.json
 M frontend/src/styles/qr.css
 M src/shield/api/main.py
 M src/shield/qr/payload.py
 M src/shield/transactions/CLAUDE.md
 M tests/test_qr.py
?? .codex/
?? .hallmark/
?? "Claude outputs/"
?? "codex skill.md"
?? docs/qr_checks.md
?? reports/demo_readiness_2026-11-11.md
?? reports/demo_readiness_shots/
```
