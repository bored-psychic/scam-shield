"""Well-known piracy sites, found by NAME inside an address (decision D61). Pure string work: nothing is opened, resolved or looked up.

These sites change address all the time (movierulz.com, 7movierulz.ms, ww4.movierulz.vip), so the catalog (piracy_sites.json) holds names, not domains.
The host is lowercased, punycode is decoded, and each label is read on its own; the public suffix is left out. "Filler" is what mirrors add around a
name: digits, www / ww, new, official, proxy, mirror, unblock(ed). "hd" is filler too, but only joined to a normal name (movierulzhd).

  normal  a whole label, or one whole hyphen-separated piece of it, is the name with only filler added: 7movierulz, newmovierulz, movierulzhd,
          tamil-mv, thepiratebay-proxy, movierulz-telugu, watch-movierulz
  strict  the whole label is the name with only digits or separate filler pieces added (yts2, yts-proxy; not newyts, ytshd or yts-telugu), and the site is
          not in the Tranco top 100k unless it is one of the brand's own domains. Without the Tranco list only the own domains match.

Neither mode matches inside a longer word. A stem's own digits are part of the name: 1337x is never read as "x", nor 123movies as "movies".
"""
import json, re
from functools import lru_cache

from shield.config import PIRACY_SITES_PATH
from shield.contracts import Effect, Evidence, Level, Report
from shield.core.advice import advice_for
from shield.core.risk import BANDS
from shield.links.lists import TOP_LOOKALIKE_EXEMPT, load_lists
from shield.links.lookalike import brand_tld, link_domain, raw_ip, restricted_zone, skeleton, unicode_host
from shield.links.platforms import suffix_match

EVIDENCE_ID = "link.piracy_site"
TITLE = "This address matches {}, a well-known piracy site."
DETAIL = ("Such sites often carry malicious ads, fake download buttons and harmful app files. "
          "This is a warning sign, not proof that the page is harmful.")
TAG = "Piracy site"

FILLER = r"(?:www|ww|new|official|proxy|mirror|unblocked|unblock)"
_FILLER_PIECE = re.compile(rf"{FILLER}?\d*")


@lru_cache(maxsize=1)
def catalog():
    """(stems, allowlist): stems are (site, mode, pattern) in catalog order."""
    with open(PIRACY_SITES_PATH, encoding="utf-8") as f:
        data = json.load(f)
    edge = {"normal": rf"(?:{FILLER}|hd|\d)*", "strict": r"\d*"}
    stems = [(site, s["mode"], re.compile(edge[s["mode"]] + re.escape(s["stem"]) + edge[s["mode"]])) for site in data["sites"] for s in site["stems"]]
    return stems, frozenset(a["domain"] for a in data["allow"])


def _labels(host, reg):
    """The labels someone could choose, the registered domain's own label first, then the subdomains from right to left."""
    suffix = reg.split(".", 1)[1] if "." in reg else ""
    chosen = host[: -len(suffix) - 1] if suffix and host.endswith("." + suffix) else host
    out = [lab if lab.isascii() else skeleton(lab) for lab in unicode_host(chosen).split(".")]
    return [lab for lab in reversed(out) if lab and not lab.startswith("xn--")]   # an xn-- label that does not decode is not readable text


def _without_filler(pieces):
    """The pieces rejoined without hyphens, for every way of dropping filler pieces from the two ends ("123-movies": "123movies" and "movies")."""
    n = len(pieces)
    starts = [i for i in range(n) if all(_FILLER_PIECE.fullmatch(p) for p in pieces[:i])]
    ends = [j for j in range(n, 0, -1) if all(_FILLER_PIECE.fullmatch(p) for p in pieces[j:])]
    return {"".join(pieces[i:j]) for i in starts for j in ends if i < j}


def piracy_site(url, lists):
    """{"name", "category", "label"} of the catalog site the address names, or None. lists: shield.links.lists.LinkLists (for the Tranco rank)."""
    host, reg = link_domain(url)
    if not host or raw_ip(host) or brand_tld(host) or restricted_zone(host):
        return None
    stems, allow = catalog()
    if suffix_match(host, allow):
        return None
    rank = lists.tranco_rank(reg)
    popular = not lists.has_tranco or (rank is not None and rank <= TOP_LOOKALIKE_EXEMPT)
    for label in _labels(host, reg):
        pieces = [p for p in label.split("-") if p]
        whole = _without_filler(pieces)
        for site, mode, pattern in stems:
            if mode == "strict" and popular and reg not in site["own_domains"]:
                continue
            if any(pattern.fullmatch(text) for text in (whole if mode == "strict" else whole.union(pieces))):
                return {"name": site["name"], "category": site["category"], "label": label}
    return None


def apply(report: Report):
    """Add the warning to the finished Report of a standalone link (shield.api.main calls it for nothing else, so no message score can change).
    Raises to Suspicious at most: a higher verdict is kept and the match becomes one more reason. Nothing is ever lowered."""
    child, = report.children
    hit = child.link and piracy_site(child.link.url, load_lists())
    if not hit:
        return
    title = TITLE.format(hit["name"])
    for e in child.evidence:   # "a well-known website" is no reassurance here
        if e.id == "link.popular":
            e.effect = Effect.NEUTRAL
    for fact in child.link.facts:
        if fact.key == "popularity" and fact.effect == Effect.REASSURING:
            fact.effect = Effect.NEUTRAL
    quoted = next((e for e in child.evidence if e.quote), None)
    child.evidence.append(Evidence(id=EVIDENCE_ID, module="links", effect=Effect.CAUTION, title=title, detail=DETAIL, tag=TAG,
                                   quote=quoted and quoted.quote, span=quoted and quoted.span))
    warned = (Level.SUSPICIOUS, Level.LIKELY_SCAM)
    if child.level not in warned:
        child.level = Level.SUSPICIOUS
    if report.level in warned:
        report.reasons = report.reasons[:2] + [title]   # at most 3 reasons, and this one is always shown
        return
    # A Can't-judge Report's reasons only say why nothing was judged.
    report.reasons = [title] + ([] if report.level == Level.CANT_JUDGE else report.reasons[:2])
    report.level = Level.SUSPICIOUS
    report.risk_score = max(report.risk_score or 0, BANDS[Level.SUSPICIOUS][0])
    report.advice = advice_for(report.level, report.category, input=report.input)
