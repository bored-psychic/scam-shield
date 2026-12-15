"""Version 1 of the fixed framework reference and string evidence vocabulary."""

VERSION = 1

# Each owner links to its Android reference page. Match the entire owner and name.
OWNERS = (
    ('dex_sms', 'android/telephony/SmsManager', 'sendTextMessage sendMultipartTextMessage sendDataMessage'),
    ('dex_loading', 'dalvik/system/DexClassLoader', '<init>'),
    ('dex_loading', 'dalvik/system/InMemoryDexClassLoader', '<init>'),
    ('dex_loading', 'dalvik/system/PathClassLoader', '<init>'),
    ('dex_loading', 'java/lang/System', 'load loadLibrary'),
    ('dex_shell', 'java/lang/Runtime', 'exec'),
    ('dex_shell', 'java/lang/ProcessBuilder', 'start'),
    ('dex_control', 'android/app/admin/DevicePolicyManager', 'lockNow wipeData resetPassword'),
    ('dex_control', 'android/content/pm/PackageManager',
     'setComponentEnabledSetting getInstalledPackages getInstalledApplications'),
    ('dex_clipboard_upi', 'android/content/ClipboardManager', 'getPrimaryClip addPrimaryClipChangedListener'),
    ('dex_accessibility_overlay', 'android/view/WindowManager', 'addView'),
    ('dex_accessibility_overlay', 'android/accessibilityservice/AccessibilityService',
     'performGlobalAction getRootInActiveWindow'),
    ('dex_webview', 'android/webkit/WebView', 'loadUrl addJavascriptInterface'),
    ('dex_contacts_network', 'android/content/ContentResolver', 'query'),
)
API_GROUP = {('L' + owner + ';', name): group for group, owner, names in OWNERS for name in names.split()}
REFERENCE = {owner: 'https://developer.android.com/reference/' + owner for _, owner, _ in OWNERS}

TERMS = {
    'dex_sms': ('SmsManager', 'sendTextMessage', 'Telephony$Sms', 'SMS_RECEIVED'),
    'dex_loading': ('DexClassLoader', 'InMemoryDexClassLoader', 'PathClassLoader', 'java/lang/System',
                    'System.loadLibrary', 'loadLibrary', 'load', '/sdcard/', '/storage/', '/data/user/'),
    'dex_shell': ('su', '/system/bin/sh', 'Runtime.exec', 'java/lang/Runtime', 'exec'),
    'dex_control': ('getInstalledPackages', 'setComponentEnabledSetting', 'DevicePolicyManager', 'lockNow', 'wipeData'),
    'dex_clipboard_upi': ('ClipboardManager', 'upi://', 'upi.pay'),
    'dex_accessibility_overlay': ('AccessibilityService', 'onAccessibilityEvent', 'AccessibilityEvent',
                                  'TYPE_APPLICATION_OVERLAY', 'SYSTEM_ALERT_WINDOW'),
    'dex_webview': ('WebView', 'loadUrl', 'https_url'),
    'dex_contacts_network': ('ContactsContract', 'okhttp', 'HttpURLConnection', 'java/net/URLConnection', 'java/net/Socket'),
    'dex_telegram': ('api.telegram.org/bot',),
    'dex_destination': ('raw_ip_url', 'shortener_url'),
}
