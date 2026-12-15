"""Mock-only reputation checks and synthetic permission-model fusion."""
import hashlib
import json
import pytest
import httpx
from fastapi.testclient import TestClient
from test_apk import archive, ids, local_lists
from test_apk_l1a import xml
from test_apk_lv5a import FULL_NAMES, small_fits, write_bundle
from shield.api import main as api
from shield.apps import apk, hash_reputation as hr, permission_classifier as pc
from shield import config
from shield.core import net
from shield.contracts import Level


@pytest.fixture(autouse=True)
def clear_hash_configuration(monkeypatch):
    for name in ('SHIELD_HASH_LOOKUP_ENABLED', 'SHIELD_HASH_LIVE_APPROVED', 'SHIELD_HASH_API_KEY'):
        monkeypatch.delenv(name, raising=False)
    hr._minute.clear(); hr._daily.clear()
    yield
    net.set_transport(None)
    hr._minute.clear(); hr._daily.clear()


def enabled(monkeypatch):
    monkeypatch.setenv('SHIELD_HASH_LOOKUP_ENABLED', '1')
    monkeypatch.setenv('SHIELD_HASH_LIVE_APPROVED', '1')
    monkeypatch.setenv('SHIELD_HASH_API_KEY', 'synthetic-test-key')


@pytest.mark.parametrize('missing', ['SHIELD_HASH_LOOKUP_ENABLED', 'SHIELD_HASH_LIVE_APPROVED', 'SHIELD_HASH_API_KEY'])
def test_every_server_prerequisite_required(monkeypatch, missing):
    enabled(monkeypatch); monkeypatch.delenv(missing)
    monkeypatch.setattr(net, 'request', lambda *a, **k: pytest.fail('Network request attempted'))
    assert hr.lookup(b'synthetic') == ('unavailable', False)
    r = apk.check_apk(archive(xml()), hash_lookup=True)
    assert r.level == Level.NO_WARNING_SIGNS
    f = next(f for f in r.details.facts if f.key == 'hash_reputation')
    assert f.value == hr.UNAVAILABLE and f.sent is None


@pytest.mark.parametrize('status,stats,expected', [(200, {'malicious': 1}, 'malicious'),
    (200, {'malicious': 0, 'harmless': 4}, 'no_warning'), (404, None, 'not_found'),
    (429, None, 'unavailable'), (500, None, 'unavailable'), (302, None, 'unavailable'),
    (200, {'malicious': True}, 'unavailable'), (200, {'malicious': -1}, 'unavailable')])
def test_hash_only_request_and_failures(monkeypatch, caplog, status, stats, expected):
    enabled(monkeypatch)
    data = archive(xml(permissions=['READ_SMS']))
    digest = hashlib.sha256(data).hexdigest(); requests = []
    def handler(request):
        requests.append(request)
        assert request.method == 'GET' and request.url.host == 'www.virustotal.com'
        assert request.url.path == '/api/v3/files/' + digest and request.url.query == b''
        assert request.content == b'' and request.headers['x-apikey'] == 'synthetic-test-key'
        return httpx.Response(status, json={'data': {'id': digest, 'type': 'file',
            'attributes': {'last_analysis_stats': stats, 'names': ['PRIVATE_FILENAME']}}})
    net.set_transport(httpx.MockTransport(handler))
    r = apk.check_apk(data, hash_lookup=True)
    assert len(requests) == 1
    assert r.level == (Level.LIKELY_SCAM if expected == 'malicious' else Level.SUSPICIOUS)
    assert ('apps.hash_malicious' in ids(r)) == (expected == 'malicious')
    assert 'PRIVATE_FILENAME' not in r.model_dump_json() + caplog.text
    assert 'synthetic-test-key' not in r.model_dump_json() + caplog.text
    assert 'Only the file SHA-256' in next(f.sent for f in r.details.facts if f.key == 'hash_reputation')


def test_opt_in_is_per_file_and_never_for_unreadable(monkeypatch):
    enabled(monkeypatch)
    monkeypatch.setattr(net, 'request', lambda *a, **k: pytest.fail('Network request attempted'))
    assert apk.check_apk(archive(xml())).level == Level.NO_WARNING_SIGNS
    assert apk.check_apk(b'bad', hash_lookup=True) == apk.unreadable(apk.NOT_APP)
    assert apk.check_apk(b'PK\x03\x04bad', hash_lookup=True) == apk.unreadable()


def test_timeout_and_rate_limits_do_not_block_static_analysis(monkeypatch):
    enabled(monkeypatch)
    calls = []
    def timeout(*a, **k):
        calls.append(1); raise net.NetError('timeout')
    monkeypatch.setattr(net, 'request', timeout)
    monkeypatch.setattr(hr.time, 'monotonic', lambda: 100)
    for _ in range(6):
        assert hr.lookup(b'synthetic')[0] == 'unavailable'
    assert len(calls) == 4
    hr._minute.clear(); hr._daily.clear(); hr._daily.extend([99] * 500)
    assert hr.lookup(b'synthetic') == ('unavailable', False) and len(calls) == 4


@pytest.mark.parametrize('url', ['https://example.invalid/api/v3/files/' + 'a' * 64,
    'http://www.virustotal.com/api/v3/files/' + 'a' * 64,
    'https://www.virustotal.com/api/v3/files/' + 'a' * 64 + '?x=1',
    'https://www.virustotal.com/api/v3/files/' + 'a' * 64 + '#fragment',
    'https://www.virustotal.com/api/v3/files/upload', 'https://www.virustotal.com/api/v3/urls'])
def test_hash_network_kind_is_narrow(url):
    assert net.allowed(url, 'apk_hash') is None


def test_hash_transport_refuses_extra_parameters_and_non_get():
    url = 'https://www.virustotal.com/api/v3/files/' + 'a' * 64
    for options in ({'params': {'unexpected': 'synthetic'}}, {'method': 'POST'}):
        with pytest.raises(net.NetError, match='refused'):
            net.request(url, kind='apk_hash', **options)


@pytest.mark.parametrize('value,valid', [(True, True), (False, True), (None, False), ('true', False), (1, False)])
def test_multipart_hash_flag_is_strict_and_json_is_file_only(value, valid):
    client = TestClient(api.app)
    response = client.post('/api/check?kind=apk', files={'apk': ('synthetic.apk', archive(xml())),
        'metadata': (None, json.dumps({'hash_lookup': value}), 'application/json')})
    assert response.status_code == (200 if valid else 422)
    for kind in ('app', 'apk', 'message', 'payment_request'):
        body = {'kind': kind, 'text': 'Example', 'delivery_source': 'play_store', 'context': 'other', 'hash_lookup': value}
        assert client.post('/api/check', json=body).status_code == 422


@pytest.fixture
def v2_bundle(tmp_path, monkeypatch, small_fits):
    base = tmp_path / "permission_model_v2"
    monkeypatch.setattr(config, "APK_MODEL_BASE", base)
    monkeypatch.setattr(config, "APK_MODEL", True)
    return write_bundle(base, "lr", small_fits["lr"])


@pytest.mark.parametrize("state", ["accepted", "absent", "rejected"])
def test_optional_v2_bundle_states(v2_bundle, state):
    _, meta, acceptance = v2_bundle
    if state == "absent":
        meta.unlink()
    elif state == "rejected":
        acceptance.write_text(json.dumps({"passed": False}))
    manifest = apk.read_apk(archive(xml(permissions=[
        name.removeprefix("android.permission.") for name in FULL_NAMES[:5]
    ])))[0]
    result = pc.score(manifest)
    if state == "accepted":
        assert result is True
    else:
        assert result is None


@pytest.mark.parametrize("switch", ["model", "classifier"])
def test_optional_v2_bundle_off_switches(v2_bundle, switch, monkeypatch):
    if switch == "model":
        monkeypatch.setattr(config, "APK_MODEL", False)
    else:
        monkeypatch.setenv("SHIELD_APK_CLASSIFIER", "0")
    manifest = apk.read_apk(archive(xml(permissions=[
        name.removeprefix("android.permission.") for name in FULL_NAMES[:5]
    ])))[0]
    assert pc.score(manifest) is None


@pytest.mark.parametrize('warning', [False, True])
@pytest.mark.parametrize('permissions', [[], ['READ_SMS'], ['READ_SMS', 'READ_CONTACTS', 'CAMERA']])
def test_classifier_only_adds_suspicious_and_never_downgrades(monkeypatch, warning, permissions):
    monkeypatch.setattr(pc, 'score', lambda m: warning)
    r = apk.check_apk(archive(xml(permissions=permissions)))
    assert ('apps.permission_profile' in ids(r)) == warning
    assert r.level == (Level.SUSPICIOUS if warning or permissions else Level.NO_WARNING_SIGNS)
    assert apk.check_apk(b'bad') == apk.unreadable(apk.NOT_APP)
    assert apk.check_apk(b'PK\x03\x04bad') == apk.unreadable()
