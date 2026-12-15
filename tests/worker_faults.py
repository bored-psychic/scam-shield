"""Importable synthetic jobs for a spawned App file worker."""

import os
import signal
import sys
import time
from threading import Event, current_thread

from shield.apps import apk, worker

FORBIDDEN_MODULES = ("torch", "transformers", "shield.core.router", "shield.messages")


def check(data, **options):
    if data == b"timeout":
        time.sleep(30)
    elif data == b"ignore terminate":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        time.sleep(30)
    elif data == b"memory":
        pages = bytearray(192 * worker.MIB)
        # Touch real pages and keep them resident while the watchdog samples.
        for offset in range(0, len(pages), 4096):
            pages[offset] = 1
        time.sleep(30)
    elif data == b"exit":
        os._exit(1)
    elif data == b"raise synthetic private payload":
        raise RuntimeError(data)
    elif data == b"imports":
        loaded = tuple(sys.modules)
        assert not any(name == prefix or name.startswith(prefix + ".")
                       for name in loaded for prefix in FORBIDDEN_MODULES)
        return apk.unreadable("Worker imports checked.")
    elif data.startswith(b"memory-in:"):
        # Lv4b K20: a refused allocation inside the analysis. The worker exits on it,
        # so the replaced function never outlives this job.
        target, _, rest = data.removeprefix(b"memory-in:").partition(b"\0")

        def out_of_memory(*_args, **_kwargs):
            raise MemoryError

        if target == b"parse":
            apk.read_open_apk = out_of_memory
        elif target == b"signature":
            from shield.apps import apk_signature
            apk_signature._block = out_of_memory
        else:
            raise ValueError("unknown memory-in target")
        return apk.check_apk(rest, **options)
    return apk.check_apk(data, **options)


def check_with_permission_flag(data, **options):
    """Apply a synthetic positive permission signal inside the spawned worker."""
    score = apk.permission_classifier.score
    apk.permission_classifier.score = lambda _: True
    try:
        return apk.check_apk(data, **options)
    finally:
        apk.permission_classifier.score = score


def measure_peak_rss(data, **options):
    """Local benchmark job. Print only the watchdog's first sample after analysis."""
    read_rss = worker.peak_rss_bytes
    job_thread = current_thread()
    finished = Event()
    sampled = Event()
    peak = None

    def record_sample():
        nonlocal peak
        take_sample = finished.is_set() and current_thread() is not job_thread
        rss = read_rss()
        if take_sample:
            peak = rss
            sampled.set()
        return rss

    worker.peak_rss_bytes = record_sample
    try:
        report = apk.check_apk(data, **options)
        finished.set()
        if not sampled.wait(2):
            raise RuntimeError("APK benchmark did not receive a watchdog sample")
    finally:
        worker.peak_rss_bytes = read_rss
    print(f"Worker peak RSS: {peak / worker.MIB:.2f} MiB", flush=True)
    return report
