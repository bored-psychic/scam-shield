# Lv4a design: isolated worker processes for the App file check

Written by Claude (design role) on 2026-11-23, on top of Level 3 (`apk-levels` after `5fc0f91`). Codex builds from this file.

## 1. Problem

`POST /api/check?kind=apk` runs `apk_analysis.check_apk` in the API process through `run_in_threadpool` (`src/shield/api/main.py`). Every parser has budgets and the content passes have deadlines (DEX walk 15 s, gambling content 30 s), but nothing outside the analysis can stop it. A hostile or unlucky file that triggers a parser bug, a pathological loop or a large memory spike affects the whole API: the SMS, link and payment checks share the process, the text model (about 1 GB) lives in it, and a crash takes the site down. Level 4 must make one bad upload unable to hang, crash or exhaust the API.

## 2. Decision

A small pool of separate worker processes runs the App file analysis. The API process never parses upload bytes when the pool is on.

- **Start method:** `multiprocessing.get_context("spawn")` on every platform, so a worker never inherits the API's memory (no text model, no open sockets) and behaves the same on macOS and Linux.
- **Worker entry point:** a new light module `src/shield/apps/worker.py` that imports only `shield.apps` code. It must not import `shield.core.router`, `shield.messages`, `torch` or `transformers` (a test asserts this by checking `sys.modules` inside a worker).
- **Pool:** `src/shield/apps/pool.py`, a custom pool (not `ProcessPoolExecutor`, which cannot kill one stuck job without breaking the whole executor). Each worker is a `Process` with its own `Pipe`. The parent keeps the worker list, a FIFO queue of waiting jobs and counters.
- **Transport:** the upload bytes and a plain dict of the request options (answers, loan / deposit / advance-fee answers, hash opt-in, declared type, double extension) are sent through the pipe. The worker returns `report.model_dump(mode="json")`; the parent rebuilds the `Report`. Nothing is written to disk. Bytes are deleted on both sides after use (no claim of secure erasure).
- **Lifecycle:** workers start lazily on the first App file request (not at API start, so the API stays fast to boot), and are terminated in the FastAPI lifespan shutdown. A dead or killed worker is replaced before the next job is given to that slot.
- **Fallback:** `SHIELD_APK_WORKERS=0` runs the analysis in-process exactly as today. This is the default only for the existing test modules (see section 6); the app (`./run.sh`, uvicorn) uses the pool.

## 3. Limits and configuration

| Setting | Default | Meaning |
|---|---:|---|
| `SHIELD_APK_WORKERS` | 2 | worker processes; 0 = in-process (tests and debugging only) |
| `SHIELD_APK_QUEUE` | 4 | jobs allowed to wait when every worker is busy |
| `SHIELD_APK_WORKER_TIMEOUT` | 60 s | hard wall-clock limit per job, measured in the parent from dispatch |
| `SHIELD_APK_WORKER_MEMORY_MB` | 1536 | peak resident memory allowed per worker |

Rules: every value is a finite positive number (workers and queue are integers, workers may be 0); an invalid value falls back to the default and is noted once in the log without the value. The hard timeout is a safety net above the internal deadlines (15 s DEX walk + 30 s content + parsing), so a normal slow file finishes with partial coverage before it is killed. The browser waits 75 s for APK uploads, longer than the hard timeout.

**Memory limit (no new dependency):**
- In the worker, a daemon watchdog thread reads `resource.getrusage(RUSAGE_SELF).ru_maxrss` every 100 ms (bytes on macOS, kilobytes on Linux; normalise) and calls `os._exit(MEMORY_EXIT_CODE)` when it exceeds the limit.
- On Linux the worker also sets `RLIMIT_AS` to limit + 512 MiB as a second net; on macOS this is skipped (unreliable there).
- The parent maps exit code `MEMORY_EXIT_CODE` to the memory outcome.

## 4. Outcomes

Every outcome returns HTTP 200 with a Report; the upload path never returns 500.

| Outcome | Level | Reason shown (formal copy) |
|---|---|---|
| Finished | the analysis result | unchanged |
| Hard timeout | Can't judge | "The file could not be analysed in time." |
| Memory limit | Can't judge | "The file needed more memory than the check allows." |
| Worker crashed or the pipe broke | Can't judge | "The file could not be analysed." |
| Queue full | Can't judge | "The App file check is busy. Please try again in a moment." |

Failure Reports use the existing fixed `unreadable()` shape with the reason replaced, schema "6", and no file-derived value. On timeout, memory or crash the worker is killed (`terminate`, then `kill` after 2 s) and replaced. The job is never retried automatically (a hostile file must not get a second run).

**Hash opt-in:** the VirusTotal lookup (when enabled and configured) runs in the worker through `net.py`, unchanged. A killed worker means no lookup result, which is reported like any other failure.

## 5. Observability

The parent keeps integer counters only: jobs started, finished, timed out, memory-killed, crashed, rejected as busy, workers restarted. `GET /api/health` is unchanged for users; a development-only `GET /api/dev/apk-pool` returns the counters and current pool size when `SHIELD_DEV_ENDPOINTS=1` (off by default, 404 otherwise). Logs never contain file bytes, names, hashes or Report text.

## 6. Tests

**Existing tests:** 142 monkeypatch uses in the APK and API tests patch functions inside the API process; a separate worker would not see those patches. `tests/conftest.py` sets `SHIELD_APK_WORKERS=0` for the existing modules unless a test opts in. No existing assertion changes. This is recorded in the plan as a known limit: the existing suites test the analysis, the new suite tests the isolation.

**New suite `tests/test_apk_lv4a.py`, pool on** (the pool takes its job function as a dotted path, so tests can point it at fault functions in `tests/worker_faults.py` without any test hook in app code):
1. A normal synthetic APK through the pool gives a Report byte-identical to the in-process result (several fixtures, including a bundle and a disguised name).
2. A job that sleeps past the hard timeout gives the timeout Report and the worker is replaced; the next job succeeds.
3. A job that allocates past the memory limit gives the memory Report; the next job succeeds.
4. A job that calls `os._exit(1)` or raises inside the worker gives the crash Report; the next job succeeds.
5. Queue full: with 1 worker and queue 1, a third concurrent job gets the busy Report immediately.
6. Invalid configuration values fall back to the defaults.
7. Inside a worker, `sys.modules` contains no `torch`, `transformers`, `shield.core.router` or `shield.messages`.
8. No file is created in the temporary directory or the project during a job (compare directory listings).
9. API end-to-end with the pool on (TestClient with lifespan): a normal upload, a timeout fault and a busy case all return HTTP 200 Reports; shutdown terminates every worker (no child process left).
10. `GET /api/dev/apk-pool` is 404 without the flag and returns integer counters with it.

## 7. Verification the build must report

- Focused: `tests/test_apk_lv4a.py` plus `tests/test_api.py`.
- The owner runs the full section 12 gate (both heads) with `tests/test_apk_lv4a.py` appended, and the browser checks `apps.mjs`, `axe.mjs`, `contrast.mjs` with `./run.sh` (pool on).
- Timing: one owner-file upload through the pool vs in-process (seconds), and the first-request start-up cost of the pool.
- Peak memory of each worker during the two owner files (from the watchdog's last reading).

## 8. Not in Lv4a

- Cancellation when the browser disconnects, and the health counter in the UI: Lv4b.
- The combined assessment: Lv4c.
- Running the SMS, link or payment checks in workers: not planned (their inputs are small text).
- No change to any verdict, finding or copy of a successful analysis.
