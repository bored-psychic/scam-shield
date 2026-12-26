"""D65, option E: the clearer words for one lone free-hosted link that nothing raised. Made-up addresses, no network."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]

from shield import apps, config, transactions
from shield.api import main
from shield.contracts import Level
from shield.core import advice
from shield.core.report import to_report
from shield.core.router import analyse
from shield.links.platforms import FREE_HOSTING, SHORTENERS, USER_CONTENT

HEADLINE_ID = "link.free_hosting_headline"
OLD_REASON = "Free hosting: the domain says nothing about this site"
NEW_WORDS = [advice.FREE_HOSTING_HEADLINE, "without proving who they are", advice.FREE_HOSTING_LISTS_NOTE, *advice.FREE_HOSTING_ADVICE]
LINK = "https://calm-otter.vercel.app/"


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


def ask(client, text, kind="link", **kw):
    r = client.post("/api/check", json={"kind": kind, **({"text": text} if text is not None else {}), "live": False, **kw})
    assert r.status_code == 200, r.text
    d = r.json()
    d["meta"].pop("ms")
    return d


def engine(client, text, input):
    """The Report as the engine writes it, before any lone-link step."""
    d = to_report(text, analyse(text, client.app.state.text_model, client.app.state.url_model), input=input).model_dump(mode="json")
    d["meta"].pop("ms")
    return d


def test_the_approved_text():
    """Word for word from reports/free_hosting_stage1.md, section 5."""
    assert advice.FREE_HOSTING_HEADLINE == "This address does not show who runs the page."
    assert advice.FREE_HOSTING_REASON.format("vercel.app") == "Free hosting: anyone can publish on vercel.app without proving who they are"
    assert advice.FREE_HOSTING_ADVICE == [
        "Do not enter a password, OTP, PIN, card number or bank details on this page.",
        "If the page claims to be a bank, government office, courier or known brand, close it and type the official address yourself.",
        "Do not install any app or file offered by this page."]
    report = (ROOT / "reports/free_hosting_stage1.md").read_text()
    for words in [advice.FREE_HOSTING_HEADLINE, advice.FREE_HOSTING_REASON.format("vercel.app"), advice.FREE_HOSTING_LISTS_NOTE, *advice.FREE_HOSTING_ADVICE]:
        assert words in report


@pytest.mark.parametrize("kind", ["link", "auto", "message"])
@pytest.mark.parametrize("text", [LINK, "calm-otter.vercel.app", "  https://calm-otter.vercel.app/a/b?x=1 ", "https://calm-otter.vercel.app.", "https://calm-otter.vercel.app./a", "hxxps://calm-otter[.]vercel[.]app/"])
def test_a_lone_link(client, kind, text):
    d, before = ask(client, text, kind), engine(client, text, "link")
    child, = d["children"]
    assert d["level"] == "cant_judge" and d["risk_score"] is None
    assert d["reasons"] == ["Free hosting: anyone can publish on vercel.app without proving who they are"]
    assert d["advice"] == advice.FREE_HOSTING_ADVICE
    assert [e["title"] for e in child["evidence"] if e["id"] == HEADLINE_ID] == ["This address does not show who runs the page."]
    lists, = [f["value"] for f in child["link"]["facts"] if f["key"] == "lists"]
    assert lists.startswith("Not on ") and lists.endswith(". New pages are often not listed yet.")
    # everything else is what the engine said
    child["evidence"] = [e for e in child["evidence"] if e["id"] != HEADLINE_ID]
    child["evidence"][0]["title"] = OLD_REASON
    for f in child["link"]["facts"]:
        if f["key"] == "lists":
            f["value"] = f["value"].removesuffix(". New pages are often not listed yet.")
    d["reasons"], d["advice"] = [OLD_REASON], advice.ADVICE[Level.CANT_JUDGE]
    assert d == before


@pytest.mark.parametrize("platform", sorted(FREE_HOSTING))
def test_every_platform_is_named(client, platform):
    d = ask(client, f"https://calm-otter.{platform}/")
    assert d["reasons"] == [f"Free hosting: anyone can publish on {platform} without proving who they are"] and d["advice"] == advice.FREE_HOSTING_ADVICE


def test_a_brand_word_keeps_the_suspicious_text(client):
    text = "https://sbi-login-secure.pages.dev"
    d = ask(client, text)
    assert d == engine(client, text, "link")
    assert d["level"] == "suspicious" and d["reasons"][0] == "Free-hosted site with a brand or scam word in its name" and d["advice"] == advice.ADVICE[Level.SUSPICIOUS]


def test_a_blocklisted_page_keeps_the_likely_scam_text(client, monkeypatch):
    from shield.links.lists import LinkLists
    monkeypatch.setattr(LinkLists, "listed", lambda self, url, host: [("OpenPhish", url)] if host == "calm-otter.vercel.app" else [])
    d = ask(client, LINK)
    assert d == engine(client, LINK, "link")
    assert d["level"] == "likely_scam" and d["reasons"] == ["Reported as a phishing or malware link (OpenPhish)"] and d["advice"] == advice.ADVICE[Level.LIKELY_SCAM]


def test_a_piracy_or_gambling_name_keeps_its_warning(client):
    for text in ("https://filmyzilla-hub.pages.dev/", "https://satta-matka-king.pages.dev/"):
        d = ask(client, text, "auto")
        assert d["level"] == "suspicious" and not any(w in str(d) for w in NEW_WORDS)


def test_a_link_raised_by_web_reviews_keeps_its_text(client, monkeypatch):
    """Reviews may raise the level after everything else, so the wording comes last. Live checks are off: nothing is sent."""
    def raise_it(report, allowed):
        report.level = Level.SUSPICIOUS
        report.advice = advice.advice_for(report.level, report.category, input=report.input)
    monkeypatch.setattr(config, "LIVE_CHECKS", False)
    monkeypatch.setattr(main.web_reviews, "enabled", lambda: True)
    monkeypatch.setattr(main.web_reviews, "apply", raise_it)
    d = ask(client, LINK, live=True, review_lookup=True)
    assert d["level"] == "suspicious" and d["reasons"] == [OLD_REASON] and not any(w in str(d) for w in NEW_WORDS)


@pytest.mark.parametrize("text, kind", [
    ("my portfolio: https://calm-otter.vercel.app", "message"), ("my portfolio: https://calm-otter.vercel.app", "auto"), (f"see {LINK}", "link"),
    (f"{LINK} https://quiet-fox.pages.dev/", "message"), ("Hello, my new site is ready. Have a look when you have time: https://calm-otter.vercel.app", "message"),
    *[(f"https://{'calm-otter.' if kind == 'message' else ''}{d}/abc", kind) for d in ("bit.ly",) for kind in ("link", "message")],
    ("https://docs.google.com/forms/d/abc", "link"), ("https://calm-otter.edgeone.dev/", "link"), ("https://example.com/", "link"), ("Lunch at one?", "message")])
def test_other_checks_are_unchanged(client, text, kind):
    d = ask(client, text, kind)
    assert d == engine(client, text, d["input"]) and not any(w in str(d) for w in NEW_WORDS)


def test_the_old_endpoint_is_unchanged(client):
    d = client.post("/api/analyse", json={"text": LINK}).json()
    d["meta"].pop("ms")
    assert d == engine(client, LINK, "link")


def test_email_payment_and_app_are_unchanged(client):
    body = "My new site is ready."
    d = client.post("/api/check", json={"kind": "email", "subject": body, "body": LINK}).json()
    d["meta"].pop("ms")
    assert d == engine(client, f"{body}\n\n{LINK}", "email")
    for got, want in ((ask(client, "calm.otter@ybl", "upi_id"), transactions.check_text("calm.otter@ybl", None)), (ask(client, "com.example.calmotter", "app"), apps.lookup("com.example.calmotter"))):
        want = want.model_dump(mode="json")
        want["meta"].pop("ms")
        assert got == want and not any(w in str(got) for w in NEW_WORDS)


def test_the_lists_row_is_left_alone_when_no_list_was_read(client, monkeypatch):
    from shield.links.lists import LinkLists
    monkeypatch.setattr(LinkLists, "blocklist_problems", lambda self: {"OpenPhish": "list out of date", "URLhaus": "list out of date"})
    row, = [f for f in ask(client, LINK)["children"][0]["link"]["facts"] if f["key"] == "lists"]
    assert row["value"] == "Couldn't verify (list out of date)"


def test_the_words_live_in_one_place():
    """The page and the extension show the API's text. Only the extension chat's allow-list repeats the advice lines, as its keys."""
    for p in (ROOT / "frontend/src/components/VerdictPanel.tsx", ROOT / "frontend/src/components/Result.tsx", ROOT / "frontend/src/lib/levels.ts", ROOT / "extension/panel.js"):
        assert not any(w in p.read_text() for w in NEW_WORDS), p
    chat = (ROOT / "extension/src/chat/context.js").read_text()
    assert all(f'["{line}", ' in chat for line in advice.FREE_HOSTING_ADVICE)


def test_the_platform_lists_do_not_overlap():
    assert not FREE_HOSTING & (USER_CONTENT | SHORTENERS)
