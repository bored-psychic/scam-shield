"""L2b synthetic code-string combinations and ZIP directory clues only."""
import ast
from pathlib import Path
import pytest
from dex_helpers import dex
from test_apk import archive, ids, local_lists, save_list
from test_apk_l1a import component, service, receiver, intent, launcher, xml
from shield.apps import apk, behaviour_terms as terms, dex_strings as ds
from shield.apps.context import Answers
from shield.contracts import Level


def report(strings=(), permissions=(), components=None, label='Example Client', classes=4, extra=(), **kwargs):
    return apk.check_apk(archive(xml(app={'label': label}, permissions=permissions, components=components),
        extras=[('classes.dex', dex(strings, classes=classes)), *extra]), **kwargs)


@pytest.mark.parametrize('strings,permissions,key,level', [
    (['https://api.telegram.org/botPRIVATE'], [], 'dex_telegram', 'suspicious'),
    (['https://api.telegram.org/botPRIVATE'], ['READ_SMS'], 'dex_telegram', 'likely_scam'),
    (['https://api.telegram.org/botPRIVATE'], ['READ_CONTACTS'], 'dex_telegram', 'likely_scam'),
    (['https://192.0.2.1/path'], [], 'dex_destination', 'no_warning_signs'),
    (['https://[2001:db8::1]/path'], [], 'dex_destination', 'no_warning_signs'),
    (['https://bit.ly/example'], [], 'dex_destination', 'no_warning_signs'),
    (['https://bit.ly.evil.invalid/path'], [], None, 'no_warning_signs'),
    (['https://api.telegram.org/botPRIVATE', 'https://192.0.2.1'], [], 'dex_destination', 'suspicious'),
    (['DexClassLoader'], [], 'dex_loading', 'suspicious'),
    (['InMemoryDexClassLoader'], [], 'dex_loading', 'suspicious'),
    (['PathClassLoader'], [], None, 'no_warning_signs'),
    (['PathClassLoader', '/sdcard/code'], [], 'dex_loading', 'suspicious'),
    (['Ljava/lang/System;', 'loadLibrary', '/storage/code'], [], 'dex_loading', 'suspicious'),
    (['System.loadLibrary', '/storage/code'], [], 'dex_loading', 'suspicious'),
    (['ClipboardManager'], [], None, 'no_warning_signs'),
    (['ClipboardManager', 'upi://pay'], [], 'dex_clipboard_upi', 'suspicious'),
    (['getInstalledPackages'], [], 'dex_control', 'suspicious'),
    (['setComponentEnabledSetting'], [], 'dex_control', 'suspicious'),
    (['DevicePolicyManager'], [], None, 'no_warning_signs'),
    (['DevicePolicyManager', 'wipeData'], [], 'dex_control', 'suspicious'),
    (['su'], [], 'dex_shell', 'suspicious'),
    (['result', 'super'], [], None, 'no_warning_signs'),
    (['/system/bin/sh'], [], 'dex_shell', 'suspicious'),
    (['Ljava/lang/Runtime;', 'exec'], [], 'dex_shell', 'suspicious'),
    (['exec'], [], None, 'no_warning_signs'),
    (['ContactsContract', 'okhttp'], [], None, 'no_warning_signs'),
])
def test_string_signal_matrix(strings, permissions, key, level):
    r = report(strings, permissions)
    assert r.level.value == level
    assert {e.id for e in r.evidence if e.id.startswith('apps.dex_')} == (
        {'apps.' + key} if key and key != 'dex_destination' else
        {'apps.dex_destination', 'apps.dex_telegram'} if key == 'dex_destination' and level == 'suspicious' else
        {'apps.dex_destination'} if key else set())
    if key == 'dex_destination' and level == 'suspicious':
        assert r.reasons == [
            'The code strings contain an IP-address URL or a hand-listed shortener.',
            'The code strings contain a Telegram bot endpoint clue.',
        ]
    for e in r.evidence:
        if e.id.startswith('apps.dex_'):
            assert 'not proof' in e.detail


@pytest.mark.parametrize('permissions,strong', [(['READ_SMS'], False), (['SEND_SMS', 'READ_SMS'], True)])
def test_sms_api_needs_manifest_interception(permissions, strong):
    r = report(['SmsManager'], permissions)
    assert r.level == (Level.LIKELY_SCAM if strong else Level.SUSPICIOUS)
    assert ('apps.dex_sms' in ids(r)) == strong


@pytest.mark.parametrize('events', [False, True])
@pytest.mark.parametrize('declared', [False, True])
def test_accessibility_event_and_overlay_combination(events, declared):
    components = [launcher(), service('BIND_ACCESSIBILITY_SERVICE')] if declared else None
    strings = ['AccessibilityService', 'TYPE_APPLICATION_OVERLAY'] + (['onAccessibilityEvent'] if events else [])
    r = report(strings, components=components)
    assert ('apps.dex_accessibility_overlay' in ids(r)) == (events and declared)
    assert r.level == (Level.LIKELY_SCAM if events and declared else Level.SUSPICIOUS if declared else Level.NO_WARNING_SIGNS)


@pytest.mark.parametrize('label', ['Example Client', 'Casino'])
@pytest.mark.parametrize('classes', [0, 1, 3, 4])
def test_webview_wrapper_requires_classes_and_internet_only(label, classes):
    r = report(['WebView', 'loadUrl', 'https://example.invalid'], ['INTERNET'], label=label, classes=classes)
    wrapper = 0 < classes <= 3
    assert ('apps.dex_webview' in ids(r)) == wrapper
    assert r.level == (Level.LIKELY_SCAM if label == 'Casino' and wrapper else
                       Level.SUSPICIOUS if label == 'Casino' else Level.NO_WARNING_SIGNS)
    r = report(['WebView', 'loadUrl', 'https://example.invalid'], ['INTERNET', 'CAMERA'], label=label, classes=classes)
    assert 'apps.dex_webview' not in ids(r)


@pytest.mark.parametrize('profile', [False, True])
def test_contacts_network_loan_combination(profile):
    permissions = ['READ_CONTACTS', 'READ_SMS', 'CAMERA'] if profile else []
    r = report(['ContactsContract', 'HttpURLConnection'], permissions, label='Example Loan')
    assert r.level == (Level.LIKELY_SCAM if profile else Level.SUSPICIOUS)
    assert 'apps.dex_contacts_network' in ids(r)


@pytest.mark.parametrize('permissions', [[], ['READ_SMS']])
@pytest.mark.parametrize('library', sorted(terms.PACKER_LIBRARIES))
def test_packer_visibility_never_lowers_warning(library, permissions):
    r = report(permissions=permissions, extra=[('lib/arm64-v8a/' + library, b'not read')])
    assert r.level == (Level.SUSPICIOUS if permissions else Level.CANT_JUDGE)
    assert 'apps.packed_library' in ids(r)
    assert ('apps.code_visibility' in ids(r)) == (not permissions)
    assert 'apps.apk_no_signals' not in ids(r)


@pytest.mark.parametrize('size,packed', [(1024 * 1024 - 1, False), (1024 * 1024, True)])
def test_opaque_directory_size_boundary(size, packed):
    r = report(classes=1, extra=[('assets/payload.bin', b'A' * size)])
    assert ('apps.packed_assets' in ids(r)) == packed
    assert r.level == (Level.CANT_JUDGE if packed else Level.NO_WARNING_SIGNS)


def test_unlisted_library_and_ordinary_large_code_do_not_invent_packing():
    assert report(extra=[('lib/arm64/libexample.so', b'not read')]).level == Level.NO_WARNING_SIGNS
    r = report(classes=4, extra=[('assets/game.dat', b'A' * (1024 * 1024))])
    assert r.level == Level.NO_WARNING_SIGNS and 'apps.packed_assets' not in ids(r)


def test_handwritten_shorteners_match_local_source_without_importing_downloads():
    tree = ast.parse(Path('src/shield/links/platforms.py').read_text())
    declared = {}
    for n in tree.body:
        if isinstance(n, ast.Assign):
            for target in n.targets:
                if isinstance(target, ast.Name) and target.id in ('SHORTENERS', 'SHORTENERS_ADDED'):
                    declared[target.id] = ast.literal_eval(n.value)
    assert terms.SHORTENERS == declared['SHORTENERS'] | declared['SHORTENERS_ADDED']


def test_code_warnings_rbi_and_answers_are_monotonic():
    save_list(apk.RBI_PATH, [{'package': 'com.example.client', 'label': 'Example Client'}])
    data = archive(xml(permissions=['READ_SMS']), extras=[('classes.dex', dex(['https://api.telegram.org/botPRIVATE']))])
    for answer in (None, 'no', 'not_sure', 'yes'):
        r = apk.check_apk(data, deposit_to_play=answer)
        assert r.level == Level.LIKELY_SCAM
        assert 'apps.dex_telegram' in ids(r) and 'PRIVATE' not in r.model_dump_json()
