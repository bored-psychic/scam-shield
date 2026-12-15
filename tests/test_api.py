import contextlib, io, logging, os, socket, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from fastapi.testclient import TestClient
from shield.api.main import app
from shield.contracts import Level, Report, SCHEMA_VERSION
from shield.core.advice import ADVICE, EMAIL_ADVICE, GAMBLING_ADVICE
from shield.core.intake import classify
from shield.core.report import to_report
from shield.core.router import analyse
from shield.links.lexical import load_url_model
from shield.messages.text_head import load_text_model
from textprep import extract_urls
from tricky_inputs import INPUTS

# python tests/test_api.py   (from the project root; needs both models; no pytest required, but pytest collects test_api() too)
# Runs the app in-process (TestClient inside `with`, so the lifespan loads the models once) and checks, each printed PASS / FAIL:
#   T1 GET /api/health   T2 every tricky input over HTTP == to_report(analyse(...), input=...) except meta.ms   T3 response validates as a Report (schema "6", ms rounded)
#   T4 empty / whitespace-only text -> 422   T5 over 20,000 characters -> 422 (20,000 is still fine)   T6 wrong method -> 405
#   T7 no network: sockets patched to record + refuse every connection / lookup, link-bearing inputs still answer 200 with 0 attempts
#   T8 unknown body field -> 422
#   T9 an SBI / OTP-request message: the response advice == ADVICE[level] (gambling line first iff category == "gambling"), the same rule as A13 in test_contracts.py
#   T10 the sender field (D22) absent, null, "" and "   ": the same response (except meta.ms), "sender": null, for every tricky input
#   T11 the Jio promo with "JM-JIOCPN-P" -> promotional, sender block {dlt, P, JIOCPN}; with a mobile number -> kind "mobile" only, the digits nowhere in the
#       response; a non-string sender -> 422
#   T12 nothing the user typed reaches a log: every logging record (root, uvicorn, fastapi, at DEBUG) and everything written to stdout / stderr while
#       requests with a marked text and sender are answered (including a failing analysis) is captured, and neither marker appears in it
# W1 (2026-11-04, schema "6", /api/check; docs/plans/multi_input.md 7.5 ST rows that apply):
#   T13 /api/check status table: auto / message / link / email answer 200 with the right Report.input; upi_id, payment_request, qr, payment_proof, app, apk -> 501 with
#       the fixed message; an unknown kind or a missing kind -> 422. W4 added payments; W6b adds App lookup/questionnaire; only qr remains 501.
#   T14 extra="forbid": an unknown field on /api/check (and a non-string subject / body) -> 422
#   T15 /api/check auto and message give the /api/analyse response (except meta.ms) for every tricky input; link with a single link equals /api/analyse; email gives
#       router.analyse(subject + "\n\n" + body) with input "email", details null, children / reasons as the engine's
#   T16 /api/check error cases: link with prose, an empty text, an over-long text, an incomplete or over-long email -> 422 with a fixed message that carries nothing
#       the user sent; expand needs live
#   T17 zero network: T7's gate on /api/check for message, link and email (offline path), 0 attempts
#   T18 nothing the user typed (text, subject, body, sender) reaches a log or stdout / stderr on /api/check, including a failing analysis and a 501
#   T19 /api/analyse labels a bare link input "link", any other text (and a UPI ID, which has no engine yet) "message"; a Report has details null for message / link / email
EMPTY = {"detail": "Paste a message to check."}
TOO_LONG = {"detail": "Message is too long (max 20,000 characters)."}
SBI_OTP = "Dear customer, share your OTP now to avoid account block: http://sbi-kyc-verify.xyz/login"
LINK_IDS = ["shortener-keywords", "free-hosting-brand", "userinfo-trick"]   # one link of each kind: shortener, free hosting, URL model
JIO = "Dear User,\nYou've earned Lifetime Free\nKiwi UPI Credit Card (CC:\nJIOKIWI) on JioRecharge.\nClaim now:\nhttps://t.jio/JIOCPN/x48NuN\nT&C*\nJioCoupons"


def post(c, text, **extra):
    return c.post("/api/analyse", json={"text": text, **extra})

def without_ms(d):
    d = dict(d, meta=dict(d["meta"]))
    d["meta"].pop("ms")
    return d

def input_of(text):
    """What /api/analyse puts into Report.input: a bare link is a link, everything else a message (there is no payments engine yet)."""
    return "link" if classify(text) == "link" else "message"

def t1(c, ref):
    r = c.get("/api/health")
    return [] if (r.status_code, r.json()) == (200, {"status": "ok", "schema_version": "6"}) and SCHEMA_VERSION == "6" else [f"{r.status_code} {r.text}"]

def t2(c, ref):
    tm, um = ref
    bad = []
    for x in INPUTS:
        r = post(c, x["text"])
        want = to_report(x["text"], analyse(x["text"], tm, um), input=input_of(x["text"])).model_dump(mode="json")
        if r.status_code != 200:
            bad.append(f"{x['id']}: status {r.status_code}")
        elif without_ms(r.json()) != without_ms(want):
            bad.append(f"{x['id']}: response differs from to_report(analyse(...))")
    return bad

def t3(c, ref):
    bad = []
    for x in INPUTS:
        j = post(c, x["text"]).json()
        rep = Report.model_validate(j)
        ms = j["meta"]["ms"]
        if rep.schema_version != "6" or j["schema_version"] != "6":
            bad.append(f"{x['id']}: schema_version {j['schema_version']}")
        if not isinstance(ms, float) or ms < 0 or round(ms, 1) != ms:
            bad.append(f"{x['id']}: meta.ms {ms!r} is not a non-negative number rounded to 1 decimal")
    return bad

def t4(c, ref):
    return [f"{text!r}: {r.status_code} {r.text}" for text in ("", "   \n\t  ") if (r := post(c, text)).status_code != 422 or r.json() != EMPTY]

def t5(c, ref):
    bad = [f"20001 chars: {r.status_code} {r.text}" for r in [post(c, "a" * 20001)] if r.status_code != 422 or r.json() != TOO_LONG]
    bad += [f"20000 chars: {r.status_code}" for r in [post(c, "a" * 20000)] if r.status_code != 200]
    return bad

def t6(c, ref):
    return [f"{m} {p}: {r.status_code}" for m, p in (("GET", "/api/analyse"), ("POST", "/api/health")) if (r := c.request(m, p)).status_code != 405]

@contextlib.contextmanager
def network_gate():
    """Sockets patched to record and refuse every connection and lookup. Yields the list of attempts; the gate itself is probed first (a connect must raise and
    is then not counted), so an empty list at the end means the code under test never reached for the network."""
    attempts, names = [], ("connect", "connect_ex")
    saved_methods = {n: socket.socket.__dict__.get(n) for n in names}   # None = inherited from the C base class
    saved_funcs = {n: getattr(socket, n) for n in ("create_connection", "getaddrinfo", "gethostbyname")}
    def refuse(name):
        def f(*a, **k):
            attempts.append(name)
            raise OSError(f"T7: outbound network call blocked ({name})")
        return f
    try:
        for n in names:
            setattr(socket.socket, n, refuse(n))
        for n in saved_funcs:
            setattr(socket, n, refuse(n))
        try:
            socket.create_connection(("127.0.0.1", 9))
            raise AssertionError("the guard is not live: create_connection did not raise")
        except OSError:
            pass
        attempts.clear()   # the line above was the probe
        yield attempts
    finally:
        for n, f in saved_methods.items():
            delattr(socket.socket, n) if f is None else setattr(socket.socket, n, f)
        for n, f in saved_funcs.items():
            setattr(socket, n, f)

def t7(c, ref):
    texts = {x["id"]: x["text"] for x in INPUTS}
    assert all(extract_urls(texts[i]) for i in LINK_IDS), "T7 inputs must contain links"
    with network_gate() as attempts:
        bad = []
        for i in LINK_IDS:
            r = post(c, texts[i], sender="JM-JIOCPN-P")   # with a sender too: parsing it is string work only (D22)
            if r.status_code != 200:
                bad.append(f"{i}: status {r.status_code}")
            elif not r.json()["children"]:
                bad.append(f"{i}: no link was analysed")
        if attempts:
            bad.append(f"outbound attempts during analysis: {attempts}")
        return bad

def t8(c, ref):
    r = c.post("/api/analyse", json={"text": "hi", "x": 1})
    return [] if r.status_code == 422 else [f"{r.status_code} {r.text}"]

def t9(c, ref):
    r = post(c, SBI_OTP)
    if r.status_code != 200:
        return [f"status {r.status_code}"]
    j = r.json()
    want = ([GAMBLING_ADVICE] if j["category"] == "gambling" else []) + ADVICE[Level(j["level"])]
    bad = [] if j["advice"] == want else [f"advice {j['advice']}, wanted {want}"]
    if j["level"] not in ("suspicious", "likely_scam") or not j["advice"]:
        bad.append(f"expected a flagged level with advice, got {j['level']} / {j['advice']}")   # the input must keep exercising a warning branch
    bad += [f"a child has advice: {ch['advice']}" for ch in j["children"] if ch["advice"]]
    return bad

def t10(c, ref):
    bad = []
    for x in INPUTS:
        plain = without_ms(post(c, x["text"]).json())
        if plain["sender"] is not None:
            bad.append(f"{x['id']}: sender {plain['sender']} without a sender field")
        for extra in ({"sender": None}, {"sender": ""}, {"sender": "   "}):
            r = post(c, x["text"], **extra)
            if r.status_code != 200 or without_ms(r.json()) != plain:
                bad.append(f"{x['id']}: {extra} gives a different response ({r.status_code})")
    return bad

def t11(c, ref):
    bad = []
    j = post(c, JIO, sender="JM-JIOCPN-P").json()
    if j["level"] != "promotional" or j["sender"] != {"kind": "dlt", "suffix": "P", "header": "JIOCPN", "label": "Registered business · Promotional"}:
        bad.append(f"Jio + JM-JIOCPN-P: level {j['level']}, sender {j['sender']}")
    r = post(c, JIO, sender="+91 98765 43210")
    if r.json()["sender"] != {"kind": "mobile", "suffix": None, "header": None, "label": "Personal mobile number"} or "98765" in r.text or "43210" in r.text:
        bad.append(f"mobile sender: {r.json()['sender']}, digits in the response: {'98765' in r.text or '43210' in r.text}")
    r = post(c, JIO, sender=12345)
    if r.status_code != 422:
        bad.append(f"a non-string sender: {r.status_code}")
    return bad

def t12(c, ref):
    marker_text, marker_sender = "ZQXJ-TEXT-MARKER share your OTP now", "ZQ-XJMKR-P"
    records, buf = [], io.StringIO()
    class Keep(logging.Handler):
        def emit(self, record):
            records.append(self.format(record))
    h = Keep(level=logging.DEBUG)
    loggers = [logging.getLogger(n) for n in ("", "uvicorn", "uvicorn.error", "uvicorn.access", "fastapi", "starlette")]
    saved = [(lg, lg.level) for lg in loggers]
    import shield.api.main as api
    real_analyse = api.analyse
    def boom(text, *a, **k):   # a failing analysis whose exception carries the input, as a pydantic error would
        raise ValueError(f"cannot read {text!r} from {k.get('sender')!r}")
    try:
        for lg in loggers:
            lg.addHandler(h)
            lg.setLevel(logging.DEBUG)
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            codes = [post(c, marker_text, sender=marker_sender).status_code, post(c, marker_text, sender="+91 98765 43210").status_code]
            api.analyse = boom
            codes.append(post(c, marker_text, sender=marker_sender).status_code)
    finally:
        api.analyse = real_analyse
        for lg, lvl in saved:
            lg.removeHandler(h)
            lg.setLevel(lvl)
    seen = "\n".join(records) + buf.getvalue()
    bad = [] if codes == [200, 200, 500] else [f"status codes {codes}, wanted [200, 200, 500]"]
    bad += [f"{name} found in the captured logs / output" for name, m in (("text", "ZQXJ"), ("sender", "XJMKR"), ("mobile", "98765")) if m in seen]
    return bad

# ---------------------------------------------------------------- W1: /api/check (schema "6")
KINDS_501 = ["qr"]   # W6b B1a: lookup and questionnaire are independently available
NOT_AVAILABLE = {"detail": "This check is not available yet."}
NOT_A_LINK = {"detail": "Paste a single link to check."}
EMAIL_INCOMPLETE = {"detail": "Add the subject and the body of the email to check."}
EMAIL_TOO_LONG = {"detail": "Paste the part with the request and the links (at most 20,000 characters)."}
BARE_LINKS = ["https://sbi-kyc-update.top/login", "see http://bit.ly/3xYz", "www.example.com/a"]
FLAGGED = ("suspicious", "likely_scam")

def check(c, kind, **fields):
    return c.post("/api/check", json={"kind": kind, **fields})

def t13(c, ref):
    bad = []
    for kind, want in (("auto", "message"), ("message", "message")):
        r = check(c, kind, text=SBI_OTP)
        if r.status_code != 200 or r.json()["input"] != want:
            bad.append(f"{kind}: {r.status_code} input {r.json().get('input') if r.status_code == 200 else r.text}")
    r = check(c, "link", text="https://example.com/login")
    if r.status_code != 200 or r.json()["input"] != "link":
        bad.append(f"link: {r.status_code} {r.text[:100]}")
    r = check(c, "email", subject="Account blocked", body=SBI_OTP)
    if r.status_code != 200 or r.json()["input"] != "email":
        bad.append(f"email: {r.status_code} {r.text[:100]}")
    for k in KINDS_501:
        for fields in ({}, {"text": "rajesh@ybl"}):
            r = check(c, k, **fields)
            if (r.status_code, r.json()) != (501, NOT_AVAILABLE):
                bad.append(f"{k} {sorted(fields)}: {r.status_code} {r.text}")
    for kind, fields, want in (("app", {"text": "Sample App"}, "cant_judge"),
                               ("apk", {"delivery_source": "message", "context": "kyc"}, "likely_scam")):
        r = check(c, kind, **fields)
        j = r.json()
        if r.status_code != 200 or (j.get("module"), j.get("input"), j.get("level")) != ("apps", kind, want):
            bad.append(f"{kind}: accepted feature contract failed")
        elif j["details"]["kind"] != "app" or j["schema_version"] != "6":
            bad.append(f"{kind}: App details or schema incorrect")
        elif kind == "app" and j["reasons"] != ["Not in our list yet"]:
            bad.append("app: exact lookup miss copy incorrect")
    for body in ({"kind": "bogus", "text": "hi there friend"}, {"text": "hi there friend"}, {}):
        r = c.post("/api/check", json=body)
        if r.status_code != 422:
            bad.append(f"{sorted(body)}: {r.status_code}, wanted 422")
    r = c.request("GET", "/api/check")
    if r.status_code != 405:
        bad.append(f"GET /api/check: {r.status_code}")
    return bad

def t14(c, ref):
    bad = []
    for kind in ("auto", "message", "link", "email", "qr", "app"):
        r = check(c, kind, text="hello there friend", x=1)
        if r.status_code != 422:
            bad.append(f"{kind} + unknown field: {r.status_code}")
    for fields in ({"text": 5}, {"subject": 5}, {"body": ["a"]}, {"sender": 12345}, {"live": "maybe"}, {"expand": "x"}):
        r = check(c, "auto", **fields)
        if r.status_code != 422:
            bad.append(f"{fields}: {r.status_code}")
    return bad

def t15(c, ref):
    bad = []
    for n, x in enumerate(INPUTS):
        want = without_ms(post(c, x["text"]).json())
        for kind in (("auto", "message") if n % 5 == 0 else ("auto",)):
            r = check(c, kind, text=x["text"])
            if r.status_code != 200 or without_ms(r.json()) != want:
                bad.append(f"{x['id']} {kind}: differs from /api/analyse ({r.status_code})")
    for t in BARE_LINKS:
        a, k = post(c, t).json(), check(c, "link", text=t)
        if k.status_code != 200 or without_ms(k.json()) != without_ms(a) or a["input"] != "link":
            bad.append(f"link {t!r}: differs from /api/analyse, or input {a.get('input')!r}")
    tm, um = ref
    for x in INPUTS[:12]:
        subject = "Re: your account"
        r = check(c, "email", subject=subject, body=x["text"])
        text = subject + "\n\n" + x["text"]
        want = to_report(text, analyse(text, tm, um), input="email").model_dump(mode="json")
        j = r.json()
        if r.status_code != 200 or without_ms(j) != without_ms(want):
            bad.append(f"email {x['id']}: differs from router.analyse(subject + body)")
            continue
        if j["details"] is not None or j["input"] != "email" or j["module"] != "messages":
            bad.append(f"email {x['id']}: details {j['details']}, input {j['input']}, module {j['module']}")
        if (EMAIL_ADVICE in j["advice"]) != (j["level"] in FLAGGED) or (j["advice"] and j["level"] in FLAGGED and j["advice"].count(EMAIL_ADVICE) != 1):
            bad.append(f"email {x['id']}: level {j['level']}, email advice present = {EMAIL_ADVICE in j['advice']}")
        if len(j["advice"]) > 5:
            bad.append(f"email {x['id']}: {len(j['advice'])} advice items")
    return bad

def t16(c, ref):
    bad = []
    def want(r, status, detail, what):
        if (r.status_code, r.json()) != (status, detail):
            bad.append(f"{what}: {r.status_code} {r.text[:120]}")
    want(check(c, "link", text="Please click this link to verify your account now"), 422, NOT_A_LINK, "link with prose")
    want(check(c, "link", text="http://a.com http://b.com"), 422, NOT_A_LINK, "two links")
    want(check(c, "link", text="rajesh@ybl"), 422, NOT_A_LINK, "link kind with a UPI ID")
    want(check(c, "link", text=""), 422, EMPTY, "link, empty")
    want(check(c, "link"), 422, EMPTY, "link, no text")
    want(check(c, "auto", text="   \n"), 422, EMPTY, "auto, blank")
    want(check(c, "message", text="a" * 20001), 422, TOO_LONG, "message, 20,001 chars")
    want(check(c, "email", subject="", body="hello"), 422, EMAIL_INCOMPLETE, "email, empty subject")
    want(check(c, "email", subject="hello", body="  "), 422, EMAIL_INCOMPLETE, "email, blank body")
    want(check(c, "email", body="hello there friend"), 422, EMAIL_INCOMPLETE, "email, no subject")
    want(check(c, "email", subject="hello"), 422, EMAIL_INCOMPLETE, "email, no body")
    want(check(c, "email", subject="s", body="a" * 20000), 422, EMAIL_TOO_LONG, "email over the cap")
    if check(c, "email", subject="s", body="a" * 19990).status_code != 200:
        bad.append("an email just under the cap is refused")
    ex = {"detail": "Only a short link from this message can be revealed."}
    want(check(c, "auto", text="see https://bit.ly/3xYz", expand=["https://bit.ly/3xYz"]), 422, ex, "expand without live")
    want(check(c, "email", subject="s", body="see https://bit.ly/3xYz now please", expand=["https://bit.ly/3xYz"]), 422, ex, "email: expand without live")
    return bad

def t17(c, ref):
    cases = [("auto", {"text": SBI_OTP}), ("message", {"text": "Pay at https://sbi-kyc-update.top/login or https://bit.ly/3xYz right now"}),
             ("link", {"text": "https://sbi-kyc-update.top/login"}), ("link", {"text": "https://bit.ly/3xYz"}),
             ("email", {"subject": "KYC", "body": "Your SBI account is blocked. Verify at http://sbi-kyc-verify.xyz/login or https://bit.ly/3xYz"})]
    bad = []
    with network_gate() as attempts:
        for kind, fields in cases:
            r = check(c, kind, **fields)
            if r.status_code != 200:
                bad.append(f"{kind}: status {r.status_code}")
            elif not r.json()["children"]:
                bad.append(f"{kind}: no link was analysed")
        for k in KINDS_501 + ["bogus"]:
            check(c, k, text="https://sbi-kyc-update.top/login")
        if attempts:
            bad.append(f"outbound attempts on /api/check: {attempts}")
    return bad

def t18(c, ref):
    m_text, m_subject, m_body, m_sender = "ZQXJ-TEXT-MARKER", "QWVB-SUBJECT-MARKER", "PLMK-BODY-MARKER", "ZQ-XJMKR-P"
    records, buf = [], io.StringIO()
    class Keep(logging.Handler):
        def emit(self, record):
            records.append(self.format(record))
    h = Keep(level=logging.DEBUG)
    loggers = [logging.getLogger(n) for n in ("", "uvicorn", "uvicorn.error", "uvicorn.access", "fastapi", "starlette")]
    saved = [(lg, lg.level) for lg in loggers]
    import shield.api.main as api
    real_analyse = api.analyse
    def boom(text, *a, **k):
        raise ValueError(f"cannot read {text!r} from {k.get('sender')!r}")
    codes = []
    try:
        for lg in loggers:
            lg.addHandler(h)
            lg.setLevel(logging.DEBUG)
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            codes.append(check(c, "auto", text=m_text + " share your OTP now", sender=m_sender).status_code)
            codes.append(check(c, "link", text=m_text + " this is not a single link at all").status_code)
            codes.append(check(c, "email", subject=m_subject, body=m_body + " share your OTP now", sender=m_sender).status_code)
            codes.append(check(c, "email", subject=m_subject, body="").status_code)
            codes.append(check(c, "qr", text=m_text, sender=m_sender).status_code)
            codes.append(c.post("/api/check", json={"kind": "auto", "text": m_text, "bogus": m_body}).status_code)
            api.analyse = boom
            codes.append(check(c, "auto", text=m_text + " share your OTP now", sender=m_sender).status_code)
            codes.append(check(c, "email", subject=m_subject, body=m_body, sender=m_sender).status_code)
            codes.append(check(c, "link", text="https://zqxj-text-marker.example/x").status_code)
    finally:
        api.analyse = real_analyse
        for lg, lvl in saved:
            lg.removeHandler(h)
            lg.setLevel(lvl)
    seen = "\n".join(records) + buf.getvalue()
    want = [200, 422, 200, 422, 501, 422, 500, 500, 500]
    bad = [] if codes == want else [f"status codes {codes}, wanted {want}"]
    bad += [f"{name} found in the captured logs / output" for name, m in (("text", "ZQXJ"), ("subject", "QWVB"), ("body", "PLMK"), ("sender", "XJMKR"), ("link", "zqxj-text")) if m.lower() in seen.lower()]
    return bad

def t19(c, ref):
    bad = []
    for t, want in (("https://sbi-kyc-update.top/login", "link"), ("see http://bit.ly/3xYz", "link"), (SBI_OTP, "message"), ("rajesh@ybl", "message"),
                    ("upi://pay?pa=shop@ybl&pn=Shop&am=100", "message"), ("ok", "message"), ("rajesh@ybl is requesting Rs 500. Approve to receive.", "message")):
        j = post(c, t).json()
        if j["input"] != want or j["details"] is not None or j["module"] != "messages":
            bad.append(f"{t[:40]!r}: input {j['input']!r} (wanted {want!r}), details {j['details']}, module {j['module']}")
    for x in INPUTS:
        j = post(c, x["text"]).json()
        if j["input"] not in ("message", "link") or j["details"] is not None or any(ch["input"] is not None or ch["details"] is not None for ch in j["children"]):
            bad.append(f"{x['id']}: input {j['input']!r}, details {j['details']}, or a child with input / details")
    return bad

# ---------------------------------------------------------------- W4: the Payment tab (/api/check upi_id / payment_request / payment_proof, plan 8.1)
#   T20 upi_id: a bare ID -> 200, module transactions, input upi_id, details present; every started answer -> Can't judge, with no UP14 / UP15 evidence
#   T21 payment_request: the refund text -> Likely scam (UP13) whatever the answer; Report.input comes from the engine (a bare ID sent as payment_request is upi_id and the reverse)
#   T22 payment_proof -> Can't judge, input payment_proof, module transactions; every other field is ignored (text, started, live, expand, sender)
#   T23 422 with fixed sentences: blank / over-long (20,001 and the engine's 5,000 cap) text for upi_id and payment_request; started on a message / link / email / auto / qr kind; started not a boolean
#   T24 zero network: T7's gate on the three payment kinds (live: true, expand and a link in the text included), 0 attempts
#   T25 nothing the user typed reaches a log or stdout / stderr, including a failing engine and the 422 / 501 answers
#   T26 qr remains 501; App lookup fails closed and questionnaire requires answers, not a filename; upi:// remains an upi_id
PAY_ID = "shop.name@okhdfcbank"
PAY_REQ = "Rs 5000 refund request from kyc.support@ybl, approve to receive money"
PAY_FIXED = {"upi_id_empty": "Paste a UPI ID or the payment request to check.",
             "too_long": "This is too long. Paste only the UPI ID or the payment request (at most 5,000 characters).",
             "started": "The question about starting the payment is only for the payment checks."}

def pay(c, kind, text, started="omit", **extra):
    body = {"kind": kind, "text": text, **extra}
    if started != "omit":
        body["started"] = started
    return c.post("/api/check", json=body)

def t20(c, ref):
    bad = []
    for kind in ("upi_id", "payment_request"):
        for started, want in (("omit", "cant_judge"), (None, "cant_judge"), (True, "cant_judge"), (False, "cant_judge")):
            r = pay(c, kind, PAY_ID, started)
            j = r.json() if r.status_code == 200 else {}
            if r.status_code != 200 or (j["module"], j["input"], j["level"]) != ("transactions", "upi_id", want) or j["details"] is None:
                bad.append(f"{kind} started={started!r}: {r.status_code} {(j.get('module'), j.get('input'), j.get('level'))}, wanted upi_id / {want}")
            else:
                if any(e["id"] in ("rule.upi_started", "rule.upi_not_started") for e in j["evidence"]):
                    bad.append("non-request ID has started evidence")
                try:
                    Report.model_validate(j)
                except Exception:
                    bad.append(f"{kind} started={started!r}: the response is not a valid Report")
    return bad

def t21(c, ref):
    bad = []
    for kind in ("payment_request", "upi_id"):
        for started in ("omit", True, False):
            r = pay(c, kind, PAY_REQ, started)
            j = r.json() if r.status_code == 200 else {}
            if r.status_code != 200 or (j["module"], j["input"], j["level"]) != ("transactions", "payment_request", "likely_scam"):
                bad.append(f"{kind} started={started!r}: {r.status_code} {(j.get('module'), j.get('input'), j.get('level'))}")
    for text in ("pay to ramesh.stores@ybl", "Some ordinary text", "Rs 500 payment request from shop@ybl, Approve / Decline"):
        for started, request_level in (("omit", "cant_judge"), (True, "no_warning_signs"), (False, "suspicious")):
            r = pay(c, "payment_request", text, started)
            j = r.json()
            is_request = "payment request" in text
            want = request_level if is_request else "cant_judge"
            if r.status_code != 200 or j.get("level") != want:
                bad.append(f"request gate: {r.status_code} {j.get('level')}, wanted {want}")
            if is_request:
                expected = "rule.upi_started" if started is True else "rule.upi_not_started" if started is False else None
                found = {e["id"] for e in j.get("evidence", [])} & {"rule.upi_started", "rule.upi_not_started"}
                if found != ({expected} if expected else set()):
                    bad.append("request started evidence does not match the answer")
            if not is_request and any(e["id"] in ("rule.upi_started", "rule.upi_not_started") for e in j["evidence"]):
                bad.append("non-request text has started evidence")
    return bad

def t22(c, ref):
    bad = []
    base = c.post("/api/check", json={"kind": "payment_proof"})
    for extra in ({}, {"text": PAY_REQ}, {"started": True}, {"started": False}, {"live": True, "expand": ["https://bit.ly/x"]}, {"sender": "JM-JIOCPN-P", "subject": "s", "body": "b"}):
        r = c.post("/api/check", json={"kind": "payment_proof", **extra})
        j = r.json() if r.status_code == 200 else {}
        if r.status_code != 200 or (j["module"], j["input"], j["level"]) != ("transactions", "payment_proof", "cant_judge"):
            bad.append(f"{sorted(extra)}: {r.status_code} {(j.get('module'), j.get('input'), j.get('level'))}")
        elif base.status_code == 200 and without_ms(j) != without_ms(base.json()):
            bad.append(f"{sorted(extra)}: the Report depends on a field payment_proof must ignore")
    return bad

def t23(c, ref):
    bad = []
    def want(r, code, detail, label):
        if (r.status_code, r.json().get("detail")) != (code, detail):
            bad.append(f"{label}: {r.status_code} {r.text[:120]}, wanted {code} {detail!r}")
    for kind in ("upi_id", "payment_request"):
        for blank in ("", "   ", "\n\t "):
            want(pay(c, kind, blank), 422, PAY_FIXED["upi_id_empty"], f"{kind} blank {blank!r}")
        want(c.post("/api/check", json={"kind": kind}), 422, PAY_FIXED["upi_id_empty"], f"{kind} no text")
        want(pay(c, kind, "a" * 20001), 422, PAY_FIXED["too_long"], f"{kind} 20,001")
        want(pay(c, kind, "word " * 1500), 422, PAY_FIXED["too_long"], f"{kind} 7,500 (engine cap)")
        r = pay(c, kind, "word " * 900)   # 4,500 characters: under the engine's cap, still answered
        if r.status_code != 200:
            bad.append(f"{kind} 4,500 characters: {r.status_code}")
    for kind, fields in (("message", {"text": SBI_OTP}), ("auto", {"text": SBI_OTP}), ("link", {"text": "https://example.com/a"}),
                         ("email", {"subject": "s", "body": SBI_OTP}), ("qr", {"text": PAY_ID}), ("app", {"text": "x"})):
        for started in (True, False):
            r = check(c, kind, started=started, **fields)
            exp = (501, NOT_AVAILABLE["detail"]) if kind in KINDS_501 else (422, PAY_FIXED["started"])
            if (r.status_code, r.json().get("detail")) != exp:
                bad.append(f"{kind} started={started}: {r.status_code} {r.text[:100]}, wanted {exp[0]}")
        r = check(c, kind, **fields)   # started absent / null is fine on every kind
        if r.status_code == 422:
            bad.append(f"{kind} without started: 422")
        r = check(c, kind, started=None, **fields)
        if r.status_code == 422:
            bad.append(f"{kind} started null: 422")
    for v in ("yes", 1.5, [True], {"a": 1}):
        r = pay(c, "upi_id", PAY_ID, v)
        if r.status_code != 422:
            bad.append(f"started={v!r}: {r.status_code}, wanted 422")
    return bad

def t24(c, ref):
    cases = [("upi_id", {"text": PAY_ID}), ("upi_id", {"text": PAY_ID, "started": False, "live": True}),
             ("payment_request", {"text": PAY_REQ + " https://sbi-kyc-update.top/login https://bit.ly/3xYz", "started": True, "live": True, "expand": ["https://bit.ly/3xYz"]}),
             ("payment_request", {"text": PAY_REQ}), ("payment_proof", {}), ("payment_proof", {"live": True})]
    bad = []
    with network_gate() as attempts:
        for kind, fields in cases:
            r = check(c, kind, **fields)
            if r.status_code != 200:
                bad.append(f"{kind} {sorted(fields)}: status {r.status_code}")
            elif r.json()["children"]:
                bad.append(f"{kind}: a link was analysed (children present)")
        if attempts:
            bad.append(f"outbound attempts on the payment kinds: {attempts}")
    return bad

def t25(c, ref):
    m = "ZQXJ-PAY-MARKER"
    records, buf = [], io.StringIO()
    class Keep(logging.Handler):
        def emit(self, record):
            records.append(self.format(record))
    h = Keep(level=logging.DEBUG)
    loggers = [logging.getLogger(n) for n in ("", "uvicorn", "uvicorn.error", "uvicorn.access", "fastapi", "starlette", "shield")]
    saved = [(lg, lg.level) for lg in loggers]
    import shield.api.main as api
    real = api.transactions.check_text
    def boom(text, *a, **k):
        raise ValueError(f"cannot read {text!r}")
    codes = []
    try:
        for lg in loggers:
            lg.addHandler(h)
            lg.setLevel(logging.DEBUG)
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            codes.append(pay(c, "upi_id", m.lower() + "@ybl", True).status_code)
            codes.append(pay(c, "payment_request", m + " refund request Rs 900, approve to receive money", False).status_code)
            codes.append(pay(c, "payment_request", m + " " * 3 + "x" * 25000).status_code)
            codes.append(pay(c, "payment_request", m + " word" * 1500).status_code)
            codes.append(pay(c, "upi_id", "   ").status_code)
            codes.append(check(c, "auto", text=m, started=True).status_code)
            codes.append(check(c, "qr", text=m, started=True).status_code)
            api.transactions.check_text = boom
            codes.append(pay(c, "upi_id", m.lower() + "@ybl").status_code)
            codes.append(pay(c, "payment_request", m + " refund").status_code)
    finally:
        api.transactions.check_text = real
        for lg, lvl in saved:
            lg.removeHandler(h)
            lg.setLevel(lvl)
    seen = "\n".join(records) + buf.getvalue()
    want = [200, 200, 422, 422, 422, 422, 501, 500, 500]
    bad = [] if codes == want else [f"status codes {codes}, wanted {want}"]
    if "zqxj" in seen.lower():
        bad.append("the payment text was found in the captured logs / output")
    return bad

def t26(c, ref):
    bad = []
    for k in KINDS_501:
        for fields in ({}, {"text": PAY_ID}):
            r = check(c, k, **fields)
            if (r.status_code, r.json()) != (501, NOT_AVAILABLE):
                bad.append(f"{k} {sorted(fields)}: {r.status_code} {r.text[:100]}")
    for fields in ({}, {"text": PAY_ID}):
        r = check(c, "apk", **fields)
        if (r.status_code, r.json()) != (422, {"detail": "Check the App fields and complete both questionnaire answers."}):
            bad.append("apk: missing answers must give fixed validation, never a verdict")
    r = check(c, "app", text=PAY_ID)
    if r.status_code != 200 or r.json().get("reasons") != ["Not in our list yet"]:
        bad.append("app: even an ID-shaped lookup must fail closed with exact miss copy")
    for source, context, level in (("website", "other", "no_warning_signs"), ("whatsapp", "other", "suspicious"), ("unknown", "bill", "likely_scam")):
        r = check(c, "apk", delivery_source=source, context=context)
        if r.status_code != 200 or r.json().get("level") != level or "No file was analysed." not in r.json()["details"]["note"]:
            bad.append("apk: questionnaire without filename must give its own limited verdict")
    # Pasted UPI URIs now use the same strict decoder as image QR payloads.
    j = pay(c, "payment_request", "upi://pay?pa=shop@ybl&pn=Shop&am=100").json()
    if (j.get("module"), j.get("input")) != ("transactions", "qr"):
        bad.append(f"upi:// string: {(j.get('module'), j.get('input'))}")
    base = j
    for started in (True, False):
        r = pay(c, "payment_request", "upi://pay?pa=shop@ybl&pn=Shop&am=100", started)
        got = r.json()
        if r.status_code != 200 or got["level"] != "cant_judge" or any(e["id"] in ("rule.upi_started", "rule.upi_not_started") for e in got["evidence"]):
            bad.append("upi:// started changed the verdict or added started evidence")
        for report in (base, got):
            report["meta"].pop("ms", None)
        if got != base:
            bad.append("upi:// started changed the Report")
    return bad


def t27_payment_provenance(c, ref):
    """Slice 1: the existing endpoint carries offline display facts, including malformed/proof results."""
    warning = "A registered name or merchant status does not prove legitimacy. Scammers may use mule accounts."
    registered = "Not retrieved. Check the registered name in your UPI app's Pay to UPI ID screen and stop before paying."
    cases = [("upi_id", {"text": "testuser@okhdfcbank"}, "Google Pay", "Unknown"),
             ("upi_id", {"text": "testuser@sbi"}, "State Bank of India", "Unknown"),
             ("upi_id", {"text": "testuser@zzbank"}, "Unknown", "Unknown"),
             ("upi_id", {"text": "9000000000@ybl"}, "PhonePe", "Appears to be a person"),
             ("upi_id", {"text": "@@"}, "Unknown", "Unknown"),
             ("payment_request", {"text": "Test Traders is requesting Rs 100 from testuser@ybl"}, "PhonePe", "Unknown"),
             ("payment_request", {"text": "upi://pay?pa=9000000000@ybl&pn=Test%20Traders&mc=5411&am=100"}, "Unknown", "Unknown"),
             ("payment_proof", {}, "Unknown", "Unknown")]
    bad = []
    with network_gate() as attempts:
        for index, (kind, fields, app_name, recipient) in enumerate(cases):
            response = check(c, kind, **fields)
            if response.status_code != 200:
                bad.append(f"case {index}: HTTP {response.status_code}")
                continue
            rep = Report.model_validate(response.json())
            if rep.details is None:
                bad.append(f"case {index}: missing payment fact sheet")
                continue
            facts = {f.key: f for f in rep.details.facts}
            expected = {"handle": app_name, "linked_bank": "Not verified", "recipient_type": recipient,
                        "qr_name": "Test Traders" if fields.get("text", "").startswith("upi://") else "Unavailable", "mcc": "Unavailable", "registered_name": registered}
            if any(key not in facts or facts[key].value != value for key, value in expected.items()):
                bad.append(f"case {index}: incorrect offline provenance or unavailable values")
            handle_label = "handle suffix (inferred from handle)" if app_name == "State Bank of India" else "Payment app (inferred from handle)"
            if facts["handle"].label != handle_label or rep.details.note.count(warning) != 1:
                bad.append(f"case {index}: approved label or warning missing")
            if app_name == "State Bank of India" and facts["handle"].why != "This suffix is associated with a bank name. It does not show the linked bank.":
                bad.append(f"case {index}: bank-named suffix explanation incorrect")
            if fields.get("text", "").startswith("upi://"):
                if not (facts["amount"].value == "₹100" and facts["note"].value == "Not specified"
                        and facts["qr_name"].status == "ok" and facts["identity"].value == "Not verified"
                        and facts["bank"].value == "Cannot determine from this QR"
                        and "9000000000" not in rep.model_dump_json() and rep.level == Level.CANT_JUDGE):
                    bad.append(f"case {index}: decoded fields or unverified identity incorrect")
            elif "amount" in facts or "note" in facts:
                bad.append(f"case {index}: text metadata was extracted")
            if "payee_name" in facts:
                bad.append(f"case {index}: QR name confused with supplied name")
            if recipient != "Unknown" and ("unverified" not in (facts["recipient_type"].why or "") or facts["recipient_type"].source != "UPI ID local part"):
                bad.append(f"case {index}: inference lacks attributed, unverified evidence")
            if any(f.sent is not None for f in facts.values()) or rep.pending or rep.children:
                bad.append(f"case {index}: payment has outbound or pending checks")
        if attempts:
            bad.append(f"outbound attempts: {len(attempts)}")
    return bad


CHECKS = [("T1", "GET /api/health", t1), ("T2", "every tricky input over HTTP == to_report(analyse(...)), ignoring meta.ms", t2),
          ("T3", "responses validate as Report v6, meta.ms rounded", t3), ("T4", "empty and whitespace-only text -> 422", t4),
          ("T5", "20,001 characters -> 422 (20,000 -> 200)", t5), ("T6", "wrong method -> 405", t6),
          ("T7", "no outbound network during analysis", t7), ("T8", "unknown body field -> 422", t8),
          ("T9", "SBI / OTP message: response advice == ADVICE[level]", t9),
          ("T10", "sender absent / null / '' / '   ' -> the same response, sender null", t10),
          ("T11", "Jio + JM-JIOCPN-P -> promotional; a mobile number is never echoed; non-string sender -> 422", t11),
          ("T12", "no text or sender in any log record or on stdout / stderr, even when the analysis fails", t12),
          ("T13", "/api/check: built kinds -> 200; App lookup fails closed, questionnaire has own verdict; qr -> fixed 501; unknown / missing kind -> 422", t13),
          ("T14", "/api/check: unknown field or wrong type -> 422 (extra=forbid)", t14),
          ("T15", "/api/check: auto / message == /api/analyse; link == /api/analyse; email == router.analyse(subject + body) with input email, email advice on a warning", t15),
          ("T16", "/api/check: fixed 422 messages (link with prose, empty, too long, incomplete email, expand without live)", t16),
          ("T17", "/api/check: no outbound network on the offline path (message, link, email, 501 kinds)", t17),
          ("T18", "/api/check: no text, subject, body, sender or link in any log record or on stdout / stderr, even when the analysis fails", t18),
          ("T19", "/api/analyse: input is link for a bare link and message otherwise; details null; children have no input", t19),
          ("T20", "W4 upi_id: transactions / upi_id, started absent / null -> Can't judge, all answers -> Can't judge, no UP14 / UP15", t20),
          ("T21", "W4 payment_request: the refund request -> Likely scam for every answer; input comes from the engine", t21),
          ("T22", "W4 payment_proof -> Can't judge, ignores every other field", t22),
          ("T23", "W4 payment 422s: blank, over-long (20,001 and the 5,000 cap), started on other kinds or not a boolean; fixed sentences", t23),
          ("T24", "W4 payment kinds make no outbound network call (live, expand and links in the text included)", t24),
          ("T25", "W4 payment text in no log record or stdout / stderr, even when the engine fails", t25),
          ("T26", "qr still 501; App lookup fails closed; questionnaire requires answers and works without filename; upi:// remains an upi_id", t26),
          ("T27", "Payment slice 1: attributed offline facts, unavailable verification and warning on all result kinds", t27_payment_provenance)]

def run():
    ref = (load_text_model(), load_url_model())   # a second, independent copy of the models: the HTTP layer must not change a result
    out = []
    with TestClient(app) as c:
        for tid, what, fn in CHECKS:
            out.append((tid, what, fn(c, ref)))
    return out

def test_api():
    bad = [f"{tid}: {b}" for tid, _, bs in run() for b in bs]
    assert not bad, "\n".join(bad)

if __name__ == "__main__":
    results = run()
    for tid, what, bad in results:
        print(f"{'FAIL' if bad else 'PASS'} {tid} {what}")
        for b in bad[:10]:
            print("    " + b.encode("ascii", "backslashreplace").decode()[:300])
    print(f"\n{sum(not b for _, _, b in results)}/{len(results)} passed")
    sys.exit(1 if any(b for _, _, b in results) else 0)
