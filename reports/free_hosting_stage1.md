# Scam pages on free hosting, stage 1: measure and plan (26 December 2026)

Report only. The app was not changed, nothing was trained and no network call was made.

## In plain English

**The problem.** Services such as vercel.app and pages.dev let anyone publish a page in minutes, free of charge. Students and small businesses use them, and so do scammers. The address shows the service, not the person behind the page. For most of these links the app says "Can't judge".

**How often that happens.** With the blocklists switched off, the app says "Can't judge" for 104 of the 129 free-hosted scam links in the 26 December phishing feed, and for 127 of the 140 in the 5 October feed. The blocklists must be off for this test because the December feed is the app's own blocklist: with it on, all 129 are caught, which proves nothing.

**Why blocklists alone do not solve it.** These pages live for days. Of the 115 scam names in the December feed, 1 was also in the October feed.

**What the scam names look like.** Most do not name a bank or brand. In December, 5 of the 96 names the app could not judge contain a brand or a misspelled one. The rest are random letters, or invented words produced in bulk. Good pages also have invented names, because people name pages after themselves and their projects. A name alone does not separate the two groups.

**What was tried.**

- A longer brand list with misspellings catches 5 of the 96 December names. That is too few to matter.
- Flagging random-looking names catches 18 of the 96, but wrongly flags about 4 in every 100 good pages.
- Switching on the existing URL model catches 83 of the 96, but it flags all 49 good vercel.app names and 584 of 587 good netlify.app names. It has learned the platform, not the scam.
- Matching the naming patterns seen in October catches 13 of the 96 and no good page. The patterns are already fading, and a scammer changes them at no cost.

**No name rule is good enough.** None reaches the draft target of 25 in 100 without accusing honest people.

**What the user sees today is not useful.** For a lone free-hosted link the page says "There isn't enough here to judge." and advises "Paste the whole message, including any link." It never says to keep passwords and OTPs off the page.

**Recommendation.**

1. **Clearer wording (option E).** Keep "Can't judge", say why, and tell the user what not to type into the page. It accuses nobody and works on every free-hosted link, though honest pages will carry the same caution. Confidence: high that it is safe and better than today. Its effect on users cannot be measured here.
2. **Google Safe Browsing (option A), only after a test with a real key.** It judges the page itself, not its name. The code exists but has never met the real service, and this review found several doubts about how it reads the reply. Confidence: medium that it is the right signal, low on how much it will catch.

**What is missing.** There are almost no good pages.dev and vercel.app names on this computer (1 and 49). Any future name rule needs at least 150 good names from each before its harm can be judged.

---

## 1. Facts 1 to 6

| # | Result | Where |
|---|---|---|
| 1 | Confirmed. On free hosting only the part before the platform name is checked, against a short brand list and a scam-word list. The path is not read, and the URL model is not asked. The gambling and piracy lookups still run. | `src/shield/links/platforms.py:120-128`, `src/shield/core/router.py:164` |
| 2 | Confirmed. Links on USER_CONTENT platforms go to the URL model. Eight platforms were moved there by C3 (the set holds nine because backblazeb2.com was already user content), which recovered 8 scams. | `src/shield/links/platforms.py:56,88`, `reports/eval_live_links.md` |
| 3 | Confirmed. The good free-hosted rows are blogspot.com, wordpress.com and weebly.com, with a handful elsewhere and none on vercel.app, pages.dev or netlify.app. | `data/final/urls.csv` without TEST, `BUGS.md:57` |
| 4 | Confirmed. A platform link gets only the Safe Browsing check, and that is skipped without `SAFE_BROWSING_KEY`. It has never been tried on the real service. | `src/shield/links/live.py:224-229`, `BUGS.md:38` |
| 5 | Confirmed. Only host-level expressions with the path "/" are sent. | `src/shield/links/live.py:151-161` |
| 6 | **Wrong for free hosting.** The lookalike check returns nothing for FREE_HOSTING hosts. It reads the owner's part only on USER_CONTENT platforms. So `hdfc-offers.pages.dev` gets "Can't judge". | `src/shield/links/lookalike.py:124-126` |

The "124 of 275" figure is confirmed: 124 October links are flagged by the URL model and still get "Can't judge". The December "25 of 129 raised by name" is confirmed. Of the 129, 33 have a path; 32 of those are among the 104 that get "Can't judge".

**Two further findings, not fixed**

- **A trailing dot skips the free-hosting rule.** `calm-otter.pages.dev./` is scored by the URL model instead of the platform rule, so the same page gets a different answer. This is not in `BUGS.md`.
- **An address alone can already reach Likely scam on user-content platforms.** The made-up `hdfc-offers.edgeone.dev` gets Likely scam from the lookalike check plus the URL model. This matters for limit F4.

## 2. Baseline

"Raised" means Suspicious or higher. Brackets give the 95% Wilson interval. "Names" counts each host once. The model column shows links the URL model would flag if asked.

| Source | Group | Rows (names) | URL model flags | On a blocklist | Raised, lists ON | Raised, lists OFF | Can't judge, OFF | No warning signs, OFF |
|---|---|---|---|---|---|---|---|---|
| OpenPhish 5 Oct | FREE_HOSTING | 140 (121) | 136 | 2 | 13 of 140 (9.3%, 5.5 to 15.2) | 13 of 140 (9.3%, 5.5 to 15.2) | 127 | 0 |
| OpenPhish 5 Oct | USER_CONTENT | 3 (3) | 3 | 0 | 3 of 3 (100.0%, 43.8 to 100.0) | 3 of 3 (100.0%, 43.8 to 100.0) | 0 | 0 |
| OpenPhish 5 Oct | shortener | 4 (3) | 0 | 0 | 0 of 4 (0.0%, 0.0 to 49.0) | 0 of 4 (0.0%, 0.0 to 49.0) | 4 | 0 |
| OpenPhish 5 Oct | neither | 128 (103) | 49 | 1 | 66 of 128 (51.6%, 43.0 to 60.0) | 66 of 128 (51.6%, 43.0 to 60.0) | 0 | 62 |
| ealvaradob phishing | FREE_HOSTING | 1,392 (1,383) | 834 | 0 | 62 of 1,392 (4.5%, 3.5 to 5.7) | 62 of 1,392 (4.5%, 3.5 to 5.7) | 1,330 | 0 |
| ealvaradob phishing | USER_CONTENT | 62 (28) | 16 | 2 | 18 of 62 (29.0%, 19.2 to 41.3) | 16 of 62 (25.8%, 16.6 to 37.9) | 0 | 46 |
| ealvaradob phishing | shortener | 153 (40) | 4 | 0 | 0 of 153 (0.0%, 0.0 to 2.4) | 0 of 153 (0.0%, 0.0 to 2.4) | 153 | 0 |
| ealvaradob phishing | neither | 15,977 (14,841) | 8,835 | 0 | 8,580 of 15,977 (53.7%, 52.9 to 54.5) | 8,580 of 15,977 (53.7%, 52.9 to 54.5) | 0 | 7,308 |
| OpenPhish 26 Dec | FREE_HOSTING | 129 (115) | 114 | 129 | 129 of 129 (100.0%, 97.1 to 100.0) | 25 of 129 (19.4%, 13.5 to 27.0) | 104 | 0 |
| OpenPhish 26 Dec | USER_CONTENT | 1 (1) | 1 | 1 | 1 of 1 (100.0%, 20.7 to 100.0) | 1 of 1 (100.0%, 20.7 to 100.0) | 0 | 0 |
| OpenPhish 26 Dec | shortener | 2 (1) | 0 | 2 | 2 of 2 (100.0%, 34.2 to 100.0) | 0 of 2 (0.0%, 0.0 to 65.8) | 2 | 0 |
| OpenPhish 26 Dec | neither | 165 (135) | 90 | 165 | 165 of 165 (100.0%, 97.7 to 100.0) | 106 of 165 (64.2%, 56.7 to 71.2) | 0 | 59 |
| OpenPhish 22 Oct (sample) | FREE_HOSTING | 17 (17) | 12 | 0 | 0 of 17 (0.0%, 0.0 to 18.4) | 0 of 17 (0.0%, 0.0 to 18.4) | 17 | 0 |
| OpenPhish 22 Oct (sample) | USER_CONTENT | 9 (9) | 9 | 0 | 9 of 9 (100.0%, 70.1 to 100.0) | 9 of 9 (100.0%, 70.1 to 100.0) | 0 | 0 |
| OpenPhish 22 Oct (sample) | shortener | 3 (3) | 0 | 0 | 0 of 3 (0.0%, 0.0 to 56.2) | 0 of 3 (0.0%, 0.0 to 56.2) | 3 | 0 |
| OpenPhish 22 Oct (sample) | neither | 65 (65) | 44 | 2 | 48 of 65 (73.8%, 62.0 to 83.0) | 48 of 65 (73.8%, 62.0 to 83.0) | 0 | 17 |
| PhiUSIIL phishing 2022-23 | FREE_HOSTING | 22,797 (21,504) | 20,315 | 0 | 1,735 of 22,797 (7.6%, 7.3 to 8.0) | 1,735 of 22,797 (7.6%, 7.3 to 8.0) | 21,062 | 0 |
| ealvaradob good | FREE_HOSTING | 524 (511) | 100 | 0 | 2 of 524 (0.4%, 0.1 to 1.4) | 2 of 524 (0.4%, 0.1 to 1.4) | 522 | 0 |
| ealvaradob good | USER_CONTENT | 1,179 (27) | 1 | 0 | 1 of 1,179 (0.1%, 0.0 to 0.5) | 1 of 1,179 (0.1%, 0.0 to 0.5) | 0 | 1,178 |
| ealvaradob good | shortener | 4 (4) | 0 | 0 | 0 of 4 (0.0%, 0.0 to 49.0) | 0 of 4 (0.0%, 0.0 to 49.0) | 4 | 0 |
| ealvaradob good | neither | 17,835 (11,114) | 561 | 0 | 484 of 17,835 (2.7%, 2.5 to 3.0) | 484 of 17,835 (2.7%, 2.5 to 3.0) | 0 | 17,329 |
| Tranco sample 22 Oct | shortener | 1 (1) | 0 | 0 | 0 of 1 (0.0%, 0.0 to 79.3) | 0 of 1 (0.0%, 0.0 to 79.3) | 1 | 0 |
| Tranco sample 22 Oct | neither | 187 (187) | 14 | 0 | 13 of 187 (7.0%, 4.1 to 11.5) | 13 of 187 (7.0%, 4.1 to 11.5) | 0 | 174 |
| Play developers 2021 | FREE_HOSTING | 71,763 (71,763) | 25,407 | 0 | 592 of 71,763 (0.8%, 0.8 to 0.9) | 592 of 71,763 (0.8%, 0.8 to 0.9) | 71,163 | 8 |

"Neither" is outside this stage; it is here so the rows add up. The 89 bad and 22 good "neither" rows that are in no column were not read as a link, except one bad row where the check returned an error.

### Today's rule on each platform (names, blocklists off)

| Platform | Scam, 5 Oct | Scam, 26 Dec | Good, ealvaradob | Good, Play 2021 |
|---|---|---|---|---|
| pages.dev | 0 of 43 (0.0%, 0.0 to 8.2) | 3 of 70 (4.3%, 1.5 to 11.9) | none | 0 of 1 (0.0%, 0.0 to 79.3) |
| vercel.app | 1 of 34 (2.9%, 0.5 to 14.9) | 10 of 13 (76.9%, 49.7 to 91.8) | none | 0 of 49 (0.0%, 0.0 to 7.3) |
| blogspot.com | 5 of 12 (41.7%, 19.3 to 68.0) | 5 of 9 (55.6%, 26.7 to 81.1) | 2 of 392 (0.5%, 0.1 to 1.8) | 391 of 38,000 (1.0%, 0.9 to 1.1) |
| github.io | none | 0 of 13 (0.0%, 0.0 to 22.8) | none | 19 of 7,333 (0.3%, 0.2 to 0.4) |
| netlify.app | 0 of 10 (0.0%, 0.0 to 27.8) | none | none | 3 of 587 (0.5%, 0.2 to 1.5) |
| workers.dev | 0 of 2 (0.0%, 0.0 to 65.8) | 0 of 4 (0.0%, 0.0 to 49.0) | none | 0 of 2 (0.0%, 0.0 to 65.8) |
| replit.app | 0 of 7 (0.0%, 0.0 to 35.4) | none | none | none |
| web.app | none | none | none | 53 of 3,910 (1.4%, 1.0 to 1.8) |
| wordpress.com | none | none | 0 of 95 (0.0%, 0.0 to 3.9) | 32 of 4,876 (0.7%, 0.5 to 0.9) |
| weebly.com | 2 of 2 (100.0%, 34.2 to 100.0) | none | 0 of 16 (0.0%, 0.0 to 19.4) | 7 of 1,466 (0.5%, 0.2 to 1.0) |

A same-platform comparison is possible for blogspot.com, and roughly for github.io (13 December scams) and netlify.app (10 October scams). It is not possible for pages.dev, which has the most December scams and 1 good name.

### Hosting platforms the app does not know

Names / links / links raised today with blocklists off. 95 suffixes were found over all sources; those in an OpenPhish feed, plus myddns.me, are shown.

| Suffix | 5 Oct | 26 Dec | ealvaradob phishing |
|---|---|---|---|
| wasmer.app | 6 / 6 / 6 | 2 / 2 / 2 | 0 |
| cpanel.site | 1 / 1 / 1 | 3 / 4 / 4 | 0 |
| webadorsite.com | 3 / 3 / 3 | 0 | 0 |
| kozow.com | 3 / 3 / 0 | 0 | 0 |
| camdvr.org | 3 / 3 / 0 | 0 | 0 |
| ooguy.com | 2 / 2 / 0 | 0 | 0 |
| accesscam.org | 2 / 2 / 0 | 0 | 1 / 1 / 1 |
| cloud-ip.cc | 1 / 2 / 2 | 0 | 0 |
| global.ssl.fastly.net | 1 / 1 / 0 | 0 | 0 |
| on-forge.com | 1 / 1 / 1 | 0 | 0 |
| freeddns.org | 1 / 1 / 0 | 0 | 0 |
| ddnsgeek.com | 1 / 1 / 0 | 0 | 0 |
| webredirect.org | 1 / 1 / 0 | 0 | 1 / 1 / 1 |
| theworkpc.com | 1 / 1 / 0 | 0 | 1 / 1 / 1 |
| ddnsfree.com | 1 / 1 / 0 | 0 | 0 |
| giize.com | 1 / 1 / 0 | 0 | 0 |
| loseyourip.com | 1 / 1 / 0 | 0 | 0 |
| cprapid.com | 0 | 1 / 1 / 1 | 0 |
| framer.app | 0 | 1 / 1 / 1 | 0 |
| myddns.me | 0 | 0 | 1 / 1 / 1 |

- wasmer.app is the clearest omission, with 8 names over the two feeds, all already raised by the URL model.
- myddns.me appears only in the older ealvaradob set (1 name).
- Several dynamic-DNS suffixes (kozow.com, camdvr.org, ooguy.com and others) hold October names that get "No warning signs", which is worse than "Can't judge".
- If added, they belong in USER_CONTENT. In FREE_HOSTING, the names raised today would drop to "Can't judge". This was not measured on good pages.

## 3. What a user sees today

For a made-up lone link, `milkyfloors.vercel.app`:

| Part | Text |
|---|---|
| Label | Can't judge |
| Headline | There isn't enough here to judge. |
| Reason | Free hosting: the domain says nothing about this site |
| Advice 1 | Paste the whole message, including any link. |
| Advice 2 | If you're unsure, verify with the sender through an official channel. |
| Facts | Not on OpenPhish or URLhaus. On vercel.app, where anyone can publish. |

This is not a useful warning. The headline sounds like a fault in the input, the first advice does not fit a link checked alone, and nothing says to keep credentials off the page.

## 4. Shapes of names (names not raised today)

| Shape | OpenPhish 5 Oct | OpenPhish 22 Oct (sample) | OpenPhish 26 Dec | ealvaradob phishing | PhiUSIIL phishing 2022-23 | ealvaradob good | Play developers 2021 |
|---|---|---|---|---|---|---|---|
| brand or misspelled brand | 12 (10.7%) | 3 (17.6%) | 5 (5.2%) | 16 (1.2%) | 1,008 (5.1%) | 0 (0.0%) | 148 (0.2%) |
| random letters | 29 (25.9%) | 4 (23.5%) | 18 (18.8%) | 419 (31.7%) | 5,760 (28.9%) | 20 (3.9%) | 3,046 (4.3%) |
| ordinary words plus a code | 12 (10.7%) | 0 (0.0%) | 0 (0.0%) | 64 (4.8%) | 2,226 (11.2%) | 4 (0.8%) | 1,839 (2.6%) |
| ordinary words only | 6 (5.4%) | 0 (0.0%) | 3 (3.1%) | 82 (6.2%) | 524 (2.6%) | 22 (4.3%) | 1,416 (2.0%) |
| anything else (invented words, people, projects) | 53 (47.3%) | 10 (58.8%) | 70 (72.9%) | 740 (56.0%) | 10,408 (52.2%) | 463 (91.0%) | 64,722 (90.9%) |
| Total | 112 | 17 | 96 | 1,321 | 19,926 | 509 | 71,171 |

- The classifier was fixed before the December names were read, and was not changed afterwards.
- Read by hand, "anything else" in December is mostly bulk naming: 26 of the 70 are two or three invented words joined by hyphens, and 11 match a pattern already seen in October (2 more such names count as random letters).
- "Ordinary words plus a code" is what hosting services generate by default. It holds 12 October scams, no December scams and 1,839 good names, so it must not count against anyone.
- 8 of the 115 December names or paths contain "clone", such as a streaming-service clone. Some may be student practice projects that the feed listed. That cannot be checked without opening them.

## 5. Options measured

Bad columns: names newly raised, out of the names that get "Can't judge" today. Good columns: names newly raised, out of all good names.

| Rule | OpenPhish 5 Oct | OpenPhish 22 Oct (sample) | OpenPhish 26 Dec | ealvaradob phishing | PhiUSIIL phishing 2022-23 | ealvaradob good | Play developers 2021 |
|---|---|---|---|---|---|---|---|
| C1 Indian brands already in the repo | 0 of 112 (0.0%, 0.0 to 3.3) | 0 of 17 (0.0%, 0.0 to 18.4) | 0 of 96 (0.0%, 0.0 to 3.8) | 0 of 1,321 (0.0%, 0.0 to 0.3) | 39 of 19,926 (0.2%, 0.1 to 0.3) | 0 of 511 (0.0%, 0.0 to 0.7) | 27 of 71,763 (0.0%, 0.0 to 0.1) |
| C2 = C1 + misspellings | 0 of 112 (0.0%, 0.0 to 3.3) | 0 of 17 (0.0%, 0.0 to 18.4) | 0 of 96 (0.0%, 0.0 to 3.8) | 1 of 1,321 (0.1%, 0.0 to 0.4) | 58 of 19,926 (0.3%, 0.2 to 0.4) | 0 of 511 (0.0%, 0.0 to 0.7) | 42 of 71,763 (0.1%, 0.0 to 0.1) |
| C3 path: brand or scam word | 2 of 112 (1.8%, 0.5 to 6.3) | 0 of 17 (0.0%, 0.0 to 18.4) | 3 of 96 (3.1%, 1.1 to 8.8) | 12 of 1,321 (0.9%, 0.5 to 1.6) | 267 of 19,926 (1.3%, 1.2 to 1.5) | 3 of 511 (0.6%, 0.2 to 1.7) | 608 of 71,763 (0.8%, 0.8 to 0.9) |
| C3b path: sign-in word only | 2 of 112 (1.8%, 0.5 to 6.3) | 0 of 17 (0.0%, 0.0 to 18.4) | 1 of 96 (1.0%, 0.2 to 5.7) | 11 of 1,321 (0.8%, 0.5 to 1.5) | 109 of 19,926 (0.5%, 0.5 to 0.7) | 1 of 511 (0.2%, 0.0 to 1.1) | 47 of 71,763 (0.1%, 0.0 to 0.1) |
| C4 = C1 + wide brand list | 12 of 112 (10.7%, 6.2 to 17.8) | 2 of 17 (11.8%, 3.3 to 34.3) | 3 of 96 (3.1%, 1.1 to 8.8) | 14 of 1,321 (1.1%, 0.6 to 1.8) | 827 of 19,926 (4.2%, 3.9 to 4.4) | 0 of 511 (0.0%, 0.0 to 0.7) | 124 of 71,763 (0.2%, 0.1 to 0.2) |
| C5 = C4 + misspellings | 12 of 112 (10.7%, 6.2 to 17.8) | 3 of 17 (17.6%, 6.2 to 41.0) | 5 of 96 (5.2%, 2.2 to 11.6) | 16 of 1,321 (1.2%, 0.7 to 2.0) | 1,008 of 19,926 (5.1%, 4.8 to 5.4) | 0 of 511 (0.0%, 0.0 to 0.7) | 148 of 71,763 (0.2%, 0.2 to 0.2) |
| X4 October campaign templates | 29 of 112 (25.9%, 18.7 to 34.7) | 1 of 17 (5.9%, 1.0 to 27.0) | 13 of 96 (13.5%, 8.1 to 21.8) | 0 of 1,321 (0.0%, 0.0 to 0.3) | 0 of 19,926 (0.0%, 0.0 to 0.0) | 0 of 511 (0.0%, 0.0 to 0.7) | 0 of 71,763 (0.0%, 0.0 to 0.0) |
| C5 + X4 | 41 of 112 (36.6%, 28.3 to 45.8) | 4 of 17 (23.5%, 9.6 to 47.3) | 18 of 96 (18.8%, 12.2 to 27.7) | 16 of 1,321 (1.2%, 0.7 to 2.0) | 1,008 of 19,926 (5.1%, 4.8 to 5.4) | 0 of 511 (0.0%, 0.0 to 0.7) | 148 of 71,763 (0.2%, 0.2 to 0.2) |
| X1 random-letter names | 29 of 112 (25.9%, 18.7 to 34.7) | 4 of 17 (23.5%, 9.6 to 47.3) | 18 of 96 (18.8%, 12.2 to 27.7) | 419 of 1,321 (31.7%, 29.3 to 34.3) | 5,760 of 19,926 (28.9%, 28.3 to 29.5) | 20 of 511 (3.9%, 2.5 to 6.0) | 3,046 of 71,763 (4.2%, 4.1 to 4.4) |
| X2 random or automatic names | 41 of 112 (36.6%, 28.3 to 45.8) | 4 of 17 (23.5%, 9.6 to 47.3) | 18 of 96 (18.8%, 12.2 to 27.7) | 483 of 1,321 (36.6%, 34.0 to 39.2) | 7,986 of 19,926 (40.1%, 39.4 to 40.8) | 24 of 511 (4.7%, 3.2 to 6.9) | 4,885 of 71,763 (6.8%, 6.6 to 7.0) |
| X3 the URL model, switched on | 110 of 112 (98.2%, 93.7 to 99.5) | 12 of 17 (70.6%, 46.9 to 86.7) | 83 of 96 (86.5%, 78.2 to 91.9) | 765 of 1,321 (57.9%, 55.2 to 60.5) | 17,573 of 19,926 (88.2%, 87.7 to 88.6) | 95 of 511 (18.6%, 15.5 to 22.2) | 24,867 of 71,763 (34.7%, 34.3 to 35.0) |

**How far to trust each row**

- December is the fair test for C4 and C5: the wider brand list was written after reading October and before reading December.
- X4 was written after December was read, using only patterns visible in October. Its October figure is therefore not evidence.
- C1 adds the repo's own Indian brands. It catches none of the 1,546 unjudged names in the three OpenPhish files and ealvaradob. It would remove an inconsistency, not catch more scams.
- The good Play names date from 2021 and belong to app developers. They hold few brand clones, so a wider brand list probably does more harm than shown.

### Newly raised on each platform

December scam names (out of those not judged today):

| Platform | C3 path: brand or scam word | C5 = C4 + misspellings | X4 October campaign templates | X1 random-letter names | X3 the URL model, switched on |
|---|---|---|---|---|---|
| pages.dev | 0 of 67 (0.0%, 0.0 to 5.4) | 3 of 67 (4.5%, 1.5 to 12.4) | 13 of 67 (19.4%, 11.7 to 30.4) | 12 of 67 (17.9%, 10.6 to 28.7) | 67 of 67 (100.0%, 94.6 to 100.0) |
| github.io | 3 of 13 (23.1%, 8.2 to 50.3) | 1 of 13 (7.7%, 1.4 to 33.3) | 0 of 13 (0.0%, 0.0 to 22.8) | 1 of 13 (7.7%, 1.4 to 33.3) | 6 of 13 (46.2%, 23.2 to 70.9) |
| blogspot.com | 0 of 4 (0.0%, 0.0 to 49.0) | 0 of 4 (0.0%, 0.0 to 49.0) | 0 of 4 (0.0%, 0.0 to 49.0) | 1 of 4 (25.0%, 4.6 to 69.9) | 1 of 4 (25.0%, 4.6 to 69.9) |
| workers.dev | 0 of 4 (0.0%, 0.0 to 49.0) | 0 of 4 (0.0%, 0.0 to 49.0) | 0 of 4 (0.0%, 0.0 to 49.0) | 4 of 4 (100.0%, 51.0 to 100.0) | 4 of 4 (100.0%, 51.0 to 100.0) |
| vercel.app | 0 of 3 (0.0%, 0.0 to 56.2) | 0 of 3 (0.0%, 0.0 to 56.2) | 0 of 3 (0.0%, 0.0 to 56.2) | 0 of 3 (0.0%, 0.0 to 56.2) | 3 of 3 (100.0%, 43.8 to 100.0) |
| craftum.io | 0 of 3 (0.0%, 0.0 to 56.2) | 0 of 3 (0.0%, 0.0 to 56.2) | 0 of 3 (0.0%, 0.0 to 56.2) | 0 of 3 (0.0%, 0.0 to 56.2) | 0 of 3 (0.0%, 0.0 to 56.2) |
| framer.website | 0 of 1 (0.0%, 0.0 to 79.3) | 0 of 1 (0.0%, 0.0 to 79.3) | 0 of 1 (0.0%, 0.0 to 79.3) | 0 of 1 (0.0%, 0.0 to 79.3) | 1 of 1 (100.0%, 20.7 to 100.0) |
| square.site | 0 of 1 (0.0%, 0.0 to 79.3) | 1 of 1 (100.0%, 20.7 to 100.0) | 0 of 1 (0.0%, 0.0 to 79.3) | 0 of 1 (0.0%, 0.0 to 79.3) | 1 of 1 (100.0%, 20.7 to 100.0) |

Good Play developer names (platforms with at least 80 names, plus vercel.app and pages.dev):

| Platform | C3 path: brand or scam word | C5 = C4 + misspellings | X4 October campaign templates | X1 random-letter names | X3 the URL model, switched on |
|---|---|---|---|---|---|
| blogspot.com | 423 of 38,000 (1.1%, 1.0 to 1.2) | 88 of 38,000 (0.2%, 0.2 to 0.3) | 0 of 38,000 (0.0%, 0.0 to 0.0) | 2,062 of 38,000 (5.4%, 5.2 to 5.7) | 9,057 of 38,000 (23.8%, 23.4 to 24.3) |
| github.io | 71 of 7,333 (1.0%, 0.8 to 1.2) | 9 of 7,333 (0.1%, 0.1 to 0.2) | 0 of 7,333 (0.0%, 0.0 to 0.1) | 210 of 7,333 (2.9%, 2.5 to 3.3) | 975 of 7,333 (13.3%, 12.5 to 14.1) |
| wixsite.com | 30 of 6,326 (0.5%, 0.3 to 0.7) | 3 of 6,326 (0.0%, 0.0 to 0.1) | 0 of 6,326 (0.0%, 0.0 to 0.1) | 199 of 6,326 (3.1%, 2.7 to 3.6) | 2,112 of 6,326 (33.4%, 32.2 to 34.6) |
| wordpress.com | 30 of 4,876 (0.6%, 0.4 to 0.9) | 11 of 4,876 (0.2%, 0.1 to 0.4) | 0 of 4,876 (0.0%, 0.0 to 0.1) | 208 of 4,876 (4.3%, 3.7 to 4.9) | 609 of 4,876 (12.5%, 11.6 to 13.4) |
| web.app | 8 of 3,910 (0.2%, 0.1 to 0.4) | 11 of 3,910 (0.3%, 0.2 to 0.5) | 0 of 3,910 (0.0%, 0.0 to 0.1) | 83 of 3,910 (2.1%, 1.7 to 2.6) | 3,774 of 3,910 (96.5%, 95.9 to 97.1) |
| firebaseapp.com | 9 of 2,659 (0.3%, 0.2 to 0.6) | 10 of 2,659 (0.4%, 0.2 to 0.7) | 0 of 2,659 (0.0%, 0.0 to 0.1) | 47 of 2,659 (1.8%, 1.3 to 2.3) | 2,257 of 2,659 (84.9%, 83.5 to 86.2) |
| 000webhostapp.com | 11 of 2,534 (0.4%, 0.2 to 0.8) | 5 of 2,534 (0.2%, 0.1 to 0.5) | 0 of 2,534 (0.0%, 0.0 to 0.2) | 92 of 2,534 (3.6%, 3.0 to 4.4) | 2,529 of 2,534 (99.8%, 99.5 to 99.9) |
| weebly.com | 3 of 1,466 (0.2%, 0.1 to 0.6) | 0 of 1,466 (0.0%, 0.0 to 0.3) | 0 of 1,466 (0.0%, 0.0 to 0.3) | 49 of 1,466 (3.3%, 2.5 to 4.4) | 417 of 1,466 (28.4%, 26.2 to 30.8) |
| herokuapp.com | 7 of 1,158 (0.6%, 0.3 to 1.2) | 1 of 1,158 (0.1%, 0.0 to 0.5) | 0 of 1,158 (0.0%, 0.0 to 0.3) | 16 of 1,158 (1.4%, 0.9 to 2.2) | 578 of 1,158 (49.9%, 47.0 to 52.8) |
| azurewebsites.net | 10 of 780 (1.3%, 0.7 to 2.3) | 1 of 780 (0.1%, 0.0 to 0.7) | 0 of 780 (0.0%, 0.0 to 0.5) | 27 of 780 (3.5%, 2.4 to 5.0) | 754 of 780 (96.7%, 95.2 to 97.7) |
| appspot.com | 1 of 650 (0.2%, 0.0 to 0.9) | 0 of 650 (0.0%, 0.0 to 0.6) | 0 of 650 (0.0%, 0.0 to 0.6) | 11 of 650 (1.7%, 0.9 to 3.0) | 488 of 650 (75.1%, 71.6 to 78.2) |
| netlify.app | 0 of 587 (0.0%, 0.0 to 0.7) | 3 of 587 (0.5%, 0.2 to 1.5) | 0 of 587 (0.0%, 0.0 to 0.7) | 7 of 587 (1.2%, 0.6 to 2.4) | 584 of 587 (99.5%, 98.5 to 99.8) |
| myshopify.com | 0 of 336 (0.0%, 0.0 to 1.1) | 2 of 336 (0.6%, 0.2 to 2.1) | 0 of 336 (0.0%, 0.0 to 1.1) | 4 of 336 (1.2%, 0.5 to 3.0) | 236 of 336 (70.2%, 65.1 to 74.9) |
| yolasite.com | 0 of 144 (0.0%, 0.0 to 2.6) | 1 of 144 (0.7%, 0.1 to 3.8) | 0 of 144 (0.0%, 0.0 to 2.6) | 5 of 144 (3.5%, 1.5 to 7.9) | 30 of 144 (20.8%, 15.0 to 28.2) |
| ddns.net | 2 of 137 (1.5%, 0.4 to 5.2) | 1 of 137 (0.7%, 0.1 to 4.0) | 0 of 137 (0.0%, 0.0 to 2.7) | 5 of 137 (3.6%, 1.6 to 8.3) | 28 of 137 (20.4%, 14.5 to 28.0) |
| gitlab.io | 0 of 127 (0.0%, 0.0 to 2.9) | 0 of 127 (0.0%, 0.0 to 2.9) | 0 of 127 (0.0%, 0.0 to 2.9) | 4 of 127 (3.1%, 1.2 to 7.8) | 21 of 127 (16.5%, 11.1 to 24.0) |
| surge.sh | 0 of 96 (0.0%, 0.0 to 3.8) | 2 of 96 (2.1%, 0.6 to 7.3) | 0 of 96 (0.0%, 0.0 to 3.8) | 1 of 96 (1.0%, 0.2 to 5.7) | 96 of 96 (100.0%, 96.2 to 100.0) |
| webflow.io | 0 of 88 (0.0%, 0.0 to 4.2) | 0 of 88 (0.0%, 0.0 to 4.2) | 0 of 88 (0.0%, 0.0 to 4.2) | 1 of 88 (1.1%, 0.2 to 6.2) | 41 of 88 (46.6%, 36.5 to 56.9) |
| bitbucket.io | 0 of 87 (0.0%, 0.0 to 4.2) | 0 of 87 (0.0%, 0.0 to 4.2) | 0 of 87 (0.0%, 0.0 to 4.2) | 2 of 87 (2.3%, 0.6 to 8.0) | 9 of 87 (10.3%, 5.5 to 18.5) |
| carrd.co | 0 of 82 (0.0%, 0.0 to 4.5) | 0 of 82 (0.0%, 0.0 to 4.5) | 0 of 82 (0.0%, 0.0 to 4.5) | 2 of 82 (2.4%, 0.7 to 8.5) | 82 of 82 (100.0%, 95.5 to 100.0) |
| vercel.app | 1 of 49 (2.0%, 0.4 to 10.7) | 0 of 49 (0.0%, 0.0 to 7.3) | 0 of 49 (0.0%, 0.0 to 7.3) | 1 of 49 (2.0%, 0.4 to 10.7) | 49 of 49 (100.0%, 92.7 to 100.0) |
| pages.dev | 0 of 1 (0.0%, 0.0 to 79.3) | 0 of 1 (0.0%, 0.0 to 79.3) | 0 of 1 (0.0%, 0.0 to 79.3) | 0 of 1 (0.0%, 0.0 to 79.3) | 1 of 1 (100.0%, 20.7 to 100.0) |

### Option A: Google Safe Browsing

**Update, 2026-12-26:** run by the owner after the reply fix, and it missed its pass mark (7 of 96 unjudged scam pages listed, 0 of 300 good pages). Numbers are in D65, `docs/decisions/README.md`. The text below is as written in stage 1.

Not run. These doubts come from reading the code against what is known of version 5. No documentation was opened, so all are unverified.

1. The reply may be binary (protobuf) by default, not JSON. The app reads an **empty body as "not listed"**, so a format mismatch could look like a clean result.
2. A real match in binary form would show as "couldn't verify".
3. Attributes that mark an entry as a trial or frame-only entry are ignored, so such an entry would count as a full match and give Likely scam.
4. Unknown threat types, or a match without details, count as threats.
5. The app sends host-level hashes only. A listing for one page on a host may be missed. On user-content platforms, where the page is in the path, the check is of little use.
6. The app caches for a fixed 30 minutes and ignores the duration in the reply.
7. Google's terms may require softer wording than "lists this site as dangerous", and may limit the service to non-commercial use.
8. The quota, and the need to enable the API for the key, are unknown. The key travels in the request address.

The test script reports "listed by host" (what the app sends today) and "listed by host or path" separately, so doubt 5 gets a number. Sending path hashes would change decision D23 and needs the owner's approval.

### Option B: another phishing blocklist

Not measurable. Both local Phishing.Database files are empty (0 bytes, and a header only). Its licence, freshness and false entries are **unverified**. Two local facts bear on it:

- URLhaus lists none of the free-hosted names in any source, because it covers malware.
- 1 of 115 December names was in the October feed, so any list helps only while it is fresh.

A cheaper first step may be to keep earlier OpenPhish downloads, because each download replaces the last 300 rows. The benefit is unmeasured, and old entries can go stale.

### Option D: message claims a brand and links to free hosting

Not measurable. Of 5,267 validation messages, 672 contain a link and 1 contains a free-hosted link. That message is genuine and claims no known sender.

### Option E: clearer wording, still "Can't judge"

Proposed text, for free-hosted links that nothing else raises:

| Part | Proposed text |
|---|---|
| Label | Can't judge (unchanged) |
| Headline | This address does not show who runs the page. |
| Reason | Free hosting: anyone can publish on vercel.app without proving who they are |
| Advice 1 | Do not enter a password, OTP, PIN, card number or bank details on this page. |
| Advice 2 | If the page claims to be a bank, government office, courier or known brand, close it and type the official address yourself. |
| Advice 3 | Do not install any app or file offered by this page. |
| Blocklist fact | Not on OpenPhish or URLhaus. New pages are often not listed yet. |

The text must be tied to free-hosted links. "Paste the whole message" is shared with payment and app checks and should stay there.

## 6. Comparison

| Option | Gain | Harm to honest users | Effort | How a scammer avoids it | What leaves the device | Locked tests touched |
|---|---|---|---|---|---|---|
| A. Safe Browsing | Unknown until tested | Expected low, unmeasured | Small to medium: fix how the reply is read, then test | A new page before Google lists it | 4-byte hash prefixes, the key and the IP address, to Google | `test_links_live.py` |
| B. Second blocklist | Unknown | Unknown | Medium: licence, download, updates | A new page before it is listed | Nothing (list download only) | `test_links_live.py` |
| C. Better name checks (C5) | 5 of 96 in December | 0.2% of good names; more for brand clones | Medium | Leave the brand out of the name, as most already do | Nothing | `tricky_inputs.py`, golden set |
| Path check (C3) | 3 of 96 | 0.8% | Small | Use an empty path | Nothing | Golden set |
| Campaign patterns (X4) | 13 of 96 | 0 of 71,763 | Small, but constant upkeep | Change the pattern | Nothing | Golden set |
| Random names (X1) | 18 of 96 | 4.2%; blogspot.com 5.4% | Small | Use invented words | Nothing | `tricky_inputs.py`, golden set |
| URL model on (X3) | 83 of 96 | 34.7%; vercel.app 49 of 49 | Small | Little needed | Nothing | Many |
| D. Message rule | Not measurable | Not measurable | Medium | Do not name the sender | Nothing | Golden set |
| E. Clearer wording | No level changes | Accuses nobody, but honest pages carry the caution too | Small | Cannot be avoided by renaming | Nothing | `test_contracts.py` A13, `test_api.py` T9, golden set, frontend fixtures |

**Working together.** E covers every link the others miss, so it fits with any of them. A judges the page and does not depend on the name. C5 and X4 together reach 18 of 96 in December (18.8%, 12.2 to 27.7), still short of the target.

**Recommended: E now, and A if its test passes.** Nothing else.

## 7. Draft limits

| Limit | Measurable? | Today | Suggested change and reason |
|---|---|---|---|
| F1: at least 25% of unjudged free-hosted scam links raised | Yes for name rules. For Safe Browsing, only with a key and a fresh feed. | 0% by definition. Best name rules with little harm (C5 and X4 together): 18.8% in December | Count names, not links, because one campaign makes many links. Also require the lower end of the interval to be at least 15%: on 96 names, 25% has an interval of 17 to 35. |
| F2: at most 2 extra false alarms per 100 good pages, no platform above 5 | Partly. Not on pages.dev (1 good name) or vercel.app (49). | Today's own rule: 0.4% (2 of 511) and 0.8% (592 of 71,763) | Require at least 150 good names each from pages.dev and vercel.app, with at most 2 raised. That keeps the upper end of the interval under 5%. |
| F3: no change for links not on a hosting platform | Yes, exactly: compare every result before and after | No change; nothing was altered | Keep. If platforms such as wasmer.app are added, list them as the only allowed exceptions. |
| F4: a name alone never gives Likely scam | Yes | Holds on free hosting: 0 Likely scam with blocklists off. **Does not hold on user-content platforms** (`hdfc-offers.edgeone.dev`). | State whether it covers user-content platforms. If it does, today's app already breaks it. |

## 8. How it was measured

**Commands**

```
SHIELD_LIVE_CHECKS=0 .venv/bin/python src/eval_free_hosting.py --work DIR --play ~/scam-backups/appnames/Google-Playstore.csv
.venv/bin/python -m pytest tests/test_eval_free_hosting.py -q
```

A full run takes about 6 minutes. `--reuse` reads the saved link answers and takes about 2; the final tables were made that way, after counting code changed but no input or app file did. A guard counted blocked network and protected-folder attempts: 0 and 0. The full test suite was not run, as instructed.

**Later, by the owner, with a key**

```
export SAFE_BROWSING_KEY=...        # typed in your own terminal
.venv/bin/python scripts/eval_safe_browsing_platforms.py --self-test
.venv/bin/python scripts/eval_safe_browsing_platforms.py --feed PATH_TO_NEWEST_OPENPHISH_FILE
```

**Row accounting**

| File | Step | Rows |
|---|---|---|
| urls.csv | read | 88,818 |
| urls.csv | dropped: public TEST split | 9,302 |
| urls.csv | kept as OpenPhish 5 Oct | 275 |
| urls.csv | kept as ealvaradob phishing | 17,584 |
| urls.csv | kept as ealvaradob good | 19,542 |
| urls.csv | set aside: Tranco rows (bare domains; the ones on a platform are the platform's own front page, not a user page) | 17,871 |
| urls.csv | set aside: gambling and malware rows (another question) | 24,244 |
| PhiUSIIL | not used: label 1 (good; none is a user page on a hosting platform) | 134,850 |
| OpenPhish 26 Dec | read | 300 |
| OpenPhish 26 Dec | dropped: repeated address | 0 |
| OpenPhish 26 Dec | dropped: address or host is in the public TEST split | 3 |
| OpenPhish 26 Dec | kept | 297 |
| OpenPhish 22 Oct (sample) | read | 96 |
| OpenPhish 22 Oct (sample) | dropped: repeated address | 0 |
| OpenPhish 22 Oct (sample) | dropped: address or host is in the public TEST split | 2 |
| OpenPhish 22 Oct (sample) | kept | 94 |
| Tranco sample 22 Oct | read | 200 |
| Tranco sample 22 Oct | dropped: repeated address | 0 |
| Tranco sample 22 Oct | dropped: address or host is in the public TEST split | 12 |
| Tranco sample 22 Oct | kept | 188 |
| PhiUSIIL phishing 2022-23 | read | 100,945 |
| PhiUSIIL phishing 2022-23 | dropped: repeated address | 425 |
| PhiUSIIL phishing 2022-23 | dropped: address or host is in the public TEST split | 82 |
| PhiUSIIL phishing 2022-23 | kept | 100,438 |
| Play developers 2021 | app listings read | 2,312,944 |
| Play developers 2021 | different free-hosted names in them | 71,766 |
| Play developers 2021 | dropped: host is in the public TEST split | 0 |
| Play developers 2021 | dropped: host is also in a phishing source | 3 |
| Play developers 2021 | kept (one address per name) | 71,763 |

- The six urls.csv groups below "read" add up to 88,818.
- PhiUSIIL phishing rows used: the 22,797 on free hosting. The other 77,641 kept rows are not on it.
- Play names are developers' own sites and policy pages. The listing's developer-ID column was used only to count owners; no e-mail column was read.

**Hashes (SHA-256)**

| File | SHA-256 |
|---|---|
| data/final/urls.csv | `666e58197439d1f2b78747111646942a27d2e3010365b7db1bcaf23c66269e6c` |
| data/raw/openphish_2026-10-05.csv | `3c514eb0d1e15142d5fa4f142e643a3fcee562bad961611da40a607a9c7e22fa` |
| data/eval_live/openphish_feed_2026-12-26.txt | `95d9998d052899d8368ba78e7660f84370ab6e44cd91cd91a15705e605265bb7` |
| data/eval_live/phish_2026-10-22.csv | `6739b3b2ef1ae62d60bc6483c6ba43356abfc8586f51614421cfb9aeb2eaf095` |
| data/eval_live/benign_2026-10-22.csv | `bd3832236caba4fc180a0497c49c162a2b23aa31fbf16408e7b10dc08e096fe1` |
| data/fresh/raw/PhiUSIIL_Phishing_URL_Dataset.csv | `a236549cd369cd80bd478ff8e1779cbf44c58d5c3f79f7a51a1adbed7d06d1c6` |
| data/final/messages.csv | `1390562409576bd3bb369bce27d9d6709b856c2809f89f0c3f40d112a1588700` |
| Google-Playstore.csv (outside the repo) | `f8830426d88687801d5874dfd1e1dfc209a1324e56eb837ab46e942dc4d328e1` |
| URL model | `a8f6d9ccf7db2a23cc4b89c66733351d0672c4d526ce59af039a5e4c4fd1ae76` |

Feed copy: `data/eval_live/openphish_feed_2026-12-26.txt`, identical to the original and ignored by git.

## 9. Limits

- "Bad" means listed by a phishing source. No page was opened, so wrong entries cannot be spotted.
- "Good" is weaker still. The Play names are a 2021 snapshot of app developers and were not checked for honesty. The ealvaradob good names are nearly all blogspot.com and wordpress.com.
- 13 December names are on github.io, a domain in the public TEST group. Rows whose address or host appears in TEST were dropped, but these other github.io names were kept.
- OpenPhish shows one day at a time and one campaign can dominate it: 70 of the 115 December names are on pages.dev.
- Intervals treat names as independent. Names from one campaign are not, so the true uncertainty is wider.
- The random-letter and misspelling checks use the word list built into macOS. An app version would need its own.
- PhiUSIIL (2022-23) is supplementary and old.
