# Web reviews evaluation v1

Pre-registered pass rule. Allow at most 1 false warning among scored eligible real shops. A warning means the production review floor is true. Among passing settings, choose the one that catches the most scored eligible scam shops. Prefer the current setting when it is tied for the most catches. For other ties, use the first setting in the table's ascending threshold order.

Exclusion rule (2026-12-06). An eligible domain with no usable response after one retry goes in the Excluded domains table with its failure category. Exclusions are counted by label and do not count for or against the pass rule.

Scored 21 of 25 eligible real shops and 21 of 22 eligible scam shops. Exclusions by label were 4 real and 1 scam.

## Per-domain results at the current production setting

| Domain | Label | Eligible | Result | Strong | Question | Publishers | Trustpilot | Signals | Floor |
|---|---|---|---|---:|---:|---:|---|---|---|
| `thesouledstore.com` | real | yes | scored | 0 | 0 | 2 | — | none_found | false |
| `bewakoof.com` | real | yes | scored | 0 | 0 | 1 | — | none_found | false |
| `mokobara.com` | real | yes | scored | 0 | 0 | 2 | — | none_found | false |
| `mamaearth.in` | real | yes | scored | 0 | 0 | 2 | — | none_found | false |
| `boat-lifestyle.com` | real | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `sugarcosmetics.com` | real | yes | scored | 0 | 0 | 1 | — | none_found | false |
| `bombayshavingcompany.com` | real | yes | scored | 0 | 0 | 1 | — | none_found | false |
| `chumbak.com` | real | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `pepperfry.com` | real | yes | scored | 0 | 0 | 2 | — | none_found | false |
| `bluetokaicoffee.com` | real | yes | scored | 0 | 0 | 1 | — | none_found | false |
| `thewholetruthfoods.com` | real | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `plumgoodness.com` | real | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `beardo.in` | real | yes | scored | 0 | 0 | 2 | — | none_found | false |
| `rarerabbit.in` | real | yes | scored | 1 | 0 | 1 | — | none_found | false |
| `thehouseofrare.com` | real | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `wildcraft.com` | real | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `campusshoes.com` | real | yes | scored | 0 | 0 | 1 | — | none_found | false |
| `libas.in` | real | yes | scored | 0 | 0 | 1 | — | none_found | false |
| `nicobar.com` | real | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `okhai.org` | real | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `mcaffeine.com` | real | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `msretro.com` | scam | yes | scored | 1 | 1 | 2 | — | scam_talk | true |
| `tomsindia.co.in` | scam | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `casioindiastore.in` | scam | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `igadgetz.co.in` | scam | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `electropi.in` | scam | yes | scored | 0 | 0 | 1 | — | none_found | false |
| `webbuyer.in` | scam | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `untld.in` | scam | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `zajidry.in` | scam | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `nutdry.in` | scam | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `vinodcookwarestore.shop` | scam | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `shop2india.com` | scam | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `fliptwirls.com` | scam | yes | scored | 0 | 0 | 1 | — | none_found | false |
| `jackmarc.com` | scam | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `mspapro.com` | scam | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `finedressshoe.com` | scam | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `shoestrendys.com` | scam | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `podiatristshoe.com` | scam | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `zappshoesvip.com` | scam | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `retrogamers90s.com` | scam | yes | scored | 0 | 0 | 0 | — | none_found | false |
| `cheapclothing.shop` | scam | yes | scored | 0 | 0 | 1 | — | none_found | false |
| `distributingclothing.shop` | scam | yes | scored | 0 | 0 | 0 | — | none_found | false |

## Excluded domains

| Domain | Label | Failure category |
|---|---|---|
| `snitch.co.in` | real | provider_error (HTTP 200, provider 40101) |
| `wowskinscience.com` | real | provider_error (HTTP 200, provider 40101) |
| `fabindia.com` | real | bad_response (HTTP 200, provider 20000) |
| `bummer.in` | real | bad_response (HTTP 200, provider 20000) |
| `mssense.com` | scam | provider_error (HTTP 200, provider 40101) |

## Threshold sweep

The production few-reviews cutoff is fixed across the sweep and does not raise the floor.

| Min strong | Min strong + question | Min votes | Max rating | False warnings | Caught scams | Pass | Setting |
|---:|---:|---:|---:|---:|---:|---|---|
| 1 | 1 | 10 | 2.0 | 1 | 1 | yes | — |
| 1 | 1 | 10 | 2.5 | 1 | 1 | yes | — |
| 1 | 1 | 10 | 3.0 | 1 | 1 | yes | — |
| 1 | 1 | 20 | 2.0 | 1 | 1 | yes | — |
| 1 | 1 | 20 | 2.5 | 1 | 1 | yes | — |
| 1 | 1 | 20 | 3.0 | 1 | 1 | yes | — |
| 1 | 1 | 50 | 2.0 | 1 | 1 | yes | — |
| 1 | 1 | 50 | 2.5 | 1 | 1 | yes | — |
| 1 | 1 | 50 | 3.0 | 1 | 1 | yes | — |
| 1 | 2 | 10 | 2.0 | 0 | 1 | yes | — |
| 1 | 2 | 10 | 2.5 | 0 | 1 | yes | — |
| 1 | 2 | 10 | 3.0 | 0 | 1 | yes | — |
| 1 | 2 | 20 | 2.0 | 0 | 1 | yes | — |
| 1 | 2 | 20 | 2.5 | 0 | 1 | yes | current |
| 1 | 2 | 20 | 3.0 | 0 | 1 | yes | — |
| 1 | 2 | 50 | 2.0 | 0 | 1 | yes | — |
| 1 | 2 | 50 | 2.5 | 0 | 1 | yes | — |
| 1 | 2 | 50 | 3.0 | 0 | 1 | yes | — |
| 1 | 3 | 10 | 2.0 | 0 | 0 | yes | — |
| 1 | 3 | 10 | 2.5 | 0 | 0 | yes | — |
| 1 | 3 | 10 | 3.0 | 0 | 0 | yes | — |
| 1 | 3 | 20 | 2.0 | 0 | 0 | yes | — |
| 1 | 3 | 20 | 2.5 | 0 | 0 | yes | — |
| 1 | 3 | 20 | 3.0 | 0 | 0 | yes | — |
| 1 | 3 | 50 | 2.0 | 0 | 0 | yes | — |
| 1 | 3 | 50 | 2.5 | 0 | 0 | yes | — |
| 1 | 3 | 50 | 3.0 | 0 | 0 | yes | — |
| 2 | 1 | 10 | 2.0 | 0 | 0 | yes | — |
| 2 | 1 | 10 | 2.5 | 0 | 0 | yes | — |
| 2 | 1 | 10 | 3.0 | 0 | 0 | yes | — |
| 2 | 1 | 20 | 2.0 | 0 | 0 | yes | — |
| 2 | 1 | 20 | 2.5 | 0 | 0 | yes | — |
| 2 | 1 | 20 | 3.0 | 0 | 0 | yes | — |
| 2 | 1 | 50 | 2.0 | 0 | 0 | yes | — |
| 2 | 1 | 50 | 2.5 | 0 | 0 | yes | — |
| 2 | 1 | 50 | 3.0 | 0 | 0 | yes | — |
| 2 | 2 | 10 | 2.0 | 0 | 0 | yes | — |
| 2 | 2 | 10 | 2.5 | 0 | 0 | yes | — |
| 2 | 2 | 10 | 3.0 | 0 | 0 | yes | — |
| 2 | 2 | 20 | 2.0 | 0 | 0 | yes | — |
| 2 | 2 | 20 | 2.5 | 0 | 0 | yes | — |
| 2 | 2 | 20 | 3.0 | 0 | 0 | yes | — |
| 2 | 2 | 50 | 2.0 | 0 | 0 | yes | — |
| 2 | 2 | 50 | 2.5 | 0 | 0 | yes | — |
| 2 | 2 | 50 | 3.0 | 0 | 0 | yes | — |
| 2 | 3 | 10 | 2.0 | 0 | 0 | yes | — |
| 2 | 3 | 10 | 2.5 | 0 | 0 | yes | — |
| 2 | 3 | 10 | 3.0 | 0 | 0 | yes | — |
| 2 | 3 | 20 | 2.0 | 0 | 0 | yes | — |
| 2 | 3 | 20 | 2.5 | 0 | 0 | yes | — |
| 2 | 3 | 20 | 3.0 | 0 | 0 | yes | — |
| 2 | 3 | 50 | 2.0 | 0 | 0 | yes | — |
| 2 | 3 | 50 | 2.5 | 0 | 0 | yes | — |
| 2 | 3 | 50 | 3.0 | 0 | 0 | yes | — |

## Chosen setting

Pass. False warnings on scored real shops were 0 of 21. Retained the current thresholds. Scam talk requires a minimum of 1 strong and 2 total titles (strong plus question). Low rating requires at least 20 votes and a rating of 2.5 or lower.

Results across all 54 grid settings

| False warnings | Caught scams | Settings |
|---:|---:|---:|
| 0 | 0 | 36 |
| 0 | 1 | 9 |
| 1 | 1 | 9 |

## Recall and coverage

Measured recall was 1 out of 21 scored scam shops (4.8%). The sweep tunes and scores on the same domains, so the measured catch rate is optimistic. The scam labels come from public warning pages of mixed quality.

The web review signal is a precision-first safety net for shops people have already discussed publicly. Its reach depends on the discussions returned in the search results. General scam detection is outside the scope of this signal.

## Saved-response investigation

### Failed responses and retries

| Domain | First recorded batch attempt | Retry | What the saved files establish |
|---|---|---|---|
| `fabindia.com` | `timeout` | `bad_response` (HTTP 200, provider 20000) | The retry has `response: null`. The rejected field or item shape is unknown. |
| `bummer.in` | `provider_error` (HTTP 200, provider 40101) | `bad_response` (HTTP 200, provider 20000) | The retry has `response: null`. The rejected field or item shape is unknown. |
| `rarerabbit.in` | `bad_response` (HTTP 200, provider 20000) | Scored | The archived first attempt has `response: null`. The rejected field or item shape is unknown. The retry preserved a usable response with nine organic items. |

The collector records the same `bad_response` category when its secret-value check or parser validation rejects a decoded payload, and it discards the body and exception text. The saved evidence cannot establish which check failed or whether the parser was too strict in these three cases. No parser rule changed. A malformed provider response still produces an error.

In the recorded batch, five of ten failures recovered on retry. Blue Tokai recovered from a timeout, Rare Rabbit from `bad_response`, and `plumgoodness.com`, `nicobar.com`, and `tomsindia.co.in` from provider `40101`. Overall, one of four timeouts and three of five initial `40101` errors recovered. Provider `40101` was a search-engine error reported over HTTP 200 with no usable results. A timeout leaves the provider outcome and billing uncertain. Failures after dispatch count against the daily cap and may be billed.

### `shop2india.com`

The nine organic entries were eight Trustpilot results for other shops and one Facebook result. There was no organic Reddit result or result from any other allowlisted discussion publisher. The parser skips the AI overview and People Also Ask module by item type. The table uses source hosts from the saved breadcrumbs. No result links were opened.

| Organic title or sitelink | Source host | Rule that rejected it |
|---|---|---|
| Read Customer Service Reviews of shopindiase.com \| 2 of 3 | `ie.trustpilot.com` | No target brand match in the title and no exact target review breadcrumb for the rating. |
| Read Customer Service Reviews of shop2.net | `ca.trustpilot.com` | No target brand match in the title and no exact target review breadcrumb for the rating. |
| Shivaexportsindia.com Reviews | `ca.trustpilot.com` | No target brand match in the title and no exact target review breadcrumb for the rating. |
| Read Customer Service Reviews of gifts2indiaonline.com | `www.trustpilot.com` | No target brand match in the title and no exact target review breadcrumb for the rating. |
| Read more | `www.trustpilot.com` | Generic sitelink titles starting with “Read more” are ignored. |
| Read Customer Service Reviews of order2india.com | `uk.trustpilot.com` | No target brand match in the title and no exact target review breadcrumb for the rating. |
| Read Customer Service Reviews of bhikharamchandmal.in | `www.trustpilot.com` | No target brand match in the title and no exact target review breadcrumb for the rating. |
| Read Customer Service Reviews of shop2click.com | `www.trustpilot.com` | No target brand match in the title and no exact target review breadcrumb for the rating. |
| Read Customer Service Reviews of order2india.com | `ca.trustpilot.com` | No target brand match in the title and no exact target review breadcrumb for the rating. |
| Shop 2 India Order Tracking Online | `www.facebook.com` | Facebook is excluded at the publisher check. |
| Read more | `www.facebook.com` | The same publisher check also excludes this sitelink. |

The saved results explain the zero publishers and null Trustpilot rating. This is a search coverage limit. The returned organic results omitted the target shop’s Trustpilot review page, and the only target-matching organic title came from an excluded publisher.

### What the sweep can establish

The grid barely separates settings. `msretro.com`, already used as a D39 fixture, was the only scam shop flagged by any setting. Twenty of 21 scored scam shops had zero strong titles, zero question titles, and at most one counted publisher. At the lowest title threshold, `rarerabbit.in` received a false warning and the catch count stayed at one. The current thresholds already achieved the highest catch count with zero false warnings.
