# Automatic short link expansion (2026-11-15)

The owner chose to automatically reveal and judge the destination of known short links and accepted that a shortener may count the request as a click. After showing the offline verdict, the browser includes up to three distinct short links from that report in the existing live request. The API still validates the links against the submitted text and its shortener list. The shortener receives an HTTPS HEAD request with redirect following disabled. Further requests go only to allowlisted shorteners and permitted lookup services. The destination itself is never opened.

The destination and its checks appear in Website details. If expansion fails, the existing failure fact is shown and the user can retry the live request with the same batch of short links. Successful expansions are cached. A link with no other evidence stays at Can't judge.
