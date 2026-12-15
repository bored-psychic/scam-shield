"""Lv5b app wiring, owner tools and acceptance records on synthetic inputs."""
import asyncio
from hashlib import sha256
import importlib.util
import json
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from shield import config
from shield.apps import apk, features_v2, permission_classifier as pc, permission_model as pm
from shield.contracts import Level
from test_apk import archive, ids, local_lists, save_list
from test_apk_l1a import launcher, service, xml
from test_apk_lv5a import FULL_NAMES, synthetic_fit, write_bundle

ROOT = Path(__file__).resolve().parents[1]
CACHE_SHA = "d" * 64
TWO = set(FULL_NAMES[:2])


def _script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


install = _script("apk_lv5b_install")
checks = _script("apk_lv5b_checks")


@pytest.fixture(autouse=True)
def local_model(tmp_path, monkeypatch, isolated_apk_model):
    base = tmp_path / "permission_model_v2"
    monkeypatch.setattr(config, "APK_MODEL_BASE", base)
    monkeypatch.setattr(config, "APK_MODEL", True)
    monkeypatch.delenv("SHIELD_APK_CLASSIFIER", raising=False)
    monkeypatch.setattr(pm, "ROOT", tmp_path)
    monkeypatch.setattr(pm, "APPROVED_OWNER_OVERRIDES", pm.APPROVED_OWNER_OVERRIDES.copy())
    return base


@pytest.fixture(scope="module")
def fits():
    return {model_type: synthetic_fit(model_type) for model_type in ("lr", "lightgbm")}


def _ledger(path, cache=CACHE_SHA, status="complete", entry=1, *, append=False):
    path.parent.mkdir(exist_ok=True)
    cells = [str(entry), status, *(["synthetic"] * 12), cache, "reason", "FAIL"]
    with path.open("a" if append else "w", encoding="utf-8") as stream:
        stream.write("| " + " | ".join(cells) + " |\n")


def _write_operating_points(meta):
    payload = json.loads(meta.read_text())
    decision = payload["decision"]
    best = decision["threshold_raw"]
    high = decision["validation_raw_max"]
    five_percent = (best + high) / 2
    assert best < five_percent < high
    decision["operating_points"] = {
        "1%": {"threshold": high, "all_negative": False},
        "5%": {"threshold": five_percent, "all_negative": False},
    }
    meta.write_text(json.dumps(payload))
    return decision


def _approve_override(record):
    pm.APPROVED_OWNER_OVERRIDES[record["model_sha256"]] = (
        record["ledger_line"], record["ledger_cache_sha256"], record["deviation_commit"],
    )


def _override(paths, operating_point="best_f1", *, approved=True):
    model, meta, accept = paths
    decision = json.loads(meta.read_text())["decision"]
    threshold = (decision["threshold_raw"] if operating_point == "best_f1"
                 else decision["operating_points"][operating_point]["threshold"])
    record = install.override_record(
        sha256(model.read_bytes()).hexdigest(), operating_point=operating_point, threshold_raw=threshold,
    )
    record["ledger_cache_sha256"] = CACHE_SHA
    if approved:
        _approve_override(record)
    accept.write_text(json.dumps(record))
    return record


def _load(base):
    return pm.load_bundle(base, recipe=features_v2)


@pytest.mark.parametrize("model_type", ["lightgbm", "lr"])
def test_genuine_pass_loads(local_model, fits, model_type):
    write_bundle(local_model, model_type, fits[model_type])
    assert _load(local_model).model_type == model_type


@pytest.fixture
def locked_bundle(local_model, fits):
    paths = write_bundle(local_model, "lightgbm", fits["lightgbm"])
    _write_operating_points(paths[1])
    _ledger(pm.ROOT / pm.LEDGER_PATH)
    return paths


@pytest.mark.parametrize("operating_point", ["best_f1", "1%", "5%"])
def test_override_uses_locked_operating_point(local_model, locked_bundle, operating_point):
    record = _override(locked_bundle, operating_point)
    assert _load(local_model).threshold_raw == record["threshold_raw"]


def test_unknown_operating_point_with_best_f1_threshold_is_rejected(local_model, locked_bundle):
    _, meta, accept = locked_bundle
    record = _override(locked_bundle, "best_f1")
    record["operating_point"] = "2%"
    # A matching metadata entry must not authorize an unregistered operating point.
    payload = json.loads(meta.read_text())
    payload["decision"]["operating_points"]["2%"] = {"threshold": record["threshold_raw"], "all_negative": False}
    meta.write_text(json.dumps(payload))
    accept.write_text(json.dumps(record))
    assert _load(local_model) is None


def test_five_percent_override_flags_at_inclusive_boundary(local_model, locked_bundle, monkeypatch):
    threshold = _override(locked_bundle, "5%")["threshold_raw"]
    bundle = _load(local_model)
    manifest = SimpleNamespace(permissions=TWO)
    margins = iter([threshold, math.nextafter(threshold, -math.inf)])
    monkeypatch.setattr(pm.PermissionModel, "raw_scores", lambda self, rows: [next(margins)])
    assert bundle.score(manifest) is True
    assert bundle.score(manifest) is False


@pytest.mark.parametrize("defect", ["one_ulp", "unknown_point", "missing_point", "missing_threshold",
                                    "infinite", "nan", "string", "boolean", "integer"])
def test_override_requires_exact_finite_float_and_known_point(local_model, locked_bundle, defect):
    record = _override(locked_bundle, "5%")
    if defect == "one_ulp":
        record["threshold_raw"] = math.nextafter(record["threshold_raw"], math.inf)
    elif defect == "unknown_point":
        record["operating_point"] = "2%"
    elif defect == "missing_point":
        del record["operating_point"]
    elif defect == "missing_threshold":
        del record["threshold_raw"]
    else:
        record["threshold_raw"] = {
            "infinite": math.inf, "nan": math.nan, "string": str(record["threshold_raw"]),
            "boolean": True, "integer": 0,
        }[defect]
    locked_bundle[2].write_text(json.dumps(record))
    assert _load(local_model) is None


@pytest.mark.parametrize("defect", ["missing_points", "missing_threshold", "all_negative", "at_minimum", "above_maximum"])
def test_override_requires_valid_locked_metadata(local_model, locked_bundle, monkeypatch, capsys, defect):
    record = _override(locked_bundle, "5%")
    _, meta, accept = locked_bundle
    payload = json.loads(meta.read_text())
    decision = payload["decision"]
    point = decision["operating_points"]["5%"]
    if defect == "missing_points":
        del decision["operating_points"]
    elif defect == "missing_threshold":
        del point["threshold"]
    elif defect == "all_negative":
        point.update(threshold=None, all_negative=True)
    else:
        cutoff = (decision["validation_raw_min"] if defect == "at_minimum"
                  else math.nextafter(decision["validation_raw_max"], math.inf))
        point["threshold"] = record["threshold_raw"] = cutoff
    meta.write_text(json.dumps(payload))
    accept.write_text(json.dumps(record))
    monkeypatch.setattr(pm, "_load_warning_issued", False)
    assert _load(local_model) is None
    assert _load(local_model) is None
    assert capsys.readouterr().err.splitlines() == ["The permission model bundle could not be loaded."]


def test_genuine_pass_uses_best_f1_even_with_operating_point_fields(local_model, locked_bundle):
    _, meta, accept = locked_bundle
    decision = json.loads(meta.read_text())["decision"]
    record = json.loads(accept.read_text())
    record.update(operating_point="5%", threshold_raw=decision["operating_points"]["5%"]["threshold"])
    accept.write_text(json.dumps(record))
    assert _load(local_model).threshold_raw == decision["threshold_raw"]


def test_owner_override_loads_and_scores_through_check_apk(local_model, locked_bundle):
    record = _override(locked_bundle, "5%")
    assert record["gate_passed"] is False and "passed" not in record
    assert _load(local_model).model_type == "lightgbm"
    permissions = [name.removeprefix("android.permission.") for name in FULL_NAMES[:5]]
    with pc.capture_diagnostics() as captured:
        report = apk.check_apk(archive(xml(permissions=permissions)))
    assert captured["reason"] == "eligible"
    assert captured["raw_score"] >= _load(local_model).threshold_raw
    assert "apps.permission_profile" in ids(report)
    assert report.score is None and report.schema_version == "6"


@pytest.mark.parametrize("defect", ["gate_passed_true", "missing_field", "wrong_model_sha",
                                    "cache_mismatch", "reserved", "wrong_line", "wrong_type", "mixed_pass"])
def test_invalid_owner_override_is_rejected(local_model, fits, defect):
    paths = write_bundle(local_model, "lr", fits["lr"])
    record = _override(paths)
    _ledger(pm.ROOT / pm.LEDGER_PATH,
            cache="e" * 64 if defect == "cache_mismatch" else CACHE_SHA,
            status="reserved" if defect == "reserved" else "complete")
    if defect == "gate_passed_true":
        record["gate_passed"] = True
    elif defect == "missing_field":
        del record["deviation_section"]
    elif defect == "wrong_model_sha":
        record["model_sha256"] = "e" * 64
    elif defect == "wrong_line":
        record["ledger_line"] = 2
    elif defect == "wrong_type":
        record["dF1_vs_baseline_count"] = [True, 0.04]
    elif defect == "mixed_pass":
        record["passed"] = True
    paths[2].write_text(json.dumps(record))
    assert _load(local_model) is None


def test_override_revalidates_after_ledger_change(local_model, fits):
    _override(write_bundle(local_model, "lr", fits["lr"]))
    ledger = pm.ROOT / pm.LEDGER_PATH
    _ledger(ledger)
    assert _load(local_model) is not None
    _ledger(ledger, cache="e" * 64)
    assert _load(local_model) is None


def test_unreadable_ledger_refuses_bundle_and_warns_once(local_model, fits, monkeypatch, capsys):
    monkeypatch.setattr(pm, "_load_warning_issued", False)
    for model_type in ("lightgbm", "lr"):
        base = local_model.with_name(model_type)
        _override(write_bundle(base, model_type, fits[model_type]))
        # The 26 Nov 2026 P1-A owner decision requires a readable ledger.
        assert _load(base) is None
    assert capsys.readouterr().err.splitlines() == [
        "The permission model bundle could not be loaded."
    ]


def test_owner_override_refuses_unapproved_model_sha(local_model, locked_bundle):
    _override(locked_bundle, approved=False)
    assert _load(local_model) is None


def test_owner_override_refuses_different_complete_ledger_row(local_model, locked_bundle):
    record = _override(locked_bundle)
    other_digest = "e" * 64
    _ledger(pm.ROOT / pm.LEDGER_PATH, cache=other_digest, entry=2, append=True)
    record.update(ledger_line=2, ledger_cache_sha256=other_digest)
    locked_bundle[2].write_text(json.dumps(record))
    assert _load(local_model) is None


def test_owner_override_refuses_different_deviation_commit(local_model, locked_bundle):
    record = _override(locked_bundle)
    record["deviation_commit"] = "a" * 40
    locked_bundle[2].write_text(json.dumps(record))
    assert _load(local_model) is None


def test_pinned_owner_override_loads_with_matching_ledger(local_model, locked_bundle):
    record = _override(locked_bundle, "5%")
    assert _load(local_model).threshold_raw == record["threshold_raw"]


@pytest.mark.parametrize("switch", ["model", "classifier", "empty_classifier"])
def test_switches_precede_bundle_loading(local_model, monkeypatch, switch):
    local_model.with_suffix(".meta.json").touch()
    if switch == "model":
        monkeypatch.setattr(config, "APK_MODEL", False)
    else:
        monkeypatch.setenv("SHIELD_APK_CLASSIFIER", "0" if switch == "classifier" else "")
    monkeypatch.setattr(pm, "load_app_bundle", lambda *a, **k: pytest.fail("bundle loading preceded the switch"))
    assert pc.score(SimpleNamespace(permissions=TWO)) is None


def test_outcome_order_and_raw_threshold(local_model, monkeypatch):
    calls = []
    original_extract = features_v2.extract_v2

    def extract(manifest):
        calls.append("extract")
        return original_extract(manifest)

    def predict(matrix, **kwargs):
        calls.append("predict")
        assert kwargs == {"raw_score": True, "num_threads": 1}
        assert matrix.shape == (1, 166)
        if margin is not None:
            return np.array([margin])
        raise RuntimeError("synthetic failure")

    def load(*args, **kwargs):
        calls.append("load")
        return bundle

    monkeypatch.setattr(pm, "load_app_bundle", load)
    monkeypatch.setattr(features_v2, "extract_v2", extract)
    local_model.with_suffix(".meta.json").touch()
    bundle = None
    over_cap = TWO | {f"synthetic.permission.{i}" for i in range(4095)}

    def assert_outcome(permissions, expected, events):
        assert pc.score(SimpleNamespace(permissions=permissions)) is expected
        assert calls == events
        calls.clear()

    assert_outcome(over_cap, None, ["load"])
    bundle = pm.PermissionModel(SimpleNamespace(predict=predict), features_v2, "lightgbm", 0.5)
    assert_outcome(over_cap, None, ["load"])
    assert_outcome(set(), None, ["load", "extract"])
    assert_outcome({FULL_NAMES[0]}, None, ["load", "extract"])
    margin = None
    assert_outcome(TWO, None, ["load", "extract", "predict"])
    margin = 0.5
    assert_outcome(TWO, True, ["load", "extract", "predict"])
    margin = 0.49
    assert_outcome(TWO, False, ["load", "extract", "predict"])


def test_unreadable_apk_never_calls_model(monkeypatch):
    monkeypatch.setattr(pc, "score", lambda *_: pytest.fail("an unreadable APK was scored"))
    assert apk.check_apk(b"invalid").level == Level.CANT_JUDGE


@pytest.mark.parametrize("source", ["loader", "prediction"])
def test_memory_error_propagates(local_model, monkeypatch, source):
    def exhausted(*args, **kwargs):
        raise MemoryError

    local_model.with_suffix(".meta.json").touch()
    bundle = pm.PermissionModel(SimpleNamespace(predict=exhausted), features_v2, "lightgbm", 0.5)
    monkeypatch.setattr(pm, "load_app_bundle", exhausted if source == "loader" else lambda *a, **k: bundle)
    with pytest.raises(MemoryError):
        pc.score(SimpleNamespace(permissions=TWO))


@pytest.mark.parametrize("count,repeated,flood", [(4096, False, False), (4097, False, True), (4096, True, False)])
def test_flood_boundary_and_duplicates(count, repeated, flood):
    names = [f"SYNTHETIC_{i}" for i in range(count)]
    if repeated:
        names.append(names[0])
    report = apk.check_apk(archive(xml(permissions=names)))
    assert ("apps.permission_flood" in ids(report)) is flood
    assert report.level == (Level.SUSPICIOUS if flood else Level.NO_WARNING_SIGNS)


@pytest.mark.parametrize("state", ["off", "absent", "true", "false", "none"])
def test_flood_is_independent_and_follows_sms(monkeypatch, state):
    if state == "off":
        monkeypatch.setattr(config, "APK_MODEL", False)
    elif state != "absent":
        monkeypatch.setattr(pc, "score", lambda _: {"true": True, "false": False, "none": None}[state])
    names = ["READ_SMS"] + [f"SYNTHETIC_{i}" for i in range(4096)]
    report = apk.check_apk(archive(xml(permissions=names)))
    evidence = [item.id for item in report.evidence]
    flood = report.evidence[evidence.index("apps.permission_flood")]
    assert evidence.index("apps.sms") < evidence.index(flood.id)  # D5 ranks the SMS category ahead of supporting floors.
    assert flood.title == "The manifest declares more than 4,096 distinct permission names."
    assert flood.detail == ("A permission list this long can be used to hinder automated checks, so the "
                            "permission-profile model does not assess this file. This is a warning sign, not proof of behaviour.")
    assert report.level == Level.SUSPICIOUS


def test_flood_preserves_likely_scam():
    components = [launcher(), service("BIND_ACCESSIBILITY_SERVICE")]
    permissions = ["READ_SMS"]
    original = apk.check_apk(archive(xml(components=components, permissions=permissions)))
    assert original.level == Level.LIKELY_SCAM
    permissions.extend(f"SYNTHETIC_{i}" for i in range(4096))
    flooded = apk.check_apk(archive(xml(components=components, permissions=permissions)))
    assert {"apps.accessibility_sensitive", "apps.permission_flood"} <= set(ids(flooded))
    assert flooded.level == original.level


def test_spawned_workers_match_direct_reports_with_bundle(local_model, fits, local_lists, monkeypatch, tmp_path):
    from fixtures_apk_india import LISTED, sample
    from fixtures_apk_lv6a import SBI, SBI_PACKAGE, seed_brands
    from shield.apps.pool import ApkPool, PoolConfig

    _, aliases = seed_brands(monkeypatch, tmp_path, [SBI])
    save_list(apk.RBI_PATH, [LISTED])
    write_bundle(local_model, "lightgbm", fits["lightgbm"])
    permissions = [name.removeprefix("android.permission.") for name in FULL_NAMES[:5]]
    eligible = archive(xml(permissions=permissions))
    flooded = archive(xml(permissions=permissions + [f"SYNTHETIC_{i}" for i in range(4097 - len(permissions))]))
    direct = apk.check_apk(eligible)
    over_cap = apk.check_apk(flooded)
    assert "apps.permission_profile" in ids(direct)
    assert "apps.permission_flood" in ids(over_cap)
    assert "permission_model" not in {fact.key for fact in over_cap.details.facts}
    assert over_cap.level == Level.SUSPICIOUS
    mismatch = sample("SBI Rewards", "in.example.other").data
    exact_hit = sample("SBI Rewards", SBI_PACKAGE, ("READ_SMS",)).data
    mismatch_report = apk.check_apk(mismatch)
    exact_report = apk.check_apk(exact_hit)
    assert mismatch_report.level == Level.LIKELY_SCAM and "apps.brand_package_mismatch" in ids(mismatch_report)
    assert "apps.sms" in ids(exact_report) and "apps.brand_package_mismatch" not in ids(exact_report)

    async def compare():
        pool = ApkPool(PoolConfig(workers=2))
        try:
            # Submit both jobs before awaiting either, so each worker handles one copy.
            for payload, expected in ((eligible, direct), (flooded, over_cap),
                                      (mismatch, mismatch_report), (exact_hit, exact_report)):
                results = await asyncio.gather(pool.submit(payload, {}), pool.submit(payload, {}))
                assert [report.model_dump_json() for report in results] == [expected.model_dump_json()] * 2
            aliases.unlink()
            unavailable = apk.check_apk(mismatch)
            assert "apps.brand_package_mismatch" not in ids(unavailable)
            results = await asyncio.gather(pool.submit(mismatch, {}), pool.submit(mismatch, {}))
            assert all(report.model_dump_json() == unavailable.model_dump_json() for report in results)
        finally:
            await pool.close()

    asyncio.run(compare())


@pytest.mark.parametrize("result", [True, False, None])
def test_model_fusion_is_warning_only(monkeypatch, result):
    monkeypatch.setattr(pc, "score", lambda _: result)
    apk_bytes = archive(xml())
    report = apk.check_apk(apk_bytes)
    assert report.level == (Level.SUSPICIOUS if result is True else Level.NO_WARNING_SIGNS)
    assert ("apps.permission_profile" in ids(report)) is (result is True)
    assert ("permission_model" in {fact.key for fact in report.details.facts}) is (result is not None)
    assert report.score is None and report.schema_version == "6"

    strong_report = apk.check_apk(archive(xml(
        components=[launcher(), service("BIND_ACCESSIBILITY_SERVICE")], permissions=["READ_SMS"],
    )))
    assert strong_report.level == Level.LIKELY_SCAM
    assert "apps.accessibility_sensitive" in ids(strong_report)


@pytest.fixture
def synthetic_source(tmp_path, fits, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    model, meta, _ = write_bundle(source / "A_lightgbm", "lightgbm", fits["lightgbm"])
    _write_operating_points(meta)
    model_digest = sha256(model.read_bytes()).hexdigest()
    freeze = f"| A_lightgbm | `{model_digest}` | `{sha256(meta.read_bytes()).hexdigest()}` |\n"

    def git_show(args, **kwargs):
        assert args == ["git", "show", f"HEAD:{install.FREEZE}"]
        return SimpleNamespace(stdout=freeze)

    monkeypatch.setattr(install.subprocess, "run", git_show)
    record = install.override_record(model_digest, operating_point="5%", threshold_raw=0.0)
    _approve_override(record)
    _ledger(pm.ROOT / pm.LEDGER_PATH, cache=record["ledger_cache_sha256"])
    return source, tmp_path / "target"


@pytest.mark.parametrize("suffix", [".lgbm.txt", ".meta.json"])
def test_install_refuses_source_hash_mismatch(synthetic_source, suffix):
    source, target = synthetic_source
    (source / ("A_lightgbm" + suffix)).write_bytes(b"changed synthetic file")
    with pytest.raises(ValueError, match="SHA-256 differs"):
        install.install(source, target, repo=source)
    assert not target.exists()


def test_install_refuses_overwrite_then_loads_with_replace(synthetic_source, capsys):
    source, target = synthetic_source
    target.mkdir()
    model = target / "permission_model_v2.lgbm.txt"
    model.write_bytes(b"pre-existing synthetic file")
    with pytest.raises(FileExistsError, match="--replace"):
        install.install(source, target, repo=source)
    assert list(target.iterdir()) == [model]
    assert model.read_bytes() == b"pre-existing synthetic file"
    install.install(source, target, repo=source, replace=True)
    for suffix in (".lgbm.txt", ".meta.json"):
        assert (target / ("permission_model_v2" + suffix)).read_bytes() == (source / ("A_lightgbm" + suffix)).read_bytes()
    install.install(source, target, repo=source)
    assert capsys.readouterr().out.count("LOADED (owner_override)") == 2


@pytest.mark.parametrize(("options", "operating_point"), [
    ([], "5%"),
    (["--operating-point", "best_f1"], "best_f1"),
    (["--operating-point", "1%"], "1%"),
    (["--operating-point", "5%"], "5%"),
], ids=["default", "best_f1", "1%", "5%"])
def test_install_selects_locked_operating_point(synthetic_source, options, operating_point, capsys):
    source, target = synthetic_source
    assert install.main(["--from", str(source), "--to", str(target), *options]) == 0
    decision = json.loads((source / "A_lightgbm.meta.json").read_text())["decision"]
    threshold = (decision["threshold_raw"] if operating_point == "best_f1"
                 else decision["operating_points"][operating_point]["threshold"])
    record = json.loads((target / "permission_model_v2.accept.json").read_text())
    assert record["deviation_section"] == (
        "Owner decision after the dev-test result (25 Nov 2026): ship LightGBM; "
        "Operating point (26 Nov 2026)"
    )
    assert record["operating_point"] == operating_point
    assert record["threshold_raw"] == threshold
    assert _load(target / "permission_model_v2").threshold_raw == threshold
    assert capsys.readouterr().out.splitlines()[1:3] == [
        f"Operating point {operating_point}", f"Threshold {threshold}",
    ]


def test_install_rejects_cli_threshold(synthetic_source, capsys):
    source, target = synthetic_source
    with pytest.raises(SystemExit) as error:
        install.main(["--from", str(source), "--to", str(target), "--threshold-raw", "0"])
    assert error.value.code == 2
    assert "unrecognized arguments: --threshold-raw 0" in capsys.readouterr().err
    assert not target.exists()


@pytest.mark.parametrize("protected", ["final_holdout", "dev_test", "time_dev_test"])
def test_bench_refuses_protected_membership_and_open(tmp_path, monkeypatch, protected, capsys):
    import apk_models as harness

    monkeypatch.setattr(harness, "check_environment", lambda: (tmp_path, {}))
    monkeypatch.setattr(harness, "_guard_frame", lambda: True)
    requested = []

    def verify(name):
        requested.append(name)
        if name == "time_train":
            # Emulate the old time loader's protected read, without creating a file.
            with open(tmp_path / harness.splits.BENCHMARK_DIR / (protected + ".csv")):
                pytest.fail("protected membership was opened")
        return name

    monkeypatch.setattr(harness.splits, "_verified_membership", verify)
    with pytest.raises(harness.ForbiddenRead):
        checks._bench_membership(harness, protected)
    assert requested == []
    assert checks.main(["bench4096"]) == 1
    assert "not a train or validation input" in capsys.readouterr().err
    assert requested == ["train", "validation", "time_train"]


def test_bench_counts_only_four_verified_sides(tmp_path, monkeypatch, capsys):
    import apk_models as harness
    import pandas as pd

    requested = []

    def verify(name):
        requested.append(name)
        return pd.DataFrame({"label": [0, 1], "nr_permissions": [4096, 4097], "total_perm": [4097, 4096]})

    monkeypatch.setattr(harness, "check_environment", lambda: (tmp_path, {}))
    monkeypatch.setattr(harness.splits, "_verified_membership", verify)
    monkeypatch.setattr(harness, "_sources", lambda: {})
    monkeypatch.setattr(harness, "_select", lambda frame, sources: (frame, None))
    assert checks.bench4096() == 0
    assert requested == ["train", "validation", "time_train", "time_validation"]
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert len(rows) == 16
    assert sum(row["above_4096"] for row in rows) == 8
