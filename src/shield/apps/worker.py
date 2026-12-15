"""Spawn entry point for the static App file check."""

import json
import os
import resource
import sys
import time
from importlib import import_module
from threading import Thread

from shield.apps.context import Answers

MIB = 1024 * 1024
MEMORY_EXIT_CODE = 75


def peak_rss_bytes():
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return rss if sys.platform == "darwin" else rss * 1024


def _check_memory(limit_mb):
    if peak_rss_bytes() / MIB > limit_mb:
        os._exit(MEMORY_EXIT_CODE)


def _watch_memory(limit_mb):
    while True:
        _check_memory(limit_mb)
        time.sleep(0.1)


def _limit_address_space(limit_mb):
    if sys.platform != "linux":
        return
    # Keep any stricter limit inherited from the host. Clamp to the OS integer
    # range before converting very large finite settings to bytes.
    target = int(min((limit_mb + 512) * MIB, sys.maxsize))
    soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    limit = min(value for value in (target, soft, hard) if value != resource.RLIM_INFINITY)
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))


def run_worker(pipe, job_path, limit_mb, *, model_base, rbi_path, catalog_path, owner_path, aliases_path):
    """Read one options message and one upload per job. Send JSON back to the API."""
    try:
        sys.dont_write_bytecode = True
        _limit_address_space(limit_mb)
        _check_memory(limit_mb)
        Thread(target=_watch_memory, args=(limit_mb,), daemon=True).start()
        from shield import config
        config.APK_MODEL_BASE = model_base
        from shield.apps import apk, brand_identity, catalog, gambling_content
        apk.RBI_PATH = rbi_path
        catalog.CATALOG_PATH = catalog_path
        brand_identity.OWNER_PATH = owner_path
        brand_identity.ALIASES_PATH = aliases_path
        module, _, name = job_path.rpartition(".")
        check = getattr(import_module(module), name)
        while True:
            try:
                deadline, options = json.loads(pipe.recv_bytes())
            except EOFError:
                return
            if options.get("answers") is not None:
                options["answers"] = Answers.model_validate(options["answers"])
            data = pipe.recv_bytes()
            token = gambling_content._worker_deadline.set(deadline)
            try:
                report = check(data, **options)
            finally:
                gambling_content._worker_deadline.reset(token)
                del data, options
            payload = json.dumps(report.model_dump(mode="json"), ensure_ascii=False).encode()
            del report
            _check_memory(limit_mb)
            pipe.send_bytes(payload)
            del payload
    except MemoryError:
        os._exit(MEMORY_EXIT_CODE)
    except BaseException:
        # An analysis exception can contain input. Exit without printing it.
        os._exit(1)
    finally:
        pipe.close()
