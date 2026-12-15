"""Lv6b private projection, filesystem, isolation and spawned worker checks."""
import asyncio
from dataclasses import replace
from datetime import datetime, timezone
import errno
import fcntl
import json
import math
import os
from pathlib import Path
import re
import stat
from typing import get_args

from fastapi.testclient import TestClient
import pytest

from fixtures_apk_india import sample
from shield.api import apk_research as api
from shield.apps import apk, apk_research as research, apk_research_store as store
from shield.apps import catalog, evidence, permission_classifier, threat_labels
from test_apk import archive
from test_apk_l1a import launcher, service
from test_api import network_gate

CANARY = "private_x3Z7 https://canary.invalid/ 192.0.2.47 9876501234 research@upi"
IDENTIFIER = "a" * 32
PROTECTED = research.HOLDOUT


@pytest.fixture
def enabled(monkeypatch, tmp_path):
    monkeypatch.setenv(research.FLAG, "1")
    monkeypatch.delenv(PROTECTED, raising=False)
    monkeypatch.setenv("SHIELD_HASH_LOOKUP_ENABLED", "0")
    monkeypatch.delenv("SHIELD_HASH_API_KEY", raising=False)
    monkeypatch.setattr(apk, "RBI_PATH", tmp_path / "rbi.json")
    monkeypatch.setattr(catalog, "CATALOG_PATH", tmp_path / "catalog.json")
    return tmp_path.resolve()


@pytest.fixture
def projection(enabled):
    reply = research.analyse_for_research(b"unreadable fixture")
    assert reply.status == "projected"
    return reply.projection


@pytest.mark.parametrize(("flag", "holdout", "expected"), [
    (None, None, False), ("", None, False), ("true", None, False), ("01", None, False),
    ("1", "0", False), ("1", "", False), ("1", None, True),
])
def test_exact_opt_in_and_holdout_presence(flag, holdout, expected):
    env = {key: value for key, value in ((research.FLAG, flag), (PROTECTED, holdout)) if value is not None}
    date = datetime(2026, 11, 29, tzinfo=timezone.utc)
    assert research.allowed(date, environ=env) is expected


@pytest.mark.parametrize(("utc", "expected"), [
    ("2026-12-03T18:29:59+00:00", True), ("2026-12-03T18:30:00+00:00", False),
    ("2026-12-04T18:29:59+00:00", False), ("2026-12-04T18:30:00+00:00", False),
    ("2026-12-05T18:29:59+00:00", False), ("2026-12-05T18:30:00+00:00", True),
])
def test_ist_interlock_boundaries(enabled, utc, expected):
    assert research.allowed(datetime.fromisoformat(utc)) is expected


@pytest.mark.parametrize("metadata", [
    b'{"loan_access":"yes","loan_access":"no"}', b'{"hash_lookup":false}', b'{"file_name":null}',
    b'{"context":"kyc"}', b'{"double_extension":1}', b'{"declared_type":true}',
    b'{"loan_access":"sometimes"}', b'[]', b'{"extra":NaN}', b'\xff', b" " * 4097,
])
def test_private_metadata_rejects_invalid_inputs(metadata):
    with pytest.raises(ValueError):
        api.parse_metadata(metadata)


def test_private_metadata_matches_public_defaults():
    options = api.parse_metadata(b'{"loan_access":"yes"}')
    assert options["answers"] is None and options["loan_access"] == "yes" and options["hash_lookup"] is False
    options = api.parse_metadata(b'{"context":"kyc","delivery_source":"whatsapp","declared_type":"apk","double_extension":true}')
    assert options["answers"]["hash_lookup"] is False and options["answers"]["context"] == "kyc"
    assert options["declared_type"] == "apk" and options["double_extension"] is True


@pytest.mark.parametrize("kind", ["clean", "suspicious", "folded", "unreadable", "no_dex", "packed"])
def test_projection_matches_one_static_analysis(enabled, monkeypatch, kind):
    simple = sample(CANARY, "com.fixture.viewer")
    variants = {
        "clean": simple.data,
        "suspicious": sample(CANARY, "com.fixture.viewer", ("READ_SMS",)).data,
        "folded": sample(CANARY, "com.fixture.viewer", ("READ_SMS", "SYSTEM_ALERT_WINDOW"),
                         components=[launcher(), service("BIND_ACCESSIBILITY_SERVICE")]).data,
        "unreadable": b"structurally unreadable " + CANARY.encode(),
        "no_dex": archive(dex=None),
        "packed": archive(extras=[("lib/arm64-v8a/libjiagu.so", CANARY.encode())]),
    }
    original = apk.analyse_apk
    expected = original(variants[kind])
    calls = []

    def count(*args, **kwargs):
        assert kwargs["hash_lookup"] is False
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(apk, "analyse_apk", count)
    with network_gate() as attempts:
        reply = research.analyse_for_research(variants[kind], hash_lookup=True)
    assert calls == [1] and attempts == []
    assert reply.status == "projected" and reply.level == expected.report.level.value
    private = reply.projection
    assert private.ranked_reason_ids == list(expected.ranked_reason_ids)
    assert [row.id for row in private.evidence] == [row.id for row in expected.records]
    assert [row.folded_under for row in private.evidence] == list(map(list, expected.folded_under))
    assert [row.part for row in private.coverage] == list(evidence.PARTS)
    assert CANARY not in reply.model_dump_json()
    assert "canary.invalid" not in reply.model_dump_json()
    if kind == "folded":
        assert any(row.folded_under for row in private.evidence)
    assert research.decode_reply(reply.model_dump_json().encode()) == reply


def test_projector_ignores_prose_and_rejects_reputation(enabled, monkeypatch):
    result = apk.analyse_apk(b"unreadable")
    raw = replace(result.records[0], title=CANARY, detail=CANARY, tag=CANARY[:20], shown_source=CANARY)
    monkeypatch.setattr(apk, "analyse_apk", lambda *a, **k: replace(result, records=(raw,)))
    reply = research.analyse_for_research(b"unreadable")
    assert reply.status == "projected" and "canary.invalid" not in reply.model_dump_json()

    finding = evidence.direct("hash_malicious", "Fixture", "", tag="APK warning",
                              effect=apk.Effect.DANGER, shown_source="VirusTotal file-hash report")
    monkeypatch.setattr(apk, "analyse_apk", lambda *a, **k: replace(result, records=(finding,)))
    reply = research.analyse_for_research(b"unreadable")
    assert reply.model_dump() == {"status": "projection_refused", "level": None, "projection": None}


@pytest.mark.parametrize("mutation", [
    lambda d: d["evidence"][0].update(title=CANARY),
    lambda d: d["evidence"][0].update(counts={"string_hits": 1}),
    lambda d: d["evidence"][0].update(source="hash_reputation"),
    lambda d: d["evidence"][0].update(category="forged"),
    lambda d: d["evidence"][0].update(tier="impossible"),
    lambda d: d["evidence"][0].update(folded_under=["apps.apk_unreadable"]),
    lambda d: d["evidence"].append(d["evidence"][0]),
    lambda d: d["coverage"][0].update(counts={"components": True}),
    lambda d: d["coverage"][0].update(counts={"components": "1"}),
    lambda d: d["coverage"][0].update(reason="deadline"),
    lambda d: d["coverage"].reverse(),
    lambda d: d["ranked_reason_ids"].append("apps.copycat"),
    lambda d: d["model"].update(raw_score=float("inf")),
    lambda d: d["model"].update(state="eligible", raw_score=1, cutoff_raw=1.0, flagged=True),
    lambda d: d["timings_ms"].update(analysis=12),
])
def test_closed_projection_refuses_invalid_shapes(projection, mutation):
    value = projection.model_dump()
    mutation(value)
    with pytest.raises(ValueError):
        research.Projection.model_validate(value)


def test_duplicate_and_oversize_private_reply_is_rejected():
    with pytest.raises(ValueError):
        research.decode_reply(b'{"status":"projection_refused","level":null,"level":null,"projection":null}')
    with pytest.raises(ValueError):
        research.decode_reply(b" " * (research.MAX_BYTES + 1))


@pytest.mark.parametrize(("score", "flagged"), [
    (math.nextafter(-0.2, -math.inf), False), (-0.2, True), (math.nextafter(-0.2, math.inf), True),
])
def test_model_compares_exact_binary64_and_keeps_old_diagnostics(enabled, monkeypatch, score, flagged):
    from shield.apps.permission_model import PermissionModel

    class Recipe:
        MAX_PERMISSIONS = 4096

        @staticmethod
        def extract_v2(_):
            return {"a": 1, "b": 1}

    class Model:
        _recipe = Recipe()
        threshold_raw = -0.2
        calls = 0

        def raw_scores(self, rows):
            assert rows == [[1, 1]]
            self.calls += 1
            return [score]

    model = Model()
    monkeypatch.setattr(permission_classifier, "score", lambda manifest: PermissionModel.score(model, manifest))
    payload = sample("Fixture", "com.fixture.viewer", ("READ_SMS", "CAMERA")).data
    reply = research.analyse_for_research(payload)
    assert reply.status == "projected" and model.calls == 1
    decision = research.decode_reply(reply.model_dump_json().encode()).projection.model
    assert decision.raw_score == score and decision.cutoff_raw == -0.2 and decision.flagged is flagged
    with permission_classifier.capture_diagnostics() as old:
        apk.check_apk(payload)
    assert old == {"reason": "eligible", "raw_score": score, "permission_count": None}


def test_local_path_refusal_happens_before_open(enabled, monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("Protected or invalid path attempted an open")

    with monkeypatch.context() as limited:
        limited.setattr(os, "open", fail)
        for path in ("relative.apk", "/a/../app.apk", "/x/data/real/app.apk",
                     "/x/APK_BENCHMARK/app.apk", "/x/final_holdout.csv", "/x/families.csv"):
            with pytest.raises(ValueError):
                store.read_input(path)


def test_in_memory_intake_rejects_links_and_nonregular_files(enabled):
    file = enabled / "test.apk"
    file.write_bytes(b"synthetic")
    assert store.read_input(str(file)) == b"synthetic"
    alias = enabled / "alias.apk"
    alias.symlink_to(file)
    with pytest.raises(ValueError):
        store.read_input(str(alias))
    link = enabled / "hard.apk"
    os.link(file, link)
    with pytest.raises(ValueError):
        store.read_input(str(file))
    fifo = enabled / "pipe.apk"
    os.mkfifo(fifo)
    with pytest.raises(ValueError):
        store.read_input(str(fifo))
    alias.unlink()
    alias.symlink_to(enabled, target_is_directory=True)
    with pytest.raises(OSError):
        store.read_input(str(alias / "test.apk"))


def test_private_record_uses_exact_schema_and_modes(enabled, projection):
    assert store.save(enabled, projection, 10, new_id=lambda _: IDENTIFIER) == IDENTIFIER
    folder = enabled / ".apk-research"
    export = folder / ("apk-" + IDENTIFIER + ".json")
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert stat.S_IMODE(export.stat().st_mode) == 0o600
    assert export.stat().st_nlink == 1
    payload = export.read_bytes()
    record = research.Record.model_validate(research.strict_json(payload))
    assert record.timings_ms.pool_roundtrip == 10
    assert payload.endswith(b"\n") and len(payload) <= research.MAX_BYTES
    assert set(path.name for path in folder.iterdir()) == {".lock", export.name}


def test_retention_and_quota_remove_only_aged_files(enabled, projection):
    folder = enabled / ".apk-research"
    folder.mkdir(mode=0o700)
    old = folder / ("apk-" + "b" * 32 + ".json")
    stage = folder / (".pending-" + "c" * 32)
    for file in (old, stage):
        file.touch(mode=0o600)
        os.utime(file, (1000, 1000))
    for index in range(store.MAX_RECORDS):
        (folder / f"apk-{index:032x}.json").touch(mode=0o600)
    with pytest.raises(ValueError, match="quota"):
        store.save(enabled, projection, 10, clock=lambda: 1000 + store.RETENTION_SECONDS)
    assert not old.exists() and not stage.exists()
    assert len(list(folder.glob("apk-*.json"))) == store.MAX_RECORDS


@pytest.mark.parametrize("bad", ["unexpected", "export_symlink", "lock_symlink", "hardlink", "permissions"])
def test_hostile_storage_never_follows_links_or_publishes(enabled, projection, bad):
    sentinel = enabled / "sentinel"
    sentinel.write_bytes(b"untouched")
    sentinel.chmod(0o600)
    folder = enabled / ".apk-research"
    if bad == "export_symlink":
        folder.symlink_to(enabled)
    else:
        folder.mkdir(mode=0o700)
        if bad == "lock_symlink":
            (folder / ".lock").symlink_to(sentinel)
        elif bad == "unexpected":
            (folder / "unknown.txt").touch(mode=0o600)
        elif bad == "hardlink":
            os.link(sentinel, folder / ("apk-" + "b" * 32 + ".json"))
        else:
            folder.chmod(0o755)
    with pytest.raises((OSError, ValueError)):
        store.save(enabled, projection, 10)
    assert sentinel.read_bytes() == b"untouched"
    assert not list(folder.glob(".pending-*"))
    assert len(list(folder.glob("apk-*.json"))) == int(bad == "hardlink")


def test_collision_and_contended_lock_preserve_existing_file(enabled, projection):
    store.save(enabled, projection, 10, new_id=lambda _: IDENTIFIER)
    folder = enabled / ".apk-research"
    target = folder / ("apk-" + IDENTIFIER + ".json")
    prior = target.read_bytes()
    with pytest.raises(FileExistsError):
        store.save(enabled, projection, 10, new_id=lambda _: IDENTIFIER)
    with (folder / ".lock").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(BlockingIOError):
            store.save(enabled, projection, 10)
    assert target.read_bytes() == prior and not list(folder.glob(".pending-*"))


@pytest.mark.parametrize(("function", "error"), [("rename", errno.EACCES), ("fsync", errno.ENOSPC)])
def test_write_failure_cleans_stage(enabled, projection, monkeypatch, function, error):
    def fail(*args, **kwargs):
        raise OSError(error, CANARY)

    monkeypatch.setattr(store.os, function, fail)
    with pytest.raises(OSError):
        store.save(enabled, projection, 10)
    assert {path.name for path in (enabled / ".apk-research").iterdir()} == {".lock"}


def test_private_app_admission_and_public_isolation(enabled, monkeypatch):
    from shield.api.main import app as public_app

    def fail(*args, **kwargs):
        pytest.fail("Disallowed upload attempted body intake")

    monkeypatch.setattr(api, "read_part", fail)
    capability = object()
    files = {"apk": ("synthetic.apk", b"sample")}
    with TestClient(api.create_app(enabled, capability)) as untrusted:
        response = untrusted.post(api.ROUTE, files=files, headers={"apk_research_object": "1"})
        assert response.status_code == 404
    assert not any(route.path == api.ROUTE for route in public_app.routes)
    assert TestClient(public_app).post(api.ROUTE, files=files).status_code == 404
    monkeypatch.setattr(api, "allowed", lambda: research.allowed(environ={research.FLAG: "1", PROTECTED: "0"}))
    with TestClient(api.in_process(api.create_app(enabled, capability), capability)) as disabled:
        assert disabled.post(api.ROUTE, files=files).status_code == 404
    assert not (enabled / ".apk-research").exists()


def test_real_spawn_saves_projected_report_once(enabled, capfd):
    capability = object()
    app = api.in_process(api.create_app(enabled, capability), capability)
    payload = sample(CANARY, "com.private.x3z7", ("READ_SMS",)).data
    public = apk.check_apk(payload)
    with network_gate() as attempts, TestClient(app) as client:
        reply = client.post(api.ROUTE, files={"apk": (CANARY, payload, "application/octet-stream")})
        assert reply.status_code == 200
        second = client.post(api.ROUTE, files={"apk": ("test.apk", payload)})
        assert second.status_code == 409
    assert attempts == []
    response = reply.json()
    assert set(response) == {"status", "level", "analysis_id"}
    assert response["status"] == "saved" and response["level"] == public.level.value
    path = enabled / ".apk-research" / ("apk-" + response["analysis_id"] + ".json")
    text = path.read_text()
    export = research.Record.model_validate(research.strict_json(text.encode()))
    assert [item.id for item in export.evidence] == [item.id for item in public.evidence]
    captured = capfd.readouterr()
    assert all("canary.invalid" not in content for content in (text, reply.text, captured.err, captured.out))
    assert len(list(path.parent.glob("apk-*.json"))) == 1


def test_route_preserves_level_on_write_failure(enabled, projection, monkeypatch):
    class FixturePool:
        def __init__(self, *args, **kwargs):
            assert kwargs["reply_max_bytes"] == research.MAX_BYTES

        def submit(self, data, options):
            result = asyncio.get_running_loop().create_future()
            result.set_result(research.WorkerReply(status="projected", level=projection.level, projection=projection))
            return result

        async def close(self):
            pass

    def fail(*args, **kwargs):
        raise OSError(errno.ENOSPC, CANARY)

    monkeypatch.setattr(api, "ApkPool", FixturePool)
    monkeypatch.setattr(api, "save", fail)
    capability = object()
    with TestClient(api.in_process(api.create_app(enabled, capability), capability)) as client:
        response = client.post(api.ROUTE, files={"apk": ("fixture.apk", b"synthetic")})
    assert response.status_code == 200
    assert response.json() == {"status": "write_failed", "level": projection.level, "analysis_id": None}
    assert not (enabled / ".apk-research").exists()


def test_viewer_vocabulary_matches_python():
    viewer = Path(__file__).resolve().parents[1] / "scripts/apk_lv6b_view.html"
    match = re.search(r"^const vocabulary = (.*?);\nconst levels", viewer.read_text(), re.M | re.S)
    values = json.loads(match[1])
    assert values["findings"] == {
        key: {"sources": sorted(sources), "categories": {
            tier: threat_labels.category_of(key, tier)
            for tier in evidence.TIERS if key not in threat_labels.TIER_RULES or tier in threat_labels.TIER_RULES[key]
        }} for key, sources in evidence.ID_SOURCES.items() if key != "apps.hash_malicious"
    }
    assert values["parts"] == list(evidence.PARTS)
    assert values["coverage_status"] == list(evidence.COVERAGE_STATUSES)
    assert values["coverage_reasons"] == list(get_args(research.CoverageReason))
    assert values["scopes"] == list(evidence.SCOPES)
    assert values["model_states"] == list(get_args(research.ModelState))
    assert values["dex_ids"] == sorted(research.DEX_IDS)
    assert values["dex_counts"] == sorted(research.DEX_COUNTS)
    assert values["coverage_counts"] == {key: list(keys) for key, keys in research.COVERAGE_COUNTS.items()}


def test_disconnected_private_upload_cancels_pending_result(enabled, monkeypatch):
    pending = None

    class PendingPool:
        def __init__(self, *args, **kwargs):
            pass

        def submit(self, data, options):
            nonlocal pending
            pending = asyncio.get_running_loop().create_future()
            return pending

        async def close(self):
            pass

    async def fixture_part(*args, **kwargs):
        return b"synthetic", b""

    async def disappear():
        return {"type": "http.disconnect"}

    async def run():
        capability = object()
        app = api.create_app(enabled, capability)
        scope = {
            "type": "http", "http_version": "1.1", "method": "POST", "headers": [],
            "path": api.ROUTE, "query_string": b"", "scheme": "http",
        }
        messages = []

        async def send(message):
            messages.append(message)

        async with app.router.lifespan_context(app):
            await api.in_process(app, capability)(scope, disappear, send)
        assert messages[0]["status"] == 503

    monkeypatch.setattr(api, "ApkPool", PendingPool)
    monkeypatch.setattr(api, "read_part", fixture_part)
    asyncio.run(run())
    assert pending is not None and pending.cancelled()
    assert not (enabled / ".apk-research").exists()


def test_private_pipe_enforces_cap_before_decode(enabled):
    from shield.apps import pool

    class Pipe:
        def send_bytes(self, value):
            pass

        def recv_bytes(self, maximum):
            assert maximum == research.MAX_BYTES
            raise OSError("Oversize fixture frame")

    def decode(_):
        pytest.fail("An oversize reply reached the decoder")

    job = pool._Job(b"synthetic", {}, object(), deadline=1.0,
                    reply_decoder=decode, reply_max_bytes=research.MAX_BYTES)
    with pytest.raises(OSError):
        pool._exchange(Pipe(), job)
    assert job.data == b"" and job.options == {}


@pytest.mark.parametrize("kind", ["timeout", "crash", "memory"])
def test_failed_pool_reply_cannot_write(enabled, monkeypatch, kind):
    from shield.apps import pool

    class FixturePool:
        def __init__(self, *args, **kwargs):
            pass

        def submit(self, data, options):
            result = asyncio.get_running_loop().create_future()
            result.set_result(pool.failure_report({
                "timeout": pool.TIMEOUT, "crash": pool.CRASH, "memory": pool.MEMORY,
            }[kind]))
            return result

        async def close(self):
            pass

    monkeypatch.setattr(api, "ApkPool", FixturePool)
    capability = object()
    with TestClient(api.in_process(api.create_app(enabled, capability), capability)) as client:
        response = client.post(api.ROUTE, files={"apk": ("fixture.apk", b"synthetic")})
    assert response.status_code == 503 and response.json()["status"] == "analysis_unavailable"
    assert not (enabled / ".apk-research").exists()


def test_exam_child_and_public_import_graph_do_not_include_research(enabled):
    import subprocess
    import sys

    program = """
import sys
from pathlib import Path
from types import SimpleNamespace
from scripts import apk_lv7_score_holdout as runner
from shield.api.main import app
from shield.apps.apk import check_apk

assert "SHIELD_APK_RESEARCH_EXPORT" not in runner.child_environment(SimpleNamespace(root=Path.cwd()))
assert all(route.path != "/api/dev/apk-research" for route in app.routes)
assert check_apk(b"unreadable").schema_version == "6"
assert not any(name.startswith(("shield.apps.apk_research","shield.api.apk_research"))
               for name in sys.modules)
"""
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run([sys.executable, "-B", "-c", program], cwd=root, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stderr.decode()
    assert not (enabled / ".apk-research").exists()


def test_public_report_bytes_are_equal_with_private_flag_enabled(enabled, monkeypatch):
    from shield.api.main import app as public_app

    payload = sample("Local fixture", "com.fixture.viewer", ("READ_SMS",)).data
    files = {"apk": ("synthetic.apk", payload, "application/octet-stream")}
    client = TestClient(public_app)
    with network_gate() as attempts:
        first = client.post("/api/check?kind=apk", files=files)
        monkeypatch.setenv(research.FLAG, "0")
        second = client.post("/api/check?kind=apk", files=files)
    assert first.status_code == second.status_code == 200 and first.content == second.content
    assert attempts == [] and not (enabled / ".apk-research").exists()


def test_spawned_worker_exports_the_installed_synthetic_model_comparison(enabled, monkeypatch):
    from shield import config
    from test_apk_lv5a import FULL_NAMES, synthetic_fit, write_bundle

    monkeypatch.setenv("SHIELD_APK_MODEL", "1")
    monkeypatch.setenv("SHIELD_APK_CLASSIFIER", "1")
    monkeypatch.setattr(config, "APK_MODEL", True)
    base = enabled / "permission_model_v2"
    monkeypatch.setattr(config, "APK_MODEL_BASE", base)
    _, metadata, _ = write_bundle(base, "lightgbm", synthetic_fit("lightgbm"))
    cutoff = json.loads(metadata.read_text())["decision"]["threshold_raw"]
    permissions = tuple(name.removeprefix("android.permission.") for name in FULL_NAMES[:5])
    payload = sample("Model fixture", "com.fixture.viewer", permissions).data
    expected = research.analyse_for_research(payload).projection.model
    assert expected.state == "eligible" and expected.cutoff_raw == cutoff
    capability = object()
    with TestClient(api.in_process(api.create_app(enabled, capability), capability)) as client:
        response = client.post(api.ROUTE, files={"apk": ("synthetic.apk", payload, "application/octet-stream")})
    assert response.status_code == 200
    assert response.json()["status"] == "saved"
    path, = (enabled / ".apk-research").glob("apk-*.json")
    saved = research.Record.model_validate(research.strict_json(path.read_bytes()))
    assert saved.model == expected


def test_record_size_checked_before_opening_storage(enabled, projection, monkeypatch):
    monkeypatch.setattr(store, "MAX_BYTES", 10)
    with pytest.raises(ValueError, match="exceeds"):
        store.save(enabled, projection, 10)
    assert not (enabled / ".apk-research").exists()


def test_interlock_closing_before_rename_discards_stage(enabled, projection, monkeypatch):
    answers = iter([True, True, True, False])
    monkeypatch.setattr(store, "allowed", lambda: next(answers))
    with pytest.raises(PermissionError, match="disabled"):
        store.save(enabled, projection, 10)
    assert {path.name for path in (enabled / ".apk-research").iterdir()} == {".lock"}
