"""Write harmless, non-installable synthetic ZIP fixtures for demo uploads.

Uses only in-repository test builders; no real APK, executable code or malware.
Run: .venv/bin/python scripts/make_demo_apk.py --out /private/tmp/scam-shield-demo
"""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT / 'src')]
from test_apk import archive
from test_apk_l1a import xml, service
from dex_helpers import dex


def demo_files():
    return {
        'synthetic-benign.apk': archive(xml(permissions=['INTERNET'])),
        'synthetic-loan.apk': archive(xml(app={'label': 'Synthetic Loan'}, permissions=['READ_CONTACTS', 'READ_SMS', 'READ_CALL_LOG', 'CAMERA']), dex=None),
        'synthetic-gambling.apk': archive(xml(app={'label': 'Synthetic Casino'}, permissions=['INTERNET']),
            extras=[('classes.dex', dex(['WebView', 'loadUrl', 'https://example.invalid'], classes=1))]),
        'synthetic-hidden.apk': archive(xml(components=[service('BIND_ACCESSIBILITY_SERVICE')], permissions=['READ_SMS', 'SYSTEM_ALERT_WINDOW']), dex=None),
        'synthetic-protected.apk': archive(xml(), extras=[('lib/arm64-v8a/libjiagu.so', b'synthetic library name only; not a native binary')], dex=None),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    target = parser.parse_args().out
    target.mkdir(parents=True, exist_ok=True)
    for name, content in demo_files().items():
        path = target / name
        with path.open('xb') as stream:
            stream.write(content)
        print(path)
    print('Synthetic ZIP fixtures only. No executable instructions; not installable apps.')


if __name__ == '__main__': main()
