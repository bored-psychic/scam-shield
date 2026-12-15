"""KronoDroid real-device recipe v2.1. Each released permission bit maps to an exact manifest permission name.

The component counts (`Activities`, `NrServices`) are excluded because their KronoDroid definition cannot be shown to equal any count our
parser computes: whether activity aliases, disabled components and repeated names count is not stated in anything we hold, and 642 rows
carry the text `None`, so the extractor that made them failed on those APKs. Counting by our own rule would be a guess.

A vector is a plain dict in recipe order; bounded, no I/O, never raises on odd input (an unreadable or empty manifest is all zeros, which
means "no requested permission seen", not "observed absent": callers that care must check the parse first).
"""
import hashlib
import itertools
import json

RECIPE_VERSION = "v2.1"
PERMISSION_PREFIX = "android.permission."
MAX_PERMISSIONS = 4096          # bound on the manifest permission set read by extract_v2

# Permission columns kept, in KronoDroid column order (alphabetical, as released).
PERMISSION_COLUMNS = (
    'ACCEPT_HANDOVER', 'ACCESS_BACKGROUND_LOCATION', 'ACCESS_CHECKIN_PROPERTIES', 'ACCESS_COARSE_LOCATION',
    'ACCESS_FINE_LOCATION', 'ACCESS_LOCATION_EXTRA_COMMANDS', 'ACCESS_MEDIA_LOCATION', 'ACCESS_NETWORK_STATE',
    'ACCESS_NOTIFICATION_POLICY', 'ACCESS_WIFI_STATE', 'ACCOUNT_MANAGER', 'ACTIVITY_RECOGNITION', 'ANSWER_PHONE_CALLS',
    'BATTERY_STATS', 'BIND_ACCESSIBILITY_SERVICE', 'BIND_APPWIDGET', 'BIND_AUTOFILL_SERVICE', 'BIND_CALL_REDIRECTION_SERVICE',
    'BIND_CARRIER_MESSAGING_CLIENT_SERVICE', 'BIND_CARRIER_MESSAGING_SERVICE', 'BIND_CARRIER_SERVICES',
    'BIND_CHOOSER_TARGET_SERVICE', 'BIND_CONDITION_PROVIDER_SERVICE', 'BIND_CONTROLS', 'BIND_DEVICE_ADMIN', 'BIND_DREAM_SERVICE',
    'BIND_INCALL_SERVICE', 'BIND_INPUT_METHOD', 'BIND_MIDI_DEVICE_SERVICE', 'BIND_NFC_SERVICE',
    'BIND_NOTIFICATION_LISTENER_SERVICE', 'BIND_PRINT_SERVICE', 'BIND_QUICK_ACCESS_WALLET_SERVICE', 'BIND_QUICK_SETTINGS_TILE',
    'BIND_REMOTEVIEWS', 'BIND_SCREENING_SERVICE', 'BIND_TELECOM_CONNECTION_SERVICE', 'BIND_TEXT_SERVICE', 'BIND_TV_INPUT',
    'BIND_VISUAL_VOICEMAIL_SERVICE', 'BIND_VOICE_INTERACTION', 'BIND_VPN_SERVICE', 'BIND_VR_LISTENER_SERVICE', 'BIND_WALLPAPER',
    'BLUETOOTH', 'BLUETOOTH_ADMIN', 'BLUETOOTH_PRIVILEGED', 'BODY_SENSORS', 'BROADCAST_PACKAGE_REMOVED', 'BROADCAST_SMS',
    'BROADCAST_STICKY', 'BROADCAST_WAP_PUSH', 'CALL_COMPANION_APP', 'CALL_PHONE', 'CALL_PRIVILEGED', 'CAMERA',
    'CAPTURE_AUDIO_OUTPUT', 'CHANGE_COMPONENT_ENABLED_STATE', 'CHANGE_CONFIGURATION', 'CHANGE_NETWORK_STATE',
    'CHANGE_WIFI_MULTICAST_STATE', 'CHANGE_WIFI_STATE', 'CLEAR_APP_CACHE', 'CONTROL_LOCATION_UPDATES', 'DELETE_CACHE_FILES',
    'DELETE_PACKAGES', 'DIAGNOSTIC', 'DISABLE_KEYGUARD', 'DUMP', 'EXPAND_STATUS_BAR', 'FACTORY_TEST', 'FOREGROUND_SERVICE',
    'GET_ACCOUNTS', 'GET_ACCOUNTS_PRIVILEGED', 'GET_PACKAGE_SIZE', 'GET_TASKS', 'GLOBAL_SEARCH', 'INSTALL_LOCATION_PROVIDER',
    'INSTALL_PACKAGES', 'INSTANT_APP_FOREGROUND_SERVICE', 'INTERACT_ACROSS_PROFILES', 'INTERNET', 'KILL_BACKGROUND_PROCESSES',
    'LOADER_USAGE_STATS', 'LOCATION_HARDWARE', 'MANAGE_DOCUMENTS', 'MANAGE_EXTERNAL_STORAGE', 'MANAGE_OWN_CALLS', 'MASTER_CLEAR',
    'MEDIA_CONTENT_CONTROL', 'MODIFY_AUDIO_SETTINGS', 'MODIFY_PHONE_STATE', 'MOUNT_FORMAT_FILESYSTEMS',
    'MOUNT_UNMOUNT_FILESYSTEMS', 'NFC', 'NFC_PREFERRED_PAYMENT_INFO', 'NFC_TRANSACTION_EVENT', 'PACKAGE_USAGE_STATS',
    'PERSISTENT_ACTIVITY', 'PROCESS_OUTGOING_CALLS', 'QUERY_ALL_PACKAGES', 'READ_CALENDAR', 'READ_CALL_LOG', 'READ_CONTACTS',
    'READ_EXTERNAL_STORAGE', 'READ_INPUT_STATE', 'READ_LOGS', 'READ_PHONE_NUMBERS', 'READ_PHONE_STATE',
    'READ_PRECISE_PHONE_STATE', 'READ_SMS', 'READ_SYNC_SETTINGS', 'READ_SYNC_STATS', 'REBOOT', 'RECEIVE_BOOT_COMPLETED',
    'RECEIVE_MMS', 'RECEIVE_SMS', 'RECEIVE_WAP_PUSH', 'RECORD_AUDIO', 'REORDER_TASKS', 'REQUEST_COMPANION_RUN_IN_BACKGROUND',
    'REQUEST_COMPANION_USE_DATA_IN_BACKGROUND', 'REQUEST_DELETE_PACKAGES', 'REQUEST_IGNORE_BATTERY_OPTIMIZATIONS',
    'REQUEST_INSTALL_PACKAGES', 'REQUEST_PASSWORD_COMPLEXITY', 'RESTART_PACKAGES', 'SEND_RESPOND_VIA_MESSAGE', 'SEND_SMS',
    'SET_ALWAYS_FINISH', 'SET_ANIMATION_SCALE', 'SET_DEBUG_APP', 'SET_PREFERRED_APPLICATIONS', 'SET_PROCESS_LIMIT', 'SET_TIME',
    'SET_TIME_ZONE', 'SET_WALLPAPER', 'SET_WALLPAPER_HINTS', 'SIGNAL_PERSISTENT_PROCESSES', 'SMS_FINANCIAL_TRANSACTIONS',
    'START_VIEW_PERMISSION_USAGE', 'STATUS_BAR', 'SYSTEM_ALERT_WINDOW', 'TRANSMIT_IR', 'UPDATE_DEVICE_STATS', 'USE_BIOMETRIC',
    'USE_FINGERPRINT', 'USE_FULL_SCREEN_INTENT', 'USE_SIP', 'VIBRATE', 'WAKE_LOCK', 'WRITE_APN_SETTINGS', 'WRITE_CALENDAR',
    'WRITE_CALL_LOG', 'WRITE_CONTACTS', 'WRITE_EXTERNAL_STORAGE', 'WRITE_GSERVICES', 'WRITE_SECURE_SETTINGS', 'WRITE_SETTINGS',
    'WRITE_SYNC_SETTINGS'
)

# Android Manifest.permission constant values. References are recorded in features_v2_columns.json.
VERIFIED_NAMES = {
    "ADD_VOICEMAIL": "com.android.voicemail.permission.ADD_VOICEMAIL",
    "READ_VOICEMAIL": "com.android.voicemail.permission.READ_VOICEMAIL",
    "WRITE_VOICEMAIL": "com.android.voicemail.permission.WRITE_VOICEMAIL",
    "INSTALL_SHORTCUT": "com.android.launcher.permission.INSTALL_SHORTCUT",
    "UNINSTALL_SHORTCUT": "com.android.launcher.permission.UNINSTALL_SHORTCUT",
    "SET_ALARM": "com.android.alarm.permission.SET_ALARM"
}
PERMISSION_COLUMNS = tuple(sorted((*PERMISSION_COLUMNS, *VERIFIED_NAMES)))
NAMESPACE_UNPROVEN = ()

KRONODROID_DEFINITION = ("Binary column named by the permission suffix: 1 if the app requests that standard Android permission "
                         "(paper, Table 7), else 0. Source: the released real-device CSV, repository revision c6ec3421.")
OUR_DEFINITION = ("1 if the recorded full permission name is in Manifest.permissions, the set of names in uses-permission "
                  "(and uses-permission-sdk-23 / -sdk-m) of the binary AndroidManifest.xml, matched exactly and case-sensitively; else 0.")

FEATURES = tuple({"name": c, "source": "permission", "full_name": VERIFIED_NAMES.get(c, PERMISSION_PREFIX + c),
                  "kronodroid": KRONODROID_DEFINITION, "ours": OUR_DEFINITION} for c in PERMISSION_COLUMNS)
NAMES = tuple(f["name"] for f in FEATURES)

# group -> why it is not a predictor. Every released column belongs to exactly one group (classify_columns).
EXCLUDED_GROUPS = {
    "identifier_package": "package name: an identifier, never a predictor (it also names the app)",
    "identifier_hash": "file hash: an identifier, never a predictor",
    "label": "the target",
    "family": "family name: a label derived from the target, used only to split data",
    "dynamic_syscall": "289 run-time system-call frequencies (and their total): our parser never runs the app",
    "dynamic_network": "contacted IP count from a run: needs execution (and is constant in the released tables)",
    "virustotal": "VirusTotal fields (detection ratio, scanner count, submission count): they define the label, so they leak it",
    "date": "modification dates of files inside the APK: used for time splits only, never as a predictor",
    "metadata_size": "archive and uncompressed file sizes: not a manifest fact and a known shortcut",
    "metadata_files": "number of files inside the APK: not a manifest fact and a known shortcut",
    "permission_summary": "counts derived from protection levels and custom permissions (normal, dangerous, signature, custom, totals): the mapping is not reproducible exactly",
    "manifest_count": "Activities and NrServices: definition cannot be matched to our parser (aliases, disabled components, duplicates; 642 parse failures)",
    "intent_filter_count": "counts of components with intent filters, their actions and total filters: definitions cannot be matched exactly",
    "permission_unproven_namespace": "six permission columns whose namespace is not shown by the released bare names",
    "unclassified": "a column the recipe has never seen: must be reviewed before anything is added",
}

_NAMED = {
    "Package": "identifier_package", "Malware": "label", "sha256": "identifier_hash", "MalFamily": "family",
    "NrContactedIps": "dynamic_network", "TimesSubmitted": "virustotal", "Scanners": "virustotal", "Detection_Ratio": "virustotal",
    "EarliestModDate": "date", "HighestModDate": "date", "CFileSize": "metadata_size", "UFileSize": "metadata_size",
    "FilesInsideAPK": "metadata_files", "Activities": "manifest_count", "NrServices": "manifest_count",
    "NrIntServices": "intent_filter_count", "NrIntServicesActions": "intent_filter_count", "NrIntActivities": "intent_filter_count",
    "NrIntActivitiesActions": "intent_filter_count", "NrIntReceivers": "intent_filter_count",
    "NrIntReceiversActions": "intent_filter_count", "TotalIntentFilters": "intent_filter_count",
    "nr_permissions": "permission_summary", "normal": "permission_summary", "dangerous": "permission_summary",
    "signature": "permission_summary", "custom_yes": "permission_summary", "nr_custom": "permission_summary", "total_perm": "permission_summary",
}


def classify_columns(columns):
    """{column: group} for a released header. System-call columns are the run between `Malware` and `nr_syscalls`
    (inclusive); permission bits are the run between `nr_syscalls` and `nr_permissions`. Anything else unknown is `unclassified`."""
    columns = list(columns)
    groups = {}
    try:
        first, last = columns.index("Malware") + 1, columns.index("nr_syscalls")
        end = columns.index("nr_permissions")
    except ValueError:
        first = last = end = -1
    for position, name in enumerate(columns):
        if name in _NAMED:
            groups[name] = _NAMED[name]
        elif first <= position <= last:
            groups[name] = "dynamic_syscall"
        elif last < position < end:
            groups[name] = "permission_unproven_namespace" if name in NAMESPACE_UNPROVEN else "permission_bit"
        else:
            groups[name] = "unclassified"
    return groups


def recipe_hash():
    """SHA-256 of the canonical JSON of the version and the ordered feature list with its definitions."""
    canonical = json.dumps({"version": RECIPE_VERSION, "features": FEATURES}, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


RECIPE_HASH = recipe_hash()


def extract_v2(manifest):
    """The recipe vector for a parsed manifest (apk_format.Manifest): {feature name: 0 or 1}, in recipe order, always len(NAMES) entries.
    Reads only manifest.permissions; anything unreadable counts as no permissions."""
    try:
        names = frozenset(p for p in itertools.islice(manifest.permissions, MAX_PERMISSIONS) if isinstance(p, str))
    except (AttributeError, TypeError):
        names = frozenset()
    return {f["name"]: int(f["full_name"] in names) for f in FEATURES}
