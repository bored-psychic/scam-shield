"""L1a synthetic structure and certificate boundaries. No APK payload leaves memory."""
import builtins
import io
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import zipfile

import pytest
from fastapi.testclient import TestClient
from test_apk import archive, chunk, der, facts, ids, local_lists, save_list
from test_api import network_gate
from dex_helpers import dex
from shield.api import main as api
from shield.apps import apk, apk_format as fmt, catalog, manifest_signals as signals
from shield.apps.context import Answers
from shield.contracts import Effect, LEVEL_RANK, Level, Report

REF = (1, 0x7f010001)
TRUE = (18, 0xffffffff)
FALSE = (18, 0)
MAIN = signals.MAIN
LAUNCHER = signals.LAUNCHER


def node(name, attrs=None, children=()):
    return name, attrs or {}, children


def intent(actions=(), categories=(), priority=None):
    return node('intent-filter', {} if priority is None else {'priority': priority},
                [node('action', {'name': a}) for a in actions] +
                [node('category', {'name': c}) for c in categories])


def component(kind='activity', attrs=None, filters=()):
    return node(kind, {'name': '.Main', **(attrs or {})}, filters)


def launcher(attrs=None):
    return component(attrs={'exported': FALSE, **(attrs or {})}, filters=[intent([MAIN], [LAUNCHER])])


def binary_tree(tree, utf8=True):
    pool = []; indices = {}
    def idx(value):
        if value not in indices:
            indices[value] = len(pool); pool.append(value)
        return indices[value]
    def encode(tree):
        name, attrs, children = tree
        name_id = idx(name); raw = b''
        for key, value in attrs.items():
            ns = 0xffffffff if key == 'package' else idx(fmt.ANDROID)
            typ, val = value if isinstance(value, tuple) else (3, value)
            raw_value = idx(val) if typ == 3 else 0xffffffff
            raw += struct.pack('<IIIHBBI', ns, idx(key), raw_value, 8, 0, typ,
                               idx(val) if typ == 3 else val & 0xffffffff)
        start = chunk(0x102, 16, struct.pack('<4I6H', 1, 0xffffffff, 0xffffffff, name_id, 20, 20, len(attrs), 0, 0, 0) + raw)
        return start + b''.join(encode(c) for c in children) + chunk(0x103, 16, struct.pack('<4I', 1, 0xffffffff, 0xffffffff, name_id))
    xml = encode(tree)
    data = b''; offsets = []
    def length(n):
        return bytes([n]) if n < 128 else bytes([0x80 | (n >> 8), n & 255])
    for value in pool:
        offsets.append(len(data)); raw = value.encode('utf-8' if utf8 else 'utf-16le')
        size = len(value.encode('utf-16le')) // 2
        data += length(size) + length(len(raw)) + raw + b'\0' if utf8 else struct.pack('<H', size) + raw + b'\0\0'
    data += b'\0' * (-len(data) % 4)
    strings = chunk(1, 28, struct.pack('<5I', len(pool), 0, 0x100 if utf8 else 0, 28 + 4 * len(pool), 0) +
                    struct.pack('<' + 'I' * len(pool), *offsets) + data)
    return chunk(3, 8, strings + xml)


def xml(components=None, app=None, permissions=(), sdk='35', min_sdk='23', utf8=True, package='com.example.client'):
    sdk_attrs = {}
    if sdk is not None:
        sdk_attrs['targetSdkVersion'] = sdk
    if min_sdk is not None:
        sdk_attrs['minSdkVersion'] = min_sdk
    attrs = {'label': 'Example Client', 'icon': REF, **(app or {})}
    attrs = {k: v for k, v in attrs.items() if v is not None}
    return binary_tree(node('manifest', {'package': package}, [
        node('uses-sdk', sdk_attrs),
        *[node('uses-permission', {'name': 'android.permission.' + p}) for p in permissions],
        node('application', attrs, [launcher()] if components is None else components),
    ]), utf8=utf8)


def report(**kwargs):
    return apk.check_apk(archive(xml(**kwargs)))


def evidence(r, key):
    return next(e for e in r.evidence if e.id == 'apps.' + key)


def service(permission):
    return component('service', {'permission': 'android.permission.' + permission})


def receiver(permission):
    return component('receiver', {'permission': 'android.permission.' + permission})


def test_benign_launcher_and_typed_structure():
    parsed = fmt.parse_manifest(xml(app={'enabled': TRUE, 'allowBackup': REF, 'testOnly': FALSE}, sdk=(16, 35)))
    assert parsed.application.enabled.boolean() is True
    assert parsed.application.icon.kind == parsed.application.allow_backup.kind == 'resource'
    assert parsed.application.label.kind == 'string' and parsed.target_sdk_value.integer() == 35
    assert parsed.application.test_only.boolean() is False
    assert parsed.components[0].filters[0].actions == {MAIN}
    r = report()
    assert r.level == Level.NO_WARNING_SIGNS and r.reasons == ['No warning signs found']
    assert ids(r) == {'apps.apk_no_signals'} and r.schema_version == '6'
    assert Report.model_validate_json(r.model_dump_json()) == r


@pytest.mark.parametrize('kind', ['activity', 'activity-alias', 'service', 'receiver', 'provider'])
def test_retained_component_fields(kind):
    attrs = {'enabled': REF, 'exported': FALSE, 'permission': 'org.example.GUARD',
             'targetActivity': '.Other', 'icon': REF, 'readPermission': 'org.example.READ',
             'writePermission': REF}
    c = fmt.parse_manifest(xml(components=[component(kind, attrs, [intent(['custom'], ['category'], (16, 999))])])).components[0]
    assert c.kind == kind and c.enabled.kind == 'resource' and c.exported.boolean() is False
    assert c.permission.text() == 'org.example.GUARD' and c.target.text() == '.Other'
    assert c.icon.kind == 'resource' and c.filters[0].priority.integer() == 999
    assert c.read_permission.text() == 'org.example.READ' and c.write_permission.kind == 'resource'


@pytest.mark.parametrize('components,expected', [
    ([], True), ([launcher()], False),
    ([component(filters=[intent([MAIN]), intent(categories=[LAUNCHER])])], True),
    ([launcher({'enabled': FALSE})], True), ([launcher({'enabled': TRUE})], False),
    ([launcher({'enabled': REF})], None),
])
def test_h1_filter_membership_and_enabled(components, expected):
    r = report(components=components)
    assert r.level == Level.NO_WARNING_SIGNS
    assert ('apps.no_launcher' in ids(r)) == (expected is True)
    assert ('apps.launcher_unknown' in ids(r)) == (expected is None)
    if expected is True:
        assert evidence(r, 'no_launcher').effect == Effect.NEUTRAL


@pytest.mark.parametrize('app_enabled,expected', [(TRUE, False), (FALSE, True), (REF, None)])
def test_application_enabled(app_enabled, expected):
    r = report(app={'enabled': app_enabled})
    assert ('apps.no_launcher' in ids(r)) == (expected is True)
    assert ('apps.launcher_unknown' in ids(r)) == (expected is None)


@pytest.mark.parametrize('target_state,alias_state,target_name,expected', [
    (TRUE, TRUE, '.Main', False), (TRUE, FALSE, '.Main', True),
    (FALSE, TRUE, '.Main', None), (REF, TRUE, '.Main', None),
    (TRUE, REF, '.Main', None), (TRUE, TRUE, '.Missing', None),
    (TRUE, TRUE, REF, None),
])
def test_alias_target_inheritance(target_state, alias_state, target_name, expected):
    target = component(attrs={'enabled': target_state})
    alias = component('activity-alias', {'name': '.Alias', 'targetActivity': target_name, 'enabled': alias_state},
                      [intent([MAIN], [LAUNCHER])])
    r = report(components=[target, alias])
    assert ('apps.no_launcher' in ids(r)) == (expected is True)
    assert ('apps.launcher_unknown' in ids(r)) == (expected is None)
    assert 'inherit' in evidence(r, 'icon_label_metadata').detail
    assert r.level == Level.NO_WARNING_SIGNS


def test_ambiguous_alias_target_remains_unknown():
    alias = component('activity-alias', {'name': '.Alias', 'targetActivity': '.Main'}, [intent([MAIN], [LAUNCHER])])
    r = report(components=[component(), component(), alias, receiver('BIND_DEVICE_ADMIN')])
    assert 'apps.launcher_unknown' in ids(r) and 'apps.admin_hidden' not in ids(r)
    assert r.level == Level.SUSPICIOUS


@pytest.mark.parametrize('label,triggers', [
    ('', True), (' \t\n ', True), (' X ', True), ('XY', False),
    ('System Update', True), ('Google Services', True), ('Settings', True),
    ('Android System', True), ('Play Services', True), ('  SYSTEM   UPDATE ', True),
    ('System Update Helper', False), (REF, False), ((2, 0x7f010001), False), (None, False),
])
def test_h2_literal_labels(label, triggers):
    r = report(app={'label': label})
    assert ('apps.unusual_label' in ids(r)) == triggers
    assert r.level == (Level.SUSPICIOUS if triggers else Level.NO_WARNING_SIGNS)
    if isinstance(label, tuple):
        assert facts(r)['label'] == 'Not readable'


@pytest.mark.parametrize('permission', ['REQUEST_DELETE_PACKAGES', 'QUERY_ALL_PACKAGES'])
@pytest.mark.parametrize('accessibility', [False, True])
def test_h3_package_management(permission, accessibility):
    r = report(permissions=[permission], components=[launcher()] + ([service('BIND_ACCESSIBILITY_SERVICE')] if accessibility else []))
    assert evidence(r, 'package_management').effect == Effect.NEUTRAL
    assert ('apps.accessibility_packages' in ids(r)) == accessibility
    assert r.level == (Level.SUSPICIOUS if accessibility else Level.NO_WARNING_SIGNS)


@pytest.mark.parametrize('sdk,old', [('22', True), ((16, 22), True), ('23', False), (None, False), (REF, False), ('S', False), ((16, -1), False)])
@pytest.mark.parametrize('permissions', [[], ['CAMERA'], ['INTERNET']])
def test_h4_sdk_boundaries(sdk, old, permissions):
    r = report(sdk=sdk, permissions=permissions)
    assert ('apps.old_target_sdk' in ids(r)) == old
    raised = old and 'CAMERA' in permissions
    assert ('apps.old_target_dangerous' in ids(r)) == raised
    assert r.level == (Level.SUSPICIOUS if raised else Level.NO_WARNING_SIGNS)


@pytest.mark.parametrize('permission', [
    'READ_SMS', 'RECEIVE_SMS', 'SEND_SMS', 'RECEIVE_MMS', 'RECEIVE_WAP_PUSH',
    'READ_CONTACTS', 'WRITE_CONTACTS', 'GET_ACCOUNTS', 'READ_CALENDAR', 'WRITE_CALENDAR',
    'READ_CALL_LOG', 'WRITE_CALL_LOG', 'PROCESS_OUTGOING_CALLS', 'READ_PHONE_STATE',
    'READ_PHONE_NUMBERS', 'CALL_PHONE', 'ANSWER_PHONE_CALLS', 'ACCEPT_HANDOVER',
    'ADD_VOICEMAIL', 'USE_SIP', 'CAMERA', 'RECORD_AUDIO', 'BODY_SENSORS',
    'BODY_SENSORS_BACKGROUND', 'ACTIVITY_RECOGNITION', 'ACCESS_FINE_LOCATION',
    'ACCESS_COARSE_LOCATION', 'ACCESS_BACKGROUND_LOCATION', 'READ_EXTERNAL_STORAGE',
    'WRITE_EXTERNAL_STORAGE', 'READ_MEDIA_IMAGES', 'READ_MEDIA_VIDEO', 'READ_MEDIA_AUDIO',
    'READ_MEDIA_VISUAL_USER_SELECTED', 'BLUETOOTH_SCAN', 'BLUETOOTH_CONNECT',
    'BLUETOOTH_ADVERTISE', 'NEARBY_WIFI_DEVICES', 'POST_NOTIFICATIONS',
])
def test_h4_documented_dangerous_set(permission):
    assert 'apps.old_target_dangerous' in ids(report(sdk='22', permissions=[permission]))


@pytest.mark.parametrize('boot,has_service', [(False, False), (True, False), (False, True), (True, True)])
def test_h5_boot_service(boot, has_service):
    r = report(permissions=['RECEIVE_BOOT_COMPLETED'] if boot else [], components=[launcher()] + ([component('service')] if has_service else []))
    assert ('apps.boot_service' in ids(r)) == (boot and has_service)
    assert r.level == Level.NO_WARNING_SIGNS


def test_h5_does_not_invent_likely_escalation():
    r = report(permissions=['RECEIVE_BOOT_COMPLETED'], components=[launcher(), service('BIND_ACCESSIBILITY_SERVICE')])
    assert 'apps.boot_service' in ids(r) and r.level == Level.SUSPICIOUS


@pytest.mark.parametrize('app,alias,info', [
    ({}, None, False), ({'icon': None}, None, True), ({'label': None}, None, True),
    ({'label': REF}, None, False), ({'icon': ''}, None, True), ({}, {'enabled': FALSE, 'icon': REF}, True),
    ({}, {'icon': REF}, False), ({}, {}, True),
])
def test_h6_metadata(app, alias, info):
    components = [launcher()]
    if alias is not None:
        components.append(component('activity-alias', {'name': '.Alias', 'targetActivity': '.Main', **alias}))
    r = report(app=app, components=components)
    assert ('apps.icon_label_metadata' in ids(r)) == info
    assert r.level == Level.NO_WARNING_SIGNS


@pytest.mark.parametrize('permissions,expected', [([], Level.SUSPICIOUS), (['SYSTEM_ALERT_WINDOW'], Level.LIKELY_SCAM), (['READ_SMS'], Level.LIKELY_SCAM), (['RECEIVE_SMS'], Level.SUSPICIOUS)])
def test_h7_accessibility_tiers(permissions, expected):
    r = report(components=[launcher(), service('BIND_ACCESSIBILITY_SERVICE')], permissions=permissions)
    assert r.level == expected and 'apps.accessibility' in ids(r)
    assert ('apps.accessibility_sensitive' in ids(r)) == (expected == Level.LIKELY_SCAM)


@pytest.mark.parametrize('has_launcher,expected', [(True, Level.SUSPICIOUS), (False, Level.LIKELY_SCAM)])
def test_h8_admin_tiers(has_launcher, expected):
    r = report(components=([launcher()] if has_launcher else []) + [receiver('BIND_DEVICE_ADMIN')])
    assert 'apps.device_admin' in ids(r) and r.level == expected
    assert ('apps.admin_hidden' in ids(r)) == (not has_launcher)


@pytest.mark.parametrize('permissions', [[], ['READ_SMS'], ['RECEIVE_SMS'], ['SEND_SMS'], ['RECEIVE_MMS'], ['RECEIVE_WAP_PUSH']])
def test_h9_notification_tiers(permissions):
    r = report(components=[launcher(), service('BIND_NOTIFICATION_LISTENER_SERVICE')], permissions=permissions)
    assert r.level == (Level.LIKELY_SCAM if permissions else Level.SUSPICIOUS)
    assert 'verification messages' in evidence(r, 'notification_listener').detail
    assert 'no message access or OTP theft was observed' in evidence(r, 'notification_listener').detail
    assert ('apps.notification_sms' in ids(r)) == bool(permissions)


@pytest.mark.parametrize('priority', [998, 999, 1000, -1, REF, None])
@pytest.mark.parametrize('requested', [True, False])
def test_h10_receiver_priority(priority, requested):
    r = report(components=[launcher(), component('receiver', filters=[intent([signals.SMS_RECEIVED], priority=(16, priority) if isinstance(priority, int) else priority)])],
               permissions=['RECEIVE_SMS'] if requested else [])
    expected = requested and isinstance(priority, int) and priority >= 999
    assert ('apps.sms_interception' in ids(r)) == expected
    assert r.level == (Level.SUSPICIOUS if requested else Level.NO_WARNING_SIGNS)  # older SMS ID retained


def test_h10_priority_and_action_must_share_filter():
    r = report(permissions=['RECEIVE_SMS'], components=[launcher(), component('receiver', filters=[
        intent([signals.SMS_RECEIVED], priority='998'), intent(['custom'], priority='999')])])
    assert 'apps.sms_interception' not in ids(r)


@pytest.mark.parametrize('permissions,expected', [(['SEND_SMS'], False), (['READ_SMS'], False), (['SEND_SMS', 'READ_SMS'], True)])
def test_h10_send_and_read(permissions, expected):
    r = report(permissions=permissions)
    assert ('apps.sms_interception' in ids(r)) == expected
    assert r.level == (Level.SUSPICIOUS if 'READ_SMS' in permissions else Level.NO_WARNING_SIGNS)


@pytest.mark.parametrize('sensitive', ['accessibility', 'admin', 'notification', 'sms'])
def test_h1_sensitive_combination(sensitive):
    c = {'accessibility': service('BIND_ACCESSIBILITY_SERVICE'), 'admin': receiver('BIND_DEVICE_ADMIN'),
         'notification': service('BIND_NOTIFICATION_LISTENER_SERVICE'), 'sms': component('receiver', filters=[intent([signals.SMS_RECEIVED], priority='999')])}[sensitive]
    r = report(components=[c], permissions=['RECEIVE_SMS'] if sensitive == 'sms' else [])
    assert 'apps.hidden_sensitive' in ids(r)
    assert r.level == (Level.LIKELY_SCAM if sensitive == 'admin' else Level.SUSPICIOUS)


@pytest.mark.parametrize('kind', ['activity', 'activity-alias', 'service', 'receiver', 'provider'])
@pytest.mark.parametrize('guard,expected', [(None, True), ('', True), ('org.example.GUARD', False), (REF, False)])
def test_h11_explicit_exports_and_application_guards(kind, guard, expected):
    c = component(kind, {'name': '.Other', 'targetActivity': '.Main', 'exported': TRUE})
    r = report(app={'permission': guard}, components=[launcher(), c])
    assert ('apps.exported_unguarded' in ids(r)) == expected
    assert r.level == Level.NO_WARNING_SIGNS
    if guard == REF:
        assert 'apps.export_unknown' in ids(r)


@pytest.mark.parametrize('attrs,app,expected', [
    ({'enabled': FALSE}, {}, False), ({'enabled': REF}, {}, False),
    ({'exported': REF}, {}, False), ({}, {'enabled': FALSE}, False),
    ({'permission': ''}, {'permission': 'org.example.GUARD'}, True),
    ({'permission': 'org.example.GUARD'}, {}, False),
    ({'permission': REF}, {}, False),
])
def test_h11_effective_state(attrs, app, expected):
    r = report(components=[launcher(), component('service', {'exported': TRUE, **attrs})], app=app)
    assert ('apps.exported_unguarded' in ids(r)) == expected


@pytest.mark.parametrize('sdk,expected', [('30', True), ('31', False), ('35', False), ('-1', False), (None, False), (REF, False)])
def test_h11_implicit_exports_need_sdk(sdk, expected):
    r = report(sdk=sdk, min_sdk=None, components=[launcher(), component('service', filters=[intent(['custom'])])])
    assert ('apps.exported_unguarded' in ids(r)) == expected
    assert ('apps.export_unknown' in ids(r)) == (not expected)


@pytest.mark.parametrize('sdk,expected', [('16', True), ('17', False), ('-1', False), (None, False), (REF, False)])
def test_h11_provider_default(sdk, expected):
    r = report(sdk=sdk, min_sdk=None, components=[launcher(), component('provider')])
    assert ('apps.exported_unguarded' in ids(r)) == expected


@pytest.mark.parametrize('attrs,expected', [
    ({'readPermission': 'org.example.READ', 'writePermission': 'org.example.WRITE'}, False),
    ({'readPermission': 'org.example.READ'}, True),
    ({'permission': 'org.example.GUARD', 'readPermission': ''}, True),
    ({'readPermission': REF, 'writePermission': REF}, False),
])
def test_h11_provider_operation_guards(attrs, expected):
    r = report(components=[launcher(), component('provider', {'exported': TRUE, **attrs})])
    assert ('apps.exported_unguarded' in ids(r)) == expected


def test_alias_inherits_target_permission():
    target = component(attrs={'permission': 'org.example.GUARD'})
    alias = component('activity-alias', {'name': '.Alias', 'targetActivity': '.Main', 'exported': TRUE, 'icon': REF})
    assert 'apps.exported_unguarded' not in ids(report(components=[target, alias]))
    unguarded = component('activity-alias', {'name': '.Alias', 'targetActivity': '.Main', 'exported': TRUE, 'permission': '', 'icon': REF})
    assert 'apps.exported_unguarded' in ids(report(components=[target, unguarded]))


@pytest.mark.parametrize('debug,test_only,info', [
    (TRUE, None, True), ('true', 'false', True), (TRUE, FALSE, True), (TRUE, TRUE, False),
    (REF, FALSE, False), (FALSE, FALSE, False), (TRUE, REF, False), (None, None, False),
])
def test_h12_debug_flags(debug, test_only, info):
    r = report(app={'debuggable': debug, 'testOnly': test_only})
    assert ('apps.debuggable' in ids(r)) == info
    assert r.level == Level.NO_WARNING_SIGNS
    if debug == TRUE and test_only == REF:
        assert 'apps.debug_configuration_unknown' in ids(r)


def name(cns=(('Android Debug', 12),), extras=()):
    return der(0x30, b''.join(der(0x31, der(0x30, der(6, b'\x55\x04\x03') + der(tag, text.encode(
        {12: 'utf-8', 19: 'ascii', 22: 'ascii', 30: 'utf-16be', 28: 'utf-32be', 20: 'latin1'}[tag])))) for text, tag in cns) + b''.join(extras))


def signed_block(subject=None, issuer=None, extra_certs=(), signer_serial=1, serial=1, signature=b'synthetic'):
    seq = lambda b: der(0x30, b)
    integer = lambda n: der(2, bytes([n]))
    issuer = name((('Synthetic Issuer', 12),)) if issuer is None else issuer
    subject = name() if subject is None else subject
    algorithm = seq(der(6, bytes.fromhex('2a864886f70d01010b')) + der(5, b''))
    cert = seq(seq(integer(serial) + algorithm + issuer + seq(der(23, b'260101000000Z') + der(23, b'270101000000Z')) + subject + seq(algorithm + der(3, b'\0\x01'))) + algorithm + der(3, b'\0\x01'))
    signer = seq(integer(1) + seq(issuer + integer(signer_serial)) + algorithm + algorithm + der(4, signature))
    signed = seq(integer(1) + der(0x31, algorithm) + seq(der(6, bytes.fromhex('2a864886f70d010701'))) + der(0xa0, cert + b''.join(extra_certs)) + der(0x31, signer))
    return seq(der(6, bytes.fromhex('2a864886f70d010702')) + der(0xa0, signed)), cert


@pytest.mark.parametrize('tag', [12, 19, 22, 30, 28])
def test_h13_supported_subject_encodings(tag):
    block, _ = signed_block(subject=name((('Android Debug', tag),)))
    r = apk.check_apk(archive(xml(), extras=[('META-INF/CERT.RSA', block)]))
    assert r.level == Level.SUSPICIOUS and 'apps.debug_certificate' in ids(r)
    assert 'signature authenticity' in evidence(r, 'debug_certificate').detail
    assert facts(r)['signer'] != 'Signer not readable here'


@pytest.mark.parametrize('subject', [name((('android debug', 12),)), name((('Android Debug ', 12),)),
    name((('Android Debug Extra', 12),)), name((('Android Debug', 12), ('Other', 12))),
    name((('Android Debug', 12), ('Android Debug', 12))), name((('Android Debug', 20),)),
    der(0x30, b'bad'), name(()), der(0x30, der(0x31, der(0x30, der(6, b'\x55\x04\x03') + der(12, b'\xff')))),
])
def test_h13_nonexact_ambiguous_unsupported_or_malformed_subject(subject):
    block, _ = signed_block(subject=subject)
    r = apk.check_apk(archive(xml(), extras=[('META-INF/CERT.RSA', block)]))
    assert 'apps.debug_certificate' not in ids(r) and r.level == Level.NO_WARNING_SIGNS
    assert 'Android Debug Extra' not in r.model_dump_json()


def test_h13_issuer_unrelated_cert_and_arbitrary_text_do_not_match():
    _, unrelated = signed_block(serial=2)
    for extras in [(), (unrelated,)]:
        block, _ = signed_block(subject=name((('Ordinary Subject', 12),)), issuer=name(), extra_certs=extras, signature=b'Android Debug')
        r = apk.check_apk(archive(xml(), extras=[('META-INF/CERT.RSA', block), ('unused', b'Android Debug')]))
        assert r.level == Level.NO_WARNING_SIGNS and 'apps.debug_certificate' not in ids(r)
        assert 'Ordinary Subject' not in r.model_dump_json()


@pytest.mark.parametrize('case', ['unmatched', 'ambiguous', 'trailing_unreadable'])
def test_h13_unreadable_signer_set_withholds_debug_claim(case):
    kwargs = {'signer_serial': 2} if case == 'unmatched' else {}
    if case == 'ambiguous':
        _, duplicate = signed_block()
        kwargs['extra_certs'] = [duplicate]
    block, _ = signed_block(**kwargs)
    extras = [('META-INF/CERT.RSA', block)]
    if case == 'trailing_unreadable':
        extras += [('META-INF/B.EC', b'bad')]
    r = apk.check_apk(archive(xml(), extras=extras))
    assert 'apps.debug_certificate' not in ids(r)
    assert facts(r)['signer'] == 'Signer not readable here'


@pytest.mark.parametrize('value,info', [(TRUE, True), ('true', True), (FALSE, False), ('false', False), (REF, False), (None, False)])
def test_h14_explicit_cleartext(value, info):
    r = report(app={'usesCleartextTraffic': value})
    assert ('apps.cleartext' in ids(r)) == info
    assert r.level == Level.NO_WARNING_SIGNS


def test_info_only_report_retains_no_warning_and_visible_neutral_evidence():
    r = report(components=[component('service', {'exported': TRUE})], sdk='22',
               permissions=['RECEIVE_BOOT_COMPLETED', 'QUERY_ALL_PACKAGES'], app={'icon': None, 'debuggable': TRUE, 'usesCleartextTraffic': TRUE})
    assert r.level == Level.NO_WARNING_SIGNS and r.reasons[0] == 'No warning signs found'
    assert {'apps.no_launcher', 'apps.package_management', 'apps.old_target_sdk', 'apps.boot_service',
            'apps.icon_label_metadata', 'apps.exported_unguarded', 'apps.debuggable', 'apps.cleartext'} <= ids(r)
    assert all(e.effect == Effect.NEUTRAL for e in r.evidence)
    visible = {f.key: f for f in r.details.facts}
    for e in r.evidence:
        if e.id == 'apps.apk_no_signals':
            continue
        fact = visible['manifest_' + e.id.removeprefix('apps.')]
        assert fact.effect == Effect.NEUTRAL and e.title in fact.value and e.detail in fact.value


@pytest.mark.parametrize('base', ['benign', 'info', 'suspicious', 'likely', 'non-app'])
@pytest.mark.parametrize('loan_access', [None, 'no', 'not_sure', 'yes'])
def test_new_findings_questionnaire_monotonicity(base, loan_access):
    options = {'benign': {}, 'info': {'components': []}, 'suspicious': {'app': {'label': 'Settings'}},
               'likely': {'components': [], 'permissions': ['READ_SMS']}}
    if base == 'likely':
        options[base]['components'] = [service('BIND_ACCESSIBILITY_SERVICE')]
    data = b'bad' if base == 'non-app' else archive(xml(**options[base]))
    before = apk.check_apk(data)
    for source, context in [('play_store', 'other'), ('whatsapp', 'other'), ('website', 'kyc')]:
        after = apk.check_apk(data, Answers(delivery_source=source, context=context, loan_access=loan_access))
        if base == 'non-app':
            assert after == apk.unreadable(apk.NOT_APP)
        else:
            assert LEVEL_RANK[after.level] >= LEVEL_RANK[before.level]
    if loan_access == 'yes' and base != 'non-app':
        after = apk.check_apk(data, loan_access='yes')
        assert LEVEL_RANK[after.level] == min(2, LEVEL_RANK[before.level] + 1)


def test_recognition_never_cancels_new_strong_combination():
    data = archive(xml(components=[service('BIND_ACCESSIBILITY_SERVICE')], permissions=['READ_SMS']))
    before = apk.check_apk(data)
    save_list(apk.RBI_PATH, [{'package': 'com.example.client', 'label': 'Example Client'}])
    after = apk.check_apk(data)
    assert after.level == before.level == Level.LIKELY_SCAM
    assert after.evidence == before.evidence and facts(after)['rbi'] == apk.advice.RBI_RECOGNISED


@pytest.mark.parametrize('limit,at,over', [
    ('MAX_COMPONENTS', 1024, 1025), ('MAX_FILTERS', 2048, 2049), ('MAX_FILTER_ITEMS', 8192, 8193),
])
def test_retention_budget_boundary(limit, at, over):
    def payload(n):
        if limit == 'MAX_COMPONENTS':
            return xml(components=[component('service')] * n)
        if limit == 'MAX_FILTERS':
            return xml(components=[component(filters=[intent()] * n)])
        return xml(components=[component(filters=[intent(['custom'] * n)])])
    assert apk.check_apk(archive(payload(at))).level == Level.NO_WARNING_SIGNS
    assert apk.check_apk(archive(payload(over))) == apk.unreadable()
    assert getattr(fmt, limit) == at


@pytest.mark.parametrize('case', ['depth', 'attributes', 'chunks', 'strings', 'bytes', 'malformed'])
def test_existing_structure_limits_and_fixed_failure(case):
    if case == 'depth':
        child = node('unknown')
        for _ in range(64):
            child = node('unknown', children=[child])
        data = binary_tree(node('manifest', {'package': 'com.example.client'}, [child]))
    elif case == 'attributes':
        data = xml(app={f'custom{i}': 'x' for i in range(257)})
    elif case == 'chunks':
        original = xml(); end = original[-24:]
        namespace = chunk(0x100, 16, struct.pack('<4I', 1, 0xffffffff, 0, 0))
        data = chunk(3, 8, original[8:-24] + namespace * 32768 + end)
    elif case == 'strings':
        data = bytearray(xml()); struct.pack_into('<I', data, 16, 32769); data = bytes(data)
    elif case == 'bytes':
        data = xml() + b'\0' * fmt.MAX_MANIFEST
    else:
        data = xml()[:-1]
    assert apk.check_apk(archive(data)) == apk.unreadable()


@pytest.mark.parametrize('budget', ['MAX_DER_NODES', 'MAX_DER_WORK'])
def test_der_budget_exact_and_shared_across_containers(budget, monkeypatch):
    block, _ = signed_block()
    counter = fmt.DerBudget()
    assert fmt.signer_metadata(block, counter)[1] is True
    used = counter.nodes if budget == 'MAX_DER_NODES' else counter.work
    monkeypatch.setattr(fmt, budget, used)
    assert apk.check_apk(archive(xml(), extras=[('META-INF/A.RSA', block)])).level == Level.SUSPICIOUS
    assert apk.check_apk(archive(xml(), extras=[('META-INF/A.RSA', block), ('META-INF/B.RSA', block)])) == apk.unreadable()
    monkeypatch.setattr(fmt, budget, used - 1)
    assert apk.check_apk(archive(xml(), extras=[('META-INF/A.RSA', block)])) == apk.unreadable()


@pytest.mark.parametrize('kind', ['attributes', 'cn_bytes'])
def test_subject_budget_exhaustion(kind):
    if kind == 'attributes':
        subject = name(tuple(('Other', 12) for _ in range(65)))
    else:
        subject = name((('x' * 1025, 12),))
    block, _ = signed_block(subject=subject)
    assert apk.check_apk(archive(xml(), extras=[('META-INF/A.RSA', block)])) == apk.unreadable()


def test_new_signals_do_not_expose_private_component_or_subject_strings():
    block, _ = signed_block(subject=name((('PRIVATE_SUBJECT', 12),)))
    c = component('service', {'name': 'PRIVATE_COMPONENT', 'permission': 'PRIVATE_PERMISSION', 'exported': TRUE})
    r = apk.check_apk(archive(xml(components=[c]), extras=[('META-INF/A.RSA', block)]))
    assert 'PRIVATE_' not in r.model_dump_json()


def test_l1a_api_no_network_writes_extraction_or_execution(monkeypatch):
    block, _ = signed_block()
    data = archive(xml(components=[service('BIND_ACCESSIBILITY_SERVICE'), receiver('BIND_DEVICE_ADMIN'),
                                 service('BIND_NOTIFICATION_LISTENER_SERVICE')], permissions=['READ_SMS', 'SYSTEM_ALERT_WINDOW']),
                   extras=[('META-INF/A.RSA', block), ('classes.dex', dex(['synthetic string'])), ('resources.arsc', b'not read')])
    def forbidden(*a, **kw):
        raise AssertionError('Forbidden I/O or execution')
    for name_ in ('extract', 'extractall'):
        monkeypatch.setattr(zipfile.ZipFile, name_, forbidden)
    for name_ in ('run', 'Popen', 'call', 'check_call', 'check_output'):
        monkeypatch.setattr(subprocess, name_, forbidden)
    monkeypatch.setattr(os, 'system', forbidden)
    for name_ in ('mkstemp', 'mkdtemp', 'TemporaryFile', 'NamedTemporaryFile', 'SpooledTemporaryFile'):
        monkeypatch.setattr(tempfile, name_, forbidden)
    original_os_open = os.open
    def os_guard(path, flags, *a, **kw):
        assert not flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
        return original_os_open(path, flags, *a, **kw)
    monkeypatch.setattr(os, 'open', os_guard)
    def guard(original):
        def wrapped(path, mode='r', *a, **kw):
            assert not any(c in mode for c in 'wax+')
            return original(path, mode, *a, **kw)
        return wrapped
    monkeypatch.setattr(builtins, 'open', guard(builtins.open))
    monkeypatch.setattr(io, 'open', guard(io.open))
    original = zipfile.ZipFile.open
    read_members = []
    def member(self, info, *a, **kw):
        read_members.append(info.filename)
        assert info.filename in ('AndroidManifest.xml', 'META-INF/A.RSA')
        return original(self, info, *a, **kw)
    monkeypatch.setattr(zipfile.ZipFile, 'open', member)
    with network_gate() as attempts:
        response = TestClient(api.app).post('/api/check?kind=apk', files={'apk': ('synthetic.apk', data)})
    assert response.status_code == 200 and response.json()['level'] == 'likely_scam'
    assert attempts == [] and read_members == ['AndroidManifest.xml', 'META-INF/A.RSA']


@pytest.mark.parametrize('kind,permission,key', [
    ('service', 'BIND_ACCESSIBILITY_SERVICE', 'accessibility'),
    ('receiver', 'BIND_DEVICE_ADMIN', 'device_admin'),
    ('service', 'BIND_NOTIFICATION_LISTENER_SERVICE', 'notification_listener'),
])
@pytest.mark.parametrize('enabled', [TRUE, FALSE, REF])
def test_sensitive_declarations_preserved_with_enabled_state(kind, permission, key, enabled):
    r = report(components=[launcher(), component(kind, {'enabled': enabled, 'permission': 'android.permission.' + permission})])
    assert 'apps.' + key in ids(r) and r.level == Level.SUSPICIOUS


@pytest.mark.parametrize('name_value', [None, REF, ''])
def test_unresolved_component_name_does_not_establish_export_or_launcher(name_value):
    attrs = {'exported': TRUE}
    if name_value is not None:
        attrs['name'] = name_value
    c = node('activity', attrs, [intent([MAIN], [LAUNCHER])])
    r = report(components=[c])
    assert 'apps.launcher_unknown' in ids(r) and 'apps.export_unknown' in ids(r)
    assert 'apps.no_launcher' not in ids(r) and 'apps.exported_unguarded' not in ids(r)


@pytest.mark.parametrize('mode', ['categories', 'mixed'])
def test_actions_and_categories_share_one_budget(mode):
    actions = [] if mode == 'categories' else ['custom'] * 4096
    categories = ['custom'] * (8192 - len(actions))
    at = xml(components=[component(filters=[intent(actions, categories)])])
    over = xml(components=[component(filters=[intent(actions, categories + ['custom'])])])
    assert apk.check_apk(archive(at)).level == Level.NO_WARNING_SIGNS
    assert apk.check_apk(archive(over)) == apk.unreadable()


def test_unmatched_certificate_subject_is_never_examined():
    _, unrelated = signed_block(serial=2, subject=name((('x' * 1025, 12),)))
    block, _ = signed_block(subject=name((('Ordinary Subject', 12),)), extra_certs=[unrelated])
    r = apk.check_apk(archive(xml(), extras=[('META-INF/A.RSA', block)]))
    assert r.level == Level.NO_WARNING_SIGNS and 'apps.debug_certificate' not in ids(r)


@pytest.mark.parametrize('subject', [
    name((('Android Debug', 12),), extras=[b'bad']),
    name((('Android Debug', 12),), extras=[der(0x31, der(0x30, der(6, b'\x55\x04\x03')))]),
])
def test_debug_cn_does_not_override_malformed_subject_tail(subject):
    block, _ = signed_block(subject=subject)
    assert 'apps.debug_certificate' not in ids(apk.check_apk(archive(xml(), extras=[('META-INF/A.RSA', block)])))


def test_l1a_generated_copy_is_formal_and_has_no_verdict_claims():
    import re
    block, _ = signed_block()
    data = archive(xml(sdk='22', app={'label': 'Settings', 'icon': None, 'debuggable': TRUE, 'usesCleartextTraffic': TRUE},
                       components=[service('BIND_ACCESSIBILITY_SERVICE'), receiver('BIND_DEVICE_ADMIN'),
                                   service('BIND_NOTIFICATION_LISTENER_SERVICE'), component('provider', {'exported': TRUE})],
                       permissions=['READ_SMS', 'SEND_SMS', 'SYSTEM_ALERT_WINDOW', 'RECEIVE_BOOT_COMPLETED', 'QUERY_ALL_PACKAGES']),
                   extras=[('META-INF/A.RSA', block)])
    r = apk.check_apk(data)
    assert r.level == Level.LIKELY_SCAM
    assert not re.search(r"\b(safe|genuine|approved|don't|can't|isn't|won't|doesn't)\b", r.model_dump_json(), re.I)
    for e in r.evidence:
        if e.id in {'apps.sms', 'apps.accessibility', 'apps.overlay', 'apps.device_admin'}:
            continue  # older IDs/copy keep their meaning
        assert 'not proof' in e.detail
