# App checks v1 — W6b B1a backend contract

These independent offline checks use `POST /api/check` and Report schema `"6"`,
`module="apps"`, `details.kind="app"`. No file bytes are accepted or analysed.
There is no dependency on upload support, APK libraries or parsing workers.

| Request | Required fields | Optional fields | Result |
|---|---|---|---|
| `kind="app"` | `text`: nonblank string, at most 512 characters | none of the questionnaire fields | Empty-catalog lookup: `cant_judge`, exact reason and catalog fact `Not in our list yet` |
| `kind="apk"` | `delivery_source`, `context` | `file_name`: string, at most 255 characters; legacy `text` filename alias with the same bound | Verdict based only on supplied answers and optional filename; `input="apk"` does not mean an APK was analysed |
| `kind="qr"` | — | — | 501, unchanged |

App-only fields are typed literals or strict bounded strings. `delivery_source`
is one of `play_store`, `message`, `whatsapp`, `external_link`, `website`,
`unknown`. `context` retains the frontend values: `invite`, `bill`, `kyc`,
`parcel`, `reward`, `job`, `other`, `website`, `unknown`. Delivery describes
the route; context describes the claimed purpose. Choosing `website` as context
does not establish the delivery source. Both answers are required even when the
explicit answer is `unknown`. A filename alone is insufficient.

New fields are rejected on non-App requests, and questionnaire fields are
rejected on lookup. Explicit null counts as an invalid supplied new field.
If both filename fields are supplied, they must agree exactly. No name,
filename, submitted link or answer is echoed in errors. New-field/type errors
return 422 with `Check the App fields and complete both questionnaire answers.`
Missing/blank/overlong lookup text returns 422 with
`Enter an app name, package name or Play Store link (at most 512 characters).`
Unrelated message/link fields and absent-field behavior remain unchanged.

## Questionnaire decision table

Rules raise the result; all applicable evidence is retained. Strongest first:

| Condition in supplied answers | Evidence ID | Verdict |
|---|---|---|
| Context `invite`, `bill`, `kyc`, `parcel` or `reward`, for any source | `apps.ap11_context` | `likely_scam` |
| Source `message`, `whatsapp` or `external_link`, for any context | `apps.delivery` | at least `suspicious` |
| Optional filename contains an AP11 whole token | `apps.ap11_filename` | at least `suspicious` |
| Source `unknown` | `apps.source_unknown` | informational; no independent escalation |
| Complete answers and no condition above raises the verdict | `apps.answers_only` | `no_warning_signs` |
| Missing/invalid required answer | — | fixed 422 validation response; no verdict |

AP11 filename tokens: invite, invitation, wedding, shaadi, card, bill, challan,
rto, kyc, courier, parcel, delivery, reward, points, cashback, refund, pmkisan,
aadhaar. Drop the final extension, split on nonletters/nondigits, camelCase,
acronym-to-word and letter/digit boundaries, and lowercase whole tokens.
`Billing` does not match `bill`; `Cardiology` does not match `card`.
Unicode letters remain part of a token; Unicode case transitions and digit
boundaries follow the same rule. Directory components are discarded first.

No-warning copy: `The supplied answers triggered no warning signs. This result
applies only to those answers.` Unknown-source copy: `The delivery source is
unknown. Neither the source nor the app has been verified.` Every questionnaire
report includes: `No file was analysed. This check uses only the supplied answers
and optional filename. It does not verify the app, package, manifest or certificate.`
Submitted values never become claims about observed app capabilities. Reports
have no model probability, risk meter, submitted link, children or pending checks.

## Lookup and frontend handoff

Names, dotted package names, `https://play.google.com/store/apps/details?id=...`
(also `http://` and schemeless `play.google.com/...`), and
`market://details?id=...` are parsed as strings only. Other link-shaped strings
also fail closed. No link is fetched or expanded. Catalog v1 is an empty,
versioned local file. Nonempty or malformed catalogs fail closed as unavailable;
there are no catalog trust claims or whitelist exemptions in this release.

The exact lookup-miss copy is `Not in our list yet`. B2a should offer two
internal navigation targets: `questionnaire` (Questionnaire) and `upload`
(Upload). These are UI destinations, never submitted or extracted URLs. Upload
may initially show `Upload analysis is not available yet.` These targets are
documented here, not added as new Report fields. Frontend transmission and
rendering are B2a work; no frontend code changes belong to B1a.

B2a checks backend acceptance without loading models or rerunning suites:

```sh
.venv/bin/python tests/w6b_checks.py gate --report reports/w6b_backend_a_v1.md
```

The gate requires recorded passing focused suites and executed zero-difference
comparisons on both heads, intact golden artifacts, and current backend/test
fingerprints. Documentation-only edits do not invalidate these fingerprints.

## W6b B2a frontend handoff (2026-11-06)

Frontend implementation is present; acceptance is **blocked by browser/visual
validation** in this sandbox. See `reports/w6b_frontend_a_v1.md` for commands,
counts and limitations. No backend contract or acceptance record was changed.

The App tab offers “Look up an app” and “How did you get it?”. Lookup sends
only `kind=app` and bounded nonblank `text`. The questionnaire sends `kind=apk`,
both required answers as `delivery_source` and `context`, and an optional
`file_name` (omitted when blank). Explicit `unknown` differs from unanswered.
The synthetic WhatsApp sample fills source `whatsapp` and purpose `kyc`,
without submitting. Inputs remain in memory only.

A catalog miss preserves “Not in our list yet” and offers internal buttons
“Answer the questionnaire” and “Upload the file”. Upload opens only
“Upload analysis is not available yet.”, with a way back and a questionnaire
action. There is no App picker, file reader, upload request or parser dependency.
App results preserve schema "6", backend verdicts and full limitations. They
state “No file was analysed.” and display neither signature claims, a null-score
meter, a message-underlining panel nor link expansion controls.

## Static upload extension (2026-11-07)

The answer-only and lookup descriptions above remain the B1a/B2a history.
The backend now also accepts bounded multipart APK uploads at the same check
endpoint, and JSON questionnaires accept optional `loan_access`. See
[Static APK backend contract](apk_checks.md) for transport, list formats,
supported signals, limits and verification scope. Report schema stays `6`.
The frontend upload placeholder remains unchanged.
