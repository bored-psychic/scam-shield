D1-D18 are all decided (2026-10-28) and `docs/ARCHITECTURE.md` was updated once to match; from now on this log is the source of truth and the architecture document changes only when a decision here changes the design.

# Decision log

| ID | Decision | Date | Detail file |
|---|---|---|---|
| D1 | Run locally (Mac + LAN, use a phone hotspot for demos/study); Hugging Face Spaces (Docker) later | 2026-10-10 | - |
| D2 | Live checks on: RDAP + local blocklists; Safe Browsing only with a key; crt.sh fallback only | 2026-10-10 | - |
| D3 | Shortener expansion only on button press | 2026-10-10 | - |
| D4 | No % shown; 4-zone meter that can never contradict the verdict; "Why this score" + "Website details" panels; exact score in Details | 2026-10-10 | - |
| D5 | Two targets: Likely scam <= 1%, Suspicious+ <= 5% of hard-legit, counted per independent template, on the final verdict; recall floor 0.90 for Suspicious; ship gate 10%; Can't-judge <= 10% on hard-legit; language cap (text model alone max Suspicious in hi/kn/Hinglish until >= 150 real-dev templates in that language). Design targets until real-dev exists. D7 target: 400+ independent English hard-legit templates, ~150 per language | 2026-10-10 | [D5_operating_point.md](D5_operating_point.md) |
| D5b | Brand promos separated as promo_gray (not scam, not benign); relabel in splits-v2 | 2026-10-10 | [D5_operating_point.md](D5_operating_point.md) |
| D5c | Dispute button stores nothing by default; opt-in study/volunteer mode saves masked text + verdict + user label locally | 2026-10-10 | [D5_operating_point.md](D5_operating_point.md) |
| G1 | Gambling: a domain in the `gambling_spam` class (or the gambling lookup) gives the verdict **Suspicious** with its own reason (gambling / betting promotion), never "scam". Tranco popularity never lowers it. Built 2026-10-17 (`src/shield/links/gambling.py`); platform roots match only at host level. Top-10k review 2026-10-17: 8 hosting roots host-level only, 13 non-gambling (ISPs, CDNs, onelink.me, okta.com, media, 4 sports-score sites) exempt; 96 operators stay flagged (`GAMBLING_PLATFORM_ROOTS`, `GAMBLING_NOT_GAMBLING` in `gambling.py`). 150m.com added to hosting roots 2026-10-17 | 2026-10-10 | - |
| D9 | Frontend: React + Vite + Tailwind + Motion; FastAPI serves the `Report` contract as JSON; Gradio is retired once the new UI reaches parity (**done 2026-10-28**: `src/app.py` deleted, Gradio removed from `requirements.txt` and `pyproject.toml`). Replaces the HTMX + Jinja plan in ARCHITECTURE §3. All assets bundled or self-hosted (no CDN or Google Fonts at runtime) | 2026-10-17 | [design/README.md](../design/README.md) |
| V1 | Visual direction: dark stage with a dotted 3D globe (India highlighted with its official outline), transparent glass panels, bento result layout, radar meter with labelled blips (meter option 8b). Keeps D4: no percentage, meter never contradicts the verdict, grey Can't judge. Approved prototype: `docs/design/prototype-globe.html` | 2026-10-17 | [design/README.md](../design/README.md) |
| G2 | Globe animation is a simulation weighted by real published rankings (World Cybercrime Index 2024; Cloudflare DDoS report Q4 2025), always labelled "not live". Live data via the Cloudflare Radar API (backend, token, non-commercial licence) is a later option | 2026-10-17 | [design/README.md](../design/README.md) |
| R2 | PIN-to-receive rule (receiving money never needs a PIN) forces >= Suspicious: a UPI PIN / MPIN asked for (enter, type, put, give, share, approve ...) near a receive-money cue (receive, get the refund, cashback, collect request ...) is a red flag like the OTP / PIN / CVV rule; `rules.pin_to_receive`, evidence `rule.pin_to_receive`; Report schema unchanged | 2026-10-17 | - |
| D19 | Screenshot input = local Tesseract OCR through stdin / stdout (**Tesseract 5.5.3**, Leptonica 1.87.0; languages `eng+hin+kan`, `--psm 6`; `brew install tesseract tesseract-lang`); the user confirms the text before analysis; the image is never stored or sent anywhere. `POST /api/ocr` (multipart field `image`; PNG / JPEG / WEBP by magic bytes, <= 8 MB, <= 6000 px) -> `{text, lines, dropped, ms}`, read in memory by `shield/ocr/reader.py` (Pillow: EXIF, grayscale, invert if dark, no upscaling (x1 measured better than x2); no temp file, no pytesseract) and `shield/api/upload.py` (a hard-capped in-memory multipart reader, because Starlette spills uploads over 1 MB to a temp file); the text goes back to the page, which posts the user-checked text to the unchanged `/api/analyse`; Report schema "2" unchanged. Known limit: the rupee sign is mostly misread or dropped (BUGS.md), so the UI must tell the user to check amounts. Part B = the UI | 2026-10-17 | - |
| D19b | Two narrow OCR link repairs in `shield.ocr.reader.repair_links`, next to the existing `https:/Awww.` one (2026-10-17). **(1) Spaced colon:** `https :/Awww.bet365.com/` and `http : /Aexample.in/x` become scheme + `://`. Only when a space sits next to the colon, a `www.` or a lower-case host (a dot, an alphabetic ending) follows at once, and the single stray character is one Tesseract draws for a slash (`A ( [ | ! \`); a capitalised host such as `https :/Example.in` therefore keeps its `E`. It stays narrow because the unspaced `https:/sbi.top/x` is still left alone (one slash and a host cannot be told from a misread inside a name), and a bare `https :/A` or `ratio 3 :/A` is never rewritten. **(2) Space after a dot inside a host:** `https://t. jio/TIOCPN/x` becomes `https://t.jio/TIOCPN/x`. Only inside a token that already starts with `scheme://`, only when 2-24 lower-case letters (dotted names allowed) follow the space and then `/` or the end of the token; and, added beyond the first spec, without a `/` only when the part before the space is a single label (`https://t.`, `https://www.`), so a sentence-final link followed by a lower-case word (`https://ok.com. then pay`) is not glued into `ok.com.then`. Both stay narrow for the same reason as the first repair: a wrong-but-plausible host is worse than a visibly broken one, because the user checks the OCR text and a silent edit of a host would hide the error. **Not repaired** (seen on 16 re-encodings of the real Jio screenshot x 2 Tesseract builds x 2 language sets, 14 of 64 reads of the final code, and in `reports/ocr_sweep.md`): the dot read as a space (`t jio`), `t.` read as `1,`, the colon dropped (`https//`) or read as `t` (`httpst//`), `w` read as `v` (`Avww`), a space after the first slash of the path, and a link wrapped over two lines; earlier runs also gave `https‘//` and `htt ps://`. In each a repair would guess a host or a path. Tests: `tests/test_ocr.py` O10 | 2026-10-17 | - |
| D20 | **Applied 2026-10-21 at splits-v2** (train only; Hindi 581 rows in; 15 rows excluded: the 4 known-bad + 11 from `reports/translation_suspects.md`; `reports/splits_v2.md`). Hindi machine translations: BORDERLINE vs the 90% gate (Q1 91.5% on the 50/50 sheet, ≈88% re-weighted to the 15%-scam pool, CI ±12). Failures concentrate on benign OTP/bank alerts. Accepted as TRAINING augmentation only, conditional on dropping the 4 known-bad rows (docs/spotcheck/exclude_v1.txt) and on the D21 digit/URL check. The brand check is report-only. Not evidence of real-Hindi performance (≈27% re-weighted judged too formal). Any Hindi metric labelled 'translated'. MuRIL/splits-v2 still gated on the Kannada spot-check. | 2026-10-17 (reworded 2026-10-18) | [spotcheck_hi.md](../../reports/spotcheck_hi.md), [exclude_v1.txt](../spotcheck/exclude_v1.txt) |
| D22 | **Built (user request); tightening B (fear-cue families + plain passwords as hard-risk) accepted and built, tightening A rejected, 2026-10-18. UI input removed (product decision, 2026-10-18); backend kept dormant for future screenshot sender extraction.** The sender as a signal. An optional "Sender" input is classified as a TRAI DLT header with or without its P / S / T / G type letter (`dlt`), the 6-character header alone (`dlt_bare`), an Indian mobile number, or other (`shield.messages.sender.parse_sender`). A rule layer runs after the existing pipeline (`shield.core.sender_rule`): a promotional header (P) with no hard-risk signal gives the new level **Promotional**; any other registered header with no hard-risk signal caps the level at Suspicious; a hard-risk signal blocks all softening and adds a "registered IDs can still be misused" reason; a mobile number adds a reason at Suspicious and above and never changes the level. A header is a hint, not proof. Models, thresholds, data and splits are unchanged; Report schema "3" (`sender` block, level `promotional`); with no sender the Report is unchanged except `"sender": null`. Decision table, evidence and limits: section below | 2026-10-18 | [D22 section below](#d22-the-sender-as-a-signal) |
| D23 | **Built 2026-10-18 (user-approved design + answers).** Safe link checks: each link's background, never its content. Offline: verified .brand TLDs and `.bank.in` (P1), `.gov.in` / `.nic.in` (display), Indian brand lookalikes, IDN homographs, raw IPs, OpenPhish + URLhaus, Tranco, high-abuse TLDs (display). Live, domain only, through `shield/core/net.py` (allowlist, https, no redirects, <= 2 s per call, <= 4 s per message): RDAP, Cloudflare DoH + offline ASN, crt.sh only without an RDAP date, Safe Browsing v5 hash prefixes only with a key, shortener expansion on a button press (implements D2, D3, D4; settles D12, D14, D16 for links). Red flags R1-R9 only raise (R1-R3, R9 -> Likely scam; R4-R8 -> Suspicious); positives P1 / P2 only without a hard-risk signal (P1 caps the message at Suspicious). Report schema "4". Jio promo Likely scam -> Suspicious; demo set unchanged | 2026-10-18 | [D23_link_checks.md](D23_link_checks.md) |
| D24 | **Built 2026-10-18 (user request).** Risk score 0-100 as a warning-sign meter, not a probability (implements the green-to-red meter of D4), plus a calm "Lowered from..." line when a brand-owned link (P1) actually lowers the verdict. `Report.risk_score` (int, inside the band of the FINAL level: No warning signs / Promotional 0-29, Suspicious 30-69, Likely scam 70-100; null for Can't judge): the text score mapped piecewise-linearly through (0 -> 0, Suspicious cut-off 0.423 -> 30, Likely cut-off 0.656 -> 70, 1 -> 100) (TF-IDF head; since D27 the MuRIL head maps in log-odds with its own cut-offs and val-percentile ends), rounded half up, then clamped into the band. `Report.lowered` ({from_level, text}). Report schema "5". No level, threshold, model, data or split changed (0 level differences on 363 contract inputs + 14 demo messages). Also: What to do is a numbered list (no tick boxes); type scale, self-hosted display font behind one `--display` variable, Noto Sans Devanagari / Kannada for Hindi / Kannada text; text colours lifted to WCAG AA | 2026-10-18 | [D24 section below](#d24-risk-score-meter-lowered-from-line-typography) |
| D21 | **ACCEPTED (digit/URL only); APPLIED 2026-10-21 at splits-v2** (`build_text.py`; links = `protect.py`'s url pattern plus every link `textprep` finds, verbatim, because `protect.py`'s TLD list missed `klr.pw`; dropped 1 Hindi + 1 Kannada row; translations are train-only, so no dev / test question remains; `reports/splits_v2.md`). Preservation check for translated rows. **Digit and URL clauses = a training-only drop rule:** a translated row is left out of training if a digit run or a URL of its English parent is missing from the translation (applied when translated rows are ingested at the splits-v2 rebuild; whether dev follows train is decided then; test-split translated rows stay as built). **The brand/sender clause is NOT a drop rule:** it becomes a report from a curated brand list; no list exists yet (future work), so no brand check runs until one does. Why: measured, the digit and URL clauses flag 0 train/dev rows and 1 parent (2 rows, 1 Hindi + 1 Kannada, no split yet): an OTP code cut in two by `protect.py`'s time pattern (BUGS.md); the brand clause drops 41-60% of train/dev rows and 58-84% of the no-split benign pool, flags 43-67% of rows the reviewer judged fine, and catches 1 of the 4 known-bad rows (default) or 3 of 4 (strictest), mostly for the wrong token | 2026-10-18 | [D21_preservation_filter.md](D21_preservation_filter.md) |
| D26 | **Applied 2026-10-21 at splits-v2** (train only; Kannada 561 rows in; 7 rows excluded: the 3 listed + 4 Licious mistranslations; `reports/splits_v2.md`). Kannada machine translations: ACCEPTED on the same terms as Hindi in D20: **training augmentation only**, never counted as real data, never added to val or test, any Kannada metric labelled 'translated'. Spot-check (`reports/spotcheck_kn.md`, export `docs/spotcheck/kn_friend_v1.txt`): 47 of 50 rows answered (24 scam, 23 benign; kn01-kn03 not answered), Q1 meaning 47/47 and Q2 label 47/47 as marked (Wilson 95% CI 92.4% to 100%), formal 0/47; pool-weighted to the 15.0%-scam pool 100%; if kn22 is counted as an n on Q1 because of its note, 46/47 = 97.9% on the sheet and about 99.4% pool-weighted, still above the 90% gate. One note, kn22 (`p00696`): "Salary is 23,00/month" became "salary 23,00 months", the "per" is lost. Sibling check: 10 kept Kannada rows state a pay rate, 7 keep the "per", 3 lose it: kn22 and two slash-rate rows not on the sheet (`p00720` "/month", `p00719` "/day", found by my check, not by the reviewer). All three (frozen train rows, scam) are left out of TRAINING at the splits-v2 rebuild (`docs/spotcheck/exclude_kn_v1.txt`, not applied): Kannada augmentation set 587 -> 584 rows (scam 88 -> 85, benign 499 unchanged). Also conditional on the D21 digit/URL check. No translated text was edited by hand. Caveats: one reviewer, 47-row sample (8.0% of 587; 540 rows unchecked); 47 of 47 identical marks with no formal flag, against 4 failures and 18 formal flags on the Hindi sheet, so the 100% is an upper estimate (defects exist in unreviewed rows, e.g. `p00174` "Licious" -> "poisonous"); the benign translations are bank/OTP alerts and the scam ones prose (cue shortcut, flag it). This clears the Kannada part of the blocker on the translation rebuild and splits-v2; it does not run them. Splits, `split_map.csv` (SHA-256 89eec6f1...838c5), models and the test set untouched | 2026-10-19 | [spotcheck_kn.md](../../reports/spotcheck_kn.md), [exclude_kn_v1.txt](../spotcheck/exclude_kn_v1.txt) |
| D27 | **Built 2026-10-21 (user request).** The app's text head is the plain fine-tuned MuRIL (`models/finetune/muril_len128_20261021T135255Z`, splits-v2, max_len 128, no aug), temperature-scaled on val (T = 1.507), cut-offs 0.103 / 0.436 (same val rule), risk meter interpolated in log-odds (ends = 1st / 99th val percentile). Chosen over the TF-IDF baseline (val F1 0.951 vs 0.930; internal test F1 0.918 vs 0.897, real-only 0.906 vs 0.885) and over the augmented MuRIL (pre-set rule: aug only if val F1 >= 0.946 AND adversarial recall >= 0.96; aug got 0.955 / **0.885**). `SHIELD_TEXT_HEAD=baseline` keeps the baseline; a missing bundle falls back to it. Demo: g03 becomes a known miss | 2026-10-21 | [D27 section below](#d27-muril-as-the-apps-text-head) |
| C1 | **Built 2026-10-23 (user request, after `reports/eval_live_links.md`).** The crt.sh certificate-age check (R8) is **off by default** (`config.CRTSH_CHECK`, `SHIELD_CRTSH=1` turns it on) because crt.sh gave no usable answer for 93% of requests; short-link, dynamic-DNS and site-builder domains added to `platforms.py`; the 8 BUGS.md gambling sites added to the gambling lookup | 2026-10-23 | C1 below |
| C2 | **DECIDED (b) and built 2026-10-23 (user pick).** The host-only URL model alone may raise a link to Suspicious at most; Likely scam needs a link-check red flag (`config.URL_ALONE_MAX_LEVEL`, `router.analyse`). Same change: the maintained shortener list (PeterDaveHello/url-shorteners) is downloaded by `update_link_lists.py` and merged into `platforms.SHORTENERS` | 2026-10-23 | C2 below |
| C3 | **DECIDED (e) and built 2026-10-23 (user pick).** The URL model's flag threshold is 0.662 (the lowest at which the URL head's own validation split has <= 5% benign flagged), restorable with `SHIELD_URL_FLAG=0.537`. Same change: R10, an exact-brand-name rule (the registered domain's label is a brand's name but the domain is not in the brand's official list), and nine more hosting platforms in `platforms.py`. Age gate (d) not chosen | 2026-10-23 | C3 below |
| D-a | **Decided by the user 2026-10-27 (built in `src/intake_real.py`).** Phones for training vs the test set: the same two phones serve both, split **once**, 50 / 50 by template group (`--freeze`), stratified by label x keyword bucket (seed 20261026), groups with any near-duplicate pair between them moved together. TEST half -> `data/real/real_test_v1.csv` (frozen, realguard, rule 12); POOL half -> `data/collected/phones/pool.csv` (training and validation, splits-v3); after the freeze any message of a TEST group or near-duplicate of a TEST message is dropped from the pool. This is option (3) of `docs/plans/data_acquisition.md` section 10 (template-group split on the same phones), not that plan's recommended option (1) (different people), because no other phones were available. **Optimism caveat:** TEST and POOL share senders, so a bank whose different templates fall on both sides makes the final real-test numbers mildly optimistic; the near-duplicate rules remove copies, not a sender's shared style. Report this beside every `eval_real.py` number. Both phone owners consented to the use of their masked messages for training, validation and the test set, and to the masked training data going to the private Kaggle dataset | 2026-10-27 | [plans/splits_v3.md](../plans/splits_v3.md) (D-v3.8) |
| D6 | **Superseded by D31 and D32 (English-only scope and guard).** **Decided by the user 2026-10-28.** Hindi / Kannada (and Hinglish) are labelled **"experimental"** in the app and in the report until real hi / kn / Hinglish numbers exist. Today's Hindi / Kannada evidence is machine translation (train only, D20, D26) and `synth_india` templates, none of it real; D5's language cap (text model alone at most Suspicious in hi / kn / Hinglish until >= 150 real-dev templates) stays. The user is asking the Dean whether consent-based collection of real hi / kn / Hinglish messages is allowed; nothing is collected until the answer. The in-app note is frontend work, scheduled with D17 (after splits-v3 / backend). **Backend half built 2026-10-28** (D5's cap, which nothing could apply before): `src/shield/core/lang.py` detects en / hi / kn / hinglish / unknown (script share + a Hinglish word list, no dependency), `Report.meta.lang` is set, and in hi / kn / hinglish a Likely scam that only the text head produced is shown Suspicious with the reason line "This language is less tested; treat this as a warning, not a verdict." (Hindi and Kannada versions in `lang.py`, marked needs-review, not in the Report yet). Link evidence, rules and the investment rules are not capped. Val: 81 Hinglish rows, 0 hi / kn, 0 level changes. The UI note and the hi / kn lines are not built | 2026-10-28 | [ARCHITECTURE §10](../ARCHITECTURE.md), [D5_operating_point.md](D5_operating_point.md) |
| D7 | **Decided by build; superseded by D-a and splits-v3 D-v3.1.** The real-message collection is split once, by template group, into a frozen **TEST** half (`data/real/real_test_v1.csv`, scored once, rule 12) and a **POOL** half (`data/collected/phones/pool.csv`) that goes into `messages.csv` as `phones_pool`. POOL clusters are split 50 / 50 into train and val, and **POOL-val is the real-dev set** (thresholds, calibration, the G1 gate for Indian genuine alerts). This replaces the draft's "real-dev + final from volunteers' inboxes" with the same two phones used for both (D-a's optimism caveat applies). D5's target of 400+ independent English hard-legit templates stays a target, not a gate | 2026-10-28 | [plans/splits_v3.md](../plans/splits_v3.md) (D-v3.1), D-a above |
| D8 | **Decided by the user 2026-10-28.** The URL head stays **host-only**. The full-URL view (test AUROC 0.939 vs 0.859 host-only, `reports/url_head.md`) is the **last item of the project**, after everything else is in place; until then the host-only model is the only URL model in the app, and C2 / C3 limit what it can do alone (at most Suspicious, flag threshold 0.662). Not started | 2026-10-28 | [reports/url_head.md](../../reports/url_head.md), C2, C3 above |
| D10 | **Decided by build (D19, D19b).** OCR is **Tesseract only** (`eng+hin+kan`, `--psm 6`, stdin / stdout, in memory); no EasyOCR, IndicPhotoOCR or Surya/PaddleOCR candidates were built, so the draft's multi-engine evaluation and its decision rule (>= 95% exact link recovery) were not run. Measured on 5 real public screenshots: CER 24.3% normalised (target 3%, **not met**; `reports/ocr_cer_public.md`). So the UI always shows the OCR text for the user to correct, and tells them to check amounts and links (the rupee sign is often misread) | 2026-10-28 | [reports/ocr_cer_public.md](../../reports/ocr_cer_public.md), D19, D19b above |
| D11 | **Decided by the user 2026-10-28: YES. Built 2026-10-28** (`src/shield/core/fold.py`, `reports/fold_v1.md`, `tests/test_fold.py`; details in `src/shield/messages/CLAUDE.md`). Rules and the lexicon (OTP / PIN / CVV, PIN-to-receive, investment rules, tactic tags) may match on a **folded view** of the text (NFKC, zero-width characters removed, homoglyphs folded) so that homoglyph and zero-width attacks cannot evade them. Models keep reading only `textprep.model_text` (rule 11), so rule 11 is unaffected: the folded view never reaches a model and is never stored. Result: the hard rules fire on 100% of the homoglyph / leet / zero-width rows whose clean parent they fire on (raw view 34-54%); on val (5,267 rows) no rule hit, level or F1 changes, for both heads | 2026-10-28 | - |
| D12 | **Decided by build (D23).** The live-check cache is **in memory only, never on disk**: a thread-safe LRU of 2,000 entries with a TTL per check (`src/shield/links/live.py` `TTL`: RDAP 24 h, DNS 1 h, crt.sh 24 h, Safe Browsing 30 min, shortener expansion 1 h); failures are never cached; it is gone when the server stops. Stricter than the draft's "hashed keys, 30 days, clear button", so there is no clear button | 2026-10-28 | `src/shield/links/live.py`, [D23_link_checks.md](D23_link_checks.md) |
| D13 | **Decided by the user 2026-10-28.** A small user study, mid / late November: about 8-10 people (family, classmates), each judges about 10 messages with and without the app. Runs on the current build (Messages + Links). Study design (stimuli, the study-mode flag, what is logged) is a later session; the study logs only the participant's answers on prepared stimuli, never pasted content. Not built | 2026-10-28 | - |
| D14 | **Decided by build (D23).** Ladder numbers as built in `src/shield/links/reputation.py` (rule list in its header): registered **< 30 days -> Suspicious** (R7); 30-179 days is display only; first certificate **< 7 days -> Suspicious** only when the registration date cannot be checked (R8, and off by default since C1); two or more of R4-R8 / R10 on one link -> Likely scam (R9); Tranco **top 10k** (not the draft's 100k) is the reassuring cut-off (P2), top 100k only exempts names from the lookalike check. The draft's 90-day cut-off, "domain age > 5 years reassures" and "brand claim + young domain -> Likely scam" were not built | 2026-10-28 | `src/shield/links/reputation.py`, [D23_link_checks.md](D23_link_checks.md) |
| D15 | **Superseded by D31 and D33. The Hindi / Kannada wording review is moot.** **Decided by the user 2026-10-28.** Helplines (1930, cybercrime.gov.in, SEBI) are checked against their official sources; the Hindi and Kannada wording is reviewed by a native speaker; a cyber-cell reviewer is added only if the Dean can connect one. Built English wording: `src/shield/core/advice.py` (1930 in the Likely-scam advice, SEBI card in `invest_rules.SEBI_ADVICE`; cybercrime.gov.in and the 1930 copy button in `frontend/src/lib/helpline.ts`; the Sanchar Saathi *Chakshu* report flow of the draft was built and removed on 2026-10-23, see the comment there). The official-source check of the numbers has not been recorded yet. The Hindi and Kannada helpline and investment wording already in the frontend is model-written; `helpline.ts` records Kannada as checked and Hindi as not, `investment.ts` neither, and none of it is signed off by a named native speaker yet | 2026-10-28 | `src/shield/core/advice.py` |
| D16 | **Decided by build.** Floors as built: a link on OpenPhish / URLhaus (R1), a Google Safe Browsing match (R2) and an IDN homograph (R3) give **Likely scam**; the gambling floor (G1), the OTP / PIN / CVV rule and the PIN-to-receive rule (R2 in this log) give **Suspicious**. Lookalike, raw IP, shared listed IP, young domain, young certificate and exact brand name are Suspicious alone and Likely scam when two or more fire (R9). The host-only URL model alone is capped at Suspicious (C2). The draft's QR-that-pays case belongs to the Transactions module, which is not built | 2026-10-28 | `src/shield/links/reputation.py`, [D23_link_checks.md](D23_link_checks.md), G1, R2, C2 above |
| D17 | **Superseded by D31 and D33 (English-only scope and helpline).** **Decided by the user 2026-10-28.** The UI is English; the reasons and advice are **also offered in Hindi and Kannada**, marked **"translated, under review"** until the native-speaker review (D15) is done. Frontend work, after splits-v3 and the backend are finished. **Partly built before the decision:** the helpline row (`frontend/src/lib/helpline.ts`) and the investment card and reasons (`frontend/src/lib/investment.ts`) have an EN / हिंदी / ಕನ್ನಡ switch, but the UI shows no "translated, under review" mark (the `*_NEEDS_REVIEW` flags are read by nothing), and every other reason, the radar tags and the advice steps (`src/shield/core/advice.py`) are English only. Still to do: the mark, and Hindi / Kannada for the rest | 2026-10-28 | `src/shield/core/advice.py` |
| D18 | **Decided by build (D22).** The sender-ID check is built in the backend (`shield/messages/sender.py`, `shield/core/sender_rule.py`, optional `sender` API field, Promotional level). **Removed from the UI on 2026-10-18** (users will not type a sender), so it is dormant; it is kept for reading the sender from screenshots later (not built) | 2026-10-28 | [D22 section below](#d22-the-sender-as-a-signal) |
| D29 | **APPROVED 2026-10-30 with changes (design only so far; build order W1, then W5).** Multi-input checks for the 6 Nov core build: a tabbed input (Message / Link / Email / Payment-UPI / App-APK / Screenshot) over the one existing result page, and three rule engines where no training data exists: **Transactions / UPI** (`src/shield/transactions/`, rules UP1-UP21: UPI ID, payment request, QR decoded locally, "payment screenshot" = always Can't judge; three message hooks, scan-to-receive, approve-to-receive, credited-by-mistake, at Suspicious like R2, val-gated and merged before the 5 Nov real-test run, shipped OFF if splits-v3 val is missing by the end of 3 Nov or the gate fails), **Apps / APK** (`src/shield/apps/`, AP1-AP16: lookup against an official catalog that the user fills via adb, a no-upload "how did you get it?" questionnaire, static manifest / permission / certificate checks in a short-lived child process; never installed, run or emulated) and **Email** (EM1-EM12: subject + body through the message engine, sender, header-result and attachment-name rules; no DNS). Raise-only, same levels, no new network endpoint, uploads in memory only; Report schema "6" (`input`, `details`). D28 stays reserved for the splits-v3 app switch. Sub-decisions D29.1-D29.14 below | 2026-10-30 | [plans/multi_input.md](../plans/multi_input.md), [D29 section below](#d29-multi-input-checks) |
| D30 | **Decided by Prajval 2026-11-03.** GSAP **3.15.0** (pinned in `frontend/package.json`; standard no-charge licence, https://gsap.com/standard-license) is added for timelines, used only for the globe rise on load and the tab switch. Motion (D9) stays where it is already used; nothing is moved from one to the other. Both motions jump to their end when a theme switch starts and do not run with reduced motion. | 2026-11-03 | - |
| D31 | **Default switched early by [D51](#d51--roberta-becomes-the-default-text-head-2026-12-10-branch-msg-followups-dec10) (owner, 2026-12-10): RoBERTa is the default after the public-test check; the leave-one-source-out fold (D51) and the real-message gate (D54) were run afterwards, and RoBERTa stays the default.** **Decided by the user 2026-11-19 on the project guide's advice.** The final version is English only. At the time, MuRIL stayed in the demo build. RoBERTa-base became the English text head (integrated as D46; English validation F1 0.9582 vs 0.9378 for MuRIL on the same corrected labels, 5,165 rows). Rollback is `SHIELD_TEXT_HEAD=muril` | 2026-11-19 | `reports/roberta_prep/` on `roberta-prep` |
| D32 | **Built in `893022d`.** `SHIELD_ENGLISH_ONLY` defaults on. Setting it to `0` restores the D5 language cap. `detect_lang` adds `other` for letters mostly in another script (e.g. Tamil or Arabic) and keeps `unknown` for inputs with no letters. Hinglish detection is a heuristic requiring at least 2 distinct Hindi function words and at least 15% of words. For `hi`, `kn`, `hinglish` and `other`, ignore the text head's level and keep the rule and link floors. The result is Can't judge unless raised by that evidence. It never reaches level `0` (clean) or Promotional through registered-sender evidence. The reason is "English only: this checker reads English messages, so the text of this message was not scored." Report schema stays "6" | 2026-11-21 | - |
| D33 | **Built in `036c152` (2026-11-19) and `aafe347` (2026-11-21).** App lookup displays only RBI directory status. This is a display change. The API still returns "Not in our list yet", and `src/shield/apps/catalog.json` has 0 apps. The helpline row and investment card are English only. The Hindi / Kannada language switch was removed | 2026-11-21 | - |
| D34 | **Refreshed the RBI directory from a user-downloaded export.** The 3,091 export rows yielded 441 apps, up from 432 (+14, -5). `data/reference/rbi_digital_lending_apps.json` is git-ignored | 2026-11-19 | - |
| D35 | **Updated the demo set in `bb6fd6c`.** The demo set is English only, with d15 (Hindi) kept as the deliberate outside-scope example. Removed d09, d14, g07 and d16. The demo moved to Monday 23 Nov 2026 | 2026-11-21 | [demo guide](../demo/README.md) |
| D36 | **Fixed the test policy in `19b9c16` and `432bf42`.** `sms_v2_cv.floor_rows` uses the D5 policy that produced the saved shipped verdicts and restores the flag in a `finally` block. CT08, the golden email reference and Z7 run with the guard forced off to preserve their old fingerprints. CT08b runs with the guard on. English and unknown inputs must match the old digests. Other-language inputs must never be clean or Promotional and must carry the English-only reason. The four removed demo messages are in `tests/golden/legacy_demo_entries.json` to preserve the golden reference. The OCR test keeps d16's Kannada text inline. `tests/fixtures/ct08_v5_digests.json` and `tests/golden/email_reference.json` are unchanged | 2026-11-21 | - |
| D37 | **Decided by the owner 2026-11-21 for the Monday 23 Nov demo; in the working tree, not committed.** (1) **One email box.** The Subject and Body fields are replaced by one box, "Paste the email", with the hint "Include the subject line if you have it." If its first non-empty line starts with `Subject:` (any case), that line without the prefix is the subject and the rest, without leading blank lines, is the body; otherwise the whole text is the body and goes as kind `message`, the existing no-subject path. The request shapes and the backend are unchanged; the optional sender details are still sent only with a subject. Before this, Check email stayed disabled without a subject. (2) **New sample chips (v3).** Hand-picked by the owner after trying candidates in the app; for demonstration, not a performance sample; the Suspicious picks were chosen after seeing their scores. SMS: Bank debit alert, Delivery slot request, Account suspension alert. Email: Food order receipt, Order confirmation request, Account verification email, One-word reply (the stated fallback for Brief reply). Payment adds Online store checkout QR (an Amazon Pay merchant QR screenshot, selected in the QR checker, Can't judge on both heads). The SMS / Email row shows only the selected kind's chips. Every chip lands on its target on both text heads, offline with the network blocked, and passes the exact and near-duplicate audit against training and pool data. Not added: SMS Short reply and the betting-site deposit QR (both missed on both heads; `BUGS.md`). Removed: the Tax refund email and the three synthetic App questionnaire chips; the APK demo is a live upload from the git-ignored `data/demo_apks/`. Files: `docs/demo/samples_by_level_candidates_v3.json`, `_default_results_v3.json`, `_baseline_results_v3.json`, `_leakage_v3.json`, `samples_by_level_v3.json` (= the frontend fixture), `samples_by_level_ui_v2.json` (the replaced UI set, archived); the v1 and v2 files are unchanged. Tests: `tests/test_sample_chips.py` (v3 locks), `frontend/src/lib/emailFields.test.tsx` "D37 one email box", `tabs.test.tsx` **Update 2026-11-21:** the SMS Can't judge chip is "Ok" (Short reply; leakage FAIL kept on record, added by owner exception because the too-little-text rule decides it), and the betting-site deposit QR is shown as a second QR chip locking its measured Can't judge. | 2026-11-21 | [demo guide](../demo/README.md) |
| D38 | **Decided by the owner 2026-11-21; in the working tree, not committed.** In the App tab lookup, a lending app that is not in RBI's directory of digital lending apps is **Likely scam**, a hard raise-only flag like the link rules R1-R3. Reason: "Not found in RBI's directory of digital lending apps." with the detail "RBI asks borrowers to check this directory before using a loan app; an unlisted loan app is a major warning sign." (Evidence.title is capped at 120 characters, so the decision's two-sentence line is the reason plus its detail; the page shows both). **Lending app:** the name, package or Play Store link has a whole-word lending word: the APK check's list (loan, cash, credit, rupee, lend, udhaar, karz) plus plural / -er / -ing forms (`src/shield/apps/lending.py`); "Google Calendar" and "Blender" have none. The questionnaire rule was dropped: the lookup has no loan-app question. **Miss:** the package is not among the export's Play Store packages and the name is not among **every** DLA name of the export, counting the brand before ":" or a spaced dash on both sides. `scripts/update_rbi_list.py` now keeps all names (the 2026-11-19 export: 1,183 names, 441 packages; 643 names had no Play Store package, Stashfin among them), rebuilt offline from the same file (`built_utc` kept 2026-11-19). Without a valid names list the flag never fires. Listed apps keep their result and wording; a non-lending miss keeps Can't judge, and the copy that called a miss "not proof of a problem" is replaced. App lookup chips: Loan app: KreditBee, Loan app: GoCredit, Loan app: Stashfin (all listed, Can't judge), Loan app: Ganesh Fast Personal Loan (`com.ganeshfast.personal.loan.app`, named in an I4C takedown notice of May 2026 as reported by The Week, not fetched; in no row of the export, Likely scam on both heads) and Unlisted app name (re-measured, Can't judge). The export's only "ganesh" is the regulated entity GANESH LEASFIN PVT. LTD. with the app LoanVestra, a different lender and app (owner, 2026-11-21). Tests: `tests/test_rbi_lending_d38.py`, `tests/test_sample_chips.py`, `frontend/src/lib/rbiLookup.test.tsx` "D38", `e2e/apps.mjs` rbi-unlisted-lending. | 2026-11-21 | [demo guide](../demo/README.md) |
| D39 | Background web reviews for standalone links | 2026-12-06 | [Decision below](#d39--web-reviews-for-standalone-links-2026-12-06) |
| D40 | Fake shop policy and COD advance rules | 2026-12-07 | [Decision below](#d40--fake-shop-policy-and-cod-advance-rules-2026-12-07) |
| D41 | Chrome extension v1 | 2026-12-08 | [Decision below](#d41--chrome-extension-v1-2026-12-08) |
| D42 | Guarded side-panel chat | 2026-12-08 | [Decision below](#d42--guarded-side-panel-chat-2026-12-08) |
| D43 | Extension page checks and risk meter | - | [Decision below](#d43--extension-page-checks-and-risk-meter) |
| D44 | Shop warning signs in extension page checks | - | [Decision below](#d44--shop-warning-signs-in-extension-page-checks) |
| D45 | Three false-alarm fixes from the val ablation | 2026-12-08 | [Decision below](#d45--three-false-alarm-fixes-from-the-val-ablation-2026-12-08) |
| D46 | RoBERTa as an opt-in text head | 2026-12-09 | [Decision below](#d46--roberta-as-an-opt-in-text-head-2026-12-09) |
| D47 | Extension: refuse only shown password/card fields; Grievance Redressal counts as seller identity | 2026-12-10 | [Decision below](#d47--extension-refuse-only-shown-passwordcard-fields-grievance-redressal-counts-as-seller-identity-2026-12-10) |
| D48 | WhatsApp contact no longer flags a shop on its own | 2026-12-10 | [Decision below](#d48--whatsapp-contact-no-longer-flags-a-shop-on-its-own-2026-12-10) |
| D49 | Message-checker follow-ups from the 21 Nov in-app notes | 2026-12-10 | [Decision below](#d49--message-checker-follow-ups-from-the-21-nov-in-app-notes-2026-12-10-branch-msg-followups-dec10) |
| D50 | Loan-app takedown list, scope B | 2026-12-10 | [Decision below](#d50--loan-app-takedown-list-scope-b-2026-12-10-branch-msg-followups-dec10) |
| D51 | RoBERTa becomes the default text head | 2026-12-10 | [Decision below](#d51--roberta-becomes-the-default-text-head-2026-12-10-branch-msg-followups-dec10) |
| D52 | Extension: unknown or copyright-line seller identity; wrapped purchase buttons mark a shop | 2026-12-10 | [Decision below](#d52--extension-unknown-or-copyright-line-seller-identity-wrapped-purchase-buttons-mark-a-shop-2026-12-10-branch-ext-dec11) |
| D53 | Owner-approved design exception: 12 px for the v3 labels | 2026-12-11 | [Decision below](#d53--owner-approved-design-exception-12-px-for-the-v3-labels-2026-12-11) |
| D54 | Real-gate v2 result: RoBERTa stays default | 2026-12-12 | [Decision below](#d54--real-gate-v2-result-roberta-stays-default-the-gate-run) |
| D55 | Web reviews withdrawn from the project's claims | 2026-12-15 | [Decision below](#d55--web-reviews-withdrawn-from-the-projects-claims-2026-12-15) |
| D56 | Cracked or modified app wording rule (App tab) | 2026-12-17 | [Decision below](#d56--cracked-or-modified-app-wording-rule-app-tab-2026-12-17) |
| D57 | Frozen copies replace tests that read lost commits | 2026-12-17 | [Decision below](#d57--frozen-copies-replace-tests-that-read-lost-commits-2026-12-17) |
| D58 | URL head not loosened (pool what-if) | 2026-12-16 | [Decision below](#d58--url-head-not-loosened-pool-what-if-2026-12-16) |
| D59 | RoBERTa on real_test_v1, same-code comparison | 2026-12-16 | [Decision below](#d59--roberta-on-real_test_v1-same-code-comparison-2026-12-16) |
| D60 | Pool cross-validation for RoBERTa (report-only) | 2026-12-16 | [Decision below](#d60--pool-cross-validation-for-roberta-report-only-2026-12-16) |
| D61 | Piracy site names in the Link check | 2026-12-17 | [Decision below](#d61--piracy-site-names-in-the-link-check-2026-12-17) |
| D62 | URL evasion measured (report only) | 2026-12-18 | [Decision below](#d62--url-evasion-measured-report-only-2026-12-18) |
| D63 | The URL model ignores a leading www. | 2026-12-26 | [Decision below](#d63--the-url-model-ignores-a-leading-www-2026-12-26) |
| D64 | URL head retrain for subdomains stopped after stage 1 | 2026-12-26 | [Decision below](#d64--url-head-retrain-for-subdomains-stopped-after-stage-1-2026-12-26) |
| D65 | Free-hosted links: clearer wording, no name rule | 2026-12-26 | [Decision below](#d65--free-hosted-links-clearer-wording-no-name-rule-2026-12-26) |
| D66 | Nine "flix" piracy names, no general rule | 2026-12-26 | [Decision below](#d66--nine-flix-piracy-names-no-general-rule-2026-12-26) |

---

**D37 implementation note (2026-11-24).** Committed on 21 November in `b489fdd`. The final chip set includes SMS Short reply and both QR chips, including Betting site deposit QR. Both added examples show Can't judge on both text heads. Short reply is the owner's sole exception to the leakage gate, recorded by `tests/test_sample_chips.py`. See the [committed chip set](../demo/README.md).

**D38 implementation note (2026-11-24).** Committed on 21 November in `b75b86c` with the typed-lookup rules and tests. See the [implemented lookup contract](../apk_checks.md#optional-local-lists).

## D22: the sender as a signal

**Status: built 2026-10-18, at the user's request** (request + addendum for the bare header). **UI input removed (product decision, 2026-10-18); backend kept dormant for future screenshot sender extraction.** Users won't type a sender, so the field was clutter: the page no longer has the sender field, its hint, the P / S / T / G explainer or the sender chip, and never sends a sender. The parser, the decision table, `threats.py`, the optional `sender` field of `POST /api/analyse` and their tests are unchanged, and the level Promotional stays in the schema (reachable only through the API). See Frontend below. Rule layer only: no model was retrained, no threshold, data file or split changed (`data/final/split_map.csv` SHA-256 still `89eec6f1…7c5`, model file hashes unchanged).

**Why.** A real Jio promo SMS ("You've earned Lifetime Free Kiwi UPI Credit Card … Claim now: https://t.jio/… T&C*") is rated Likely scam: the text model scores it 0.928 (Likely scam from 0.656), with the cues "claim now" and "upi". The wording alone cannot tell a genuine offer from a scam that copies offer wording. Who sent it can.

### The TRAI format

Since the TCCCPR amendment of 12 February 2025 (the suffixes appeared on phones from about 6 May 2025), a business SMS header reads `[prefix]-[header]-[type]`, e.g. `JM-JIOCPN-P`, `VM-HDFCBK-T`, `KA-ZOMATO-S`:

- **prefix:** 2 letters for the operator and circle that delivered it (`AD-` = Airtel, Delhi);
- **header:** the 6-character ID the business registered on the DLT platform (letters for service / transactional; the older promotional headers were 6 digits);
- **type:** `P` promotional, `S` service, `T` transactional, `G` government. It is added automatically from the category of the registered message template.

Older messages show no type letter (`AD-SBIINB`), and some Android phones show only the header (`JIOCPN`; the user's own phone, 2026-10-18). Sources: TRAI press release 11/2025 (not opened here), MediaNama (May and July 2025) and Storyboard18 on the suffixes, Exotel's and MSG91's DLT documentation on the 6-character header and the 2-letter prefix. The secondary sources disagree on whether the 6 characters include the prefix. The parser follows the displayed form, prefix + dash + 6.

### Parser (`parse_sender`, pure, tests P1: 46 cases)

Strip. Empty → `none`. More than 40 characters → `other`. Unicode dashes become `-` and whitespace runs one space; anything still non-ASCII → `other` (a Cyrillic `Ј` or a Devanagari digit never passes).

| kind | rule | examples | why exactly this |
|---|---|---|---|
| `dlt` | `[A-Z]{2} ?- ?[A-Z0-9]{6}( ?- ?[PSTG])?` on the upper-cased string | `JM-JIOCPN-P`, `jm-jiocpn-p`, `AD-SBIINB` (suffix None), `VM-612345` | the prefix is always 2 letters; headers are 6 characters, and digits are allowed because the old promotional headers were numeric (prefix + dash already make the shape unambiguous); only TRAI's four letters count (`JM-JIOCPN-X` is other); a space beside a dash is tolerated because people retype what they see |
| `dlt_bare` | `[A-Z0-9]{6}` with at least one letter, **case-sensitive**, no spaces or dashes | `JIOCPN`, `HDFCBK`, `JIO123` | phones print headers in capitals, while a person typing a brand types `Amazon` / `Jio`, so case separates a header from a word (`Amazon` is 6 letters and stays other). At least one letter, because 6 bare digits are as likely a shortcode or an OTP. Known overlap: `AMAZON` in capitals counts, which is also how a phone shows AX-AMAZON-S. The input field has `autoCapitalize="off"` so a phone keyboard does not turn a typed brand into capitals |
| `mobile` | `(\+91\|91\|0)?[6-9][0-9]{9}` on the string with spaces and dashes removed | `+91 98765 43210`, `09876543210`, `98765-43210` | the 6-9 start is India's mobile range; 5-digit shortcodes and 1800 numbers are not in it |
| `other` | anything else that is not empty | `56767`, `Jio`, `Amazon`, `jiocpn`, an email, garbage, 41+ characters | |

### Hard-risk signals (existing signals of `analyse()`'s result only)

| key | signal | the misuse reason says |
|---|---|---|
| `otp_request` | `r["cred_request"]`, the OTP / PIN / CVV rule (`rules.cred_requests`). **Since tightening B it also covers plain passwords:** password / passcode, alone or after login / net banking / internet, online or mobile banking / bank / account / UPI / email; UPI PIN and MPIN were already covered. Same verbs and negation, so "Never share your password with anyone" and "Your password was changed successfully" are not requests. The Report shows a password hit as "Asks you to share a password" (tag "Password request"); every other hit keeps its old title | it asks for your OTP, PIN, CVV or password |
| `pin_to_receive` | `r["pin_to_receive"]`, rule R2 | it asks for your UPI PIN to receive money |
| `phishing_link` | a link the URL model rates at its scam level: kind `model`, `base_level` 2 (`threshold_high`) | its link looks like a phishing link |
| `lookalike_link` | a free-hosted link with a brand or scam word in its name: kind `free`, `base_level` 1. **Added beyond the request:** free-hosted links never reach the URL model, so without it `sbi-kyc-update.weebly.com` from a P header would be softened | its link is a lookalike site on free hosting |
| `gambling` | a G1 match on any link | it links to a gambling or betting site |
| `legal_threat` | **tightening B**, `shield.messages.threats`. *Reused:* the isolation tactic's "digital arrest" and "national security"; the authority tactic's law-enforcement words as agencies. *New:* the threat: arrest(ed), (non-bailable / arrest) warrant, FIR, legal action / proceedings / notice / consequences / trouble (also "to avoid legal consequences": "avoid" is in the shared negation list, so the avoid-forms are matched whole), court notice / summons / case / order, summons, a case registered / filed / booked / lodged, money laundering; a seizure / complaint / investigation / illegal goods / drugs counts only with an agency (police, CBI, ED in capitals, NCB, customs, cyber crime, court ...) or, for a seizure, a parcel in the same sentence. A bare agency name never counts ("Report fraud to the cyber crime police at 1930") | it threatens arrest or legal action |
| `secrecy` | **tightening B**. *Reused, unchanged:* the isolation tactic (tactics.TACTICS["isolation"] + tactics._SECRECY) via `tactics.tactic_matches()`, with that tag's own exemptions (an OTP advisory's "Do not share it with anyone", "delete this message" in an email disclaimer): tell no one, don't tell / inform / disclose ... anyone, keep this confidential / secret / between us, don't contact your family / bank / police, delete this message, don't hang up / disconnect, stay on the line / call, plus the unchecked Hinglish / Hindi / Kannada forms. *Left out:* the WhatsApp / Telegram cues ("join our WhatsApp channel" is a genuine promo), a bare "secret" ("secret sale") | it tells you to keep it secret |
| `cutoff_threat` | **tightening B**. *Adapted from* the urgency tactic's "will be blocked / suspended / deactivated / disconnected ..." and "avoid penalty / disconnection / suspension". *New:* the threat must be about to happen ("will / may / is going to be ...", "is being blocked") and name the service in the same sentence, within 80 characters before it (account, SIM, card, connection, electricity, power, service, number, wallet, UPI, KYC, PAN, Aadhaar, net banking ...). An after-the-fact "has (now) been blocked / put on hold" counts only with an update / verify / KYC / PAN / click demand in the message ("To unblock, call 1800 ..." does not). Also "... will result in / lead to (account) suspension", "suspension of your account / SIM ...", and a KYC that is pending / expired / not updated when the message has a deadline (today, tonight, within N hours, by a date ...). "cancelled" is not a verb here (orders get cancelled) | it threatens to block or cut off a service |
| `earning_promise` | **tightening B**, all new (no tactic covers it): guaranteed (N%) returns / profit / income; N% returns every day / week / month; double / triple your money; a stock / trading / crypto / forex tips (or signals) group or channel; task-based earning ("VIP task", simple / daily tasks + earn, earn per like / review / video, liking / subscribing to videos + earn); work from home or a part-time job + earn / income / salary; "earn Rs N per day / hour" | it promises guaranteed or easy earnings |
| `payment_demand` | one of 17 cues of the payment tactic that **demand** money: processing / registration fee, customs duty, challan, penalty, send money, wire, western union, gift card, bitcoin, crypto, usdt, collect request, approve (the) request, scan (the) qr. The whole tactic is searched again without `tactic_tags()`' cap of 4 cues (test H2). Left out because genuine promos and bank alerts mention them: pay, payment, transfer, deposit, upi, wallet names, refund, cashback, recharge, pin, otp, cvv, card / account number, ifsc, a masked UPI ID or account, an amount (val SMS-length rows, benign / scam: otp 45 / 0, a masked account 8 / 53, pay 14 / 45, cashback 10 / 14; kept: processing fee 0 / 5, gift card 0 / 2, challan 5 / 7) | it asks for a payment or fee |

### Decision table (`shield/core/sender_rule.py`, last step of `router.analyse()`)

| sender | hard-risk signal | level | reason (place among the 3) | evidence |
|---|---|---|---|---|
| `dlt` + `P` | none | **Promotional**, whatever the text level was | "Sent from a registered business ID (promotional)" (**first**) | `sender.registered`, reassuring; `model.text` and the tactics become neutral (neutral titles) |
| `dlt` + `S` / `T` / `G` / no suffix | none | **capped at Suspicious**: Likely scam → Suspicious; Suspicious, No warning signs and Can't judge stay | "Sent from a registered business ID (service / transactional / type unknown)", "Sent from a registered government sender ID" (in a free place, see below) | `sender.registered`, reassuring |
| `dlt_bare` | none | capped at Suspicious, as `dlt` without a suffix (**not** Promotional: that needs the P) | "Sent from a registered business ID (type unknown)" (in a free place) | `sender.registered`, reassuring |
| `dlt` or `dlt_bare` | any | **unchanged** (no softening) | "Registered sender, but <the risky thing>. Registered IDs can still be misused." (in a free place; the first signal in the table above is named, the detail lists all) | `sender.registered_misused`: caution on a warning verdict, neutral on a verdict without one (a payment demand alone sets no level) |
| `mobile` | not checked | unchanged | at Suspicious or Likely scam only: "Sent from a personal mobile number; businesses use registered IDs like JM-JIOCPN-P" (in a free place) | `sender.mobile`, caution |
| `other` / `none` | not checked | unchanged | none | none; `none` → `Report.sender` null |

**Reason places (changed with tightening B).** The sender reason never pushes a warning out of the three reasons. The reasons without a sender come first and are unchanged, so the wording model's "very similar to known scam messages" (always the last warning) stays where it was. The sender reason is added only into a free place (fewer than three warnings), or first on Promotional, where the message carries no warning of its own. With three warnings already there, it is shown under the sender chip, right below the verdict word (`frontend/src/lib/sender.ts` `senderNote`). So it is always on screen, but not in the "Why" list. Why this and not "the sender reason takes the third place": the reasons explain the verdict and the warnings carry it; the sender is context next to the verdict. Where the sender IS the verdict (Promotional) it is the first reason. Checked by contract A17 (all 363 inputs x 8 senders) and `test_sender.py` R1.

Advice for Promotional (`ADVICE[Level.PROMOTIONAL]`): "This is likely genuine marketing from a registered business." / "Only click the link if you expected this offer." / "Never share an OTP or PIN, even with a registered sender."

A Promotional Report may still show a link that the URL model rates Suspicious, as caution in the link panel and as a radar blip, because only the model's scam level is a hard-risk signal. Contract check A7 allows that; it allows no caution on the message itself and no danger anywhere. A8: no Likely-scam child, no gambling category, no rule hit.

### Why the sender is a hint, not proof

- It is typed by the user, and nothing checks it. It can be mistyped, guessed, or copied from a different message.
- A registered header proves that a registered business sent the SMS. It does not prove the content is honest: headers and their sending accounts get misused.
- It cannot be checked offline or without a network call, and this checker makes none.

So a header only softens a message with **none** of the hard-risk signals. Only P can go below Suspicious, and only to Promotional, which still tells the user to click only what they expected and never to share an OTP or PIN. Every hard-risk signal blocks the softening and says why (test H1, each signal alone, with P, T and bare).

### Why a mobile number does not raise the level (yet)

- No sender data has been measured: `messages.csv` has no sender column.
- Genuine messages come from personal numbers all the time: friends, small shops, delivery agents.
- Raising the level on it would add false alarms of unknown size to every chat message.

It therefore only adds a reason where the verdict is already a warning (test D12: on all 14 demo messages the level with a mobile sender equals the level without). Revisit once a real-dev set has senders, never on the final test set.

### Measured exposure (val what-if; the test split was not used)

No message in the corpus carries a sender, so this measures only what the rule *could* do if a registered header were given, not what it does on real traffic. Val, 5,267 rows:

| | rows | with a hard-risk signal | flagged without a sender | of those, no hard-risk signal (could be softened) | Likely scam with no signal (a T / S / G / bare header caps them) |
|---|---|---|---|---|---|
| scam | 1,152 | **96 (8.3%)**: payment demand 54, phishing link 41, PIN to receive 1; the OTP rule fires on 0 val scams | 1,097 | **1,001 (91.2%)** | 950 |
| scam, SMS-length (≤ 320 chars) | 460 | 30 | 446 | 416 (93.3%) | 401 |
| benign | 4,115 | 62 (1.5%): payment demand 41, phishing link 12, OTP rule 9 (the delivery-PIN family) | 258 | 231 | 44 |
| benign, SMS-length | 1,092 | 14 | 95 | 82 | 27 |

The 62 benign rows with a signal would get the misuse reason under a registered header.

The table above is the first measurement (hard-risk set of 2026-10-18 morning, commit 330ea1d). It showed the softening rests almost entirely on the header being genuine: a mistyped or misused P header would turn about nine in ten flagged scams into Promotional, including three of the ten demo scams (d01 digital arrest, d05 electricity, d07 investment).

**User decisions (2026-10-18):**
- **Tightening A** (Promotional only lowers Suspicious): **rejected**. It would make the Jio case impossible (the Jio promo is Likely scam on its wording).
- **Tightening B** (fear tactics as hard-risk): **accepted**, built as the four families `legal_threat`, `secrecy`, `cutoff_threat`, `earning_promise` in the hard-risk table above, plus plain passwords in the OTP rule.

**After tightening B** (same val rows, before = commit 330ea1d, after = this version; measured with `rules.py` of 330ea1d loaded side by side):

| | before | after |
|---|---|---|
| flagged val scams a P header would soften | **1,001 of 1,097** | **901 of 1,097** (100 now blocked) |
| SMS-length (≤ 320 chars) | 416 of 446 | 338 of 446 |
| `india_fraud_final` (Indian SMS scams) | 137 (88 distinct templates) | 63 (42 distinct templates) |

The 100 blocked, by family (a row can carry several): cut-off threat 56, legal / arrest threat 29, earning promise 18, secrecy 3, password request 2. By exactly one signal: cut-off 53, legal 22, earning 14, password 2, secrecy 1 (8 rows carry two or more).

False hard-risk on val benign: **11 newly marked rows, 0 of them SMS-length.** All 11 are long texts (1,900-9,900 characters): legal threat 8, cut-off 1, secrecy 1, password 1. They are news emails about an arrest, business emails mentioning legal action, warrants or a seizure, a compliance job post about money laundering, a "keep it strictly confidential" business email, and an email with "has been disconnected" and a click link. The pattern, in synthetic examples:
- "Police said the suspect was arrested near the station on Monday."
- "If the supplier does not pay by Friday, our lawyers will take legal action."
- "The analyst will review accounts for money-laundering risk."
- "Please keep it strictly confidential until the launch."
- "Your old line has been disconnected; click here to update your new address."

Password rule on val: requests found on benign rows 9 → 10, on scam rows 0 → 2. Exactly one level change, a benign row from No warning signs to Suspicious ("send them copies of the password" inside a long email); 0 scam level changes. The same false-positive class exists for OTPs ("We will send you a new password" counts as a request, like "send you an OTP").

How the patterns were set: written from the user's cue list; then the SMS-length scams that a P header would still soften were read (val only). That reading showed cut-off and legal wordings the first version missed: "is being blocked", "has been blocked ... update your PAN", "put on hold", "will result in account suspension", "to avoid legal consequences", "VIP task". They were added as wordings, not row copies, and re-measured. This is tuning on val; the final test set stays untouched.

Hard-risk cue phrases were tuned on val (dev) SMS scams that slipped through, so the val softening numbers (1,001→901 overall, 137→63 india_fraud_final) are optimistic; the true rate on unseen messages will be higher. Test split untouched.

What the 901 still softenable are:
- 594 `phishing_email` rows: English spam emails (pharma, adult, loans, 419 letters). They never arrive with a DLT header.
- 70 `scam_ham_india` rows, almost all genuine brand promotions labelled scam (JioMart, Airtel, Vi, Shoppers Stop). These are D5b's `promo_gray`, relabel pending, so a P header softening them is right.
- 63 `india_fraud_final` SMS: prize / lottery ("pay Rs 500 tax to receive"), parcel address-update, job-fee and tax-refund scams.
- 59 UK marketing spam SMS (`uci_sms_spam`).
- 47 `ealvaradob_phishing` rows, 47 `scam_dialogue` call transcripts, and 21 `fake_job_postings`.

Of the 901, 338 are SMS-length.

**Residual risk, in one sentence:** a scam sent from a misused or mistyped registered P header is still shown as Promotional when it uses none of the hard-risk wordings, which on val means most prize, parcel-redelivery, job-fee and tax-refund SMS scams.

### With no sender, nothing changes

Method: the Reports of HEAD 1049a1a (before D22) were dumped as JSON for the 363 contract inputs and the 2 probes with the safety-advice cap off and on, the 2 Jio texts, the 14 demo messages, and the HTTP responses of the 56 tricky inputs and the 14 demo messages (`meta.ms` removed): 818 Reports. They were dumped again with the new code three times: no sender argument (HTTP: no field), `""`, and `"   "`. In every new Report, and every child, `sender` must be null and `schema_version` "3"; both are then normalised away (sender removed, version set to "2"). The rest must be equal as parsed JSON. Result: **818 × 3 compared, 0 differences.** In the repo: contract A16 (`sender="   "` == no argument, all 363 inputs, cap off and on), `test_sender.py` E1 (demo set, None / "" / "   "), `test_api.py` T10 (absent / null / "" / "   " over HTTP).

### Contract (schema "3")

`contracts.py`: "Bump SCHEMA_VERSION on any change a consumer would notice". A v2 reader rejects both an unknown level value and an unknown field (`extra="forbid"`; the frontend checks `LEVEL_VALUES` and the version), hence "3".
- `Report.sender: Sender | None`, where `Sender = {kind: dlt | dlt_bare | mobile | other, suffix: P | S | T | G | null, header: 6 characters | null, label}`. The header is set only for `dlt` / `dlt_bare`, a business ID and not personal data. A mobile number is never echoed; `other` is kind only, because it may be a name or an email.
- `Level.PROMOTIONAL = "promotional"`, label "Promotional". It has no rank in `LEVEL_RANK`, like Can't judge: it says who sent the message, not how risky the words are. Internally `router.analyse()` sets `r["level"] = "promotional"`, a string, so comparing it with 0-2 raises an error instead of quietly ranking it.

Privacy: the sender is handled like the text. It lives in memory for one request; `r["sender"]` keeps only kind, prefix, header and suffix. It is never logged (T12 captures every log record and stdout / stderr, including a failing analysis; a live uvicorn at `--log-level debug` plus the Vite proxy, 98 requests: 0 matches for any text, sender or number), never written to disk, and parsing it makes no network call (T7 with a sender).

### Frontend

**Changed 2026-10-18 (product decision): the sender input is removed from the UI.** Removed: the sender field under the message box ("Sender (optional)", placeholder "e.g. JM-JIOCPN-P or +91 98…"), its hint line, the ⓘ explainer of P / S / T / G, and the sender chip on the verdict panel (with the sender line shown under it when it was not one of the reasons). `api.analyse()` sends only `{text}`, so every Report the page gets has `sender: null`; the 363 contract inputs give the same Reports as before (in process, cap off and on, and over HTTP with the page's body: 1,089 Reports, 0 differences).

What stays:
- Promotional verdict (reachable only through the API): blue (`--blue` `#5AB0FF`), price-tag icon, summary "Marketing from a registered business ID. Likely genuine, but not proof.", radar caption "Scanned · registered promotional sender".
- The tip, for awareness: with no sender (always, now), a warning verdict and a link, What to do shows "Check who sent it: real businesses send from IDs like JM-JIOCPN-P; scams usually come from ordinary phone numbers." (reworded so it no longer suggests typing a sender). This is the one piece of what-to-do copy in the frontend: in the backend it would break the empty-sender identity.

Before the removal (built earlier the same day): the field took 40 characters max with no auto-capitals, under it the hint "If your phone shows the full sender ID (like JM-JIOCPN-P), enter that: the last letter tells us the message type.", and the chip showed the API's label and, for a business ID, its header.

### Not built

Reading the sender from a screenshot (BUGS.md).

## D24: risk score meter, "Lowered from..." line, typography

Status: built 2026-10-18 on the user's request. Models, thresholds, data and splits are untouched; `split_map.csv` SHA-256 and both model files' hashes are unchanged.

### The risk score (`src/shield/core/risk.py`, `Report.risk_score`)

A warning-sign meter, **not a probability**. The text model's score is not calibrated (D5 operating point is a design target, there is no real-message dev set yet), so "82" must not be read as "82% chance of a scam", and the page says so under the meter: "Higher = more warning signs. Not a percentage chance." D4 said "no % shown"; this keeps that (the number is never written with a % sign and a test checks it) and adds an integer score the user asked for.

Mapping, in two steps, deterministic:

1. `base` = the text score p through a piecewise-linear curve with the model's own cut-offs (read from the Report, so a retrained head moves the curve with its thresholds): (0, 0), (0.423, 30), (0.656, 70), (1.0, 100). Rounded half up (not Python's banker's rounding).
2. Clamped into the band of the **final** level.

| Final level | Band | Why this band |
|---|---|---|
| No warning signs | 0-29 | below the Suspicious cut-off (30) |
| Suspicious | 30-69 | |
| Likely scam | 70-100 | |
| Promotional (dormant, API only) | 0-29 | only the sender rule sets it, and only when no hard-risk signal exists, so it is a no-warning verdict whose sender says "registered marketing". Not 0 (the wording may still look like a scam, as many genuine offers do, so the model score still moves it inside the band); not above 29 (it must never look like a warning) |
| Can't judge | none (`null`) | nothing to measure; the page shows no meter |

Consequences, all intended: a rule or link signal that raised the level above what the text score says (OTP / PIN rule, a scam list, a red flag, gambling) lifts the number to the band floor through the clamp; a P1 lowering holds it at the ceiling (the Jio promo: p 0.928 would be 95, shown 69). A bare link with no readable text has no p and gets the band floor (0 for "No warning signs": a limit, the page cannot tell it from a message the model read and liked). The contract (`Report` validator) refuses a score outside its level's band, so a producer cannot contradict the level. Child (link) Reports have `risk_score: null`. Measured on 363 contract inputs + 14 demo messages: No warning signs 0-28, Suspicious 30-69, Likely scam 70-100, 3 Can't judge (null); within each level the score never decreases as p grows (`tests/test_risk.py` K1-K4; the whole 0-1 range in steps of 0.001 in K2). Demo set: d01 98, d02 99, d03 93, d04 96, d05 99, d06 92, d07 89, d08 98, d09 69 (Suspicious), d10 94, g01 11, g02 15, g03 20, g04 7.

Limits: the number inherits the text model's weaknesses (language, long texts, the shortcuts in BUGS.md); two Suspicious messages 20 points apart are not "twice as risky". Live link checks can only raise the level, and the score follows the final level.

### The "Lowered from..." line (`router.apply_positives`, `Report.lowered`)

D23's P1 rule (a verified .brand ending or a `.bank.in` address) can lower a message from Likely scam to Suspicious. The reason it gives ("Belongs to Jio...") only takes a free reason slot (D22 rule), so on the Jio promo, whose three slots are warnings, a user could not see why the verdict was not Likely scam. Now `Report.lowered = {from_level: "likely_scam", text}` is set, and the page shows the text in a calm grey panel directly under the verdict, whatever the reason slots hold: "Lowered from Likely scam: the link belongs to Jio (only Reliance can register .jio addresses)." Rules:

- Set only when the level really fell below what it was before the positives were applied **and** P1 is what lowered it: either the P1 cap did it, or overriding only the P2 links would have left the level higher. P2 alone lowering a verdict sets nothing (the request covers P1; P2, a popular website, gets no note: a limit); P1 firing with no change sets nothing (Jio + a mobile number in the text, Jio + an OTP request stay Likely scam, no note); nothing on any demo message.
- Dropped if a later step moved the level again (the sender rule, the dormant safety cap): then the sentence would no longer describe the verdict shown.
- The brand and the operator's short name come from the link's own positive signal; a short link whose revealed destination is P1 says "the link's destination ...". `.bank.in`: "the link ends in .bank.in (only banks can register these addresses)".
- This resolves BUGS.md D23 limit (9).

### Schema

"5": two new fields on `Report` (`risk_score`, `lowered`). A v4 reader would reject them (`extra="forbid"`), hence the bump (SCHEMA_VERSION, the frontend type, API tests and fixtures move together).

### Frontend

- Meter (`RiskMeter.tsx`): "Risk score 82 / 100" (the number in Geist Mono with tabular figures, in the verdict's colour), a green > amber > red bar with the band edges 30 and 70 drawn as ticks, numbers 0 / 30 / 70 / 100 and the three zone names under it, so colour is never the only signal; `role="meter"` with `aria-valuemin/max/now` and an `aria-valuetext` ("69 out of 100, in the suspicious range"). Reduced motion: no knob animation.
- What to do now: a numbered `<ol>` (CSS counters), same steps in the same order as `Report.advice`; the "Check who sent it" tip is unchanged.
- Typography: body 16 px; a type scale (`--fs-body` 16, `--fs-small` 14, `--fs-label` 12, hero up to 62, verdict 46 / 36 px on phones at weight 800, score 58 px); section labels small, upper-case, tracked. *(Superseded by D25 on 2026-10-18: Libre Baskerville + Lexend, the switch removed.)* **Heading font behind ONE variable, `--display`**, chosen at build time: `DISPLAY_FONT=bricolage` (default, Bricolage Grotesque variable) `| space` (Space Grotesk variable) `| fraunces` (Fraunces variable), all from `@fontsource-variable` packages; only the chosen one is bundled. Body stays Geist (already loaded, clean at 16 px, has tabular figures; a more legible alternative such as Atkinson Hyperlegible Next is possible if older users prove to struggle). Numbers and codes: Geist Mono. Hindi / Kannada: Noto Sans Devanagari / Kannada, regular weight, script subsets only (`src/fonts/indic.css`; @fontsource's own per-subset CSS has no `unicode-range` and made an English page download them for the arrows and ticks of the result screen). No CDN: `e2e/fonts.mjs`.
- Contrast: `--faint` was 2.6:1 on the stage; now `--faint` #8590A3, `--muted` #9AA5B8, `--grey` #98A2B3, panels tinted darker, the home subtitle lighter. `e2e/contrast.mjs` samples the real rendered background behind each text box: 116 of 116 text elements on the home and Jio result screens at 390 and 1440 px pass AA (lowest 5.1:1).

### Tests

`tests/test_risk.py` K1-K9; vitest `src/lib/d24.test.tsx` (A the note: shown for the Jio fixture, not for Jio + mobile number, Jio + OTP, any demo message; B score band, monotonicity, meter markup, no percentage; C numbered list, no inputs, steps and order, the tip); `frontend/e2e/fonts.mjs` and `contrast.mjs` on the built site; `overlap.mjs` unchanged in scope.

## D25: fonts locked in, light theme

Status: decided by the user and built 2026-10-18. Frontend only: no model, threshold, data, split or contract change (`split_map.csv` SHA-256 and both model files' hashes unchanged).

### Fonts (supersede the D24 display-font choice)

- Headings: **Libre Baskerville** 400 / 700 (`@fontsource/libre-baskerville`), behind `--display`, light tracking (-.01em). Used for the logo, the hero, the verdict word, the risk score number, the panel titles (Your message, Why, Link, Website details, What to do now, Risk score) and the "Lowered from <level>:" lead-in. The old upper-case mono section labels are gone. Weight 800 is no longer used (the verdict word is 700).
- Body and UI: **Lexend** variable (`@fontsource-variable/lexend`), replacing Geist; buttons, chips, reasons, the message and the advice. It has the rupee sign. Codes, link addresses and data stay Geist Mono; Hindi / Kannada stay Noto Sans Devanagari / Kannada with the script-only unicode ranges.
- Removed: Bricolage Grotesque, Space Grotesk, Fraunces, `@fontsource/geist`, their CSS files and the `DISPLAY_FONT` switch in `vite.config.ts`.
- Type scale for the pair: body 15 px (Lexend reads about a size larger than Geist), small 13.5, panel titles 18 px serif, hero up to 54, verdict 40 / 32 px on phones, score 50 px; the paste box stays 16 px (iOS zooms into smaller fields). Long text is capped at about 65 characters a line in the wide column (message 31em, steps and the tip 35em; measured 65 / 64 on the longest demo message at 1280 and 1440 px).
- Fonts downloaded (built site, `e2e/fonts.mjs`): home 88.9 -> 68.6 KB, Jio result 98.9 -> 78.5 KB, Hindi 138.2 -> 117.8 KB, Kannada 116.0 -> 95.7 KB; woff2 in `dist/` 341.6 KB (38 files) -> 340.4 KB (27 files).

### Light theme

- Every colour is a token in `styles.css`: `:root` (dark, the design's literal values moved there unchanged) and `:root[data-theme="light"]`. The globe reads its `--globe-*` / `--arc-*` tokens with `getComputedStyle` and recolours on a theme change without rebuilding the scene; the light theme draws it with normal blending (additive light vanishes on a light page). The radar sweep mixes the level colour with transparent (`color-mix`, 40% = the old `66` alpha). The only literal left outside the token blocks is the black of the glass rim's CSS mask, which is alpha-only. A vitest guard (Y5) fails on any colour literal in components, `lib/` or the rules of `styles.css`.
- Light look (first version, replaced the same day, see the next point): page #F3F3F1 with a black dot grid (1.25 px dots every 22 px at 14% opacity, `--dot-d` / `--dot-gap` / `--dot-alpha`), solid white panels with a soft border and shadow, darker verdict colours (red #C62828, amber #9A5B00, green #18794A, grey #5F6978, blue #1F66B8: 5.4-5.8:1 on white).
- Light look, reworked (2026-10-18, user rejected the first one as flat and "paper coloured"; references `docs/design/light-landing.html` and `light-result.html`): cool grey page #F2F3F5 with a 1 px dot every 22 px at 7% (rgba(22,24,29,.07)); hero halo `0 1px 18px var(--bg), 0 0 2px var(--bg)`; a soft wash of the page colour behind the hero, none on the result screen. Globe `--globe-style: shaded` (dark stays `flat`, pixel-identical): a shader on a full-radius core sphere (#F1F3F6 -> #E4E7EC at 70% -> #CDD2DA at 93% -> #B8BEC8 at the rim, by the sine of the view angle, plus a band of rgb(120,128,142) up to 42% along the top rim), a red glow #C8222A (.34 at the rim, .14 a third of the way out, 0 at 1.28 radii) worn by the same rim sphere as a second material measured in screen space, round land dots #111317 on a 15,000-point golden-angle spiral kept on land (1-degree grid from land.json, widened one cell), none inside India's outline, India's own dots in #C1121F, no outline lines, no ocean dots. Both dot sets are built once; the theme's is shown, so the toggle needs no reload. Result panels: verdict `color-mix(level 5%, #FBFBFC)` with a 24% border (`--lvl` from VerdictPanel), Why #F6F7F9, message #FFFFFF, Link #F3F6FA, What to do #F3F7F4, "Lowered from..." box rgba(255,255,255,.7). `--faint` #5D6573 -> #535A67 (the "try" label over the now darker globe was 4.25:1 at 390 px). **Known difference from the reference:** at 1280x800 the globe's top edge is about 8-10 px lower and its sides 8-18 px wider than the reference; at 390x844 within 1 px. The app keeps the camera unchanged and three.js draws the exact perspective outline (computed top 265 px, left 272 px), while the reference paints a circle (top 255, left 280) that only approximates it; the reference's own dots follow the exact outline and spill past its disc. The reference also tips the globe the other way (its rotX sign), so India sits lower there; the app keeps its own rotation.
- Dark look unchanged apart from the fonts: with the old fonts, the token move changed no text pixel against screenshots of the previous build; the globe's rim differs by at most 2/255 (its colour is now a shader uniform), less than two runs of the old build differ on the result screen.
- Toggle: a sun / moon button in the header. First visit: `prefers-color-scheme` (dark when the system has no preference). The choice is stored in `localStorage` (`scam-shield-theme`, every access in try/catch; with storage blocked the button works for the visit and the next visit follows the system). Without a stored choice the page follows system changes live. No flash: an inline script in `index.html` sets `data-theme` before the stylesheet and the app load. Switching cross-fades colours for 0.3 s, not at all with reduced motion. *(Replaced the same day by the theme-switch animation, below.)*
- Theme-switch animation (approved prototype `docs/design/theme-switch.html`, built 2026-10-18): dark -> light, a comet flies from the top-right to the bottom-left inside a bow shock (Billig hyperbola, nose radius 34 px, standoff 16 px) and the light theme exists only inside the shock; its cone opens 34 degrees in total and, once the comet has left (80% of 2.4 s), opens out to ~88 degrees each side. Light -> dark, 2.6 s: a black hole opens by the switch (at least 110 px from the edges), the lit area shrinks into it along the prototype's wobbling `edgeR()` edge (radius = farthest corner x (1 - k^3)), ~320 light streaks fall in, the ring brightens as it feeds, a flash at 86-98%, and the hole closes. Both: a hexagon shield (1.1 x the globe's radius) flares as the edge passes. Built on View Transitions with the real page and the real three.js globe (held still while it runs, so it changes along the page's edge with no lag); details in `frontend/CLAUDE.md`. Reduced motion or no View Transitions: instant. "Paste it here." in the hero subtitle turned red at the same time (`--paste-red`): dark `--red` #FF3B3B; light #B91C1C, not `--red` #C62828, which measured 4.31-4.49:1 over the light globe at desktop sizes (AA needs 4.5:1; 4.57-4.70:1 counting the subtitle's halo, which `e2e/contrast.mjs` strips): the user chose the darker red (4.9:1 there).

### Checks

vitest `src/lib/theme.test.tsx` (Y1-Y5) and `src/lib/themeSwitch.test.ts` (W1-W4, the switch's geometry); `frontend/e2e/theme.mjs` (T1-T6: system setting both ways, toggle + reload, no flash with the app's JS and CSS blocked, blocked storage, reduced motion (instant; with motion it animates), the globe repaints); `frontend/e2e/switch.mjs` (S1-S8: durations, frame times, the edge through the globe and the 34 degree cone under Playwright's clock, double clicks, a hidden tab, a resize, nothing left behind, no errors or requests); `e2e/axe.mjs` (axe-core 4.13.0 colour-contrast, both themes, home + Jio result at 390 / 1440: 0 violations; it judges 60-61 of the ~71 result-screen texts in light and treats the dark glass over the globe as "incomplete"); `e2e/contrast.mjs` (rendered-pixel AA, now both themes: 238 / 238); `e2e/overlap.mjs` (both themes: 42 / 42 runs).

## D27: MuRIL as the app's text head

**Status: built 2026-10-21 (user request; plan approved with one change, the Suspicious flag policy below).**

### Choice

| | TF-IDF baseline | MuRIL plain (chosen) | MuRIL aug |
|---|---|---|---|
| val F1 at Likely | 0.930 (splits-v2 refit) | 0.951 | 0.955 |
| internal test F1 / real-only F1 | 0.897 / 0.885 | **0.918 / 0.906** | 0.891 / - |
| test false alarms / missed scams | 81 / 237 | 112 / 150 | 129 / 215 |
| adversarial recall at Likely (1,862 held-out variants) | - | 0.941 | **0.885** |
| CPU per message / size | 2 ms / 8 MB | 59 ms / 950 MB | same as plain |

Sources: `reports/eval_muril_v2.md`, `reports/eval_muril_aug_v2.md`. The augmented model fails the rule fixed before its test results (aug only if val F1 >= 0.946 AND adversarial recall >= 0.96). The internal test split informed this choice between heads, so it is no longer an untouched comparison for these models; the final real-message test set is untouched.

Costs that come with MuRIL: more false alarms on test (50 of the 112 from one test-only benign UPI-collect template); Kannada AUROC 0.878 vs 0.930 (synthetic rows); long sources only seen through their first 128 tokens.

### Calibration, cut-offs, meter (all fitted on val; `src/calibrate_text_head.py`, `reports/calibration_muril_v2.md`)

- **Temperature** T = 1.507 (val log-loss 0.105 -> 0.086, Brier 0.0201 -> 0.0193, ECE 0.018 -> 0.009). Test, reported only from the cached predictions: Brier 0.0441 -> 0.0420, ECE 0.042 -> 0.027.
- **Cut-offs**: the same rule on calibrated val scores: Suspicious 0.103, Likely scam 0.436 (raw 0.037 / 0.405); 0 val levels change.
- **Suspicious flag policy** (fixed on val before the demo was re-run): MuRIL may not flag more val benign messages at Suspicious-or-above than the app's TF-IDF baseline. Baseline 4.06% (scam recall at Suspicious 0.952), MuRIL 1.56% (0.951): the policy did not move the cut-off.
- **Meter** (`risk.curve` with `meter_ends`): Suspicious cut-off -> 30, Likely -> 70, linear in log-odds, calibrated p 0.0140 -> 0 and 0.9885 -> 100. With percentile ends the meter does not depend on T. On val 78.0% / 0.5% / 21.5% of messages land in 0-29 / 30-69 / 70-100 on their text score: the scores are bimodal, so middle values only appear where the model is unsure or where a rule / link lifts the level to a band floor. The baseline keeps D24's linear curve.
- Stored in the bundle's `shield_meta.json` (`calibration` block); `MurilScorer` refuses a bundle without it, a smoke / `--limit` run or another `textprep`.

### Demo set (illustrative; `reports/demo_check.md`, locked per head in `tests/test_demo.py`)

| id | TF-IDF: verdict / score / meter | MuRIL: verdict / score / meter |
|---|---|---|
| d01 digital arrest | Likely scam / 0.982 / 98 | Likely scam / 0.988 / 100 |
| d02 KYC link | Likely scam / 0.986 / 99 | Likely scam / 0.989 / 100 |
| d03 UPI refund | Likely scam / 0.916 / 93 | Likely scam / 0.988 / 100 |
| d04 job task | Likely scam / 0.956 / 96 | Likely scam / 0.988 / 100 |
| d05 electricity | Likely scam / 0.986 / 99 | Likely scam / 0.988 / 100 |
| d06 delivery fee | Likely scam / 0.909 / 92 | Likely scam / 0.987 / 99 |
| d07 investment | Likely scam / 0.879 / 89 | Likely scam / 0.988 / 100 |
| d08 lottery | Likely scam / 0.974 / 98 | Likely scam / 0.988 / 100 |
| d09 Hinglish OTP | Suspicious / 0.651 / 69 | Suspicious / 0.373 / 65 |
| d10 gambling promo | Likely scam / 0.927 / 94 | Likely scam / 0.988 / 100 |
| g01 bank debit | No warning signs / 0.162 / 11 | No warning signs / 0.014 / 0 |
| g02 OTP alert | No warning signs / 0.210 / 15 | No warning signs / 0.014 / 0 |
| **g03 delivery done** | No warning signs / 0.282 / 20 | **Suspicious / 0.162 / 41 (known miss)** |
| g04 friend chat | No warning signs / 0.094 / 7 | No warning signs / 0.014 / 0 |

g03 ("Your Amazon order has been delivered. Rate your delivery experience in the Amazon app.") is accepted as a known miss under the policy above rather than moving a cut-off for one made-up message.

### App

- `shield.messages.text_head.MurilScorer`: loaded once; device `SHIELD_TEXT_DEVICE` (auto = MPS if available, else CPU); one forward pass at a time (lock); a warm-up call at load. `explain` is leave-one-word-out occlusion, reached only through `analyse(..., explain=True)`; the Gradio app that used it was retired on 2026-10-28 and the API never passes it, so it runs nowhere today and the UI shows rule / evidence reasons only (BUGS.md).
- `SHIELD_TEXT_HEAD=muril` (default) or `baseline`. With the bundle (git-ignored) or torch / transformers missing, one line on stderr and the baseline: Reports are then identical to before D27.
- `Report.meta.models["text"]` = `muril <sha8 of model.safetensors>`. Report schema unchanged ("5").
- Dependencies: torch 2.14.1, transformers 5.19.0, tokenizers 0.23.2, safetensors 0.8.0 in `.venv`; huggingface_hub 2.1.1 -> 1.33.0 (tokenizers 0.23.2 requires < 2), the same set as `.venv-finetune`.

## U1: helpline row, Chakshu copy flow dropped (2026-10-23)

D33 supersedes the language switch and makes the helpline row English only.

Status: decided by the user, built (frontend + the Likely scam advice text).

- On Suspicious and Likely scam, What to do now ends with one always-visible helpline row: label, `Call 1930` (`tel:1930`), `cybercrime.gov.in` (new tab), and a compact EN / हिंदी / ಕನ್ನಡ switch on the right (`components/Helpline.tsx`, strings in `lib/helpline.ts`). The "Get help" toggle is gone. The "call within one hour" hint is only the Call button's aria-label and title. `HELP_NEEDS_REVIEW`: Hindi true (not checked by a native speaker), Kannada false.
- **The "Copy & report on Chakshu" flow was dropped by the user. Do not re-add it**, nor the TS PII-mask port (`maskPii`) and link defanging (`defang`) that only it used, nor "Ask someone first".
- Backend advice (`src/shield/core/advice.py`), Likely scam: step 3 is "If you paid or shared details, call 1930 now."; the "Report it at cybercrime.gov.in." step is removed because the row has it. Suspicious never had that step. Report schema unchanged.

## C1: crt.sh off by default, platform lists, gambling additions (2026-10-23)

Status: built on the user's instruction after the live evaluation (`reports/eval_live_links.md`, commit 231db07). Edition 2 of that report re-scores the same sample offline (no network call: 0 names resolved, 0 connects, 3,228 logical calls all answered from `data/eval_live/netcache_2026-10-22.jsonl.gz`). **The "after" numbers were tuned on that same sample; they must be confirmed on a fresh pull, which is a separate task.**

**crt.sh (D2 / D23 fallback for R8).** In the evaluation crt.sh was asked 68 times (only for domains whose RDAP gave no date) and gave a usable answer 5 times: 66 of 68 failed on the first try (HTTP 429 34, timeout 32) and **63 of 68 (93%) were still unavailable after two retries**; R8 fired 0 times; the median call took 735 ms and the p95 2,531 ms, against a 2 s call limit and a 4 s message limit, so the check added delay and no signal. `live.registration()` now asks crt.sh only when `config.CRTSH_CHECK` is true (default false, env `SHIELD_CRTSH=1`). With it off a domain with no RDAP date shows no certificate row at all (it used to show "couldn't verify"). R8, its flag code and its tests stay in place; `tests/test_links_live.py` L5 checks both states. Verdicts of the 321 evaluation items: none changed because of this switch (R8 never fired).

**Platform lists** (`src/shield/links/platforms.py`, sources in the comments there). 12 shorteners (the 3 seen in the eval, `zd.lc`, `g5.lu`, `lnk.ink`, plus 9 well-known ones added from memory, not checked against a list because this task was offline); 19 dynamic-DNS suffixes and 5 site-builder domains (all but `craftum.io` are in the private section of the Public Suffix List bundled with tldextract, checked by L15). Shorteners follow D3: the destination is shown only after the expand button, and the 12 hosts are now also allowed for that one button request (`net.add_expand_hosts(SHORTENERS)`). Dynamic-DNS and site-builder domains become free hosting: "Can't judge by domain", with the subdomain checked for brands and scam keywords. **Effect on the 10 misses: 0 become flagged, 6 move from "No warning signs" to "Can't judge", 4 are unchanged** (old ordinary domains with no signal). One phishing link that the URL model used to flag as Suspicious is now "Can't judge" (recall 73 -> 72 of 96). A maintained shortener list (github.com/PeterDaveHello/url-shorteners via raw.githubusercontent.com, already in `net.UPDATE_HOSTS`) can be wired into `update_link_lists.py`; not done, it needs a network run.

**Gambling.** The 8 sites BUGS.md names (`sportpesa.com`, `msport.com`, `bingoplus.com`, `tippmix.hu`, `skyvegas.com`, `pocketoption.com`, `szerencsejatek.hu`, `juan365.com`) are `GAMBLING_ADDED` in `shield/links/gambling.py`, merged into the lookup at load time (basis `list`) so a rebuild of the git-ignored TSV keeps them. Source: BUGS.md "Gambling lookup: known gaps (1)", found by eye and never opened; the user's instruction of 2026-10-23. `pocketoption.com` is a binary-options broker that BUGS.md counts with the betting sites; `szerencsejatek.hu` is the Hungarian state lottery operator: G1 counts licensed operators. Result: 8 of 8 unlisted sites Suspicious in the honest setting (7 changed; `szerencsejatek.hu` was already Suspicious). `tests/test_gambling.py` G21.

## C2: what the URL model alone may do (decided (b), 2026-10-23)

Status: **decided by the user: variant (b), built 2026-10-23** (tests L16 / L17 in `tests/test_links_live.py`). It was proposed on the 96 + 200 links of the 2026-10-22 evaluation, honest setting (OpenPhish, URLhaus, Tranco off), `reports/eval_live_links.md` section 10. Not confirmed on a fresh pull.

| Variant | Phishing flagged (of 96) | Phishing Likely scam | Benign flagged top 10k / 100k-1M | Benign Likely scam (of 200) |
|---|---:|---:|---:|---:|
| (a) pre-C2 | 72 | 35 | 9 / 20 | 3 |
| **(b) URL model alone: at most Suspicious (the app)** | 72 | 15 | 9 / 20 | 0 |
| (c) URL model alone: nothing, weight only with a link-check flag (not chosen) | 29 | 15 | 1 / 1 | 0 |

What was built. In `router.analyse`, after a link's background checks: a link of kind "model" (scored by the URL model) with no red flag (R1-R9) and a model level above `config.URL_ALONE_MAX_LEVEL` (1; `SHIELD_URL_ALONE_MAX=2` restores the old behaviour) gets `base_level = level = 1`, `verdict = "Suspicious"`, `url_capped = True`; the report adds the sentence "The website-name check rates this link higher, but no other check agreed, so it is shown as Suspicious." to the link's `model.url` evidence (contract unchanged). A link with a red flag keeps the model's level, so flag + model can still reach Likely scam. The cap is per link; the fusion is unchanged, so a message whose text head also says Suspicious is still Likely scam (two heads agreeing), which is not the URL model alone. The live checks run after the offline answer, so a link that is capped in the first answer is uncapped when a live check raises a flag ("Raised after the website checks").

Shortener list. `src/update_link_lists.py --only shorteners` downloads `raw.githubusercontent.com/PeterDaveHello/url-shorteners/master/list` through the update path (host already in `net.UPDATE_HOSTS`; CC BY-SA 4.0, credit the repository; the file `data/final/linklists/url_shorteners.txt` is git-ignored and not redistributed). Run once on 2026-10-23: 1,454 domains (log: `data/eval_live/run_log_shorteners_update_2026-10-23.txt`). `platforms.load_downloaded_shorteners()` merges them into `SHORTENERS` at import and keeps the hand-added ones (10 of the 36 hand-listed shorteners were not on the list, e.g. `zd.lc`, `g5.lu`, `lnk.ink`); 9 entries that are already user-content / free-hosting platforms (`youtu.be`, `t.me`, `wa.me`, `fb.me`, `lnkd.in`, `on.fb.me`, `forms.gle`, `discord.gg`, `1drv.ms`) and 2 that are whole websites (`dw.com`, `ibb.co`) are excluded (`SHORTENERS_EXCLUDED`). 44 of the list's domains are in the Tranco top 10k, so some benign brand short links (e.g. `apple.news`) now read "Can't judge" instead of "No warning signs" (1 of the 321 eval items). Short links stay under D3: nothing is expanded except on the user's button press. With the file missing the app knows only the hand-written lists.

## C3: cutting the URL-model false alarms further (decided (e), 2026-10-23)

Status: **decided by the user: (e), built 2026-10-23** (tests L18 / L19 in `tests/test_links_live.py`; `reports/eval_live_links.md` section 10, `reports/exact_brand_scan.md`). **Numbers come from the same sample the changes were looked at on and must be confirmed on a fresh pull.**

Why (e): it removed 13 of the 29 benign false alarms (29 -> 16 of 200; top 10k 9 -> 4, 100k-1M 20 -> 12) for 9 lost scams, against 16 lost for the age gate (d) at the same 16 false alarms; and its parameter, 0.662, was picked on the URL head's own validation split (4.97% benign flagged there; the old 0.537 had 9.5%), not on this sample. The age gate fails on pages hosted on platforms, whose registered domain is the platform's old one.

| Honest setting, 96 phishing + 200 benign | Phishing recall | Likely scam | False alarms top 10k / 100k-1M | Scams lost vs (b) |
|---|---:|---:|---:|---:|
| (b) the app before C3 (threshold 0.537) | 72 (75%) | 15 | 9 / 20 | 0 |
| (e) threshold 0.662 | 63 (66%) | 15 | 4 / 12 | 9 |
| (e) + R10 | 69 (72%) | 16 | 4 / 12 | 3 |
| (e) + R10 + nine platforms as FREE_HOSTING (the first C3 commit) | 61 (64%) | 16 | 4 / 12 | 11 |
| (e) + R10 + nine platforms as USER_CONTENT (the app now) | 69 (72%) | 16 | 4 / 12 | 3 |

R10 (`lookalike.exact_brand`, `exact_brands.json`, flag `R10`, floor Suspicious; counts with R4-R8 for R9): fires when the registered domain's first label (tldextract `top_domain_under_public_suffix`, as `link_domain`) equals a brand label exactly and the domain is not in that brand's `official` list. Exact label only: `robloxfans.com`, `pineapple.com` never fire (the substring / near-miss rule is R4 and is unchanged); a link R4 already flags is not flagged twice. 41 brands: Roblox, Amazon (25 country sites), the main Indian banks, UPI / payment apps (Paytm, PhonePe, BHIM, Razorpay, MobiKwik, Freecharge, BharatPe), delivery and shopping brands (India Post, Delhivery, Blue Dart, DTDC, Ecom Express, Xpressbees, Shadowfax, Ekart, Flipkart, Myntra, Meesho, Swiggy, Zomato, Blinkit, BigBasket) and IRCTC. **The official lists were written from the author's knowledge and the repo's `brands_india.json` and were not re-fetched from the brands' sites (offline task, no credits): re-check them.** User-facing sentence: "Uses the name <Brand> but is not <Brand>'s official website." Switch: `SHIELD_EXACT_BRAND=0`. It recovers 6 of the 9 scams (e) loses (the six `roblox.<other TLD>` pages); the other 3 (`skinsaway.lol`, `proboss.be`, `schwarzteam.eu`, scores 0.55-0.58) stay lost. False-alarm scan: 0 of the 200 benign eval domains, 0 of the Tranco top 10k (first run: `amazon.dev`, Amazon's own, added), 18 of the top 100k (other TLDs of Roblox, Zomato, Blinkit, BharatPe and `amazon.work`; ownership unverifiable offline, left flagged).

**Follow-up the same day (user request):** the eight platforms (edgeone.dev, 4everland.app, azurestaticapps.net, cloudworkstations.dev, crabdance.com, flazio.online, typedream.app, teleporthq.app) were first added to FREE_HOSTING, which cost 8 caught scams ("Can't judge", no benign false alarm removed), so they were **moved to USER_CONTENT** with backblazeb2.com (`platforms.PLATFORMS_C3_USER_CONTENT`): the URL model keeps its vote and the 8 scams are flagged again. Final row of the table above: (e) + R10 + platforms = **69 (72%) recall, 16 Likely scam, false alarms 4 / 12, 3 scams lost vs (b)**. The 18 Tranco-100k hits of R10 were checked in RDAP and DNS through `net.py` (`reports/exact_brand_official_check.md`, `scripts/verify_official_domains.py`): 7 added to the official lists (amazon.work, roblox.net / .us / .co.uk / .vn, zomato.durban, zomato.joburg), 1 clearly someone else's (roblox.com.bz), 10 unclear and still flagged (eight Zomato gTLD / ccTLD domains, bharatpe.in, blinkit.to; most likely the brands' own), waiting for the user.

## D29: multi-input checks

**Status: APPROVED 2026-10-30 with changes (listed below and in plan §11). Design only so far: no product code, and no data, model, split, threshold or frozen file was touched.** D28 stays reserved for the splits-v3 app switch (`docs/plans/splits_v3.md` §5). The full design, the rule tables with tests, the upload-safety design, the adb steps and the cut-line are in [plans/multi_input.md](../plans/multi_input.md).

**App file implementation note (2026-11-24).** The approval below records the original design. `93ddf10` introduced lookup and bounded static parsing, `f20f0f5` added base-only XAPK/APKS analysis, `16ab13c` added the isolated worker pool, `ae27c9c` added signature verification and `dfc052d` added client-disconnect cancellation. The current App file contract supersedes the original parser design and D29.4–D29.5. It uses a 100 MiB upload cap, counts split APKs from the directory and gives signer matches and verified signatures no warning exemption. See the [App file contract](../apk_checks.md#scope-differences-from-older-plans).

**Changes made at approval (2026-10-30).** (1) AP11 matches whole tokens only; a file-name hit is Suspicious, Likely scam comes only from the questionnaire answer (invitation, bill / challan, KYC / bank update, parcel / courier, reward / cashback / refund); test AT61 (`Kirana Billing.apk` is not flagged). (2) The APK worker's memory watchdog is written per platform (`ru_maxrss` is bytes on macOS, kilobytes on Linux; any other platform refuses to start the worker), and the no-write / no-socket tests (AT56, ST01-ST10) are worded as Python-level checks that do not cover native libraries. (3) UP15 (No warning signs found for a request the user started) needs no other rule to have fired, R2 and the OTP rule included. (4) **W5 fallback: if splits-v3 val is not available by the end of 3 Nov, or a hook fails the val gate, the message hooks UP16-UP18 ship switched OFF.** They land off by default; only a commit that cites the gate report switches one on, by the end of 4 Nov. (5) SHOULD order W9, W13, W11, W10, W12 (W12 required if W11 lands). (6) The 50 MB APK cap stays, and the Can't judge reason says why. (7) The free-mail list gained Indian providers and is shown for review (D29.13 pending the user's OK).

**What it decides.**

- **Inputs:** six tabs (Message / Link / Email / Payment-UPI / App-APK / Screenshot) over the one existing result page (verdict, meter, radar, Why, What to do, helpline row). The Message tab routes a bare link, a bare UPI ID or a `upi://` string, with a notice; only inputs the message engine already calls Can't judge are routed, so `router.analyse` (what `eval_real.py` scores) is unaffected by routing.
- **Transactions / UPI** (`src/shield/transactions/`): rules only, UP1-UP21. Core rule: entering a UPI PIN, scanning a QR or approving a request never receives money (R2 unchanged; UP8 / UP9 for QRs, UP13 for requests, UP16 / UP17 in messages). "Someone sent me a payment screenshot" is always Can't judge, and nothing is uploaded. Three message hooks (UP16 scan-to-receive, UP17 approve-to-receive, UP18 credited-by-mistake) floor at Suspicious like R2, count as a hard-risk signal, pass a pre-registered val gate (plan §8.3, splits-v3 val incl. POOL-val; never `data/real/`) and are merged before the 5 Nov real-test run; with no splits-v3 val by the end of 3 Nov, or a failed gate, they ship OFF.
- **Apps / APK** (`src/shield/apps/`): AP1-AP16. Package / name lookup against `catalog.json` (official package, publisher and signing-certificate SHA-256, every value collected by the user via adb with a date; empty = those rules off); a no-upload questionnaire (an app file sent as an invitation, bill, challan, KYC update, parcel or reward = Likely scam; such a word as a whole token of the file name = Suspicious); static APK analysis (manifest, permissions, components, certificate) with androguard 4.1.4 in a short-lived child process: 50 MB cap, magic bytes, byte budgets against zip bombs, a 10 s timeout, a memory watchdog (macOS refuses `setrlimit`, measured), no disk, network or logs. Never installed, run or emulated.
- **Email:** subject + body through the message engine, plus sender rules (brand display name on free mail, an address in the display name, look-alike sender domain, Reply-To elsewhere), the topmost `Authentication-Results` line read as given (no DNS), and attachment names (`.apk` Likely scam; `.html` / `.htm` / `.zip` / `.iso` / `.exe` Suspicious). Long-email windowing is pre-registered and chosen on splits-v3 val only, after 6 Nov. Report line: validated on public email datasets (val), not on real Indian email.
- **Contract:** Report schema "6" (`Report.input`, `Report.details`, a non-link fact sheet in the existing `Fact` shape).
- **Unchanged:** the four levels and raise-only rules (two flagged exceptions, approved with the plan: D29.4 and UP20, plan §2.4), the D5 language cap, every existing message and link rule, `net.py` and its allowlists, `textprep.model_text`, the models, data and splits, `data/real/real_test_v1.csv`.

**Sub-decisions** (approved 2026-10-30 as recommended, with the changes marked; numbered as items 1-14 of plan §9):

| # | Question | Decided |
|---|---|---|
| D29.1 | Scope and cut-line | MUST W1-W8 (~36 h): contract v6, tabs + Link tab, payment text checks + payment proof + Payment tab, message hooks (val-gated, by 4 Nov, else OFF), app lookup + questionnaire, email-lite, docs. **Build order W1, then W5.** SHOULD (~22.5 h), **in the order W9 (NPCI handle list), W13 (email headers), W11 (APK upload), W10 (QR decode), W12 (fresh-session review; required if W11 lands)**. LATER: windowing, embedded APK links, UPI IDs inside messages, Hindi / Kannada copy, Bharat QR |
| D29.2 | Level of a UPI ID / QR / request with no rule hit | Can't judge (only a payment app can show who owns an ID); No warning signs found only for a request the user says they started |
| D29.3 | Floor of UP16-UP18 | Suspicious, as R2 (D16) |
| D29.4 | A verified catalog match (package + certificate) makes an APK No warning signs found and skips AP4-AP11 | yes: a file can only carry the bank's certificate without its key, and Android refuses a signature that does not verify |
| D29.5 | APK size cap; app bundles | 50 MB, **and the Can't judge reason for a larger file says why** (in-memory read, 10 s / 768 MB budget; plan §4.2); .xapk / .apks out of scope (Can't judge) |
| D29.6 | Where uploads are parsed | a short-lived child process per file, not the API process |
| D29.7 | New dependencies | androguard 4.1.4 (`--no-deps`), apkInspector 1.3.7, asn1crypto 1.5.1, cryptography 50.0.2, cffi 2.1.1, pycparser 3.0, lxml 6.1.3, loguru 0.7.3, colorama 0.4.6, zxing-cpp 3.1.1 (all with macOS arm64 / Python 3.13 wheels on PyPI, checked 2026-10-30) |
| D29.8 | Schema "6" timing | before the D28 switch on 4 Nov, so the fixtures are regenerated once |
| D29.9 | Attachment types beyond the brief's list | not for 6 Nov |
| D29.10 | Email windowing | approve the protocol (plan §5.2); head-only for 6 Nov |
| D29.11 | "Did you start this payment?" in the Payment tab | yes |
| D29.12 | Meter for inputs without a text score | keep D24's band floor for 6 Nov |
| D29.13 | Free-mail domain list | **Approved by the owner 2026-11-16:** built-in, non-exhaustive 29-domain list; EM2 enabled. Exact list and coverage limits: [email build plan](../plans/email_build_v1.md#d2913-approved-2026-11-16). |
| D29.14 | Screenshot tab and the paste box's screenshot button | keep both. **Superseded by D29.15 (2026-11-03).** |
| D29.15 | Tabs and screenshot modes (recorded 2026-11-03; supersedes D29.14 and the six tabs of plan §6.1) | **Four tabs:** SMS / Email, Link, Payment / UPI, App / APK. **A screenshot mode inside each tab instead of a Screenshot tab.** SMS / Email has an Email toggle (Subject, Body, optional "Sender, reply-to, attachments and headers"; until W7 the email goes to today's `/api/analyse` as subject + blank line + body, the optional fields are not sent). **Payment = "UPI ID or payment request" + Screenshot.** Not decided, so plan §6.2 stands: the payment screenshot is **not uploaded** (its fixed explanation), and the App tab has **no Screenshot mode** ("Name or link" + "App file"). **Headlines:** "Is this message a *scam*?" / "Paste it or add a screenshot."; "Is this link *safe*?" / "Checked without opening it."; "Is this payment *genuine*?" / "Check a UPI ID or a screenshot."; "Is this app *real*?" / "Check it before you install." (the accent word in Libre Baskerville 700 italic, added to D25's faces for it). **The four tabs also sit on top of the result page**, showing what was checked; clicking one goes back to home on that tab. Design: `docs/design/tabs-home.html`, `docs/design/tabs-result.html` |

**Values** (plan §9 items 15-21, answers in plan §11; nothing is guessed, and every value needs a source URL or method and a date). (a) **NPCI circular on P2P collect requests** (the user's reference NPCI/UPI/OC/220/2025-26, 29 Jul 2025, effective 1 Oct 2025): the official PDF is fetched once from npci.org.in, its URL and date recorded, and used in the UP13 / UP14 wording; if the official text differs, the work stops and the user is told. (b) **cybercrime.gov.in "Report & Check Suspect -> Check suspect (mobile, email etc)"**: a link in the help row, for UPI results only; never queried, the ID never sent; the exact URL comes from the user. (c) **NPCI UPI handle list**: the official NPCI page is fetched once, URL and date recorded (the 79 handles in `pii.UPI_HANDLES` have no recorded source or date, so they are not used as facts; BUGS.md entry). (d) **adb catalog**: the user, later; 6 apps first, only apps already on family phones. Still open: the Bharat QR specification (LATER), the `GOVT` / `PAY_APPS` word lists, the Hindi / Kannada reviewers (D15).

**Approval means:** build in the order of plan §8.4: **W1, then W5**, then the rest of MUST, then SHOULD (W9, W13, W11, W10, W12). Each work item is planned (file list and tests shown to the user) before any code, and committed on its own; nothing is pushed without the user's word, and nothing under `data/real/` is touched. Nothing runs on approval by itself; the message-hook val gate (plan §8.3) runs on splits-v3 val (incl. POOL-val) only, never on `data/real/real_test_v1.csv`.

**Email implementation (2026-11-16).** [W7/W13 implementation decision](email-w7-w13.md) records the header precedence, privacy limits, constructed-case evidence and the owner-approved D29.13 activation on 2026-11-16. The public-dataset statement above describes a planned validation gate, which has not been run for this implementation.

## Payment slice 1: offline provenance and approved copy (2026-11-06)

**Decision: approved by the user for the 20 November 2026 evaluation.** This explicit slice supersedes incompatible Payment wording and build scope in D29 and the older multi-input plan. Offline operation is the committed deliverable. Implementation is confined to the existing Payment fact sheet and focused tests. No instruction file (`AGENTS.md`, root or nested `CLAUDE.md`, or `codex skill.md`) is changed; this decision is recorded here only. Work stays on the current branch, in one thread, without a commit, merge or push.

- **Handle association:** label `payment app (inferred from handle)`. Show only the existing `handles.lookup()` value; otherwise `Unknown`. Attribute mapped values to the local mapping and mark them unverified. A bank-looking suffix, including a mapping whose display text names a bank, never populates **Linked bank**, which always says `Not verified`.
- **Recipient type:** display-only, without changing detection evidence, rules, thresholds, verdicts or risk scores. A supplied payee name containing `Pvt`, `Ltd`, `LLP`, `Enterprises`, `Traders` or `Stores` as a case-insensitive whole word (surrounding punctuation allowed) gives `Appears to be a business`. Show the actual matched word and its source: `Business word 'Traders' in the supplied payee name — unverified.` State that a business word does not establish business registration. This takes precedence over mobile-style evidence. Otherwise reuse `transactions.vpa.phone_number()` (ten ASCII digits starting with 6–9): `Appears to be a person`, with `Mobile-number-style value before @; no business evidence found — unverified.` State that this does not establish ownership or that the holder is an individual. Everything else is `Unknown`; no name-style, gender or language inference.
- **Existing fields and provenance:** the internal `PaymentInput` already accepts `payee_name`, `amount` and `note`; render them when supplied. Name is labelled `Supplied payee name`, with `Supplied with the payment details; not independently verified.` The existing public Payment path accepts text and the started answer only; it does not extract these metadata fields from request text. No user-reported-name input exists, so none is added. If one is added in a later slice its label must be `User-reported from your UPI app`, distinct from registered name, without persistence or external transmission.
- **QR name and MCC:** neither is extracted or represented by the current Payment input model; both show `Unavailable`. A supplied payee name is not relabelled as QR data. The approved MCC business-evidence path is conditional on an already extracted MCC, so it cannot run in this slice without inventing extraction. Once QR fields are actually available in a later slice, their provenance must say `Supplied in the QR code; not independently verified`, and MCC business evidence must say `Merchant code supplied in the payload — unverified.` Missing fields must stay unavailable.
- **Registered name:** always `Not retrieved. Check the registered name in your UPI app's Pay to UPI ID screen and stop before paying.` It is never populated from the local part, supplied payee name or a user-reported name.
- **Every Payment result:** the existing details-note area shows `A registered name or merchant status does not prove legitimacy. Scammers may use mule accounts.` This includes partial, empty and malformed-input Reports and the fixed payment-proof result. Payment proof now has a fact sheet containing only unavailable identity fields; its fixed verdict, reason and advice remain unchanged. HTTP validation errors remain errors, not fabricated payment Reports.

**Handle-kind follow-up (2026-11-06):** each of the 30 existing local entries now has a `kind` field (`app` or `bank`), classified only from its existing mapped name. This supersedes the uniform handle-association label above: `app` keeps label `payment app (inferred from handle)`, the mapped name, and its existing local-mapping/unverified explanation. `bank` uses label `handle suffix (inferred from handle)`, the mapped name, and exactly `This suffix is associated with a bank name. It does not show the linked bank.` Unknown suffixes retain label `payment app (inferred from handle)`, value `Unknown`, and the existing explanation. **Linked bank** remains `Not verified` in every case. No names or suffixes are added or corrected; `lookup()` still returns the mapped name. The list remains an incomplete, unsourced placeholder (`COMPLETE = False`); kind describes the displayed name, without verifying any association or linked bank. No ambiguous mapped names were found.

| Suffix | Existing mapped name | Kind |
|---|---|---|
| `ybl` | PhonePe | `app` |
| `ibl` | PhonePe | `app` |
| `axl` | PhonePe | `app` |
| `okaxis` | Google Pay | `app` |
| `oksbi` | Google Pay | `app` |
| `okhdfcbank` | Google Pay | `app` |
| `okicici` | Google Pay | `app` |
| `paytm` | Paytm | `app` |
| `apl` | Amazon Pay | `app` |
| `yapl` | Amazon Pay | `app` |
| `upi` | BHIM | `app` |
| `ikwik` | MobiKwik | `app` |
| `freecharge` | Freecharge | `app` |
| `sbi` | State Bank of India | `bank` |
| `icici` | ICICI Bank | `bank` |
| `hdfcbank` | HDFC Bank | `bank` |
| `axisbank` | Axis Bank | `bank` |
| `kotak` | Kotak Mahindra Bank | `bank` |
| `pnb` | Punjab National Bank | `bank` |
| `boi` | Bank of India | `bank` |
| `cnrb` | Canara Bank | `bank` |
| `idfcbank` | IDFC FIRST Bank | `bank` |
| `yesbank` | Yes Bank | `bank` |
| `indus` | IndusInd Bank | `bank` |
| `federal` | Federal Bank | `bank` |
| `unionbank` | Union Bank of India | `bank` |
| `barodampay` | Bank of Baroda | `bank` |
| `postbank` | India Post Payments Bank | `bank` |
| `airtel` | Airtel Payments Bank | `bank` |
| `jio` | Jio Payments Bank | `bank` |

**Placeholder-list limitation:** `transactions/handles.py` is still the existing short placeholder list, written from general knowledge, not a complete, sourced NPCI list. No handle or app association is added or corrected from memory. Displayed associations are local inferences, not verification of a linked bank, merchant registration, ownership or legitimacy.

**Boundaries:** no new request extraction (payer, payee, amount, direction or status), QR image decoding, EMV/Bharat QR or `upi://` field parsing, payment initiation, consumer-UPI-app automation, provider lookup, network flow, input control, persistence, external transmission, "Ask someone first" or Chakshu copy flow. Existing request rules and scoring are unchanged. Provider name lookup is a separate future task conditional on written approval by 12 November; no client, endpoint, key variable, allowlist entry, button, mock response or speculative framework is added now. At the time, Hindi and Kannada remained experimental and this slice introduced no new translation. D31 supersedes that scope.

**Verification scope:** only the explicitly approved backend test files (`test_payments.py`, `test_api.py`, `test_contracts.py`) run on each head with live checks disabled and model hubs offline. This is a coverage restriction, not a full-suite pass: unrestricted pytest is excluded because other tests invoke `eval_real.py` or access protected data. Frontend unit/build checks use existing dependencies and require no local listener. Synthetic Payment fixtures are generated from the engine and checked against it by the focused backend tests. No shared runtime file changes, so no golden comparison is required. Desktop/mobile layout, accessibility, contrast and browser behaviour remain unverified until the user runs `node e2e/axe.mjs`, `node e2e/contrast.mjs` and `node e2e/tabs.mjs` from `frontend/` and reviews the Payment screens; listeners are blocked with EPERM in the sandbox and no browser check is attempted.

**Verification results and deviations:** the original default-head command exited 1 (`22 failed, 40 passed in 10.25s`): the sandbox refused the dependency's normal `~/.cache/python-tldextract` lock, and the new preservation test compared an ID-only input with a supplied-name input, which have different existing routing kinds. The test setup was corrected to compare two supplied-name inputs; the full equality assertion outside `details` remains. The installed dependency explicitly supports `TLDEXTRACT_CACHE`; subsequent backend commands add only `TLDEXTRACT_CACHE=/tmp/scam-shield-payment-slice1-tldextract.AaHIwN`. `url_features.py` already uses `TLDExtract(suffix_list_urls=())`, so this writes only the bundled suffix cache, without networking or runtime edits. The corrected default run selected `muril` and exited 0 (`62 passed, 1 warning in 164.42s`); baseline exited 0 (`62 passed, 1 warning in 68.65s`). Both warnings concern physical-core counting falling back to logical cores. Frontend `npm test` exited 0 (`719 passed` across `14` files); `npm run build` exited 0 (TypeScript and Vite, `493` modules, with a JavaScript chunk-size warning). An initial discovery command referenced a nonexistent top-level `api/` directory; the actual `src/shield/api/main.py` path was resolved and inspected before implementation. All 16 starting tracked edits are preserved byte-for-byte; tracked diff metadata shows no forbidden-path change. No protected data was accessed, no test was skipped or weakened, and no browser or layout pass is claimed.


## Static APK backend slice (2026-11-07)

The user's bounded, offline, standard-library task supersedes incompatible D29
APK implementation choices for this slice. [The APK contract](../apk_checks.md)
documents multipart `/api/check?kind=apk`, streamed in-memory intake, metadata
answers, limits, synthetic validation and limitations. Report schema remains `6`;
existing JSON requests remain supported, with optional `loan_access` on the App
questionnaire. The existing frontend is not changed.

Only manifest and v1 certificate containers are read. Permission, copycat,
certificate-metadata mismatch, loan profile and optional user-supplied local RBI
list findings can raise concern; matches never waive findings. The list path is
`data/reference/rbi_digital_lending_apps.json`; it is never fetched or created.

D29.4's certificate-based exemption is not used: certificate bytes can be copied
without signing the APK. This restricted reader cannot verify the APK signature,
so it withholds `Matches the known app` and states fingerprint comparisons as
metadata only. D29's child-process/androguard/watchdog design is not implemented:
this slice uses bounded standard-library parsing in an API thread. The catalogue
stays empty; B1a contained no copycat implementation, so a bounded comparison is
added for the upload path. No dependency, data, model, message/link rule or
frontend changes are part of this slice. No commit or push is authorised.

## App name lookup: supplied RBI copy (2026-11-08)

Name lookup reuses `apk._local_entries` and `apk._name`, including the existing
1 MiB / 5,000-row bounds and complete-file validation. An exact package or exact
normalised label adds a neutral listing fact; no match explicitly says it is not
proof of a problem, and absent/invalid copies say `RBI list not checked`. Empty
normalised names cannot match. Supported store strings are parsed locally only.
See [the lookup contract](../apk_checks.md#optional-local-lists) for exact copy.

Every name-only result remains `cant_judge`, with no score or warning exemption.
The separate empty catalogue result retains its existing headline and navigation;
its internal source wording becomes `This app is not in the list held on this
device`. The limitation now mentions the supplied RBI copy and copied names.
No list is created, fetched or edited. APK upload behaviour and the shared loader
are unchanged. Synthetic API and frontend fixtures cover the new facts.

Verification: focused App/API/APK pytest **340 passed per head, exit 0**;
69-input message/link golden comparison **0 differences and 0 network attempts
per head, exit 0**; Vitest **750 passed, exit 0**; TypeScript **exit 0**.
[Verification details and deviations](../apk_checks.md#name-lookup-follow-up-verification--8-november-2026)
record the corrected test typing error, discovery-path error, unchanged session
model and absence of browser e2e verification.

## APK expansion P1: RBI recognition and optional source date (2026-11-08)

P1 supersedes the general listing disclaimer and the previous typed-package
`cant_judge` policy. Exact typed packages (also parsed supported store strings)
receive **No warning signs found** and the exact recognition line:
**Recognised: listed in RBI's directory of lending apps deployed by regulated entities.**
Exact normalised names remain **Can't judge**, with publisher-confirmation
advice and a stronger-package-check hint. Recognition is never fuzzy.
No-match and unchecked-list copy follow [the APK contract](../apk_checks.md#optional-local-lists).

Uploads keep the existing strongest-warning and monotonic questionnaire policy;
package recognition is a fact, without signer or identity verification.
Specific unlisted-loan and copied-label explanations remain. Source wording
uses only a validated, non-future UTC `built_utc` from the updater's sibling
metadata, read within 4 KiB. Its calendar date is the local build date.
Unusable metadata falls back to **Source: RBI directory copy**; unchecked
lists have no stamp. Existing Fact.source carries this, preserving schema 6.
No later APK expansion slice is implemented.

**Integration note (2026-11-24).** The sentence above describes the original P1 session. P1 and L1a were committed in `5d552d9` on 8 November, and the later expansion was committed in `09c29ed` on 9 November.

P0 browser checks are user-reported passes; counts are unavailable.
P1 browser checks remain NOT RUN. See the current
[worklog](../handoff/apk_scan_worklog.md) for commands and observed regression results.

## APK expansion L1a: manifest structure and H1–H14 (2026-11-08)

Prompt designed by **ChatGPT**. Implement L1a only using the existing bounded
binary-XML and DER readers, no new archive members or resource resolution.
Preserve schema 6, P1 recognition/source behaviour, existing warning IDs and
strongest-warning/questionnaire monotonicity. All new facts describe declared
capabilities or certificate metadata, never observed behaviour or authenticity.

[The L1a policy and evidence-ID mapping](../apk_checks.md#l1a-bounded-manifest-structure--8-november-2026)
record each H row, the explicit dangerous/SMS permission sets, conservative
alias/enabled/export/permission inheritance, resource uncertainty, and parser
budgets. H1/H3/H4/H5/H6/H11/H12/H14 are neutral alone; combination evidence
raises only the specified tiers. H5 adds persistence context without an invented
Likely scam escalation. H13 examines only the exact subject CN of issuer+serial
matched signer certificates; unreadable/ambiguous metadata grants no identity
claim. New budget exhaustion fails closed to the fixed Can't-judge report.

INFO-only uploads retain No warning signs found. Existing App detail rows also
show all new explanations, including those beyond the three-reason limit;
neutral explanations are in row values because the unchanged frontend hides
neutral `why` fields. This is content in the current layout, without the F1
redesign. Missing alias icons may inherit; they are never claimed effectively
iconless. Absent SDK values are not assigned zero. For export defaults only,
an absent target may use a known min SDK. Unknown/disabled alias targets do not
establish hiding; H7–H10 remain declaration checks even when disabled.

The current user prompt reports **P1 browser passes, counts unavailable**. That
updates the earlier P1 agent's NOT RUN record; L1a browser checks are separately
NOT RUN by this agent. The [worklog](../handoff/apk_scan_worklog.md) records
starting changes, exact regression results and remaining browser acceptance.
No later slice, data/model change, network access, install, subagent, commit,
merge or push is authorised or performed in L1a.

## APK expansion L1b: gambling wording and money-request answers (2026-11-08)

Authorised by the user's request to continue L1b of the APK handoff. Add bounded,
token/phrase-based G1 wording checks to typed app lookup and manifest label/package
analysis. Keyword-only findings are Suspicious and explicitly describe uncertainty;
RBI directory recognition cannot waive them. Rummy requires cash/earn wording,
so a book/rules app with rummy alone is a near-miss. Terms live in a data-only
Python module; no new runtime I/O, network access or APK members are introduced.

Add optional `deposit_to_play` and `advance_fee` answers inside the existing
JSON/multipart envelope, with the same yes/no/not_sure vocabulary as loan access.
Each yes raises the combined result once, capped at Likely scam; no/not_sure/omitted
answers never lower it. Unreadable uploads remain Can't judge. Add `telegram` as
a delivery source; G1 combined with WhatsApp, Telegram or a direct-link source
produces G4 at Likely scam. Schema 6 and existing loan/manifest checks remain.

G2 awaits L2's DEX/payment-intent evidence. Visible questions, the Telegram source
option and grouped findings remain F1; this slice updates only frontend API types
and multipart transport. No statement about gaming-law commencement or legality
is added: official verification could not run because web-search authentication
returned HTTP 401. No credits, dataset or hash-provider access were requested.

Verification and pending browser acceptance are recorded in
`docs/handoff/apk_scan_worklog.md`. L1b does not mark L1a's outstanding browser
acceptance complete. No commit, merge or push is authorised by this entry.

## APK expansion L2a: bounded standalone DEX string tables (2026-11-08)

Continue the APK handoff with an in-memory string-table reader, without decoding
or executing instructions. Select at most eight root classes*.dex members;
preflight and actual-inflate limits are 32 MiB each and 96 MiB total. Validate
relevant classic header/table/map ranges and MUTF-8 lengths. Support standalone
little-endian DEX 035/037/038/039/040; return the fixed Can't-judge report for
unsupported formats, malformed selected DEX or exhausted budgets.

Cap string IDs at 500,000 across the upload, retained encoded prefixes at 4 KiB,
repeated string-byte work at 32 MiB and map entries at 128 per file. Read compressed
memory extents directly with bounded output, local-header/central-directory
consistency, supported flags, complete stream termination and CRC checks. Drain
buffered inflater output with bounded decompress calls; do not use an unbounded
flush. No extraction, file persistence, extra network path or new dependency.

Retain only fixed marker counts and canonical example labels in the ephemeral
Manifest summary. The Report exposes neutral scan statistics and updated scope
wording, with schema 6 unchanged. L2a has no new behaviour verdicts. No raw string,
credential, phone, UPI ID or arbitrary URL excerpt is returned or logged.

The original no-I/O tests now include valid synthetic DEX metadata; malformed
DEX remains tested and changes intentionally from ignored metadata to the fixed
unreadable result. Existing manifest/questionnaire tiers and L1b edits remain.
L2b's behaviour/packing signals and F1's visible questions are separate slices.
Verification, the inflater-boundary fix and pending browser acceptance are in
`docs/handoff/apk_scan_worklog.md`. Nothing is committed, merged or pushed.

**Integration note (2026-11-24).** The status above describes the 8 November build session. L1b and L2a were included in `09c29ed` on 9 November.

## APK expansion completion: L2b, F1, L2c and L3 (2026-11-08 UTC)

The user authorised all remaining implementation in this chat, overriding the
handoff's one-slice-per-run scheduling suggestion. Existing protected data and
message/link runtime logic remain untouched; core/net.py is extended only for
narrow hash-report and explicitly approved training-data requests.

L2b interprets bounded DEX markers and directory metadata with the documented
D1–D10/Z1–Z2 combinations. Packing visibility caps a no-warning result at Can't
judge and never lowers warnings. Four exact library filenames are supported
based on primary APKiD source facts; no YARA rules, malware samples or tools are
installed or executed. The unverified libexec.so example is not asserted.

F1 exposes optional deposit/advance-fee questions and Telegram, groups all App
findings under six headings, and retains the existing themes and motion. Hash
consent is upload-only, default-off and reset on a new file/result. The result
copy distinguishes unreadable from protected code and discloses a hash attempt.
Other tabs keep their original reasons rendering. A15's exact one-422 allowance
is unchanged. Rehearsal files are non-installable synthetic ZIPs only.

L2c selects VirusTotal's public file-report API for this non-commercial student
project. Only a SHA-256 GET path is allowed; no files, answers or extra parameters
are sent. A server feature flag, server environment key, explicit live-approval
flag and per-check opt-in are all required. Local per-process 4/minute and
500/rolling-day limits, two-second timeout, response cap and no-retry fallback
apply. Mocked tests pass; no live API call or credits have been used. A first live
call still needs the user's explicit approval and environment key.

For L3, the user explicitly approved UCI TUNADROMD's pre-extracted CSV under CC BY
4.0 and local training. Only that feature table was downloaded through net.py;
no APKs, private messages or real-test evaluation were accessed. The permission-
only model uses 209 aligned features and profile-grouped splits. It passed its
registered trivial-baseline gate, with held-out ROC AUC 0.868, AP 0.751, recall
0.323 and FPR 0.0177; confidence intervals, counts and limits are in
reports/apk_classifier_v1.md. Runtime contributes at most one Suspicious signal.
The frozen bundle can be rebuilt from training rows plus the recorded recipe
without rescoring validation/test data; an exact-JSON reproduction passed.

Local model/data artifacts stay ignored by Git. No staging, commit, merge or push
is authorised by this decision entry. Final checks and browser outcomes are in
docs/handoff/apk_scan_worklog.md.

### APK Lv1a (2026-11-22)

Use eight core lending terms for a loan-disguise finding. Keep the full lending vocabulary for the existing loan profile and directory checks. Rummy wording alone is informational. An unrelated package can raise the verdict. Read resources first, then web and other sniffed text within the archive limits. Report coverage counts and cooperative deadline expiry. Allow 75 seconds for the multipart upload. Defer SDK attribution to Lv3c and process isolation to Level 4.

### Lv1a-F6 gambling wording as evidence (2026-11-22)

The Lv1a owner scan found betting and deposit or withdrawal wording across app text, while the visible reasons omitted both. This revises the 9 November card-only decision. Qualifying bundled or resource wording in both phrase families produces a priority Suspicious reason under G1, even across files. Betting wording alone or only in code strings is Noted. Content alone reaches Suspicious at most. The Gambling card retains its same-window Strong threshold.

### Lv1b threat categories, evidence records and coverage (2026-11-22)

Every finding of the APK upload path is held as an internal `EvidenceRecord` with one of the ten approved threat categories (or none, which is supporting information), a fixed source and a coverage status; the Report is rebuilt from the records and stays byte-identical to before. Owner answers: Q1, coverage and the category summary stay internal in Lv1b and the `coverage_<part>` facts come with Lv1c; Q2, a part with no members (no DEX file, no text candidates) is `complete` with a zero count, so no verdict changes, and the DEX-less "No warning signs found" case is a Lv3a fix; Q3, ids that raise the level without naming a threat (`ap11_context`, `ap11_filename`, `delivery`, `permission_profile`, `hash_malicious`, `debug_certificate`, `old_target_dangerous`) are supporting information, and Lv1c shows a fallback line when the category summary is empty for a Suspicious or Likely scam file; Q4, `label_package_mismatch` is supporting information and `loan_disguised` maps to `loan_predatory`. Categories supported only by DEX-string evidence (for example `dropper_loader` from `dex_loading`, `device_control` from `dex_shell`) are shown as weaker or withheld in Lv1c until Lv3c attributes code to the app or an SDK (live-check finding F2). Design: `docs/plans/apk_lv1b_design.md`.

**Q2 follow-up (2026-11-24).** Superseded by Lv3e-2 (`5fc0f91`). A readable APK or selected bundle base without supported DEX receives Can't judge if it would otherwise be clean, and both DEX coverage rows are marked `not_assessed`. See the [missing app code policy](../apk_checks.md#lv3e-2-missing-app-code).


### D39 — Web reviews for standalone links (2026-12-06)

Only a live `POST /api/check` with `review_lookup=true`, kind `link` or `auto`, and an input classified as a link that consists of one whole URL can read or queue reviews. Message, email, OCR, QR, APK and payment flows bypass reviews. The worker sends an authenticated POST to `api.dataforseo.com/v3/serp/google/organic/live/advanced` with a 30-second default timeout. Use `<registered domain> reviews` or `<full hostname> reviews` on a shared platform. Use the leftmost label for discussion matching. For an already expanded short link, use the destination's registered domain. Skip unresolved shorteners, IP hosts, marketplaces and targets in the local Tranco top 10,000.

Direct loopback peers may use reviews by default. Remote and unverified clients need `SHIELD_REVIEW_ALLOW_REMOTE=1` to read or queue reviews. `SHIELD_LIVE_CHECKS=0` disables review reads and dispatch. Unset `SHIELD_SELLER_REVIEWS` and restart the API to turn off the feature.

A low Trustpilot rating counts only for an unambiguous `Trustpilot host › review › exact search domain or hostname` breadcrumb. An optional `www.` prefix is allowed. A conflicting domain in a title or distinct review paths suppress the rating. Discussion votes use normalized, deduplicated titles and a brand match at word boundaries, with optional spaces inside the brand. Warnings about copies and negated scam claims contribute no strong votes. A qualifying discussion signal or low rating floors the report and child at Suspicious. Review reasons use free slots after existing reasons. When all three slots are occupied, the floor still applies and the review evidence remains in `web_reviews` and the link child's evidence. The link's `sent` list discloses a dispatched search, including any attempt that failed after dispatch. Search-result links are never followed.

Two workers retain aggregates, reason lines, a matched rating and a UTC check date. Ready results can be reused for 24 hours, errors for one hour and quota denials until UTC midnight. Malformed provider data is an error. The reusable cache holds at most 5,000 domain keys. When full, it first purges all expired entries and can then evict the least recently used unexpired result. It never evicts pending work. Each eligible cache read or submission issues an opaque 15-minute ticket for that result, including quota denials. Up to 5,000 tickets are retained in memory, with the oldest evicted after expired tickets are removed. Active tickets can still poll an evicted or replaced result. `pending` means submitted, either waiting or running. Status polls use only the ticket and never start work. Titles, full URLs and client addresses are discarded from the review subsystem.

The owner's 5 December measurement was $0.002 per attempt and 9.6–15.3 seconds. The default cap of 50 attempts per UTC day implies $0.10 per uninterrupted process at that price. Under one lock, the worker reserves against the current UTC day immediately before dispatch and records the attempt. Failed calls after dispatch, including provider status `40101` and timeouts, count against the daily cap and may be billed. Shutdown cancels unstarted jobs and lets already dispatched requests finish. Each process has its own counter, which resets on restart. Rounds 1 and 1b use mocks.

Round 2 adds launcher origin proof. `run.sh` generates a fresh shared key and passes it to Vite and FastAPI as `SHIELD_PROXY_KEY`. Vite strips incoming forwarding and proof headers, then supplies the socket peer and shared key in `X-Shield-Client` and `X-Shield-Proxy-Key`. The API accepts the proof only from a loopback transport peer with the matching key. The attested peer must be `127.0.0.1`, `::1` or `::ffff:127.0.0.1`. Uvicorn header rewriting remains off and the launcher's unverified-proxy guard rejects requests without proof.

The Link tab's automatic live request opts in only for one user-entered link. Screenshot text retains its provenance until a hand edit, sample chips require a hand edit, and all other flows omit the flag. The visible result polls a pending ticket every 3 seconds for up to 45 seconds, suspending requests when hidden and aborting on navigation or a replacement result. A terminal answer updates the original report, link child and meter in place. The status endpoint returns Suspicious standalone-link advice from the same builder as the ordinary report when the floor applies. The page uses it if the report level rises, preserves existing reasons and shows overflow and the exact dispatch disclosure in Website details. Round 2 uses mocked responses and opens no provider connection.

Round 3 part B (2026-12-06) passed the pre-registered limit of at most one false warning on scored eligible real shops. The current setting gave 0 false warnings on 21 scored real shops and caught 1 of 21 scored scam shops (4.8%). An eligible shop with no usable response after one retry is listed separately by failure category and excluded from the pass rule. This applied to four real shops and one scam shop. The 54-setting sweep found no setting with a higher catch count, so scam talk still requires at least one strong title and at least two strong plus question titles in total. A low Trustpilot rating still requires at least 20 votes and a rating of 2.5 or lower. Tuning and scoring used the same shops, including the existing `msretro.com` fixture domain. [Offline evaluation](../../reports/web_reviews_eval_v1.md)

Provider status `40101` arrived in HTTP 200 responses and meant a search-engine failure with no usable results. Three of five first-attempt `40101` failures recovered on retry. One of four first-attempt timeouts recovered. A timeout after dispatch leaves the provider outcome and billing uncertain. The archive stores only status metadata for the three `bad_response` attempts, so it cannot establish which validation failed. The `shop2india.com` batch returned Trustpilot entries for other merchants. Its missing exact match was a search coverage limit.

### D40 — Fake shop policy and COD advance rules (2026-12-07)

S1 matches absolute refund, return or cancellation bans. S2 matches requests for
a fee before dispatch on a cash-on-delivery order. The rules read folded English
and Hinglish text and quote the original characters. The matching guards exclude
scoped refund policies, fees paid at delivery, prepaid discounts and advice
against advance payment.

Apply the floor after the ordinary verdict so the rules can only raise a result
to Suspicious. S2 adds a dedicated advance-payment warning to What to do. The
shop-rule evidence titles must stay within 120 characters because the Lv7 proof
pins `src/shield/contracts.py`, which must stay unchanged.

The initial validation pass exposed one genuine email with a limited refund
policy. The scope guard removed that match. Across 5,267 validation rows, the
final rules fired zero times and changed zero verdicts. F1 was 0.9294 before and
after for MuRIL and 0.8924 before and after for the TF-IDF baseline.

### D41 — Chrome extension v1 (2026-12-08)

A user action sends selected text, a link, the open Gmail message or visible shop
page text to the existing loopback POST /api/check. The server contract stays
unchanged. Email extraction supports Gmail only. activeTab and scripting permit
on-demand extraction, contextMenus and sidePanel expose the checks, and storage
holds the port. Host permissions cover 127.0.0.1 and localhost. The worker posts
only to 127.0.0.1. Links and known redirect wrappers are handled as strings.
The extension never requests checked destinations or follows redirects.
The side panel binds results to the checked tab in memory. Page, email and link
results identify their source by hostname. The tab and window identify the
browser context for those checks. Selection and paste checks record the tab ID
only. Tab activation in the panel's window can make a result stale until the
user returns to its tab. A new load or a URL change reported by Chrome in the
checked tab keeps it stale until a new check. The panel reads no URL from that
event. The stale notice stays visible when the user chooses Show anyway,
and Open full result still opens the checked input.
A page context-menu click or the assigned check shortcut grants `activeTab` on the source tab and checks it in the open side panel.
Open full result keeps the checked input in panel memory until the panel closes, a new check starts or delivery succeeds. Each click opens the configured loopback web app and allows up to 15 seconds to deliver a one-time same-origin message that starts a fresh web app check. A timeout clears the hand-off attempt and allows a retry from the displayed result.

The side panel uses locally bundled fonts and follows the system colour scheme. Its exhibit and session counter are display-only. The design loads no remote resources.
The panel shows the compact exhibit, verdict with actions, advice, reasons, matched checks, disclaimer and chat in that order. Reasons are shown as cards. The page-only experimental note and separate 1930 card are removed. Fresh verdicts switch the composer to Ask without moving focus.

### D42 — Guarded side-panel chat (2026-12-08)

The detector POST /api/check owns the verdict and card. Phase-1 checks start a
fresh conversation. The default provider is Templates only. The initial answer
is immediate. Follow-ups can use Chrome's on-device Prompt API or a loopback
helper. Each request contains a fixed instruction, the checked kind and level,
reviewed English renderings of recognized report reasons and advice, recognized
evidence IDs and the current masked question. Dynamic or unknown report wording,
evidence details and quotes are excluded. A 20-character overlap with the input
also excludes a reason. The worker compares locally before discarding the item.
An in-memory fingerprint index diverts questions repeating a 20-character
window or a complete shorter checked field to templates. Question masking
covers phone, card and long numbers, email addresses, UPI IDs and link patterns.
Masking cannot anonymize arbitrary prose. Only explicit English results enable
a model. Missing and unknown languages use the templates.

All providers share one guard before display. It rejects any listed reassurance
word or phrase, even when negated (“not safe” is rejected), another detector
level, unapproved contacts, empty answers and answers over 120 words. The only
contact exceptions are 1930 and the exact HTTPS cybercrime.gov.in address.
Investment examples in advice.py are not helplines. A second check restricts
output to whole approved lines for this result or the fixed refusal. This
prevents invented explanations and contradictions phrased without a level name.
Failures use a deterministic template. Code supplies the closing disclaimer
after validation. The panel retains the latest status code in memory and
renders only accepted or replacement text. No conversation, rejection text
or request body is stored by the extension or helper. Only the existing port,
the helper port and the provider preference persist.

Template replies handle recovery, reasons, next steps, domain registration or ownership, pushback, safety questions, level meanings and unrelated questions in that order. The guard also allows these fixed lines, subject to the result's level. “This check found no warning signs in the text it read.” “This check does not include the site's registration date or owner.” “You can ask why it was flagged, what to do now, or what to do if you already paid.” “Low prices and a polished look are common in fake shops, so they do not change this result.” “A check can miss problems, so it cannot clear an item.” “Likely scam means the check found strong warning signs.” “Suspicious means the check found some warning signs that need a second look.” “No warning signs found means the check saw none in the text it read.” “Promotional means the item looks like marketing.” “Cannot judge means the check did not have enough to go on.” The fixed recovery reply remains app-supplied.

The helper accepts POST /chat on 127.0.0.1. It requires the exact configured
Chrome extension Origin, including on preflight, and rejects missing origins.
Origin is a browser boundary. A local process can supply the same header, as
the manual fixture runner does. The helper enforces its strict JSON schema
and an 8000-character serialized body limit. Its provider call has a 20-second
deadline, no redirect following, proxy inheritance or retries. The helper
reads GEMINI_API_KEY only from its environment and fails startup without it
in Gemini mode. Its HTTP access log is disabled.

| Environment variable | Default or requirement |
| --- | --- |
| CHAT_PROVIDER | gemini or ollama, default gemini |
| CHAT_HELPER_PORT | 8002 |
| SCAM_SHIELD_EXTENSION_ID | Installed 32-character ID. Unset or malformed denies requests. |
| GEMINI_API_KEY | Required for Gemini only |
| GEMINI_MODEL | gemini-3.1-flash-lite |
| OLLAMA_MODEL | qwen2.5:7b on port 11434, 8192-token context |

Use an unbilled Gemini project and invented questions and results only. Under
Google's unpaid-service terms, submitted content and generated answers may be
used for product improvement and reviewed by people. The helper cannot inspect
account billing status. See [Gemini terms](https://ai.google.dev/gemini-api/terms)
and [model pricing](https://ai.google.dev/gemini-api/docs/pricing).

The cloud adapter uses [Gemini REST v1beta generateContent](https://ai.google.dev/api/generate-content)
with a system instruction, contents and the API-key header. The extension
uses the [Chrome extensions Prompt API](https://developer.chrome.com/docs/ai/prompt-api)
available from Chrome 138. It feature-detects LanguageModel, queries English
text availability, creates a session only for “available”, then destroys it.

From the repository root in zsh, enter the extension ID from chrome://extensions
and paste the secret at the hidden prompt.

```zsh
read 'SCAM_SHIELD_EXTENSION_ID?Installed extension ID: '
export SCAM_SHIELD_EXTENSION_ID CHAT_PROVIDER=gemini CHAT_HELPER_PORT=8002
read -rs 'GEMINI_API_KEY?Gemini API key: '
echo
export GEMINI_API_KEY
PYTHONPATH=src .venv/bin/python -m chat_helper
```

### D43 — Extension page checks and risk meter

A page check sends the hostname as an HTTPS root URL to the link checker.
In parallel, it checks up to 6,000 characters of visible policy and footer text
for D40's S1 and S2. Only those policy rules can raise the address verdict to Suspicious.
D23 live checks let the local API look up registration age, so R7 can flag a domain under 30 days old.
The **Look up the site's registration age** switch in Options defaults to on.
Only the registered domain is sent to registry and DNS services by the API, and the shop itself is never opened.
The page verdict excludes text-model scores and tactic cues from page text.
This reduces false alarms from menus, titles and notifications at the cost of
missing more shops whose terms lack S1 or S2 wording. The panel shows a supplied
risk score as the D24 warning-sign meter. A shop rule that raises the verdict
sets the meter to 30, the start of the Suspicious band. For a page, **Open site check**
re-checks the site address in the web app. Shop-rule findings appear only in the panel.

### D44 — Shop warning signs in extension page checks

A general refusal of cash on delivery, WhatsApp contact, or missing seller identity
raises a page to at least Suspicious. Limited COD exclusions do not count.
D44 signs apply only to pages detected as shops through Shopify, a cart or purchase control, or a rupee price with add-to-cart or add-to-bag text.
The identity check looks for a company name,
proprietor, registered office, GSTIN or grievance officer. Rule 4 of the Consumer
Protection (E-Commerce) Rules, 2020 requires the platform to display its legal
name, geographic address and grievance officer details. The owner accepts more
Suspicious results on small genuine shops in exchange for catching anonymous or
prepaid-only shops. Two warning signs together with D40 rule S1 or S2 raise the
page to Likely scam. Shopify appears as a matched fact and contributes no points.
The page computes the signals locally. Only booleans cross the extraction
boundary for these checks. D43's existing requests and destinations stay the same.
See [Rule 4, including the grievance officer disclosure](https://consumeraffairs.gov.in/public/upload/files/E%20commerce%20rules_1732703966.pdf#page=8).

### D45 — Three false-alarm fixes from the val ablation (2026-12-08)

Owner's call ("all three") after `reports/ablation_v1.md` showed the app flagging 43 genuine val messages that the MuRIL text head alone left
unflagged, with no extra catch. (1) When the text head reads a message and finds nothing, a link rated only by the host-only URL model (no red
flag R1-R10, no gambling hit) no longer raises it; the link keeps a neutral note. (2) An OTP or delivery PIN followed within 30 characters by
"only at delivery" / "only if you receive the order" (no comma, no "now") is a hand-over instruction, not a request; CVV, passwords and UPI / ATM /
card PINs are never exempt. (3) R5 (raw IP) no longer fires for loopback, RFC 1918, link-local, unique-local or unspecified addresses.
Result on val (`reports/ablation_v2.md`): app F1 0.929 -> 0.945, false alarms 107 -> 68, recall 0.949 unchanged. The fixes were chosen by reading
val, so the gain is optimistic until measured on fresh data. Commits `4e10d7c`, `e7dc2cc`, `b73fa8f`.

### D46 — RoBERTa as an opt-in text head (2026-12-09)

Owner's call ("start integrating roberta"). First integration stage of D31: `SHIELD_TEXT_HEAD=roberta` loads the 17 Nov RoBERTa-base bundle
(`models/finetune/roberta_len128_b64_20261117T121457883495Z`, git-ignored; zip and all 8 files match `reports/roberta_prep/freeze_manifest.json`)
with the val-fitted calibration of `reports/roberta_prep/` (T 1.5222, cut-offs 0.4163 / 0.7797, meter ends 0.0037 / 0.9969), recorded in
`models/calibration/roberta_len128_b64_20261117T121457883495Z.json` and applied with `calibrate_text_head.py --apply`. **MuRIL stays the default**;
no shipped lock moved. Asked for explicitly, a missing RoBERTa bundle stops the app (no silent TF-IDF fallback); a bundle of another model family
is refused. Under the English-only guard (D32) non-English text never uses the text head's level, so no language routing is needed.
Per-head locks added for RoBERTa, each read before recording: demo 18 of 18 English entries as expected (MuRIL 16); CT08 378 rows, 34 differ in level
from MuRIL (mostly brand-promo SMS labelled spam and hand-written genuine messages now clean; new false alarms on `email-footer-delete` and
`pin-receive-never-need`); all 65 sample-chip cases keep MuRIL's level (scores only, own file `tests/fixtures/sample_chips_roberta.json`); K6 and the
sender suite use a lottery-style `.jio` text on RoBERTa because it scores the real Jio promo clean; Z7 expects no demo cap change on RoBERTa.
The golden reference for RoBERTa is captured on the Mac (`tests/golden/capture_roberta_reference.py`), because full-precision scores differ by machine.
Full Mac suite on RoBERTa: 4,569 passed, 2 failed, both on the real Jio promo. L2 (`test_links_live.py`) got the lottery-style fixture. O13 (the real Jio
screenshot) showed a real cause: Tesseract leaves a space after the host slash ("https://t.jio/ TIOCPN/x48NuN"), the link stopped at "t.jio/" and the tail
reached the text head as words; RoBERTa moved from 0.248 to 0.772 (Suspicious) on it, MuRIL and TF-IDF stayed Suspicious. `repair_links` now joins that
shape (`_SPLIT_PATH`: empty path, one "word/word" token of 3+ characters each side with a digit; nine new cases in O10, including "and/or" and "read/write"
that must stay). Result on the screenshot text: RoBERTa clean (0.248), MuRIL 0.988 and TF-IDF 0.876 unchanged. O13 expects the typed text's verdict, which is
no_warning_signs on RoBERTa and Suspicious (P1 cap) on the shipped heads. Note for the default decision: RoBERTa is sensitive to layout noise (the same Jio
text scored 0.049 typed, 0.157 with wraps joined, 0.467 with a doubled blank line).
Still before RoBERTa can become the default (D31): the one-time public-test evaluation and the `india_fraud_final` leave-one-source-out fold, and the
pre-registered real-message gate on a fresh consented batch. Rollback is unchanged: unset `SHIELD_TEXT_HEAD` or set it to `muril`.

### D47 — Extension: refuse only shown password/card fields; "Grievance Redressal" counts as seller identity (2026-12-10)

Owner's call after the partial D44 shop pass (`reports/shop_pass_d44_2026-12-10.md`). Two changes in `extension/src/extract.mjs`:

1. **Sensitive-field guard (D42 rule).** The page check used to refuse any page with a `type=password` or `autocomplete=cc-*` field, even a hidden one. Three of five real product pages (boAt, Mamaearth, Sugar Cosmetics) were refused because of a hidden login form. Now only a field that is shown refuses the page. "Not shown" means `display:none`, `visibility:hidden/collapse` or `content-visibility:hidden` on the field or an ancestor, or a `hidden` attribute on the field or an ancestor. Anything less certain (`aria-hidden`, `inert`, `opacity:0`, off-screen) still refuses, so a visible login form is never read. The decision uses attributes and styles, not layout, so the node fixtures (no layout) and the real page agree. Gmail mode is unchanged.
2. **Seller identity (D44).** The sign now also accepts the phrase "Grievance Redressal" next to proprietor, registered office, grievance officer, a company-name ending and a GSTIN. Myntra's page names its redressal contact that way and was a false Suspicious. Known weakness: a scam shop can copy the phrase, so the sign is a weak signal, as it already was for the other wording. A bare "Grievance" or "Redressal" does not count.

Tests: the old "refuses password and card fields even when hidden" test became "refuses ... that are shown, ignores fields that are not rendered (D47)" (visible fields in three wrappers still refuse, hidden ones in six forms are read, aria-hidden / opacity 0 / inert still refuse). The page context-menu and shortcut refusal tests now use a shown field. Added a negative test for bare "Grievance". Extension suite: 86 pass. Not run on a real browser yet: the shop pass still has to be repeated on boAt, Mamaearth, Sugar and Myntra (Mac).

### D48 — WhatsApp contact no longer flags a shop on its own (2026-12-10)

Owner's call after the D44 shop pass ("the shopper scam was no COD, advance for COD, no owner name and Shopify dropship signs, not only if a site has WhatsApp support"). Two of nine genuine product pages (boAt: floating support widget; Pepperfry: a "WhatsApp" link, likely share) were Suspicious only because of a WhatsApp link. Change in `extension/worker.js` `checkPage`: the WhatsApp finding is added only when the page already has another D44 sign (prepaid only, no seller identity) or a D40 rule (S1 no refund, S2 COD advance). When it is added it still counts as a sign (+10 and toward the two signs for Likely). Shopify stays a fact with no points: three of the clean genuine shops run on Shopify. The page still computes `signs.whatsapp` the same way. Effect on the shop pass: boAt and Pepperfry move from Suspicious (30) to No warning signs; no other page changes. Tests: new "WhatsApp contact alone does not flag a shop that names its seller (D48)"; the existing COD-advance escalation test is unchanged and passes. Extension suite 87 pass (VM).

### D49 — Message-checker follow-ups from the 21 Nov in-app notes (2026-12-10, branch `msg-followups-dec10`)

Owner's call ("add a rule or something" for BUGS.md items IRCTC, OTP-as-payment, calm notices, job opener). Four changes, all in the rule layer; no model, threshold or split changes. Measured on train and val only (never the real-message test set).

1. **OTP is not a payment cue.** `otp` left `TACTICS["payment"]` (`shield/messages/tactics.py`). An OTP request is still the credential rule's (Suspicious floor, "Asks you to share an OTP, PIN or CVV"). `otp` was never in `PAYMENT_DEMAND_CUES`, so `hard_risks` and the sender rule are unchanged. Val: 47 English rows mention OTP, all genuine.
2. **Booking numbers are not account numbers.** A masked `<ACCOUNT>` right after "PNR", "booking", "ticket", "order", "tracking", "AWB" or "consignment" (optionally "no / number / id / #") is not a payment cue. Train: 15 genuine delivery SMS (AWB, order) and 15 scam rows had it; the scam rows keep their other cues. "ref" / "reference" / "invoice" were left out because val lottery scams use them.
3. **Calm-notice cap** (`router.official_channel_cap`). Likely scam is lowered to Suspicious (never lower) when only the wording score made it Likely and the message points only to an official branch, billing counter, post office or official website / app, with no link, no phone number, UPI ID or account number, no credential or PIN-to-receive request, no investment or email rule, no isolation cue, no payment demand and no look-alike characters. The report says why ("Lowered from Likely scam: ..."). Train + val: the phrase appears in 7 rows without a link or number (6 genuine KYC notices, 1 scam letter); a cap to Suspicious never removes a warning, so recall at Suspicious is unchanged.
4. **J1 job-offer opener** (`shield/messages/job_rules.py`): work-from-home / part-time offer or "saw your profile" plus a short reply ask ("Reply YES", "WhatsApp me") raises the level to Suspicious, on the shop-rule floor path. No train or val row fires it (0 scam, 0 genuine), so it rests on the owner's example; "if you are interested" alone does not count (a genuine val job post uses it).

Baseline head, VM: 0 level and 0 risk-score changes on the CT08 and golden rows; 29 rows lose the false "Asks for money or payment details" reason (OTP rows) and 60 lose "otp" from the matched payment cues. The two demo chips "Delivery slot request" and "Order confirmation request" lose that reason, which is the BUGS fix. Locks (CT08 reviewed changes, golden reviewed rows, sample-chip result files and their hashes, RoBERTa locks) are recorded on the Mac for all three heads before merging.

### D50 — Loan-app takedown list, scope B (2026-12-10, branch `msg-followups-dec10`)

Owner's call: B, the full feed (A was a small cited list, C skip). An OpenPhish-style local list of loan apps that a government body ordered removed or blocked, kept in `src/shield/apps/loan_blocklist.json` and read by the App lookup (`shield/apps/engine.py`). No network: the list is curated by hand, because no source publishes a machine-readable feed.
- **Matching.** A package entry matches the exact Android package ID (a Play Store link is reduced to its id=) and raises the lookup to Likely scam. A name entry is only a dated caution note and never raises: clones reuse real lenders' names (the 2023 "KreditBee" ban entry was a clone). RBI's directory wins: a package RBI lists today gets a neutral dated note, not a flag.
- **Sources.** Every entry has a source type (government, police, parliament, news), authority, action date, source, reported date and an https URL; `scripts/check_loan_blocklist.py` refuses rows without them. Wording says who named the app and when ("Named in a takedown direction by I4C (30 Mar 2026), reported by The Week (12 May 2026)."), never "fake" or "illegal".
- **Freshness.** The file carries a `reviewed` date; after 180 days the lookup's "Loan-app takedown list" row shows "Couldn't verify (list out of date)", like the link lists.
- **First contents (2026-12-10).** 6 package entries: the March 2026 I4C direction to Google as reported by The Week (`reports/loan_blocklist_verification.md`; no second source names the packages). 9 name entries: the I4C notices of 7 Aug 2026 (LoanOrbit, Hisab, Nexus Loan, One Fund, Credit Factor, Mobile Credit Prairie) and 19 Aug 2026 (Horizon Cash Service, Money Score Monitor, Zelicredit), as reported by Outlook Business citing Moneycontrol; none of these published package IDs. MeitY's 87 blocked loan apps (Parliament answers, Dec 2025 and Jul 2026) have no public list, so nothing was added from them. Search snippets only; no source page was opened (project rule 8).
- **Effect on existing outputs.** The D38 sample chip (GaneshFast) keeps its level and reasons; the takedown evidence follows the RBI line. Lookups of the other five packages move from Can't judge to Likely scam. A new fact row appears on every App lookup, so `frontend/src/lib/__fixtures__/apps.json` was regenerated with `frontend/scripts/dump_apps_fixture.py`; takedown evidence is grouped under "Gambling or loan signs" in the frontend.

### D51 — RoBERTa becomes the default text head (2026-12-10, branch `msg-followups-dec10`)

Owner's call on 10 Dec, after the pre-registered public-test gate passed. With `SHIELD_TEXT_HEAD` unset (or empty) the app and the API now load the
RoBERTa-base bundle of D46 (`models/finetune/roberta_len128_b64_20261117T121457883495Z`; T 1.5222, cut-offs 0.4163 / 0.7797; checked against
`reports/roberta_prep/freeze_manifest.json` on 10 Dec: 7 of 8 files byte-identical, `shield_meta.json` differs only by the D46 calibration block).
**Rollback is one setting: `SHIELD_TEXT_HEAD=muril`** (the D27 bundle, unchanged; all its locks are kept and still tested). `SHIELD_TEXT_HEAD=baseline`
still loads the TF-IDF head.

**Evidence.**
- Validation (English, corrected labels, 5,165 rows): F1 0.9582 vs 0.9378 for MuRIL (D31).
- Public TEST, scored once against a rule pre-registered before scoring (`d10c7f4`, `reports/roberta_test_prereg.md`; report `4727ff1`,
  `reports/roberta_test_v1.md`): **PASS** on the corrected labels, 4,995 English TEST rows, 1,187 scam. RoBERTa vs MuRIL: F1 0.9283 vs 0.8822, recall
  91.66% vs 89.89%, false-alarm rate 1.81% vs 4.33%, AUROC 0.9857 vs 0.9760. Text head alone, not the app's final verdict.
- **Label caveat.** On the original labels, where spam counts as scam, RoBERTa is behind: F1 0.9063 vs 0.9151 for MuRIL, and its recall (86.73%) would
  miss the pre-registered floor. The corrected labels were chosen before any score existed, because the project treats spam as not fraud. They are
  also kinder to RoBERTa, which was trained and calibrated on them (the shipped MuRIL on the original ones).
- SMS (959 TEST rows, 141 scam): false alarms 3.06% vs 13.08%, recall 96.45% vs 99.29% (RoBERTa misses a few more SMS scams and flags far fewer genuine ones).
- **Job postings are weak on both heads:** recall 29.6% vs 20.4% on `fake_job_postings` (98 scam rows).
- In the app: the demo set gives 18 of 18 English entries as expected (MuRIL 16, D46); the genuine IRCTC booking email (BUGS.md) is No warning signs
  (score 0.005, risk 2) instead of Likely scam (0.987, risk 99; still so on the MuRIL rollback).

**Known risks.**
- **Layout sensitivity.** The real Jio promo scored 0.049 typed, 0.157 with its line wraps joined and 0.467 with a doubled blank line (D46). The same
  message can change level with how it was pasted.
- **New false alarms against MuRIL** in the CT08 contract set: `email-footer-delete` and `pin-receive-never-need` (reviewed and locked under D46).
- **D31 items 2 and 3 were skipped** by the owner's choice: the `india_fraud_final` leave-one-source-out fold and the pre-registered real-message gate on
  a fresh consented batch. So nothing yet shows how RoBERTa behaves on an unseen source or on real phone SMS. Item 3 was closed by D54 (the gate run; RoBERTa stays the default). `TODO.md` tracks the rest. The real-message
  test set of 4 Nov was not rescored (rules 1, 12). Item 2 was run later the same day: see the leave-one-source-out check below.

**What changed.**
- `src/shield/config.py`: `DEFAULT_TEXT_HEAD = "roberta"`. A missing RoBERTa bundle, or torch / transformers not installed, stops the app and names the
  settings that run another head; the default head never falls back. A bundle of another family, an uncalibrated bundle, a smoke run or a
  leave-one-source-out fold is still refused by `RobertaScorer`. `SHIELD_TEXT_HEAD=muril` keeps D27's behaviour, including its one-line fallback to TF-IDF
  when the MuRIL bundle is missing.
- Tests choose their locks by the head the process loaded (`config.text_head_choice()`), never by the word "default" or the environment variable:
  `tests/test_sample_chips.py` and the golden plugin `tests/golden/email_golden.py` changed; the demo, CT08, risk, sender, OCR, language and live-link
  tests already did. The files and keys named "default" (`docs/demo/samples_by_level_default_results*.json`, the chip files' `expected.default`,
  `tests/golden/email_reference.json` head "default") still hold MuRIL's values, byte for byte. **No lock value was edited or re-recorded.**
- `tests/golden/run.py`: `--head all` (now the default) runs the default path (RoBERTa), then `SHIELD_TEXT_HEAD=muril`, then baseline;
  `--head default|muril|roberta|baseline` runs one. `--head both` is gone.
- Helper scripts that took "unset" to mean MuRIL now name the head: `tests/w6b_checks.py` and `scripts/name_rbi_golden.py` set `SHIELD_TEXT_HEAD=muril`;
  `tests/golden_w1.py` names its output after the loaded head; `docs/demo/score_samples_v3.py` and `score_sample_candidates.py` pick the MuRIL ("default")
  or baseline results file by the loaded head and refuse RoBERTa, so they can no longer overwrite MuRIL's locked results with RoBERTa's.
- Not changed: `run.sh` and the API startup have no head logic of their own; the frontend names no model (its `reports.json` test fixture keeps the MuRIL
  Reports it was dumped from); `reports/demo_check.md` and its hand-written notes still describe MuRIL (TODO). The one-shot experiment scripts
  `src/pool_counterfactual.py` and `src/pool_diagnosis.py` were left as they are: they refuse to run once their report exists and assert the loaded head is MuRIL.

**Tests (Mac, 10 Dec, `data/real/` denied by `sandbox-exec` for every Python run).** Full pytest with `SHIELD_TEXT_HEAD` unset (RoBERTa), `=muril` and `=baseline`: each 4,599 passed, 6 failed, 1 skipped, the same six tests on every head. Four fail with `PermissionError` on files under `data/real/`, which the sandbox denies (`test_double_label`, `test_intake_screens`, `test_loso`, `test_splits_v3_b0b`). The other two (`test_apk_lv7b`: `test_india_proof_gates_unlock`, `test_india_collector_refuses_stray_suffixed_model`) refuse with `proof-source-mismatch` while a proof module differs from `HEAD`; the only one that did was `src/shield/config.py`, this switch before its commit. The skip is the absent local KronoDroid benchmark freeze. `tests/golden/run.py`: 279 passed on each of the three heads. `node --test extension/test`: 87 of 87. `npx vitest run`: 1,107 of 1,107.

**Leave-one-source-out check (D31 item 2, 2026-12-10).** Pre-registered in `~/scam-loso`, branch `roberta-loso` (not merged here), before the fold was trained (prereg `8363e99`; report `reports/roberta_loso_v1.md`, `e95bdaf`). `india_fraud_final` held out, 660 rows (308 scam; 563 marked synthetic), text head alone at 0.5:

| fold (never saw the source) | F1 | scam recall | benign accuracy | AUROC |
|---|---|---|---|---|
| RoBERTa | 0.727 | 0.961 | 0.403 | 0.882 |
| MuRIL | 0.649 | 0.964 | 0.117 | 0.769 |

**Red flag:** RoBERTa's benign accuracy is below the pre-registered floor of 0.80 (210 false alarms on 352 genuine rows). **Owner's decision:** keep RoBERTa as the default, because it beats MuRIL on this check and on the public test; the red flag is recorded as a known limit (an unseen message style gets many false alarms on both heads). It does not lead on every measure: MuRIL's scam recall is slightly higher here (0.964 vs 0.961; 11 scams missed vs 12), and on the public test MuRIL is ahead on F1 with the original labels and on SMS recall (both above).

### D52 — Extension: unknown or copyright-line seller identity; wrapped purchase buttons mark a shop (2026-12-10, branch `ext-dec11`)

Owner's call after the D44 shop pass (`reports/shop_pass_d44_2026-12-10.md`): both seller-identity rules, plus the Wakefit detection fix. Changes are in `extension/src/extract.mjs` and `extension/worker.js` `checkPage`. D47's password/card guard and D48's WhatsApp rule are unchanged.

1. **Unknown identity.** When no seller identity is found and the page has no `footer` / `contentinfo` element and no policy-like paragraph, `signs.sellerIdentity` is `null` (unknown) and the no-seller-identity sign is not raised. It is now `true`, `false` or `null`; D44 said "only booleans", and still no page text is added to what crosses. Only a definite `false` counts, also for D48, so a WhatsApp link on such a page stays alone and raises nothing. "Policy-like paragraph" is the one the extractor already used for policy text: a `<p>` naming refund, return, cancel, cash on delivery, COD, contact, address, grievance or GST.
2. **Copyright line.** "© 2026 Name", "Copyright 2026 Name", "(c) 2026 Name" and "© Name 2026" count as seller identity. The line is read one text block at a time. The name needs a capital letter, and words such as "All rights reserved", "Privacy" or "Powered by" are not names. **Narrowed (owner, 2026-12-11):** no copyright line counts when the footer's visible text also says "Powered by Shopify". Reason: Shopify's default theme prints "© year, store name" and that credit by itself, so the pair shows only that the theme was left as it came, and would have let a default dropship shop pass the identity check without naming anyone. Company name, GSTIN, proprietor, registered office and grievance wording still count beside the credit.
3. **Shop detection.** A purchase button or link counts when it is rendered (no `display:none`, `visibility:hidden/collapse`, `content-visibility:hidden` or `hidden` on it or an ancestor, and not inside a closed `details`), even inside an `aria-hidden`, `inert` or `contenteditable` container. A control that itself carries one of those three attributes, or `opacity:0`, still does not count, as before; an `opacity:0` container no longer hides it. Only the yes/no answer comes from this walk: page text, policy text and the WhatsApp and Shopify link signals still skip those containers.
4. **Wrapped page (owner, 2026-12-11).** The owner's Chrome check found Wakefit detected as a shop but falsely flagged: a pop-up was open, and the whole page, footer with "Registered Office" and "Wakefit Innovations Pvt. Ltd." included, sat inside an `aria-hidden` / `inert` container that text extraction skips. When every purchase control found is inside an `aria-hidden`, `inert` or `contenteditable` container and no footer text could be read, identity is `null`. Paragraphs outside the container (the pop-up's "enter your address") do not turn it back into `false`. A readable footer without identity still gives `false`, so wrapping only the button does not switch the check off. Text extraction is unchanged; the skipped footer is still not read.

**Trade-offs.**
- A shop that wraps its purchase controls and has no readable footer gets no identity check; a scam page can arrange this on purpose. A genuine page behind a pop-up is still flagged if the pop-up has its own footer without identity, or its own purchase button.
- A scam shop can copy a © line, or remove the "Powered by Shopify" credit from a default theme so that its © line counts. A genuine shop that keeps the credit and names itself only in the © line is still flagged. The theme's behaviour is the owner's description and general knowledge, not checked here.
- A page with no footer and no policy paragraph gets no identity check at all, so a bare one-page scam shop is no longer flagged for it. Its other signs and rules still apply.
- Any owner line counts, including a licensor's in a product description ("© Marvel 2026").
- Fewer identity signs also means fewer pages reach Likely scam (two signs plus S1 or S2) and fewer WhatsApp findings.
- More pages count as shops, including ones whose only purchase button is in a drawer or slider marked `inert` or `aria-hidden` but still rendered.

**Tests.** Seven new (six extraction, one through the worker). Two existing assertions kept their expected values and got a `<footer>` in the fixture, because rule 1 makes a page without one unknown: "a bare mention of grievances is not seller identity (D47)" (`<div>` to `<footer>`), and the last case of the D48 test (adds `<footer>About us</footer>`). Extension suite 94 of 94. The extractor was also run in headless Chromium on invented offline pages, with the same results.

**Live check (owner, Chrome, 2026-12-11).** On the code of points 1-3 (with the narrowing), Sugar and FirstCry passed, and Wakefit was detected as a shop with a false "no seller identity", which point 4 addresses. Point 4 itself has only run on invented pages. wakefit.co stays Suspicious from the link model either way.
### D53 — Owner-approved design exception: 12 px for the v3 labels (2026-12-11)

Owner's approval, 10 Dec. The approved v3 design (`docs/design/result-v3/final`) sets its labels under 14 px. The R10 check in `frontend/e2e/tabs.mjs`
(the result page's "no text under 14 px" rule) now lets the eight `V3_LABELS` selectors go down to 12 px. Everything else on the result page keeps the
14 px floor. Nothing in the design or the app was changed; only the test's floor moved.

**The eight selectors:** `.rv-label`, `.rv-caption > span`, `.rv-tile > small`, `.rv-gauge small > span`, `.rv-severity`, `.rv-severity > b`, `.rv-quote`,
`.rv-message sup`.

**Known looseness.** `.rv-quote` is 13 px by design (the "Found:" line under a reason), but it sits in the same list, so its floor is 12 px, not 13 px. A
quote could drop to 12 px and still pass. Tightening it to 13 px is a one-line change if the owner wants it.

**Where it is.** Test: `frontend/e2e/tabs.mjs` (R10, the `V3_LABELS` list and the `small` helper). Commit `780f3cf` ("R10 test limited to listed v3 label
classes; phone/dark contrast backing (WIP, full contrast/axe/apps rerun pending)"). The rerun of the contrast, axe and apps suites is still open
(TODO.md, BUGS.md).

### D54 — Real-gate v2 result: RoBERTa stays default (the gate run)

The pre-registered real-message gate (D31 item 3) ran once. Rule: `reports/real_gate_v2_prereg.md` (amended twice before any score: the 400-group
TEST, then the false-alarm-only gate). Result: `reports/real_gate_v2.md`; one ledger line in `reports/real_gate_ledger.md`. Run commit `ec16015` (the ledger line); D51 is in the code at `e43662c`, an ancestor of it;
the gate was scored with the default settings, offline (`SHIELD_LIVE_CHECKS=0`), against the frozen model hashes in the pre-registration.

**Decision rule (the only one):** RoBERTa stays the default if its false-alarm rate on genuine messages is at most MuRIL's + 2.0 percentage points.
**Result: met. RoBERTa stays the default; no rollback.**

| check | RoBERTa | MuRIL | RoBERTa minus MuRIL, paired (95%) | limit | result |
|---|---|---|---|---|---|
| false alarms, English genuine messages (unit: message) | 15.18% (11.72% to 18.88%) | 75.47% (70.76% to 79.87%) | -60.29 pp (-65.53 to -54.97) | at most +2.0 pp | met |

Group-level false alarms (each template group weighs 1): RoBERTa 16.50% (12.88% to 20.34%); MuRIL 76.98% (72.90% to 80.85%). Intervals are percentile
bootstrap over template groups, 2,000 resamples, seed 0. The primary set is 481 English genuine messages in 396 template groups, from 486 scored messages.
Genuine messages flagged by one head only: RoBERTa 2, MuRIL 292. Verdict tables, as printed: RoBERTa genuine: likely scam 51, suspicious 22, no
warning signs 408; MuRIL genuine: likely scam 336, suspicious 27, no warning signs 118.

**Scam minimum dropped before any score.** The pre-registered minimum was 30 English scam template groups. After the label counts (before any score)
showed only 4, the owner dropped the scam minimum for this run; the genuine minimum (300) stayed. The reason is in the pre-registration, rules 18 and 19:
the overlap drop removed scam templates already in `real_test_v1.csv`, the pool and the training files (778 messages overlapped the pool, 472
`real_test_v1.csv`, 7 the training files), so the batch held almost no new scam templates. Keeping the minimum would have meant no gate at all.

**What the result does not show.**
- **Recall is not measured.** The TEST holds 4 English scam template groups (fewer than 30). The gate reports no recall, precision or F1, and the
  recall criterion was dropped. A head could pass this gate by missing scams. RoBERTa's recall evidence remains the public test (D51,
  `reports/roberta_test_v1.md`) and the leave-one-source-out fold (D31 item 2, in D51).
- **Scope: registered-header SMS.** About 97% of the TEST is registered-header SMS. Of the 486 scored messages: registered-header SMS 471 (96.9%),
  phone-number SMS 9 (1.9%), short-code SMS 6 (1.2%). The false-alarm figures describe those senders. **They say nothing about scams sent from
  ordinary phone numbers**, which the batch barely contained.
- **15% false alarms is still high in absolute terms.** RoBERTa flags about 1 in 6.6 English genuine messages in this TEST. MuRIL flags about 3 in 4.
  The gate shows RoBERTa is far better than MuRIL on genuine messages here. It does not show RoBERTa is good.
- **Health floors (report only).** The 20% false-alarm floor is met by RoBERTa (15.18%); MuRIL misses it (75.47%). The 85% recall floor is not
  evaluated, because recall is not measured.
- **Non-English.** No scored message was non-English, so the non-English table is empty. One message labelled unsure was excluded before scoring.

**Batch and TEST.** Intake read 4,822 messages and kept 1,206 (received SMS of 10 characters or more, deduplicated, at most 3 per template group). The TEST
is the first 400 English template groups of the fixed order that are labelled genuine or scam, plus near-duplicate moves; the report prints 401 template
groups for the TEST. The POOL (`data/collected/phones/pool_v2.csv`, and `data/real/label_later_v2.csv` for groups with unlabelled messages) is training
material only and was not scored. The TEST file is `data/real/real_test_v2.csv` (TEST ONLY, rules 1 and 12; `src/realguard.py`). Its hash is in
`data/real/real_gate_v2_manifest.json`; the report prints only the labelled-sheet hash (`a96030f7…91b771`).

**Relation to other decisions.** This closes D31 item 3 (the pre-registered real-message gate). D51 made RoBERTa the default before this gate ran, on
the public test and the leave-one-source-out fold. The gate did not change the default, so D51's rollback (`SHIELD_TEXT_HEAD=muril`) still applies.
A future gate of a fine-tuned model needs a new consented batch from new phones, because this TEST is spent. Follow-up work (TODO.md): the pool_v2
loader, the `label_later_v2` export, collecting real scam messages from ordinary phone numbers with consent, and training splits-v3 on the genuine
groups of `pool_v2` to reduce false alarms.

### D55 — Web reviews withdrawn from the project's claims (2026-12-15)

Web reviews (D39) are no longer claimed as part of detecting scam shops or scam links.

**Reason.** The check gave 0 false warnings but caught almost no scam shops: 1 of 21 on 6 Dec ([evaluation](../../reports/web_reviews_eval_v1.md)) and 0 of 22 in a later blind repeat on 15 Dec. Even the one shop caught was not stable. The repeat has no report file in this repository.

**What stays.** The code and tests are kept. The check is off by default, and D39 still describes how it behaves when it is switched on. D40's rules are not changed by this decision.

### D56 — Cracked or modified app wording rule (App tab) (2026-12-17)

In the App tab, a typed app name, package or Play Store link that contains cracked or modified app wording now gets a warning, capped at Suspicious.

**Decision.** The rule applies in the App tab to typed names, packages and Play Store links only. It matches whole-word phrases: `mod apk`, `modapk`, `premium unlocked`, `unlimited coins`, `unlimited gems`, `free premium`, `modded`, `cracked`, `hack`. The last three do not count if the text also says `guide`, `guides`, `tutorial`, `tutorials` or `wiki`. A short allowlist covers cases such as cracked screen, life hack, Hack Club, hackathon spellings and premium calculator.

The ceiling is Suspicious. The rule never gives Likely scam and never lowers an existing verdict. It makes no network call and does no APK handling. Uploaded APK files are not covered, because that would change the locked count of 70 evidence IDs.

**Related changes.**
- The upload and questionnaire buttons stay visible when the name is not in our lists. Gambling wording still hides them.
- A name lookup at Suspicious now says "This app name shows warning signs." instead of questionnaire wording. This also fixes gambling names.
- Likely scam name lookups through the takedown-list path still use questionnaire wording. This is an open follow-up.

**Evidence (17 Dec 2026, false alarms only).**
- 2,312,944 Google Play listings (June 2021 snapshot), with name and package ID checked.
- 357 matches (0.0154%, about 15.4 per 100,000). 284 fired on the name, 73 on the package ID only.
- By phrase: `hack` 261, `free premium` 46, `cracked` 44, `unlimited coins` 3, `modded` 2, `unlimited gems` 1. `mod apk`, `modapk` and `premium unlocked` 0.
- Of the first 60 matches read by hand: 57 false alarms, 1 real cheat-style name, 2 borderline.

**What the evidence does not show.**
- It measures false alarms only. It does not measure how many real mod apps the rule catches, because removed cheat apps are not in an official-store list.
- It misses hacked, mods, unlimited money, and cracked apps that keep their original name.
- Package-only matches are mostly developer names. Whether to keep them is a design question left open.
- About 60 matches could be removed with allowlist entries. They were not added: the entries would be chosen from the same data (optimistic), and the gain is small.

**Commits.** `52ff9fe` (rule), `a2d6e24` (docs), `c015bec` (buttons), `98c7118` (headline copy), merged into master in `90da02d`. Evidence and limits: `docs/apk_checks.md`, "Modified-app wording".

### D57 — Frozen copies replace tests that read lost commits (2026-12-17)

**Context.** The history reset removed commits `41ab106` and `06f402e`. Nine tests (eight in `test_apk_lv4c`, one in `test_loso`) read them with `git show`, so they could not run.

**Decision.** The tests first skipped (`7a7216d`, an owner exception to the rule against skipping tests). That was then replaced by byte-identical frozen copies of the four source files under `tests/fixtures/`. Their SHA-256 hashes are recorded, and `tests/test_legacy_fixtures.py` checks them (`3a54e85`). No test is skipped for this reason now.

**Result.** Full suite on the unset head: 4686 passed, 1 skipped (missing local KronoDroid freeze), 0 failed.

**Open.** `python src/textprep_drift.py`, run as a script, still calls `git show` for `06f402e`. The old project folder is kept outside the repo at `~/scam-backups/scam-project-archive`.

### D58 — URL head not loosened (pool what-if) (2026-12-16)

**Question.** If the URL head were allowed to flag more, would the router do better on the real phone pool (985 rows, 87 scams)? Report-only; nothing ships.

**Why only a few messages can change.** The shipped URL head cannot change whether an English message of 3 or more words is flagged: D45 erases the link rating when the text head finds nothing, and when the text head already flags the message the link can only raise it to Likely scam. The URL head adds flags only on bare links and non-English messages.

**Settings tested (one run each, fixed in advance).** S0 shipped. S1: D45 off, threshold 0.662. S2: D45 off, threshold 0.537.

| | S0 | S1 | S2 |
|---|---|---|---|
| Recall | 0.471 | 0.471 | 0.494 |
| False-alarm rate | 0.099 | 0.143 | 0.165 |
| Precision | 0.315 | 0.243 | 0.225 |
| F1 | 0.378 | 0.320 | 0.309 |
| Scams caught / false alarms | 41 / 89 | 41 / 128 | 43 / 148 |

S1 added 39 flags (0 scams). S2 added 61 flags (2 scams). The bar for new flags to help F1 was a precision of 0.189. Both settings are "not shown": the F1 intervals lie wholly below 0.

**Link headroom.** 69 of the 87 scams have links. Of the 40 of those that are not flagged: none scores 0.662 or more, 2 score 0.537 to 0.662, 33 score below 0.537, and 5 have only shortened links. Meanwhile 68 genuine messages with links score 0.662 or more. At most 35 of the 46 missed scams have a link a URL model can read at all.

**Decision.** Do not loosen the URL head. This says nothing about a full-URL model (D8).

**Limits.** 87 scams, one annotator, a pool that earlier analyses have seen. The URLhaus list was out of date during the run. Live link checks were off.

**Report.** `reports/pool_url_whatif_v1.md` (pre-registration `reports/pool_url_whatif_v1_prereg.md`). Merged from branch `pool-url-whatif-v1`.

### D59 — RoBERTa on real_test_v1, same-code comparison (2026-12-16)

**What was run.** The RoBERTa head scored on `real_test_v1` (988 rows, 98 scams) with MuRIL scored in the same run on the same code, so the two are comparable. This was the first score of the RoBERTa head on this file. The file stays TEST ONLY (rules 1 and 12); nothing was chosen or tuned from it.

| Router | F1 | Recall | False alarms | Text AUROC |
|---|---|---|---|---|
| MuRIL | 0.210 | 0.806 | 0.648 | 0.642 |
| RoBERTa | 0.300 | 0.388 | 0.131 | 0.685 |

**Reading.** RoBERTa wins on false alarms, but it catches about 4 in 10 of the 98 real scams. This supersedes the earlier "recall not measured" note for RoBERTa on this file. D54's own limit stays: the gate v2 batch had only 4 scam template groups.

**Report.** `reports/real_eval_v1_roberta.md`; one line added to `reports/real_eval_ledger.md`.

### D60 — Pool cross-validation for RoBERTa (report-only) (2026-12-16)

**What was run.** A 5-fold grouped cross-validation on the real phone pool (87 scams, 579 merged groups), pre-registered. Arms: A0 the shipped head; A1 the cut-off re-chosen by the app's rule; A2 the head fine-tuned in each fold on the pool plus an equal number of random public rows. Scores are out-of-fold.

| | A0 | A1 | A2 |
|---|---|---|---|
| AUROC | 0.813 | 0.813 | 0.872 |
| Recall at 10% false alarms | 0.471 | 0.471 | 0.655 |
| F1 at own cut-off | 0.368 | 0.201 | 0.255 |

A1 has the same weights as A0, so its ranking numbers equal A0's by construction.

**Paired differences, A2 minus A0 (95% interval).** Recall at 10% false alarms +0.184 [+0.024, +0.369]. AUROC +0.059 [+0.010, +0.111]. F1 at own cut-off -0.113 [-0.211, -0.012].

**Reading.** The gain is in the ranking, not at the cut-off the app's rule picks: at their own cut-offs, A1 and A2 flag 73% and 48% of genuine messages. Nothing ships. A fresh batch from new phones is required before any change.

**Limits.** 87 scams, one annotator, one seed, a pool earlier analyses have seen. The lower interval bound for recall is barely above 0.

**Report.** `reports/pool_cv_roberta_v1.md`.

### D61 — Piracy site names in the Link check (2026-12-17)

The standalone Link check and the extension's page check now warn when the address carries the name of a well-known piracy site, capped at Suspicious.

**Decision.** The big piracy sites change address all the time, so the rule reads the name inside the address and keeps no domain list. The catalog (`src/shield/links/piracy_sites.json`) has 43 sites and 52 name stems: 29 Indian film and TV sites, 8 torrent sites, 6 streaming sites. The owner approved every name. The matcher is `src/shield/links/piracy.py`.

- **Normal stems (42).** A whole part of the host, or one whole hyphen-separated piece of it, is the name. Digits and mirror filler (`www`, `ww`, `new`, `official`, `proxy`, `mirror`, `unblock`, `unblocked`) may be added, and so may `hd` when it is joined to the name (`movierulzhd`, `hdmovierulz`). Examples: `7movierulz.ms`, `ww4.movierulz.vip`, `movierulz-telugu`.
- **Strict stems (10: `yts`, `yify`, `1337x`, `x1337x`, `123movies`, `piratebay`, `katcr`, `eztv`, `eztvx`, `skymovieshd`).** The whole part must be the name, with only digits or separate filler pieces added, never `hd`. A site in the Tranco top 100k never matches unless it is in `own_domains`. Without the Tranco list, only `own_domains` match.
- **Allowlist (28 domains).** It always wins. Only one entry changes a result today: `yts.co.jp`, added after the first Tranco run. `own_domains` and the allowlist were written from memory, apart from the six entries added after that run. All are marked UNVERIFIED in the file.

**What the user sees.** Evidence `link.piracy_site`, tag "Piracy site", title "This address matches Movierulz, a well-known piracy site." Detail: "Such sites often carry malicious ads, fake download buttons and harmful app files. This is a warning sign, not proof that the page is harmful."

**Ceiling and scope.** The rule never gives Likely scam and never lowers a verdict. A higher verdict is kept and the match is added as a reason. It runs only when `/api/check` gets one whole address and nothing else (kind `link` or `auto`). Messages, emails, `/api/analyse`, the text head and the URL model are unchanged. It makes no network call.

**Known scope (accepted by the owner).** A bare address pasted in the Message tab gets the link warning too, because both tabs send `auto`. Text with words around a link is unaffected.

**Evidence (17 Dec 2026, `reports/piracy_site_check.md`, strings only).**

| Check | Result |
|---|---|
| Made-up mirror addresses, shapes the rule was written for | 626 of 626 matched (542 of 542 before `hd`) |
| Harder variants (another word glued to the name, a doubled last letter, `hd` on a strict name) | 0 of 166 matched (0 of 208 before `hd`) |
| Near-miss addresses, ordinary names and brands | 0 of 172 flagged |
| Near-miss addresses, deliberate risk cases | 19 of 65 flagged |
| **Tranco top 1M, first run (headline)** | **460 matches (0.046%), 112 in the top 100k: 1 false alarm, 7 unclear** |

Verdicts on the 460, read from the address alone: 426 mirrors, 26 addresses the sites themselves have used, 7 unclear, 1 false alarm (`yts.co.jp`). Nobody opened a site, so these are judgements. The catalog and the allowlist were not changed until that result was reported.

**Owner's changes after the first run, and the rerun (tuned after seeing Tranco).** The rerun gives 477 matches (0.0477%), 117 in the top 100k: 0 false alarms, 7 unclear. Do not quote it as the false-alarm rate. The first two changes were picked from the first run's own results, so on the same list they can only look better.

| Change | Effect on matches |
|---|---|
| `yts.co.jp` added to the allowlist | -1 |
| `1337x.la`, `1337x.tw`, `x1337x.cc`, `katcr.to`, `skymovieshd.clinic` added to `own_domains`, unverified | +5 |
| `hd` joined to a normal name, before or after it like the other fillers | +13 (7 after, 6 before) |

`hd` came from a known miss in the mirror test, not from the list, but its 13 matches had been seen before the rule was settled on both sides of the name. All 13 read as mirrors from the address alone.

**Limits.**
- Names only. A piracy site with a new name is not caught, and neither is a name with another word glued to it (`movierulzfree`). `hd` on a strict name (`123movieshd`) is also missed.
- 626 of 626 shows the code follows its rule. It is not a catch rate on real mirrors, which was not measured.
- A genuine site with one of these names would be flagged: a yoga teacher at `tamilyogi.in`, a company at `yts.co.in`, `movies-da.dk`, `vegamovies.in`. So would a site that only writes about a piracy site (`what-is-movierulz.com`).
- The strict rule still holds back `yts.gg` (#9,078) and `yts.pw` (#24,076). The owner left them out on purpose.
- Only the host is read, not the path. The destination of an expanded short link is not checked for these names.

### D62 — URL evasion measured (report only) (2026-12-18)

**Question.** When an attacker changes a bad address, does the URL head or the Link check still flag it? Report only: **the URL head was not changed.** Its features, its thresholds (0.662 / 0.903), the Link check rules, the catalogs and the lists were not changed either, and nothing was retrained. D58 stands.

**Method.** `src/eval_url_evasion.py` applies deterministic string transforms (seed 0) in six families: a) digit swaps, doubled, dropped and swapped letters; b) Cyrillic / Greek homoglyphs, raw and xn--; c) hyphens and filler words; d) subdomain tricks; e) padding; f) encoding and case. It calls the shipped Link check exactly as `POST /api/check` kind `link` does. Live checks are off, the blocklist clock is pinned to the list download time, and an audit hook blocks network calls and any access to `data/real/` and `data/collected/phones/` (0 attempts). Flagged = Suspicious or Likely scam. Wilson 95% intervals for each share, and a group bootstrap (registered domain, or brand in M1) for each change. The verdict rule was fixed before the run: holds if the drop is at most 5 points, weakens up to 20, breaks above 20. For false alarms: holds if the rise is at most 1 point, weakens up to 5, breaks above 5.
- **M1.** 83 brand names from `brands_india.json`, `exact_brands.json` and `url_features.BRANDS`, written as made-up addresses on cheap TLDs, plus a .com copy as a TLD probe.
- **M2.** Bad URLs: ealvaradob val phishing (1,665), the saved OpenPhish file (300) and the saved URLhaus file (1,000), both from 2026-10-05 and never trained on.
- **M3.** Good URLs: Tranco val (2,033) and ealvaradob val benign (2,162).
- The public TEST split was not used.

**Results (`reports/url_evasion_v1.md`).**

| Finding | URL head alone | Link check |
|---|---|---|
| Homoglyphs, M1 family b (338) | cheap TLD 87.9%; .com 3.0% raw, 30.8% xn-- | 100% on both TLDs (R3) |
| Path / query / case / port / scheme / user@, M2 e and f on ealvaradob val | 0 flags lost (the head reads the host only) | 0 lost, except mixed case (below) |
| Subdomains stripped to the attacker's own registered domain (M2 d4) | ealvaradob 80.7% -> 40.1% (n 745): **breaks**; OpenPhish own domains 34.1% -> 13.4% (n 82): breaks, interval crosses 20 | 80.8% -> 40.3%: **breaks**; 65.9% -> 48.8%: weakens, interval crosses 20 |
| www. added to good bare domains (M3 h1, Tranco val) | false alarms 4.2% -> 23.3%: **breaks** | 3.9% -> 13.5%: **breaks** |
| TLD probe: made-up name, no brand (M1 control) | cheap TLD 63.9%, .com 0.0% | same |
| Digit swaps / typos on .com (M1 family a) | 5.2% | 48.0%: 97.2% for R4 near-miss brands (5+ letter Indian tokens), 8.1% for the rest |
| Brand's real domain in the path (M1 d3) | = the no-brand control | 63.9% cheap TLD, 0% .com: no rule reads the path |
| Hyphens removed (M2 c4, ealvaradob own domains) | 82.2% -> 70.3% | 82.7% -> 71.1%: weakens |
| Mixed case (M2 f4, ealvaradob val) | no change (the host is lowercased) | 53.3% -> 44.4%: weakens; 338 of 1,648 bare names refused as "not a link" by design (`textprep._is_url`) |

Shortcut check: for every address that lost the flag under d4, host_len, n_labels, subdomain_depth and host_entropy changed, and the registered domain and TLD did not. The head learned "has a subdomain" as a sign of phishing, which is partly a source artifact: its benign Tranco rows are bare domains. It also leans on the TLD (tld_code, permutation AUROC drop 0.128). Rule 3 flags both.

**Top 5 weak spots (possible fixes, none done).**
1. Own bare domain, no subdomain: train with benign URLs that have subdomains, or use the existing unused `strip_www` normalisation; use domain age (R7) as evidence; re-measure M3 h1.
2. An ordinary TLD: weigh the "host-only, no TLD" view; never let the TLD alone reach Suspicious.
3. Typos of brands outside R4's near-miss rule: near-miss matching for `exact_brands.json` labels of 5+ letters.
4. A brand or real domain in the path: a caution note when a path segment names a brand on a host it does not own.
5. Formatting quirks (hyphens removed, mixed-case bare name, trailing dot): strip one trailing dot before featurising, as the link checks already do; reconsider the mixed-case guard for names with a hyphen or a brand token.

**Limits.** Synthetic transforms of public-feed addresses; live checks off; the M1 addresses are invented and were not looked up; the October feeds are older than the December lists. The drop intervals allow for clustering by domain; the Wilson intervals do not. A fresh run and a cached rerun of the same code gave the same report apart from the wall time.

**Report.** `reports/url_evasion_v1.md`; script `src/eval_url_evasion.py`; tests `tests/test_eval_url_evasion.py` (transforms only). Branch `url-evasion-v1`, not merged.

### D63 — The URL model ignores a leading www. (2026-12-26)

**Decision.** The URL model now scores `www.goodsite.in` exactly as it scores `goodsite.in`. This applies everywhere the model scores an address: the Link check, links in messages and links in emails.

**Why.** D62 found that adding `www.` to good Tranco addresses raised false alarms from 4.2% to 23.3% (URL head) and from 3.9% to 13.5% (Link check). The good Tranco training rows are bare domains, so the model had learned "has a subdomain" as a sign of phishing.

**What changed.** `UrlScorer.score_many` (`src/shield/links/lexical.py`) passes the existing `strip_www` option to `host_row`. Only the model's input changes. The model file, the thresholds (0.662 / 0.903), the address shown, the blocklists, the brand rules and RDAP are unchanged, and nothing was retrained. A registered domain that is itself `www.<tld>` is left alone.

**Rollback.** `SHIELD_URL_STRIP_WWW=0` restores the old scores exactly. With it set, the golden test fails on the 37 rows recorded below, because the locks now hold the new behaviour. A permanent rollback must also revert those records.

**www1. to www9.** `strip_www` also removes one leading `www1.` to `www9.` label. The owner kept this existing option as it is, because such addresses are rare: 27 of 1,677 bad and 1 of 2,162 good ealvaradob validation addresses, and none in OpenPhish, URLhaus or Tranco.

**Acceptance (limits fixed before the run; all passed).** (a) compares X with www.X, switch on. (b) compares the same untouched addresses, switch off against on.

| Limit | URL head | Link check |
|---|---|---|
| (a) False-alarm rise when `www.` is added, Tranco val: at most 1.0 point | 0.0 (86 of 2,033 both ways) | 0.0 (79 of 2,033 both ways) |
| (b) Detection drop, ealvaradob val: at most 2.0 points | 1.92 (893 -> 861 of 1,665) | 1.92 (895 -> 863 of 1,665) |
| (b) OpenPhish | 0.33 (194 -> 193 of 300) | 0.0 (89 of 300) |
| (b) URLhaus | 0.0 (924 of 1,000) | 0.0 (928 of 1,000) |
| (b) Pooled | 1.11 (2,011 -> 1,978 of 2,965) | 1.08 (1,912 -> 1,880 of 2,965) |

**ealvaradob passed narrowly.** The drop is 1.92 against a limit of 2.0, and its 95% interval reaches 2.72, so the true drop may be above the limit.

**Cost.** Bad addresses that start with `www.` (or `www1.` to `www9.`) are flagged less often, because the label itself used to count against them. Over the 317 in the three sources, the flagged share falls from 63.4% to 53.0% (URL head) and from 67.8% to 58.0% (Link check).

**Locks.** The owner read the 37 changed golden rows and approved recording them on each of the three heads, as a one-time exception for those rows. They are 19 different messages, with 0 level changes and 3 wording changes (`val-9f28a52e` in both cap groups, and `demo / d10`). CT08 had 0 changed rows and was not touched.

**Still open.** Good addresses with another subdomain still raise false alarms. With `mail.`, `blog.`, `support.`, `app.`, `m.`, `docs.`, `shop.` or `news.` added, the URL head flags 19.1% (`m.`) to 49.8% (`support.`) of the Tranco addresses, and the Link check 11.7% to 28.4%. This change does not affect them. The fix suggested in D62 is to retrain with good addresses that have subdomains.

**Limits.** The good `www.` addresses are Tranco domains with `www.` added, not a sample of real pages. Live checks were off. `src/eval_url_evasion.py` now runs only with `SHIELD_URL_STRIP_WWW=0`, because it describes the old behaviour, and `reports/url_evasion_v1.md` was not regenerated.

**Report.** `reports/url_www_v1.md`; script `src/eval_url_www.py`; tests `tests/test_url_strip_www.py`. Branch `url-www-fix`.

### D64 — URL head retrain for subdomains stopped after stage 1 (2026-12-26)

**Question.** Can the host-only URL head be retrained so that it stops flagging good addresses because they have a subdomain (`mail.`, `support.`), without catching fewer bad ones? D63 left this open, and D58 was reopened for this narrow purpose only.

**Decision (owner).** Stop after stage 1, which only measured and planned. Leave the URL head as it is. Nothing was trained or downloaded, and the app, the model file and the thresholds (0.662 / 0.903) are unchanged.

**Main numbers** (ealvaradob validation, leading `www.` ignored, share flagged).

| Real addresses | URL head | Link check |
|---|---|---|
| Good, no subdomain | 27 of 1,725 (1.6%) | 30 of 1,725 (1.7%) |
| Good, with a subdomain | 62 of 437 (14.2%) | 54 of 437 (12.4%) |
| Bad, with a subdomain | 535 of 615 (87.0%) | 534 of 615 (86.8%) |

**Why we stopped.**

- **Low chance of passing.** About 1 in 10 with the owner's limits as written. This is a judgement, not a measurement: no candidate was trained.
- **`.com` is limited by the features.** Training already has 2,162 good `.com` rows with a subdomain, yet inside `.com` the head separates good from bad much less well (AUROC 0.813, against 0.935 over all endings). More good rows are unlikely to help much there (inference). Other endings do lack good examples, but only 19 of the 62 false alarms are on them, and the limit needed 21 fewer.
- **Cost of the locks.** A new model file changes its hash in every Report, so all 2,325 golden rows (775 on each of three heads) would change and need checking.

**Still open.** Small genuine sites still pay for this. Outside the Tranco top 10,000, the Link check flags 54 of 247 real good addresses with a subdomain (21.9%, 95% interval 12.0 to 37.1). Inside the top 10,000 it flags 0 of 190. The URL model alone can only reach Suspicious (C2).

**What would reopen it.** Work on the full-URL model (D8), which would replace this head. The baseline and the data audit from stage 1 can be reused then.

**Limits.** Validation was already used for 0.662, D62 and D63, so it is not fresh. TEST rows were dropped. The Link check numbers use the link lists on disk on 26 December.

**Report.** `reports/url_subdomains_stage1.md`; unused pre-registration `reports/url_subdomains_prereg.md`; script `src/eval_url_subdomains.py`; tests `tests/test_eval_url_subdomains.py`. Branch `url-subdomains-v1`, not merged.

### D65 — Free-hosted links: clearer wording, no name rule (2026-12-26)

**Question.** How can the app warn about scam pages on free hosting (vercel.app, pages.dev, netlify.app and similar) without accusing the honest people who use the same services?

**Baseline** (blocklists off, because the December feed is also the app's own OpenPhish list; links raised to Suspicious or higher).

| Free-hosted links | Raised today |
|---|---|
| Scam, OpenPhish 5 October | 13 of 140 (9.3%) |
| Scam, OpenPhish 26 December | 25 of 129 (19.4%) |
| Good, ealvaradob | 2 of 524 (0.4%) |
| Good, Play developers 2021 | 592 of 71,763 (0.8%) |

The rest get "Can't judge", and the advice on that result was "Paste the whole message, including any link.", which does not help with a lone link.

**Decision (owner).**

- **Option E: build clearer wording.** The level stays "Can't judge". The page says that the address does not show who runs it, and tells the user what not to enter. The approved text is in section 5 of the report.
- **Option A: Google Safe Browsing, only if its test passes.** The owner runs `scripts/eval_safe_browsing_platforms.py` with their own key, after the reply format is fixed.
- **No name rules.** No collection of good pages.dev and vercel.app names, because nothing would use it now.

**Why name rules were rejected** (share of the 96 December scam names that get "Can't judge" today, against all good Play names).

| Rule | Scam names newly raised | Good names newly raised |
|---|---|---|
| Longer brand list with misspellings | 5 of 96 (5.2%) | 0.2% |
| Naming patterns seen in October | 13 of 96 (13.5%) | 0 |
| Random-looking names | 18 of 96 (18.8%) | 4.2% |
| The URL model, switched on | 83 of 96 (86.5%) | 34.7%, and all 49 on vercel.app |

None reaches 25% without accusing honest people. Most scam names carry no brand, and a scammer can change a pattern at no cost.

**Limits for any future name rule.** F1: at least 25% of the scam names that get "Can't judge" today are raised, counted by name, with the lower end of the 95% interval at 15% or more, on a feed that did not supply the rule. F2: at most 2 extra false alarms per 100 good pages, no platform above 5, with at least 150 good names each from pages.dev and vercel.app and at most 2 of them raised. F3: no change for links that are not on a hosting platform. F4: a name alone never gives Likely scam. F4 covers free hosting only for now.

**Still open.**

- On user-content platforms an address alone can reach Likely scam (the made-up `hdfc-offers.edgeone.dev`), which F4 does not cover.
- wasmer.app and several dynamic-DNS suffixes are not on the platform lists.
- Indian brand names are not checked on free hosting (`hdfc-offers.pages.dev` gets "Can't judge"). Adding them caught none of the 1,546 unjudged names in the OpenPhish files and ealvaradob.

**Limits.** No page was opened. The good Play names are a 2021 snapshot of app developers, and there is only 1 on pages.dev. TEST rows were dropped.

**Result of the Safe Browsing test (option A), 2026-12-26: failed, not switched on.** The owner ran `scripts/eval_safe_browsing_platforms.py` with their own key, on the OpenPhish feed saved about two hours earlier. The self-test passed: the service answers in JSON and the reply is read correctly. The pass mark was set before the run: at least 25% of the scam pages that get "Can't judge" today listed by host, and at most 6 of 300 good pages.

| Group | Pages | Listed by host (what the app sends) | Listed by host or path |
|---|---|---|---|
| Scam, "Can't judge" today | 96 | 7 (7.3%, 95% interval 3.6 to 14.3) | 9 (9.4%, 5.0 to 16.9) |
| Scam, already Suspicious by name | 19 | 7 (36.8%) | 7 |
| Good, ealvaradob | 300 | 0 (0%, up to 1.3) | 0 |

- It accuses nobody wrongly here, but it misses more than 9 in 10 of the pages it was meant to catch. Sending path hashes adds only 2 pages, so D23 (no path) stays.
- The app stays as it is: the option E wording covers these pages, and Safe Browsing stays off unless `SAFE_BROWSING_KEY` is set.
- Limits: one feed, one moment, soon after the pages were reported. Google may list some of them later; that was not measured. The same pages were not counted again.

**Report.** `reports/free_hosting_stage1.md`; scripts `src/eval_free_hosting.py` and `scripts/eval_safe_browsing_platforms.py`; tests `tests/test_eval_free_hosting.py`. Branch `free-hosting-v1`.

### D66 — Nine "flix" piracy names, no general rule (2026-12-26)

**Question.** The piracy catalog (D61) had only FlixHQ from the "flix" family. How should the Link check warn about the others (`bollyflix.vote`) without accusing Netflix, FlixBus and other ordinary names?

**Decision (owner).** Add nine named sites to `src/shield/links/piracy_sites.json`. The matcher, the warning wording, the Suspicious ceiling, the allowlist and all older entries are unchanged. `own_domains` is empty for all nine. The catalog now has 52 sites and 63 stems (51 normal, 12 strict).

| Site | Category | Stems | Mode |
|---|---|---|---|
| BollyFlix | indian | `bollyflix` | normal |
| 9xflix | indian | `9xflix` | normal |
| MoviesFlix | indian | `moviesflix`, `themoviesflix` | normal |
| PelisFlix | global_streaming | `pelisflix` | normal |
| MyFlixer | global_streaming | `myflixer`, `myflixerz` | normal |
| Flixtor | global_streaming | `flixtor` | normal |
| Braflix | global_streaming | `braflix` | normal |
| SFlix | global_streaming | `sflix` | strict |
| BFlix | global_streaming | `bflix` | strict |

**Why there is no general "ends in flix" rule.** Hundreds of names in the Tranco top 1M end in "flix": about 420 in the owner's review, 384 when only the registered name is counted. They include Netflix's own domains, real businesses and adult sites, so "a well-known piracy site" would often be false.

**Why two are strict.** `new` is filler in normal mode, so a normal `sflix` would read `newsflix.at` as "new" + "sflix", and a normal `bflix` would read `newbflix.com` the same way. Strict mode accepts only digits or separate filler pieces, and skips the Tranco top 100k.

**Left out on purpose.** `pobreflix`, `wiflix` and `theflixer`: no solid public record was found. Tests check that `pobreflix.sale`, `wiflix.tv` and `theflixer.sx` stay unmatched.

**Public records** (found by the owner's reviewer; not opened by CC).

- BollyFlix: Delhi High Court suit against DEMBED2.COM, DoT blocking letter, April 2025.
- 9xflix: Delhi High Court order reported by TorrentFreak.
- MoviesFlix: Delhi High Court, CS(COMM) 457/2019.
- PelisFlix: Delhi High Court order of 18 December 2025, reported by TorrentFreak.
- MyFlixer, BFlix: UK High Court blocking order, reported by TorrentFreak.
- SFlix: MPA blocking complaint in the Philippines, 2024, reported by TorrentFreak.
- Flixtor: UK blocking action, 2022, reported by TorrentFreak.
- Braflix: shutdown reported by TorrentFreak, November 2024.

**Counts (tuned after seeing Tranco).** The names were picked from this same list, so this is not a false-alarm rate. The first run of D61 (460 matches, 1 false alarm, 7 unclear) stays the one to quote.

| Tranco list as refreshed after D61 | Before | After | New | Lost |
|---|---|---|---|---|
| Matches, top 1M | 482 | 578 | 96 | 0 |
| Matches, top 100k | 116 | 135 | 19 | 0 |

- The "before" is 482 and not D61's 477 because the list was refreshed: 26 matches came in and 21 dropped out. The 26 are listed in the report without a verdict.
- The 96, read from the address alone: 91 mirrors, 5 unclear (`bollyflix.co.za`, `bollyflix.nz`, `braflix.uk`, `sflix.film`, `bflix.mx`), 0 false alarms. Nothing was dropped or allowlisted because of them.
- Made-up mirrors: 759 of 759 matched (626 of 626 before). Near-miss addresses: 19 of 237 flagged, the same 19 as before.

**Limits.**

- A word glued to the name is still missed (`bollyflixpro`, `mybollyflix`), and so is `hd` on a strict name (`sflixhd`).
- A genuine site with one of these names would be flagged. The five unclear ones could be such sites; nobody opened them.
- Any other "flix" piracy site is not caught.
- `sflix` and `bflix` do not match without the Tranco list, or on a site in its top 100k.

**Report.** `reports/piracy_site_check.md`, section 5. Sections 3 and 4 are now fixed records, because the 17 December list is no longer on disk. Script `scripts/piracy_site_check.py`, verdicts `scripts/piracy_site_verdicts.json`, tests `tests/test_piracy_sites.py`. Branch `piracy-flix`.
