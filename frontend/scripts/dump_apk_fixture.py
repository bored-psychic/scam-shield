"""Generate synthetic schema-6 APK Reports in memory; no APK file is written.
Run from the repository root: .venv/bin/python frontend/scripts/dump_apk_fixture.py

tests/test_apk_lv1c.py imports build_reports() and asserts that the committed apk.json equals it (Lv1c lock test).
"""
import ast
import io
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import zipfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / 'frontend/src/lib/__fixtures__/apk.json'
for _path in (str(ROOT / 'tests'), str(ROOT / 'src')):
    if _path not in sys.path:
        sys.path.insert(0, _path)
from shield.apps import apk, apk_format as fmt, brand_identity, catalog, dex_strings
from shield.apps.context import Answers
from dex_helpers import MINIMAL_DEX, dex
from fixtures_apk_lv6a import SBI, write_brands

# Reuse only the synthetic binary-XML/ZIP builders, without importing API tests. archive() defaults to dex=MINIMAL_DEX and calls
# dex_strings.member_name (Lv3e-2), so both names are in the namespace the builders run in.
_source = ast.parse((ROOT / 'tests/test_apk.py').read_text())
_builders = ast.Module(body=[node for node in _source.body if isinstance(node, ast.FunctionDef)
                             and node.name in {'chunk', 'manifest', 'archive'}], type_ignores=[])
_namespace = {'io': io, 'struct': struct, 'zipfile': zipfile, 'MINIMAL_DEX': MINIMAL_DEX, 'dex_strings': dex_strings,
              'fmt': fmt}
exec(compile(_builders, '<synthetic builders>', 'exec'), _namespace)
archive, manifest = _namespace['archive'], _namespace['manifest']


def cases():
    """(label, payload, keyword arguments of check_apk). The third item was loan_access alone before Lv1c."""
    from fixtures_apk_india import p1

    yes = {'loan_access': 'yes'}
    return [
        ('apk-no-warning', archive(), None),
        ('apk-suspicious', archive(manifest(permissions=('READ_SMS',))), None),
        ('apk-likely', archive(manifest(package='org.example.loan', permissions=('READ_CONTACTS', 'READ_SMS', 'CAMERA'))), yes),
        ('apk-unreadable', b'synthetic unreadable input', yes),
        ('apk-gambling', archive(manifest(label='Synthetic Casino', permissions=('INTERNET',)), extras=[
            ('classes.dex', dex(['WebView', 'loadUrl', 'https://example.invalid'], classes=1))]), None),
        ('apk-hidden', archive(manifest(permissions=('READ_SMS', 'SYSTEM_ALERT_WINDOW'),
            components=(('service', 'BIND_ACCESSIBILITY_SERVICE'),))), None),
        ('apk-packed', archive(extras=[('lib/arm64-v8a/libjiagu.so', b'synthetic directory clue only')]), None),
        ('apk-code', archive(manifest(permissions=('READ_SMS',)), extras=[
            ('classes.dex', dex(['https://api.telegram.org/botSYNTHETIC_ONLY']))]), None),
        # Lv1c: a file with no code files (DEX) and a Report raised only by supporting findings (the fallback line).
        ('apk-no-code', archive(manifest(permissions=('READ_SMS',)), dex=None), None),
        ('apk-fallback', archive(), {'answers': Answers(delivery_source='whatsapp', context='other')}),
        ('apk-no-code-cant-judge', archive(dex=None), None),
        ('apk-brand-mismatch', p1().data, None),
    ]


def build_reports():
    """Synthetic reference rows apply only to the brand-mismatch fixture."""
    with patch.object(apk.permission_classifier, 'score', return_value=None):
        fixtures = []
        for label, payload, kwargs in cases():
            if label == 'apk-brand-mismatch':
                report = brand_report(payload)
            else:
                with patch.object(apk, '_local_entries', return_value=None):
                    report = apk.check_apk(payload, **(kwargs or {}))
            fixtures.append({'label': label, 'report': report.model_dump(mode='json')})
        return fixtures


def brand_report(payload):
    with TemporaryDirectory(prefix='scam-shield-apk-fixture-') as temporary:
        root = Path(temporary)
        owner, aliases = write_brands(root, [SBI])
        rbi = root / 'rbi.json'
        rbi.write_text(json.dumps({'version': 1, 'apps': [{'package': 'in.example.lender', 'label': 'Example lender'}]}))
        with patch.object(brand_identity, 'OWNER_PATH', owner), patch.object(brand_identity, 'ALIASES_PATH', aliases), \
                patch.object(apk, 'RBI_PATH', rbi), patch.object(catalog, 'CATALOG_PATH', root / 'catalog.json'):
            return apk.check_apk(payload)


if __name__ == '__main__':
    reports = build_reports()
    FIXTURE.write_text(json.dumps(reports, indent=2) + '\n')
    print(f'{len(reports)} synthetic APK report fixtures; no APK persisted')
