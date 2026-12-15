"""W6b B1a: synthetic App cases only; no files or links are analysed."""
import builtins
import contextlib
import io
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
from typing import get_args

# Use the same bundled PSL without attempting a user-cache lock outside the
# sandbox. This must precede imports of url_features / tldextract.
os.environ.setdefault("TLDEXTRACT_CACHE", "")
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src"), str(Path(__file__).resolve().parent)]
import pytest
from fastapi.testclient import TestClient
from shield import apps
from shield.api import main as api
from shield.apps import advice, catalog
from shield.apps.context import AppContext, DeliverySource, FILENAME_CUES, INVALID_APP_FIELDS, INVALID_LOOKUP
from shield.contracts import Report
from test_api import network_gate, without_ms
import w6b_checks as checks


@pytest.fixture(scope="module")
def client():
    with network_gate() as attempts:
        with TestClient(api.app) as c:
            yield c
    assert attempts == []


@pytest.mark.parametrize("query", ["Sample App", "com.example.client", "KYC support reward", "",
                                    "https://play.google.com/store/apps/details?id=com.example.client",
                                    "market://details?id=com.example.client", "https://example.invalid/client.apk"])
def test_lookup_miss(query):
    if not query:
        with pytest.raises(apps.AppInputError):
            apps.lookup(query)
        return
    with network_gate() as attempts:
        r = apps.lookup(query)
    assert attempts == []
    assert r.level.value == "cant_judge" and r.reasons == ["Not in our list yet"]
    assert r.details.facts[0].value == "Not in our list yet"
    assert r.module == "apps" and r.input == "app" and r.details.kind == "app"
    assert r.score is r.risk_score is None
    assert r.children == r.pending == [] and r.link is None
    assert Report.model_validate_json(r.model_dump_json()) == r


@pytest.mark.parametrize("text,kind,value", [
    ("Sample App", "name", "Sample App"), ("com.example.client", "package", "com.example.client"),
    ("https://play.google.com/store/apps/details?id=com.example.client&hl=en", "play_store", "com.example.client"),
    ("http://play.google.com/store/apps/details?id=com.example.client", "play_store", "com.example.client"),
    ("play.google.com/store/apps/details?id=com.example.client", "play_store", "com.example.client"),
    ("market://details?id=com.example.client", "play_store", "com.example.client"),
    ("https://play.google.com.example.invalid/store/apps/details?id=com.example.client", "unrecognised_link", ""),
    ("https://play.google.com/store/apps/details?id=com.example.one&id=com.example.two", "unrecognised_link", ""),
    ("https://example.invalid/file.apk", "unrecognised_link", ""),
])
def test_string_only_query_parser(text, kind, value):
    assert catalog.parse_query(text) == (kind, value)


def test_empty_catalog_and_fail_closed(tmp_path, monkeypatch):
    assert json.loads(catalog.CATALOG_PATH.read_text()) == {"version": 1, "apps": []}
    assert catalog.catalog_available()
    p = tmp_path / "catalog.json"
    monkeypatch.setattr(catalog, "CATALOG_PATH", p)
    for content in (None, "{", '{"version": 1, "apps": [{"name": "Sample"}]}', '{"version": 2, "apps": []}'):
        if content is not None:
            p.write_text(content)
        assert not catalog.catalog_available()
        assert apps.lookup("Sample").reasons == ["Not in our list yet"]
        assert apps.lookup("Sample").level.value == "cant_judge"


@pytest.mark.parametrize("source", get_args(DeliverySource))
@pytest.mark.parametrize("context", get_args(AppContext))
@pytest.mark.parametrize("filename", [None, "WeddingCard2026.apk"])
def test_questionnaire_decision_table(client, source, context, filename):
    # Independent expectation table covers all 126 source/purpose/name cases.
    strong = context in ("invite", "bill", "kyc", "parcel", "reward")
    delivery = source in ("message", "whatsapp", "telegram", "external_link")
    want = "likely_scam" if strong else "suspicious" if delivery or filename else "no_warning_signs"
    payload = {"kind": "apk", "delivery_source": source, "context": context}
    if filename is not None:
        payload["file_name"] = filename
    with network_gate() as attempts:
        response = client.post("/api/check", json=payload)
    assert response.status_code == 200
    r = Report.model_validate(response.json())
    assert r.level.value == want
    assert r.schema_version == "6" and r.module == "apps" and r.details.kind == "app" and r.input == "apk"
    ids = {e.id for e in r.evidence}
    assert ("apps.ap11_context" in ids) == strong
    assert ("apps.delivery" in ids) == delivery
    assert ("apps.ap11_filename" in ids) == bool(filename)
    assert ("apps.source_unknown" in ids) == (source == "unknown")
    assert attempts == []
    assert r.details.note == advice.LIMITATION
    assert r.score is r.risk_score is r.link is None
    assert r.meta.models == {} and r.children == r.pending == []
    assert all(e.quote is e.span is e.sent is None for e in r.evidence)
    if want == "no_warning_signs":
        assert advice.NO_FINDINGS in r.reasons
    if source == "unknown":
        assert advice.UNKNOWN_SOURCE in [e.title for e in r.evidence]
    assert filename is None or filename not in r.model_dump_json()


@pytest.mark.parametrize("filename,warning", [
    ("Kirana Billing.apk", False), ("Cardiology.apk", False), ("rewarding.apk", False),
    ("discard.apk", False), ("normal.apk", False), ("normal.kyc", False),
    ("Wedding Card.apk", True), ("RTO_Challan_2026.apk", True), ("bankKycUpdate.apk", True),
    ("KYCUpdate.apk", True), ("KYC2026.apk", True), ("2026refund.apk", True),
    ("/wedding/normal.apk", False), ("C:\\wedding\\normal.apk", False),
    ("weddingcard.apk", False), ("cardiologyBill.apk", True),
    ("ébill.apk", False), ("billé.apk", False), ("éBill.apk", True), ("bill१.apk", True),
])
def test_filename_boundaries(filename, warning):
    r = apps.questionnaire("website", "other", filename)
    assert (r.level.value == "suspicious") == warning
    assert sum(e.id == "apps.ap11_filename" for e in r.evidence) == int(warning)


@pytest.mark.parametrize("cue", sorted(FILENAME_CUES))
def test_every_filename_cue(cue):
    assert apps.questionnaire("unknown", "other", cue + ".apk").level.value == "suspicious"


@pytest.mark.parametrize("payload", [
    {"kind": "apk"}, {"kind": "apk", "text": "Wedding.apk"},
    {"kind": "apk", "delivery_source": "website"}, {"kind": "apk", "context": "other"},
    {"kind": "apk", "delivery_source": None, "context": "other"},
    {"kind": "apk", "delivery_source": "website", "context": ""},
    {"kind": "apk", "delivery_source": "MARKER", "context": "other"},
    {"kind": "apk", "delivery_source": [], "context": {}},
    {"kind": "apk", "delivery_source": "website", "context": "other", "file_name": 42},
    {"kind": "apk", "delivery_source": "website", "context": "other", "file_name": None},
    {"kind": "apk", "delivery_source": "website", "context": "other", "file_name": "X" * 256},
    {"kind": "apk", "delivery_source": "website", "context": "other", "text": "X" * 256},
    {"kind": "apk", "delivery_source": "website", "context": "other", "text": None},
    {"kind": "apk", "delivery_source": "website", "context": "other", "text": "a", "file_name": "b"},
    {"kind": "apk", "delivery_source": "website", "context": "other", "bytes": "MARKER"},
    {"kind": "app", "text": "Sample", "file_name": "MARKER"},
    {"kind": "app", "text": ["MARKER"]},
    {"kind": "message", "text": "Example text", "context": "other"},
    {"kind": "link", "text": "https://example.invalid/", "delivery_source": "website"},
    {"kind": "auto", "text": "Example text", "file_name": None},
    {"kind": "qr", "context": "other"},
])
def test_fixed_validation(client, payload):
    response = client.post("/api/check", json=payload)
    assert (response.status_code, response.json()) == (422, {"detail": INVALID_APP_FIELDS})


@pytest.mark.parametrize("text", [None, "", " \n ", "a" * 513])
def test_lookup_bounds(client, text):
    r = client.post("/api/check", json={"kind": "app", "text": text})
    assert (r.status_code, r.json()) == (422, {"detail": INVALID_LOOKUP})


def test_bounds_and_legacy_alias(client):
    for field in ("text", "file_name"):
        r = client.post("/api/check", json={"kind": "apk", "delivery_source": "website", "context": "other", field: "a" * 255})
        assert r.status_code == 200 and r.json()["level"] == "no_warning_signs"
    base = {"kind": "apk", "delivery_source": "website", "context": "other"}
    results = [client.post("/api/check", json={**base, **fields}) for fields in (
        {"text": "Wedding.apk"}, {"file_name": "Wedding.apk"}, {"text": "Wedding.apk", "file_name": "Wedding.apk"})]
    assert all(r.status_code == 200 for r in results)
    assert all(without_ms(r.json()) == without_ms(results[0].json()) for r in results)
    assert client.post("/api/check", json={"kind": "app", "text": "a" * 512}).status_code == 200


def test_no_logging_network_parser_or_positive_claims(client, monkeypatch, caplog):
    marker = "ZQXJPRIVATEAPPMARKER"
    real_import = builtins.__import__
    imports = []
    def guarded(name, *args, **kwargs):
        if name.split(".")[0] in ("androguard", "apkInspector", "zxingcpp") or name.startswith("shield.apps.worker"):
            imports.append(name)
            raise AssertionError("Parser import attempted")
        return real_import(name, *args, **kwargs)
    monkeypatch.setattr(builtins, "__import__", guarded)
    buf = io.StringIO()
    caplog.set_level(logging.DEBUG)
    with network_gate() as attempts, contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        responses = [client.post("/api/check", json=p) for p in (
            {"kind": "app", "text": "https://example.invalid/" + marker, "live": True, "expand": ["https://example.invalid/" + marker]},
            {"kind": "apk", "delivery_source": "message", "context": "other", "file_name": marker + ".apk", "live": True},
            {"kind": "apk", "delivery_source": marker, "context": "other"},
            {"kind": "apk", "text": marker},
        )]
        def boom(*args, **kwargs):
            raise ValueError(marker)
        monkeypatch.setattr(api.apps, "questionnaire", boom)
        responses.append(client.post("/api/check", json={"kind": "apk", "delivery_source": "website", "context": "other", "file_name": marker}))
        monkeypatch.setattr(api.apps, "lookup", boom)
        responses.append(client.post("/api/check", json={"kind": "app", "text": marker}))
    assert [r.status_code for r in responses] == [200, 200, 422, 422, 500, 500]
    assert attempts == imports == []
    assert marker not in buf.getvalue() + caplog.text
    for response in responses:
        assert marker not in response.text
    for r in responses[:2]:
        content = r.text.lower()
        assert "no file was analysed" in content
        assert not any(phrase in content for phrase in ("safe", "verified official", "ask someone first", "chakshu", "can read", "signed with"))


def test_legacy_absent_fields_and_explicit_null(client):
    # Existing requests must retain their complete API result, except timing.
    for kind, text in (("message", "Your appointment is tomorrow at noon."), ("link", "https://example.com/")):
        original = client.post("/api/analyse", json={"text": text})
        checked = client.post("/api/check", json={"kind": kind, "text": text})
        assert original.status_code == checked.status_code == 200
        assert without_ms(original.json()) == without_ms(checked.json())


def test_application_import_and_startup_without_parser():
    script = '''
import builtins, os, sys
os.environ.setdefault("TLDEXTRACT_CACHE", "")
sys.path[:0] = ["src", "tests"]
original = builtins.__import__
def guarded(name, *a, **k):
    if name.split(".")[0] in ("androguard", "apkInspector", "zxingcpp") or name.startswith("shield.apps.worker"):
        raise RuntimeError("Disallowed parser import")
    return original(name, *a, **k)
builtins.__import__ = guarded
try:
    from shield.api.main import app
    from fastapi.testclient import TestClient
    from test_api import network_gate
    with network_gate() as attempts:
        with TestClient(app) as c:
            assert c.post("/api/check", json={"kind":"app","text":"Sample"}).status_code == 200
            assert c.post("/api/check", json={"kind":"apk","delivery_source":"unknown","context":"other"}).status_code == 200
    assert not attempts
except BaseException as e:
    print(type(e).__name__)
    sys.exit(1)
'''
    result = subprocess.run([sys.executable, "-c", script], cwd=checks.ROOT,
                            env=dict(os.environ), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert result.returncode == 0, "Guarded application startup failed"


@pytest.mark.parametrize("source,context,filename", [(None, "other", None), ("website", None, None),
                                                     ("invalid", "other", None), ("website", "other", "a" * 256)])
def test_direct_engine_rejects_invalid_answers(source, context, filename):
    with pytest.raises(apps.AppInputError):
        apps.questionnaire(source, context, filename)


def test_full_output_comparator_keeps_schema_input_details_and_quotes():
    item = {"schema_version": "6", "input": "message", "details": None, "meta": {"ms": 4.2},
            "quote": "updated 2 h ago", "link": {"facts": [{"source": "Feed updated 2 h ago"}]}}
    normalized, n = checks.normalize(item)
    assert normalized["schema_version"] == "6" and normalized["input"] == "message"
    assert "details" in normalized and normalized["details"] is None
    assert normalized["quote"] == "updated 2 h ago"
    assert n == {"timing": 1, "freshness": 1}
    for field, value in (("schema_version", "5"), ("input", "link"), ("details", {"kind": "app"})):
        assert checks.normalize({**item, field: value})[0] != normalized


@pytest.mark.parametrize("content", [None, "# Missing acceptance", '```json\n{"status":"BLOCKED"}\n```',
                                    '```json\n{"acceptance":"W6b-B1a-v1","status":"READY","schema":"6","complete":false}\n```'])
def test_gate_rejects_missing_blocked_incomplete(tmp_path, content):
    p = tmp_path / "report.md"
    if content is not None:
        p.write_text(content)
    with pytest.raises((ValueError, KeyError, FileNotFoundError)):
        checks.gate(p)


def test_gate_rejects_stale_fingerprints(tmp_path):
    p = tmp_path / "report.md"
    p.write_text('```json\n' + json.dumps({"acceptance": "W6b-B1a-v1", "status": "READY", "schema": "6",
                                          "complete": True, "fingerprints": {}}) + '\n```')
    with pytest.raises(ValueError):
        checks.gate(p)


@pytest.mark.parametrize("change", [None, "schema_version", "input", "details", "missing"])
def test_executed_comparator_rejects_changes_and_missing_records(tmp_path, monkeypatch, change):
    # Tiny synthetic records exercise the real comparator; never refresh real references.
    monkeypatch.setattr(checks, "EXPECTED", 1)
    monkeypatch.setattr(checks, "HEADS", ("muril",))
    for phase in ("before", "after"):
        report = {"schema_version": "6", "input": "message", "details": None}
        if phase == "after" and change not in (None, "missing"):
            report[change] = "changed"
        record = {"set": "synthetic", "id": "one", "router": "{}", "report": json.dumps(report)}
        path = tmp_path / f"{phase}_muril.jsonl"
        path.write_text("" if phase == "after" and change == "missing" else json.dumps(record) + "\n")
        checks.write_new(tmp_path / f"{phase}_muril.meta.json", {
            "head": "muril", "phase": phase, "count": 1, "identity": {"coverage": {"synthetic": 1}},
            "record_sha256": checks.sha(path), "order_sha256": "synthetic"})
    if change is None:
        result = checks.compare(tmp_path)
        assert result["heads"]["muril"]["count"] == 1
    else:
        with pytest.raises(ValueError):
            checks.compare(tmp_path)


RBI_LISTED = "Recognised: listed in RBI's directory of lending apps deployed by regulated entities."
RBI_MISSING = ("Not found in the supplied RBI copy. RBI's directory lists digital lending apps only; an unlisted loan app is a major warning sign."   # D38; was "... This is not proof of a problem."
               )


@pytest.mark.parametrize("query,matched", [
    ("Example Lender", True), ("  ＥＸＡＭＰＬＥ lender  ", True),
    ("Example-Lender", True), ("org.example.lender", True),
    ("market://details?id=org.example.lender", True),
    ("Example Lenders", False), ("Example", False),
    ("org.example.lenders", False), ("ORG.EXAMPLE.LENDER", False),
    ("https://example.invalid/ExampleLender", False), ("!!!", False),
])
def test_rbi_name_lookup_exact(client, tmp_path, monkeypatch, query, matched):
    from shield.apps import apk
    path = tmp_path / "rbi.json"
    path.write_text(json.dumps({"version": 1, "apps": [
        {"package": "org.example.lender", "label": "Example Lender"},
        {"package": "org.example.punctuation", "label": "!!!"}]}))
    monkeypatch.setattr(apk, "RBI_PATH", path)
    with network_gate() as attempts:
        response = client.post("/api/check", json={"kind": "app", "text": query})
    assert response.status_code == 200 and attempts == []
    report = Report.model_validate(response.json())
    package_match = matched and catalog.parse_query(query).kind in ("package", "play_store")
    assert report.level.value == ("no_warning_signs" if package_match else "cant_judge")
    assert report.schema_version == "6"
    if matched and not package_match:
        assert advice.RBI_PUBLISHER in report.advice
        assert advice.RBI_PACKAGE_HINT in report.advice
    assert report.score is report.risk_score is None
    fact = next(f for f in report.details.facts if f.key == "rbi")
    assert fact.value == (RBI_LISTED if matched else RBI_MISSING)
    assert fact.effect.value == "neutral" and fact.status == "ok"
    assert report.reasons == (["No warning signs found"] if package_match else [advice.MISS])
    assert "Empty local catalog v1" not in response.text
    assert "This app is not in the list held on this device" in response.text
    assert not any(word in response.text.lower() for word in ("safe", "genuine", "approved"))


@pytest.mark.parametrize("state", ["absent", "malformed", "oversized", "too_many", "duplicate", "bad_row", "version", "empty"])
def test_rbi_name_lookup_list_validation(tmp_path, monkeypatch, state):
    from shield.apps import apk
    path = tmp_path / "rbi.json"
    row = {"package": "org.example.lender", "label": "Example Lender"}
    content = {
        "malformed": "{", "oversized": " " * (1024 * 1024 + 1),
        "too_many": json.dumps({"version": 1, "apps": [row] * 5001}),
        "duplicate": json.dumps({"version": 1, "apps": [row, row]}),
        "bad_row": json.dumps({"version": 1, "apps": [row, {"label": "Broken"}]}),
        "version": json.dumps({"version": 2, "apps": [row]}),
        "empty": json.dumps({"version": 1, "apps": []}),
    }.get(state)
    if content is not None:
        path.write_text(content)
    monkeypatch.setattr(apk, "RBI_PATH", path)
    with network_gate() as attempts:
        report = apps.lookup("Example Lender")
    assert attempts == [] and report.level.value == "cant_judge"
    fact = next(f for f in report.details.facts if f.key == "rbi")
    assert fact.value == (RBI_MISSING if state == "empty" else "RBI list not checked")
    assert fact.status == ("ok" if state == "empty" else "skipped")
    assert fact.effect.value == "neutral"


def test_lookup_frontend_fixtures_match_engine(tmp_path, monkeypatch):
    from shield.apps import apk
    path = tmp_path / "rbi.json"
    monkeypatch.setattr(apk, "RBI_PATH", path)
    fixtures = json.loads((checks.ROOT / "frontend/src/lib/__fixtures__/apps.json").read_text())
    for fixture in fixtures:
        if fixture["request"]["kind"] != "app":
            continue
        if fixture["label"] != "miss":
            # D38: the same synthetic copy as frontend/scripts/dump_apps_fixture.py, with the export's names (here the one listed app)
            path.write_text(json.dumps({"version": 1, "apps": [
                {"package": "org.example.lender", "label": "Example Lender"}], "names": ["Example Lender"]}))
        if fixture["label"] == "rbi-dated":
            path.with_suffix(".meta.json").write_text(json.dumps({"built_utc": "2026-11-07T12:00:00+00:00"}))
        assert apps.lookup(fixture["request"]["text"]).model_dump(mode="json") == fixture["report"]


def test_package_input_never_falls_back_to_label(tmp_path, monkeypatch):
    from shield.apps import apk
    path = tmp_path / "rbi.json"
    path.write_text(json.dumps({"version": 1, "apps": [
        {"package": "org.example.other", "label": "org.example.lender"}]}))
    monkeypatch.setattr(apk, "RBI_PATH", path)
    report = apps.lookup("org.example.lender")
    assert report.level.value == "cant_judge"
    assert next(f for f in report.details.facts if f.key == "rbi").value == RBI_MISSING
