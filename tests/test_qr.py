"""Synthetic in-memory QR fixtures only; no payment URLs are contacted."""
import io
import os
import socket
import subprocess

import numpy as np
from PIL import Image
import pytest
import zxingcpp
from fastapi.testclient import TestClient
from shield.contracts import Report
from shield.qr.payload import payment, payload_kind
from shield.qr.reader import read_qr, QrError
from shield.transactions import check_text

URI = 'upi://pay?pa=sample@ybl&pn=Example%20Store'

def picture(text=URI, fmt='PNG', rotation=0):
    code = zxingcpp.create_barcode(text, zxingcpp.BarcodeFormat.QRCode)
    image = Image.fromarray(np.asarray(zxingcpp.write_barcode_to_image(code, scale=7)))
    image = image.rotate(rotation, expand=True)
    out = io.BytesIO(); image.save(out, format=fmt)
    return out.getvalue()


def facts(report):
    return {f.key: f.value for f in report.details.facts}

@pytest.mark.parametrize('suffix,amount', [('', 'No amount specified'), ('&am=500&cu=INR&tr=order123&tn=Order', '₹500')])
def test_payment(suffix, amount):
    report = payment(URI + suffix)
    assert report.level == 'cant_judge'
    assert facts(report)['amount'] == amount
    assert facts(report)['qr_name'] == 'Example Store'
    assert facts(report)['identity'] == 'Not verified'
    assert 'Cannot determine' in facts(report)['bank']
    assert check_text(URI + suffix).model_dump() == report.model_dump()
    Report.model_validate(report.model_dump())


def test_amount_is_not_masked_as_a_phone_number():
    report = payment('upi://pay?pa=9000000000@ybl&pn=Example&am=12345678.90')
    assert facts(report)['amount'] == '₹12345678.90'
    assert facts(report)['upi_id'] == '[masked number]@ybl'
    assert '9000000000' not in report.model_dump_json()

@pytest.mark.parametrize('uri', [URI+'&pa=other@ybl', URI+'&am=-1', URI+'&am=NaN', URI+'&am=0', URI+'&am=1.234',
    URI+'&cu=USD', URI+'&pn=Other', URI+'&tn=%ZZ', URI+'&tn=%FF', URI+'&tn=%00', 'upi://pay?pn=Shop',
    'upi://pay?pa=bad', URI+'#fragment', URI+'&am=', URI+'&AM=20&am=5'])
def test_malformed(uri):
    report = payment(uri)
    # Unknown case-variant keys must never shadow a supported field.
    if '&AM=' in uri:
        assert facts(report)['amount'] == '₹5'
        assert 'additional' in facts(report)
    else:
        assert report.details is None and report.level == 'cant_judge'

@pytest.mark.parametrize('fmt,rotation', [('PNG', 0), ('JPEG', 90), ('WEBP', 180)])
def test_decoder(fmt, rotation):
    assert read_qr(picture(fmt=fmt, rotation=rotation)) == {'payloads': [URI], 'partial': False}


def test_multiple_and_coverage():
    image = Image.new('RGB', (1200, 1200), 'white')
    for i in range(9):
        tile = Image.open(io.BytesIO(picture(URI + '&tr=' + str(i)))).convert('RGB')
        image.paste(tile, ((i % 3)*400, (i // 3)*400))
    out = io.BytesIO(); image.save(out, format='PNG')
    result = read_qr(out.getvalue())
    assert len(result['payloads']) == 8 and result['partial']

@pytest.mark.parametrize('value,kind', [('https://example.invalid/test','website'), (URI,'upi'), ('WIFI:S:Private;P:secret;;','unsupported'), ('000201abc','unsupported'), ('javascript:alert(1)','unsupported'), ('https://[broken','unsupported'), ('https://example.invalid:bad','unsupported'), ('https://example.invalid:0','unsupported')])
def test_kind(value, kind):
    assert payload_kind(value) == kind


def test_bad_images_and_size():
    for data, code in [(b'not an image', 'unreadable'), (b'x'*(8*1024*1024+1), 'size')]:
        with pytest.raises(QrError) as exc: read_qr(data)
        assert exc.value.code == code
    image = Image.new('1', (4000, 3001)); out = io.BytesIO(); image.save(out, format='PNG')
    with pytest.raises(QrError, match='12 megapixels'): read_qr(out.getvalue())
    out = io.BytesIO(); Image.new('RGB', (100,100)).save(out, format='PNG')
    assert read_qr(out.getvalue())['payloads'] == []


def test_worker_timeout_and_memory(monkeypatch):
    import shield.qr.reader as reader
    monkeypatch.setattr(reader, 'DEADLINE', 0)
    with pytest.raises(QrError) as exc: read_qr(picture())
    assert exc.value.code == 'timeout'
    monkeypatch.setattr(reader, 'DEADLINE', 3)
    monkeypatch.setattr(reader, 'MAX_RSS_KIB', 1)
    with pytest.raises(QrError) as exc: read_qr(picture())
    assert exc.value.code == 'memory'


def test_memory_check_never_starts_ps(monkeypatch):
    """A sandboxed run (tests/golden/run.py) is refused /bin/ps; the decoder's memory is read in-process, so the decode must not depend on it."""
    import shield.qr.reader as reader
    real_run = subprocess.run
    def refuse_ps(command, *args, **kwargs):
        if 'ps' in str(command[0]).rsplit('/', 1)[-1]:
            raise PermissionError(1, 'Operation not permitted', command[0])
        return real_run(command, *args, **kwargs)
    monkeypatch.setattr(reader.subprocess, 'run', refuse_ps)
    assert read_qr(picture(URI))['payloads'] == [URI]
    assert reader._rss_kib(os.getpid()) > 0   # the in-process reader works for a live process on this platform


def test_api_offline_and_no_logs(monkeypatch, caplog, capsys):
    from shield.api.main import app
    from shield.messages.text_head import load_text_model
    from shield.links.lexical import load_url_model
    monkeypatch.setattr(app.state, "text_model", load_text_model(), raising=False)
    monkeypatch.setattr(app.state, "url_model", load_url_model(), raising=False)
    attempts = []
    def blocked(*a, **k):
        attempts.append(True)
        raise AssertionError('Unexpected network')
    monkeypatch.setattr(socket, 'create_connection', blocked)
    monkeypatch.setattr(socket.socket, 'connect', blocked)
    monkeypatch.setattr(socket, 'getaddrinfo', blocked)
    client = TestClient(app)
    for payload in [URI, 'https://example.invalid/secret-marker', 'WIFI:S:private-marker;P:password;;']:
        response = client.post('/api/qr', files={'image': ('image.png', picture(payload), 'image/png')})
        assert response.status_code == 200, response.text
        value = response.json()
        assert value['coverage'] == 'complete'
        Report.model_validate(value['codes'][0]['report'])
        if payload.startswith('WIFI'):
            assert 'password' not in response.text
    assert not attempts
    assert 'secret-marker' not in caplog.text + str(capsys.readouterr())
    assert client.post('/api/qr', files={'wrong': ('x', picture())}).status_code == 422
    assert client.post('/api/qr', files=[('image', ('a', picture())), ('image', ('b', picture()))]).status_code == 422
    assert client.post('/api/qr', files={'image': ('x', b'bad')}).status_code == 422


def test_one_website_failure_does_not_discard_other_codes(monkeypatch):
    import shield.api.main as api
    import shield.qr.reader as reader
    from fastapi import HTTPException
    monkeypatch.setattr(reader, 'read_qr', lambda _: {
        'payloads': ['https://example.invalid/private-marker', URI], 'partial': False})
    def failed(*args):
        raise HTTPException(500, 'private-marker')
    monkeypatch.setattr(api, '_run', failed)
    response = TestClient(api.app).post('/api/qr', files={'image': ('image.png', b'image')})
    assert response.status_code == 200
    assert 'private-marker' not in response.text
    first, second = response.json()['codes']
    assert first['report']['reasons'] == ['The website link could not be assessed offline.']
    assert facts(Report.model_validate(second['report']))['qr_name'] == 'Example Store'


def test_worker_no_file_write_or_network():
    # Audit Python-level effects of the real decoder, in a subprocess. Native
    # library internals are not claimed to be OS-sandboxed by these hooks.
    import subprocess, sys
    script = '''
import sys, socket
from shield.qr.worker import decode
import PIL.Image, PIL.ImageOps, zxingcpp
PIL.Image.init()
def audit(event,args):
    if event.startswith('socket.'):
        raise RuntimeError('network')
    if event == 'open' and ((isinstance(args[1], str) and any(c in args[1] for c in 'wax+')) or args[2] & 3):
        raise RuntimeError('write')
sys.addaudithook(audit)
result=decode(sys.stdin.buffer.read())
assert result['payloads']
'''
    subprocess.run([sys.executable, '-B', '-c', script], input=picture(), check=True, capture_output=True)
