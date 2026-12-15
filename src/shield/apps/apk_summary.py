"""Lv1c: the category summary ("What this file shows") and the coverage facts ("What the check read") of an App file Report.

Every user-facing string is copied from docs/plans/apk_lv1c_copy.md (owner-approved 2026-11-23); the constant names follow its
ids (CAT-B -> CAT_B). Pure: no I/O, and no text from the uploaded file ever enters a value (numbers come from integer
coverage counts, names from threat_labels). Schema 6 is unchanged: everything is carried as ordinary Report facts.
"""
from shield.apps import evidence, threat_labels
from shield.apps.brand_identity import Coverage
from shield.contracts import Effect, Fact

# ---- section 2: "What this file shows" ----------------------------------------------------------------------------
CAT_H = 'What this file shows'
CAT_I = ("The threat categories that this file's warning signs point to. "
         'A category is a warning sign, not proof of how the app behaves.')
CAT_B = 'Based on {sources}.'
CAT_S1 = "the app's declared details"
CAT_S3 = 'text inside the file'
CAT_S4 = 'code text'
CAT_S8 = 'the file name'
CAT_S5 = 'the local app catalogue'
CAT_S6 = 'the local RBI list'
CAT_S7 = 'your answers'
CAT_BRAND_REFERENCE = 'the local brand reference lists'
PHRASE_ORDER = (CAT_S1, CAT_S3, CAT_S4, CAT_S8, CAT_S5, CAT_S6, CAT_BRAND_REFERENCE, CAT_S7)
CAT_W_APP = 'Based only on code text. Code outside the known libraries refers to it.'
CAT_W_UNK = 'Based only on code text. Its source could not be determined, so this is weaker evidence.'
CAT_W_SDK = 'Based only on code text in a known library. This is weaker evidence about this app.'
CAT_W_UNREF = 'Based only on code text that no code read here refers to. This is weaker evidence.'
WEAKER = {'app_code': CAT_W_APP, 'unknown': CAT_W_UNK, 'sdk_code': CAT_W_SDK, 'unreferenced': CAT_W_UNREF}
SCOPE_PRECEDENCE = ('app_code', 'unknown', 'sdk_code', 'unreferenced')
CAT_F = 'The warning signs found do not match a specific threat category. Each one is listed under Why.'
CAT_F_MORE = 'The warning signs found do not match a specific threat category. See Why and Other observations.'
CAT_F_L = 'Threat category'

GAMBLING_SOURCE_SHOWN = 'Declared manifest metadata and supplied answers'
FILE_NAME_SHOWN = 'Browser file name metadata'
RAISING_LEVELS = ('suspicious', 'likely_scam')

# ---- section 4: "What the check read" -----------------------------------------------------------------------------
COV_H = 'What the check read'
COV_I = 'How much of each part of the file was read. The app was not installed or run.'
COVERAGE_SOURCE = 'Static APK metadata'
COV_LABELS = {
    'manifest': 'App manifest',                      # COV-L-MAN
    'certificate': 'Signer certificates',            # COV-L-CRT
    'dex_strings': 'Code text (DEX)',                # COV-L-DXS
    'resources': 'Resource text',                    # COV-L-RES
    'bundled_text': 'Bundled text files',            # COV-L-BUN
    'native_libraries': 'Native library list',       # COV-L-NAT
    'signature_verification': 'Signature check',     # COV-L-SIG
    'dex_structure': 'Code references (DEX)',        # COV-L-DXT
}
COVERAGE_PARTS = tuple(p for p in evidence.PARTS if p != 'bundle')   # no coverage_bundle fact (owner decision 5)
COV_MAN_C = 'Read in full. It requests {p} permissions and declares {c} components.'
COV_MAN_P = 'Read in part. Some declared values could not be resolved, so the checks that use them are limited.'
# Lv3b (docs/plans/apk_lv3b_design.md section 10, OWNER DECISION OD12): the certificate lines no longer say "The signature was
# not verified."; the Signature check line states the result.
COV_CRT_C = 'Read: {n} signer certificates.'
COV_CRT_P = 'Read in part: {reason}.'
COV_CRT_N = 'No readable signer certificate was found.'
COV_DXS_C = 'Read the string tables of {f} code files: {s} strings.'
COV_DXS_P = 'Read the string tables of {f} code files: {s} strings. Some long strings were read only in their first 4 KiB.'
COV_NOCODE_S = 'This file contains no code files (DEX), so no code text was read.'
COV_RES_C = 'Read the default text and labels in the resource table.'
COV_RES_P = 'Read in part. Some resource text could not be read.'
COV_RES_N = 'This file has no resource table.'
COV_BUN_C = 'Read {s} supported text files.'
COV_BUN_C0 = 'No supported text files were found.'
COV_BUN_P = 'Read {s} of {e} supported text files. Some files could not be read within the limits.'
COV_BUN_X = '{b} files in binary formats were not read.'
COV_BUN_X1 = '1 file in a binary format was not read.'
COV_BUN_N = 'Bundled text files were not read.'
COV_NAT_C = 'Names and sizes of {f} library files were listed. Their contents were not read.'
COV_NAT_C0 = 'No native library files were found.'
COV_NAT_P = 'Names and sizes were listed in part: a listing limit was reached. Their contents were not read.'
# Lv3b: the Signature check line, one value per outcome (design section 10). {schemes} names v1, v2, v3 and v3.1.
COV_SIG_V = 'Verified ({schemes}). The signed contents are unchanged. This does not identify the publisher.'
COV_SIG_X = 'Not checked here: {schemes}.'
COV_SIG_S1 = ('The signature also states that the file was signed with {schemes}, but that signature is missing. '
              'Recent Android versions refuse to install such a file.')
COV_SIG_S2 = ('The signature also states that the file was signed with {schemes}, but those signatures are missing. '
              'Recent Android versions refuse to install such a file.')
COV_SIG_F = 'Does not verify ({schemes}). The file was changed after it was signed, or the signature is forged.'
COV_SIG_U = "Signature scheme not supported here: {reason}. The file's integrity and publisher are not confirmed."
COV_SIG_N = "No complete signature was found, so the file's integrity and publisher are not confirmed."
COV_DXT_C = ('Read the class and method lists and the instructions that call methods or load text, within fixed limits. '
             'No instruction was run.')
COV_DXT_P = ('Read in part: {reason}. Code clues are shown, but whether they come from the app or a known library '
             'could not be determined.')
COV_NOCODE_T = 'This file contains no code files (DEX), so no code references were read.'
COV_ANY_N = 'Not read.'
COV_BRAND_LABEL = 'Bank and UPI name check'
COV_BRAND_NO_REFERENCE = 'Not checked. A required local reference is unavailable.'
COV_BRAND_NO_METADATA = 'Not checked. A readable app name and package are required.'
COV_BRAND_COMPLETE = 'Completed. The comparison covers selected bank, payment and lending app names.'
COV_BRAND_PARTIAL = 'Partial. Local references cover some of the listed brands in the app name.'
COV_BRAND_INCOMPLETE = 'Not checked. The local references for the listed brands in the app name are incomplete.'


def brand_coverage_fact(state):
    value, status = {
        Coverage.NO_REFERENCE: (COV_BRAND_NO_REFERENCE, 'skipped'),
        Coverage.NO_METADATA: (COV_BRAND_NO_METADATA, 'skipped'),
        Coverage.COMPLETE: (COV_BRAND_COMPLETE, 'ok'),
        Coverage.PARTIAL: (COV_BRAND_PARTIAL, 'ok'),
        Coverage.INCOMPLETE: (COV_BRAND_INCOMPLETE, 'skipped'),
    }[state]
    return Fact(key='coverage_brand_package', label=COV_BRAND_LABEL, value=value, status=status, effect=Effect.NEUTRAL)
REASONS = {'budget': 'a size limit was reached',                       # RSN-BUDGET
           'deadline': 'the time limit was reached',                   # RSN-DEADLINE
           'malformed': 'part of the data could not be parsed',        # RSN-MALFORMED
           'unsupported_opcode': 'some instructions are not supported here',   # RSN-OPCODE
           'unsupported': 'its format, key or algorithm is outside the supported set',   # RSN-UNSUPPORTED (Lv3b)
           None: 'some items could not be read'}                       # RSN-NONE


SCHEME_BITS = ((1, 'v1'), (2, 'v2'), (4, 'v3'), (8, 'v3.1'))   # the bitmasks of apk_signature.SignatureResult


def _join(phrases):
    """'A', 'A and B', 'A, B and C' (no comma before 'and')."""
    return phrases[0] if len(phrases) == 1 else ', '.join(phrases[:-1]) + ' and ' + phrases[-1]


def schemes_text(mask):
    """'v2', 'v2 and v3', 'v2, v3 and v3.1' from a scheme bitmask."""
    names = [name for bit, name in SCHEME_BITS if mask & bit]
    if not names:
        raise ValueError('no scheme in the mask')
    return _join(names)


def _signature_value(row, c):
    """Lv3b: the outcome comes from the counts, in this order: failed, then verified, then not supported."""
    if c['schemes_failed']:
        return COV_SIG_F.format(schemes=schemes_text(c['schemes_failed']))
    if c['schemes_verified']:
        value = COV_SIG_V.format(schemes=schemes_text(c['schemes_verified']))
        if c['schemes_unchecked']:
            value += ' ' + COV_SIG_X.format(schemes=schemes_text(c['schemes_unchecked']))
        stripped = c['schemes_stripped']
        if stripped:
            template = COV_SIG_S1 if len([bit for bit, _ in SCHEME_BITS if stripped & bit]) == 1 else COV_SIG_S2
            value += ' ' + template.format(schemes=schemes_text(stripped))
        return value
    return COV_SIG_U.format(reason=REASONS[row.reason])


def phrases_of(record):
    """The CAT-S phrase(s) of one raising record. Raises ValueError for an origin with no approved phrase."""
    if record.shown_source == GAMBLING_SOURCE_SHOWN:
        return (CAT_S1, CAT_S7)
    if record.source == 'manifest':
        return (CAT_S1,)
    if record.source in ('resources', 'bundled_text'):
        return (CAT_S3,)
    if record.source == 'dex_strings':
        return (CAT_S4,)
    if record.source == 'answers':
        return (CAT_S8,) if record.shown_source == FILE_NAME_SHOWN else (CAT_S7,)
    if record.source == 'catalogue':
        return (CAT_S5,)
    if record.source == 'rbi_list':
        return (CAT_S6,)
    if record.source == 'brand_reference':
        return (CAT_S1, CAT_BRAND_REFERENCE)
    raise ValueError(f'no category phrase for source {record.source!r} ({record.id})')


def basis(records):
    """The basis sentence of one category from its Suspicious and Likely records (sections 2.3 and 2.4)."""
    if not records:
        raise ValueError('a category needs at least one raising record')
    if all(r.source == 'dex_strings' for r in records):
        scopes = {r.scope for r in records}
        return WEAKER[next(s for s in SCOPE_PRECEDENCE if s in scopes)]
    found = {p for r in records for p in phrases_of(r)}
    return CAT_B.format(sources=_join([p for p in PHRASE_ORDER if p in found]))


def category_facts(records, level, *, selected):
    """Section 3: one fact per category in categories_found() order, or the fallback fact, only at Suspicious or Likely scam."""
    if getattr(level, 'value', level) not in RAISING_LEVELS:
        return []
    facts = []
    for category in threat_labels.categories_found(records):
        raising = [r for r in records if r.category == category and r.tier in threat_labels.RAISING_TIERS]
        facts.append(Fact(key='category_' + category, label=threat_labels.name_of(category), value=basis(raising),
                          effect=Effect.DANGER if any(r.tier == 'likely' for r in raising) else Effect.CAUTION,
                          status='ok', why=None, source=None))
    if not facts:
        warnings = {r.id for r in records if r.tier in threat_labels.RAISING_TIERS}
        value = CAT_F if warnings <= {r.id for r in selected} else CAT_F_MORE
        facts.append(Fact(key='category_none', label=CAT_F_L, value=value, effect=Effect.NEUTRAL,
                          status='ok', why=None, source=None))
    return facts


def _fill(template, name, count, plural, singular):
    """Put a count into a copy-sheet template: '{name} <plural>' becomes '<count> <plural>', or '1 <singular>' (section 0)."""
    target = '{' + name + '} ' + plural
    if target not in template:
        raise ValueError(target)
    return template.replace(target, f'{count} {singular if count == 1 else plural}')


def _counts(row):
    return dict(row.counts)


def coverage_value(row, *, no_code):
    """Section 4.3: the value of one coverage fact. `no_code`: the file has no code files (DEX)."""
    c, status, part = _counts(row), row.status, row.part
    if part == 'manifest':
        if status == 'complete':
            value = _fill(COV_MAN_C, 'p', c['permissions'], 'permissions', 'permission')
            return _fill(value, 'c', c['components'], 'components', 'component')
        if status == 'partial':
            return COV_MAN_P
    elif part == 'certificate':
        if status == 'complete':
            return _fill(COV_CRT_C, 'n', c['certificates'], 'signer certificates', 'signer certificate')
        if status == 'partial':
            return COV_CRT_P.format(reason=REASONS[row.reason])
        return COV_CRT_N
    elif part == 'dex_strings':
        if status in ('complete', 'partial'):
            value = _fill(COV_DXS_C if status == 'complete' else COV_DXS_P, 'f', c['files'], 'code files', 'code file')
            return _fill(value, 's', c['strings'], 'strings', 'string')
        if no_code:
            return COV_NOCODE_S
    elif part == 'resources':
        return {'complete': COV_RES_C, 'partial': COV_RES_P, 'not_assessed': COV_RES_N}[status]
    elif part == 'bundled_text':
        if status == 'not_assessed':
            return COV_BUN_N
        if status == 'partial':
            value = COV_BUN_P.format(s=c['scanned'], e=c['eligible'])
        elif c['eligible'] > 0:
            value = _fill(COV_BUN_C, 's', c['scanned'], 'supported text files', 'supported text file')
        else:
            value = COV_BUN_C0
        if c['binary'] > 0:
            value += ' ' + (COV_BUN_X1 if c['binary'] == 1 else COV_BUN_X.format(b=c['binary']))
        return value
    elif part == 'native_libraries':
        if status == 'partial':
            return COV_NAT_P
        if status == 'complete':
            # Copy sheet 4.3: the singular form is "library file was" (as approved; see the Lv1c report).
            return _fill(COV_NAT_C, 'f', c['files'], 'library files were', 'library file was') if c['files'] else COV_NAT_C0
    elif part == 'signature_verification':
        if status == 'not_assessed':
            return COV_SIG_N
        return _signature_value(row, c)
    elif part == 'dex_structure':
        if status == 'complete':
            return COV_DXT_C
        if status == 'partial':
            return COV_DXT_P.format(reason=REASONS[row.reason])
        if no_code:
            return COV_NOCODE_T
    else:
        raise ValueError('no coverage fact for part ' + part)
    return COV_ANY_N


def coverage_facts(rows):
    """Section 4.1: eight facts in evidence.PARTS order without `bundle`, for a readable file only."""
    by_part = {r.part: r for r in rows}
    if tuple(by_part) != evidence.PARTS:
        raise ValueError('coverage rows must be in PARTS order')
    no_code = by_part['dex_strings'].status == 'not_assessed'
    return [Fact(key='coverage_' + part, label=COV_LABELS[part], value=coverage_value(by_part[part], no_code=no_code),
                 effect=Effect.NEUTRAL, status='skipped' if by_part[part].status == 'not_assessed' else 'ok',
                 why=None, source=COVERAGE_SOURCE)
            for part in COVERAGE_PARTS]
