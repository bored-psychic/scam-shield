"""Run focused email/golden tests offline with protected-file denial on macOS."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
FILES = ["tests/test_email.py", "tests/test_api.py", "tests/test_contracts.py", "tests/test_lang.py",
         "tests/test_demo.py", "tests/test_sample_chips.py", "tests/test_tricky_inputs.py",
         "tests/golden"]
# --head -> SHIELD_TEXT_HEAD (None = unset). Since D51 the default is RoBERTa; MuRIL (the rollback) and the TF-IDF baseline are always set
# explicitly, so no run relies on what "default" means. The tests pick their locks by the head the process loaded.
HEADS = {"default": None, "muril": "muril", "roberta": "roberta", "baseline": "baseline"}
ALL = ("default", "muril", "baseline")   # every head once: RoBERTa through the default path, then MuRIL, then TF-IDF


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--head", choices=("all", *HEADS), default="all")
    args = parser.parse_args()
    if sys.platform != "darwin" or not shutil.which("sandbox-exec"):
        parser.error("This runner requires macOS sandbox-exec to enforce no network/protected-file access.")
    # Resolve only the repository root, never the protected directory itself.
    protected = str(ROOT / "data" / "real").replace('\\', '\\\\').replace('"', '\\"')
    profile = f'(version 1) (allow default) (deny network*) (deny file-read* file-write* (subpath "{protected}"))'
    for head in (ALL if args.head == "all" else (args.head,)):
        env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
        env["PYTHONPATH"] = str(ROOT / "tests" / "golden") + os.pathsep + env.get("PYTHONPATH", "")
        env.pop("SHIELD_TEXT_HEAD", None)
        if HEADS[head]:
            env["SHIELD_TEXT_HEAD"] = HEADS[head]
        command = [str(ROOT / ".venv/bin/python"), "-m", "pytest", "-q", "-s", "-p", "email_golden", *FILES]
        print(f"Head: {head} (SHIELD_TEXT_HEAD={HEADS[head] or 'unset'}); command: {' '.join(command)}", flush=True)
        result = subprocess.run(["sandbox-exec", "-p", profile, *command], cwd=ROOT, env=env)
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
