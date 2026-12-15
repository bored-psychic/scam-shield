"""Optional local permission-profile scoring for APK checks."""
from contextlib import contextmanager
from contextvars import ContextVar
import os
from pathlib import Path
import sys
from threading import Lock

from shield import config

# Historical L3 artifact interface for the frozen training and audit tooling.
MODEL_PATH = Path(__file__).resolve().parents[3] / 'models/apk/permission_classifier_v1.json'
ELIGIBILITY = 'at_least_two_aligned_requested_permissions_v1'

_diagnostics = ContextVar("permission_model_diagnostics", default=None)
_warning_lock = Lock()
_warning_issued = False


@contextmanager
def capture_diagnostics(*, include_cutoff=False):
    """Capture one check's internal measurements for the local owner tool."""
    outcome = {"reason": "manifest_unavailable", "permission_count": None, "raw_score": None}
    if include_cutoff:
        outcome["cutoff_raw"] = None
    token = _diagnostics.set(outcome)
    try:
        yield outcome
    finally:
        _diagnostics.reset(token)


def record_diagnostics(reason, *, permission_count=None, raw_score=None, cutoff_raw=None):
    outcome = _diagnostics.get()
    if outcome is not None:
        outcome.update(reason=reason, raw_score=raw_score)
        if "cutoff_raw" in outcome:
            outcome["cutoff_raw"] = cutoff_raw
        if permission_count is not None:
            outcome["permission_count"] = permission_count


def _warn_unavailable():
    global _warning_issued
    with _warning_lock:
        if not _warning_issued:
            print("The permission model bundle could not be loaded.", file=sys.stderr)
            _warning_issued = True


def score(manifest):
    try:
        if not config.APK_MODEL or os.environ.get("SHIELD_APK_CLASSIFIER", "1") != "1":
            record_diagnostics("disabled", permission_count=len(manifest.permissions))
            return None
        record_diagnostics("bundle_unavailable", permission_count=len(manifest.permissions))
        base = config.APK_MODEL_BASE
        # Keep the optional loader out of an APK check when no bundle is installed.
        try:
            base.with_suffix(".meta.json").stat()
        except OSError:
            _warn_unavailable()
            return None
        from shield.apps import permission_model

        bundle = permission_model.load_app_bundle(base, warn=_warn_unavailable)
        return None if bundle is None else bundle.score(manifest)
    except MemoryError:
        raise
    except Exception:
        record_diagnostics("scoring_error")
        return None
