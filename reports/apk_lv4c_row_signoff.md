# Lv4c comparison row sign-off

The comparison contains 1,818 changed rows, 909 on the default head and 909 on the baseline head. The CSV gives each row's fixture or test call and its exact ordered Why reasons. [Comparison](apk_lv4c_diff.md) · [CSV ledger](apk_lv4c_row_signoff.csv)

## NEEDS OWNER ATTENTION · 0

None.

## Accepted by owner: cap displacement (4)

The owner accepted these `apps.ap11_context` displacements on 28 Nov 2026. The pretext warning remains in full evidence. The three Why reasons and every affected row appear below.

| Row ID | Head | Why reason IDs |
| --- | --- | --- |
| `L4C-280d1efa40be95` | default | `apps.advance_fee_answer`, `apps.loan_answer`, `apps.deposit_answer` |
| `L4C-d5e81484c944b6` | default | `apps.signature_invalid`, `apps.advance_fee_answer`, `apps.deposit_answer` |
| `L4C-bc0309da01e3bc` | baseline | `apps.advance_fee_answer`, `apps.loan_answer`, `apps.deposit_answer` |
| `L4C-793ece63da5ed1` | baseline | `apps.signature_invalid`, `apps.advance_fee_answer`, `apps.deposit_answer` |

## Distinct finding kept visible · 182

A distinct warning enters Why. Any displaced reason is informational or covered in Why.

## Duplicate folded into a stronger reason · 258

At least one displaced warning has a verified representative in Why.

## Information moved to Other observations · 1,132

One or more informational reasons move to Other observations.

## Accessibility detail clarified · 24

The accessibility detail names the declared permissions. The Why reason IDs stay the same.

## Delivery or fallback copy clarified · 0

The delivery detail names the source, or the threat category fallback points to the remaining warnings.

## Order only · 218

The set of Why reasons stays the same. The order of Why, evidence or permission lines changes.

## Machine verification

- Compared levels for every paired Report and matched all 1,818 changed rows, exact Why values and change digests to the comparison report (1,818 approved, 0 pending).
- Warning-tier Why: 1,690/1,690 applicable changed rows pass.
- Verified 1,978 informational drops and 384 covered warning drops. 4 accepted cap displacements and 0 rows need attention.
- Every displaced reason remains in full evidence. The D12 accessibility copy is checked against the declared permission lines and the corresponding manifest fact.
- A standalone SMS or overlay warning is covered by the combined reason only when it is in the fold trace, the representative is in Why, and its detail names every traced permission. For example, read SMS alone leaves the separate warning eligible when its trace also includes receive SMS.

## Owner sign-off

Owner sign-off: APPROVED on 28 November 2026 IST.

The owner replied “approved” to the request to review this sheet for candidate `7d1e400`. The approval covers all 1,818 rows in the [comparison report](apk_lv4c_diff.md), with 909 rows on each text head.
