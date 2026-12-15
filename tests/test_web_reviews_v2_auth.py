"""Offline regressions for re-collecting rejected v2 search requests."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

import collect_web_reviews as collector
from collect_web_reviews_v2 import pending_states
from review_eval import DOMAINS_PATH, Domain
from review_eval_v2 import SPLIT_PATH, load_sample
from shield.core import net
from shield.links import web_reviews

AUTH_FAILURE = {"error_category": "auth_failed", "http_status": 401, "provider_status": 40100}
RUN_B = ["--wording", "B", "--run"]


@pytest.fixture
def auth_run(tmp_path, monkeypatch):
    monkeypatch.setattr(web_reviews, "load_lists", lambda: SimpleNamespace(has_tranco=True, tranco_rank=lambda _: None))
    monkeypatch.setenv("DATAFORSEO_LOGIN", "local-test-login")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "local-test-password")
    monkeypatch.setenv("SHIELD_REVIEW_TIMEOUT_S", "30")
    raw = tmp_path / "raw_v2"
    output = raw / "B"
    output.mkdir(parents=True)
    paths = [shop.domain.raw_file(output) for shop in load_sample(DOMAINS_PATH, SPLIT_PATH)]
    for path in paths:
        collector.save_attempt(path, **AUTH_FAILURE)
    return raw, paths


@pytest.mark.parametrize(("metadata", "pending"), [
    ({"error_category": "auth_failed", "http_status": 401}, True),
    ({"error_category": "auth_failed", "provider_status": 40100}, True),
    ({"error_category": "auth_failed"}, False),
    ({**AUTH_FAILURE, "prior_uncertain": True}, False),
    ({"error_category": "auth_failed", "http_status": 401, "provider_status": 40101}, False),
    ({"error_category": "timeout"}, False),
    ({"error_category": "provider_error", "provider_status": 40101}, False),
    ({"error_category": "bad_response"}, False),
    ({"error_category": "dispatch_unconfirmed"}, False),
])
def test_only_confirmed_auth_failures_are_pending(tmp_path, metadata, pending):
    domain = Domain("shop.example", "real", "shop.example", None)
    collector.save_attempt(domain.raw_file(tmp_path), **metadata)
    assert pending_states([domain], tmp_path) == ({domain: "auth_failed"} if pending else {})


def test_auth_failure_cannot_clear_a_possibly_billed_attempt(tmp_path):
    domain = Domain("shop.example", "real", "shop.example", None)
    path = domain.raw_file(tmp_path)
    collector.save_attempt(path, error_category="timeout")
    collector.archive_attempt(path)
    collector.save_attempt(path, **AUTH_FAILURE)
    assert pending_states([domain], tmp_path) == {}


def test_auth_recollection_requires_cap_and_exact_confirmation(auth_run, monkeypatch, capsys):
    raw, paths = auth_run
    prompt = Mock(return_value="29")
    transport = Mock(side_effect=AssertionError("Collection must not reach transport"))
    monkeypatch.setattr("builtins.input", prompt)
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(transport))
    before = {path: path.read_bytes() for path in paths}

    assert collector.main(["--wording", "B"], raw_v2_dir=raw) == 0
    assert "Queries to send: 30" in capsys.readouterr().out
    for args in ([], ["--max-queries", "29"], ["--max-queries", "31"],
                 ["--max-queries", "30", "--retry-uncertain"]):
        assert collector.main([*RUN_B, *args], raw_v2_dir=raw) == 2
    prompt.assert_not_called()

    assert collector.main([*RUN_B, "--max-queries", "30"], raw_v2_dir=raw) == 2
    assert "The query count was not confirmed." in capsys.readouterr().out
    prompt.assert_called_once_with("Type 30 to confirm the number of paid queries: ")
    transport.assert_not_called()
    assert {path: path.read_bytes() for path in paths} == before
    assert not (raw / "B" / "history").exists()


@pytest.mark.parametrize("auth_http", [401, 200])
def test_first_auth_failure_stops_and_preserves_original_attempt(auth_run, monkeypatch, capsys, auth_http):
    raw, paths = auth_run
    log = raw / "B" / "runs.jsonl"
    original_run = b'{"queries_sent": 30, "errors": 30, "cost_estimate_usd": "0.060"}\n'
    log.write_bytes(original_run)
    original = {path: path.read_bytes() for path in paths}
    provider = Mock(return_value=httpx.Response(auth_http, json={"status_code": 40100}))
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(provider))
    monkeypatch.setattr("builtins.input", lambda _: "30")

    assert collector.main([*RUN_B, "--max-queries", "30"], raw_v2_dir=raw) == 1
    provider.assert_called_once()
    assert "Stopped after the first query failed authentication." in capsys.readouterr().out
    first, *remaining = paths
    archived, = (raw / "B" / "history").glob("*.json")
    assert archived.read_bytes() == original[first]
    assert {path: path.read_bytes() for path in remaining} == {path: original[path] for path in remaining}
    new = json.loads(first.read_bytes())
    assert new["error_category"] == "auth_failed"
    assert new["recollected_after_auth_failure"] is True
    old_run, new_run = log.read_bytes().splitlines(keepends=True)
    assert old_run == original_run
    assert json.loads(new_run) == {
        "queries_sent": 1, "errors": 1, "cost_estimate_usd": "0.002",
        "auth_recollections": [archived.name],
    }
    assert collector.main(["--wording", "B"], raw_v2_dir=raw) == 0
    assert "Queries to send: 30" in capsys.readouterr().out
    provider.assert_called_once()


def test_successful_first_query_continues_without_retrying_final_failures(auth_run, monkeypatch, capsys):
    raw, paths = auth_run
    first, second, *final = paths
    for index, path in enumerate(final):
        if index % 2:
            collector.save_attempt(path, error_category="provider_error", provider_status=40101)
        else:
            collector.save_attempt(path, error_category="timeout")
    final_before = {path: path.read_bytes() for path in final}
    originals = [path.read_bytes() for path in (first, second)]
    payload = {"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"items": []}]}]}
    provider = Mock(return_value=httpx.Response(200, json=payload))
    monkeypatch.setattr(net, "_transport", httpx.MockTransport(provider))
    prompt = Mock(return_value="2")
    monkeypatch.setattr("builtins.input", prompt)

    assert collector.main([*RUN_B, "--max-queries", "2"], raw_v2_dir=raw) == 0
    prompt.assert_called_once_with("Type 2 to confirm the number of paid queries: ")
    assert provider.call_count == 2
    assert "Queries to send: 2" in capsys.readouterr().out
    for path in (first, second):
        saved = json.loads(path.read_bytes())
        assert saved["response"] == payload
        assert saved["recollected_after_auth_failure"] is True
    assert {path: path.read_bytes() for path in final} == final_before
    log = json.loads((raw / "B" / "runs.jsonl").read_bytes())
    assert log["queries_sent"] == 2
    assert [(raw / "B" / "history" / name).read_bytes() for name in log["auth_recollections"]] == originals
    assert collector.main(["--wording", "B"], raw_v2_dir=raw) == 0
    assert "Queries to send: 0" in capsys.readouterr().out
    assert provider.call_count == 2
