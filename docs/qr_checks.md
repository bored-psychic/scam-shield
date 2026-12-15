# Payments QR checker

Implemented 2026-11-10. Payments now offers **UPI ID or payment request**, **QR code**, and the existing payment-screenshot guidance.

## Supported content

- UPI payment codes without an amount: decoded address, QR name, currency and note; amount says **No amount specified**.
- UPI payment codes with an amount: the same details plus the encoded amount and transaction reference.
- HTTP/HTTPS website codes: the existing offline Link assessment and destination domain. No website, redirect or shortener is requested. There is no automatic live re-check or payment-app launch.

Names written inside a QR are not registered names. Recipient ownership, account-holding bank, payment receipt, and legitimacy are not verified. Ordinary payment metadata does not itself raise a scam warning. Unsupported formats, malformed fields and unreadable images receive explicit explanations. Bharat QR/EMVCo, contact cards, Wi-Fi credentials, and unsupported UPI operations are not interpreted.

Pasted `upi://` payment URIs use the same strict parser. A successful payment decode uses `Report.input = qr`. The result displays decoded fields instead of echoing the raw URI. Long digit sequences in payment fields are masked. Legacy unavailable verification fields remain in the report for compatibility.

## API and privacy

`POST /api/qr`: one multipart field `image`, PNG/JPEG/WEBP, at most 8 MiB and 12,000,000 pixels. Animated images are refused. The response is `{schema_version: "6", codes: [{kind, report}], coverage, message}`. `kind` is `upi`, `website`, or `unsupported`; each `report` uses the existing v6 contract. At most eight detected codes are assessed; additional codes set coverage to `partial`. Coverage describes the detected-code limit, not a guarantee that all visible or damaged codes were decoded.

Images and decoded payloads are held in memory, transported to the decoder through pipes, and never logged or written to a temporary image. Filenames are not submitted by the UI. Binary or unsupported payloads are not echoed. Processing is local when the API is run on this Mac; hosting the API elsewhere would send uploads to that server.

The standalone ZXing-C++ worker has a three-second wall-clock deadline and a parent RSS watchdog at 768 MiB. The watchdog samples process RSS and terminates an over-limit worker; it is not an instantaneous OS allocation cap. Two concurrent workers are allowed. Platforms without supported memory inspection refuse the check. This process separation and the Python audit tests do not constitute an OS sandbox or prove the absence of native-library effects.

The browser supports file selection, image-only paste, and drop. Cancel aborts the client request and suppresses stale responses; server processing remains bounded by its deadline. Switching modes unmounts the QR reader and clears its image/result state. Payment-proof guidance continues to request no image.

## Dependencies and checks

`zxing-cpp==3.0.0` is pinned in `pyproject.toml` and the environment freeze; Pillow is reused. No ML training or paid service is required.

Backend: explicitly select `tests/test_qr.py`, `tests/test_payments.py`, and `tests/test_api.py`; run once with the normal text head and once with `SHIELD_TEXT_HEAD=baseline`. Never run the protected real-message evaluator.

Frontend: `npm test`, `npm run build`. `node e2e/qr.mjs` runs against a local API on port 8000, generates synthetic fixtures in memory, and checks QR upload/paste/drop, all three paths, unsupported codes, mobile/desktop layouts, keyboard operation, accessibility, and absence of browser network requests beyond the local preview.

## Final verification (2026-11-10)

- Selected QR/payment/API tests: **95 passed** with the default text head and **95 passed** with `SHIELD_TEXT_HEAD=baseline`, both exit 0.
- Frontend: **776 passed**, 17 files; production typecheck/build passed. The pre-existing bundle-size warning remains.
- Real local API browser matrix: **24 passed**, six cases × two themes × 390/1440 widths, including keyboard selection, image upload/paste/drop, multiple-code output, unsupported/blank images, no clickable decoded URLs, no background live requests, no horizontal overflow, and zero WCAG A/AA axe violations across the payment card.
- Corrected issues discovered during verification: raw pasted URI echo bypassing masked fields; QR button opacity transition briefly reducing enabled-state contrast; per-code website-analysis failure discarding other results; long monetary amounts being mistaken for phone-like identifiers. Existing identity/provenance checks were retained while obsolete unparsed-URI expectations were replaced with decoded-field assertions.
- Verification uses synthetic content only. No real recipient identity or transaction was verified. No suspicious destination was visited.
