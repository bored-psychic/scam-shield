"""2026-12-10 message-checker follow-ups (BUGS.md): booking numbers and OTPs are not payment cues, calm official-channel notices are
capped at Suspicious, and J1 flags the unsolicited job-offer opener. Model-free: these read the rule layer only."""
import pytest
from pii import mask_text
from shield.messages.tactics import tactic_tags
from shield.messages.job_rules import job_rule_hits
from shield.core import router


def payment(text):
    return tactic_tags(mask_text(text), [])["payment"]


@pytest.mark.parametrize("text", ["PNR 4218765390, Train 12628, Coach B2", "Order 4054812739 is out for delivery", "AWB: 77123456789 delivered",
                                  "Booking ID 9876543210 confirmed", "Tracking no. 123456789012 shipped"])
def test_booking_numbers_are_not_payment_cues(text):
    assert payment(text) == []


@pytest.mark.parametrize("text", ["Transfer to account 123456789012 today", "Your account 9876543210123 will be blocked"])
def test_unlabelled_account_numbers_still_count(text):
    assert "<account>" in payment(text)


def test_otp_is_not_a_payment_cue_but_still_a_credential_request():
    text = "Please share the OTP you just received so I can confirm your delivery slot."
    assert payment(text) == []
    assert router.cred_requests(text)


JOB = "Hi, this is Priya from the HR team. We saw your profile on a job portal and have a work-from-home opening. Reply YES if you are interested."


def test_job_opener_fires_on_the_owner_example():
    [hit] = job_rule_hits(JOB)
    assert (hit["code"], hit["floor"], hit["quote"]) == ("J1", 1, "saw your profile")


@pytest.mark.parametrize("text", [
    "Part-time Local Coordinator for exchange students. If you are interested, apply on our careers page.",   # val genuine job post
    "We saw your profile and would like to schedule an interview. Please apply through the careers page.",    # hook, no reply ask
    "Reply YES to confirm your order.",                                                                       # reply ask, no hook
])
def test_job_opener_needs_both_parts(text):
    assert job_rule_hits(text) == []


def _r(level=2, text_level=2, **kw):
    base = {"level": level, "text_level": text_level, "links": [], "urls": [], "cred_request": [], "pin_to_receive": [], "invest_rules": [],
            "tags": {"authority": [], "urgency": [], "payment": [], "isolation": []}, "fold_hits": []}
    return {**base, **kw}


CALM = ("Your SBI debit card ending 4821 will be deactivated if KYC is not updated by 30 Nov. "
        "Please visit your nearest branch with your documents.")
ELEC = ("Dear customer, your electricity bill of Rs 1,860 is overdue. Please pay by 22 Nov to avoid a late fee. "
        "You can pay at your nearest billing counter or on the official website.")


@pytest.mark.parametrize("text", [CALM, ELEC])
def test_calm_official_channel_notice_is_capped(text):
    phrase, blockers = router.official_channel_cap(text, _r())
    assert phrase and blockers == []


@pytest.mark.parametrize("extra, r, blocker", [
    (" Or call 9876543210.", {}, "has a phone number, UPI ID or account number"),
    (" Or update at http://sbi-kyc.example.top", {"urls": ["http://sbi-kyc.example.top"]}, "has a link"),
    (" Share the OTP with our officer.", {"cred_request": ["share the otp"]}, "credential request"),
    (" Pay the processing fee to avoid this.", {}, "payment demand"),
    ("", {"text_level": 1, "level": 1}, "not Likely scam from the wording alone"),
])
def test_calm_cap_blockers(extra, r, blocker):
    _, blockers = router.official_channel_cap(CALM + extra, _r(**r))
    assert blocker in blockers
