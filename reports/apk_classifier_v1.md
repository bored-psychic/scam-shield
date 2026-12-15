# APK permission classifier v1

Accepted: permission-only logistic regression; local public feature data only.

Source: [UCI TUNADROMD](https://www.archive.ics.uci.edu/dataset/813/tunadromd), CC BY 4.0. User approved this CSV download and local training in the current chat. No APKs or private messages were used.

All exact permission profiles stay in one partition (70/15/15 by groups). Identical feature/label rows are collapsed; conflicting labels stay together. Evaluation weights each profile equally. C is selected by validation average precision; the operating threshold maximises validation recall at FPR <= 5%. The held-out partition is used once for the following report. Acceptance requires the group-bootstrap lower bounds of ROC AUC > 0.5 and AP minus prior > 0, with nonzero operating recall.

```json
{
  "dataset": "UCI TUNADROMD / TUANDROMD.csv",
  "source": "https://www.archive.ics.uci.edu/dataset/813/tunadromd",
  "licence": "CC BY 4.0",
  "source_sha256": "f8064f453de0cfe59e4ac26caf2f22ed107fb9a2b1dd23295532a4113f539844",
  "raw_rows": 4465,
  "empty_rows_dropped": 1,
  "raw_labels": {
    "1": 3565,
    "0": 899
  },
  "deduplicated_feature_label_pairs": 482,
  "unique_permission_profiles": 479,
  "conflicting_profiles": 3,
  "features": 209,
  "api_features_excluded": 27,
  "ambiguous_permission_features_excluded": [
    "INSTALL_SHORTCUT",
    "READ_HISTORY_BOOKMARKS",
    "SET_ALARM",
    "UNINSTALL_SHORTCUT",
    "WRITE_HISTORY_BOOKMARKS"
  ],
  "split_rows": {
    "train": 337,
    "validation": 72,
    "test": 73
  },
  "operating_threshold": 0.9038880219922376,
  "chosen_C": 10.0,
  "heldout": {
    "roc_auc": 0.8679703111618612,
    "pr_auc_ap": 0.7508423976403102,
    "recall": 0.3225806451612903,
    "false_positive_rate": 0.017699115044247787,
    "positive_prevalence": 0.2152777777777778
  },
  "confidence_intervals": {
    "roc_auc": [
      0.7439005570611261,
      0.964296218487395
    ],
    "pr_auc_ap": [
      0.52946313146752,
      0.9145371959418012
    ],
    "ap_minus_prior": [
      0.3461388075211109,
      0.7190535306794047
    ]
  },
  "accepted": true,
  "built_utc": "2026-11-08T18:19:04.380265+00:00",
  "duplicate_feature_label_rows_removed": 3982
}
```

Global malware labels do not measure Indian loan, betting or KYC-scam accuracy. No malware-family IDs are available; profile grouping prevents exact-feature leakage but cannot establish family separation. Feature extraction uses requested android.permission names only, with ambiguous namespaces excluded; API features are excluded. At least two aligned permissions are required for assessment. Runtime output is one Suspicious signal at most, never a downgrade or a probability verdict.

Metadata correction: three conflicting profiles (482 feature/label pairs minus 479 profiles), and 3,982 duplicate rows removed. This arithmetic correction did not retrain or rescore the held-out partition.

Attribution: TUNADROMD [Dataset] (2021), UCI Machine Learning Repository,
DOI: 10.1109/CICT51604.2020.9312053, under CC BY 4.0. Adaptations for this
project: permission-only selection, five ambiguous namespaces excluded,
feature/label deduplication, profile-grouped splits and a warning-only model.

Reproduction: on a fresh checkout, the public source can be fetched with the
approved helper and `--rebuild-model-only` reconstructs the ignored bundle from
training rows and this frozen recipe. An exact JSON comparison against a
temporary rebuild passed. No new validation or held-out predictions were made.
