"""Entry points of the payments checker (docs/plans/multi_input.md 3.1, 3.4, 3.5): details of a UPI payment or request -> a schema-6 Report, rules only.

    check(PaymentInput)              the details, field by field (the Payment tab)
    check_text(text, started=None)   one pasted text: a UPI ID alone, or a payment-request text (plan 3.1)
    payment_proof()                  "a screenshot of a payment": a fixed answer, nothing is read (UP19)

Offline by construction: no network, no DNS, no file reads at check time, no link is opened. The rules are in rules.py; this module decides the level, builds
the evidence, reasons, advice, risk meter and the "Payment details" fact sheet, and nothing else. Nothing from the input is logged or put into an error.

Level (plan 2.4 / D29.2): every rule is a floor (raise-only). With no rule hit the base is Can't judge, because only the payment app can show who owns an ID.
UP15: the user says they started it AND nothing at all looked wrong (no caution or danger evidence, no link in the text) -> No warning signs found.
"""
import re

from shield.contracts import Details, Effect, Evidence, Fact, InputKind, Level, Meta, Report
from shield.core.advice import advice_for
from shield.core.fold import FOLD_LINE, FOLD_TAG, fold
from shield.core.report import reasons_from
from shield.core.risk import risk_score
from shield.transactions import handles
from shield.transactions.models import PaymentInput
from shield.transactions.rules import LIKELY, SUSPICIOUS, Hit, View, evaluate, looks_like_request
from shield.transactions.vpa import Vpa, find_upi_ids, parse_upi_id, phone_number
from textprep import extract_urls

MAX_TOKEN_CHARS = 1000   # a single token with an @ up to this long is read as a (maybe malformed) UPI ID; a longer one is just text
MAX_IDS = 3   # a request text names one payee; more than three IDs in a text are not judged (the first three are)

# Fixed sentences for the cases no rule decides (formal; every one is also an Evidence title, so <= 120 characters).
OWNER_UNKNOWN = "Nothing in this ID looks wrong, but only your payment app can show who owns it."
MALFORMED = "This does not look like a UPI ID. A UPI ID has the form name@bank."
NO_ID = "No UPI ID was found in this text. Only your payment app can show who you would pay."
EMPTY = "Enter a UPI ID or the details of the payment request to check."
LINK_UNCHECKED = "This text contains a link, which this check does not open or rate. Check it in the Link tab."
STARTED_OK = "You started this request. Nothing else in it looks wrong."
PROOF = "A screenshot cannot prove a payment."
SHEET_NOTE = "Nothing in this sheet was fetched or looked up. The checks ran on this device, and no bank, registry or website was contacted."
LEGITIMACY_WARNING = "A registered name or merchant status does not prove legitimacy. Scammers may use mule accounts."
REGISTERED_NAME_UNAVAILABLE = "Not retrieved. Check the registered name in your UPI app's Pay to UPI ID screen and stop before paying."
_AMOUNT = re.compile(r"(?:rs\.?|inr|₹)?\s*[0-9][0-9,]{0,14}(?:\.[0-9]{1,2})?", re.I)
_BUSINESS_WORD = re.compile(r"\b(Pvt|Ltd|LLP|Enterprises|Traders|Stores)\b", re.I)


# ---------------------------------------------------------------- evidence and reasons
def _evidence(h: Hit) -> Evidence:
    return Evidence(id=h.id, module="transactions", effect=h.effect, title=h.title[:120], detail=h.detail, quote=h.quote, span=h.span, tag=h.tag[:24])


def _fixed(id_: str, effect: Effect, title: str, tag: str) -> Evidence:
    return Evidence(id=id_, module="transactions", effect=effect, title=title, tag=tag)


def _order(hits: list[Hit]) -> list[Hit]:
    """Strongest first (Likely floor, Suspicious floor, caution, then facts); within a band the rule table's order. Stable, so the same input always lists the same."""
    band = lambda h: 0 if h.floor == LIKELY else 1 if h.floor == SUSPICIOUS else 2 if h.effect in (Effect.DANGER, Effect.CAUTION) else 3   # noqa: E731
    return sorted(hits, key=band)


# ---------------------------------------------------------------- the fact sheet (plan 3.5)
def _fact(key: str, label: str, value: str | None, effect: Effect = Effect.NEUTRAL, why: str | None = None, status: str = "ok", source: str | None = None) -> Fact:
    return Fact(key=key, label=label, value=None if value is None else value[:200], effect=effect, why=why, status=status, source=source)


def _recipient_type(p: PaymentInput, vpa: Vpa | None) -> Fact:
    """Presentation only: use existing fields, never add a detection hit or a level.

    No MCC or QR name is extracted by the current engine. Do not read either from
    text, notes or upi:// parameters here; that belongs to a later slice.
    """
    business = _BUSINESS_WORD.search(p.payee_name or "")
    if business:
        return _fact("recipient_type", "Recipient type", "Appears to be a business", Effect.UNKNOWN,
                     f"Business word '{business.group(0)}' in the supplied payee name — unverified. "
                     "A business word does not establish business registration.", source="Supplied payee name")
    if vpa is not None and phone_number(vpa):
        return _fact("recipient_type", "Recipient type", "Appears to be a person", Effect.UNKNOWN,
                     "Mobile-number-style value before @; no business evidence found — unverified. "
                     "This does not establish ownership or that the holder is an individual.", source="UPI ID local part")
    return _fact("recipient_type", "Recipient type", "Unknown", Effect.UNKNOWN,
                 "No recipient-type evidence is available from the existing fields.", status="skipped")


def _identity_facts(p: PaymentInput, vpa: Vpa | None) -> list[Fact]:
    listed = handles.lookup(vpa.typed_handle) if vpa is not None else None
    if listed:
        if handles.kind(vpa.typed_handle) == "bank":
            association = _fact("handle", "handle suffix (inferred from handle)", listed, Effect.UNKNOWN,
                                "This suffix is associated with a bank name. It does not show the linked bank.", source=handles.SOURCE)
        else:
            association = _fact("handle", "Payment app (inferred from handle)", listed, Effect.UNKNOWN,
                                f"Local handle mapping for @{vpa.typed_handle} — unverified. This association does not identify the linked bank.",
                                source=handles.SOURCE)
    else:
        why = "There is no valid UPI ID to read a handle from." if vpa is None else (
            "The local handle mapping is not loaded." if not handles.HANDLES else "No association is available in the existing local handle mapping.")
        association = _fact("handle", "Payment app (inferred from handle)", "Unknown", Effect.UNKNOWN, why, status="skipped")
    facts = [association, _fact("linked_bank", "Linked bank", "Not verified", Effect.UNKNOWN, status="skipped"), _recipient_type(p, vpa)]
    if p.payee_name:
        facts.append(_fact("payee_name", "Supplied payee name", p.payee_name, Effect.UNKNOWN,
                           "Supplied with the payment details; not independently verified.", source="Supplied payment metadata"))
    # The current input model has neither a QR name nor an MCC. Show their absence
    # explicitly; a supplied name must never be relabelled as QR or registered data.
    facts.extend([
        _fact("qr_name", "QR name", "Unavailable", Effect.UNKNOWN, "No QR name was extracted.", status="skipped"),
        _fact("mcc", "MCC", "Unavailable", Effect.UNKNOWN, "No merchant code was extracted.", status="skipped"),
        _fact("registered_name", "Registered name", REGISTERED_NAME_UNAVAILABLE, Effect.UNKNOWN, status="skipped"),
    ])
    return facts


def _facts(p: PaymentInput, vpa: Vpa | None, id_shown: str | None, is_request: bool) -> list[Fact]:
    facts = [_fact("type", "Type", "Payment request" if is_request else "UPI ID",
                   why="Approving a collect request sends money from your account." if p.request_kind == "collect" else None)]
    if id_shown is not None:
        facts.append(_fact("upi_id", "UPI ID", id_shown if vpa else id_shown[:100], Effect.NEUTRAL if vpa else Effect.UNKNOWN,
                           None if vpa else "It is not in the name@handle form."))
    facts.extend(_identity_facts(p, vpa))
    if p.amount:
        ok = bool(_AMOUNT.fullmatch(p.amount.strip()))
        facts.append(_fact("amount", "Amount", p.amount.strip(), Effect.NEUTRAL if ok else Effect.UNKNOWN, None if ok else "This is not a plain amount."))
    if p.note:
        facts.append(_fact("note", "Note", p.note, Effect.UNKNOWN, "Written by whoever sent it."))
    return facts


# ---------------------------------------------------------------- the check
def _views(p: PaymentInput) -> tuple[View, View, tuple[Vpa, ...], bool, str | None, bool]:
    """(raw view, folded view, the IDs judged, id_from_field, the ID field as typed or None, malformed)."""
    if p.upi_id is not None:
        v = parse_upi_id(p.upi_id)
        vpas, from_field, malformed = ((v,) if v else ()), True, v is None
    else:
        vpas, from_field, malformed = tuple(find_upi_ids(p.text or "")[:MAX_IDS]), False, False
    parts = [x for x in (p.text, p.note, p.payee_name) if x]
    raw = "\n".join(parts)          # the pasted text comes first, so a position inside it is a position in `text`
    folded, fmap = fold(raw)
    text_len = len(p.text) if p.text else 0
    is_request = p.request_kind == "collect" or (p.request_kind is None and looks_like_request(folded))
    # UP13 keeps its existing kind-sensitive predicate above. Only request text (or
    # an explicit collect) may use the started answer; report input is just routing.
    started_request = p.request_kind == "collect" or (not raw.lstrip().lower().startswith("upi://") and looks_like_request(folded))
    started = p.started if started_request else None
    mk = lambda corpus, fm, fo: View(vpas, from_field, corpus, raw, text_len, fm, fo, is_request, started)   # noqa: E731
    return mk(raw, None, False), mk(folded, fmap, True), vpas, from_field, p.upi_id, malformed


def check(p: PaymentInput) -> Report:
    """The Report for one payment or payment request. See the module docstring for the level rules; schema 6, module transactions, input upi_id or payment_request."""
    raw_v, fold_v, vpas, _, id_field, malformed = _views(p)
    hits = evaluate(fold_v)
    raw_codes = {h.code for h in evaluate(raw_v)}
    fold_only = [h for h in hits if h.code not in raw_codes and (h.floor or h.effect in (Effect.DANGER, Effect.CAUTION))]
    corpus_given = bool(fold_v.corpus)
    has_link = bool(extract_urls(raw_v.raw_corpus)) if corpus_given else False
    nothing_given = not (p.upi_id or p.text or p.note or p.payee_name or p.amount or p.request_kind)

    floor = max((h.floor for h in hits if h.floor), default=None)
    warned = any(h.effect in (Effect.DANGER, Effect.CAUTION) for h in hits)
    ordered = _order(hits)
    evidence = [_evidence(h) for h in ordered]
    if fold_only:
        evidence.append(Evidence(id="fold.hidden", module="transactions", effect=Effect.CAUTION if floor else Effect.NEUTRAL, title=FOLD_LINE["en"], tag=FOLD_TAG,
                                 detail="Matched only after look-alike letters or invisible characters were undone: " + ", ".join(h.code for h in fold_only) + "."))

    if floor is not None:
        level = Level.LIKELY_SCAM if floor >= LIKELY else Level.SUSPICIOUS
        reasons = reasons_from(evidence, [], level)
        if fold_only and level in (Level.LIKELY_SCAM, Level.SUSPICIOUS):   # the closing disguise line takes the last place of three, like the message path
            reasons = [r for r in reasons if r != FOLD_LINE["en"]][:2] + [FOLD_LINE["en"]]
    elif fold_v.started is True and not malformed and not nothing_given and not warned and not has_link and (vpas or corpus_given):   # UP15
        level, reasons = Level.NO_WARNING_SIGNS, [STARTED_OK]
        evidence.append(_fixed("rule.upi_started", Effect.REASSURING, STARTED_OK, "You started it"))
    else:
        level = Level.CANT_JUDGE
        reasons = reasons_from(evidence, [], level) if warned else []
        reasons = [] if reasons == ["Too little text to judge"] else reasons
        extra: list[tuple[str, str]] = []
        if nothing_given:
            extra.append(("rule.upi_empty", EMPTY))
        elif malformed:
            extra.append(("rule.upi_malformed", MALFORMED))
        elif not vpas:
            extra.append(("rule.upi_no_id", NO_ID))
        if has_link:
            extra.append(("rule.upi_link_unchecked", LINK_UNCHECKED))
        if vpas and not malformed and not has_link:
            extra.append(("rule.upi_owner_unknown", OWNER_UNKNOWN))
        for id_, text in extra:
            evidence.append(_fixed(id_, Effect.UNKNOWN, text, "Owner not known" if id_.endswith("owner_unknown") else "Cannot judge"))
            if text not in reasons:
                reasons.append(text)
        reasons = reasons[:3]
    if level in (Level.LIKELY_SCAM, Level.SUSPICIOUS) and malformed:   # the ID is wrong too, but the warning is the verdict; keep the fact visible without making it a reason
        evidence.append(_fixed("rule.upi_malformed", Effect.UNKNOWN, MALFORMED, "Malformed ID"))

    is_request = fold_v.is_request
    kind: InputKind = "payment_request" if (is_request or p.text or p.note or p.payee_name or p.amount or p.request_kind) else "upi_id"
    first = vpas[0] if vpas else None
    details = Details(kind="payment", title="Payment details", facts=_facts(p, first, first.shown if first else id_field, kind == "payment_request"),
                      note=f"{SHEET_NOTE} {LEGITIMACY_WARNING}")
    return Report(module="transactions", input=kind, level=level, evidence=evidence, reasons=reasons, advice=advice_for(level, None, input=kind),
                  risk_score=risk_score(level, None, None), details=details, meta=Meta())


def check_text(text: str | None, started: bool | None = None) -> Report:
    """One pasted text. A single token with an @ (well formed or not) is checked as
    the ID; anything else enters the text rules. Only request-shaped text honours
    started. Raises PaymentInputError if the text is too long (5,000 characters)."""
    t = text or ""
    s = t.strip()
    if s.lower().startswith("upi:"):
        from shield.qr.payload import payment
        return payment(s)
    if s and len(s) <= MAX_TOKEN_CHARS and not any(c.isspace() for c in s) and any(c in "@＠﹫" for c in s):
        return check(PaymentInput.build(upi_id=t, started=started))
    return check(PaymentInput.build(text=t, started=started))


def payment_proof() -> Report:
    """UP19: "a screenshot of a payment". Always Can't judge, with a fixed reason and advice. Nothing is read, so there is nothing to log."""
    return Report(module="transactions", input="payment_proof", level=Level.CANT_JUDGE,
                  evidence=[_fixed("rule.upi_payment_proof", Effect.UNKNOWN, PROOF, "No proof")], reasons=[PROOF],
                  advice=advice_for(Level.CANT_JUDGE, None, input="payment_proof"),
                  details=Details(kind="payment", title="Payment details", facts=_identity_facts(PaymentInput(), None),
                                  note=f"{SHEET_NOTE} {LEGITIMACY_WARNING}"), meta=Meta())
