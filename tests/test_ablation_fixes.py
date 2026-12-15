"""The three false-alarm fixes from the val ablation (reports/ablation_v1.md, 2026-12-08): the URL model alone no longer raises a message the text head
cleared, a delivery hand-over PIN is not an OTP request, and a loopback / private IP link is not a raw-IP red flag (R5). No network."""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "src"), HERE]

import pytest

from shield import config
from shield.contracts import Level
from shield.core import router
from shield.core.report import to_report
from shield.links.lists import LinkLists
from shield.messages.rules import cred_requests
from test_gambling import StubUrl
from test_links_live import FIXTURES, NOW


class Stub:
    name, thresholds, mask_version, meter_ends = "stub", (0.1, 0.4), "v2", None
    def __init__(self, s): self.s = s
    def score(self, prepared): return self.s
    def explain(self, prepared, k=14): return []


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(config, "LIVE_CHECKS", False)
    monkeypatch.setattr(router, "load_lists", lambda: LinkLists(root=FIXTURES, now=NOW))


LINK = "https://quarterly-notes-archive.example/issue/12"
TEXT = f"Here are the meeting notes from last week, as promised: {LINK} Let me know if anything is missing."


@pytest.mark.parametrize("url_level", [1, 2])
def test_url_model_alone_does_not_raise_a_clear_message(url_level):
    r = router.analyse(TEXT, Stub(0.01), StubUrl({LINK: url_level}))
    assert r["text_level"] == 0 and r["level"] == 0 and r["url_level"] == 0
    link = r["links"][0]
    assert link["text_overruled"] and link["model_level"] == url_level
    assert link["base_level"] == link["risk_level"] == link["level"] == 0   # the overruled assessment is the link's assessment (test_links_live L3 reads this)
    rep = to_report(TEXT, r)
    assert rep.level == Level.NO_WARNING_SIGNS
    ev = [e for child in rep.children for e in child.evidence if e.id == "model.url"]
    assert ev and ev[0].effect.value == "neutral"


def test_url_model_still_counts_when_the_text_head_flags():
    r = router.analyse(TEXT, Stub(0.2), StubUrl({LINK: 1}))   # text Suspicious + link Suspicious -> Likely scam, as before
    assert r["text_level"] == 1 and r["level"] == 2 and not r["links"][0].get("text_overruled")


def test_url_model_still_counts_without_a_text_score():
    r = router.analyse(LINK, Stub(0.01), StubUrl({LINK: 1}))   # a bare link: no prose, so no text level, the link side decides
    assert r["text_level"] is None and r["level"] == 1


@pytest.mark.parametrize("text", [
    "Out for Delivery! Your Flipkart order for 'Nike Shoes' will be delivered today by Ramesh. Share PIN 1234 only at delivery. - FKRT",
    "Hi! Your shipment from Myntra with ID 12345678 is out for delivery. Give PIN 5566 to the agent only if you receive the order. - DLHVRY",
    "Your parcel arrives today. Share the OTP only at the time of delivery.",
])
def test_delivery_handover_is_not_a_request(text):
    assert cred_requests(text) == []


@pytest.mark.parametrize("text", [
    "Share the OTP with the delivery boy to confirm your address.",
    "Share the OTP with the delivery partner.",
    "Please share your OTP now, it is only at delivery time we refund",
    "Share your OTP now only at delivery",
    "Share your UPI PIN only at delivery",
    "Share your CVV only at delivery",
    "Send the OTP to verify your account, only after you receive the parcel will it ship",
])
def test_requests_that_stay_requests(text):
    assert cred_requests(text)


@pytest.mark.parametrize("host,flagged", [("127.0.0.1", False), ("192.168.2.90", False), ("10.0.0.5", False), ("169.254.10.1", False),
                                          ("[::1]", False), ("45.33.20.7", True), ("8.8.8.8", True)])
def test_r5_only_for_public_ip_links(host, flagged):
    url = f"http://{host}/login"
    r = router.analyse(f"Check this page please {url}", Stub(0.01), StubUrl())
    flags = r["links"][0]["flags"]
    assert ("R5" in flags) == flagged
    facts = r["links"][0]["checks"]["facts"]
    assert any(f["key"] == "address" for f in facts)
