"""Offline APK metadata policy. Untrusted metadata never grants exemptions."""
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import unicodedata
from difflib import SequenceMatcher

from pii import mask_text
from shield.apps import (advice, apk_bundle, apk_summary, behaviour_signals, brand_identity, catalog, evidence, features_v2, gambling, gambling_content,
                         hash_reputation, lending, manifest_signals, permission_classifier, threat_labels)
from shield.apps.apk_assessment import (
    ApkAnswers, ApkCoverage, ApkFacts, Finding, Gambling, Model, NO_APP_CODE, combine_apk_assessment, observations,
)
from shield.apps.apk_format import ArchiveBudgetExceeded, DexFailure, MAX_BYTES, open_archive, read_apk, read_open_apk
from shield.apps.dex_structure import DexStructure
from shield.apps.framework_apis import TERMS
from shield.apps.context import Answers
from shield.apps.engine import context_evidence, unknown_source_evidence
from shield.contracts import Details, Effect, Fact, Report

RBI_PATH = Path(__file__).resolve().parents[3] / 'data/reference/rbi_digital_lending_apps.json'
RBI_META_MAX_BYTES = 4096
# Lv3b copy NOTE-3B (docs/plans/apk_lv3b_design.md section 10), 916 characters: the Lv1c note (808 characters,
# docs/plans/apk_lv1c_copy.md section 6) with its signature sentence replaced by two sentences.
LIMITATION = ('This check reads the file in memory. It does not install or run the app. It reads the declared manifest, '
              'signer-certificate details, the supported default resource text, supported bundled text files and the list of '
              'native libraries. In code files (DEX) it reads the string tables, the class and method lists, and the instructions '
              'that call methods or load text, within fixed limits; no instruction is run. Other instructions, native library '
              'contents, images and content loaded while the app runs are not read. For an app bundle, only the main app is read. '
              'It checks the v1, v2, v3 and v3.1 signatures where it supports their format and algorithms. A signature that '
              'verifies shows only that the signed contents are unchanged, not who published the app. Permissions and text '
              'matches do not establish how the app behaves. This check cannot establish ownership, lending authorisation or the '
              'absence of harmful behaviour.')
READ_ERROR = 'Could not read this file. Choose an APK with a readable Android manifest.'
SIZE_ERROR = 'Could not read this file. The upload exceeds the 100 MiB in-memory limit.'
NOT_APP = 'This file is not an Android app, so the App file check cannot assess it.'
BUNDLE_NO_BASE = 'This bundle does not identify its main app file.'
BUNDLE_UNCHECKED = 'This bundle does not identify its main app file, so the app itself was not checked.'
DISGUISED_NAME = 'The file name imitates a document or image, but the file is an Android app.'
ZIP_MARKERS = (b'PK\x03\x04', b'PK\x05\x06', b'PK\x07\x08', b'PK\x01\x02', b'PK\x06\x06', b'PK\x06\x07')
DISGUISE_TYPES = {
    'pdf': 'a PDF document', 'jpg': 'a JPG image', 'jpeg': 'a JPEG image', 'png': 'a PNG image',
    'webp': 'a WebP image', 'doc': 'a DOC document', 'docx': 'a DOCX document',
    'xls': 'an XLS spreadsheet', 'xlsx': 'an XLSX spreadsheet', 'ppt': 'a PPT presentation',
    'pptx': 'a PPTX presentation', 'txt': 'a text document', 'mp3': 'an MP3 audio file', 'mp4': 'an MP4 video file',
}
UNEXPECTED_TYPES = frozenset(('zip', 'other', 'none'))
DECLARED_TYPES = frozenset(DISGUISE_TYPES) | UNEXPECTED_TYPES | {'apk', 'xapk', 'apks'}
LOAN_QUESTION = 'Did the app request your contacts, SMS or photos before approving a loan?'
CERTIFICATE_NOTE = ('Certificate metadata was read from the v1 signature files and the APK Signing Block. '
                    'The signature itself was not verified.')
# Lv3b (design section 10): the signer fact's why for the two decided outcomes; CERTIFICATE_NOTE stays for the other two.
CERTIFICATE_NOTE_VERIFIED = ('Certificate metadata was read from the v1 signature files and the APK Signing Block. '
                             'The signature verifies, but a certificate does not identify the publisher.')
CERTIFICATE_NOTE_FAILED = ('Certificate metadata was read from the v1 signature files and the APK Signing Block. '
                           'The signature does not verify.')
SIGNATURE_TITLE = ('The signature does not verify: the file was changed after it was signed, or the signature is forged.')
SIGNATURE_DETAIL = ("A digest or signature in the file fails its check against the file's contents or certificate. "
                    'The check cannot tell who changed the file or why.')
SIGNATURE_SOURCE = 'APK signature check'
BRAND_SOURCE = 'Declared app details and local reference lists'
BRAND_DETAIL = ("An Android package is the identifier declared by the app. The references cover selected apps. "
                "Another app from the same publisher may use a different package. Verify the app through the "
                "provider's official channel before entering credentials or granting sensitive access.")
ANDROID_ABIS = frozenset(('arm64-v8a', 'armeabi', 'armeabi-v7a', 'mips', 'mips64', 'riscv64', 'x86', 'x86_64'))


def _local_entries(path, signers=False):
    """Fixed local paths only; capped read and strict complete-file validation."""
    try:
        with path.open('rb') as stream:
            raw = stream.read(1024*1024+1)
        if len(raw) > 1024*1024:
            return None
        obj = json.loads(raw)
        if not isinstance(obj, dict) or obj.get('version') != 1 or not isinstance(obj.get('apps'), list) or len(obj['apps']) > 5000:
            return None
        for row in obj['apps']:
            if not isinstance(row, dict) or not isinstance(row.get('package'), str) or not re.fullmatch(catalog.PACKAGE, row['package']) or len(row['package']) > 255:
                return None
            if not isinstance(row.get('label'), str) or not 1 <= len(row['label']) <= 255:
                return None
            if signers:
                hashes = row.get('signers_sha256', [])
                if not isinstance(hashes, list) or len(hashes) > 8 or any(not isinstance(h, str) or not re.fullmatch('[0-9a-fA-F]{64}', h) for h in hashes):
                    return None
        packages = [r['package'] for r in obj['apps']]
        if len(set(packages)) != len(packages):
            return None
        return obj['apps']
    except (OSError, ValueError, TypeError, RecursionError):
        return None


def _local_names(path):
    """D38: the export's DLA names (scripts/update_rbi_list.py writes them next to the packages). None when the file or its names list is
    missing or invalid; the lookup then never treats a miss as a lending-app miss (fail closed for the raise, not for the listed check)."""
    try:
        with path.open('rb') as stream:
            raw = stream.read(1024*1024+1)
        if len(raw) > 1024*1024:
            return None
        obj = json.loads(raw)
        names = obj.get('names') if isinstance(obj, dict) and obj.get('version') == 1 else None
        if not isinstance(names, list) or not 1 <= len(names) <= 5000:
            return None
        if any(not isinstance(n, str) or not 1 <= len(n) <= 255 for n in names):
            return None
        return names
    except (OSError, ValueError, TypeError, RecursionError):
        return None


# D38: a Play Store title is usually "Brand: tagline" or "Brand - tagline". The brand before the first ':' or a spaced dash counts as a name.
_BRAND_SPLIT = re.compile(r':|\s[-–—]\s')
BRAND_MIN = 3


def name_keys(value):
    """The lookup keys of one name: the whole name and, when it has a ':' or ' - ' separator, the brand before it (at least 3 letters or digits)."""
    keys = {_name(value)}
    parts = _BRAND_SPLIT.split(value, maxsplit=1)
    if len(parts) == 2 and len(_name(parts[0])) >= BRAND_MIN:
        keys.add(_name(parts[0]))
    return keys - {''}


def _rbi_source():
    """Read only the updater's UTC build timestamp; never display other metadata."""
    fallback = 'Source: RBI directory copy'
    try:
        path = RBI_PATH.with_suffix('.meta.json')
        with path.open('rb') as stream:
            raw = stream.read(RBI_META_MAX_BYTES + 1)
        if len(raw) > RBI_META_MAX_BYTES:
            return fallback
        obj = json.loads(raw)
        stamp = obj.get('built_utc') if isinstance(obj, dict) else None
        if not isinstance(stamp, str) or not re.fullmatch(
                r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\+00:00', stamp):
            return fallback
        built = datetime.fromisoformat(stamp)
        if built > datetime.now(timezone.utc):
            return fallback
        return 'Source: RBI directory, updated ' + built.date().isoformat()
    except (OSError, ValueError, TypeError, RecursionError):
        return fallback


def _name(value):
    return ''.join(c for c in unicodedata.normalize('NFKC', value).casefold() if c.isalnum())[:255]


def copycat(package, label, entries):
    """B1a had no name matcher. Conservative bounded comparison, warning only."""
    for row in entries:
        if package == row['package']:
            continue
        known = _name(row['label']); claimed = _name(label)
        if len(known) >= 4 and claimed and (known in claimed or SequenceMatcher(None, known, claimed, autojunk=False).ratio() >= .88):
            return True
        # Require the same package namespace: a generic last segment is not identity.
        if package.rsplit('.', 1)[0] == row['package'].rsplit('.', 1)[0] and SequenceMatcher(None, package, row['package'], autojunk=False).ratio() >= .9:
            return True
    return False


def _display(value):
    # Metadata is not an HTML/link field. Strip controls/bidi and mask known PII.
    clean = ''.join(c for c in value[:8192] if not unicodedata.category(c).startswith('C'))
    return mask_text(clean)[:512]


def _fact(key, label, value, why=None, status='ok'):
    return Fact(key=key, label=label, value=value, effect=Effect.NEUTRAL,
                status=status, why=why, source='Static APK metadata')


def _native_library_summary(libraries):
    if not libraries.files:
        return 'None'
    abis = libraries.by_abi.keys()
    names = sorted(abis & ANDROID_ABIS)
    unrecognized = len(abis) - len(names)
    if unrecognized:
        names.append(f'{unrecognized} unrecognized')
    files = 'file' if libraries.files == 1 else 'files'
    processors = 'processor type' if len(abis) == 1 else 'processor types'
    return f"{libraries.files} {files} for {len(abis)} {processors} ({', '.join(names)})"


def _unreadable_record(reason, effect=Effect.UNKNOWN):
    return evidence.direct('apk_unreadable', reason, '', tag='File not read', effect=effect,
                           shown_source=None, coverage='not_assessed')


def unreadable(reason=READ_ERROR):
    return _failed(reason, standalone=True).report


COMMON_NAME_WORDS = frozenset('com org net in co app apps android mobile www'.split())


def _name_finding(declared_type, double_extension):
    if double_extension or declared_type in DISGUISE_TYPES:
        detail = ('Names like "invoice.pdf.apk" are a common way to make an app look harmless. '
                  'This is a warning sign, not proof of harm.' if double_extension else
                  f'The file was named as {DISGUISE_TYPES[declared_type]}.')
        return evidence.direct('disguised_name', DISGUISED_NAME, detail, tag='APK warning',
                               effect=Effect.CAUTION, shown_source='Browser file name metadata', coverage='complete')
    if declared_type in UNEXPECTED_TYPES:
        return evidence.direct('unexpected_name', 'The file name does not end in .apk, but the file is an Android app.',
                               '', tag='APK information', effect=Effect.NEUTRAL,
                               shown_source='Browser file name metadata', coverage='complete')
    return None


def _part_count(count, singular, plural):
    return f'{count} {singular if count == 1 else plural}'


def _bundle_fact(bundle, declared_type, checked):
    kind = {'xapk': 'XAPK bundle', 'apks': 'APKS bundle'}.get(declared_type, 'Android app bundle')
    parts = bundle.apk_count + bundle.data_count
    other = parts - (bundle.base is not None)
    value = f"{kind} with {_part_count(parts, 'part', 'parts')}. "
    value += 'The main app was checked' if checked else 'The main app was not checked'
    if not other:
        return _fact('app_bundle', 'App bundle', value + '.')
    split_count = bundle.apk_count - (bundle.base is not None) - bundle.config_count
    breakdown = ', '.join(_part_count(count, singular, plural) for count, singular, plural in (
        (bundle.config_count, 'configuration split', 'configuration splits'),
        (split_count, 'split APK', 'split APKs'),
        (bundle.data_count, 'data file', 'data files'),
    ) if count)
    listed = _part_count(other, 'part', 'parts')
    subject = f'the other {listed}' if bundle.base else f'{listed} in the bundle'
    verb = 'was' if other == 1 else 'were'
    return _fact('app_bundle', 'App bundle', f'{value}; {subject} ({breakdown}) {verb} listed but not checked.')


def _hash_check(data):
    reputation, attempted = hash_reputation.lookup(data)
    value = {'unavailable': hash_reputation.UNAVAILABLE,
             'not_found': 'No hash report found. Static findings still apply.',
             'no_warning': 'The reputation report did not add a warning. Static findings still apply.',
             'malicious': 'The hash reputation report contains malware warnings.'}[reputation]
    fact = Fact(key='hash_reputation', label='Optional hash reputation', value=value,
        effect=Effect.CAUTION if reputation == 'malicious' else Effect.NEUTRAL,
        status='failed' if reputation == 'unavailable' else 'ok',
        source='VirusTotal file-hash report', sent='Only the file SHA-256; never the file or answers.' if attempted else None)
    record = evidence.direct('hash_malicious', value,
        'The provider reports detections for this exact SHA-256. No file was uploaded to the provider.',
        tag='APK warning', effect=Effect.DANGER, shown_source='VirusTotal file-hash report',
        coverage='complete') if reputation == 'malicious' else None
    return fact, record


def _name_words(value):
    tokens = gambling._tokens(value)
    return tuple(tokens[i] for i in range(len(tokens))
                 if len(tokens[i]) >= 3 and tokens[i] not in COMMON_NAME_WORDS)


def _names_differ(label, package):
    # The tokenizer treats package dots as separators and splits camel case.
    label_words = _name_words(label)
    package_words = _name_words(package)
    for i in range(len(label_words)):
        for j in range(len(package_words)):
            if label_words[i] in package_words[j] or package_words[j] in label_words[i]:
                return False
    return True


@dataclass(frozen=True)
class ApkAnalysis:
    """Lv1b: the Report and the internal records and coverage rows it was built from. Not serialised in Level 1."""
    report: Report
    records: tuple
    coverage: tuple
    dex_structure: DexStructure = field(default_factory=DexStructure)
    ranked_reason_ids: tuple[str, ...] = ()
    folded_under: tuple[tuple[str, ...], ...] = ()

    @property
    def categories(self):
        return threat_labels.categories_found(self.records)


# Lv1c (owner decision 3): the requested permissions named in the condition that produced each finding, short names without the
# android.permission. prefix. Mirrors the conditions in analyse_apk(), manifest_signals.findings() and behaviour_signals.findings().
# Only the order of the `permissions` fact uses it; no level, reason or other fact depends on it.
_SMS = ('READ_SMS', 'RECEIVE_SMS')
_CONTACTS = ('READ_CONTACTS', 'WRITE_CONTACTS')
_INVASIVE = ('READ_CALL_LOG', 'WRITE_CALL_LOG', 'READ_EXTERNAL_STORAGE', 'WRITE_EXTERNAL_STORAGE', 'READ_MEDIA_IMAGES',
             'READ_MEDIA_VIDEO', 'READ_MEDIA_VISUAL_USER_SELECTED', 'MANAGE_EXTERNAL_STORAGE', 'CAMERA',
             'ACCESS_FINE_LOCATION', 'ACCESS_COARSE_LOCATION', 'ACCESS_BACKGROUND_LOCATION')
_INTERCEPT = ('SEND_SMS', 'READ_SMS', 'RECEIVE_SMS')
_PACKAGES = ('REQUEST_DELETE_PACKAGES', 'QUERY_ALL_PACKAGES')
PERMISSIONS_BEHIND = {
    'apps.sms': _SMS,
    'apps.accessibility': ('BIND_ACCESSIBILITY_SERVICE',),
    'apps.overlay': ('SYSTEM_ALERT_WINDOW',),
    'apps.device_admin': ('BIND_DEVICE_ADMIN',),
    'apps.install': ('REQUEST_INSTALL_PACKAGES',),
    'apps.privileged_install': ('INSTALL_PACKAGES',),
    'apps.contacts_sms': _CONTACTS + _SMS,
    'apps.loan_profile': _CONTACTS + _SMS + _INVASIVE,
    'apps.sms_interception': _INTERCEPT,
    'apps.hidden_sensitive': _INTERCEPT,
    'apps.notification_sms': tuple(sorted(manifest_signals.SMS_PERMISSIONS)),
    'apps.accessibility_sensitive': ('SYSTEM_ALERT_WINDOW', 'READ_SMS'),
    'apps.package_management': _PACKAGES,
    'apps.accessibility_packages': _PACKAGES,
    'apps.boot_service': ('RECEIVE_BOOT_COMPLETED',),
    'apps.old_target_dangerous': tuple(sorted(manifest_signals.DANGEROUS_PERMISSIONS)),
    'apps.dex_telegram': ('READ_SMS', 'RECEIVE_SMS', 'SEND_SMS', 'RECEIVE_MMS', 'RECEIVE_WAP_PUSH') + _CONTACTS,
    'apps.dex_webview': ('INTERNET',),
}
_ANDROID = 'android.permission.'


def permission_order(requested, records, *, selected):
    """Lv1c section 5: the permissions behind the selected reasons in reason order, then those behind any
    other Suspicious or Likely record in record order, then the rest alphabetically; alphabetical within one finding. The result is
    always a permutation of sorted(requested)."""
    remaining = sorted(requested)
    ordered = []
    selected_ids = {record.id for record in selected}
    raising = [r for r in records if r.id not in selected_ids and r.tier in threat_labels.RAISING_TIERS]
    for record in (*selected, *raising):
        names = {_ANDROID + name for name in PERMISSIONS_BEHIND.get(record.id, ())}
        for permission in [p for p in remaining if p in names]:
            ordered.append(permission)
            remaining.remove(permission)
    return ordered + remaining


def _finish_apk_assessment(findings, facts, coverage, structure, *, observed=ApkFacts(), gambling_facts=Gambling(),
                           model=Model(), answers=ApkAnswers(), requested=(), standalone=False, brand_coverage=None):
    assessment = combine_apk_assessment(tuple(findings), observed, coverage, gambling_facts, model, answers)
    records = tuple(entry.record for entry in assessment.ordered_findings)
    if coverage.unreadable is None:
        records = evidence.with_coverage(records, coverage.rows)
        if requested:
            position = next(i for i, fact in enumerate(facts) if fact.key == 'permissions')
            lines = permission_order(requested, records, selected=assessment.top_reasons)
            facts[position] = facts[position].model_copy(update={'value': '\n'.join(_display(p) for p in lines)})
    if not standalone:
        facts.extend(apk_summary.category_facts(records, assessment.level, selected=assessment.top_reasons))
    if coverage.unreadable is None:
        facts.extend(apk_summary.coverage_facts(coverage.rows))
        if brand_coverage is not None:
            facts.append(apk_summary.brand_coverage_fact(brand_coverage))
    report = Report(module='apps', input='apk', level=assessment.level,
                    evidence=[record.to_evidence() for record in records],
                    reasons=[record.title for record in assessment.top_reasons],
                    advice=advice.advice_for(assessment.level),
                    details=Details(kind='app', title='App file', facts=facts, note=LIMITATION))
    return ApkAnalysis(report, records, coverage.rows, structure,
                       tuple(record.id for record in assessment.top_reasons),
                       tuple(entry.folded_under for entry in assessment.ordered_findings))


def _filename_finding(record):
    return Finding(record, observations('filename_extension', 'outer_upload'))


def _reputation_finding(record):
    return Finding(record, observations('hash_reputation', 'outer_upload'))


def _failed(reason, structure=None, *, bundle=None, declared_type=None, finding=None, reputation=None,
            budget_exceeded=False, standalone=False):
    structure = structure or DexStructure()
    # The public failure adapter has always emitted an Unknown effect, including for caller-supplied reasons.
    neutral = not standalone and reason in (BUNDLE_NO_BASE, BUNDLE_UNCHECKED)
    failure = _unreadable_record(reason, Effect.NEUTRAL if neutral else Effect.UNKNOWN)
    facts = [Fact(key='gambling_assessment', label='Gambling check', value='Could not assess gambling content',
                  why='The file could not be read.', status='failed', effect=Effect.UNKNOWN)]
    if budget_exceeded:
        facts.append(_fact('gambling_coverage', 'Content coverage',
            'Partial. Text members scanned: 0. Eligible count unknown. Binary members skipped: 0. Reason: budget.', status='failed'))
    if bundle is not None:
        facts.append(_bundle_fact(bundle, declared_type, checked=False))
    findings = []
    if finding is not None:
        findings.append(_filename_finding(finding))
    if reputation is not None:
        fact, warning = reputation
        facts.append(fact)
        if warning is not None:
            findings.append(_reputation_finding(warning))
    rows = evidence.unreadable_rows(structure.reason, bundle=bundle)
    return _finish_apk_assessment(findings, facts, ApkCoverage(rows, unreadable=failure), structure,
                                  standalone=standalone)


def check_apk(data, answers: Answers | None = None, loan_access=None, deposit_to_play=None, advance_fee=None,
              hash_lookup=False, *, declared_type=None, double_extension=False):
    """All parser failures become fixed reports; raw input never enters errors."""
    return analyse_apk(data, answers, loan_access, deposit_to_play, advance_fee, hash_lookup,
                       declared_type=declared_type, double_extension=double_extension).report


def analyse_apk(data, answers: Answers | None = None, loan_access=None, deposit_to_play=None, advance_fee=None,
                hash_lookup=False, *, declared_type=None, double_extension=False):
    """check_apk's body: records first, then the Report from them. All parser failures become fixed reports."""
    if not isinstance(data, (bytes, bytearray)) or not data:
        return _failed(READ_ERROR)
    if len(data) > MAX_BYTES:
        return _failed(SIZE_ERROR)
    if not data.startswith(ZIP_MARKERS):
        return _failed(NOT_APP)
    lookup_requested = answers.hash_lookup if answers is not None else hash_lookup
    bundle = None
    name_record = None
    reputation = None
    try:
        archive, cd_start = open_archive(data, allow_empty=True)
        with archive:
            if 'AndroidManifest.xml' in archive.NameToInfo:
                name_record = _name_finding(declared_type, double_extension)
                manifest, hashes = read_open_apk(data, archive, cd_start)
            else:
                bundle = apk_bundle.read_bundle(data, archive, cd_start)
                if bundle is None:
                    return _failed(NOT_APP)
        if bundle is not None:
            name_record = _name_finding(declared_type, double_extension)
            # Consent covers the uploaded bundle, even when its base cannot be checked.
            if lookup_requested:
                reputation = _hash_check(data)
            if bundle.base is None:
                reason = BUNDLE_UNCHECKED if name_record else BUNDLE_NO_BASE
                return _failed(reason, bundle=bundle, declared_type=declared_type,
                               finding=name_record, reputation=reputation)
            manifest, hashes = read_apk(apk_bundle.read_base(data, bundle, cd_start))
    except MemoryError:
        raise   # Lv4b M1: the worker's memory exit (worker.MEMORY_EXIT_CODE), never the unreadable Report
    except DexFailure as exc:
        return _failed(READ_ERROR, exc.structure, bundle=bundle, declared_type=declared_type,
                       finding=name_record, reputation=reputation)
    except ArchiveBudgetExceeded:
        return _failed(READ_ERROR, bundle=bundle, declared_type=declared_type,
                       finding=name_record, reputation=reputation, budget_exceeded=True)
    except Exception:
        return _failed(READ_ERROR, bundle=bundle, declared_type=declared_type,
                       finding=name_record, reputation=reputation)
    findings = []
    def signal(key, title, detail, strong=False, info=False, source="Declared manifest metadata", origin=None, *, support=None):
        record = evidence.from_signal(key, title, detail, strong=strong, info=info, shown_source=source, origin=origin)
        if key in TERMS:
            hits = sum(manifest.dex.counts.get(term, 0) for term in TERMS[key])
            structure = manifest.dex.structure
            record = replace(record, scope=structure.scope(key),
                             counts=(('app_sites', structure.app_sites[key]),
                                     ('method_refs', structure.group_counts[key]),
                                     ('sdk_libraries', len(structure.libraries.get(key, ()))),
                                     ('sdk_sites', structure.sdk_sites[key]),
                                     ('string_hits', hits)))
        finding = Finding(record, observations('finding', key) if support is None else support)
        findings.append(finding)
        return finding
    outcome = getattr(manifest.signature, 'outcome', None)
    signer_note = {'verified': CERTIFICATE_NOTE_VERIFIED, 'does_not_verify': CERTIFICATE_NOTE_FAILED}.get(outcome, CERTIFICATE_NOTE)
    facts = [_fact('package', 'Package', _display(manifest.package)),
             _fact('version', 'Version', _display(manifest.version) or 'Not readable'),
             _fact('label', 'App label', _display(manifest.label or manifest.resolved_label) or 'Not readable'),
             _fact('min_sdk', 'Minimum SDK', _display(manifest.min_sdk) or 'Not declared or not readable'),
             _fact('target_sdk', 'Target SDK', _display(manifest.target_sdk) or 'Not declared or not readable'),
             _fact('permissions', 'Requested permissions', '\n'.join(_display(p) for p in sorted(manifest.permissions)) or 'None declared'),
             _fact('signer', 'Certificate SHA-256', '\n'.join(
                 f"{digest} ({', '.join(sorted(manifest.signer_schemes[digest]))})" for digest in hashes
             ) or 'Signer not readable here', signer_note, 'ok' if hashes else 'skipped'),
             _fact('native_libraries', 'Native libraries', _native_library_summary(manifest.native_libraries))]
    if bundle is not None:
        facts.append(_bundle_fact(bundle, declared_type, checked=True))
    if manifest.dex.files:
        facts.append(_fact('dex_strings', 'DEX string tables',
            f'{manifest.dex.files} file(s), {manifest.dex.strings} string(s) examined; '
            f'{manifest.dex.truncated} string(s) limited to a 4 KiB prefix. '
            'String matches do not establish calls or observed behaviour.'))
    if outcome == 'does_not_verify':
        # Lv3b: a provable digest, signature or key failure. First record, so it is the first reason and precedes signer_mismatch.
        signal('signature_invalid', SIGNATURE_TITLE, SIGNATURE_DETAIL, strong=True, source=SIGNATURE_SOURCE,
               support=observations('signature_integrity', 'failed'))
    entries = _local_entries(catalog.CATALOG_PATH, signers=True) or []
    match = next((r for r in entries if r['package'] == manifest.package), None)
    comparison = 'Signer not compared: no stored signer for this package.'
    if match and match.get('signers_sha256'):
        if not hashes:
            comparison = 'Signer not readable here; signer not compared.'
        elif set(hashes) == {h.lower() for h in match['signers_sha256']}:
            comparison = 'Certificate fingerprint matches the local catalogue; APK identity is not verified.'
        else:
            comparison = 'Certificate fingerprint differs from the local catalogue.'
            signal('signer_mismatch', comparison,
                   'The package claims a known identity but contains different signer-certificate metadata.', True,
                   support=observations('signer_metadata', 'readable') | observations('finding', 'signer_mismatch'))
    facts.append(_fact('signer_comparison', 'Catalogue signer comparison', comparison))
    if copycat(manifest.package, manifest.label, entries):
        signal('copycat', 'The package or label resembles a catalogue app with a different package.',
               'Similar names can imitate another app. A name alone does not establish identity.')
    permissions = {p.removeprefix('android.permission.') for p in manifest.permissions | manifest.capabilities
                   if p.startswith('android.permission.')}
    label = manifest.label or manifest.resolved_label or ''
    loan_label = lending.words(label)
    gambling_support = gambling.name_cues(manifest.package, label)
    gambling_name = bool(gambling_support)
    label_clues = gambling_content.Clues()
    label_clues.add(label, 'App label')
    label_gambling = gambling.name_cues('', label)
    if gambling_content.RUMMY_CLUE in label_clues.hits:
        label_gambling |= observations('same_gambling_name', 'label:rummy')
    mismatch = observations('same_label_mismatch', 'mismatch')
    if label and _names_differ(label, manifest.package):
        signal('label_package_mismatch', 'The app label and the package name share no word.',
               'Ordinary apps can use different names. This is a warning sign, not proof of disguise.', info=True, support=mismatch)
        if label_gambling:
            signal('gambling_disguised', 'The gambling-related app label shares no word with the package name.',
                   'The combination is a warning sign, not proof of disguise or real-money play.', support=mismatch | label_gambling)
        if lending.core_words(label):
            signal('loan_disguised', 'The loan-related app label shares no word with the package name.',
                   'The combination is a warning sign, not proof of disguise or lending activity.',
                   support=mismatch | observations('same_loan_name', 'label'))
    if not gambling_name and manifest.gambling_content and gambling_content.RUMMY_CLUE in manifest.gambling_content.hits:
        weak = observations('same_gambling_name', *(role + ':rummy' for role, source in
            (('label', 'App label'), ('package', 'Package name'))
            if source in manifest.gambling_content.hit_sources[gambling_content.RUMMY_CLUE]))
        signal('gambling_name_weak', gambling_content.RUMMY_CLUE,
               'The name is a warning sign, not proof of gambling. Real-money play is unconfirmed.', info=True, support=weak)
    if gambling_name:
        signal('gambling_keywords', gambling.TITLE, gambling.DETAIL, support=gambling_support)
        facts.append(Fact(key='gambling_wording', label='Gambling wording', value=gambling.TITLE,
                          why=gambling.DETAIL, effect=Effect.CAUTION, status='ok', source='Declared manifest metadata'))
    capabilities = {}
    static_support = {}
    for key, title, detail, tier, support in manifest_signals.findings(manifest, permissions, capabilities):
        source = 'Declared manifest metadata'
        if key == 'debug_certificate':
            source = ('Readable signer-certificate metadata' if manifest.signing_block_debug
                      else 'Readable v1 signer-certificate metadata')
        finding = signal(key, title, detail, strong=tier == 'likely', info=tier == 'info', source=source, support=support)
        static_support[key] = support
        # The existing frontend shows at most three reasons. Its neutral fact rows
        # hide `why`, so include informational explanations in the visible value.
        facts.append(Fact(key='manifest_' + key, label='Certificate finding' if key == 'debug_certificate' else 'Manifest finding',
                          value=title + ' ' + detail if tier == 'info' else title,
                          why=None if tier == 'info' else detail, effect=finding.record.effect,
                          status='ok', source=source))
    if len(manifest.permissions) > features_v2.MAX_PERMISSIONS:
        signal('permission_flood', 'The manifest declares more than 4,096 distinct permission names.',
               'A permission list this long can be used to hinder automated checks, so the permission-profile model '
               'does not assess this file. This is a warning sign, not proof of behaviour.', strong=False)

    sms = manifest_signals.android_support(permissions & set(_SMS))
    contacts = manifest_signals.android_support(permissions & set(_CONTACTS))
    if sms:
        signal('sms', 'The manifest requests access to read or receive SMS.', 'This access may expose messages and verification codes.', support=sms)
    for permission, key, title, detail in (
        ('BIND_ACCESSIBILITY_SERVICE', 'accessibility', 'The manifest declares accessibility access.', 'Accessibility services can observe or control screen interactions; declaration does not show that access was granted.'),
        ('SYSTEM_ALERT_WINDOW', 'overlay', 'The manifest requests drawing over other apps.', 'Overlays can obscure or imitate another app screen.'),
        ('BIND_DEVICE_ADMIN', 'device_admin', 'The manifest declares device administration.', 'Device administration can control device policies and complicate removal.'),
        ('REQUEST_INSTALL_PACKAGES', 'install', 'The manifest requests permission to install packages.', 'This capability can prompt installation of other app files.'),
        ('INSTALL_PACKAGES', 'privileged_install', 'The manifest requests privileged package installation.', 'Ordinary apps are not normally granted this privileged permission.')):
        if permission in permissions:
            support = manifest_signals.bind_support(manifest, permission, capabilities)
            static_support[key] = support
            signal(key, title, detail, support=support)
    if contacts and sms:
        signal('contacts_sms', 'The manifest combines contacts and SMS access.',
               'Together these permissions could expose both messages and contact relationships.', support=contacts | sms)
    package_loan = lending.words(manifest.package)
    loan_support = observations('same_loan_name', *(role for role, words in
        (('label', loan_label), ('package', package_loan)) if words))
    loan = bool(loan_support)
    invasive = permissions & {'READ_CALL_LOG', 'WRITE_CALL_LOG', 'READ_EXTERNAL_STORAGE', 'WRITE_EXTERNAL_STORAGE',
                             'READ_MEDIA_IMAGES', 'READ_MEDIA_VIDEO', 'READ_MEDIA_VISUAL_USER_SELECTED',
                             'MANAGE_EXTERNAL_STORAGE', 'CAMERA', 'ACCESS_FINE_LOCATION', 'ACCESS_COARSE_LOCATION',
                             'ACCESS_BACKGROUND_LOCATION'}
    profile = bool(contacts and sms and invasive)
    profile_support = sms | contacts | manifest_signals.android_support(invasive) | loan_support if profile else frozenset()
    if profile:
        signal('loan_profile', 'The manifest combines contacts, SMS and additional personal-data access.',
               'This is a predatory-loan-app warning profile, not proof of data theft.' +
               (' Loan-related wording adds concern.' if loan else ' No loan-related wording was found.'), loan, support=profile_support)
    for key, title, detail, tier, support in behaviour_signals.findings(
            manifest, permissions, static_support, gambling_support, loan_support, profile_support):
        if key in TERMS and manifest.dex.structure.scope(key) == 'sdk_code':
            tier = {'likely': 'suspicious', 'suspicious': 'info', 'info': 'info'}[tier]
            title += ' (in a known library)'
            libraries = ', '.join(sorted(manifest.dex.structure.libraries[key]))
            detail += f' These clues occur only in {libraries}, a widely used library; they are weaker evidence about this app.'
        finding = signal(key, title, detail, strong=tier == 'likely', info=tier == 'info',
                         source='DEX string tables and manifest/directory metadata', support=support)
        static_support[key] = support
        facts.append(Fact(key=key, label='Code or layout finding', value=title + ' ' + detail,
                          effect=finding.record.effect, status='ok', source=finding.record.shown_source))
    listed = _local_entries(RBI_PATH)
    brand = brand_identity.compare(label, manifest.package, brand_identity.load_index(listed))
    if brand.mismatches:
        if len(brand.mismatches) == 1:
            title = f'The app uses the {brand.mismatches[0][1]} name with a package absent from the local reference list.'
        else:
            title = 'The app uses listed brand names with a package missing from their local references.'
        groups = tuple(group for group, _ in brand.mismatches)
        support = observations('brand_label_claim', *groups) | observations('brand_package_miss', *groups)
        signal('brand_package_mismatch', title, BRAND_DETAIL, strong=True, source=BRAND_SOURCE, support=support)
    rbi = advice.RBI_UNCHECKED
    rbi_why = None
    if listed is not None:
        package_match = any(r['package'] == manifest.package for r in listed)
        label_match = bool(manifest.label) and any(_name(r['label']) == _name(manifest.label) for r in listed)
        if package_match:
            rbi = advice.RBI_RECOGNISED
        else:
            rbi = advice.RBI_MISSING
            if loan or profile:
                signal('rbi_unlisted', 'This loan-style app package is not in the supplied RBI list.',
                       'The list may be incomplete or out of date. Absence is a warning sign, not proof of unlawful lending.',
                       support=loan_support | profile_support | observations('rbi_package_miss', 'package'))
        if label_match and not package_match:
            rbi += ' A label also matches; labels can be copied and do not verify identity.'
    facts.append(Fact(key='rbi', label='Local RBI list', value=rbi, why=rbi_why,
                      effect=Effect.NEUTRAL, status='skipped' if listed is None else 'ok',
                      source=_rbi_source() if listed is not None else None))
    contextual = []
    if answers is not None:
        for item in context_evidence(answers):
            if item.id == 'apps.ap11_context':
                item = item.model_copy(update={'detail':
                    'This supplied purpose matches an app-file scam pretext; this signal uses your answer.'})
                support = observations('answer', 'purpose')
            elif item.id == 'apps.delivery':
                support = observations('delivery_source', answers.delivery_source)
            else:
                support = observations('filename_stem', 'pretext')
            contextual.append(Finding(evidence.from_answer(item), support))
        if answers.delivery_source == 'unknown':
            contextual.append(Finding(evidence.from_answer(unknown_source_evidence()),
                                      observations('answer', 'unknown_source')))
        if gambling_name and answers.delivery_source in gambling.MESSAGE_SOURCES:
            signal('gambling_source', gambling.SOURCE_TITLE, gambling.source_detail(answers.delivery_source), strong=True,
                   source='Declared manifest metadata and supplied answers',
                   support=gambling_support | observations('delivery_source', answers.delivery_source))
    answer_state = ApkAnswers(tuple(contextual),
        (answers.loan_access if answers is not None else loan_access) == 'yes',
        (answers.deposit_to_play if answers is not None else deposit_to_play) == 'yes',
        (answers.advance_fee if answers is not None else advance_fee) == 'yes')
    classifier_warning = permission_classifier.score(manifest)
    if classifier_warning is not None:
        facts.append(_fact('permission_model', 'Optional permission-profile model',
            'Assessed the requested permission profile. This does not establish behaviour or Indian-scam accuracy.'))
    aligned = frozenset()
    if classifier_warning:
        aligned = manifest_signals.permission_support(
            bit['full_name'] for bit in features_v2.FEATURES if bit['full_name'] in manifest.permissions)
    if lookup_requested:
        fact, warning = reputation if reputation is not None else _hash_check(data)
        facts.append(fact)
        if warning is not None:
            findings.append(_reputation_finding(warning))
    content = manifest.gambling_content
    content_finding = None
    if content is not None:
        betting = content.hit_sources.get(gambling_content.BETTING_CLUE, set())
        money = content.hit_sources.get(gambling_content.MONEY_CLUE, set())
        detail = ("This wording is a warning sign, not proof of gambling, real-money play or fraud. "
                  "Runtime and remote content were not assessed.")
        origin = 'resources' if 'Resource text' in ((betting | money) & gambling_content.APP_TEXT) else 'bundled_text'
        if betting & gambling_content.APP_TEXT:
            if money & gambling_content.APP_TEXT:
                content_finding = signal('gambling_content', "The app's own text contains betting wording and deposit or withdrawal wording.",
                       detail, source='Supported APK content', origin=origin,
                       support=content.support(gambling_content.APP_TEXT, {'betting', 'payment', 'both'},
                                               label_gambling if not manifest.label else frozenset()))
            else:
                content_finding = signal('gambling_content_partial', "The app's own text contains betting or money-game wording.",
                       detail, info=True, source='Supported APK content', origin=origin,
                       support=content.support(gambling_content.APP_TEXT, {'betting', 'both'},
                                               label_gambling if not manifest.label else frozenset()))
        elif 'DEX strings' in betting:
            content_finding = signal('gambling_code_strings', "The code strings contain betting or money-game wording.",
                   "Such strings can come from bundled libraries. " + detail, info=True, source='Supported APK content',
                   support=content.support({'DEX strings'}, {'betting', 'both'}, frozenset()))
        facts.append(Fact(key='gambling_assessment', label='Gambling check', value=content.summary(),
            why='Static wording clues do not establish gambling activity or fraud.', status='ok', effect=Effect.NEUTRAL,
            source='Supported APK content'))
        facts.append(Fact(key='gambling_coverage', label='Content coverage',
            value=content.coverage(),
            status='ok', effect=Effect.NEUTRAL, source='Supported APK content'))
        for number, clue in enumerate(sorted(content.hits)):
            facts.append(Fact(key='gambling_clue_' + chr(97 + number), label='Content clue', value=clue,
                why='Sources: ' + ', '.join(sorted(content.sources)), status='ok', effect=Effect.NEUTRAL,
                source='Supported APK content'))
    if name_record is not None:
        findings.append(_filename_finding(name_record))
    early_gambling = tuple(f for f in findings if f.record.id in (
        'apps.gambling_disguised', 'apps.gambling_name_weak', 'apps.gambling_keywords', 'apps.gambling_source'))
    static = tuple(f for f in findings if f not in early_gambling and f is not content_finding)
    rows = evidence.coverage_rows(manifest, hashes, (f.record for f in findings), bundle=bundle)
    protection = static_support.get('packed_library', frozenset()) | static_support.get('packed_assets', frozenset())
    return _finish_apk_assessment(static, facts, ApkCoverage(rows, has_dex=bool(manifest.dex.files)),
        manifest.dex.structure, observed=ApkFacts(protection),
        gambling_facts=Gambling(early_gambling, content_finding, bool(content and content.strong)),
        model=Model(classifier_warning, aligned), answers=answer_state, requested=manifest.permissions,
        brand_coverage=brand.coverage)
