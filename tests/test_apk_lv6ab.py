"""Public and private APK reporting agree when both Level 6 slices are present."""
import json

from fastapi.testclient import TestClient
import pytest

from fixtures_apk_india import LISTED, sample
from fixtures_apk_lv6a import SBI, SBI_PACKAGE, seed_brands
from shield.api import apk_research as api
from shield.apps import apk, apk_research as research, catalog
from test_apk import save_list
from test_api import network_gate


@pytest.mark.parametrize(("package", "level"), [
    (SBI_PACKAGE, "no_warning_signs"),
    ("in.example.outside", "likely_scam"),
])
def test_brand_result_survives_private_worker_and_stays_redacted(tmp_path, monkeypatch, package, level):
    monkeypatch.setenv(research.FLAG, "1")
    monkeypatch.delenv(research.HOLDOUT, raising=False)
    monkeypatch.setenv("SHIELD_HASH_LOOKUP_ENABLED", "0")
    monkeypatch.setattr(apk, "RBI_PATH", tmp_path / "rbi.json")
    monkeypatch.setattr(catalog, "CATALOG_PATH", tmp_path / "catalog.json")
    seed_brands(monkeypatch, tmp_path, [SBI])
    save_list(apk.RBI_PATH, [LISTED])
    synthetic_label = "SBI Synthetic Control Q7"
    payload = sample(synthetic_label, package).data

    capability = object()
    with network_gate() as attempts, TestClient(api.in_process(api.create_app(tmp_path.resolve(), capability),
                                                               capability)) as client:
        public = apk.check_apk(payload)
        response = client.post(api.ROUTE, files={"apk": ("synthetic.apk", payload, "application/octet-stream")})
    assert attempts == []
    assert response.status_code == 200
    reply = response.json()
    assert reply["status"] == "saved" and reply["level"] == public.level.value == level
    record_path = tmp_path / ".apk-research" / ("apk-" + reply["analysis_id"] + ".json")
    raw = record_path.read_bytes()
    record = research.Record.model_validate(json.loads(raw))
    assert [row.id for row in record.evidence] == [row.id for row in public.evidence]
    brand = [row for row in record.evidence if row.id == "apps.brand_package_mismatch"]
    if level == "likely_scam":
        finding, = brand
        assert finding.source == "brand_reference" and finding.tier == "likely"
        assert record.ranked_reason_ids[0] == finding.id
    else:
        assert not brand
    assert synthetic_label.encode() not in raw and package.encode() not in raw
