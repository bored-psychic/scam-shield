"""Replay generated APK fixtures against the pinned pre-Lv4c application."""

import argparse
from collections import Counter, defaultdict
from contextvars import ContextVar
from functools import wraps
from hashlib import sha256
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
BASE = "027cb8e2b65d947ad588dc0e7dbba7c7465ab8bf"
REPORT = ROOT / "reports/apk_lv4c_diff.md"
HEADS = ("default", "baseline")
ACCESSIBILITY = "apps.accessibility_sensitive"
ACCESSIBILITY_FACT = "manifest_accessibility_sensitive"
LEGACY_ACCESSIBILITY_TITLE = "Accessibility is combined with overlay or SMS-read access."
D12_ACCESSIBILITY_TITLE = "Accessibility and sensitive permissions are declared together."
APK_GOLDEN_TEST = "tests/test_apk_lv1c.py::test_apk_frontend_fixture_matches_engine"
LEGACY_ACCESSIBILITY_DETAIL = (
    "The declared service could interact with screens while the additional permission could expose screens or messages. "
    "This is a warning sign, not proof of behaviour."
)
D12_COMPANIONS = {
    "read SMS": ("sms_permission", "READ_SMS"),
    "receive SMS": ("sms_permission", "RECEIVE_SMS"),
    "draw over other apps": ("overlay_permission", "SYSTEM_ALERT_WINDOW"),
}
GAMBLING_SOURCE = "apps.gambling_source"
GAMBLING_SOURCE_SUFFIX = (
    "Together with the name or package clue, this is an additional warning sign, not proof of behaviour."
)
OLD_SOURCE_DETAIL = "Your answer identifies WhatsApp, Telegram or a direct link as the source. " + GAMBLING_SOURCE_SUFFIX
SOURCE_DETAILS = {
    source: f"Your answer says the app file came through {name} outside the Play Store. " + GAMBLING_SOURCE_SUFFIX
    for source, name in {"telegram": "Telegram", "whatsapp": "WhatsApp", "external_link": "a direct link"}.items()
}
FALLBACK = "category_none"
FALLBACK_PREFIX = "The warning signs found do not match a specific threat category. "
FALLBACK_ALL = FALLBACK_PREFIX + "Each one is listed under Why."
FALLBACK_MORE = FALLBACK_PREFIX + "See Why and Other observations."
SUITES = (
    "test_apps", "test_api", "test_apk", "test_apk_l1a", "test_apk_l1b", "test_dex_strings",
    "test_apk_l2b", "test_apk_optional", "test_gambling", "test_gambling_content", "test_apk_lv1",
    "test_apk_lv1b", "test_apk_lv2b", "test_apk_india_suite", "test_apk_lv3a", "test_apk_lv3b",
    "test_apk_lv3c", "test_apk_lv3d", "test_apk_lv3e1", "test_apk_lv3e2", "test_apk_lv1c",
    "test_apk_lv4a", "test_apk_lv4b",
)
OLD_FLOOD = "test_flood_is_independent_and_precedes_sms"
NEW_FLOOD = "test_flood_is_independent_and_follows_sms"
# These Lv5b fixtures use the inference path with stubs and do not train or install.
LV5B_NODES = (
    "test_switches_precede_bundle_loading", "test_outcome_order_and_raw_threshold",
    "test_unreadable_apk_never_calls_model", "test_memory_error_propagates",
    "test_flood_boundary_and_duplicates", OLD_FLOOD,
    "test_flood_preserves_likely_scam", "test_model_fusion_is_warning_only",
)
# Loaded in parent and spawned workers before pytest or any application imports.
OFFLINE_GUARD = '''
import os
import socket
import sys

def guard(event, args):
    if (event in ("socket.bind", "socket.connect", "socket.sendto", "socket.sendmsg")
            and args[0].family in (socket.AF_INET, socket.AF_INET6)
            or event in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr")):
        caller = sys._getframe(1).f_code
        if (event == "socket.bind" and caller.co_name == "_has_ipv6"
                and os.path.basename(caller.co_filename) == "connection.py"):
            # A dependency checks local IPv6 availability on import. Refuse the
            # bind before it happens without counting it as an outbound attempt.
            raise PermissionError("Lv4c fixture network guard: local IPv6 capability probe")
        import traceback
        call = " ".join(f"{os.path.basename(frame.filename)}:{frame.name}" for frame in traceback.extract_stack(limit=8))
        os.write(2, f"LV4C_BLOCKED_NETWORK {event} {call}\\n".encode())
        raise PermissionError("Lv4c fixture network guard")
    if event in ("open", "os.listdir", "os.scandir") and isinstance(args[0], (str, bytes)):
        path = os.path.realpath(os.fsdecode(args[0]))
        if ("/data/real/" in path + "/" or os.path.basename(path) in
                {"real_test_v1.csv", "final_holdout.csv", "dev_test.csv", "time_dev_test.csv", "families.csv"}):
            os.write(2, b"LV4C_BLOCKED_PROTECTED_FILE\\n")
            raise PermissionError("Lv4c fixture file guard")

sys.addaudithook(guard)
inputs = os.environ.get("LV4C_RUNTIME_INPUTS")
if inputs:
    from pathlib import Path
    from shield import config

    root = Path(inputs)
    for name in ("TEXT_MODEL_PATH", "URL_MODEL_PATH", "MURIL_DIR", "GAMBLING_INDIA_PATH",
                 "GAMBLING_DOMAINS_PATH", "GAMBLING_PLATFORM_HOSTS_PATH"):
        path = getattr(config, name)
        if not path.exists():
            other = root / path.relative_to(config.ROOT)
            if other.exists():
                setattr(config, name, other)
'''


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def named_companions(detail):
    """Verify the explicit permission clause independently of the combiner."""
    match = re.fullmatch(
        r"The declared accessibility service could interact with screens\. "
        r"The manifest also requests permission to (.+)\. This is a warning sign, not proof of behaviour\.", detail,
    )
    if not match:
        return frozenset()
    names = re.split(r", and | and |, ", match[1])
    if not set(names) <= D12_COMPANIONS.keys() or len(set(names)) != len(names):
        return frozenset()
    return frozenset(D12_COMPANIONS[name] for name in names)


def d12_copy_change(old, new):
    """Accept only the reviewed accessibility copy and its identical manifest fact copy."""
    a, b = old.get("accessibility_copy"), new.get("accessibility_copy")
    if (not a or not b or a["detail"] != LEGACY_ACCESSIBILITY_DETAIL
            or a["title"] != LEGACY_ACCESSIBILITY_TITLE or b["title"] != D12_ACCESSIBILITY_TITLE):
        return False
    declared = {key for key in D12_COMPANIONS.values() if digest("android.permission." + key[1]) in old["permissions"]}
    return (bool(declared - {D12_COMPANIONS["receive SMS"]}) and named_companions(b["detail"]) == declared
            and a["evidence"] == b["evidence"] and a["fact"] == b["fact"])


def copy_changes(old, new):
    """Verify the exact copy changes and identify their affected payloads."""
    evidence, facts, projections = set(), set(), set()
    if d12_copy_change(old, new):
        evidence.add(ACCESSIBILITY)
        facts.add(ACCESSIBILITY_FACT)
        projections.add("accessibility_copy")
    a, b = old.get("gambling_source_copy"), new.get("gambling_source_copy")
    if (a and b and a["detail"] == OLD_SOURCE_DETAIL and b["detail"] in SOURCE_DETAILS.values()
            and a["evidence"] == b["evidence"]):
        evidence.add(GAMBLING_SOURCE)
        projections.add("gambling_source_copy")
    a, b = old.get("fallback_copy"), new.get("fallback_copy")
    if (a and b and a["value"] == FALLBACK_ALL and b["value"] == FALLBACK_MORE
            and a["fact"] == b["fact"] and a["warnings"] == b["warnings"]
            and set(b["warnings"]) - dict(new["reasons"]).keys()):
        facts.add(FALLBACK)
        projections.add("fallback_copy")
    return evidence, facts, projections


def projection(report):
    """Compare every field while keeping arbitrary fact values and upload hashes out of captures."""
    body = dict(report)
    items = body.pop("evidence")
    reasons = []
    for title in body.pop("reasons"):
        ids = [item["id"] for item in items if item["title"] == title]
        if len(ids) != 1:
            raise ValueError("APK reason title does not identify exactly one evidence row")
        reasons.append((ids[0], title))
    if len({item["id"] for item in items}) != len(items):
        raise ValueError("Duplicate APK evidence ID")
    details = body.pop("details")
    facts = [dict(fact) for fact in details["facts"]]
    lines = []
    for fact in facts:
        if fact["key"] == "signer" and fact["status"] in ("ok", "partial"):
            schemes = [re.fullmatch(r"[0-9a-f]{64} (\(.+\))", line) for line in fact["value"].splitlines()]
            if schemes and all(schemes):
                # Signing fixtures generate fresh keys per process. Compare the number of
                # certificates and their scheme sets without exporting those fingerprints.
                fact["value"] = sorted(match[1] for match in schemes)

        if fact["key"] == "permissions" and fact["value"] != "None declared":
            lines = [digest(line) for line in fact["value"].splitlines()]
            fact["value"] = sorted(lines)
    level = body.pop("level")
    projected = {
        "level": level, "reasons": reasons, "evidence_order": [item["id"] for item in items],
        "evidence_payload": {item["id"]: digest(item) for item in items},
        "fields": {key: digest(value) for key, value in body.items()},
        "details": digest({key: value for key, value in details.items() if key != "facts"}),
        "facts": [(fact["key"], digest(fact)) for fact in facts],
        "categories": [fact["key"] for fact in facts if fact["key"].startswith("category_")],
        "permissions": lines,
    }
    for item in items:
        if item["id"] == GAMBLING_SOURCE:
            projected["gambling_source_copy"] = {
                "detail": item["detail"],
                "evidence": digest({key: value for key, value in item.items() if key != "detail"}),
            }
        if item["id"] == ACCESSIBILITY:
            fact, = (fact for fact in facts if fact["key"] == ACCESSIBILITY_FACT)
            assert (item["title"], item["detail"]) == (fact["value"], fact["why"])
            projected["accessibility_copy"] = {
                "title": item["title"],
                "detail": item["detail"],
                "evidence": digest({key: value for key, value in item.items() if key not in {"title", "detail"}}),
                "fact": digest({key: value for key, value in fact.items() if key not in {"value", "why"}}),
            }
    for fact in facts:
        if fact["key"] == FALLBACK:
            projected["fallback_copy"] = {
                "value": fact["value"],
                "fact": digest({key: value for key, value in fact.items() if key != "value"}),
                "warnings": sorted(item["id"] for item in items if item["effect"] in {"caution", "danger"}),
            }
    return projected


class Recorder:
    def __init__(self, root, output, check_golden):
        self.root = root
        self.output = output
        self.check_golden = check_golden
        self.case = None
        self.routes = Counter()
        self.rows = {}
        self.effects = {}
        self.traces = {}
        self.golden_traces = None
        self.other_goldens = {}
        self.warning_cases = 0
        self.info_reasons = []
        self.depth = ContextVar("apk_recorder_depth", default=0)
        self.trace = ContextVar("apk_recorder_trace", default=None)

    def call_key(self, case, route):
        self.routes[case, route] += 1
        return case, route, self.routes[case, route]

    def add(self, key, report, trace=()):
        if key in self.rows:
            raise AssertionError(f"Duplicate call key: {key}")
        projected = self.rows[key] = projection(report)
        self.effects[key] = {item["id"]: item["effect"] for item in report["evidence"]}
        if report["level"] in ("suspicious", "likely_scam"):
            self.warning_cases += 1
            warnings = {item["id"] for item in report["evidence"] if item["effect"] in ("caution", "danger")}
            info = [evidence_id for evidence_id, _ in projected["reasons"] if evidence_id not in warnings]
            if info:
                self.info_reasons.append((key, info))
        if trace:
            self.traces[key] = trace

    def pytest_sessionstart(self, session):
        from shield.api import main as api
        from shield.apps import apk, pool

        for module in (apk, pool, api):
            assert Path(module.__file__).resolve().is_relative_to(self.root / "src")
        combine = getattr(apk, "combine_apk_assessment", None)
        if combine is not None:
            @wraps(combine)
            def observe_assessment(*args, **kwargs):
                result = combine(*args, **kwargs)
                trace = self.trace.get()
                if trace is not None:
                    support = {entry.record.id: sorted(entry.support) for entry in result.ordered_findings}
                    trace.extend(
                        (entry.record.id, [(rep, support[rep]) for rep in entry.folded_under], sorted(entry.support))
                        for entry in result.ordered_findings if entry.folded_under
                    )
                return result

            apk.combine_apk_assessment = observe_assessment
        for module, name, route in (
            (apk, "analyse_apk", "analyse_apk"), (apk, "check_apk", "check_apk"),
            (apk, "unreadable", "unreadable"), (pool, "failure_report", "worker_failure"),
        ):
            setattr(module, name, self.wrap(getattr(module, name), route))
        # The API imports the pool failure helper by value. Observe its outermost route only.
        api.failure_report = pool.failure_report
        apk_route, = [route for route in api.app.routes if route.name == "check_request"]
        endpoint = apk_route.dependant.call

        @wraps(endpoint)
        async def http(request):
            if not request.headers.get("content-type", "").lower().startswith("multipart/form-data"):
                return await endpoint(request)
            token = self.depth.set(self.depth.get() + 1)
            trace = []
            trace_token = self.trace.set(trace)
            try:
                result = await endpoint(request)
            finally:
                self.trace.reset(trace_token)
                self.depth.reset(token)
            if isinstance(result, dict) and result.get("input") == "apk" and self.case is not None:
                route = "http_worker" if getattr(request.app.state, "apk_pool", None) else "http_in_process"
                self.add(self.call_key(self.case, route), result, trace)
            return result

        apk_route.dependant.call = http
        submit = pool.ApkPool.submit

        @wraps(submit)
        def observe_submit(instance, *args, **kwargs):
            case = self.case
            nested = self.depth.get()
            token = self.depth.set(nested + 1)
            try:
                future = submit(instance, *args, **kwargs)
            finally:
                self.depth.reset(token)
            if case is not None and not nested:
                key = self.call_key(case, "worker")

                def observe_result(done):
                    if not done.cancelled() and done.exception() is None and done.result() is not None:
                        self.add(key, done.result().model_dump(mode="json"))

                future.add_done_callback(observe_result)
            return future

        pool.ApkPool.submit = observe_submit

    def wrap(self, function, route):
        @wraps(function)
        def call(*args, **kwargs):
            case = self.case
            depth = self.depth.get()
            token = self.depth.set(depth + 1)
            trace = [] if not depth else self.trace.get()
            trace_token = self.trace.set(trace)
            try:
                result = function(*args, **kwargs)
            finally:
                self.trace.reset(trace_token)
                self.depth.reset(token)
            if case is not None and not depth:
                report = result.report if route == "analyse_apk" else result
                self.add(self.call_key(case, route), report.model_dump(mode="json"), trace)
            elif not depth and route == "check_apk" and self.golden_traces is not None:
                self.golden_traces.append(trace)
            return result
        return call

    def pytest_collection_finish(self, session):
        import test_api

        original = test_api.check
        case_ids = [case["id"] for case in test_api.INPUTS]
        assert len(set(case_ids)) == len(case_ids) == 69

        @wraps(original)
        def compare_auto(client, kind, **fields):
            response = original(client, kind, **fields)
            if kind == "auto" and sys._getframe(1).f_code is test_api.t15.__code__:
                assert response.status_code == 200
                report = test_api.without_ms(response.json())
                self.other_goldens[case_ids[len(self.other_goldens)]] = digest(report)
            return response

        test_api.check = compare_auto

    def pytest_runtest_setup(self, item):
        node = item.nodeid
        if node.startswith(f"tests/test_apk_lv5b.py::{NEW_FLOOD}["):
            # Keep comparison IDs stable across the test's name correction.
            node = node.replace(NEW_FLOOD, OLD_FLOOD, 1)
        if r"\x" in node and hasattr(item, "callspec"):
            indices = "-".join(str(index) for index in item.callspec.indices.values())
            node = f"{node.partition('[')[0]}[parameter-{indices}]"
        self.case = node

    def pytest_sessionfinish(self, session, exitstatus):
        from importlib.util import module_from_spec, spec_from_file_location
        from fixtures_apk_india import CASES

        self.case = None
        spec = spec_from_file_location("lv4c_frontend_fixture", self.root / "frontend/scripts/dump_apk_fixture.py")
        generator = module_from_spec(spec)
        spec.loader.exec_module(generator)
        self.golden_traces = []
        goldens = generator.build_reports()
        checked_in = json.loads(generator.FIXTURE.read_text())
        if self.check_golden:
            assert goldens == checked_in
        assert [entry["label"] for entry in goldens] == [entry["label"] for entry in checked_in]
        assert len(goldens) == len({entry["label"] for entry in goldens}) == 11
        for entry, trace in zip(goldens, self.golden_traces, strict=True):
            self.add(self.call_key(entry["label"], "frontend_golden"), entry["report"], trace)
        self.golden_traces = None
        india = {case.id: (case.policy_kind, case.policy_level, case.status) for case in CASES}
        self.output.write_text(json.dumps({
            "exit": int(exitstatus), "rows": list(self.rows.items()), "traces": list(self.traces.items()),
            "effects": list(self.effects.items()),
            "other_goldens": self.other_goldens, "india": india,
            "warning_cases": self.warning_cases, "info_reasons": self.info_reasons,
            "checked_in_goldens": {entry["label"]: projection(entry["report"]) for entry in checked_in},
        }))


def run_pytest(root, scratch, head, *, base=False, focused=False):
    env = dict(os.environ)
    for key in (
        "SHIELD_APK_DATA_ROOT", "SHIELD_APK_FINAL_HOLDOUT", "SHIELD_TEXT_HEAD",
        "SHIELD_APK_WORKERS", "SHIELD_APK_MODEL", "SHIELD_APK_CLASSIFIER", "SAFE_BROWSING_KEY",
        "PYTEST_ADDOPTS",
    ):
        env.pop(key, None)
    env.update(
        PYTHONPATH=os.pathsep.join(map(str, (scratch, root / "src"))),
        PYTHONDONTWRITEBYTECODE="1", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TRANSFORMERS_OFFLINE="1",
        SHIELD_LIVE_CHECKS="0", TLDEXTRACT_CACHE=str(scratch / "tldextract"),
    )
    if head == "baseline":
        env["SHIELD_TEXT_HEAD"] = head
    paths = [f"tests/{name}.py" for name in SUITES]
    paths += ["--deselect=tests/test_apk_lv4b.py::test_uvicorn_socket_close_cancels_running_job"]
    paths += [f"tests/test_apk_lv5b.py::{NEW_FLOOD if not base and node == OLD_FLOOD else node}"
              for node in LV5B_NODES]
    new_suite = root / "tests/test_apk_lv4c.py"
    if focused and new_suite.is_file():
        paths.append(str(new_suite))
    output = scratch / "capture.json"
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    if not focused:
        env["LV4C_CAPTURE"] = str(output)
        env["LV4C_BASE"] = str(int(base))
        command = [sys.executable, str(Path(__file__).resolve()), "--record"]
    completed = subprocess.run(
        [*command, "--basetemp", str(scratch / "pytest"), "--tb=line", "--capture=tee-sys", *paths],
        cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    if completed.stdout:
        print(completed.stdout, end="", flush=True)
    network = completed.stdout.count("LV4C_BLOCKED_NETWORK")
    protected = completed.stdout.count("LV4C_BLOCKED_PROTECTED_FILE")
    if network or protected:
        raise RuntimeError("Fixture capture attempted network access or a protected file read")
    if focused:
        return completed.returncode
    if not output.is_file():
        raise RuntimeError(f"Fixture capture produced no comparisons (exit {completed.returncode})")
    capture = json.loads(output.read_text())
    assert capture["exit"] == completed.returncode
    summary = re.search(r"^((?:\d+ [a-z]+(?:, )?)+) in [\d.]+s", completed.stdout, re.MULTILINE)
    capture["pytest_summary"] = summary.group(1) if summary else "no pytest count"
    capture["pytest_failures"] = re.findall(r"^FAILED (\S+)", completed.stdout, re.MULTILINE)
    return {tuple(key): record for key, record in capture["rows"]}, completed.returncode, network, capture


def snapshot(destination):
    """Extract tracked source and fixtures only, without using the Git index."""
    destination.mkdir()
    archive = subprocess.check_output([
        "git", "archive", BASE, "src", "tests", "scripts", "frontend/scripts",
        "frontend/src", "pyproject.toml", "requirements.txt",
        "requirements-apk-train.txt",
    ], cwd=ROOT)
    subprocess.run(["tar", "-xf", "-", "-C", str(destination)], input=archive, check=True)
    # Share local runtime inputs without copying data, models or the Git tree.
    for name in ("models",):
        if (ROOT / name).exists():
            (destination / name).symlink_to(ROOT / name, target_is_directory=True)
    (destination / "data").mkdir()
    for name in ("reference", "final"):
        if (ROOT / "data" / name).exists():
            (destination / "data" / name).symlink_to(ROOT / "data" / name, target_is_directory=True)


def cell(value):
    return str(value).replace("|", r"\|").replace("\n", " ")


def reason_list(record, *, show_detail=False, show_source=False):
    def render(key, title):
        if show_detail and key == ACCESSIBILITY:
            title += " " + record["accessibility_copy"]["detail"]
        if show_source and key == GAMBLING_SOURCE:
            title += " " + record["gambling_source_copy"]["detail"]
        return f"`{key}` {title}"
    return "<br>".join(render(key, title) for key, title in record["reasons"]) or "—"


def table(lines, columns, rows):
    lines.extend(("", "| " + " | ".join(columns) + " |", "| " + " | ".join("---" for _ in columns) + " |"))
    lines.extend("| " + " | ".join(map(cell, row)) + " |" for row in rows)


def compare(captures, candidate, approvals, out):
    lines = [
        "# Lv4c APK fixture comparison", "", "Option (a). The baseline source is "
        f"`{BASE}`. Candidate source is {candidate}.",
        "", "Both text heads use generated fixtures, offline guards and isolated pytest caches.",
        "Ephemeral signer fingerprints are compared by certificate count and scheme sets.",
        "The real TCP disconnect test and APK benchmark, trainer and installer paths are outside this offline run.",
    ]
    changes, levels, unexpected, unmatched, inventory, unapproved, india_rows = [], [], [], [], [], [], []
    lines.extend(("", "Replay from the same checkout and runtime inputs with",
                  "`.venv/bin/python scripts/apk_lv4c_diff.py --out /tmp/apk_lv4c_replay.md`.",
                  "Pass `--runtime-inputs PATH` if the local model and link inputs live in another checkout.",
                  "The comparator exits nonzero while required approvals or checks are outstanding."))
    approved = {}
    golden_proposals = []
    reason_changes = 0
    for head, (before, after) in captures.items():
        left, old_exit, old_network, old_capture = before
        right, new_exit, new_network, new_capture = after
        traces = {tuple(key): trace for key, trace in new_capture.get("traces", ())}
        lines.append(f"- {head}: pytest exits {old_exit} / {new_exit}, network attempts {old_network} / {new_network}.")
        if "pytest_summary" in old_capture and "pytest_summary" in new_capture:
            lines.append(f"  Pytest summaries: {old_capture['pytest_summary']} / {new_capture['pytest_summary']}. "
                         "Only exit-0 runs count as passing.")
        for label, capture in (("baseline source", old_capture), ("candidate", new_capture)):
            if capture.get("pytest_failures"):
                lines.append(f"  Failed on {label}: " + ", ".join(f"`{node}`" for node in capture["pytest_failures"]) + ".")
        old_other, new_other = old_capture["other_goldens"], new_capture["other_goldens"]
        golden_differences = sorted(key for key in old_other.keys() | new_other.keys()
                                    if old_other.get(key) != new_other.get(key))
        lines.append(f"- {head}: {len(old_other)} / {len(new_other)} message and link goldens, "
                     f"{len(golden_differences)} differences after removing elapsed milliseconds.")
        lines.append(f"- {head}: {new_capture['warning_cases']} candidate warning-level reports checked for "
                     f"info-tier top reasons, {len(new_capture['info_reasons'])} violations.")
        for (case, route, ordinal), ids in new_capture["info_reasons"]:
            unexpected.append(("—", f"{head} · {case} · {route} #{ordinal}", f"info-tier top reasons: {', '.join(ids)}"))
        for key in golden_differences:
            unexpected.append(("—", f"{head} · {key}", "message or link Report"))
        if len(old_other) != 69 or len(new_other) != 69:
            unexpected.append(("—", head, "incomplete message and link golden capture"))

        modules = defaultdict(lambda: [0, 0, 0])
        paired_levels = len(levels)
        for key in sorted(left.keys() | right.keys()):
            case, route, ordinal = key
            counts = modules[case.split("::", 1)[0] if "::" in case else "frontend goldens", route]
            counts[0] += key in left
            counts[1] += key in right
            identity = f"{head} · {case} · {route} #{ordinal}"
            if key not in left or key not in right:
                unmatched.append((identity, "baseline only" if key in left else "candidate only"))
                continue
            counts[2] += 1
            old, new = left[key], right[key]
            if route == "frontend_golden":
                checked_in = new_capture["checked_in_goldens"][case]
                if checked_in != new:
                    if checked_in["level"] != new["level"]:
                        row = "L4C-" + digest((head, key, "checked_in"))[:14]
                        levels.append((row, f"{head} · {case} · checked-in golden", checked_in["level"], new["level"]))
                    golden_proposals.append((head, case, reason_list(checked_in, show_detail=True), reason_list(new, show_detail=True),
                                             ", ".join(checked_in["evidence_order"]),
                                             ", ".join(new["evidence_order"])))
            if head == "default" and "::test_india_fixture[" in case and route == "check_apk":
                label = case.split("[", 1)[1].split("-", 1)[0].rstrip("]")
                kind, target, status = new_capture["india"][label]
                india_rows.append((label, old["level"], new["level"], kind, target, status,
                                   ", ".join(key for key, _ in old["reasons"]),
                                   ", ".join(key for key, _ in new["reasons"]),
                                   ", ".join(name.removeprefix("category_") for name in new["categories"])))
            if old == new:
                continue
            row = "L4C-" + digest((head, key))[:14]
            if old["level"] != new["level"]:
                levels.append((row, identity, old["level"], new["level"]))
            copy_evidence, copy_facts, copy_projections = copy_changes(old, new)
            for field in ("fields", "details", "facts", "evidence_payload", "categories",
                          "accessibility_copy", "gambling_source_copy", "fallback_copy"):
                if old.get(field) == new.get(field):
                    continue
                if field == "evidence_payload":
                    if ({key: value for key, value in old[field].items() if key not in copy_evidence}
                            == {key: value for key, value in new[field].items() if key not in copy_evidence}):
                        continue
                if field == "facts":
                    if ([fact for fact in old[field] if fact[0] not in copy_facts]
                            == [fact for fact in new[field] if fact[0] not in copy_facts]):
                        continue
                if field not in copy_projections:
                    unexpected.append((row, identity, field))
            if Counter(old["permissions"]) != Counter(new["permissions"]):
                unexpected.append((row, identity, "permissions multiset"))
            if old["reasons"] != new["reasons"]:
                reason_changes += 1
            nuances = []
            if ACCESSIBILITY in copy_evidence:
                nuances.append("D12 changes the combined accessibility title and detail and their manifest fact copy.")
            if GAMBLING_SOURCE in copy_evidence:
                nuances.append("D11 names the supplied delivery source and states that it was outside the Play Store.")
            if FALLBACK in copy_facts:
                nuances.append("The threat category fallback now points to Why and Other observations.")
            folds = traces.get(key, ())
            for finding, representatives, support in folds:
                if finding in old["evidence_order"]:
                    keys = ", ".join(f"{family}[{value}]" for family, value in support)
                    nuances.append(f"{finding} folds under {', '.join(rep for rep, _ in representatives)} via {keys}.")
            if old["reasons"] != new["reasons"] and not folds:
                if "apps.apk_unreadable" in new["evidence_order"]:
                    nuances.append("D7 orders hash reputation, disguise, base failure and filename in full evidence.")
                else:
                    nuances.append("D5 ranks effective tier, precedence slot and evidence ID.")
            if old["evidence_order"] != new["evidence_order"]:
                nuances.append("Evidence order: " + ", ".join(old["evidence_order"]) + " → "
                               + ", ".join(new["evidence_order"]))
            if old["permissions"] != new["permissions"]:
                positions = defaultdict(list)
                for index, value in reversed(list(enumerate(old["permissions"], 1))):
                    positions[value].append(index)
                order = [positions[value].pop() if positions[value] else "new" for value in new["permissions"]]
                nuances.append("Permission order by baseline line number: " + ", ".join(map(str, order)))
            copy_options = dict(show_detail=ACCESSIBILITY in copy_evidence, show_source=GAMBLING_SOURCE in copy_evidence)
            changes.append((row, identity, f'{old["level"]} → {new["level"]}', reason_list(old, **copy_options),
                            reason_list(new, **copy_options),
                            "<br>".join(nuances) or "Ranked selection changed"))
            change_digest = digest((old, new))
            approval = approvals.get(row)
            reference = approval.get("owner_approval") if approval else None
            if approval and approval.get("digest") == change_digest and isinstance(reference, str) and reference.strip():
                approved[row] = (change_digest, reference.strip().replace("\n", " ").replace("\r", " "))
            else:
                unapproved.append((row, change_digest))
        inventory.extend((head, module, route, *counts) for (module, route), counts in sorted(modules.items()))
        lines.append(f"- {head}: {sum(counts[2] for counts in modules.values())} paired APK Reports, "
                     f"{len(levels) - paired_levels} level changes including checked-in golden checks.")
    stale = sorted(approvals.keys() - approved.keys())
    lines.extend(("", f"**Level changes: {len(levels)}. Reason-list changes: {reason_changes}.**",
                  f"Changed rows: {len(changes)}. Unmatched: {len(unmatched)}. Unexpected fields: {len(unexpected)}.",
                  "", "## Owner approvals", "",
                  "- **Decided.** The owner approved L4C-D1–D9 and L4C-D10, as recorded in the design. The owner "
                  "approved L4C-D11 and L4C-D12 on 28 Nov 2026. The owner accepted four `apps.ap11_context` "
                  "rows as cap displacement on the same date.",
                  f"- **{'PENDING' if unapproved else 'Recorded'}.** Written sign-off for {len(unapproved)} "
                  "comparison rows, with the row ID, exact "
                  "old and new values, and the owner approval reference. The owner commits the approvals. "
                  "[Grouped review](apk_lv4c_row_signoff.md) · [Row ledger](apk_lv4c_row_signoff.csv)",
                  f"- **{'PENDING' if golden_proposals else 'None pending'}.** Review and approve new frontend "
                  "golden proposals listed below. The previously approved golden changes, including the four applied "
                  "in round 2, are recorded in the design.",
                  "- **PENDING.** The final committed candidate's release and freeze receipts are collected "
                  "after the owner commits the approved changes.",
                  "", "## Frontend goldens proposed for owner approval"))
    if golden_proposals:
        lines.extend(("", "Old rows come from the checked-in `apk.json`. Proposed rows come from the candidate. "
                      "The full frontend fixture equality test remains in the suite."))
        table(lines, ("Text head", "Fixture", "Old Why", "Proposed Why", "Old evidence order", "Proposed evidence order"),
              golden_proposals)
    else:
        lines.extend(("", "None."))
    lines.extend(("", "## Level changes"))
    table(lines, ("Row", "Fixture and route", "Old", "New"), levels)
    lines.extend(("", "## Reason and order changes"))
    table(lines, ("Row", "Fixture and route", "Level", "Old top three", "New top three", "Difference"), changes)
    lines.extend(("", "## India 21", "", "Policy outcomes use the fixture's exact or minimum level."))
    outcomes = Counter(row[5] for row in india_rows)
    lines.append(f"{outcomes['pass']} policy matches, {outcomes['known limit']} known limit and {outcomes['gap']} gap.")
    table(lines, ("Case", "Old level", "New level", "Policy", "Target", "Outcome", "Old reason IDs",
                  "New reason IDs", "Categories"), india_rows)
    lines.extend(("", "## Unmatched cases and unexpected fields"))
    table(lines, ("Fixture and route", "Side"), unmatched)
    table(lines, ("Row", "Fixture and route", "Unexpected field"), unexpected)
    lines.extend(("", "## Pending owner review"))
    table(lines, ("Row", "Change digest"), unapproved)
    lines.extend(("", "## Recorded owner approvals"))
    table(lines, ("Row", "Change digest", "Owner reference"),
          [(row, *values) for row, values in approved.items()])
    lines.extend(("", "## Stale or incomplete approvals"))
    if stale:
        lines.append(f"Stale approvals: {', '.join(stale)}.")
    lines.extend(("", "## Call inventory"))
    table(lines, ("Text head", "Module", "Route", "Baseline", "Candidate", "Paired"), inventory)
    out.write_text("\n".join(lines) + "\n")
    return bool(levels or unexpected or unmatched or unapproved or stale
                or any(capture[1] for pair in captures.values() for capture in pair))


def main():
    if sys.argv[1:2] == ["--record"]:
        import pytest

        recorder = Recorder(Path.cwd(), Path(os.environ["LV4C_CAPTURE"]), os.environ["LV4C_BASE"] == "1")
        return pytest.main([*sys.argv[2:], "-q", "-p", "no:cacheprovider"], plugins=[recorder])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--focused", action="store_true", help="run the permitted regression suites without recording")
    parser.add_argument("--baseline-only", action="store_true", help="run focused checks against the pinned baseline")
    parser.add_argument("--approvals", type=Path, help="JSON keyed by row ID with digest and owner_approval")
    parser.add_argument("--runtime-inputs", type=Path, help="read-only checkout with existing text/link runtime artifacts")
    parser.add_argument("--capture-dir", type=Path, help="save fixture projections for the row sign-off checker")
    parser.add_argument("--out", type=Path, default=REPORT, help="comparison report path (default: reports/apk_lv4c_diff.md)")
    args = parser.parse_args()
    if args.runtime_inputs:
        os.environ["LV4C_RUNTIME_INPUTS"] = str(args.runtime_inputs.resolve())
    approvals = json.loads(args.approvals.read_text()) if args.approvals else {}
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    dirty = subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=no", "--", "src", "tests", "scripts", "frontend"],
        cwd=ROOT, text=True,
    )
    candidate = f"the uncommitted working tree over `{commit}`" if dirty else f"`{commit}`"
    sources = {str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest()
               for path in sorted((ROOT / "src/shield/apps").glob("*.py"))}
    candidate += " with APK runtime source digest `" + digest(sources) + "`"
    with tempfile.TemporaryDirectory(prefix=".lv4c-", dir=ROOT) as directory:
        scratch = Path(directory)
        if args.focused or args.baseline_only:
            root = ROOT
            if args.baseline_only:
                root = scratch / "baseline"
                snapshot(root)
            exits = []
            for head in HEADS:
                run = scratch / head
                run.mkdir()
                (run / "sitecustomize.py").write_text(OFFLINE_GUARD)
                exits.append(run_pytest(root, run, head, base=args.baseline_only, focused=True))
            return int(any(exits))
        baseline = scratch / "baseline"
        snapshot(baseline)
        captures = {}
        for head in HEADS:
            pair = []
            for label, root in (("before", baseline), ("after", ROOT)):
                run = scratch / f"{head}-{label}"
                run.mkdir()
                (run / "sitecustomize.py").write_text(OFFLINE_GUARD)
                print(f"Capturing {head} {label}", flush=True)
                pair.append(run_pytest(root, run, head, base=label == "before"))
                if args.capture_dir:
                    args.capture_dir.mkdir(parents=True, exist_ok=True)
                    (args.capture_dir / f"{head}-{label}.json").write_text(json.dumps(pair[-1][3]))
            captures[head] = pair
        return int(compare(captures, candidate, approvals, args.out))


if __name__ == "__main__":
    sys.exit(main())
