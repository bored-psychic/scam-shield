# SMS v2 pre-registration

Frozen decisions — 2026-11-10. Frozen before SMS v2 training.

- Primary metric = full-app final verdict. Flagged = Suspicious or Likely scam. A scam returned as Promotional, No warning signs or Can't judge = NOT caught.
- Gate A (release, meets D5): Suspicious+ false alarms on genuine: 95% group-bootstrap upper bound ≤ 5%; Likely scam false alarms point estimate ≤ 1%; fraud recall point ≥ 0.90 AND lower bound ≥ 0.80; Can't judge on genuine ≤ 10%.
- Gate B (release, better than shipped): paired group-bootstrap 95% CI of (candidate FA − shipped FA) entirely below 0, AND recall point ≥ 0.90 AND lower bound ≥ 0.80.
- Ship if Gate A passes; else ship if Gate B passes; else shipped model stays and candidate is experimental.
- Release decision = Gate A, else Gate B, computed on outer-fold results of the nested grouped validation on the relabelled pool.
- Candidates (fixed list): shipped MuRIL v2 (comparator); Run A model muril_len128_20261106T224613Z; char TF-IDF + logistic regression; base (not fine-tuned) MuRIL mean-pooled embeddings + logistic regression; fine-tuned MuRIL embeddings + logistic regression; best text candidate + sender_kind as one extra feature (reported separately).
- Validation: 5 outer StratifiedGroupKFold folds by merged group, 3 inner grouped folds; all fitting and thresholds inside training folds only; seeds 20261110/11/12; 2000 group-bootstrap draws.
- Labels used for training: fraud = scam; non-fraud = genuine; insufficient-evidence rows excluded from training, kept and reported in evaluation.
- Fresh cohort = phones not in the pool or the spent test set, at least 30 scam groups after labelling. Scored once on 17 Nov with the frozen candidate. Confirmation: paired group-bootstrap 95% CI of (candidate − shipped) Suspicious+ false-alarm rate entirely below 0, and recall point estimate ≥ 0.90. If confirmation fails, the candidate is not shipped. If no qualifying fresh cohort exists, the pool decision stands.

2026-11-10: decision source and fresh-cohort rule set before any candidate results.
