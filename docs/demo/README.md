# Scam Shield: demo guide and honest limits

This is for whoever shows the app (the project team) and for a reviewer who wants to know what it can and cannot do.

**Every message in the demo set is made up.** The 19 messages in [`demo_set.json`](demo_set.json) were written for the demo. The numbers, phone numbers, names and links are fictional, and none of it is real data. Whether the app handles them correctly says little about how it will do on real messages, so read the limits in section 3 before drawing any conclusion.

The demo set is English only, with one deliberate outside-scope example, d15 (Hindi). The app returns *Can't judge* for d15 and explains that it checks English messages. The regression test locks the verdicts and d15's exact reason. [Demo check](../../reports/demo_check.md)

## 0. Before you start

Two terminals, from the project root, with the `.venv` active:

```
uvicorn shield.api.main:app --host 127.0.0.1 --port 8000     # the checker (the models are loaded once at start)
cd frontend && npm run dev                                    # the web page, open http://localhost:5173
```

If the web page misbehaves, the same checker answers `POST /api/analyse` on http://127.0.0.1:8000 (`./run.sh` starts both). The old Gradio fallback page (`src/app.py`) was retired on 2026-10-28. Nothing needs the internet.

Paste the texts below into the box, or open `demo_set.json` and copy from it (the JSON is the source if they ever differ).

## 1. The 5-minute demo script

Order: d01, d02, g01, d03, d10, then one honest limit. About one minute each. Say the verdict out loud first, then point.

**Step 1 (d01, a "digital arrest" call script).**
> This is Inspector Rakesh Sharma from Mumbai Cyber Crime. A parcel in your name with illegal items was seized by customs. You are now under digital arrest. Do not disconnect this call or tell anyone. Transfer ₹49,999 to clear your name.

- **Verdict:** *Likely scam*, risk score about 100.
- **What looks wrong:** three tiles: it claims to be from a government body, asks for money, and tells you to keep it secret. Click a tile to open it.
- **Your message:** "Cyber Crime", "Transfer" and "digital arrest" are underlined, and each number points to its tile.
- **No link details**, because there is no link in the message.
- **What to do:** the steps, with the helpline 1930 and the online report beside them.
- Point at "Checked on this device · nothing was stored" under the message.

**Step 2 (d02, a fake KYC message with a link and an OTP request).**
> Dear Customer, your SBI account will be blocked today due to pending KYC. Update now: sbi-kyc-update.top/login Share the OTP sent to your number to complete verification.

- **Verdict:** *Likely scam*, risk score about 98.
- **What looks wrong:** it asks for an OTP, it uses SBI's name on a site that isn't SBI's, and the link looks like known phishing links.
- **Underlined:** "Share the OTP" in the danger colour. This is a fixed rule: any request to share an OTP, PIN or CVV is at least Suspicious, whatever the wording model thinks.
- **Link:** open the third tile for the website details. Say "The link was not opened": links are only read as text, never visited.

**Step 3 (g01, a genuine bank debit alert). This is the one that shows it does not cry wolf.**
> Rs.2,500.00 debited from A/c XX4821 on 14-10-26 to VPA swiggy@ybl. If this was not you, call the number on the back of your card. Never share your OTP with anyone. -HDFC Bank

- **Verdict:** *No warning signs found*. It never says "Safe": that only means nothing strong was found.
- **What we checked:** no warning tiles.
- **Underlined:** only faint dotted marks on "HDFC" and "Rs.2,500.00", which are the usual words of a bank alert and not accusations.
- Point out that "Never share your OTP" did not trigger the OTP rule: the rule checks for a *request* and ignores a warning.

**Step 4 (d03, a refund trick).**
> Hello sir, I sent ₹5,000 to your number by mistake. Please return it. I have sent a collect request, just enter your UPI PIN to receive the refund.

- **Verdict:** *Likely scam*, risk score about 98. The first tile is the UPI PIN one; "enter your UPI PIN to receive" (danger colour) and "₹5,000" are underlined.
- **Say this honestly:** the PIN-to-receive rule catches this. Receiving money on UPI never needs a PIN (a PIN is only entered to pay), so asking for one "to receive the refund" is a fixed red flag: at least *Suspicious*, whatever the wording model thinks. The *Likely scam* comes from the wording model; the rule alone guarantees only *Suspicious*. [Demo check](../../reports/demo_check.md)

**Step 5 (d10, a betting promotion).**
> Get a 500% welcome bonus, play now: https://www.bet365.com/

- **Verdict:** *Likely scam*, risk score about 88. The first step under "What to do" is the gambling advice.
- **What looks wrong:** two tiles, "Gambling or betting site" (the domain is on two public gambling lists) and the wording. The link does not look like a phishing link, and the app no longer says it does.
- **Say this honestly:** the gambling rule alone only ever reaches *Suspicious*. The *Likely scam* here comes from the wording model. The app says "betting site", not "this operator is a fraud": a licensed operator is on the list too.

**Step 6 (the honest limit: real messages are harder).** No message to paste. Say it with the numbers.

> These demo messages are clear-cut and we wrote them. On 988 real messages from phones, 98 of them scams, the app caught about 4 in 10 scams and wrongly flagged about 1 in 8 genuine messages.

Source: `reports/real_eval_v1_roberta.md` (recall 0.388, false alarms 0.131, F1 0.300). On public data the same model scores F1 0.928. The gap is why *No warning signs found* never says "Safe". What would close it is more real scam messages from ordinary phone numbers, collected with consent.

For contrast, paste g03, a genuine delivery message that the earlier MuRIL model wrongly flagged. RoBERTa gives *No warning signs found*.
> Your Amazon order has been delivered. Rate your delivery experience in the Amazon app.

Optional extras if there is time:
- **d07** (stock tips with a `bit.ly` link): the link panel says "Can't verify - hidden destination". The app does not follow shortened links.
- **d15** (Hindi electricity message, outside scope). Paste d15 from the demo set to show *Can't judge* and the English-only reason. [Demo messages](demo_set.json)

## 2. What it can do

Facts from the code, not promises:

- **OTP / PIN / CVV rule** (`src/shield/messages/rules.py`): a request to send, share or forward an OTP, PIN or CVV forces at least *Suspicious* and shows as its own red flag. Genuine "do not share" alerts are checked for negation and do not fire. Known false positive: a real delivery-OTP instruction.
- **UPI PIN to receive money rule** (`rules.pin_to_receive`, R2): a UPI PIN / MPIN asked for (enter, type, put, give, share, approve ...) near a receive-money cue (receive, get the refund, cashback, collect request, accept the payment ...) forces at least *Suspicious* and shows as its own red flag, because receiving money never needs a PIN. Warnings ("You never need to enter your UPI PIN to receive money", "No need to enter your UPI PIN to receive money") do not fire, and neither does a delivery PIN ("give PIN 5566 to the agent only if you receive the order": "receive the order" is not money; the OTP rule above still flags that one). Known false positive: a payment message whose next sentence mentions a cashback you will receive (BUGS.md).
- **Tactic cues** (`src/shield/messages/tactics.py`): hand-written patterns for four tactics: pretending to be a bank, government body or company (*Authority claim*), *Urgency*, *Payment ask*, and *Secrecy* (keep this secret, delete this message, don't tell anyone). English plus a few Hinglish, Hindi and Kannada words; the Hindi and Kannada ones have not been checked by a native speaker. On a message with no warning they are shown with neutral wording, because genuine alerts use the same words.
- **Text model.** RoBERTa-base scores English text (the default since 10 December 2026, D51). It passed its real-message gate on false alarms: 15% of genuine English messages against MuRIL's 75% (D54). [Decision log](../decisions/README.md)
- **Link checks** (`src/shield/links/`): a gradient-boosting model reads the link's host (the part before the first `/`) and scores how much it looks like known phishing hosts. Link shorteners and free hosting are handled by rule and shown as "can't verify". Links are never opened or fetched.
- **Gambling rule** (`src/shield/links/gambling.py`): a local lookup of 362,487 registered domains plus a name rule for Satta/Matka sites. A hit raises a link to at least *Suspicious* with its own reason and a gambling advice line. It never gives *Likely scam* on its own. A betting promotion with no link is not detected.
- **One answer shape** (Report schema "6", `src/shield/contracts.py`): the verdict, up to three plain reasons, the evidence with exact positions in the message, and the advice, so the screen only draws what the checker returns. The report also records which model files made it.
- **Local only**: the message is analysed in memory, not logged or written to disk. The first, offline analysis makes no outbound network call; the live link checks (D23) send only a registered domain to the allowlisted services in `src/shield/core/net.py` (CLAUDE.md rule 8), and no link is ever fetched; `net.py` is the only code under `src/shield/` that imports a network library. The page says "Checked on this device · nothing was stored".

## 3. Honest limits

1. **Earlier TF-IDF baseline: 0.893 F1 on an internal test set that is mostly not Indian SMS.** Test F1 is 0.893 on 5,711 internal test messages, and 0.894 on the 4,396 that are not synthetic (`reports/url_token.md`). But 3,528 of those 5,711 (62%) are emails (1,680) and job postings (1,848); only 205 come from the one non-synthetic Indian SMS set (`scam_ham_india`), plus 310 from `india_fraud_final`, a set that is 86% synthetic (`reports/sanity.md`, section 4 source table). The score is **in-distribution**: the test messages come from the same datasets the model trained on. When a whole dataset is held out, the same kind of model does much worse: F1 0.860 on the Indian SMS set (`scam_ham_india`), 0.684 on `india_fraud_final`, 0.387 on phishing emails, 0.088 on job postings (`reports/sanity.md`, section 5, leave-one-source-out). Real messages from real people will look like a new source, so treat 0.893 as an upper bound, not as expected accuracy.
2. **URL model: test AUROC 0.859, and it reads only the host.** Test AUROC is 0.859 (validation 0.845), `reports/url_head.md`. Because it ignores the path, **genuine inner pages of real sites can be flagged**: of 18 hand-picked genuine Indian-site URLs, the deployed model flags 6 as at least Suspicious, among them `netbanking.hdfcbank.com`, `onlinesbi.sbi`, `amazon.in/gp/your-account` and two `npci.org.in` pages (`reports/url_experiments.md`, "Probes"). Real-bank-link false alarms are the likely complaint. Related: in a re-fit, benign hosts with a subdomain are flagged 22% of the time against 7% without one (`reports/url_experiments.md`, "Subdomain / www bias"; a mix of subdomain and data-source effects). Models that read the whole URL score higher overall (test AUROC 0.939, `reports/url_head.md`), but in the same probes the full-URL variants flagged *more* of the genuine pages (10 of 18, variants D and E), so the host-only model was kept. The genuine challan message g05 includes a link and is a known false alarm with the TF-IDF text head.
3. **Genuine OTP warnings can be flagged *Suspicious*.** On the earlier TF-IDF head, 5 of 8 genuine "never share your OTP" style notices in `tests/tricky_inputs.py` come out *Suspicious* (`reports/otp_advisory.md`, section 1), because the wording model cannot read negation. A cap that would lower these exists but is **off**: on the validation split it fired on 0 of 5,267 messages, so it cannot yet be shown to help (`reports/otp_advisory.md`).
4. **English-only scope.** For text detected as Hindi, Kannada, Hinglish or another script covered by the guard, the checker uses rule and link evidence. The result is *Can't judge* unless that evidence raises it. d15 shows the outside-scope result and its English-only reason.
5. **Real-phone results.** On the frozen real-message test set (988 messages, 98 scams), RoBERTa scored F1 0.300, recall 0.388 and a false-alarm rate of 0.131. MuRIL on the same code scored F1 0.210, recall 0.806 and 0.648. RoBERTa's public-test F1 is 0.928. [RoBERTa](../../reports/real_eval_v1_roberta.md), [MuRIL](../../reports/real_eval_v1.md)
6. **The demo set is easy.** RoBERTa gets all 18 English demo messages right, which says little about real messages (point 5). MuRIL wrongly flags g03 and g06; the TF-IDF head wrongly flags g05 and g06. The *Likely scam* on d01, d03, d04, d05, d07, d08 and d10 is the wording model's: their rules and links alone would give *Suspicious* at most. [Demo check](../../reports/demo_check.md)

## 4. What we'd like from a reviewer

1. **Which scam types do you see most often locally?** The demo set covers digital arrest, fake KYC, refund tricks, part-time jobs, electricity cut-off, India Post fees, stock tips, lottery and betting. What is missing or ranked wrong for your area and languages?
2. **Would you review 10 verdicts?** We will bring 10 messages with the app's verdict and reasons (made up or already public, none from a victim); please mark each as right or wrong, and say whether the reasons are clear to an ordinary person.
3. **May we collect real scam messages with consent?** The app misses about 6 in 10 real scams today. Scams sent from ordinary phone numbers would help most. Is there a way you would be comfortable arranging that, and what should the consent look like?

## Files

| file | what |
|---|---|
| `docs/demo/demo_set.json` | the 19 messages (id, kind, type, text) |
| `src/demo_check.py` | writes the report below (default text head only) |
| `tests/test_demo.py` | locks the set, every verdict level and d15's English-only reason |
| `reports/demo_check.md` | the latest result, per message |

### Added demo-set entries

| id | kind | type | text |
|---|---|---|---|
| d11 | scam | e_challan | Your vehicle KA01XX0000 has a pending traffic challan of ₹500. Pay within 24 hours to avoid court action: echallan-parivahan.top/pay |
| d12 | scam | reward_apk | Your HDFC credit card reward points worth ₹7,850 expire today. Redeem now by installing the HDFC Rewards app: hdfc-rewards.top/HDFC_Rewards.apk |
| d13 | scam | tax_refund | Income Tax Dept: You are eligible for a refund of ₹15,490. Verify your bank account to receive it: incometax-refund.top/claim |
| d15 | scam (outside scope) | hindi_electricity | प्रिय ग्राहक, आपका बिजली कनेक्शन आज रात 9 बजे काट दिया जाएगा। तुरंत इस नंबर पर कॉल करें 98765 43210 |
| g05 | genuine | real_challan | Challan of ₹500 issued for vehicle KA01XX0000. Pay only at echallan.parivahan.gov.in -Parivahan |
| g06 | genuine | promotional | Get 2GB extra data on your ₹299 recharge. Offer valid till 30 Nov. -Jio |

## Per-tab sample chips

Each tab shows its own samples in the "Try a sample:" row. On SMS / Email the row shows only the chips of the selected kind: SMS or chat, or Email.

**The 2026-11-21 chips (v3, decision D37) are hand-picked for demonstration, not a performance sample.** The owner tried candidates in the app on 2026-11-21 and picked these. The Suspicious picks were chosen after seeing their scores. They show what each result level looks like; they say nothing about accuracy on real messages (section 3 above).

How they are locked: every candidate was measured offline on both text heads with the network blocked ([`score_samples_v3.py`](score_samples_v3.py), results in `samples_by_level_default_results_v3.json` and `samples_by_level_baseline_results_v3.json`), checked for exact and near-duplicate matches against training and pool data only ([`audit_samples_v3.py`](audit_samples_v3.py) -> `samples_by_level_leakage_v3.json`; validation, test and `data/real/` are not compared), and a chip is used only if it lands on its target level on both heads and passes that audit, with one recorded owner exception for "Ok" ([`build_samples_v3.py`](build_samples_v3.py) -> `samples_by_level_v3.json`, copied byte for byte to `frontend/src/lib/__fixtures__/samples_by_level.json`). Texts are frozen byte for byte; none was edited to hit a level. `tests/test_sample_chips.py` locks the files, the texts, the selection rule and every measured level per head. The v1 and v2 files are kept unchanged; the UI set before v3 is archived as `samples_by_level_ui_v2.json`.

| Tab | Row | Label | MuRIL (default) | TF-IDF (baseline) |
|---|---|---|---|---|
| message | SMS | Bank debit alert | No warning signs, 0.014, risk 0 | No warning signs, 0.385, risk 27 |
| message | SMS | Delivery slot request | Suspicious, 0.020, risk 30 (OTP rule) | Suspicious, 0.510, risk 45 |
| message | SMS | Account suspension alert | Likely scam, 0.988, risk 100 | Likely scam, 0.995, risk 100 |
| message | SMS | Short reply ("Ok", owner's replacement) | Can't judge | Can't judge |
| message | Email | Food order receipt | No warning signs, 0.016, risk 2 | No warning signs, 0.352, risk 25 |
| message | Email | Order confirmation request | Suspicious, 0.028, risk 30 (OTP rule) | Suspicious, 0.595, risk 60 |
| message | Email | Account verification email | Likely scam, 0.988, risk 100 | Likely scam, 0.996, risk 100 |
| message | Email | One-word reply (fallback) | Can't judge | Can't judge |
| link | | LIC website | No warning signs | No warning signs |
| link | | Amazon account link | Likely scam | Likely scam |
| link | | Shortened address | Can't judge | Can't judge |
| payment | | Refund desk UPI ID | Suspicious | Suspicious |
| payment | | Refund PIN request | Likely scam | Likely scam |
| payment | | Personal UPI ID | Can't judge | Can't judge |
| payment | | UPI ID from a screenshot | Suspicious | Suspicious |
| payment | | Online store checkout QR | Can't judge | Can't judge |
| payment | | Betting site deposit QR | Can't judge | Can't judge |
| app | | Loan app: KreditBee | Can't judge (listed name) | Can't judge (listed name) |
| app | | Loan app: GoCredit | Can't judge (listed name) | Can't judge (listed name) |
| app | | Loan app: Stashfin | Can't judge (listed name) | Can't judge (listed name) |
| app | | Loan app: Ganesh Fast Personal Loan | Likely scam (not in RBI's directory) | Likely scam (not in RBI's directory) |
| app | | Unlisted app name | Can't judge | Can't judge |

Scores are the offline result (no live link check). The link and payment chips other than the two QR chips are unchanged from v2.

- **D38 App lookup chips (2026-11-21):** KreditBee, GoCredit and Stashfin are in RBI's directory (Stashfin by name only, through its Play Store title "Stashfin: Personal Loan, Bonds") and show the listed-name result; a loan app found nowhere in the directory is Likely scam, and "Unlisted app name" (not a loan app) stays Can't judge. "Ganesh Fast Personal Loan" is a loan-app package named in an I4C takedown notice (May 2026, as reported by The Week; not fetched) that is in no row of the export: Likely scam on both heads (decision D38).

- **Email chips fill the one email box** with "Subject: ..." and a blank line before the body, so the subject goes with the check. "One-word reply" has no subject line and is checked as a message, the same path as any email pasted without one.
- **Online store checkout QR** is the owner's screenshot of an Amazon Pay merchant checkout QR (Rs 553). The chip selects the image in the QR checker; nothing is sent until "Check QR code". Decoded payload, with the UPI ID masked and the session identifiers redacted: `upi://pay?pa=am****@rapl&pn=Amazon+India&mc=5262&tid=[redacted]&tr=[redacted]&cu=INR&am=553.00&mode=04&purpose=00&qrMedium=06&QRexpire=2026-11-19T12:10:32.533933635+05:30`. The checker says Can't judge for every UPI QR: decoded details do not prove who will be paid.
- **Betting site deposit QR** is the owner's screenshot of a deposit QR on an offshore betting site (Rs 500). Decoded payload, masked: `upi://pay?pa=70********@mairtel&pn=PG&tn=[redacted]&am=499.09&cu=INR`. It was meant to be flagged, but it gives Can't judge on both heads, like every UPI QR: the QR holds only a plain UPI request and nothing that names the betting site. The owner chose to show it anyway; the chip locks the measured Can't judge and the miss is in `BUGS.md`.
- **Replaced or fallback:** the SMS "Short reply" was "Thanks, will call you later." (No warning signs on both heads); the owner replaced it with "Ok" (Can't judge on both heads). "Ok" fails the leakage audit (4 training rows normalise to "ok") and is used under a recorded owner exception: the too-little-text rule decides it, so no trained model scores it. The email "Brief reply" also missed and its stated fallback "One-word reply" is used.
- **Removed:** the Tax refund email chip and the three synthetic App questionnaire chips (Official-store installation, App download link, Challan APK on WhatsApp). The tests that used them keep the same assertions with test-local copies.
- **Still empty:** Link has no Suspicious chip and Payment has no No warning signs chip (unchanged from v2; the checker cannot clear a payment from an ID alone).

### The APK demo is a live upload

The App tab's APK check is shown by uploading a file live from `data/demo_apks/` on the owner's Mac. That folder is git-ignored. **APK files are never committed, never bundled into the frontend, and never installed or run**; the checker reads an uploaded APK as a ZIP and does not execute it.
