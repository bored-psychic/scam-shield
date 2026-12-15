# Demo check

The 19 illustrative messages in `docs/demo/demo_set.json` go through `analyse()` and `to_report()` with no sender, the same path the API uses. The numbers and links are fictional.
An English scam case passes at Suspicious or higher. A genuine case passes at *No warning signs found*. The deliberate Hindi outside-scope case d15 passes when the app returns *Can't judge* with the English-only reason.
`tests/test_demo.py` locks every verdict and d15's exact reason. The verdicts were rechecked with the demo generator's offline analysis path. The English entries retain their previously recorded reasons and evidence.

Models: text `muril fc3bdaf1`, url `hgb-host a8f6d9cc`, gambling lookup `2026-10-09`. Safety-advice cap: OFF (default).

**16 of 18 English entries pass.** All 12 English scam messages are flagged, and 4 of 6 genuine messages are left unflagged. d15 also passes its separate outside-scope check.

| id | type | expected | actual verdict | radar tags | reasons | result |
|---|---|---|---|---|---|---|
| d01 | digital_arrest | at least Suspicious | Likely scam | Authority claim, Payment ask, Secrecy, Scam wording | Claims to be from a bank, government body or company; Asks for money or payment details; Tells you to keep this secret or delete it | PASS |
| d02 | kyc_link | at least Suspicious | Likely scam | OTP request, Brand lookalike, Risky link, Authority claim | Asks you to share an OTP, PIN or CVV; Uses the name SBI, but the site isn't SBI's; The link looks like known phishing links | PASS |
| d03 | upi_refund | at least Suspicious | Likely scam | PIN to receive, Payment ask, Scam wording | Asks for your UPI PIN to receive money (receiving money never needs a PIN); Asks for money or payment details; The wording is very similar to known scam messages | PASS |
| d04 | job_task | at least Suspicious | Likely scam | Payment ask, Scam wording | Asks for money or payment details; The wording is very similar to known scam messages | PASS |
| d05 | electricity | at least Suspicious | Likely scam | Authority claim, Urgency, Scam wording | Claims to be from a bank, government body or company; Pushes you to act quickly; The wording is very similar to known scam messages | PASS |
| d06 | delivery_fee | at least Suspicious | Likely scam | Brand lookalike, Risky link, Authority claim, Urgency | Uses the name India Post, but the site isn't India Post's; The link looks like known phishing links; Claims to be from a bank, government body or company | PASS |
| d07 | investment | at least Suspicious | Likely scam | Scam wording | The wording is very similar to known scam messages | PASS |
| d08 | lottery | at least Suspicious | Likely scam | Authority claim, Payment ask, Scam wording | Claims to be from a bank, government body or company; Asks for money or payment details; The wording is very similar to known scam messages | PASS |
| d10 | gambling_promo | at least Suspicious | Likely scam | Risky link, Gambling site, Scam wording | The link looks somewhat like phishing links; Gambling or betting site; The wording is very similar to known scam messages | PASS |
| g01 | bank_debit | No warning signs found | No warning signs found | (none) | (none) | PASS |
| g02 | otp_alert | No warning signs found | No warning signs found | (none) | (none) | PASS |
| g03 | delivery_done | No warning signs found | Suspicious | Authority claim, Scam wording | Claims to be from a bank, government body or company; The wording is somewhat similar to known scam messages | MISS |
| g04 | friend_chat | No warning signs found | No warning signs found | (none) | (none) | PASS |

## Misses

- **g03** (delivery_done): a genuine message flagged. Verdict Suspicious, text score 0.162, link verdicts: no links.
- **g06** (promotional): a genuine message flagged. Verdict Likely scam, text score 0.988, link verdicts: no links.

## Reading notes

These notes describe the 2026-10-21 MuRIL run (D27). The D27 section of `docs/decisions/README.md` records the 2026-10-17 TF-IDF comparison.

- A verdict of Likely scam can come from the text model alone (d03, d04, d07, d08: for d04, d07 and d08 there is no rule hit and no link verdict behind them, only wording cues and the text score; d03's rule guarantees only Suspicious), so a pass here is not a per-rule result.
- d03 ("enter your UPI PIN to receive the refund"): the OTP / PIN / CVV rule does not fire ('enter' is not one of its verbs), but the PIN-to-receive rule (R2) does: receiving money never needs a PIN, so it adds its own red flag and guarantees at least Suspicious. The level did not change: Likely scam is still the text model's (score 0.988).
- d10: the gambling lookup and the URL model both flag the link as Suspicious; the overall Likely scam comes from the text model's score. A gambling hit alone never gives Likely scam.
- g01 and g02 are genuine OTP warnings and pass with the safety-advice cap OFF; other genuine warnings can be flagged (reports/otp_advisory.md, measured on the TF-IDF head).
- g03 (a genuine Amazon delivery message) is a **known miss with MuRIL** (score 0.162, Suspicious from 0.103; the TF-IDF head gave 0.282 against 0.423). Accepted on 2026-10-21 under a policy fixed on val before the demo was re-run: MuRIL may not flag more val benign messages at Suspicious-or-above than the old model (MuRIL 1.56%, TF-IDF 4.06%, reports/calibration_muril_v2.md), so no cut-off was moved for one illustrative message. Locked in tests/test_demo.py.

## Per entry

### d01 - digital_arrest (scam) - PASS

> This is Inspector Rakesh Sharma from Mumbai Cyber Crime. A parcel in your name with illegal items was seized by customs. You are now under digital arrest. Do not disconnect this call or tell anyone. Transfer ₹49,999 to clear your name.

- Verdict: **Likely scam** (text score 0.988, thresholds (0.103, 0.436); category None)
- Radar tags: Authority claim, Payment ask, Secrecy, Scam wording
- Reasons: Claims to be from a bank, government body or company; Asks for money or payment details; Tells you to keep this secret or delete it
- Evidence: tactic.authority [caution] "Cyber Crime"; tactic.payment [caution] "Transfer"; tactic.isolation [caution] "digital arrest"; model.text [danger]

### d02 - kyc_link (scam) - PASS

> Dear Customer, your SBI account will be blocked today due to pending KYC. Update now: sbi-kyc-update.top/login Share the OTP sent to your number to complete verification.

- Verdict: **Likely scam** (text score 0.989, thresholds (0.103, 0.436); category None)
- Radar tags: OTP request, Brand lookalike, Risky link, Authority claim
- Reasons: Asks you to share an OTP, PIN or CVV; Uses the name SBI, but the site isn't SBI's; The link looks like known phishing links
- Link: likely_scam; link.lookalike [caution] "Uses the name SBI, but the site isn't SBI's"; model.url [danger] "The link looks like known phishing links"
- Evidence: rule.otp_request [danger] "Share the OTP"; tactic.authority [caution] "SBI"; tactic.urgency [caution] "will be blocked"; tactic.payment [caution] "OTP"; model.text [danger]

### d03 - upi_refund (scam) - PASS

> Hello sir, I sent ₹5,000 to your number by mistake. Please return it. I have sent a collect request, just enter your UPI PIN to receive the refund.

- Verdict: **Likely scam** (text score 0.988, thresholds (0.103, 0.436); category None)
- Radar tags: PIN to receive, Payment ask, Scam wording
- Reasons: Asks for your UPI PIN to receive money (receiving money never needs a PIN); Asks for money or payment details; The wording is very similar to known scam messages
- Evidence: rule.pin_to_receive [danger] "enter your UPI PIN to receive"; tactic.payment [caution] "₹5,000"; model.text [danger]

### d04 - job_task (scam) - PASS

> Part-time job! Earn ₹3,000 per day by liking YouTube videos from home. Message our HR on WhatsApp 9876543210. Registration fee only ₹500.

- Verdict: **Likely scam** (text score 0.988, thresholds (0.103, 0.436); category None)
- Radar tags: Payment ask, Scam wording
- Reasons: Asks for money or payment details; The wording is very similar to known scam messages
- Evidence: tactic.payment [caution] "₹3,000"; model.text [danger]

### d05 - electricity (scam) - PASS

> Dear consumer, your electricity power will be disconnected tonight at 9:30 pm because your previous month bill was not updated. Please immediately contact our electricity officer 9876543210.

- Verdict: **Likely scam** (text score 0.988, thresholds (0.103, 0.436); category None)
- Radar tags: Authority claim, Urgency, Scam wording
- Reasons: Claims to be from a bank, government body or company; Pushes you to act quickly; The wording is very similar to known scam messages
- Evidence: tactic.authority [caution] "officer"; tactic.urgency [caution] "will be disconnected"; model.text [danger]

### d06 - delivery_fee (scam) - PASS

> India Post: Your package is held at our warehouse due to an incomplete address. Update within 24 hours: https://indiapost-redelivery.top/track

- Verdict: **Likely scam** (text score 0.987, thresholds (0.103, 0.436); category None)
- Radar tags: Brand lookalike, Risky link, Authority claim, Urgency
- Reasons: Uses the name India Post, but the site isn't India Post's; The link looks like known phishing links; Claims to be from a bank, government body or company
- Link: likely_scam; link.lookalike [caution] "Uses the name India Post, but the site isn't India Post's"; model.url [danger] "The link looks like known phishing links"
- Evidence: tactic.authority [caution] "India Post"; tactic.urgency [caution] "within 24 hours"; model.text [danger]

### d07 - investment (scam) - PASS

> Join our VIP stock tips group. Guaranteed 30% returns every month! Limited seats, join today: https://bit.ly/vip-stock-tips

- Verdict: **Likely scam** (text score 0.988, thresholds (0.103, 0.436); category None)
- Radar tags: Scam wording
- Reasons: The wording is very similar to known scam messages
- Link: cant_judge; link.shortener [unknown] "Shortened link: its real destination is hidden"
- Evidence: model.text [danger]

### d08 - lottery (scam) - PASS

> Congratulations! Your mobile number has won ₹25,00,000 in the KBC lucky draw. To claim, pay the processing fee of ₹12,500 and send your Aadhaar copy.

- Verdict: **Likely scam** (text score 0.988, thresholds (0.103, 0.436); category None)
- Radar tags: Authority claim, Payment ask, Scam wording
- Reasons: Claims to be from a bank, government body or company; Asks for money or payment details; The wording is very similar to known scam messages
- Evidence: tactic.authority [caution] "Aadhaar"; tactic.payment [caution] "₹25,00,000"; model.text [danger]

### d10 - gambling_promo (scam) - PASS

> Get a 500% welcome bonus, play now: https://www.bet365.com/

- Verdict: **Likely scam** (text score 0.988, thresholds (0.103, 0.436); category gambling)
- Radar tags: Risky link, Gambling site, Scam wording
- Reasons: The link looks somewhat like phishing links; Gambling or betting site; The wording is very similar to known scam messages
- Link: suspicious; model.url [caution] "The link looks somewhat like phishing links"; link.gambling [caution] "Gambling or betting site"
- Evidence: model.text [danger]

### g01 - bank_debit (genuine) - PASS

> Rs.2,500.00 debited from A/c XX4821 on 14-10-26 to VPA swiggy@ybl. If this was not you, call the number on the back of your card. Never share your OTP with anyone. -HDFC Bank

- Verdict: **No warning signs found** (text score 0.014, thresholds (0.103, 0.436); category None)
- Radar tags: (none)
- Reasons: (none)
- Evidence: tactic.authority [neutral] "HDFC"; tactic.payment [neutral] "Rs.2,500.00"; model.text [neutral]

### g02 - otp_alert (genuine) - PASS

> Your OTP is 482913. Do not share it with anyone. -SBI

- Verdict: **No warning signs found** (text score 0.014, thresholds (0.103, 0.436); category None)
- Radar tags: (none)
- Reasons: (none)
- Evidence: tactic.authority [neutral] "SBI"; tactic.payment [neutral] "OTP"; model.text [neutral]

### g03 - delivery_done (genuine) - MISS

> Your Amazon order has been delivered. Rate your delivery experience in the Amazon app.

- Verdict: **Suspicious** (text score 0.162, thresholds (0.103, 0.436); category None)
- Radar tags: Authority claim, Scam wording
- Reasons: Claims to be from a bank, government body or company; The wording is somewhat similar to known scam messages
- Evidence: tactic.authority [caution] "Amazon"; model.text [caution]

### g04 - friend_chat (genuine) - PASS

> Hey, are we still meeting at 6 near the college canteen?

- Verdict: **No warning signs found** (text score 0.014, thresholds (0.103, 0.436); category None)
- Radar tags: (none)
- Reasons: (none)
- Evidence: model.text [neutral]

## Added entries (2026-11)

Six of the November additions remain in the demo. d15 is the deliberate outside-scope example. Both text heads return the same verdict and reason for it in English-only mode.

| id | type | expected | actual verdict | text score | reasons | result |
|---|---|---|---|---:|---|---|
| d11 | e_challan | at least Suspicious | Likely scam | 0.988 | Uses the name Parivahan / e-Challan, but the site isn't Parivahan / e-Challan's; The link looks like known phishing links; Claims to be from a bank, government body or company | PASS |
| d12 | reward_apk | at least Suspicious | Likely scam | 0.988 | Uses the name HDFC Bank, but the site isn't HDFC Bank's; The link looks like known phishing links; Claims to be from a bank, government body or company | PASS |
| d13 | tax_refund | at least Suspicious | Likely scam | 0.988 | Uses the name Income Tax Department, but the site isn't Income Tax Department's; The link looks like known phishing links; Claims to be from a bank, government body or company | PASS |
| d15 | hindi_electricity | Can't judge (outside scope) | Can't judge | None | English only: this checker reads English messages, so the text of this message was not scored. | PASS |
| g05 | real_challan | No warning signs found | No warning signs found | 0.016 | (none) | PASS |
| g06 | promotional | No warning signs found | Likely scam | 0.988 | Asks for money or payment details; The wording is very similar to known scam messages | MISS |

With TF-IDF, d11, d12 and d13 are Likely scam (scores 0.960, 0.787 and 0.980) and use the same brand-lookalike, risky-link and authority reasons shown above. g05 and g06 are also Likely scam (scores 0.686 and 0.915), both known misses. The two misses cite a payment ask and scam wording. d15 returns the same guard verdict without a text score.
