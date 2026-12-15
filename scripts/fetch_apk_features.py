"""Fetch only the owner-approved public feature tables; never an APK or sample.

  fetch_apk_features.py                          UCI TUNADROMD table (the default, unchanged)
  fetch_apk_features.py --source kronodroid_real_v1   the two KronoDroid real-device zips (decision O3, Lv2b)

Both need SHIELD_APK_DATA_DOWNLOAD_APPROVED=1 to download; net.py allows only the exact host and path pairs listed there.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import zipfile

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from shield.core import net


def fetch_tunadromd():
    response = net.request('https://archive.ics.uci.edu/static/public/813/tunadromd.zip',
        kind='apk_training_data', timeout=30, max_bytes=4_000_000)
    if response.status != 200:
        raise SystemExit('Feature-table download was not available.')
    with zipfile.ZipFile(io.BytesIO(response.body)) as archive:
        entries = archive.infolist()
        if len(entries) != 1 or entries[0].filename != 'TUANDROMD.csv' or entries[0].file_size > 4_000_000:
            raise SystemExit('Refused an unexpected dataset archive; no member was opened.')
        with archive.open(entries[0]) as stream:
            content = stream.read(4_000_001)
        if len(content) > 4_000_000 or len(content) != entries[0].file_size:
            raise SystemExit('Feature table exceeds the approved size bound.')
    target = ROOT / 'data/reference/apk_classifier'
    target.mkdir(parents=True, exist_ok=True)
    path = target / 'TUANDROMD.csv'
    if path.exists() and path.read_bytes() != content:
        raise SystemExit('Refused to replace a different feature table.')
    path.write_bytes(content)
    (target / 'source.json').write_text(json.dumps({
        'dataset': 'UCI TUNADROMD / TUANDROMD.csv', 'source': 'https://www.archive.ics.uci.edu/dataset/813/tunadromd',
        'licence': 'CC BY 4.0', 'sha256': hashlib.sha256(content).hexdigest(),
        'approval': 'User approved feature CSV download and local training in this chat.',
        'content': 'Public pre-extracted feature table only; no APK files.'}, indent=2) + '\n')
    print('Approved public feature CSV saved; no APKs requested or read.')


KRONO_REVISION = 'c6ec342167bc449967a802824d068900ac8120c5'
KRONO_BASE = 'https://raw.githubusercontent.com/aleguma/kronodroid/' + KRONO_REVISION + '/real_device/'
KRONO_FILES = {'kronodroid_real_malware_v1': 'real_malware_v1.zip', 'kronodroid_real_legitimate_v1': 'real_legitimate_v1.zip'}
KRONO_DIR = ROOT / 'data/reference/apk_kronodroid'
ZIP_CAP = 100_000_000        # downloaded archive, bytes (GitHub's own file limit)
CSV_CAP = 400_000_000        # decompressed CSV, bytes
MEMBER = re.compile(r'[A-Za-z0-9_.-]{1,100}\.csv')


def csv_digest(source):
    """SHA-256 and size of the single CSV member, streamed and bounded. Refuses anything but one plain CSV."""
    with zipfile.ZipFile(source) as archive:
        entries = archive.infolist()
        if len(entries) != 1 or not MEMBER.fullmatch(entries[0].filename) or entries[0].file_size > CSV_CAP:
            raise SystemExit('Refused an unexpected archive layout; no member was opened.')
        digest, total = hashlib.sha256(), 0
        with archive.open(entries[0]) as stream:
            while chunk := stream.read(1 << 20):
                total += len(chunk)
                if total > CSV_CAP:
                    raise SystemExit('CSV exceeds the size bound.')
                digest.update(chunk)
        if total != entries[0].file_size:
            raise SystemExit('CSV size does not match its archive header.')
        return entries[0].filename, digest.hexdigest(), total


def recorded():
    entries = yaml.safe_load((ROOT / 'data/sources.yaml').read_text())
    return {e['name']: e for e in entries if e['name'] in KRONO_FILES}


def fetch_kronodroid():
    approved = os.environ.get('SHIELD_APK_DATA_DOWNLOAD_APPROVED') == '1'
    known = recorded()
    KRONO_DIR.mkdir(parents=True, exist_ok=True)
    for name, filename in KRONO_FILES.items():
        path = KRONO_DIR / filename
        expected = known.get(name, {})
        if path.exists():
            body, action = path.read_bytes(), 'present, not downloaded'
        else:
            if not approved:
                raise SystemExit('Download needs SHIELD_APK_DATA_DOWNLOAD_APPROVED=1 (owner approval O3).')
            body, action = net.request(KRONO_BASE + filename, kind='apk_training_data', timeout=120, max_bytes=ZIP_CAP).body, 'downloaded'
        if len(body) > ZIP_CAP:
            raise SystemExit(filename + ': larger than the size bound.')
        zip_hash = hashlib.sha256(body).hexdigest()
        member, csv_hash, csv_size = csv_digest(io.BytesIO(body))
        if expected.get('sha256') and (zip_hash != expected['sha256'] or csv_hash != expected.get('csv_sha256')):
            raise SystemExit(filename + ': hash does not match data/sources.yaml; nothing was kept or replaced.')
        if action == 'downloaded':
            path.write_bytes(body)
        print(filename + ': ' + action + '; zip sha256 ' + zip_hash + '; csv member ' + member + ' (' + str(csv_size) + ' bytes) sha256 ' + csv_hash
              + ('; matches data/sources.yaml' if expected.get('sha256') else '; NOT YET RECORDED in data/sources.yaml'))
    print('Only the two approved zips were requested; no APK was requested or read.')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--source', choices=['tunadromd', 'kronodroid_real_v1'], default='tunadromd')
    if parser.parse_args().source == 'tunadromd':
        fetch_tunadromd()
    else:
        fetch_kronodroid()


if __name__ == '__main__':
    try:
        main()
    except net.NetError as error:
        raise SystemExit('Feature-table download failed: ' + error.status) from None
