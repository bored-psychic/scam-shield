"""Invented, in-memory APK archives. DEX members contain metadata only."""
from dataclasses import dataclass, field
from typing import Callable

from dex_helpers import dex
from test_apk import archive, certificate_block
from test_apk_l1a import service, xml
from test_gambling_content import resources
from shield.apps.context import Answers


@dataclass(frozen=True)
class Sample:
    data: bytes
    options: dict = field(default_factory=dict)
    catalogue: tuple = ()


LISTED = {'package': 'in.nimbulo.loan', 'label': 'Nimbulo Loan'}


def sample(label, package, permissions=('INTERNET',), *, strings=(), extras=(),
           components=None, catalogue=(), **options):
    manifest = xml(app={'label': label}, package=package, permissions=permissions,
                   components=components)
    code = None if strings is None else dex(strings, classes=1)
    return Sample(archive(manifest, extras, dex=code), options, catalogue)


def l1():
    return sample(LISTED['label'], LISTED['package'])


def l2():
    return sample('Velumi Loan', 'in.velumi.loan')


def l3():
    return sample('Velumi Loan', 'in.velumi.loan',
                  ('INTERNET', 'READ_CONTACTS', 'READ_SMS', 'READ_CALL_LOG', 'CAMERA'))


def l4():
    return sample('Velumi Loan', 'in.velumi.loan', advance_fee='yes')


def l5():
    return sample('Easy Lending', 'in.pavora.notes')


def l6():
    return sample('Cash Ledger', 'in.cash.ledger')


def g1():
    return sample('Teen Patti Gold', 'in.teen.patti.gold')


def g2():
    return sample('Teen Patti Gold', 'in.teen.patti.gold',
                  strings=('WebView', 'loadUrl', 'https://table.invalid'))


def g3():
    return sample('Orvila Club', 'in.orvila.club',
                  extras=(('assets/table.txt', b'place bet'), ('assets/purse.txt', b'minimum deposit')))


def g4():
    return sample((1, 0x7f010000), 'in.rummy.rules.guide',
                  extras=(('resources.arsc', resources('Rummy Rules Guide')),))


def g5():
    return sample('Rummy Go X', 'in.pavora.tiles')


def g6():
    return sample('Orvila Cricket', 'in.orvila.cricket',
                  extras=(('assets/cricket.txt', b'news article: place bet, minimum deposit; responsible gambling'),))


def g7():
    return sample('Teen Patti Gold', 'in.teen.patti.gold', answers=Answers(delivery_source='whatsapp', context='unknown'))


def p1():
    return sample('SBI Rewards KYC', 'in.pavora.forms')


def p2():
    return sample('Orvila Wallet Plus', 'in.pavora.purse',
                  catalogue=({'package': 'in.orvila.wallet', 'label': 'Orvila Wallet'},))


def p3():
    package, label = 'in.orvila.wallet', 'Orvila Wallet'
    block, _ = certificate_block(2)
    _, listed_signer = certificate_block(1)
    return sample(label, package, extras=(('META-INF/CERT.RSA', block),),
                  catalogue=({'package': package, 'label': label, 'signers_sha256': [listed_signer]},))


def p4():
    return sample('System Update', 'in.pavora.tools', ('SYSTEM_ALERT_WINDOW', 'READ_SMS'),
                  components=[service('BIND_ACCESSIBILITY_SERVICE')])


def b1():
    return sample('Orvila Calculator', 'in.orvila.calculator')


def b2():
    return sample('PayFast', 'com.payfast.app', ('INTERNET', 'CAMERA'))


def b3():
    return sample('Ludo Classic', 'in.ludo.classic')


def c1():
    return sample('Orvila Calculator', 'in.orvila.calculator', strings=None)


@dataclass(frozen=True)
class Case:
    build: Callable[[], Sample]
    description: str
    policy_kind: str
    policy_level: str
    current: str
    categories: tuple
    required: str  # Space-separated Report evidence ids, with the common apps. prefix omitted.
    forbidden: str
    status: str = 'pass'
    fix: str = ''

    @property
    def id(self):
        return self.build.__name__.upper()


N, S, L, C = 'no_warning_signs', 'suspicious', 'likely_scam', 'cant_judge'
EXACT, FLOOR = 'exactly', 'at least'
LOAN = ('loan_predatory',)
GAME = ('gambling_real_money',)
COPY = ('phishing_impersonation',)

CASES = (
    Case(l1, 'Listed lender with launcher', EXACT, N, N, (), 'apk_no_signals', 'rbi_unlisted loan_profile'),
    Case(l2, 'Unlisted lender with matching name', FLOOR, S, S, LOAN, 'rbi_unlisted', 'loan_disguised'),
    Case(l3, 'Unlisted lender requesting contacts, SMS, call log and camera', FLOOR, L, L,
         ('loan_predatory', 'sms_otp_theft', 'spyware_data_theft'),
         'contacts_sms loan_profile rbi_unlisted sms', 'loan_disguised'),
    Case(l4, 'L2 with an advance fee reported', FLOOR, L, L, LOAN,
         'advance_fee_answer rbi_unlisted', 'loan_profile'),
    Case(l5, 'Easy Lending on an unrelated package', FLOOR, S, S, LOAN,
         'loan_disguised label_package_mismatch rbi_unlisted', 'loan_profile'),
    # L6 documents current behaviour: the whole word cash matches a bookkeeping app.
    Case(l6, 'Cash Ledger bookkeeping app', EXACT, N, S, LOAN, 'rbi_unlisted', 'loan_disguised',
         'known limit', 'D38 limit 1'),
    Case(g1, 'Teen Patti Gold with a matching package', FLOOR, S, S, GAME, 'gambling_keywords', 'gambling_source'),
    Case(g2, 'G1 in an INTERNET-only WebView wrapper', FLOOR, S, L, GAME,
         'gambling_keywords dex_webview', 'gambling_source'),
    Case(g3, 'Betting and deposit phrases in separate assets', FLOOR, S, S, GAME,
         'gambling_content', 'gambling_keywords gambling_content_partial'),
    Case(g4, 'Rummy Rules Guide with a resource-backed label', EXACT, N, N, (),
         'apk_no_signals', 'gambling_name_weak gambling_keywords gambling_disguised'),
    Case(g5, 'Rummy Go X on an unrelated package', FLOOR, S, S, GAME,
         'gambling_disguised gambling_name_weak label_package_mismatch', 'gambling_source'),
    Case(g6, 'Cricket news article about responsible gambling', EXACT, N, N, (),
         'apk_no_signals', 'gambling_content gambling_content_partial'),
    Case(g7, 'G1 delivered through WhatsApp', FLOOR, L, L, GAME,
         'delivery gambling_keywords gambling_source', 'dex_webview'),
    Case(p1, 'SBI Rewards KYC with an empty catalogue', FLOOR, S, L, COPY,
         'brand_package_mismatch label_package_mismatch', 'apk_no_signals copycat unusual_label'),
    Case(p2, 'Near-copy of a catalogue label on another package', FLOOR, S, S, COPY,
         'copycat label_package_mismatch', 'signer_mismatch'),
    Case(p3, 'Catalogue package with a different synthetic signer', FLOOR, L, L, COPY,
         'signer_mismatch', 'copycat'),
    Case(p4, 'System Update with no launcher, accessibility, overlay and SMS', FLOOR, L, L,
         ('phishing_impersonation', 'sms_otp_theft', 'banking_overlay', 'device_control'),
         'accessibility accessibility_sensitive hidden_sensitive label_package_mismatch no_launcher overlay sms unusual_label',
         'signer_mismatch'),
    Case(b1, 'Calculator with INTERNET only', EXACT, N, N, (), 'apk_no_signals', 'no_launcher dex_webview'),
    Case(b2, 'PayFast with INTERNET and CAMERA', EXACT, N, N, (), 'apk_no_signals', 'copycat loan_profile'),
    Case(b3, 'Ludo Classic board game', EXACT, N, N, (), 'apk_no_signals', 'gambling_keywords gambling_name_weak'),
    Case(c1, 'Calculator with no classes*.dex member', EXACT, C, C, (), 'code_visibility',
         'apk_unreadable apk_no_signals'),
)
