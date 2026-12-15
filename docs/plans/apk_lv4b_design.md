# Lv4b design: client-disconnect cancellation, pool health and the MemoryError rule

Written by Claude (design role, `docs/plans/apk_levels.md` section 15) on 2026-11-24, on branch `apk-lv4b` at `ae27c9c` (`apk-levels` with Lv4a `16ab13c` and Lv3b `ae27c9c`). Design only: no code, test, frontend file or dependency has changed. The build runs in Claude Code with Opus on `apk-lv4b`, on top of this commit (tool split of 2026-11-23: worker isolation is flagship work; the Level 4 table's "Sonnet high" predates that split). The build prompt is the owner's approval. A point the owner has not decided is marked **OWNER DECISION** with a recommendation; the build follows the recommendation unless its prompt says otherwise.

Line numbers refer to `ae27c9c`. Installed versions read for this design: FastAPI 0.143.0, Starlette 1.7.0, uvicorn 0.54.0 with h11 0.16.0 (httptools is not installed), Vite 8.3.4 (its proxy is the bundled `http-proxy-3`).

## 1. Problem

Lv4a left three gaps (`docs/plans/apk_lv4a_design.md` section 8, BUGS.md):

1. **A closed tab keeps its job.** The multipart branch of `POST /api/check` (`src/shield/api/main.py:327-344`) awaits the pool future and never looks at the connection again. A job whose browser has gone still waits in the queue, then runs to its end or to the 60 s limit, and uvicorn drops the Report (`uvicorn/protocols/http/h11_impl.py:459-460`: `send` returns at once after a disconnect). With 2 workers and 4 waiting places the last waiting job can wait about two minutes and then run one more: about three minutes of worker time for nobody, while new uploads are refused as busy. The page gives up after 75 s (`frontend/src/api.ts:76-92`), so any job that waits more than about 15 s and then runs long has already lost its reader.
2. **Pool health is JSON only.** The counters exist at the development endpoint (`main.py:143-148`). The plan's Lv4b row asks for them in the development UI.
3. **A MemoryError never reaches the memory outcome.** `analyse_apk` catches it with `except Exception` (`src/shield/apps/apk.py:419`) and the worker replies with the unreadable Report. This undoes Lv3b's deliberate re-raise in `apk_signature.verify()` (`apk_signature.py:164-171`). BUGS.md "APK Lv3b", first entry.

## 2. Decision summary

1. **Detection.** After the upload body is read, the handler watches the ASGI `receive` channel with one task. After the last body message, the next `receive()` completes only when the client disconnects or after the response is sent (ASGI spec; uvicorn `h11_impl.py:522-536`; Starlette TestClient `testclient.py:294-300`). The watch is event-driven and costs nothing while it waits (section 4).
2. **One cancel signal.** On every exit where the pool's result future is not done (a disconnect, an error, its own task being cancelled), the handler cancels that future. The pool reads a cancelled future as "nobody wants this job" and never cancels a future itself (section 5).
3. **Waiting job:** removed from the queue at once, upload bytes released, never dispatched, worker untouched. **Running job:** its worker is retired exactly as after a timeout (`terminate`, `kill` after 2 s) and replaced. No job gets a second run.
4. **Same moment: a result that exists wins.** At the handler, a done result is sent even if the disconnect was also seen. In the pool, a complete worker reply keeps the worker even if the cancellation was also seen (section 5.4).
5. **No Report for a disconnected client.** The handler answers with an empty body and status 499 (OWNER DECISION OD3), which uvicorn never writes. No failure Report is built for a cancelled job. A disconnect during the upload no longer produces the unreadable Report.
6. **Health.** Users see only the existing busy Report. No new endpoint, and no change to the user UI, the Report or `/api/health`. The development endpoint gains two counters. A development-only page served by the Vite dev server shows them (OWNER DECISION OD1).
7. **MemoryError** propagates out of `analyse_apk` and `hash_reputation.lookup`, so the worker takes its memory exit and the user gets the memory Report. The in-process fallback maps it to the same Report (OWNER DECISION OD2, section 8).
8. **No new checks inside the analysis.** Cancellation is a process kill. The parsers, their budgets, the Lv3b 5 s signature deadline, the 15 s DEX walk, the 30 s content scan and the 60 s hard timeout are unchanged (section 9).
9. No dependency, no schema change (`"6"`), no change to any Report of a completed analysis. In-process mode (`SHIELD_APK_WORKERS=0`) gets no cancellation.

**OWNER DECISION** points:

| OWNER DECISION | Decision | Recommendation (build default) |
|---|---|---|
| OD1 | How pool health reaches a UI | **A:** a development-only page `frontend/dev.html`, served only by the Vite dev server, that reads the existing development endpoint (the plan's Lv4b text, section 7). **B**, the smaller option: no frontend change in Lv4b, the JSON endpoint stays the only view and Lv6b's development view takes the display; B needs an edit to the plan's Lv4b row. |
| OD2 | MemoryError | Re-raise it in `analyse_apk` and `hash_reputation.lookup`; the in-process fallback returns the memory Report (section 8). |
| OD3 | Answer to a client that has gone | Status 499 with an empty body (nginx's "client closed request"). uvicorn never writes it, and it is unmistakable in a test or a proxy log. Alternative: 204. |
| OD4 | Counters for cancellations | Two: `cancelled_waiting` (no worker time spent) and `cancelled_running` (a worker was replaced). This adds two zero-valued keys to two exact-dict assertions in `tests/test_apk_lv4a.py` (section 13.3). |
| OD5 | The hash-lookup rate limit is kept per worker process (pre-existing since Lv4a, found while designing) | Not fixed in Lv4b. The build logs it in BUGS.md (section 12, item 6). |

**Plan text.** The plan's Lv4b row says "Show the pool health counter in the development UI". The prompt for this design asked for the smallest change and no new UI unless needed. Where the two differ the plan wins, so OD1 defaults to the plan's development page, kept as small as possible. OD1 B is the prompt's smaller option.

## 3. What Lv4a built and what is missing

Built (`16ab13c`; `docs/apk_checks.md` "Lv4a App file worker pool"):
- `ApkPool` (`src/shield/apps/pool.py`). It uses the spawn context and starts lazily on the first `submit` (lines 128-149). It keeps one `_Slot` per worker and a FIFO `deque` of waiting `_Job`s. Dedicated transfer threads (`_exchange`, lines 95-103) let the event loop enforce the 60 s deadline from dispatch (`_run_job`, lines 208-238). A worker is retired with `terminate`, then `kill` after 2 s (`_retire`, lines 247-262), and is replaced after every failure. No job is retried.
- `worker.run_worker` (`worker.py:44-76`): JSON options and raw bytes in, a JSON Report out. The RSS watchdog samples every 100 ms, Linux also gets `RLIMIT_AS`, `except MemoryError` takes `os._exit(75)`, and any other exception takes `os._exit(1)`.
- Four fixed Can't judge Reports with HTTP 200 (timeout, memory, crash, busy) and integer counters at `GET /api/dev/apk-pool` behind `SHIELD_DEV_ENDPOINTS=1`. Also built: the in-process fallback, the no-lifespan crash Report, shutdown in the lifespan (`main.py:104-120`), and `tests/test_apk_lv4a.py` with fault jobs in `tests/worker_faults.py`.

Missing:

| Gap | Where | Section |
|---|---|---|
| Nothing watches the connection after the body is read | `main.py:330-334` (`rep = await result`) | 4 |
| A disconnect during the upload returns the unreadable Report to nobody | `upload.py:110-111` turns `ClientDisconnect` into `BadUpload`; `main.py:302-304` | 4.2 |
| The pool cannot stop one job, and the queue cannot drop an entry | `pool.py:128-200` | 5 |
| Counters only as JSON | `main.py:143-148` | 7 |
| A MemoryError while parsing gives the unreadable Report | `apk.py:419`; `hash_reputation.py:45`; in-process `main.py:340-341` | 8 |

## 4. Disconnect detection in the upload path

### 4.1 What a disconnect looks like to the API

- **uvicorn (h11).** When the socket closes, `connection_lost` marks the request disconnected and wakes `receive` (`h11_impl.py:107-125`). From then on `receive()` returns `{"type": "http.disconnect"}` at once (lines 522-536), and `send()` returns without writing or logging anything (lines 455-460; the access log line is written only after that check, line 476). `eof_received` does nothing, so a client that half-closes its side is also treated as gone.
- **Browser to API.** The browser talks to the Vite dev server, which proxies `/api` (`frontend/vite.config.ts`). Vite 8.3.4's proxy destroys the upstream request when the browser's response closes before it has finished: `res.on("close", () => { if (!res.writableFinished) proxyReq.destroy(); })` (`node_modules/vite/dist/node/chunks/node.js`). A closed tab or the page's own abort therefore closes the API socket.
- **Starlette.** If the disconnect arrives during the body, `Request.stream()` sets the disconnected flag and raises `ClientDisconnect` (`starlette/requests.py:241-251`). `Request.is_disconnected()` then answers True without reading again (lines 328-340).
- **TestClient.** After the body, `receive()` waits until the response is complete (`starlette/testclient.py:294-300`). Existing TestClient tests therefore never see a disconnect while the handler waits.

### 4.2 During the upload (rule U1)

In the multipart branch, the `except Exception` after `read_part` (`main.py:302-304`) first evaluates `await request.is_disconnected()`. If True, it returns the bodiless answer (4.4): no Report, no job, and no worker start. If False, it returns the unreadable Report as today. `except UploadTooLarge` is unchanged, because the client is still sending when the cap is crossed. `src/shield/api/upload.py` is unchanged (OCR and QR share it). The metadata 422s after the read are unchanged.

### 4.3 While the job waits or runs (rules U2-U5)

New module-level helpers in `main.py`:

```python
async def _client_gone(receive):              # U2, U5
    try:
        while (await receive()).get("type") != "http.disconnect":
            pass
    except Exception:
        await asyncio.Event().wait()          # cannot watch: never report a disconnect

async def _await_report(receive, result):     # U2-U4
    if result.done():
        return result.result()
    gone = asyncio.ensure_future(_client_gone(receive))
    try:
        await asyncio.wait((result, gone), return_when=asyncio.FIRST_COMPLETED)
        if result.done() and not result.cancelled():
            return result.result()            # U3: a Report that exists is sent
        return None                           # the client has gone and no Report exists
    finally:
        gone.cancel()
        if not result.done():
            result.cancel()                   # U4: the only way a job is cancelled
```

The pool branch becomes `result = pool.submit(data, options)`, `data = None`, `rep = await _await_report(request.receive, result)`, and `if rep is None: return Response(status_code=CLIENT_CLOSED_STATUS)`. The surrounding `try / except Exception / finally: del data` stays.

- **U2.** The watch starts only when `pool.submit` returns a future that is not yet done. A busy or closed-pool future is answered at once with its Report, and `receive()` is not called again.
- **U3.** At wake-up, a done, uncancelled result is returned and sent, even when the watcher has also finished. A disconnect wins only while no result exists.
- **U4.** On every exit from the wait, the watcher is cancelled and the result future is cancelled if it is not done. The exits are a disconnect, an exception and the handler's own task being cancelled (for example when uvicorn stops and cancels open requests).
- **U5.** If `receive()` raises, the watcher stops watching without reporting a disconnect, and the handler waits for the result exactly as in Lv4a. A failed watch never cancels a job.

A watcher is used instead of polling `request.is_disconnected()`. Polling adds its interval to every cancellation and wakes the loop for every waiting upload, and `is_disconnected()` throws away any message that is not a disconnect. The watcher reads the same channel and returns the moment the server reports the disconnect.

### 4.4 The bodiless answer

The handler returns `Response(status_code=CLIENT_CLOSED_STATUS)` from `fastapi.responses`, with `CLIENT_CLOSED_STATUS = 499` (OD3). It has no body and no content type, and no Report object is built. uvicorn writes nothing and logs nothing for it (4.1). The handler and the pool log nothing about a cancellation; only the counters change. Lv4a's rule "every outcome returns HTTP 200 with a Report" still holds for every client that is still connected.

### 4.5 Modes without a pool

- **In-process** (`SHIELD_APK_WORKERS=0`, tests and debugging only): no watcher. `run_in_threadpool` cannot stop its thread (anyio waits for it even when the request task is cancelled). The real Report is computed and sent as today, and uvicorn drops it if the client has gone. U1 applies in this mode too, because it runs before the branch.
- **No lifespan** with the pool configured: the fixed crash Report as today (`main.py:337-339`).

## 5. Cancellation in the pool

### 5.1 Shape

`ApkPool.submit` keeps its signature and still returns an `asyncio.Future`. Two new constants, `CANCELLED_WAITING = "cancelled_waiting"` and `CANCELLED_RUNNING = "cancelled_running"`, join `EMPTY_STATUS`. `_Job` becomes `@dataclass(eq=False)`, so queue membership and removal compare identity and never compare upload bytes. There is no new public method: cancelling the future is the interface.

### 5.2 A waiting job (P1-P3)

- **P1.** The pool never cancels a result future. `future.cancelled()` is its only cancel signal.
- **P2.** `submit` adds a done callback to every job it appends to `_waiting`. When the callback runs for a cancelled future and the job is still in `_waiting`, it removes the job, calls `release_upload()` and adds 1 to `cancelled_waiting`. The freed place admits the next upload at once. The order of the other waiting jobs is unchanged.
- **P3.** `_serve` checks `job.result.cancelled()` at the top of every iteration, after Lv4a's closed check and before it counts `started`. If the job is cancelled, `_serve` adds 1 to `cancelled_waiting`, calls `release_upload()` and takes the next waiting job, or ends. This covers a future cancelled before the slot task's first step, and a job the slot popped before P2's callback ran. Exactly one of P2 and P3 counts any one job.

### 5.3 A running job (P4-P7)

- **P4.** `_run_job` adds `job.result` to its `asyncio.wait` set, beside the transfer and `_shutdown`, with the same Lv4a deadline.
- **P5.** When the wait returns, the outcome is decided in this order:
  1. The transfer is done: Lv4a unchanged. On time gives `finished` and the worker is kept. After the deadline gives `timed_out`. If it raised, exit code 75 within 0.1 s gives `memory_killed`, anything else `crashed`.
  2. Otherwise, if the result is cancelled: `cancelled_running`.
  3. Otherwise, if the pool is not closed: `timed_out` (Lv4a).
  4. Otherwise: `crashed` (Lv4a shutdown).
- **P6.** After `cancelled_running` the slot does what it does after a timeout. `_retire` terminates the worker, kills it after 2 s, joins it, waits for the transfer thread and closes the pipe. Then `_start` launches a replacement unless the pool is closed, which adds 1 to `workers_restarted`. `_run_job` returns `(CANCELLED_RUNNING, None)`. `_finish` releases the upload and sets a result only when the Report is not `None` and the future is not done. Anything the transfer thread returns during retirement is discarded. Then the slot takes the next waiting job.
- **P7.** Lv4a rules kept. Each job gets one attempt, so a cancelled job is never queued again. The first submit starts the workers (lazy start), even if that job is cancelled straight away. A cancellation that arrives after `started` was counted but before the bytes reach the worker is still handled by P4-P6: the counts stay balanced and the cost is one replacement.

### 5.4 Same-moment rules

| Rule | Situation | Result |
|---|---|---|
| T1 | The handler wakes and finds both the result done and the disconnect reported | The Report is returned and sent (U3); uvicorn drops it. No cancellation. |
| T2 | `_run_job` wakes and finds both the worker reply complete and the result cancelled | `finished`, worker kept, Report discarded (P5 step 1). The handler has already answered 499. |
| T3 | The cancellation is seen before the reply is complete | `cancelled_running`. The worker is replaced even if its reply arrives during retirement (P6). |
| T4 | The pool resolved the job (finished, timeout, memory, crash, busy, shutdown) before the cancellation | `cancel()` returns False and changes nothing. The handler sends that Report (U3). |
| T5 | The hard timeout and the cancellation fall together | Decided by the P5 order. If the wait returned because the future was cancelled, the outcome is `cancelled_running`. If it returned on the timeout with nothing done, it is `timed_out`. The worker is replaced either way. |

### 5.5 Repeated and concurrent disconnects

- A second `cancel()` on the same future is a no-op, and nothing is counted twice.
- Each upload is its own job. A client that reconnects and uploads the same file again gets a new job with a new single attempt.
- Cancellations are independent. Waiting jobs leave the queue at once. Each running slot retires and replaces its own worker, and slots retire in parallel.
- Example (K8): 2 workers, 4 places, 7 uploads of a 30 s fault job. Two run, four wait and the seventh gets the busy Report. When the six admitted clients leave, the counters read `cancelled_waiting` 4, `cancelled_running` 2, `workers_restarted` 2, `started` 2 and `rejected_as_busy` 1. Two fresh idle workers are ready within about 2 s, or about 4.5 s if the jobs ignore `terminate`.
- A client that uploads and leaves over and over makes the pool start a worker for each running cancellation (section 12, item 4).

### 5.6 Counters and invariants

`snapshot()` returns the Lv4a keys plus `cancelled_waiting` and `cancelled_running` (OD4), all integers. With no job in flight and the pool not closed:
- **I1** `started == finished + timed_out + memory_killed + crashed + cancelled_running`
- **I2** jobs submitted `== rejected_as_busy + started + cancelled_waiting`
- **I3** `workers_restarted == timed_out + memory_killed + crashed + cancelled_running`, when no idle worker died and every start succeeded (true in the tests).

## 6. What the user sees

| Situation | What the browser shows | What the server does |
|---|---|---|
| The user closes or reloads the tab, or leaves the page, while the file uploads, waits or is checked | Nothing: there is no page to render | U1, P2 / P3 or P6. No Report is made. |
| The page's own 75 s limit ends the request (`APK_TIMEOUT_MS`, `api.ts:76-92`) | The existing error panel "Couldn't reach the checker. Is the API running?" with its retry button (`ErrorPanel.tsx:10`), unchanged | The abort closes the API socket through the proxy, and the job is cancelled as above |
| The check finished before the browser left | If the page is still open it renders the Report as today; if the tab has gone the browser discards the bytes | `finished`; nothing is cancelled (U3, T1) |
| The queue is full | The existing Can't judge Report "The App file check is busy. Please try again in a moment." | `rejected_as_busy` |
| Timeout, memory limit or worker failure | The existing Lv4a Reports | Unchanged |

- No Report is fabricated for a disconnected client. The pool passes no Report for a cancelled job, the handler builds none, and the 499 has no body.
- The App file tab has no Cancel button (the QR check has one, `QrCheck.tsx:77`), so the page aborts only at its 75 s limit. A Cancel button is not in Lv4b (section 15), and the server side would need no change for it.
- Users still benefit. Abandoned uploads stop holding workers and queue places, so the busy Report becomes rarer and a waiting upload starts sooner.

## 7. Pool health

**Users.** The busy Report (Lv4a) is the only pool state a user sees, and it already says what to do. No counter reaches the user UI, the Report or `GET /api/health`, which stays `{"status": "ok", "schema_version": "6"}`. Counters give a user nothing to act on and describe other people's uploads. A line such as "Worker failures: 3" would read as a fault in the user's own file.

**Endpoint.** No new endpoint. `GET /api/dev/apk-pool` keeps its gate (404 unless `SHIELD_DEV_ENDPOINTS=1`) and its integer-only output, and gains `cancelled_waiting` and `cancelled_running`. With the pool off it still returns `EMPTY_STATUS`, which now has ten keys.

**Development page (OD1 A).**
- **Files.**
  - `frontend/dev.html`: a second Vite page with `lang="en"`, charset, viewport, `color-scheme`, the title "Scam Shield development view", `<div id="root">` and a module script `/src/dev/main.tsx`. No inline style and no colour.
  - `frontend/src/dev/main.tsx`: imports `../styles.css`, sets `data-theme` with `resolveTheme` from `src/lib/theme.ts` and the stored choice as `index.html` does, and renders `PoolStatus`.
  - `frontend/src/dev/poolStatus.ts`: the pure logic.
  - `frontend/src/dev/PoolStatus.tsx`: the view.
  - `frontend/src/dev/poolStatus.test.tsx`: the vitest file.
- **Dev server only.** Vite serves `/dev.html` in development. `vite build` builds `index.html` only, because `frontend/vite.config.ts` sets no other input, so the built app has no development page. Nothing in the app links to it. `./run.sh` uses the Vite dev server (`run.sh:96`), so the page is also reachable during the demo, but with the flag off it shows only DEV-OFF.
- **Behaviour.**
  - Requests: one to `/api/dev/apk-pool` on load and one for each press of Refresh, with no timer. Each uses `AbortSignal.timeout(5_000)`.
  - A 200 with a JSON object whose ten known keys are all non-negative integers shows the table in the fixed order below. Other keys are ignored.
  - A 404 shows DEV-OFF. Any other status, a network error or a timeout shows DEV-DOWN. A 200 with a missing or non-integer value shows DEV-ODD.
  - The page never requests any other path and never shows a value that is not an integer.
- **Styling.** Existing tokens and classes only: no new colour literal (vitest Y5) and no new font.
- **Testable without a DOM.** The suite renders with `renderToStaticMarkup` in node. `poolStatus.ts` exports `readPoolStatus(fetchFn)`, which returns a state, and `poolRows(value)`, which returns the rows or null.

Copy, formal and without contractions, shown only on the development page:

| Id | Text |
|---|---|
| DEV-H1 | App file workers |
| DEV-INTRO | Development view. Counts since the API started. No file data is shown. |
| DEV-REFRESH | Refresh |
| DEV-LOADING | Reading the counts. |
| DEV-OFF | Development endpoints are off. Start the API with SHIELD_DEV_ENDPOINTS=1 to see the counts. |
| DEV-DOWN | The API did not answer. |
| DEV-ODD | The API sent counts this page cannot read. |

The rows, in this order:

| Key | Label |
|---|---|
| `pool_size` | Worker processes alive |
| `started` | Jobs started |
| `finished` | Jobs finished |
| `timed_out` | Stopped at the time limit |
| `memory_killed` | Stopped at the memory limit |
| `crashed` | Worker failures |
| `cancelled_running` | Cancelled while running |
| `cancelled_waiting` | Cancelled while waiting |
| `rejected_as_busy` | Refused as busy |
| `workers_restarted` | Workers replaced |

**If OD1 B is chosen,** none of the frontend items above are built. The counters stay readable at `/api/dev/apk-pool`, including through the dev server at `http://127.0.0.1:5173/api/dev/apk-pool`. The plan's Lv4b row is edited to say so, and Lv6b's development view takes the display. The vitest file K23 is not created; nothing else in this design changes.

## 8. MemoryError (OD2)

**Today.** `MemoryError` is a subclass of `Exception`, so three places turn it into an ordinary result:
- (a) `analyse_apk`'s parsing `try` (`apk.py:390-421`) ends with `except Exception`. A MemoryError from `open_archive`, from `read_open_apk` (manifest, certificates, the Lv3b signature step, DEX, gambling content) or from the bundle reader becomes the unreadable Report (`READ_ERROR`). The worker then replies normally, the outcome is `finished`, and the memory outcome is never reached.
- (b) `hash_reputation.lookup` (`hash_reputation.py:45`) turns it into "Reputation lookup not available".
- (c) In-process, `main.py:340-341` turns an escaping MemoryError into the unreadable Report.

**Rule.**
- **M1** `apk.analyse_apk`: the parsing `try` gets `except MemoryError: raise` as its first handler, before `DexFailure`, `ArchiveBudgetExceeded` and `Exception`. Every other exception keeps today's Report. The code after the `try` has no handler and does not change.
- **M2** `hash_reputation.lookup`: `except MemoryError: raise` before `except Exception`. Every other exception still gives `unavailable`.
- **M3** Worker and parent are unchanged. The MemoryError leaves `check_apk` and reaches `run_worker`'s `except MemoryError` (`worker.py:70-71`), and the worker exits with `MEMORY_EXIT_CODE` (75). The parent reads the exit code, returns the memory Report ("The file needed more memory than the check allows."), counts `memory_killed` and replaces the worker. The job is not retried. A refused allocation and the watchdog give the same Report and the same counter.
- **M4** In the in-process fallback (`main.py:335-341`), a new `except MemoryError` before `except Exception` returns `failure_report(MEMORY)`, the same bytes as the pool's memory Report. Other exceptions keep the unreadable Report. In pool mode that clause never sees a MemoryError, because the parent only awaits a future.
- **M5** Unchanged on purpose. `net.request` (`net.py:143`) turns any exception into `NetError`, a MemoryError in the HTTP client included. It is shared with the link checks (rule 8 module), so the hash lookup then says "Reputation lookup not available". The parent's own MemoryError while rebuilding a reply (`pool.py:228`) stays the crash outcome.
- **M6** Effect: only an upload that raises MemoryError changes, from the unreadable Report to the memory Report. No fixture raises one, so the before/after golden shows 0 differences. The build deletes the BUGS.md entry "Open, Lv3b ... MemoryError" and updates `docs/apk_checks.md`.

**Interaction with the watchdog.** The watchdog's 100 ms RSS samples catch gradual growth. A MemoryError comes from an allocation that is refused outright: the Linux `RLIMIT_AS` at the limit plus 512 MiB, or one request larger than the system will give. Both end in exit 75. If the exit code is not visible within 0.1 s of the pipe closing, Lv4a reports a crash instead (`pool.py:228-233`); that is unchanged.

**Why the analysis does not report it in place:** after a MemoryError the worker's heap is in an unknown state, and the one-way exit is the only route back to a clean process. With that rule the memory outcome means the same in both paths.

## 9. Deadlines and timeouts

| Limit | Where | Lv4b |
|---|---|---|
| Lv3b signature step, 5 s (`SHIELD_APK_SIGNATURE_SECONDS`) | worker, cooperative | Unchanged. A cancellation kills the process wherever it is, including in the signature step. |
| DEX walk 15 s (`SHIELD_APK_DEX_WALK_SECONDS`), content scan 30 s (`SHIELD_APK_SCAN_SECONDS`) | worker, cooperative | Unchanged |
| Hard 60 s from dispatch (`SHIELD_APK_WORKER_TIMEOUT`) | parent | Unchanged. A cancellation only ends a job earlier; it never extends or restarts a deadline. |
| Kill grace 2 s (`TERMINATE_GRACE`) | parent | Applies to cancellations as to timeouts |
| Browser 75 s from the start of the request (upload, queue and run) | page | Unchanged. When it fires, the job is cancelled (4.1). |

- No cancellation token reaches the parsers and no checkpoint is added. A hostile file therefore cannot delay its own cancellation, and the analysis code stays the same.
- Cancel latency is the time to see the disconnect (immediate with uvicorn) plus retirement. Retirement normally takes milliseconds; it takes 2 s plus the kill when `terminate` is ignored. The replacement starts at once, and the next job pays its start-up, as after a Lv4a timeout.
- Queue time is still not limited (Lv4a). A waiting job waits until a worker is free or its client leaves.
- The internal deadlines (5 + 15 + 30 s) still sum to less than the 60 s hard limit. Lv3b's timing (at most 0.654 s for the signature step on the largest synthetic file) is unaffected.

## 10. Outcome table

| # | Case | Job | Worker | Counters | Response | Tests |
|---|---|---|---|---|---|---|
| 1 | Disconnect during the upload (U1) | Never submitted | None started or used | None | 499, empty | K10 |
| 2 | Malformed upload, client still connected | Never submitted | None | None | 200 unreadable Report (unchanged) | K10 (control) |
| 3 | Disconnect while waiting in the queue (P2) | Removed at once, bytes released, never dispatched | Untouched | `cancelled_waiting` +1 | 499, empty | K1, K11 |
| 4 | Cancelled before the slot task's first step, or popped before P2's callback ran (P3) | Never dispatched | Untouched (the first submit still started the workers, P7) | `cancelled_waiting` +1, `started` unchanged | 499, empty | K2 |
| 5 | Disconnect while running (P4-P6) | Stopped | Terminated and replaced | `started` +1 (at dispatch), `cancelled_running` +1, `workers_restarted` +1 | 499, empty | K3, K12, K18 |
| 6 | As row 5, but the job ignores `terminate` | Stopped | Killed after 2 s, replaced | As row 5 | 499, empty | K3 [ignore_terminate] |
| 7 | Disconnect while the first job's worker is still starting | Stopped | Killed during start-up, replaced | As row 5 | 499, empty | K3 [early] |
| 8 | Reply complete and cancellation seen together in the pool (T2) | Finished; Report discarded | Kept | `finished` +1 | 499 (the handler saw only the disconnect) | K4 |
| 9 | Cancellation seen before the reply completes (T3) | Stopped; late reply discarded | Replaced | `cancelled_running` +1, `workers_restarted` +1 | 499, empty | K5 |
| 10 | Result and disconnect seen together at the handler (T1) | Finished | Kept | `finished` +1 | 200 Report, dropped by uvicorn | K13 |
| 11 | Disconnect after the pool resolved the job (T4) | Already resolved | As its outcome | Not changed by the disconnect | That Report (200) | K6 |
| 12 | Hard timeout and cancellation together (T5) | Stopped | Replaced | `timed_out` +1 or `cancelled_running` +1 (P5 order) | Timeout Report or 499 | K7 |
| 13 | Disconnect after the response was sent | Finished | Kept | `finished` +1 | Already sent; no watcher left | K13 |
| 14 | Cancelled twice | As the first cancel | As the first cancel | Counted once | 499, empty | K6 |
| 15 | All six admitted clients leave (2 workers, 4 places) | 4 removed, 2 stopped | 2 replaced | `cancelled_waiting` +4, `cancelled_running` +2, `workers_restarted` +2 | 499 each | K8 |
| 16 | A waiting job in the middle of the queue leaves | Removed | Untouched | `cancelled_waiting` +1 | 499; the others run in FIFO order | K9 |
| 17 | Queue full | Busy Report, no watcher | None | `rejected_as_busy` +1 | 200 busy Report | K14 |
| 18 | Handler task cancelled, for example at server shutdown (U4) | As rows 3-5, by its state | As rows 3-5 | As rows 3-5 | None sent | K15 |
| 19 | The watch fails because `receive()` raises (U5) | Runs to its Lv4a outcome | As Lv4a | As Lv4a | 200 Report | K16 |
| 20 | Pool closed at shutdown | Lv4a crash Report | Retired | Unchanged | 200 crash Report | Lv4a `test_api_pool_timeout_busy_recovery_and_shutdown` |
| 21 | In-process mode, disconnect during the analysis | Runs to the end | No worker | None | 200 Report, dropped by the server | K17 |
| 22 | MemoryError while parsing, pool (M1, M3) | Memory outcome | Replaced | `memory_killed` +1, `workers_restarted` +1 | 200 memory Report | K20 [parse] |
| 23 | MemoryError in the signature step, pool | Memory outcome | Replaced | As row 22 | 200 memory Report | K20 [signature] |
| 24 | MemoryError in `analyse_apk` or `hash_reputation.lookup`, unit (M1, M2) | Raises | None | None | None | K19 |
| 25 | MemoryError, in-process mode through the API (M4) | Memory outcome | No worker | None | 200 memory Report | K21 |
| 26 | Any other exception while parsing (control) | Unreadable Report, unchanged | Kept | `finished` +1 in the pool | 200 unreadable Report | K19, K21 (controls) |
| 27 | Development endpoint | None | None | None | 404 without the flag; ten integer keys with it | K22, plus the two updated Lv4a assertions |
| 28 | Development page states (OD1 A) | None | None | None | DEV-OFF, DEV-DOWN, DEV-ODD or the table | K23 |
| 29 | Normal upload with the watcher running | Finished | Kept | `finished` +1 | 200 Report, byte-identical to in-process | K13, K14, Lv4a API tests |

## 11. Where the code goes

| File | Change |
|---|---|
| `src/shield/api/main.py` | U1 check in the multipart failure branch; `_client_gone`, `_await_report` and `CLIENT_CLOSED_STATUS`; the pool branch uses `_await_report` and returns the bodiless answer; the M4 clause in the in-process branch; imports `asyncio`, `Response` and `MEMORY` |
| `src/shield/apps/pool.py` | `CANCELLED_WAITING` and `CANCELLED_RUNNING` in `EMPTY_STATUS`; `_Job` with `eq=False`; the P2 callback in `submit`; P3 in `_serve`; P4-P6 in `_run_job`; `_finish` accepts `None` |
| `src/shield/apps/apk.py` | M1 (one clause) |
| `src/shield/apps/hash_reputation.py` | M2 (one clause) |
| `src/shield/apps/worker.py`, `apk_signature.py`, `src/shield/api/upload.py`, `src/shield/core/net.py` | Unchanged |
| `tests/test_apk_lv4b.py` | New (section 13) |
| `tests/worker_faults.py` | The `memory-in:` job (13.2) |
| `tests/test_apk_lv4a.py` | Two exact dicts gain two zero-valued keys (13.3) |
| `frontend/dev.html`, `frontend/src/dev/*` | New, OD1 A only |
| Docs | As in section 14, item 9 |

## 12. Limits

1. Detection needs the server to report the disconnect. uvicorn does so when the connection is lost. A proxy that keeps the API connection open after the browser has gone (Vite 8.3.4's does not) leaves the job to its Lv4a limits. The proxy behaviour was read from the installed Vite source and is not tested.
2. A half-closed connection counts as gone, because uvicorn closes on end of input. Browsers do not half-close.
3. Cancellation is a kill. Work already done is lost, and a hash-lookup request already sent cannot be recalled (only the SHA-256 was sent).
4. Each running cancellation starts a replacement worker. Lv4a measured the first pooled request at about 0.3 s above a warm one. A client that uploads and leaves in a loop keeps the pool starting workers, and there is no rate limit (the API is local, decision D1).
5. In-process mode has no cancellation (4.5).
6. Pre-existing since Lv4a, and made easier by Lv4b (OD5). The optional hash lookup's rate limit (4 per minute and 500 per day, `hash_reputation.py:22-28`) lives in each worker process. Two workers therefore allow twice the rate, and every replacement starts from zero. A running cancellation now forces a replacement whenever a client wants one. The lookup is off unless three environment settings enable it. The fix belongs in the parent, which knows which jobs opted in; the build logs it in BUGS.md.
7. The page's 75 s abort shows "Couldn't reach the checker" even when the API was only slow (unchanged).
8. Memory or crash: an exit code that is not visible within 0.1 s still reads as a crash (Lv4a).
9. A MemoryError inside `net.request` still reads as "Reputation lookup not available" (M5). A MemoryError in the parent is a crash outcome.
10. Anyone who can reach the dev server can open the development page (`run.sh` binds `0.0.0.0`; see BUGS.md). With the flag off it shows only DEV-OFF; with the flag on, integer counts only.
11. Queue time is not limited. A client that never gives up can wait about two minutes for a worker (Lv4a).

## 13. Tests

New file `tests/test_apk_lv4b.py`, appended to the plan's section 12 gate list. It imports `pool_context`, `assert_failure`, `CONFIG`, `FAULT_JOB` and the reason strings from `tests/test_apk_lv4a.py`, and `archive` / `manifest` from `tests/test_apk.py`, as Lv4a does. Every fault runs through `tests/worker_faults.py`. Nothing in app code exists for tests: the harness sets `api.app.state.apk_pool`, patches pool internals from the test process, or calls `main._await_report` directly.

### 13.1 Harness (test code only)

- **`serve_pool(config, job=FAULT_JOB)`**: an async context manager. It sets `api.app.state.apk_pool = ApkPool(config, job)`. In `finally` it closes the pool and deletes the attribute, so other modules keep their in-process default.
- **`asgi_upload(data, fields, *, chunks=1, receive_error=False)`**: builds the multipart body that `test_apk_lv3e1.multipart` sends, using `httpx.Request(...).read()`. It also builds the scope (type `http`, method `POST`, path `/api/check`, query string `kind=apk`, `content-type` and `content-length` headers). Its `receive` returns the body in `chunks` messages, then waits on an `asyncio.Event` and returns `http.disconnect`. With `receive_error` it raises `RuntimeError` instead. Its `send` records every message. It starts `api.app(scope, receive, send)` as a task and returns the task, the event and the recorded messages.
- **`until(pool, key, value)`**: polls `pool.snapshot()` every 10 ms, with a 5 s limit.
- **`balanced(stats, submitted)`**: asserts I1 and I2, and I3 where a test says so.
- **Sockets:** none, except in K18, which binds `127.0.0.1` on port 0 and connects only to that port.

### 13.2 Fault jobs (`tests/worker_faults.py`)

The existing `b"timeout"` (sleeps 30 s) and `b"ignore terminate"` jobs are reused. One job is new: `b"memory-in:<target>\0" + apk_bytes`. Inside the worker it replaces `shield.apps.apk.read_open_apk` (target `parse`) or `shield.apps.apk_signature._block` (target `signature`) with a function that raises `MemoryError`, then runs `apk.check_apk` on the remaining bytes. The worker exits on the MemoryError, so the replacement never outlives the job. The `signature` target needs a fixture with an APK Signing Block: the one Lv3b's B17 builds with `tests/apk_signing.py`.

### 13.3 Existing tests

Two exact-dict assertions in `tests/test_apk_lv4a.py` gain `cancelled_waiting=0, cancelled_running=0`: lines 218-219 (idle) and 278-280 (after the scenario). They stay exactly as strict as before. The build reports the old and the new dicts; nothing else in the file changes. `test_api_pool_timeout_busy_recovery_and_shutdown` covers outcome row 20. The B17 MemoryError check (`tests/test_apk_lv3b.py:518-528`) is unchanged and still passes. No test is loosened, skipped or deleted.

### 13.4 New tests

| Test | Rules | Set-up and assertions |
|---|---|---|
| K1 `test_cancel_waiting_job_is_never_dispatched` | P1, P2 | 1 worker, 2 places. A `timeout` job runs; job B waits; B's future is cancelled. After one loop turn `cancelled_waiting == 1`. Two more uploads are both admitted (place freed). The worker pid is unchanged. After the running job is cancelled the other two finish. B never reached a worker: `started == 3`. I1, I2. |
| K2 `test_cancel_before_first_step_counts_once` | P3, P7 | 1 worker. `f = pool.submit(good, {})` and `f.cancel()` with no await between them. `cancelled_waiting == 1`, `started == 0`. The workers were still started (`pool_size == 1`). The next job succeeds. |
| K3 `test_cancel_running_job_replaces_worker[early, running, ignore_terminate]` | P4-P6 | 1 worker, no warm-up job, 5 s timeout. Cancel at once after `started == 1` (early), or after 1 s (running, ignore_terminate). `cancelled_running == 1` and `workers_restarted == 1`, and the old pid is gone (`os.kill(pid, 0)` raises). This happens within 1.5 s of the cancel, or between 2.0 and 4.5 s for ignore_terminate. The next good job equals the in-process Report. I1-I3. |
| K4 `test_reply_and_cancel_together_keep_worker` | T2 | `pool._exchange` is wrapped from the test process. After the real exchange returns, the wrapper queues a loop callback that blocks the loop for 0.2 s (so the transfer completion is queued first) and then cancels the job's future. `finished == 1`, `cancelled_running == 0` and `workers_restarted == 0`; same pid; the future is cancelled. |
| K5 `test_cancel_before_reply_replaces_worker` | T3 | The wrapper cancels the future from the thread (`call_soon_threadsafe`), sleeps 0.3 s, then returns the real reply. `cancelled_running == 1`, `workers_restarted == 1` and `finished == 0`. |
| K6 `test_late_and_repeated_cancel_change_nothing` | T4, 5.5 | Cancelling a finished job returns False and leaves the counters unchanged. Cancelling a running job twice counts once. |
| K7 `test_timeout_and_cancel_follow_the_order` | T5, P5 | 1 s timeout. A cancel 0.3 s before the deadline gives `cancelled_running`. A cancel after the timeout Report is set is a no-op and gives `timed_out == 1`. |
| K8 `test_mass_cancel_frees_the_pool` | 5.5, I1-I3 | 2 workers, 4 places, 7 `timeout` jobs. The counters are exactly as in the 5.5 example. Afterwards two good jobs finish, and `pool_size == 2`. |
| K9 `test_fifo_after_middle_cancel` | P2 | 1 worker, 3 places. A `timeout` job runs with a 1 s limit; B, C and D wait; C is cancelled. B finishes before D (done-callback order, as in Lv4a). C never started. |
| K10 `test_disconnect_during_upload_sends_no_report` | U1 | Body in two messages with a disconnect after the first. Messages: `http.response.start` 499, then body `b""`. The snapshot is all zero, including `pool_size` (no lazy start). Control: a malformed but complete body gives 200 with today's unreadable Report. |
| K11 `test_disconnect_while_waiting_sends_no_report` | U2, U4, P2 | 1 worker, 1 place. Request 1 (`timeout`) runs and request 2 waits. Request 2 disconnects: 499, empty, `cancelled_waiting == 1`. Then request 1 disconnects: 499, `cancelled_running == 1`. |
| K12 `test_disconnect_while_running_sends_no_report` | U2-U4, P4-P6 | 499 with an empty body within 0.5 s of the disconnect. Then `cancelled_running == 1`, `workers_restarted == 1`, and no recorded message contains `schema_version`. |
| K13 `test_result_wins_tie_and_watch_ends` | U3, T1 | Unit test of `main._await_report` with hand-made futures. The result is set and the disconnect returned in the same loop turn, in both orders: the Report is returned and the future is not cancelled. Harness: a normal upload gives 200 with a Report byte-identical to in-process, and after the app returns no task besides the test's own is pending. |
| K14 `test_busy_answer_needs_no_watch` | U2 | 1 worker, 1 place. The third request gets the busy Report at once, and its `receive` was called only for the body. |
| K15 `test_handler_cancellation_cancels_job` | U4 | The app task is cancelled while its job runs (`cancelled_running == 1`, worker replaced) and while its job waits (`cancelled_waiting == 1`). No `http.response.start` is recorded. |
| K16 `test_failed_watch_never_cancels` | U5 | `receive` raises after the body. The job finishes with 200 and a byte-identical Report; `finished == 1` and both cancellation counters are 0. |
| K17 `test_in_process_mode_has_no_cancellation` | 4.5 | `api.app.state.apk_pool = None`. `api.apk_analysis.check_apk` is patched to sleep 0.3 s and return a fixed Report. A disconnect during the sleep still gives 200 with that Report, after the sleep. |
| K18 `test_uvicorn_socket_close_cancels_running_job` | 4.1, U2-U4, P4-P6 | Real uvicorn (`uvicorn.Server` in a thread, `lifespan="on"`, `127.0.0.1`, port 0) with `SHIELD_APK_WORKERS=1`, `SHIELD_DEV_ENDPOINTS=1` and `api.ApkPool` patched to the fault job, as in Lv4a. A raw socket sends a `timeout` upload. Once the development endpoint shows `started == 1`, the socket is closed without reading. Within 3 s the endpoint shows `cancelled_running == 1` and `workers_restarted == 1`, and the next upload over `http.client` succeeds. After `should_exit` no worker child is left. |
| K19 `test_memory_error_propagates_from_analysis[parse, signature, hash]` | M1, M2 | In-process. `apk.read_open_apk` or `apk_signature._block` raises MemoryError, and `apk.analyse_apk` and `apk.check_apk` raise it. `hash`: the `tests/test_apk_optional.py` set-up (three environment settings, `synthetic-test-key`, `net.set_transport(httpx.MockTransport(...))` answering 200) with `hash_reputation.json` replaced by a namespace whose `loads` raises MemoryError; `hash_reputation.lookup` raises it. Controls: a `ValueError` in each place gives today's result (READ_ERROR Report; `malformed` with the B17 level; `unavailable`). |
| K20 `test_memory_error_in_worker_gives_memory_report[parse, signature]` | M1, M3 | Pool with the `memory-in:` job. The memory Report (`assert_failure(..., MEMORY_REASON)`), `memory_killed == 1` and `workers_restarted == 1`; the next job succeeds. Without M1 this test gets the unreadable Report. |
| K21 `test_in_process_memory_error_gives_memory_report` | M4 | TestClient with the conftest default (`SHIELD_APK_WORKERS=0`). `api.apk_analysis.check_apk` raising MemoryError gives 200 with `failure_report(MEMORY)` bytes. Raising RuntimeError gives 200 with `apk_analysis.unreadable()` (unchanged). |
| K22 `test_dev_endpoint_has_cancellation_counters` | section 7 | 404 without the flag. With it, exactly the ten keys, all `int`. With the pool off, `EMPTY_STATUS` with ten keys. `/api/health` is unchanged. |
| K23 `frontend/src/dev/poolStatus.test.tsx` (vitest; OD1 A only) | section 7 | A 200 gives ten rows in order. A 404 gives DEV-OFF and no table. A 500, a network error or a timeout gives DEV-DOWN. A string, negative, fractional or missing value gives DEV-ODD. Extra keys are ignored. `readPoolStatus` requests only `/api/dev/apk-pool`, and a second call (Refresh) makes one more request. |

### 13.5 Mutation checks (in memory, in the build session, never committed)

1. Remove `job.result` from `_run_job`'s wait set: K3, K12 and K18 fail.
2. Remove the P2 callback: K1 fails (no freed place).
3. Remove the P3 check: K2 fails.
4. Check the cancellation before `transfer.done()`: K4 fails.
5. Prefer the disconnect at the handler's tie: K13 fails.
6. Let a failed watch report a disconnect: K16 fails.
7. Remove `except MemoryError: raise` from `analyse_apk`: K19 [parse, signature] and K20 fail.
8. Build and send a failure Report for a cancelled job: K10-K12 fail (non-empty body).
9. Drop the U1 check: K10 fails.

## 14. Verification the build must report

1. **Focused:** `tests/test_apk_lv4b.py tests/test_apk_lv4a.py tests/test_api.py`, on both text heads.
2. **Section 12 gate:** the plan's section 12 on both heads with `tests/test_apk_lv4b.py` appended. Exit 0, zero skips, and counts not below the Lv3b baseline (2,350 per head) plus the new cases.
3. **Golden:** every App file Report the section 12 modules produce, before and after (Lv3b's G1 method): 0 differences. Messages and links: 69 inputs per head, 0 differences, 0 network attempts.
4. **Mutations:** the results of the section 13.5 checks.
5. **Timing (K18):** seconds from the socket close to `cancelled_running == 1`, and from there to a successful next job.
6. **Scope:** `git diff --stat apk-levels...` shows only the files in section 11. The AST scope check on `main.py`, `pool.py`, `apk.py` and `hash_reputation.py` finds no `subprocess`, `os.system`, `eval` / `exec`, `extract` / `extractall`, no upload bytes written to disk and no new network import.
7. **Frontend (OD1 A):** `cd frontend && npm test && npm run build`. `dist/` contains no `dev.html` and no `apk-pool` string (`grep -r`).
8. **Owner browser checks.** With `./run.sh` (pool on), `apps.mjs`, `axe.mjs` and `contrast.mjs` pass unchanged. Then, with `SHIELD_DEV_ENDPOINTS=1 ./run.sh`, `http://127.0.0.1:5173/dev.html` shows zeros; after both owner files are checked in the App file tab, Refresh shows `started` 2 and `finished` 2. Without the flag the page shows DEV-OFF.
9. **Docs the build updates.**
   - `docs/apk_checks.md`, Lv4a section: a cancellation paragraph, the two counters, the memory rule and the development page.
   - `BUGS.md`: delete the Lv3b MemoryError entry; replace the Lv4a sentence "A disconnected client can still leave a job running"; add the section 12 items 4 and 6.
   - The worklog entry and its STATE block.
   - The plan's section 14 row for Lv4b.

## 15. Not in Lv4b

- Lv4c, the combined assessment.
- A Cancel button on the App file tab, and clearer wording for the page's own timeout.
- A limit on queue time, fair queuing or rate limiting.
- Gauges (jobs running or waiting now), history or charts on the development page, and axe or contrast audits of it. It is not a user page, and Lv6b decides this for its own view.
- Moving the hash-lookup rate limit into the parent (OD5).
- Cancellation for OCR, QR or the message checks: their work is short and runs in threads that cannot be stopped.
- Cancellation checkpoints inside the parsers.
- Pool state in the user UI, the Report or `/api/health`.
- Runtime verification of the Linux `RLIMIT_AS` (open since Lv4a), and a memory limit for the API process itself.
