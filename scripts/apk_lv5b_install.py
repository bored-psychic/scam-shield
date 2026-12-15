"""Owner-run installer for the frozen A_lightgbm bundle."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from shield.apps import features_v2, permission_model as pm

SOURCE_STEM = "A_lightgbm"
TARGET_STEM = "permission_model_v2"
SUFFIXES = (".lgbm.txt", ".meta.json", ".accept.json")
FREEZE = "reports/apk_lv5_freeze.md"
DEFAULT_OPERATING_POINT = "5%"


def frozen_digests(repo):
    freeze = subprocess.run(
        ["git", "show", f"HEAD:{FREEZE}"], cwd=repo, capture_output=True, text=True, check=True,
    ).stdout
    rows = re.findall(
        r"^\| A_lightgbm \| `([0-9a-f]{64})` \| `([0-9a-f]{64})` \|", freeze, re.MULTILINE,
    )
    if len(rows) != 1:
        raise ValueError("Expected one A_lightgbm digest row in the committed freeze.")
    return rows[0]


def override_record(model_digest, *, operating_point, threshold_raw):
    return {
        "acceptance": "owner_override",
        "gate_passed": False,
        "model_sha256": model_digest,
        "operating_point": operating_point,
        "threshold_raw": threshold_raw,
        "ledger_path": pm.LEDGER_PATH,
        "ledger_line": 1,
        "ledger_cache_sha256": "bed2ba735c61c08b5bcb27f89a2e5f3f7edd86bfb6881515dad8b34354c28c48",
        "deviation_commit": "077619af7664a137819f63ed1cfb88162b5f8d9f",
        "deviation_section": (
            "Owner decision after the dev-test result (25 Nov 2026): ship LightGBM; "
            "Operating point (26 Nov 2026)"
        ),
        "dF1_vs_baseline_count": [0.0962, 0.0497],
        "dF1_vs_baseline_recipe": [0.0108, -0.0003],
    }


def install(source, target, *, repo, operating_point=DEFAULT_OPERATING_POINT, replace=False):
    model_digest, meta_digest = frozen_digests(repo)
    model = pm._bounded_read(source / (SOURCE_STEM + SUFFIXES[0]), pm.MODEL_CAP)
    meta = pm._bounded_read(source / (SOURCE_STEM + SUFFIXES[1]), pm.METADATA_CAP)
    if sha256(model).hexdigest() != model_digest or sha256(meta).hexdigest() != meta_digest:
        raise ValueError("Source model or metadata SHA-256 differs from the committed freeze.")
    threshold = float(pm.locked_threshold(json.loads(meta)["decision"], operating_point))
    acceptance = override_record(model_digest, operating_point=operating_point, threshold_raw=threshold)
    record = (json.dumps(acceptance, indent=2) + "\n").encode("utf-8")
    files = dict(zip(SUFFIXES, (model, meta, record)))

    pending = []
    for suffix, raw in files.items():
        dest = target / (TARGET_STEM + suffix)
        if dest.is_symlink() or (dest.exists() and not dest.is_file()):
            raise ValueError(f"Expected a regular destination file for {dest.name}.")
        if dest.exists():
            with dest.open("rb") as stream:
                if stream.read(len(raw) + 1) == raw:
                    continue
            if not replace:
                raise FileExistsError(f"{dest.name} differs. Use --replace to replace the existing bundle.")
        pending.append((suffix, dest))

    target.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target) as scratch:
        stage = Path(scratch) / TARGET_STEM
        for suffix, raw in files.items():
            stage.with_suffix(suffix).write_bytes(raw)
        if pm.load_bundle(stage, recipe=features_v2) is None:
            raise ValueError("The app loader rejected the staged bundle.")
        for suffix, dest in pending:
            staged = stage.with_suffix(suffix)
            if replace:
                staged.replace(dest)
            else:
                os.link(staged, dest)

    loaded = pm.load_bundle(target / TARGET_STEM, recipe=features_v2)
    if loaded is None:
        raise ValueError("The app loader rejected the installed bundle.")
    print(f"Model SHA-256 {model_digest}\nOperating point {operating_point}\n"
          f"Threshold {loaded.threshold_raw}\nLOADED (owner_override)")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from", dest="source", type=Path, required=True)
    parser.add_argument("--to", dest="target", type=Path, required=True)
    parser.add_argument("--operating-point", choices=pm.OPERATING_POINTS, default=DEFAULT_OPERATING_POINT,
                        help="Use a locked cutoff from the verified model metadata (default: %(default)s).")
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args(argv)
    try:
        install(args.source, args.target, repo=ROOT, operating_point=args.operating_point, replace=args.replace)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        print(f"Install refused: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
