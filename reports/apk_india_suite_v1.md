# India APK fixture suite v1

This suite measures rule behaviour on synthetic files. Each row uses a non-installable archive assembled in memory, with fixture-only RBI, catalogue and brand entries. Levels reflect the Lv6a candidate. Categories are the raising-tier summary. A dash means the summary was empty.

| ID | What it models | Policy level | Current level | Categories | Status | Fix reference |
|---|---|---|---|---|---|---|
| L1 | Listed lender with launcher | exactly No warning signs found | No warning signs found | — | pass | — |
| L2 | Unlisted lender with matching name | at least Suspicious | Suspicious | `loan_predatory` | pass | — |
| L3 | Unlisted lender requesting contacts, SMS, call log and camera | at least Likely scam | Likely scam | `loan_predatory`, `sms_otp_theft`, `spyware_data_theft` | pass | — |
| L4 | L2 with an advance fee reported | at least Likely scam | Likely scam | `loan_predatory` | pass | — |
| L5 | Easy Lending on an unrelated package | at least Suspicious | Suspicious | `loan_predatory` | pass | — |
| L6 | Cash Ledger bookkeeping app | exactly No warning signs found | Suspicious | `loan_predatory` | known limit | [D38 limit 1](../BUGS.md#:~:text=D38%20limits) |
| G1 | Teen Patti Gold with a matching package | at least Suspicious | Suspicious | `gambling_real_money` | pass | — |
| G2 | G1 in an INTERNET-only WebView wrapper | at least Suspicious | Likely scam | `gambling_real_money` | pass | — |
| G3 | Betting and deposit phrases in separate assets | at least Suspicious | Suspicious | `gambling_real_money` | pass | — |
| G4 | Rummy Rules Guide with a resource-backed label | exactly No warning signs found | No warning signs found | — | pass | — |
| G5 | Rummy Go X on an unrelated package | at least Suspicious | Suspicious | `gambling_real_money` | pass | — |
| G6 | Cricket news article about responsible gambling | exactly No warning signs found | No warning signs found | — | pass | — |
| G7 | G1 delivered through WhatsApp | at least Likely scam | Likely scam | `gambling_real_money` | pass | — |
| P1 | SBI Rewards KYC with an empty catalogue | at least Suspicious | Likely scam | `phishing_impersonation` | pass | [Lv6a brand and package check](../docs/plans/apk_lv6a_design.md) |
| P2 | Near-copy of a catalogue label on another package | at least Suspicious | Suspicious | `phishing_impersonation` | pass | — |
| P3 | Catalogue package with a different synthetic signer | at least Likely scam | Likely scam | `phishing_impersonation` | pass | — |
| P4 | System Update with no launcher, accessibility, overlay and SMS | at least Likely scam | Likely scam | `phishing_impersonation`, `sms_otp_theft`, `banking_overlay`, `device_control` | pass | — |
| B1 | Calculator with INTERNET only | exactly No warning signs found | No warning signs found | — | pass | — |
| B2 | PayFast with INTERNET and CAMERA | exactly No warning signs found | No warning signs found | — | pass | — |
| B3 | Ludo Classic board game | exactly No warning signs found | No warning signs found | — | pass | — |
| C1 | Calculator with no classes*.dex member | exactly Can't judge | Can't judge | — | pass | [Lv3e-2](../docs/apk_checks.md#lv3e-2-missing-app-code) |

**21 cases.** 20 pass and 1 known limit. G2 and P1 exceed their policy minimums.

P1 produces an SBI brand/package warning and retains the informational label/package mismatch. L6 triggers the unlisted-lender warning on the word “Cash”. C1 receives Can't judge because its archive contains no DEX member. Calculator control B1 contains DEX and receives No warning signs found.
