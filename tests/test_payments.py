import json, os, re, socket, sys
import pytest
HERE = os.path.dirname(os.path.abspath(globals().get("__file__", "tests/test_payments.py")))   # exec()-ed from the project root there is no __file__
sys.path[:0] = [os.path.join(HERE, "..", "src"), HERE]
from shield.contracts import Effect, Level, Report
from shield.core.advice import PAYMENT_ADVICE, PAYMENT_PROOF_ADVICE
from shield.transactions import PaymentInput, PaymentInputError, check, check_text, handles, payment_proof
from shield.transactions import rules as pay_rules
from shield.transactions.check import LEGITIMACY_WARNING, REGISTERED_NAME_UNAVAILABLE

# python tests/test_payments.py   (from the project root; also collected by pytest). shield.transactions (docs/plans/multi_input.md section 3, W3): rules only,
# offline, schema-6 Reports with input upi_id / payment_request / payment_proof. Test ids follow the plan's PT table (7.2) for the rules W3 builds
# (UP1-UP6, UP13-UP15, UP19); UP7-UP12 (QR, W10) and UP16-UP18 (message hooks, W5) are not built here. Every ID and name below is made up.
# The handle list is a labelled PLACEHOLDER (handles.py, until W9), so the handle tests use handles that list holds (okaxis, ybl ...) and one it does not (zzbank).
#   PT01-PT04 a request that promises money coming in -> Likely scam (UP13)           PT05-PT08 look-alike handle -> Suspicious (UP1)
#   PT09-PT11 listed handle / unlisted handle / no handle list                         PT12-PT17 impersonation word in the ID (UP3), genuine partial token
#   PT18-PT24 brand / government / payment-app names (UP4, UP4b)                       PT25-PT28 several signs together (UP5), phone-number ID (UP6)
#   PT45-PT47b the started question (UP14, UP15)                                       PT63-PT64 payment proof (UP19), extra fields refused
#   PT68-PT70 hidden characters, case, a 300-character "ID"
#   W3-1 clean payment lowest level, no scary reason      W3-2 receive-money collect request is Likely scam    W3-3 malformed / hostile input never crashes
#   W3-4 Report validates against schema 6 + shape limits W3-5 determinism                                     W3-6 offline: no network, no network imports
#   W3-7 no input echoed in an error                      W3-8 quotes and spans point at the user's own text   W3-9 a link in the text blocks UP15
#   W3-10 handle list missing is "not checked"            W3-11 W9 swap needs no code change                   W3-12 the message-path R2 / OTP rules are imported, not copied

TESTUSER = "testuser"


def ids(r):
    return {e.id for e in r.evidence}


def lv(r):
    return r.level


def idcheck(s, started=None):
    return check_text(s, started)


def expect(bad, label, r, level=None, has=(), lacks=()):
    if level is not None and r.level != level:
        bad.append(f"{label}: level {r.level.value}, expected {level.value}")
    for i in has:
        if i not in ids(r):
            bad.append(f"{label}: evidence {i} missing (has {sorted(ids(r))})")
    for i in lacks:
        if i in ids(r):
            bad.append(f"{label}: evidence {i} should not be there")


L, S, N, C = Level.LIKELY_SCAM, Level.SUSPICIOUS, Level.NO_WARNING_SIGNS, Level.CANT_JUDGE


def pt01_04():
    bad = []
    for label, text, extra in [
        ("PT01", "Test Payee is requesting Rs 4,999. Note: refund for cancelled order. Pay / Decline", ()),
        ("PT02", "Collect request Rs 1 from kyc.verify@ybl. Approve to receive Rs 10,000 cashback", ("rule.upi_impersonation_word",)),
        ("PT03", "Rs 2,000 cashback paane ke liye request approve karein", ()),
        ("PT04", "Paytm · Request from Lucky Draw Team Rs 999 Prize money PAY DECLINE", ()),
    ]:
        expect(bad, label, check_text(text), L, ("rule.upi_money_in_request",) + extra)
    return bad


def pt05_08():
    bad = []
    for label, s in [("PT05", f"{TESTUSER}.k@okaxls"), ("PT06", f"{TESTUSER}.k@ybI"), ("PT07", f"{TESTUSER}.k@paytrn"), ("PT08", f"{TESTUSER}.k@0kaxis")]:
        expect(bad, label, idcheck(s), S, ("rule.upi_lookalike_handle",), ("rule.upi_handle_unlisted",))
    return bad


def pt09_11():
    bad = []
    r = idcheck(f"{TESTUSER}.k@okaxis")
    expect(bad, "PT09", r, C, (), ("rule.upi_lookalike_handle", "rule.upi_handle_unlisted"))
    facts = {f.key: f for f in r.details.facts}
    if (facts["handle"].label, facts["handle"].value, facts["handle"].source) != ("Payment app (inferred from handle)", "Google Pay", handles.SOURCE):
        bad.append(f"PT09: handle fact {facts['handle'].value!r}")
    r = idcheck(f"{TESTUSER}.k@zzbank")
    expect(bad, "PT10", r, C, ("rule.upi_handle_unlisted",), ("rule.upi_lookalike_handle",))
    facts = {f.key: f for f in r.details.facts}
    if (facts["handle"].value, facts["handle"].status) != ("Unknown", "skipped"):
        bad.append(f"PT10: handle fact {facts['handle'].value!r}")
    return bad


def pt11():
    bad = []
    saved = dict(handles.HANDLES)
    handles.HANDLES.clear()
    try:
        for s in (f"{TESTUSER}.k@okaxls", f"{TESTUSER}.k@zzbank", f"{TESTUSER}.k@okaxis"):
            r = idcheck(s)
            expect(bad, f"PT11 {s}", r, C, (), ("rule.upi_lookalike_handle", "rule.upi_handle_unlisted"))
            f = {x.key: x for x in r.details.facts}["handle"]
            if f.status != "skipped" or f.value != "Unknown" or "not loaded" not in (f.why or ""):
                bad.append(f"PT11 {s}: handle fact {f.status} {f.value!r}")
    finally:
        handles.HANDLES.update(saved)
    return bad


def pt12_17():
    bad = []
    for i, s in enumerate(["refund.desk@ybl", "kyc-update@ibl", "customercare24x7@axl", "lucky.prize.2026@okicici", "bijli.helpdesk@ybl"]):
        expect(bad, f"PT{12 + i}", idcheck(s), S, ("rule.upi_impersonation_word",), ("rule.upi_several_signs",))
    expect(bad, "PT17", idcheck("skincare.studio@okhdfcbank"), C, (), ("rule.upi_impersonation_word",))
    # the 5-letter edge rule: itrefund -> refund; and shorter words only as whole tokens
    expect(bad, "PT12b itrefund", idcheck("itrefund@okaxis"), S, ("rule.upi_impersonation_word",))
    expect(bad, "PT12c mycare", idcheck("mycare@okaxis"), C, (), ("rule.upi_impersonation_word",))
    return bad


def pt18_24():
    bad = []
    for label, s in [("PT18", "sbi.payments@ybl"), ("PT19", "irctc-tatkal@axl"), ("PT23", "amazon@apl")]:
        r = idcheck(s)
        expect(bad, label, r, C, ("rule.upi_brand_name",), ("rule.upi_several_signs",))
        if not any(e.effect == Effect.CAUTION for e in r.evidence if e.id == "rule.upi_brand_name"):
            bad.append(f"{label}: brand evidence is not caution")
        if not any("proves nothing" in x for x in r.reasons):
            bad.append(f"{label}: no caution reason shown: {r.reasons}")
    for i, s in enumerate(["uidai.aadhaar@ybl", "rto.challan.pay@okicici", "cyber.police@ybl"]):
        expect(bad, f"PT{20 + i}", idcheck(s), S, ("rule.upi_govt_name",))
    r = idcheck("paytmqr2810050501011abc@paytm")
    expect(bad, "PT24", r, C, (), ("rule.upi_brand_name", "rule.upi_govt_name", "rule.upi_impersonation_word", "rule.upi_several_signs"))
    if any(e.effect in (Effect.CAUTION, Effect.DANGER) for e in r.evidence):
        bad.append("PT24: a shop-QR style ID got warning evidence")
    return bad


def pt25_28():
    bad = []
    for label, s in [("PT25", "sbi.kyc.update@ybl"), ("PT26", "amazonrefund@axl"), ("PT27", "paytm-cashback-desk@okaxis")]:
        r = idcheck(s)
        expect(bad, label, r, L, ("rule.upi_several_signs",))
        if not r.reasons or not r.reasons[0].startswith("Several signs together:"):
            bad.append(f"{label}: first reason {r.reasons[:1]}")
    r = idcheck("9876543210@ybl")
    expect(bad, "PT28", r, C, ("rule.upi_phone_number",))
    if r.risk_score is not None:
        bad.append("PT28: Can't judge must have no meter")
    # a payment-app name alone is nothing (PT24 above); a brand name alone is not a level (PT23)
    expect(bad, "UP5 scope", idcheck("paytm.shop@okaxis"), C, (), ("rule.upi_several_signs", "rule.upi_brand_name"))
    return bad


REQ = "Test Shop is requesting Rs 349 for order #5521"


def pt45_47():
    bad = []
    expect(bad, "PT45", check_text(REQ), C, (), ("rule.upi_money_in_request",))
    expect(bad, "PT46", check_text(REQ, False), S, ("rule.upi_not_started",))
    r = check_text(REQ, True)
    expect(bad, "PT47", r, N, ("rule.upi_started",))
    if r.reasons != ["You started this request. Nothing else in it looks wrong."] or r.risk_score != 0:
        bad.append(f"PT47: reasons {r.reasons}, risk {r.risk_score}")
    r = check_text("Test Shop is requesting Rs 349. Share the OTP to confirm", True)
    expect(bad, "PT47b", r, None, ("rule.otp_request",), ("rule.upi_started",))
    if r.level not in (S, L):
        bad.append(f"PT47b: level {r.level.value}")
    # UP15 needs "nothing else looked wrong": a caution fact (a brand name in the ID) blocks it, a handle fact does not
    expect(bad, "UP15 brand", check(PaymentInput.build(upi_id="sbi.payments@ybl", started=True)), C, ("rule.upi_brand_name",), ("rule.upi_started",))
    expect(bad, "UP15 id", check(PaymentInput.build(upi_id=f"{TESTUSER}@oksbi", started=True)), C, (), ("rule.upi_started", "rule.upi_not_started"))
    expect(bad, "UP14 on an ID", check(PaymentInput.build(upi_id=f"{TESTUSER}@oksbi", started=False)), C, (), ("rule.upi_started", "rule.upi_not_started"))
    for text in ("shop.name@okhdfcbank", "pay to ramesh.stores@ybl", "upi://pay?pa=shop@ybl&pn=Shop&am=100", "Some ordinary text"):
        base = check_text(text).model_dump()
        for started in (True, False, None):
            r = check_text(text, started)
            expect(bad, "non-request", r, C, (), ("rule.upi_started", "rule.upi_not_started"))
            if r.model_dump() != base:
                bad.append("non-request: started changed the Report")
    for started, level in ((True, N), (False, S), (None, C)):
        expect(bad, "payment request text", check_text("Rs 500 payment request from shop@ybl, Approve / Decline", started), level)
        expect(bad, "collect fields", check(PaymentInput.build(upi_id="shop@ybl", request_kind="collect", started=started)), level)
        expect(bad, "refund answers", check_text("Rs 5000 refund request from kyc.support@ybl, approve to receive money", started), L, ("rule.upi_money_in_request",), ("rule.upi_started",))
    # Intentional limit: the existing money-in cue includes "collect request".
    for started in (True, False, None):
        expect(bad, "collect request intentional limit", check_text("Rs 500 collect request from shop@ybl, Approve / Decline", started), L,
               ("rule.upi_money_in_request",), ("rule.upi_started",))
    for promise in ("approve to receive money", "refund for your order", "get your cashback", "collect money", "your prize"):
        for started in (True, False, None):
            expect(bad, "collect with promise", check_text("Rs 500 collect request from shop@ybl, " + promise, started), L,
                   ("rule.upi_money_in_request",), ("rule.upi_started",))
    for text in ("Rs 500 payment request from shop@ybl, Approve / Decline", "Rs 500 Approve / Decline"):
        expect(bad, "request words or buttons", check_text(text, True), N, ("rule.upi_started",))
    # UP15 never lowers a warning: a started request with a money-in promise stays Likely scam
    expect(bad, "UP15 vs UP13", check_text("Test Shop is requesting Rs 349. Approve to receive your refund.", True), L, ("rule.upi_money_in_request",), ("rule.upi_started",))
    return bad


def pt63_64():
    bad = []
    r = payment_proof()
    expect(bad, "PT63", r, C, ("rule.upi_payment_proof",))
    if r.input != "payment_proof" or r.reasons != ["A screenshot cannot prove a payment."] or r.advice != PAYMENT_PROOF_ADVICE or r.risk_score is not None:
        bad.append(f"PT63: input {r.input}, reasons {r.reasons}, advice {r.advice}")
    if r.details is None or r.details.kind != "payment" or LEGITIMACY_WARNING not in r.details.note:
        bad.append("PT63: unavailable Payment details and legitimacy warning missing")
    try:
        PaymentInput.build(foo="x")
        bad.append("PT64: an unknown field was accepted")
    except PaymentInputError:
        pass
    return bad


def pt68_70():
    bad = []
    zw = "sbi​.kyc@ybl"
    text = f"Please pay {zw} today"
    r = check_text(text)
    expect(bad, "PT68", r, L, ("rule.upi_several_signs",))   # the zero-width character does not hide the words (the tokens split on it), so no disguise line
    for e in r.evidence:
        if e.quote is not None and text[e.span[0]:e.span[1]] != e.quote:
            bad.append(f"PT68: quote {e.quote!r} is not text{e.span}")
    # a look-alike LETTER does hide the brand from the raw view: UP4b and UP5 fire only on the folded view, so the closing disguise line is added
    r = check_text("Please pay \u0455bi.kyc@ybl today")
    expect(bad, "PT68b", r, L, ("rule.upi_several_signs", "fold.hidden"))
    if r.reasons[-1] != "Hidden or look-alike characters were used to disguise the wording.":
        bad.append(f"PT68b: closing line {r.reasons}")
    low = idcheck("sbi.kyc@ybl")
    for s in ("SBI.KYC@YBL", "Sbi.Kyc@Ybl"):
        r = idcheck(s)
        if (r.level, [e.id for e in r.evidence]) != (low.level, [e.id for e in low.evidence]):
            bad.append(f"PT69: {s} differs from lower case")
    r = idcheck("a" * 296 + "@ybl")   # 300 characters
    expect(bad, "PT70", r, C, ("rule.upi_malformed",))
    return bad


def w3_1_clean():
    bad = []
    for s in (f"{TESTUSER}@oksbi", f"{TESTUSER}.pay@ybl", "Test Payee <not an id>"):
        r = idcheck(s)
        if r.level != C or any(e.effect in (Effect.DANGER, Effect.CAUTION) for e in r.evidence):
            bad.append(f"clean {s!r}: level {r.level.value}, evidence {[(e.id, e.effect.value) for e in r.evidence]}")
    r = check(PaymentInput.build(upi_id=f"{TESTUSER}@oksbi", payee_name="Test Payee", amount="250", note="lunch", request_kind="pay"))
    if r.level != C or r.input != "payment_request" or r.reasons != ["Nothing in this ID looks wrong, but only your payment app can show who owns it."]:
        bad.append(f"clean pay: {r.level.value} {r.input} {r.reasons}")
    if r.advice[0] != PAYMENT_ADVICE:
        bad.append(f"clean pay: advice {r.advice}")
    return bad


def w3_2_receive():
    bad = []
    for s in ("Collect request from testuser@okfakebank for Rs 5000. Enter your UPI PIN to receive the money.",
              "testuser@oksbi is requesting Rs 500. Approve to receive your refund.",
              "Collect request Rs 10 from testuser@okaxis. Accept the request and get your cashback."):
        expect(bad, s[:40], check_text(s), L, ("rule.upi_money_in_request",))
    r = check(PaymentInput.build(upi_id=f"{TESTUSER}@oksbi", request_kind="collect", payee_name="Refund Desk", note="Approve to receive your prize money", amount="1"))
    expect(bad, "fields", r, L, ("rule.upi_money_in_request",))
    if r.risk_score != 70 or r.input != "payment_request":
        bad.append(f"fields: meter {r.risk_score}, input {r.input}")
    # the same words are fine when it is not a request (the user is paying) or when they are negated
    expect(bad, "pay not request", check(PaymentInput.build(upi_id=f"{TESTUSER}@oksbi", request_kind="pay", note="refund for lunch")), C, (), ("rule.upi_money_in_request",))
    expect(bad, "negated", check_text("Test Shop is requesting Rs 349. You will not receive any refund by approving."), None, (), ("rule.upi_money_in_request",))
    expect(bad, "R2 in a request", check_text("Collect request from testuser@oksbi. Enter UPI PIN to receive Rs 500."), L, ("rule.pin_to_receive", "rule.upi_money_in_request"))
    return bad


HOSTILE = ["", "   ", "\n\t", "no-at-sign", "@", "@@", "a@", "@ybl", "a@b@c", "a@ybl@", "a b@ybl", "x@y", "x@ybl.com", "user@gmail.com", "a" * 5000, "@" * 400, "\u0000@ybl", "name@\u0000",
           "‮" + "testuser@oksbi", "testuser＠oksbi", "\U0001f600@ybl", "testuser@\U0001f600", "ѕаре@уbl", "​​​", "Rs 500 " * 600,
           "testuser@oksbi " * 100, "퟿@ybl", "i̇@ybl"]


def w3_3_hostile():
    bad = []
    for s in HOSTILE:
        for started in (None, True, False):
            try:
                r = check_text(s, started)
                Report.model_validate(r.model_dump(mode="json"))
            except PaymentInputError:
                bad.append(f"check_text raised PaymentInputError for a {len(s)}-character input (limit is 5,000)")
            except Exception as e:   # noqa: BLE001 -- anything else is a crash
                bad.append(f"{type(e).__name__} for {s[:20]!r}")
    # over the size limits: a fixed error, never a crash
    for kw in ({"text": "x" * 5001}, {"note": "x" * 501}, {"payee_name": "x" * 121}, {"amount": "1" * 33}, {"upi_id": "x" * 2001}, {"started": "maybe"}, {"request_kind": "steal"}, {"amount": True}):
        try:
            PaymentInput.build(**kw)
            bad.append(f"accepted {list(kw)}")
        except PaymentInputError:
            pass
    # a long field below the limit is an answer: a 500-character ID is malformed, not a crash
    r = check(PaymentInput.build(upi_id="a" * 1900 + "@ybl"))
    expect(bad, "long id", r, C, ("rule.upi_malformed",))
    # look-alike letters in the ID: read on the folded view
    r = idcheck("ѕbi.kyc@ybl")
    expect(bad, "cyrillic s", r, L, ("rule.upi_several_signs", "fold.hidden"))
    r = idcheck("testuser@оkaxis")   # Cyrillic o in the handle: not the listed handle
    expect(bad, "cyrillic handle", r, S, ("rule.upi_lookalike_handle",))
    # numbers as input are accepted as the amount
    if PaymentInput.build(upi_id=f"{TESTUSER}@oksbi", amount=500).amount != "500":
        bad.append("an int amount was not written out")
    return bad


def w3_4_schema():
    bad = []
    cases = [idcheck(f"{TESTUSER}@oksbi"), idcheck("sbi.kyc@ybl"), idcheck("police.cyber@oksbi"), check_text(REQ, True), check_text(REQ, False),
             check_text("Collect request from testuser@oksbi for Rs 5000. Enter your UPI PIN to receive the money."), idcheck("not an id@@"), idcheck(""), payment_proof(),
             check(PaymentInput.build(upi_id=f"{TESTUSER}@oksbi", payee_name="Test Payee", amount="250", note="lunch", request_kind="pay"))]
    for r in cases:
        try:
            back = Report.model_validate(r.model_dump(mode="json"))
        except Exception as e:   # noqa: BLE001
            bad.append(f"does not validate: {type(e).__name__}")
            continue
        if back != r:
            bad.append("round trip changed the Report")
        if r.schema_version != "6" or r.module != "transactions" or r.input not in ("upi_id", "payment_request", "payment_proof"):
            bad.append(f"header {r.schema_version} {r.module} {r.input}")
        if len(r.reasons) > 3 or not r.reasons or not r.advice or len(r.advice) > 5:
            bad.append(f"reasons {len(r.reasons)} advice {len(r.advice)}")
        if r.input != "payment_proof" and r.advice[0] != PAYMENT_ADVICE:
            bad.append(f"advice does not start with the payment card line: {r.advice[0][:40]}")
        if any(len(e.title) > 120 or len(e.tag) > 24 for e in r.evidence):
            bad.append("evidence title/tag over the contract limit")
        if r.level in (L, S, N) and r.risk_score is None or r.level == C and r.risk_score is not None:
            bad.append(f"risk_score {r.risk_score} for {r.level.value}")
        if r.children or r.link or r.pending or r.sender or r.lowered:
            bad.append("a payment Report has link/sender/lowered/children")
        if r.input != "payment_proof":
            d = r.details
            if d is None or d.kind != "payment" or d.title != "Payment details":
                bad.append("missing or wrong details sheet")
            else:
                reg = [f for f in d.facts if f.key == "registered_name"]
                if len(reg) != 1 or reg[0].value != REGISTERED_NAME_UNAVAILABLE or reg[0].status != "skipped":
                    bad.append("the registered-name fact must be skipped with the approved unavailable instruction")
        elif r.details is None or r.details.kind != "payment" or any(f.status != "skipped" for f in r.details.facts):
            bad.append("payment_proof must have only unavailable Payment facts")
    # the levels the plan fixes: the lowest level for a clean payment, the highest for money-in
    levels = {r.level for r in cases}
    if not {L, S, N, C} <= levels:
        bad.append(f"the cases do not cover all four levels: {sorted(x.value for x in levels)}")
    return bad


def w3_5_determinism():
    bad = []
    inputs = [lambda: idcheck("sbi​.kyc@ybl"), lambda: check_text("Collect request from testuser@oksbi for Rs 5000. Enter your UPI PIN to receive the money.", False),
              lambda: check(PaymentInput.build(upi_id="paytm-cashback-desk@okaxis", payee_name="Test Payee", note="verify", amount="1", request_kind="collect")), payment_proof,
              lambda: idcheck("name@оkaxis")]
    for mk in inputs:
        a, b = mk().model_dump(mode="json"), mk().model_dump(mode="json")
        if a != b:
            bad.append("two runs differ")
        if "ms" in str(a["meta"]) and a["meta"].get("ms") is not None:
            bad.append("a timing leaked into the Report")
    return bad


def w3_6_offline():
    bad = []
    pkg = os.path.join(HERE, "..", "src", "shield", "transactions")
    for fn in sorted(os.listdir(pkg)):
        if fn.endswith(".py"):
            src = open(os.path.join(pkg, fn), encoding="utf-8").read()
            code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("#"))
            for m in re.finditer(r"^\s*(?:import|from)\s+(requests|httpx|urllib\w*|socket|http\.client|ssl|aiohttp)\b", code, re.M):
                bad.append(f"{fn} imports {m.group(1)}")
    attempts = []
    names = ("connect", "connect_ex", "sendto", "send")
    saved_methods = {n: getattr(socket.socket, n, None) for n in names}
    saved_funcs = {n: getattr(socket, n, None) for n in ("create_connection", "getaddrinfo", "gethostbyname")}

    def refuse(name):
        def f(*a, **k):
            attempts.append(name)
            raise OSError(f"outbound network call blocked ({name})")
        return f
    try:
        for n in names:
            setattr(socket.socket, n, refuse(n))
        for n in saved_funcs:
            setattr(socket, n, refuse(n))
        for s in ("sbi.kyc@ybl", "Test Shop is requesting Rs 349. See https://sbi-kyc-update.top/login to approve.", "https://bit.ly/x", f"{TESTUSER}@oksbi"):
            check_text(s)
            check_text(s, True)
        payment_proof()
        if attempts:
            bad.append(f"outbound attempts: {attempts}")
    finally:
        for n, f in saved_methods.items():
            if f is not None:
                setattr(socket.socket, n, f)
        for n, f in saved_funcs.items():
            if f is not None:
                setattr(socket, n, f)
    return bad


def w3_7_no_echo():
    bad = []
    secret = "secret.person@ybl"
    for kw in ({"note": secret * 100}, {"text": secret * 1000}, {"amount": secret * 10}, {"started": secret}):
        try:
            PaymentInput.build(**kw)
            bad.append(f"accepted {list(kw)}")
        except PaymentInputError as e:
            if secret in str(e) or secret in repr(e) or "secret" in str(e):
                bad.append("the error message contains the input")
            if e.__cause__ is not None or not e.__suppress_context__:
                bad.append("the original validation error stays chained (it prints the input)")
    try:
        check_text(secret * 1000)
        bad.append("an over-long text was accepted")
    except PaymentInputError as e:
        if "secret" in str(e):
            bad.append("check_text error contains the input")
    return bad


def w3_8_spans():
    bad = []
    texts = ["Pay to sbi.kyc@ybl now. Approve to receive your refund of Rs 500.", "Collect request from testuser@oksbi. Enter UPI PIN to receive Rs 500.",
             "Test Shop is requesting Rs 349. Share the OTP to confirm", "pay police.cyber@oksbi today", "pay name@okaxls today", "Pay 0kaxis@​ybl"]
    for t in texts:
        r = check_text(t)
        n = 0
        for e in r.evidence:
            if e.quote is None:
                continue
            n += 1
            if t[e.span[0]:e.span[1]] != e.quote:
                bad.append(f"{e.id}: text{e.span} = {t[e.span[0]:e.span[1]]!r}, quote {e.quote!r}")
        if not n and r.level in (L, S):
            bad.append(f"no quote anywhere for {t[:30]!r}")
    # an ID field: spans count from the start of the field
    f = "  police.cyber@oksbi "
    r = check(PaymentInput.build(upi_id=f))
    for e in r.evidence:
        if e.quote is not None and f[e.span[0]:e.span[1]] != e.quote:
            bad.append(f"field span: {e.id}")
    # a cue found only in the note has no span at all (the contract wants both or none)
    r = check(PaymentInput.build(upi_id=f"{TESTUSER}@oksbi", request_kind="collect", note="Approve to receive your prize"))
    for e in r.evidence:
        if e.id == "rule.upi_money_in_request" and (e.quote is not None or e.span is not None):
            bad.append("a note cue carries a span into a different string")
    return bad


def w3_9_link():
    bad = []
    t = "Test Shop is requesting Rs 349 for order #5521. Details: https://sbi-kyc-update.top/login"
    r = check_text(t, True)
    expect(bad, "link blocks UP15", r, C, ("rule.upi_link_unchecked",), ("rule.upi_started",))
    if not any("Link tab" in x for x in r.reasons):
        bad.append(f"link line missing: {r.reasons}")
    return bad


def w3_10_missing_list():
    return pt11()


def w3_11_w9_swap():
    bad = []
    before = handles.COMPLETE
    try:
        handles.COMPLETE = True
        r = idcheck(f"{TESTUSER}.k@zzbank")
        t = [e.title for e in r.evidence if e.id == "rule.upi_handle_unlisted"]
        if not t or "NPCI" not in t[0]:
            bad.append(f"COMPLETE=True wording: {t}")
        r = idcheck(f"{TESTUSER}.k@okaxls")
        t = [e.title for e in r.evidence if e.id == "rule.upi_lookalike_handle"]
        if not t or "not a real UPI handle" not in t[0]:
            bad.append(f"COMPLETE=True UP1 wording: {t}")
        handles.COMPLETE = False
        t = [e.title for e in idcheck(f"{TESTUSER}.k@zzbank").evidence if e.id == "rule.upi_handle_unlisted"]
        if not t or "short list" not in t[0] or "NPCI" in t[0]:
            bad.append(f"placeholder wording must not claim to be NPCI's list: {t}")
    finally:
        handles.COMPLETE = before
    if handles.COMPLETE or handles.SOURCE != "Based on a built-in list of common handles, not the official NPCI list.":
        bad.append("handles.py must identify the built-in list as unofficial until W9")
    return bad


def w3_12_message_rules_imported():
    bad = []
    from shield.messages import rules as m
    if pay_rules.msg_rules is not m:
        bad.append("rules.py does not import shield.messages.rules")
    if pay_rules._OTP_RULE is not m.cred_requests:
        bad.append("the OTP rule used is not the message engine's function object")
    # the same functions give the same answer on the same text
    t = "Collect request from testuser@oksbi. Enter UPI PIN to receive Rs 500."
    if not m.pin_to_receive(t) or "rule.pin_to_receive" not in ids(check_text(t)):
        bad.append("R2 did not fire through the payments checker")
    return bad


CHECKS = [("PT01-04", "a request that promises money in -> Likely scam (UP13)", pt01_04), ("PT05-08", "look-alike handle -> Suspicious (UP1)", pt05_08),
          ("PT09-10", "listed handle / unlisted handle (UP2) with the handle fact", pt09_11), ("PT11", "no handle list -> not checked, UP1 / UP2 silent", pt11),
          ("PT12-17", "impersonation word in the ID (UP3) and the genuine partial token", pt12_17), ("PT18-24", "brand / government / payment-app names (UP4, UP4b)", pt18_24),
          ("PT25-28", "several signs together (UP5), phone-number ID (UP6)", pt25_28), ("PT45-47", "Did you start it? (UP14, UP15)", pt45_47),
          ("PT63-64", "payment proof (UP19); unknown fields refused", pt63_64), ("PT68-70", "hidden characters, case, a 300-character ID", pt68_70),
          ("W3-1", "a clean payment is Can't judge with no scary reason", w3_1_clean), ("W3-2", "a receive-money collect request is Likely scam", w3_2_receive),
          ("W3-3", "malformed / hostile input never crashes; over-limit input gets a fixed error", w3_3_hostile), ("W3-4", "every Report validates against schema 6", w3_4_schema),
          ("W3-5", "the same input gives an identical Report", w3_5_determinism), ("W3-6", "offline: no network, no network imports", w3_6_offline),
          ("W3-7", "no input is echoed in an error", w3_7_no_echo), ("W3-8", "quotes and spans are the user's own text", w3_8_spans),
          ("W3-9", "a link in the text blocks UP15 and is not opened", w3_9_link), ("W3-10", "a missing handle list is 'not checked'", w3_10_missing_list),
          ("W3-11", "W9 replaces the list without a code change", w3_11_w9_swap), ("W3-12", "R2 / OTP rules are imported from the message engine", w3_12_message_rules_imported)]


def test_payments():
    bad = [f"{cid}: {b}" for cid, _, fn in CHECKS for b in fn()]
    assert not bad, "\n".join(bad)


def payment_facts(rep):
    assert rep.details is not None and rep.details.kind == "payment"
    return {f.key: f for f in rep.details.facts}


@pytest.mark.parametrize("handle,name,kind", [("ybl", "PhonePe", "app"), ("okhdfcbank", "Google Pay", "app"),
                                            ("sbi", "State Bank of India", "bank"), ("SBI", "State Bank of India", "bank"), ("zzbank", "Unknown", None)])
def test_payment_handle_association_is_not_linked_bank(handle, name, kind):
    facts = payment_facts(check_text(f"testuser@{handle}"))
    assert handles.kind(handle) == kind
    assert handles.lookup(handle) == (None if kind is None else name)
    assert facts["handle"].label == ("handle suffix (inferred from handle)" if kind == "bank" else "Payment app (inferred from handle)")
    assert facts["handle"].value == name
    assert facts["handle"].effect == Effect.UNKNOWN
    assert facts["linked_bank"].value == "Not verified"
    assert facts["linked_bank"].effect == Effect.UNKNOWN and facts["linked_bank"].status == "skipped"
    if kind is not None:
        assert facts["handle"].status == "ok"
        assert facts["handle"].source == handles.SOURCE
        if kind == "bank":
            assert facts["handle"].why == "This suffix is associated with a bank name. It does not show the linked bank."
        else:
            assert facts["handle"].why == f"Local handle mapping for @{handle} — unverified. This association does not identify the linked bank."
    else:
        assert facts["handle"].status == "skipped" and facts["handle"].source is None
        assert facts["handle"].why == "No association is available in the existing local handle mapping."


@pytest.mark.parametrize("word", ["Pvt", "Ltd", "LLP", "Enterprises", "Traders", "Stores"])
@pytest.mark.parametrize("format_word", [str.lower, str.upper, lambda w: f"({w})."])
def test_supplied_business_word_is_attributed_and_unverified(word, format_word):
    name = f"Test {format_word(word)}"
    base = check(PaymentInput.build(upi_id="9000000000@ybl", payee_name="Test Person"))
    rep = check(PaymentInput.build(upi_id="9000000000@ybl", payee_name=name))
    facts = payment_facts(rep)
    recipient = facts["recipient_type"]
    assert recipient.value == "Appears to be a business"  # wins over mobile-style evidence
    assert recipient.effect == Effect.UNKNOWN and recipient.source == "Supplied payee name"
    clue = re.search(r"\b(Pvt|Ltd|LLP|Enterprises|Traders|Stores)\b", name, re.I).group(0)
    assert recipient.why == f"Business word '{clue}' in the supplied payee name — unverified. A business word does not establish business registration."
    assert facts["payee_name"].value == name and facts["payee_name"].source == "Supplied payment metadata"
    assert facts["payee_name"].why == "Supplied with the payment details; not independently verified."
    assert facts["registered_name"].value == REGISTERED_NAME_UNAVAILABLE
    assert facts["qr_name"].value == facts["mcc"].value == "Unavailable"
    assert {k: v for k, v in rep.model_dump().items() if k != "details"} == {k: v for k, v in base.model_dump().items() if k != "details"}


@pytest.mark.parametrize("name", ["TestPvt", "LtdTest", "TestLLPTest", "Enterpriseship", "Tradersman", "SuperStores", "Test_Traders", "Traders2", "Test Person", "ಪರೀಕ್ಷೆ", "परीक्षण"])
def test_other_names_and_business_substrings_are_not_recipient_evidence(name):
    rep = check(PaymentInput.build(upi_id="testuser@ybl", payee_name=name))
    recipient = payment_facts(rep)["recipient_type"]
    assert recipient.value == "Unknown" and recipient.status == "skipped"
    assert recipient.source is None and "Business word" not in recipient.why


@pytest.mark.parametrize("local", ["6000000000", "7000000000", "8000000000", "9000000000"])
def test_mobile_style_person_inference(local):
    rep = check(PaymentInput.build(upi_id=f"{local}@ybl", payee_name="Test Person"))
    recipient = payment_facts(rep)["recipient_type"]
    assert recipient.value == "Appears to be a person" and recipient.effect == Effect.UNKNOWN
    assert recipient.source == "UPI ID local part"
    assert recipient.why == "Mobile-number-style value before @; no business evidence found — unverified. This does not establish ownership or that the holder is an individual."
    assert rep.level == C and rep.risk_score is None


@pytest.mark.parametrize("local", ["5000000000", "900000000", "90000000000", "91.9000000000", "9000000000shop", "testuser", "stores"])
def test_other_local_parts_have_unknown_recipient_type(local):
    assert payment_facts(check_text(f"{local}@ybl"))["recipient_type"].value == "Unknown"


@pytest.mark.parametrize("text", ["", "@@", "invalid input", "testuser@zzbank", "Test Traders is requesting Rs 100 from testuser@ybl", "upi://pay?pa=9000000000@ybl&pn=Test%20Traders&mc=5411&am=100"])
def test_partial_and_invalid_results_keep_unavailable_states_without_extraction(text):
    rep = check_text(text)
    facts = payment_facts(rep)
    assert facts["recipient_type"].value == "Unknown"
    assert facts["registered_name"].value == REGISTERED_NAME_UNAVAILABLE
    assert facts["registered_name"].status == "skipped"
    assert facts["mcc"].value == "Unavailable" and facts["mcc"].status == "skipped"
    if text.startswith("upi://"):
        assert facts["qr_name"].value == "Test Traders" and facts["qr_name"].status == "ok"
        assert facts["amount"].value == "₹100" and facts["note"].value == "Not specified"
        assert facts["identity"].value == "Not verified"
        assert facts["bank"].value == "Cannot determine from this QR"
        assert "9000000000" not in rep.model_dump_json()
        assert rep.level == C
    else:
        assert facts["qr_name"].value == "Unavailable" and facts["qr_name"].status == "skipped"
        assert not {"amount", "note"}.intersection(facts)
    assert not {"payee_name", "payer", "payee", "direction", "status"}.intersection(facts)
    assert rep.details.note.count(LEGITIMACY_WARNING) == 1
    assert not rep.pending and not rep.children and rep.link is None


def test_payment_proof_has_no_supplied_identity_and_always_warns():
    rep = payment_proof()
    facts = payment_facts(rep)
    assert {k: facts[k].value for k in ("handle", "linked_bank", "recipient_type", "qr_name", "mcc", "registered_name")} == {
        "handle": "Unknown", "linked_bank": "Not verified", "recipient_type": "Unknown", "qr_name": "Unavailable", "mcc": "Unavailable", "registered_name": REGISTERED_NAME_UNAVAILABLE}
    assert all(f.status == "skipped" and f.sent is None for f in facts.values())
    assert rep.details.note.count(LEGITIMACY_WARNING) == 1
    assert rep.level == C and rep.advice == PAYMENT_PROOF_ADVICE and rep.reasons == ["A screenshot cannot prove a payment."]


@pytest.mark.parametrize("text,started,level", [("testuser@ybl", None, C), (REQ, True, N), (REQ, False, S), ("Collect request Rs 1 from testuser@ybl. Approve to receive money", True, L)])
def test_warning_on_every_payment_level(text, started, level):
    rep = check_text(text, started)
    assert rep.level == level and rep.details.note.count(LEGITIMACY_WARNING) == 1
    assert all(f.sent is None for f in rep.details.facts)


def test_existing_supplied_fields_remain_distinct_and_mcc_is_not_supported():
    rep = check(PaymentInput.build(payee_name="Test Traders", note="Synthetic note", amount="100"))
    facts = payment_facts(rep)
    assert facts["recipient_type"].value == "Appears to be a business"  # a name without an ID is still supplied evidence
    assert facts["amount"].value == "100" and facts["note"].value == "Synthetic note"
    assert facts["registered_name"].value == REGISTERED_NAME_UNAVAILABLE
    for field in ("mcc", "qr_name", "registered_name", "user_reported_name"):
        with pytest.raises(PaymentInputError):
            PaymentInput.build(**{field: "Synthetic value"})


def test_payment_frontend_fixtures_match_current_engine():
    path = os.path.join(HERE, "..", "frontend", "src", "lib", "__fixtures__", "payments.json")
    with open(path, encoding="utf-8") as f:
        fixtures = json.load(f)
    assert len(fixtures) == 19
    for fixture in fixtures:
        label, text = fixture["label"], fixture["text"]
        if label.startswith("business-"):
            word = {"pvt": "Pvt", "ltd": "Ltd", "llp": "LLP", "enterprises": "Enterprises", "traders": "Traders", "stores": "Stores"}[label.removeprefix("business-")]
            rep = check(PaymentInput.build(upi_id=text, payee_name=f"Test {word}"))
        elif label == "proof":
            rep = payment_proof()
        else:
            rep = check_text(text, True if label == "started" else False if label == "not-started" else None)
        assert fixture["report"] == rep.model_dump(mode="json"), label


if __name__ == "__main__":
    results = [(cid, what, fn()) for cid, what, fn in CHECKS]
    for cid, what, bad in results:
        print(f"{'FAIL' if bad else 'PASS'} {cid} {what}")
        for b in bad[:10]:
            print("    " + b.encode("ascii", "backslashreplace").decode()[:300])
    print(f"\n{sum(not b for _, _, b in results)}/{len(results)} passed")
    sys.exit(1 if any(b for _, _, b in results) else 0)
