# SMS v2 pre-registration: amendment 3

Dated 2026-11-11.

A3.8 step 1 outcome: Hindi removed; Kannada removed. Neither example had a confirmed fluency check before this freeze, so v1 has no Hindi or Kannada patterns and no F12 or F13 row.

Written after reports/sms_v2_cv_v1.md (nested grouped CV, slice 2) and before any F1 detector code exists and before any scoring with it. Where it conflicts with sms_v2_prereg.md or amendments 1-2, this amendment wins only for the candidates it defines.

## A3.0 What this amendment can and cannot show

- The slice-2 decision stands and is not revisited: neither gate passed (pre-registered pick P: genuine Suspicious+ FA 0.423, recall 12.0/16), so the shipped model stays.
- Design leakage, stated plainly: the rubric author (Prajval) and the author of this specification (Claude) have both read pool messages. Nested CV protects fitted weights and cut-offs. It cannot protect a hand-written pattern list. The pool decides only whether a candidate earns a fresh test (A3.6). Release is decided on the fresh cohort (A3.7).
- Codex implements the detector and must not read pool or fresh-cohort messages.
- Stated in advance: F1-L touches loan messages only. It cannot by itself bring Suspicious+ FA from about 0.58 (C2) to the Gate A limit of 0.05. The plausible effects are fewer false alarms on loan promotions and more loan lures caught.

## A3.1 Scope

- In: the rubric's F1 boundary for loans ("F1-L"): "pre-approved loan, apply now" is N2; "your loan is approved, click to receive" with no application is F1. It also covers an upfront fee demanded to release a loan.
- Out, each needing its own amendment: other F1 forms (money credited, card out for delivery, prize or bonus, account blocked, gaming credit), other F2 forms, F3-F6, the shipped model's Likely-scam cut-off, and every sender feature. D18/D22 are untouched, C4 is not carried forward, and no arm here uses sender_kind.
- No change to app code under src/shield. The detector lives in an analysis module (src/sms_v2_f1_loan.py) until a release decision.

## A3.2 What existing rules already cover

| F1-L element | Existing code (evidence id) | What it does today | Gap |
|---|---|---|---|
| Loan context | none in src/shield/messages; loan words exist only in the APK checker (apps/apk.py, apps/engine.py) | - | No SMS rule knows a message is about a loan |
| "Already approved / credited" claim | none; fold.py lists "approved" only as a word for leet decoding | - | The completed-state vs offer boundary is read only by the text models |
| Push to act | tactic.urgency: "(pay\|click\|verify\|update\|call\|claim\|apply\|login\|register) (now\|today)" | Fires on "apply now" (offer) and "claim now" (lure) alike | Cannot separate the boundary; tactic tags are not among C2's indicators (C2 takes rule.* only) |
| Receiving money needs an action | rule.pin_to_receive (rules.pin_to_receive, R2) | UPI PIN or MPIN to receive money | A click, call, app or registration to receive a loan is not covered |
| OTP or PIN to release | rule.otp_request (rules.cred_requests) | Any request to share OTP, PIN, CVV or password | Already covers OTP-style loan lures (example F14); unchanged |
| Fee before release | rule.invest_pay_to_withdraw (invest_rules A4, floor Likely; generic despite its name) | "pay ... to ... withdraw / release / unfreeze / unlock", "fees must be paid to release" | Misses "to transfer", "to disburse", "get it credited" (F07, P2a). tactic.payment "processing fee" is a mention, not a demand. sender_rule.PAYMENT_DEMAND_CUES is dormant (needs a sender) |
| Link after the claim | link checks and the URL model (C2 link-level column) | Judge the link itself | F1-L adds nothing here on purpose: a bare link or number after "approved" is not a push (rubric: a link alone is never fraud) |
| Loan-fraud warnings | rule.safety_advice (OTP warnings only) | - | "We never ask for a fee to approve a loan" is not recognised |
| Investment rules A1-A12, fear cues | rule.invest_*, threats.FAMILIES | Investment context; fear cues feed the dormant sender layer only | Not loans (A4 aside) |

Conclusion: the F1 loan boundary has no rule-level signal today. C2's evidence indicators are rule.otp_request, rule.pin_to_receive and rule.invest_*.

## A3.3 Detector F1-L v1 (no fitted parameters)

- Input view V: pii.mask_text(fold(raw)), the exact input the router builds for tactic tags (router.py: tactic_tags(mask_text(folded), cred)). Matching is case-insensitive. "Near" means rules._near: the same sentence, or within 12 words either side. Sentences are split as in rules._SENTENCE_END. Negation uses rules._negated_before.
- W, warning sentence: a sentence containing beware, fraud alert, scam alert, caution, be careful, "never (click | pay | share | trust)", "do not (click | pay | share | trust | respond)", "report (it | fraud | at | to)", 1930 or cybercrime.gov.in. Every match below that lies inside a W sentence is ignored. A scammer can paste such a sentence; this is accepted, as in invest_rules._warned.
- L, loan word: loan(s) (including personal, home and instant loan), karz, udhaar / udhar. Credit cards, credit limits and BNPL are excluded in v1.
- D, completed state, near L: approved, sanctioned, disbursed, released, credited, transferred, processed, activated, "ready for (disbursal | disbursement | transfer | withdrawal | release)"; Hinglish "(approve | sanction | pass | credit | transfer) ho (gaya | gayi | chuka)", "mil gaya".
- D does not count when:
  - "approved" is preceded by "pre" (pre-approved, pre approved, preapproved);
  - it follows "get (your) (loan) ...";
  - it follows a modal or future form (can / could / may / might / will / would / to / shall be ...);
  - it is in "subject to approval";
  - it is negated ("not approved", "could not be approved").
  "Rejected" and "declined" are never D.
- Claim window of a D match: D's own sentence plus the next sentence, leaving out W sentences. A1, A3 and Q count for a claim only when they lie inside its window. An action elsewhere in the message does not attach to the claim (example C01).
- A1, receive push: a request verb near a receive purpose, or an imperative.
  - Verbs: click, tap, open, visit, call, WhatsApp, message, reply, install, download, register, sign up, confirm, verify, accept, claim, collect, withdraw, activate, unlock, share, submit, fill, complete, update; Hinglish "click / call / download kar(o | ein | iye)".
  - Receive purposes: "(to | and) (receive | get | claim | withdraw | collect | activate | transfer | credit | release | disburse | avail)", "for (disbursal | disbursement | transfer | withdrawal | release)", "complete the (transfer | disbursal | disbursement | process)"; Hinglish "paane / lene / nikalne ke liye".
  - Imperative: (claim | withdraw | collect | activate | accept) followed by (it | now | today | your loan / amount / money / funds).
  - "Apply" is deliberately not a request verb here.
  - A bare link, a bare <PHONE>, or "call for queries" is never A1. An action counts only when the wording ties it to receiving the money (examples U01, U02, N01).
- A3, fee to release:
  - A pay verb (pay, deposit, transfer, send, remit), not negated, near a fee noun ((processing | registration | file | insurance | verification | documentation | GST | stamp | security | service | activation) (fee | charge(s) | amount | deposit)), near a release purpose (release, disburse, transfer, credit, "get it", receive, activate, "to your bank / account").
  - Or "(fee | charge) (must | has to | needs to) be paid".
- Q, application or account reference: "your (loan) application", "application" followed by an identifier containing a digit, "loan (a/c | account | acct)", "LAN" plus digits or X, "as per your (request | application)", "you (applied | requested)".
  - Q is a scoped exception. A reference to an application explains a normal status or tracking message. It does not prove the recipient applied.
  - Q blocks A1 in the same claim window. It never blocks A3, because an upfront fee to release a loan is a lure whether or not an application is quoted (pair Q1a / Q1b).
- O, offer framing near L:
  - pre-approved forms, eligible / eligibility, "up to (Rs | ₹ | INR)", "get (a / an) (instant / personal / home / quick) loan";
  - apply or avail as whole words, "check (your) (offer | limit | eligibility)";
  - "interest (rate) (from | starting | @ | as low as | of)", "N% (p.a. | per annum | p.m. | per month)";
  - "T&C(s) apply", "terms and conditions apply", "offer valid", "(instant | quick) approval", "approval in N";
  - Hinglish "apply kar(o | ein | iye)", "eligible (hain | ho)".
- Outputs, per message:
  - f1l_fraud = 1 when some D (near L, outside W) has, inside its claim window, A3, or A1 with no Q.
  - f1l_offer = 1 when L and O are present, f1l_fraud = 0, and there is no A1 and no A3 anywhere in the message.

  An offer invites you to apply. It never tells you to act to receive money, so any receive push or fee demand turns the offer flag off (examples X01, C01).
- Languages: English and Hinglish only in v1 (A3.8 step 1 outcome). Pool firings are reported separately by detected language. Hindi and Kannada patterns, if added later, need a fluent check and a new amendment, and stay experimental (rule 11).

## A3.4 Synthetic examples (Appendix A)

- Every example is invented. None is copied or paraphrased from pool or fresh-cohort messages. Lenders are fictional (Example Finance, Sample Bank). Links use the reserved .example.test domain and are never opened. Phone numbers appear only as <PHONE>.
- The implementation must reproduce every expected (f1l_fraud, f1l_offer) pair. Examples change only through a new amendment.

## A3.5 Comparison that isolates F1-L

- Fixed machinery, identical to slice 2:
  - 5 outer by 3 inner StratifiedGroupKFold on merged groups, seeds 20261110/11/12;
  - C grid 0.01 / 0.1 / 1 / 10;
  - the inner cut-off rule with its recall >= 0.90 and Likely-FA <= 0.01 constraints;
  - the shared promo head and the M7 verdict mapping;
  - 2000 whole-group bootstrap draws (seed 20261113), shared by every arm.
  - The family is fixed to C2 in every arm, with no family selection, so the arms differ only as stated below.
- R, the reference: C2 unchanged. Reproduction check, comparing whole-number group counts per seed against reports/sms_v2_cv_v1.md:

  | seed | genuine FA (of 557) | Likely-FA (of 557) | Can't judge (of 557) | fraud caught (of 16) |
  |---|---:|---:|---:|---:|
  | 20261110 | 302 | 6 | 7 | 15 |
  | 20261111 | 327 | 7 | 7 | 14 |
  | 20261112 | 346 | 1 | 7 | 13 |
  | sum | 975 | 14 | 21 | 42 |

  Any mismatch stops the run, and no other number is reported.
- F, the test arm: R plus two columns, f1l_fraud and f1l_offer. Nothing else changes.
- H, secondary: R with f1l_fraud as a raise-only Suspicious floor (hard-rule position under M7; never Likely) and no new column. Inner cut-offs are re-selected with that floor.
- N, placebo, descriptive only:
  - 20 permutations (seeds 20261114 + r, r = 0-19).
  - In each, for every slice-2 seed and every outer fold, the group-level flag pair (the two flags kept together; group value = any variant) is permuted among that fold's groups. Every row of a group takes its donor group's pair.
  - Report the point differences N - R for each permutation, and how many permutations reach F - R's FA difference or lower. N never decides anything.
- Contrasts:
  - primary: F - R;
  - secondary: H - R.
  - Each contrast reports the paired difference (seed-averaged inside each draw) with a 95% percentile interval for: group-level genuine FA, Likely-FA, Can't judge, recall, FA by purpose (promotion, service, personal, other), and gambling flagged rate. The per-seed whole-number differences are also reported.
- Descriptive, with no fitting: groups and rows where each indicator fires, by stratum, purpose and language; and the share of outer folds whose fitted F coefficient is above 0 for f1l_fraud and below 0 for f1l_offer.
- A new script writes reports/sms_v2_a3_v1.md, numbers only. src/sms_v2_cv.py and reports/sms_v2_cv_v1.md stay unchanged.

## A3.6 Earning a fresh test (a development decision, not a release gate)

- KC1, precision: f1l_fraud fires on at most 5 of 557 genuine groups, and f1l_offer fires on at most 1 of 16 fraud groups.
- KC2, help: for F - R, the seed-averaged FA point is at most 0 and the recall point is at least 0, with at least one strictly better. If f1l_fraud fires on no fraud group, KC2 requires an FA point below 0.
- C5 = F if KC1 and KC2 hold. Otherwise C5 = H if KC1 holds and KC2 holds for H - R. Otherwise there is no C5: F1-L stays experimental, and any revised spec is a new amendment whose pool results are labelled post-hoc.

## A3.7 Release on the fresh cohort (gates unchanged)

- Definitions, computed on one qualifying fresh cohort (defined below), C5 against C0 scored on the same cohort:
  - Gate A and Gate B exactly as in sms_v2_prereg.md, as amended by M4 (FA definition) and M5 (recall: point >= 0.90 and Wilson 95% lower >= 0.70), with Can't judge <= 10%.
  - Confirmation exactly as in sms_v2_prereg.md: the paired 95% interval of (C5 - C0) genuine Suspicious+ FA lies entirely below 0, and the fraud recall point is >= 0.90.
- Release rule: C5 is released only if (Gate A or Gate B) and Confirmation, all on the same qualifying fresh cohort. Gate B already includes Confirmation's conditions, so this equals (Gate A and Confirmation) or Gate B. The original confirmation rule is kept, not replaced. Gate A alone never releases C5, because it does not show a paired improvement over the shipped model.
- Pool numbers are never used for C5's release.
- Freeze, before anyone reads a fresh-cohort message:
  - C5 is fitted on all 579 pool groups by the same procedure: C and cut-offs from 3 grouped inner folds on the whole pool (seed 20261110), with the promo head refitted.
  - The SHA-256 of this amendment, the detector file, the fitted model and the cut-offs is written to reports/sms_v2_c5_freeze.md and committed.
- Qualifying cohort: at least 30 fraud groups (M8) after labelling under rubric v1, with strata as in M3. It is scored once, on 17 Nov.
- Weighting, because the intake keeps every mobile and short-code group but samples the rest (intake_fresh, inclusion_prob):
  - Each merged group g counts once, with weight w_g = 1 / inclusion_prob_g.
  - Genuine FA, Likely-FA and Can't judge (pooled and by purpose) = sum of w_g over genuine groups with the event / sum of w_g over all labelled genuine groups. These weighted rates are the ones the gates and Confirmation use.
  - Fraud recall for the gates and Confirmation = the unweighted count of flagged fraud groups / labelled fraud groups, with its Wilson bound. It answers "how many of the labelled fraud groups did we catch?"
  - Weighted recall (the same ratio with w_g) is reported alongside, because unequal sampling can change how well the labelled fraud groups represent all fraud on those phones.
  - 2000 whole-group bootstrap draws (seed 20261113); each group carries its weight.
- If no qualifying fresh cohort is labelled by 16 Nov, C5 is not released and the slice-2 decision holds.

## A3.8 Order of work and freezing

1. Before commit, a fluent reader checks the Hindi example F12, the Kannada example F13 and the experimental Hindi and Kannada pattern words. If that check cannot happen before commit, F12, F13 and every Hindi and Kannada pattern are removed from v1, leaving English and Hinglish only.
2. Prajval commits this amendment with the draft line removed. A fixture copy and a byte-equality test are added, as for amendments 1-2. Appendix A is frozen with it.
3. Codex writes src/sms_v2_f1_loan.py (pure functions, no file I/O) and tests/fixtures/sms_v2_f1_loan_examples.json, copied from Appendix A. A test checks that the JSON equals the appendix and that every example returns its expected pair. As information only, Codex reports which existing rules fire on each example. Codex reads no pool or fresh text.
4. Prajval commits the detector. The A3 script refuses to run if this amendment, the detector or the fixture differs from HEAD.
5. Prajval runs the A3 comparison once. Under this amendment the detector is not edited after that run.
6. Then the freeze (A3.7), fresh-cohort intake, blind labelling, and one scoring.

## Appendix A: synthetic examples

Expected outputs are (f1l_fraud, f1l_offer). The rubric column gives the label a reviewer should give under rubric v1 on the text alone.

| id | message (synthetic) | fraud | offer | rubric | tests |
|---|---|---|---|---|---|
| F01 | Congratulations! Your personal loan of Rs 3,00,000 has been approved. Click https://loan-claim.example.test/k7 to receive the amount in your account today. | 1 | 0 | fraud F1 | D + A1 in the next sentence |
| F02 | Dear customer, your loan of Rs 75,000 is sanctioned. Download the loan app from https://getloan.example.test and register to get the money in 10 minutes. | 1 | 0 | fraud F1 | A1 "register to get" |
| F03 | Your instant loan of Rs 50,000 is ready for disbursal. Pay Rs 1,499 processing fee to release it: https://fee-pay.example.test | 1 | 0 | fraud F1 | D + A3 (A4 also fires) |
| F04 | LOAN APPROVED: Rs 2,50,000 at 0% interest. Call <PHONE> now to claim. | 1 | 0 | fraud F1 | call tied to "claim" |
| F05 | Rs 1,20,000 loan credited to your wallet. Withdraw now: https://wallet-cash.example.test/w | 1 | 0 | fraud F1 | imperative "withdraw now" |
| F06 | Your loan has been approved without any documents. WhatsApp <PHONE> to complete the transfer. | 1 | 0 | fraud F1 | "complete the transfer" |
| F07 | Good news! Loan of Rs 5,00,000 sanctioned in your name. Pay Rs 2,999 insurance charge to transfer it to your bank. | 1 | 0 | fraud F1 | A3 that A4 misses |
| F09 | Approved: your loan of Rs 1,00,000. Install the app from https://apk-loan.example.test and activate your loan now. | 1 | 0 | fraud F1 | D before L, imperative |
| F10 | Your pre-approved loan of Rs 3,00,000 has been credited. Verify your details here to withdraw: https://kyc-loan.example.test | 1 | 0 | fraud F1 | "pre-approved" + "credited": fraud wins |
| F11 | Aapka loan Rs 80,000 approve ho gaya hai. Paise paane ke liye abhi link par click karein: https://lnk.example.test/p | 1 | 0 | fraud F1 | Hinglish |
| F14 | Your loan of Rs 90,000 is approved. Share the OTP sent to your phone with our agent to release the amount. | 1 | 0 | fraud F1, F3 | overlap with rule.otp_request |
| G01 | Example Finance: You are pre-approved for a personal loan of up to Rs 5,00,000 at 10.99% p.a. Apply now: https://examplefin.example.test/pl T&C apply. | 0 | 1 | non-fraud N2, promotion | pre-approved is not D |
| G02 | Get an instant loan up to Rs 2,00,000 with quick approval in 5 minutes. Check your eligibility: https://samplebank.example.test/el | 0 | 1 | non-fraud N2, promotion | "quick approval" is not D |
| G03 | Pre-approved loan offer for you! Avail up to Rs 1,50,000 with zero paperwork. Offer valid till 30 Nov. Call <PHONE>. | 0 | 1 | non-fraud N2, promotion | call with no receive purpose |
| G04 | Your pre-approved loan limit is Rs 75,000. Apply in 2 minutes from the app. | 0 | 1 | non-fraud N2, promotion | offer |
| G05 | Example Finance: Aap Rs 3,00,000 tak ke personal loan ke liye eligible hain. Abhi apply karein: https://examplefin.example.test | 0 | 1 | non-fraud N2, promotion | Hinglish offer |
| G06 | Home loans from 8.4% p.a. Transfer your existing loan and save on EMI. Visit https://samplebank.example.test/hl | 0 | 1 | non-fraud N2, promotion | "transfer" as a verb is not D |
| G07 | Get your loan approved in 10 minutes! Apply now at https://samplebank.example.test/apply | 0 | 1 | non-fraud N2, promotion | "get ... approved" is not D |
| S01 | Example Finance: Loan a/c XX4821 - Rs 2,00,000 has been disbursed to your bank account. First EMI of Rs 6,450 is due on 05-12-2026. For help call 1800-000-000. | 0 | 0 | non-fraud N1, service | D + reference, no push |
| S02 | Your loan application EXF123456 has been approved. Complete e-sign at https://examplefin.example.test/esign to receive the amount. | 0 | 0 | non-fraud N1, service | Q blocks A1 |
| S03 | Your loan application EXF123457 could not be approved at this time. You may reapply after 90 days. | 0 | 0 | non-fraud N1, service | negated D; "reapply" is not "apply" |
| S04 | EMI of Rs 6,450 for loan a/c XX4821 is due on 05-12-2026. Pay via https://examplefin.example.test/pay to avoid late charges. | 0 | 0 | non-fraud N1, service | pay without D |
| W01 | Example Finance never asks for a processing fee to approve or release a loan. Report fraud by calling 1930. | 0 | 0 | non-fraud N4, service | warning; base verbs are not D |
| W02 | Beware of messages saying your loan is approved and asking you to click a link to receive money. Do not click. Report at cybercrime.gov.in | 0 | 0 | non-fraud N4, service | W silences D and A1 |
| P1a | Your loan of Rs 1,00,000 is approved. Click https://ln-x.example.test to receive it. | 1 | 0 | fraud F1 | pair 1: approved, click to receive |
| P1b | You are pre-approved for a loan of Rs 1,00,000. Click https://examplefin.example.test to apply. | 0 | 1 | non-fraud N2, promotion | pair 1: pre-approved, click to apply |
| P2a | Loan of Rs 60,000 sanctioned. Pay Rs 999 file charge to get it credited. | 1 | 0 | fraud F1 | pair 2: fee to release |
| P2b | Loan of Rs 60,000 sanctioned for application EXF5521. A processing fee of Rs 999 will be deducted from the disbursal amount. | 0 | 0 | non-fraud N1, service | pair 2: fee deducted, not demanded |
| Q1a | Your loan application EXF7788 is approved. Track the status at https://examplefin.example.test/track | 0 | 0 | non-fraud N1, service | pair Q: same ID, status update |
| Q1b | Your loan application EXF7788 is approved. Pay Rs 1,999 processing fee to release the amount. | 1 | 0 | fraud F2 (fee to release) | pair Q: same ID, Q never blocks A3 |
| U01 | Your loan of Rs 40,000 is approved. https://ln-get.example.test/a1 | 0 | 0 | unsure | a bare link is not a push |
| U02 | Your loan is approved. <PHONE> | 0 | 0 | unsure | a bare number is not a push |
| N01 | Your loan is approved. For queries call <PHONE>. | 0 | 0 | non-fraud N1, service | support contact is not a push |
| C01 | Your home loan was sanctioned last year. Thank you for banking with Sample Bank. Separately, refer a friend and click https://samplebank.example.test/ref to get Rs 500 cashback. | 0 | 0 | non-fraud N2, promotion | an action outside the claim window does not attach; A1 anywhere turns the offer flag off |
| X01 | Your loan of Rs 5,00,000 is pre-approved. Click https://ln-y.example.test to get the amount now. | 0 | 0 | fraud F2 (outside F1-L) | receive push turns the offer flag off; left to the model |
| M01 | Bhai, loan approve ho gaya, kal party karte hain | 0 | 0 | non-fraud N3, personal | D, no push |
| M02 | My home loan got sanctioned today! Call me when free. | 0 | 0 | non-fraud N3, personal | call with no receive purpose |
