"""Raise-only shop policy and cash-on-delivery rules, matched on folded text."""

import re

from shield.messages.rules import _negated, _negated_before
from textprep import _urls


NO_REFUND_REASON = "The shop states that it gives no refunds or returns under any condition, which is common in fake online shops."
COD_ADVANCE_REASON = "The seller requests advance payment for a cash-on-delivery order, for which payment is due at delivery."
COD_ADVANCE_ADVICE = "Do not pay any advance for a cash-on-delivery order."
SHOP_RULE_TAGS = {"S1": "No refund", "S2": "COD advance"}

_CLAUSE_END = re.compile(r"(?:[!?;\n\r]+|(?<!\brs)\.(?=\s|$))\s*|,?\s+\b(?:but|however|instead)\b[:,]?\s+", re.I)
_POLICY = r"(?:refunds?|returns?|cancell?ations?)"
_POLICY_LIST = rf"{_POLICY}(?:(?:\s*[,/&+]\s*|\s+(?:or|and|ya|aur)\s+){_POLICY})*"
_NO_REFUND = re.compile(
    rf"\b(?:no[ -]+{_POLICY_LIST}"
    rf"|(?:we|our (?:shop|store))\s+(?:do(?:es)? not|don['’]?t|doesn['’]?t|never|will not|won['’]?t)\s+"
    rf"(?:accept|offer|give|issue|allow|provide|process)\s+(?:any\s+)?{_POLICY_LIST}"
    rf"|{_POLICY_LIST}\s+(?:(?:is|are|will be)\s+)?(?:not|never)\s+(?:accepted|allowed|offered|available|possible|given|issued)"
    rf"|(?:no orders?|orders? (?:cannot|can't|can not))\s+(?:can\s+)?be\s+(?:returned|refund(?:ed)?|cancell?ed)"
    rf"|(?:all\s+)?(?:orders?|sales?|purchases?|products?)\s+(?:are\s+)?non[ -]?(?:refundable|returnable|cancell?able)"
    rf"|{_POLICY_LIST}\s+(?:bilkul\s+)?(?:nahi|nahin|nai)\s+(?:mile?g[ai]|milte?|hog[ai]|hote?|hai|kar(?:te|enge)|hot[ai]\s+hai))\b",
    re.I,
)
_LIMITED_POLICY = re.compile(
    r"\b(?:(?<!even )if|unless|except(?:ion[s]?)?|excluding|only|subject to|provided that|when|once|without|until"
    r"|after|beyond|within)\b"
    r"|\b(?:sale|clearance|discounted|custom|customised|customized|personalised|personalized|perishable|digital|final[ -]sale)"
    r"\s+(?:items?|products?|goods?|orders?|purchases?|stock|merchandise)\b"
    r"|\b(?:shipping|delivery|booking|service|processing|restocking|handling)\s+(?:fees?|charges?|costs?)\b"
    r"|\b(?:deposits?|down payments?|tickets?|flights?|subscriptions?)\b"
    r"|\b(?:point of no return|no return (?:on investment|value|address)|no refund (?:needed|required|requested|due|has been issued))\b",
    re.I,
)
_POLICY_EXCEPTION = re.compile(
    r"^\s*(?:[*•-]\s*)?(?:exceptions?\b|except\b|unless\b|(?:if|for)\s+(?:the\s+)?(?:wrong|damaged|defective|faulty)\b)", re.I,
)
_POLICY_OTHER_MEANING = re.compile(r"\s+(?:fees?|charges?|labels?|addresses?|form|requests?|status|pending|yet|has been|have been)\b", re.I)
_POLICY_SCOPE = re.compile(r"\s+(?:for|on|with)\s+", re.I)
_UNRESTRICTED_SCOPE = re.compile(r"(?:any|all|every)\b|(?:orders|purchases|products|items)\b(?=\s*(?:[,.:)]|$|at all\b|whatsoever\b))", re.I)
_COD_WORDS = r"(?:cod|cash[ -]+on[ -]+delivery)"
_COD = re.compile(rf"\b{_COD_WORDS}\b", re.I)
_COD_WINDOW_WORDS = 20
_FEE_WORDS = rf"(?:shipping|courier|confirmation|booking|delivery|handling|dispatch|{_COD_WORDS})\s+(?:fees?|charges?|deposits?)"
_AMOUNT = r"(?:(?:₹|\brs\.?|\binr)\s*\d+(?:[.,]\d+)*|\b\d+(?:[.,]\d+)*\s*(?:rupees?|rs)\b)"
_MONEY = re.compile(rf"\b(?:{_FEE_WORDS}|token amount|payments?|paise|paisa)\b|{_AMOUNT}", re.I)
_ADVANCE = re.compile(
    rf"\b(?:in advance|advance(?:\s+(?:payment|{_FEE_WORDS}))?|up[ -]?front|pehle"
    r"|before\s+(?:(?:the|your|we|we can|we will|we can confirm your)\s+)?(?:dispatch\w*|shipp?\w*|send\w*|delivery)"
    rf"|to\s+(?:confirm|book)\s+(?:(?:your|the|this)\s+)?(?:{_COD_WORDS}(?:\s+order)?|order)"
    rf"|(?:{_COD_WORDS}|order)\s+(?:(?:confirm|book)\s+karne|confirmation|booking)\s+ke\s+liye)\b",
    re.I,
)
_ADVANCE_PAYMENT = re.compile(
    rf"\b(?:advance|up[ -]?front)\s+(?:{_FEE_WORDS}|fees?|charges?|deposits?|payment|token amount)\b"
    r"|\b(?:an|the|small|token|thoda|thodi|kuch)\s+advance\b"
    r"(?=\s*(?:[,.:!?]|$)|\s+(?:for|on|to|before|dena|de|bhej\w*|pay)\b)"
    r"|\badvance\s+(?:dena|de\s+do|bhej(?:o|\s+do)|jama\s+karo)\b"
    r"|\btoken amount\s+(?:in advance|up[ -]?front)\b"
    r"|\badvance\s+(?:is\s+)?(?:required|mandatory|due|payable)\b"
    rf"|\badvance\s*[:=-]?\s*{_AMOUNT}|{_AMOUNT}\s+advance\b",
    re.I,
)
_PAY = re.compile(
    r"\b(?:(?P<payment_verb>pay(?:\s+(?:mat\s+)?kar(?:o|na|\s+do))?|prepay"
    r"|jama\s+(?:mat\s+)?kar(?:o|na|\s+do)|(?:must|needs? to) be paid)"
    r"|send|transfer|deposit|remit|payable|required|mandatory|due"
    r"|bhej(?:o|\s+(?:do|dena|kar)|dena|iye|ein)|bhar\s+(?:do|dena)|de\s+do|dena|dijiye)\b",
    re.I,
)
_BEFORE_PAY = re.compile(r"\b(?:need not|without|instead of|mat|nahi|nahin|nai)\s+(?:\w+\s+){0,2}$", re.I)
_ADVANCE_DENIED = re.compile(
    r"\b(?:no|zero|without|avoid)\s+(?:\w+\s+){0,2}(?:advance|up[ -]?front)\b"
    r"|\b(?:advance|up[ -]?front)\b[,.:=-]?(?:\s+\S+){0,8}?\s+(?:not\s+(?:needed|required|payable)|optional|waived|nahi|nahin)\b"
    r"|\b(?:no need for|do not require|does not require|never require)\s+.{0,30}\b(?:advance|up[ -]?front)\b"
    r"|\bif you (?:prefer|choose|wish|want)\b",
    re.I,
)
_PREPAID_DISCOUNT = re.compile(
    r"\b(?:discount|save|off|cashback|waived|free shipping)\b.{0,70}\b(?:prepaid|prepay|pay (?:online|in advance|up[ -]?front))\b"
    r"|\b(?:prepaid|prepay|pay (?:online|in advance|up[ -]?front))\b.{0,70}\b(?:discount|save|off|cashback|waived|free shipping)\b",
    re.I,
)
_PREPAID_ORDER = re.compile(r"\bprepaid\s+(?:orders?|checkouts?|payments?|option)\b", re.I)
_ADVICE = re.compile(
    r"\b(?:scammers?|fraudsters?|beware|watch out)\b|\b(?:if|when)\b.{0,45}\b(?:seller|shop|someone|anyone)\s+(?:asks?|requests?|demands?)\b",
    re.I,
)
_FEE_AT_DELIVERY = re.compile(
    rf"\b{_FEE_WORDS}\b(?:\s*(?:of\s+)?{_AMOUNT})?\s+"
    r"(?:(?:is|are|will be)\s+)?(?:(?:payable|paid|due|collected|charged)\s+(?:only\s+)?(?:at|on|upon)\s+delivery"
    r"|(?:added|included)\s+(?:in|to)\s+(?:(?:your|the)\s+)?(?:final\s+)?bill)\b",
    re.I,
)
_PAY_AT_DELIVERY = re.compile(r"^(?:[^,]|(?<=\d),(?=\d))*?\b(?:at|on|upon)\s+delivery\b", re.I)
_BALANCE = re.compile(r"\b(?:and|then)\b", re.I)


def _no_refund(clause, following):
    match = _NO_REFUND.search(clause)
    if not match or _LIMITED_POLICY.search(clause) or _POLICY_EXCEPTION.match(following):
        return None
    if _POLICY_OTHER_MEANING.match(clause, match.end()):
        return None
    scope = _POLICY_SCOPE.match(clause, match.end())
    if scope and not _UNRESTRICTED_SCOPE.match(clause, scope.end()):
        return None
    # The policy contains its own negation. Check only for language negating the policy itself.
    if _negated_before(clause, match.start()):
        return None
    return match.span()


def _cod_advance(clause):
    timing = _ADVANCE.search(clause)
    if (not timing or _ADVANCE_DENIED.search(clause) or _PREPAID_ORDER.search(clause) or _PREPAID_DISCOUNT.search(clause)
            or _ADVICE.search(clause) or _FEE_AT_DELIVERY.search(clause)):
        return None
    specified_advance = _ADVANCE_PAYMENT.search(clause)
    actions = list(_PAY.finditer(clause))
    if not actions:
        return specified_advance.span() if specified_advance and not _negated(clause, specified_advance) else None
    payment = specified_advance or _MONEY.search(clause)
    for action in actions:
        if _negated(clause, action) or _BEFORE_PAY.search(clause[:action.start()]):
            continue
        until_balance = _BALANCE.split(clause[action.end():], maxsplit=1)[0]
        if _PAY_AT_DELIVERY.search(_COD.sub("", until_balance)):
            continue
        start, end = min(action.start(), timing.start()), max(action.end(), timing.end())
        if payment:
            payment_start, payment_end = min(start, payment.start()), max(end, payment.end())
            if len(clause[payment_start:payment_end].split(maxsplit=_COD_WINDOW_WORDS)) <= _COD_WINDOW_WORDS:
                return payment_start, payment_end
        # Explicit payment verbs are sufficient. Measure proximity in words so a long amount cannot push the timing out of range.
        if action["payment_verb"] and len(clause[start:end].split(maxsplit=_COD_WINDOW_WORDS)) <= _COD_WINDOW_WORDS:
            return start, end
    return None


def _hit(text, code, name, reason, span):
    return {"code": code, "id": f"rule.shop_{name}", "floor": 1, "tag": SHOP_RULE_TAGS[code],
            "title": reason, "span": span, "quote": text[span[0]:span[1]]}


def shop_rule_hits(text):
    """Return the first evidence span for each shop rule on the supplied text."""
    has_policy = _NO_REFUND.search(text) is not None
    has_cod = _COD.search(text) is not None
    if not has_policy and not has_cod:
        return []
    # Link paths can contain words such as "no-refund". Blank them without moving any evidence offsets.
    prose = text
    for start, end, _ in _urls(text):
        prose = prose[:start] + " " * (end - start) + prose[end:]
    ends = [(m.start(), m.end()) for m in _CLAUSE_END.finditer(prose)]
    starts = [0, *(end for _, end in ends)]
    stops = [*(start for start, _ in ends), len(text)]
    clauses = [prose[start:stop] for start, stop in zip(starts, stops)]
    no_refund = cod_advance = None
    for index, clause in enumerate(clauses):
        start = starts[index]
        previous = clauses[index - 1] if index else ""
        following = clauses[index + 1] if index + 1 < len(clauses) else ""
        scoped_heading = previous.rstrip().endswith(":") and _LIMITED_POLICY.search(previous)
        if has_policy and no_refund is None and not scoped_heading and (span := _no_refund(clause, following)):
            no_refund = _hit(text, "S1", "no_refund", NO_REFUND_REASON, (start + span[0], start + span[1]))
        # COD is often a heading or the previous chat sentence. Keep the payment and timing together in one clause.
        if (has_cod and cod_advance is None
                and (_COD.search(clause)
                     or _COD.search(" ".join(previous.rsplit(maxsplit=_COD_WINDOW_WORDS)[-_COD_WINDOW_WORDS:]))
                     or _COD.search(" ".join(following.split(maxsplit=_COD_WINDOW_WORDS)[:_COD_WINDOW_WORDS])))
                and (span := _cod_advance(clause))):
            cod_advance = _hit(text, "S2", "cod_advance", COD_ADVANCE_REASON, (start + span[0], start + span[1]))
        if (no_refund or not has_policy) and (cod_advance or not has_cod):
            break
    return [hit for hit in (no_refund, cod_advance) if hit is not None]
