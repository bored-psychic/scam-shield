import copy

import pytest

from email_golden import normalise_relative_age, report_digest


@pytest.mark.parametrize('unit', ['min', 'h', 'day', 'days', 'months', 'years'])
def test_only_complete_age_phrase_is_replaced(unit):
    assert normalise_relative_age(f'Before: updated 46 {unit} ago; after.') == 'Before: <relative-list-age>; after.'


@pytest.mark.parametrize('text', [
    'updated', 'updated 2 days', '2 days ago', '2 days', 'Updated 2 days ago',
    'updated 2 weeks ago', 'updated 2.5 h ago', 'updated two h ago',
    'preupdated 2 h ago', 'updated 2 h agone', 'updated  2 h ago',
    'updated\n2 h ago', 'registered 2 days ago', '1 day ago', '3 months ago', '2 years ago',
])
def test_near_misses_are_unchanged(text):
    assert normalise_relative_age(text) == text


def test_different_ages_have_equal_hashes():
    first = {'source': 'Tranco list updated 46 h ago'}
    second = {'source': 'Tranco list updated 2 days ago'}
    assert normalise_relative_age(first) == normalise_relative_age(second)
    assert report_digest(first) == report_digest(second)


def test_other_report_content_and_input_are_preserved():
    original = {'updated 2 h ago': 'key is unchanged', 'source': 'updated 2 h ago',
                'score': 0.988, 'level': 'likely_scam', 'reasons': ['A specific warning'],
                'meta': {'models': {'text': 'muril fc3bdaf1'}, 'ms': 123},
                'children': [{'source': 'updated 1 min ago', 'value': None}], 'flag': True}
    before = copy.deepcopy(original)
    expected = copy.deepcopy(original)
    expected['source'] = '<relative-list-age>'
    expected['children'][0]['source'] = '<relative-list-age>'
    assert normalise_relative_age(original) == expected
    assert original == before
    for field, changed in [('score', 0.987), ('level', 'suspicious'),
                           ('reasons', ['A deliberately different warning']), ('meta', {'ms': 124})]:
        different = copy.deepcopy(original)
        different[field] = changed
        assert report_digest(different) != report_digest(original)


def test_signed_age_emitted_by_future_list_timestamp():
    assert normalise_relative_age('updated -1 h ago') == '<relative-list-age>'
