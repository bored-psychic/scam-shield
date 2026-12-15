#!/usr/bin/env python3
"""Check a deterministic 500-title sample from an offline F-Droid metadata export."""

import argparse
import hashlib
import json
from pathlib import Path
import re

from shield.apps import brand_identity as brand


def check(index_bytes, rbi_entries):
    catalogue = json.loads(index_bytes)
    controls = []
    for package, entry in catalogue['packages'].items():
        metadata = entry['metadata']
        categories = metadata.get('categories', ())
        names = metadata.get('name', {})
        title = names.get('en-US') or names.get('en')
        if (categories and not any(re.search('financ|money|wallet|bank|pay', category, re.I) for category in categories)
                and brand._package(package) and isinstance(title, str) and 1 <= len(title) <= 512
                and brand.tokens(title)):
            rank = hashlib.sha256(('scam-shield-lv6a-2026\0' + package).encode()).digest()
            controls.append((rank, package, title))
    index = brand.load_index(rbi_entries)
    if index is None or len(index) != 29 or not all(group.ready for group in index):
        raise ValueError('expected the approved Lv6a reference scope')
    if len({package for group in index for package in group.packages}) != 36:
        raise ValueError('expected 36 exact package IDs')

    seen_titles = set()
    mismatches = []
    for _, package, title in sorted(controls):
        title_key = brand.tokens(title)
        if title_key in seen_titles:
            continue
        seen_titles.add(title_key)
        result = brand.compare(title, package, index)
        ids = [group for group, _ in result.mismatches] + list(result.exact_hits)
        if result.coverage in {brand.Coverage.INCOMPLETE, brand.Coverage.PARTIAL}:
            ids.append('deferred_brand')
        if ids:
            mismatches.append({'package': package, 'title': title, 'matches': sorted(ids)})
        if len(seen_titles) == 500:
            break
    if len(seen_titles) != 500:
        raise ValueError('catalogue has fewer than 500 eligible distinct titles')
    return {'source': 'F-Droid repository index-v2', 'sha256': hashlib.sha256(index_bytes).hexdigest(),
            'timestamp': catalogue['repo']['timestamp'], 'titles_checked': len(seen_titles), 'matches': mismatches}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('catalogue', type=Path)
    parser.add_argument('--rbi', type=Path, required=True)
    args = parser.parse_args()
    catalogue = args.catalogue.read_bytes()
    rbi = json.loads(brand._bounded_text(args.rbi))
    if type(rbi['version']) is not int or rbi['version'] != 1:
        raise ValueError('invalid RBI reference version')
    receipt = check(catalogue, rbi['apps'])
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return bool(receipt['matches'])


if __name__ == '__main__':
    raise SystemExit(main())
