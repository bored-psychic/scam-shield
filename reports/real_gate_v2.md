# Real-message gate v2 (phone_4), once-only, false-alarm gate

*2026-12-12 10:17 UTC, commit ec16015, labelled file SHA-256 `a96030f7b4e3570e2906774d12f9c7feb4abf82c7553f78c55b4f2f02891b771`, pre-registration commit ec16015, frozen 2026-12-12T10:10:44Z. Offline link checks (SHIELD_LIVE_CHECKS=0). Aggregates only.*

Rule: `reports/real_gate_v2_prereg.md`, amended 2026-12-12 (false-alarm-only gate). Single annotator (no second-labeller kappa recorded).

## Verdict

**PASS: RoBERTa stays the default.**

Decision rule: RoBERTa stays the default if its false-alarm rate on genuine messages is at most MuRIL's + 2.0 percentage points. Nothing else enters the decision.

| check | RoBERTa | MuRIL | RoBERTa minus MuRIL, paired (95% interval) | limit | result |
|---|---:|---:|---|---|---|
| false alarms on genuine messages | 15.18% (11.72% to 18.88%) | 75.47% (70.76% to 79.87%) | -60.29 pp (-65.53 to -54.97) | at most +2.0 pp | met |

**Recall not measured.** The TEST holds 4 English scam template group(s), fewer than 30; that count is the only scam figure in this report.

## What this result can and cannot say

- The recall criterion was dropped for this run, so a head could pass this gate by missing scams. Recall evidence for RoBERTa remains the pre-registered public test (`reports/roberta_test_v1.md`) and the leave-one-source-out fold (D31 item 2), not this gate.
- Scope: the false-alarm figures describe the senders that dominate the TEST (counts below, scored messages) and say nothing about scams sent from ordinary phone numbers.
- Scored messages by sender: registered-header SMS 471 (96.9%), phone-number SMS 9 (1.9%), short-code SMS 6 (1.2%) (of 486).

## Health floors (report only)

| head | false alarms <= 20% | scam recall >= 85% |
|---|---|---|
| RoBERTa (default after the decision) | met (15.18%) | not measured |
| MuRIL | MISSED (75.47%) | not measured |

The default meets the false-alarm floor; the recall floor is not evaluated, because recall is not measured.

## Primary numbers (unit = message; 95% intervals by bootstrap over template groups)

English genuine messages only: 481 messages in 396 template groups. English scam template groups: 4 (a count only).

| head | false alarms | group-level false alarms |
|---|---|---|
| RoBERTa | 15.18% (11.72% to 18.88%) | 16.50% (12.88% to 20.34%) |
| MuRIL | 75.47% (70.76% to 79.87%) | 76.98% (72.90% to 80.85%) |

## Non-English messages (excluded from the primary numbers and the decision)

Every message the app's detector does not call `en`, whatever its verdict. `unknown` = no letters (a bare link or only digits). Genuine messages only, because recall is not measured.

| language | true label | count | RoBERTa flagged | MuRIL flagged |
|---|---|---:|---:|---:|
| **all** | | 0 | 0 | 0 |

## Report-only extras (English messages)

- Messages labelled unsure, excluded before scoring: 1.
- Intake: read 4822, kept 1206; dropped: MMS element (only <sms> is read) 677; empty body 1; exact duplicate 1175; not a received message (type != 1) 107; over the 3-per-group cap 386; overlaps a training file 7; overlaps pool.csv 778; overlaps real_test_v1.csv 472; shorter than 10 characters 13.
- Name candidates left blank at the freeze: 0.
- Split (rules 11 to 16): TEST 401 template groups (400 counted towards the 400; order down to position 401 of 874; 0 moved in as near-duplicates). Not scored: POOL 81 rows in 57 groups, 617 rows in 493 groups left to label later, 21 unsure rows outside the TEST.

| head | true label | likely_scam | suspicious | promotional | no_warning_signs | cant_judge |
|---|---|---:|---:|---:|---:|---:|
| RoBERTa | genuine | 51 | 22 | 0 | 408 | 0 |
| MuRIL | genuine | 336 | 27 | 0 | 118 | 0 |

| head | subset | false alarms (n genuine) |
|---|---|---|
| RoBERTa | sender dlt_header | 15.20% (467) |
| RoBERTa | sender mobile_number | 12.50% (8) |
| RoBERTa | sender short_code | 16.67% (6) |
| MuRIL | sender dlt_header | 76.02% (467) |
| MuRIL | sender mobile_number | 37.50% (8) |
| MuRIL | sender short_code | 83.33% (6) |

Flagged by one head only: genuine: RoBERTa only 2, MuRIL only 292.
