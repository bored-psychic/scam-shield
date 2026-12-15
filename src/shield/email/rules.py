"""W7/W13 email floors and facts. Only bounded, non-identifying output leaves this module."""
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from shield.contracts import Details, Effect, Fact
from shield.email.metadata import domain, parse_metadata
from shield.links.lookalike import exact_brand, homograph, link_domain, lookalike, reference

# D29.13: owner-approved 2026-11-16; built-in, not exhaustive.
FREEMAIL_DOMAINS = frozenset({
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.in", "yahoo.in", "ymail.com",
    "outlook.com", "outlook.in", "hotmail.com", "hotmail.co.in", "live.com", "live.in",
    "msn.com", "icloud.com", "me.com", "aol.com", "proton.me", "protonmail.com", "pm.me",
    "zoho.com", "zohomail.in", "rediffmail.com", "mail.com", "gmx.com", "gmx.net",
    "yandex.com", "tutanota.com", "tuta.com", "fastmail.com",
})

UNVERIFIED = "Pasted sender checks are unverified. A pass does not prove who sent the email."
_ATTACHMENT_TYPES = {".apk": 2, ".html": 1, ".htm": 1, ".zip": 1, ".iso": 1, ".exe": 1}
# Postal and government agency names with actual ownership still come from the local brand catalogue.
_AGENCY_NAMES = {
    "rbi": "Reserve Bank of India", "reserve bank of india": "Reserve Bank of India",
    "gst": "GST", "parivahan": "Parivahan", "customs": "Customs",
}
_ADDRESS = re.compile(r"(?<![\w@.+-])([\w.!#$%&'*+/=?^`{|}~-]+)@([\w-]+(?:\.[\w-]+)+)", re.UNICODE)
_DOMAIN = re.compile(r"(?<![\w@.-])[\w-]+(?:\.[\w-]+)+(?![\w@-]|\.[\w-])", re.UNICODE)


@dataclass(frozen=True)
class Hit:
    id: str
    floor: int
    title: str
    tag: str
    detail: str = ""


def _hit(name, floor, title, tag, detail=""):
    return Hit("rule.email_" + name, floor, title, tag, detail)


def _fact(key, label, value, effect=Effect.NEUTRAL, status="ok", why=None):
    return Fact(key=key, label=label, value=value, effect=effect, status=status, why=why)


def _words(value):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", value).casefold()))


@lru_cache(maxsize=1)
def _catalogue():
    refs = reference()
    owned, tlds, names = {}, {}, {}
    for brand in refs["brands"]:
        name = brand["brand"]
        owned.setdefault(name, set()).update(brand["owned"])
        tlds[name] = set(brand["tlds"])
        for token in [name, *name.split(" / "), *brand["tokens"]]:
            names[_words(token)] = name
    for brand in refs["exact"].values():
        name = brand["brand"]
        owned.setdefault(name, set()).update(brand["official"])
        for token in [name, *brand["labels"]]:
            names.setdefault(_words(token), name)
    for token, name in _AGENCY_NAMES.items():
        names.setdefault(token, name)
    patterns = [(re.compile(r"(?<!\w)" + re.escape(token) + r"(?!\w)"), name)
                for token, name in sorted(names.items(), key=lambda item: -len(item[0])) if token]
    return owned, tlds, patterns


def _claim(text):
    words = _words(text)
    return next((name for pattern, name in _catalogue()[2] if pattern.search(words)), None)


def _owned(brand, registered):
    if not brand or not registered:
        return False
    owned, tlds, _ = _catalogue()
    return registered in owned.get(brand, ()) or registered.rsplit(".", 1)[-1] in tlds.get(brand, ())


def _registry(host):
    return link_domain(host)[1] if host else None


def _owner(registered):
    return next((b for b in _catalogue()[0] if _owned(b, registered)), None)


def _display_mismatch(display_name, sender):
    # Match addresses first. A matching address is not then treated as a second, bare domain.
    for match in _ADDRESS.finditer(display_name):
        local, host = match.groups()
        host = domain(host)
        if host and (host != sender.domain or local.casefold() != sender.local.casefold()):
            return True
    remainder = _ADDRESS.sub(" ", display_name)
    expected = _registry(sender.domain)
    for match in _DOMAIN.finditer(remainder):
        text = match.group()
        host = domain(text)
        # A bare dotted token needs a recognized public suffix (or a local restricted zone).
        if host and _registry(host) != expected and _has_suffix(host):
            return True
    return False


def _has_suffix(host):
    from url_features import tld_ext

    return bool(tld_ext(host).suffix or host.endswith((".bank.in", ".gov.in", ".nic.in")))


def _attachments(names):
    hits = {}
    for name in names:
        stem, dot, ext = name.strip().lower().rpartition(".")
        extension = dot + ext
        if extension not in _ATTACHMENT_TYPES:
            continue
        floor = _ATTACHMENT_TYPES[extension]
        if floor == 2:
            hit = _hit("apk_attachment", floor, "An Android app file (.apk) is listed as an attachment.", "Android attachment")
        else:
            hit = _hit("risky_attachment", floor, f"An attachment has the {extension} extension. This type can carry a fake login page or malware.",
                       "Attachment type")
        hits.setdefault(hit.id, hit)
        if re.search(r"^.+\.[a-z0-9]{1,10}$", stem):
            hidden = _hit("double_extension", floor, "An attachment name uses more than one extension and may hide its real type.", "Double extension")
            if hidden.id not in hits or hits[hidden.id].floor < floor:
                hits[hidden.id] = hidden
    return list(hits.values())


def _auth_checks(parsed, sender_reg, claim, sender_homograph, hits, facts):
    if not parsed.authentication:
        if not {"authentication", "headers"}.intersection(parsed.issues):
            facts.append(_fact("authentication", "Sender checks", "Not provided", status="skipped"))
        return
    dmarc_results = [a for a in parsed.authentication if a.method == "dmarc"]
    spf_results = [a for a in parsed.authentication if a.method == "spf"]
    dkim_passes = [a for a in parsed.authentication if a.method == "dkim" and a.result == "pass"]
    dmarc = dmarc_results[0] if len(dmarc_results) == 1 else None
    spf = spf_results[0] if len(spf_results) == 1 else None
    if dmarc and dmarc.result == "fail":
        asserted = domain(dmarc.properties.get("header.from", "")) if parsed.missing_from else None
        brand = bool(_owner(sender_reg or _registry(asserted)) or sender_homograph)
        wording = "The pasted sender checks report a DMARC failure"
        if brand:
            wording += " for a brand address or imitation"
        hits.append(_hit("dmarc_failure", 2 if brand else 1, wording + ".", "DMARC failure", UNVERIFIED))
    elif not dmarc_results and spf and spf.result in {"fail", "softfail"} and not dkim_passes:
        wording = "The pasted sender checks report an SPF failure and no passing DKIM result."
        if claim:
            hits.append(_hit("spf_failure", 1, wording, "SPF failure", UNVERIFIED))
        else:
            facts.append(_fact("authentication", "Sender checks", wording, why=UNVERIFIED))
    elif dmarc and dmarc.result == "pass" and spf and spf.result == "pass" and sender_reg:
        signing_domains = [domain(dkim.properties.get("header.d", "")) for dkim in dkim_passes]
        if any(_registry(signing) == sender_reg for signing in signing_domains):
            facts.append(_fact("authentication", "Sender checks",
                               "The pasted sender checks report SPF, DKIM and DMARC passes with aligned DKIM.",
                               Effect.REASSURING, why=UNVERIFIED))


def assess(meta, subject, lists):
    parsed = parse_metadata(meta)
    hits, facts = [], []
    issues = {
        "headers": ("Pasted headers", "Could not read the headers."),
        "from_address": ("From address", "Could not read a single From address."),
        "reply_to": ("Reply-To", "Could not read a single Reply-To address."),
        "authentication": ("Sender checks", "Could not read the first Authentication-Results header."),
    }
    for issue in parsed.issues:
        label, wording = issues[issue]
        facts.append(_fact(issue, label, wording, Effect.UNKNOWN, "failed"))

    sender_host = parsed.sender.domain if parsed.sender else None
    sender_reg = _registry(sender_host)
    reply_reg = _registry(parsed.reply.domain) if parsed.reply else None
    display_claim = _claim(parsed.display_name)
    if display_claim and sender_reg and sender_reg.casefold() in FREEMAIL_DOMAINS:
        hits.append(_hit("freemail_brand", 1,
                         f"Says it is from {display_claim}, but it was sent from a free {sender_reg.casefold()} address.",
                         "Free-mail sender"))
    if parsed.sender and _display_mismatch(parsed.display_name, parsed.sender):
        hits.append(_hit("display_mismatch", 1, "The sender name shows a different address from the From address.", "Sender mismatch"))

    imitation = homograph(sender_host, lists.top_labels) if sender_host else None
    target = imitation["looks_like"] if imitation else None
    sender_homograph = bool(imitation and (target in reference()["tokens"] or target in lists.top_labels))
    if sender_homograph:
        hits.append(_hit("sender_homograph", 2, "The sender address uses look-alike letters to imitate another domain.", "Look-alike address"))
    look = None
    if sender_host:
        look = exact_brand(sender_host, sender_reg) or lookalike(sender_host, sender_reg, lists.tranco_rank(sender_reg))
    if look:
        hits.append(_hit("sender_lookalike", 1, f"The sender address uses the name {look['brand']}, but the domain is not listed as its own.",
                         "Look-alike address"))

    claim = (_claim(parsed.display_name) or _owner(sender_reg) or (look and look["brand"])
             or _claim(target or "") or _claim(sender_host or "") or _claim(subject))
    if sender_reg and reply_reg and sender_reg != reply_reg and not _owned(claim, reply_reg):
        wording = "Replies would go to a different domain from the From address."
        if claim:
            hits.append(_hit("reply_to_mismatch", 1, wording, "Reply-To mismatch"))
        else:
            facts.append(_fact("reply_to", "Reply-To", wording))
    _auth_checks(parsed, sender_reg, claim, sender_homograph, hits, facts)
    hits.extend(_attachments(meta.attachment_names))
    for hit in hits:
        effect = Effect.DANGER if hit.floor == 2 else Effect.CAUTION
        facts.append(_fact(hit.id.removeprefix("rule."), hit.tag, hit.title, effect, why=hit.detail or None))
    hits.sort(key=lambda hit: -hit.floor)
    return hits, Details(kind="email", title="Sender details", facts=facts,
                         note=UNVERIFIED if meta.headers.strip() else None)
