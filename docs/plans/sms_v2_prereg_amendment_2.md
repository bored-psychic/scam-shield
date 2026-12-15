# SMS v2 pre-registration: amendment 2

Dated 2026-11-10. Written after the first second-review sample gave fraud-axis kappa 0.489 (48 of 60 groups agreeing), which triggered amendment 1 M2, and before any candidate training and before any scoring against the new labels.

- A2.1 Rubric: docs/plans/sms_v2_rubric_v1.md is the labelling rubric from now on, for the pool and the fresh cohort. Every reviewer reads it before labelling.
- A2.2 Re-test: a reviewer who has not seen the pool, the labels or the project discussion (reviewer id reviewer3) reads the rubric and judges the same 60-group second-review sample, blind. Amendment 1 M2 applies to this comparison: fraud-axis kappa between Prajval's labels and reviewer3's labels must be >= 0.60.
- A2.3 Fallback, only if no such reviewer is available by 2026-11-12: reviewer 2 re-judges the same 60 groups under the rubric with reviewer id reviewer2b. This comparison is reported as not independent.
- A2.4 The first kappa (0.489) and the re-test kappa are both reported. Neither is dropped.
- A2.5 Adjudication happens after the re-test: Prajval adjudicates every fraud or purpose disagreement from both comparisons as reviewer "adjudicated" and records each group id with the rubric rule applied in docs/plans/sms_v2_adjudication_v1.md, without message text. His other labels stand, because the rubric records the rules he applied.
- A2.6 If the re-test kappa is below 0.60, stop: no training until the rubric is revised and a further pre-registered test passes.
