"""Check the 69 synthetic message and link Reports against an offline reference.

From the checkout under test, run this script with SHIELD_TEXT_HEAD=muril and
    after --reference reports/golden_message_links/default.json
Then set SHIELD_TEXT_HEAD=baseline and use baseline.json. default.json holds MuRIL's
Reports (recorded when MuRIL was the default head); since D51 the default is RoBERTa,
which has no reference here, so the head must be named. If the model and
list files are in a different checkout, pass its path with --runtime-inputs.
Use before only on a reviewed commit to create a new reference file.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys


COUNT = 69
AGE = re.compile(r"\bupdated -?\d+ (?:h|days) ago\b")
PROTECTED = {"real_test_v1.csv", "final_holdout.csv", "time_dev_test.csv", "dev_test.csv", "families.csv"}
RUNTIME_PATHS = ("TEXT_MODEL_PATH", "URL_MODEL_PATH", "MURIL_DIR", "GAMBLING_INDIA_PATH",
                 "GAMBLING_DOMAINS_PATH", "GAMBLING_PLATFORM_HOSTS_PATH", "LINKLISTS_DIR")


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def normalize(value):
    if isinstance(value, dict):
        result = {key: normalize(item) for key, item in value.items()}
        if result.get("key") in ("lists", "popularity") and isinstance(result.get("source"), str):
            result["source"] = AGE.sub("updated <relative age>", result["source"])
        return result
    if isinstance(value, list):
        return [normalize(item) for item in value]
    return value


def install_guard():
    attempts = []

    def audit(event, args):
        if event in ("open", "os.scandir", "os.listdir") and isinstance(args[0], (str, bytes)):
            path = Path(os.fsdecode(args[0])).resolve()
            if path.name in PROTECTED or any(pair == ("data", "real") for pair in zip(path.parts, path.parts[1:])):
                attempts.append("protected file access")
                raise PermissionError("Protected file access denied")
        if (event in ("socket.connect", "socket.bind", "socket.sendto", "socket.sendmsg")
                and args[0].family in (socket.AF_INET, socket.AF_INET6)
                or event in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr")):
            caller = sys._getframe(1).f_code
            if (event == "socket.bind" and caller.co_name == "_has_ipv6"
                    and Path(caller.co_filename).name == "connection.py"):
                raise OSError("Local IPv6 capability probe disabled")
            attempts.append(event)
            raise PermissionError("Network access denied")

    sys.addaudithook(audit)
    return attempts


def capture(checkout, runtime_inputs, head, attempts):
    os.environ.update(SHIELD_LIVE_CHECKS="0", SHIELD_HASH_LOOKUP_ENABLED="0", SHIELD_APK_WORKERS="0",
                      HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TRANSFORMERS_OFFLINE="1")
    for key in ("SHIELD_APK_DATA_ROOT", "SHIELD_APK_FINAL_HOLDOUT", "SHIELD_HASH_API_KEY", "SAFE_BROWSING_KEY"):
        os.environ.pop(key, None)
    os.environ["SHIELD_TEXT_HEAD"] = "baseline" if head == "baseline" else "muril"   # never the default (RoBERTa since D51)
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(checkout / "src"), str(checkout / "tests")]

    from shield import config
    if config.ROOT != checkout:
        raise RuntimeError("The app imported from a different checkout")
    if runtime_inputs != checkout:
        for name in RUNTIME_PATHS:
            path = getattr(config, name)
            setattr(config, name, runtime_inputs / path.relative_to(checkout))
    expected_kind = config.MURIL_KIND if head == "default" else config.TEXT_MODEL_KIND
    if config.text_head_choice()[0] != expected_kind:
        raise RuntimeError(f"The {head} model is unavailable")

    from test_api import INPUTS, TestClient, app, check, without_ms

    if len(INPUTS) != COUNT or len({case["id"] for case in INPUTS}) != COUNT:
        raise RuntimeError(f"Expected {COUNT} distinct synthetic input IDs")
    reports = {}
    with TestClient(app) as client:
        for case in INPUTS:
            response = check(client, "auto", text=case["text"])
            if response.status_code != 200:
                raise RuntimeError(f"{case['id']} returned HTTP {response.status_code}")
            report = without_ms(response.json())
            reports[case["id"]] = digest(normalize(report))
    if attempts:
        raise RuntimeError(f"Offline guard blocked {len(attempts)} attempt(s)")
    return {"schema_version": 1, "head": head, "inputs_sha256": digest(INPUTS), "reports": reports}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("before", "after"))
    parser.add_argument("--checkout", type=Path, default=Path.cwd())
    parser.add_argument("--runtime-inputs", type=Path)
    parser.add_argument("--reference", type=Path, required=True)
    args = parser.parse_args()
    checkout = args.checkout.resolve()
    runtime_inputs = (args.runtime_inputs or checkout).resolve()
    head = {"muril": "default", "baseline": "baseline"}.get(os.environ.get("SHIELD_TEXT_HEAD", ""))
    if head is None:
        parser.error("SHIELD_TEXT_HEAD must be muril or baseline (the default head is RoBERTa since D51; it has no reference here)")
    attempts = install_guard()
    if args.mode == "before":
        subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "src", "tests"], cwd=checkout, check=True)
        status = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=all", "--", "src", "tests"],
                                         cwd=checkout)
        if status:
            parser.error("Capture requires committed source and fixtures")
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=checkout, text=True).strip()
        snapshot = capture(checkout, runtime_inputs, head, attempts)
        with args.reference.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps({**snapshot, "source_commit": commit}, indent=2, sort_keys=True) + "\n")
        print(f"{head}: {COUNT} Reports captured from {commit[:7]}, 0 network attempts")
        return 0

    reference = json.loads(args.reference.read_text(encoding="utf-8"))
    snapshot = capture(checkout, runtime_inputs, head, attempts)
    if any(snapshot[key] != reference.get(key) for key in ("schema_version", "head", "inputs_sha256")):
        parser.error("Reference schema, text head or synthetic inputs differ")
    old, new = reference["reports"], snapshot["reports"]
    changed = sorted(key for key in old.keys() | new.keys() if old.get(key) != new.get(key))
    for key in changed:
        print(f"Report differs: {key}")
    print(f"{head}: {COUNT} Reports, {len(changed)} differences, 0 network attempts")
    return int(bool(changed))


if __name__ == "__main__":
    sys.exit(main())
