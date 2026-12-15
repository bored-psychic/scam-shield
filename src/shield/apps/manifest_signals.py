"""L1a policy over bounded manifest structure; no resources or code are read."""
from shield.apps.apk_assessment import ACCESSIBILITY_COMPANIONS, observations

MAIN = 'android.intent.action.MAIN'
LAUNCHER = 'android.intent.category.LAUNCHER'
SMS_RECEIVED = 'android.provider.Telephony.SMS_RECEIVED'
ACCESSIBILITY = 'android.permission.BIND_ACCESSIBILITY_SERVICE'
ADMIN = 'android.permission.BIND_DEVICE_ADMIN'
NOTIFICATION = 'android.permission.BIND_NOTIFICATION_LISTENER_SERVICE'
SMS_PERMISSIONS = {'READ_SMS', 'RECEIVE_SMS', 'SEND_SMS', 'RECEIVE_MMS', 'RECEIVE_WAP_PUSH'}
# Explicit Android runtime-dangerous permission families used only for H4.
DANGEROUS_PERMISSIONS = SMS_PERMISSIONS | {
    'READ_CONTACTS', 'WRITE_CONTACTS', 'GET_ACCOUNTS', 'READ_CALENDAR', 'WRITE_CALENDAR',
    'READ_CALL_LOG', 'WRITE_CALL_LOG', 'PROCESS_OUTGOING_CALLS', 'READ_PHONE_STATE',
    'READ_PHONE_NUMBERS', 'CALL_PHONE', 'ANSWER_PHONE_CALLS', 'ACCEPT_HANDOVER',
    'ADD_VOICEMAIL', 'USE_SIP', 'CAMERA', 'RECORD_AUDIO', 'BODY_SENSORS',
    'BODY_SENSORS_BACKGROUND', 'ACTIVITY_RECOGNITION', 'ACCESS_FINE_LOCATION',
    'ACCESS_COARSE_LOCATION', 'ACCESS_BACKGROUND_LOCATION', 'READ_EXTERNAL_STORAGE',
    'WRITE_EXTERNAL_STORAGE', 'READ_MEDIA_IMAGES', 'READ_MEDIA_VIDEO', 'READ_MEDIA_AUDIO',
    'READ_MEDIA_VISUAL_USER_SELECTED', 'BLUETOOTH_SCAN', 'BLUETOOTH_CONNECT',
    'BLUETOOTH_ADVERTISE', 'NEARBY_WIFI_DEVICES', 'POST_NOTIFICATIONS',
}
SYSTEM_NAMES = {'system update', 'google services', 'settings', 'android system', 'play services'}


def permission_support(names):
    """Normalize fixed full names from requested declarations and recipe bits."""
    result = set()
    for name in names:
        if name.startswith('android.permission.'):
            short = name.removeprefix('android.permission.')
            if short in SMS_PERMISSIONS:
                result.add(('sms_permission', short))
                continue
            if short in ('READ_CONTACTS', 'WRITE_CONTACTS'):
                result.add(('contacts_permission', short))
                continue
            if short in ('REQUEST_DELETE_PACKAGES', 'QUERY_ALL_PACKAGES'):
                result.add(('package_management', short))
                continue
            if short == 'SYSTEM_ALERT_WINDOW':
                result.add(('overlay_permission', short))
                continue
        result.add(('requested_permission', name))
    return frozenset(result)


def android_support(names):
    return permission_support('android.permission.' + name for name in names)


def bind_support(manifest, name, observed):
    key = 'android.permission.' + name
    return (permission_support((key,)) if key in manifest.permissions else frozenset()) | observed.get(key, frozenset())


def _and(a, b):
    if a is False or b is False:
        return False
    return True if a is True and b is True else None


def findings(manifest, permissions, capabilities):
    """Yield (ID, title, detail, tier, support). INFO never raises the result.

    A constant number of passes over bounded lists; alias lookup uses an index.
    Unknown resource values never establish an effective exported/launcher state.
    """
    app = manifest.application
    components = manifest.components
    sdk = manifest.target_sdk_value.integer()
    if sdk is None and manifest.target_sdk_value.kind == 'absent':
        effective_sdk = manifest.min_sdk_value.integer()
    else:
        effective_sdk = sdk
    if effective_sdk is not None and effective_sdk < 0:
        effective_sdk = None
    app_enabled = app.enabled.boolean(True)
    activities = {}
    def qualify(value):
        if value.kind != 'string' or not value.value:
            return None
        name = value.value
        return manifest.package + name if name.startswith('.') else (manifest.package + '.' + name if '.' not in name else name)
    for c in components:
        if c.kind == 'activity':
            name = qualify(c.name)
            if name is not None:
                activities.setdefault(name, []).append(c)
    def target(c):
        matches = activities.get(qualify(c.target), [])
        return matches[0] if len(matches) == 1 else None
    def enabled(c):
        state = _and(app_enabled, c.enabled.boolean(True))
        if state is not False and qualify(c.name) is None:
            state = None
        if c.kind == 'activity-alias' and state is not False:
            t = target(c)
            # A missing/ambiguous target or a target with uncertain/disabled state
            # cannot establish launchability here. Do not infer hiding from it.
            if t is None or t.enabled.boolean(True) is not True:
                return None
        return state
    def guard(c):
        permission = c.permission
        if permission.kind == 'absent' and c.kind == 'activity-alias':
            t = target(c)
            if t is None:
                return None
            permission = t.permission
        if permission.kind == 'absent':
            permission = app.permission
        if permission.kind == 'absent':
            return False
        if permission.kind == 'string':
            return bool(permission.value)
        return None
    launcher = False
    exported = False; export_unknown = False; alias_metadata = False
    notification = False
    sms_priority = False
    for c in components:
        name = c.permission.text()
        if c.kind in ('service', 'receiver') and name in (ACCESSIBILITY, ADMIN):
            family = 'accessibility_service' if name == ACCESSIBILITY else 'device_admin'
            capabilities[name] = capabilities.get(name, frozenset()) | observations(family, c.kind)
        notification |= c.kind == 'service' and name == NOTIFICATION
        if not sms_priority and 'RECEIVE_SMS' in permissions and c.kind == 'receiver':
            sms_priority = any(SMS_RECEIVED in f.actions and f.priority.integer() is not None
                               and f.priority.integer() >= 999 for f in c.filters)
        state = enabled(c)
        if c.kind in ('activity', 'activity-alias') and state is not False:
            for f in c.filters:
                if MAIN in f.actions and LAUNCHER in f.categories:
                    candidate = state
                elif f.unresolved:
                    candidate = None
                else:
                    continue
                if candidate is True:
                    launcher = True
                elif launcher is False:
                    launcher = None
        if c.kind == 'activity-alias' and (c.enabled.boolean() is False or c.icon.kind == 'absent' or
                                          (c.icon.kind == 'string' and not c.icon.value) or c.icon.kind == 'null'):
            alias_metadata = True
        if state is False:
            continue
        exposure = c.exported.boolean()
        if c.exported.kind == 'absent':
            if c.kind == 'provider':
                exposure = effective_sdk <= 16 if effective_sdk is not None else None
            elif not c.filters:
                exposure = False
            elif effective_sdk is not None and effective_sdk < 31:
                exposure = True
        protection = guard(c)
        if c.kind == 'provider':
            # Per-operation provider guards override the general permission.
            guards = []
            for value in (c.read_permission, c.write_permission):
                guards.append(protection if value.kind == 'absent' else
                              bool(value.value) if value.kind == 'string' else None)
            protection = False if False in guards else (True if all(g is True for g in guards) else None)
        if state is True and exposure is True and protection is False:
            exported = True
        elif exposure is not False and (state is None or exposure is None or protection is None):
            export_unknown = True
    access = capabilities.get(ACCESSIBILITY, frozenset()) & observations('accessibility_service', 'service')
    admin = capabilities.get(ADMIN, frozenset()) & observations('device_admin', 'receiver')
    listener = observations('notification_listener', 'service') if notification else frozenset()
    interception = frozenset()
    if {'SEND_SMS', 'READ_SMS'} <= permissions:
        interception |= android_support(('SEND_SMS', 'READ_SMS'))
    if sms_priority:
        interception |= android_support(('RECEIVE_SMS',)) | observations('sms_receiver_priority', 'high')
    absent_launcher = observations('no_launcher', 'absent')
    def item(key, title, detail, tier='info', *, support=None):
        return key, title, detail + ' This is a warning sign, not proof of behaviour.', tier, (
            observations('finding', key) if support is None else support)
    if launcher is False:
        yield item('no_launcher', 'No enabled home-screen launcher is declared.',
                   'No enabled activity or alias has MAIN and LAUNCHER together in one intent filter. Some background apps have no launcher.',
                   support=absent_launcher)
        if access or admin or listener or interception:
            yield item('hidden_sensitive', 'No launcher is combined with sensitive declared capabilities.',
                       'The absence of a launcher accompanies accessibility, device administration, notification access or SMS-interception declarations.', 'suspicious',
                       support=absent_launcher | access | admin | listener | interception)
    elif launcher is None:
        yield item('launcher_unknown', 'Home-screen launcher availability could not be established.',
                   'Unresolved values or alias targets prevent a reliable enabled-launcher determination. Hiding is not inferred.')
    label = app.label
    if label.kind == 'string' and (len(label.value.strip()) <= 1 or ' '.join(label.value.casefold().split()) in SYSTEM_NAMES):
        yield item('unusual_label', 'The literal app label is unusually short or resembles a system name.',
                   'An explicitly blank, one-character or listed system-style label can make an app harder to identify.', 'suspicious')
    management = android_support(permissions & {'REQUEST_DELETE_PACKAGES', 'QUERY_ALL_PACKAGES'})
    if management:
        yield item('package_management', 'The manifest requests package removal or broad app visibility.',
                   'These declarations can support removal prompts or visibility of installed packages; access may be restricted by Android.', support=management)
        if access:
            yield item('accessibility_packages', 'Accessibility and package-management declarations occur together.',
                       'Screen interaction access combined with package removal or broad visibility increases concern.', 'suspicious', support=access | management)
    if sdk is not None and 0 <= sdk < 23:
        old_sdk = observations('old_target_sdk', sdk)
        yield item('old_target_sdk', 'The manifest targets an Android API below 23.',
                   'Older target settings can change permission handling depending on the Android release.', support=old_sdk)
        if permissions & DANGEROUS_PERMISSIONS:
            yield item('old_target_dangerous', 'An old target SDK is combined with sensitive permissions.',
                       'The numeric target below 23 accompanies at least one documented dangerous-permission declaration.', 'suspicious',
                       support=old_sdk | android_support(permissions & DANGEROUS_PERMISSIONS))
    if 'RECEIVE_BOOT_COMPLETED' in permissions and any(c.kind == 'service' for c in components):
        yield item('boot_service', 'Boot reception and a service are declared together.',
                   'This combination can support background persistence after restart. Service start-up was not observed.',
                   support=android_support(('RECEIVE_BOOT_COMPLETED',)) | observations('finding', 'boot_service'))
    if (alias_metadata or app.icon.kind in ('absent', 'null') or
            (app.icon.kind == 'string' and not app.icon.value.strip()) or app.label.kind in ('absent', 'null')):
        yield item('icon_label_metadata', 'Some launcher identity metadata is missing or an alias is disabled.',
                   'An alias may omit its own icon and inherit one from its target or application. Missing application icon or label metadata does not prove hiding.')
    if access and permissions & {'SYSTEM_ALERT_WINDOW', 'READ_SMS'}:
        sensitive = android_support(permissions & {'SYSTEM_ALERT_WINDOW', 'READ_SMS', 'RECEIVE_SMS'})
        companions = [name for key, name in ACCESSIBILITY_COMPANIONS.items() if key in sensitive]
        requested = ' and '.join(companions)
        if len(companions) == 3:
            requested = f'{companions[0]}, {companions[1]}, and {companions[2]}'
        yield item('accessibility_sensitive', 'Accessibility and sensitive permissions are declared together.',
                   'The declared accessibility service could interact with screens. '
                   f'The manifest also requests permission to {requested}.', 'likely', support=access | sensitive)
    if admin and launcher is False:
        yield item('admin_hidden', 'Device administration is combined with no enabled launcher.',
                   'A declared device-admin receiver without a launcher can make identification and removal more difficult.', 'likely',
                   support=admin | absent_launcher)
    if notification:
        yield item('notification_listener', 'The manifest declares a notification-listener service.',
                   'Notification access may expose verification messages if the user grants it; no message access or OTP theft was observed.', 'suspicious', support=listener)
        if permissions & SMS_PERMISSIONS:
            yield item('notification_sms', 'Notification access and SMS permissions are declared together.',
                       'Notifications may expose verification messages, while SMS permissions add a separate message-access capability.', 'likely',
                       support=listener | android_support(permissions & SMS_PERMISSIONS))
    if interception:
        yield item('sms_interception', 'The manifest declares an SMS-interception permission combination.',
                   'It requests RECEIVE_SMS with an SMS_RECEIVED filter priority of at least 999, or combines SEND_SMS and READ_SMS. Delivery and access depend on Android.', 'suspicious', support=interception)
    if exported:
        yield item('exported_unguarded', 'An enabled component is exported without a declared permission guard.',
                   'The supported metadata declares external exposure with no effective permission guard for at least one component entry or provider operation. Inherited guards were considered; other Android restrictions may apply.')
    if export_unknown:
        yield item('export_unknown', 'Some component exposure could not be established.',
                   'Unresolved enabled, exported, SDK, alias or permission values prevent an effective-export conclusion for those components.')
    if app.debuggable.boolean(False) is True:
        if app.test_only.boolean(False) is False:
            yield item('debuggable', 'Debugging is enabled without a declared test-only configuration.',
                       'The application declares debuggable=true and does not establish testOnly=true. This does not establish the developer’s intent.')
        elif app.test_only.boolean() is None:
            yield item('debug_configuration_unknown', 'The debug configuration has an unresolved test-only value.',
                       'Debugging is declared, but the test-only configuration cannot be determined.')
    if manifest.debug_signer:
        yield item('debug_certificate', 'Signer-certificate metadata uses the standard Android debug common name.',
                   'The matched signer certificate has the exact subject common name Android Debug. This does not establish publisher identity or verify signature authenticity.', 'suspicious',
                   support=observations('signer_metadata', 'readable') | observations('finding', 'debug_certificate'))
    if app.cleartext.boolean() is True:
        yield item('cleartext', 'The application explicitly allows cleartext network traffic.',
                   'The declared setting permits unencrypted traffic where Android policy allows it; no network traffic was observed.')
