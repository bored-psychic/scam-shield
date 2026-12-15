"""P1 only: private, offline development-pool severity projection.

Only this script opens pool.csv. Raw rows and router/Report objects stay in a
fresh, silent, read-only worker for each head. The parent receives checked
numeric/categorical records through a pipe and exclusively publishes aggregates.
--self-test uses invented records only; --verify reads the finished report only.
"""
import os
import sys

sys.dont_write_bytecode = True
os.environ.update(
    PYTHONDONTWRITEBYTECODE="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
    HF_HUB_DISABLE_TELEMETRY="1", HF_HUB_DISABLE_PROGRESS_BARS="1",
    DO_NOT_TRACK="1", TOKENIZERS_PARALLELISM="false", TLDEXTRACT_CACHE="",
    PYTORCH_ENABLE_MPS_FALLBACK="0", TORCHINDUCTOR_FORCE_DISABLE_CACHES="1",
    LOKY_MAX_CPU_COUNT="1",
)
import ast
import builtins
import csv
import hashlib
import json
import math
import re
import subprocess
import warnings
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports/pool_counterfactual_v1.md"
POOL = ROOT / "data/collected/phones/pool.csv"
LEVELS = ("no_warning_signs", "suspicious", "likely_scam", "cant_judge", "promotional")
FLAG = {"suspicious", "likely_scam"}
HEADS = ("muril", "baseline")
CATS = {
    "sender_kind": {"dlt_header", "short_code", "mobile_number", "other", "n/a"},
    "kw_bucket": {"investment", "task", "loan", "kyc-bank", "delivery", "other"},
    "label_priority": {"1", "2", "3", "4"},
    "language": {"en", "hi", "kn", "hinglish", "mixed", "unknown"},
}
COLUMNS = {
    "id", "text", "label", "language", "category", "overlap", "source_row_hash",
    "source", "source_type", "sender_kind", "group_id", "group_size",
    "label_priority", "kw_bucket", "provenance", "is_synthetic",
}
REQUIRED = {"text", "label", "sender_kind"}
OPTIONAL = ("group_id", "kw_bucket", "label_priority", "language")
BLOCKERS = ("non_header", "non_likely", "missing_model", "rule_hit", "bad_link", "unresolved")
RECORD_KEYS = {"row", "label", "group", *CATS, "router", "a", "b", "mask",
               "eligible", "unknown_link", "pending_link", "status"}
SEED, REPS = 20261105, 2000
BEGIN = "<!-- POOL_COUNTERFACTUAL_AGGREGATES_V1_BEGIN -->"
END = "<!-- POOL_COUNTERFACTUAL_AGGREGATES_V1_END -->"
COMPLETE = "P1_COUNTERFACTUAL_COMPLETE_V1"
METRIC_ORDER = ("TP", "FP", "TN", "FN", "precision", "recall", "F1", "false_alarm_rate")
MODEL_ORDER = ("text_sha256", "url_sha256", "metadata_sha256", "head", "loaded_kind", "device",
               "mask_version", "text_thresholds", "url_thresholds", "url_alone_max",
               "lang_cap", "safety_cap", "fold", "invest_rules")
BOOTSTRAP_ORDER = (
    *(prefix + key for prefix in ("A_", "B_", "delta_") for key in METRIC_ORDER),
    *(f"{prefix}_{y}" for y in (0, 1) for prefix in
      ("A_likely", "B_likely", "delta_likely", "transition_share", "transition_mass")),
    *(f"{prefix}_{y}" for y in (0, 1) for prefix in
      ("transition_row_count", "transition_row_share")),
)
ERRORS = {n for n, v in vars(builtins).items()
          if isinstance(v, type) and issubclass(v, BaseException)} | {"ValidationError"}
SOURCES = (
    "src/pool_counterfactual.py", "src/shield/core/sender_rule.py",
    "src/shield/messages/sender.py", "src/shield/core/router.py",
    "src/shield/core/report.py", "src/shield/core/advice.py",
    "src/shield/contracts.py", "src/shield/config.py",
    "src/shield/messages/text_head.py", "src/shield/links/lexical.py",
    "src/textprep.py", "src/pii.py", "src/shield/core/fold.py",
    "src/shield/core/lang.py", "src/shield/messages/rules.py",
    "src/shield/messages/invest_rules.py", "src/shield/links/reputation.py",
)
SENDER_SUMMARY = (
    "D22 apply_sender takes the completed router dict, a parsed SenderID and the message; "
    "it mutates the dict level and attaches parsed sender/rule/previous-level/hard-risk metadata. "
    "It runs last, after models, rules, gambling, positive-link handling, language and safety caps. "
    "Hard-risk blockers are credential requests (OTP/PIN/CVV/password), PIN-to-receive, "
    "URL-model phishing level before the URL-alone cap (except P1/P2 positive links), "
    "link red flags, free-host lookalikes, gambling, legal/secrecy/cutoff/earning fear families, "
    "selected payment-demand cues and investment-rule hits. Any blocker prevents DLT softening. "
    "Without blockers, a parsed DLT suffix P sets Promotional at any starting level, including "
    "Cannot judge; S/T/G/no suffix and bare headers only cap Likely scam at Suspicious. "
    "Mobile senders never change level and add a reason only at a flagged level. Other senders "
    "change no level and add no rule reason. None, empty and whitespace senders are a no-op. "
    "The parser classifies format; it does not verify registration. report.py renders the router "
    "result, sender evidence and advice; it accepts neither pool sender_kind nor an independent "
    "sender_kind ceiling. Promotional neutralizes the message text warning and uses marketing advice."
)
UNAVAILABLE = (
    "The pool has no raw sender strings. sender_rule.py cannot be evaluated with the original "
    "senders on this pool. sender_kind does not recover the legacy parser result or promotional suffix."
)
TEST_COVERAGE = (
    "Source-inspected existing coverage: tests/test_sender.py P1 (parser), D1–D13 (decision table), "
    "H1–H2 (hard risks and payment-cue truncation), E1 (empty-sender identity), F1–F4 "
    "(fear families, benign promotional wording, password requests), R1 (reason slots); "
    "tests/test_contracts.py A16/A17 (empty-sender and sender invariants); tests/test_api.py "
    "T10/T11/T12 and /api/check T18 cover sender acceptance, identity and privacy. "
    "These tests were inspected, not executed. The golden_w1.py calling convention was "
    "inspected; its corpus and workflow were not run."
)


def error_class(exc):
    name = type(exc).__name__
    return name if name in ERRORS else "Exception"


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def canonical_ids():
    ids = set()
    for rel in ("src/shield/core/report.py", "src/shield/links/reputation.py",
                "src/shield/messages/invest_rules.py"):
        for node in ast.walk(ast.parse((ROOT / rel).read_text())):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if re.fullmatch(r"(?:rule|model|link|sender|lang|fold|tactic)\.[a-z_]+", node.value):
                    ids.add(node.value)
    ids.update("tactic." + t for t in ("authority", "urgency", "payment", "isolation"))
    return ids


def projection(level, sender, evidence, links):
    """Complete empty lists establish absence; None means missing observations.

    All rule.* evidence blocks, regardless of effect. Tactic/fold IDs do not.
    An observed cant_judge child is unknown, not a bad-link level.
    """
    unknown_sender = sender not in CATS["sender_kind"]
    missing = unknown_sender or evidence is None or links is None or level not in LEVELS
    hits = (
        not unknown_sender and sender != "dlt_header",
        level in LEVELS and level != "likely_scam",
        evidence is not None and "model.text" not in evidence,
        evidence is not None and any(e.startswith("rule.") for e in evidence),
        links is not None and any(l in FLAG for l in links),
        missing,
    )
    mask = sum(1 << i for i, hit in enumerate(hits) if hit)
    eligible = mask == 0
    return ("suspicious" if eligible else level), mask, eligible


def restrict_worker():
    """Audited Python offline/write guard, installed before app imports or pool IO.

    Matches the diagnosis worker's cache-probe handling; also denies protected
    paths, intake/evaluator imports, directory access and inherited-fd writes.
    This is an audit boundary for trusted installed libraries, not an OS sandbox.
    """
    null = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 1)
    os.dup2(null, 2)
    os.close(null)
    warnings.filterwarnings("ignore")
    import tempfile
    tempfile.tempdir = str(ROOT)  # Avoid tempfile discovery's create/delete probes.
    os.environ["TORCHINDUCTOR_CACHE_DIR"] = str(ROOT)
    counters = Counter()
    probes = Counter()

    def protected(path):
        if not isinstance(path, (str, bytes, os.PathLike)):
            return False
        p = os.path.abspath(os.fsdecode(path))
        # Check lexical path before resolving symlinks; never enumerate it.
        for candidate in (p, os.path.realpath(p)):
            parts = Path(candidate).parts
            if ("data", "real") in tuple(zip(parts, parts[1:])):
                return True
            if Path(candidate).name in {"real_test_v1.csv", "eval_real.py", "intake_real.py"}:
                return True
        return False

    def deny(kind):
        counters[kind] += 1
        # Only fixed source-module categories, never paths, frames or arguments.
        frame = sys._getframe(1)
        roots = {"urllib3", "torch", "transformers", "huggingface_hub", "tempfile",
                 "requests", "tldextract", "numpy", "scipy", "sklearn", "joblib"}
        origins = set()
        while frame is not None:
            module = frame.f_globals.get("__name__", "").split(".", 1)[0]
            if module in roots:
                origins.add(module)
            frame = frame.f_back
        del frame
        for origin in origins or {"other"}:
            probes[kind + ":" + origin] += 1
        raise PermissionError()

    def audit(event, args):
        if event == "import" and args[0] in {"intake_real", "eval_real", "src.intake_real", "src.eval_real"}:
            deny("protected")
        if event.startswith("socket.") or event.startswith("http.client.") or event == "urllib.Request":
            deny("network")
        if event in {"subprocess.Popen", "os.system", "os.posix_spawn", "os.fork", "os.forkpty", "pty.spawn"}:
            deny("process")
        if event in {"open", "os.listdir", "os.scandir", "os.chdir"} and protected(args[0]):
            deny("protected")
        if event == "open":
            mode, flags = args[1:3]
            if ((isinstance(mode, str) and any(c in mode for c in "wax+")) or
                    (isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))):
                deny("write")
        if event in {"os.mkdir", "os.remove", "os.rename", "os.rmdir", "os.link", "os.symlink",
                     "os.truncate", "os.chmod", "os.chown", "os.utime", "os.setxattr", "os.removexattr"}:
            deny("write")

    def read_only_mkdir(path, mode=0o777, *, dir_fd=None):
        if protected(path):
            deny("protected")
        if dir_fd is None and Path(path).is_dir():
            raise FileExistsError()
        deny("write")

    os.mkdir = read_only_mkdir
    sys.addaudithook(audit)
    return counters, probes


def load_pool():
    # Called only in the guarded worker. Nothing raw is emitted, even on failure.
    unknown = Counter({k: 0 for k in ("label", *CATS)})
    missing = Counter({k: 0 for k in CATS})
    mapping, records, texts = {}, [], []
    with POOL.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        columns = reader.fieldnames or []
        if (len(columns) != len(set(columns)) or not set(columns) <= COLUMNS or
                not REQUIRED <= set(columns)):
            raise ValueError()
        for i, raw in enumerate(reader):
            if None in raw or any(v is None for v in raw.values()):
                raise ValueError()
            if raw["label"] not in {"0", "1"}:
                unknown["label"] += 1
                continue
            group = raw.get("group_id", "")
            q = {"row": i, "label": int(raw["label"]),
                 "group": mapping.setdefault(group, len(mapping)) if group else None}
            for key, allowed in CATS.items():
                value = raw.get(key, "")
                unknown[key] += int(bool(value) and value not in allowed)
                missing[key] += int(not value)
                q[key] = value if value in allowed else "unknown_value" if value else "missing"
            records.append(q)
            texts.append(raw["text"])
    if unknown["label"]:
        return {"error": "ValueError", "unknown_label_count": unknown["label"]}, [], []
    if not records:
        raise ValueError()
    schema = {"columns": columns, "optional_present": [k for k in OPTIONAL if k in columns],
              "optional_absent": [k for k in OPTIONAL if k not in columns],
              "unknown": dict(unknown), "missing": dict(missing), "rows": len(records),
              "labels": [sum(r["label"] == y for r in records) for y in (0, 1)],
              "groups": len(mapping) if all(r["group"] is not None for r in records) else None,
              "missing_group_rows": sum(r["group"] is None for r in records)}
    return schema, texts, records


def validate_records(records):
    for i, r in enumerate(records):
        assert set(r) == RECORD_KEYS and type(r["row"]) is int and r["row"] == i
        assert type(r["label"]) is int and r["label"] in (0, 1)
        assert r["group"] is None or (type(r["group"]) is int and r["group"] >= 0)
        for key, allowed in CATS.items():
            assert r[key] in allowed | {"missing", "unknown_value"}
        assert r["status"] == "ok" or r["status"] in ERRORS
        assert all(type(r[k]) is bool for k in ("eligible", "unknown_link", "pending_link"))
        assert type(r["mask"]) is int and 0 <= r["mask"] < 64
        if r["status"] == "ok":
            assert all(r[k] in LEVELS for k in ("router", "a", "b"))
            assert r["eligible"] == (r["mask"] == 0)
            assert r["b"] == ("suspicious" if r["eligible"] else r["a"])
            if r["eligible"]:
                assert r["a"] == "likely_scam" and r["sender_kind"] == "dlt_header"
            assert (r["a"] in FLAG) == (r["b"] in FLAG)
        else:
            assert all(r[k] is None for k in ("router", "a", "b"))


def validate_models(m, head):
    assert set(m) == {"text_sha256", "url_sha256", "metadata_sha256", "head", "loaded_kind",
                      "device", "mask_version", "text_thresholds", "url_thresholds", "url_alone_max",
                      "lang_cap", "safety_cap", "fold", "invest_rules"}
    assert m["head"] == head and m["device"] == "cpu"
    assert m["loaded_kind"] == ("muril" if head == "muril" else "tfidf-lr")
    assert m["mask_version"] in ("v2", "v3", "intake-v1")
    for key in ("text_sha256", "url_sha256"):
        assert re.fullmatch("[0-9a-f]{64}", m[key])
    if head == "baseline":
        assert m["metadata_sha256"] is None
    else:
        assert re.fullmatch("[0-9a-f]{64}", m["metadata_sha256"])
    for key in ("text_thresholds", "url_thresholds"):
        assert len(m[key]) == 2 and all(type(t) is float and math.isfinite(t) and 0 <= t <= 1 for t in m[key])
        assert m[key][0] <= m[key][1]
    assert type(m["url_alone_max"]) is int and m["url_alone_max"] in (0, 1, 2)
    assert all(type(m[k]) is bool for k in ("lang_cap", "safety_cap", "fold", "invest_rules"))


def synthetic_audit(router, report, url_model, ids):
    """Invented inputs only; no pool object or actual text model enters this audit."""
    class HighTextStub:
        thresholds = (.2, .7)
        mask_version = "v2"
        meter_ends = None

        def score(self, text):
            return .99

    cases = (
        ("S-LINK-WARM", "A synthetic parcel is ready at https://example.invalid/notice", None, "likely_scam", "likely_scam"),
        ("S-P-HIGH", "Your parcel is ready for collection at the depot.", "AA-TESTID-P", "likely_scam", "promotional"),
        ("S-T-HIGH", "Your parcel is ready for collection at the depot.", "AA-TESTID-T", "likely_scam", "suspicious"),
        ("S-P-CREDENTIAL", "Please share your OTP now.", "AA-TESTID-P", "likely_scam", "likely_scam"),
        ("S-P-PAYMENT", "Please pay the processing fee for the parcel.", "AA-TESTID-P", "likely_scam", "likely_scam"),
        ("S-P-SHORT", "ok", "AA-TESTID-P", "cant_judge", "promotional"),
    )
    out = []
    for case, text, sender, before, after in cases:
        # Two independent synthetic calls, never a sender-dependent pool replay.
        a = report.to_report(text, router.analyse(text, HighTextStub(), url_model, live=False), input="message")
        b = report.to_report(text, router.analyse(text, HighTextStub(), url_model, live=False, sender=sender), input="message")
        assert a.level.value == before and b.level.value == after
        ev = sorted({e.id for p in (a, b) for e in p.evidence})
        assert set(ev) <= ids
        out.append([case, "high_text_stub", before, after, ev])
    return out


def worker(head, pipe, preflight=False):
    # Popen also discards native startup output; redirect again before imports.
    guard, probes = restrict_worker()
    original_write = os.write

    def pipe_only_write(fd, data):
        if fd not in (1, 2, pipe):
            raise PermissionError()
        return original_write(fd, data)

    os.write = pipe_only_write
    def send(payload):
        data = (json.dumps(payload, allow_nan=False) + "\n").encode()
        offset = 0
        while offset < len(data):
            offset += os.write(pipe, data[offset:])

    stage, attempted = 0, 0
    try:
        assert head in HEADS
        assert os.environ.get("SHIELD_TEXT_HEAD") == (None if head == "muril" else "baseline")
        stage = 1
        from shield import config
        from shield.core import router, report
        from shield.messages.text_head import load_text_model, MurilScorer, TfidfLrScorer
        from shield.links.lexical import load_url_model, UrlScorer
        stage = 2
        kind, weights, fallback = config.text_head_choice()
        assert not fallback and kind == ("muril" if head == "muril" else "tfidf-lr")
        if not weights.is_file() or not config.URL_MODEL_PATH.is_file():
            raise FileNotFoundError()
        tm, um = load_text_model(), load_url_model()
        stage = 3
        assert type(tm) is (MurilScorer if head == "muril" else TfidfLrScorer)
        assert type(um) is UrlScorer and getattr(tm, "device", "cpu") == "cpu"
        ids = canonical_ids()
        models = {"text_sha256": sha(weights), "url_sha256": sha(config.URL_MODEL_PATH),
                  "metadata_sha256": sha(config.MURIL_DIR / "shield_meta.json") if head == "muril" else None,
                  "head": head, "loaded_kind": kind, "device": "cpu", "mask_version": tm.mask_version,
                  "text_thresholds": [float(t) for t in tm.thresholds],
                  "url_thresholds": [um.t_flag, um.t_high],
                  "url_alone_max": config.URL_ALONE_MAX_LEVEL,
                  "lang_cap": config.LANG_CAP, "safety_cap": config.SAFETY_ADVICE_CAP,
                  "fold": config.FOLD_RULES, "invest_rules": config.INVEST_RULES}
        validate_models(models, head)
        stage = 4
        # Establish all startup artifacts and synthetic behavior before private input.
        synthetic = synthetic_audit(router, report, um, ids)
        stage = 5
        # All attempts remain blocked. Some installed import paths catch denied
        # capability/tempfile probes. They precede private input; retain their
        # counts and reject any NEW denied activity once pool IO begins.
        startup_guard = {k: guard[k] for k in ("protected", "network", "write", "process")}
        assert startup_guard["protected"] == startup_guard["process"] == 0
        if preflight:
            payload = {"preflight": "ok", "stage": stage, "attempted": 0,
                       "guard": startup_guard}
            send(payload)
            os.close(pipe)
            return
        stat_before = POOL.stat()
        schema, texts, records = load_pool()
        stage = 6
        if "error" in schema:
            payload = schema
        else:
            for text, r in zip(texts, records):
                attempted += 1
                r.update(router=None, a=None, b=None, mask=32, eligible=False,
                         unknown_link=False, pending_link=False, status="ok")
                try:
                    result = router.analyse(text, tm, um, live=False)
                    rep = report.to_report(text, result, input="message")
                    assert result["sender"] is None and rep.sender is None
                    all_reports = [rep]
                    for parent in all_reports:
                        all_reports.extend(parent.children)
                    ev = {e.id for p in all_reports for e in p.evidence}
                    assert ev <= ids
                    assert len(rep.children) == len(result["links"])
                    links = [p.level.value for p in all_reports[1:]]
                    assert set(links) <= set(LEVELS)
                    assert all(not e.sent for p in all_reports for e in p.evidence)
                    assert all(not p.link or not p.link.sent for p in all_reports)
                    level = rep.level.value
                    b, mask, eligible = projection(level, r["sender_kind"], ev, links)
                    rv = result["level"]
                    router_level = {0: "no_warning_signs", 1: "suspicious", 2: "likely_scam",
                                    None: "cant_judge", "promotional": "promotional"}[rv]
                    r.update(router=router_level, a=level, b=b, mask=mask, eligible=eligible,
                             unknown_link=any(p.level.value == "cant_judge" or
                                              any(e.effect.value == "unknown" for e in p.evidence)
                                              for p in all_reports[1:]),
                             pending_link=any(bool(p.pending) for p in all_reports[1:]))
                except BaseException as exc:
                    r.update(router=None, a=None, b=None, mask=32, eligible=False,
                             unknown_link=False, pending_link=False, status=error_class(exc))
                if attempted % 100 == 0:
                    successful = sum(q.get("status") == "ok" for q in records[:attempted])
                    send({"progress": True, "head": head, "attempted": attempted,
                          "successful": successful, "failed": attempted - successful})
            validate_records(records)
            stage = 7
            stat_after = POOL.stat()
            assert (stat_before.st_size, stat_before.st_mtime_ns) == (stat_after.st_size, stat_after.st_mtime_ns)
            scoring_guard = {k: guard[k] - startup_guard[k] for k in startup_guard}
            assert not any(scoring_guard.values())
            payload = {"head": head, "schema": schema, "records": records, "models": models,
                       "synthetic": synthetic, "guard": {"startup": startup_guard, "scoring": scoring_guard},
                       "pool_stat": [stat_before.st_size, stat_before.st_mtime_ns]}
    except BaseException as exc:
        payload = {"error": error_class(exc), "stage": stage, "attempted": attempted,
                   "guard": {k: guard[k] for k in ("protected", "network", "write", "process")},
                   "startup_probe_categories": dict(probes)}
    send(payload)
    os.close(pipe)


def div(a, b):
    return a / b if b else None


def wilson(k, n):
    if not n:
        return [None, None]
    p, z = k / n, 1.96
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [max(0, c - h), min(1, c + h)]


def metrics(confusion):
    tp, fp, tn, fn = confusion
    return dict(TP=tp, FP=fp, TN=tn, FN=fn, precision=div(tp, tp + fp),
                recall=div(tp, tp + fn), F1=div(2 * tp, 2 * tp + fp + fn),
                false_alarm_rate=div(fp, fp + tn))


def confusion(records, field, weights=None):
    out = [0., 0., 0., 0.] if weights is not None else [0, 0, 0, 0]
    for i, r in enumerate(records):
        flagged = r[field] in FLAG
        index = (0 if flagged else 3) if r["label"] else (1 if flagged else 2)
        out[index] += weights[i] if weights is not None else 1
    return out


def difference(a, b):
    return b - a if a is not None and b is not None else None


def group_analysis(records):
    if any(r["group"] is None for r in records):
        return None
    import numpy as np
    sizes = Counter(r["group"] for r in records)
    groups = sorted(sizes)
    indexes = {g: i for i, g in enumerate(groups)}
    weights = [1 / sizes[r["group"]] for r in records]
    ma, mb = (metrics(confusion(records, f, weights)) for f in ("a", "b"))
    assert ma == mb
    # Sufficient per-group vectors; no model calls or text in the bootstrap.
    # y0 n, y1 n; flagged y0/y1; likely A y0/y1; likely B y0/y1;
    # eligible y0/y1. All weights use the full observed group size.
    v = np.zeros((len(groups), 10), dtype=float)
    raw = np.zeros_like(v)
    for r, w in zip(records, weights):
        j, y = indexes[r["group"]], r["label"]
        columns = [y]
        if r["a"] in FLAG:
            columns.append(2 + y)
        if r["a"] == "likely_scam":
            columns.append(4 + y)
        if r["b"] == "likely_scam":
            columns.append(6 + y)
        if r["eligible"]:
            columns.append(8 + y)
        for col in columns:
            v[j, col] += w
            raw[j, col] += 1

    def derive(total):
        n0, n1, fp, tp, la0, la1, lb0, lb1, e0, e1 = map(float, total)
        m = metrics([tp, fp, n0 - fp, n1 - tp])
        out = {"A_" + k: value for k, value in m.items()}
        out.update({"B_" + k: value for k, value in m.items()})
        out.update({"delta_" + k: 0. if value is not None else None for k, value in m.items()})
        for y, n, la, lb, e in ((0, n0, la0, lb0, e0), (1, n1, la1, lb1, e1)):
            out.update({f"A_likely_{y}": div(la, n), f"B_likely_{y}": div(lb, n),
                        f"delta_likely_{y}": div(lb - la, n),
                        f"transition_share_{y}": div(e, n),
                        f"transition_mass_{y}": e})
        return out

    estimates = derive(v.sum(axis=0))
    def row_transitions(total):
        return {name: value for y in (0, 1) for name, value in (
            (f"transition_row_count_{y}", float(total[8 + y])),
            (f"transition_row_share_{y}", div(float(total[8 + y]), float(total[y]))))}
    estimates.update(row_transitions(raw.sum(axis=0)))
    rng = np.random.default_rng(SEED)
    samples = {key: [] for key in estimates}
    for _ in range(REPS):
        mult = np.bincount(rng.integers(0, len(groups), len(groups)), minlength=len(groups))
        drawn = derive(mult @ v)
        drawn.update(row_transitions(mult @ raw))
        for key, value in drawn.items():
            if value is not None:
                samples[key].append(value)
    intervals = {k: [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5)), len(a)]
                 if a else [None, None, 0] for k, a in samples.items()}
    within = []
    for y in (0, 1):
        present = raw[:, y] > 0
        for name, col in (("flagged", 2), ("likely_A", 4), ("likely_B", 6), ("eligible", 8)):
            rate = float(np.mean(raw[present, col + y] / raw[present, y])) if present.any() else None
            within.append([y, name, int(present.sum()), rate])
    changed = [r for r in records if r["eligible"]]
    concentration, top = [], []
    for label in ("all", 0, 1):
        chosen = [r for r in changed if label == "all" or r["label"] == label]
        counts = Counter(r["group"] for r in chosen)
        order = sorted(counts, key=lambda g: (-counts[g], g))
        for k in (5, 10):
            n = sum(counts[g] for g in order[:k])
            concentration.append([label, len(chosen), len(counts), k, n, div(n, len(chosen))])
        for rank, g in enumerate(order[:10], 1):
            top.append([label, rank, g, sizes[g], counts[g]])
    weighted_strata = defaultdict(float)
    for r, w in zip(records, weights):
        weighted_strata[r["label"], r["sender_kind"], r["router"], r["a"], r["b"]] += w
    return {"groups": len(groups), "observed_size_distribution": sorted(Counter(sizes.values()).items()),
            "metrics_A": ma, "metrics_B": mb, "estimates": estimates, "intervals": intervals,
            "within": within, "concentration": concentration, "top": top,
            "weighted_labels": [float(v[:, y].sum()) for y in (0, 1)],
            "weighted_strata": [list(k) + [w] for k, w in sorted(weighted_strata.items())]}


def summarize(payload):
    records = payload["records"]
    validate_records(records)
    errors = Counter(r["status"] for r in records if r["status"] != "ok")
    coverage = [len(records), len(records) - sum(errors.values()), sum(errors.values())]
    if errors:
        print(json.dumps({"head": payload["head"], "coverage": coverage, "exception_classes": dict(errors)}), flush=True)
        raise RuntimeError()
    # All persisted structures below are counts/tables, never per-row records.
    strata = Counter((r["label"], r["sender_kind"], r["router"], r["a"], r["b"]) for r in records)
    signatures = Counter((r["label"], r["sender_kind"], r["a"], r["mask"]) for r in records)
    metadata = {}
    for key in ("kw_bucket", "label_priority", "language"):
        if key in payload["schema"]["optional_present"]:
            counter = Counter((r[key], r["label"], r["eligible"]) for r in records)
            metadata[key] = [list(k) + [n] for k, n in sorted(counter.items())]
    ma, mb = (metrics(confusion(records, field)) for field in ("a", "b"))
    assert ma == mb
    binary_intervals = []
    for name, k, n in (("precision", ma["TP"], ma["TP"] + ma["FP"]),
                       ("recall", ma["TP"], ma["TP"] + ma["FN"]),
                       ("false_alarm_rate", ma["FP"], ma["FP"] + ma["TN"])):
        binary_intervals.append([name, k, n, div(k, n), *wilson(k, n)])
    eligibility = []
    for y in (0, 1):
        chosen = [r for r in records if r["label"] == y]
        eligible = [r for r in chosen if r["eligible"]]
        eligibility.append([y, len(chosen), sum(r["sender_kind"] == "dlt_header" for r in chosen),
                            sum(r["sender_kind"] == "dlt_header" and r["a"] == "likely_scam" for r in chosen),
                            len(eligible), sum(r["unknown_link"] for r in eligible),
                            sum(r["pending_link"] for r in eligible),
                            sum(r["unknown_link"] and r["pending_link"] for r in eligible)])
    proportions = []
    for y in (0, 1):
        selected = [r for r in records if r["label"] == y]
        for scenario, field in (("A", "a"), ("B", "b")):
            for event in ("flagged", "likely_scam", "eligible"):
                count = sum((r[field] in FLAG if event == "flagged" else
                             r[field] == "likely_scam" if event == "likely_scam" else r["eligible"])
                            for r in selected)
                proportions.append([y, scenario, event, count, len(selected), div(count, len(selected)), *wilson(count, len(selected))])
    return {"head": payload["head"], "schema": payload["schema"], "models": payload["models"],
            "coverage": coverage, "exceptions": dict(errors), "guard": payload["guard"],
            "strata": [list(k) + [n] for k, n in sorted(strata.items())],
            "blocker_signatures": [list(k) + [n] for k, n in sorted(signatures.items())],
            "metadata": metadata, "eligibility": eligibility, "metrics_A": ma, "metrics_B": mb,
            "proportions": proportions, "binary_intervals": binary_intervals,
            "groups": group_analysis(records), "synthetic": payload["synthetic"]}


def fmt(value):
    if value is None:
        return "NA"
    if isinstance(value, float):
        assert math.isfinite(value)
        return f"{value:.6f}"
    return str(value)


def table(lines, title, headers, rows):
    lines.extend(["", "### " + title, "", "| " + " | ".join(headers) + " |",
                  "|" + "|".join("---" for _ in headers) + "|"])
    for row in rows:
        lines.append("| " + " | ".join(fmt(x) for x in row) + " |")


def signed(value):
    return "NA" if value is None else f"{value:+.6f}"


def what_numbers_say(heads):
    paragraphs = []
    for h in heads:
        e0, e1 = h["eligibility"]
        header0, header1 = e0[3], e1[3]
        paragraphs.append(
            f"{h['head']}: the recorded dlt_header bucket has {e0[2]} genuine and {e1[2]} scam rows. "
            f"Of its {header0} genuine and {header1} scam Likely-scam results under A, "
            f"{e0[4]} genuine and {e1[4]} scam results meet every ceiling condition and become Suspicious under B. "
            f"The other {header0 - e0[4]} genuine and {header1 - e1[4]} scam header Likely-scam results remain at that level. "
            "These are severity reductions for both labels; the scam transitions still carry a warning.")
        m = h["metrics_A"]
        paragraphs.append(
            f"{h['head']}: binary false-alarm rate stays {fmt(m['false_alarm_rate'])}, "
            f"scam recall stays {fmt(m['recall'])}, and F1 stays {fmt(m['F1'])}. "
            "TP/FP/TN/FN and precision are identical. Suspicious and Likely scam both count as flagged, "
            "so fewer genuine Likely-scam verdicts do not mean fewer binary false alarms. "
            "Likely-only genuine rate and scam recall fall by the separately reported amounts.")
    paragraphs.extend([
        UNAVAILABLE + " B is a conditional projection of the current no-sender result, not a replay of the sender API "
        "and not an estimate of the incremental effect after legacy D22. With original senders, some rows might "
        "already become Suspicious or Promotional; their identities and frequency are unknown.",
        "sender_kind is format classification, not registration verification. Its intake definition differs from "
        "the legacy parser; a claimed header or suffix is not proof of an authenticated sender.",
        "Labels come from one annotator. Selective label-priority sampling, repeated templates and recorded-group "
        "dependence limit generalization. Wilson row intervals ignore that dependence; the whole-group bootstrap "
        "only addresses the recorded groups. Label-specific cells below 10 are unreliable, and the development "
        "pool does not estimate population prevalence or the frequency of Promotional bypasses. No threshold "
        "or policy fix is recommended."
    ])
    return paragraphs


def render(payload):
    schema = payload["heads"][0]["schema"]
    lines = ["# Development-pool counterfactual v1 — P1", "", "## Methodology", "",
             "A. Current no-sender router/report result. B. Proposed sender_kind-only ceiling applied to A.", "",
             "B changes only likely_scam to suspicious when sender_kind=dlt_header, canonical model.text evidence "
             "exists, no rule.* evidence exists anywhere in the message/descendant Reports (including reassuring "
             "rule.safety_advice), and no child/descendant Report is suspicious or likely_scam. Tactic/fold cues "
             "are not automatically rule hits. Complete empty evidence/child lists establish absence; missing "
             "observations are unresolved, never eligible. Unknown/unscored links are not bad-link levels by "
             "this predicate; their presence and pending checks are counted separately.", "",
             "Each CSV row is passed once to router.analyse(text, text_model, url_model, live=False), then "
             'report.to_report(text, result, input="message"). No sender argument is supplied. The ordinary '
             "D22 sender=None branch remains a no-op; no sender-dependent D22 branch is evaluated on pool text. "
             "B is stored as a separate categorical value and never changes a router result, Report, score, "
             "rule or model prediction. The default head has SHIELD_TEXT_HEAD unset in a fresh process; "
             "baseline has SHIELD_TEXT_HEAD=baseline in a second fresh process. Both run sequentially on CPU. "
             "Each worker loads its text head and URL model once, verifies the concrete classes and refuses fallback.", "",
             "LOKY_MAX_CPU_COUNT=1 prevents joblib from probing physical CPU count with an external sysctl process. "
             "An invented example.invalid fixture initializes the URL path before pool access; its link is never requested.", "",
             "Schema (validated before these names were printed once): " + ", ".join(schema["columns"]) + ".",
             "Required: text, label, sender_kind. Optional present: " + ", ".join(schema["optional_present"]) +
             "; absent: " + (", ".join(schema["optional_absent"]) or "none") + ".",
             f"Parsed rows={schema['rows']}; genuine={schema['labels'][0]}; scam={schema['labels'][1]}; "
             f"complete observed groups={fmt(schema['groups'])}; missing-group rows={schema['missing_group_rows']}.",
             "Labels must be 0=genuine or 1=scam; invalid labels block completion. Metadata values are source-allowlisted. "
             "Unknown values are represented only by counts and unknown_value, empty values by missing. "
             "Optional metadata is never inferred from text. Original group IDs are mapped in first-occurrence "
             "order to local integers without emitting the mapping. Group sizes come from observed pool rows, "
             "not the stored group_size. Any missing group makes all group analyses unavailable.", "",
             "Flagged=suspicious or likely_scam. promotional, no_warning_signs and cant_judge are unflagged. "
             "A scoring failure is a failure, not cant_judge; any failed row prevents report publication. "
             "Precision=TP/(TP+FP); recall=TP/(TP+FN); F1=2TP/(2TP+FP+FN); false-alarm rate=FP/(FP+TN). "
             "Undefined denominators are NA. Likely-only rates are separate severity measures, using all rows "
             "of the relevant label as denominator.", "",
             f"Uncertainty: Wilson 95% intervals use z=1.96 for row-level flagged, Likely-only and eligible "
             f"proportions; these ignore template dependence. Group-balanced row weight=1/observed full-group "
             f"size, including mixed-label groups. Paired whole-group percentile bootstrap uses {REPS} replicates, "
             f"NumPy default_rng seed={SEED}, sampling the same number of complete observed groups with replacement. "
             "A and B share each draw; fixed observed-size weights are multiplied by group multiplicity. "
             "Intervals are 2.5th/97.5th percentiles with valid replicate counts; no inference occurs during "
             "bootstrap. Transition mass is the changed group-balanced weight; transition share divides it "
             "by weighted label mass. Mean within-group rates use each group's label-specific denominator "
             "and are reported separately from weighted-confusion rates.", "", "## Existing sender policy", "",
             SENDER_SUMMARY, "", TEST_COVERAGE, "", UNAVAILABLE, "",
             "intake_real.sender_kind accepts broad alphanumeric formats with at least two letters; "
             "parse_sender accepts specific prefixed or six-character bare header formats, plus a stricter "
             "Indian-mobile format. Neither verifies registration. report.py renders D22 and does not "
             "recover raw sender identity from pool metadata. Legacy raw-sender effect is NA in every table, "
             "never measured as zero. B does not identify the full legacy-plus-new-policy effect."]
    table(lines, "Category validation", ["field", "unknown value rows", "missing value rows"],
          [[k, schema["unknown"][k], schema["missing"].get(k, 0)] for k in ("label", *CATS)])
    for h in payload["heads"]:
        lines.extend(["", "## " + h["head"], ""])
        table(lines, "Rows, groups, labels and coverage", ["rows", "groups", "genuine", "scam", "attempted", "successful", "failed"],
              [[schema["rows"], schema["groups"], *schema["labels"], *h["coverage"]]])
        table(lines, "Scoring exceptions", ["exception class", "count"], list(h["exceptions"].items()) or [["none", 0]])
        table(lines, "Denied audit events (all were blocked)", ["phase", "protected path", "network/socket", "persistent write", "child process"],
              [[phase, *[h["guard"][phase][k] for k in ("protected", "network", "write", "process")]] for phase in ("startup", "scoring")])
        table(lines, "Loaded models and policy settings", ["setting", "value"],
              [[k, ", ".join(map(fmt, h["models"][k])) if isinstance(h["models"][k], list) else h["models"][k]] for k in MODEL_ORDER])
        strata = h["strata"]
        senders = sorted(CATS["sender_kind"] | {row[1] for row in strata})
        dist = []
        for y in (0, 1):
            for sender in ["all", *senders]:
                chosen = [r for r in strata if r[0] == y and (sender == "all" or r[1] == sender)]
                for level in LEVELS:
                    dist.append([y, sender, level, sum(r[5] for r in chosen if r[3] == level),
                                 sum(r[5] for r in chosen if r[4] == level)])
        table(lines, "Five-level distributions by label and sender_kind", ["label", "sender_kind", "level", "A n", "B n"], dist)
        for y in (0, 1):
            table(lines, f"Full A to B level transition matrix: label {y}", ["A / B", *LEVELS],
                  [[a, *[sum(r[5] for r in strata if r[0] == y and r[3] == a and r[4] == b)
                          for b in LEVELS]] for a in LEVELS])
        handling = []
        for y in (0, 1):
            for sender in senders:
                for start in LEVELS:
                    chosen = [r for r in strata if r[:3] == [y, sender, start]]
                    n = sum(r[5] for r in chosen)
                    adapter = "; ".join(f"{a}:{sum(r[5] for r in chosen if r[3] == a)}" for a in LEVELS)
                    cap = "; ".join(f"{a}->{b}:{sum(r[5] for r in chosen if r[3] == a and r[4] == b)}"
                                    for a in LEVELS for b in LEVELS if any(r[3] == a and r[4] == b for r in chosen)) or "none"
                    handling.append([y, sender, start, n, adapter, cap, "NA"])
        table(lines, "Existing sender handling (starting level is no-sender router level)",
              ["label", "sender_kind", "router start", "rows", "router -> Report A destinations (n)", "A -> B transitions (n)", "legacy raw-sender effect"], handling)
        table(lines, "Eligibility and eligible unknown/pending links", ["label", "all label n", "header n", "header A Likely n", "eligible n", "unknown link n", "pending link n", "both n"], h["eligibility"])
        den = []
        for y, n, header, likely, eligible, *_ in h["eligibility"]:
            for name, total in (("all label rows", n), ("header label rows", header), ("header A Likely label rows", likely)):
                den.append([y, name, eligible, total, div(eligible, total), *wilson(eligible, total)])
        table(lines, "Eligible counts with explicit denominators and Wilson 95% intervals", ["label", "denominator scope", "eligible", "denominator", "rate", "lo", "hi"], den)
        exclusions, overlaps, sequential = [], [], []
        for y in (0, 1):
            sig = [r for r in h["blocker_signatures"] if r[0] == y]
            for scope in ("all", "header_A_likely"):
                selected = [r for r in sig if scope == "all" or (r[1] == "dlt_header" and r[2] == "likely_scam")]
                total = sum(r[4] for r in selected)
                for i, name in enumerate(BLOCKERS):
                    exclusions.append([y, scope, name, sum(r[4] for r in selected if r[3] & (1 << i)), total])
                mask_counts = Counter()
                for r in selected:
                    mask_counts[r[3]] += r[4]
                for mask, count in sorted(mask_counts.items()):
                    names = "+".join(name for i, name in enumerate(BLOCKERS) if mask & (1 << i)) or "eligible"
                    overlaps.append([y, scope, names, count])
            for i, name in enumerate(BLOCKERS):
                count = sum(r[4] for r in sig if r[3] & (1 << i) and not r[3] & ((1 << i) - 1))
                sequential.append([y, name, count])
            sequential.append([y, "eligible", sum(r[4] for r in sig if r[3] == 0)])
        table(lines, "Exclusions: overlapping counts", ["label", "scope", "blocker", "rows", "scope denominator"], exclusions)
        table(lines, "Exact blocker combinations (disjoint; exposes overlaps)", ["label", "scope", "combination", "rows"], overlaps)
        table(lines, "Sequential exclusions in listed blocker order (disjoint)", ["label", "first blocker or eligible", "rows"], sequential)
        lines.extend(["", "Missing model means an observed complete evidence list without model.text. Unresolved means "
                      "required sender/evidence/link/level observations are missing or unknown; it can overlap known blockers. "
                      "A valid cant_judge child is observed unknown, rather than missing child observations."])
        table(lines, "Binary performance (flagged = Suspicious or Likely scam)", ["metric", "A", "B", "B-A"],
              [[k, h["metrics_A"][k], h["metrics_B"][k], signed(difference(h["metrics_A"][k], h["metrics_B"][k]))] for k in METRIC_ORDER])
        table(lines, "Binary row proportions: Wilson 95% intervals (identical A/B)",
              ["measure", "numerator", "denominator", "rate", "lo", "hi"], h["binary_intervals"])
        likely_rows = []
        for y, n, *_ in h["eligibility"]:
            a = sum(r[5] for r in strata if r[0] == y and r[3] == "likely_scam")
            b = sum(r[5] for r in strata if r[0] == y and r[4] == "likely_scam")
            likely_rows.append(["genuine Likely-only rate" if y == 0 else "scam Likely-only recall", n, a, b,
                                div(a, n), div(b, n), signed(div(b - a, n))])
        table(lines, "Likely-only severity measures (distinct from binary detection)", ["measure", "label denominator", "A n", "B n", "A rate", "B rate", "B-A"], likely_rows)
        table(lines, "Row proportions with Wilson 95% intervals (template dependent)",
              ["label", "scenario", "event", "n", "denominator", "rate", "lo", "hi"], h["proportions"])
        for key in ("kw_bucket", "label_priority", "language"):
            if key not in h["metadata"]:
                continue
            cells = h["metadata"][key]
            rows = []
            for cat in sorted({r[0] for r in cells}):
                row = [cat]
                for y in (0, 1):
                    n = sum(r[3] for r in cells if r[0] == cat and r[1] == y)
                    e = sum(r[3] for r in cells if r[0] == cat and r[1] == y and r[2])
                    row.extend([n, e, div(e, n), "unreliable (<10)" if n < 10 else "n>=10"])
                rows.append(row)
            table(lines, key + " label-specific eligibility", ["category", "genuine n", "genuine eligible", "genuine rate", "genuine reliability", "scam n", "scam eligible", "scam rate", "scam reliability"], rows)
        g = h["groups"]
        if g is None:
            lines.extend(["", "Group analyses: NA because group IDs are missing. No groups were reconstructed from message text."])
        else:
            table(lines, "Observed group sizes", ["observed rows/group", "group count"], g["observed_size_distribution"])
            table(lines, "Group-balanced binary performance", ["metric", "A", "B", "B-A"],
                  [[k, g["metrics_A"][k], g["metrics_B"][k], signed(difference(g["metrics_A"][k], g["metrics_B"][k]))] for k in METRIC_ORDER])
            weighted_dist = []
            for y in (0, 1):
                for sender in ["all", *senders]:
                    chosen = [r for r in g["weighted_strata"] if r[0] == y and (sender == "all" or r[1] == sender)]
                    total = sum(r[5] for r in chosen)
                    for level in LEVELS:
                        a = sum(r[5] for r in chosen if r[3] == level)
                        b = sum(r[5] for r in chosen if r[4] == level)
                        weighted_dist.append([y, sender, level, total, a, b, div(a, total), div(b, total)])
            table(lines, "Group-balanced five-level distributions", ["label", "sender_kind", "level", "weighted label denominator", "A weight", "B weight", "A share", "B share"], weighted_dist)
            table(lines, "Group-balanced estimates and paired whole-group bootstrap 95% intervals", ["measure", "estimate", "lo", "hi", "valid replicates"],
                  [[k, g["estimates"][k], *g["intervals"][k]] for k in BOOTSTRAP_ORDER])
            table(lines, "Mean within-group label-specific rates", ["label", "event", "groups containing label", "mean rate"], g["within"])
            table(lines, "Changed-row group concentration", ["label", "changed rows", "changed groups", "top k", "top-k changed rows", "share"], g["concentration"])
            table(lines, "Top changed groups (safe local integer IDs only)", ["label", "rank", "safe group ID", "observed full group size", "changed rows"], g["top"])
        table(lines, "Synthetic D22 audit (invented only; text head is a stub)", ["case ID", "stub status", "no-sender A", "claimed-sender result", "relevant canonical IDs"],
              [[*r[:4], ", ".join(r[4])] for r in h["synthetic"]])
    lines.extend(["", "## Promotional risk audit", "",
                  "Reproduced: S-P-HIGH uses a controlled high text-score stub with no D22 hard-risk blocker. "
                  "A claimed suffix-P header changes Likely scam to Promotional and neutralizes model.text evidence. "
                  "If such a message were a scam missed by the hard-risk patterns, this would hide its warning "
                  "and change binary flagged status. This establishes a possible suppression path, not the "
                  "frequency of real scams. S-T-HIGH instead retains flagged status at Suspicious. "
                  "S-P-CREDENTIAL and S-P-PAYMENT reproduce blockers. S-P-SHORT reproduces cant_judge to Promotional. "
                  "All fixtures are invented; none is a confirmed real scam or a pool reconstruction.", "",
                  "Static potential bypasses, not separately reproduced: the parser trusts a claimed syntactic "
                  "header/suffix without authentication; a high model.text score is not itself a hard-risk blocker; "
                  "hard-risk patterns are finite and do not prove a message safe; unknown/shortened/unscored "
                  "links without any listed hard risk do not themselves block Promotional. The Promotional "
                  "adapter neutralizes text/tactic warnings and supplies marketing advice. A scam outside those "
                  "blockers could therefore lose its warning. This audit measures no real-world bypass prevalence. "
                  "D22, advice and all app code remain unchanged.", "", "## Source identifiers", ""])
    table(lines, "SHA-256 of implementation sources at measurement", ["source", "sha256"], payload["sources"])
    lines.extend(["", "## Privacy, verification and scope", "",
                  "Only the two authorized files are added. The initial tracked tree was clean; the unrelated "
                  "untracked codex skill.md was preserved. Each worker suppresses Python/native stdout/stderr, "
                  "warnings and tracebacks before app imports and before pool input. Offline environment settings "
                  "disable downloads, telemetry and bytecode. A local Python audit hook refuses protected-path "
                  "opens/enumeration, network audit events, subprocesses and persistent writes. Denied import-time "
                  "socket/tempfile probes occur before private input and are counted separately; any new denied "
                  "attempt during pool processing invalidates completion. The guard never permits those probes "
                  "to perform network access or write a file. Existing-directory mkdir probes receive FileExistsError; tempfile "
                  "discovery and compiler cache paths point at an existing directory under the write guard. "
                  "os.write is limited to discarded stdout/stderr and the inherited in-memory pipe. "
                  "This is a trusted-library audit boundary, not a kernel-level network/filesystem sandbox. "
                  "No pool text, URL, name, phone, UPI ID, raw group ID or sample is printed or persisted. "
                  "Only validated numeric/categorical records cross the local pipe; only aggregate tables reach "
                  "this file. Full router/Report objects remain in worker memory. No scored CSV was read. "
                  "No private temporary file, cache, log or per-row output is created.", "",
                  "Protected data and the real evaluator are not opened, listed, imported or run. intake_real.py "
                  "was inspected as source only, never imported or run. No link was requested, no credits were "
                  "spent, and no installation, training, tuning, threshold recommendation or app change occurred. "
                  "No broad pytest suite, existing sender/contract/API tests, golden corpus, intake or training "
                  "workflow was run. These are disclosed coverage restrictions, not passing-test claims. "
                  "Unavailable: actual legacy raw-sender effects and the incremental effect after D22. "
                  "The report is published exclusively only after full coverage and aggregate reconciliation. "
                  "--verify validates the embedded payload and exact rendered tables without reopening the pool "
                  "or importing models. It cannot independently reproduce inference or bootstrap draws from "
                  "an aggregate-only report. During development, the first --self-test exited 1 with a "
                  "SyntaxError before any pool access; the interpreter printed a source line as well as "
                  "the exception class, a deviation from class-only failure output. The syntax was "
                  "corrected before inference. One initial measurement command then exited 1 with AssertionError "
                  "because it rejected blocked startup probes; no report was published and its attempted-row "
                  "count was not retained. Two startup-only probes exited 1 at that same strict assertion, "
                  "with zero pool attempts; their fixed categories identified urllib3 capability checking "
                  "and an import-time tempfile write probe. A second measurement attempt returned successful "
                  "results on all 985 MuRIL rows, then exited 1 because a lazily initialized joblib CPU-count "
                  "probe attempted a blocked sysctl subprocess during scoring. No report was published. "
                  "The final implementation sets LOKY_MAX_CPU_COUNT=1 to avoid that external probe, initializes "
                  "the URL path using invented input before pool access, retains all access blocks, "
                  "and passed a final startup-only check (exit 0, zero pool attempts). It "
                  "counts denied startup probes, and requires zero new denied events during pool processing. "
                  "The successful measurement below scores each pool row once per head in its own run; "
                  "the first failed MuRIL run may have made additional attempts, whose coverage is unavailable, "
                  "and the second failed run made 985 additional successful attempts. "
                  "This repeat-attempt uncertainty is a disclosed deviation from a single-attempt execution. "
                  "The final self-test exited 0. Exact external command "
                  "exit statuses and the final scope comparison are reported in the session response.", "",
                  "## What the numbers say", ""])
    for paragraph in what_numbers_say(payload["heads"]):
        lines.extend([paragraph, ""])
    lines.extend(["P1 complete; P2 was not run.", "", "Nothing committed, nothing pushed.", "",
                  "Completion marker: " + payload["completion"], "", BEGIN, "```json",
                  json.dumps(payload, sort_keys=True, allow_nan=False, separators=(",", ":")), "```", END, ""])
    return "\n".join(lines)


def close(a, b):
    if a is None or b is None:
        assert a is b
    else:
        assert math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)


def validate_aggregate(payload):
    assert set(payload) == {"version", "completion", "seed", "replicates", "sources", "heads"}
    assert payload["version"] == 1 and payload["completion"] == COMPLETE
    assert payload["seed"] == SEED and payload["replicates"] == REPS
    assert [h["head"] for h in payload["heads"]] == list(HEADS)
    assert [r[0] for r in payload["sources"]] == list(SOURCES)
    assert all(re.fullmatch("[0-9a-f]{64}", r[1]) for r in payload["sources"])
    schema = payload["heads"][0]["schema"]
    assert set(schema) == {"columns", "optional_present", "optional_absent", "unknown", "missing",
                           "rows", "labels", "groups", "missing_group_rows"}
    assert len(schema["columns"]) == len(set(schema["columns"]))
    assert REQUIRED <= set(schema["columns"]) <= COLUMNS
    assert schema["rows"] > 0 and sum(schema["labels"]) == schema["rows"]
    assert schema["optional_present"] == [k for k in OPTIONAL if k in schema["columns"]]
    assert schema["optional_absent"] == [k for k in OPTIONAL if k not in schema["columns"]]
    assert set(schema["unknown"]) == {"label", *CATS} and set(schema["missing"]) == set(CATS)
    assert schema["unknown"]["label"] == 0
    assert all(type(n) is int and 0 <= n <= schema["rows"] for n in [*schema["unknown"].values(), *schema["missing"].values()])
    assert (schema["groups"] is None) == (schema["missing_group_rows"] > 0)
    for h in payload["heads"]:
        assert set(h) == {"head", "schema", "models", "coverage", "exceptions", "guard", "strata",
                          "blocker_signatures", "metadata", "eligibility", "metrics_A", "metrics_B",
                          "proportions", "binary_intervals", "groups", "synthetic"}
        assert h["schema"] == schema
        assert h["coverage"] == [schema["rows"], schema["rows"], 0] and not h["exceptions"]
        assert set(h["guard"]) == {"startup", "scoring"}
        for counts in h["guard"].values():
            assert set(counts) == {"protected", "network", "write", "process"}
            assert all(type(n) is int and n >= 0 for n in counts.values())
        assert not any(h["guard"]["scoring"].values())
        assert h["guard"]["startup"]["protected"] == h["guard"]["startup"]["process"] == 0
        m = h["models"]
        validate_models(m, h["head"])
        labels, changed = [0, 0], [0, 0]
        conf_a, conf_b = [0, 0, 0, 0], [0, 0, 0, 0]
        by_start, by_sender = Counter(), Counter()
        assert len({tuple(r[:5]) for r in h["strata"]}) == len(h["strata"])
        for y, sender, router, a, b, n in h["strata"]:
            assert type(y) is int and y in (0, 1)
            assert sender in CATS["sender_kind"] | {"missing", "unknown_value"}
            assert router in LEVELS and a in LEVELS and b in LEVELS
            assert type(n) is int and n > 0
            labels[y] += n
            by_start[y, sender, a] += n
            by_sender[y, sender] += n
            if a != b:
                assert a == "likely_scam" and b == "suspicious" and sender == "dlt_header"
                changed[y] += n
            for level, conf in ((a, conf_a), (b, conf_b)):
                index = (0 if level in FLAG else 3) if y else (1 if level in FLAG else 2)
                conf[index] += n
        assert labels == schema["labels"] and sum(labels) == schema["rows"]
        assert sum(n for (y, sender), n in by_sender.items() if sender == "unknown_value") == schema["unknown"]["sender_kind"]
        assert sum(n for (y, sender), n in by_sender.items() if sender == "missing") == schema["missing"]["sender_kind"]
        assert conf_a == conf_b
        assert h["metrics_A"] == metrics(conf_a) and h["metrics_B"] == metrics(conf_b)
        expected_intervals = []
        cm = h["metrics_A"]
        for name, k, n in (("precision", cm["TP"], cm["TP"] + cm["FP"]),
                           ("recall", cm["TP"], cm["TP"] + cm["FN"]),
                           ("false_alarm_rate", cm["FP"], cm["FP"] + cm["TN"])):
            expected_intervals.append([name, k, n, div(k, n), *wilson(k, n)])
        assert h["binary_intervals"] == expected_intervals
        signatures, eligible = Counter(), [0, 0]
        assert len({tuple(r[:4]) for r in h["blocker_signatures"]}) == len(h["blocker_signatures"])
        for y, sender, a, mask, n in h["blocker_signatures"]:
            assert (y, sender, a) in by_start and type(n) is int and n > 0
            assert type(mask) is int and 0 <= mask < 64
            assert bool(mask & 1) == (sender in CATS["sender_kind"] and sender != "dlt_header")
            assert bool(mask & 2) == (a != "likely_scam")
            if sender not in CATS["sender_kind"]:
                assert mask & 32
            signatures[y, sender, a] += n
            if mask == 0:
                assert sender == "dlt_header" and a == "likely_scam"
                eligible[y] += n
        assert signatures == by_start and eligible == changed
        for y, n, header, likely, e, unknown, pending, both in h["eligibility"]:
            assert n == labels[y] and header == by_sender[y, "dlt_header"]
            assert likely == by_start[y, "dlt_header", "likely_scam"] and e == eligible[y]
            assert 0 <= both <= min(unknown, pending) <= max(unknown, pending) <= e
            assert unknown + pending - both <= e
        for y, scenario, event, k, n, rate, lo, hi in h["proportions"]:
            assert y in (0, 1) and scenario in ("A", "B") and event in ("flagged", "likely_scam", "eligible")
            index = 3 if scenario == "A" else 4
            expected = (sum(r[5] for r in h["strata"] if r[0] == y and r[index] in FLAG)
                        if event == "flagged" else
                        sum(r[5] for r in h["strata"] if r[0] == y and r[index] == "likely_scam")
                        if event == "likely_scam" else eligible[y])
            assert k == expected and n == labels[y]
            close(rate, div(k, n))
            bounds = wilson(k, n)
            close(lo, bounds[0]); close(hi, bounds[1])
        assert len(h["proportions"]) == 12
        for key, cells in h["metadata"].items():
            assert key in ("kw_bucket", "label_priority", "language") and key in schema["optional_present"]
            for cat, y, e, n in cells:
                assert cat in CATS[key] | {"missing", "unknown_value"} and y in (0, 1)
                assert type(e) is bool and type(n) is int and n > 0
            for y in (0, 1):
                assert sum(r[3] for r in cells if r[1] == y) == labels[y]
                assert sum(r[3] for r in cells if r[1] == y and r[2]) == eligible[y]
            assert sum(r[3] for r in cells if r[0] == "unknown_value") == schema["unknown"][key]
            assert sum(r[3] for r in cells if r[0] == "missing") == schema["missing"][key]
        g = h["groups"]
        assert (g is None) == (schema["groups"] is None)
        if g is not None:
            assert g["groups"] == schema["groups"]
            assert sum(n for size, n in g["observed_size_distribution"]) == g["groups"]
            assert sum(size * n for size, n in g["observed_size_distribution"]) == schema["rows"]
            close(sum(g["weighted_labels"]), g["groups"])
            assert {tuple(r[:5]) for r in g["weighted_strata"]} == {tuple(r[:5]) for r in h["strata"]}
            for row in g["weighted_strata"]:
                assert 0 < row[5] <= next(r[5] for r in h["strata"] if r[:5] == row[:5]) + 1e-9
            for y in (0, 1):
                close(sum(r[5] for r in g["weighted_strata"] if r[0] == y), g["weighted_labels"][y])
            assert g["metrics_A"] == g["metrics_B"]
            gm = g["metrics_A"]
            close(gm["FP"] + gm["TN"], g["weighted_labels"][0])
            close(gm["TP"] + gm["FN"], g["weighted_labels"][1])
            recomputed = metrics([gm[k] for k in ("TP", "FP", "TN", "FN")])
            for k in gm:
                close(gm[k], recomputed[k])
            for k, estimate in g["estimates"].items():
                lo, hi, valid = g["intervals"][k]
                assert type(valid) is int and 0 <= valid <= REPS
                if valid:
                    assert math.isfinite(lo) and math.isfinite(hi) and lo <= hi
                else:
                    assert lo is None and hi is None
                if k.startswith("delta_") and "likely" not in k and estimate is not None:
                    close(estimate, 0); close(lo, 0); close(hi, 0)
            for y in (0, 1):
                est = g["estimates"]
                close(est[f"delta_likely_{y}"], difference(est[f"A_likely_{y}"], est[f"B_likely_{y}"]))
                close(est[f"transition_share_{y}"], -est[f"delta_likely_{y}"] if est[f"delta_likely_{y}"] is not None else None)
                close(est[f"transition_mass_{y}"], (est[f"transition_share_{y}"] or 0) * g["weighted_labels"][y])
                assert 0 <= est[f"transition_mass_{y}"] <= eligible[y] + 1e-9
                close(sum(r[5] for r in g["weighted_strata"] if r[0] == y and r[3] != r[4]), est[f"transition_mass_{y}"])
                close(est[f"transition_row_count_{y}"], eligible[y])
                close(est[f"transition_row_share_{y}"], div(eligible[y], labels[y]))
            for y, event, count, rate in g["within"]:
                assert y in (0, 1) and event in ("flagged", "likely_A", "likely_B", "eligible")
                assert 0 <= count <= g["groups"]
                assert rate is None if count == 0 else 0 <= rate <= 1
            for y, n, ng, k, topn, share in g["concentration"]:
                expected = sum(eligible) if y == "all" else eligible[y]
                assert n == expected and 0 <= ng <= min(n, g["groups"])
                assert k in (5, 10) and 0 <= topn <= n
                close(share, div(topn, n))
                top = [r for r in g["top"] if r[0] == y and r[1] <= k]
                assert sum(r[4] for r in top) == topn
            for y, rank, group, size, n in g["top"]:
                assert y in ("all", 0, 1) and 1 <= rank <= 10
                assert type(group) is int and 0 <= group < g["groups"] and 0 < n <= size
        assert [r[0] for r in h["synthetic"]] == ["S-LINK-WARM", "S-P-HIGH", "S-T-HIGH", "S-P-CREDENTIAL", "S-P-PAYMENT", "S-P-SHORT"]
        for case, stub, a, b, ids in h["synthetic"]:
            assert stub == "high_text_stub" and a in LEVELS and b in LEVELS
            assert set(ids) <= {"model.text", "sender.registered", "sender.registered_misused", "rule.otp_request",
                                "tactic.authority", "tactic.urgency", "tactic.payment", "tactic.isolation"}
    assert payload["heads"][0]["models"]["url_sha256"] == payload["heads"][1]["models"]["url_sha256"]


def verify():
    text = REPORT.read_text(encoding="utf-8")
    assert text.count(BEGIN) == text.count(END) == 1
    encoded = text.split(BEGIN + "\n```json\n", 1)[1].split("\n```\n" + END, 1)[0]
    payload = json.loads(encoded)
    validate_aggregate(payload)
    assert text == render(payload)
    print("Report verification passed: completed aggregates, both heads, coverage, conservation and unchanged binary metrics.")


def self_test():
    # Deliberately no pool, intake, model/router or heavy library imports.
    tests = 0
    for start in LEVELS:
        for sender in sorted(CATS["sender_kind"]):
            b, mask, eligible = projection(start, sender, ["model.text", "tactic.payment", "fold.hidden"], [])
            want = start == "likely_scam" and sender == "dlt_header"
            assert eligible == want and b == ("suspicious" if want else start)
            assert (start in FLAG) == (b in FLAG)
            tests += 1
    for ev, links, bit in (([], [], 4), (["model.text", "rule.otp_request"], [], 8),
                           (["model.text", "rule.safety_advice"], [], 8),
                           (["model.text"], ["suspicious"], 16), (["model.text"], ["likely_scam"], 16),
                           (None, [], 32), (["model.text"], None, 32)):
        b, mask, eligible = projection("likely_scam", "dlt_header", ev, links)
        assert not eligible and b == "likely_scam" and mask & bit
        tests += 1
    assert projection("likely_scam", "dlt_header", ["model.text"], ["cant_judge"])[2]
    assert projection("likely_scam", "unknown_value", ["model.text"], [])[1] & 32
    assert projection("likely_scam", "missing", ["model.text"], [])[1] & 32
    assert div(0, 0) is None and wilson(0, 0) == [None, None]
    assert metrics([0, 0, 0, 0])["F1"] is None
    records = [dict(label=0, group=0, a="likely_scam", b="suspicious", eligible=True),
               dict(label=0, group=0, a="likely_scam", b="suspicious", eligible=True),
               dict(label=1, group=1, a="suspicious", b="suspicious", eligible=False),
               dict(label=0, group=2, a="no_warning_signs", b="no_warning_signs", eligible=False)]
    assert confusion(records, "a") == confusion(records, "b") == [1, 2, 1, 0]
    weights = [1 / Counter(r["group"] for r in records)[r["group"]] for r in records]
    assert confusion(records, "a", weights) == confusion(records, "b", weights) == [1., 1., 1., 0.]
    assert metrics(confusion(records, "a", weights))["false_alarm_rate"] == .5
    assert group_analysis([dict(records[0], group=None)]) is None
    # Exercise aggregation, paired bootstrap and exact Markdown/payload round-trip
    # entirely in memory. Groups deliberately have unequal/mixed-label sizes.
    invented = []
    for y in (0, 1):
        for start in LEVELS:
            for sender in sorted(CATS["sender_kind"]):
                i = len(invented)
                b, mask, eligible = projection(start, sender, ["model.text"], [])
                invented.append(dict(row=i, label=y, group=i // 3, sender_kind=sender,
                                     kw_bucket="other", label_priority="1", language="en",
                                     router=start, a=start, b=b, mask=mask, eligible=eligible,
                                     unknown_link=eligible, pending_link=eligible, status="ok"))
    schema = dict(columns=sorted(COLUMNS), optional_present=list(OPTIONAL), optional_absent=[],
                  unknown={k: 0 for k in ("label", *CATS)}, missing={k: 0 for k in CATS},
                  rows=50, labels=[25, 25], groups=17, missing_group_rows=0)
    synthetic = [[case, "high_text_stub", a, b, []] for case, a, b in (
        ("S-LINK-WARM", "likely_scam", "likely_scam"),
        ("S-P-HIGH", "likely_scam", "promotional"), ("S-T-HIGH", "likely_scam", "suspicious"),
        ("S-P-CREDENTIAL", "likely_scam", "likely_scam"), ("S-P-PAYMENT", "likely_scam", "likely_scam"),
        ("S-P-SHORT", "cant_judge", "promotional"))]
    heads = []
    for head in HEADS:
        model = dict(head=head, loaded_kind="muril" if head == "muril" else "tfidf-lr",
                     device="cpu", mask_version="v2", text_sha256="0" * 64, url_sha256="0" * 64,
                     metadata_sha256="0" * 64 if head == "muril" else None,
                     text_thresholds=[.2, .7], url_thresholds=[.3, .8], url_alone_max=1,
                     lang_cap=True, safety_cap=False, fold=True, invest_rules=True)
        heads.append(summarize(dict(head=head, records=invented, schema=schema, models=model,
                                   synthetic=synthetic, guard={phase: {k: 0 for k in ("protected", "network", "write", "process")}
                                                             for phase in ("startup", "scoring")})))
    payload = dict(version=1, completion=COMPLETE, seed=SEED, replicates=REPS,
                   sources=[[rel, "0" * 64] for rel in SOURCES], heads=heads)
    validate_aggregate(payload)
    restored = json.loads(json.dumps(payload, sort_keys=True))
    validate_aggregate(restored)
    assert render(restored) == render(payload)
    tampered = json.loads(json.dumps(payload))
    tampered["heads"][0]["metrics_B"]["FP"] += 1
    try:
        validate_aggregate(tampered)
    except AssertionError:
        pass
    else:
        raise AssertionError()
    assert not any(n.startswith("shield") or n in {"intake_real", "eval_real", "torch", "transformers"} for n in sys.modules)
    print(f"Self-test passed: {tests} predicate cases plus missing/unknown evidence, zero denominators, group weighting, paired bootstrap, aggregate reconciliation and tamper detection; invented inputs only.")


def main():
    args = sys.argv[1:]
    if args == ["--self-test"]:
        self_test(); return
    if args == ["--verify"]:
        verify(); return
    if len(args) in (3, 4) and args[0] == "--worker":
        assert len(args) == 3 or args[3] == "--preflight"
        worker(args[1], int(args[2]), len(args) == 4); return
    if args:
        raise ValueError()
    if REPORT.exists():
        raise FileExistsError()
    source_ids = [[rel, sha(ROOT / rel)] for rel in SOURCES]
    payloads = []
    for head in HEADS:
        print("Scoring head: " + head, flush=True)
        env = dict(os.environ)
        env.pop("SHIELD_TEXT_HEAD", None)
        if head == "baseline":
            env["SHIELD_TEXT_HEAD"] = "baseline"
        env["SHIELD_TEXT_DEVICE"] = "cpu"
        rd, wr = os.pipe()
        proc = subprocess.Popen([sys.executable, "-B", str(Path(__file__).resolve()), "--worker", head, str(wr)],
                                cwd=ROOT, env=env, pass_fds=(wr,), stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(wr)
        result = {"error": "ChildProcessError"}
        with os.fdopen(rd, "rb") as stream:
            for line in stream:
                message = json.loads(line)
                if message.get("progress") is True:
                    assert set(message) == {"progress", "head", "attempted", "successful", "failed"}
                    assert message["head"] == head
                    assert all(type(message[k]) is int and message[k] >= 0 for k in ("attempted", "successful", "failed"))
                    assert message["attempted"] == message["successful"] + message["failed"]
                    print(json.dumps(message), flush=True)
                else:
                    result = message
        code = proc.wait()
        if code or "error" in result:
            print(json.dumps({"head": head, "worker_error": result.get("error", "ChildProcessError"),
                              "unknown_label_count": result.get("unknown_label_count", 0),
                              "stage": result.get("stage"), "attempted": result.get("attempted"),
                              "guard": result.get("guard")}), flush=True)
            raise RuntimeError()
        validate_records(result["records"])
        if not payloads:
            assert set(result["schema"]["columns"]) <= COLUMNS
            print("Column names: " + ", ".join(result["schema"]["columns"]), flush=True)
            print(json.dumps(result["schema"]), flush=True)
        else:
            assert result["schema"] == payloads[0]["schema"]
            assert result["pool_stat"] == payloads[0]["pool_stat"]
            safe_fields = ("row", "label", "group", *CATS)
            assert [[r[k] for k in safe_fields] for r in result["records"]] == [[r[k] for k in safe_fields] for r in payloads[0]["records"]]
        payloads.append(result)
        errors = Counter(r["status"] for r in result["records"] if r["status"] != "ok")
        print(json.dumps({"head": head, "attempted": len(result["records"]),
                          "successful": len(result["records"]) - sum(errors.values()),
                          "failed": sum(errors.values()), "exception_classes": dict(errors)}), flush=True)
        if errors:
            raise RuntimeError()
    summaries = [summarize(p) for p in payloads]
    assert source_ids == [[rel, sha(ROOT / rel)] for rel in SOURCES]
    payload = {"version": 1, "completion": COMPLETE, "seed": SEED, "replicates": REPS,
               "sources": source_ids, "heads": summaries}
    validate_aggregate(payload)
    rendered = render(payload)
    # Render and validate before exclusive-create. A failed score never publishes.
    with REPORT.open("x", encoding="utf-8") as stream:
        stream.write(rendered)
    print("Completed aggregate report published: reports/pool_counterfactual_v1.md", flush=True)
    for paragraph in what_numbers_say(summaries):
        print(paragraph, flush=True)


if __name__ == "__main__":
    try:
        main()
    except BaseException as exc:
        print(error_class(exc), flush=True)
        sys.exit(1)
