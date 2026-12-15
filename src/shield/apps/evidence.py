"""Lv1b: one internal EvidenceRecord per APK finding, and the coverage rows of an analysis.

The Report the user sees is rebuilt from these records byte for byte (docs/plans/apk_lv1b_design.md). Nothing here is
serialised in Level 1. Records hold fixed copy and integer counts only, never text taken from the uploaded file.
This module must not import apk, apk_format or gambling_content: it reads the manifest and the content object through
attributes only.
"""
import re
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Literal, get_args

from shield.apps import threat_labels
from shield.contracts import Effect, Evidence

Tier = Literal['info', 'suspicious', 'likely']
Source = Literal['manifest', 'certificate', 'dex_strings', 'resources', 'bundled_text', 'archive_layout',
                 'answers', 'rbi_list', 'catalogue', 'model', 'hash_reputation', 'signature', 'brand_reference']
Scope = Literal['app_code', 'sdk_code', 'unreferenced', 'unknown']
CoverageStatus = Literal['complete', 'partial', 'not_assessed']
TIERS, SOURCE_VALUES, SCOPES, COVERAGE_STATUSES = (get_args(t) for t in (Tier, Source, Scope, CoverageStatus))
PARTS = ('manifest', 'certificate', 'dex_strings', 'resources', 'bundled_text', 'native_libraries',
         'signature_verification', 'dex_structure', 'bundle')
TIER_OF_EFFECT = MappingProxyType({Effect.DANGER: 'likely', Effect.CAUTION: 'suspicious',
                                   Effect.NEUTRAL: 'info', Effect.UNKNOWN: 'info'})   # REASSURING never occurs here
SOURCE_PART = MappingProxyType({'manifest': 'manifest', 'certificate': 'certificate', 'dex_strings': 'dex_strings',
                                'resources': 'resources', 'bundled_text': 'bundled_text', 'archive_layout': None,
                                'answers': None, 'rbi_list': None, 'catalogue': None, 'model': None,
                                'hash_reputation': None, 'signature': 'signature_verification', 'brand_reference': None})
MANIFEST_UNKNOWN_IDS = frozenset(('apps.launcher_unknown', 'apps.export_unknown', 'apps.debug_configuration_unknown'))

_ID_RX = re.compile(r'apps\.[a-z0-9_]+')
_COUNT_KEY_RX = re.compile(r'[a-z_]+')

# Record source of every id (Table A, last column). {'resources', 'bundled_text'} for the two gambling-content ids.
_SOURCES_BY_KEY = {
    'archive_layout': ('apk_unreadable', 'packed_library', 'packed_assets', 'code_visibility', 'apk_no_signals'),
    'catalogue': ('signer_mismatch', 'copycat'),
    'certificate': ('debug_certificate',),
    'rbi_list': ('rbi_unlisted',),
    'brand_reference': ('brand_package_mismatch',),
    'answers': ('ap11_context', 'delivery', 'ap11_filename', 'disguised_name', 'unexpected_name',
                'source_unknown', 'gambling_source', 'loan_answer',
                'deposit_answer', 'advance_fee_answer'),
    'model': ('permission_profile',),
    'hash_reputation': ('hash_malicious',),
    'signature': ('signature_invalid',),
    'dex_strings': ('dex_telegram', 'dex_destination', 'dex_loading', 'dex_sms', 'dex_clipboard_upi',
                    'dex_accessibility_overlay', 'dex_control', 'dex_shell', 'dex_webview', 'dex_contacts_network',
                    'gambling_code_strings'),
}
_sources = {'apps.' + key: frozenset((source,)) for source, keys in _SOURCES_BY_KEY.items() for key in keys}
_sources.update({'apps.gambling_content': frozenset(('resources', 'bundled_text')),
                 'apps.gambling_content_partial': frozenset(('resources', 'bundled_text'))})
_sources.update({i: frozenset(('manifest',)) for i in threat_labels.MAPPING if i not in _sources})
assert set(_sources) == set(threat_labels.MAPPING)
ID_SOURCES = MappingProxyType(_sources)

# Today's Evidence.source strings -> default record source (the strings stay in the Report; the records are accurate).
SHOWN_SOURCES = MappingProxyType({
    'Declared manifest metadata': 'manifest',
    'Readable v1 signer-certificate metadata': 'certificate',
    'Readable signer-certificate metadata': 'certificate',
    'DEX string tables and manifest/directory metadata': 'dex_strings',
    'Supplied answers': 'answers',
    'Browser file name metadata': 'answers',
    'Declared manifest metadata and supplied answers': 'answers',
    'Local public-data permission classifier': 'model',
    'VirusTotal file-hash report': 'hash_reputation',
    'Supported APK content': 'bundled_text',
    'Archive directory metadata': 'archive_layout',
    'APK signature check': 'signature',
    'Declared app details and local reference lists': 'brand_reference',
    None: 'archive_layout',
})
# Ids whose record source differs from SHOWN_SOURCES[shown_source].
SOURCE_OVERRIDES = frozenset(('apps.signer_mismatch', 'apps.copycat', 'apps.rbi_unlisted',
                              'apps.packed_library', 'apps.packed_assets', 'apps.gambling_code_strings',
                              'apps.gambling_content', 'apps.gambling_content_partial'))


def _check_counts(counts):
    if not isinstance(counts, tuple) or len(counts) > 8:
        raise ValueError('counts')
    keys = []
    for pair in counts:
        if not isinstance(pair, tuple) or len(pair) != 2:
            raise ValueError('counts')
        key, value = pair
        if not isinstance(key, str) or not _COUNT_KEY_RX.fullmatch(key) or type(value) is not int or value < 0:
            raise ValueError('counts')
        keys.append(key)
    if keys != sorted(set(keys)):
        raise ValueError('counts')


@dataclass(frozen=True)
class EvidenceRecord:
    id: str                         # 'apps.<key>'
    category: str | None            # threat_labels id, or None = supporting information
    tier: Tier
    source: Source
    title: str                      # fixed copy: the existing Evidence.title (1-120 characters)
    detail: str                     # fixed copy: the existing Evidence.detail ('' allowed)
    tag: str                        # the existing Evidence.tag (1-24 characters)
    effect: Effect                  # the existing Evidence.effect
    shown_source: str | None        # the existing Evidence.source string, byte for byte
    scope: Scope = 'unknown'        # set from a complete instruction walk for DEX findings
    coverage: CoverageStatus | None = None   # None only while analyse_apk is still building; see with_coverage
    counts: tuple[tuple[str, int], ...] = ()  # sorted (key, integer) pairs

    def __post_init__(self):
        if not isinstance(self.id, str) or not _ID_RX.fullmatch(self.id):
            raise ValueError('id')
        if self.effect not in TIER_OF_EFFECT or self.tier != TIER_OF_EFFECT[self.effect]:
            raise ValueError('tier and effect')
        if self.category != threat_labels.category_of(self.id, self.tier):
            raise ValueError('category')
        if self.source not in SOURCE_VALUES or self.source not in ID_SOURCES[self.id]:
            raise ValueError('source')
        if self.scope not in SCOPES or (self.coverage is not None and self.coverage not in COVERAGE_STATUSES):
            raise ValueError('scope or coverage')
        _check_counts(self.counts)
        if not isinstance(self.title, str) or not 1 <= len(self.title) <= 120:
            raise ValueError('title')
        if not isinstance(self.detail, str):
            raise ValueError('detail')
        if not isinstance(self.tag, str) or not 1 <= len(self.tag) <= 24:
            raise ValueError('tag')
        if self.shown_source is not None and not isinstance(self.shown_source, str):
            raise ValueError('shown_source')

    def to_evidence(self) -> Evidence:
        return Evidence(id=self.id, module='apps', effect=self.effect, title=self.title,
                        detail=self.detail, tag=self.tag, source=self.shown_source)


def _make(evidence_id, title, detail, tag, effect, shown_source, origin, coverage):
    if effect not in TIER_OF_EFFECT:
        raise ValueError('effect')
    tier = TIER_OF_EFFECT[effect]
    category = threat_labels.category_of(evidence_id, tier)     # first: an unknown id raises UnknownEvidenceId
    if origin is not None:
        source = origin
    else:
        allowed = ID_SOURCES[evidence_id]
        if len(allowed) != 1:
            raise ValueError('origin required')
        (source,) = allowed
    return EvidenceRecord(id=evidence_id, category=category, tier=tier, source=source, title=title, detail=detail,
                          tag=tag, effect=effect, shown_source=shown_source, coverage=coverage)


def from_signal(key, title, detail, *, strong, info, shown_source, origin=None) -> EvidenceRecord:
    """Mirrors apk.py signal(): info wins over strong."""
    effect = Effect.NEUTRAL if info else Effect.DANGER if strong else Effect.CAUTION
    tag = 'APK information' if info else 'APK warning'
    return _make('apps.' + key, title, detail, tag, effect, shown_source, origin, None)


def from_answer(item: Evidence) -> EvidenceRecord:
    """An engine questionnaire / payment_answers Evidence."""
    if item.module != 'apps' or item.quote is not None or item.span is not None or item.sent is not None:
        raise ValueError('answer evidence')
    return _make(item.id, item.title, item.detail, item.tag, item.effect, item.source, None, None)


def direct(key, title, detail, *, tag, effect, shown_source, coverage=None) -> EvidenceRecord:
    """Construct a record with an explicit tag, effect and coverage."""
    return _make('apps.' + key, title, detail, tag, effect, shown_source, None, coverage)


@dataclass(frozen=True)
class CoverageRow:
    part: str                                  # one of PARTS
    status: CoverageStatus
    counts: tuple[tuple[str, int], ...] = ()   # same rules as EvidenceRecord.counts
    reason: str | None = None

    def __post_init__(self):
        if self.part not in PARTS or self.status not in COVERAGE_STATUSES:
            raise ValueError('coverage row')
        if self.reason is not None and (
                self.status != 'partial'
                or self.reason not in ('malformed', 'unsupported_opcode', 'unsupported', 'budget', 'deadline')):
            raise ValueError('coverage reason')
        _check_counts(self.counts)


def _row(part, status, *, reason=None, **counts):
    return CoverageRow(part, status, tuple(sorted(counts.items())), reason)


def _bundle_row(bundle):
    if bundle is None:
        return _row('bundle', 'not_assessed')
    return _row('bundle', 'complete', apk_entries=bundle.apk_count, configuration_splits=bundle.config_count,
                data_files=bundle.data_count)


def _signature_row(result):
    """Lv3b: the outcome of apk_signature.verify(), read through attributes. No signature (or no result) is not assessed."""
    if result is None or result.outcome == 'no_signature':
        return _row('signature_verification', 'not_assessed')
    return _row('signature_verification', result.status, reason=result.reason, schemes_failed=result.schemes_failed,
                schemes_stripped=result.schemes_stripped, schemes_unchecked=result.schemes_unchecked,
                schemes_verified=result.schemes_verified, signers_checked=result.signers_checked)


def coverage_rows(manifest, hashes, records, *, bundle=None) -> tuple[CoverageRow, ...]:
    """Internal rows in PARTS order. Coverage is about parsing, not detection: complete means every supported member was
    read within budget."""
    ids = {r.id for r in records}
    unresolved = manifest.min_sdk_value.kind in ('resource', 'null') or manifest.target_sdk_value.kind in ('resource', 'null')
    dex = manifest.dex
    content = getattr(manifest, 'gambling_content', None)
    resource_status = getattr(content, 'resource_status', 'absent') if content is not None else 'absent'
    if content is None:
        bundled = _row('bundled_text', 'not_assessed')
    else:
        partial = content.scanned < content.eligible or content.unclassified > 0
        bundled = _row('bundled_text', 'partial' if partial else 'complete', binary=content.binary,
                       eligible=content.eligible, scanned=content.scanned, unclassified=content.unclassified)
    certificate_status = 'complete' if hashes else 'not_assessed'
    if manifest.certificate_reason:
        certificate_status = 'partial'
    native = manifest.native_libraries
    dex_status = 'not_assessed'
    if dex.files:
        dex_status = 'partial' if dex.truncated > 0 or dex.gambling.partial else 'complete'
    rows = (
        _row('manifest', 'partial' if ids & MANIFEST_UNKNOWN_IDS or unresolved else 'complete',
             components=len(manifest.components), permissions=len(manifest.permissions)),
        _row('certificate', certificate_status, reason=manifest.certificate_reason, certificates=len(hashes)),
        _row('dex_strings', dex_status,
             files=dex.files, strings=dex.strings, truncated=dex.truncated),
        _row('resources', resource_status if resource_status in ('complete', 'partial') else 'not_assessed',
             tables=1 if resource_status in ('complete', 'partial') else 0),
        bundled,
        _row('native_libraries', 'partial' if native.partial else 'complete', reason='budget' if native.partial else None,
             abis=len(native.by_abi), distinct_names=native.distinct_names, files=native.files, total_bytes=native.total_bytes),
        _signature_row(getattr(manifest, 'signature', None)),
        CoverageRow('dex_structure', dex.structure.status, reason=dex.structure.reason),
        _bundle_row(bundle),
    )
    return rows


def unreadable_rows(dex_reason=None, *, bundle=None) -> tuple[CoverageRow, ...]:
    rows = tuple(CoverageRow(part, 'partial', reason=dex_reason)
                 if dex_reason and part == 'dex_structure' else _row(part, 'not_assessed')
                 for part in PARTS[:-1])
    return (*rows, _bundle_row(bundle))


def with_coverage(records, rows) -> tuple[EvidenceRecord, ...]:
    """Each record gets the status of the part its source reads; a source outside the file that was consulted in full
    (answers, lists, catalogue, model, hash report, archive directory) is 'complete'."""
    assert tuple(r.part for r in rows) == PARTS
    status = {r.part: r.status for r in rows}
    return tuple(replace(r, coverage=status[SOURCE_PART[r.source]] if SOURCE_PART[r.source] else 'complete')
                 for r in records)
