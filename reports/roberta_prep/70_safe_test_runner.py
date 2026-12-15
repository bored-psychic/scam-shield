"""Step 10: run a hand-picked subset of the EXISTING tests under an audit hook. No test is edited, skipped or weakened.

Run:  SHIELD_TEXT_HEAD=<unset|baseline> .venv/bin/python -I -B reports/roberta_prep/70_safe_test_runner.py <tld_cache_dir> <basetemp_dir> <test file> [<test file> ...]

Only files that were first grep-checked to contain no reference to data/real, data/collected, data/probe, real_test_v1, eval_real, realguard, pool.csv or label_me
are passed in (see report). The hook additionally denies: those paths, network sockets, imports of realguard / eval_real / finetune / intake_*, and any write inside
the repository outside reports/roberta_prep (so a test that tries to write into tests/, src/, docs/, models/, data/ fails loudly instead of changing the repo).
"""
import os, pathlib, sys

sys.dont_write_bytecode = True
ROOT = pathlib.Path("/Users/kiyo/scam-project")
OUT = ROOT / "reports/roberta_prep"
NEVER_IMPORT = {"realguard", "eval_real", "finetune", "calibrate_text_head", "intake_real", "intake_screens"}
DENIED = []


def audit(event, args):
    if event.startswith(("socket.connect", "socket.getaddrinfo", "socket.sendto", "socket.bind", "http.client.")):
        DENIED.append(event)
        raise PermissionError("network denied")
    if event == "import" and args and str(args[0]).split(".")[0] in NEVER_IMPORT:
        DENIED.append(f"import {args[0]}")
        raise PermissionError(f"import of {args[0]} denied")
    if event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, os.PathLike)):
        p = os.path.abspath(os.fsdecode(args[0]))
        if any(x in p for x in ("/data/real", "/data/collected", "/data/probe")) or p.endswith("/eval_real.py"):
            DENIED.append(f"{event} protected")
            raise PermissionError("protected input denied")
        if event == "open" and len(args) > 1 and isinstance(args[1], str) and any(c in args[1] for c in "wax+"):
            if str(ROOT) in p and not p.startswith(str(OUT)):
                DENIED.append(f"write {pathlib.Path(p).relative_to(ROOT)}")
                raise PermissionError("write inside the repo outside reports/roberta_prep denied")


sys.addaudithook(audit)


def main(tld_cache, basetemp, *files):
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TLDEXTRACT_CACHE=tld_cache, TOKENIZERS_PARALLELISM="false", CUDA_VISIBLE_DEVICES="",
                      SHIELD_TEXT_DEVICE="cpu", PYTHONDONTWRITEBYTECODE="1")
    os.chdir(ROOT)
    import pytest
    code = pytest.main(["-q", "-p", "no:cacheprovider", f"--basetemp={basetemp}", "--rootdir", str(ROOT), *files])
    print(f"PYTEST_EXIT={int(code)} head={'baseline' if os.environ.get('SHIELD_TEXT_HEAD') == 'baseline' else 'default(muril)'} denied_events={DENIED}")
    return int(code)


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
