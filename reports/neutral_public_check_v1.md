# Neutral public SMS check v1

## Frozen before scoring

- Input: `reports/neutral_mendeley_slice_v1.csv`
- SHA-256: `dbdba8a407941ce8c57fc71f2a9e7e1d1b93a01b069296050f1c3216bf79f9a7`
- Frozen at: 2026-11-14T02:24:58+05:30 (Asia/Kolkata)
- Source code revision: `3c5f5a0f23219a77615cfd5585f6b7e91e1901fa`
- 274 rows in source-file order: 271 ham and 3 smishing. The CSV retains the original public-source text for offline scoring, with local owner-only permissions. The report uses separate display masking.
- Reconstructed from `Dataset_5971.csv` (SHA-256 `649844f1c62a6b27e145eaf17a65f7010c56c390e11a794ea8329993a05ba71e`). Kept `ham` and `smishing` labels after excluding matches to all three splits of the shipped corpus, the investment probe, demo examples and public pilot inputs. Applied the audit's project text preprocessing, then exact character 5-gram Jaccard ≥ 0.70 in either raw or normalized view. No protected data was used.
- Grouping: connected components under that same near-duplicate rule within the frozen slice. There are 266 ham groups (261 singletons and five pairs) and three singleton smishing groups. A ham group counts as flagged if any member reaches Suspicious or Likely scam.
- Planned metrics: ham false alarms at Suspicious or Likely scam per message and per template group, with two-sided 95% Wilson intervals. All rows stay in their denominators, including Can't judge. Smishing outcomes are reported individually.
- Planned scoring: one pass through the shipped offline SMS API handler with no sender, live checks disabled and no link expansion. Local URL rules and lists remain active.

## Run and verification

The shipped FastAPI application was started in-process and received one `POST /api/check` per frozen row with `kind=message`, no sender, `live=false` and an empty expansion list. No HTTP socket was used. Live checks, external networking and access to the protected dataset were blocked. The shipped local link snapshots were active.
MuRIL ran on `cpu` with the bundle cutoffs 0.103 and 0.436. Report model identifiers: `text: muril fc3bdaf1`, `url: hgb-host a8f6d9cc`, `gambling_lookup: 2026-10-09`.
The CSV hash and the 274 / 271 / 3 counts were verified before scoring and again for this report. All 274 API calls returned a verdict, with no repeats.
The unchanged `tests/test_demo.py` exited 0 on the shipped MuRIL head. All 14 locked verdicts and the PIN-rule checks matched, including the documented delivery-message false alarm.

### Local input fingerprints

| File | SHA-256 |
|---|---|
| `data/final/gambling_domains.tsv` | `9dc107b0148b2b2bcc5cc999089c8053655a990a44911a6887214f429c192996` |
| `data/final/gambling_india.json` | `3284d3aa10b55d56a1bd4d63451cb601af00d5ff63c2a85e7360b15501b91dd8` |
| `data/final/gambling_platform_hosts.tsv` | `e2fcb6b591a39d62c279b0c50bb1cad7c23576056be6a70a49cf129e70214a18` |
| `data/final/linklists/ip2asn-v4.tsv.gz` | `b881d19d4918552e5dca17ec0ee327d4b3873d629799063b575efb002c6dcd90` |
| `data/final/linklists/manifest.json` | `4bc445ea21b535fea88b1f0ef2c853550afea7e06ac1e9fff2a430e4f9129530` |
| `data/final/linklists/openphish.txt` | `8fadb80ff4c8dfa3d27b12be8deaa02dc9e278662345476d49742972e1ffb157` |
| `data/final/linklists/rdap_dns.json` | `2789f2f92f7ba785e0d3cd4cdcc70709e0ded1d331619e6784317c8bf2bc72b6` |
| `data/final/linklists/tranco_top1m.csv` | `cfff1814ad250e3c073415ef65082578e8e849324c4f77d28a067de2ed56d549` |
| `data/final/linklists/url_shorteners.txt` | `09a674b4fcf37d5e0c15f767451205114e60fafe0ce3e70660e190cb9a878b78` |
| `data/final/linklists/urlhaus_recent.csv` | `36e76efc04909b6830e8b5874cead1f3a9f55ccc023071f7bec8e859aab40e52` |
| `models/finetune/muril_len128_20261021T135255Z/shield_meta.json` | `b3fc51aeabda9d76c03894d4c866a2215b503de0c97e1073a1b3e4c15d02586a` |
| `models/url_head.joblib` | `a8f6d9ccf7db2a23cc4b89c66733351d0672c4d526ce59af039a5e4c4fd1ae76` |

## Final verdicts

| Verdict | Ham (271) | Smishing (3) |
|---|---:|---:|
| Likely scam | 5 | 3 |
| Suspicious | 1 | 0 |
| No warning signs found | 257 | 0 |
| Can't judge | 8 | 0 |
| Promotional | 0 | 0 |

## Ham false alarms

| Unit | Flagged / total | Rate | 95% Wilson interval |
|---|---:|---:|---:|
| Message | 6/271 | 2.21% | 1.02%–4.75% |
| Template group | 6/266 | 2.26% | 1.04%–4.83% |

A flag is Suspicious or Likely scam. A template group is flagged if any member is flagged. The message interval treats rows as independent, so use the group interval to account for the five observed pairs.

### The five paired ham groups

| Group | CSV records and final verdicts |
|---|---|
| T012 | 12 (No warning signs found); 235 (No warning signs found) |
| T126 | 126 (No warning signs found); 164 (No warning signs found) |
| T161 | 161 (No warning signs found); 174 (No warning signs found) |
| T177 | 179 (No warning signs found); 215 (No warning signs found) |
| T207 | 209 (No warning signs found); 255 (No warning signs found) |

## Every flagged ham message

Record numbers are 1-based and exclude the CSV header. Display text uses separate masking for names and numbers and replaces links with a placeholder.

| CSV record | Template group | Masked text | Verdict | Top reasons |
|---:|---|---|---|---|
| 9 | T009 | Your account has been refilled successfully by INR 100.00; . Your KeralaCircle prepaid account balance is Rs.101.00 ; . Your Transaction ID is KR 3567 . | Suspicious | Asks for money or payment details / The wording is somewhat similar to known scam messages |
| 15 | T015 | You have registered &lt;NAME&gt; as Payee. Log in at &lt;URL&gt; and enter URN to confirm. Beware of frauds. | Likely scam | The wording is very similar to known scam messages |
| 128 | T128 | who is the murderer, coz the man was murdered on 26th January.. As public holiday ï¿½ | Likely scam | The wording is very similar to known scam messages |
| 178 | T176 | It's Ã© only $140 ard...Ã rest all ard $180 at least...Which is Ã© price 4 Ã© 2 bedrm ($900) | Likely scam | The wording is very similar to known scam messages |
| 191 | T189 | what you plan to do on Valentines day on 14 feb | Likely scam | The wording is very similar to known scam messages |
| 264 | T259 | wiskey Brandy Rum Gin Beer Vodka Scotch Shampain Wineï¿½choose | Likely scam | The wording is very similar to known scam messages |

## The three smishing rows

| CSV record | Template group | Masked text | Verdict | Top reasons |
|---:|---|---|---|---|
| 17 | T017 | Your tax refund of ï¿½349.14 is ready to be claimed. To access your refund, follow the steps required. &lt;URL&gt; | Likely scam | Asks for money or payment details / The wording is very similar to known scam messages |
| 105 | T105 | Win a Â£1000 cash prize or a prize worth Â£5000 | Likely scam | The wording is very similar to known scam messages |
| 148 | T148 | To cancel this order you should visit &lt;URL&gt; review your details. if you need additional help, contact Apple Support. | Likely scam | Claims to be from a bank, government body or company / The wording is very similar to known scam messages |

## Interpretation

This measures offline false alarms on the audited, filtered Mendeley ham subset after removing matches to the known development material. The group result gives each detected template one vote. The slice is mostly Latin-script, heavily filtered and drawn from a single source, so its intervals describe sampling uncertainty under the stated counting assumptions and do not address dataset bias, missed overlaps or unknown MuRIL pretraining exposure. It does not establish false-alarm rates on current Indian SMS or on the live link-checking path. The three smishing outcomes are individual observations.
