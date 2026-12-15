import contextlib, datetime as dt, hashlib, os, sys
from unittest.mock import Mock, patch

import pytest

HERE = os.path.dirname(os.path.abspath(globals().get("__file__", "tests/test_lang.py")))   # exec()-ed from the project root there is no __file__
sys.path[:0] = [os.path.join(HERE, "..", "src"), HERE]
from demo_check import load_demo
from shield import config
from shield.contracts import Level, Report
from shield.core import report, router
from shield.core.lang import ENGLISH_ONLY_LINE, LANG_CAP_LINE, LANG_CAP_NEEDS_REVIEW, detect_lang
from shield.core.report import to_report
from shield.core.router import analyse, apply_language_cap
from shield.links.lexical import load_url_model
from shield.links.lists import LinkLists
from shield.messages.text_head import load_text_model
import test_contracts as tc
from test_gambling import StubUrl
from test_links_live import FIXTURES, NOW
from tricky_inputs import INPUTS

# python tests/test_lang.py   (from the project root; needs the URL model; the end-to-end checks use a stub text head with a fixed score, so they do not
# depend on which head is active; Z7 uses the active head). D5 section 6 + D6: in Hindi, Kannada and Hinglish the text model alone reaches at most Suspicious.
#   Z1  detect_lang on en / hi / kn / Hinglish / mixed / emoji-only / numbers-only / link-only / other-script / empty
#   Z2  the cap line: English wording, Hindi and Kannada in their scripts, hi / kn marked needs-review
#   Z3  a kn, hi or Hinglish message the text head scores Likely scam is shown Suspicious, with the reason line last, meta.lang set, score in the band;
#       the same score in English stays Likely scam; lang_cap=False and a Suspicious text score change nothing
#   Z4  not capped: a kn message with a blocklisted link stays Likely scam; an OTP request still forces at least Suspicious (rules are not lowered)
#   Z5  apply_language_cap on hand-built results: only "text Likely, no link rated Suspicious or higher, no Likely-floor investment rule" is capped
#   Z6  Report.meta.lang is set on every Report, a valid label
#   Z7  contract inputs + demo set with the active head: the cap changes only Likely scam -> Suspicious, only in a capped language. Only d15/hi changes in the demo, on either head.

class Stub:
    """A text head with a fixed score (the router only reads thresholds, score and explain)."""
    name, thresholds = "stub", (0.1, 0.4)
    def __init__(self, score): self.s = score
    def score(self, prepared): return self.s
    def explain(self, prepared, k=14): return []

_URL = []
def url_model():
    if not _URL:
        _URL.append(load_url_model())
    return _URL[0]

def run(text, score, **kw):
    r = analyse(text, Stub(score), url_model(), **kw)
    return r, to_report(text, r)

# The clock of the link checks (reputation.assess). Without a pin it is the wall clock, so "OpenPhish updated N days ago" counted the days since
# the fixture lists' download date (2026-10-18) on the real calendar. The byte hashes of test_english_reports_match_head_bytes were recorded at
# 92cf092 (2026-11-20 20:36 UTC), when that read "updated 33 days ago"; at 2026-11-21 00:00 UTC it became 34 days and the hash broke (BUGS.md).
# The lists' own clock (NOW, used for the 7-day freshness rule) is unchanged.
REPORT_CLOCK = dt.datetime(2026, 11, 20, 20, 36, 14, tzinfo=dt.timezone.utc)   # 92cf092

@contextlib.contextmanager
def fixture_lists():
    saved, saved_ab = router.load_lists, router.assess_background
    router.load_lists = lambda: LinkLists(root=FIXTURES, now=NOW)
    router.assess_background = lambda l, lists_, live_=None, state="pending", now=None: saved_ab(l, lists_, live_, state, REPORT_CLOCK)
    try:
        yield
    finally:
        router.load_lists, router.assess_background = saved, saved_ab

KN_SCAM = "ನಿಮ್ಮ ಬ್ಯಾಂಕ್ ಖಾತೆ ನಿರ್ಬಂಧಿಸಲಾಗುತ್ತದೆ. ಈಗಲೇ KYC ನವೀಕರಿಸಿ ಮತ್ತು ಬಹುಮಾನ ಪಡೆಯಿರಿ"
HI_SCAM = "आपका बैंक खाता बंद हो जाएगा। अभी KYC अपडेट करें और इनाम पाएं"
HG_SCAM = "Aapka khata band ho jayega, kripya turant KYC update karein aur inaam paayein"
EN_SCAM = "Your bank account will be blocked. Update KYC now and claim your prize"

DETECT = [
    ("English sentence", "Your account is blocked. Click here to verify now", "en"),
    ("English greeting that contains 'hi'", "hi, how are you? ok see you at the bank", "en"),
    ("English with one Hindi word", "Please share the prize money, ji", "en"),
    ("Hindi", "आपका खाता बंद हो जाएगा, कृपया अपडेट करें", "hi"),
    ("Hindi with English brand and KYC", "आपका SBI खाता बंद हो जाएगा, कृपया KYC अपडेट करें", "hi"),
    ("Hindi with digits and danda", "आपका OTP 123456 है। किसी को न बताएं।", "hi"),
    ("Kannada", "ನಿಮ್ಮ ಖಾತೆ ಬಂದ್ ಆಗುತ್ತದೆ, ದಯವಿಟ್ಟು ನವೀಕರಿಸಿ", "kn"),
    ("Kannada with English brand", "ನಿಮ್ಮ SBI ಖಾತೆ ಬಂದ್ ಆಗುತ್ತದೆ, KYC ನವೀಕರಿಸಿ", "kn"),
    ("Hinglish (Latin Hindi)", "Aapka account band ho jayega, kripya turant KYC update karein", "hinglish"),
    ("Hinglish short", "Aapka khata band hai", "hinglish"),
    ("Hinglish with a link", "Aapka khata band hai, abhi update karein https://sbi-kyc.example.top/x", "hinglish"),
    ("mixed Hindi + Kannada, Kannada larger", "आपका ನಿಮ್ಮ ಖಾತೆ ಬಂದ್ ಆಗುತ್ತದೆ ನವೀಕರಿಸಿ", "kn"),
    ("mixed English + a little Hindi (under the share)", "Dear customer your SBI account KYC is pending, please update today to avoid closure of the account खाता", "en"),
    ("emoji only", "😀😀🎉", "unknown"),
    ("numbers only", "12345 6789 0", "unknown"),
    ("link only", "https://example.com/a?b=1", "unknown"),
    ("mask tokens only", "<URL> <PHONE> <UPI_ID>", "unknown"),
    ("another script (Tamil)", "உங்கள் கணக்கு மூடப்படும்", "other"),
    ("empty", "", "unknown"),
    ("spaces and punctuation", "  ...  !! ", "unknown"),
]

def z1():
    bad = [f"{name}: {detect_lang(t)!r}, wanted {want!r}" for name, t, want in DETECT if detect_lang(t) != want]
    if detect_lang(None) != "unknown":
        bad.append("None did not give 'unknown'")
    return bad

def z2():
    bad = []
    if set(LANG_CAP_LINE) != {"en", "hi", "kn"} or set(LANG_CAP_NEEDS_REVIEW) != {"en", "hi", "kn"}:
        return ["keys must be en, hi, kn"]
    if "less tested" not in LANG_CAP_LINE["en"] or "warning" not in LANG_CAP_LINE["en"] or "verdict" not in LANG_CAP_LINE["en"]:
        bad.append(f"English line: {LANG_CAP_LINE['en']!r}")
    if detect_lang(LANG_CAP_LINE["hi"]) != "hi" or detect_lang(LANG_CAP_LINE["kn"]) != "kn":
        bad.append("the Hindi / Kannada lines are not written in their scripts")
    if LANG_CAP_NEEDS_REVIEW != {"en": False, "hi": True, "kn": True}:
        bad.append(f"needs-review flags: {LANG_CAP_NEEDS_REVIEW}")
    if len(LANG_CAP_LINE["en"]) > 120:
        bad.append("the English line is longer than an Evidence title may be")
    return bad

def z3():
    bad = []
    for name, text, lang in (("kn", KN_SCAM, "kn"), ("hi", HI_SCAM, "hi"), ("hinglish", HG_SCAM, "hinglish")):
        r, rep = run(text, 0.99)
        if r["lang"] != lang or rep.meta.lang != lang:
            bad.append(f"{name}: lang {r['lang']} / {rep.meta.lang}")
        if rep.level != Level.SUSPICIOUS or not r["lang_cap"]:
            bad.append(f"{name}: level {rep.level.value}, lang_cap {r['lang_cap']} (wanted Suspicious, capped)")
        if not rep.reasons or rep.reasons[-1] != LANG_CAP_LINE["en"] or len(rep.reasons) > 3:
            bad.append(f"{name}: reasons {rep.reasons}")
        ids = [e.id for e in rep.evidence]
        if "lang.cap" not in ids or "model.text" not in ids:
            bad.append(f"{name}: evidence ids {ids}")
        if rep.risk_score is None or not 30 <= rep.risk_score <= 69:
            bad.append(f"{name}: risk score {rep.risk_score}")
        if rep.advice != to_report(text, analyse(text, Stub(0.2), url_model())).advice:
            bad.append(f"{name}: the advice is not the Suspicious advice")
        r0, rep0 = run(text, 0.99, lang_cap=False)
        if rep0.level != Level.LIKELY_SCAM or "lang.cap" in [e.id for e in rep0.evidence]:
            bad.append(f"{name}: lang_cap=False gave {rep0.level.value}")
        r1, rep1 = run(text, 0.2)
        if rep1.level != Level.SUSPICIOUS or r1["lang_cap"] or LANG_CAP_LINE["en"] in rep1.reasons:
            bad.append(f"{name}: a Suspicious text score changed: {rep1.level.value}, reasons {rep1.reasons}")
    r, rep = run(EN_SCAM, 0.99)
    if rep.level != Level.LIKELY_SCAM or r["lang_cap"] or rep.meta.lang != "en":
        bad.append(f"English: level {rep.level.value}, capped {r['lang_cap']}, lang {rep.meta.lang}")
    return bad

def z4():
    bad = []
    with fixture_lists():
        text = KN_SCAM + " http://zqxj-listed-phish.top/login"
        r, rep = run(text, 0.99)
        if rep.level != Level.LIKELY_SCAM or r["lang_cap"]:
            bad.append(f"kn + OpenPhish link (fixture): level {rep.level.value}, capped {r['lang_cap']}")
        r, rep = run(text, 0.2)
        if rep.level != Level.LIKELY_SCAM or r["lang_cap"]:
            bad.append(f"kn + OpenPhish link, text Suspicious: level {rep.level.value}")
    otp = "Aapka khata band ho jayega, turant apna OTP share karein"
    r, rep = run(otp, 0.0)
    if not r["cred_request"] or rep.level != Level.SUSPICIOUS or not r["escalated"] or r["lang"] != "hinglish":
        bad.append(f"Hinglish OTP request, text score 0: level {rep.level.value}, cred {r['cred_request']}, lang {r['lang']}")
    r, rep = run(otp, 0.99)
    if rep.level != Level.SUSPICIOUS or not r["lang_cap"]:
        bad.append(f"Hinglish OTP request, text Likely: level {rep.level.value}, capped {r['lang_cap']}")
    return bad

def z5():
    bad = []
    def res(level, text_level, url_level, lang, invest=()):
        return {"level": level, "text_level": text_level, "url_level": url_level, "lang": lang, "invest_rules": [{"floor": f} for f in invest]}
    cases = [("text alone, kn", res(2, 2, None, "kn"), True), ("text alone, links all 0", res(2, 2, 0, "hi"), True), ("hook invest rule (floor 1) only", res(2, 2, None, "hinglish", (1,)), True),
             ("English", res(2, 2, None, "en"), False), ("unknown", res(2, 2, None, "unknown"), False),
             ("a link rated Suspicious beside a Likely text", res(2, 2, 1, "kn"), False), ("a link rated Likely scam", res(2, 2, 2, "kn"), False),
             ("text Suspicious + link Suspicious fused to Likely", res(2, 1, 1, "kn"), False), ("a money-floor investment rule", res(2, 2, None, "hi", (2,)), False),
             ("level already Suspicious", res(1, 2, None, "kn"), False), ("no text score (a bare link)", res(2, None, 2, "kn"), False)]
    for name, r, want in cases:
        apply_language_cap(r)
        got = bool(r.get("lang_cap"))
        if got != want or (want and r["level"] != 1) or (not want and r["level"] != {"level already Suspicious": 1}.get(name, 2)):
            bad.append(f"{name}: capped {got} (wanted {want}), level {r['level']}")
    return bad

def z6():
    bad = []
    for text in (KN_SCAM, EN_SCAM, "😀", "12345", "https://example.com/x"):
        rep = to_report(text, analyse(text, Stub(0.5), url_model()))
        if rep.meta.lang not in ("en", "hi", "kn", "hinglish", "unknown"):
            bad.append(f"{text[:20]!r}: meta.lang {rep.meta.lang!r}")
        Report.model_validate(rep.model_dump(mode="json"))
    return bad

_HEAD = []
def head():
    if not _HEAD:
        _HEAD.append(load_text_model())
    return _HEAD[0]

def z7():
    bad, rows = [], [(f"{kind}:{i}", t) for kind, i, t in tc.inputs()] + [(f"demo:{d['id']}", d["text"]) for d in load_demo()]
    changed = []
    demo_changes = {}
    for label, t in rows:
        a = analyse(t, head(), url_model(), lang_cap=False)["level"]
        b = analyse(t, head(), url_model(), lang_cap=True)
        if a != b["level"]:
            changed.append(label)
            if label.startswith("demo:"):
                demo_changes[label[5:]] = (a, b["level"], b["lang"])
            if (a, b["level"]) != (2, 1) or b["lang"] not in ("hi", "kn", "hinglish"):
                bad.append(f"{label}: level {a} -> {b['level']} in {b['lang']}")
    # per head: RoBERTa (D31) scores d15 (Hindi) Suspicious, not Likely, so the D5 cap changes no demo entry on that head (measured 2026-12-09)
    expected = {} if config.text_head_choice()[0] == config.ROBERTA_KIND else {"d15": (2, 1, "hi")}
    if demo_changes != expected:
        bad.append(f"demo cap changes {demo_changes}, expected exactly {expected}")
    z7.changed = changed
    return bad

CHECKS = [("Z1", f"detect_lang on {len(DETECT)} cases (en, hi, kn, Hinglish, mixed, emoji-only, numbers-only, link-only, other script, empty)", z1),
          ("Z2", "the cap line: EN wording, HI / KN in their scripts, hi / kn needs-review", z2),
          ("Z3", "kn / hi / Hinglish text-Likely -> Suspicious + reason line; English, lang_cap=False and a Suspicious score unchanged", z3),
          ("Z4", "not capped: a listed link stays Likely scam; an OTP request still forces Suspicious", z4),
          ("Z5", "apply_language_cap on hand-built results (11 cases)", z5),
          ("Z6", "meta.lang is set and valid on every Report", z6),
          ("Z7", "contract inputs + demo set, active head: only Likely -> Suspicious in hi / kn / Hinglish; exact per-head demo cap changes", z7)]

def results():
    # These checks pin the D5 policy restored by SHIELD_ENGLISH_ONLY=0.
    with patch.object(config, "ENGLISH_ONLY", False):
        return [(cid, what, fn()) for cid, what, fn in CHECKS]

def test_lang():
    bad = [f"{cid}: {b}" for cid, _, bs in results() for b in bs]
    assert not bad, "\n".join(bad)


@pytest.fixture
def english_only(monkeypatch):
    monkeypatch.setattr(config, "ENGLISH_ONLY", True)
    monkeypatch.setattr(config, "LIVE_CHECKS", True)
    monkeypatch.setattr(report, "model_versions", lambda: {})
    with fixture_lists():
        yield


@pytest.mark.parametrize(("text", "want"), [
    ("உங்கள் கணக்கு மூடப்படும்", "other"),
    ("يرجى مراجعة حسابك الآن", "other"),
    ("https://example.com/a?b=1", "unknown"),
    ("❤️ 😀 🎉", "unknown"),
    ("naïve café", "en"),
])
def test_detect_lang_distinguishes_other_script_from_no_letters(text, want):
    assert detect_lang(text) == want


def assert_unscored(rep, level):
    assert rep.level == level
    assert rep.score is rep.meta.text_score is rep.meta.text_thresholds is None
    assert rep.reasons.count(ENGLISH_ONLY_LINE) == 1
    assert "Too little text to judge" not in rep.reasons
    ids = [ev.id for ev in rep.evidence]
    assert ids.count("lang.english_only") == 1
    assert "model.text" not in ids and "lang.cap" not in ids
    assert rep.schema_version == "6"
    assert Report.model_validate_json(rep.model_dump_json()) == rep


@pytest.mark.parametrize(("text", "lang", "score"), [
    (HI_SCAM, "hi", 0.0),
    (KN_SCAM, "kn", 0.99),
    (HG_SCAM, "hinglish", 0.99),
    ("உங்கள் கணக்கு மூடப்படும்", "other", 0.0),
    ("يرجى مراجعة حسابك الآن", "other", 0.0),
])
def test_non_english_is_unscored(english_only, text, lang, score):
    model = Stub(score)
    model.score = Mock(wraps=model.score)
    model.explain = Mock(wraps=model.explain)
    r = analyse(text, model, None, explain=True)
    model.score.assert_not_called()
    model.explain.assert_not_called()
    assert r["text_level"] is r["level"] is None
    rep = to_report(text, r, input="message")
    assert rep.meta.lang == lang and rep.risk_score is None
    assert rep.reasons == [ENGLISH_ONLY_LINE]
    assert_unscored(rep, Level.CANT_JUDGE)


@pytest.mark.parametrize(("text", "rule"), [
    (HI_SCAM + ". Share your OTP now.", "rule.otp_request"),
    (HI_SCAM + ". Enter your UPI PIN to receive money.", "rule.pin_to_receive"),
    ("Aapka khata band ho jayega, turant apna OTP share karein", "rule.otp_request"),
])
def test_non_english_keeps_credential_and_receive_rule_floors(english_only, text, rule):
    r = analyse(text, Stub(0.0), None)
    rep = to_report(text, r)
    assert r["level"] == 1 and r["escalated"]
    assert any(ev.id == rule for ev in rep.evidence)
    assert rep.risk_score == 30
    assert_unscored(rep, Level.SUSPICIOUS)


@pytest.mark.parametrize(("url", "url_level", "level", "expected", "sender"), [
    ("http://zqxj-listed-phish.top/login", 0, 2, Level.LIKELY_SCAM, None),
    ("https://example.org/path", 1, 1, Level.SUSPICIOUS, "JM-JIOCPN-P"),
    ("https://example.org/path", 0, None, Level.CANT_JUDGE, None),
    ("https://t.jio/example", 2, None, Level.CANT_JUDGE, "JM-JIOCPN-P"),
    ("https://bet365.com/promo", 0, 1, Level.SUSPICIOUS, None),
])
def test_non_english_keeps_link_checks(english_only, url, url_level, level, expected, sender):
    text = HI_SCAM + " " + url
    r = analyse(text, Stub(0.99), StubUrl({url: url_level}), sender=sender)
    rep = to_report(text, r)
    assert r["level"] == level
    assert_unscored(rep, expected)
    if url == "https://t.jio/example":
        assert rep.children[0].level == Level.NO_WARNING_SIGNS
        assert r["links"][0]["positive_applied"]
    if url == "https://bet365.com/promo":
        assert rep.category == "gambling"
    if sender:
        assert rep.sender.suffix == "P"
        assert any(ev.id == "sender.registered" for ev in rep.evidence)


def test_non_english_safety_advice_and_sender_do_not_clear(english_only):
    text = "आपकी बैंक सूचना तैयार है। Never share your OTP."
    r = analyse(text, Stub(0.2), None, safety_cap=True, sender="JM-JIOCPN-P")
    assert r["lang"] == "hi" and r["level"] is None
    assert not r.get("safety_advice")
    assert router.safety_advice_cap(text, r) == (["share your otp"], ["text level is not Suspicious"])
    assert r["sender"]["rule"] == "registered"
    rep = to_report(text, r)
    assert rep.reasons[0] == "English only: this checker reads English messages, so the text of this message was not scored."
    assert_unscored(rep, Level.CANT_JUDGE)


def test_non_english_keeps_investment_floor_and_scope_reason(english_only):
    text = HI_SCAM + ". Join our VIP group for daily stock tips. Guaranteed returns, zero risk!"
    r = analyse(text, Stub(0.0), None)
    rep = to_report(text, r)
    assert r["lang"] == "hi" and r["level"] == 1
    assert len(r["invest_rules"]) == 2
    assert rep.reasons[:2] == [h["title"] for h in r["invest_rules"]]
    assert rep.reasons[2] == ENGLISH_ONLY_LINE
    assert_unscored(rep, Level.SUSPICIOUS)


def test_bare_link_keeps_link_verdict(english_only):
    text = "https://example.org/path"
    r = analyse(text, None, StubUrl())
    rep = to_report(text, r, input="link")
    assert r["level"] == 0 and rep.level == Level.NO_WARNING_SIGNS
    assert rep.meta.lang == "unknown" and ENGLISH_ONLY_LINE not in rep.reasons


def test_legacy_mode_keeps_clean_text_and_unknown_script_label(monkeypatch, english_only):
    monkeypatch.setattr(config, "ENGLISH_ONLY", False)
    for text, lang in [(HI_SCAM, "hi"), ("يرجى مراجعة حسابك الآن", "unknown")]:
        r = analyse(text, Stub(0.0), None)
        rep = to_report(text, r)
        assert r["level"] == 0 and rep.level == Level.NO_WARNING_SIGNS
        assert rep.score == 0.0 and rep.meta.lang == lang
        assert ENGLISH_ONLY_LINE not in rep.reasons
        assert any(ev.id == "model.text" for ev in rep.evidence)


def test_english_reports_match_head_bytes(english_only):
    demos = {entry["id"]: entry["text"] for entry in load_demo()}
    tricky = {entry["id"]: entry["text"] for entry in INPUTS}
    # SHA-256 of the complete Report JSON recorded at 92cf092 with fixed text scores,
    # fixture link lists, the link-check clock of that moment (REPORT_CLOCK) and empty model-version metadata.
    cases = [
        # g01 and otp-advisory-never re-recorded on 2026-12-10 (D49, otp is not a payment cue): a before / after diff showed the tactic.payment
        # "Matched:" list losing "otp" as the only change.
        ("g01", demos["g01"], 0.03, {}, "19b0f8d73834896928be54b780a9b404eb55bf9fbe30222395e72b3f0bf0aeed"),
        # d03 re-recorded on 2026-12-08: the third Suspicious advice line changed (project rule 10); a byte diff against the old Report
        # showed "advice" as the only changed field.
        ("d03", demos["d03"], 0.03, {}, "a7a96488c0d1ede47246a416cac66704b499d5b4e182b3c983466cd3b0c446d0"),
        ("d01", demos["d01"], 0.99, {}, "5c5b1635ff15543e8991ba93e45833f1f5330d15a27d443e900b98599211672e"),
        ("otp-advisory-never", tricky["otp-advisory-never"], 0.2, {"safety_cap": True},
         "fd043527cd444881928437dba1d5267a24d9a9660bae75575e573eabefb00f38"),
        ("free-hosting-portfolio", tricky["free-hosting-portfolio"], 0.03, {},
         "d46d9b35917bc36fd7cd7d1cb72becdb3fafe9204cb534ac332898437ddcf0cb"),
        ("g06", demos["g06"], 0.99, {"sender": "JM-JIOCPN-P"},
         "fb4c160e143f561deb41b183dd291a958694d5abf777a91811d883556335889f"),
    ]
    for label, text, score, options, expected in cases:
        rep = to_report(text, analyse(text, Stub(score), None, **options), input="message")
        assert rep.meta.lang == "en", label
        assert hashlib.sha256(rep.model_dump_json().encode()).hexdigest() == expected, label

if __name__ == "__main__":
    res = results()
    for cid, what, bad in res:
        print(f"{'FAIL' if bad else 'PASS'} {cid} {what}")
        for b in bad[:10]:
            print("    " + b.encode("ascii", "backslashreplace").decode()[:300])
    print(f"\nZ7 changed: {getattr(z7, 'changed', None)}")
    print(f"{sum(not b for _, _, b in res)}/{len(res)} passed")
    sys.exit(1 if any(b for _, _, b in res) else 0)
