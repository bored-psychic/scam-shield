# APK feature dataset audit · Lv2a · 22 November 2026

| Candidate | Malware / benign | Family-held-out | Time split | Static features reproducible today | Terms and decision |
|---|---:|---|---|---|---|
| KronoDroid, real device | 41,382 / 36,755 by source | 240 families. All 41,217 definite malware have a family | Feasible using validated archive-member modification dates | 166 standard permission bits by definition, plus manifest fields. Exact released intersection unverified | Open feature archives, research use with citation. **Primary**. [Repository][K] · [paper, Tables 7, 11, 14][KP] |
| NATICUSdroid | 29,333 total. Exact class counts unverified | No family field | No row date | 86 requested-permission features by type. 10 full names verified on the UCI card | Open, CC BY 4.0. Strong permission comparator, shared malware source. [UCI][N] · [authors’ poster][NP] |
| TUNADROMD | 3,565 / 899 labelled | No family field | No row date | 209 permission bits in the existing recipe | Open, CC BY 4.0. Keep the existing baseline. [UCI][T] · [frozen run][V1] |
| CCCS-CIC-AndMal-2020 | About 200,000 / 200,000 collected. Static-table totals unverified | 191 families advertised. Row-to-family join unverified | No documented usable row date | Manifest groups match. Exact column count unverified | Redistribution with citation. Access by request. Category research candidate. [UNB][A] · [extractor][AE] · [release issue][AI] |
| Drebin original vectors | 5,560 / 123,453 in the paper | 179 families. At least 20 families meet the size threshold in the paper | Collection window only in verified release documentation | Three manifest feature groups match in principle. Exact column count unverified | Access by request for samples. Current feature-only route unverified. Direct input to KronoDroid. [Project][D] · [NDSS paper][DP] · [KronoDroid paper][KP] |
| CICMalDroid 2020 | 9,803 / 1,795 in the feature cohort | Five classes including benign. No verified row family field | Collection window only | 50,621 static columns before alignment. Exact intersection unverified | Research access by request. Static-to-label join unverified. [UNB][M] · [independent file inventory][MI] |
| MH-1M (additional candidate) | 119,094 / 1,221,421 | Four broad classes. Named-family coverage unverified | VT first submission in supplementary metadata | Up to 621 permission and intent candidates. Full names unverified | Public release, dataset licence unverified. Defer. [Paper][HP] · [repository][H] |

**Owner decision.** Approve one dataset for a local research benchmark if the KronoDroid research-purpose and citation terms fit the intended use. Reserve the second slot. The strongest reason to choose KronoDroid is that its authors document family attribution, timestamp quality and label uncertainty **on the same cohort**. An external test on another corpus assembled from the same malware feeds would add little evidence of independence. File URLs and sizes are in the recommendation below.

## KronoDroid

Alejandro Guerra-Manzanares maintains the public feature release. Guerra-Manzanares, Bahsi and Nõmm, *KronoDroid*, Computers & Security 110, 102399 (2021). The real-device and emulator collections cover 2008–2020. The emulator collection has 28,745 malware from 209 families and 35,246 benign apps. Both platforms draw on the same input pool. Research feature tables are public with a required paper citation. The separate raw collection requires researcher credentials. Commercial use and redistribution of model weights outside research are not expressly addressed. [Home and terms][K] · [original paper reproduced in the author’s thesis][KP]

The source label separates malware feeds (Drebin, AMD, VirusTotal and VirusShare) from benign sources (MARVIN, F-Droid and APKMirror). The stricter label requires benign provenance and zero AV detections, or malware provenance, a positive detection and an identifiable family. Disagreement yields an indefinite label. Table 11 gives **41,217 definite malware, 31,899 definite benign and 5,021 indefinite**. Use the definite rows. Alias consolidation, AV voting and manual review produced the family names. The authors report 99.7% attribution across the collections. On the real device the definite malware alone establish a lower bound of 41,217/41,382 (99.6%) on source-labelled malware coverage. Fifteen named families have at least 399 members each before feature-profile grouping. A family label alone supplies no section 3.1 category. [Paper §§4–5][KP] · [independent category-extension study][KE]

The advertised 200 static and 289 dynamic fields include metadata. The latter count is 288 system-call frequencies plus their total. Table 7 distinguishes earliest/latest modification of files inside the APK, first VirusTotal submission and first seen in the wild. It marks both VirusTotal-derived timestamps as omitted from the release, although later studies describe using four. Wild sightings are especially sparse for benign apps. Later work found that the chosen clock changes an app’s position on the timeline. Use latest inner-file modification as a release-time proxy after checking the actual columns. Neither a compile date nor a collection date is established by that field. The two v1 archives and their sizes are listed below. A reproduction names the CSVs within them. Uncompressed sizes and exact member manifests are unverified. [Paper, Tables 7 and 12–13][KP] · [time study][KT] · [reproduction][KR]

## NATICUSdroid

Akshay Mathur, University of Toledo. UCI 722, dataset citation dated 2021, donated 24 April 2022. Mathur, Podila, Kulkarni, Niyaz and Javaid, *NATICUSdroid*, Journal of Information Security and Applications (2021). UCI lists **data.csv, 4.9 MB**, with 86 predictors and one target. The authors studied 2010–2019 releases. Their poster lists 14,700 AMD malware and 14,630 VirusTotal-screened benign AndroZoo apps at API level 23 or higher. These sum to 29,330, three fewer than UCI's total. An exact class histogram and the VT vote threshold are unverified. [UCI][N] · [poster][NP]

Binary labels only. Family coverage in the published schema is zero and no per-app observation date is listed. The provenance of each class and the API-level filter on benign apps can confound the label with source and platform age. An independent permission-model transfer study found materially different performance in opposite directions between NATICUSdroid and another corpus. Duplicate counts for this release are unverified. CC BY 4.0 permits reuse and adaptation including commercially, subject to attribution, licence link and change notice. No model-specific clause is stated. [UCI][N] · [licence][CC] · [transfer study][NT]

## TUNADROMD

UCI 813 is the preprocessed Tezpur University release, donated 20 June 2023. Borah, Bhattacharyya and Kalita, *Malware Dataset Generation and Evaluation*, IEEE CICT 2020 (the UCI 813 citation uses 2021). The binary target accompanies 214 permission and 27 API features. The 242 columns include the target. The existing run dropped one empty row from 4,465. The authors’ collection period, benign acquisition source and AV adjudication threshold for these specific rows are unverified. Family and per-row date fields are absent. There is no category supervision beyond general malware. [UCI][T] · [companion UCI record][T2] · [frozen run][V1]

Open CC BY 4.0 with the same attribution, adaptation and commercial-use terms as NATICUSdroid. UCI lists **TUANDROMD.csv, 2.1 MB**, distributed as a 36.9 KB archive. The earlier approved helper permits exactly that CSV and records its hash. The 4,464 labelled rows collapse to **479 distinct permission profiles**, including three with both labels. A profile collision does not prove that two APKs are identical. This corpus already supplied the model and its one-time holdout. Reusing that holdout for model selection would invalidate the comparison. [UCI][T] · [licence][CC] · [frozen run][V1] · [fetch helper][FETCH]

## CCCS-CIC-AndMal-2020

Canadian Centre for Cyber Security and UNB Canadian Institute for Cybersecurity, 2020 release. Cite the dataset, Rahali et al., *DIDroid* (ICCNS 2020), and Keyes et al., *EntropLyzer* (RDAAPS 2021). UNB explicitly permits republication, mirroring and redistribution in any form with those citations. No separate commercial restriction or explicit weight-distribution clause is stated. Access by request through the CIC form. [UNB and licence §5][A] · [access page][AF]

CCCS supplied malware and the authors used 70% antivirus consensus on VirusTotal for family attribution. Benign samples came from AndroZoo. The benign screening threshold, capture period and usable per-app release dates are not stated on the card. UNB Table 1's fourteen category counts sum to 195,624 malware. Two categories, No Category (2,296) and Zero-day (13,340), have no family counts. That leaves 179,988 samples in family-bearing categories, **not** a count of nonempty family IDs in the CSVs. The published family rows alone show at least 157 family entries with ≥20 captured samples. Row-level family coverage in aligned static vectors remains unverified. [UNB, Tables 1–2 and family breakdown][A]

The extractor describes manifest indicators and counts. A static-vector study used 9,504 features. Its four benign files, Ben0.csv through Ben3.csv, contain 130,427 rows, and Backdoor.csv has 1,538. A release user instead reported Ben0 through Ben4 and 162,181 benign rows, differences between advertised and observed checksums, and no verified mapping from the extractor vocabulary to the paper's columns. Reported archives are **BenignCSVs.zip**, **Malicious-CSVs.zip** and a separate **MaliciousApps-LabelledHash.zip**. Sizes, full member list, unique join key and release version behind each observation are unverified. The dynamic release measures memory, API activity, network, battery, logcat and processes. Table 3 enumerates 141 measurement entries (one per line from Memory_PssTotal through Process_total), all excluded. [UNB][A] · [authors’ extractor][AE] · [release issue][AI] · [static-vector study][AS]

Map Trojan-Banker, Trojan-SMS, Trojan-Spy, Trojan-Dropper and Ransomware respectively to `banking_overlay`, `sms_otp_theft`, `spyware_data_theft`, `dropper_loader` and `device_control`. Map Adware, Riskware, PUA and Scareware to `adware_riskware`. Backdoor, Trojan, File Infector, No Category and Zero-day contribute only to the general malware target. These are broad dataset proxies. The Banking label, for example, does not establish which sample used an overlay. [UNB][A] · [plan §3.1][PLAN]

## Drebin original feature vectors

The Drebin project attributes its malware collection to MobileSandbox. Arp, Spreitzenbarth, Hübner, Gascon and Rieck, *Drebin*, NDSS 2014. The paper pooled Google Play, Chinese and Russian markets, other sources and Malware Genome samples during August 2010–October 2012. Section III-A classified malware using at least two detections among ten VT scanners and removed adware. Family names in the paper’s ranking come from Kaspersky. The project describes 5,560 malware in 179 families (nominally all malware). Its 20th-largest family has 41 rows. The exact completeness of a currently obtainable vector-to-family mapping is unverified. No behavioural category field or per-row compile, DEX or first-seen date was verified for the original vectors. [Home][D] · [paper §III and Fig. 4][DP]

Access by request for the project’s malware collection. Students require an advisor request, faculty verify institutional identity and industry requests need a company letter and a non-sharing undertaking. Cite Drebin and MobileSandbox (SAC 2013). The home page does not grant open commercial or model-redistribution rights or identify a current feature-only download. A vector study describes one feature file per hash and a hash-to-family file. Exact official archive filename, size and access terms specifically for vectors are unverified. The reproducibility study documents difficulty recovering the original benign population. No APK acquisition is proposed. [Policy][D] · [vector structure][DV] · [reproduction §3.2][DR]

## CICMalDroid 2020

UNB Canadian Institute for Cybersecurity. Cite Mahdavifar et al., *Dynamic Android Malware Category Classification using Semi-Supervised Deep Learning* (DASC 2020), and Mahdavifar, Alhadidi and Ghorbani, *Effective and Efficient Hybrid Android Malware Classification Using Pseudo-Label Stacked Auto-Encoder* (JNSM 2022). Access by request via the CIC form. UNB offers research use with citation. Commercial rights, raw redistribution and redistribution of trained weights are not stated. [UNB and licence][M] · [access page][MF]

Collected December 2017–December 2018 from VT, Contagio, AMD, MalDozer and other research sources. UNB scanned benign samples with VT. A benign-only market and precise voting rule are not stated. Of 17,341 inputs, 13,077 ran successfully and only 11,598 produced readable results. Thus even the static table selects for apps that passed dynamic analysis and log parsing. The final categories are Adware 1,253, Banking 2,100, SMS 3,904, Riskware 2,546 and Benign 1,795. The first and fourth map to `adware_riskware`, Banking to `banking_overlay`, SMS to `sms_otp_theft`, and Benign to the negative class. Riskware includes legitimate dual-purpose software. Family names discussed in research do not establish a row-level family label. Dates and fraction with family IDs in the static table are unverified. [UNB][M] · [plan §3.1][PLAN]

The release lists one static representation and two dynamic ones (470 syscall/binder/composite counts or 139 syscall counts). UNB does not identify a separate ready-made hybrid CSV. An independent inventory reports **feature_vectors_static.csv, 568.22 MB**, with no class column. UNB confirms its dimensions but not this name, size, or a stable key to the labels. Equal class totals or row counts cannot verify row order. [UNB][M] · [file inventory][MI]

## MH-1M · additional longitudinal candidate

Hendrio Bragança, Diego Kreutz, Vanderson Rocha, Joner Assolini and Eduardo Feitosa, *MH-1M*, Scientific Data 13, 153 (2026). The authors cite Figshare v1 (2025) and publish the processed feature representation through Figshare and their Malware-Hunter repository. Both classes come from AndroZoo, 2010–2024. Four or more VT detections give a positive label. Both market selection and later AV reanalysis can bias historical labels. The paper calls its four labels families in Table 8, but they are broad types. Adware and Riskware map to `adware_riskware`; Trojan and Others remain general malware. The table counts sum to 115,118 against 119,094 malware in the full cohort. The difference is unexplained. AV-suggested names would need normalization before a family holdout. There is no documented Indian loan, betting or KYC target. [Paper, Tables 6–8][HP] · [project][H]

The processed distribution starts at `mh1M-[intents-permissions-opcodes-apicalls].7z.001`. Per-part sizes and the exact NPZ member name are unverified. The paper gives an alternative full feature archive as `features.tar.gz.part_001` through `features.tar.gz.part_023`, 45.6 GB combined. The example NPZ loader enables pickle and the dense data can occupy 30 GB. It is a poor fit for the bounded CSV helper on this Mac. Open access is documented. The data-specific licence, citation requirement, commercial use and model redistribution terms for Figshare v1 are unverified. The article's own licence does not resolve those questions. [Project][H] · [paper, Algorithm 1 and Table 9][HP]

## Feature alignment at upload time

Counts below refer to reproducible predictor semantics. A count “by type” is a capacity estimate from the documented schema. An accepted column also needs the same identifier, encoding, source and meaning on both sides. A missing value after a partial parse cannot be encoded as an observed absence. [Manifest parser][P] · [bounded DEX markers][DX] · [plan §§5–6][PLAN]

| Release | Today | Additional at Level 3 | Outside the planned recipe or unresolved |
|---|---|---|---|
| TUNADROMD | 209 under the frozen training convention. The source supplies suffixes, so independent namespace proof for all 209 is unverified. | 0 confirmed, up to 27 API candidates if they encode a matching class/method reference. Calls or instruction counts require different evidence. | 5 namespace-ambiguous permission columns excluded. 27 API semantics unresolved. No dynamic features. [UCI][T] · [trainer][TRAIN] |
| NATICUSdroid | 86 by type. 10/86 verified verbatim in the public schema preview, 76 individual names unverified. | 0. All documented predictors are permission declarations. | 0 intrinsically dynamic or outside scope. No namespace inferred for the 76. [UCI][N] · [poster][NP] |
| KronoDroid | Table 7 defines 166 binary standard permission requests under the Android namespace. Package name and counts of activities and services bring the conservative schema-level lower bound to 169. Column-by-column verification pending. | 0 documented new predictor groups that require Level 3. | 289 runtime measurements excluded. Other static/metadata fields need individual review. Exclude hashes, dates, VT ratio, labels and scan time from predictors. Hardware declarations and custom permissions *defined* by the app are outside the current recipe. [Paper, Table 7][KP] · [parser][P] |
| CICMalDroid | Permissions, declared services/receivers and filter actions intersect by type. Exact number among 50,621 unverified. | 0 confirmed. Framework method references and native filenames could match if the definitions agree. | Dynamic 470- and 139-column views excluded in full. Obfuscation, instruction-level method tags, invoked APIs and arbitrary file inventories lack parity. Exact static exclusion count unverified. [UNB][M] |
| CCCS-CIC-AndMal | UNB Table 2 gives 9 literal intent actions, 3 categories and 7 permission examples. These are 19 testable manifest values, contingent on requested-permission semantics. Their membership as separate released columns is unverified. Component names and counts also match by type. | 0 confirmed. No documented requirement for DEX reference, resource-string or native-library columns in the static matrix. | Generic manifest metadata, hardware requirements and media/icon counting semantics lack a matched recipe. The 141 runtime measures are excluded. Exact static exclusion count unverified. [UNB][A] · [extractor][AE] |
| Drebin | Requested permissions, components and filtered intents (S2–S4). One vector study counts 3,812 + 218,951 + 6,379 = 229,142 candidate dimensions in those groups. Namespacing and component normalization still need proof. | 0 proven. Up to 315 S7 suspicious-API dimensions for review, but a method ID alone cannot reproduce an observed instruction. | S1 hardware, S5 restricted calls, S6 inferred used permissions and S8 address identities are outside this recipe. The study counts 72 + 733 + 70 + 310,447 = 311,322 in these groups. Its eight counts sum to 540,779, short of the reported 545,333. No forced reconciliation. No dynamic inputs. [NDSS][DP] · [dimension breakdown, Table 2][DD] · [independent vector count][DC] |
| MH-1M | Up to 214 permission and 407 intent features. The paper shows suffixes for both. Fully qualified matches and whether all intents represent manifest declarations are unverified. | 0 proven. Review at most 22,394 API columns against the exact static extractor. These include third-party APIs and code-derived calls beyond the planned framework references. | 232 opcode features outside scope. No dynamic predictor group. The four published group counts sum to 23,247. Exclude VT metadata from predictors. [Paper, Tables 4–6][HP] · [repository][H] |

For permissions the join is case-sensitive equality against the complete `Manifest.permissions` name. For example, the NATICUS card names `com.sonyericsson.home.permission.BROADCAST_BADGE`, `com.android.launcher.permission.READ_SETTINGS` and `com.google.android.providers.gsf.permission.READ_GSERVICES`. CCCS gives `com.android.vending.BILLING`. Keep those namespaces. A service guarded by `android.permission.BIND_ACCESSIBILITY_SERVICE` is a separate fact from requesting it. In the older Tezpur recipe, INSTALL_SHORTCUT, UNINSTALL_SHORTCUT, SET_ALARM, READ_HISTORY_BOOKMARKS and WRITE_HISTORY_BOOKMARKS were excluded. Never infer one of those namespaces by suffix. [UCI][N] · [UNB][A] · [parser][P] · [trainer][TRAIN]

The current parser reads SDK and version fields, component guards, exported/enabled state, filter actions/categories and priority, app flags and certificate metadata. Manifest/behaviour rules combine observations. DEX string-table markers and URL counts and the gambling scanner’s bounded text/resource clues do not establish an API invocation or a per-address indicator. Level 3 adds class/type/method references, reusable resource strings and native library names/sizes. None reproduces execution, traffic capture, opcode n-grams or the runtime behaviour of a method. Prefer generic counts and hold identifier-rich package/component names out of a family-generalization recipe unless preregistered. [Parser][P] · [DEX][DX] · [manifest rules][MS] · [behaviour rules][BS] · [gambling scanner][GS] · [plan §6][PLAN]

## Split feasibility

| Release | Family eligibility before grouping | Time eligibility | Exact aligned-profile grouping |
|---|---|---|---|
| KronoDroid real device | Yes on published evidence. Start with 41,217 hard-positive rows, 100% named by construction. At least 15 families exceed 20 rows. Exact eligible families and retained share after exclusions unverified. | Yes on paper. Candidate cut 1 Jan 2018, alternatively 1 Jan 2017 if support is inadequate. Use the same latest-inner-modification field for both classes. | Yes. Group both APK SHA-256 and the final aligned vector. [Paper][KP] |
| NATICUSdroid | No. Zero rows have a published family field. | No. The release window cannot order apps. | Yes on the fixed permission columns. Exact profiles are the strongest available identity control. [UCI][N] |
| TUNADROMD | No. Zero rows have family IDs in this release. | No. | Already applied with three mixed-label profiles kept together. [UCI][T] · [run][V1] |
| CCCS-CIC-AndMal | Plausible. Adware alone has large families such as dowgin (2,679) and small ones such as dianle (19). Need a verified hash-to-family join on the static rows to calculate the qualifying count and share. | Unverified. An AndroZoo collection date cannot date the CCCS malware rows. | Yes once the static shards use one vocabulary and labelled rows can be joined. [UNB][A] · [issue][AI] |
| Drebin | Yes in the original cohort, conditional on obtaining the hash-linked vectors. At least 20 eligible families in the paper. Post-join share unverified. | Unverified. No row dates verified on both classes. No defensible cut from the date range alone. | Yes. Canonicalize sparse named features, keep missing and absent distinct, then project to the frozen recipe. [Home][D] · [paper][DP] · [vector study][DV] |
| CICMalDroid | Unverified. Category is the finest verified label for the feature cohort. Named-family share and qualifying count unknown. | Unverified. No per-app date documented for the feature CSV. | Possible on the static vectors. Supervised evaluation also requires a verified label join. [UNB][M] · [file inventory][MI] |
| MH-1M | No verified canonical ID column. Number of named families, rows with an ID and number meeting 20 are unverified. | Conditional. Join VT first-submission metadata by SHA-256, verify completeness and plausibility on both classes, then consider a 1 Jan 2021 cut for a later-period test. Last AV analysis would date the scan. | Yes, on SHA-256 and the aligned vector. AndroZoo is shared with NATICUSdroid and CCCS. Overlap counts unverified. [Paper][HP] |

**Proposed Lv2c decision.** Compute family frequencies after filtering indefinite labels and normalizing aliases. Exclude unnamed families from the unseen-family denominator and report every exclusion. Use the plan's seeded whole-family draw among families with at least 20 rows, targeting at least 20% of eligible malware in test. Link rows by exact aligned profile or APK hash across both classes. Family and profile constraints can connect several families into one group. Assign the connected groups together and publish the achieved fraction, largest group and any mixed-label profiles. Reserve benign groups for validation and test so false-positive rates have a denominator. [Plan §5][PLAN] · [profile precedent][V1]

For the separate time split, inspect support by class, family and year, missingness, sentinel dates and impossible years outside 2008–2020. Record rows removed and do not move later rows into training to resolve a profile collision. For example, quarantine every group crossing a time boundary and report the loss on both sides. Choose and register cut dates using support alone, with validation earlier than test. Report the surviving clock as an archive-modification proxy. If neither split survives grouping with adequate support, Level 7 can report only the split actually achieved. Profile-held-out results alone support neither unseen-family nor later-period performance. Family and time results separately do not measure a joint “future unseen families” population. [KronoDroid paper][KP] · [plan §§5, 10][PLAN]

## Overlap and India coverage

- **Direct reuse.** All 5,560 original Drebin malware were in KronoDroid's initial pool. Retention on the real device is unverified. The emulator and real device also shared inputs. Neither is an independent external test for a model trained on the other without hash exclusion. [KronoDroid, Tables 5–6][KP]
- **Shared acquisition.** NATICUSdroid malware came from AMD, also an input to both KronoDroid and CICMalDroid. Both CICMalDroid and KronoDroid used VT as an acquisition source. NATICUSdroid and CCCS drew benign samples from AndroZoo. Use of VT *to label* alone is insufficient to infer shared APKs. Quantitative overlap with TUNADROMD and all pairwise retained intersections is unverified. Compare available APK hashes first and exact profiles on the same feature intersection second. Without hashes, identify the result as a cross-source profile comparison with unresolved sample overlap. [Poster][NP] · [KronoDroid][KP] · [CICMalDroid][M] · [CCCS][A] · [UCI][T]
- **Indian loan, real-money betting and KYC impersonation.** None of the seven provides a documented labelled Indian test population for these tasks. Tezpur and NATICUSdroid provide binary targets, KronoDroid and Drebin provide malware families, MH-1M publishes broad malware types, and neither CIC category list contains any of the three India-specific outcomes. A family called “scamapp” or a banking category does not identify an Indian KYC impersonation. Presence of individual such apps is unverified. Keep `loan_predatory`, `gambling_real_money` and `phishing_impersonation` at **indicator**. Report India fixture behaviour separately from population accuracy. Lv5c also requires ≥300 training rows across ≥5 families per mapped category, followed by the Level 7 evaluation before promotion. [T][T] · [N][N] · [K][K] · [D][D] · [M][M] · [A][A] · [MH-1M][HP] · [plan §§3.1, 5, 8, 10][PLAN]

## Ranking and recommendation

These are audit judgements, on a 0–2 scale. A 2 denotes permission to share/adapt with stated terms (licence), strong family or time evidence on the target rows, a documented numerical manifest intersection (features), at least 20,000 documented study rows (size), a documented corroboration rule (labels), or an open named feature artifact (access). A 1 denotes partial evidence, conditional rights/access or an intermediate cohort of 5,000–19,999 rows. A 0 denotes a missing capability, unclear rights/feature route or fewer than 5,000 rows. Size measures research potential, without certifying the released row count. Family and time scores receive triple weight because they determine what Level 7 can claim. Scores do not override licence or access conditions.

| Rank | Dataset | Licence | Family | Time | Features | Size | Labels | Access | Weighted / 22 |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | KronoDroid real device | 1 | 2 | 2 | 2 | 2 | 2 | 2 | 21 |
| 2 | CCCS-CIC-AndMal | 2 | 1 | 0 | 1 | 2 | 2 | 1 | 11 |
| 3 | Drebin | 0 | 2 | 0 | 1 | 2 | 2 | 0 | 11 |
| 4 | MH-1M | 0 | 0 | 1 | 1 | 2 | 2 | 2 | 10 |
| 5 | NATICUSdroid | 2 | 0 | 0 | 2 | 2 | 1 | 2 | 9 |
| 6 | TUNADROMD | 2 | 0 | 0 | 2 | 0 | 1 | 2 | 7 |
| 7 | CICMalDroid | 1 | 0 | 0 | 1 | 1 | 1 | 1 | 5 |

CCCS ranks above Drebin on the tie because its category labels have a defined project mapping and its data redistribution terms are explicit. Neither warrants the second slot today. MH-1M offers more recent apps but lacks a verified compact, licensed feature-only path for this machine. NATICUSdroid has the simplest additional permission schema but poorly serves the two split objectives. Use the existing permission-only model as the baseline and preregister a permission-only comparator on the **same KronoDroid partitions** for a fair Level 5 comparison. [Plan §§5, 8][PLAN] · [baseline][V1]

**Approve only KronoDroid real-device v1 for local academic research**, subject to the owner accepting the authors’ research-purpose statement and paper citation. Approve the two feature archives below together, the pinned repository revision `c6ec342167bc449967a802824d068900ac8120c5`, and the exact future URLs. Commercial deployment and public redistribution of a trained model remain unresolved. If those rights are required, defer shipping pending explicit terms. [Maintainer’s terms][K] · [directory][KF] · [history][KH]

| Future GET target (literal, unrequested) | Expected CSV member (verify later) | Published archive size |
|---|---|---:|
| `https://raw.githubusercontent.com/aleguma/kronodroid/c6ec342167bc449967a802824d068900ac8120c5/real_device/real_malware_v1.zip` | `real_malware_v1.csv` | 7.93 MB [GitHub file metadata][KM] |
| `https://raw.githubusercontent.com/aleguma/kronodroid/c6ec342167bc449967a802824d068900ac8120c5/real_device/real_legitimate_v1.zip` | `real_legitimate_v1.csv` | 5.58 MB [GitHub file metadata][KB] |

The URLs are constructed from the recorded commit and published paths. The displayed sizes are rounded. Byte counts, archive layout, file digests, transfer availability at the pin and public CSV headers remain unverified. The reproduction names both CSVs and describes 484 fields per app, further reason to distinguish release columns from the paper’s 489-field inventory. [Reproduction][KR] · [paper][KP]

For a later approved fetch, record the decision in `data/sources.yaml`, then extend the **exact URL** allowlist and the bounded feature-only helper for these two targets. The existing helper permits only the UCI 813 archive and cannot fetch either file today. Validate member type, exact path and bounded expanded size before reading a CSV. Reject unexpected members, record hashes and reconcile both schemas, hard labels, family counts and timestamp availability before freezing splits. The existing source registry has no TUNADROMD entry under that name. Its approval and hash are documented in the frozen report and helper instead. [Plan rule 3][PLAN] · [helper][FETCH] · [network guard][NET] · [registry][REG] · [frozen report][V1]

## Sources and URL access record

All external source identifiers below resolve to the cited page or paper. This list covers explicitly opened research pages and documents, including repeat reads counted once, plus indexed sources used without opening their payloads. Search result listings are discovery metadata. No data archive, CSV, ARFF, ZIP or APK payload was requested or downloaded. GitHub **blob** URLs ending in .zip returned HTML file descriptions only. Papers were read in the web reader. No file was saved from the web, no form submitted, no account created and no paid service used.

| Source | URL |
|---|---|
| T · UCI 813 | [TUNADROMD][T] |
| T2 · companion metadata only | [UCI 855][T2] |
| Borah et al., publisher record | [IEEE](https://ieeexplore.ieee.org/document/9312053) |
| N · UCI 722 | [NATICUSdroid][N] |
| NP · authors’ dataset construction and sample counts | [NDSS poster][NP] |
| NT · cross-domain evaluation | [Islam preprint][NT] |
| CC · attribution, adaptations and commercial use | [Creative Commons deed][CC] |
| K · project README and licence statement | [KronoDroid][K] |
| KP · original paper in author's thesis, including feature definitions and hard labels | [TalTech repository][KP] |
| Original publisher record (also returned via search index) | [Computers & Security](https://www.sciencedirect.com/science/article/pii/S0167404821002236) |
| KT · follow-up on timestamp choice (indexed publisher text) | [Time study][KT] |
| KE · empirical category extension | [Waheed et al.][KE] |
| KF, KH · repository metadata | [directory][KF] · [commit history][KH] · [issue index](https://github.com/aleguma/kronodroid/issues) |
| KM, KB · HTML file descriptions | [malware archive metadata][KM] · [benign archive metadata][KB] |
| KR · independent table inventory | [reproduction README][KR] |
| M, MF · CICMalDroid release and access | [UNB][M] · [CIC form][MF] |
| MI · independent report of the static matrix filename and label issue | [file inventory][MI] |
| Further CICMalDroid category study | [Cybersecurity](https://link.springer.com/article/10.1186/s42400-023-00139-y) |
| A, AF · CCCS release, family tables and access | [UNB][A] · [CIC form][AF] |
| AE, AI · authors’ extractor and release issue | [repository][AE] · [issue 10][AI] |
| AS · empirical static-shard inventory | [institutional paper copy][AS] |
| CCCS papers linked by UNB | [DIDroid](https://dl.acm.org/doi/10.1145/3442520.3442522) · [EntropLyzer](https://ieeexplore.ieee.org/document/9452002) |
| D, DP · Drebin project policy and original paper | [project][D] · [NDSS][DP] |
| DR, DV · reproduction and published vector organization | [reproduction][DR] · [vector study][DV] |
| DD, DC · empirical vector dimensions | [breakdown][DD] · [publisher version](https://www.mdpi.com/1424-8220/19/4/974) · [independent count][DC] |
| H, HP · MH-1M project, paper and institutional deposit | [repository][H] · [paper][HP] · [publisher landing page](https://www.nature.com/articles/s41597-025-06469-5) · [Dataverse](https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/LLHEGN) |
| Further Drebin comparison, access limited | [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC12818673/) · [publisher DOI](https://doi.org/10.1371/journal.pone.0341013) |

Other metadata-page attempts returned no usable content. These are included for the request ledger, not as evidence for an access or licence claim.

- MH-1M metadata attempts: `https://doi.org/10.6084/m9.figshare.28355897.v1`, `https://figshare.com/articles/dataset/_b_MH-1M_Dataset_b_/28355897`, the same URL with `/1`, `https://api.figshare.com/v2/articles/28355897`, `https://api.figshare.com/v2/articles/28355897/versions/1`, `https://api.datacite.org/dois/10.6084/m9.figshare.28355897.v1`, `https://commons.datacite.org/doi.org/10.6084/m9.figshare.28355897.v1`.
- UCI metadata endpoints: `https://archive.ics.uci.edu/api/dataset?id=722`, `https://www.archive.ics.uci.edu/api/dataset?id=722`, `https://archive.ics.uci.edu/dataset/722/naticusdroid+android+permissions+dataset?page=1&itemsPerPage=100`.
- Repository metadata: `https://api.github.com/repos/aleguma/kronodroid`, `https://api.github.com/repos/aleguma/kronodroid/contents/real_device`, `https://api.github.com/repos/aleguma/kronodroid/git/trees/main?recursive=1`, `https://github.com/aleguma/kronodroid/commits/main/real_device`, `https://github.com/aleguma/kronodroid/tree/main/real_device/`, `https://github.com/aleguma/kronodroid/commit/c6ec342167bc449967a802824d068900ac8120c5`, `https://github.com/aleguma/kronodroid/tree/c6ec342167bc449967a802824d068900ac8120c5/real_device`.
- Repository-directory mirrors: `https://cdn.jsdelivr.net/gh/aleguma/kronodroid@main/real_device/`, `https://data.jsdelivr.com/v1/package/gh/aleguma/kronodroid@main`.
- CIC directory alternatives: `https://cicresearch.ca/CICDataset/CICMalDroid2020/`, `https://cicresearch.ca/CICDataset/CCCS-CIC-AndMal-2020/`.
- Drebin legacy project pages: `https://www.sec.tu-bs.de/~danarp/drebin/`, `https://www.sec.cs.tu-bs.de/~danarp/drebin/`, `https://www.sec.cs.tu-bs.de/~danarp/drebin/download.html`, `https://drebin.mlsec.org/download.html`.

[T]: https://archive.ics.uci.edu/dataset/813/tunadromd
[T2]: https://archive.ics.uci.edu/dataset/855/tuandromd%2B%28tezpur%2Buniver-
[N]: https://archive.ics.uci.edu/dataset/722/naticusdroid+android+permissions+dataset
[NP]: https://www.ndss-symposium.org/wp-content/uploads/NDSS2021posters_paper_12.pdf
[CC]: https://creativecommons.org/licenses/by/4.0/
[NT]: https://arxiv.org/abs/2605.09028
[K]: https://github.com/aleguma/kronodroid
[KP]: https://digikogu.taltech.ee/et/Download/0eb643a9-2093-4b79-b7d0-02218a61ff63
[KT]: https://www.sciencedirect.com/science/article/abs/pii/S0167404822002292
[KE]: https://onlinelibrary.wiley.com/doi/10.1155/2024/7382302
[KR]: https://github.com/SimonXX/MachineLearningForMalwareDetection
[KF]: https://github.com/aleguma/kronodroid/tree/main/real_device
[KH]: https://github.com/aleguma/kronodroid/commits/main/
[KM]: https://github.com/aleguma/kronodroid/blob/main/real_device/real_malware_v1.zip
[KB]: https://github.com/aleguma/kronodroid/blob/main/real_device/real_legitimate_v1.zip
[M]: https://www.unb.ca/cic/datasets/maldroid-2020.html
[MF]: https://cicresearch.ca/CICDataset/MalDroid-2020/
[MI]: https://github.com/Jaideepshetti05/Capstone-project-/blob/main/reports/dataset_audit_report.md
[A]: https://www.unb.ca/cic/datasets/andmal2020.html
[AF]: https://cicresearch.ca//CICDataset/CICAndMal2020/
[AE]: https://github.com/ahlashkari/AndroidAppLyzer
[AI]: https://github.com/ahlashkari/AndroidAppLyzer/issues/10
[AS]: https://cris.fbk.eu/bitstream/11582/356627/1/TSP_CMC_57648%20%285%29.pdf
[D]: https://drebin.mlsec.org/
[DP]: https://www.ndss-symposium.org/wp-content/uploads/2017/09/11_3_1.pdf
[DR]: https://link.springer.com/article/10.1007/s10664-021-09955-7
[DV]: https://pdfs.semanticscholar.org/92ae/bb5d16ede8bfa0cfb6e5a92128612863d6fb.pdf
[DD]: https://pmc.ncbi.nlm.nih.gov/articles/PMC6413143/
[DC]: https://www.cs.columbia.edu/~junfeng/papers/deepxplore-sosp17.pdf
[V1]: apk_classifier_v1.md
[PLAN]: ../docs/plans/apk_levels.md
[P]: ../src/shield/apps/apk_format.py
[DX]: ../src/shield/apps/dex_strings.py
[MS]: ../src/shield/apps/manifest_signals.py
[BS]: ../src/shield/apps/behaviour_signals.py
[GS]: ../src/shield/apps/gambling_content.py
[TRAIN]: ../scripts/train_apk_classifier.py
[FETCH]: ../scripts/fetch_apk_features.py
[NET]: ../src/shield/core/net.py
[REG]: ../data/sources.yaml
[H]: https://github.com/Malware-Hunter/MH-1M
[HP]: https://www.nature.com/articles/s41597-025-06469-5.pdf
