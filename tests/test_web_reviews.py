"""Offline web review contract and worker tests. Provider credentials are ephemeral test values."""
import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import logging
import os
from pathlib import Path
import secrets
from threading import Barrier, Event
import time
from unittest.mock import Mock

import httpx
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from shield.api import main
from shield.contracts import Level, Report
from shield.core import net, report, router
from shield.core.advice import advice_for
from shield.links import web_reviews as reviews
from shield.links.lexical import load_url_model
from shield.messages.text_head import load_text_model
from shield.links.lists import LinkLists
from test_gambling import StubText, StubUrl


@pytest.fixture
def client(monkeypatch, tmp_path):
    # Pin inputs to the pre-change API byte comparisons, including elapsed time.
    monkeypatch.delenv("URLHAUS_AUTH_KEY", raising=False)
    lists = LinkLists(root=tmp_path)
    monkeypatch.setattr(router, "load_lists", lambda: lists)
    monkeypatch.setattr(reviews, "load_lists", lambda: lists)
    monkeypatch.setattr(router, "load_gambling", lambda: SimpleNamespace(match=lambda _: None))
    monkeypatch.setattr(router.live_checks, "run", lambda *args, **kwargs: {})
    monkeypatch.setattr(report, "model_versions", lambda: {})
    monkeypatch.setattr(main, "time", SimpleNamespace(perf_counter=lambda: 0.0))
    monkeypatch.setattr(main.app.state, "text_model", StubText(0.1), raising=False)
    monkeypatch.setattr(main.app.state, "url_model", StubUrl(), raising=False)
    c = TestClient(main.app, client=("127.0.0.1", 41234))
    yield c
    c.close()


CASES = [
    {"kind": "link", "text": "https://msretro.com"},
    {"kind": "message", "text": "Please read the details at https://msretro.com"},
    {"kind": "email", "subject": "Order details", "body": "Please read the details at https://msretro.com"},
]


# SHA-256 of response.content from apk-levels a2661c1 with the client fixture above (offline, live).
WIRE = [
    ("790c9b6513b2afe756a2c6756996445c418d2c428ad70aa2a1ea0ea196b689a2", "266e220613365f5bda4eb8b7fbc86e41de50d03f580c4deda2e9c4b8ccab7a61"),
    ("789557fc224e105478b2fd9b43c09777d330182ff916bce1385673d7c6276151", "ae40fb234306a94face972a70540ee12fd4b4ee3bcf02e2b34c177a3af62c5bf"),
    ("fc45f9ac15e05bf8c7f8e8d8bd67ee72dd0a964943813467dafb55bb23d64984", "cc50c5fd86f399d97ae5661158c4e4d3e9148e09a0d12c13ceaf92a1cd65db2b"),
]
SCAM_LINE = "Public discussion titles about this website raise concerns about possible scams or undelivered orders."
NONE_LINE = "The search results checked did not meet the threshold for a review warning."
REAL_LIVE_RUN = router.live_checks.run
FIXTURES = Path(__file__).parent / "fixtures" / "web_reviews"


def fixture(name):
    return json.loads((FIXTURES / (name + ".json")).read_text())


def items(payload):
    return payload["tasks"][0]["result"][0]["items"]


def discussion(*titles, website="Reddit", breadcrumb=""):
    return {"type": "organic", "title": titles[0], "website_name": website, "breadcrumb": breadcrumb,
            "links": [{"title": t} for t in titles[1:]]}


def with_items(*rows):
    return {"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": list(rows)}]}]}


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setenv("SHIELD_SELLER_REVIEWS", "1")
    for key in ("DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD"):
        monkeypatch.setenv(key, secrets.token_hex(16))
    for key in ("SHIELD_REVIEW_TIMEOUT_S", "SHIELD_REVIEW_LOCATION_CODE", "SHIELD_REVIEW_DAILY_CAP",
                "SHIELD_REVIEW_ALLOW_REMOTE", "SHIELD_REVIEW_UNVERIFIED_PROXY", "SHIELD_PROXY_KEY", "SHIELD_LIVE_CHECKS"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(reviews.config, "LIVE_CHECKS", True)
    cache = reviews.ReviewCache()
    monkeypatch.setattr(reviews, "CACHE", cache)
    # Every enabled test starts with a rejecting transport, including error paths.
    with httpx.MockTransport(lambda _: httpx.Response(503)) as transport:
        monkeypatch.setattr(net, "_transport", transport)
        yield cache
        cache.shutdown()
        cache.pool.shutdown(wait=True)


def check(client, text="https://msretro.com", *, live=True, kind="link", headers=None):
    res = client.post("/api/check", json={"kind": kind, "text": text, "live": live, "review_lookup": True},
                      headers=headers)
    assert res.status_code == 200
    return res.json()


def field(rep):
    return rep["children"][0]["link"]["web_reviews"]


def ticket(rep):
    return field(rep)["ticket"]


def status(client, token):
    return client.post("/api/review-status", json={"ticket": token})


def finished(client, token):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        response = status(client, token)
        assert response.status_code == 200
        result = response.json()
        fields = {"state", "checked_at", "signals", "counts", "trustpilot", "reasons", "floor"}
        if result["floor"]:
            fields.add("advice")
            assert result["advice"] == advice_for(Level.SUSPICIOUS, None, input="link")
        assert set(result) == fields
        if result["state"] != "pending":
            return result
        time.sleep(0.01)
    pytest.fail("Mock worker did not finish")


def mock_lookup(monkeypatch, provider):
    def lookup(domain, before_send):
        if not before_send():
            raise net.NetError("refused")
        return provider(domain)
    monkeypatch.setattr(reviews, "_lookup", lookup)


@pytest.mark.parametrize("disabled_by", ["switch", "DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD"])
def test_prechange_wire_bytes(client, enabled, monkeypatch, disabled_by):
    if disabled_by == "switch":
        monkeypatch.delenv("SHIELD_SELLER_REVIEWS")
    else:
        monkeypatch.delenv(disabled_by)
    for case, digests in zip(CASES, WIRE, strict=True):
        for live, digest in zip((False, True), digests, strict=True):
            for explicit in ({}, {"review_lookup": True}):
                response = client.post("/api/check", json=dict(case, live=live, **explicit))
                assert response.status_code == 200
                assert b'"web_reviews"' not in response.content
                assert hashlib.sha256(response.content).hexdigest() == digest
    assert enabled.attempts == 0


@pytest.fixture(scope="module")
def heads():
    return load_text_model(), load_url_model()


@pytest.mark.parametrize("name,counts,signal,level,meter,line", [
    ("msretro", (1, 2, 1), "scam_talk", "suspicious", 30, SCAM_LINE),
    ("thesouledstore", (0, 0, 2), "none_found", "no_warning_signs", 0, NONE_LINE),
])
def test_december_reports(client, enabled, heads, monkeypatch, name, counts, signal, level, meter, line):
    monkeypatch.setattr(main.app.state, "text_model", heads[0])
    monkeypatch.setattr(main.app.state, "url_model", heads[1])
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(lambda _: httpx.Response(200, json=fixture(name))))
    domain = name + ".com"
    start = check(client, domain)
    assert (field(start)["state"], start["level"], start["risk_score"]) == ("pending", "no_warning_signs", 0)
    token = ticket(start)
    result = finished(client, token)
    assert result["signals"] == [signal] and result["trustpilot"] is None
    assert result["counts"] == dict(zip(("strong_titles", "question_titles", "discussion_publishers"), counts))
    assert result["reasons"] == [line] and result["floor"] == (signal == "scam_talk")
    sent = f"Google search via DataForSEO: '{domain} reviews'"
    assert status(client, token).headers["X-Shield-Review-Sent"] == sent
    rep = check(client, domain)
    assert field(rep) == dict({k: v for k, v in result.items() if k != "advice"}, ticket=ticket(rep))
    assert ticket(rep) != token
    if result["floor"]:
        assert start["advice"] != result["advice"] == rep["advice"]
    assert (rep["level"], rep["risk_score"], rep["reasons"]) == (level, meter, [line])
    child = rep["children"][0]
    assert child["level"] == level and child["risk_score"] is None
    assert child["link"]["sent"] == [sent]
    assert any(e["id"] == "web_reviews." + signal and e["title"] == line for e in child["evidence"])
    assert Report.model_validate(rep).model_dump(mode="json") == rep
    assert "web_reviews" not in check(client, domain, live=False)["children"][0]["link"]
    assert enabled.attempts == 1


@pytest.mark.parametrize("wrong", ["myretrojersey.com", "notmsretro.com", "msretro.com.example.org", "my-msretro.com"])
def test_exact_trustpilot_domain(wrong):
    payload = fixture("msretro")
    row = items(fixture("low_rating"))[0]
    row.update(title="Reviews of " + wrong, breadcrumb="https://ie.trustpilot.com › review › " + wrong,
               rating={"value": 1.0, "votes_count": 242, "rating_max": 5})
    items(payload).append(row)
    result = reviews.parse("msretro.com", payload)
    assert result.trustpilot is None and result.signals == ["scam_talk"]


@pytest.mark.parametrize("title,breadcrumb,second_path", [
    ("Reviews of msretro.com", "https://trustpilot.com › review", None),
    ("Reviews of msretro.com", "https://trustpilot.com › review › othershop.com", None),
    ("Reviews of othershop.com", "https://trustpilot.com › review › msretro.com", None),
    ("Reviews of msretro.com and othershop.com", "https://trustpilot.com › review › msretro.com", None),
    ("Reviews of msretro.com", "https://trustpilot.com › profile › msretro.com", None),
    ("Reviews of msretro.com", "https://trustpilot.com.example.org › review › msretro.com", None),
    ("Reviews of msretro.com", "https://trustpilot.com › review › msretro.com › review › othershop.com", None),
    ("Reviews of msretro.com", "https://trustpilot.com › review › msretro.com", "othershop.com"),
])
def test_trustpilot_requires_unambiguous_review_path(title, breadcrumb, second_path):
    row = items(fixture("low_rating"))[0]
    row.update(title=title, breadcrumb=breadcrumb)
    rows = [row]
    if second_path:
        rows.append(dict(row, title=f"Reviews of {second_path}",
                         breadcrumb=f"https://ie.trustpilot.com › review › {second_path}"))
    result = reviews.parse("msretro.com", with_items(*rows))
    assert result.trustpilot is None and result.signals == ["none_found"] and not result.floor


@pytest.mark.parametrize("name,value,votes,level,line", [
    ("low_rating", 2.5, 20, "suspicious", "Trustpilot shows an average rating of 2.5 from 20 reviews for this website."),
    ("few_reviews", 1.0, 4, "no_warning_signs", "Trustpilot lists fewer than 5 reviews for this website."),
])
def test_exact_rating(client, enabled, monkeypatch, name, value, votes, level, line):
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(lambda _: httpx.Response(200, json=fixture(name))))
    result = finished(client, ticket(check(client)))
    assert result["trustpilot"] == {"value": value, "votes": votes} and result["signals"] == [name]
    rep = check(client)
    assert rep["level"] == level and rep["reasons"] == [line]


@pytest.mark.parametrize("word,strong,question", [
    ("legit or a scam?", 1, 0), ("not a scam", 0, 0), ("no scam", 0, 0), ("isn’t a scam", 0, 0),
    ("is not a scam but legit?", 0, 1), ("not fraud", 0, 0), ("not fake", 0, 0),
    ("not scam", 0, 0), ("legit not scam", 0, 1), ("isn't a scam", 0, 0), ("is not a scam", 0, 0),
    ("not-a-scam", 0, 0), ("didn't receive", 1, 0),
    ("real or fake", 0, 1), ("fake or real", 0, 1), ("fake or real? no refund", 1, 0),
    ("not worth it", 0, 0), ("scampi and cheesecake", 0, 0),
])
def test_title_precedence(word, strong, question):
    result = reviews.parse("msretro.com", with_items(discussion("Is MS Retro " + word)))
    assert (result.counts.strong_titles, result.counts.question_titles) == (strong, question)
    assert result.signals == ["none_found"]


@pytest.mark.parametrize("title", [
    "Beware of fake MS Retro", "Fake MS Retro websites", "Fake MS Retro site", "Fake MS Retro pages",
    "Fake MS Retro accounts", "Someone is impersonating MS Retro", "MS Retro clones",
    "This is not the official MS Retro website", "notmsretro scam", "msretrocopy scam", "9msretro scam",
])
def test_titles_about_copies_and_lookalikes_do_not_vote(title):
    result = reviews.parse("msretro.com", with_items(discussion(title, "Is MS Retro legit?")))
    assert (result.counts.strong_titles, result.counts.question_titles) == (0, 1)
    assert result.signals == ["none_found"]


def test_punctuation_and_unicode_variants_vote_once():
    letter_spaced = " m s  r e t r o SCAM! "
    alone = reviews.parse("msretro.com", with_items(discussion(letter_spaced)))
    assert alone.counts.strong_titles == 1 and alone.signals == ["none_found"]

    result = reviews.parse("msretro.com", with_items(
        discussion("MS Retro scam?", letter_spaced, "  ｍｓ　ｒｅｔｒｏ SCAM！  ",
                   "MS-Retro scam!!!", "MSRetro scam"),
    ))
    assert result.counts.strong_titles == 1 and result.signals == ["none_found"]


def test_publishers_duplicates_and_questions(client, enabled, monkeypatch):
    payload = with_items(
        discussion("MS Retro legit?", "  MS   Retro LEGIT? ", "More results from MS Retro scam", "Read more MS Retro fraud"),
        discussion("MS Retro legit?", "Is MS Retro trusted?", website="Quora"),
        discussion("MS Retro scam", website="Reddit", breadcrumb="https://www.scamadviser.com › review"),
        discussion("MS Retro fraud", website="Reddit", breadcrumb="https://msretro.com"),
        discussion("MS Retro fake", website="Reddit", breadcrumb="https://reddit.com.example.org"),
        discussion("MS Retro fake", website="Instagram"),
    )
    for row in items(payload):
        row.update(url="https://www.google.com/redirect", domain="google.com")
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(lambda _: httpx.Response(200, json=payload)))
    result = finished(client, ticket(check(client)))
    assert result["counts"] == {"strong_titles": 0, "question_titles": 2, "discussion_publishers": 2}
    assert result["signals"] == ["legit_questions"]
    rep = check(client)
    assert rep["risk_score"] == 0
    assert rep["reasons"] == ["Some public discussion titles raise questions about this website."]


@pytest.mark.parametrize("level,meter,expected_level,expected_meter", [
    ("suspicious", 53, "suspicious", 53), ("likely_scam", 89, "likely_scam", 89),
    ("no_warning_signs", 12, "suspicious", 30),
])
def test_floor_preserves_existing_verdict(client, enabled, monkeypatch, level, meter, expected_level, expected_meter):
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(lambda _: httpx.Response(200, json=fixture("msretro"))))
    # Inject an already-fused result at the production boundary to exercise non-floor meter values.
    original = main.to_report
    reasons = ["Existing warning", report.FOLD_LINE["en"], report.ENGLISH_ONLY_LINE]
    def fused(*args, **kwargs):
        rep = original(*args, **kwargs)
        rep.level = reviews.Level(level)
        rep.risk_score = meter
        rep.children[0].level = rep.level
        rep.reasons = reasons.copy()
        return rep
    monkeypatch.setattr(main, "to_report", fused)
    token = ticket(check(client))
    assert finished(client, token)["floor"] is True
    rep = check(client)
    assert (rep["level"], rep["children"][0]["level"], rep["risk_score"]) == (expected_level, expected_level, expected_meter)
    assert rep["reasons"] == reasons
    assert field(rep)["reasons"] == [SCAM_LINE]
    assert any(ev["title"] == SCAM_LINE for ev in rep["children"][0]["evidence"])
    Report.model_validate(rep)


def test_exact_trigger(client, enabled, monkeypatch):
    provider = Mock(side_effect=lambda _: reviews.parse("msretro.com", fixture("msretro")))
    mock_lookup(monkeypatch, provider)
    assert "web_reviews" not in check(client, live=False)["children"][0]["link"]
    provider.assert_not_called()
    url = "https://msretro.com"
    bodies = [
        *CASES[1:],
        {"kind": "email", "subject": "", "body": url, "expect": 422},
        {"kind": "email", "subject": "Subject", "body": url},
        *({"kind": "message", "text": text} for text in (url, f"Visit {url}", f"Visit {url} now")),
        *({"kind": "link", "text": text} for text in (f"Visit {url}", f"Visit {url} now", f"{url} {url}")),
        {"kind": "auto", "text": f"{url}?next={url}"},
        {"kind": "auto", "text": f"{url} now"},
        {"kind": "upi_id", "text": "test@ybl"},
        {"kind": "payment_request", "text": f"Pay to check {url}"},
        {"kind": "app", "text": "Example"},
        {"kind": "apk", "delivery_source": "unknown", "context": "unknown"},
        {"kind": "qr", "text": url, "expect": 501},
    ]
    for warm in (False, True):
        if warm:
            started = check(client, f"  {url}\n", kind="auto")
            assert field(started)["state"] == "pending"
            assert finished(client, ticket(started))["state"] == "ready"
        with monkeypatch.context() as scoped:
            def unexpected(*args, **kwargs):
                pytest.fail("A non-review route touched the review cache or submitted a job")
            scoped.setattr(enabled, "check", unexpected)
            scoped.setattr(enabled, "_read", unexpected)
            scoped.setattr(enabled.pool, "submit", unexpected)
            for case in bodies:
                body = {key: value for key, value in case.items() if key != "expect"}
                for live in (True, False):
                    res = client.post("/api/check", json=dict(body, live=live, review_lookup=True))
                    assert res.status_code == case.get("expect", 200) and b'"web_reviews"' not in res.content
            for flag in ({}, {"review_lookup": False}):
                res = client.post("/api/check", json=dict(CASES[0], live=True, **flag))
                assert res.status_code == 200 and b'"web_reviews"' not in res.content
            scoped.setattr(main, "read_image", lambda _: {"text": url, "lines": [], "dropped": 0, "ms": 0})
            ocr = client.post("/api/ocr", files={"image": ("test.png", b"synthetic", "image/png")})
            assert ocr.status_code == 200
            for kind in ("message", "auto"):
                res = client.post("/api/check", json={"kind": kind, "text": ocr.json()["text"], "live": True})
                assert res.status_code == 200 and b'"web_reviews"' not in res.content
            res = client.post("/api/analyse", json={"text": "https://msretro.com", "live": True})
            assert res.status_code == 200 and b'"web_reviews"' not in res.content
            scoped.setattr("shield.qr.reader.read_qr", lambda _: {"payloads": ["https://msretro.com"], "partial": False})
            res = client.post("/api/qr", files={"image": ("test.png", b"synthetic", "image/png")})
            assert res.status_code == 200 and b'"web_reviews"' not in res.content
        assert provider.call_count == int(warm)


def test_ticket_privacy_expiration_and_capacity(client, enabled, monkeypatch):
    now = datetime(2026, 12, 6, tzinfo=timezone.utc)
    enabled.clock = lambda: now
    enabled.ticket_capacity = 2
    mock_lookup(monkeypatch, lambda key: reviews.parse(key, with_items()))
    first = ticket(check(client))
    with closing(TestClient(main.app, client=("192.0.2.8", 41234))) as other:
        result = finished(client, first)
        assert (status(other, "msretro.com").status_code, status(other, "msretro.com").json()) == (404, {"state": "unknown"})
        assert status(other, secrets.token_urlsafe(24)).status_code == 404
        assert other.post("/api/review-status", json={"domain": "msretro.com"}).status_code == 422
        assert status(other, first).json() == result  # Possession of the opaque ticket is the authorization.
    now += timedelta(seconds=1)
    second, third = ticket(check(client)), ticket(check(client))
    assert len({first, second, third}) == 3 and len(enabled.tickets) == 2
    assert status(client, first).status_code == 404
    now += timedelta(minutes=15, microseconds=-1)
    assert status(client, second).json() == status(client, third).json() == result
    now += timedelta(microseconds=1)
    assert (status(client, second).status_code, status(client, second).json()) == (404, {"state": "unknown"})


def test_review_lookup_flag_is_strict_and_never_echoed(client, enabled):
    invalid = client.post("/api/check", json=dict(CASES[0], live=True, review_lookup="true"))
    missing = client.post("/api/check", json={"text": "https://msretro.com", "review_lookup": True})
    for res in (invalid, missing):
        assert res.status_code == 422 and "review_lookup" not in res.text
    assert enabled.attempts == 0


def test_concurrent_checks_and_status(client, enabled, monkeypatch):
    entered, release = Event(), Event()
    def blocked(domain):
        entered.set()
        if not release.wait(5):
            raise RuntimeError
        return reviews.parse(domain, fixture("msretro"))
    provider = Mock(side_effect=blocked)
    mock_lookup(monkeypatch, provider)
    try:
        with ThreadPoolExecutor(2) as callers:
            barrier = Barrier(2)
            def simultaneous():
                barrier.wait(5)
                return check(client, kind="auto")
            calls = [callers.submit(simultaneous) for _ in range(2)]
            reports = [call.result(5) for call in calls]
            assert all(field(rep)["state"] == "pending" for rep in reports)
            first, second = map(ticket, reports)
            assert first != second
        assert entered.wait(5)
        assert status(client, first).json()["state"] == status(client, second).json()["state"] == "pending"
        cold = status(client, "coldexample.org")
        assert (cold.status_code, cold.json()) == (404, {"state": "unknown"})
        provider.assert_called_once_with("msretro.com")
    finally:
        release.set()
    assert finished(client, first) == finished(client, second)
    assert status(client, first).json()["state"] == "ready"


def test_atomic_cap_and_utc_reset(client, enabled, monkeypatch):
    monkeypatch.setenv("SHIELD_REVIEW_DAILY_CAP", "1")
    now = datetime(2026, 12, 6, 23, 59, 59, tzinfo=timezone.utc)
    enabled.clock = lambda: now
    provider = Mock(side_effect=lambda key: reviews.parse(key, with_items()))
    mock_lookup(monkeypatch, provider)
    barrier = Barrier(2)
    def compete(domain):
        barrier.wait(5)
        return ticket(check(client, domain))
    domains = ["msretro.com", "othershop.org"]
    with ThreadPoolExecutor(2) as callers:
        tickets = list(callers.map(compete, domains))
    states = [finished(client, token)["state"] for token in tickets]
    assert sorted(states) == ["limited", "ready"]
    winner, loser = domains[states.index("ready")], domains[states.index("limited")]
    denied = tickets[states.index("limited")]
    assert field(check(client, loser))["state"] == "limited" and enabled.attempts == 1
    assert "X-Shield-Review-Sent" not in status(client, denied).headers
    provider.assert_called_once_with(winner)
    now += timedelta(seconds=1)
    assert status(client, denied).json()["state"] == "limited"
    fresh = check(client, loser)
    assert field(fresh)["state"] == "pending"
    assert finished(client, ticket(fresh))["checked_at"] == "2026-12-07"
    assert status(client, denied).json()["state"] == "limited"
    assert enabled.attempts == 1 and provider.call_count == 2


def test_queued_jobs_reserve_on_new_utc_day(client, enabled, monkeypatch):
    monkeypatch.setenv("SHIELD_REVIEW_DAILY_CAP", "2")
    now = datetime(2026, 12, 6, 23, 59, 59, tzinfo=timezone.utc)
    enabled.clock = lambda: now
    first_day, second_day = now.date(), (now + timedelta(days=1)).date()
    occupied = {name: Event() for name in ("firstshop.com", "secondshop.com")}
    release = Event()
    calls = []

    def provider(key):
        calls.append((key, now.date()))
        if key in occupied:
            occupied[key].set()
            assert release.wait(10)
        return reviews.parse(key, with_items())

    mock_lookup(monkeypatch, provider)
    try:
        running = [ticket(check(client, domain)) for domain in occupied]
        assert all(event.wait(5) for event in occupied.values())
        assert enabled.attempts == 2
        queued = [check(client, f"queued{i}shop.com") for i in range(3)]
        for rep in queued:
            assert field(rep)["state"] == "pending" and rep["children"][0]["link"]["sent"] == []
            response = status(client, ticket(rep))
            assert response.json()["state"] == "pending" and "X-Shield-Review-Sent" not in response.headers
        assert len(calls) == 2
        now += timedelta(seconds=1)
    finally:
        release.set()
    assert all(finished(client, token)["state"] == "ready" for token in running)
    results = [finished(client, ticket(rep)) for rep in queued]
    assert sorted(r["state"] for r in results) == ["limited", "ready", "ready"]
    assert sum(day == first_day for _, day in calls) == sum(day == second_day for _, day in calls) == 2
    assert enabled.attempts == 2


def test_lifespan_shutdown_cancels_queued_jobs(client, enabled, monkeypatch):
    entered = {name: Event() for name in ("firstshop.com", "secondshop.com")}
    release = Event()
    calls = []

    def provider(domain):
        calls.append(domain)
        entered[domain].set()
        assert release.wait(10)
        return reviews.parse(domain, with_items())

    mock_lookup(monkeypatch, provider)
    monkeypatch.setattr(main, "load_text_model", lambda: StubText(0.1))
    monkeypatch.setattr(main, "load_url_model", StubUrl)
    for name in ("load_gambling", "warm_lists", "model_versions"):
        monkeypatch.setattr(main, name, lambda: None)
    monkeypatch.setattr(net, "forbid_updates", lambda: None)
    monkeypatch.setattr(main.PoolConfig, "from_env", lambda: SimpleNamespace(workers=0))

    async def run():
        async with main.lifespan(main.app):
            running = [ticket(check(client, domain)) for domain in entered]
            assert all(event.wait(5) for event in entered.values())
            queued = ticket(check(client, "queuedshop.com"))
            assert status(client, queued).json()["state"] == "pending"
        return running, queued

    try:
        running, queued = asyncio.run(run())
        assert enabled.closed and len(calls) == 2
        assert all(status(client, token).json()["state"] == "pending" for token in running)
        response = status(client, queued)
        assert response.json()["state"] == "disabled" and "X-Shield-Review-Sent" not in response.headers
    finally:
        release.set()
    assert all(finished(client, token)["state"] == "ready" for token in running)
    assert len(calls) == enabled.attempts == 2


@pytest.mark.parametrize("ok,hours", [(True, 24), (False, 1)])
def test_expiry(client, enabled, monkeypatch, ok, hours):
    now = datetime(2026, 12, 6, tzinfo=timezone.utc)
    enabled.clock = lambda: now
    provider = Mock(side_effect=(lambda key: reviews.parse(key, with_items())) if ok else TimeoutError)
    mock_lookup(monkeypatch, provider)
    original = ticket(check(client))
    result = finished(client, original)
    assert result["state"] == ("ready" if ok else "error")
    now += timedelta(hours=hours, microseconds=-1)
    warm = ticket(check(client))
    assert status(client, warm).json() == result
    now += timedelta(microseconds=1)
    assert status(client, original).status_code == 404
    assert status(client, warm).json() == result
    assert "web_reviews" not in check(client, live=False)["children"][0]["link"]
    provider.assert_called_once()
    finished(client, ticket(check(client)))
    assert provider.call_count == 2


def test_purges_expired_limited_before_evicting_ready(client, enabled, monkeypatch):
    enabled.capacity = 3
    now = datetime(2026, 12, 6, 23, 59, 59, tzinfo=timezone.utc)
    enabled.clock = lambda: now
    monkeypatch.setenv("SHIELD_REVIEW_DAILY_CAP", "1")
    provider = Mock(side_effect=lambda key: reviews.parse(key, with_items()))
    mock_lookup(monkeypatch, provider)
    ready = finished(client, ticket(check(client)))
    limited = [ticket(check(client, domain)) for domain in ("firstshop.com", "secondshop.com")]
    assert all(finished(client, token)["state"] == "limited" for token in limited)
    assert list(enabled.entries) == ["msretro.com", "firstshop.com", "secondshop.com"]
    now += timedelta(seconds=1)
    assert finished(client, ticket(check(client, "freshshop.com")))["state"] == "ready"
    assert list(enabled.entries) == ["msretro.com", "freshshop.com"]
    assert finished(client, ticket(check(client))) == ready
    assert provider.call_count == 2 and all(status(client, token).json()["state"] == "limited" for token in limited)


def test_remote_spend_guard(client, enabled, monkeypatch):
    provider = Mock(side_effect=lambda key: reviews.parse(key, with_items()))
    mock_lookup(monkeypatch, provider)
    local = ticket(check(client))
    assert finished(client, local)["state"] == "ready"
    spoof = {"X-Forwarded-For": "127.0.0.1"}
    with closing(TestClient(main.app, client=("192.0.2.8", 41234))) as remote:
        for rep in (check(remote), check(remote, "remoteonlyshop.com", headers=spoof), check(client, headers=spoof)):
            assert field(rep)["state"] == "disabled" and "ticket" not in field(rep)
            assert rep["children"][0]["link"]["sent"] == []
        monkeypatch.setenv("SHIELD_REVIEW_UNVERIFIED_PROXY", "1")
        via_proxy = check(client, "proxyshop.com")
        assert field(via_proxy)["state"] == "disabled" and "ticket" not in field(via_proxy)
        provider.assert_called_once_with("msretro.com")
        monkeypatch.setenv("SHIELD_REVIEW_ALLOW_REMOTE", "1")
        assert finished(remote, ticket(check(remote, "remoteonlyshop.com")))["state"] == "ready"
        assert finished(client, ticket(check(client, "proxyshop.com")))["state"] == "ready"
    assert provider.call_count == enabled.attempts == 3


@pytest.mark.parametrize("peer, attested, proof, proxied, local", [
    ("127.0.0.1", "127.0.0.1", "match", True, True),
    ("127.0.0.1", "::1", "match", True, True),
    ("127.0.0.1", "::ffff:127.0.0.1", "match", True, True),
    ("127.0.0.1", "192.0.2.8", "match", True, False),
    ("127.0.0.1", "127.0.0.2", "match", True, False),
    ("127.0.0.1", "127.0.0.1", None, False, False),
    ("127.0.0.1", "127.0.0.1", "wrong", True, False),
    ("127.0.0.1", None, "match", True, False),
    ("127.0.0.1", None, None, True, False),
    ("192.0.2.8", "127.0.0.1", "match", False, False),
    ("127.0.0.1", None, None, False, True),
    ("::1", None, None, False, True),
    ("::ffff:127.0.0.1", None, None, False, True),
])
def test_proxy_origin(client, enabled, monkeypatch, peer, attested, proof, proxied, local):
    key = secrets.token_hex(16)
    monkeypatch.setenv("SHIELD_PROXY_KEY", key)
    if proxied:
        monkeypatch.setenv("SHIELD_REVIEW_UNVERIFIED_PROXY", "1")
    headers = {}
    if attested is not None:
        headers["X-Shield-Client"] = attested
    if proof is not None:
        headers["X-Shield-Proxy-Key"] = key if proof == "match" else secrets.token_hex(16)
    provider = Mock(side_effect=lambda domain: reviews.parse(domain, with_items()))
    mock_lookup(monkeypatch, provider)
    with closing(TestClient(main.app, client=(peer, 41234))) as api:
        rep = check(api, headers=headers)
        if local:
            assert finished(api, ticket(rep))["state"] == "ready"
            provider.assert_called_once()
        else:
            assert field(rep)["state"] == "disabled" and "ticket" not in field(rep)
            assert rep["children"][0]["link"]["sent"] == []
            provider.assert_not_called()
            assert enabled.attempts == 0


def test_master_stop_disables_warm_and_cold_reviews(client, enabled, monkeypatch):
    provider = Mock(side_effect=lambda key: reviews.parse(key, with_items()))
    mock_lookup(monkeypatch, provider)
    token = ticket(check(client))
    result = finished(client, token)
    assert result["signals"] == ["none_found"] and not result["floor"]
    monkeypatch.setenv("SHIELD_LIVE_CHECKS", "0")
    monkeypatch.setattr(enabled, "check", Mock(side_effect=AssertionError))
    for domain in ("msretro.com", "othershop.com"):
        rep = check(client, domain)
        assert field(rep)["state"] == "disabled" and "ticket" not in field(rep)
        assert rep["children"][0]["link"]["sent"] == []
    response = status(client, token)
    assert response.json()["state"] == "disabled" and "X-Shield-Review-Sent" not in response.headers
    provider.assert_called_once_with("msretro.com")
    enabled.check.assert_not_called()


def test_pre_dispatch_failure_has_no_sent_entry(client, enabled, monkeypatch):
    monkeypatch.setenv("SHIELD_REVIEW_TIMEOUT_S", "invalid")
    transport = Mock(side_effect=AssertionError)
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(transport))
    token = ticket(check(client))
    assert finished(client, token)["state"] == "error"
    assert "X-Shield-Review-Sent" not in status(client, token).headers
    rep = check(client)
    assert field(rep)["state"] == "error" and rep["children"][0]["link"]["sent"] == []
    transport.assert_not_called()
    assert enabled.attempts == 0


@pytest.mark.parametrize("case", ["offline", "ineligible", "warm_without_ticket", "quota_refused"])
def test_review_disclosure_requires_dispatch_and_a_ticket(client, enabled, monkeypatch, case):
    provider = Mock(return_value=httpx.Response(200, json=with_items()))
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(provider))
    body = dict(CASES[0], live=True, review_lookup=True)
    if case == "offline":
        body["live"] = False
    elif case == "ineligible":
        body["text"] = "https://www.amazon.in"
    elif case == "warm_without_ticket":
        token = ticket(check(client))
        assert finished(client, token)["state"] == "ready"
        assert "X-Shield-Review-Sent" in status(client, token).headers
        del body["review_lookup"]
    else:
        monkeypatch.setenv("SHIELD_REVIEW_DAILY_CAP", "0")

    response = client.post("/api/check", json=body)
    assert response.status_code == 200 and "X-Shield-Review-Sent" not in response.headers
    link = response.json()["children"][0]["link"]
    assert link["sent"] == []
    if case == "quota_refused":
        token = link["web_reviews"]["ticket"]
        assert finished(client, token)["state"] == "limited"
        assert "X-Shield-Review-Sent" not in status(client, token).headers
    elif case == "ineligible":
        assert link["web_reviews"]["state"] == "ineligible" and "ticket" not in link["web_reviews"]
    else:
        assert "web_reviews" not in link
    without_ticket = client.post("/api/review-status", json={})
    assert without_ticket.status_code == 422 and "X-Shield-Review-Sent" not in without_ticket.headers
    assert provider.call_count == enabled.attempts == int(case == "warm_without_ticket")


@pytest.mark.parametrize("case, state", [
    ("off", None), ("missing_login", None), ("missing_password", None), ("missing_proxy_key", "disabled"),
    ("error", "error"), ("timeout", "error"), ("empty", "ready"), ("floor", "ready"),
])
def test_review_api_verdict_parity(client, enabled, heads, monkeypatch, case, state):
    monkeypatch.setattr(main.app.state, "text_model", heads[0])
    monkeypatch.setattr(main.app.state, "url_model", heads[1])
    response = client.post("/api/check", json=dict(CASES[0], live=True))
    assert response.status_code == 200
    baseline = response.json()
    expected = baseline["level"], baseline["risk_score"]
    if case == "off":
        monkeypatch.delenv("SHIELD_SELLER_REVIEWS")
    elif case in ("missing_login", "missing_password"):
        monkeypatch.delenv("DATAFORSEO_" + case.removeprefix("missing_").upper())
    elif case == "missing_proxy_key":
        monkeypatch.setenv("SHIELD_REVIEW_UNVERIFIED_PROXY", "1")

    def respond(_):
        if case == "timeout":
            raise httpx.ReadTimeout("synthetic")
        if case == "error":
            return httpx.Response(503)
        return httpx.Response(200, json=fixture("msretro") if case == "floor" else with_items())

    provider = Mock(side_effect=respond)
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(provider))
    initial = check(client)
    assert (initial["level"], initial["risk_score"]) == expected
    if state is None:
        assert "web_reviews" not in initial["children"][0]["link"]
    elif state == "disabled":
        assert field(initial)["state"] == state
    else:
        result = finished(client, ticket(initial))
        assert result["state"] == state and result["floor"] == (case == "floor")
        if case == "empty":
            assert result["signals"] == ["none_found"]
        repeat = check(client)
        expected_end = ("suspicious", 30) if case == "floor" else expected
        assert (repeat["level"], repeat["risk_score"]) == expected_end
        if case == "floor":
            assert expected_end != expected
    assert provider.call_count == enabled.attempts == int(state in ("error", "ready"))


@pytest.mark.parametrize("bad", ["timeout", "offline", "http", "redirect", "json", "provider", "task",
                                 "missing_result", "empty_result", "bad_items", "bad_item", "malformed_organic",
                                 "null_title", "bad_links", "bad_link_title", "bad_rating", "bad_rating_max"])
def test_provider_failure(client, enabled, monkeypatch, bad):
    calls = []
    def respond(request):
        calls.append(request.method)
        if bad == "timeout":
            raise httpx.ReadTimeout("synthetic")
        if bad == "offline":
            raise httpx.ConnectError("synthetic")
        if bad == "http":
            return httpx.Response(503)
        if bad == "redirect":
            return httpx.Response(302, headers={"Location": "https://msretro.com"})
        if bad == "json":
            return httpx.Response(200, content=b"{")
        payload = with_items()
        task = payload["tasks"][0]
        if bad == "provider":
            payload["status_code"] = 40000
        elif bad == "task":
            task["status_code"] = 40000
        elif bad == "missing_result":
            del task["result"]
        elif bad == "empty_result":
            task["result"] = []
        elif bad == "bad_items":
            task["result"][0]["items"] = None
        elif bad == "bad_item":
            items(payload).append({})
        elif bad == "malformed_organic":
            items(payload).append({"type": "organic"})
        elif bad == "null_title":
            items(payload).append({"type": "organic", "title": None})
        elif bad in ("bad_links", "bad_link_title", "bad_rating", "bad_rating_max"):
            row = discussion("Excluded row", breadcrumb="https://www.scamadviser.com › review")
            fields = {
                "bad_links": {"links": [False]},
                "bad_link_title": {"links": [{"title": None}]},
                "bad_rating": {"rating": {"value": "2.5", "votes_count": 20}},
                "bad_rating_max": {"rating": {"value": 2.5, "votes_count": 20, "rating_max": "5"}},
            }
            items(payload).append(dict(row, **fields[bad]))
        return httpx.Response(200, json=payload)
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(respond))
    start = check(client)
    token = ticket(start)
    assert finished(client, token)["state"] == "error"
    end = check(client)
    assert (end["level"], end["risk_score"], end["reasons"]) == (start["level"], start["risk_score"], [])
    assert field(end)["signals"] == [] and calls == ["POST"] and enabled.attempts == 1
    assert status(client, token).headers["X-Shield-Review-Sent"] == "Google search via DataForSEO: 'msretro.com reviews'"


def test_outbound_boundary(client, enabled, monkeypatch):
    calls = []
    def transport(request):
        login, password = (os.environ[name] for name in ("DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD"))
        expected = "Basic " + base64.b64encode((login + ":" + password).encode()).decode()
        # Retain only the comparison result. Assertion reports never contain the header.
        calls.append((request.method, str(request.url), json.loads(request.content),
                      request.extensions["timeout"], secrets.compare_digest(request.headers["Authorization"], expected)))
        return httpx.Response(200, json=with_items())
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(transport))
    start = check(client, "https://shop.msretro.com/order/private?personal=private")
    assert finished(client, ticket(start))["state"] == "ready"
    expected_url = "https://api.dataforseo.com/v3/serp/google/organic/live/advanced"
    assert calls == [("POST", expected_url, [{"keyword": "msretro.com reviews", "location_code": 2840,
                      "language_code": "en", "device": "desktop", "depth": 10}],
                      dict.fromkeys(("connect", "read", "write", "pool"), 30.0), True)]
    login, password = (os.environ[name] for name in ("DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD"))
    auth = "Basic " + base64.b64encode((login + ":" + password).encode()).decode()
    request = {"url": expected_url, "kind": "web_reviews", "method": "POST", "json": calls[0][2],
               "headers": {"Authorization": auth}}
    for invalid in ({"method": "GET"}, {"method": "PUT"}, {"url": expected_url + "/"},
                    {"url": expected_url + "?q=1"}, {"url": expected_url.replace("https:", "http:")},
                    {"params": {"q": "1"}}, {"headers": {}},
                    {"url": "https://cloudflare-dns.com/dns-query", "kind": "check", "method": "GET"}):
        attempt = request | invalid
        if attempt["kind"] == "web_reviews" and ("method" in invalid or "url" in invalid):
            assert net.allowed(attempt["url"], attempt["kind"], attempt["method"]) is None
        with pytest.raises(net.NetError, match="refused"):
            enabled.pool.submit(net.request, **attempt).result()
    with pytest.raises(net.NetError, match="refused"):
        net.request(**request)  # correct request, wrong thread
    assert len(calls) == 1


@pytest.mark.parametrize("domain", ["shop.msretro.com", "www.msretro.com", "https://msretro.com", "msretro.com/pay",
                                    "msretro.com:443", "user@msretro.com", "msretro.com?q=1", "msretro.com.",
                                    " msretro.com", "192.0.2.7", "localhost", "co.uk", "", None, 123])
def test_status_rejects_invalid_keys(client, enabled, domain):
    res = client.post("/api/review-status", json={"domain": domain})
    assert res.status_code == 422
    assert res.json() == {"detail": "Provide a review ticket."}
    assert enabled.attempts == 0


@pytest.mark.parametrize("host,key,label", [
    ("shop.msretro.com", "msretro.com", "msretro"),
    ("xyz.myshopify.com", "xyz.myshopify.com", "xyz"),
    ("retroshop.blogspot.com", "retroshop.blogspot.com", "retroshop"),
    ("retroshop.github.io", "retroshop.github.io", "retroshop"),
    ("retroshop.netlify.app", "retroshop.netlify.app", "retroshop"),
    ("retroshop.vercel.app", "retroshop.vercel.app", "retroshop"),
])
def test_subdomain_target(client, enabled, monkeypatch, host, key, label):
    tasks = []
    monkeypatch.setenv("SHIELD_REVIEW_LOCATION_CODE", "2356")
    def respond(request):
        tasks.extend(json.loads(request.content))
        return httpx.Response(200, json=with_items(discussion(label + " scam", label + " legit?"),
                              discussion("myshopify scam", "myshopify fake?")))
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(respond))
    rep = check(client, host + "/products/jersey")
    assert field(rep)["state"] == "pending"
    result = finished(client, ticket(rep))
    assert result["signals"] == (["none_found"] if len(label) < 4 else ["scam_talk"])
    assert tasks[0]["keyword"] == key + " reviews" and tasks[0]["location_code"] == 2356
    assert "web_reviews" not in check(client, host, live=False)["children"][0]["link"]
    warm = check(client, host)
    assert field(warm) == dict({k: v for k, v in result.items() if k != "advice"}, ticket=ticket(warm))
    assert status(client, key.upper()).json() == {"state": "unknown"}
    assert len(tasks) == 1


def test_hosted_cache_isolation_and_short_label_rating(client, enabled, monkeypatch):
    payload = fixture("low_rating")
    items(payload)[0].update(title="XYZ.myshopify.com reviews",
                             breadcrumb="https://trustpilot.com › review › www.xyz.myshopify.com")
    items(payload).append(discussion("xyz scam", "xyz legit?"))
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(lambda _: httpx.Response(200, json=payload)))
    result = finished(client, ticket(check(client, "xyz.myshopify.com")))
    assert result["signals"] == ["none_found"] and result["counts"]["strong_titles"] == 0
    assert result["trustpilot"] == {"value": 2.5, "votes": 20}
    assert status(client, "myshopify.com").status_code == status(client, "other.myshopify.com").status_code == 404
    assert enabled.attempts == 1


@pytest.mark.parametrize("host", ["amazon.com", "ａmazon.com", "store.flipkart.com", "meesho.com", "192.0.2.1", "rankedstore.com"])
def test_exclusions(client, enabled, monkeypatch, host):
    monkeypatch.setattr(reviews, "load_lists", lambda: SimpleNamespace(tranco_rank=lambda d: 10000 if d == "rankedstore.com" else None))
    assert field(check(client, "https://" + host))["state"] == "ineligible"
    assert enabled.attempts == 0


@pytest.mark.parametrize("live", [False, True])
def test_unexpanded_shortener(client, enabled, live):
    rep = check(client, "https://bit.ly/round-one", live=live)
    if live:
        assert field(rep)["state"] == "ineligible"
    else:
        assert "web_reviews" not in rep["children"][0]["link"]
    assert enabled.attempts == 0


@pytest.mark.parametrize("outcome,heads", [("ok", 1), ("failed", 1), ("too_many_hops", 3)])
def test_only_existing_shortener_hops(client, enabled, monkeypatch, outcome, heads):
    short = "https://bit.ly/review-" + outcome
    monkeypatch.setattr(net, "_expand_hosts", {"bit.ly"})
    monkeypatch.setattr(router.live_checks, "run", REAL_LIVE_RUN)
    monkeypatch.setattr(router.live_checks, "CACHE", router.live_checks._Cache())
    # Isolate expansion from the independent RDAP/DNS checks. Real live.run schedules the HEAD hops.
    monkeypatch.setattr(router.live_checks, "_domain_jobs", lambda *args: {})
    calls = []
    def respond(request):
        calls.append((request.method, request.url.host))
        if request.method == "HEAD":
            if outcome == "failed":
                return httpx.Response(503)
            dest = "https://shop.msretro.com/order/secret" if outcome == "ok" else "https://bit.ly/another"
            return httpx.Response(302, headers={"location": dest})
        return httpx.Response(200, json=fixture("msretro"))
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(respond))
    rep = client.post("/api/check", json={"kind": "link", "live": True, "text": short, "expand": [short],
                                         "review_lookup": True}).json()
    if outcome == "ok":
        assert field(rep)["state"] == "pending"
        token = ticket(rep)
        assert finished(client, token)["signals"] == ["scam_talk"]
        assert status(client, token).headers["X-Shield-Review-Sent"] == "Google search via DataForSEO: 'msretro.com reviews'"
        assert calls == [("HEAD", "bit.ly"), ("POST", "api.dataforseo.com")]
        assert enabled.attempts == 1
    else:
        assert field(rep)["state"] == "ineligible" and enabled.attempts == 0
        assert calls == [("HEAD", "bit.ly")] * heads
    assert "web_reviews" not in check(client, short, live=False)["children"][0]["link"]


def test_bounded_cache_keeps_inflight_entries(client, enabled, monkeypatch):
    enabled.capacity = 2
    gate = Event()
    def wait_for_gate(domain):
        if not gate.wait(5):
            raise TimeoutError
        return reviews.parse(domain, with_items())
    mock_lookup(monkeypatch, wait_for_gate)
    tickets = []
    try:
        for domain in ("firstshop.com", "secondshop.com"):
            rep = check(client, domain)
            assert field(rep)["state"] == "pending"
            tickets.append(ticket(rep))
        assert field(check(client, "thirdshop.com"))["state"] == "limited"
        assert field(check(client, "firstshop.com"))["state"] == "pending"
    finally:
        gate.set()
    for token in tickets:
        assert finished(client, token)["state"] == "ready"
    third = check(client, "thirdshop.com")
    assert field(third)["state"] == "pending"
    assert "secondshop.com" not in enabled.entries and status(client, tickets[1]).json()["state"] == "ready"
    assert status(client, "firstshop.com").status_code == 404
    assert finished(client, ticket(third))["state"] == "ready"
    assert len(enabled.entries) == 2 and enabled.attempts == 3


def test_uvicorn_access_and_app_logs(client, enabled, monkeypatch):
    from uvicorn import Config
    from uvicorn.config import LOGGING_CONFIG
    from uvicorn.logging import AccessFormatter
    from uvicorn.protocols.http.h11_impl import H11Protocol
    from uvicorn.server import ServerState

    # run.sh uses Uvicorn's default access log. Drive its HTTP/1.1 protocol over an in-memory transport.
    launcher = (FIXTURES.parents[2] / "run.sh").read_text()
    command, = (line for line in launcher.splitlines() if ".venv/bin/uvicorn " in line)
    assert "--no-access-log" not in command and "--log-config" not in command
    assert "SHIELD_REVIEW_UNVERIFIED_PROXY=1" in command and "--no-proxy-headers" in command
    assert "shield.api.main:app" in command
    monkeypatch.setenv("SHIELD_REVIEW_ALLOW_REMOTE", "1")
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(lambda _: httpx.Response(200, json=with_items())))
    access, app_log = io.StringIO(), io.StringIO()
    handler = logging.StreamHandler(access)
    handler.setFormatter(AccessFormatter(LOGGING_CONFIG["formatters"]["access"]["fmt"], use_colors=False))
    logger = logging.getLogger("uvicorn.access")
    error_logger = logging.getLogger("uvicorn.error")
    root = logging.getLogger()
    app_handler = logging.StreamHandler(app_log)
    monkeypatch.setattr(logger, "level", logging.INFO)
    monkeypatch.setattr(error_logger, "level", logging.DEBUG)
    logger.addHandler(handler)
    error_logger.addHandler(app_handler)
    root.addHandler(app_handler)

    async def post(path, body):
        state = ServerState()
        protocol = H11Protocol(Config(main.app, log_config=None, proxy_headers=False, ws="none"), state, {})
        transport = Mock(spec=asyncio.Transport)
        transport.get_extra_info.side_effect = lambda name, *args: ("192.0.2.7", 1234) if name == "peername" else None
        transport.is_closing.return_value = False
        protocol.connection_made(transport)
        data = json.dumps(body).encode()
        request = (f"POST {path} HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\n"
                   f"Content-Length: {len(data)}\r\nConnection: close\r\n\r\n").encode() + data
        protocol.data_received(request)
        await asyncio.gather(*state.tasks)
        protocol.connection_lost(None)

    try:
        asyncio.run(post("/api/check", dict(CASES[0], live=True, review_lookup=True)))
        token = ticket(check(client))
        assert finished(client, token)["state"] == "ready"
        asyncio.run(post("/api/review-status", {"ticket": token}))
        # A stray client-supplied query string must also stay out of the access log.
        asyncio.run(post("/api/review-status?mistake=msretro.com", {"ticket": [token, "msretro.com"]}))
        asyncio.run(post(f"/api/missing/{token}?site=msretro.com", {"ticket": token}))
        monkeypatch.setattr(main, "analyse", Mock(side_effect=RuntimeError(f"msretro.com 192.0.2.7 {token}")))
        asyncio.run(post("/api/check", dict(CASES[0], live=True, review_lookup=True)))
    finally:
        logger.removeHandler(handler)
        error_logger.removeHandler(app_handler)
        root.removeHandler(app_handler)
    lines = access.getvalue()
    for path in ("/api/check", "/api/review-status"):
        assert f'"POST {path} HTTP/1.1" 200' in lines
    assert '"POST /api/review-status HTTP/1.1" 422' in lines
    assert '"POST - HTTP/1.1" 404' in lines
    assert '"POST /api/check HTTP/1.1" 500' in lines
    captured = lines + app_log.getvalue()
    login, password = (os.environ[name] for name in ("DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD"))
    basic = base64.b64encode((login + ":" + password).encode()).decode()
    if any(private in captured for private in ("msretro.com", "192.0.2.7", token, login, password, basic)):
        pytest.fail("Captured logs included a private value", pytrace=False)


def test_existing_blocklist_verdict(client, enabled, monkeypatch):
    monkeypatch.setattr(router.load_lists(), "listed", lambda *args: [("OpenPhish", "host")])
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(lambda _: httpx.Response(200, json=fixture("msretro"))))
    start = check(client)
    assert (start["level"], start["risk_score"]) == ("likely_scam", 70)
    finished(client, ticket(start))
    end = check(client)
    assert (end["level"], end["children"][0]["level"], end["risk_score"]) == ("likely_scam", "likely_scam", 70)
    assert SCAM_LINE in end["reasons"] and end["reasons"][:len(start["reasons"])] == start["reasons"]


def test_rating_boundaries_and_regional_results():
    def rating(value, votes):
        row = items(fixture("low_rating"))[0]
        row.update(title="Customer service reviews", rating={"value": value, "votes_count": votes, "rating_max": None})
        return row
    assert reviews.parse("msretro.com", with_items(rating(2.5, 19), rating(2.6, 20), rating(1, 5))).signals == ["none_found"]
    result = reviews.parse("msretro.com", with_items(rating(5, 80), rating(2.5, 20)))
    assert result.signals == ["low_rating"] and result.trustpilot.votes == 20


def test_review_timeout_override(client, enabled, monkeypatch):
    monkeypatch.setenv("SHIELD_REVIEW_TIMEOUT_S", "17.5")
    seen = []
    def respond(request):
        seen.append(request.extensions["timeout"]["read"])
        return httpx.Response(200, json=with_items())
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(respond))
    assert finished(client, ticket(check(client)))["state"] == "ready" and seen == [17.5]


@pytest.mark.parametrize("late_body", [False, True], ids=["before-headers", "during-body"])
def test_review_total_deadline_discards_late_success(client, enabled, monkeypatch, late_body):
    cap = 0.25
    monkeypatch.setenv("SHIELD_REVIEW_TIMEOUT_S", str(cap))
    payload = json.dumps(fixture("msretro")).encode()
    started, cancelled = [], []

    async def delayed_chunk():
        try:
            await asyncio.sleep(cap * 0.6 if late_body else 2)
        except asyncio.CancelledError:
            cancelled.append(time.monotonic())
        # Model a transport that exposes a valid response even after cancellation.
        return payload

    class SlowBody(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield await delayed_chunk()

    async def respond(_):
        started.append(time.monotonic())
        if late_body:
            await asyncio.sleep(cap * 0.6)
            return httpx.Response(200, stream=SlowBody())
        return httpx.Response(200, content=await delayed_chunk())

    monkeypatch.setattr(net, "_transport", httpx.MockTransport(respond))
    token = ticket(check(client))
    terminal = finished(client, token)
    assert terminal["state"] == "error" and not terminal["floor"]
    assert len(started) == len(cancelled) == 1
    assert cap - 0.02 <= cancelled[0] - started[0] < cap + 0.5
    assert "X-Shield-Review-Sent" in status(client, token).headers
    cached = check(client)
    assert field(cached)["state"] == "error" and not field(cached)["floor"]
    assert status(client, token).json() == terminal == status(client, ticket(cached)).json()
    assert enabled.attempts == 1


def test_review_deadline_is_visible_while_transport_is_still_blocked(client, enabled, monkeypatch):
    monkeypatch.setenv("SHIELD_REVIEW_TIMEOUT_S", "0.25")
    entered, release, completed = Event(), Event(), Event()

    def respond(_):
        entered.set()
        assert release.wait(5)
        completed.set()
        return httpx.Response(200, json=fixture("msretro"))

    monkeypatch.setattr(net, "_transport", httpx.MockTransport(respond))
    token = ticket(check(client))
    try:
        assert entered.wait(2)
        assert finished(client, token)["state"] == "error"
        assert not completed.is_set()
    finally:
        release.set()
    enabled.pool.shutdown(wait=True)
    assert completed.is_set()
    cached = check(client)
    assert field(cached)["state"] == "error" and not field(cached)["floor"]
    assert status(client, token).json() == status(client, ticket(cached)).json()
    assert enabled.attempts == 1
