"""Owner-run local permission-model and permission-count checks."""
import argparse
from collections import Counter
import json
import multiprocessing
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

WORKER_MEMORY_MIB = 1536


def _memory_worker(conn):
    from shield.apps import features_v2, permission_model as pm
    from shield.apps.worker import peak_rss_bytes

    with conn:
        loaded = pm.load_bundle(pm.MODEL_BASE, recipe=features_v2)
        conn.send(peak_rss_bytes() if loaded is not None else None)


def memory():
    ctx = multiprocessing.get_context("spawn")
    receiver, sender = ctx.Pipe(duplex=False)
    worker = ctx.Process(target=_memory_worker, args=(sender,))
    with receiver, sender:
        worker.start()
        sender.close()
        try:
            rss = receiver.recv() if receiver.poll(60) else None
        except EOFError:
            rss = None
        finally:
            worker.join(2)
            if worker.is_alive():
                worker.kill()
                worker.join()
        if rss is None or worker.exitcode != 0:
            raise ValueError("The worker did not load the installed bundle and return its peak RSS.")
    peak = rss / (1024 ** 2)
    print(json.dumps({"peak_mib": peak, "limit_mib": WORKER_MEMORY_MIB,
                      "headroom_mib": WORKER_MEMORY_MIB - peak}))
    return int(peak > WORKER_MEMORY_MIB)


def demo():
    from shield.apps.apk import check_apk
    from shield.apps.apk_format import MAX_BYTES
    from shield.apps.features_v2 import MAX_PERMISSIONS
    from shield.apps.permission_classifier import capture_diagnostics

    rows = []
    for path in sorted((ROOT / "data/demo_apks").iterdir()):
        if path.suffix.lower() != ".apk" or path.is_symlink() or not path.is_file():
            continue
        with path.open("rb") as stream, capture_diagnostics() as outcome:
            report = check_apk(stream.read(MAX_BYTES + 1))
        rows.append({"file": path.name, **outcome,
                     "flagged": any(e.id == "apps.permission_profile" for e in report.evidence)})
    if not rows:
        raise ValueError("No local demo APKs were found.")

    output = ROOT / "models/apk/lv5"
    output.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=output, delete=False) as stream:
        stage = Path(stream.name)
    try:
        stage.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
        stage.replace(output / "lv5b_demo_checks.json")
    finally:
        stage.unlink(missing_ok=True)
    scores = [row["raw_score"] for row in rows if row["raw_score"] is not None]
    counts = [row["permission_count"] for row in rows if row["permission_count"] is not None]
    print(json.dumps({"files": len(rows), "reasons": Counter(row["reason"] for row in rows),
                      "score_range": [min(scores), max(scores)] if scores else None,
                      "flagged": sum(row["flagged"] for row in rows),
                      "above_4096": sum(count > MAX_PERMISSIONS for count in counts),
                      "max_permission_count": max(counts, default=None)}))
    return 0


_BENCH_SIDES = {
    "A train": "train", "A validation": "validation",
    "B train": "time_train", "B validation": "time_validation",
}


def _bench_membership(harness, name):
    if name not in _BENCH_SIDES.values():
        raise harness.ForbiddenRead("Only train and validation memberships are allowed.")
    # The ordinary time loader consults final_holdout to check key overlap.
    # These read-only counts need only the four digest-verified memberships.
    return harness.splits._verified_membership(name)


def bench4096():
    import apk_models as harness

    root, _ = harness.check_environment()
    with harness.guarded(root) as guard:
        guard.holdout = None
        if guard.data_root == harness.splits.ROOT.resolve():
            guard.allowed[Path("data/sources.yaml")] = "tracked source manifest"
        members = {side: _bench_membership(harness, name) for side, name in _BENCH_SIDES.items()}
        sources = harness._sources()
        counts = harness.flood_counts({side: harness._select(frame, sources)[0] for side, frame in members.items()})
    for (side, column, label), row in counts.items():
        print(json.dumps({"side": side, "column": column, "class": label, **row}))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("check", choices=("memory", "demo", "bench4096"))
    args = parser.parse_args(argv)
    try:
        return {"memory": memory, "demo": demo, "bench4096": bench4096}[args.check]()
    except (OSError, RuntimeError, ValueError) as error:
        message = "The local demo check could not finish." if args.check == "demo" else str(error)
        print(message, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
