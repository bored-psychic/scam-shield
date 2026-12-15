"""L2b warning combinations over bounded markers and directory metadata only."""

from shield.apps import dex_strings
from shield.apps.apk_assessment import observations
from shield.apps.behaviour_terms import OPAQUE_MIN_BYTES, TINY_CLASSES
from shield.apps.manifest_signals import SMS_PERMISSIONS, android_support


def _opaque_assets(manifest):
    return (manifest.dex.classes <= TINY_CLASSES and manifest.opaque_bytes >= OPAQUE_MIN_BYTES
            and manifest.opaque_bytes >= 4 * manifest.dex_bytes)


def protected(manifest):
    return manifest.packer_library or _opaque_assets(manifest)


def findings(manifest, permissions, manifest_support, gambling_support, loan_support, profile_support):
    hits = manifest.dex.counts

    def markers(*terms):
        return observations('dex_marker', *(term for term in terms if hits.get(term, 0) > 0))

    def urls(role):
        return observations('dex_url', *(mask for mask in manifest.dex.url_masks if mask & role))

    def item(key, title, detail, tier='suspicious', *, support):
        return key, title, detail + ' These static clues are warning signs, not proof of behaviour.', tier, support

    sms_or_contacts = android_support(permissions & (SMS_PERMISSIONS | {'READ_CONTACTS', 'WRITE_CONTACTS'}))
    interception = manifest_support.get('sms_interception', frozenset())
    telegram = markers(dex_strings.TELEGRAM_MARKER)
    endpoint = urls(dex_strings.URL_TELEGRAM)
    if manifest.dex.telegram_outside_url or not endpoint:
        endpoint |= telegram
    if telegram:
        yield item('dex_telegram', 'The code strings contain a Telegram bot endpoint clue.',
                   'A bot endpoint can support outbound data transfer; no connection or transfer was observed.',
                   'likely' if sms_or_contacts else 'suspicious', support=endpoint | sms_or_contacts)
    destination = markers('raw_ip_url', 'shortener_url')
    if destination:
        addresses = urls(dex_strings.URL_IP | dex_strings.URL_SHORTENER) or destination
        yield item('dex_destination', 'The code strings contain an IP-address URL or a hand-listed shortener.',
                   'Only the URL text was parsed. No host was contacted and no destination was opened.',
                   'suspicious' if telegram or interception else 'info',
                   support=addresses | endpoint | interception | observations('finding', 'dex_destination'))
    storage = markers('/sdcard/', '/storage/', '/data/user/')
    loader = markers('DexClassLoader', 'InMemoryDexClassLoader')
    path = markers('PathClassLoader')
    if path and storage:
        loader |= path | storage
    system = markers('java/lang/System', 'System.loadLibrary')
    load = markers('loadLibrary', 'load', 'System.loadLibrary')
    if system and load and storage:
        loader |= system | load | storage
    if loader:
        yield item('dex_loading', 'The code strings suggest loading code or native libraries later.',
                   'Loader names, or loader and storage-path strings, occur in the supported string tables.', support=loader)
    sms = markers('SmsManager', 'sendTextMessage', 'Telephony$Sms', 'SMS_RECEIVED')
    if interception and sms:
        yield item('dex_sms', 'SMS API strings accompany manifest interception declarations.',
                   'Both the string-table clues and the manifest SMS-interception combination are present.', 'likely',
                   support=interception | sms)
    clipboard, upi = markers('ClipboardManager'), markers('upi://', 'upi.pay')
    if clipboard and upi:
        yield item('dex_clipboard_upi', 'Clipboard and UPI strings occur together.',
                   'This combination may support reading payment identifiers; replacement or hijacking was not observed.',
                   support=clipboard | upi)
    access = manifest_support.get('accessibility', frozenset())
    service = markers('AccessibilityService')
    access_events = markers('onAccessibilityEvent', 'AccessibilityEvent')
    overlay = markers('TYPE_APPLICATION_OVERLAY', 'SYSTEM_ALERT_WINDOW')
    if access and service and access_events and overlay:
        yield item('dex_accessibility_overlay', 'Accessibility event and overlay strings accompany accessibility access.',
                   'The manifest and string-table clues occur together; granted access and screen activity are not established.',
                   'likely', support=access | service | access_events | overlay)
    control = markers('getInstalledPackages', 'setComponentEnabledSetting')
    policy, actions = markers('DevicePolicyManager'), markers('lockNow', 'wipeData')
    if policy and actions:
        control |= policy | actions
    if control:
        yield item('dex_control', 'The code strings mention app visibility, component control or device-policy actions.',
                   'Such interfaces can support app enumeration, hiding or device control; legitimate apps can also use them.',
                   support=control)
    shell = markers('su', '/system/bin/sh', 'Runtime.exec')
    runtime, execute = markers('java/lang/Runtime'), markers('exec')
    if runtime and execute:
        shell |= runtime | execute
    if shell:
        yield item('dex_shell', 'The code strings contain root or shell-execution clues.',
                   'The presence of these strings does not establish that any command was executed.', support=shell)
    small = observations('small_dex', 'class_limit')
    webview, load_url, https = markers('WebView'), markers('loadUrl'), markers('https_url')
    wrapper = (manifest.dex.files > 0 and 0 < manifest.dex.classes <= TINY_CLASSES
               and permissions == {'INTERNET'} and webview and load_url and https)
    if wrapper:
        layout = observations('finding', 'dex_webview') | small | android_support(('INTERNET',))
        yield item('dex_webview', 'A small Internet-only code profile contains WebView and HTTPS clues.',
                   'At most three declared classes and the paired strings suggest a website wrapper; no page was opened.',
                   'likely' if gambling_support else 'info',
                   support=webview | load_url | (urls(dex_strings.URL_HTTPS) or https) | layout | gambling_support)
    contacts = markers('ContactsContract')
    network = markers('okhttp', 'HttpURLConnection', 'java/net/URLConnection', 'java/net/Socket')
    if (loan_support or profile_support) and contacts and network:
        yield item('dex_contacts_network', 'A loan-style profile contains contact-access and network-client strings.',
                   'Contact APIs and a network client occur in the string tables; a contact upload was not observed.',
                   'likely' if profile_support else 'suspicious',
                   support=loan_support | profile_support | contacts | network)
    if manifest.packer_library:
        yield item('packed_library', 'A filename associated with protected code appears in the archive directory.',
                   'Only an exact library basename was checked. The library was not read and the packer is not authenticated.',
                   'info', support=observations('packer_library', 'present'))
    if _opaque_assets(manifest):
        yield item('packed_assets', 'A small code profile is accompanied by large opaque data entries.',
                   'Directory sizes show at least 1 MiB of .dat/.bin entries and at least four times the DEX size. These entries were not read.',
                   'info', support=small | observations('opaque_assets', 'large_relative_to_dex'))
