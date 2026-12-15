"""Supervise disposable App file workers without blocking the API event loop."""

import asyncio
import json
import logging
import math
import multiprocessing
import os
import sys
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import cache
from multiprocessing.connection import Connection
from multiprocessing.process import BaseProcess
from typing import Callable

from shield import config
from shield.apps import apk, brand_identity, catalog
from shield.apps.apk import unreadable
from shield.contracts import Report

TIMEOUT = "timed_out"
MEMORY = "memory_killed"
CRASH = "crashed"
BUSY = "rejected_as_busy"
# Lv4b: the client of a job disconnected. Waiting: no worker time was spent. Running: its worker was retired and replaced.
CANCELLED_WAITING = "cancelled_waiting"
CANCELLED_RUNNING = "cancelled_running"
FAILURE_REASONS = {
    TIMEOUT: "The file could not be analysed in time.",
    MEMORY: "The file needed more memory than the check allows.",
    CRASH: "The file could not be analysed.",
    BUSY: "The App file check is busy. Please try again in a moment.",
}
MAX_REPLY_BYTES = 16 * 1024 * 1024
TERMINATE_GRACE = 2.0
EMPTY_STATUS = dict.fromkeys(("started", "finished", TIMEOUT, MEMORY, CRASH, CANCELLED_RUNNING, CANCELLED_WAITING, BUSY,
                              "workers_restarted", "pool_size"), 0)


@cache
def _warn_invalid(name):
    logging.getLogger(__name__).warning("Invalid %s. Using the default.", name)


def _setting(name, default, *, allow_zero=False):
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        value = type(default)(raw)
        if (isinstance(value, float) and not math.isfinite(value)) or value < 0 or (value == 0 and not allow_zero):
            raise ValueError
    except ValueError:
        _warn_invalid(name)
        return default
    return value


@dataclass(frozen=True)
class PoolConfig:
    workers: int = 2
    queue: int = 4
    timeout: float = 60.0
    memory_mb: float = 1536.0

    @classmethod
    def from_env(cls):
        return cls(
            workers=_setting("SHIELD_APK_WORKERS", cls.workers, allow_zero=True),
            queue=_setting("SHIELD_APK_QUEUE", cls.queue),
            timeout=_setting("SHIELD_APK_WORKER_TIMEOUT", cls.timeout),
            memory_mb=_setting("SHIELD_APK_WORKER_MEMORY_MB", cls.memory_mb),
        )


def failure_report(outcome):
    return unreadable(FAILURE_REASONS[outcome])


@dataclass(eq=False)   # queue membership and removal compare identity, never upload bytes
class _Job:
    data: bytes
    options: dict
    result: asyncio.Future
    deadline: float = math.inf
    reply_decoder: Callable = Report.model_validate_json
    reply_max_bytes: int = MAX_REPLY_BYTES

    def release_upload(self):
        self.data = b""
        self.options.clear()


@dataclass
class _Slot:
    process: BaseProcess | None = None
    pipe: Connection | None = None
    task: asyncio.Task | None = None
    started: bool = False


def _exchange(pipe, job):
    # Both directions use framed bytes. The API never unpickles worker output.
    try:
        pipe.send_bytes(json.dumps([job.deadline, job.options]).encode())
        pipe.send_bytes(job.data)
    finally:
        job.release_upload()
    report = job.reply_decoder(pipe.recv_bytes(job.reply_max_bytes))
    return time.monotonic(), report


class ApkPool:
    """One event loop owns admissions, FIFO dispatch and worker lifecycle.

    Dedicated threads only shuttle pipe messages. A stalled send or receive
    cannot keep the event loop from enforcing the parent-side deadline.

    Cancellation (Lv4b): the caller cancels the result future when nobody
    wants the Report any more; the pool never cancels one itself. A waiting
    job then leaves the queue and a running job's worker is replaced.
    """

    def __init__(self, config: PoolConfig, job_path="shield.apps.apk.check_apk", *,
                 reply_decoder=Report.model_validate_json, reply_max_bytes=MAX_REPLY_BYTES):
        self.config = config
        self._job_path = job_path
        self._reply_decoder = reply_decoder
        self._reply_max_bytes = reply_max_bytes
        self._context = multiprocessing.get_context("spawn")
        self._transfers = ThreadPoolExecutor(max_workers=config.workers, thread_name_prefix="apk-pipe")
        self._slots: list[_Slot] = []
        self._waiting: deque[_Job] = deque()
        self._shutdown: asyncio.Future | None = None
        self._closed = False
        self._counts = EMPTY_STATUS.copy()

    def snapshot(self):
        return {**self._counts, "pool_size": sum(slot.process is not None and slot.process.is_alive()
                                                for slot in self._slots)}

    def submit(self, data: bytes, options: dict):
        loop = asyncio.get_running_loop()
        result = loop.create_future()
        if self._closed:
            result.set_result(failure_report(CRASH))
            return result
        if self._shutdown is None:
            self._shutdown = loop.create_future()
            self._slots = [_Slot() for _ in range(self.config.workers)]
            for slot in self._slots:
                self._start(slot)
        for slot in self._slots:
            if slot.task is None:
                slot.task = loop.create_task(self._serve(slot, self._job(data, options, result)))
                break
        else:
            if len(self._waiting) < self.config.queue:
                job = self._job(data, options, result)
                self._waiting.append(job)
                result.add_done_callback(lambda _result, job=job: self._drop_waiting(job))
            else:
                self._counts[BUSY] += 1
                result.set_result(failure_report(BUSY))
        return result

    def _job(self, data, options, result):
        return _Job(data, dict(options), result, reply_decoder=self._reply_decoder,
                    reply_max_bytes=self._reply_max_bytes)

    def _drop_waiting(self, job):
        # P2: a cancelled job still in the queue leaves it at once and frees its place.
        # A job a slot has already taken is counted by _serve (P3) or _run_job instead.
        if job.result.cancelled() and job in self._waiting:
            self._waiting.remove(job)
            job.release_upload()
            self._counts[CANCELLED_WAITING] += 1

    def _start(self, slot):
        parent = child = process = None
        old_bytecode_flag = sys.dont_write_bytecode
        old_bytecode_env = os.environ.get("PYTHONDONTWRITEBYTECODE")
        try:
            # Keep the worker out of API startup and avoid cache files during
            # both this lazy import and the child's spawn bootstrap.
            sys.dont_write_bytecode = True
            os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
            from shield.apps.worker import run_worker

            parent, child = self._context.Pipe()
            # Spawn imports fresh modules. Carry the parent's configured file paths into each worker.
            process = self._context.Process(
                target=run_worker, args=(child, self._job_path, self.config.memory_mb),
                kwargs=dict(model_base=config.APK_MODEL_BASE, rbi_path=apk.RBI_PATH, catalog_path=catalog.CATALOG_PATH,
                            owner_path=brand_identity.OWNER_PATH, aliases_path=brand_identity.ALIASES_PATH),
                name="shield-apk-worker", daemon=True,
            )
            process.start()
        except (AssertionError, ImportError, OSError, RuntimeError, ValueError):
            if parent is not None:
                parent.close()
            if process is not None:
                process.close()
            return False
        finally:
            sys.dont_write_bytecode = old_bytecode_flag
            if old_bytecode_env is None:
                os.environ.pop("PYTHONDONTWRITEBYTECODE", None)
            else:
                os.environ["PYTHONDONTWRITEBYTECODE"] = old_bytecode_env
            if child is not None:
                child.close()
        slot.process, slot.pipe = process, parent
        if slot.started:
            self._counts["workers_restarted"] += 1
        slot.started = True
        return True

    async def _serve(self, slot, job):
        try:
            while True:
                if self._closed:
                    self._finish(job, failure_report(CRASH))
                    return
                if job.result.cancelled():
                    # P3: cancelled before this slot took it; never dispatched.
                    job.release_upload()
                    self._counts[CANCELLED_WAITING] += 1
                else:
                    self._counts["started"] += 1
                    outcome, report = await self._run_job(slot, job)
                    self._counts[outcome] += 1
                    self._finish(job, report)
                if not self._waiting:
                    return
                job = self._waiting.popleft()
        finally:
            slot.task = None

    @staticmethod
    def _finish(job, report):
        job.release_upload()
        if report is not None and not job.result.done():
            job.result.set_result(report)

    async def _run_job(self, slot, job):
        deadline = time.monotonic() + self.config.timeout
        job.deadline = deadline
        if slot.process is not None and slot.process.exitcode is not None:
            await self._retire(slot)
        if slot.process is None and not self._start(slot):
            return CRASH, failure_report(CRASH)

        transfer = None
        outcome = CRASH
        try:
            transfer = asyncio.get_running_loop().run_in_executor(self._transfers, _exchange, slot.pipe, job)
            await asyncio.wait((transfer, self._shutdown, job.result), timeout=max(0, deadline - time.monotonic()),
                               return_when=asyncio.FIRST_COMPLETED)
            # P5: a complete reply wins over a cancellation seen at the same moment (T2).
            if transfer.done():
                completed_at, report = transfer.result()
                if completed_at <= deadline:
                    return "finished", report
                outcome = TIMEOUT
            elif job.result.cancelled():
                outcome = CANCELLED_RUNNING
            elif not self._closed:
                outcome = TIMEOUT
        except Exception:
            from shield.apps.worker import MEMORY_EXIT_CODE

            # The pipe can report EOF just before the OS exposes the exit code.
            if await self._wait_for_exit(slot.process, 0.1) == MEMORY_EXIT_CODE:
                outcome = MEMORY

        # P6: a cancelled job's worker is retired and replaced as after a timeout. Nobody
        # wants its Report, so none is made, and a late reply is discarded by _retire.
        await self._retire(slot, transfer)
        if not self._closed:
            self._start(slot)
        return outcome, None if outcome == CANCELLED_RUNNING else failure_report(outcome)

    @staticmethod
    async def _wait_for_exit(process, grace):
        deadline = time.monotonic() + grace
        while process.exitcode is None and time.monotonic() < deadline:
            await asyncio.sleep(0.01)
        return process.exitcode

    async def _retire(self, slot, transfer=None):
        process = slot.process
        if process is None:
            return
        if process.exitcode is None:
            process.terminate()
            if await self._wait_for_exit(process, TERMINATE_GRACE) is None:
                process.kill()
        while process.exitcode is None:
            await asyncio.sleep(0.01)
        process.join()
        if transfer is not None:
            await asyncio.gather(transfer, return_exceptions=True)
        slot.pipe.close()
        process.close()
        slot.process = slot.pipe = None

    async def close(self):
        if self._closed:
            return
        self._closed = True
        if self._shutdown is not None:
            self._shutdown.set_result(None)
        while self._waiting:
            self._finish(self._waiting.popleft(), failure_report(CRASH))
        await asyncio.gather(*(slot.task for slot in self._slots if slot.task is not None))
        await asyncio.gather(*(self._retire(slot) for slot in self._slots))
        self._transfers.shutdown()
