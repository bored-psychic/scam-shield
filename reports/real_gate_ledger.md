# Real-message gate ledger

One line per `src/real_gate_v2.py --final` run, written before scoring and completed after it. Never edit. A rerun is possible only after a run that stopped before any metric, with a reason (last column).

| UTC | batch | commit | labelled file SHA-256 | settings | result | reason for rerun |
|---|---|---|---|---|---|---|
| 2026-12-12T10:11Z | real-gate-v2 | ec16015 | `a96030f7b4e3570e2906774d12f9c7feb4abf82c7553f78c55b4f2f02891b771` | heads RoBERTa + MuRIL; live=no; n=486 | RoBERTa false alarms 15.18%; MuRIL false alarms 75.47%; recall not measured (4 scam groups); (a) met; default RoBERTa |  |
