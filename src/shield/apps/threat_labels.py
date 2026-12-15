"""Lv1b: the approved APK threat categories (docs/plans/apk_levels.md 3.1) and the evidence-id mapping. Pure data; no I/O."""
from dataclasses import dataclass
from types import MappingProxyType
from typing import Iterable, Literal

Stage = Literal['indicator', 'detector']
RAISING_TIERS = frozenset(('suspicious', 'likely'))


@dataclass(frozen=True)
class Category:
    id: str
    name: str
    definition: str
    stage: Stage = 'indicator'


CATEGORIES: tuple[Category, ...] = (
    Category('loan_predatory', 'Predatory loan app signs',
             'Loan app that is unlisted, asks for invasive access, or asks for fees first'),
    Category('gambling_real_money', 'Real-money gambling signs',
             'Betting, satta, colour prediction or real-money rummy, with deposit or withdrawal'),
    Category('phishing_impersonation', 'Impersonation signs', "Copies a known app's name or identity"),
    Category('sms_otp_theft', 'SMS or OTP interception signs', 'Reads, intercepts or forwards SMS or notifications'),
    Category('spyware_data_theft', 'Personal-data collection signs',
             'Collects contacts, call logs or media and has an outbound channel'),
    Category('banking_overlay', 'Screen-control signs',
             'Accessibility or overlay abuse that can read or cover other apps'),
    Category('dropper_loader', 'Hidden-installer signs', 'Loads or installs code after installation'),
    Category('device_control', 'Device-control signs',
             'Hides itself, persists, administers the device, or uses root or a shell'),
    Category('adware_riskware', 'Adware or riskware (model only)', 'Dataset category only; no runtime rule'),
    Category('code_not_visible', 'Code could not be inspected', 'Protected or opaque code'),
)
IDS: tuple[str, ...] = tuple(c.id for c in CATEGORIES)


class UnknownEvidenceId(KeyError):
    """An evidence id, or a tier of a tier-dependent id, with no mapping."""


_BY_CATEGORY = {
    'loan_predatory': ('loan_profile', 'rbi_unlisted', 'dex_contacts_network', 'loan_answer',
                       'advance_fee_answer', 'loan_disguised'),
    'gambling_real_money': ('gambling_keywords', 'gambling_source', 'deposit_answer', 'dex_webview',
                            'gambling_disguised', 'gambling_name_weak', 'gambling_content',
                            'gambling_content_partial', 'gambling_code_strings'),
    'phishing_impersonation': ('brand_package_mismatch', 'copycat', 'signer_mismatch', 'unusual_label', 'disguised_name'),
    'sms_otp_theft': ('sms', 'sms_interception', 'notification_listener', 'notification_sms', 'dex_sms'),
    'spyware_data_theft': ('contacts_sms', 'dex_telegram', 'dex_destination', 'dex_clipboard_upi'),
    'banking_overlay': ('accessibility', 'overlay', 'accessibility_sensitive', 'dex_accessibility_overlay',
                        'accessibility_packages'),
    'dropper_loader': ('install', 'privileged_install', 'dex_loading', 'package_management'),
    'device_control': ('no_launcher', 'hidden_sensitive', 'device_admin', 'admin_hidden', 'boot_service',
                       'dex_control', 'dex_shell'),
    'code_not_visible': ('packed_library', 'packed_assets', 'code_visibility'),
}
# Supporting information: findings that describe the file or how it arrived but name no approved threat.
_SUPPORTING = ('apk_unreadable', 'label_package_mismatch', 'launcher_unknown', 'old_target_sdk',
               'old_target_dangerous', 'icon_label_metadata', 'exported_unguarded', 'export_unknown',
               'debuggable', 'debug_configuration_unknown', 'debug_certificate', 'cleartext',
               'ap11_context', 'delivery', 'ap11_filename', 'source_unknown', 'permission_profile',
               'hash_malicious', 'apk_no_signals', 'unexpected_name', 'signature_invalid', 'permission_flood')

_mapping = {'apps.' + key: category for category, keys in _BY_CATEGORY.items() for key in keys}
_mapping.update({'apps.' + key: None for key in _SUPPORTING})
assert len(_mapping) == 70, len(_mapping)
# Every id of docs/plans/apk_lv1b_design.md Table A, keyed 'apps.<id>'. Value: a category id, or None = supporting
# information. TIER_RULES keeps informational WebView evidence out of the category.
MAPPING = MappingProxyType(_mapping)
TIER_RULES = MappingProxyType({
    'apps.brand_package_mismatch': MappingProxyType({'likely': 'phishing_impersonation'}),
    'apps.dex_webview': MappingProxyType({'likely': 'gambling_real_money',
                                         'suspicious': 'gambling_real_money', 'info': None}),
})


def category_of(evidence_id: str, tier: str) -> str | None:
    """Raises UnknownEvidenceId for an id not in MAPPING, or a tier a TIER_RULES entry does not list."""
    if evidence_id not in MAPPING:
        raise UnknownEvidenceId(f'{evidence_id} ({tier})')
    rule = TIER_RULES.get(evidence_id)
    if rule is not None:
        if tier not in rule:
            raise UnknownEvidenceId(f'{evidence_id} ({tier})')
        return rule[tier]
    return MAPPING[evidence_id]


_NAMES = {c.id: c.name for c in CATEGORIES}


def name_of(category_id: str) -> str:
    return _NAMES[category_id]


def names() -> tuple[tuple[str, str], ...]:
    return tuple((c.id, c.name) for c in CATEGORIES)


def supporting_ids() -> frozenset[str]:
    """Ids whose MAPPING value is None, including only always-uncategorised findings."""
    return frozenset(i for i, category in MAPPING.items() if category is None)


def categories_found(records: Iterable) -> tuple[str, ...]:
    """The categories with at least one Suspicious or Likely record, each once, in IDS order. Info-tier records never count."""
    found = {r.category for r in records if r.tier in RAISING_TIERS and r.category is not None}
    return tuple(i for i in IDS if i in found)
