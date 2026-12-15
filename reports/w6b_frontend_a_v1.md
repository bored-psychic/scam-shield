# W6b B2a frontend v1

Frontend status: **blocked**. Implementation, 684 frontend tests and production
build pass. Required browser/accessibility/visual checks cannot start their local
preview listeners in this sandbox (`listen EPERM`). This is not a release
acceptance or a Hallmark render pass.

Work was sequential in one thread. No agents, installs, paid calls, commits,
merges or pushes. B1a was READY before editing and remained READY afterward.
B1b/B2b, uploads, parsers and worker isolation were not prerequisites.

## Implemented flows and contract

All requests use the existing relative `POST /api/check`. Report schema remains
`"6"`; no navigation fields were added to Reports.

| Path / input | Body or behavior | Display |
|---|---|---|
| Look up an app | `{kind:"app", text}`; trimmed nonblank text, maximum 512 Unicode code points; no questionnaire fields | B1a `cant_judge`, exact **Not in our list yet** |
| How did you get it? | `{kind:"apk", delivery_source, context}`; both selected answers required | Backend verdict, reasons, advice and full details limitation |
| Optional filename | Adds `file_name` only when nonblank, maximum 255 code points; no legacy `text` alias or null | Filename is never presented as a message or underlined evidence |
| Unanswered question | Submit disabled, native required control and visible required label | Does not silently become `unknown` |
| Explicit unknown | A valid selected answer; transmitted as `unknown` | Backend source-verification limitation retained |
| WhatsApp/message/external-link, ordinary purpose | Both answers transmitted independently | Representative fixture: Suspicious |
| AP11 invitation/bill/KYC/parcel/reward | Backend chooses verdict; frontend does not reproduce its policy | Representative WhatsApp/KYC fixture: Likely scam |
| Completed answers without warning conditions | Same questionnaire request; filename not required | No warning signs found, explicitly limited to the answers |
| Lookup miss → Answer the questionnaire | Internal React state change; source select takes focus | Questionnaire; existing drafts retained |
| Lookup miss → Upload the file | Internal React state change only | **Upload analysis is not available yet.**, Back to lookup and Answer the questionnaire |
| Errors | Fixed formal App copy for 422, 501/503, unreadable responses and network failures | Alert, focused heading, back action; retry for transient/unreadable failures |

Sources: `play_store`, `message`, `whatsapp`, `external_link`, `website`,
`unknown`. Purposes: `invite`, `bill`, `kyc`, `parcel`, `reward`, `job`, `other`,
`website`, `unknown`. Unit coverage includes all 54 source/purpose pairs.

The synthetic “APK sent on WhatsApp” chip fills source `whatsapp` and purpose
`kyc`, plus its existing synthetic filename, and never auto-submits. Lookup and
questionnaire drafts stay in App memory across modes and result navigation.
Nothing adds submitted inputs to URLs, storage, logs or telemetry. Existing
run-id checks guard asynchronous success/failure updates; internal result/error
navigation invalidates the App run. An interactive stale-response race was not
executed because browser checks are blocked.

App responses are checked for the expected schema/module/input and renderable
string fields, null scores, no children, no links and no pending checks. Errors
never display arbitrary server details or raw exception objects. App results
cannot start live rechecks or expansion. Null `risk_score` produces no meter.
Message/link/email/payment request construction remains unchanged and is covered
by the existing suite plus cross-tab App-field isolation assertions.

## Copy corrections

| Before | After |
|---|---|
| “It carries the official app's signature. Install apps from the Play Store all the same.” | “The supplied answers triggered no warning signs. This result applies only to those answers.” |
| “This app has strong signs of a fraud app.” | “The supplied answers have strong signs of an app-file scam.” |
| “Parts of this app are risky. Do not install it yet.” | “The supplied answers contain warning signs. Do not install the file.” |
| “A file check cannot tell what this app does once installed.” | “The local list cannot establish the identity of this app.” |
| “Reading the app details / Checking the app name and package / Looking for fake-app tricks” | Lookup: “Reading the lookup input / Checking the local list / Preparing the lookup result”. Questionnaire: “Reading the supplied answers / Checking the supplied answers / Preparing the questionnaire result”. |
| “The file is read on this device. It is never installed or run.” / not-built placeholder | **No file was analysed.**; answer/list-specific scope and upload-unavailable notice |

The official-signature claim is removed from App output and its old positive
expectation. B1a's complete questionnaire details note is retained verbatim:
“No file was analysed. This check uses only the supplied answers and optional
filename. It does not verify the app, package, manifest or certificate.” Lookup
retains its complete distinct backend limitation. The backend label “Can't
judge” is preserved as required; new explanatory copy uses no contractions.
No Hindi/Kannada strings were added. Existing translations are unchanged.

## Test commands and results

Root: `/Users/kiyo/scam-project`, except browser scripts run from `frontend/`.
Each command ran sequentially. Counts refer only to commands that exited 0.

| Command | Exit | Actual result |
|---|---:|---|
| `.venv/bin/python tests/w6b_checks.py gate --report reports/w6b_backend_a_v1.md` before edits | 0 | READY; acceptance complete, fingerprints and existing golden evidence current |
| `frontend/node_modules/.bin/vitest --help` (filtered to worker/parallel flags) | 0 | Installed Vitest 5.0.3 supports `--maxWorkers` and `--no-file-parallelism` |
| `npm --prefix frontend test -- --maxWorkers=1 --no-file-parallelism` baseline | 0 | 656 tests, 13 files |
| Same unit command, first implementation | 0 | 682 tests, 14 files |
| Same unit command, final implementation | 0 | **684 tests, 14 files**, +28 tests from baseline |
| `npm --prefix frontend run build` first and final | 0 each | TypeScript and Vite production build; final build log records the >500 kB chunk warning |
| `node e2e/axe.mjs` | 1 | `listen EPERM 127.0.0.1:4179`; no audits executed |
| `node e2e/contrast.mjs` | 1 | `listen EPERM 127.0.0.1:4177`; no pixel-contrast checks executed |
| `node e2e/tabs.mjs` (full script, no filter) | 1 | `listen EPERM 127.0.0.1:4183`; no checks executed |
| `SHIELD_APP_ARTIFACTS=/private/tmp/scam-shield-w6b-b2a-4t_i9j7m/screenshots node e2e/apps.mjs` | 1 | `listen EPERM 127.0.0.1:4183`; no App browser assertions or screenshots executed |
| `node --check frontend/e2e/axe.mjs`, `contrast.mjs`, `tabs.mjs`, `apps.mjs` (each full path) | 0 each | JavaScript syntax only, not browser behavior |
| Required Hallmark source/render command below | 1 | 16 inherited FAIL, 130 inherited REFLEX, 3 inherited WARN; render did not run |
| App-only Hallmark static command below | 0 | 0 FAIL, 0 REFLEX, 0 WARN across 2 files; source only |
| `.venv/bin/python /private/tmp/scam-shield-w6b-b2a-4t_i9j7m/scope_check.py` | 0 | Only allowlisted task changes; protected fingerprints and initial untracked files preserved |
| `.venv/bin/python tests/w6b_checks.py gate --report reports/w6b_backend_a_v1.md` after implementation/handoff and final report | 0 | READY, same backend acceptance fingerprints |
| `git diff --check` | 0 | No whitespace errors |
| `command -v lsof` before and after | 0 | `/usr/sbin/lsof` |
| Preview-port script below, before and after | 0 | Preview ports free |

The new 28 tests exercise request bodies, independent answers, unknown versus
unanswered, omission and code-point length bounds, all source/purpose values,
cross-tab isolation, synthetic backend verdicts, exact miss/navigation labels,
unavailable upload markup, no picker/message panel/null meter, full limitations,
progress and summary copy, fixed errors and malformed-response rejection.
No tests were loosened, skipped, deleted or xfailed to obtain a pass.

Logs are in `/private/tmp/scam-shield-w6b-b2a-4t_i9j7m/`:
`unit-final.log`, `build-final.log`, `axe.log`, `contrast.log`, `tabs.log`,
`apps.log`, `hallmark.log`, `hallmark-app-only.log`, `initial-status.txt`,
`initial-hashes.json` and `scope.json`.

## Browser/accessibility/visual evidence

**Actual rules exercised by axe: none.** Startup failed before a page or audit.
The extended script retains legacy contrast coverage and adds App audits using
`wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`, `wcag22aa` and `best-practice` tags,
with exercised rule IDs printed per completed audit. This authored coverage is
not an executed accessibility pass.

Authored App browser states: lookup, empty/ready questionnaire, both pending
modes, miss, Suspicious, Likely scam, no-warning, unknown-source limitation,
upload unavailable, fixed 422, unavailable and network error. The matrix targets
dark/light at 1440×1150 and 390×844 (56 App state captures). The focused script
also checks keyboard focus, native required controls, length errors, retained
drafts, exact requests, no auto-submit, no submitted-link fetch, no picker or
upload request, and no input persistence. Contrast and full tabs scripts were
extended rather than replaced or filtered. External browser origins are blocked
by the test contexts. These browser assertions remain unexecuted.

Screenshot destination:
`/private/tmp/scam-shield-w6b-b2a-4t_i9j7m/screenshots/`.
**Actual screenshots captured: zero; actual App visual states reviewed: zero.**
There is no screenshot manifest and no SMS screenshot passed off as App evidence.
Phone clipping, contrast, focus rendering, layout and interactive navigation are
therefore acceptance gaps. The exact miss and both destination button labels,
unavailable notice, no picker and no submit request for upload have unit/static
render evidence, not completed browser evidence.

## Hallmark scope, findings and limitations

Hallmark was used as an app-screen skill within the approved design. Picks:
existing shell/globe/themes/fonts/tokens preserved; separate mode controls and
visibly labelled source/purpose selects; optional filename below a hairline;
one primary action; sentence-case body type; 48px form controls, immediate
outline focus, reserved helper lines, formal fixed errors and reduced motion.
No theme deal, global scaffold replacement, external assets, paid comps,
promotional sections, nested decorative cards or invented trust indicators.
User constraints override URL-state, commit/stash and subagent defaults.

Required command, root:

```sh
node /Users/kiyo/.agents/skills/hallmark/scripts/sloplint.mjs frontend/src/components/AppBox.tsx frontend/src/lib/levels.ts frontend/src/styles.css frontend/src/styles/apps.css --scope app --render
```

Exit 1. All printed findings belong to unchanged `frontend/src/styles.css`:
16 Floor failures (transition-all/top, global stamp, hidden overflow/100vw,
disabled/focus styling, literal mask colours, tracked labels), 130 Reflex
findings (white surfaces, inherited spacing, hero accent/italics and mono
labels), 3 warnings (shared hover lift, pill radii, glass border/shadow).
The global stylesheet hash matches the baseline. These inherited Floor findings
are recorded, not waived, hidden or called resolved. No global redesign was
made to manufacture a clean whole-site result. App fields locally correct
border-only focus/disabled treatment; the new App files print no findings.

Focused command:

```sh
node /Users/kiyo/.agents/skills/hallmark/scripts/sloplint.mjs frontend/src/components/AppBox.tsx frontend/src/styles/apps.css --scope app
```

Exit 0, 0 FAIL / 0 REFLEX / 0 WARN across 2 files. The required command names
`levels.ts`, but the tool's reported 3-file total covers the TSX and two CSS
sources, not a separate plain-TypeScript render check. Summary wording is unit
tested.

Render message: `render tier not run: no HTML page to render; pass --url for a
running dev server`. A framework `--url` render was not attempted against an
unreachable preview or the SMS default. The installed Playwright fallback was
attempted but blocked by the same listener permissions. Render dependency
availability was not established; nothing was installed. No Hallmark render
pass is claimed. In-thread finish-review outcome: **recapture required**.

Inherited Reflex preservation waivers: 7b preserves the approved theme surfaces;
24b preserves shared shell spacing; 38ii/38iii preserve the approved hero;
64 preserves existing helper-label typography. WARN 11/F7/F24 retain the shared
lift, pill geometry and glass recipe. These are scope-preservation decisions,
not waivers of Floor failures or new App defects. Render-dependent gates and
Finish checks remain open. Records: `.hallmark/w6b-b2a-preflight.json` and
`.hallmark/w6b-b2a-review.md`.

## Mocked versus real integration

Five fixtures use synthetic inputs and actual outputs from the pure B1a App
engine: miss, suspicious delivery, AP11 KYC, no-warning and unknown source.
Fixture generation invoked only `lookup` / `questionnaire`, not models, golden
inference, backend pytest or the full API startup. Unit API tests mock `fetch`
and render the returned contract; they are frontend integration tests, not real
backend end-to-end tests. Browser fixtures are authored but did not execute.
No real browser-to-API integration ran. The existing B1a gate validates its
recorded backend evidence without rerunning it.

## Replaced obsolete assertions

| Existing assertion | Stronger B2a replacement and reason |
|---|---|
| `tabs.test.tsx` T2 app name/filename becomes result text | App result text is empty, preventing message evidence underlines |
| T5 APK extension/size picker validation | All three App destinations lack a file input/drop target, including complete answers; B2a removes selection entirely |
| T6 Name or link/App file, not-built line, picker accept string and file-read claim | Named working modes, separate required controls, answer-dependent submit and no-file-analysis statement |
| `check.test.tsx` X2 filename-only `text` alias / one answer can send `{kind:apk}` | Exact two-answer request with optional `file_name`; missing source blocks submission |
| `wording.test.tsx` Q1/Q3 signature and inspected-app summaries | Supplied-answer/local-list summaries, no signature claim; other-input expectations retained |
| Q4 generic App details/package/tricks progress | Local-list progress; separate questionnaire progress additionally covered in apps tests |
| `tabs.mjs` K5 App file control | Questionnaire mode in full keyboard/footer matrix |
| F20–F23 APK picker, refused extension/size and filename enables submit | No picker/Screenshot, drop refused, both answers required, no filename required or automatic request |
| F26 sample single `how=kyc` | Sample populates both `whatsapp` and `kyc`, without submission |
| F32–F33 App placeholder 501 | Exact lookup request, miss and both destinations, unavailable-upload/no-request assertion and retained lookup draft |
| Optional tabs screenshot App result manufactured by editing another tab's DOM | App screenshot now navigates through an actual mocked lookup; not executed in this sandbox |

Unused APK picker validator and its byte limit were removed with the picker.
Generic existing 501 client/error-panel tests remain for unavailable kinds.

## Servers, ports and cleanup

Before any preview attempt, `command -v lsof` succeeded and this exact check
exited 0. It also exited 0 after all attempts:

```sh
.venv/bin/python - <<'PY'
import subprocess
for port in (4177, 4179, 4183):
    result = subprocess.run(
        ["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 1 or result.stdout.strip() or result.stderr.strip():
        print(f"Port {port}: occupied or inspection failed")
        raise SystemExit(1)
print("Preview ports free")
PY
```

All four preview processes exited 1 at listener creation. No preview listener,
browser, backend server, additional port or persistent task process was started.
No process was killed; no unrelated listener was touched. Browser scripts now
also close a created preview if browser launch fails. `run.sh` was not used.

## Scope, initial worktree and deviations

Initial permitted-path status contained only untracked `.codex/config.toml` and
`codex skill.md`; their hashes are unchanged. No initial permitted tracked
modifications were found, including backend source. Baseline inspection and
scope comparison explicitly selected source/frontend/tests/docs/report paths;
they did not traverse `data/`. The existing B1a golden directory was left intact.
No B1b report was checked or required.

Task changes (23 files):

- Wiring: `frontend/src/App.tsx`, `api.ts`, `components/Home.tsx`,
  `components/AppBox.tsx`, `components/Checking.tsx`, `components/Result.tsx`,
  `components/VerdictPanel.tsx`, `lib/tabs.ts`, `lib/levels.ts`.
- Tests/fixtures/styles: `frontend/src/lib/apps.test.tsx`,
  `lib/__fixtures__/apps.json`, `lib/check.test.tsx`, `lib/tabs.test.tsx`,
  `lib/wording.test.tsx`, `styles/apps.css`.
- Browser scripts: `frontend/e2e/apps.mjs`, `axe.mjs`, `contrast.mjs`, `tabs.mjs`.
- Handoff: `docs/app_checks_v1.md` (frontend append only), this report,
  `.hallmark/w6b-b2a-preflight.json`, `.hallmark/w6b-b2a-review.md`.

Only allowlisted files changed relative to the initial hashes. Backend source,
Python tests, backend acceptance report, dependency/lock files, global styles
and protected instructions remain unchanged. No model/head/sender/rule/threshold
or default setting changed. No generated binaries are in the intended source
change set; Vite used its normal ignored build output.

Deviations/incomplete acceptance: sandbox EPERM blocks every browser check and
all screenshots; Hallmark render and visual review did not execute. Existing
global Hallmark findings remain outside scope. Build reports a large-chunk
warning. The current implementation instruction takes precedence over the
prompt-design-only role in `codex skill.md`; the cc-interpreter skill was read
for its coding-project context guidance, not used to replace the explicit
implementation task. No permission escalation, alternate permission settings,
install or backend rerun was attempted.

No App file picking, reading or uploading; no external requests made by this
task; no new application network imports, backend changes or upload dependency.
No private datasets or suspicious links were opened. No new analytics or
telemetry. Existing unrelated screenshot controls are unchanged.

Nothing committed, nothing pushed.
