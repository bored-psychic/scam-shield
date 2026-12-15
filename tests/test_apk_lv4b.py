"""Lv4b: client-disconnect cancellation, the MemoryError rule and the pool counters (docs/plans/apk_lv4b_design.md, K1-K22, plus K21b).

Synthetic, static inputs only. Every fault runs through tests/worker_faults.py. Nothing in app code exists for these tests: the
harness sets api.app.state.apk_pool, patches pool internals from the test process, or calls main._await_report directly. The only
socket is K18's: a real uvicorn server bound to 127.0.0.1 on a free port, and a client that connects only to that port.
"""

import asyncio
import http.client
import json
import multiprocessing
import os
import re
import socket
import threading
import time
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
import uvicorn
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from apk_signing import V2, sign_block
from shield.api import main as api
from shield.apps import apk, apk_format, apk_signature, hash_reputation as hr
from shield.apps import pool as pool_module
from shield.apps.pool import CRASH, EMPTY_STATUS, MEMORY, ApkPool, PoolConfig, failure_report
from shield.contracts import Level, Report
from shield.core import net
from test_apk import archive, manifest
from test_apk_lv3e1 import multipart
from test_apk_lv4a import BUSY_REASON, CONFIG, FAULT_JOB, MEMORY_REASON, TIMEOUT_REASON, assert_failure, pool_context

ROOT = Path(__file__).resolve().parents[1]
COUNTERS = ("pool_size", "started", "finished", "timed_out", "memory_killed", "crashed", "cancelled_running",
            "cancelled_waiting", "rejected_as_busy", "workers_restarted")   # the development page's row order (design section 7)


@pytest.fixture(autouse=True)
def offline_hash_checks(monkeypatch):
    monkeypatch.setenv("SHIELD_HASH_LOOKUP_ENABLED", "0")


# ---- harness (design 13.1) -------------------------------------------------------------------------------------------

@asynccontextmanager
async def serve_pool(config=CONFIG, job=FAULT_JOB):
    pool = ApkPool(config, job)
    api.app.state.apk_pool = pool
    try:
        yield pool
    finally:
        await pool.close()
        del api.app.state.apk_pool


def upload_body(data, fields):
    """The multipart body test_apk_lv3e1.multipart sends, built by httpx."""
    request = httpx.Request("POST", "http://testserver/api/check?kind=apk", files={
        "apk": ("upload.apk", data, "application/octet-stream"),
        "metadata": (None, json.dumps(fields)),
    })
    return request.headers["content-type"], request.read()


class AsgiUpload:
    """One POST /api/check?kind=apk straight into the ASGI app. The body arrives in `chunks` messages; then receive() waits on
    `gone` and reports http.disconnect (or raises with receive_error). `disconnect_after=n` reports the disconnect after n body
    messages, before the rest of the body."""

    def __init__(self, data=b"", fields=None, *, chunks=1, receive_error=False, disconnect_after=None, raw=None):
        content_type, payload = raw if raw is not None else upload_body(data, fields or {})
        self.scope = {
            "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http",
            "path": "/api/check", "raw_path": b"/api/check", "query_string": b"kind=apk", "root_path": "",
            "headers": [(b"host", b"testserver"), (b"content-type", content_type.encode()),
                        (b"content-length", str(len(payload)).encode())],
            "client": ("127.0.0.1", 50000), "server": ("testserver", 80),
        }
        size = -(-len(payload) // chunks)
        self.pieces = [payload[i:i + size] for i in range(0, len(payload), size)]
        self.receive_error = receive_error
        self.disconnect_after = disconnect_after
        self.gone = asyncio.Event()
        self.sent = []
        self.receive_calls = 0
        self.task = None

    async def receive(self):
        self.receive_calls += 1
        given = self.receive_calls - 1
        if self.disconnect_after is not None and given >= self.disconnect_after:
            self.gone.set()
            return {"type": "http.disconnect"}
        if given < len(self.pieces):
            return {"type": "http.request", "body": self.pieces[given], "more_body": given + 1 < len(self.pieces)}
        if self.receive_error:
            raise RuntimeError("synthetic receive failure")
        await self.gone.wait()
        return {"type": "http.disconnect"}

    async def send(self, message):
        self.sent.append(message)

    def start(self):
        self.task = asyncio.ensure_future(api.app(self.scope, self.receive, self.send))
        return self

    def answer(self):
        starts = [m for m in self.sent if m["type"] == "http.response.start"]
        body = b"".join(m.get("body", b"") for m in self.sent if m["type"] == "http.response.body")
        return (starts[0]["status"] if starts else None), body

    def header(self, name):
        start, = [m for m in self.sent if m["type"] == "http.response.start"]
        return [value for key, value in start["headers"] if key.lower() == name]


async def until(pool, key, value, limit=5.0):
    deadline = time.monotonic() + limit
    while pool.snapshot()[key] != value:
        assert time.monotonic() < deadline, (key, value, pool.snapshot())
        await asyncio.sleep(0.01)
    return time.monotonic()


async def until_true(check, limit=5.0):
    deadline = time.monotonic() + limit
    while not check():
        assert time.monotonic() < deadline
        await asyncio.sleep(0.01)


def balanced(stats, submitted, *, restarts=False):
    assert stats["started"] == (stats["finished"] + stats["timed_out"] + stats["memory_killed"] + stats["crashed"]
                                + stats["cancelled_running"])                                                       # I1
    assert submitted == stats["rejected_as_busy"] + stats["started"] + stats["cancelled_waiting"]                    # I2
    if restarts:
        assert stats["workers_restarted"] == (stats["timed_out"] + stats["memory_killed"] + stats["crashed"]
                                              + stats["cancelled_running"])                                       # I3


def worker_pid(pool):
    pid, = [slot.process.pid for slot in pool._slots if slot.process is not None]
    return pid


def gone_pid(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


async def in_process_body(data, fields):
    """The bytes the in-process path (SHIELD_APK_WORKERS=0 behaviour) answers for the same upload."""
    api.app.state.apk_pool = None
    try:
        upload = AsgiUpload(data, fields).start()
        await asyncio.wait_for(upload.task, 30)
        status, body = upload.answer()
        assert status == 200
        return body
    finally:
        del api.app.state.apk_pool


def signed_archive():
    """An APK with a real APK Signing Block (the Lv3b B17 construction)."""
    return sign_block(archive(), [V2])


# ---- pool: waiting jobs (P1-P3) ----------------------------------------------------------------------------------------

def test_cancel_waiting_job_is_never_dispatched():                                                       # K1
    async def scenario():
        good = archive()
        async with pool_context() as pool:
            running = pool.submit(b"timeout", {})
            await until(pool, "started", 1)
            pid = worker_pid(pool)
            waiting = pool.submit(good, {})
            assert waiting.cancel()
            await asyncio.sleep(0)   # one loop turn: the done callback has removed it
            assert pool.snapshot()["cancelled_waiting"] == 1
            third, fourth = pool.submit(good, {}), pool.submit(good, {})
            assert not third.done() and not fourth.done()   # both admitted: the cancelled job freed its place
            assert worker_pid(pool) == pid and not running.done()
            running.cancel()
            expected = apk.check_apk(good)
            assert await asyncio.wait_for(third, 15) == expected
            assert await asyncio.wait_for(fourth, 15) == expected
            stats = pool.snapshot()
            assert stats["started"] == 3   # the cancelled waiting job never reached a worker
            assert (stats["cancelled_waiting"], stats["cancelled_running"], stats["finished"]) == (1, 1, 2)
            balanced(stats, 4, restarts=True)

    asyncio.run(scenario())


def test_cancel_before_first_step_counts_once():                                                         # K2
    async def scenario():
        good = archive()
        async with pool_context() as pool:
            first = pool.submit(good, {})
            first.cancel()
            await until(pool, "cancelled_waiting", 1)
            await until_true(lambda: pool._slots[0].task is None)
            stats = pool.snapshot()
            assert stats["started"] == 0
            assert stats["pool_size"] == 1   # the first submit still started the workers (lazy start, P7)
            assert await asyncio.wait_for(pool.submit(good, {}), 15) == apk.check_apk(good)
            stats = pool.snapshot()
            assert (stats["cancelled_waiting"], stats["started"], stats["finished"]) == (1, 1, 1)
            balanced(stats, 2, restarts=True)

    asyncio.run(scenario())


# ---- pool: running jobs (P4-P7) ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("when", ["early", "running", "ignore_terminate"])
def test_cancel_running_job_replaces_worker(when):                                                       # K3
    async def scenario():
        good = archive()
        async with pool_context() as pool:   # 1 worker, 5 s timeout, no warm-up job
            job = pool.submit(b"ignore terminate" if when == "ignore_terminate" else b"timeout", {})
            await until(pool, "started", 1)
            pid = worker_pid(pool)
            if when != "early":
                await asyncio.sleep(1)
            assert not job.done()
            cancelled_at = time.monotonic()
            job.cancel()
            replaced_at = await until(pool, "cancelled_running", 1, limit=4.9)
            elapsed = replaced_at - cancelled_at
            if when == "ignore_terminate":
                assert 2.0 <= elapsed <= 4.5, elapsed
            else:
                assert elapsed <= 1.5, elapsed
            assert pool.snapshot()["workers_restarted"] == 1
            assert gone_pid(pid)
            assert worker_pid(pool) != pid
            assert await asyncio.wait_for(pool.submit(good, {}), 15) == apk.check_apk(good)
            stats = pool.snapshot()
            assert (stats["started"], stats["finished"], stats["cancelled_running"], stats["timed_out"]) == (2, 1, 1, 0)
            balanced(stats, 2, restarts=True)

    asyncio.run(scenario())


def test_reply_and_cancel_together_keep_worker(monkeypatch):                                            # K4
    real = pool_module._exchange

    async def scenario():
        loop = asyncio.get_running_loop()

        def reply_then_cancel(pipe, job):
            reply = real(pipe, job)

            def block_then_cancel():
                time.sleep(0.2)   # the transfer completion is queued behind this callback
                job.result.cancel()

            loop.call_soon_threadsafe(block_then_cancel)
            return reply

        monkeypatch.setattr(pool_module, "_exchange", reply_then_cancel)
        async with pool_context() as pool:
            result = pool.submit(archive(), {})
            await until(pool, "finished", 1, limit=15)
            pid = worker_pid(pool)
            monkeypatch.setattr(pool_module, "_exchange", real)
            await asyncio.sleep(0.1)
            assert result.cancelled()
            stats = pool.snapshot()
            assert (stats["finished"], stats["cancelled_running"], stats["workers_restarted"]) == (1, 0, 0)
            good = archive(manifest(label="Second fixture"))
            assert await asyncio.wait_for(pool.submit(good, {}), 15) == apk.check_apk(good)
            assert worker_pid(pool) == pid   # the worker was kept

    asyncio.run(scenario())


def test_cancel_before_reply_replaces_worker(monkeypatch):                                              # K5
    real = pool_module._exchange

    async def scenario():
        loop = asyncio.get_running_loop()

        def late_reply(pipe, job):
            reply = real(pipe, job)
            loop.call_soon_threadsafe(job.result.cancel)   # seen before the transfer completes
            time.sleep(0.3)
            return reply

        monkeypatch.setattr(pool_module, "_exchange", late_reply)
        async with pool_context() as pool:
            result = pool.submit(archive(), {})
            await until(pool, "started", 1)
            pid = worker_pid(pool)
            await until(pool, "cancelled_running", 1, limit=15)
            monkeypatch.setattr(pool_module, "_exchange", real)
            assert result.cancelled()
            stats = pool.snapshot()
            assert (stats["cancelled_running"], stats["workers_restarted"], stats["finished"]) == (1, 1, 0)
            assert gone_pid(pid)
            good = archive()
            assert await asyncio.wait_for(pool.submit(good, {}), 15) == apk.check_apk(good)
            balanced(pool.snapshot(), 2, restarts=True)

    asyncio.run(scenario())


def test_late_and_repeated_cancel_change_nothing():                                                     # K6
    async def scenario():
        good = archive()
        async with pool_context() as pool:
            done = pool.submit(good, {})
            report = await asyncio.wait_for(done, 15)
            before = pool.snapshot()
            assert done.cancel() is False   # T4: the pool resolved it first
            await asyncio.sleep(0.05)
            assert pool.snapshot() == before and done.result() == report
            running = pool.submit(b"timeout", {})
            await until(pool, "started", 2)
            waiting = pool.submit(good, {})
            assert waiting.cancel() is True and waiting.cancel() is False
            await until(pool, "cancelled_waiting", 1)
            await asyncio.sleep(0.3)
            assert running.cancel() is True and running.cancel() is False
            await until(pool, "cancelled_running", 1)
            await asyncio.sleep(0.3)
            assert pool.snapshot() == {**EMPTY_STATUS, "started": 2, "finished": 1, "cancelled_running": 1,
                                       "cancelled_waiting": 1, "workers_restarted": 1, "pool_size": 1}

    asyncio.run(scenario())


def test_timeout_and_cancel_follow_the_order():                                                         # K7
    async def scenario():
        async with pool_context(replace(CONFIG, timeout=1)) as pool:
            early = pool.submit(b"timeout", {})
            dispatched = await until(pool, "started", 1)
            await asyncio.sleep(max(0, dispatched + 0.7 - time.monotonic()))   # 0.3 s before the deadline
            early.cancel()
            await until(pool, "cancelled_running", 1)
            assert pool.snapshot()["timed_out"] == 0
            late = pool.submit(b"timeout", {})
            assert_failure(await asyncio.wait_for(late, 10), TIMEOUT_REASON)
            assert late.cancel() is False   # after the timeout Report: a no-op
            await asyncio.sleep(0.1)
            stats = pool.snapshot()
            assert (stats["timed_out"], stats["cancelled_running"], stats["workers_restarted"]) == (1, 1, 2)
            balanced(stats, 2, restarts=True)

    asyncio.run(scenario())


def test_mass_cancel_frees_the_pool():                                                                  # K8
    async def scenario():
        async with pool_context(PoolConfig(workers=2, queue=4, timeout=5, memory_mb=128)) as pool:
            jobs = [pool.submit(b"timeout", {}) for _ in range(7)]
            assert jobs[6].done()
            assert_failure(jobs[6].result(), BUSY_REASON)
            await until(pool, "started", 2)
            for job in jobs[:6]:
                job.cancel()
            await until(pool, "cancelled_running", 2)
            await until(pool, "pool_size", 2)
            assert pool.snapshot() == {**EMPTY_STATUS, "started": 2, "cancelled_running": 2, "cancelled_waiting": 4,
                                       "rejected_as_busy": 1, "workers_restarted": 2, "pool_size": 2}
            first, second = archive(), archive(manifest(label="Second fixture"))
            assert await asyncio.wait_for(pool.submit(first, {}), 15) == apk.check_apk(first)
            assert await asyncio.wait_for(pool.submit(second, {}), 15) == apk.check_apk(second)
            stats = pool.snapshot()
            assert stats["pool_size"] == 2 and stats["finished"] == 2
            balanced(stats, 9, restarts=True)

    asyncio.run(scenario())


def test_fifo_after_middle_cancel():                                                                    # K9
    async def scenario():
        fixtures = {name: archive(manifest(label=f"Fixture {name}")) for name in "bcd"}
        async with pool_context(replace(CONFIG, queue=3, timeout=1)) as pool:
            first = pool.submit(b"timeout", {})
            await until(pool, "started", 1)
            waiting = {name: pool.submit(data, {}) for name, data in fixtures.items()}
            order = []
            for name, result in waiting.items():
                result.add_done_callback(lambda _result, name=name: order.append(name))
            waiting["c"].cancel()
            assert_failure(await asyncio.wait_for(first, 10), TIMEOUT_REASON)
            assert await asyncio.wait_for(waiting["b"], 15) == apk.check_apk(fixtures["b"])
            assert await asyncio.wait_for(waiting["d"], 15) == apk.check_apk(fixtures["d"])
            assert order == ["c", "b", "d"]
            stats = pool.snapshot()
            assert (stats["started"], stats["cancelled_waiting"], stats["finished"], stats["timed_out"]) == (3, 1, 2, 1)
            balanced(stats, 4, restarts=True)

    asyncio.run(scenario())


# ---- the API handler (U1-U5) -------------------------------------------------------------------------------------------

def test_disconnect_during_upload_sends_no_report():                                                    # K10
    async def scenario():
        async with serve_pool() as pool:
            upload = AsgiUpload(archive(), {}, chunks=2, disconnect_after=1).start()
            await asyncio.wait_for(upload.task, 5)
            assert [m["type"] for m in upload.sent] == ["http.response.start", "http.response.body"]
            assert upload.answer() == (499, b"")
            assert upload.header(b"content-type") == []
            assert pool.snapshot() == EMPTY_STATUS   # no job, and no lazy worker start
            # Control: a malformed but complete body from a client that is still connected.
            boundary = "synthetic-boundary"
            malformed = AsgiUpload(raw=(f"multipart/form-data; boundary={boundary}",
                                        f"--{boundary}\r\nnot a part header\r\n\r\n--{boundary}--\r\n".encode())).start()
            await asyncio.wait_for(malformed.task, 5)
            status, body = malformed.answer()
            assert status == 200
            assert Report.model_validate_json(body).model_dump_json() == apk.unreadable().model_dump_json()
            assert pool.snapshot() == EMPTY_STATUS

    asyncio.run(scenario())


def test_disconnect_while_waiting_sends_no_report():                                                    # K11
    async def scenario():
        async with serve_pool(replace(CONFIG, queue=1)) as pool:
            running = AsgiUpload(b"timeout", {}).start()
            await until(pool, "started", 1)
            waiting = AsgiUpload(archive(), {}).start()
            await until_true(lambda: len(pool._waiting) == 1)
            waiting.gone.set()
            await asyncio.wait_for(waiting.task, 1)
            assert waiting.answer() == (499, b"")
            await until(pool, "cancelled_waiting", 1)
            assert not pool._waiting and not running.task.done()
            running.gone.set()
            await asyncio.wait_for(running.task, 1)
            assert running.answer() == (499, b"")
            await until(pool, "cancelled_running", 1, limit=2)
            stats = pool.snapshot()
            assert (stats["started"], stats["finished"], stats["workers_restarted"]) == (1, 0, 1)
            balanced(stats, 2, restarts=True)

    asyncio.run(scenario())


def test_disconnect_while_running_sends_no_report():                                                    # K12
    async def scenario():
        async with serve_pool() as pool:
            upload = AsgiUpload(b"timeout", {}).start()
            await until(pool, "started", 1)
            await asyncio.sleep(0.5)
            upload.gone.set()
            await asyncio.wait_for(upload.task, 0.5)
            assert upload.answer() == (499, b"")
            await until(pool, "cancelled_running", 1, limit=2)
            assert pool.snapshot()["workers_restarted"] == 1
            assert not any(b"schema_version" in m.get("body", b"") for m in upload.sent)

    asyncio.run(scenario())


def test_result_wins_tie_and_watch_ends():                                                              # K13
    report = apk.unreadable("Synthetic tie report.")

    async def tie(result_first):
        loop = asyncio.get_running_loop()
        result = loop.create_future()
        event = asyncio.Event()

        async def receive():
            await event.wait()
            return {"type": "http.disconnect"}

        def both():   # the result and the disconnect in the same loop turn
            if result_first:
                result.set_result(report)
                event.set()
            else:
                event.set()
                result.set_result(report)

        loop.call_later(0.05, both)
        assert await asyncio.wait_for(api._await_report(receive, result), 2) is report
        assert not result.cancelled()
        await asyncio.sleep(0)
        assert asyncio.all_tasks() == {asyncio.current_task()}

    async def scenario():
        await tie(True)
        await tie(False)
        data, fields = archive(), {"declared_type": "pdf"}
        expected = await in_process_body(data, fields)
        async with serve_pool():
            upload = AsgiUpload(data, fields).start()
            await asyncio.wait_for(upload.task, 15)
            assert upload.answer() == (200, expected)
            assert asyncio.all_tasks() == {asyncio.current_task()}   # the watcher has ended with the request

    asyncio.run(scenario())


def test_busy_answer_needs_no_watch():                                                                  # K14
    async def scenario():
        async with serve_pool(replace(CONFIG, queue=1)) as pool:
            running = AsgiUpload(b"timeout", {}).start()
            await until(pool, "started", 1)
            waiting = AsgiUpload(archive(), {}).start()
            await until_true(lambda: len(pool._waiting) == 1)
            busy = AsgiUpload(archive(), {}).start()
            await asyncio.wait_for(busy.task, 2)
            status, body = busy.answer()
            assert status == 200
            assert_failure(Report.model_validate_json(body), BUSY_REASON)
            assert busy.receive_calls == len(busy.pieces) == 1   # receive() was called for the body only
            for upload in (waiting, running):
                upload.gone.set()
                await asyncio.wait_for(upload.task, 1)
                assert upload.answer() == (499, b"")
            await until(pool, "cancelled_running", 1, limit=2)
            stats = pool.snapshot()
            assert (stats["rejected_as_busy"], stats["cancelled_waiting"]) == (1, 1)
            balanced(stats, 3, restarts=True)

    asyncio.run(scenario())


def test_handler_cancellation_cancels_job():                                                            # K15
    async def scenario():
        async with serve_pool() as pool:
            running = AsgiUpload(b"timeout", {}).start()
            await until(pool, "started", 1)
            waiting = AsgiUpload(archive(), {}).start()
            await until_true(lambda: len(pool._waiting) == 1)
            waiting.task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await waiting.task
            await until(pool, "cancelled_waiting", 1)
            pid = worker_pid(pool)
            running.task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await running.task
            await until(pool, "cancelled_running", 1, limit=2)
            assert pool.snapshot()["workers_restarted"] == 1 and gone_pid(pid)
            for upload in (running, waiting):
                assert not any(m["type"] == "http.response.start" for m in upload.sent)
            balanced(pool.snapshot(), 2, restarts=True)

    asyncio.run(scenario())


def test_failed_watch_never_cancels():                                                                  # K16
    async def scenario():
        data = archive()
        expected = await in_process_body(data, {})
        async with serve_pool() as pool:
            upload = AsgiUpload(data, {}, receive_error=True).start()
            await asyncio.wait_for(upload.task, 15)
            assert upload.answer() == (200, expected)
            stats = pool.snapshot()
            assert (stats["finished"], stats["cancelled_running"], stats["cancelled_waiting"]) == (1, 0, 0)

    asyncio.run(scenario())


def test_in_process_mode_has_no_cancellation(monkeypatch):                                             # K17
    fixed = apk.unreadable("Synthetic in-process report.")

    def slow(*_args, **_options):
        time.sleep(0.3)
        return fixed

    monkeypatch.setattr(api.apk_analysis, "check_apk", slow)

    async def scenario():
        api.app.state.apk_pool = None
        try:
            started = time.monotonic()
            upload = AsgiUpload(archive(), {}).start()
            await asyncio.sleep(0.1)
            upload.gone.set()   # the client leaves during the analysis
            await asyncio.sleep(0.05)
            assert not upload.task.done()
            await asyncio.wait_for(upload.task, 5)
            assert time.monotonic() - started >= 0.3
            assert upload.answer() == (200, JSONResponse(fixed.model_dump(mode="json")).body)
        finally:
            del api.app.state.apk_pool

    asyncio.run(scenario())


# ---- a real server and a real socket (4.1) -----------------------------------------------------------------------------

def test_uvicorn_socket_close_cancels_running_job(monkeypatch, capsys):                                 # K18
    monkeypatch.setenv("SHIELD_APK_WORKERS", "1")
    monkeypatch.setenv("SHIELD_APK_WORKER_TIMEOUT", "10")
    monkeypatch.setenv("SHIELD_APK_WORKER_MEMORY_MB", "128")
    monkeypatch.setenv("SHIELD_DEV_ENDPOINTS", "1")
    monkeypatch.setattr(api, "ApkPool", lambda config: ApkPool(config, FAULT_JOB))
    children_before = {child.pid for child in multiprocessing.active_children()}
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(api.app, lifespan="on", log_config=None))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()

    def get_stats():
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            connection.request("GET", "/api/dev/apk-pool")
            response = connection.getresponse()
            assert response.status == 200
            return json.loads(response.read())
        finally:
            connection.close()

    def wait_for(key, value, limit):
        deadline = time.monotonic() + limit
        while get_stats()[key] != value:
            assert time.monotonic() < deadline, (key, value, get_stats())
            time.sleep(0.01)
        return time.monotonic()

    try:
        deadline = time.monotonic() + 120
        while not server.started:
            assert thread.is_alive() and time.monotonic() < deadline
            time.sleep(0.05)
        content_type, payload = upload_body(b"timeout", {})
        client = socket.create_connection(("127.0.0.1", port), timeout=5)
        client.sendall(b"POST /api/check?kind=apk HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: "
                       + content_type.encode() + b"\r\nContent-Length: " + str(len(payload)).encode() + b"\r\n\r\n" + payload)
        wait_for("started", 1, 10)
        closed_at = time.monotonic()
        client.close()   # without reading anything
        cancelled_at = wait_for("cancelled_running", 1, 3)
        stats = get_stats()
        assert stats["workers_restarted"] == 1 and stats["finished"] == 0
        data = archive()
        content_type, payload = upload_body(data, {})
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        connection.request("POST", "/api/check?kind=apk", body=payload, headers={"Content-Type": content_type})
        response = connection.getresponse()
        assert response.status == 200
        assert Report.model_validate_json(response.read()) == apk.check_apk(data)
        connection.close()
        next_done_at = time.monotonic()
        stats = get_stats()
        assert (stats["started"], stats["finished"], stats["cancelled_running"]) == (2, 1, 1)
        with capsys.disabled():
            print(f"\nK18 timing: socket close -> cancelled_running {cancelled_at - closed_at:.3f} s; "
                  f"-> next job done {next_done_at - cancelled_at:.3f} s")
    finally:
        server.should_exit = True
        thread.join(30)
        listener.close()
    assert not thread.is_alive()
    assert {child.pid for child in multiprocessing.active_children()} == children_before


# ---- MemoryError (M1-M4) -----------------------------------------------------------------------------------------------

def out_of_memory(*_args, **_kwargs):
    raise MemoryError


def synthetic_value_error(*_args, **_kwargs):
    raise ValueError("synthetic")


@pytest.mark.parametrize("where", ["parse", "signature", "hash"])
def test_memory_error_propagates_from_analysis(where, monkeypatch):                                    # K19
    if where == "parse":
        data = archive()
        monkeypatch.setattr(apk, "read_open_apk", out_of_memory)
        with pytest.raises(MemoryError):
            apk.analyse_apk(data)
        with pytest.raises(MemoryError):
            apk.check_apk(data)
        monkeypatch.setattr(apk, "read_open_apk", synthetic_value_error)
        assert apk.check_apk(data).model_dump_json() == apk.unreadable().model_dump_json()
    elif where == "signature":
        data = signed_archive()
        unsigned_level = apk.analyse_apk(archive()).report.level
        monkeypatch.setattr(apk_signature, "_block", out_of_memory)
        with pytest.raises(MemoryError):
            apk.analyse_apk(data)
        with pytest.raises(MemoryError):
            apk.check_apk(data)
        monkeypatch.setattr(apk_signature, "_block", synthetic_value_error)   # control: B17's malformed outcome
        signature = apk_format.read_apk(data)[0].signature
        assert (signature.outcome, signature.reason, signature.schemes_failed) == ("not_supported", "malformed", 0)
        assert apk.analyse_apk(data).report.level == unsigned_level == Level.NO_WARNING_SIGNS
    else:
        for name, value in (("SHIELD_HASH_LOOKUP_ENABLED", "1"), ("SHIELD_HASH_LIVE_APPROVED", "1"),
                            ("SHIELD_HASH_API_KEY", "synthetic-test-key")):
            monkeypatch.setenv(name, value)
        hr._minute.clear()
        hr._daily.clear()
        requests = []

        def handler(request):
            requests.append(request)
            return httpx.Response(200, json={"data": {}})

        net.set_transport(httpx.MockTransport(handler))
        try:
            monkeypatch.setattr(hr, "json", SimpleNamespace(loads=out_of_memory))
            with pytest.raises(MemoryError):
                hr.lookup(b"synthetic")
            with pytest.raises(MemoryError):
                apk.check_apk(archive(), hash_lookup=True)
            monkeypatch.setattr(hr, "json", SimpleNamespace(loads=synthetic_value_error))
            assert hr.lookup(b"synthetic") == ("unavailable", True)
            assert len(requests) == 3
        finally:
            net.set_transport(None)
            hr._minute.clear()
            hr._daily.clear()


@pytest.mark.parametrize("target", ["parse", "signature"])
def test_memory_error_in_worker_gives_memory_report(target):                                           # K20
    async def scenario():
        data = signed_archive() if target == "signature" else archive()
        async with pool_context() as pool:
            report = await asyncio.wait_for(pool.submit(b"memory-in:" + target.encode() + b"\0" + data, {}), 15)
            assert_failure(report, MEMORY_REASON)
            stats = pool.snapshot()
            assert (stats["memory_killed"], stats["workers_restarted"], stats["finished"]) == (1, 1, 0)
            assert await asyncio.wait_for(pool.submit(data, {}), 15) == apk.check_apk(data)
            balanced(pool.snapshot(), 2, restarts=True)

    asyncio.run(scenario())


def test_in_process_memory_error_gives_memory_report(monkeypatch):                                     # K21
    memory_bytes = JSONResponse(failure_report(MEMORY).model_dump(mode="json")).body
    client = TestClient(api.app)   # no lifespan, SHIELD_APK_WORKERS=0 (tests/conftest.py): in-process
    monkeypatch.setattr(api.apk_analysis, "check_apk", out_of_memory)
    response = multipart(client, archive(), {})
    assert response.status_code == 200 and response.content == memory_bytes

    def runtime_error(*_args, **_kwargs):
        raise RuntimeError("synthetic private payload")

    monkeypatch.setattr(api.apk_analysis, "check_apk", runtime_error)
    response = multipart(client, archive(), {})
    assert response.status_code == 200
    assert response.content == JSONResponse(api.apk_analysis.unreadable().model_dump(mode="json")).body
    monkeypatch.undo()

    async def pooled():   # the same bytes through a worker
        async with serve_pool():
            upload = AsgiUpload(b"memory-in:parse\0" + archive(), {}).start()
            await asyncio.wait_for(upload.task, 15)
            return upload.answer()

    assert asyncio.run(pooled()) == (200, memory_bytes)


class ParentFailurePool:
    """Stands in for ApkPool in the API process: submit() itself fails, or the future it returns carries the error. No worker
    exists, so the error can only be the parent's own."""

    def __init__(self, error, *, in_submit):
        self.error, self.in_submit, self.calls = error, in_submit, 0

    def submit(self, _data, _options):
        self.calls += 1
        if self.in_submit:
            raise self.error
        result = asyncio.get_running_loop().create_future()
        result.set_exception(self.error)
        return result


@pytest.mark.parametrize("error", [MemoryError, RuntimeError])
@pytest.mark.parametrize("where", ["submit", "result"])
def test_parent_failure_gives_crash_report(where, error):                                             # K21b
    """Fix of 2026-11-24: in pool mode a MemoryError is the API process's own failure, not the file's. It gets the crash
    Report, like any other error from pool.submit or the wait; the memory Report is kept for a worker's memory exit (K20,
    K21 pooled) and for the in-process analysis (K21)."""
    crash_bytes = JSONResponse(failure_report(CRASH).model_dump(mode="json")).body
    memory_bytes = JSONResponse(failure_report(MEMORY).model_dump(mode="json")).body
    assert crash_bytes != memory_bytes
    children_before = {child.pid for child in multiprocessing.active_children()}
    pool = ParentFailurePool(error("synthetic private payload"), in_submit=where == "submit")
    api.app.state.apk_pool = pool
    try:
        response = multipart(TestClient(api.app), archive(), {})
    finally:
        del api.app.state.apk_pool
    assert pool.calls == 1
    assert response.status_code == 200 and response.content == crash_bytes
    assert b"synthetic private payload" not in response.content
    assert {child.pid for child in multiprocessing.active_children()} == children_before


# ---- the development endpoint (section 7)------------------------------------------------------------------------------

def test_dev_endpoint_has_cancellation_counters(monkeypatch):                                          # K22
    monkeypatch.delenv("SHIELD_DEV_ENDPOINTS", raising=False)
    client = TestClient(api.app)
    assert client.get("/api/dev/apk-pool").status_code == 404
    monkeypatch.setenv("SHIELD_DEV_ENDPOINTS", "1")
    off = client.get("/api/dev/apk-pool")
    assert off.status_code == 200 and off.json() == EMPTY_STATUS and len(EMPTY_STATUS) == 10
    assert set(EMPTY_STATUS) == set(COUNTERS)
    api.app.state.apk_pool = ApkPool(CONFIG, FAULT_JOB)   # never submitted to: no worker starts
    try:
        stats = client.get("/api/dev/apk-pool").json()
    finally:
        del api.app.state.apk_pool
    assert set(stats) == set(COUNTERS) and all(type(value) is int for value in stats.values())
    assert client.get("/api/health").json() == {"status": "ok", "schema_version": "6"}
    # The development page lists the same ten keys in the design's order.
    page = (ROOT / "frontend/src/dev/poolStatus.ts").read_text()
    rows = page[page.index("export const ROWS"):]
    rows = rows[:rows.index("];")]
    assert tuple(re.findall(r'\["(\w+)",', rows)) == COUNTERS
