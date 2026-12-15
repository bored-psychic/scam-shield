"""Offline Lv1a regressions using synthetic archives."""
import struct

import pytest

from shield.apps import apk
from test_apk import ids, local_lists, save_list
from test_apk_l1b import sample
from test_apk_l2b import report
from test_gambling_content import facts, resources, result


@pytest.mark.parametrize('label,package,loan', [
    ('Blender', 'com.example.blender', False),
    ('GoCredit', 'com.example.gocredit', True),
    ('Example', 'com.example.loan', True),
])
def test_whole_word_loan(label, package, loan, local_lists):
    r = apk.check_apk(sample(label, package, ['READ_CONTACTS', 'READ_SMS', 'CAMERA']))
    profile = next(e for e in r.evidence if e.id == 'apps.loan_profile')
    assert ('Loan-related wording adds concern.' in profile.detail) == loan


def test_cashkaro_documents_current_behaviour(local_lists):
    # This documents current behaviour for camel-case rewards brands.
    assert 'apps.loan_disguised' not in ids(apk.check_apk(sample('CashKaro')))


@pytest.mark.parametrize('label,package,mismatch,category', [
    ('Ruby Rummy', 'com.example.client', True, 'gambling'),
    ('Ruby Credit', 'com.example.client', True, None),
    ('Ruby Notes', 'com.example.client', True, None),
    ('StonePay', 'com.example.stonepay', False, None),
    ('Rummy Book', 'com.example.client', True, None),
    ('Rummy Rules', 'com.example.client', True, None),
    ('Rummy Tutorial', 'com.example.client', True, None),
    ((1, 0x7f010000), 'com.example.client', False, None),
])
def test_label_identity(label, package, mismatch, category, local_lists):
    r = apk.check_apk(sample(label, package))
    assert ('apps.label_package_mismatch' in ids(r)) == mismatch
    assert ('apps.loan_disguised' in ids(r)) == (category == 'loan')
    assert ('apps.gambling_disguised' in ids(r)) == (category == 'gambling')
    assert ('apps.gambling_name_weak' in ids(r)) == (category == 'gambling')
    assert r.level.value == ('suspicious' if category else 'no_warning_signs')


def test_disguised_rummy_reason_with_code_clues(local_lists):
    r = report(strings=['DexClassLoader', '/system/bin/sh'], permissions=['SYSTEM_ALERT_WINDOW'], label='Ruby Rummy')
    assert {'apps.overlay', 'apps.dex_loading', 'apps.dex_shell', 'apps.gambling_name_weak'} <= set(ids(r))
    assert next(e.title for e in r.evidence if e.id == 'apps.gambling_disguised') in r.reasons
    assert r.level.value == 'suspicious'


@pytest.mark.parametrize('damage', [None, 'offset', 'truncated', 'count'])
def test_late_resource_table(damage, local_lists):
    raw = bytearray(resources('Ruby Rummy'))
    typ = raw.index(struct.pack('<HH', 0x201, 24))
    if damage == 'offset':
        struct.pack_into('<I', raw, typ + 24, len(raw))
    elif damage == 'truncated':
        raw.pop()
    elif damage == 'count':
        struct.pack_into('<I', raw, typ + 12, 65537)
    extras = [(f'assets/{n}.txt', b'') for n in range(64)]
    r = result(extra=[*extras, ('resources.arsc', bytes(raw))], label=(1, 0x7f010000))
    assert facts(r)['label'] == ('Not readable' if damage else 'Ruby Rummy')
    assert ('Partial' in facts(r)['gambling_coverage']) == bool(damage)
    assert ('apps.gambling_disguised' in ids(r)) == (damage is None)


@pytest.mark.parametrize('label,package', [
    ('Ruby Rummy', 'com.ruby.client'),
    ('Example Client', 'com.example.rummy'),
])
def test_weak_rummy_name_alone_is_informational(label, package, local_lists):
    r = apk.check_apk(sample(label, package))
    clue = next(e for e in r.evidence if e.id == 'apps.gambling_name_weak')
    assert clue.effect.value == 'neutral' and clue.title in r.reasons
    assert r.level.value == 'no_warning_signs'


@pytest.mark.parametrize('word', [
    'loan', 'loans', 'cash', 'credit', 'credits', 'rupee', 'rupees',
    'lend', 'lender', 'lenders', 'lending', 'udhaar', 'karz',
])
@pytest.mark.parametrize('pattern,expected', [
    ('{}', True), ('Go{}', True), ('x{}', False), ('{}ware', False),
])
@pytest.mark.parametrize('location', ['literal', 'resource', 'package'])
def test_lending_vocabulary_boundaries(word, pattern, expected, location, local_lists):
    term = pattern.format(word.title() if pattern == 'Go{}' else word)
    if location == 'resource':
        r = result(extra=[('resources.arsc', resources(term))], label=(1, 0x7f010000))
        assert facts(r)['label'] == term
    elif location == 'package':
        # The label shares the example segment and has no lending wording.
        save_list(apk.RBI_PATH, [])
        r = apk.check_apk(sample('Example', 'org.example.' + term))
        assert ('apps.rbi_unlisted' in ids(r)) == expected
        return
    else:
        r = apk.check_apk(sample(term, 'org.example.client'))
    assert ('apps.loan_disguised' in ids(r)) == (expected and word not in {'cash', 'credit', 'credits', 'rupee', 'rupees'})


@pytest.mark.parametrize('label,disguised', [
    ('Cash Ledger', False), ('Credit Card Manager', False), ('Cashback Wallet', False),
    ('Rupee Converter', False), ('Quick Loan', True), ('Easy Lending', True), ('Udhaar Khata', True),
])
def test_core_lending_mismatch(label, disguised, local_lists):
    r = apk.check_apk(sample(label))
    assert ('apps.loan_disguised' in ids(r)) == disguised
    assert r.level.value == ('suspicious' if disguised else 'no_warning_signs')


CONTENT_IDS = {'apps.gambling_content', 'apps.gambling_content_partial', 'apps.gambling_code_strings'}


@pytest.mark.parametrize('extra,strings,expected,assessment', [
    ([('assets/a.json', b'place bet'), ('assets/b.json', b'minimum deposit')],
     ['DexClassLoader', '/system/bin/sh'], 'gambling_content', 'Possible gambling clues'),
    ([('assets/a.json', b'place bet minimum deposit')], [], 'gambling_content', 'Strong gambling clues'),
    ([('resources.arsc', resources('minimum deposit')), ('assets/a.json', b'place bet')],
     [], 'gambling_content', 'Possible gambling clues'),
    ([('assets/a.json', b'place bet')], [], 'gambling_content_partial', 'Possible gambling clues'),
    ([('assets/a.json', b'place bet')], ['minimum deposit'], 'gambling_content_partial', 'Possible gambling clues'),
    ([], ['place bet', 'minimum deposit'], 'gambling_code_strings', 'Possible gambling clues'),
    ([('assets/a.json', b'minimum deposit')], ['place bet'], 'gambling_code_strings', 'Possible gambling clues'),
], ids=['separate-files', 'same-window', 'resource-money', 'betting-only', 'dex-money', 'dex-only', 'dex-betting'])
def test_content_sources(extra, strings, expected, assessment, local_lists):
    r = result(extra=extra, strings=strings)
    assert CONTENT_IDS.intersection(ids(r)) == {'apps.' + expected}
    evidence = next(e for e in r.evidence if e.id in CONTENT_IDS)
    suspicious = expected == 'gambling_content'
    assert evidence.source == 'Supported APK content'
    assert evidence.effect.value == ('caution' if suspicious else 'neutral')
    assert r.level.value == ('suspicious' if suspicious else 'no_warning_signs')
    if suspicious:
        assert evidence.title == r.reasons[0]
    assert facts(r)['gambling_assessment'] == assessment


@pytest.mark.parametrize('text', [b'responsible gambling', b'news article', b'free chips'])
def test_excluded_content(text, local_lists):
    r = result(extra=[('assets/a.txt', text + b' place bet minimum deposit')])
    assert CONTENT_IDS.isdisjoint(ids(r))


@pytest.mark.parametrize('text,coverage', [
    (b'deposit your cheque better alphabet', 'Complete. Text members scanned: 1/1. Binary members skipped: 2.'),
    (b'', 'Complete. Text members scanned: 1/1. Binary members skipped: 2.'),
    (b'x' * 4096 + b'\xff', 'Partial. Text members scanned: 0/1. Binary members skipped: 2. Reason: decode failure.'),
])
def test_no_content_evidence(text, coverage, local_lists):
    r = result(extra=[('assets/a.txt', text)])
    assert CONTENT_IDS.isdisjoint(ids(r))
    assert facts(r)['gambling_coverage'] == coverage


def test_junk_prefix_documents_current_behaviour(local_lists):
    # This documents current behaviour until Lv3d can account for unreadable prefixes.
    r = result(extra=[('assets/a.txt', b'\x80' * 4096 + b'place bet minimum deposit')])
    assert CONTENT_IDS.isdisjoint(ids(r))
    assert facts(r)['gambling_coverage'] == 'Complete. Text members scanned: 0/0. Binary members skipped: 3.'


@pytest.mark.parametrize('source', ['telegram', 'whatsapp', 'external_link'])
@pytest.mark.parametrize('label,named', [('Example', False), ('Casino', True)])
def test_content_delivery_source(source, label, named, local_lists):
    from shield.apps.context import Answers
    from test_apk import archive
    from test_apk_l1a import xml

    manifest = xml(app={'label': label})
    answers = Answers(delivery_source=source, context='other')
    control = apk.check_apk(archive(manifest), answers)
    r = apk.check_apk(archive(manifest, extras=[('assets/a.txt', b'place bet minimum deposit')]), answers)
    assert 'apps.gambling_content' in ids(r)
    assert ('apps.gambling_source' in ids(r)) == ('apps.gambling_source' in ids(control)) == named
    assert r.level.value == ('likely_scam' if named else 'suspicious')
