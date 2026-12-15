"""Offline evaluation coverage using saved fixtures and a mocked review transport."""

import base64
import csv
from datetime import datetime, timezone
from fcntl import LOCK_EX, LOCK_NB, flock
import json
from pathlib import Path
import secrets
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

import collect_web_reviews as collector
import eval_web_reviews as evaluator
from review_eval import COLUMNS, PLACEHOLDER, Domain, load_manifest
from shield.core import net
from shield.links import web_reviews

FIXTURES = Path(__file__).parent / "fixtures" / "web_reviews"
ONLY = ["--run", "--only", "msretro.com", "--max-queries", "1"]


def fixture(name):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def save_fixture(raw_dir, domain, payload):
    (raw_dir / f"{domain}.json").write_text(json.dumps({
        "collected_at": "2026-12-06T00:00:00+00:00", "response": payload,
    }), encoding="utf-8")


@pytest.fixture
def local_lists(monkeypatch):
    ranks = {"ranked-shop.com": 10_000}
    monkeypatch.setattr(web_reviews, "load_lists", lambda: SimpleNamespace(has_tranco=True, tranco_rank=ranks.get))


@pytest.fixture
def domains_path(tmp_path):
    path = tmp_path / "domains.csv"
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(COLUMNS)
        writer.writerow(("thesouledstore.com", "real", "Test fixture", "yes"))
        writer.writerow(("ranked-shop.com", "real", "Test skip", "skipped: Tranco top 10,000 (rank 10,000)"))
        writer.writerow(("msretro.com", "scam", "Test fixture", "yes"))
        for index in range(9):
            writer.writerow((f"example-shop-{index}.com", "scam", "Test-only label", ""))
    return path


@pytest.fixture
def forbidden_transport(monkeypatch):
    handler = Mock(side_effect=AssertionError("Unexpected provider dispatch"))
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(handler))
    return handler


@pytest.fixture
def credentials(monkeypatch):
    values = [secrets.token_hex(16), secrets.token_hex(16)]
    for name, value in zip(("DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD"), values, strict=True):
        monkeypatch.setenv(name, value)
    return values


@pytest.mark.parametrize("name,domain,label,counts,rating,signal,floor", [
    ("thesouledstore", "thesouledstore.com", "real", (0, 0, 2), None, "none_found", False),
    ("msretro", "msretro.com", "scam", (1, 2, 1), None, "scam_talk", True),
    ("low_rating", "msretro.com", "scam", (0, 0, 1), (2.5, 20), "low_rating", True),
    ("few_reviews", "msretro.com", "scam", (0, 0, 1), (1.0, 4), "few_reviews", False),
])
def test_fixture_signals(tmp_path, forbidden_transport, name, domain, label, counts, rating, signal, floor):
    payload = fixture(name)
    save_fixture(tmp_path, domain, payload)
    result = evaluator.evaluate(Domain(domain, label, domain, None), tmp_path)
    assert result.status == "scored"
    review = result.review
    assert review == web_reviews.parse(domain, payload)
    assert (review.counts.strong_titles, review.counts.question_titles, review.counts.discussion_publishers) == counts
    assert ((review.trustpilot.value, review.trustpilot.votes) if review.trustpilot else None) == rating
    assert (review.signals, review.floor) == ([signal], floor)
    forbidden_transport.assert_not_called()


def test_manifest_uses_app_eligibility(tmp_path, local_lists):
    path = tmp_path / "domains.csv"
    cases = [
        ("shop.msretro.com", "msretro.com", None),
        ("tenant.myshopify.com", "tenant.myshopify.com", None),
        ("amazon.in", None, "marketplace"),
        ("192.0.2.7", None, "IP host"),
        ("bit.ly", None, "unresolved shortener"),
        ("ranked-shop.com", None, "Tranco top 10,000 (rank 10,000)"),
    ]
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(COLUMNS)
        writer.writerows((host, "real", "Test-only label", "") for host, _, _ in cases)
    manifest = load_manifest(path)
    assert [(row.name, row.target, row.exclusion) for row in manifest.domains] == cases


@pytest.mark.parametrize("argv", [[], ["--run", "--max-queries", "99"]])
def test_collector_refuses_placeholder(tmp_path, monkeypatch, capsys, forbidden_transport, local_lists, argv):
    domains_path = tmp_path / "placeholder.csv"
    with domains_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(COLUMNS)
        writer.writerows((f"example-shop-{index}.com", "scam", "Test fixture", "yes") for index in range(26))
        writer.writerow(("", "", PLACEHOLDER, ""))
    prompt = Mock()
    monkeypatch.setattr("builtins.input", prompt)
    raw_dir = tmp_path / "raw"
    assert collector.main(argv, domains_path=domains_path, raw_dir=raw_dir) == 2
    output = capsys.readouterr().out
    assert "OWNER: add about 20 scam shop domains here" in output
    assert "Queries to send: 26" in output
    assert "$0.052" in output
    assert not raw_dir.exists()
    prompt.assert_not_called()
    forbidden_transport.assert_not_called()


def test_collector_requires_minimum_scam_labels(tmp_path, monkeypatch, capsys, forbidden_transport, local_lists):
    path = tmp_path / "domains.csv"
    path.write_text("domain,label,source_note,eligible\nmsretro.com,scam,Test fixture,yes\n", encoding="utf-8")
    prompt = Mock()
    monkeypatch.setattr("builtins.input", prompt)
    assert collector.main(["--run", "--max-queries", "99"], domains_path=path, raw_dir=tmp_path) == 2
    assert "at least 10 scam domains" in capsys.readouterr().out
    prompt.assert_not_called()
    forbidden_transport.assert_not_called()


def test_collector_dry_run_with_cap_makes_no_call(tmp_path, monkeypatch, capsys, forbidden_transport, credentials,
                                                local_lists, domains_path):
    prompt = Mock()
    monkeypatch.setattr("builtins.input", prompt)
    raw_dir = tmp_path / "raw"
    assert collector.main(["--max-queries", "11"], domains_path=domains_path, raw_dir=raw_dir) == 0
    output = capsys.readouterr()
    assert "Dry run only" in output.out and "Queries to send: 11" in output.out and "$0.022" in output.out
    assert "ranked-shop.com (real) — skipped: Tranco top 10,000" in output.out
    leaked = any(value in output.out + output.err for value in credentials)
    assert not leaked
    assert not raw_dir.exists()
    prompt.assert_not_called()
    forbidden_transport.assert_not_called()


@pytest.mark.parametrize("argv", [["--run"], ["--run", "--max-queries", "10"]])
def test_collector_requires_cap_for_all_eligible(tmp_path, monkeypatch, capsys, forbidden_transport,
                                                 local_lists, domains_path, argv):
    prompt = Mock()
    monkeypatch.setattr("builtins.input", prompt)
    save_fixture(tmp_path, "msretro.com", fixture("msretro"))
    assert collector.main(argv, domains_path=domains_path, raw_dir=tmp_path) == 2
    output = capsys.readouterr().out
    assert "Queries to send: 10" in output
    assert "--max-queries must cover all 11 eligible domains" in output
    prompt.assert_not_called()
    forbidden_transport.assert_not_called()


def test_collector_requires_typed_count(tmp_path, monkeypatch, capsys, forbidden_transport, credentials,
                                        local_lists, domains_path):
    monkeypatch.setattr("builtins.input", lambda _: "10")
    assert collector.main(["--run", "--max-queries", "11"], domains_path=domains_path, raw_dir=tmp_path) == 2
    assert "query count was not confirmed" in capsys.readouterr().out
    forbidden_transport.assert_not_called()


def test_mock_dispatch_persists_response_and_never_repeats_attempt(tmp_path, monkeypatch, capsys, credentials,
                                                                local_lists, domains_path):
    for index in range(9):
        save_fixture(tmp_path, f"example-shop-{index}.com", fixture("msretro"))
    payload = fixture("thesouledstore")
    calls = []

    def respond(request):
        task, = json.loads(request.content)
        calls.append((str(request.url), request.method, task, request.extensions["timeout"]["read"]))
        if task["keyword"] == "msretro.com reviews":
            # Simulate a provider echo after a billable dispatch.
            return httpx.Response(200, json={"echo": credentials[1]})
        return httpx.Response(200, json=payload)

    monkeypatch.setenv("SHIELD_REVIEW_LOCATION_CODE", "2356")
    monkeypatch.setenv("SHIELD_REVIEW_TIMEOUT_S", "19")
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(respond))
    prompt = Mock(return_value="2")
    monkeypatch.setattr("builtins.input", prompt)
    args = ["--run", "--max-queries", "11"]
    assert collector.main(args, domains_path=domains_path, raw_dir=tmp_path) == 1
    assert calls == [
        (net.REVIEW_URL, "POST", {"keyword": host + " reviews", "location_code": 2356,
                                "language_code": "en", "device": "desktop", "depth": 10}, 19.0)
        for host in ("thesouledstore.com", "msretro.com")
    ]
    assert collector.main(args, domains_path=domains_path, raw_dir=tmp_path) == 0
    prompt.assert_called_once_with("Type 2 to confirm the number of paid queries: ")
    assert len(calls) == 2

    saved = (tmp_path / "thesouledstore.com.json").read_text(encoding="utf-8")
    failed = (tmp_path / "msretro.com.json").read_text(encoding="utf-8")
    log = (tmp_path / "runs.jsonl").read_text(encoding="utf-8")
    success = json.loads(saved)
    assert datetime.fromisoformat(success.pop("collected_at")).tzinfo == timezone.utc
    assert success == {"response": payload, "error_category": None, "http_status": 200, "provider_status": 20000}
    failure = json.loads(failed)
    assert datetime.fromisoformat(failure.pop("collected_at")).tzinfo == timezone.utc
    assert failure == {"response": None, "error_category": "bad_response", "http_status": 200, "provider_status": None}
    assert json.loads(log) == {"queries_sent": 2, "errors": 1, "cost_estimate_usd": "0.004"}
    output = capsys.readouterr()
    leaked = any(value in saved + failed + log + output.out + output.err for value in credentials)
    assert not leaked


def test_only_dispatches_one_domain_with_production_auth(tmp_path, monkeypatch, capsys, credentials,
                                                        domains_path, local_lists):
    monkeypatch.setenv("SHIELD_SELLER_REVIEWS", "0")
    monkeypatch.setenv("SHIELD_LIVE_CHECKS", "0")
    monkeypatch.setenv("SHIELD_REVIEW_ALLOW_REMOTE", "0")
    monkeypatch.setenv("SHIELD_PROXY_KEY", "")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", credentials[1] + ":synthetic-extension")
    calls = []

    def respond(request):
        login, password = credentials[0], credentials[1] + ":synthetic-extension"
        expected = b"Basic " + base64.b64encode(f"{login}:{password}".encode("utf-8"))
        matched = secrets.compare_digest(request.headers["Authorization"].encode("ascii"), expected)
        reservation = json.loads((tmp_path / "msretro.com.json").read_text(encoding="utf-8"))
        calls.append((request.method, str(request.url), json.loads(request.content)[0]["keyword"], matched,
                      reservation["error_category"]))
        return httpx.Response(200, json=fixture("msretro"))

    monkeypatch.setattr(net, "_transport", httpx.MockTransport(respond))
    prompt = Mock(return_value="1")
    monkeypatch.setattr("builtins.input", prompt)
    assert collector.main(ONLY, domains_path=domains_path, raw_dir=tmp_path) == 0
    assert calls == [("POST", net.REVIEW_URL, "msretro.com reviews", True, "dispatch_unconfirmed")]
    prompt.assert_called_once_with("Type 1 to confirm the number of paid queries: ")
    assert {path.name for path in tmp_path.glob("*.json")} == {"msretro.com.json"}
    output = capsys.readouterr().out
    assert "$0.002" in output and "thesouledstore.com" not in output


@pytest.mark.parametrize("domain,cap", [("unknown.example", "1"), ("ranked-shop.com", "1"), ("msretro.com", "0")])
def test_only_requires_eligible_manifest_domain_and_cap(tmp_path, monkeypatch, forbidden_transport,
                                                       domains_path, local_lists, domain, cap):
    prompt = Mock()
    monkeypatch.setattr("builtins.input", prompt)
    assert collector.main(["--run", "--only", domain, "--max-queries", cap],
                          domains_path=domains_path, raw_dir=tmp_path) == 2
    prompt.assert_not_called()
    forbidden_transport.assert_not_called()


@pytest.mark.parametrize("case,category", [
    ("missing-credentials", "not_configured"),
    ("empty-credentials", "not_configured"),
    ("invalid-location", "refused_before_send"),
    ("invalid-timeout", "refused_before_send"),
    ("wrong-worker", "refused_before_send"),
])
def test_failure_before_send_is_saved_and_retried(tmp_path, monkeypatch, capsys, forbidden_transport, credentials,
                                                 local_lists, domains_path, case, category):
    path = tmp_path / "msretro.com.json"
    prompt = Mock(return_value="1")
    monkeypatch.setattr("builtins.input", prompt)
    with monkeypatch.context() as patch:
        if case == "missing-credentials":
            patch.delenv("DATAFORSEO_LOGIN")
        elif case == "empty-credentials":
            patch.setenv("DATAFORSEO_PASSWORD", " ")
        elif case == "invalid-location":
            patch.setenv("SHIELD_REVIEW_LOCATION_CODE", credentials[1])
        elif case == "invalid-timeout":
            patch.setenv("SHIELD_REVIEW_TIMEOUT_S", "0")
        else:
            patch.setattr(net, "init_review_worker", lambda: None)
        assert collector.main(ONLY, domains_path=domains_path, raw_dir=tmp_path) == (2 if category == "not_configured" else 1)
    forbidden_transport.assert_not_called()
    assert prompt.call_count == int(category != "not_configured")
    assert json.loads((tmp_path / "runs.jsonl").read_text(encoding="utf-8")) == {
        "queries_sent": 0, "errors": 1, "cost_estimate_usd": "0.000",
    }
    raw = path.read_text(encoding="utf-8")
    saved = json.loads(raw)
    assert (saved["error_category"], saved["response"], saved["http_status"], saved["provider_status"]) == (
        category, None, None, None,
    )
    output = capsys.readouterr()
    assert all(value not in raw + output.out + output.err for value in credentials)
    provider = Mock(return_value=httpx.Response(200, json=fixture("msretro")))
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(provider))
    assert collector.main(ONLY, domains_path=domains_path, raw_dir=tmp_path) == 0
    provider.assert_called_once()
    assert json.loads(path.read_text(encoding="utf-8"))["response"] == fixture("msretro")


@pytest.mark.parametrize("case,category,http,provider", [
    ("http-auth", "auth_failed", 401, None),
    ("provider-auth", "auth_failed", 200, 40100),
    ("task-auth", "auth_failed", 200, 40100),
    ("http-error", "http_error", 503, 50300),
    ("redirect", "http_error", 302, None),
    ("timeout", "timeout", None, None),
    ("body-timeout", "timeout", 200, None),
    ("offline", "transport_error", None, None),
    ("bad-json", "bad_response", 200, None),
    ("null", "bad_response", 200, None),
    ("oversize", "bad_response", 200, None),
    ("oversize-auth", "auth_failed", 401, None),
    ("oversize-http-error", "http_error", 503, None),
    ("bad-shape", "bad_response", 200, 20000),
    ("echo", "bad_response", 200, 20000),
    ("provider-error", "provider_error", 200, 40200),
    ("task-error", "provider_error", 200, 40501),
])
def test_saved_dispatch_errors(tmp_path, monkeypatch, capsys, credentials, domains_path, local_lists,
                               case, category, http, provider):
    echoes = []

    class FailedStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"{"
            raise httpx.ReadTimeout(echoes[-1])

    def respond(request):
        echo = request.headers["Authorization"]
        echoes.append(echo)
        if case == "timeout":
            raise httpx.ReadTimeout(echo)
        if case == "body-timeout":
            return httpx.Response(200, stream=FailedStream())
        if case == "offline":
            raise httpx.ConnectError(echo)
        if case == "bad-json":
            return httpx.Response(200, content=b"{")
        if case == "null":
            return httpx.Response(200, content=b"null")
        if case.startswith("oversize"):
            return httpx.Response(http, content=b"a" * 2_000_001)
        if case == "redirect":
            return httpx.Response(302, headers={"Location": "https://redirect.example"})
        if case == "http-auth":
            return httpx.Response(401, json={"status_code": echo})
        if case in ("provider-auth", "provider-error", "http-error"):
            return httpx.Response(http, json={"status_code": provider, "status_message": echo})
        payload = fixture("msretro")
        if case in ("task-auth", "task-error"):
            payload["tasks"][0].update({"status_code": provider, "status_message": echo})
        elif case == "bad-shape":
            payload["tasks"][0]["result"] = []
        else:
            payload["echo"] = {"Authorization": echo}
        return httpx.Response(200, json=payload)

    handler = Mock(side_effect=respond)
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(handler))
    monkeypatch.setattr("builtins.input", lambda _: "1")
    assert collector.main(ONLY, domains_path=domains_path, raw_dir=tmp_path) == 1
    handler.assert_called_once()
    raw = (tmp_path / "msretro.com.json").read_text(encoding="utf-8")
    log = (tmp_path / "runs.jsonl").read_text(encoding="utf-8")
    saved = json.loads(raw)
    assert (saved["error_category"], saved["response"], saved["http_status"], saved["provider_status"]) == (
        category, None, http, provider,
    )
    assert json.loads(log) == {"queries_sent": 1, "errors": 1, "cost_estimate_usd": "0.002"}
    output = capsys.readouterr()
    result = evaluator.evaluate(Domain("msretro.com", "scam", "msretro.com", None), tmp_path)
    assert category in result.status and result.review is None
    for code in (http, provider):
        if code is not None:
            assert str(code) in result.status
    leaked = any(value in raw + log + output.out + output.err + result.status
                 for value in (*credentials, *echoes, echoes[0][6:]))
    assert not leaked


@pytest.mark.parametrize("category", [
    "not_configured", "refused_before_send", "auth_failed", "timeout", "bad_response", "http_error",
    "provider_error", "transport_error", "dispatch_unconfirmed",
])
def test_retry_requires_opt_in_for_uncertain_dispatch(tmp_path, monkeypatch, capsys, credentials, local_lists,
                                                      domains_path, category):
    path = tmp_path / "msretro.com.json"
    collector.save_attempt(path, error_category=category)
    initial = path.read_bytes()
    provider = Mock(return_value=httpx.Response(200, json=fixture("msretro")))
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(provider))
    prompt = Mock(return_value="1")
    monkeypatch.setattr("builtins.input", prompt)
    assert collector.main(ONLY, domains_path=domains_path, raw_dir=tmp_path) == 0
    if category not in {"not_configured", "refused_before_send", "auth_failed"}:
        provider.assert_not_called()
        prompt.assert_not_called()
        assert path.read_bytes() == initial
        assert collector.main([*ONLY, "--retry-uncertain"], domains_path=domains_path, raw_dir=tmp_path) == 0
        assert "may have already been billed" in capsys.readouterr().out
    provider.assert_called_once()
    assert [file.read_bytes() for file in (tmp_path / "history").glob("*.json")] == [initial]
    assert collector.main(ONLY, domains_path=domains_path, raw_dir=tmp_path) == 0
    provider.assert_called_once()


def test_uncertain_retry_stays_opt_in_after_auth_failure(tmp_path, monkeypatch, credentials, local_lists, domains_path):
    path = tmp_path / "msretro.com.json"
    collector.save_attempt(path, error_category="timeout")
    provider = Mock(return_value=httpx.Response(401))
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(provider))
    monkeypatch.setattr("builtins.input", lambda _: "1")
    assert collector.main([*ONLY, "--retry-uncertain"], domains_path=domains_path, raw_dir=tmp_path) == 1
    assert json.loads(path.read_text(encoding="utf-8"))["error_category"] == "auth_failed"
    assert collector.main(ONLY, domains_path=domains_path, raw_dir=tmp_path) == 0
    provider.assert_called_once()


@pytest.mark.parametrize("timestamp", [None, "2026-12-06T00:00:00+00:00"])
def test_legacy_null_is_excluded_and_preserved_on_retry(tmp_path, monkeypatch, capsys, credentials,
                                                      local_lists, domains_path, timestamp):
    path = tmp_path / "msretro.com.json"
    old = json.dumps({"collected_at": timestamp, "response": None}).encode()
    path.write_bytes(old)
    domain = Domain("msretro.com", "scam", "msretro.com", None)
    result = evaluator.evaluate(domain, tmp_path)
    assert result.status == "legacy_unclassified (old collector recorded no error)" and result.review is None
    provider = Mock(return_value=httpx.Response(200, json=fixture("msretro")))
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(provider))
    monkeypatch.setattr("builtins.input", lambda _: "1")
    assert collector.main(ONLY, domains_path=domains_path, raw_dir=tmp_path) == 0
    assert "billing status is unknown" in capsys.readouterr().out
    provider.assert_called_once()
    assert [file.read_bytes() for file in (tmp_path / "history").glob("*.json")] == [old]
    assert evaluator.evaluate(domain, tmp_path).status == "scored"


def test_collection_lock_prevents_duplicate_dispatch(tmp_path, monkeypatch, capsys, credentials,
                                                     forbidden_transport, local_lists, domains_path):
    monkeypatch.setattr("builtins.input", lambda _: "1")
    with (tmp_path / ".collect.lock").open("a", encoding="utf-8") as lock:
        flock(lock, LOCK_EX | LOCK_NB)
        assert collector.main(ONLY, domains_path=domains_path, raw_dir=tmp_path) == 2
    assert "Another collector is running" in capsys.readouterr().out
    assert not (tmp_path / "msretro.com.json").exists()
    forbidden_transport.assert_not_called()


def test_sweep_reselects_trustpilot_rating(tmp_path):
    payload = fixture("low_rating")
    items = payload["tasks"][0]["result"][0]["items"]
    items.append(dict(items[0], rating={"value": 2.8, "votes_count": 60, "rating_max": 5}))
    save_fixture(tmp_path, "msretro.com", payload)
    scored = evaluator.evaluate(Domain("msretro.com", "scam", "msretro.com", None), tmp_path)
    assert scored.review.trustpilot.votes == 20
    sweep = {row.thresholds: row.caught for row in evaluator.sweep([scored])}
    assert len(sweep) == 54
    assert sweep[web_reviews.ReviewThresholds(1, 2, 50, 3.0)] == 1
    assert sweep[web_reviews.ReviewThresholds(1, 2, 50, 2.5)] == 0


def test_selection_enforces_false_warning_limit_and_current_tie_break():
    current = web_reviews.current_thresholds()
    alternative = web_reviews.ReviewThresholds(2, 2, 10, 3.0)
    rows = [evaluator.SweepRow(alternative, 0, 5), evaluator.SweepRow(current, 1, 5),
            evaluator.SweepRow(web_reviews.ReviewThresholds(1, 1, 10, 3.0), 2, 9)]
    assert evaluator.choose_setting(rows, current) == rows[1]
    assert evaluator.choose_setting(rows[2:], current) is None


def test_report_excludes_only_retry_failures(tmp_path, capsys, forbidden_transport, local_lists, domains_path):
    report_path = tmp_path / "report.md"
    with domains_path.open("a", encoding="utf-8", newline="") as file:
        csv.writer(file).writerow(("example-real-shop.com", "real", "Test fixture", "yes"))
    save_fixture(tmp_path, "thesouledstore.com", fixture("thesouledstore"))
    save_fixture(tmp_path, "msretro.com", fixture("msretro"))
    save_fixture(tmp_path, "example-shop-0.com", None)
    args = {"domains_path": domains_path, "raw_dir": tmp_path, "report_path": report_path}
    assert evaluator.main([], **args) == 1
    partial = report_path.read_text(encoding="utf-8")
    assert "skipped: Tranco top 10,000 (rank 10,000) | skipped" in partial
    unresolved = partial.split("## Unresolved eligible domains")[1]
    assert "`example-shop-0.com` | scam | legacy_unclassified (old collector recorded no error)" in unresolved
    assert "missing raw file" in unresolved
    assert "Pending retry evidence" in partial

    empty = fixture("msretro")
    empty["tasks"][0]["result"][0]["items"] = []
    for index in range(1, 9):
        save_fixture(tmp_path, f"example-shop-{index}.com", empty)
    collector.save_attempt(tmp_path / "example-shop-0.com.json", error_category="provider_error",
                           http_status=200, provider_status=40101, prior_uncertain=True)
    history = tmp_path / "history"
    history.mkdir()
    collector.save_attempt(history / "example-real-shop.com.prior.json", error_category="not_configured")
    collector.save_attempt(tmp_path / "example-real-shop.com.json", error_category="bad_response",
                           http_status=200, provider_status=20000)
    assert evaluator.main([], **args) == 0
    report = report_path.read_text(encoding="utf-8")
    assert report.index("Pre-registered pass rule") < report.index("## Per-domain results")
    assert report.index("Exclusion rule (2026-12-06)") < report.index("## Per-domain results")
    results, exclusions = report.split("## Excluded domains")
    assert "Exclusions by label were 1 real and 1 scam." in results
    assert "`example-shop-0.com`" not in results
    assert "`example-real-shop.com`" not in results
    assert "`example-shop-1.com` | scam | yes | scored | 0 | 0 | 0 | — | none_found | false" in results
    assert "`example-shop-0.com` | scam | provider_error (HTTP 200, provider 40101)" in exclusions
    assert "`example-real-shop.com` | real | bad_response (HTTP 200, provider 20000)" in exclusions
    assert "Pending retry evidence" not in report
    assert "| 1 | 2 | 20 | 2.5 | 0 | 1 | yes | current |" in report
    assert "Pass. False warnings on scored real shops were 0 of 1." in report
    assert "Measured recall was 1 out of 9 scored scam shops (11.1%)." in report
    assert "scam_talk | true |" in capsys.readouterr().out

    notes = evaluator.INVESTIGATION_HEADING + "\nThese findings came from saved responses.\n"
    report_path.write_text(report + notes, encoding="utf-8")
    save_fixture(tmp_path, "example-shop-0.com", empty)
    save_fixture(tmp_path, "example-real-shop.com", empty)
    assert evaluator.main([], **args) == 0
    rescored = report_path.read_text(encoding="utf-8")
    assert "Exclusions by label were 0 real and 0 scam." in rescored
    assert "Pass. False warnings on scored real shops were 0 of 2." in rescored
    assert "Measured recall was 1 out of 10 scored scam shops (10.0%)." in rescored
    assert rescored.endswith(notes)
    forbidden_transport.assert_not_called()


def test_evaluator_keeps_malformed_provider_payload_as_failure(tmp_path, forbidden_transport):
    payload = fixture("msretro")
    payload["tasks"][0]["result"][0]["items"] = [{"type": "organic", "title": None}]
    domain = Domain("msretro.com", "scam", "msretro.com", None)
    collector.save_attempt(domain.raw_file(tmp_path), payload, prior_uncertain=True)

    result = evaluator.evaluate(domain, tmp_path)
    assert result.status == "bad_response (invalid provider payload)"
    assert result.excluded
    assert result.review is None
    forbidden_transport.assert_not_called()
