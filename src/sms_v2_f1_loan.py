"""F1-L v1. W, L, D, claim window, A1, A3, Q and O follow amendment 3 §A3.3.
Known evasions accepted by the spec: a pasted warning sentence (W), and an
invented application reference (Q) for A1. All offsets index view(raw).
"""
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
import re

from pii import mask_text
from shield.core.fold import fold
from shield.messages.rules import _near, _negated_before, _SENTENCE_END, _WINDOW_WORDS
from textprep import URL_RE, _split_tail


def view(raw: str) -> str:
    folded, _ = fold(raw)
    return mask_text(folded)


Span = tuple[int, int]
Spans = tuple[Span, ...]


@dataclass(frozen=True)
class Parts:
    L: Spans
    D: Spans
    A1: Spans
    A3: Spans
    Q: Spans
    W: Spans
    O: Spans


@dataclass(frozen=True)
class Detection:
    fraud: int
    offer: int
    parts: Parts


def phrase(pattern):
    """Case-insensitive whole-word phrases, allowing ordinary whitespace."""
    return re.compile(r"\b(?:" + pattern.replace(" ", r"\s+") + r")(?!\w)", re.I)


# W excludes the complete sentence before any other element is evaluated.
WARNING = phrase(r"beware|fraud alert|scam alert|caution|be careful|never (?:click|pay|share|trust)|"
                 r"do not (?:click|pay|share|trust|respond)|report (?:it|fraud|at|to)|1930|cybercrime\.gov\.in")
LOAN = phrase(r"loans?|karz|udha{1,2}r")
STATE = phrase(r"approved|sanctioned|disbursed|released|credited|transferred|processed|activated|"
               r"ready for (?:disbursal|disbursement|transfer|withdrawal|release)|"
               r"(?:approve|sanction|pass|credit|transfer) ho (?:gaya|gayi|chuka)|mil gaya")
PRE = re.compile(r"\bpre[\s-]*$", re.I)
UNREALIZED = re.compile(r"\b(?:(?:can|could|may|might|will|would|to|shall)\s+(?:already\s+)?be|"
                        r"get(?:\s+your)?(?:\s+(?:personal|instant|home|quick))?(?:\s+loan)?"
                        r"(?:\s+of\s+(?:rs\.?\s*|₹\s*|inr\s*)?[\d,.]+)?)\s+$", re.I)

# A1 is an explicit receive purpose paired with a request, or a receive imperative.
REQUEST = phrase(r"(?:click|call|download)(?: kar(?:o|ein|iye))?|tap|open|visit|whatsapp|message|reply|"
                 r"install|register|sign up|confirm|verify|accept|claim|collect|withdraw|activate|unlock|"
                 r"share|submit|fill|complete|update")
PURPOSE = phrase(r"(?:to|and) (?:receive|get|claim|withdraw|collect|activate|transfer|credit|release|disburse|avail)|"
                 r"for (?:disbursal|disbursement|transfer|withdrawal|release)|"
                 r"complete the (?:transfer|disbursal|disbursement|process)|(?:paane|lene|nikalne) ke liye")
IMPERATIVE = phrase(r"(?:claim|withdraw|collect|activate|accept) (?:it|now|today|your (?:loan|amount|money|funds))")

# A3 requires a demand, as distinct from stating a fee amount.
PAY = phrase(r"pay|deposit|transfer|send|remit")
FEE = phrase(r"(?:processing|registration|file|insurance|verification|documentation|gst|stamp|security|service|activation) "
             r"(?:fee|charges?|amount|deposit)")
RELEASE = phrase(r"release|disburse|transfer|credit|get it|receive|activate|to your (?:bank|account)")
PASSIVE_FEE = phrase(r"(?:fee|charge) (?:must|has to|needs to) be paid")

# Q scopes an application reference to a particular claim.
REFERENCE = phrase(r"your (?:loan )?application|application (?=[\w-]*\d)[\w-]+|loan (?:a/c|account|acct)|"
                   r"lan[\s:#-]*[\dx]+|as per your (?:request|application)|you (?:applied|requested)")

# O requires a nearby loan word even when there is no completed state.
OFFER = phrase(r"pre[ -]?approved|eligible(?: (?:hain|ho))?|eligibility|up to (?:rs|₹|inr)|"
               r"get (?:a|an) (?:instant|personal|home|quick) loan|apply(?: kar(?:o|ein|iye))?|avail|"
               r"check (?:your )?(?:offer|limit|eligibility)|interest (?:rate )?(?:from|starting|@|as low as|of)|"
               r"\d+(?:\.\d+)?%\s*(?:p\.a\.|per annum|p\.m\.|per month)|t&cs? apply|terms and conditions apply|"
               r"offer valid|(?:instant|quick) approval|approval in \d+")


class Message:
    """Index sentence and word boundaries once. Link contents are opaque words."""
    def __init__(self, text):
        self.ends = [m.end() for m in _SENTENCE_END.finditer(text)]
        if not self.ends or self.ends[-1] < len(text):
            self.ends.append(len(text))
        self.warning = []
        self.active = []
        start = 0
        for end in self.ends:
            (self.warning if WARNING.search(text, start, end) else self.active).append((start, end))
            start = end
        # Only lexical candidates are needed; never perform public-suffix lookups.
        def opaque(match):
            core, tail = _split_tail(match.group())
            return "_" * len(core) + tail
        self.text = URL_RE.sub(opaque, text)
        self.words = [m.start() for m in re.finditer(r"\S+", self.text)]

    def hits(self, pattern):
        return tuple(m.span() for lo, hi in self.active for m in pattern.finditer(self.text, lo, hi))

    def sentence(self, start):
        return bisect_right(self.ends, start)

    def near(self, anchor):
        """Delegate the word margin to _near on a bounded slice, then include the full sentence."""
        a, b = anchor
        i = bisect_right(self.words, a) - 1
        j = bisect_left(self.words, b)
        lo = self.words[max(0, i - _WINDOW_WORDS)]
        k = j + _WINDOW_WORDS
        hi = self.words[k] if k < len(self.words) else len(self.text)
        left, right = _near(self.text[lo:hi], a - lo, b - lo)
        s = self.sentence(a)
        return min(lo + left, self.ends[s-1] if s else 0), max(lo + right, self.ends[s])

    def claim_window(self, anchor):
        s = self.sentence(anchor[0])
        return self.ends[s-1] if s else 0, self.ends[min(s+1, len(self.ends)-1)]


def neighbours(anchor, spans, window):
    """Closest contained occurrence on either side (preserves claim boundaries)."""
    split = bisect_left(spans, (anchor[0],))
    return [s for s in spans[max(0, split-1):split+1] if window[0] <= s[0] and s[1] <= window[1]]


def combined(*spans):
    return min(s[0] for s in spans), max(s[1] for s in spans)


def completed(msg, loans):
    states = []
    for a, b in msg.hits(STATE):
        # Prefix exclusions describe the same clause, never a prior sentence.
        sentence = msg.sentence(a)
        start = msg.ends[sentence - 1] if sentence else 0
        prefix = msg.text[max(start, a - 160):a]
        if msg.text[a:b].lower() == "approved" and PRE.search(prefix):
            continue
        if UNREALIZED.search(prefix) or _negated_before(msg.text, a):
            continue
        if loans and neighbours((a,b), loans, msg.near((a,b))):
            states.append((a,b))
    return tuple(states)


QUERY_BEFORE = re.compile(r"\bfor\s+queries\s+$", re.I)
QUERY_AFTER = re.compile(r"\s+for\s+queries\b", re.I)


def support_call(text, span):
    a, b = span
    return (text[a:b].lower() == "call"
            and (QUERY_BEFORE.search(text[max(0, a-50):a]) or QUERY_AFTER.match(text, b)))


def receive_pushes(msg):
    result = set(msg.hits(IMPERATIVE))
    requests = tuple(r for r in msg.hits(REQUEST) if not support_call(msg.text, r))
    for purpose in msg.hits(PURPOSE):
        # An infinitive such as "to withdraw" is a purpose, not its own request.
        left = bisect_left(requests, (purpose[0],))
        right = bisect_left(requests, (purpose[1],))
        candidates = list(requests[max(0, left-1):left]) + list(requests[right:right+1])
        if left < len(requests) and requests[left][0] == purpose[0]:
            candidates.append(requests[left])  # "complete the transfer"
        lo, hi = msg.near(purpose)
        for request in candidates:
            if lo <= request[0] and request[1] <= hi:
                result.add(combined(request, purpose))
    return tuple(sorted(result))


def fee_demands(msg):
    result = set(msg.hits(PASSIVE_FEE))
    payments = tuple(p for p in msg.hits(PAY) if not _negated_before(msg.text, p[0]))
    releases = msg.hits(RELEASE)
    for fee in msg.hits(FEE):
        window = msg.near(fee)
        for payment in neighbours(fee, payments, window):
            for release in neighbours(fee, releases, window):
                if payment != release and not (fee[0] <= payment[0] < fee[1]):
                    result.add(combined(payment, fee, release))
    return tuple(sorted(result))


def inside(spans, window):
    lo, hi = window
    for i in range(bisect_left(spans, (lo,)), len(spans)):
        a, b = spans[i]
        if a >= hi:
            break
        if b <= hi:
            return True
    return False


def detect(raw: str) -> Detection:
    msg = Message(view(raw))
    loans = msg.hits(LOAN)
    states = completed(msg, loans)
    pushes, fees, refs = receive_pushes(msg), fee_demands(msg), msg.hits(REFERENCE)
    offers = tuple(o for o in msg.hits(OFFER) if loans and neighbours(o, loans, msg.near(o)))
    windows = (msg.claim_window(d) for d in states)
    fraud = any(inside(fees, w) or (inside(pushes, w) and not inside(refs, w)) for w in windows)
    offer = bool(offers and not fraud and not pushes and not fees)
    return Detection(int(fraud), int(offer), Parts(loans, states, pushes, fees, refs, tuple(msg.warning), offers))
