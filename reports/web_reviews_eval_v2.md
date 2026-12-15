# Web reviews evaluation v2

Protocol and query wordings are in the [pre-registration](../docs/review_eval/design_v2.md).
Wording combinations use the production floor. W uses warning articles and low Trustpilot ratings across A through D. Production rule OR W combines A's production floor with W.

## Coverage

On 7 Dec 2026, the first evaluator run scored 0 shops because all 30 wording B searches failed authentication. No wording results were scored in that run. Wording B was then made eligible for re-collection and is pending.

Each row counts shops with usable responses for all four wordings.

| Half | Real scored / sampled | Scam scored / sampled |
|---|---:|---:|
| tune | 0 / 7 | 0 / 8 |
| holdout | 0 / 8 | 0 / 7 |

### Unusable responses

| Half | Domain | Label | Wording | Failure category |
|---|---|---|---|---|
| tune | `okhai.org` | real | B | auth_failed (HTTP 401, provider 40100) |
| tune | `okhai.org` | real | C | timeout |
| tune | `okhai.org` | real | D | timeout |
| tune | `bombayshavingcompany.com` | real | B | auth_failed (HTTP 401, provider 40100) |
| tune | `bombayshavingcompany.com` | real | C | timeout |
| tune | `bombayshavingcompany.com` | real | D | timeout |
| tune | `bluetokaicoffee.com` | real | B | auth_failed (HTTP 401, provider 40100) |
| tune | `bluetokaicoffee.com` | real | C | timeout |
| tune | `plumgoodness.com` | real | B | auth_failed (HTTP 401, provider 40100) |
| tune | `nicobar.com` | real | B | auth_failed (HTTP 401, provider 40100) |
| tune | `chumbak.com` | real | B | auth_failed (HTTP 401, provider 40100) |
| tune | `pepperfry.com` | real | B | auth_failed (HTTP 401, provider 40100) |
| tune | `nutdry.in` | scam | B | auth_failed (HTTP 401, provider 40100) |
| tune | `nutdry.in` | scam | C | timeout |
| tune | `nutdry.in` | scam | D | timeout |
| tune | `webbuyer.in` | scam | B | auth_failed (HTTP 401, provider 40100) |
| tune | `retrogamers90s.com` | scam | B | auth_failed (HTTP 401, provider 40100) |
| tune | `zappshoesvip.com` | scam | B | auth_failed (HTTP 401, provider 40100) |
| tune | `casioindiastore.in` | scam | B | auth_failed (HTTP 401, provider 40100) |
| tune | `untld.in` | scam | B | auth_failed (HTTP 401, provider 40100) |
| tune | `untld.in` | scam | C | timeout |
| tune | `distributingclothing.shop` | scam | B | auth_failed (HTTP 401, provider 40100) |
| tune | `distributingclothing.shop` | scam | C | provider_error (HTTP 200, provider 40101) |
| tune | `cheapclothing.shop` | scam | B | auth_failed (HTTP 401, provider 40100) |
| tune | `cheapclothing.shop` | scam | C | provider_error (HTTP 200, provider 40101) |
| holdout | `thehouseofrare.com` | real | B | auth_failed (HTTP 401, provider 40100) |
| holdout | `bewakoof.com` | real | B | auth_failed (HTTP 401, provider 40100) |
| holdout | `boat-lifestyle.com` | real | B | auth_failed (HTTP 401, provider 40100) |
| holdout | `wowskinscience.com` | real | A | provider_error (HTTP 200, provider 40101) |
| holdout | `wowskinscience.com` | real | B | auth_failed (HTTP 401, provider 40100) |
| holdout | `wowskinscience.com` | real | C | timeout |
| holdout | `rarerabbit.in` | real | B | auth_failed (HTTP 401, provider 40100) |
| holdout | `rarerabbit.in` | real | D | timeout |
| holdout | `wildcraft.com` | real | B | auth_failed (HTTP 401, provider 40100) |
| holdout | `libas.in` | real | B | auth_failed (HTTP 401, provider 40100) |
| holdout | `libas.in` | real | C | provider_error (HTTP 200, provider 40101) |
| holdout | `mamaearth.in` | real | B | auth_failed (HTTP 401, provider 40100) |
| holdout | `mssense.com` | scam | A | provider_error (HTTP 200, provider 40101) |
| holdout | `mssense.com` | scam | B | auth_failed (HTTP 401, provider 40100) |
| holdout | `mssense.com` | scam | D | timeout |
| holdout | `igadgetz.co.in` | scam | B | auth_failed (HTTP 401, provider 40100) |
| holdout | `electropi.in` | scam | B | auth_failed (HTTP 401, provider 40100) |
| holdout | `electropi.in` | scam | C | timeout |
| holdout | `jackmarc.com` | scam | B | auth_failed (HTTP 401, provider 40100) |
| holdout | `tomsindia.co.in` | scam | B | auth_failed (HTTP 401, provider 40100) |
| holdout | `fliptwirls.com` | scam | B | auth_failed (HTTP 401, provider 40100) |
| holdout | `zajidry.in` | scam | B | auth_failed (HTTP 401, provider 40100) |
| holdout | `zajidry.in` | scam | D | timeout |

## Tune results

| Candidate | False warnings (of 0) | Caught scams (of 0) |
|---|---:|---:|
| A | 0 | 0 |
| B | 0 | 0 |
| C | 0 | 0 |
| D | 0 | 0 |
| AB | 0 | 0 |
| AC | 0 | 0 |
| AD | 0 | 0 |
| BC | 0 | 0 |
| BD | 0 | 0 |
| CD | 0 | 0 |
| ABC | 0 | 0 |
| ABD | 0 | 0 |
| ACD | 0 | 0 |
| BCD | 0 | 0 |
| ABCD | 0 | 0 |
| W | 0 | 0 |
| Production rule OR W | 0 | 0 |

The tune half requires scored shops of both labels to choose a candidate.

## Holdout comparison

| Candidate | False warnings (of 0) | Caught scams (of 0) |
|---|---:|---:|
| A | 0 | 0 |

Inconclusive. Both halves require scored shops of both labels.

### All holdout candidates

These results are descriptive. The tune half determined the selection.

| Candidate | False warnings (of 0) | Caught scams (of 0) |
|---|---:|---:|
| A | 0 | 0 |
| B | 0 | 0 |
| C | 0 | 0 |
| D | 0 | 0 |
| AB | 0 | 0 |
| AC | 0 | 0 |
| AD | 0 | 0 |
| BC | 0 | 0 |
| BD | 0 | 0 |
| CD | 0 | 0 |
| ABC | 0 | 0 |
| ABD | 0 | 0 |
| ACD | 0 | 0 |
| BCD | 0 | 0 |
| ABCD | 0 | 0 |
| W | 0 | 0 |
| Production rule OR W | 0 | 0 |

The holdout starts with seven scam shops. This is a pilot with scam labels of mixed quality. A was collected earlier, so differences may reflect collection time as well as wording. These data are insufficient to establish general recall or the false warning rate.

## W audit

W is unknown for a shop when no usable wording matches and at least one wording has no usable response.

| Half | Sampled shops | W false warnings / sampled real shops | Real shops with unknown W outcome |
|---|---:|---:|---:|
| tune | 15 | 0 / 7 | 7 |
| holdout | 15 | 0 / 8 | 8 |
| All | 30 | 0 / 15 | 15 |

### Same-publisher labels for scam shops caught by W

Publisher attribution comes from `source_note` in the domain manifest.

| Half | Domain | W publishers | Same publisher in label source? |
|---|---|---|---|
| — | No scam shops caught | — | — |

### W scam recall

Sampled recall is an observed lower bound wherever a scam shop has an unknown W outcome. Same-publisher exclusions remove the shop from both the numerator and denominator.

| Half | Cohort | W recall | W recall after same-publisher exclusions | Unknown W outcomes |
|---|---|---:|---:|---:|
| tune | Scored | N/A (0 scam shops) | N/A (0 scam shops) | 0 |
| tune | Sampled | 0 / 8 (0.0%) | 0 / 8 (0.0%) | 8 |
| holdout | Scored | N/A (0 scam shops) | N/A (0 scam shops) | 0 |
| holdout | Sampled | 0 / 7 (0.0%) | 0 / 7 (0.0%) | 7 |
| All | Scored | N/A (0 scam shops) | N/A (0 scam shops) | 0 |
| All | Sampled | 0 / 15 (0.0%) | 0 / 15 (0.0%) | 15 |


---

# Web reviews evaluation v2 rerun

Protocol and query wordings are in the [pre-registration](../docs/review_eval/design_v2.md).
Wording combinations use the production floor. W uses warning articles and low Trustpilot ratings across A through D. Production rule OR W combines A's production floor with W.

## Coverage

Each row counts shops with usable responses for all four wordings.

| Half | Real scored / sampled | Scam scored / sampled |
|---|---:|---:|
| tune | 3 / 7 | 3 / 8 |
| holdout | 2 / 8 | 3 / 7 |

### Unusable responses

| Half | Domain | Label | Wording | Failure category |
|---|---|---|---|---|
| tune | `okhai.org` | real | C | timeout |
| tune | `okhai.org` | real | D | timeout |
| tune | `bombayshavingcompany.com` | real | C | timeout |
| tune | `bombayshavingcompany.com` | real | D | timeout |
| tune | `bluetokaicoffee.com` | real | B | timeout |
| tune | `bluetokaicoffee.com` | real | C | timeout |
| tune | `chumbak.com` | real | B | timeout |
| tune | `nutdry.in` | scam | C | timeout |
| tune | `nutdry.in` | scam | D | timeout |
| tune | `retrogamers90s.com` | scam | B | timeout |
| tune | `untld.in` | scam | C | timeout |
| tune | `distributingclothing.shop` | scam | B | timeout |
| tune | `distributingclothing.shop` | scam | C | provider_error (HTTP 200, provider 40101) |
| tune | `cheapclothing.shop` | scam | C | provider_error (HTTP 200, provider 40101) |
| holdout | `thehouseofrare.com` | real | B | timeout |
| holdout | `boat-lifestyle.com` | real | B | timeout |
| holdout | `wowskinscience.com` | real | A | provider_error (HTTP 200, provider 40101) |
| holdout | `wowskinscience.com` | real | C | timeout |
| holdout | `rarerabbit.in` | real | D | timeout |
| holdout | `wildcraft.com` | real | B | timeout |
| holdout | `libas.in` | real | C | provider_error (HTTP 200, provider 40101) |
| holdout | `mssense.com` | scam | A | provider_error (HTTP 200, provider 40101) |
| holdout | `mssense.com` | scam | B | timeout |
| holdout | `mssense.com` | scam | D | timeout |
| holdout | `electropi.in` | scam | C | timeout |
| holdout | `tomsindia.co.in` | scam | B | timeout |
| holdout | `zajidry.in` | scam | D | timeout |

## Tune results

| Candidate | False warnings (of 3) | Caught scams (of 3) |
|---|---:|---:|
| A | 0 | 0 |
| B | 0 | 0 |
| C | 0 | 0 |
| D | 0 | 0 |
| AB | 0 | 0 |
| AC | 0 | 0 |
| AD | 0 | 0 |
| BC | 0 | 0 |
| BD | 0 | 0 |
| CD | 0 | 0 |
| ABC | 0 | 0 |
| ABD | 0 | 0 |
| ACD | 0 | 0 |
| BCD | 0 | 0 |
| ABCD | 0 | 0 |
| W | 0 | 0 |
| Production rule OR W | 0 | 0 |

Selected **A** using the pre-registered tune rule.

## Holdout comparison

| Candidate | False warnings (of 2) | Caught scams (of 3) |
|---|---:|---:|
| A | 0 | 0 |

**Does not meet the pilot adoption rule.** The change in catches versus A was +0. The selected candidate produced 0 false warnings.

### All holdout candidates

These results are descriptive. The tune half determined the selection.

| Candidate | False warnings (of 2) | Caught scams (of 3) |
|---|---:|---:|
| A | 0 | 0 |
| B | 1 | 0 |
| C | 0 | 0 |
| D | 0 | 0 |
| AB | 1 | 0 |
| AC | 0 | 0 |
| AD | 0 | 0 |
| BC | 1 | 0 |
| BD | 1 | 0 |
| CD | 0 | 0 |
| ABC | 1 | 0 |
| ABD | 1 | 0 |
| ACD | 0 | 0 |
| BCD | 1 | 0 |
| ABCD | 1 | 0 |
| W | 0 | 0 |
| Production rule OR W | 0 | 0 |

The holdout starts with seven scam shops. This is a pilot with scam labels of mixed quality. A was collected earlier, so differences may reflect collection time as well as wording. These data are insufficient to establish general recall or the false warning rate.

## W audit

W is unknown for a shop when no usable wording matches and at least one wording has no usable response.

| Half | Sampled shops | W false warnings / sampled real shops | Real shops with unknown W outcome |
|---|---:|---:|---:|
| tune | 15 | 0 / 7 | 4 |
| holdout | 15 | 0 / 8 | 6 |
| All | 30 | 0 / 15 | 10 |

### Same-publisher labels for scam shops caught by W

Publisher attribution comes from `source_note` in the domain manifest.

| Half | Domain | W publishers | Same publisher in label source? |
|---|---|---|---|
| — | No scam shops caught | — | — |

### W scam recall

Sampled recall is an observed lower bound wherever a scam shop has an unknown W outcome. Same-publisher exclusions remove the shop from both the numerator and denominator.

| Half | Cohort | W recall | W recall after same-publisher exclusions | Unknown W outcomes |
|---|---|---:|---:|---:|
| tune | Scored | 0 / 3 (0.0%) | 0 / 3 (0.0%) | 0 |
| tune | Sampled | 0 / 8 (0.0%) | 0 / 8 (0.0%) | 5 |
| holdout | Scored | 0 / 3 (0.0%) | 0 / 3 (0.0%) | 0 |
| holdout | Sampled | 0 / 7 (0.0%) | 0 / 7 (0.0%) | 4 |
| All | Scored | 0 / 6 (0.0%) | 0 / 6 (0.0%) | 0 |
| All | Sampled | 0 / 15 (0.0%) | 0 / 15 (0.0%) | 9 |

## Run log

| Date (UTC) | Run | Reason | Tune scored | Holdout scored |
|---|---|---|---:|---:|
| 2026-12-07T00:32:55.914524+00:00 | Initial | Initial offline evaluation (original report) | 0 | 0 |
| 2026-12-07T00:59:34.950795+00:00 | Rerun | Wording B was re-collected after authentication failures left the first run with zero scored shops. | 6 | 5 |
