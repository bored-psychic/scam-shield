"""Lv5a-1 synthetic permission-model bundles and runtime checks."""

from dataclasses import dataclass
from hashlib import sha256
from importlib.metadata import version
from io import BytesIO
import json
import math
import multiprocessing
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from shield.apps import features_v2, permission_model as pm

MODEL_TYPES = ("lr", "hgb", "lightgbm")
FULL_NAMES = [feature["full_name"] for feature in features_v2.FEATURES]


@dataclass(frozen=True)
class SyntheticFit:
    raw: bytes
    rows: object
    scores: object
    trees: int
    max_leaves: int


def synthetic_fit(model_type, *, feature_count=166, large=False, seed=42):
    import numpy as np
    from threadpoolctl import threadpool_limits

    rng = np.random.default_rng(seed)
    count = 8192 if large else 256
    rows = rng.integers(0, 2, size=(count + 16, feature_count)).astype(np.float64)
    training, check = rows[:count], rows[count:]
    # Mixed labels keep splitting useful even at the top of the OD4 capacity range.
    labels = rng.integers(0, 2, size=count) if large else (training[:, :5].sum(axis=1) >= 3).astype(int)
    iterations, leaves = (1000, 128) if large else (12, 8)
    if model_type == "lightgbm":
        import lightgbm

        weights = len(labels) / (2 * np.bincount(labels)[labels])
        data = lightgbm.Dataset(training, label=labels, weight=weights,
                                feature_name=list(features_v2.NAMES[:feature_count]))
        fitted = lightgbm.train(
            dict(objective="binary", num_threads=1, deterministic=True, force_col_wise=True, seed=42,
                 learning_rate=0.01, num_leaves=leaves, min_child_samples=5, reg_lambda=0.001, verbosity=-1),
            data, num_boost_round=iterations,
        )
        raw = fitted.model_to_string().encode("utf-8")
        scores = fitted.predict(check, raw_score=True, num_threads=1)
        leaf_counts = [int(line.removeprefix(b"num_leaves=")) for line in raw.splitlines()
                       if line.startswith(b"num_leaves=")]
        if large:
            assert leaf_counts == [128] * 1000
        return SyntheticFit(raw, check, scores, fitted.num_trees(), max(leaf_counts))

    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from skops.io import dumps

    if model_type == "lr":
        estimator = LogisticRegression(C=1000 if large else 10, solver="liblinear",
                                       random_state=42, class_weight="balanced", max_iter=2000)
    else:
        estimator = HistGradientBoostingClassifier(
            max_iter=iterations, max_leaf_nodes=leaves, min_samples_leaf=5, learning_rate=0.01,
            l2_regularization=0.001, early_stopping=False, class_weight="balanced", random_state=42,
        )
    with threadpool_limits(limits=1):
        estimator.fit(training, labels)
        scores = estimator.decision_function(check)
    leaf_counts = [tree.get_n_leaf_nodes() for (tree,) in estimator._predictors] if model_type == "hgb" else []
    if large and model_type == "hgb":
        assert leaf_counts == [128] * 1000
    return SyntheticFit(dumps(estimator), check, scores, len(leaf_counts), max(leaf_counts, default=0))


@pytest.fixture(scope="module")
def small_fits():
    return {model_type: synthetic_fit(model_type) for model_type in MODEL_TYPES}


def write_bundle(base, model_type, fit):
    import numpy as np

    scores = np.unique(fit.scores)
    assert len(scores) > 1
    decision = {
        "threshold_raw": float(scores[len(scores) // 2]),
        "validation_raw_min": float(scores[0]),
        "validation_raw_max": float(scores[-1]),
    }
    is_lightgbm = model_type == "lightgbm"
    library = "lightgbm" if is_lightgbm else "scikit-learn"
    model = base.with_suffix(".lgbm.txt" if is_lightgbm else ".skops")
    meta = base.with_suffix(".meta.json")
    acceptance = base.with_suffix(".accept.json")
    model.write_bytes(fit.raw)
    digest = sha256(fit.raw).hexdigest()
    meta.write_text(json.dumps({
        "model_type": model_type,
        "model_format": "lightgbm-text" if is_lightgbm else "skops",
        "library": library, "library_version": version(library),
        "protocol": "A", "app_eligible": True,
        "recipe": {"version": features_v2.RECIPE_VERSION, "hash": features_v2.RECIPE_HASH,
                   "names": list(features_v2.NAMES), "full_names": FULL_NAMES},
        "decision": decision,
        "model_sha256": digest,
    }))
    acceptance.write_text(json.dumps({"passed": True, "model_sha256": digest}))
    return model, meta, acceptance


@pytest.fixture
def lr_bundle(tmp_path, small_fits, monkeypatch):
    monkeypatch.setattr(pm, "_load_warning_issued", False)
    base = tmp_path / "synthetic"
    return base, *write_bundle(base, "lr", small_fits["lr"])


def amend(path, **changes):
    record = json.loads(path.read_text())
    record.update(changes)
    path.write_text(json.dumps(record))


def replace_model_bytes(paths, raw):
    model, meta, acceptance = paths
    model.write_bytes(raw)
    digest = sha256(raw).hexdigest()
    amend(meta, model_sha256=digest)
    amend(acceptance, model_sha256=digest)


def rewrite_skops_schema(raw, change):
    result = BytesIO()
    with ZipFile(BytesIO(raw)) as source, ZipFile(result, "w") as target:
        for name in source.namelist():
            content = source.read(name)
            if name == "schema.json":
                schema = json.loads(content)
                change(schema)
                content = json.dumps(schema).encode()
            target.writestr(name, content)
    return result.getvalue()


def worker_probe(pipe, base, model_type, rows):
    from shield.apps import apk
    from shield.apps.worker import peak_rss_bytes

    # Mirror the import of the actual Lv4b job module before loading the bundle.
    assert callable(apk.check_apk)
    started = perf_counter()
    if model_type == "lightgbm":
        __import__("lightgbm")
    else:
        __import__("skops.io")
    imported = perf_counter()
    loaded = pm.load_bundle(base, recipe=features_v2)
    after_load = perf_counter()
    assert loaded is not None
    scores = loaded.raw_scores(rows)
    assert scores is not None
    after_prediction = perf_counter()
    pipe.send_bytes(json.dumps({
        "scores": scores.tolist(), "threshold": loaded.threshold_raw, "rss_bytes": peak_rss_bytes(),
        "import_ms": (imported - started) * 1000, "load_ms": (after_load - imported) * 1000,
        "predict_ms": (after_prediction - after_load) * 1000,
    }).encode())
    pipe.close()


def spawn_probe(base, model_type, rows):
    context = multiprocessing.get_context("spawn")
    read, write = context.Pipe(duplex=False)
    process = context.Process(target=worker_probe, args=(write, base, model_type, rows.tolist()))
    process.start()
    write.close()
    try:
        assert read.poll(60), "The model worker did not respond."
        result = json.loads(read.recv_bytes())
        process.join(10)
        assert process.exitcode == 0
        return result
    finally:
        read.close()
        if process.is_alive():
            process.kill()
            process.join(10)
        process.close()


@pytest.mark.parametrize("model_type", MODEL_TYPES)
def test_round_trip_has_exact_raw_score_and_threshold_parity(model_type, small_fits, tmp_path):  # B9
    import numpy as np

    fit = small_fits[model_type]
    base = tmp_path / "parity"
    model, _, _ = write_bundle(base, model_type, fit)
    loaded = pm.load_bundle(base, recipe=features_v2)
    assert loaded is not None
    local_scores = loaded.raw_scores(fit.rows)
    worker = spawn_probe(base, model_type, fit.rows)
    worker_scores = np.asarray(worker["scores"])
    assert worker["threshold"] == loaded.threshold_raw
    assert 0 < (fit.scores >= loaded.threshold_raw).sum() < len(fit.scores)
    for scores in (local_scores, worker_scores):
        np.testing.assert_array_equal(scores, fit.scores)
        np.testing.assert_array_equal(scores >= loaded.threshold_raw, fit.scores >= loaded.threshold_raw)
    print(f"{model_type} parity: bytes={model.stat().st_size} "
          f"max_abs_local={np.max(np.abs(local_scores - fit.scores))} "
          f"max_abs_spawn={np.max(np.abs(worker_scores - fit.scores))}")


@pytest.mark.parametrize("model_type", MODEL_TYPES)
def test_worker_memory_and_model_size_at_od4_capacity(model_type, tmp_path):
    from shield.apps.pool import PoolConfig
    from shield.apps.worker import MIB

    fit = synthetic_fit(model_type, large=True)
    if model_type != "lr":
        assert (fit.trees, fit.max_leaves) == (1000, 128)
    base = tmp_path / "capacity"
    model, _, _ = write_bundle(base, model_type, fit)
    assert model.stat().st_size <= 32 * MIB
    worker = spawn_probe(base, model_type, fit.rows)
    assert worker["scores"] == fit.scores.tolist()
    limit = PoolConfig().memory_mb
    memory = worker["rss_bytes"] / MIB
    assert memory < limit
    print(f"{model_type} capacity: bytes={model.stat().st_size} trees={fit.trees} max_leaves={fit.max_leaves} "
          f"peak_mib={memory:.2f} headroom_mib={limit - memory:.2f} "
          f"import_ms={worker['import_ms']:.1f} load_ms={worker['load_ms']:.1f} predict_ms={worker['predict_ms']:.1f}")


@pytest.mark.parametrize("field", ["hash", "names", "corrected_namespace"])
def test_rejects_wrong_recipe(lr_bundle, field, capsys):  # B1, B2, X6
    base, _, meta, _ = lr_bundle
    recipe = json.loads(meta.read_text())["recipe"]
    if field == "hash":
        recipe["hash"] = "0" * 64
    elif field == "names":
        recipe["names"][:2] = reversed(recipe["names"][:2])
    else:
        index = recipe["names"].index("ADD_VOICEMAIL")
        recipe["full_names"][index] = "android.permission.ADD_VOICEMAIL"
    amend(meta, recipe=recipe)
    assert pm.load_bundle(base, recipe=features_v2) is None
    assert pm.load_bundle(base, recipe=features_v2) is None
    assert capsys.readouterr().err.splitlines() == ["The permission model bundle could not be loaded."]


def test_rejects_lightgbm_feature_order_in_saved_model(tmp_path, small_fits):  # B2
    base = tmp_path / "feature-order"
    fit = small_fits["lightgbm"]
    paths = write_bundle(base, "lightgbm", fit)
    a, b = features_v2.NAMES[:2]
    first, second = f"feature_names={a} {b} ", f"feature_names={b} {a} "
    replace_model_bytes(paths, fit.raw.replace(first.encode(), second.encode(), 1))
    assert pm.load_bundle(base, recipe=features_v2) is None


@pytest.mark.parametrize("changes", [
    {"protocol": "B"}, {"app_eligible": False}, {"model_type": "unknown"}, {"model_format": "unknown"},
])
def test_rejects_unsupported_metadata(lr_bundle, changes):  # B3, B5
    base, _, meta, _ = lr_bundle
    amend(meta, **changes)
    assert pm.load_bundle(base, recipe=features_v2) is None


@pytest.mark.parametrize("change", ["missing", "failed", "digest"])
def test_requires_matching_acceptance(lr_bundle, change):  # B4
    base, _, _, acceptance = lr_bundle
    if change == "missing":
        acceptance.unlink()
    elif change == "failed":
        amend(acceptance, passed=False)
    else:
        amend(acceptance, model_sha256="0" * 64)
    assert pm.load_bundle(base, recipe=features_v2) is None


def test_tampered_file_is_rejected_before_deserialization(lr_bundle, monkeypatch):  # B6
    base, model, _, _ = lr_bundle
    assert pm.load_bundle(base, recipe=features_v2) is not None
    model.write_bytes(model.read_bytes() + b"changed")
    monkeypatch.setattr(pm, "_load_sklearn", lambda *_: pytest.fail("Unverified bytes reached the loader."))
    assert pm.load_bundle(base, recipe=features_v2) is None


def test_swapped_model_is_rejected_even_if_its_digest_matches_metadata(lr_bundle, monkeypatch):  # B4, B6
    base, model, meta, _ = lr_bundle
    substitute = synthetic_fit("lr", seed=7).raw
    assert model.read_bytes() != substitute
    model.write_bytes(substitute)
    amend(meta, model_sha256=sha256(substitute).hexdigest())
    monkeypatch.setattr(pm, "_load_sklearn", lambda *_: pytest.fail("Unaccepted bytes reached the loader."))
    assert pm.load_bundle(base, recipe=features_v2) is None


def test_rejects_skops_type_even_if_the_library_trusts_it(lr_bundle, monkeypatch):  # B5
    from sklearn.preprocessing import StandardScaler
    from skops import io

    base, *paths = lr_bundle
    estimator = io.loads(paths[0].read_bytes(), trusted=[])
    estimator.unexpected = StandardScaler()
    raw = io.dumps(estimator)
    assert io.get_untrusted_types(data=raw) == []
    replace_model_bytes(paths, raw)
    monkeypatch.setattr(io, "loads", lambda *_a, **_kw: pytest.fail("Unexpected type reached the loader."))
    assert pm.load_bundle(base, recipe=features_v2) is None


@pytest.mark.parametrize("model_type", ("lr", "lightgbm"))
def test_rejects_unknown_native_format_version(model_type, tmp_path, small_fits, monkeypatch):  # B5
    base = tmp_path / "version"
    fit = small_fits[model_type]
    paths = write_bundle(base, model_type, fit)
    if model_type == "lr":
        from skops import io

        raw = rewrite_skops_schema(fit.raw, lambda schema: schema.update(protocol=999))
        monkeypatch.setattr(io, "loads", lambda *_a, **_kw: pytest.fail("Unknown skops protocol reached the loader."))
    else:
        import lightgbm

        raw = fit.raw.replace(b"version=v4\n", b"version=v999\n", 1)
        monkeypatch.setattr(lightgbm, "Booster", lambda **_kw: pytest.fail("Unknown LightGBM version reached the loader."))
    assert raw != fit.raw
    replace_model_bytes(paths, raw)
    assert pm.load_bundle(base, recipe=features_v2) is None


@pytest.mark.parametrize("model_type", MODEL_TYPES)
def test_rejects_native_model_with_wrong_feature_count(model_type, tmp_path):  # B2, B5
    base = tmp_path / "feature-count"
    write_bundle(base, model_type, synthetic_fit(model_type, feature_count=165))
    assert pm.load_bundle(base, recipe=features_v2) is None


def test_over_size_model_is_rejected_before_deserialization(lr_bundle, monkeypatch):  # B7
    base, model, _, _ = lr_bundle
    monkeypatch.setattr(pm, "MODEL_CAP", model.stat().st_size - 1)
    monkeypatch.setattr(pm, "_load_sklearn", lambda *_: pytest.fail("Over-size model reached the loader."))
    assert pm.load_bundle(base, recipe=features_v2) is None


@pytest.mark.parametrize("threshold", [math.inf, -math.inf, math.nan, True, "0"])
def test_rejects_invalid_threshold(lr_bundle, threshold, capsys):  # B8
    base, _, meta, _ = lr_bundle
    decision = json.loads(meta.read_text())["decision"]
    decision["threshold_raw"] = threshold
    amend(meta, decision=decision)
    assert pm.load_bundle(base, recipe=features_v2) is None
    assert capsys.readouterr().err.splitlines() == ["The permission model bundle could not be loaded."]


@pytest.mark.parametrize("case", ["above-max", "at-min", "below-min"])
def test_rejects_out_of_range_threshold(lr_bundle, case, capsys):  # B8
    base, _, meta, _ = lr_bundle
    decision = json.loads(meta.read_text())["decision"]
    raw_min = decision["validation_raw_min"]
    raw_max = decision["validation_raw_max"]
    decision["threshold_raw"] = {
        "above-max": math.nextafter(raw_max, math.inf),
        "at-min": raw_min,
        "below-min": math.nextafter(raw_min, -math.inf),
    }[case]
    amend(meta, decision=decision)
    assert pm.load_bundle(base, recipe=features_v2) is None
    assert capsys.readouterr().err.splitlines() == ["The permission model bundle could not be loaded."]


@pytest.mark.parametrize("reverse", [False, True], ids=["equal-bounds", "reversed-bounds"])
def test_rejects_unordered_validation_range(lr_bundle, reverse, capsys):  # B8
    base, _, meta, _ = lr_bundle
    decision = json.loads(meta.read_text())["decision"]
    raw_min = decision["validation_raw_min"]
    if reverse:
        decision["validation_raw_min"] = decision["validation_raw_max"]
    decision["validation_raw_max"] = raw_min
    amend(meta, decision=decision)
    assert pm.load_bundle(base, recipe=features_v2) is None
    assert capsys.readouterr().err.splitlines() == ["The permission model bundle could not be loaded."]


@pytest.mark.parametrize("field", ["validation_raw_min", "validation_raw_max"])
@pytest.mark.parametrize("value", [
    pytest.param(..., id="missing"), math.nan, math.inf, -math.inf, True, "0", None,
])
def test_rejects_invalid_validation_range(lr_bundle, field, value, capsys):  # B8
    base, _, meta, _ = lr_bundle
    decision = json.loads(meta.read_text())["decision"]
    if value is Ellipsis:
        del decision[field]
    else:
        decision[field] = value
    amend(meta, decision=decision)
    assert pm.load_bundle(base, recipe=features_v2) is None
    assert capsys.readouterr().err.splitlines() == ["The permission model bundle could not be loaded."]


@pytest.mark.parametrize("case", ["at-max", "interior", "negative", "above-one"])
def test_accepts_in_range_threshold(lr_bundle, case):  # B8
    base, _, meta, _ = lr_bundle
    decision = json.loads(meta.read_text())["decision"]
    raw_min = decision["validation_raw_min"]
    raw_max = decision["validation_raw_max"]
    threshold = {"at-max": raw_max, "interior": decision["threshold_raw"],
                 "negative": -0.62, "above-one": 2.3}[case]
    if case != "at-max":
        assert raw_min < threshold < raw_max
    decision["threshold_raw"] = threshold
    amend(meta, decision=decision)
    loaded = pm.load_bundle(base, recipe=features_v2)
    assert loaded is not None
    assert loaded.threshold_raw == threshold


def raise_error(error):
    raise error


@pytest.mark.parametrize("error", [MemoryError(), ValueError()])
def test_wrapper_only_propagates_memory_error(lr_bundle, monkeypatch, error):  # B10
    base, *_ = lr_bundle
    real = pm.load_bundle(base, recipe=features_v2)
    estimator = SimpleNamespace(decision_function=lambda _: raise_error(error))
    wrapper = pm.PermissionModel(estimator, features_v2, "lr", real.threshold_raw)

    def loaded():
        return pm.load_bundle(base, recipe=features_v2)

    def checked():
        return wrapper.score(SimpleNamespace(permissions=set(FULL_NAMES[:2])))

    pm._cached_bundle.cache_clear()
    monkeypatch.setattr(pm, "_load_sklearn", lambda *_: raise_error(error))
    for check in (loaded, checked):
        if isinstance(error, MemoryError):
            with pytest.raises(MemoryError):
                check()
        else:
            assert check() is None


def test_bundle_cache_reloads_after_replacement(lr_bundle, monkeypatch):  # B11
    base, *paths = lr_bundle
    calls = []
    original = pm._load_sklearn

    def counted(*args):
        calls.append(1)
        return original(*args)

    monkeypatch.setattr(pm, "_load_sklearn", counted)
    first = pm.load_bundle(base, recipe=features_v2)
    assert first is not None and pm.load_bundle(base, recipe=features_v2) is first
    assert len(calls) == 1
    replace_model_bytes(paths, synthetic_fit("lr", seed=7).raw)
    second = pm.load_bundle(base, recipe=features_v2)
    assert second is not None and second is not first and pm.load_bundle(base, recipe=features_v2) is second
    assert len(calls) == 2
    paths[2].unlink()
    assert pm.load_bundle(base, recipe=features_v2) is None


@pytest.mark.parametrize("library", ["scikit-learn", "skops"])
def test_rejects_installed_library_version_mismatch(lr_bundle, monkeypatch, capsys, library):  # B12
    base, *_ = lr_bundle
    monkeypatch.setattr(pm, "version", lambda name: "999.0" if name == library else version(name))
    assert pm.load_bundle(base, recipe=features_v2) is None
    assert capsys.readouterr().err.splitlines() == ["The permission model bundle could not be loaded."]


@pytest.mark.parametrize("model_type", MODEL_TYPES)
def test_prediction_is_single_threaded_and_repeatable(model_type, tmp_path, small_fits, monkeypatch):  # B13
    import numpy as np
    import threadpoolctl

    fit = small_fits[model_type]
    base = tmp_path / "threads"
    write_bundle(base, model_type, fit)
    loaded = pm.load_bundle(base, recipe=features_v2)
    assert loaded is not None
    limit_calls = []
    if model_type == "lightgbm":
        from lightgbm import Booster

        predict = Booster.predict

        def checked(self, rows, **kwargs):
            if kwargs.get("num_threads") != 1:
                pytest.fail("LightGBM prediction must request exactly one thread.")
            return predict(self, rows, **kwargs)

        monkeypatch.setattr(Booster, "predict", checked)
    else:
        limit = threadpoolctl.threadpool_limits

        def checked(*, limits):
            limit_calls.append(limits)
            if limits != 1:
                pytest.fail("Scikit-learn prediction must request exactly one thread.")
            return limit(limits=limits)

        monkeypatch.setattr(threadpoolctl, "threadpool_limits", checked)
    first, second = (loaded.raw_scores(fit.rows[:1]) for _ in range(2))
    if model_type != "lightgbm":
        assert limit_calls, "Scikit-learn prediction must set a thread limit."
    assert first is not None and second is not None
    assert first.tobytes() == second.tobytes()
    assert np.isfinite(first).all()


def test_score_applies_manifest_gate_and_inclusive_threshold():
    import numpy as np

    calls = []

    def decision(rows):
        calls.append(rows.tolist())
        return np.array([0.5 if len(calls) == 1 else 0.25])

    loaded = pm.PermissionModel(SimpleNamespace(decision_function=decision), features_v2, "lr", 0.5)
    two_names = {FULL_NAMES[0], FULL_NAMES[2]}
    at_cap = two_names | {f"synthetic.permission.{i}" for i in range(4094)}
    for permissions in (set(), {FULL_NAMES[0]}, at_cap | {"synthetic.permission.extra"}):
        assert loaded.score(SimpleNamespace(permissions=permissions)) is None
    assert calls == []
    assert loaded.score(SimpleNamespace(permissions=at_cap)) is True
    assert loaded.score(SimpleNamespace(permissions=two_names)) is False
    assert calls == [[[int(name in two_names) for name in FULL_NAMES]]] * 2


def test_apk_and_api_do_not_import_permission_model(tmp_path):
    script = """
import importlib.abc
import sys

attempts = []

class WatchImport(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if fullname == "shield.apps.permission_model":
            attempts.append(fullname)
            raise ImportError("The Lv5a-1 model must be isolated from the app.")

sys.meta_path.insert(0, WatchImport())
from pathlib import Path
from shield import config
from shield.apps import apk, catalog
root = Path(sys.argv[1])
config.APK_MODEL_BASE = root / "absent_permission_model"
apk.RBI_PATH = root / "rbi.json"
catalog.CATALOG_PATH = root / "catalog.json"
from shield.api import main as api
from fastapi.testclient import TestClient
sys.path.insert(0, "tests")
from test_apk import archive, manifest

data = archive(manifest(permissions=["INTERNET", "CAMERA"]))
report = apk.check_apk(data)
assert report.schema_version == "6"
response = TestClient(api.app).post("/api/check?kind=apk", files={"apk": ("synthetic.apk", data)})
assert response.status_code == 200
assert response.content == report.model_dump_json().encode()
assert not attempts
assert "shield.apps.permission_model" not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", script, str(tmp_path)],
        cwd=Path(__file__).resolve().parents[1], env={**os.environ, "SHIELD_APK_WORKERS": "0"},
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr
