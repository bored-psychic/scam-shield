"""Bounded string-only gambling clues; no URLs or APK code are read."""
import re
import unicodedata

from shield.apps.gambling_terms import MONEY, PHRASES, RUMMY, RUMMY_COMPOUNDS

TITLE = 'The app name or package contains gambling-related wording.'
DETAIL = ('Betting, prediction or money-game wording is a warning sign, not proof of gambling, '
          'fraud or unlawful activity. Ordinary games and unrelated names can use these words.')
SOURCE_TITLE = 'Gambling-related wording is combined with a message-service or direct-link source.'
_SOURCE_NAMES = {'whatsapp': 'WhatsApp', 'telegram': 'Telegram', 'external_link': 'a direct link'}
MESSAGE_SOURCES = frozenset(_SOURCE_NAMES)


def source_detail(source):
    return (f'Your answer says the app file came through {_SOURCE_NAMES[source]} outside the Play Store. '
            'Together with the name or package clue, this is an additional warning sign, not proof of behaviour.')


def _tokens(value):
    # Each input is already parser/lookup-bounded. Cap again before normalisation.
    value = unicodedata.normalize('NFKC', value[:8192])
    value = re.sub(r'([a-z])([A-Z])', r'\1 \2', value)
    value = re.sub(r'([A-Z])([A-Z][a-z])', r'\1 \2', value)
    return tuple(re.findall(r'[^\W\d_]+', value.casefold()))


def has_keywords(*values):
    tokens = [_tokens(value) for value in values]
    words = {word for sequence in tokens for word in sequence}
    if words & RUMMY_COMPOUNDS or (words & RUMMY and words & MONEY):
        return True
    return any(sequence[i:i + len(phrase)] == phrase
               for sequence in tokens for phrase in PHRASES
               for i in range(len(sequence) - len(phrase) + 1))


def _cue_key(phrase):
    return 'teenpatti' if phrase == ('teen', 'patti') else ' '.join(phrase)


def name_cues(package, label):
    """Fixed cues from each field, including rummy and money split across the fields."""
    tokens = (('package', _tokens(package)), ('label', _tokens(label)))
    words = {word for _, sequence in tokens for word in sequence}
    split_rummy = bool(words & RUMMY and words & MONEY)
    return frozenset(('same_gambling_name', f'{role}:{cue}') for role, sequence in tokens for cue in (
        (set(sequence) & (RUMMY_COMPOUNDS | (RUMMY | MONEY if split_rummy else frozenset())))
        | {_cue_key(phrase) for phrase in PHRASES if any(
            sequence[i:i + len(phrase)] == phrase for i in range(len(sequence) - len(phrase) + 1))}))
