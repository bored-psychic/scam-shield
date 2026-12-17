"""Cracked / modded software wording in an App lookup string. Static phrases only; no list is downloaded, no link or file is opened.

A match is a risk warning, not a scam verdict: the caller raises to Suspicious at most. Matching is on whole words after the gambling
check's tokenisation (NFKC, case-folded, camelCase and package segments split, letters only), so "Hackathon", "Hacker", "Shack" and
"Mods" are different words from "hack" and "mod apk".

Source of the phrases: the project owner's list of 16 December 2026, except where a comment says "added here". No external list.
"""
from shield.apps.gambling import _tokens

TITLE = 'The app name or package contains cracked or modified app wording.'
DETAIL = ('Pirated, cracked or modified software is a common way malware is spread. Install apps only from the official app store. '
          'This wording is a warning sign, not proof that the app is harmful.')
TAG = 'Modified-app wording'

# Phrases that name a tampered or unlocked copy. They count wherever they appear.
STRONG = frozenset((
    # A modified Android package offered outside the store. "modapk" is the one-word spelling (added here).
    ('mod', 'apk'), ('modapk',),
    # Paid features or in-app currency offered without payment.
    ('premium', 'unlocked'), ('unlimited', 'coins'), ('unlimited', 'gems'), ('free', 'premium'),
))
# Single words that say the same thing but also turn up in guides about games, so guide wording cancels them.
SINGLE = frozenset((
    ('modded',),   # altered copy
    ('cracked',),  # licence check removed
    ('hack',),     # cheating or tampered copy
))
GUIDE_WORDS = frozenset(('guide', 'guides', 'tutorial', 'tutorials', 'wiki'))   # added here

# False-alarm control (added here). A phrase that shares a word with one of these does not count; other words in the string still do.
ALLOWED = (
    ('cracked', 'screen'), ('cracked', 'glass'),                             # prank and screen-repair apps
    ('hack', 'and', 'slash'), ('hack', 'n', 'slash'), ('hack', 'slash'),     # a game genre ("&" is not a word)
    ('life', 'hack'), ('growth', 'hack'),                                    # everyday tips; a marketing term
    ('hack', 'the', 'box'), ('hack', 'club'),                                # names of security-learning and coding groups
    ('ethical', 'hack'), ('anti', 'hack'),                                   # security training and protection
    ('hack', 'a', 'thon'), ('hack', 'athon'),                                # split spellings of "hackathon"
    ('premium', 'calculator'),                                               # insurance premium calculators ("Free Premium Calculator")
    ('ad', 'free', 'premium'), ('ads', 'free', 'premium'),                   # an ordinary paid tier
)


def _spans(words, phrases):
    return [range(i, i + len(phrase)) for phrase in phrases for i in range(len(words) - len(phrase) + 1)
            if words[i:i + len(phrase)] == phrase]


def has_wording(value: str) -> bool:
    words = _tokens(value)
    allowed = {i for span in _spans(words, ALLOWED) for i in span}
    phrases = STRONG if GUIDE_WORDS & set(words) else STRONG | SINGLE
    return any(allowed.isdisjoint(span) for span in _spans(words, phrases))
