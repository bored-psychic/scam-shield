# L18 and the 24 November link-list refresh

The refreshed OpenPhish feed explains the reported L18 failure on both code states. The brand check still emits its expected evidence for `roblox.ly`. The host also qualifies for a blocklist flag, which raises the link child's level to Likely scam. The assertion requires exactly Suspicious. This diagnosis uses static code and the named local snapshot.

## What failed

L18 calls `analyse` and `to_report` on the string `See https://roblox.ly/x`. It filters the child evidence to `link.brand_name`, requires exactly one item titled “Uses the name Roblox but is not Roblox's official website.” and checks `rep.children[0].level != Level.SUSPICIOUS` as a failure condition. Its earlier positive cases accept *at least* Suspicious. Other cases check official domains and near matches, R4 precedence, disabling R10, and R10 combined with a young domain. Only the last, mocked-age case enters `fixture(Net(...))`. The exact-level assertion uses the default cached link lists and their wall-clock freshness. [L18 and its assertion](../tests/test_links_live.py#L576) · [Fixture setup](../tests/test_links_live.py#L98) · [Default list root](../src/shield/config.py#L5)

The owner reports L18 failed. The named sources do not include a verbatim gate transcript. The diagnostic below is reconstructed from the assertion format and the current list contents. The evidence printed by L18 is filtered, so the additional blocklist evidence is absent from the message even when it determines the level.

```text
L18: report: evidence [('link.brand_name', "Uses the name Roblox but is not Roblox's official website.")], link level likely_scam
```

## From the input string to the child level

- `router.analyse` obtains `load_lists()`. The offline background check extracts the host and registered domain. In `_names`, brand-owned and restricted zones take precedence, followed by R4 lookalike matching. For ordinary hosts R4 exempts the Tranco top 100,000. If those branches do not match, `exact_brand` checks the exact registered-domain label, the feature switch, platform/IP/zone exclusions and the corresponding official-domain set. The tracked Roblox entry contains `roblox.com` and omits `roblox.ly`. R10 has no Tranco cutoff. It emits `link.brand_name` with a Suspicious floor. [Rule ordering](../src/shield/links/reputation.py#L80) · [R4 and R10](../src/shield/links/lookalike.py#L120) · [Official-domain entry](../src/shield/links/exact_brands.json#L5)
- Independently, `LinkLists._add_listed` indexes usable OpenPhish and URLhaus entries. A platform root or a top-100,000 registered domain (bare or www) gets path-specific matching. Otherwise the feed host enters a host set. A bare-host entry therefore covers `/x` even when the feed shows another path. A www-only entry does not by itself match the bare host. Feeds older than seven days are skipped. Tranco's separate top-10,000 popularity rule can lower a link only under the positive-signal conditions, which exclude links with red flags. [List loading and lookup](../src/shield/links/lists.py#L92) · [Popularity check](../src/shield/links/reputation.py#L149)
- A feed hit adds R1 (`link.listed`) with a Likely scam floor. The background check takes the maximum flag floor, and the router applies the maximum of base level and floor. One R1 suffices. The Report retains the flags as separate evidence items on the child. [Floors](../src/shield/links/reputation.py#L20) · [Router](../src/shield/core/router.py#L141) · [Report](../src/shield/core/report.py#L94)

## Local evidence

Download timestamps are UTC from `/Users/kiyo/scam-project/data/final/linklists/manifest.json`. Sizes are local file lengths in bytes. Only local strings were searched (decompressed locally for the ASN table).

| File | Downloaded UTC | Bytes | Match and relevance |
|---|---|---:|---|
| `openphish.txt` | 2026-11-24 09:00:09 | 16714 | Five matching lines, two bare-host and three www. The bare-host rows explain R1 for the test path. |
| `tranco_top1m.csv` | 2026-11-24 09:00:06 | 22690828 | Exact row `542458,roblox.ly`. Outside both rank cutoffs. Host-wide matching applies. |
| `urlhaus_recent.csv` | 2026-11-24 09:01:08 | 21044361 | No host string. A future entry could independently add R1. |
| `rdap_dns.json` | 2026-11-24 09:00:10 | 71324 | No host string. Selects registry services for live lookups. The failing assertion is offline. |
| `ip2asn-v4.tsv.gz` | 2026-11-24 09:00:12 | 8697031 | No host string. IP ranges can affect the live shared-IP check, which this assertion does not exercise. |
| `url_shorteners.txt` | 2026-10-23 00:18:42 | 12686 | No host string. A shortener classification could suppress R10 through platform detection. This list predates the refresh. |

## Ranked explanations

1. **Fresh OpenPhish bare-host entries and ordinary-host matching.** Together they are sufficient for the exact observed type of level mismatch. They also explain why an earlier L18 subcase accepting “at least Suspicious” can still pass. A socket guard prevents outbound calls but leaves these disk inputs available.
2. **A change in Tranco rank or feed freshness could have enabled the same entries.** Moving outside the top 100,000 would broaden a listed path to a host. Refreshing a stale feed would reactivate it. The snapshot establishes the current rank, feed date and host hits. It cannot establish which prior bytes, rank or freshness state changed.
3. **A URLhaus hit, official-domain change or APK regression has weaker evidence.** URLhaus contains no host match. An official-domain exemption would remove the brand evidence. The relevant link code, test and tracked brand table are outside the Lv5a implementation diffs, and the owner reports the same failure without Lv5a.

The configured list root follows the imported code's checkout. The feed evidence above is specific to the supplied main-checkout lists. This worktree has no local `data/final/linklists/` directory. The following read-only command confirms the two inputs for host-wide matching in the named snapshot and prints only a count and rank.

```zsh
awk -F, 'FILENAME ~ /openphish/ && /^https?:\/\/roblox\.ly\// {n++} FILENAME ~ /tranco/ && /,roblox\.ly\r?$/ {print "Tranco rank", $1} END {print "Bare-host OpenPhish rows", n+0}' /Users/kiyo/scam-project/data/final/linklists/{openphish.txt,tranco_top1m.csv}
```

## Keeping L18 independent of refreshes

| Option | Benefit | Trade-off |
|---|---|---|
| Run the offline L18 cases inside the existing fixed-date list fixture, then exit it before the separate mocked-age fixture. Pin the platform/shortener classification used by those cases as well. | Preserves the exact single-flag title and child-level assertions through the router and Report. | The committed fixture must keep the unlisted and non-platform inputs explicit. Downloaded shorteners are loaded separately from the injected lists. |
| Use a small injected list object with explicit listed and unlisted scenarios and fixed platform membership. | Can directly assert R10 alone and R10 plus R1 for the same input. | Requires maintaining a stand-in for list behaviour. |
| Retain a feed-backed smoke check and accept any level at or above Suspicious there. | Exercises real snapshots and tolerates legitimate extra flags. | Cannot prove R10 alone gives exactly Suspicious. Feed changes can still affect other assertions. |

**Recommendation.** Use the existing fixture for L18's offline integration cases, retain the exact assertions and isolate the shortener input. Keep the final mocked-age fixture separate. An explicit synthetic listed case can cover R1 plus R10 without depending on feed contents. [Fixture implementation](../tests/test_links_live.py#L98) · [Downloaded shorteners](../src/shield/links/platforms.py)
