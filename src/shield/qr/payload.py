"""Strict UPI decoding. Decoded payment information is not verified identity."""
import re
import unicodedata
from decimal import Decimal
from urllib.parse import parse_qsl, urlsplit

from shield.contracts import Details, Effect, Evidence, Fact, Level, Report
from shield.transactions.vpa import parse_upi_id
from shield.core.advice import PAYMENT_ADVICE


def unknown(message):
    return Report(module='transactions', input='qr', level=Level.CANT_JUDGE,
                  reasons=[message], advice=[PAYMENT_ADVICE, 'Decoded information does not verify recipient identity or payment receipt.'], evidence=[Evidence(id='qr.unassessed', module='transactions',
                  effect=Effect.UNKNOWN, title=message, tag='QR information')])


def shown(value):
    # Payment addresses/names are explicitly requested by the local user. Mask phone-like digits.
    value = ''.join(c for c in value if not unicodedata.category(c).startswith('C'))
    return re.sub(r'\d{8,}', '[masked number]', value)


def fact(key, label, value):
    return Fact(key=key, label=label, value=value if key == 'amount' else shown(value), status='ok', effect=Effect.NEUTRAL,
                source='Decoded QR content; identity not verified')


def payment(payload):
    try:
        if len(payload) > 8192 or re.search(r'%(?![0-9A-Fa-f]{2})', payload):
            raise ValueError()
        if any(unicodedata.category(c).startswith('C') for c in payload):
            raise ValueError()
        uri = urlsplit(payload)
        if uri.scheme.lower() != 'upi' or uri.netloc.lower() != 'pay' or uri.path not in ('', '/') or uri.fragment:
            return unknown('This UPI QR format is not supported.')
        pairs = parse_qsl(uri.query, keep_blank_values=True, strict_parsing=True,
                          encoding='utf-8', errors='strict', max_num_fields=32)
        fields = {}
        for key, value in pairs:
            if key in fields or any(unicodedata.category(c).startswith('C') for c in key + value):
                raise ValueError()
            fields[key] = value
        address = fields.get('pa', '')
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{1,63}@[A-Za-z][A-Za-z0-9]{1,31}', address) or not parse_upi_id(address):
            raise ValueError()
        if 'cu' in fields and fields['cu'] != 'INR':
            raise ValueError()
        amount = fields.get('am')
        if amount is not None and (not re.fullmatch(r'[0-9]{1,12}(?:\.[0-9]{1,2})?', amount) or Decimal(amount) <= 0):
            raise ValueError()
        for key, cap in [('pn', 120), ('tn', 500), ('tr', 128)]:
            if len(fields.get(key, '')) > cap:
                raise ValueError()
    except (ValueError, UnicodeError):
        return unknown('This payment QR contains malformed or ambiguous fields.')
    report = unknown('Payment details were decoded. The recipient identity is not verified.')
    facts = [fact('upi_id', 'UPI address', address),
             fact('qr_name', 'Name written in QR', fields.get('pn') or 'Not specified'),
             fact('amount', 'Prefilled amount', '₹' + amount if amount else 'No amount specified'),
             fact('currency', 'Currency', fields.get('cu') or 'Not specified'),
             fact('note', 'Payment note', fields.get('tn') or 'Not specified'),
             fact('reference', 'Transaction reference', fields.get('tr') or 'Not specified'),
             fact('bank', 'Account-holding bank', 'Cannot determine from this QR'),
             fact('identity', 'Recipient identity', 'Not verified')]
    if fields.keys() - {'pa', 'pn', 'am', 'cu', 'tn', 'tr'}:
        facts.append(fact('additional', 'Additional fields', 'Additional fields are present and are not interpreted.'))
    from shield.transactions.check import _identity_facts, LEGITIMACY_WARNING
    from shield.transactions.models import PaymentInput
    identity = [f for f in _identity_facts(PaymentInput.build(), None) if f.key != 'qr_name']
    identity[0].why = 'Handle association was not verified for this QR.'
    facts.extend(identity)
    report.details = Details(kind='payment', title='UPI payment QR', facts=facts,
                            note='The name and payment details were written by the QR creator. No payment was initiated. ' + LEGITIMACY_WARNING)
    return report


def payload_kind(value):
    if value is None:
        return 'unsupported'
    if value.lower().startswith('upi:'):
        return 'upi'
    try:
        u = urlsplit(value)
        if (u.scheme.lower() in ('http', 'https') and u.hostname and u.port != 0 and len(value) <= 5000
                and not any(c.isspace() or unicodedata.category(c).startswith('C') for c in value)):
            return 'website'
    except ValueError:
        pass
    return 'unsupported'
