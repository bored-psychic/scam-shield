# Scam Shield: product architecture

The design of the product as built, and of the parts still to come. Decision IDs are in `docs/decisions/README.md`, which is the source of truth: this document was written once, after D1-D18 were all decided (2026-10-28), and changes only when a decision there changes the design. Per-module detail lives next to the code (`src/shield/*/CLAUDE.md`, `frontend/CLAUDE.md`); numbers live in `reports/`.

The target: *a person pastes or screenshots a message in English, and within a few seconds gets a correct verdict, the reasons, and what to do next, with few false alarms on normal messages.* Each design choice is tagged with the part of that sentence it serves: **[fast]**, **[correct]**, **[reasons]**, **[next]**, **[few-FA]**.

## Context: what the design has to work around

- **Out-of-distribution failure.** Models trained on one source do badly on another. Leave-one-source-out AUROC for the fine-tuned MuRIL drops 0.227 on `india_fraud_final` (benign accuracy 0.116 at 0.5), the main argument for real Indian genuine messages in splits-v3 (`reports/eval_muril_v2.md` §9). Real messages behave like a new source.
- **English-only scope (D31).** The Hindi / Kannada rows are machine translations, train only (D20, D26), plus `synth_india` templates. The English-only guard defines how the app handles text outside its scope (§1).
- **The URL head is weak on its own.** Host-only test AUROC 0.859 (`reports/url_head.md`); it flags free-hosting sites. So it cannot give Likely scam alone (C2) and link checks carry the weight (D23).
- **Rules and tactic tags are hand-written** and unchecked in Hindi and Kannada.

---

## 1. Design principles

1. **Verdict first, details later [fast].** The page asks for an offline analysis first (no network call), shows the verdict, then asks for the live link checks and updates the link cards. A slow registry never delays the verdict (`src/shield/api/main.py`: `AnalyseRequest.live`).
2. **Five verdict levels [correct, few-FA]:** `Likely scam` / `Suspicious` / `No warning signs found` / `Promotional` (D22) / `Can't judge`. Can't judge is returned when there is too little text to read (fewer than 3 words once links are removed, `router.MIN_PROSE_WORDS`) and no link that could be scored, or when the only links cannot be judged (a free-hosted site, a shortener not expanded). Never "Safe". Promotional exists only with a sender (D22), which the UI no longer asks for (D18).
3. **Rules and link checks only raise a verdict, with narrow exceptions [few-FA].** Hard rules act as floors after the model (`src/shield/messages/rules.py`, `core/router.py`): the OTP / PIN / CVV request rule and the PIN-to-receive rule (R2) force at least Suspicious; the gambling floor (G1) forces Suspicious on a link. Positive link evidence P1 / P2 (D23) applies only without a hard-risk signal, and P1 can take a Likely scam message to Suspicious ("Lowered from..." line, D24). Floor strengths are in D16.
4. **Reasons do not depend on the model [reasons].** The top three reasons come from rules, link evidence, tactic tags and then the text model, in that order (`core/report.py`), so explanations survive a text-head swap.
5. **Exactly one code path may touch the network.** `src/shield/core/net.py`: https only, exact host allowlist, IP literals refused, redirects never followed, no cookies or proxies, at most 2 s per call and 4 s per message. This turns CLAUDE.md rule 8 (never visit a link from a message) into a property of the code. `tests/test_api.py` T7 patches sockets and checks that link-bearing input analysed offline makes zero attempts. List downloads belong to `src/update_link_lists.py`; the API process calls `net.forbid_updates()` at start-up.
6. **No user content touches the disk or the logs.** Details in §5.4.
7. **`textprep.model_text` stays the only model-input preprocessing (rule 11).** OCR output is plain text as a person would type it (reading order, joined lines, link repairs, D19b); that is OCR post-processing, not model preprocessing. D11 adds a *folded view* for rules and the lexicon only (NFKC, zero-width characters removed, homoglyphs folded); models never see it, so rule 11 holds.

**English-only guard (D32).** `SHIELD_ENGLISH_ONLY` defaults on. For `hi`, `kn`, `hinglish` and `other`, the router ignores the text head's level and still applies the rule and link floors. The result is Can't judge unless raised. Level `0` (clean) and a Promotional result from registered-sender evidence are excluded for these inputs. The reason is "English only: this checker reads English messages, so the text of this message was not scored." Report schema stays "6". Set `SHIELD_ENGLISH_ONLY=0` to restore the D5 language cap.

---

## 2. Code layout and shared core

`src/` holds the research scripts and the single copies of `textprep.py`, `url_features.py` and `pii.py` (importable from anywhere after `pip install -e .`, `pyproject.toml`). The product is the package `src/shield/` plus the React app in `frontend/`.

```
src/shield/
  contracts.py        # pydantic Report contract, SCHEMA_VERSION "6" (Level, Evidence, LinkInfo, Fact, InputKind, Details, ...; D29 / W1 added Report.input and details)
  config.py           # paths, active text head, switches (SAFETY_ADVICE_CAP, CRTSH_CHECK, URL_ALONE_MAX_LEVEL, URL_FLAG_THRESHOLD, INVEST_RULES, SHIELD_ENGLISH_ONLY)
  examples.py
  api/       main.py (FastAPI: /api/health, /api/analyse, /api/check (one endpoint for the tabs, W1: auto / message / link / email, other kinds 501 until built), /api/ocr), upload.py (hard-capped in-memory multipart reader)
  core/      router.py (analyse(): entities -> engines -> levels; assess_links(): the link ladder, reusable by other inputs), intake.py (classify(): message / link / upi_id / qr, labels only), lang.py (detect_lang + English-only reason and legacy D5 cap), verdict.py (level_of, fuse), report.py (router result -> Report: evidence,
             top-3 reasons, advice), risk.py (0-100 warning-sign meter, D24), advice.py (what to do, per level), sender_rule.py (D22),
             net.py (the only outbound HTTP)
  messages/  text_head.py (TextScorer: RobertaScorer, the default; MurilScorer; TF-IDF baseline), rules.py (OTP / PIN / CVV, PIN-to-receive, advisory phrases),
             invest_rules.py (A1-A12, raise only), tactics.py, threats.py, sender.py
  links/     lexical.py (host-only URL model), platforms.py (shorteners, free hosts), lookalike.py (brands, homographs, R10), lists.py (OpenPhish,
             URLhaus, Tranco, RDAP bootstrap, IP -> ASN), live.py (RDAP, DoH, crt.sh, Safe Browsing, shortener expansion; in-memory cache),
             reputation.py (the evidence ladder), gambling.py (G1)
  email/     metadata.py (bounded optional fields and pasted-header parsing), rules.py (offline email floors and facts, D29 W7/W13)
  ocr/       reader.py (local Tesseract, D19)
extension/   Chrome MV3 extension (D41-D44, D47, D52): page, selection, link and Gmail checks and the side-panel chat; talks only to the loopback API
frontend/    React + Vite + Tailwind + Motion (D9); src/update_link_lists.py and src/pull_urls.py are the refresh jobs
tests/       test_*.py wrappers (contract, API, OCR, links, gambling, risk, sender, demo, investment rules), tricky_inputs.py
```

**Not built:** a lexicon in YAML and study mode (D13).

### Stable interfaces

| Interface | Methods | Now | Later |
|---|---|---|---|
| text head (`TextScorer`) | `score`, `explain`, thresholds, `textprep` marker | `RobertaScorer` on `models/finetune/roberta_len128_b64_...`, the default since D51; `SHIELD_TEXT_HEAD=muril` loads `MurilScorer` (D27, the rollback) and `SHIELD_TEXT_HEAD=baseline` the TF-IDF head | The D31 leave-one-source-out fold is done (red flag on benign accuracy, a known limit); the real-message gate (D54, the D31 item 3 check) ran once and passed; recall was not measured |
| URL model | `score_many`, `breakdown` | host-only gradient boosting (D8) | the full-URL view, last (D8) |
| OCR | `read_image(bytes) -> text, lines` | Tesseract `eng+hin+kan` (D10) | |
| link checks | pure functions over a link plus the lists and live results (`reputation.py`) | offline ladder, live checks | |

**The Report contract.** Every response is a `Report` (`src/shield/contracts.py`): level, risk score, reasons, advice, evidence, a child `Report` per link with a `LinkInfo` fact sheet (each fact carries `effect`, `why`, `source`, and `sent`, the registered domain sent to a service), `lowered`, `meta`. Detection stays in Python; the frontend renders one `Report` and holds no detection or advice logic. A schema change a consumer would notice bumps `SCHEMA_VERSION`; `frontend/scripts/dump_fixture.py` regenerates the frontend fixtures.

**Model swap.** Each bundle carries `shield_meta.json`: the `textprep` marker, the `split_map` SHA-256, temperature and cut-offs fitted on val by `src/calibrate_text_head.py`, git commit. The loader refuses a bundle without a calibration block, a smoke or LOSO bundle, or a wrong marker (D27). The earlier splits-v3 head gates are in D5 and `docs/plans/splits_v3.md`. The frozen real-message test set was scored once (rule 12).

RoBERTa-base is the default text head since D51 (2026-12-10). Its English validation F1 is 0.9582 versus 0.9378 for MuRIL on the same corrected labels (5,165 rows; `reports/roberta_prep/`), and it passed the pre-registered public-test check (`reports/roberta_test_v1.md`: F1 0.9283 vs 0.8822 on the corrected labels, behind on the original spam-as-scam labels). The owner switched before D31's leave-one-source-out fold and real-message gate. The fold (`india_fraud_final`, run later on 2026-12-10, branch `roberta-loso`) raised a red flag: benign accuracy 0.403 against a pre-registered floor of 0.80 (MuRIL's fold 0.117). The owner kept RoBERTa and recorded it as a known limit: an unseen message style gets many false alarms on both heads. The pre-registered real-message gate on a fresh consented batch (D31 item 3, run as D54) ran once: false alarms on English genuine messages were 15.18% for RoBERTa against 75.47% for MuRIL, the limit was met, and RoBERTa stays the default. Recall on real messages was not measured. A missing RoBERTa bundle stops the app. Rollback uses `SHIELD_TEXT_HEAD=muril`.

### Message flow

```
image --OCR (local Tesseract, in memory)--> text the user checks and edits --> POST /api/analyse (text, live?, expand?)
text --> links extracted (textprep) --> detect_lang --> English-only guard --> model_text(text) --> text head (calibrated) --> text level when scored
      --> rules (OTP / PIN / CVV, PIN-to-receive, investment A1-A12) --> floors
      --> each link: host-only URL model + offline checks (lists, lookalike, homograph, gambling) [+ live checks when live=true]
      --> fuse(available text level, URL level) --> link positives P1 / P2 --> D5 cap in legacy mode --> optional sender rule (dormant) --> level, risk score, reasons, advice
```

**Fusion.** The shipped fusion is the max rule (`core/verdict.py` `fuse`): the higher of the text and URL levels, and both at least Suspicious gives Likely scam. The host-only URL model alone is capped at Suspicious; Likely scam from the URL side needs a link-check red flag R1-R9 (C2). The draft's fitted logistic-regression fusion was not built; the max rule stays unless a fitted one beats it on val and per source.

---

## 3. Backend and frontend stack

- **Backend: FastAPI + uvicorn**, one process, bound to 127.0.0.1:8000. Models and link lists load at start-up (`lifespan`). No request-body logging, no docs or OpenAPI page, CORS only for the Vite dev server.
- **Frontend: React + Vite + Tailwind + Motion (D9)**, replacing the draft's server-rendered HTMX + Jinja plan. FastAPI serves the `Report` as JSON; the approved design is `docs/design/` (V1: dark stage with a dotted globe, bento result layout, radar meter; light theme and fonts D25). Every asset is bundled or self-hosted: no CDN or Google Fonts at runtime. The globe animation is simulated from published rankings and labelled "not live" (G2).
- **Where it runs (D1):** on the Mac, `./run.sh` starts the API and the Vite dev server; the dev server listens on all interfaces so a phone on the same hotspot can open the page, while the API stays on 127.0.0.1 behind the dev server's `/api` proxy. Hosting (Hugging Face Spaces) is a later option and would change the privacy statement.
- **Gradio** was retired on 2026-10-28 as D9 says: `src/app.py` is deleted and Gradio is out of `requirements.txt` and `pyproject.toml`. `./run.sh` is the only way to start the app.

---

## 4. OCR (D10, D19, D19b)

**Tesseract 5 only.** `src/shield/ocr/reader.py` re-encodes the image in memory with Pillow (EXIF, grayscale, invert if dark, no upscaling) and pipes it to `tesseract stdin stdout` with `eng+hin+kan`, `--psm 6`; no temp file and no pytesseract (which writes temp files). `src/shield/api/upload.py` reads the multipart body with a hard cap in memory, because Starlette spills uploads over 1 MB to disk. Accepted: PNG / JPEG / WEBP by magic bytes, at most 8 MB and 6000 px.

The draft's other candidates (EasyOCR, IndicPhotoOCR) were never built, so the multi-engine evaluation and its decision rule were not run; Apple Vision was dropped (no evidence of Hindi / Kannada). Measured quality (`reports/ocr_cer_public.md`, `src/ocr_cer.py`): 24.3% character error rate on 5 real public English screenshots (target 3%, not met); the rupee sign is often misread, and a link can come out with one wrong character.

**UI consequence, the design rule that follows from the measurement:** the OCR text always goes into an editable box and the user confirms it before analysis; the image is never stored or sent, and the page tells the user to check amounts and links. Two narrow link repairs (D19b) exist; the rest are left visibly broken, because a wrong-but-plausible host is worse than a broken one.

---

## 5. Links engine: reputation design (D2, D3, D12, D14, D16, D23)

### 5.1 Signals

| Signal | Offline / live | What leaves the machine | Level effect |
|---|---|---|---|
| Host-only URL model (`links/lexical.py`) | offline | nothing | Suspicious at most when alone (C2); flag threshold 0.662 (C3) |
| Platform knowledge (shorteners incl. the maintained list, free hosts, user-content hosts; `links/platforms.py`) | offline | nothing | a platform is never judged by its registered domain; unexpanded shortener -> Can't judge |
| Brand lookalike R4, exact brand name on a non-official domain R10, IDN homograph R3 (`links/lookalike.py`) | offline | nothing | R4 / R10 Suspicious, R3 Likely scam |
| Raw IP host R5 | offline | nothing | Suspicious |
| OpenPhish + URLhaus (R1) | offline lookup of a list downloaded by `update_link_lists.py` | nothing at lookup time; the UI shows the list's age | Likely scam; a list older than 7 days reads "couldn't verify" |
| Tranco 1M | offline | nothing | top 10k, not a platform / shortener / gambling site: P2, link "No warning signs"; popularity otherwise display only |
| Gambling lookup (G1, `links/gambling.py`) | offline | nothing | Suspicious, never Likely scam on its own |
| `.bank.in`, verified `.brand` TLDs | offline | nothing | P1 (can lower, see §1.3); `.gov.in` / `.nic.in` and high-abuse TLDs are display only |
| **RDAP domain age** | live | the registered domain, straight to the TLD registry through the IANA bootstrap | R7: registered < 30 days -> Suspicious |
| Cloudflare DNS-over-HTTPS + offline IP -> ASN | live | the registered domain; the IP is never contacted | R6: shares a server with listed hosts (CDNs excluded) -> Suspicious |
| Google Safe Browsing v5 | live, only if `SAFE_BROWSING_KEY` is set | 4-byte hash prefixes | R2 -> Likely scam; non-commercial use, attributed in the UI |
| Shortener expansion | live, **on a button press only (D3)** | the short link, to its shortener, no redirects followed, at most 3 hops | the destination is then judged like any link |
| crt.sh first certificate | live, **off by default (C1)** | the registered domain | R8: first certificate < 7 days, only when no RDAP date, Suspicious |

Never done: any request to the target host or its IP, screenshots of the target, VirusTotal (it takes the full URL), phone-number reputation. Tranco, OpenPhish and Safe Browsing are non-commercial sources; replacements are listed in `docs/decisions/D23_link_checks.md`.

### 5.2 Combining signals: a transparent ladder, not a learned model

A learned combination cannot be trained honestly here: Tranco domains are old and popular by construction, and feed domains looked up days later were taken down, so a model would learn when the lookup happened. The ladder in `src/shield/links/reputation.py` (header comment is the rule list; D14, D16):

- **Likely scam:** R1 (list), R2 (Safe Browsing), R3 (homograph); R9, two or more of R4-R8 / R10 on one link.
- **Suspicious:** R4 lookalike, R5 raw IP, R6 shared listed server, R7 registered < 30 days, R8 first certificate < 7 days (only when the date cannot be checked), R10 exact brand name on a non-official domain.
- **Display only:** domain age 30-179 days, registration length, registrar, RDAP status, provider, country, popularity outside the top 10k, abuse TLD, international address.
- **Positive (P1, P2):** only without a hard-risk signal in the message and never against a red flag on the same link; wording is "a well-known website", never "safe".
- **Can't judge:** a free-hosted or shortened link with no hit and no expansion.
- A failed live check shows "Couldn't verify (...)" and is never cached or read as a good sign.

Evaluation: `reports/link_signals_val.md` (flags on val URLs and messages) and `reports/eval_live_links.md` (a live run, which is why crt.sh is off, C1).

### 5.3 How it is shown

The link panel breaks the address into parts and highlights the registered domain, then a checklist of facts (lists with their age, registered N ago, popularity, lookalike, short-link destination), each with a plain "why". Each fact that came from a live call records what was sent (its `sent` field, the registered domain and the service). Pending checks show a spinner; a timeout shows "couldn't verify (timed out)". A verdict raised by the live checks says "Raised after the website checks". The page states that the link was not opened.

### 5.4 Privacy (what never leaves or persists)

- **Image bytes stay in memory** (D19): re-encoded with Pillow and piped to Tesseract; no temp file.
- **No content in URLs or logs.** `/api/analyse` and `/api/ocr` are POST; text, sender and image are never logged or written; uvicorn's access log shows method, path and status only. Only a registered domain (or the one short link on the button press) leaves the machine, never message text (rule 8).
- **Email metadata stays local and in memory.** The Email tab sends optional sender fields, attachment names and pasted headers to the local API. The message model and link extraction read only the subject and body. Only their existing extracted links can trigger live behavior. No metadata DNS queries, attachment contents or MIME bodies are read. The header field is capped at 65,536 UTF-8 bytes and only the header block is parsed. The Report shows masked descriptions without raw names, addresses, filenames, validation input or invented text spans.
- **The live-check cache (D12)** is in memory only: a 2,000-entry LRU in `links/live.py` with a TTL per check (RDAP 24 h, DNS 1 h, crt.sh 24 h, Safe Browsing 30 min, expansion 1 h). Failures are never cached. It is gone when the server stops, so there is no on-disk cache and no clear button; this replaced the draft's SQLite cache with 30-day hashed keys.
- **The browser** loads no third-party assets and stores one thing in `localStorage`: the light / dark choice (`frontend/src/lib/theme.ts`, every access in try/catch). This relaxes the draft's "nothing in localStorage".
- **Disagreeing with a verdict (D5c)** must store nothing by default; only an opt-in study / volunteer mode may save masked text, verdict and the user's label locally. No dispute button or study mode exists yet.

---

## 6. Result screens

**One result layout** (`docs/design/`, V1, D4, D24):
1. **Verdict panel:** level word, icon, one line, and the radar meter. No percentage (D4): the 0-100 `risk_score` is a warning-sign meter inside the band of the final level, not a probability, and never contradicts the verdict; Can't judge shows no score and a grey meter. A calm "Lowered from..." line appears only when a brand-owned link (P1) really lowered the level.
2. **Why (top 3):** plain sentences, the exact phrase underlined in the message. Order: rules, link evidence, tactic tags, model.
3. **Link panel:** §5.3.
4. **What to do now:** from `core/advice.py` per level (the frontend owns no advice copy), plus an English investment card ("Before you invest", SEBI) when an investment rule fired. On Suspicious and Likely scam an English helpline row follows with 1930 and cybercrime.gov.in (`frontend/src/lib/helpline.ts`, D33). The Hindi / Kannada language switch was removed.
5. Warning cues are shown only when the verdict is at least Suspicious; on No warning signs they stay neutral so a genuine bank alert is not shown "authority" as a red flag [few-FA].

**Input:** a paste box with live detection chips, or a screenshot (paste, drop, picker); the OCR text is shown for the user to correct (§4). The optional sender field was removed from the UI (D18); the backend keeps the sender rule.

**Email (D29 W7/W13).** Metadata warnings are raise-only and appear under Sender details and in the existing reasons and advice. The topmost pasted Authentication-Results header is unverified, and reported passes have no verdict effect. EM2 is enabled with the owner-approved 2026-11-16 built-in, non-exhaustive list of 29 provider domains. Matching uses the case-insensitive registered domain, including its subdomains. It requires a bank, government or known-brand claim in the display name. Business domains and look-alike free-mail domains are not covered by EM2; other existing rules are unchanged. Only constructed-case behavior has been checked for the email metadata module. No public email dataset validation or real Indian email accuracy is claimed.

**Languages (D31, D32).** The UI, reasons and advice are English. `Report.meta.lang` records the detected language. `detect_lang` adds `other` for letters mostly in another script, such as Tamil or Arabic, and keeps `unknown` for inputs with no letters. The Hinglish heuristic requires at least 2 distinct Hindi function words and at least 15% of words. The guard in §1 handles text outside scope.

**Study mode (D13).** A small user study in mid / late November (about 8-10 people, about 10 messages each, with and without the app). Its design, including a way to hide the reasons and advice and what is logged (only the participant's answers on prepared stimuli, never pasted content), is a later session. Not built.

---

## 7. App lookup and earlier module plans

**App lookup (D33, D34).** The UI displays only RBI directory status. The API still returns "Not in our list yet", and `src/shield/apps/catalog.json` has 0 apps. The git-ignored local copy at `data/reference/rbi_digital_lending_apps.json` was refreshed on 2026-12-10 from a user-downloaded export (465 apps, 1,219 DLA names; previously, 2026-11-19: 3,091 rows, 441 apps, 1,183 names, rebuilt with names on 2026-11-21). **D38:** a lookup whose name, package or Play Store link has a whole-word lending word and whose package and name (or brand before ":" / " - ") are nowhere in the export is Likely scam (`apps.rbi_unlisted_lending`, raise-only); listed apps and non-lending misses keep their results.

The draft's Transactions and Apps design notes put deterministic rules and advice first, with ML only where data exists. A QR that pays when a message promises a refund was the case D16 left open. The draft kept "a screenshot can't prove a payment" as a fixed line. The investment-scam rules are in `invest_rules.py` and `docs/plans/investment_scams.md` (A1-A12).

---

## 8. Status and what remains

**Built:** the Messages path with OCR; MuRIL text head with calibration (D27); host-only URL model; the link evidence ladder with live checks (D23, C1-C3); gambling (G1); OTP / PIN / CVV, PIN-to-receive (R2) and investment rules; sender rule (backend, dormant, D22); the risk meter (D24); the React frontend; real-message intake with the frozen TEST / POOL split (D-a); the Chrome extension (D41-D44); RoBERTa as the default text head (D51) and the real-message gate (D54).

**What remains.** Splits-v3 training on the genuine groups of `pool_v2` (to cut false alarms); collecting real scam messages from ordinary phone numbers, with consent; a new consented batch for any future gate; the Wakefit false positive in the link model; the open layout and contrast items (BUGS.md); the user study (D13); the final report. The full-URL view of the URL head is the last item (D8).

## 9. What to cut if time runs short (first cut first)

crt.sh is already off (C1). Then: Safe Browsing (keep the local lists); shortener expansion (keep "can't verify: hidden destination"); model highlights for MuRIL; the full-URL view (D8, already last). Transactions and Apps are outside the core.

**Never cut:** Messages + OCR, the false-alarm evaluation on genuine messages, "Can't judge", the no-network gate, the final real test set (once), the user study, and the adversarial results.

---

## 10. Decisions

All decided; the log (`docs/decisions/README.md`) has the full text, dates and evidence.

| ID | Decision | How |
|---|---|---|
| D1 | Run locally on the Mac, reachable over a phone hotspot; Hugging Face Spaces later | user |
| D2 | Live checks on: RDAP and local lists; Safe Browsing only with a key; crt.sh fallback only (now off by default, C1) | user; built (D23) |
| D3 | Shortener expansion only on a button press | user; built |
| D4 | No percentage; four-zone meter that never contradicts the verdict | user; built (D24) |
| D5 (+b, c) | Operating-point targets (Likely scam <= 1%, Suspicious+ <= 5% of hard-legit templates), promo_gray, dispute button stores nothing by default | user; design targets until real-dev exists |
| D6 | Earlier Hindi / Kannada / Hinglish scope | superseded by D31 and D32 |
| D7 | Real-dev and final sets: TEST / POOL grouped freeze (D-a), POOL-val = real-dev (splits-v3 D-v3.1) | by build |
| D8 | URL head stays host-only; the full-URL view is the last item | user 2026-10-28 |
| D9 | React + Vite + Tailwind + Motion on FastAPI JSON; Gradio retired (done 2026-10-28) | user; built |
| D10 | OCR: Tesseract only; user checks amounts and links (CER 24.3%) | by build (D19, D19b) |
| D11 | Rules and lexicon match on a folded view; models read only `model_text` | user 2026-10-28; built 2026-10-28 (`shield.core.fold`) |
| D12 | Live-check cache in memory only, TTL per check, failures never cached | by build (D23) |
| D13 | Small user study mid / late November | user 2026-10-28; design later |
| D14 | Ladder numbers as in `reputation.py` (< 30 days; 30-179 display; cert < 7 days fallback; Tranco top 10k) | by build (D23) |
| D15 | Earlier helpline review decision. The Hindi / Kannada wording review is moot | superseded by D31 and D33 |
| D16 | Floors: lists, Safe Browsing, homograph -> Likely scam; gambling, OTP, PIN-to-receive -> Suspicious | by build |
| D17 | Earlier plan for Hindi / Kannada reasons and advice | superseded by D31 and D33 |
| D18 | Sender-ID check built in the backend, removed from the UI, dormant | by build (D22) |
| D31 | Final version English only. MuRIL for the demo at the time; RoBERTa-base later became the default (D51) and its real-message gate ran once and passed (D54) | user 2026-11-19 |
| D32 | English-only text guard, with D5 cap available as a fallback | built (`893022d`) |
| D33 | RBI-only App lookup wording and English-only helpline and investment card | built (`036c152`, `aafe347`) |
| D34 | RBI directory refreshed to 465 apps, 1,219 names on 2026-12-10 (previously 441 apps on 2026-11-19) | 2026-11-19 |
| D36 | D5 policy for legacy comparison tests and saved-verdict floors, guard on for CT08b | built (`19b9c16`, `432bf42`) |
| D51 | RoBERTa-base is the default text head after the pre-registered public-test check; LOSO fold done with a red flag on benign accuracy (known limit); the real-message gate of D31 (item 3) ran once and passed (D54); rollback `SHIELD_TEXT_HEAD=muril` | owner 2026-12-10 |
| D52 | Extension: unknown or copyright-line seller identity; wrapped purchase buttons mark a shop; the © line does not count when the footer says Powered by Shopify | owner 2026-12-10 |
| D53 | 12 px allowed for the eight v3 result labels (approved design exception; the rest keeps the 14 px floor) | owner 2026-12-11 |
| D54 | Real-message gate v2: false-alarm rule met, RoBERTa stays the default; recall not measured; the TEST is spent | pre-registered, run once 2026-12-12 |
| Also | G1 gambling, R2 PIN-to-receive, D19 / D19b OCR, D20 / D26 translated rows (train only), D21, D23 link checks, D24 meter, D25 fonts and light theme, D27 MuRIL head, C1-C3 link tuning, V1 / G2 visual direction, D-a phones for training and test | see the log |

---

## 11. Verification

- **Tests:** `.venv/bin/python -m pytest -q` runs one wrapper per test file (contract, API, OCR, links, gambling, risk, sender, demo and others); each wrapper runs its numbered checks. Run it on all three text heads (unset = RoBERTa, `SHIELD_TEXT_HEAD=muril`, `SHIELD_TEXT_HEAD=baseline`); tests pick their locks by the head the process loaded. `tests/test_api.py` T7 is the no-network gate. The demo set `docs/demo/` is locked by `tests/test_demo.py` (`reports/demo_check.md`). Frontend: vitest and the Playwright checks in `frontend/e2e/` (`frontend/CLAUDE.md`).
- **Language policy in regression tests (D36).** CT08, the golden email reference and Z7 pin the D5 policy. CT08b uses the English-only guard and checks that English and unknown inputs match the old digests. Other-language inputs must carry the English-only reason and exclude clean and Promotional results. `sms_v2_cv.floor_rows` uses the D5 policy that produced the saved shipped verdicts and restores the flag in a `finally` block.
- **Current verification.** Full pytest on the default head (RoBERTa): 4649 passed, 1 skipped, 0 failed (latest run). Extension: 94 of 94 (`node --test extension/test`). The browser suites (contrast, axe, apps) have not been rerun since the last UI change (BUGS.md).
- **Evaluations** (each writes `reports/`): `src/eval_text_head.py` (one command per model: bundle check, val re-score on the Mac, test scored once, cached), `src/eval_loso.py`, `src/eval_real.py` (the real-message TEST set, once, logged in `reports/real_eval_ledger.md`), live link evaluation (`reports/eval_live_links.md`), `src/ocr_cer.py`.
- **Not yet built:** a product-level evaluation of the final verdict on genuine messages at the operating point (D5 targets, `docs/plans/splits_v3.md` gate G1), and a latency test.

## 12. Where the pieces live

Research scripts stay in `src/` and keep working with `python src/x.py`: `build_text.py`, `augment.py`, `finetune.py`, `calibrate_text_head.py`, `baseline.py`, `url_head.py`, `intake_real.py`, `eval_*.py`. The product imports from the single shared copies `src/textprep.py` (`model_text`, `extract_urls`), `src/url_features.py` and `src/pii.py`; never re-implement them (rule 11).

---

## 13. Later additions (as built)

### 13.1 Text head and the real-message gate

RoBERTa-base is the default text head (D51), English only. `SHIELD_TEXT_HEAD=muril` is the rollback; `baseline` loads the TF-IDF head. Its public TEST passed the pre-registered rule (F1 0.9283 vs 0.8822 for MuRIL on the corrected labels). The leave-one-source-out fold raised a red flag (benign accuracy 0.4034 against a floor of 0.80) and was kept as a known limit. The real-message gate (D54) used a pre-registered rule on unseen real messages: RoBERTa's false-alarm rate on English genuine messages was 15.18%, against 75.47% for MuRIL. The gate did not measure recall, because its TEST held 4 English scam template groups, and it mostly covers registered-header SMS. The TEST is spent; any later gate needs a new consented batch.

### 13.2 Rules and link checks

Rules and link evidence only raise a verdict (§1). Changes since the first build: D45 fixed three false-alarm sources found on validation (the URL model alone on a clear message, a delivery hand-over PIN, and private-IP R5). D49 stopped OTP-only messages from counting as payment requests, and fixed over-flagged calm notices and an under-flagged job-offer opener. D50 added a loan-app list: a package ID on the list raises the App lookup to Likely scam; a name-only entry is a dated note and never raises a verdict, and each entry carries a government, police, parliament or news source. D40 set the fake-shop and cash-on-delivery advance rules. Link checks are unchanged (§5): no link is opened, and live checks send only registered domains.

### 13.3 APK levels (research track)

A static-analysis platform for Android packages: no APK is downloaded, installed or run, and no link is visited. It has shared extraction, evidence reporting and evaluation, with levels 1 to 7. Lv6a checks a recognised brand against verified package references (29 brand groups, 36 exact package IDs); a mismatch raises the verdict to Likely scam. The Lv7 exam ran once on 2026-12-04 (candidate `apk-candidate-v1`: ROC AUC 0.9637, recall 0.82 at 5% false-positive rate). It must never be rerun or tuned from. Output uses the wording "static evidence and predicted threat categories". Confirming real credential theft or fraud needs independent behavioural or incident evidence; without suitable data a detector is not declared validated.

### 13.4 Chrome extension (D41-D44, D47, D52)

`extension/` is a Manifest V3 extension. A user action sends selected text, a link, the open Gmail message (Gmail only) or the visible text of a shop page to the loopback `POST /api/check`. For a message or link, the verdict is the server's. For a shop page, the extension extracts yes/no warning signs (no page text leaves it) and the worker combines them, D43 and D44. Page checks look at the site address and shop warning signs: purchase controls, seller identity (unknown is kept separate from missing, D52), and copyright lines (which do not count when the footer credits Shopify). The password and card guard refuses only fields that are shown (D47). Nothing is sent to a checked destination, and redirects are not followed.

The side-panel chat (D42) is guarded. Each request contains a fixed instruction, the checked kind and level, reviewed English renderings of recognised reasons and advice, recognised evidence IDs, and the masked question. Dynamic text, quotes and unknown wording are left out. The default provider is templates only; the on-device Prompt API or a loopback helper is optional. Each generated answer is compared locally with the checked input and discarded if it repeats a protected span, and questions that repeat text already seen go to the templates. The extension has 94 tests.
