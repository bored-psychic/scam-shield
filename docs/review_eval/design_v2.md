# D39 query wording pilot

## Sample and split

Use the rows marked `eligible=yes` in [domains_v1.csv](domains_v1.csv), excluding the D39 fixture `msretro.com`. Within each label, rank domains by the SHA-256 hex digest of the ASCII string `39:<domain>`, breaking ties by domain name. Take the first 15 of each label. Assign the first 7 real and first 8 scam shops to tune. Assign the remaining 8 real and 7 scam shops to holdout. [split_v2.csv](split_v2.csv) fixes these assignments before collection. Do not substitute domains or change assignments.

## Searches and scoring

| Wording | Query |
|---|---|
| A | `<domain> reviews` |
| B | `<domain> scam` |
| C | `<domain> complaints` |
| D | `is <domain> legit` |

Reuse the saved A responses. Collect B, C and D with the v1 search settings (location code 2840, English, desktop, depth 10). Record results and failures separately by wording. The cap is one dispatch per sampled domain per new wording, 90 total at $0.002 per dispatch. Repeat a failed request only if the collector can establish that it stopped before dispatch, and allow at most one such retry. A dispatched or possibly dispatched attempt uses its slot, including provider error 40101 and bad_response.

Use the unchanged production parser, publisher lists, thresholds and floor. Score all 15 non-empty combinations of A through D. A combination flags a shop if any of its wordings sets the production floor. Score W and Production rule OR W on the same shops as those combinations.

### Rule W (warning article)

W flags a shop when any organic result across A through D meets either condition.

- The result URL is under `malwaretips.com/blogs/` or `bbb.org/scamtracker/`, its title or URL contains the shop's exact registered domain, and its title or snippet states a verdict using `scam store`, `scam site`, `fraudulent`, `exposed`, `do not buy` or `scam alert`. A phrase used only in a question, such as “legit or a scam site?”, does not count. Negated verdict phrases do not count.
- The result URL is a Trustpilot `/review/<exact registered domain>` page and states a rating of 2.5 or lower on a five-point scale. Use the structured rating when supplied, otherwise an explicit five-point rating in the title or snippet. There is no minimum review count for W.

Production rule OR W flags a shop when A sets the production floor or W flags it. W and Production rule OR W each use four wordings for the selection tie-break.

Use a common set of scored shops within each half. A shop enters that set only if all four responses are usable. Report coverage and failure categories by half and label. Missing B, C or D records mean collection is incomplete. If either half has no scored shops of either label, the pilot cannot support adoption.

## Selection and holdout

Choose using tune results only. A candidate passes with zero false warnings among scored real tune shops. Choose the passing candidate that catches the most scored tune scam shops. Break ties by fewer wordings, then alphabetical order by candidate name. If none passes, there is no candidate for adoption.

Score holdout once, after choosing. Report false warnings and caught scam shops for the chosen candidate and A alone on the same scored shops. Report the other holdout candidates for description only. The chosen candidate meets the adoption rule only if it catches at least two more scored holdout scam shops than A alone and produces at most one false warning among scored real holdout shops.

### W audit

Audit W across all 30 sampled shops, including shops with incomplete responses. A match in any usable response is a catch. With no match and at least one unusable response, the W outcome is unknown. Report W false warnings among all 15 sampled real shops and by half, with unknown outcomes shown separately.

For every scam shop W catches, compare all its W publishers with the publishers named in its `source_note` in [domains_v1.csv](domains_v1.csv). Mark a same-publisher label if at least one publisher overlaps. Report W recall with and without those shops, removing each excluded shop from both the numerator and denominator. Report the common scored set and the observed recall across the full sample, where unknown outcomes leave the observed recall as a lower bound. The audit does not change selection or adoption.

The holdout starts with seven scam shops and may score fewer. This is a pilot with scam labels of mixed quality. A responses were saved earlier, so differences in search results may reflect collection time as well as wording. The pilot leaves the live app unchanged.
