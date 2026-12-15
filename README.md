# Scam Shield: Hybrid ML Detection of India-Specific Scams

VTU Community / Societal Project (1BCP308, Sem 3), topic #19: Cyber Security Awareness Platform for Phishing, Digital Arrest Scams, and Malicious Applications.

Scam Shield checks a pasted message, a screenshot, a link or a Gmail message and returns one of five levels (Likely scam, Suspicious, No warning signs found, Promotional, Can't judge), the reasons, tactic tags and what to do next. It runs on your own machine: a FastAPI API, a React page and a Chrome extension that talks only to that local API. The text head is a fine-tuned RoBERTa-base, English only. The URL head is host-only gradient boosting. Link checks use offline lists plus optional live lookups of registered domains. No link from a message is opened; the checker sends only registered domains (and, for known short links, a HEAD request to the shortener, never to the destination) to public lookup services; checked message text is never sent to any service.

The Android APK static-analysis levels (Lv1 to Lv7) are a separate research track and are not part of the checker's verdict.

## Problem

Most scam checkers are rule-based: keyword lists, blacklists, domain reputation. They break on three things that matter in India:

1. **Message-only scams.** Digital arrest, fake KYC and parcel/customs scams usually arrive as a text or call script with no link at all.
2. **Rephrased and code-mixed text.** Hinglish and Kannada variants, typos and paraphrases evade keyword rules.
3. **Fresh infrastructure.** New domains aren't on any blacklist yet.

Reputation sites such as ScamAdviser answer "is this website trustworthy?". This project answers "is this message a scam, and which manipulation tactic is it using?"

## Objectives

1. Build a hybrid detector with a **text head** (message content) and a **URL head** (link structure), fused into one verdict with a warning-sign meter (not a probability, D4 / D24).
2. Explain every flag: rule and link-check evidence plus **tactic tags** (authority impersonation, urgency, isolation, payment redirection). Token-level attributions were planned; the code exists but the UI does not show them.
3. Beat a rule-based baseline, measured with precision, recall, F1 and **false-positive rate on legitimate bank/OTP SMS**.
4. Measure **adversarial robustness** (paraphrase, typos, homoglyphs, code-switching, URL obfuscation), then retrain with augmentation and show recovery.
5. Create a small, documented **India-specific scam message dataset** (English, Hinglish, Kannada; the final checker is English only, D31, D32), anonymized, with a datasheet and inter-annotator agreement.
6. Validate with people: a **user study (15-20 participants)** comparing scam-spotting accuracy with and without the explanations, plus at least one stakeholder conversation (bank or cyber cell contact). Not run yet.
7. Ship a minimal web UI (paste text or a link, get a score and reasons) and a reproducible repo where one command regenerates every table.

## Scope

**In scope:** scam taxonomy (digital arrest, fake KYC, parcel/customs, job offer, lottery, benign); text and URL models; fusion and calibration; explanations; adversarial evaluation; user study.

**Not built or dropped:** Hindi, Kannada and Hinglish checking (English only is final, D31, D32), the character-level URL CNN (gradient boosting was kept) and the Android app. The APK static-analysis levels were built as a separate research track.

**Core deliverables:** the India-specific dataset, the adversarial results and the user study. The dataset and the adversarial suite exist (see Status; the adversarial results are not summarised in this README). The user study has not been run.

## Architecture

As built (full description and decision IDs in `docs/ARCHITECTURE.md`; the decision log is `docs/decisions/README.md`):

| Component | Approach |
|---|---|
| Text head | Fine-tuned RoBERTa-base, the default since D51 (`models/finetune/roberta_len128_b64_...`, English only); rollback to the fine-tuned MuRIL with `SHIELD_TEXT_HEAD=muril` (D27); the TF-IDF + logistic regression head stays as `SHIELD_TEXT_HEAD=baseline`. Every text model reads `textprep.model_text` |
| URL head | Gradient boosting on host-only lexical features (D8). On its own it is capped at Suspicious; Likely scam from a link needs a link-check red flag |
| Link checks | Offline lists (OpenPhish, URLhaus, Tranco), brand look-alike / homograph / raw-IP rules, gambling lookup, and live domain-only checks (RDAP, DNS-over-HTTPS, optional Safe Browsing) through one network module; no link is ever opened (D23) |
| Rules | Hard rules that only raise the verdict: OTP / PIN / CVV request, PIN-to-receive (R2), investment rules A1-A12. They match on a folded view of the text that undoes look-alike characters and leetspeak (D11); the models never see it |
| Language scope | English only (D31, D32). For Hindi, Kannada, Hinglish or other text the text-head level is ignored and the English-only reason is shown; rules and link evidence can still raise the result from Can't judge. The older D5 language cap returns with `SHIELD_ENGLISH_ONLY=0` |
| Fusion | The max rule: the higher of the text and link levels, both at least Suspicious gives Likely scam. A fitted meta-model was not built |
| Calibration | Temperature scaling fitted on validation, used to set the level cut-offs. The 0-100 risk score is a warning-sign meter inside the band of the final level, **not a probability**, and no percentage is shown (D4, D24) |
| Explainability | The top three reasons come from rules, link evidence, tactic tags and then the text model, with the exact phrase underlined. Word-level occlusion exists in code but nothing calls it since Gradio was retired (BUGS.md) |
| Baseline (control) | TF-IDF text baseline exists (`src/baseline.py`). The rules-only baseline and the ablation table are built on validation only (`reports/ablation_v1.md`; the false-alarm fixes are in `reports/ablation_v2.md`) |

## Text model and switches

- **Default:** fine-tuned RoBERTa-base (`models/finetune/roberta_len128_b64_...`), English only, since D51. Calibration fitted on validation: temperature 1.5222; level cut-offs 0.4163 (Suspicious) and 0.7797 (Likely scam). The 0-100 risk score is a warning-sign meter, not a probability.
- **Rollback to MuRIL:** `SHIELD_TEXT_HEAD=muril` (D27).
- **TF-IDF head:** `SHIELD_TEXT_HEAD=baseline`.
- A missing RoBERTa bundle stops the app and names these switches; the default head never falls back silently.
- `SHIELD_ENGLISH_ONLY=0` restores the older D5 language cap. It is not the shipped behaviour.

## Data

| Source | Use | Notes |
|---|---|---|
| OpenPhish, PhishTank | Phishing URLs | Snapshots go stale; record download date |
| URLhaus | Malware URLs | Kept as a separate class (mostly raw-IP hosts, an easy shortcut) |
| Tranco | Benign domains | Bare domains only; see the shortcut warning below |
| `msgs` dataset | Main text data | ~85% synthetic, English only; **test on real messages only** |
| `sms` dataset | Benign / generic spam text | Spam is not the same as scam; map labels carefully |
| Own collection | **Held-out test set** (TEST half) and real training / validation material (POOL half) | SMS and WhatsApp exports from family phones (the Google Form got no responses), PII masked at intake. One grouped freeze splits the labelled template groups into TEST (scored once at the end, never trained or tuned on) and POOL (used for training and validation in splits-v3); decision D-a. Advisories and news quotes are collected by hand into `data/collected/` |

`txn` (transaction-fraud tabular data) was dropped: it isn't text or URLs, and has heavy duplication and untrustworthy labels.

### Known data pitfalls (handled in the pipeline)

- **Shortcut features:** malware URLs are ~88% raw-IP hosts with paths, and benign Tranco rows are bare domains. A model can score high on `has_ip` / `has_path` alone. Main task is therefore **phishing vs. benign on host-only URLs**; malware is reported separately.
- **Leakage:** URL splits are grouped by registered domain; text splits are grouped by template/near-duplicate cluster. The test set is frozen after week 8.
- **Synthetic text:** train on synthetic + real, test only on real, and report the domain-shift gap as a finding.
- **Class imbalance:** use class weights; report precision/recall/FPR, not accuracy.
- **Small test sets:** phishing rows must reach a few thousand before test metrics are trusted.

## Evaluation

**Public TEST, text head alone (D51, `reports/roberta_test_v1.md`).** 4,995 English TEST rows of splits-v2 (1,187 scam, corrected labels). The pre-registered rule passed.

| head | F1 | recall | false-alarm rate | AUROC |
|---|---|---|---|---|
| RoBERTa-base (default) | 0.9283 | 91.66% | 1.81% | 0.9857 |
| MuRIL (rollback) | 0.8822 | 89.89% | 4.33% | 0.9760 |

On the original labels, where spam counts as scam (report only), RoBERTa is behind: F1 0.9063 vs 0.9151, and recall 86.73%. The corrected labels were chosen before any score existed. Job postings are weak on both heads: recall 29.6% (RoBERTa) and 20.4% (MuRIL) on `fake_job_postings`.

**Leave-one-source-out, `india_fraud_final` (D31 item 2, D51).** 660 rows held out. RoBERTa's benign accuracy is 0.4034 against a pre-registered floor of 0.80 (MuRIL 0.1165). This is a red flag; the owner kept RoBERTa and recorded it as a known limit.

**Real-message gate v2 (D31 item 3, D54, `reports/real_gate_v2.md`).** Run once on unseen real messages, 481 English genuine messages in 396 template groups, single annotator. Rule: RoBERTa stays the default if its false-alarm rate is at most MuRIL's plus 2.0 points.

| head | false alarms on genuine messages (95% interval) |
|---|---|
| RoBERTa-base | 15.18% (11.72% to 18.88%) |
| MuRIL | 75.47% (70.76% to 79.87%) |

Paired difference −60.29 points (−65.53 to −54.97). Rule met; RoBERTa stays the default. **Recall was not measured**: the TEST holds only 4 English scam template groups, so this gate says nothing about whether RoBERTa catches scams. About 97% of the TEST is registered-header SMS. The TEST is now spent.

**Validation ablation (`reports/ablation_v1.md`, `reports/ablation_v2.md`).** Validation only. Full app F1 was 0.929, then 0.945 after three false-alarm fixes chosen on the same validation set, so that figure is optimistic. MuRIL alone scored 0.948 and message rules alone 0.024 in the first ablation.

**Tests.** Full pytest, default head: 4649 passed, 1 skipped, 0 failed (latest run). Extension: 94 of 94 pass (`node --test extension/test`).

**Not summarised here.** The adversarial suite (`src/augment.py`, held-out attack types) exists; its results are not reported in this README. The user study (D13) has not been run.

## Plan (TLP weeks 7-15)

| Phase | Weeks | Work | Deliverable |
|---|---|---|---|
| 1. Scope and data | 7-8 | Approve problem statement, fix taxonomy and labelling rules, collect India-specific messages, pull public data, build rule baseline, freeze splits | Concept note + baseline numbers |
| 2. Models | 9-10 | URL head, text head, fusion, calibration, explanations, tactic tags, minimal UI | Ablation table + working prototype |
| 3. Stress test | 11 | Attack suite, augmentation retrain, FPR on legit SMS | Robustness table + calibration plot |
| 4. Field validation | 12 | User study (recruit by week 10), feedback form, stakeholder conversation, photos and attendance as evidence | Study data + feedback note |
| 5. Write-up | 13-15 | Report, one-command reproduction script, slides, mock viva, final submission, optional dataset release | Final report, deck, viva |

This table is the original plan. The dated timeline that is actually being followed (splits-v3 build, retrain, gates, final test) is in `docs/plans/splits_v3.md`.

**Risks:** fewer than ~200 India-specific samples by end of week 9 (extend collection, lean on augmentation); test-set leakage; recruiting the user-study participants late.

## Status

- [x] Topic chosen and scoped (#19)
- [x] URL pull script (`src/pull_urls.py`): URLhaus, OpenPhish, Tranco
- [x] URL build script (`src/build_urls.py`): combine, dedupe, registered-domain split, shortcut check
- [ ] PhishTank snapshot added (rate-limited by Cloudflare, retry later)
- [x] Source registry (`data/sources.yaml`) + Hugging Face puller (`src/pull_hf.py`); manual sources in `MANUAL_DOWNLOADS.md`
- [x] Text dataset normalization, PII masking, dedupe, splits (`src/build_text.py` → `data/final/messages.csv`, 49,931 rows at splits-v2)
- [x] Synthetic India templates in English / Hinglish / Hindi / Kannada, scam + benign pairs (`src/synth_india.py`)
- [x] Typosquat / IDN lookalike candidates for Indian brands (`src/gen_typosquat.py`); RDAP domain age (`src/enrich_domains.py`, partial cache)
- [x] Character-level adversarial suite: train augmentation + held-out adversarial test (`src/augment.py`)
- [x] App permissions table (`src/build_apps.py`, optional module)
- [x] TF-IDF smoke-test baseline (`src/baseline.py`)
- [x] Rule-based baseline (rules-only control): built; ablation on validation (`reports/ablation_v1.md`)
- [x] Real-message intake and labeller from our own phones (`src/intake_real.py`, `src/label_real.py`; the Google Form got no responses). Grouped TEST / POOL freeze (D-a) done 2026-10-30 (`real_test_v1.csv`: 988 rows / 583 groups, 98 scam; POOL 985 rows / 580 groups; single annotator, no second-labeller kappa; hash in CLAUDE.md); advisories are collected by hand (the RBI site blocks scrapers)
- [x] ~~More Hinglish/Hindi/Kannada templates~~ dropped: the final version checks English only (D31, D32, owner 2026-11-23)
- [x] Hindi / Kannada machine translations with IndicTrans2, train only (D20, D26); paraphrase / back-translation augmentation was not done
- [x] Freeze splits (`data/final/split_map.csv`, tag `splits-v1`; re-frozen with the Hindi / Kannada translations and the PII-mask fix as `splits-v2`, 2026-10-21)
- [x] URL head (`src/url_head.py`)
- [x] TF-IDF text head (`src/baseline.py`)
- [x] Fine-tuned MuRIL text head (D27, `reports/eval_muril_v2.md`: test F1 0.918 vs 0.897 for TF-IDF), leave-one-source-out run for MuRIL (section 9 of that report)
- [x] Fusion (max rule), temperature calibration for the cut-offs, rule / evidence reasons and tactic tags
- [x] Adversarial suite (held-out attack types, `messages_adv_test.csv`)
- [x] Folded view for the rules, so look-alike characters and leetspeak do not hide a rule hit (D11)
- [x] Language cap for Hindi / Kannada / Hinglish (D5 / D6, backend; superseded by default by the English-only guard, D32)
- [x] Live and offline link checks (D23) and gambling links (G1)
- [x] Investment-scam rules A1-A12 (Phase A, `docs/plans/investment_scams.md`)
- [x] Gradio MVP (`src/app.py`, retired 2026-10-28: replaced by the React frontend + FastAPI API, D9; start the app with `./run.sh`)
- [x] Screenshot input: `POST /api/ocr` (local Tesseract, D19) and the paste / drop / picker UI
- [x] splits-v3 B0 code (versioned masks, POOL loader, company key, gates; no data or model written yet, `docs/plans/splits_v3.md`)
- [ ] splits-v3 training on the genuine groups of `pool_v2` to reduce false alarms (not done; see TODO.md, `docs/plans/splits_v3.md`)
- [x] Rules-only baseline, ablation table (rules / text / URL / fused) and calibration plot with ECE, on val (`reports/ablation_v1.md`, `src/eval_ablation.py`)
- [x] Final real-message test (`src/eval_real.py --final`, run once on 2026-11-04: `reports/real_eval_v1.md`, ledger `reports/real_eval_ledger.md`)
- [x] ~~Hindi / Kannada reasons and advice in the UI~~ dropped: English only is final (D31, D32, D33); unsupported text gets the English-only reason
- [x] RoBERTa-base is the default text head (D51); its leave-one-source-out fold raised a red flag, kept as a known limit
- [x] Real-message gate v2, run once (D54): false-alarm rule met, RoBERTa stays the default; recall not measured
- [x] Chrome extension v1 with page checks, shop warning signs and guarded chat (D41-D44, D47, D52)
- [x] APK static-analysis levels: the Lv7 exam was run once (2026-12-04); no rerun or tuning from it
- [ ] User study (D13, mid / late November)
- [ ] Report, slides, viva

## Repo layout

```
src/shield/         # the app: api/ (FastAPI), core/ (router, verdicts, report, the one network module), messages/, links/, apps/ (APK and app checks), transactions/ (UPI and payments), email/, ocr/
src/*.py            # data and training scripts, run by hand (a selection is listed below)
frontend/           # React + Vite web page
extension/          # Chrome MV3 extension: local API only (D41-D44, D47, D52)
tests/              # pytest suites
docs/               # decisions/README.md (the decision log), ARCHITECTURE.md, plans/
reports/            # evaluation reports and their logs
notebooks/          # kaggle_finetune.ipynb (GPU fine-tuning on Kaggle)
scripts/, tools/    # the Mac app builder, APK level scripts, evaluation helpers
deploy/             # hosting files (a Hugging Face Docker setup, a VM compose file)
models/calibration/ # fitted calibration files; the model weights are not in the repository
data/               # git-ignored, except sources.yaml, final/split_map.csv, eval_live/ and probe/
```

Data and training scripts (a selection, in `src/`):

```
data/sources.yaml   # registry of every dataset: access method, licence, verified date
data/raw/           # dated URL feed pulls only (build_urls.py globs it) (gitignored)
data/external/      # other pulls, by module: text/, indic/, urls/, apps/ (gitignored)
data/final/         # combined, deduped, split tables (gitignored; split_map.csv is tracked)
src/
  pull_urls.py      # fetch URLhaus / OpenPhish / Tranco
  build_urls.py     # combine (+ ISCX if present), dedupe, split, domain age, shortcut check
  pull_hf.py        # fetch every `access: hf` source in sources.yaml
  synth_india.py    # template-generated multilingual India scam + benign messages
  build_text.py     # normalise, mask PII, dedupe, cluster near-duplicates, split -> messages.csv + split_map.csv
  neardup.py        # near-duplicate clustering + the cross-split leakage check (used by build_text, augment, split_audit)
  split_audit.py    # read-only: cross-split near-duplicate pairs, per-source val/test exposure, cluster sizes
  scrape_web.py     # Firecrawl every URL in data/sources.csv -> data/raw_web/ (cached)
  extract_scams.py  # verbatim scam quotes from data/raw_web/ -> data/extracted/web_scams.csv
  augment.py        # adversarial variants: train attacks -> messages_aug.csv, held-out attacks -> messages_adv_test.csv
  gen_typosquat.py  # brand lookalike domains -> typosquat_candidates.csv
  enrich_domains.py # RDAP registration dates (cached)
  build_apps.py     # Android permission table -> apps.csv
  baseline.py       # TF-IDF + logistic regression smoke test
extension/          # Chrome MV3 extension: local API only (D41-D44, D47, D52)
MANUAL_DOWNLOADS.md # datasets behind forms / accounts
README.md
```

## Run it on this Mac (one click)

Once: `scripts/make_mac_app.sh` puts **Scam Shield.app** (with its icon) in `/Applications`, replacing the old Terminal launcher. Opening it starts the checker on http://127.0.0.1:8765 (this Mac
only), rebuilds the site if the frontend changed, refreshes day-old link lists, and opens the browser; its window has "Open in browser" and
"Stop Scam Shield". By hand: `scripts/scamshield_start.sh` / `scripts/scamshield_stop.sh`. Log: `~/Library/Logs/ScamShield.log`.
`./run.sh` stays the developer start (Vite on 5173).

## Setup

```bash
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
export URLHAUS_AUTH_KEY=your_key_here   # never commit keys
python src/pull_urls.py
python src/enrich_domains.py 500   # optional, RDAP lookups, cached; repeat to cover more domains
python src/build_urls.py
python src/pull_hf.py
python src/synth_india.py
python src/build_text.py
python src/split_audit.py   # optional: how much near-duplicate leakage is left
python src/augment.py
python src/gen_typosquat.py
python src/build_apps.py
python src/baseline.py
```

The repository's `.gitignore` already excludes `.venv/`, `data/` and the model weights.

### Models and data (not in this repository)

The trained model files and the datasets are git-ignored, so a fresh clone cannot start the app until they are rebuilt or copied in. They are not published for download. The app needs:

| File | What it is | How it is made |
|---|---|---|
| `models/finetune/roberta_len128_b64_20261117T121457883495Z/` | The default text head (weights in `model/model.safetensors`, plus `shield_meta.json`) | Fine-tuned with `src/finetune.py` (on Kaggle: `notebooks/kaggle_finetune.ipynb`), then calibrated with `src/calibrate_text_head.py` |
| `models/url_head.joblib` | The URL head | `python src/url_head.py`, after the URL data above is built |
| `models/text_baseline.joblib` | The TF-IDF head, only for `SHIELD_TEXT_HEAD=baseline` | `python src/baseline.py --save models/text_baseline.joblib` |

The fitted calibration files are tracked in `models/calibration/`. The message datasets, the link lists (`python src/update_link_lists.py`) and the gambling lookup (`src/gambling_lookup.py`) are also git-ignored under `data/`. Real messages from family phones stay on the author's machine and are never published (see Ethics and data handling).

### Chrome extension

Load `extension/` as an unpacked extension in Chrome (developer mode, "Load unpacked") while the API is running. It posts only to `127.0.0.1`. Checks run on your action: selected text, a link, the open Gmail message (Gmail only) or the visible text of a shop page. The side-panel chat uses fixed, reviewed templates by default (D42). Tests: `node --test extension/test`.

### Start everything

```bash
./run.sh                 # frees ports 8000 / 5173, refreshes link lists older than 24 h (120 s limit, never blocks), starts API + frontend
./run.sh --skip-update   # no list refresh
./run.sh --force-update  # refresh now
```

It prints the local URL, the phone URL (same Wi-Fi) and the list ages; Ctrl+C stops both. The URLhaus refresh needs `URLHAUS_AUTH_KEY` in the environment (never printed); without it that list is kept as it is. Downloads happen only in `src/update_link_lists.py`.

### Web reviews (not part of the detection claims)

Web reviews exist as an optional, off-by-default check on standalone links. They were measured and caught almost no scam shops, so they are not part of the project's detection claims ([D55](docs/decisions/README.md#d55--web-reviews-withdrawn-from-the-projects-claims-2026-12-15)). Switches and behaviour are recorded in [D39](docs/decisions/README.md#d39--web-reviews-for-standalone-links-2026-12-06).

### Screenshot input (OCR)

Checking a screenshot needs [Tesseract](https://github.com/tesseract-ocr/tesseract) (open source, runs on your machine; the image is read in memory, never stored and never sent anywhere):

```bash
brew install tesseract tesseract-lang     # developed with Tesseract 5.5.3; needs the eng, hin and kan language data
tesseract --version && tesseract --list-langs | grep -E '^(eng|hin|kan)$'
uvicorn shield.api.main:app --host 127.0.0.1 --port 8000     # restart a running server after pulling: /api/ocr is a new route
curl -F image=@screenshot.png http://127.0.0.1:8000/api/ocr  # -> {"text", "lines", "dropped", "ms"}
python tests/test_ocr.py                                     # draws its own test images in memory
```

`/api/ocr` only returns the text; the page shows it so the user can check and correct it, and then posts it to `/api/analyse`. Check the amounts: Tesseract often misreads or drops the rupee sign (BUGS.md).

## Limitations

- **English only** (D31, D32, final). Other languages get the English-only reason; rules and link evidence can still raise a result.
- **Recall on real phone messages is not measured.** The gate TEST has 4 English scam template groups. Recall evidence is the public TEST and the leave-one-source-out fold, not the real-message set.
- **False alarms on real genuine messages are still high in absolute terms.** RoBERTa flags 15.18% of English genuine messages in the gate, about 1 in 6.6; MuRIL flags 75.47%. The gate shows RoBERTa is far better than MuRIL on these messages, not that it is good.
- **The gate TEST is mostly registered-header SMS** (96.9% of scored messages). Its false-alarm figures say nothing about scams sent from ordinary phone numbers, which the batch barely contained.
- **Unseen message style:** the leave-one-source-out red flag (benign accuracy 0.4034 against a floor of 0.80) is a known limit.
- **Job-posting scams are weakly detected** (recall 29.6% on `fake_job_postings`).
- **Layout sensitivity:** the same message can change level with how it is pasted (D51: one real promotional message scored 0.049 typed, 0.157 with its line wraps joined, 0.467 with a doubled blank line).
- **Known false positive:** wakefit.co is flagged Suspicious by the link model.
- **Seller identity in the extension** (D52) has trade-offs: a shop that wraps its purchase controls and has no readable footer gets no identity check, and a copied copyright line counts.
- **Open UI items:** the result page does not yet fit one screen at 1280x800 (BUGS.md), and the full contrast, axe and apps rerun is not done. 28 of 342 contrast audits fail: 26 in the light theme and 2 in the dark theme (BUGS.md).
- **Labels:** the real-message gate has one annotator and no second-labeller agreement. The public-test verdict depends on the corrected label choice.
- **"No warning signs found" is not "safe".** It means no warning sign was found.
- **Not built:** the user study (D13) and the Android app.

## Privacy and network use

- **Extension chat, default:** the chat uses approved templates and sends nothing.
- **Extension chat, Helper provider only:** a typed question is sent to the helper after links, email addresses and digit runs are masked. Names and other free text are not masked. The helper sends it to Google Gemini when `CHAT_PROVIDER=gemini` and a key is set, or to a local Ollama model, which stays on the machine. The checked message or page text is not sent; only catalogue report fields (level, kind, evidence ids, reasons, advice) are.
- **Chrome's built-in model,** if chosen, is Chrome's own feature. It was not verified by this project.
- **Link checks:** registered domains go to Cloudflare DNS-over-HTTPS, crt.sh and the domain registry (RDAP). Hash prefixes go to Google Safe Browsing only if `SAFE_BROWSING_KEY` is set.
- **Web reviews:** the query "<registered domain> reviews" is sent to DataForSEO. This is off unless `SHIELD_SELLER_REVIEWS=1` and DataForSEO credentials are set.
- **APK SHA-256 lookups:** sent to VirusTotal only when three switches and a key are set.
- **Limits:** the whole `/api/check` route and the helper's server logs were not audited for request bodies.

## Ethics and data handling

- No personal data in the dataset: phone numbers, emails, UPI IDs, account numbers and victim names are masked at ingestion.
- Scraped news/advisory text: keep only the quoted scam message, plus source URL and date; do not redistribute full articles.
- Malicious URLs are stored as strings only and never visited from a personal machine.
- Respect each source's terms of service and robots.txt.
- API keys live in environment variables, not in the repo.

## Repository history

This repository starts from a single import commit (December 2026) of the project's earlier private repository. Commit hashes cited in `docs/` and `reports/` (for example the APK Lv7 candidate and the earlier freeze records) refer to that earlier history, which the author keeps privately. The code, data tables and reports are the same.

## Related work

ScamAdviser and similar website-reputation tools (URL trust scoring); SMS spam collections; PhishTank / OpenPhish feeds. Gap addressed: message-level, multilingual, India-specific scam detection with explanations and measured robustness.
