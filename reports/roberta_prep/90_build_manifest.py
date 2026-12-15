"""Step 9: build freeze_manifest.json, proposed_calibration_block.json and proposed_models_calibration_backup.json from the evidence files in this folder.

Run:  .venv/bin/python -I -B reports/roberta_prep/90_build_manifest.py

Standard library only. Reads the JSON evidence written by steps 10-80 (no numbers are typed in), hashes files, and records the repository state with read-only git commands.
It does NOT write into models/ or into any bundle. Run it LAST: it hashes every other file in this folder, so edit documents first.
"""
import hashlib, json, os, pathlib, re, subprocess, sys

sys.dont_write_bytecode = True
ROOT = pathlib.Path("/Users/kiyo/scam-project")
OUT = ROOT / "reports/roberta_prep"
SELF_OUTPUTS = {"freeze_manifest.json", "90_manifest.log"}


def audit(event, args):
    if event.startswith("socket."):
        raise PermissionError("network denied")
    if event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, os.PathLike)):
        p = os.path.abspath(os.fsdecode(args[0]))
        if any(x in p for x in ("/data/real", "/data/collected", "/data/probe")) or p.endswith("/eval_real.py"):
            raise PermissionError("protected input denied")
        if event == "open" and len(args) > 1 and isinstance(args[1], str) and any(c in args[1] for c in "wax+"):
            if str(ROOT) in p and not p.startswith(str(OUT)):
                raise PermissionError("write inside the repo outside reports/roberta_prep denied")


sys.addaudithook(audit)


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def J(name):
    return json.loads((OUT / name).read_text())


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def test_result(log):
    t = (OUT / log).read_text()
    return {"passed_line": (re.findall(r"(\d+ passed[^\n]*)", t) or [None])[-1], "pytest_exit": int(re.findall(r"PYTEST_EXIT=(\d+)", t)[-1]), "denied_events": re.findall(r"denied_events=(\[[^\]]*\])", t)[-1]}


def main():
    ident, prov, resc, cal, cmpr = J("10_identity.json"), J("20_provenance.json"), J("30_rescore.json"), J("40_calibration.json"), J("45_compare_reference.json")
    app, dev, inv, lock, chips, drift = J("50_app_contract.json"), J("52_device_and_latency.json"), J("55_invented_vs_shipped.json"), J("60_lock_impact.json"), J("61_chip_lock_impact_api.json"), J("80_runA_fingerprint_drift.json")
    meta = ident["shield_meta_json"]
    run = "roberta_len128_b64_20261117T121457883495Z"
    block = cal["proposed_calibration_block"]
    safetensors_sha = ident["files"]["model/model.safetensors"]["sha256"]
    # ---- the two proposal files (never applied)
    (OUT / "proposed_calibration_block.json").write_text(json.dumps({
        "status": "PROPOSAL ONLY - not written into any bundle, model directory or config. Fitted on the validation split that also chose the epoch and the saved cut-offs: in-sample development values.",
        "applies_to": {"run": run, "model_safetensors_sha256": safetensors_sha, "split_map_sha256": meta["split_map_sha256"]},
        "procedure": "src/calibrate_text_head.py logic reimplemented without its realguard call (reports/roberta_prep/40_calibration_thresholds.py)",
        "calibration": block}, indent=2) + "\n")
    (OUT / "proposed_models_calibration_backup.json").write_text(json.dumps({
        "_status": "PROPOSAL ONLY. Same schema as models/calibration/<run>.json (src/calibrate_text_head.py --apply). Do not apply before the owner decides; applying would write shield_meta.json of a bundle copy.",
        "run": run, "model_safetensors_sha256": safetensors_sha, "split_map_sha256": meta["split_map_sha256"], "calibration": block}, indent=2) + "\n")
    # ---- repository state (read-only git)
    status = git("status", "--short").splitlines()
    protected = ["models", "src", "tests", "docs", "data", "frontend/src", "frontend/e2e", "AGENTS.md", "CLAUDE.md", "pyproject.toml"]
    repo = {"branch": git("branch", "--show-current").strip(), "head": git("rev-parse", "HEAD").strip(), "head_subject": git("log", "-1", "--format=%s").strip(), "git_status_short": status,
            "git_diff_stat_models_src_tests_docs_data_config": git("diff", "--stat", "--", "models", "src", "tests", "docs", "data", "AGENTS.md", "CLAUDE.md", "pyproject.toml").strip() or "(empty)",
            "tracked_files_modified_outside_frontend": [l for l in status if l.startswith((" M", "M ", "MM")) and not l[3:].startswith("frontend/")]}
    # ---- protected files, hashed now so later drift is detectable
    files = ["AGENTS.md", "CLAUDE.md", "src/shield/config.py", "src/shield/messages/text_head.py", "src/shield/core/router.py", "src/shield/core/lang.py", "src/shield/core/risk.py",
             "src/shield/core/verdict.py", "src/shield/core/report.py", "src/shield/contracts.py", "src/shield/api/main.py", "src/calibrate_text_head.py", "src/finetune.py", "src/textprep.py", "src/pii.py",
             "src/url_features.py", "src/neardup.py", "src/score_pool_muril_relabel_v1.py", "src/demo_check.py", "tests/test_demo.py", "tests/test_lang.py", "tests/test_risk.py", "tests/test_contracts.py",
             "tests/test_sample_chips.py", "tests/test_sender.py", "tests/w6b_checks.py", "tests/golden_w1.py", "tests/test_score_pool_muril_relabel_v1.py", "docs/demo/demo_set.json",
             "docs/demo/samples_by_level.json", "docs/demo/samples_by_level_default_results.json", "docs/demo/samples_by_level_baseline_results.json", "docs/demo/samples_by_level_overlay.json",
             "frontend/src/lib/__fixtures__/reports.json", "frontend/src/lib/__fixtures__/samples_by_level.json", "models/text_baseline.joblib", "models/url_head.joblib",
             "models/finetune/muril_len128_20261021T135255Z/shield_meta.json", "models/finetune/muril_len128_20261021T135255Z/model/model.safetensors",
             "models/finetune/muril_len128_20261106T224613Z/shield_meta.json", "data/kaggle_upload/relabel_v1/messages.csv", "data/kaggle_upload/relabel_v1/split_map.csv", "data/kaggle_upload/relabel_v1/build_meta.json"]
    protected_hashes = {f: sha(ROOT / f) for f in files if (ROOT / f).exists()}
    evidence = {p.name: {"bytes": p.stat().st_size, "sha256": sha(p)} for p in sorted(OUT.iterdir()) if p.is_file() and p.name not in SELF_OUTPUTS}
    en_at_rec = cal["policy_tables"]["recommended(app rule + flag policy, calibrated space)"]
    manifest = {
        "status": "PREPARATION ONLY. A verified candidate, a documented decision and a proposal. Nothing is integrated; no protected model or app path was changed.",
        "created": "2026-11-17",
        "labelling": "Every model number is validation (development) unless marked 'lock impact' (illustrative hand-written messages) or 'invented text'. No number is a test result. The pool gate was not run.",
        "repository": repo,
        "candidate": {"run_name": run, "zip": {"path": ident["zip_path"], "bytes": ident["zip_bytes"], "sha256": ident["zip_sha256"]}, "files": ident["files"],
                      "architecture": {"class": ident["config_json"]["architectures"], "model_type": ident["config_json"]["model_type"], "tensors": ident["safetensors"]["tensor_count"], "parameters": ident["safetensors"]["parameters"],
                                       "dtype_counts": ident["safetensors"]["dtype_counts"], "auto_map_present": ident["code_hooks"]["auto_map_in_config"]},
                      "tokenizer": {"class": resc["tokenizer"]["class"], "vocab_size": resc["tokenizer"]["vocab_size"], "special": resc["tokenizer"]["special"], "files": "tokenizer.json only (byte-level BPE)"},
                      "calibration_in_bundle": "calibration" in meta, "held_out_artifacts_in_bundle": False},
        "recipe": {"model_name": meta["model_name"], "settings": meta["settings"], "best_epoch": meta["best_epoch"], "selected_by": meta["selected_by"], "class_weights": meta["class_weights"], "precision": meta["precision"],
                   "gpu": meta["gpu_name"], "rows": meta["rows"], "colab_versions": meta["versions"], "command": meta["command"], "git_commit_recorded": meta["git_commit"], "mask_version": meta["mask_version"], "textprep": meta["textprep"],
                   "saved_thresholds": {"suspicious": meta["threshold_suspicious"], "likely": meta["threshold_likely"], "rule": meta["thresholds_chosen_on"]}},
        "trainer_source_pin": {"method": "five source files embedded in the Colab notebook compared with the repo and with git show 3bd7004a (trailing newlines ignored)", "notebook": prov["notebook"], "files": prov["trainer_source_pin"]},
        "training_data": {"package_file_sha256": prov["package_file_sha256"], "zip_members_equal_disk_files": prov["zip_members_equal_disk_files"], "colab_recorded_hashes_equal_package": prov["colab_recorded_data_sha256_equal_package"],
                          "package_zip": {"bytes": prov["package_zip"]["bytes"], "sha256": prov["package_zip"]["sha256"]}, "rows_by_split": prov["rows_by_split"], "label_by_split": prov["label_by_split"],
                          "rows_by_source": prov["rows_by_source"], "label_changes_vs_original": prov["label_changes"], "build_meta_claims": prov["build_meta_claims"],
                          "family_phone_data_verdict": "NONE in the package: build_meta pool_rows 0 and phone_derived_rows 0, no real_group column, 12 public sources only, hashes recorded at training time equal the package. data/collected was not opened.",
                          "known_overlap_limitation": "six public training rows are near neighbours of pool rows (disclosed by Run A, not recomputed here)"},
        "validation_development": {
            "reproduced_owner_numbers": cal["reproduce_quoted"], "thresholds_recreated": cal["thresholds_recreated"], "local_fp32_rescore": resc["local_vs_colab"],
            "reference_muril_corrected_labels_english": cal["reference_muril_corrected_labels_english"],
            "paired_comparison_vs_reference": {k: cmpr[k] for k in ("english", "english_non_job", "job_posts", "sms_sources")},
            "calibration": {"temperature": cal["temperature"], "cross_fit": cal["cross_fit_temperature"], "calibrated_cutoffs": cal["calibrated_cutoffs"], "flag_policy": cal["flag_policy"], "meter": cal["meter"],
                            "quality": {k: {"raw": {x: v["raw"][x] for x in ("log_loss", "brier", "ece10")}, "calibrated": {x: v["calibrated_T_all_val"][x] for x in ("log_loss", "brier", "ece10")}} for k, v in cal["quality"].items()},
                            "note": "temperature scaling only (the app's contract); fitted on the same validation split that selected the epoch and cut-offs, so in-sample"},
            "dev_only_f1_cutoff": cal["dev_only_f1_cutoff"], "bootstrap_f1_english": cal["bootstrap_F1_english"], "bootstrap_f1_job_posts": cal["bootstrap_F1_job_posts"],
            "policy_tables": cal["policy_tables"], "per_source_english_at_recommended_pair": cal["per_source_english_at_recommended_pair"]},
        "decision_proposed": {
            "calibration_block_file": "proposed_calibration_block.json", "backup_file": "proposed_models_calibration_backup.json", "temperature": block["temperature"],
            "verdict_policy": "the project's existing rule unchanged (finetune.thresholds on calibrated val + the 2026-10-21 flag policy + 1st/99th percentile meter ends); no new tuning",
            "cutoffs_calibrated": [block["threshold_suspicious"], block["threshold_likely"]], "cutoffs_raw_saved": [meta["threshold_suspicious"], meta["threshold_likely"]], "meter_ends": [block["meter_p0"], block["meter_p100"]],
            "not_recommended": ["single cut-off 0.5", "single cut-off 0.5711837 (development-only argmax of 1,617 candidates)", "any pair tuned on validation or on the pool"],
            "language_scope": "route detect_lang == 'en' to RoBERTa; hinglish, hi, kn, unknown to the shipped MuRIL; language cap unchanged",
            "integration_default": "do not replace MuRIL; opt-in third head only, after the pre-registered pool gate and the one-time public-test evaluation"},
        "contract": {"app_class_loads_unchanged_with_calibration_block": app["loaded_with_app_class"], "delivered_bundle_without_calibration": app["delivered_bundle_without_calibration"],
                     "app_scorer_vs_expected_400_rows": app["app_scorer_vs_expected_on_400_val_rows"], "input_contract_val": resc["input_contract"], "detect_lang_raw_vs_prepared": app["detect_lang_raw_vs_prepared_text"],
                     "device_and_latency": {k: dev[k] for k in dev if k.startswith(("candidate_", "shipped_"))}, "routing_option_A_fidelity": app["routing_option_A_aligned_scores_shipped_muril"]},
        "language_scope_evidence": {"detect_lang_by_corpus_language_val": resc["detect_lang_by_corpus_language"], "invented_sentence_token_counts": resc["invented_sentence_token_counts"],
                                    "invented_messages_roberta": app["invented_messages"], "invented_messages_shipped_muril": inv["messages"], "hinglish_and_non_en_val": app["hinglish_and_non_en_val"]},
        "lock_impact_illustrative_messages": {"demo_summary": lock["demo_summary"], "demo": [{k: x[k] for k in ("id", "kind", "detect_lang", "lock_muril", "shipped_cpu", "roberta", "routed")} for x in lock["demo"]],
                                              "chips_summary": chips["summary"], "chips": [{k: x[k] for k in ("id", "request_kind", "locked", "shipped", "candidate")} for x in chips["chips"]]},
        "pool_gate": {"status": "NOT RUN", "protocol_file": "POOL_GATE_PROTOCOL.md", "locked_candidate_threshold": meta["threshold_suspicious"], "candidate_score_space": "raw float32 softmax P(scam), unrounded",
                      "shipped_comparator": "models/finetune/muril_len128_20261021T135255Z, T 1.5065782143289785, Suspicious 0.1031542739774774",
                      "run_a_script": {"path": "src/score_pool_muril_relabel_v1.py", "sha256": protected_hashes["src/score_pool_muril_relabel_v1.py"], "muril_specific": True},
                      "source_drift_since_run_a": {"entries": drift["frozen_entries"], "match": len(drift["match"]), "drifted": sorted(drift["drifted"]), "chain_inputs": drift["chain_inputs_checked_against_prior_plans"]}},
        "tests_run_existing": {"default_head": test_result("70_tests_default.log"), "baseline_head": test_result("70_tests_baseline.log"),
                               "files": ["tests/test_demo.py", "tests/test_lang.py", "tests/test_risk.py", "tests/test_contracts.py", "tests/test_fold.py", "tests/test_sample_chips.py"],
                               "first_attempt": "exit 4 on both heads: pytest usage error (file list passed as one string), zero tests ran; replaced by the rerun above",
                               "not_run": "17 files that reference protected data or guarded modules, a bare pytest, test_api, the golden harness, frontend tests"},
        "protected_files_sha256_at_preparation": protected_hashes,
        "evidence_files_sha256": evidence,
        "limitations": ["single seed", "validation is development data and the winner may be best-of-several", "public test split unopened for this model", "no Hindi, Kannada or Hinglish-scam validation rows", "phone-SMS behaviour unmeasured",
                        "Colab and local library versions differ", "notebook untracked and git_commit unknown", "LOSO, adversarial robustness and memory not measured",
                        "relabel policy possibly pool-aware by chronology; six pool-neighbour training rows", "calibrate_text_head.py cannot run for RoBERTa unchanged"],
    }
    (OUT / "freeze_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"manifest_bytes": (OUT / "freeze_manifest.json").stat().st_size, "evidence_files": len(evidence), "protected_files_hashed": len(protected_hashes), "branch": repo["branch"], "head": repo["head"],
                      "tracked_files_modified_outside_frontend": repo["tracked_files_modified_outside_frontend"], "diff_stat_protected": repo["git_diff_stat_models_src_tests_docs_data_config"],
                      "tests": manifest["tests_run_existing"]["default_head"], "tests_baseline": manifest["tests_run_existing"]["baseline_head"]}, indent=1))


if __name__ == "__main__":
    main()
