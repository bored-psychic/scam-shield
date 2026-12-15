"""Load an accepted local permission-model bundle and score recipe v2.1 vectors."""

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from importlib.metadata import version
from io import BytesIO
import json
import math
from pathlib import Path
import re
import stat
import sys
from threading import Lock
from types import ModuleType
from zipfile import ZipFile

from shield import config
from shield.apps.permission_classifier import record_diagnostics

ROOT = Path(__file__).resolve().parents[3]
MODEL_BASE = config.APK_MODEL_BASE
LEDGER_PATH = "reports/apk_devtest_ledger.md"
FEATURE_COUNT = 166
MIN_SET_BITS = 2
MODEL_CAP = 32 * 1024 * 1024
METADATA_CAP = 256 * 1024
OPERATING_POINTS = ("best_f1", "1%", "5%")

# The 25 Nov 2026 shipping decision and 26 Nov 2026 operating-point and P1-A decisions.
# Each value is the ledger row ID, cache SHA-256 and deviation commit.
APPROVED_OWNER_OVERRIDES = {
    "e9ce232ed8cab6f293571d3ba2340afb0db87a51ca3a9a17d2d42e965750b806": (
        1,
        "bed2ba735c61c08b5bcb27f89a2e5f3f7edd86bfb6881515dad8b34354c28c48",
        "077619af7664a137819f63ed1cfb88162b5f8d9f",
    ),
}

_FORMATS = {
    "lr": ("skops", "scikit-learn", ".skops"),
    "hgb": ("skops", "scikit-learn", ".skops"),
    "lightgbm": ("lightgbm-text", "lightgbm", ".lgbm.txt"),
}
_SUFFIXES = (".meta.json", ".accept.json", ".skops", ".lgbm.txt")
_SKOPS_PROTOCOL = 2
_SKOPS_VERSION = "0.16.0"
_SKOPS_ESTIMATOR = {
    "lr": "sklearn.linear_model._logistic.LogisticRegression",
    "hgb": "sklearn.ensemble._hist_gradient_boosting.gradient_boosting.HistGradientBoostingClassifier",
}
_TREE_PREDICTOR = "sklearn.ensemble._hist_gradient_boosting.predictor.TreePredictor"
# Also constrain the types skops itself trusts by default. The schema for each
# fitted estimator may use only these (loader, fully qualified type) pairs.
_SKOPS_COMMON_NODES = {
    ("DictNode", "builtins.dict"),
    ("JsonNode", "builtins.str"),
    ("ListNode", "builtins.list"),
    ("NdArrayNode", "numpy.ndarray"),
    ("TypeNode", "builtins.str"),
}
_SKOPS_HGB_NODES = {
    ("TupleNode", "builtins.tuple"),
    ("NdArrayNode", "numpy.uint64"),
    ("RandomGeneratorNode", "numpy.random._generator.Generator"),
    ("LossNode", "sklearn._loss._loss.CyHalfBinomialLoss"),
    ("ObjectNode", "sklearn._loss.link.Interval"),
    ("ObjectNode", "sklearn._loss.link.LogitLink"),
    ("ObjectNode", "sklearn._loss.loss.HalfBinomialLoss"),
    ("ObjectNode", "sklearn.ensemble._hist_gradient_boosting.binning._BinMapper"),
    ("ObjectNode", _TREE_PREDICTOR),
    ("ObjectNode", "sklearn.preprocessing._label.LabelEncoder"),
}
_load_lock = Lock()
# Native thread limits are process-wide. Keep scoped sklearn calls from
# restoring another call's limits while it is still predicting.
_prediction_lock = Lock()
_load_warning_issued = False


def _bounded_read(path, cap):
    with path.open("rb") as stream:
        raw = stream.read(cap + 1)
    if len(raw) > cap:
        raise ValueError("Bundle file exceeds its size limit.")
    return raw


def _read_json(path):
    return json.loads(_bounded_read(path, METADATA_CAP))


def _bundle_path(base, suffix):
    return base.with_name(base.name + suffix)


def _stamp(base):
    fingerprints = []
    for suffix in _SUFFIXES:
        try:
            info = _bundle_path(base, suffix).stat()
        except FileNotFoundError:
            fingerprints.append(None)
            continue
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Bundle paths must be regular files.")
        fingerprints.append((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns))
    try:
        ledger = (ROOT / LEDGER_PATH).stat()
    except OSError:
        fingerprints.append(None)
    else:
        fingerprints.append((ledger.st_dev, ledger.st_ino, ledger.st_size, ledger.st_mtime_ns, ledger.st_ctime_ns))
    return tuple(fingerprints)


def _node_identity(node):
    return node["__loader__"], f'{node["__module__"]}.{node["__class__"]}'


def _validate_skops_schema(raw, model_type):
    with ZipFile(BytesIO(raw)) as archive:
        members = archive.infolist()
        if (sum(member.file_size for member in members) > MODEL_CAP
                or len({member.filename for member in members}) != len(members)):
            raise ValueError("Invalid skops archive.")
        schema = json.loads(archive.read("schema.json"))

    if (type(schema["protocol"]) is not int or schema["protocol"] != _SKOPS_PROTOCOL
            or schema["_skops_version"] != _SKOPS_VERSION):
        raise ValueError("Unsupported skops format version.")
    estimator_node = ("ObjectNode", _SKOPS_ESTIMATOR[model_type])
    if _node_identity(schema) != estimator_node:
        raise ValueError("Unexpected estimator type.")
    allowed_nodes = _SKOPS_COMMON_NODES | {estimator_node}
    if model_type == "hgb":
        allowed_nodes |= _SKOPS_HGB_NODES
    pending = [schema]
    while pending:
        item = pending.pop()
        if isinstance(item, dict):
            if "__loader__" in item and _node_identity(item) not in allowed_nodes:
                raise ValueError("Unexpected skops type.")
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)


def _load_sklearn(raw, model_type, names):
    if version("skops") != _SKOPS_VERSION:
        raise ValueError("Unsupported installed skops version.")
    _validate_skops_schema(raw, model_type)

    import numpy as np
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from skops.io import loads

    expected_type = LogisticRegression if model_type == "lr" else HistGradientBoostingClassifier
    trusted_types = [] if model_type == "lr" else [_TREE_PREDICTOR]
    model = loads(raw, trusted=trusted_types)
    if (type(model) is not expected_type or model.n_features_in_ != FEATURE_COUNT
            or not np.array_equal(model.classes_, [0, 1])):
        raise ValueError("Invalid scikit-learn estimator.")
    if hasattr(model, "feature_names_in_") and tuple(model.feature_names_in_) != names:
        raise ValueError("Unexpected scikit-learn feature order.")
    if model_type == "lr" and (
        model.coef_.shape != (1, FEATURE_COUNT)
        or model.intercept_.shape != (1,)
        or not np.isfinite(model.coef_).all()
        or not np.isfinite(model.intercept_).all()
    ):
        raise ValueError("Invalid logistic regression weights.")
    return model


def _load_lightgbm(raw, names):
    # These fields precede the body in a native v4 binary-classifier model.
    header = raw.split(b"\n", 8)
    if header[:7] != [
        b"tree", b"version=v4", b"num_class=1", b"num_tree_per_iteration=1", b"label_index=0",
        b"max_feature_idx=165", b"objective=binary sigmoid:1",
    ] or header[7] != ("feature_names=" + " ".join(names)).encode("ascii"):
        raise ValueError("Unexpected LightGBM format or recipe.")

    from lightgbm import Booster

    model = Booster(model_str=raw.decode("utf-8"))
    if model.num_feature() != FEATURE_COUNT or tuple(model.feature_name()) != names:
        raise ValueError("Unexpected LightGBM feature order.")
    return model


@dataclass(frozen=True)
class PermissionModel:
    _estimator: object
    _recipe: ModuleType
    model_type: str
    threshold_raw: float

    def raw_scores(self, rows):
        """Return binary raw margins for a matrix in recipe order, or None on failure."""
        try:
            import numpy as np

            matrix = np.asarray(rows, dtype=np.float64)
            if matrix.ndim != 2 or matrix.shape[1] != FEATURE_COUNT:
                return None
            with _prediction_lock:
                if self.model_type == "lightgbm":
                    scores = self._estimator.predict(matrix, raw_score=True, num_threads=1)
                else:
                    from threadpoolctl import threadpool_limits

                    with threadpool_limits(limits=1):
                        scores = self._estimator.decision_function(matrix)
            if scores.shape == (len(matrix),) and np.isfinite(scores).all():
                return scores
        except MemoryError:
            raise
        except Exception:
            return None
        return None

    def score(self, manifest):
        """Apply the manifest eligibility checks and the locked raw threshold."""
        try:
            if len(manifest.permissions) > self._recipe.MAX_PERMISSIONS:
                record_diagnostics("permission_cap")
                return None
            row = list(self._recipe.extract_v2(manifest).values())
            if sum(row) < MIN_SET_BITS:
                record_diagnostics("fewer_than_two_recipe_bits")
                return None
            scores = self.raw_scores([row])
            if scores is None:
                record_diagnostics("scoring_error")
                return None
            raw = float(scores[0])
            record_diagnostics("eligible", raw_score=raw, cutoff_raw=self.threshold_raw)
            return raw >= self.threshold_raw
        except MemoryError:
            raise
        except Exception:
            record_diagnostics("scoring_error")
            return None


def _valid_difference(value):
    return (isinstance(value, list) and len(value) == 2
            and all(type(number) in (int, float) and -1 <= number <= 1 for number in value)
            and value[1] <= value[0])


def _validate_acceptance(acceptance):
    if "acceptance" not in acceptance and acceptance.get("passed") is True:
        return
    if (acceptance.get("acceptance") != "owner_override"
            or acceptance.get("gate_passed") is not False or "passed" in acceptance
            or acceptance.get("ledger_path") != LEDGER_PATH
            or type(acceptance.get("ledger_line")) is not int or acceptance["ledger_line"] < 1
            or not re.fullmatch(r"[0-9a-f]{64}", acceptance["ledger_cache_sha256"])
            or not re.fullmatch(r"[0-9a-f]{40}", acceptance["deviation_commit"])
            or not isinstance(acceptance.get("deviation_section"), str)
            or not acceptance["deviation_section"].strip()
            or not _valid_difference(acceptance.get("dF1_vs_baseline_count"))
            or not _valid_difference(acceptance.get("dF1_vs_baseline_recipe"))
            or APPROVED_OWNER_OVERRIDES.get(acceptance["model_sha256"]) != (
                acceptance["ledger_line"], acceptance["ledger_cache_sha256"], acceptance["deviation_commit"],
            )):
        raise ValueError("Invalid permission model acceptance record.")

    path = ROOT / LEDGER_PATH
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            raise ValueError("Expected a regular permission-model ledger file.")
        ledger = _bounded_read(path, METADATA_CAP).decode("utf-8")
    except OSError as error:
        raise ValueError("The permission model owner-override ledger could not be read.") from error

    entry_id = str(acceptance["ledger_line"])
    rows = [line.split("|")[1:-1] for line in ledger.splitlines()
            if line.startswith("|") and line.split("|", 2)[1].strip() == entry_id]
    if (len(rows) != 1 or len(rows[0]) != 17 or rows[0][1].strip() != "complete"
            or rows[0][14].strip() != acceptance["ledger_cache_sha256"]):
        raise ValueError("Permission model owner-override ledger entry mismatch.")


def locked_threshold(decision, operating_point):
    """Return the finite cutoff stored by the trainer for a supported operating point."""
    if operating_point not in OPERATING_POINTS:
        raise ValueError("Unknown permission model operating point.")
    try:
        if operating_point == "best_f1":
            threshold = decision["threshold_raw"]
        else:
            threshold = decision["operating_points"][operating_point]["threshold"]
    except (KeyError, TypeError) as error:
        raise ValueError(f"Missing locked threshold for operating point {operating_point}.") from error

    low = decision.get("validation_raw_min")
    high = decision.get("validation_raw_max")
    if (type(threshold) not in (int, float)
            or type(low) not in (int, float)
            or type(high) not in (int, float)
            or not -math.inf < low < threshold <= high < math.inf):
        raise ValueError(f"Invalid locked threshold or validation bounds for operating point {operating_point}.")
    return threshold


def _accepted_threshold(decision, acceptance):
    threshold = locked_threshold(decision, "best_f1")
    if acceptance.get("acceptance") == "owner_override":
        threshold = locked_threshold(decision, acceptance.get("operating_point"))
        claimed_threshold = acceptance.get("threshold_raw")
        if (type(claimed_threshold) is not float or not math.isfinite(claimed_threshold)
                or claimed_threshold != threshold):
            raise ValueError("Owner-override threshold differs from the locked operating point.")
    return threshold


def _load_verified_bundle(base, recipe):
    meta = _read_json(_bundle_path(base, ".meta.json"))
    acceptance = _read_json(_bundle_path(base, ".accept.json"))
    model_type = meta["model_type"]
    model_format, library, suffix = _FORMATS[model_type]
    threshold = _accepted_threshold(meta["decision"], acceptance)
    expected_recipe = {
        "version": recipe.RECIPE_VERSION,
        "hash": recipe.RECIPE_HASH,
        "names": list(recipe.NAMES),
        "full_names": [feature["full_name"] for feature in recipe.FEATURES],
    }

    if (meta["model_format"] != model_format or meta["library"] != library
            or meta["library_version"] != version(library)
            or meta["protocol"] != "A" or meta["app_eligible"] is not True
            or meta["recipe"] != expected_recipe or len(recipe.NAMES) != FEATURE_COUNT):
        raise ValueError("Invalid permission model metadata.")
    raw = _bounded_read(_bundle_path(base, suffix), MODEL_CAP)
    digest = sha256(raw).hexdigest()
    if digest != meta["model_sha256"] or digest != acceptance["model_sha256"]:
        raise ValueError("Permission model digest mismatch.")
    _validate_acceptance(acceptance)

    if model_type == "lightgbm":
        model = _load_lightgbm(raw, recipe.NAMES)
    else:
        model = _load_sklearn(raw, model_type, recipe.NAMES)
    return PermissionModel(model, recipe, model_type, float(threshold))


def _warn_load_failure():
    global _load_warning_issued
    if not _load_warning_issued:
        print("The permission model bundle could not be loaded.", file=sys.stderr)
        _load_warning_issued = True


@lru_cache(maxsize=1)
def _cached_bundle(base, stamp, recipe):
    try:
        bundle = _load_verified_bundle(base, recipe)
        if _stamp(base) != stamp:
            raise ValueError("The permission model bundle changed during loading.")
        return bundle
    except MemoryError:
        raise
    except Exception:
        return None


def load_bundle(base=MODEL_BASE, *, recipe: ModuleType, warn=None):
    """Return the accepted local model, or None if validation fails."""
    with _load_lock:
        try:
            base = Path(base)
            bundle = _cached_bundle(base, _stamp(base), recipe)
        except MemoryError:
            raise
        except Exception:
            bundle = None
        if bundle is None:
            (_warn_load_failure if warn is None else warn)()
        return bundle


def load_app_bundle(base, *, warn):
    from shield.apps import features_v2

    return load_bundle(base, recipe=features_v2, warn=warn)
