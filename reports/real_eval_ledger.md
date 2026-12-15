# Real-message evaluation ledger

One line per `src/eval_real.py --final` run on the frozen test set. Appended by the script; never edit. A second run on the same file is refused unless `--again` gives a reason (recorded in the last column).

| UTC | commit | file SHA-256 | settings | headline (router F1 / recall / false alarms; text AUROC) | reason for rerun |
|---|---|---|---|---|---|
| 2026-11-04T16:08Z | 3bd7004 | `bcf4b14f62fadbb697388c02aa892e2fc8a4e432829036a3e6ec1958ba1f38ab` | heads MuRIL + baseline; live=no; n=988; report real_eval_v1.md | MuRIL: 0.224 / 0.918 / 0.690; AUROC 0.678 ; baseline: 0.212 / 0.959 / 0.781; AUROC 0.658 |  |
