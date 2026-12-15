"""Pure decision and reason selection for an APK upload."""

from dataclasses import dataclass

from shield.apps import evidence, threat_labels
from shield.apps.engine import loan_access_evidence, payment_answers
from shield.contracts import Effect, Level, LEVEL_RANK


# Values come from fixed predicate vocabularies, never from raw upload values.
Observation = tuple[str, str | int]
Support = frozenset[Observation]


def observations(family: str, *values: str | int) -> Support:
    return frozenset((family, value) for value in values)


@dataclass(frozen=True)
class Finding:
    record: evidence.EvidenceRecord
    support: Support


@dataclass(frozen=True)
class ApkFacts:
    protection: Support = frozenset()


@dataclass(frozen=True)
class ApkCoverage:
    rows: tuple[evidence.CoverageRow, ...]
    has_dex: bool = False
    unreadable: evidence.EvidenceRecord | None = None


@dataclass(frozen=True)
class Gambling:
    early: tuple[Finding, ...] = ()
    content: Finding | None = None
    same_window: bool = False


@dataclass(frozen=True)
class Model:
    flagged: bool | None = None  # Unassessed, assessed clear, flagged.
    aligned: Support = frozenset()


@dataclass(frozen=True)
class ApkAnswers:
    context: tuple[Finding, ...] = ()
    loan: bool = False
    deposit: bool = False
    fee: bool = False


@dataclass(frozen=True)
class RankedFinding:
    record: evidence.EvidenceRecord
    support: Support
    credited: Support
    folded_under: tuple[str, ...] = ()


@dataclass(frozen=True)
class ApkAssessment:
    level: Level
    top_reasons: tuple[evidence.EvidenceRecord, ...]
    ordered_findings: tuple[RankedFinding, ...]


_TIERS = {'info': 0, 'suspicious': 1, 'likely': 2}
_LEVELS = tuple(sorted(LEVEL_RANK, key=LEVEL_RANK.__getitem__))
_OUTCOMES = {'apps.apk_no_signals', 'apps.apk_unreadable', 'apps.code_visibility'}
_LATE_IDS = {'apps.disguised_name', 'apps.unexpected_name', 'apps.hash_malicious', 'apps.brand_package_mismatch'}
_FAILED_ORDER = ('apps.hash_malicious', 'apps.disguised_name', 'apps.apk_unreadable', 'apps.unexpected_name')
_SLOTS = ('apps.signature_invalid', 'apps.hash_malicious', *threat_labels.IDS,
          'apps.ap11_context', 'apps.delivery', 'apps.ap11_filename')
_SLOT_RANK = {key: index for index, key in enumerate(_SLOTS)}
NO_APP_CODE = 'This file contains no app code to inspect, so the absence of warning signs cannot be confirmed.'
ACCESSIBILITY_COMPANIONS = {
    ('sms_permission', 'READ_SMS'): 'read SMS',
    ('sms_permission', 'RECEIVE_SMS'): 'receive SMS',
    ('overlay_permission', 'SYSTEM_ALERT_WINDOW'): 'draw over other apps',
}

# D11: a rule can use another rule's inputs without explaining its finding.
# List the explanations that cover the same clue, subject to support containment.
_EXPLAINED = {
    'apps.accessibility_sensitive': {'apps.accessibility', 'apps.sms', 'apps.overlay'},
    'apps.admin_hidden': {'apps.no_launcher'},
    'apps.contacts_sms': {'apps.sms'},
    'apps.dex_accessibility_overlay': {'apps.accessibility'},
    'apps.gambling_content': {'apps.gambling_keywords'},
    'apps.gambling_disguised': {'apps.gambling_content_partial', 'apps.gambling_keywords',
                                'apps.label_package_mismatch'},
    'apps.gambling_keywords': {'apps.gambling_content_partial'},
    'apps.gambling_source': {'apps.delivery', 'apps.gambling_content_partial', 'apps.gambling_keywords'},
    'apps.hidden_sensitive': {'apps.no_launcher'},
    'apps.loan_disguised': {'apps.label_package_mismatch'},
}


def _rank(finding):
    record = finding.record
    slot = -1 if record.id in _OUTCOMES else _SLOT_RANK.get(record.category or record.id, len(_SLOTS))
    return -_TIERS[record.tier], slot, record.id


def _floor(findings, initial=0):
    return max(initial, max((_TIERS[f.record.tier] for f in findings), default=0))


def _coverage_outcome(rank, facts, coverage):
    if rank == 0 and facts.protection:
        record = evidence.direct('code_visibility', 'The code in this file appears protected; the check cannot see inside it.',
                                 'Archive-layout clues limit the static check. Protection is not proof of harmful behaviour.',
                                 tag='Code visibility', effect=Effect.UNKNOWN, shown_source='Archive directory metadata')
        return Level.CANT_JUDGE, Finding(record, observations('outcome', 'protected') | facts.protection)
    if not coverage.has_dex:
        record = evidence.direct('code_visibility', NO_APP_CODE, '', tag='Code visibility',
                                 effect=Effect.NEUTRAL, shown_source='Archive directory metadata')
        return _LEVELS[rank] if rank else Level.CANT_JUDGE, Finding(record, observations('outcome', 'absent_dex'))
    if rank == 0:
        record = evidence.direct('apk_no_signals', 'No warning signs found', 'Only the supported static checks were performed.',
                                 tag='Static checks', effect=Effect.NEUTRAL, shown_source=None)
        return _LEVELS[rank], Finding(record, observations('outcome', 'clean'))
    return _LEVELS[rank], None


def _affirmatives(rank, answers):
    findings = []
    if answers.loan:
        rank = min(2, rank + 1)
        answer = loan_access_evidence(Effect.DANGER if rank == 2 else Effect.CAUTION)
        # The upload loan record has the same copy but the static finding tag.
        record = evidence.from_signal('loan_answer', answer.title, answer.detail, strong=rank == 2,
                                      info=False, shown_source=answer.source)
        findings.append(Finding(record, observations('answer', 'loan_access')))
    level, payments = payment_answers(_LEVELS[rank], 'yes' if answers.deposit else None, 'yes' if answers.fee else None)
    findings.extend(Finding(evidence.from_answer(answer), observations('answer', answer.id))
                    for answer in payments)
    return LEVEL_RANK[level], findings


def _model_finding(model):
    record = evidence.from_signal('permission_profile',
        'The permission profile resembles profiles labelled as malware in a public dataset.',
        'A local permission-only classifier adds a warning sign, not proof of malware. Static findings still apply.',
        strong=False, info=False, shown_source='Local public-data permission classifier')
    return Finding(record, model.aligned)


def _represents(candidate, other):
    if not other.support or not other.support <= candidate.support:
        return False
    a, b = candidate.record, other.record
    if a.id == 'apps.accessibility_sensitive' and b.id in ('apps.sms', 'apps.overlay'):
        if not all(key in ACCESSIBILITY_COMPANIONS and ACCESSIBILITY_COMPANIONS[key] in a.detail
                   for key in other.support):
            return False
    if (b.id not in _EXPLAINED.get(a.id, ())
            and (a.title, a.detail, a.shown_source) != (b.title, b.detail, b.shown_source)):
        return False
    if a.tier != b.tier:
        return _TIERS[a.tier] > _TIERS[b.tier]
    return candidate.support > other.support or _rank(candidate) < _rank(other)


def _rank_readable(findings, outcome, level):
    tail = outcome if outcome is not None and level in (Level.SUSPICIOUS, Level.LIKELY_SCAM) else None
    with_outcome = (*findings, outcome) if outcome is not None else findings
    assert len({f.record.id for f in with_outcome}) == len(with_outcome)
    ordered = sorted((f for f in with_outcome if f is not tail), key=_rank)
    primary = []
    folded = {}
    # Visit potential representatives first. A finding can only be folded into
    # an explanation that survives, even when several rules share its inputs.
    for finding in sorted(ordered, key=lambda f: (_rank(f)[0], -len(f.support), _rank(f)[1:])):
        representative = min((p for p in primary if _represents(p, finding)), key=_rank, default=None)
        if representative is None or finding.record.id in _OUTCOMES:
            primary.append(finding)
        else:
            folded[finding.record.id] = (representative.record.id,)
    primary.sort(key=_rank)
    return _assemble(level, primary, ordered, folded, tail)


def _assemble(level, primary, ordered, folded, tail=None):
    owned: Support = frozenset()
    entries = []
    ranks = {}
    for index, finding in enumerate(primary):
        ranks[finding.record.id] = index
        entries.append(RankedFinding(finding.record, finding.support, finding.support - owned))
        owned |= finding.support
    details = sorted((f for f in ordered if f.record.id in folded),
                     key=lambda f: (ranks[folded[f.record.id][0]], _rank(f)))
    entries.extend(RankedFinding(f.record, f.support, frozenset(), folded[f.record.id]) for f in details)
    if tail is not None:
        entries.append(RankedFinding(tail.record, tail.support, tail.support - owned))
    reasons = [finding.record for finding in primary
               if level in (Level.NO_WARNING_SIGNS, Level.CANT_JUDGE)
               or finding.record.tier in threat_labels.RAISING_TIERS]
    return ApkAssessment(level, tuple(reasons[:3]), tuple(entries))


def combine_apk_assessment(
    findings: tuple[Finding, ...], facts: ApkFacts, coverage: ApkCoverage, gambling: Gambling,
    model: Model, answers: ApkAnswers,
) -> ApkAssessment:
    """Apply the legacy level phases, then rank and assign observation credit."""
    assert len({f.record.id for f in findings}) == len(findings)
    if coverage.unreadable is not None:
        eligible = {f.record.id: f for f in findings if f.record.id in _FAILED_ORDER}
        eligible['apps.apk_unreadable'] = Finding(coverage.unreadable, observations('outcome', 'unreadable'))
        ordered = [eligible[key] for key in _FAILED_ORDER if key in eligible]
        rank = _floor(f for f in ordered if f.record.id in ('apps.hash_malicious', 'apps.disguised_name'))
        return _assemble(_LEVELS[rank] if rank else Level.CANT_JUDGE, ordered, ordered, {})

    early = [f for f in findings if f.record.id not in _LATE_IDS] + list(gambling.early) + list(answers.context)
    rank, replies = _affirmatives(_floor(early), answers)
    late = [f for f in findings if f.record.id in _LATE_IDS]
    if model.flagged:
        late.append(_model_finding(model))
    if gambling.content is not None:
        late.append(gambling.content)
    rank = _floor(late, rank)
    level, outcome = _coverage_outcome(rank, facts, coverage)
    return _rank_readable((*early, *replies, *late), outcome, level)
