# Lv3e-1 design: app bundles and disguised app files

Written by Claude (design role) on 2026-11-23, on top of Lv3d (`3a10029`). Codex builds from this file.

## 1. Problem

- The App file check accepts only a single `.apk`. Third-party download sites hand out bundles: `.xapk` (APKPure style: a ZIP holding the main APK, configuration splits, sometimes OBB data and a `manifest.json`) and `.apks` (split APK sets from installer apps and bundletool). Today these give Can't judge ("Could not read this file").
- Scammers rename app files so they look harmless: `invoice.pdf.apk`, or an APK renamed `.pdf`, `.jpg` or `.zip`. The upload box only lets the user pick `.apk`, so a renamed file cannot even be chosen, and the check never says "this document is really an app".
- Privacy constraint already in place: the frontend sends every file as `upload.apk` (`frontend/src/api.ts`, `uploadApk`), so the backend never sees the real file name. That stays.

## 2. Frontend

- The picker accepts any file (`accept` removed). Button text "Choose file". Help text: "An Android app file (.apk, .xapk or .apks), up to 100 MiB. Files with other names are checked by their contents."
- `validateApk` keeps the size and empty checks and drops the `.apk` name check.
- From the chosen file's name, the frontend derives two values and sends them in the existing `metadata` part; the name itself is never sent:
  - `declared_type`: the last extension, lower-cased, if it is in this list, else `other`: `apk`, `xapk`, `apks`, `zip`, `pdf`, `jpg`, `jpeg`, `png`, `webp`, `doc`, `docx`, `xls`, `xlsx`, `ppt`, `pptx`, `txt`, `mp3`, `mp4`. No extension gives `none`.
  - `double_extension`: true when the name ends in `.apk`, `.xapk` or `.apks` and the extension before it is one of the document, image or media types above (for example `invoice.pdf.apk`).
- Status line after choosing: "File selected. Ready to analyse." Formal copy, 14 px minimum, both themes; no layout or animation change.

## 3. API

- `POST /api/check?kind=apk` accepts the two new optional metadata keys (`declared_type`: one of the values above; `double_extension`: strict boolean). Unknown values are rejected with the existing fixed 422. The 4,096-byte metadata cap stays.
- JSON `kind="apk"` (answers only) rejects both keys, as for other upload-only fields.

## 4. Backend: what the file really is (by content)

Order, using the existing bounded ZIP reader:
1. **APK**: a ZIP with `AndroidManifest.xml` at the root. Analysed as today.
2. **Bundle**: a ZIP with no root manifest but with `.apk` entries at depth 0 or 1. Base selection, first rule that matches:
   - an entry named `base.apk`, `base-master.apk` or `splits/base-master.apk`;
   - a root `manifest.json` (at most 64 KiB, parsed as JSON with a depth cap of 8) whose `split_apks` list has an item with `"id": "base"` naming a file that exists;
   - exactly one `.apk` entry in the bundle.
   No match: Can't judge, "This bundle does not identify its main app file."
3. **Not an app**: anything else. Can't judge with the reason "This file is not an Android app, so the App file check cannot assess it." (replaces "Could not read this file..." only for readable non-app files; unreadable or over-budget files keep today's wording).

Bundle limits (new rows in the limits table):
| Bound | Value |
|---|---:|
| `.apk` entries in a bundle | 64 |
| Base APK size (decompressed) | 100 MiB, the upload cap |
| Bundle nesting | one level: the base APK is analysed as an APK only; APK entries inside it are never unwrapped |
| Decompressed bytes for unwrapping | counts against the bundle's 250 MiB archive cap |
| `manifest.json` | 64 KiB, JSON depth 8 |

The base APK is decompressed with `dex_strings.read_member` validation (CRC, local and central headers agree, ratio limit, actual-inflation check) and then passed to the existing `analyse_apk` with its own budgets. Split APKs are listed (count, and how many look like configuration splits by the `config.` name prefix), never decompressed or analysed in this slice. OBB or other data entries are counted.

## 5. Report

- Bundle: one neutral fact "App bundle": for example "XAPK bundle with 5 parts. The main app was checked; the other 4 parts (3 configuration splits, 1 data file) were listed but not checked." Coverage row `bundle` (internal): complete, or partial when the parts list was capped. No level change from being a bundle.
- Disguised file, from `declared_type` / `double_extension` against the content:
  - Content is an APK or bundle and `double_extension` is true: evidence `apps.disguised_name`, **Suspicious**. Title: "The file name imitates a document or image, but the file is an Android app." Detail: names like "invoice.pdf.apk" are a common way to make an app look harmless; this is a warning sign, not proof of harm.
  - Content is an APK or bundle and `declared_type` is a document, image or media type: the same evidence id and title with the detail naming the type ("The file was named as a PDF document."), **Suspicious**.
  - Content is an APK or bundle and `declared_type` is `zip`, `other` or `none`: evidence `apps.unexpected_name`, **Noted**: "The file name does not end in .apk, but the file is an Android app."
  - Content is not an app: no disguise evidence (the level is Can't judge anyway).
- Category mapping: `apps.disguised_name` maps to `phishing_impersonation`; `apps.unexpected_name` is supporting information. Update `threat_labels.py` and its mapping test.
- Only the type word appears in copy (for example "PDF document"), never any part of the file name.

## 6. Tests

Backend (synthetic archives built in test code):
1. XAPK with `manifest.json` naming the base; `.apks` with `base.apk`; bundletool-style `splits/base-master.apk`; single-APK bundle. Each gives the same findings as analysing the base APK directly, plus the bundle fact.
2. Bundle with no identifiable base gives Can't judge with the new reason; bundle with 65 APK entries is capped (partial) or refused as designed; nested bundle inside the base is not unwrapped.
3. Malformed `manifest.json` (invalid JSON, too deep, too large, base file missing) falls back to the next base rule or to Can't judge; never raises.
4. Zip-bomb style base entry over the ratio limit is refused; base over 100 MiB is refused.
5. A readable non-app ZIP and a non-ZIP file give the new "not an Android app" reason; an unreadable file keeps the old wording.
6. Disguise matrix: every `declared_type` value x {APK, bundle, not an app} plus `double_extension` true/false, with the expected evidence and level.
7. API: the new metadata keys are accepted with valid values, rejected with invalid ones, rejected on JSON `kind="apk"`; the multipart filename is still ignored.

Frontend (vitest): the picker has no `accept`; `validateApk` no longer rejects by name; `declared_type` and `double_extension` derivation for a table of names (`a.apk`, `a.pdf.apk`, `a.PDF`, `a.xapk`, `archive.zip`, `noext`, `x.tar.gz`), and the request never contains the file name.

## 7. Verification

- Focused backend and frontend tests by Codex; the owner runs the section 12 gate (both heads) and `node e2e/apps.mjs && node e2e/axe.mjs && node e2e/contrast.mjs` with the API running.
- Before/after Report capture for existing synthetic fixtures: only the not-an-app wording for readable non-app files may change; list every change.
- Owner files: unchanged level and reasons when uploaded with `declared_type = apk`.

## 8. Not in Lv3e-1

- No analysis of split APK contents, no `.apkm`, `.aab`, `.ipa` or `.mobileconfig`.
- The no-DEX verdict fix is Lv3e-2.

## 9. Decisions during the build (2026-11-23)

1. **Disguised bundle with no identifiable base.** A bundle (ZIP with `.apk` entries) named as a document, image or media type, or with a double extension, whose main app cannot be identified: level **Suspicious** from `apps.disguised_name`, plus a neutral reason "This bundle does not identify its main app file, so the app itself was not checked." The disguise is evidence on its own. A bundle without a base that only has `apps.unexpected_name` (Noted) stays **Can't judge** with the same neutral reason, because a Noted finding does not raise the level.
2. **Hash lookup on a bundle.** When the user ticks the existing VirusTotal opt-in for a bundle, only the SHA-256 of the uploaded file (the bundle) is looked up, matching the consent text "Only the file SHA-256". The extracted base APK's hash is never sent. Without the opt-in, no request is made. "Not found" is never shown as reassurance (unchanged).
