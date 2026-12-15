"""Stage, and on request upload, what the Hugging Face Space needs (deploy/README.md). Run on the Mac from the repo root.

    .venv/bin/python deploy/pack_bundle.py --user NAME                 # build the frontend, stage into deploy/out/, list it. Uploads nothing.
    .venv/bin/python deploy/pack_bundle.py --user NAME --upload        # the same, then upload:
        deploy/out/bundle -> NAME/scam-shield-runtime  (PRIVATE model repo: code, built site, models, link lists, RBI list)
        deploy/out/space  -> NAME/scam-shield          (Docker Space: Dockerfile, start.sh, README, requirements.txt; no data, no code)
    .venv/bin/python deploy/pack_bundle.py --user NAME --upload --bundle-only   # the private bundle only (a server, deploy/out/server)

Only an explicit allow-list is copied. Project rules: nothing under data/real/ or data/collected/ (the family-phone SMS and the POOL), no probe
or training data, no keys or .env files. The script stops if a staged path breaks that, and the private repo must report private=True before
anything is uploaded to it. The Hugging Face token comes from `hf auth login` (stored by huggingface_hub), never from this script.
"""
import argparse, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deploy" / "out"
TEXT_MODEL = "models/finetune/roberta_len128_b64_20261117T121457883495Z"   # the default text head since D51 (shield.config.ROBERTA_DIR)
FILES = ["models/url_head.joblib", "models/text_baseline.joblib", f"{TEXT_MODEL}/shield_meta.json",
         "data/final/gambling_domains.tsv", "data/final/gambling_platform_hosts.tsv", "data/final/gambling_india.json",
         "data/reference/rbi_digital_lending_apps.json", "data/reference/rbi_digital_lending_apps.meta.json"]
DIRS = ["frontend/dist", "models/apk", "models/calibration", f"{TEXT_MODEL}/model", "data/final/linklists"]
TRACKED = ["src", "docs/reference", "pyproject.toml", "requirements.txt"]   # code: git-tracked files only
FORBIDDEN = ("data/real", "data/collected", "data/probe", "pool.csv", ".env", "label_me", "real_test")
DATA_FORBIDDEN = ("messages", "split_map", "urls.csv", "apps.csv")   # training tables, checked on data/ paths only
AGENT_FILES = ("CLAUDE.md", "AGENTS.md")   # agent notes stay out of every upload
SPACE_FILES = ["deploy/hf/Dockerfile", "deploy/hf/start.sh", "deploy/hf/README.md", "requirements.txt"]
SERVER_FILES = ["deploy/hf/Dockerfile", "deploy/hf/start.sh", "requirements.txt", "deploy/vm/docker-compose.yml", "deploy/vm/Caddyfile",
                "deploy/vm/env.example"]   # deploy/out/server: copy this folder to a Linux server (deploy/README.md)


def tracked(paths):
    out = subprocess.run(["git", "ls-files", "-z", "--", *paths], cwd=ROOT, check=True, capture_output=True).stdout
    return [p for p in out.decode().split("\0") if p]


def stage():
    if OUT.exists():
        shutil.rmtree(OUT)
    bundle, space = OUT / "bundle", OUT / "space"
    files = tracked(TRACKED) + FILES
    for d in DIRS:
        if not (ROOT / d).is_dir():
            sys.exit(f"missing {d}")
        files += [str(p.relative_to(ROOT)) for p in (ROOT / d).rglob("*") if p.is_file() and p.name != ".DS_Store" and "__pycache__" not in p.parts]
    files = [f for f in files if Path(f).name not in AGENT_FILES]
    bad = [f for f in files if any(x in f for x in FORBIDDEN) or (f.startswith("data/") and any(x in f for x in DATA_FORBIDDEN))]
    if bad:
        sys.exit(f"refusing: forbidden paths would be staged: {bad[:5]}")
    for f in files:
        src = ROOT / f
        if not src.is_file():
            sys.exit(f"missing {f}")
        dst = bundle / f
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    for folder, names in ((space, SPACE_FILES), (OUT / "server", SERVER_FILES)):
        for f in names:
            dst = folder / Path(f).name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / f, dst)
    size = sum(p.stat().st_size for p in bundle.rglob("*") if p.is_file())
    groups = {}
    for f in files:
        parts = f.split("/")
        key = "/".join(parts[:3] if parts[0] in ("data", "models") and len(parts) > 3 else parts[:2] if len(parts) > 2 else parts[:1])
        groups[key] = groups.get(key, 0) + 1
    print(f"bundle: {len(files)} files, {size / 1e6:.0f} MB")
    for k, n in sorted(groups.items()):
        print(f"  {k}: {n}")
    print(f"space: {', '.join(Path(f).name for f in SPACE_FILES)}")
    print(f"server: {', '.join(Path(f).name for f in SERVER_FILES)}")
    return bundle, space


def upload(user, bundle, space, bundle_only=False):
    from huggingface_hub import HfApi
    api = HfApi()
    runtime, site = f"{user}/scam-shield-runtime", f"{user}/scam-shield"
    api.create_repo(runtime, repo_type="model", private=True, exist_ok=True)
    if not api.repo_info(runtime, repo_type="model").private:
        sys.exit(f"refusing: {runtime} exists and is not private. Make it private on huggingface.co first.")
    api.upload_folder(repo_id=runtime, repo_type="model", folder_path=str(bundle), commit_message="Scam Shield runtime bundle",
                      delete_patterns=["*"])
    print(f"uploaded the bundle to {runtime} (private)")
    if bundle_only:
        return
    api.create_repo(site, repo_type="space", space_sdk="docker", private=False, exist_ok=True)
    api.upload_folder(repo_id=site, repo_type="space", folder_path=str(space), commit_message="Scam Shield Space")
    print(f"uploaded the Space files to {site}; it builds now: https://huggingface.co/spaces/{site}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--user", required=True, help="your Hugging Face user name")
    ap.add_argument("--upload", action="store_true")
    ap.add_argument("--bundle-only", action="store_true", help="with --upload: upload the private bundle, not the Space (for a server)")
    ap.add_argument("--no-build", action="store_true", help="use the existing frontend/dist")
    a = ap.parse_args()
    if not a.no_build:
        subprocess.run(["npm", "run", "build"], cwd=ROOT / "frontend", check=True)
    bundle, space = stage()
    if a.upload:
        upload(a.user, bundle, space, a.bundle_only)
    else:
        print("\nNothing uploaded. Check the list above, then rerun with --upload.")


if __name__ == "__main__":
    main()
