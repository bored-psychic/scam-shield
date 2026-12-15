"""Synthetic ZIP and binary-manifest fixtures for Lv3e-1."""
import hashlib
import io
import json
import random
import zipfile

import pytest
from fastapi.testclient import TestClient

from shield.api import main as api
from shield.apps import apk, apk_bundle, dex_strings
from shield.apps.context import INVALID_APP_FIELDS
from shield.contracts import Effect, Level
from test_apk import archive, local_lists, manifest


NOT_APP = 'This file is not an Android app, so the App file check cannot assess it.'
NO_BASE = 'This bundle does not identify its main app file.'
BASE_NOT_CHECKED = 'This bundle does not identify its main app file, so the app itself was not checked.'
DISGUISED = 'The file name imitates a document or image, but the file is an Android app.'
UNEXPECTED = 'The file name does not end in .apk, but the file is an Android app.'
DOC_TYPES = ('pdf', 'jpg', 'jpeg', 'png', 'webp', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'txt', 'mp3', 'mp4')
UNEXPECTED_TYPES = ('zip', 'other', 'none')
APP_TYPES = ('apk', 'xapk', 'apks')


def bundle(*parts, compression=zipfile.ZIP_STORED):
    return archive(xml=False, extras=parts, compression=compression)


def bundle_manifest(name, **extra):
    return json.dumps({'split_apks': [{'id': 'base', 'file': name}], **extra}).encode()


def bundle_fact(report):
    return next(fact for fact in report.details.facts if fact.label == 'App bundle')


def coverage(analysis, part='bundle'):
    return next(row for row in analysis.coverage if row.part == part)


@pytest.mark.parametrize('layout', ['xapk-manifest', 'apks-base', 'base-master', 'bundletool', 'single'])
def test_bundle_selects_base_without_reading_splits(layout, monkeypatch):
    base = archive(manifest(permissions=('READ_SMS',)))
    name, declared = {
        'xapk-manifest': ('synthetic-main.apk', 'xapk'),
        'apks-base': ('base.apk', 'apks'),
        'base-master': ('base-master.apk', 'apks'),
        'bundletool': ('splits/base-master.apk', 'apks'),
        'single': ('single-synthetic.apk', None),
    }[layout]
    splits = [(f'splits/config.{suffix}.apk', b'not decompressed') for suffix in ('arm64', 'en', 'hdpi')]
    extras = [('manifest.json', bundle_manifest(name)), *splits, ('assets/main.obb', b'listed only')]
    if layout == 'single':
        extras = []
    elif layout != 'xapk-manifest':
        # The conventional name beats a valid JSON base reference.
        extras[0] = ('manifest.json', bundle_manifest(splits[0][0]))
    data = bundle((name, base), *extras, compression=zipfile.ZIP_DEFLATED)
    reads = []
    original_read = dex_strings.read_member

    def track_read(raw, info, *args, **kwargs):
        if raw is data:
            reads.append(info.filename)
        return original_read(raw, info, *args, **kwargs)

    monkeypatch.setattr(dex_strings, 'read_member', track_read)
    analysis = apk.analyse_apk(data, declared_type=declared)
    direct = apk.analyse_apk(base, declared_type='apk')
    assert analysis.records == direct.records
    assert analysis.report.level == direct.report.level == Level.SUSPICIOUS
    assert analysis.report.reasons == direct.report.reasons
    fact = bundle_fact(analysis.report)
    assert fact.effect == Effect.NEUTRAL
    if layout == 'xapk-manifest':
        assert fact.value == ('XAPK bundle with 5 parts. The main app was checked; the other 4 parts '
                              '(3 configuration splits, 1 data file) were listed but not checked.')
        assert reads == ['manifest.json', name]
    else:
        assert fact.value.startswith('APKS bundle' if declared == 'apks' else 'Android app bundle')
        assert reads == [name]
    row = coverage(analysis)
    assert row.status == 'complete'
    assert dict(row.counts) == ({'apk_entries': 4, 'configuration_splits': 3, 'data_files': 1} if extras
                               else {'apk_entries': 1, 'configuration_splits': 0, 'data_files': 0})
    assert analysis.report.schema_version == '6'


@pytest.mark.parametrize('declared, doubled, level, reasons', [
    ('xapk', False, Level.CANT_JUDGE, [NO_BASE]),
    ('pdf', False, Level.SUSPICIOUS, [DISGUISED]),
    ('apks', True, Level.SUSPICIOUS, [DISGUISED]),
    ('zip', False, Level.CANT_JUDGE, [BASE_NOT_CHECKED, UNEXPECTED]),
])
def test_bundle_without_base_reports_disguise_and_incomplete_analysis(declared, doubled, level, reasons):
    data = bundle(('first.apk', b'x'), ('config.en.apk', b'y'))
    result = apk.analyse_apk(data, declared_type=declared, double_extension=doubled)
    assert result.report.level == level
    assert result.report.reasons == reasons
    neutral = next(item for item in result.report.evidence if item.id == 'apps.apk_unreadable')
    assert (neutral.title, neutral.effect) == (NO_BASE if declared == 'xapk' else BASE_NOT_CHECKED, Effect.NEUTRAL)
    assert 'The main app was not checked' in bundle_fact(result.report).value
    assert coverage(result).status == 'complete'
    assert coverage(result, 'manifest').status == 'not_assessed'


def test_bundle_apk_entry_cap():
    parts = [('base.apk', archive()), *((f'config.{i}.apk', b'x') for i in range(63))]
    at_limit = apk.analyse_apk(bundle(*parts), declared_type='apks')
    assert coverage(at_limit).status == 'complete'
    assert dict(coverage(at_limit).counts)['apk_entries'] == 64
    too_many = apk.analyse_apk(bundle(*parts, ('one-more.apk', b'x')), declared_type='apks')
    assert too_many.report.level == Level.CANT_JUDGE
    assert too_many.report.reasons == [apk.READ_ERROR]
    assert coverage(too_many).status == 'not_assessed'


def test_neither_nested_bundles_nor_unselected_apks_are_inflated(monkeypatch):
    inner = bundle(('base.apk', archive()))
    outer = bundle(('base.apk', inner), ('config.en.apk', b'x'))
    reads = []
    read = dex_strings.read_member

    def track_read(data, info, *args, **kwargs):
        assert data == outer
        reads.append(info.filename)
        return read(data, info, *args, **kwargs)

    monkeypatch.setattr(dex_strings, 'read_member', track_read)
    report = apk.check_apk(outer, declared_type='xapk')
    assert report.level == Level.CANT_JUDGE and report.reasons == [apk.READ_ERROR]
    assert 'The main app was not checked' in bundle_fact(report).value
    assert reads == ['base.apk']


@pytest.mark.parametrize('invalid', [
    b'{not JSON',
    bundle_manifest('candidate.apk', too_deep=[[[[[[[[0]]]]]]]]),
    bundle_manifest('candidate.apk', padding='x' * (64 * 1024)),
    bundle_manifest('absent.apk'),
    bundle_manifest('assets/directory/too-deep.apk'),
], ids=['malformed', 'depth', 'bytes', 'missing-file', 'outside-candidate-depth'])
def test_invalid_manifest_falls_back_or_cannot_identify_base(invalid):
    parts = (('manifest.json', invalid), ('candidate.apk', archive()), ('assets/directory/too-deep.apk', archive()))
    fallback = apk.analyse_apk(bundle(*parts), declared_type='xapk')
    assert fallback.report.level == Level.NO_WARNING_SIGNS
    assert dict(coverage(fallback).counts)['apk_entries'] == 1
    ambiguous = apk.check_apk(bundle(*parts, ('second.apk', b'x')), declared_type='xapk')
    assert ambiguous.level == Level.CANT_JUDGE and ambiguous.reasons == [NO_BASE]


def test_manifest_size_and_depth_at_limit_are_readable():
    value = bundle_manifest('candidate.apk', at_limit=[[[[[[[r'"[{\\]}]"']]]]]]])
    data = value.ljust(64 * 1024, b' ')
    result = apk.check_apk(bundle(('manifest.json', data), ('candidate.apk', archive()), ('config.en.apk', b'x')))
    assert result.level == Level.NO_WARNING_SIGNS
    assert 'The main app was checked' in bundle_fact(result).value


def test_root_android_manifest_takes_precedence_and_deep_apks_do_not_make_a_bundle():
    direct = archive(extras=[('base.apk', bundle(('base.apk', archive())))])
    assert not any(fact.label == 'App bundle' for fact in apk.check_apk(direct).details.facts)
    too_deep = bundle(('one/two/base.apk', archive()))
    assert apk.check_apk(too_deep).reasons == [NOT_APP]


def test_base_over_ratio_limit_is_refused_before_inflation(monkeypatch):
    data = bundle(('base.apk', b'\0' * (2 * 1024 * 1024)), compression=zipfile.ZIP_DEFLATED)
    monkeypatch.setattr(dex_strings, 'read_member', lambda *a, **kw: pytest.fail('base exceeded the ratio limit'))
    report = apk.check_apk(data, declared_type='apks')
    assert report.level == Level.CANT_JUDGE and report.reasons == [apk.READ_ERROR]


def test_base_over_100_mib_is_refused_before_inflation(monkeypatch):
    out = io.BytesIO()
    block = bytes(1024 * 1024)
    # The initial incompressible block puts the compressed ratio below 200.
    with zipfile.ZipFile(out, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        with z.open('base.apk', 'w') as entry:
            entry.write(random.Random(0).randbytes(640 * 1024))
            for _ in range(100):
                entry.write(block)
        info = z.getinfo('base.apk')
        assert 100 * 1024 * 1024 < info.file_size < info.compress_size * 200
    monkeypatch.setattr(dex_strings, 'read_member', lambda *a, **kw: pytest.fail('base exceeded 100 MiB'))
    report = apk.check_apk(out.getvalue(), declared_type='apks')
    assert report.level == Level.CANT_JUDGE and report.reasons == [apk.READ_ERROR]


def test_corrupt_base_crc_is_unreadable():
    data = bytearray(bundle(('base.apk', archive())))
    data[30 + len('base.apk')] ^= 1
    report = apk.check_apk(bytes(data), declared_type='apks')
    assert report.level == Level.CANT_JUDGE and report.reasons == [apk.READ_ERROR]


@pytest.mark.parametrize('data, reason', [
    (bundle(('notes.txt', b'text')), NOT_APP),
    (bundle(), NOT_APP),
    (b'%PDF synthetic', NOT_APP),
    (b'PK\x03\x04 malformed ZIP', apk.READ_ERROR),
    (archive(b'invalid manifest'), apk.READ_ERROR),
    (b'', apk.READ_ERROR),
], ids=['zip', 'empty-zip', 'non-zip', 'broken-zip', 'broken-apk', 'empty-file'])
def test_content_classification(data, reason):
    report = apk.check_apk(data)
    assert report.level == Level.CANT_JUDGE
    assert report.reasons == [reason]


@pytest.mark.parametrize('declared', APP_TYPES + UNEXPECTED_TYPES + DOC_TYPES)
@pytest.mark.parametrize('doubled', [False, True])
@pytest.mark.parametrize('content', ['apk', 'bundle', 'non-app'])
def test_disguise_matrix(content, declared, doubled):
    base = archive()
    data = {'apk': base, 'bundle': bundle(('base.apk', base)), 'non-app': b'synthetic document'}[content]
    result = apk.analyse_apk(data, declared_type=declared, double_extension=doubled)
    records = {item.id: item for item in result.records}
    if content == 'non-app':
        assert result.report.level == Level.CANT_JUDGE and result.report.reasons == [NOT_APP]
    elif doubled or declared in DOC_TYPES:
        assert result.report.level == Level.SUSPICIOUS
        item = records.pop('apps.disguised_name')
        assert (item.tier, item.title, item.category) == ('suspicious', DISGUISED, 'phishing_impersonation')
        assert result.categories == ('phishing_impersonation',)
        if doubled:
            assert item.detail == ('Names like "invoice.pdf.apk" are a common way to make an app look harmless. '
                                   'This is a warning sign, not proof of harm.')
        elif declared == 'pdf':
            assert item.detail == 'The file was named as a PDF document.'
        else:
            assert item.detail.startswith('The file was named as ')
    elif declared in UNEXPECTED_TYPES:
        assert result.report.level == Level.NO_WARNING_SIGNS
        item = records.pop('apps.unexpected_name')
        assert (item.tier, item.title, item.category) == ('info', UNEXPECTED, None)
    else:
        assert result.report.level == Level.NO_WARNING_SIGNS
    assert records.keys().isdisjoint(('apps.disguised_name', 'apps.unexpected_name'))


@pytest.mark.parametrize('with_base', [False, True])
def test_bundle_hash_consent_looks_up_only_the_outer_file(with_base, monkeypatch):
    base = archive()
    data = bundle(('base.apk', base)) if with_base else bundle(('one.apk', base), ('two.apk', base))
    fingerprints = []

    def lookup(upload):
        fingerprints.append(hashlib.sha256(upload).hexdigest())
        return 'not_found', True

    monkeypatch.setattr(apk.hash_reputation, 'lookup', lookup)
    off = apk.check_apk(data, declared_type='xapk')
    assert not fingerprints and all(f.key != 'hash_reputation' for f in off.details.facts)
    on = apk.check_apk(data, declared_type='xapk', hash_lookup=True)
    assert fingerprints == [hashlib.sha256(data).hexdigest()]
    assert on.level == off.level
    fact = next(f for f in on.details.facts if f.key == 'hash_reputation')
    assert fact.sent == 'Only the file SHA-256; never the file or answers.'
    assert fact.value == 'No hash report found. Static findings still apply.'


def multipart(client, data, fields, name='upload.apk'):
    return client.post('/api/check?kind=apk', files={
        'apk': (name, data, 'application/octet-stream'),
        'metadata': (None, json.dumps(fields)),
    })


@pytest.mark.parametrize('metadata', [{'declared_type': 'pdf'}, {'double_extension': True},
                                     {'declared_type': 'pdf', 'double_extension': False, 'loan_access': 'no'}])
def test_upload_accepts_new_metadata(metadata):
    response = multipart(TestClient(api.app), archive(), metadata)
    assert response.status_code == 200
    report = response.json()
    assert report['schema_version'] == '6' and report['level'] == 'suspicious'
    assert report['evidence'][0]['id'] == 'apps.disguised_name'


@pytest.mark.parametrize('metadata', [
    {'declared_type': 'PDF'}, {'declared_type': 'UNTRUSTED'}, {'declared_type': []}, {'declared_type': 1},
    {'declared_type': None}, {'double_extension': 'true'}, {'double_extension': 1}, {'double_extension': None},
    {'double_extension': []},
])
def test_multipart_rejects_invalid_new_metadata(metadata):
    response = multipart(TestClient(api.app), archive(), metadata)
    assert response.status_code == 422 and response.json() == {'detail': INVALID_APP_FIELDS}


@pytest.mark.parametrize('metadata', [{'declared_type': 'apk'}, {'double_extension': False}])
def test_answers_only_json_rejects_new_metadata(metadata):
    response = TestClient(api.app).post('/api/check', json={
        'kind': 'apk', 'delivery_source': 'unknown', 'context': 'unknown', **metadata,
    })
    assert response.status_code == 422 and response.json() == {'detail': INVALID_APP_FIELDS}


def test_multipart_filename_is_ignored_and_never_echoed(caplog):
    client = TestClient(api.app)
    data = archive()
    reference = multipart(client, data, {'declared_type': 'apk'})
    assert reference.status_code == 200
    for marker in ('SYNTHETIC_PRIVATE.pdf.apk', 'SYNTHETIC_PRIVATE.PDF'):
        other = multipart(client, data, {'declared_type': 'apk'}, name=marker)
        assert other.status_code == 200 and other.json() == reference.json()
        assert marker not in other.text and marker not in caplog.text
