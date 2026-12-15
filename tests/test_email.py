"""Constructed email-format cases for W7/W13. No email dataset evaluation."""
from dataclasses import dataclass, field

import pytest
from fastapi.testclient import TestClient

from shield import config
from shield.api.main import app
from shield.core import router
from shield.core.advice import EMAIL_ADVICE
from shield.core.lang import ENGLISH_ONLY_LINE
from shield.core.report import to_report
from shield.email.metadata import EmailMeta, INVALID_EMAIL_FIELDS, MAX_HEADER_BYTES, parse_metadata
from shield.email.rules import FREEMAIL_DOMAINS, UNVERIFIED, assess
from test_links_live import Net, fixture, socket_guard
from test_lang import Stub

BODY = "Hello."
ADDRESS = "sample@example.org"
SPF_PASS = "spf=pass smtp.mailfrom=example.org"
AUTH_PASS = SPF_PASS + "; dkim=pass header.d=example.org; dmarc=pass header.from=example.org"


def headers(result, sender=None):
    return (f"From: {sender}\n" if sender else "") + f"Authentication-Results: mx.example.org; {result}"


@dataclass
class Example:
    id: str
    expected: str
    fields: dict = field(default_factory=dict)
    hits: dict = field(default_factory=dict)
    facts: tuple = ()
    subject: str = "Hello"


# Predeclared acceptance BEFORE execution: genuine means no email floor AND no
# raised verdict versus the identical subject/body without metadata. Scam means
# a Suspicious-or-higher email floor and resulting verdict. Any mismatch fails;
# report it without changing labels, inputs or rules to improve these results.
# ET25/26 here describe genuine-format authentication metadata only; their
# separate integration tests intentionally pair it with scam body/link content.
CASES = [
    Example("ET01", "scam", dict(display_name="SBI Alerts", from_address="example@gmail.com"), {"freemail_brand": 1}),
    Example("ET02", "scam", dict(display_name="Income Tax Department", from_address="example@outlook.com"), {"freemail_brand": 1}),
    Example("ET03", "scam", dict(display_name="Amazon", from_address="example@yahoo.co.in"), {"freemail_brand": 1}),
    Example("ET04", "scam", dict(display_name="HDFC Bank", from_address="example@rediffmail.com"), {"freemail_brand": 1}),
    Example("ET05", "genuine", dict(display_name="Example Person", from_address="example@gmail.com")),
    Example("ET06", "scam", dict(display_name="support@sbi.co.in", from_address="sample@gmail.com"), {"display_mismatch": 1, "freemail_brand": 1}),
    Example("ET07", "scam", dict(display_name="Amazon.in", from_address="orders@amaz0n-in.top"),
            {"display_mismatch": 1, "sender_lookalike": 1}),
    Example("ET08", "genuine", dict(display_name="Flipkart", from_address="sample@flipkart.com")),
    Example("ET09", "scam", dict(from_address="sample@ѕbi.co.in"), {"sender_homograph": 2}),
    Example("ET10", "scam", dict(from_address="sample@sbi-netbanking-alerts.com"), {"sender_lookalike": 1}),
    Example("ET11", "scam", dict(from_address="sample@hdfc.top"), {"sender_lookalike": 1}),
    Example("ET12", "scam", dict(from_address="sample@paytm-kyc.in"), {"sender_lookalike": 1}),
    Example("ET13", "genuine", dict(from_address="sample@sbi.co.in")),
    Example("ET14", "scam", dict(display_name="HDFC Bank", from_address="sample@hdfcbank.com", reply_to="sample@refunds-desk.com"),
            {"reply_to_mismatch": 1}),
    Example("ET15", "scam", dict(display_name="ICICI", from_address="sample@outlook.com", reply_to="sample@gmail.com"),
            {"reply_to_mismatch": 1, "freemail_brand": 1}),
    Example("ET16", "genuine", dict(from_address=ADDRESS, reply_to="sample@example.net"), facts=(("reply_to", "neutral"),)),
    Example("ET17", "genuine", dict(from_address="sample@amazon.in", reply_to="sample@amazon.com")),
    Example("ET18", "scam", dict(headers=headers("dmarc=fail header.from=sbi.co.in", "sample@sbi.co.in")), {"dmarc_failure": 2}),
    Example("ET19", "scam", dict(headers=headers("dmarc=fail header.from=example.org", ADDRESS)), {"dmarc_failure": 1}),
    Example("ET20", "scam", dict(headers=headers("dmarc=fail header.from=example.org", ADDRESS) +
                         "\nAuthentication-Results: planted.example; dmarc=pass"), {"dmarc_failure": 1}),
    Example("ET21", "scam", dict(headers=headers("dmarc=fail header.from=sbi.co.in")), {"dmarc_failure": 2}),
    Example("ET22", "genuine", dict(headers=headers("spf=fail; dkim=none", ADDRESS)), facts=(("authentication", "neutral"),)),
    Example("ET23", "scam", dict(headers=headers("spf=softfail; dkim=fail", f"SBI <{ADDRESS}>")), {"spf_failure": 1}),
    Example("ET24", "genuine", dict(headers=headers("spf=pass; dkim=none", ADDRESS))),
    Example("ET25", "genuine", dict(headers=headers(AUTH_PASS, ADDRESS)), facts=(("authentication", "reassuring"),)),
    Example("ET26", "genuine", dict(headers=headers(AUTH_PASS, ADDRESS)), facts=(("authentication", "reassuring"),)),
    Example("ET27", "scam", dict(attachment_names=("KYC_Update.apk",)), {"apk_attachment": 2}),
    Example("ET28", "scam", dict(attachment_names=("invitation.APK",)), {"apk_attachment": 2}),
    *[Example(f"ET{n:02d}", "scam", dict(attachment_names=(name,)), {"risky_attachment": 1})
      for n, name in enumerate(("invoice.html", "statement.htm", "docs.zip", "setup.iso", "update.exe"), 29)],
    Example("ET34", "genuine", dict(attachment_names=("invoice.pdf",))),
    Example("ET35", "scam", dict(attachment_names=("invoice.pdf.exe",)), {"risky_attachment": 1, "double_extension": 1}),
    Example("ET36", "scam", dict(attachment_names=("photo.jpg.apk",)), {"apk_attachment": 2, "double_extension": 2}),
    Example("GEN01", "genuine", dict(display_name="HDFC Bank", from_address="statement@hdfcbank.com", attachment_names=("statement.pdf",))),
    Example("GEN02", "genuine", dict(display_name="Airtel", from_address="billing@airtel.in", attachment_names=("bill.pdf",))),
    Example("GEN03", "genuine", dict(display_name="Income Tax Department", from_address="notice@incometax.gov.in", attachment_names=("notice.pdf",))),
    Example("GEN04", "genuine", dict(display_name="Amazon", from_address="shipping@amazon.in", attachment_names=("delivery.jpg", "invoice.png"))),
]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.id)
def test_declared_metadata_cases(case):
    with socket_guard() as attempts, fixture() as (fake, lists):
        hits, details = assess(EmailMeta(**case.fields), case.subject, lists)
    assert {hit.id.removeprefix("rule.email_"): hit.floor for hit in hits} == case.hits
    assert {(f.key, f.effect.value) for f in details.facts} >= set(case.facts)
    assert not attempts and not fake.seen


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def submit(client, **kw):
    return client.post("/api/check", json={"kind": "email", "subject": "Hello", "body": BODY, **kw})


def email_hits(report):
    return {e["id"]: e for e in report["evidence"] if e["id"].startswith("rule.email_")}


@pytest.mark.parametrize("id_, fields, body, check", [
    ("ET04", CASES[3].fields, "Please share the OTP now.", "otp"),
    ("ET25", CASES[24].fields, "Please share the OTP now.", "otp"),
    ("ET26", CASES[25].fields, "http://zqxj-listed-phish.top/login", "listed"),
    ("ET37", {}, "http://zqxj-listed-phish.top/login", "listed"),
    ("ET38", {}, "https://sbi.bank.in/login", "positive"),
    ("ET39", {}, "https://bit.ly/zqxj-example", "short"),
], ids=lambda value: value if isinstance(value, str) and value.startswith("ET") else None)
def test_body_engine_and_email_checks(client, id_, fields, body, check):
    with socket_guard() as attempts, fixture() as (fake, _):
        res = submit(client, body=body, **fields)
        legacy = client.post("/api/analyse", json={"text": "Hello\n\n" + body})
    assert res.status_code == legacy.status_code == 200
    report = res.json()
    assert report["input"] == "email"
    assert report["level"] == legacy.json()["level"]
    assert set(email_hits(report)) == ({"rule.email_freemail_brand"} if id_ == "ET04" else set())
    assert not attempts and not fake.seen
    if check == "otp":
        assert any(e["id"] == "rule.otp_request" for e in report["evidence"])
        assert report["level"] in ("suspicious", "likely_scam")
        assert report["advice"][0] == EMAIL_ADVICE
    else:
        assert report["children"]
        link = report["children"][0]
        if check == "listed":
            assert report["level"] == "likely_scam"
            assert any(e["id"] == "link.listed" for e in link["evidence"])
        elif check == "positive":
            assert link["level"] == "no_warning_signs"
            assert any(e["id"] == "link.bank_in" for e in link["evidence"])
        else:
            assert link["level"] == "cant_judge" and link["link"]["shortener"]
    if id_ in {"ET25", "ET26"}:
        assert any(row["effect"] == "reassuring" for row in report["details"]["facts"])


def test_metadata_demonstration_has_no_model_score(client):
    with socket_guard() as attempts, fixture() as (fake, _):
        plain = submit(client)
        demo = submit(client, from_address="refund-example@outlook.com",
                      display_name="Income Tax Department", attachment_names=["Refund_Claim.html"])
    assert (plain.status_code, demo.status_code) == (200, 200)
    assert plain.json()["level"] == "cant_judge"
    report = demo.json()
    assert report["level"] == "suspicious" and report["meta"]["text_score"] is None
    assert set(email_hits(report)) == {"rule.email_freemail_brand", "rule.email_risky_attachment"}
    assert {e["title"] for e in email_hits(report).values()} <= set(report["reasons"])
    assert report["advice"][0] == EMAIL_ADVICE
    assert not attempts and not fake.seen


@pytest.mark.parametrize("header, expected", [
    (headers("spf=pass (dmarc=fail); dkim=pass header.d=example.org", ADDRESS), {}),
    (headers('spf=pass reason="dmarc=fail; dkim=fail"; dkim=pass header.d=example.org', ADDRESS), {}),
    (headers("x-dmarc=fail; spf=pass unrelated.value=dmarc=fail", ADDRESS), {}),
    (headers("dmarc=pass; dmarc=fail", ADDRESS), {}),
    (headers("spf=fail dkim=pass", ADDRESS), {}),
    (headers("dmarc=fail; dkim=fail; dkim=pass header.d=example.org", ADDRESS), {"dmarc_failure": 1}),
    (headers("spf=fail; spf=pass; dkim=none", f"SBI <{ADDRESS}>"), {}),
    (headers("spf=fail; dkim=none; dmarc=pass; dmarc=fail", f"SBI <{ADDRESS}>"), {}),
    (headers("spf=softfail; dkim=pass", "SBI <sample@example.org>"), {}),
    (headers("spf=softfail; dkim=fail; dmarc=none", "SBI <sample@example.org>"), {}),
    (headers("dmarc=pass", ADDRESS) + "\nAuthentication-Results: planted.example; dmarc=fail", {}),
    ("From: sample@sbi.co.in\r\nAuthentication-Results: mx.example.org;\r\n\tdmarc=fail header.from=sbi.co.in\r\n", {"dmarc_failure": 2}),
    ("From: sample@example.org\n\nAuthentication-Results: mx.example.org; dmarc=fail\n", {}),
    ("From: sample@example.org\nFrom: sample@sbi.co.in\nAuthentication-Results: mx.example.org; dmarc=fail header.from=sbi.co.in",
     {"dmarc_failure": 1}),
])
def test_topmost_header_and_auth_property_boundaries(header, expected):
    with socket_guard() as attempts, fixture() as (fake, lists):
        hits, _ = assess(EmailMeta(headers=header), "Hello", lists)
    assert {h.id.removeprefix("rule.email_"): h.floor for h in hits} == expected
    assert not attempts and not fake.seen


@pytest.mark.parametrize("block, sender, issues", [
    ("From: First\n Second <one@example.org>\nReply-To: reply@example.net", "one", ()),
    ("From: one@example.org, two@example.org", None, ("from_address",)),
    ("From: Group: one@example.org;", None, ("from_address",)),
    ("From: not an address", None, ("from_address",)),
    ("From: one@example.org\nReply-To: one@example.net\nReply-To: two@example.net", "one", ("reply_to",)),
    ("X-Other: one\n\nFrom: text@example.org", None, ()),
    ("From: one@example.org\nline without a field", None, ("headers",)),
    ("From: one@example.org\x00", None, ("headers",)),
])
def test_header_addresses_precedence_and_defects(block, sender, issues):
    result = parse_metadata(EmailMeta(headers=block, from_address="manual@hdfc.top", display_name="SBI",
                                      reply_to="manual@example.com"))
    assert (result.sender.local if result.sender else None) == sender
    assert result.issues == issues
    assert result.display_name == ("First Second" if block.startswith("From: First") else "")
    if not block.startswith("From: First"):
        assert result.reply is None


@pytest.mark.parametrize("meta, subject, expected", [
    (EmailMeta(from_address="sample@example.org", display_name="sample@example.org"), "Hello", set()),
    (EmailMeta(from_address="sample@updates.example.org", display_name="example.org"), "Hello", set()),
    (EmailMeta(from_address=ADDRESS, display_name="Release 2.1"), "Hello", set()),
    (EmailMeta(from_address=ADDRESS, display_name="Contact sbi.co.in."), "Hello", {"display_mismatch"}),
    (EmailMeta(from_address="sample@नमस्ते.भारत"), "Hello", set()),
    (EmailMeta(from_address=ADDRESS, display_name="SBIstylist", reply_to="sample@example.net"), "Hello", set()),
    (EmailMeta(from_address=ADDRESS, reply_to="sample@example.net"), "SBI notice", {"reply_to_mismatch"}),
    (EmailMeta(from_address="sample@updates.example.org", display_name="SBI", reply_to="sample@mail.example.org"), "Hello", set()),
    (EmailMeta(from_address="sample@roblox.com.bz"), "Hello", {"sender_lookalike"}),
    (EmailMeta(from_address="sample@roblox.com"), "Hello", set()),
    (EmailMeta(attachment_names=("invoice.apk.pdf", "file.exe.txt", "old.zipx", "doc.html.txt")), "Hello", set()),
])
def test_rule_near_misses(meta, subject, expected):
    with fixture() as (_, lists):
        hits, _ = assess(meta, subject, lists)
    assert {h.id.removeprefix("rule.email_") for h in hits} == expected


@pytest.mark.parametrize("fields", [
    {"from_address": 301},
    {"reply_to": ["PRIVATE canary"]},
    {"display_name": {"name": "PRIVATE canary"}},
    {"attachment_names": "invoice.apk"},
    {"attachment_names": [42]},
    {"attachment_names": ["one.pdf"] * 11},
    {"attachment_names": ["dir/report.pdf"]},
    {"attachment_names": ["dir\\report.pdf"]},
    {"attachment_names": ["  "]},
    {"attachment_names": ["é" * 128]},
    {"from_address": "x" * 321},
    {"display_name": "अ" * 86},
    {"reply_to": "one@example.org\nFrom: injected@example.org"},
    {"headers": "X-Example: " + "é" * 35_000},
    {"unknown_field": "PRIVATE canary"},
])
def test_strict_validation_uses_fixed_email_error(client, fields):
    response = submit(client, **fields)
    assert (response.status_code, response.json()) == (422, {"detail": INVALID_EMAIL_FIELDS})


def header_at_limit():
    prefix = "X-Example: "
    remaining = MAX_HEADER_BYTES - len(prefix)
    return prefix + "é" * (remaining // 2) + "x" * (remaining % 2)


def test_et40_utf8_header_and_aggregate_boundaries(client):
    header = header_at_limit()
    fields = {"headers": header, "attachment_names": ["x" * 255] * 8, "display_name": "é" * 4}
    assert len(header.encode("utf-8")) == MAX_HEADER_BYTES
    assert submit(client, **fields).status_code == 200
    for larger in [{**fields, "display_name": "é" * 4 + "x"}, {"headers": header + "x"}]:
        response = submit(client, **larger)
        assert (response.status_code, response.json()) == (422, {"detail": INVALID_EMAIL_FIELDS})
    response = submit(client, headers="\x00\x01\x02not a header")
    assert response.status_code == 200
    report = response.json()
    assert not email_hits(report)
    assert any(row["key"] == "headers" and row["status"] == "failed" and row["value"] == "Could not read the headers."
               for row in report["details"]["facts"])


def test_email_only_fields_and_et44_body_required(client):
    for kind in ("message", "link", "upi_id", "app"):
        response = client.post("/api/check", json={"kind": kind, "text": "Hello there", "headers": "PRIVATE"})
        assert (response.status_code, response.json()) == (422, {"detail": INVALID_EMAIL_FIELDS})
    response = submit(client, body=" ", attachment_names=["invoice.apk"])
    assert response.status_code == 422
    assert response.json()["detail"] == "Add the subject and the body of the email to check."


def test_et45_no_network_no_logs_and_no_metadata_echo(client, caplog, capsys):
    canaries = {
        "subject": "SubjectCanaryQ1",
        "body": "BodyCanaryQ2",
        "from_address": "AddressCanaryQ3@personal-canary.example",
        "display_name": "DisplayCanaryQ4",
        "reply_to": "ReplyCanaryQ5@personal-canary.example",
        "attachment_names": ["AttachmentCanaryQ6.pdf.exe"],
        "headers": "From: HeaderCanaryQ7 <fromcanary@example.org>\nX-Test: HeaderCanaryQ8",
    }
    with caplog.at_level("DEBUG"), socket_guard() as attempts, fixture() as (fake, _):
        valid = submit(client, **canaries)
        invalid = submit(client, **{**canaries, "display_name": [canaries["display_name"]]})
    assert valid.status_code == 200
    assert (invalid.status_code, invalid.json()) == (422, {"detail": INVALID_EMAIL_FIELDS})
    out, err = capsys.readouterr()
    for token in ("SubjectCanaryQ1", "BodyCanaryQ2", "AddressCanaryQ3", "DisplayCanaryQ4",
                  "ReplyCanaryQ5", "AttachmentCanaryQ6", "HeaderCanaryQ7", "HeaderCanaryQ8",
                  "personal-canary.example", "fromcanary@example.org"):
        assert token not in caplog.text + out + err + valid.text + invalid.text
    assert not attempts and not fake.seen
    hits = email_hits(valid.json())
    assert set(hits) == {"rule.email_risky_attachment", "rule.email_double_extension"}
    assert all(e["span"] is None and e["quote"] is None and e["sent"] is None for e in hits.values())
    assert all(f["sent"] is None for f in valid.json()["details"]["facts"])


@pytest.mark.parametrize("english_only", [True, False])
def test_et46_text_only_cap_and_likely_email_floor(client, monkeypatch, english_only):
    monkeypatch.setattr(config, "ENGLISH_ONLY", english_only)
    text = "सूचना\n\nआपका बैंक खाता बंद हो जाएगा। अपने बैंक से संपर्क करें।"
    model = Stub(0.99)
    url_model = client.app.state.url_model
    with fixture():
        text_only = router.analyse(text, model, url_model, lang_cap=True)
        attachment = router.analyse(text, model, url_model, lang_cap=True, email=EmailMeta(attachment_names=("test.apk",)))
    assert text_only["lang"] == "hi"
    assert text_only["level"] == (None if english_only else 1)
    assert text_only["lang_cap"] is (not english_only)
    assert attachment["level"] == 2 and not attachment["lang_cap"]
    assert attachment["text_score"] == text_only["text_score"]
    if english_only:
        assert text_only["text_score"] is None
        for result in (text_only, attachment):
            assert to_report(text, result, input="email").reasons.count(ENGLISH_ONLY_LINE) == 1


def test_metadata_warnings_block_p1_advisory_and_sender_softening(client):
    url_model = client.app.state.url_model
    apk = EmailMeta(attachment_names=("sample.apk",))
    html = EmailMeta(attachment_names=("sample.html",))
    jio = "Announcement\n\nOffer details are available at https://t.jio/example."
    advice = "Notice\n\nNever share your OTP with anyone."
    with fixture():
        p1_base = router.analyse(jio, Stub(0.99), url_model)
        p1_warning = router.analyse(jio, Stub(0.99), url_model, email=apk)
        advisory_base = router.analyse(advice, Stub(0.25), url_model, safety_cap=True)
        advisory_warning = router.analyse(advice, Stub(0.25), url_model, safety_cap=True, email=html)
        sender_warning = router.analyse(advice, Stub(0.99), url_model, sender="JM-JIOCPN-P", email=apk)
    assert p1_base["level"] == 1 and p1_base["lowered"]
    assert p1_warning["level"] == 2 and not p1_warning["lowered"] and "email_rule" in p1_warning["hard_risks"]
    assert advisory_base["level"] == 0 and advisory_base["safety_advice"]
    assert advisory_warning["level"] == 1 and not advisory_warning.get("safety_advice")
    assert sender_warning["level"] == 2 and "email_rule" in sender_warning["sender"]["hard_risks"]
    rep = to_report(advice, sender_warning, input="email")
    assert "its email details carry a warning" in next(e.title for e in rep.evidence if e.id == "sender.registered_misused")


def test_email_none_keeps_internal_shape_and_neutral_facts_do_not_become_risk(client):
    text = "Hello\n\nNotes from our meeting."
    with fixture():
        args = (text, Stub(0.01), client.app.state.url_model)
        old = router.analyse(*args)
        empty = router.analyse(*args, email=None)
        neutral = router.analyse(*args, email=EmailMeta(from_address=ADDRESS, reply_to="sample@example.net"))
        reassuring = router.analyse(*args, email=EmailMeta(headers=headers(AUTH_PASS + "; dkim=fail header.d=example.net", ADDRESS)))
        misaligned = router.analyse(*args, email=EmailMeta(headers=headers(AUTH_PASS.replace("header.d=example.org", "header.d=example.net"), ADDRESS)))
    assert old.keys() == empty.keys()
    assert not {"email_hits", "email_details"}.intersection(empty)
    assert to_report(text, old) == to_report(text, empty)
    for decorated in (neutral, reassuring, misaligned):
        assert decorated["level"] == old["level"]
        assert not decorated["email_hits"] and decorated["hard_risks"] == old["hard_risks"]
    assert any(f.effect.value == "reassuring" for f in reassuring["email_details"].facts)
    assert not any(f.effect.value == "reassuring" for f in misaligned["email_details"].facts)


def test_live_body_link_does_not_send_email_metadata_off_device(client):
    with socket_guard() as attempts, fixture(Net()) as (fake, _):
        body = "Read what changed at https://fixture-ordinary.example.com/info"
        meta = {"display_name": "MetadataOnlyName", "from_address": "local-only@example.org",
                "attachment_names": ["MetadataOnlyFilename.pdf"]}
        offline = submit(client, body=body, **meta)
        assert not fake.seen
        live = submit(client, body=body, live=True, **meta)
    assert offline.status_code == live.status_code == 200
    assert offline.json()["details"] == live.json()["details"]
    assert fake.seen and not attempts
    assert all("MetadataOnly" not in str(q.url) and "local-only" not in str(q.url) for q in fake.seen)


@pytest.mark.parametrize("provider", sorted(FREEMAIL_DOMAINS))
def test_em2_approved_provider_case_and_subdomain(provider):
    with socket_guard() as attempts, fixture() as (fake, lists):
        for host in (provider, "updates." + provider.upper()):
            hits, _ = assess(EmailMeta(display_name="Income Tax Department", from_address="sample@" + host), "Hello", lists)
            em2 = [h for h in hits if h.id == "rule.email_freemail_brand"]
            assert len(em2) == 1 and em2[0].floor == 1
            assert em2[0].title == f"Says it is from Income Tax Department, but it was sent from a free {provider} address."
    assert not attempts and not fake.seen


@pytest.mark.parametrize("name, host", [
    ("Income Tax Department", "incometax.gov.in"), ("SBI", "sbi.co.in"),
    ("Amazon", "amazon.in"), ("Example Person", "gmail.com"),
    ("Income Tax Department", "example.org"), ("Income Tax Department", "gmail.com.example.org"),
    ("Income Tax Department", "gma1l.com"),
])
def test_em2_does_not_cover_personal_business_or_unlisted(name, host):
    with fixture() as (_, lists):
        hits, _ = assess(EmailMeta(display_name=name, from_address="sample@" + host), "Hello", lists)
    assert "rule.email_freemail_brand" not in {h.id for h in hits}


# The Tax refund email chip left the page with D37 (2026-11-21). Its frozen request is kept here as a test-local fixture and checked against the
# historical locked file it came from (docs/demo/samples_by_level.json, unchanged).
TAX_REFUND_REQUEST = {"kind": "email", "subject": "Income Tax refund of ₹15,490 approved",
                      "body": "Dear taxpayer, your refund is pending. Verify your bank account details within 24 hours to receive it."}


def test_tax_refund_frozen_text_with_separate_metadata(client):
    import json
    from pathlib import Path

    chips = json.loads((Path(__file__).resolve().parents[1] / "docs/demo/samples_by_level.json").read_text())
    chip = {"label": "Tax refund email", "request": dict(TAX_REFUND_REQUEST)}
    assert next(c for c in chips["chips"] if c["label"] == "Tax refund email")["request"] == TAX_REFUND_REQUEST
    original = dict(chip["request"])
    payload = dict(original, display_name="Income Tax Department", from_address="refund.itd.india@gmail.com",
                   attachment_names=["Refund_Claim.html"])
    with socket_guard() as attempts, fixture() as (fake, _):
        report = client.post("/api/check", json=payload).json()
    assert chip["request"] == original
    assert report["level"] == "likely_scam"
    assert set(email_hits(report)) == {"rule.email_freemail_brand", "rule.email_risky_attachment"}
    assert {h["title"] for h in email_hits(report).values()} <= set(report["reasons"])
    print("Tax refund with separate metadata:", report["level"], report["reasons"])
    assert not attempts and not fake.seen


def test_constructed_expected_outcomes(client):
    from collections import Counter

    # These immutable labels/inputs were declared above before the first run.
    rows, false_positives, misses, fires = [], [], [], Counter()
    with socket_guard() as attempts, fixture() as (fake, _):
        for case in CASES:
            base = submit(client, subject=case.subject).json()
            report = submit(client, subject=case.subject, **case.fields).json()
            hits = email_hits(report)
            fires.update(hits.keys())
            raised = report["level"] != base["level"]
            if case.expected == "genuine" and (hits or raised):
                false_positives.append(case.id)
            if case.expected == "scam" and (not hits or report["level"] not in ("suspicious", "likely_scam")):
                misses.append(case.id)
            rows.append(f"| {case.id} | {case.expected} | {report['level']} | {', '.join(hits) or 'none'} |")
    print("\n| Case | Expected | Got | Rules fired |\n|---|---|---|---|\n" + "\n".join(rows))
    print("Genuine:", sum(c.expected == "genuine" for c in CASES), "false positives:", false_positives)
    print("Scam:", sum(c.expected == "scam" for c in CASES), "misses:", misses)
    print("Per-rule fires:", dict(sorted(fires.items())))
    assert not attempts and not fake.seen
    assert not false_positives and not misses
