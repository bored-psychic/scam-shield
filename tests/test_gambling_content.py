"""Synthetic resources and text only; no real APKs or network."""
import struct
import pytest
from test_apk import archive, local_lists
from test_apk_l1a import xml
from dex_helpers import MINIMAL_DEX, dex
from shield.apps import apk
from shield.apps.gambling_content import Clues, resource_text


def pool(values):
    raw = b''; offsets = []
    for text in values:
        encoded = text.encode('utf-8'); offsets.append(len(raw))
        raw += bytes([len(text), len(encoded)]) + encoded + b'\0'
    raw += b'\0' * (-len(raw) % 4)
    return struct.pack('<HHI5I', 1, 28, 28+4*len(values)+len(raw), len(values), 0, 256, 28+4*len(values), 0) + struct.pack('<'+'I'*len(values), *offsets) + raw


def resources(text='Casino deposit to play', *other_values):
    sp = pool([text, *other_values])
    # Default config; one standard dense string resource 0x7f010000.
    entry = struct.pack('<HHIHBBI', 8, 0, 0, 8, 0, 3, 0)
    typ = struct.pack('<HHIBBHIII', 0x201, 24, 28+len(entry), 1, 0, 0, 1, 28, 4) + struct.pack('<I', 0) + entry
    pkg = struct.pack('<HHII', 0x200, 288, 288+len(typ), 127) + b'\0'*276 + typ
    return struct.pack('<HHII', 2, 12, 12+len(sp)+len(pkg), 1) + sp + pkg


def result(extra=(), strings=(), label='Example', package='com.example.client'):
    code = None if strings is None else dex(strings) if strings else MINIMAL_DEX
    return apk.check_apk(archive(xml(app={'label': label}, package=package), extras=extra, dex=code))


def facts(report):
    return {f.key:f.value for f in report.details.facts}


@pytest.mark.parametrize('text', ['Deposit cash via UPI', 'Aviator flight simulator', 'Free chips casino', 'No gambling: place bet deposit to play', 'Book review casino', 'Privacy policy casino minimum deposit'])
def test_benign_near_misses(text):
    c = Clues(); c.add(text, 'Bundled text')
    assert not c.strong and 'Betting or money-game wording' not in c.hits


def test_local_content_combination_and_privacy(local_lists):
    r = result(extra=[('assets/index.html', b'Place bet. Deposit to play. https://private.invalid/SECRET')])
    assert facts(r)['gambling_assessment'] == 'Strong gambling clues'
    assert 'SECRET' not in r.model_dump_json() and 'private.invalid' not in r.model_dump_json()
    assert r.level.value == 'suspicious'


def test_dex_is_possible_only_and_duplicates_do_not_escalate(local_lists):
    r = result(strings=['Place bet minimum deposit']*5)
    assert facts(r)['gambling_assessment'] == 'Possible gambling clues'


def test_unrelated_units_do_not_combine():
    c = Clues(); c.add('casino', 'Resource text'); c.add('minimum deposit', 'Resource text')
    assert not c.strong


def test_resource_label_resolution(local_lists):
    data = resources()
    c = Clues()
    assert resource_text(data, 0x7f010000, c) == 'Casino deposit to play'
    assert c.strong
    r = result(extra=[('resources.arsc', data)], label=(1, 0x7f010000))
    assert facts(r)['label'] == 'Casino deposit to play'
    assert facts(r)['gambling_assessment'] == 'Strong gambling clues'


@pytest.mark.parametrize('data', [b'', b'bad', resources()[:-1], b'\0'*24])
def test_malformed_resource_preserves_other_findings(data, local_lists):
    r = result(extra=[('resources.arsc', data), ('assets/game.txt', b'place bet minimum deposit')])
    assert facts(r)['gambling_assessment'] == 'Strong gambling clues'
    assert 'Partial' in facts(r)['gambling_coverage']


def test_asset_above_old_limit_is_scanned(local_lists):
    r = result(extra=[('assets/game.txt', b'x'*(256*1024+1))])
    assert 'Complete. Text members scanned: 1/1' in facts(r)['gambling_coverage']


def test_work_budget_and_unresolved_label(local_lists):
    c = Clues(work=250*1024*1024); c.add('casino', 'Resource text')
    assert c.partial and not c.hits
    r = result(label=(1, 0x7f010000))
    assert facts(r)['label'] == 'Not readable'
    assert 'Partial' in facts(r)['gambling_coverage']


def test_unicode_normalization():
    c = Clues(); c.add('Ｃａｓｉｎｏ minimum_deposit', 'Bundled text')
    assert c.strong


def test_member_limit(local_lists):
    r = result(extra=[(f'assets/{i}.txt', b'ordinary text') for i in range(65)])
    assert 'Complete. Text members scanned: 65/65' in facts(r)['gambling_coverage']


def test_invalid_utf8_is_partial(local_lists):
    r = result(extra=[('assets/a.txt', b'a'*4096 + b'\xff\xff')])
    assert 'Partial' in facts(r)['gambling_coverage']


def test_unknown_resource_encoding_does_not_invent_label(local_lists):
    raw = bytearray(resources())
    at = raw.find(struct.pack('<HH', 0x201, 24))
    raw[at+9] = 1
    r = result(extra=[('resources.arsc', bytes(raw))], label=(1, 0x7f010000))
    assert facts(r)['label'] == 'Not readable'
    assert 'Partial' in facts(r)['gambling_coverage']


@pytest.mark.parametrize('name', ['Rummy Go X', 'RummyGoX', 'RUMMY GO X'])
@pytest.mark.parametrize('resolved', [False, True])
def test_rummy_matching_name_is_possible(name, resolved, local_lists):
    from shield.apps.gambling_content import RUMMY_CLUE
    r = result(extra=[('resources.arsc', resources(name))] if resolved else [],
               label=(1, 0x7f010000) if resolved else name, package="com.example.rummygo")
    assert facts(r)['label'] == name
    assert facts(r)['gambling_assessment'] == 'Possible gambling clues'
    assert RUMMY_CLUE in facts(r).values()
    assert result().level.value == 'no_warning_signs'
    assert r.level == result().level
    assert 'apps.gambling_name_weak' in {e.id for e in r.evidence}
    assert 'apps.gambling_disguised' not in {e.id for e in r.evidence}


@pytest.mark.parametrize('name', ['Rummy Go X', 'RummyGoX', 'RUMMY GO X'])
@pytest.mark.parametrize('resolved', [False, True])
def test_rummy_mismatched_name_is_suspicious(name, resolved, local_lists):
    from shield.apps.gambling_content import RUMMY_CLUE
    r = result(extra=[('resources.arsc', resources(name))] if resolved else [],
               label=(1, 0x7f010000) if resolved else name)
    assert facts(r)['label'] == name
    assert facts(r)['gambling_assessment'] == 'Possible gambling clues'
    assert RUMMY_CLUE in facts(r).values()
    assert result().level.value == 'no_warning_signs'
    assert r.level.value == 'suspicious'
    assert 'apps.gambling_disguised' in {e.id for e in r.evidence}


@pytest.mark.parametrize('name', ['Rummy Culture book app', 'Rummy rules guide', 'Rummy scorekeeper', 'Rummy tutorial', 'No gambling rummy'])
def test_rummy_educational_name_is_not_category_evidence(name):
    c = Clues(); c.add(name, 'App label')
    assert not c.hits and not c.strong


def test_rummy_sdk_string_is_not_an_app_name():
    c = Clues(); c.add('Rummy Go X', 'DEX strings')
    assert not c.hits and not c.strong


def many_members():
    return [(f'assets/{i}.json', b'casino minimum deposit' if i == 1400 else b'{}')
            for i in range(1, 1501)]


def test_late_json_clue(local_lists):
    r = facts(result(extra=many_members()))
    assert r['gambling_assessment'] == 'Strong gambling clues'
    assert 'Complete. Text members scanned: 1500/1500' in r['gambling_coverage']


def test_large_script(local_lists):
    r = facts(result(extra=[('index.js', b'x'*(5*1024*1024) + b' casino minimum deposit')]))
    assert r['gambling_assessment'] == 'Strong gambling clues'
    assert 'Complete. Text members scanned: 1/1' in r['gambling_coverage']


def test_sniffed_members(local_lists):
    r = facts(result(extra=[('game.lua', b'place bet'), ('config', 'minimum deposit'.encode('utf-16')),
                            ('icon.png', b'casino minimum deposit'), ('blob', b'\xff\xff')]))
    assert r['gambling_assessment'] == 'Possible gambling clues'
    assert 'Complete. Text members scanned: 2/2. Binary members skipped: 4.' in r['gambling_coverage']
    assert 'Deposit or winnings-withdrawal wording' in r.values()


def test_short_deadline(monkeypatch, local_lists):
    from shield.apps import gambling_content
    from types import SimpleNamespace
    from itertools import count
    monkeypatch.setenv('SHIELD_APK_SCAN_SECONDS', '0.01')
    ticks = count()
    monkeypatch.setattr(gambling_content, 'time', SimpleNamespace(monotonic=lambda: next(ticks)*0.00005))
    r = facts(result(extra=[('first.js', b'casino minimum deposit'), *many_members()]))
    assert r['gambling_assessment'] == 'Strong gambling clues'
    assert 'Partial' in r['gambling_coverage'] and 'time limit' in r['gambling_coverage']


@pytest.mark.parametrize('setting', ['abc', '-1'])
def test_invalid_deadline(monkeypatch, setting):
    from shield.apps.gambling_content import scan_seconds
    monkeypatch.setenv('SHIELD_APK_SCAN_SECONDS', setting)
    assert scan_seconds() == 30


def test_archive_budget_refusals():
    import zipfile
    from shield.apps.apk_format import MAX_TOTAL
    ratio = archive(extras=[('game.js', b'x'*(2*1024*1024))], compression=zipfile.ZIP_DEFLATED)
    declared = bytearray(archive(extras=[('game.js', b'x')]))
    last_central = declared.rindex(b'PK\x01\x02')
    struct.pack_into('<I', declared, last_central + 24, MAX_TOTAL + 1)
    for data in (ratio, bytes(declared)):
        r = apk.check_apk(data)
        assert r.level.value == 'cant_judge'
        assert 'Partial' in facts(r)['gambling_coverage'] and 'budget' in facts(r)['gambling_coverage']


@pytest.mark.parametrize('encoding,prefix', [('utf-8', 'a'*4095), ('utf-16', 'a'*2046)])
def test_character_split_at_sniff_boundary(encoding, prefix, local_lists):
    raw = (prefix + '🎲 casino minimum deposit').encode(encoding)
    r = facts(result(extra=[('nested/config.properties', raw)]))
    assert r['gambling_assessment'] == 'Strong gambling clues'
    assert 'Complete. Text members scanned: 1/1' in r['gambling_coverage']
