"""App file process isolation using synthetic, static inputs only."""

import asyncio
import multiprocessing
import os
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from threading import Event

import pytest
from fastapi.testclient import TestClient

from shield.api import main as api
from shield.apps import apk
from shield.apps.context import Answers
from shield.apps.pool import ApkPool, PoolConfig
from shield.contracts import Report
from test_apk import archive, manifest
from test_apk_lv3e1 import bundle, multipart

FAULT_JOB = "worker_faults.check"
CONFIG = PoolConfig(workers=1, queue=2, timeout=5, memory_mb=128)
TIMEOUT_REASON = "The file could not be analysed in time."
MEMORY_REASON = "The file needed more memory than the check allows."
CRASH_REASON = "The file could not be analysed."
BUSY_REASON = "The App file check is busy. Please try again in a moment."


@pytest.fixture(autouse=True)
def offline_hash_checks(monkeypatch):
    monkeypatch.setenv("SHIELD_HASH_LOOKUP_ENABLED", "0")


@asynccontextmanager
async def pool_context(config=CONFIG, job_path=FAULT_JOB):
    pool = ApkPool(config, job_path)
    try:
        yield pool
    finally:
        await pool.close()


def assert_failure(report, reason):
    assert report.schema_version == "6"
    assert report.level.value == "cant_judge"
    assert report.model_dump_json() == apk.unreadable(reason).model_dump_json()


def test_pool_report_bytes_match_in_process():
    plain = archive()
    fixtures = [
        (plain, {}),
        (archive(manifest(label="Quick Loan", permissions=("READ_SMS", "READ_CONTACTS"))),
         dict(loan_access="yes", deposit_to_play="no", advance_fee="yes", hash_lookup=True)),
        (bundle(("base.apk", plain), ("config.en.apk", b"synthetic split")), dict(declared_type="apks")),
        (plain, dict(declared_type="pdf", double_extension=True, answers=Answers(
            delivery_source="message", context="parcel", file_name="parcel.pdf.apk", hash_lookup=True))),
    ]

    async def scenario():
        async with pool_context(PoolConfig(), "shield.apps.apk.check_apk") as pool:
            assert pool.snapshot()["pool_size"] == 0
            for data, options in fixtures:
                expected = apk.check_apk(data, **options).model_dump_json().encode()
                wire_options = dict(options)
                if "answers" in wire_options:
                    wire_options["answers"] = options["answers"].model_dump(mode="json")
                report = await asyncio.wait_for(pool.submit(data, wire_options), timeout=10)
                assert report.model_dump_json().encode() == expected
            assert pool.snapshot()["finished"] == len(fixtures)
            assert pool.snapshot()["pool_size"] == 2

    asyncio.run(scenario())


@pytest.mark.parametrize(("data", "counter", "reason"), [
    (b"ignore terminate", "timed_out", TIMEOUT_REASON),
    (b"memory", "memory_killed", MEMORY_REASON),
    (b"exit", "crashed", CRASH_REASON),
    (b"raise synthetic private payload", "crashed", CRASH_REASON),
], ids=["timeout", "memory", "exit", "exception"])
def test_worker_failure_is_replaced(data, counter, reason, capfd):
    async def scenario():
        timeout = 1 if counter == "timed_out" else CONFIG.timeout
        good = archive()
        async with pool_context(replace(CONFIG, timeout=timeout)) as pool:
            assert await pool.submit(good, {}) == apk.check_apk(good)
            original_pid, = [child.pid for child in multiprocessing.active_children()]
            before = time.monotonic()
            assert_failure(await pool.submit(data, {}), reason)
            if counter == "timed_out":
                assert timeout + 1.9 <= time.monotonic() - before < timeout + 5
                with pytest.raises(ProcessLookupError):
                    os.kill(original_pid, 0)
            assert pool.snapshot()["workers_restarted"] == 1
            replacement, = multiprocessing.active_children()
            assert replacement.pid != original_pid
            assert await pool.submit(good, {}) == apk.check_apk(good)
            stats = pool.snapshot()
            assert stats["started"] == 3
            assert stats["finished"] == 2
            assert stats[counter] == 1

    asyncio.run(scenario())
    captured = capfd.readouterr()
    assert "synthetic private payload" not in captured.out + captured.err


def test_full_queue_rejects_immediately_and_recovers():
    async def scenario():
        async with pool_context(replace(CONFIG, queue=1, timeout=1)) as pool:
            first = pool.submit(b"timeout", {})
            good = archive()
            second = pool.submit(good, {})
            third = pool.submit(good, {})
            assert third.done()
            assert not first.done() and not second.done()
            assert_failure(await third, BUSY_REASON)
            assert_failure(await first, TIMEOUT_REASON)
            assert await second == apk.check_apk(good)
            assert pool.snapshot()["rejected_as_busy"] == 1
            assert pool.snapshot()["started"] == 2

    asyncio.run(scenario())


def test_waiting_jobs_dispatch_in_fifo_order():
    async def scenario():
        async with pool_context() as pool:
            first = pool.submit(archive(), {})
            second = pool.submit(archive(), {})
            third = pool.submit(archive(), {})
            order = []
            for number, result in enumerate((first, second, third)):
                result.add_done_callback(lambda _result, number=number: order.append(number))
            await asyncio.gather(first, second, third)
            assert order == [0, 1, 2]

    asyncio.run(scenario())


def test_invalid_config_uses_defaults_and_logs_each_setting_once(monkeypatch, caplog):
    settings = {
        "SHIELD_APK_WORKERS": "1.5",
        "SHIELD_APK_QUEUE": "0",
        "SHIELD_APK_WORKER_TIMEOUT": "nan",
        "SHIELD_APK_WORKER_MEMORY_MB": "inf",
    }
    for key, value in settings.items():
        monkeypatch.setenv(key, value)
    assert PoolConfig.from_env() == PoolConfig()
    assert PoolConfig.from_env() == PoolConfig()
    assert caplog.messages == [f"Invalid {key}. Using the default." for key in settings]
    monkeypatch.setenv("SHIELD_APK_WORKERS", "0")
    monkeypatch.setenv("SHIELD_APK_QUEUE", "1")
    monkeypatch.setenv("SHIELD_APK_WORKER_TIMEOUT", "0.5")
    monkeypatch.setenv("SHIELD_APK_WORKER_MEMORY_MB", "256.5")
    assert PoolConfig.from_env() == PoolConfig(workers=0, queue=1, timeout=0.5, memory_mb=256.5)


def test_worker_does_not_import_text_stack():
    async def scenario():
        async with pool_context() as pool:
            report = await pool.submit(b"imports", {})
            assert report.reasons == ["Worker imports checked."]

    asyncio.run(scenario())


def listing(root):
    paths = set()
    for directory, subdirs, files in os.walk(root):
        relative = Path(directory).relative_to(root)
        if relative == Path("data") and "real" in subdirs:
            subdirs.remove("real")
        paths.update(relative / name for name in subdirs + files)
    return paths


def test_work_creates_no_files(monkeypatch, tmp_path):
    project = Path(__file__).resolve().parents[1]
    for name in ("TMPDIR", "TMP", "TEMP"):
        monkeypatch.setenv(name, str(tmp_path))

    async def scenario():
        data = archive(extras=[("res/raw/sample.json", b"{}")])
        expected = apk.check_apk(data)
        before_project = listing(project)
        before_tmp = listing(tmp_path)
        async with pool_context(PoolConfig(), "shield.apps.apk.check_apk") as pool:
            assert await pool.submit(data, {}) == expected
            assert listing(tmp_path) == before_tmp
            assert listing(project) == before_project

    asyncio.run(scenario())


def test_api_pool_default_and_dev_endpoint(monkeypatch):
    for key in ("SHIELD_APK_WORKERS", "SHIELD_APK_QUEUE", "SHIELD_APK_WORKER_TIMEOUT",
                "SHIELD_APK_WORKER_MEMORY_MB", "SHIELD_DEV_ENDPOINTS"):
        monkeypatch.delenv(key, raising=False)
    data = archive()
    expected = apk.check_apk(data, declared_type="pdf").model_dump_json().encode()

    def refuse_parent_parse(*_args, **_options):
        pytest.fail("The API process called check_apk with the pool enabled")

    monkeypatch.setattr(api.apk_analysis, "check_apk", refuse_parent_parse)
    children_before = {child.pid for child in multiprocessing.active_children()}
    with TestClient(api.app) as client:
        assert client.get("/api/dev/apk-pool").status_code == 404
        monkeypatch.setenv("SHIELD_DEV_ENDPOINTS", "1")
        idle = client.get("/api/dev/apk-pool")
        assert idle.status_code == 200
        assert idle.json() == dict(started=0, finished=0, timed_out=0, memory_killed=0, crashed=0,
                                   cancelled_running=0, cancelled_waiting=0,
                                   rejected_as_busy=0, workers_restarted=0, pool_size=0)
        assert {child.pid for child in multiprocessing.active_children()} == children_before
        response = multipart(client, data, {"declared_type": "pdf"})
        assert response.status_code == 200
        assert Report.model_validate(response.json()).model_dump_json().encode() == expected
        stats = client.get("/api/dev/apk-pool").json()
        assert stats == {**idle.json(), "started": 1, "finished": 1, "pool_size": 2}
        assert all(type(value) is int for value in stats.values())
        assert client.get("/api/health").json() == {"status": "ok", "schema_version": "6"}
    assert {child.pid for child in multiprocessing.active_children()} == children_before


def test_api_pool_timeout_busy_recovery_and_shutdown(monkeypatch):
    monkeypatch.setenv("SHIELD_APK_WORKERS", "1")
    monkeypatch.setenv("SHIELD_APK_QUEUE", "1")
    monkeypatch.setenv("SHIELD_APK_WORKER_TIMEOUT", "2")
    monkeypatch.setenv("SHIELD_APK_WORKER_MEMORY_MB", "128")
    monkeypatch.setenv("SHIELD_DEV_ENDPOINTS", "1")
    monkeypatch.setattr(api, "ApkPool", lambda config: ApkPool(config, FAULT_JOB))
    queued = Event()
    normal = archive()
    waiting = archive(manifest(label="Second fixture"))
    submit = ApkPool.submit

    def observe_admission(self, data, options):
        result = submit(self, data, options)
        if data == waiting:
            queued.set()
        return result

    monkeypatch.setattr(ApkPool, "submit", observe_admission)
    children_before = {child.pid for child in multiprocessing.active_children()}
    with TestClient(api.app) as client, ThreadPoolExecutor(max_workers=2) as requests:
        response = multipart(client, normal, {})
        assert response.status_code == 200
        assert Report.model_validate(response.json()) == apk.check_apk(normal)
        timeout = requests.submit(multipart, client, b"timeout", {})
        deadline = time.monotonic() + 2
        while client.get("/api/dev/apk-pool").json()["started"] < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        assert client.get("/api/dev/apk-pool").json()["started"] == 2
        next_job = requests.submit(multipart, client, waiting, {})
        assert queued.wait(1)
        busy = multipart(client, normal, {})
        assert busy.status_code == 200 and not timeout.done()
        assert_failure(Report.model_validate(busy.json()), BUSY_REASON)
        timed_out = timeout.result(8)
        assert timed_out.status_code == 200
        assert_failure(Report.model_validate(timed_out.json()), TIMEOUT_REASON)
        recovered = next_job.result(8)
        assert recovered.status_code == 200
        assert Report.model_validate(recovered.json()) == apk.check_apk(waiting)
        for payload, reason in [(b"memory", MEMORY_REASON), (b"exit", CRASH_REASON)]:
            failure = multipart(client, payload, {})
            assert failure.status_code == 200
            assert_failure(Report.model_validate(failure.json()), reason)
            recovered = multipart(client, normal, {})
            assert recovered.status_code == 200
            assert Report.model_validate(recovered.json()) == apk.check_apk(normal)
        assert client.get("/api/dev/apk-pool").json() == dict(
            started=7, finished=4, timed_out=1, memory_killed=1, crashed=1,
            cancelled_running=0, cancelled_waiting=0, rejected_as_busy=1,
            workers_restarted=3, pool_size=1)
        assert len({child.pid for child in multiprocessing.active_children()} - children_before) == 1
    assert {child.pid for child in multiprocessing.active_children()} == children_before
