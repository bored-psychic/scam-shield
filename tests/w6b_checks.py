"""Sequential W6b golden runs and a model-free acceptance freshness gate.

All console output is aggregate-only. Golden records contain permitted pre-phone
fixtures and stay in an exclusively created directory outside the repository.
"""
import argparse
import contextlib
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
EXPECTED = 5728
HEADS = ("muril", "baseline")
ENV = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
       "HF_HUB_DISABLE_TELEMETRY": "1", "TOKENIZERS_PARALLELISM": "false",
       "SHIELD_TEXT_DEVICE": "cpu", "SHIELD_LIVE_CHECKS": "0"}
BACKEND = ("src/shield/api/main.py", "src/shield/contracts.py",
           "src/shield/apps/__init__.py", "src/shield/apps/catalog.py",
           "src/shield/apps/catalog.json", "src/shield/apps/context.py",
           "src/shield/apps/engine.py", "src/shield/apps/advice.py",
           "tests/test_apps.py", "tests/test_api.py", "tests/test_contracts.py",
           "tests/w6b_checks.py")
FIXTURES = ("data/final/messages.csv", "data/final/split_map.csv",
            "tests/tricky_inputs.py", "src/shield/examples.py",
            "docs/demo/demo_set.json", "tests/golden_w1.py")
SPLIT_SHA = "8263df1c304de7154290f57f648387ddc396cab303630753aa40200619bd4e6c"
SOURCES = {"india_fraud_final", "scam_ham_india", "web_scams", "uci_sms_spam",
           "phishing_email", "ealvaradob_phishing", "fake_job_postings",
           "scam_dialogue", "synth_india", "translated_indic",
           "cmu_hinglish_dog", "hinglish_conversations"}


def require(ok):
    if not ok:
        raise ValueError("Incomplete or inconsistent acceptance evidence")


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fingerprints():
    # Source freshness, not import-impact tooling. All shared backend source is
    # relevant to the unchanged message/link guarantee; exclude documentation.
    paths = set(BACKEND) | {str(p.relative_to(ROOT)) for p in (ROOT / "src/shield").rglob("*")
                            if p.is_file() and p.suffix in (".py", ".json")}
    paths.update(("src/textprep.py", "src/pii.py", "src/url_features.py", "tests/golden_w1.py", "tests/tricky_inputs.py"))
    return {p: sha(ROOT / p) for p in sorted(paths)}


def write_new(path, obj):
    with open(path, "x", encoding="utf-8") as f:
        json.dump(obj, f, sort_keys=True, indent=2)
        f.write("\n")


@contextlib.contextmanager
def silent():
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            yield
    finally:
        logging.disable(previous)


@contextlib.contextmanager
def no_network():
    attempts = []
    def refuse(*args, **kwargs):
        attempts.append(1)
        raise OSError("Network disabled")
    with contextlib.ExitStack() as stack:
        for name in ("create_connection", "getaddrinfo", "gethostbyname"):
            stack.enter_context(patch.object(socket, name, refuse))
        for name in ("connect", "connect_ex"):
            stack.enter_context(patch.object(socket.socket, name, refuse))
        yield attempts
    require(not attempts)


def preflight():
    # Inspect provenance only, never print rows or category values. The fixed
    # v2 map and complete known-source coverage exclude phones_pool inputs.
    import pandas as pd
    require(sha(ROOT / "data/final/split_map.csv") == SPLIT_SHA)
    d = pd.read_csv(ROOT / "data/final/messages.csv", usecols=["source"])
    require(len(d) == 49931 and d.source.isin(SOURCES).all())


def identity(gw):
    from shield import config
    kind, weights, fallback = config.text_head_choice()
    require(fallback is None)
    files = {p: sha(ROOT / p) for p in FIXTURES}
    # Hash model/config resources read-only; never load an alternative model.
    models = {"text": sha(weights), "url": sha(config.URL_MODEL_PATH)}
    if kind == config.MURIL_KIND:
        models.update({str(p.relative_to(config.MURIL_DIR)): sha(p)
                       for p in config.MURIL_DIR.rglob("*") if p.is_file()
                       and (p.parent.name == "model" or p.name == "shield_meta.json")})
    resources = {str(p.relative_to(ROOT)): sha(p) for p in (ROOT / "src/shield/links").glob("*.json")}
    resources.update({str(p.relative_to(ROOT)): sha(p) for p in config.LINKLISTS_DIR.rglob("*") if p.is_file()})
    for p in (config.GAMBLING_DOMAINS_PATH, config.GAMBLING_PLATFORM_HOSTS_PATH, config.GAMBLING_INDIA_PATH):
        resources[str(p.relative_to(ROOT))] = sha(p)
    settings = {k: v for k, v in vars(config).items() if k.isupper() and isinstance(v, (str, int, float, bool, tuple))}
    settings.update(ENV)
    settings["config_sha256"] = sha(ROOT / "src/shield/config.py")
    sets = gw.collect()
    coverage = {k: len(v) for k, v in sets.items()}
    require(sum(coverage.values()) == EXPECTED and set(coverage) == set(gw.SETS))
    h = hashlib.sha256()
    for group in gw.SETS:
        for id_, text in sets[group]:
            h.update(json.dumps([group, id_, text], ensure_ascii=False).encode())
    return {"kind": kind, "models": models, "settings": settings,
            "fixtures": files, "resources": resources, "coverage": coverage,
            "inputs_sha256": h.hexdigest()}


def child(out, head, phase):
    # Installed tldextract.cache.get_cache_dir() supports an empty value. The
    # project already specifies suffix_list_urls=(); only disk locking changes.
    os.environ["TLDEXTRACT_CACHE"] = ""
    import golden_w1 as gw
    require(all(os.environ.get(k) == v for k, v in ENV.items()))
    require(os.environ.get("SHIELD_TEXT_HEAD") == head)   # set explicitly for both heads: since D51 an unset head loads RoBERTa
    with silent(), no_network():
        preflight()
        ident = identity(gw)
        require(ident["kind"] == ("muril" if head == "muril" else "tfidf-lr"))
        gw.OUT_DIR = str(out)
        gw.REPORT_PATH = str(out / "optional_w1_report.md")
        gw.CT08_PATH = str(out / "optional_ct08.json")
        gw.no_network = no_network  # also count attempts the router might catch
        target = out / f"{phase}_{head}.jsonl"
        require(not target.exists())
        gw.run(phase, False)  # actual W1 runner and actual collect(), unchanged
        coverage, h, n = {}, hashlib.sha256(), 0
        with target.open() as f:
            for line in f:
                row = json.loads(line)
                coverage[row["set"]] = coverage.get(row["set"], 0) + 1
                h.update(json.dumps([row["set"], row["id"]]).encode())
                n += 1
        require(n == EXPECTED and coverage == ident["coverage"])
        write_new(out / f"{phase}_{head}.meta.json", {"head": head, "phase": phase,
                  "count": n, "identity": ident, "record_sha256": sha(target),
                  "order_sha256": h.hexdigest()})
    print(f"{phase} {head}: {n} inputs, network attempts 0", flush=True)


def run_phase(out, phase):
    require(out.is_absolute() and ROOT not in out.parents)
    if phase == "before":
        out.mkdir(mode=0o700)  # exclusive: collision is an error, never overwrite
    else:
        require(out.is_dir())
    for head in HEADS:
        require(not (out / f"{phase}_{head}.jsonl").exists())
        env = dict(os.environ)
        env.update(ENV)
        env["SHIELD_TEXT_HEAD"] = head   # muril or baseline, never the default (RoBERTa since D51)
        result = subprocess.run([sys.executable, __file__, "_run", "--out", str(out),
                                 "--head", head, "--phase", phase], env=env, cwd=ROOT)
        require(result.returncode == 0)


AGE = re.compile(r"updated \d+ (?:h|days) ago")


def normalize(value, path=()):
    """Only Report.meta.ms and link freshness sources; keep every schema/input/detail.

    Source freshness can occur inside router checks/facts and Report link facts.
    Never normalize submitted text, quotes, IDs, reasons or arbitrary strings.
    """
    counts = {"timing": 0, "freshness": 0}
    def walk(v, trail):
        if isinstance(v, dict):
            return {k: walk(x, trail + (k,)) for k, x in v.items()}
        if isinstance(v, list):
            return [walk(x, trail + ("[]",)) for x in v]
        if trail[-2:] == ("meta", "ms") and v is not None:
            counts["timing"] += 1
            return None
        if trail and trail[-1] == "source" and isinstance(v, str):
            result, n = AGE.subn("updated N elapsed", v)
            counts["freshness"] += n
            return result
        return v
    return walk(value, path), counts


def compare(out):
    result = {"directory": str(out), "heads": {}}
    for head in HEADS:
        metas = [json.loads((out / f"{phase}_{head}.meta.json").read_text()) for phase in ("before", "after")]
        b, a = metas
        require(b["identity"] == a["identity"] and b["order_sha256"] == a["order_sha256"])
        for phase, meta in zip(("before", "after"), metas):
            require(meta["head"] == head and meta["phase"] == phase and meta["count"] == EXPECTED)
            require(meta["record_sha256"] == sha(out / f"{phase}_{head}.jsonl"))
        stats = {"count": 0, "router_differences": 0, "report_differences": 0,
                 "normalizations": {"timing": 0, "freshness": 0}, "coverage": {}}
        from itertools import zip_longest
        with (out / f"before_{head}.jsonl").open() as fb, (out / f"after_{head}.jsonl").open() as fa:
            for x, y in zip_longest(fb, fa):
                require(x is not None and y is not None)
                x, y = json.loads(x), json.loads(y)
                require((x["set"], x["id"]) == (y["set"], y["id"]))
                stats["count"] += 1
                stats["coverage"][x["set"]] = stats["coverage"].get(x["set"], 0) + 1
                for part in ("router", "report"):
                    nx, cx = normalize(json.loads(x[part]))
                    ny, cy = normalize(json.loads(y[part]))
                    stats[f"{part}_differences"] += nx != ny
                    for k in cx:
                        stats["normalizations"][k] += cx[k] + cy[k]
        require(stats["count"] == EXPECTED and stats["coverage"] == b["identity"]["coverage"])
        result["heads"][head] = stats
        print(f"{head}: " + json.dumps(stats, sort_keys=True), flush=True)
    write_new(out / "comparison.json", result)
    require(all(not s["router_differences"] and not s["report_differences"] for s in result["heads"].values()))
    return result


def gate(report):
    text = report.read_text()
    blocks = re.findall(r"```json\n(.*?)\n```", text, re.S)
    require(len(blocks) == 1)
    d = json.loads(blocks[0])
    require(d["acceptance"] == "W6b-B1a-v1" and d["status"] == "READY")
    require(d["schema"] == "6" and d["complete"] is True)
    require(d["fingerprints"] == fingerprints())
    checks = d["checks"]
    required = {"golden_before", "pytest_default", "pytest_baseline", "golden_after", "golden_compare", "whitespace", "scope"}
    require(set(checks) == required)
    require(all(c["exit"] == 0 and c["executed"] is True and c["command"] for c in checks.values()))
    for name in ("pytest_default", "pytest_baseline"):
        require(checks[name]["passed"] > 3 and checks[name]["failed"] == 0)
        require(all(f"{k}={v}" in checks[name]["command"] for k, v in ENV.items()))
    out = Path(d["golden_directory"])
    require(out.is_absolute() and ROOT not in out.parents)
    require(sha(out / "comparison.json") == d["comparison_sha256"])
    comparison = json.loads((out / "comparison.json").read_text())
    require(comparison == d["golden"] and comparison["directory"] == str(out))
    require(set(comparison["heads"]) == set(HEADS))
    for head, stats in comparison["heads"].items():
        require(stats["count"] == EXPECTED and not stats["router_differences"] and not stats["report_differences"])
        metas = []
        for phase in ("before", "after"):
            meta = json.loads((out / f"{phase}_{head}.meta.json").read_text())
            require(meta["count"] == EXPECTED and meta["identity"]["coverage"] == stats["coverage"])
            require(meta["record_sha256"] == sha(out / f"{phase}_{head}.jsonl"))
            metas.append(meta)
        require(metas[0]["identity"] == metas[1]["identity"])
    print("READY: acceptance complete; backend fingerprints and golden evidence current")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=("golden-before", "golden-after", "golden-compare", "gate", "_run"))
    p.add_argument("--out", type=Path)
    p.add_argument("--report", type=Path)
    p.add_argument("--head", choices=HEADS)
    p.add_argument("--phase", choices=("before", "after"))
    args = p.parse_args()
    try:
        if args.command == "gate":
            gate(args.report)
        elif args.command == "_run":
            child(args.out, args.head, args.phase)
        elif args.command == "golden-compare":
            compare(args.out)
        else:
            run_phase(args.out, args.command.split("-")[1])
    except BaseException as e:
        print(f"BLOCKED: {type(e).__name__}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
