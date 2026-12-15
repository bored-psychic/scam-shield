#!/usr/bin/env python3
"""Build the reviewed Lv6a alias map from the plan and local source snapshots."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

from shield.apps import brand_identity

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'docs/plans/apk_lv6a_design.md'
OWNER = ROOT / 'docs/reference/owner_bank_upi_packages.csv'
RBI = ROOT / 'data/reference/rbi_digital_lending_apps.json'
AMBIGUOUS_WORDS = frozenset({
    'airtel', 'amazon', 'axis', 'bank', 'bhim', 'bob', 'federal', 'google', 'kyc',
    'loan', 'mobile', 'navi', 'pay', 'payments', 'rewards', 'union', 'update',
    'upi', 'wallet', 'whatsapp', 'yes',
})
CODE = re.compile(r'\x60([^\x60]+)\x60')


def generate(plan, owner_text, rbi_entries):
    start = plan.index('### Initial alias map\n')
    end = plan.index('### Bounded loader', start)
    candidates = []
    for line in plan[start:end].splitlines():
        if not line.startswith('|\x20\x60'):
            continue
        identity, aliases, owner, lender = (part.strip() for part in line.split('|')[1:-1])
        group_id, _, display = identity.partition(' / ')
        pairs = []
        for item in lender.split('<br>'):
            match = re.fullmatch(r'\x60([^\x60]+)\x60 · (.+)', item)
            if match:
                pairs.append({'package': match[1], 'label': match[2]})
            elif item != '—':
                raise ValueError('invalid reviewed RBI anchor')
        candidates.append({
            'id': group_id.strip('\x60'),
            'display': display,
            'aliases': CODE.findall(aliases),
            'owner_packages': CODE.findall(owner),
            'rbi_pairs': pairs,
        })

    counts = Counter(brand_identity.tokens(alias) for row in candidates for alias in row['aliases'])
    for row in candidates:
        row['aliases'] = [
            alias for alias in row['aliases']
            if counts[brand_identity.tokens(alias)] == 1
            and not (len(brand_identity.tokens(alias)) == 1 and alias in AMBIGUOUS_WORDS)
        ]
    output = json.dumps({'version': 1, 'groups': candidates}, ensure_ascii=False, indent=2) + '\n'
    owner = brand_identity._owner_rows(owner_text)
    rbi = brand_identity._rbi_index(rbi_entries)
    if {package for row in candidates for package in row['owner_packages']} != set(owner):
        raise ValueError('reviewed owner package assignments do not match the CSV')
    for row in candidates:
        for pair in row['rbi_pairs']:
            package, expected_label = brand_identity._rbi_pair(pair)
            if rbi.get(package) != expected_label:
                raise ValueError('reviewed RBI pair missing from pinned snapshot: ' + package)
    groups = brand_identity._groups(output, owner, rbi)
    print(f'{sum(group.ready for group in groups)}/{len(groups)} groups ready', file=sys.stderr)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rbi', type=Path, default=RBI)
    args = parser.parse_args()
    snapshot = json.loads(brand_identity._bounded_text(args.rbi))
    if type(snapshot['version']) is not int or snapshot['version'] != 1:
        raise ValueError('invalid RBI snapshot version')
    sys.stdout.write(generate(PLAN.read_text(encoding='utf-8'), brand_identity._bounded_text(OWNER), snapshot['apps']))


if __name__ == '__main__':
    main()
