"""Synthetic local reference seeds for APK brand checks."""

import csv
import json

from shield.apps import brand_identity


def seed_brands(monkeypatch, tmp_path, groups, *, provisional=()):
    owner_path, alias_path = write_brands(tmp_path, groups, provisional=provisional)
    monkeypatch.setattr(brand_identity, 'OWNER_PATH', owner_path)
    monkeypatch.setattr(brand_identity, 'ALIASES_PATH', alias_path)
    return owner_path, alias_path


def write_brands(tmp_path, groups, *, provisional=()):
    owner_path = tmp_path / 'owner_bank_upi_packages.csv'
    alias_path = tmp_path / 'apk_brand_aliases.json'
    provisional = set(provisional)
    with owner_path.open('w', encoding='utf-8', newline='') as file:
        writer = csv.writer(file)
        writer.writerow(brand_identity.OWNER_FIELDS)
        for group in groups:
            for package in group['owner_packages']:
                writer.writerow((group['display'] + ', official', package, 'Example publisher', 'bank',
                                 'https://play.google.com/store/apps/details?id=' + package,
                                 '2026-11-29', 'seen_in_search_result' if package in provisional else 'page_fetched'))
    alias_path.write_text(json.dumps({'version': 1, 'groups': groups}), encoding='utf-8')
    return owner_path, alias_path


def group(id_, display, aliases, owner=(), lender=()):
    return {'id': id_, 'display': display, 'aliases': list(aliases), 'owner_packages': list(owner),
            'rbi_pairs': [{'package': package, 'label': label} for package, label in lender]}


SBI_PACKAGE = 'in.example.sbi.main'
SBI = group('sbi', 'SBI', ('sbi', 'yono sbi', 'state bank of india'), (SBI_PACKAGE, 'in.example.sbi.second'))
PHONEPE = group('phonepe', 'PhonePe', ('phonepe',), ('in.example.phonepe.pay',),
                (('in.example.phonepe.merchant', 'PhonePe Merchant'),))
UNION = group('union', 'Union Bank of India', ('union bank', 'union ease'), ('in.example.union.mobile',))
PNB = group('pnb', 'Punjab National Bank', ('pnb', 'pnb one'), ('in.example.Version1',))
HDFC = group('hdfc', 'HDFC Bank', ('hdfc', 'hdfc bank'), ('in.example.hdfc.main',))
PAYTM = group('paytm', 'Paytm', ('paytm',), ('in.example.paytm.main',))
KREDITBEE = group('kreditbee', 'KreditBee', ('kreditbee',), lender=(('in.example.kreditbee.main', 'Kreditbee'),))
GROUPS = [SBI, PHONEPE, UNION, PNB, HDFC, PAYTM, KREDITBEE]
LENDERS = PHONEPE['rbi_pairs'] + KREDITBEE['rbi_pairs']
