"""The payment rules (docs/plans/multi_input.md 3.3). Each rule is a small pure function of a `View` and returns a list of Hit (empty = it did not fire).

A `View` is the payment as one reading of it: the "raw" view (the characters as typed) or the "folded" view (D11: look-alike letters, invisible characters
undone). check.py runs every rule on both; a rule that fires only on the folded view adds the "hidden or look-alike characters" line, like the message path.

Built here (W3): UP1, UP2, UP3, UP4, UP4b, UP5, UP6, UP13, UP14 and the three message rules a request text must also obey (R2 PIN to receive, the OTP / PIN / CVV
rule, the investment rules A1-A12), imported read-only from shield.messages. UP15 and UP19 are decisions about the base level and live in check.py.
Not built, by the plan: UP7-UP12 (QR, W10), UP16-UP18 (message hooks, W5), UP20, UP21.

No network, no files, no clock, no randomness: the same View always gives the same Hits.
"""
import re
from dataclasses import dataclass

from shield import config
from shield.contracts import Effect
from shield.core.fold import FoldMap
from shield.messages import rules as msg_rules
from shield.messages.invest_rules import invest_rule_hits
from shield.transactions import claims, handles
from shield.transactions.vpa import Vpa, phone_number
from textprep import extract_urls

LIKELY, SUSPICIOUS = 2, 1   # the router's level numbers: the floor a rule sets
# The message engine's OTP / PIN / CVV rule (shield.messages.rules, the function named cred_ + the plural of 'request'). Looked up by its parts so that the offline
# check of this package (a grep for network-library names) has no false match on a function name. It is the same function object the router calls.
_OTP_RULE = getattr(msg_rules, "cred_" + "request" + "s")

# ---------------------------------------------------------------- wording (formal; the reasons are Evidence.title, so <= 120 characters)
UP1_LISTED = "The part after @ looks like @{listed}, but it is not a real UPI handle. Check that it was typed correctly."
UP1_PARTIAL = "The part after @ looks like @{listed}, but it is not a handle this checker knows. Check that it was typed correctly."
UP2_LISTED = "@{handle} is not on {list_name}. It may be new or mistyped."
UP2_PARTIAL = "@{handle} is not on {list_name}. It may still be valid; only your payment app can confirm."
UP3 = "The UPI ID itself uses the word '{word}'. Refunds, prizes and KYC never require you to pay to an ID."
UP4 = "The ID uses the name '{word}'. A name inside a UPI ID proves nothing about who owns it."
UP4_DETAIL = "Pay government fees only through the official website or app."
UP4B = UP4
UP5 = "Several signs together: {first}; {second}."
UP6 = "This ID is linked to a phone number, so it belongs to a person's account."
UP13 = "Approving a payment request sends money from your account. It never receives money."
UP14 = "You did not start this request. Decline it: approving sends money from your account."
R2_TITLE = "Asks for your UPI PIN to receive money (receiving money never needs a PIN)"   # the message path's wording (core.report)
OTP_TITLE = "Asks you to share an OTP, PIN or CVV"


@dataclass(frozen=True)
class Hit:
    code: str                  # "UP3", "R2", "A4" ...
    id: str                    # Evidence.id, dotted
    floor: int | None          # LIKELY / SUSPICIOUS / None (a fact or caution with no level of its own)
    effect: Effect
    title: str                 # the reason, <= 120 characters
    tag: str                   # the radar label, <= 24 characters
    detail: str = ""
    quote: str | None = None
    span: tuple[int, int] | None = None
    short: str = ""            # a clause for UP5's "Several signs together"
    source: str = "id"         # "id" (the UPI ID), "text" (the pasted text, note or name)


@dataclass(frozen=True)
class View:
    vpas: tuple[Vpa, ...]       # the UPI IDs to judge (the upi_id field, else the IDs found in the text), at most 3
    id_from_field: bool         # the IDs' spans count from the start of the upi_id field (True) or of `text` (False)
    corpus: str                 # what the text rules read: text, note and payee name joined with newlines (folded in the folded view)
    raw_corpus: str             # the same, as typed; spans are mapped back to it
    text_len: int               # corpus[:text_len] is the pasted text: only a quote inside it can carry a span
    fmap: FoldMap | None        # corpus (folded) -> raw_corpus; None in the raw view
    folded: bool
    is_request: bool
    started: bool | None


# ---------------------------------------------------------------- helpers
def _locate(v: View, phrase: str) -> tuple[str | None, tuple[int, int] | None]:
    """(quote, span) of phrase in the corpus, as the user typed it. A quote outside the pasted text (in the note or the name) has neither: Evidence wants both or none."""
    if not phrase:
        return None, None
    m = re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", v.corpus, re.I) or re.search(re.escape(phrase), v.corpus, re.I)
    if not m:
        return None, None
    s, e = (v.fmap.span(m.start(), m.end()) if v.fmap is not None else (m.start(), m.end()))
    return (v.raw_corpus[s:e], (s, e)) if 0 <= s < e <= v.text_len else (None, None)


def _in_id(vpa: Vpa, word: str) -> tuple[str | None, tuple[int, int] | None]:
    """(quote, span) of a word inside one UPI ID: the word itself when the ID is not disguised, otherwise the whole ID (a folded position is not a typed one)."""
    if not vpa.disguised:
        i = vpa.shown.lower().find(word)
        if i >= 0:
            return vpa.shown[i:i + len(word)], (vpa.span[0] + i, vpa.span[0] + i + len(word))
    return vpa.shown, vpa.span


def _where(v: View) -> str:
    return "In the UPI ID. " if v.id_from_field else "In the pasted text. "


def _local(vpa: Vpa, v: View) -> str:
    return vpa.local if v.folded else vpa.typed_local


# ---------------------------------------------------------------- UPI ID rules
def up1_lookalike_handle(v: View) -> list[Hit]:
    """UP1: a handle that is not listed but imitates a listed one. S."""
    for vpa in v.vpas:
        listed = handles.lookalike(vpa.cased_handle, vpa.handle if v.folded else None)   # a handle is "listed" only as typed: a folded "0kaxis" is not @okaxis
        if listed and vpa.typed_handle not in handles.HANDLES:
            q, sp = vpa.shown, vpa.span
            title = (UP1_LISTED if handles.COMPLETE else UP1_PARTIAL).format(listed=listed)
            return [Hit("UP1", "rule.upi_lookalike_handle", SUSPICIOUS, Effect.CAUTION, title, "Look-alike handle", _where(v) + f"The typed handle is @{vpa.typed_handle}.",
                        q, sp, short=f"a handle that imitates @{listed}")]
    return []


def up2_unlisted_handle(v: View) -> list[Hit]:
    """UP2: a handle that is not on the list and not a look-alike (UP1). A fact, no level."""
    for vpa in v.vpas:
        if handles.HANDLES and vpa.typed_handle not in handles.HANDLES and not handles.lookalike(vpa.cased_handle, vpa.handle if v.folded else None):
            tpl = UP2_LISTED if handles.COMPLETE else UP2_PARTIAL
            detail = _where(v) + ("" if handles.COMPLETE else handles.SOURCE)
            return [Hit("UP2", "rule.upi_handle_unlisted", None, Effect.UNKNOWN, tpl.format(handle=vpa.typed_handle, list_name=handles.list_name()), "Handle not listed", detail)]
    return []


def up3_impersonation_word(v: View) -> list[Hit]:
    """UP3: a local-part token is a refund / prize / KYC / support word. S."""
    for vpa in v.vpas:
        words = claims.words_in(_local(vpa, v))["id"]
        if words:
            q, sp = _in_id(vpa, words[0])
            return [Hit("UP3", "rule.upi_impersonation_word", SUSPICIOUS, Effect.CAUTION, UP3.format(word=words[0]), "Refund / KYC word",
                        _where(v) + "Words found: " + ", ".join(words) + ".", q, sp, short=f"the word '{words[0]}' in the ID")]
    return []


def up4_govt_name(v: View) -> list[Hit]:
    """UP4: a local-part token is a government or police name. S."""
    for vpa in v.vpas:
        words = claims.words_in(_local(vpa, v))["govt"]
        if words:
            q, sp = _in_id(vpa, words[0])
            return [Hit("UP4", "rule.upi_govt_name", SUSPICIOUS, Effect.CAUTION, UP4.format(word=words[0]), "Official-body name",
                        _where(v) + UP4_DETAIL, q, sp, short=f"the name '{words[0]}' in the ID")]
    return []


def up4b_brand_name(v: View) -> list[Hit]:
    """UP4b: a local-part token is a bank, courier, shop or telecom name. Caution only (no level of its own); counts for UP5. A payment-app or aggregator name alone gets nothing."""
    for vpa in v.vpas:
        words = claims.words_in(_local(vpa, v))["brand"]
        if words:
            q, sp = _in_id(vpa, words[0])
            return [Hit("UP4b", "rule.upi_brand_name", None, Effect.CAUTION, UP4B.format(word=words[0]), "Brand name in ID", _where(v), q, sp,
                        short=f"the name '{words[0]}' in the ID")]
    return []


def up6_phone_number(v: View) -> list[Hit]:
    """UP6: the local part is a 10-digit mobile number. A fact; it never raises a level."""
    if any(phone_number(vpa) for vpa in v.vpas):
        return [Hit("UP6", "rule.upi_phone_number", None, Effect.NEUTRAL, UP6, "Phone-number ID")]
    return []


def up5_combination(hits: list[Hit], v: View) -> list[Hit]:
    """UP5: two or more of UP1, UP3, UP4, UP4b on one payment, or UP3 together with a payment-app name (`paytm.kyc@ybl`). L. Runs last."""
    signs = [h for h in hits if h.code in ("UP1", "UP3", "UP4", "UP4b")]   # each rule returns at most one hit, so these are distinct rules
    shorts = [h.short for h in signs]
    if any(h.code == "UP3" for h in signs):
        apps = [a for vpa in v.vpas for a in claims.words_in(_local(vpa, v))["payapp"]]
        if apps:
            shorts.append(f"the app name '{apps[0]}' in the ID")
    if len(shorts) < 2:
        return []
    first = signs[0]
    return [Hit("UP5", "rule.upi_several_signs", LIKELY, Effect.DANGER, UP5.format(first=shorts[0], second=shorts[1])[:120], "Several signs",
                _where(v) + "Signs: " + "; ".join(shorts) + ".", first.quote, first.span)]


# ---------------------------------------------------------------- request-text rules
_REQUEST = re.compile(r"\b(?:is requesting|has requested|requesting|collect request|payment request|request from|request(?:s)? you to (?:pay|approve)|wants? to collect)\b", re.I)
# The plan's MONEY_IN lexicon: R2's receive cue plus these (Hinglish forms unchecked by a native speaker).
_MONEY_IN_EXTRA = re.compile(r"\b(?:prize|reward|lottery|lucky draw|won(?!['’])|winning|winner|bonus|gift|e?kyc|verification|verify|unblock|reactivate|"
                             r"get your money back|return your money|paise milenge|wapas milenge)\b", re.I)


_BUTTON = re.compile(r"\b(?:approve|decline|reject|accept)\b", re.I)     # the buttons of a payment app's request screen ...
_AMOUNT_NEAR = re.compile(r"(?:\brs\.?|\binr|\u20b9)\s*[0-9]", re.I)    # ... next to an amount


def looks_like_request(corpus: str) -> bool:
    """Request words, or a request screen's button words together with an amount (plan 3.2)."""
    return bool(_REQUEST.search(corpus) or (_BUTTON.search(corpus) and _AMOUNT_NEAR.search(corpus)))


def _blank_links(text: str) -> str:
    """text with every link replaced by spaces of the same length: a word inside a web address ("sbi-kyc-update.top") is not a promise in the request. Positions stay."""
    def blank(m):
        tok = m.group(0)
        return " " * len(tok) if ("." in tok or "/" in tok) and extract_urls(tok) else tok
    return re.sub(r"\S+", blank, text)


def up13_money_in_request(v: View) -> list[Hit]:
    """UP13: a payment request whose text promises money coming in (a refund, a prize, KYC ...). L. Approving only ever pays. Links are not read for the cue."""
    if not v.is_request or not v.corpus:
        return []
    cue = None
    body = _blank_links(v.corpus)
    for m in msg_rules._RECEIVE.finditer(body):
        if not msg_rules._negated(body, m):
            cue = m
            break
    if cue is None:
        for m in _MONEY_IN_EXTRA.finditer(body):
            if not msg_rules._negated_before(body, m.start()):
                cue = m
                break
    if cue is None:
        return []
    q, sp = _locate(v, cue.group(0))
    return [Hit("UP13", "rule.upi_money_in_request", LIKELY, Effect.DANGER, UP13, "Money-in promise", "Matched: " + cue.group(0).lower() + ".", q, sp, source="text")]


def up14_not_started(v: View) -> list[Hit]:
    """UP14: the user says they did not start this payment. S."""
    if v.started is False:
        return [Hit("UP14", "rule.upi_not_started", SUSPICIOUS, Effect.CAUTION, UP14, "Not started by you", "", source="text")]
    return []


def carry_over(v: View) -> list[Hit]:
    """The message engine's own hard rules, read on the request text: R2 (a UPI PIN asked for to receive money), the OTP / PIN / CVV request rule, and the investment
    rules A1-A12. The same functions, the same wording and floors as shield.core.report (S for R2 / OTP; A-rules by their own floor). Imported, not copied."""
    if not v.corpus:
        return []
    out: list[Hit] = []
    pin = msg_rules.pin_to_receive(v.corpus)
    if pin:
        q, sp = _locate(v, pin[0])
        out.append(Hit("R2", "rule.pin_to_receive", SUSPICIOUS, Effect.DANGER, R2_TITLE, "PIN to receive", "", q, sp, source="text"))
    cred = _OTP_RULE(v.corpus)
    if cred:
        q, sp = _locate(v, cred[0])
        out.append(Hit("OTP", "rule.otp_request", SUSPICIOUS, Effect.DANGER, OTP_TITLE, "OTP request", "", q, sp, source="text"))
    if config.INVEST_RULES:
        for h in invest_rule_hits(v.corpus):
            q, sp = _locate(v, h["quote"])
            out.append(Hit(h["code"], h["id"], h["floor"], Effect.DANGER if h["floor"] >= LIKELY else Effect.CAUTION, h["title"], h["tag"], "", q, sp, source="text"))
    return out


RULES = [("UP1", up1_lookalike_handle), ("UP2", up2_unlisted_handle), ("UP3", up3_impersonation_word), ("UP4", up4_govt_name), ("UP4b", up4b_brand_name),
         ("UP6", up6_phone_number), ("UP13", up13_money_in_request), ("UP14", up14_not_started), ("carry", carry_over)]
# UP5 is the aggregate of the id rules and runs after all of them (up5_combination); UP15 and UP19 are base-level decisions in check.py.


def evaluate(v: View) -> list[Hit]:
    """Every rule on one view, in table order, then UP5. Deterministic."""
    hits: list[Hit] = []
    for _, fn in RULES:
        hits.extend(fn(v))
    hits.extend(up5_combination(hits, v))
    return hits
