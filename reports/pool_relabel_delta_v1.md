# Pool relabel delta v1

SHA-256 fingerprints:

- amendment_1: 9e78cfdd4449f8d538dbe1e34278d3d3b3e6728a262a2d0621427fd186730830
- pool: 6738b16b5c5220dc24ee36a085a61e40cd38b7fbf26fecdb87e59770c3425ff9
- scored: ba7384f15c9a5dcaac8d732fcc8405988555a002b22d061d0d52e003ad66e695
- labels_prajval: 3b5c285526ce873c572caa04a866196d9402999325907b644eeec8ce8ea2cf98
- labels_adjudicated: af942163b52bc55e99895d793d77dce37ac60540b8983eb63ce86a0b9fadc817
- gambling_prajval: c4b36b5a6a273df5fcadde2ce267d4c12c43ab838bf07506b660065b4a3b3aae

Saved final verdicts only; no model fitting, scoring or gate decision.
Latest Prajval answers are overridden per row by latest adjudicated answers, where present.
Group rules: old=1 if any row was 1; fraud if any row is fraud, else unsure if any row is unsure; mixed purposes count as other. Row counts use each row's own labels and its group gambling tag.
Group flag, Likely scam and Can't judge each mean at least one variant has that verdict; these events may overlap. Group strata are mutually exclusive.
Gambling tags absent or unanswered count as untagged, never inferred from keywords.
Gambling coverage: 19/579 groups tagged; 560 untagged.
Mixed groups: fraud=0; purpose=0; old label=0.

## Counts by groups

Total groups: 579

### Old label x new fraud

| Old | fraud | non-fraud | unsure | Total |
|---|---:|---:|---:|---:|
| 0 | 3 | 523 | 0 | 526 |
| 1 | 13 | 40 | 0 | 53 |

### Old label x new purpose

| Old | service | personal | promotion | other | Total |
|---|---:|---:|---:|---:|---:|
| 0 | 134 | 118 | 266 | 8 | 526 |
| 1 | 13 | 2 | 29 | 9 | 53 |

### M3 strata

| Stratum | Count |
|---|---:|
| Fraud | 16 |
| Gambling | 6 |
| Unsure | 0 |
| Genuine | 557 |
| Total | 579 |

### muril

| Stratum | Flagged | Unflagged | Total | Flagged rate |
|---|---:|---:|---:|---|
| Fraud | 15 | 1 | 16 | 15/16 (93.75%) |
| Gambling | 6 | 0 | 6 | 6/6 (100.00%) |
| Unsure | 0 | 0 | 0 | 0/0 (NA (zero denominator)) |
| Genuine | 350 | 207 | 557 | 350/557 (62.84%) |

M4 genuine false alarms (gambling and unsure excluded):

| Purpose | Suspicious+ FA | Likely-scam FA | Can't judge |
|---|---|---|---|
| pooled | 350/557 (62.84%) | 324/557 (58.17%) | 7/557 (1.26%) |
| service | 68/139 (48.92%) | 59/139 (42.45%) | 0/139 (0.00%) |
| personal | 7/120 (5.83%) | 6/120 (5.00%) | 7/120 (5.83%) |
| promotion | 269/289 (93.08%) | 256/289 (88.58%) | 0/289 (0.00%) |
| other | 6/9 (66.67%) | 3/9 (33.33%) | 0/9 (0.00%) |

Fraud recall: 15/16 (93.75%).
Wilson 95% interval for group fraud recall: [0.716713, 0.988881].

### baseline

| Stratum | Flagged | Unflagged | Total | Flagged rate |
|---|---:|---:|---:|---|
| Fraud | 16 | 0 | 16 | 16/16 (100.00%) |
| Gambling | 6 | 0 | 6 | 6/6 (100.00%) |
| Unsure | 0 | 0 | 0 | 0/0 (NA (zero denominator)) |
| Genuine | 401 | 156 | 557 | 401/557 (71.99%) |

M4 genuine false alarms (gambling and unsure excluded):

| Purpose | Suspicious+ FA | Likely-scam FA | Can't judge |
|---|---|---|---|
| pooled | 401/557 (71.99%) | 304/557 (54.58%) | 7/557 (1.26%) |
| service | 103/139 (74.10%) | 62/139 (44.60%) | 0/139 (0.00%) |
| personal | 18/120 (15.00%) | 7/120 (5.83%) | 7/120 (5.83%) |
| promotion | 274/289 (94.81%) | 232/289 (80.28%) | 0/289 (0.00%) |
| other | 6/9 (66.67%) | 3/9 (33.33%) | 0/9 (0.00%) |

Fraud recall: 16/16 (100.00%).
Wilson 95% interval for group fraud recall: [0.806392, 1.000000].
## Counts by rows

Total rows: 985

### Old label x new fraud

| Old | fraud | non-fraud | unsure | Total |
|---|---:|---:|---:|---:|
| 0 | 3 | 895 | 0 | 898 |
| 1 | 20 | 67 | 0 | 87 |

### Old label x new purpose

| Old | service | personal | promotion | other | Total |
|---|---:|---:|---:|---:|---:|
| 0 | 288 | 121 | 478 | 11 | 898 |
| 1 | 26 | 2 | 45 | 14 | 87 |

### M3 strata

| Stratum | Count |
|---|---:|
| Fraud | 23 |
| Gambling | 9 |
| Unsure | 0 |
| Genuine | 953 |
| Total | 985 |

### muril

| Stratum | Flagged | Unflagged | Total | Flagged rate |
|---|---:|---:|---:|---|
| Fraud | 22 | 1 | 23 | 22/23 (95.65%) |
| Gambling | 9 | 0 | 9 | 9/9 (100.00%) |
| Unsure | 0 | 0 | 0 | 0/0 (NA (zero denominator)) |
| Genuine | 621 | 332 | 953 | 621/953 (65.16%) |

M4 genuine false alarms (gambling and unsure excluded):

| Purpose | Suspicious+ FA | Likely-scam FA | Can't judge |
|---|---|---|---|
| pooled | 621/953 (65.16%) | 567/953 (59.50%) | 8/953 (0.84%) |
| service | 133/301 (44.19%) | 112/301 (37.21%) | 0/301 (0.00%) |
| personal | 7/123 (5.69%) | 6/123 (4.88%) | 8/123 (6.50%) |
| promotion | 474/515 (92.04%) | 446/515 (86.60%) | 0/515 (0.00%) |
| other | 7/14 (50.00%) | 3/14 (21.43%) | 0/14 (0.00%) |

Fraud recall: 22/23 (95.65%).
Row rates are descriptive; the recall interval uses groups above.

### baseline

| Stratum | Flagged | Unflagged | Total | Flagged rate |
|---|---:|---:|---:|---|
| Fraud | 22 | 1 | 23 | 22/23 (95.65%) |
| Gambling | 9 | 0 | 9 | 9/9 (100.00%) |
| Unsure | 0 | 0 | 0 | 0/0 (NA (zero denominator)) |
| Genuine | 726 | 227 | 953 | 726/953 (76.18%) |

M4 genuine false alarms (gambling and unsure excluded):

| Purpose | Suspicious+ FA | Likely-scam FA | Can't judge |
|---|---|---|---|
| pooled | 726/953 (76.18%) | 535/953 (56.14%) | 8/953 (0.84%) |
| service | 210/301 (69.77%) | 115/301 (38.21%) | 0/301 (0.00%) |
| personal | 18/123 (14.63%) | 7/123 (5.69%) | 8/123 (6.50%) |
| promotion | 490/515 (95.15%) | 410/515 (79.61%) | 0/515 (0.00%) |
| other | 8/14 (57.14%) | 3/14 (21.43%) | 0/14 (0.00%) |

Fraud recall: 22/23 (95.65%).
Row rates are descriptive; the recall interval uses groups above.

## Local integer group ids

- old=1 & new non-fraud: 17, 64, 117, 125, 128, 129, 132, 133, 135, 136, 148, 181, 206, 212, 228, 232, 243, 246, 267, 272, 299, 307, 318, 329, 331, 339, 341, 345, 381, 414, 425, 453, 456, 481, 520, 534, 540, 544, 556, 559
- old=0 & new fraud: 396, 437, 442
- genuine-flagged-by-muril: 1, 2, 4, 6, 7, 10, 13, 14, 15, 16, 17, 18, 19, 20, 22, 23, 26, 27, 29, 30, 31, 33, 34, 35, 36, 37, 38, 39, 40, 42, 44, 48, 49, 52, 53, 57, 62, 63, 64, 65, 67, 68, 69, 70, 71, 78, 79, 81, 82, 84, 85, 87, 88, 89, 90, 91, 93, 94, 97, 98, 99, 101, 103, 104, 106, 107, 108, 110, 111, 112, 113, 114, 115, 116, 117, 118, 119, 121, 122, 123, 124, 125, 126, 128, 129, 131, 132, 133, 134, 135, 136, 137, 138, 139, 140, 142, 144, 145, 146, 148, 149, 150, 152, 154, 155, 156, 157, 159, 161, 163, 164, 165, 166, 167, 169, 170, 171, 173, 174, 176, 178, 179, 180, 181, 182, 183, 185, 186, 187, 188, 190, 191, 192, 193, 194, 195, 197, 198, 199, 200, 201, 202, 206, 207, 210, 211, 213, 214, 215, 216, 218, 219, 220, 221, 223, 224, 226, 227, 228, 229, 230, 232, 233, 236, 237, 238, 240, 241, 242, 243, 244, 245, 246, 247, 248, 249, 251, 252, 253, 255, 257, 261, 262, 263, 264, 265, 266, 267, 268, 269, 271, 273, 274, 278, 279, 281, 282, 286, 287, 288, 291, 295, 298, 299, 305, 308, 309, 310, 311, 314, 316, 317, 318, 320, 322, 324, 326, 329, 330, 331, 332, 333, 335, 336, 341, 342, 347, 348, 349, 350, 351, 353, 354, 357, 359, 361, 364, 367, 368, 372, 373, 374, 377, 379, 381, 384, 390, 392, 393, 399, 400, 402, 403, 405, 410, 412, 414, 419, 420, 421, 423, 424, 427, 428, 429, 430, 431, 432, 434, 436, 439, 441, 451, 452, 456, 458, 459, 462, 463, 464, 465, 466, 467, 469, 472, 476, 477, 478, 479, 481, 482, 484, 488, 490, 491, 492, 493, 495, 496, 497, 498, 502, 503, 505, 506, 509, 510, 511, 514, 515, 516, 520, 521, 522, 525, 526, 528, 529, 534, 535, 537, 538, 539, 540, 541, 543, 544, 545, 547, 548, 550, 552, 556, 557, 558, 559, 560, 561, 564, 565, 566, 567, 568, 570, 572, 574, 575, 576, 577, 578
