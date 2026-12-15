# Email-lite and pasted headers (W7 / W13)

The existing Email disclosure collects From, display name, Reply-To, attachment names and pasted headers. `requestOf` previously sent subject/body only; metadata is now sent separately. The JSON dispatcher joins those with a blank line and calls the message router; the existing schema 6 details panel and email advice render the result.

| Rule | Trigger and floor | Reason (metadata values are never echoed) | ET |
|---|---|---|---|
| EM1 | Subject/body use the existing message pipeline | Existing reasons | 37–39, 46 |
| EM2 | Brand or government name in Display name and approved free-mail From. Suspicious | Says it is from {brand}, but it was sent from a free {provider} address. | 01–05, EM2 half of 15 |
| EM3 | Display name contains an address different from From, or a domain with a different registered domain. Suspicious | The sender name shows a different address from the From address. | 06–08 |
| EM4 | R3 From homograph, using local brand and top-site labels. Likely scam | The sender address uses look-alike letters to imitate another domain. | 09 |
| EM4b | R4 or R10 From look-alike with existing ownership exceptions. Suspicious | The sender address uses the name {known brand}, but the domain is not listed as its own. | 10–13 |
| EM5 | Different registered Reply-To domain, outside the claimed brand's owned domains. Suspicious if a brand is claimed, otherwise neutral | Replies would go to a different domain from the From address. | 14–17 |
| EM6 | Topmost DMARC fail. Suspicious generally and Likely scam for brand-owned From or EM4 (unchanged in this follow-up) | The pasted sender checks report a DMARC failure. / The pasted sender checks report a DMARC failure for a brand address or imitation. | 18–21 |
| EM7 | Topmost SPF fail or softfail, no DKIM pass and no DMARC result. Suspicious with brand claim, otherwise neutral | The pasted sender checks report an SPF failure and no passing DKIM result. | 22–24 |
| EM8 | Topmost SPF, DKIM and DMARC pass, with DKIM's signing domain aligned to From. Display only | The pasted sender checks report SPF, DKIM and DMARC passes with aligned DKIM. | 25–26 |
| EM9 | Last extension .apk, case insensitive. Likely scam | An Android app file (.apk) is listed as an attachment. | 27–28, 36 |
| EM10 | Last extension .html, .htm, .zip, .iso or .exe. Suspicious | An attachment has the {extension} extension. This type can carry a fake login page or malware. | 29–35 |
| EM11 | Another extension before a final EM9/EM10 extension. One extra reason at the existing floor | An attachment name uses more than one extension and may hide its real type. | 35–36 |

ET19 resolves EM6's non-brand ambiguity in favor of the explicit Suspicious result. EM5 compares registered domains and brand ownership. The old footnote mentioning free mail is inconsistent with the EM5 trigger, so EM5 does not consult that list. EM12 and ET41–43 are outside scope.

## Request and privacy

Email-only optional fields: strict UTF-8 strings `from_address`, `reply_to` (320 bytes each), `display_name` (256 bytes), `headers` (65,536 bytes, exactly 64 KiB), plus a strict JSON array `attachment_names` (at most 10 names, 255 bytes each). Aggregate field content max 67,584 UTF-8 bytes. Names are basenames only. Reject control characters in one-line fields and invalid UTF-8 with fixed 422 text. Existing 20,000-character combined subject/body limit applies. Empty optional fields in the form are omitted. Runtime validation stays on the server as well as the frontend.

HeaderParser with policy.default sees only the block before the first blank line. Folded lines are unfolded. A structurally unreadable block yields a fixed fact. When a readable pasted block is present, its From, display name and Reply-To replace manual values, including when missing. Duplicate, malformed, group and multi-mailbox addresses are treated as unavailable; no guessed combination. An unreadable pasted block does not fall back to conflicting manual inputs. Only the first Authentication-Results is considered. Parse result clauses and their property tokens outside comments and quotes. Duplicate SPF or DMARC results are ambiguous for that method. Multiple DKIM signatures are allowed, and an aligned passing signature is sufficient for the DKIM part of EM8. If From is missing, DMARC header.from may supply the domain only when From was absent, not malformed. DMARC failure does not verify forgery; all pasted results are unverified, and a pass never overrides any evidence. DKIM organizational-domain alignment uses the local suffix snapshot.

Metadata remains in memory and stays outside model inputs, link extraction, logs, evidence quotes and message offsets. Display generic descriptions plus vetted brand names and fixed extensions. This intentionally differs from the older reason templates that echo addresses, header domains or filenames or assert authenticity. Attachments are names only. Existing body-link checks remain unchanged. Headers are not parsed as MIME.

## Integration, baseline and verification

Allowed production edits: new `src/shield/email/`, email dispatch and validation in `api/main.py`, isolated calls in core/router, hard-risk and report mapping, and existing frontend request, optional fields and result wiring. Add floors after investment and before positives. Warning-bearing hits block positives, advisory softening and registered-sender softening. A Likely scam email rule also survives the text-only language cap. Neutral facts and EM8 never count as hard risk or lower a result. `email=None` does not add keys or alter a report. Use existing details and advisory output.

Run explicit API, contract, demo, sample, language and tricky tests on both heads. Capture complete deterministic Reports during those existing contract and demo calls, for both advisory-cap modes, excluding only `meta.ms`. Tricky rows already occur in the contract input set. Compare by case ID without additional validation scoring. Keep both locked sample fixtures and all golden files frozen. Synthetic ET cases use genuine-format and scam-format examples, both-head integration, stub scores where needed to isolate floors, no-network/error-redaction checks, and mocked browser coverage. ET40, 44 and 45 cover parser limits, body requirement and privacy. No dataset validation, full suite, browser execution, or real Indian email accuracy claim.

## D29.13 approved 2026-11-16

EM2 is enabled with the owner-approved 2026-11-16 built-in, non-exhaustive list of 29 provider domains. Matching uses the case-insensitive registered domain, including its subdomains. It requires a bank, government or known-brand claim in the display name. Business domains and look-alike free-mail domains are not covered by EM2; other existing rules are unchanged.

`aol.com`, `fastmail.com`, `gmail.com`, `gmx.com`, `gmx.net`, `googlemail.com`, `hotmail.co.in`, `hotmail.com`, `icloud.com`, `live.com`, `live.in`, `mail.com`, `me.com`, `msn.com`, `outlook.com`, `outlook.in`, `pm.me`, `proton.me`, `protonmail.com`, `rediffmail.com`, `tuta.com`, `tutanota.com`, `yahoo.co.in`, `yahoo.com`, `yahoo.in`, `yandex.com`, `ymail.com`, `zoho.com`, `zohomail.in`

The frozen chip is still body-only. A separate request adds the approved display name, sender and HTML attachment to its unchanged text; both EM2 and EM10 must appear and its verdict remains Likely scam. No other rule, including EM6, was changed in this follow-up.

Expected-outcome labels are declared before execution in tests/test_email.py: 26 scam-format and 14 genuine-format metadata cases (the original 36 plus four own-domain PDF/image cases). ET25/26 describe authentication metadata here; separate integration tests pair them with scam bodies. Genuine passes require no floor and no raised verdict; scam passes require an email warning floor and Suspicious or higher. These are constructed policy checks, not real-world accuracy estimates.

## Follow-up verification (2026-11-16)

`.venv/bin/python tests/golden/run.py --head both` exited 0: 164 focused tests passed on default (149.19 s) and 164 on baseline (77.98 s), zero skips. Each head matched all 775 pre-email Report hashes. The 40 predeclared cases produced 0/14 genuine false positives and 0/26 scam misses on both heads. Warning fires: EM2 6, EM3 2, EM4 1, EM4b 4, EM5 2, EM6 4, EM7 1, EM9 3, EM10 6, EM11 2; EM8 is a display-only fact, not a warning. Genuine-format metadata with the minimal body remained Can't judge, unchanged from the same text without metadata. No cases or policy were tuned after measurement.

The separate frozen-text tax-refund request plus owner-specified metadata stayed Likely scam on both heads, showing the EM2 provider/brand reason and the .html attachment reason. The actual frozen chip remains body-only and its fixtures/tests remain unchanged.

Existing email assertions changed only where EM2 adds a hit: ET01–04, ET06 and ET15; ET04's body integration now expects EM2 as well as the existing OTP evidence; the minimal metadata demonstration now requires both EM2 and EM10 reasons. The original 36 input payloads remain unchanged. Four genuine cases and 36 provider/negative-boundary parameterizations were added, plus the frozen-text demonstration and the outcome-report test. The first outcome-report run failed because Counter was given evidence dictionaries rather than their keys; only that counting bug was fixed, without altering the cases or rules. The first sandbox launch was blocked by the outer sandbox; the authorized retry used the same OS-level network/protected-file denial.

Frontend: the five focused Vitest files passed (93 tests); `npm run typecheck` and `npm run build` exited 0. Vite retained its large-chunk warning. No browser suite or full pytest suite ran. Browser commands from frontend/: `node e2e/tabs.mjs`, `node e2e/axe.mjs`, `node e2e/contrast.mjs`, `node e2e/overlap.mjs`, `node e2e/ocr-unreadable.mjs`. All use mocked API responses and their own preview servers; none needs API :8000 or dev server :5173.
