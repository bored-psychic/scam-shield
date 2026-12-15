"""D38: string-only loan-app clues for the App lookup. Whole words only; no URL, page or file is read.

The words are the APK check's loan list (apk.py: loan, cash, credit, rupee, lend, udhaar, karz) plus their plural or -er / -ing forms, matched
as whole words after the gambling check's tokenisation (NFKC, camelCase and package segments split, letters only). "Google Calendar" and
"Blender" therefore have no lending word, "GoCredit" and "com.example.personal.loan" do. These are clues for the RBI-directory check, not
a finding on their own.
"""
from shield.apps.gambling import _tokens

WORDS = frozenset(('loan', 'loans', 'cash', 'credit', 'credits', 'rupee', 'rupees',
                   'lend', 'lender', 'lenders', 'lending', 'udhaar', 'karz'))


def words(value: str) -> list[str]:
    """The lending words in a lookup string (already bounded by the lookup's 512-character cap), sorted."""
    return sorted(set(_tokens(value)) & WORDS)


CORE_WORDS = frozenset(('loan', 'loans', 'lend', 'lender', 'lenders', 'lending', 'udhaar', 'karz'))


def core_words(value: str) -> list[str]:
    return sorted(set(_tokens(value)) & CORE_WORDS)
