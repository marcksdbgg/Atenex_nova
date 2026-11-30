"""Synthetic occurrence, boundary and provenance cases; no real page outputs."""

import copy
import json

import pytest
from legal_extraction_critical_units import UNIT_TYPES, evaluate_critical_units


def unit(reference, start, end, *, uid='u1', kind='number_date_amount_or_duration'):
    return {
        'unit_id': uid, 'type': kind, 'block_id': 'b1',
        'raw_char_start': start, 'raw_char_end': end,
        'quote': reference[start:end], 'context_before': reference[:start],
        'context_after': reference[end:], 'scorable': True, 'uncertainty': None,
    }


def unresolved(uid='unreadable', kind='legal_reference_or_ordinal'):
    return {
        'unit_id': uid, 'type': kind, 'block_id': 'b2',
        'raw_char_start': None, 'raw_char_end': None, 'quote': None,
        'context_before': None, 'context_after': None,
        'scorable': False, 'uncertainty': 'Visible source word is not resolved',
    }


def assess(reference, candidate, units, **overrides):
    options = {'reference_resolved': True, 'max_alignment_cells': 100_000,
               'scope_limit': 'Synthetic canonical page and supplied projected view only'}
    options.update(overrides)
    return evaluate_critical_units(reference, candidate, units, **options)


def test_repeated_number_gets_no_credit_from_a_different_occurrence():
    reference = '10 10'
    result = assess(reference, '10', [unit(reference, 0, 2, uid='first'),
                                    unit(reference, 3, 5, uid='second')])
    assert [r['state'] for r in result['units']] == ['missing', 'exact']
    assert result['units'][0]['candidate_view_raw_spans'] == []
    assert result['units'][1]['candidate_view_raw_spans'] == [{'start': 0, 'end': 2, 'quote': '10'}]
    assert result['global_alignment']['tie_order'] == [
        'equal_diagonal', 'substitution_diagonal', 'reference_deletion', 'candidate_insertion']
    assert result['counts']['literal_error_rate'] == 0.5


def test_reference_suffix_change_is_not_repaired_by_another_matching_reference():
    reference = 'Artículo 25-A; Artículo 25-A.'
    start = reference.index('25-A')
    second = reference.index('25-A', start + 1)
    result = assess(reference, 'Artículo 25-B; Artículo 25-A.', [
        unit(reference, start, start + 4, uid='first', kind='legal_reference_or_ordinal'),
        unit(reference, second, second + 4, uid='second', kind='legal_reference_or_ordinal')])
    assert [r['state'] for r in result['units']] == ['substituted', 'exact']
    changed = result['units'][0]
    assert changed['literal_edit_counts']['substitution'] == 1
    assert changed['candidate_view_raw_spans'][0]['quote'] == '25-B'
    assert result['legal_materiality_evaluated'] is False


def test_removed_negation_and_partial_exception_are_literal_mismatches():
    reference = 'no procede salvo flagrancia'
    negation = unit(reference, 0, 2, kind='negation')
    result = assess(reference, 'procede salvo flagrancia', [negation])
    assert result['units'][0]['state'] == 'missing'
    assert result['counts_by_type']['negation']['literal_mismatches'] == 1
    limited = 'salvo flagrancia'
    result = assess(limited, 'salvo', [unit(limited, 0, len(limited),
                                           kind='exception_or_limiting_condition')])
    assert result['units'][0]['state'] == 'substituted'
    assert result['units'][0]['literal_edit_counts']['deletion'] > 0


@pytest.mark.parametrize('candidate,location', [
    ('xA25y', 'start_boundary'), ('x25Ay', 'end_boundary'), ('x2A5y', 'interior')])
def test_insertions_at_both_boundaries_and_interior_prevent_exact(candidate, location):
    reference = 'x25y'
    result = assess(reference, candidate, [unit(reference, 1, 3)])
    row = result['units'][0]
    assert row['state'] == 'boundary_extra'
    assert [e['location'] for e in row['insertion_events']] == [location]
    assert row['insertion_events'][0]['candidate_view_raw_spans'][0]['quote'] == 'A'


@pytest.mark.parametrize('candidate', ['Ax25y', 'x25yA'])
def test_insertions_beyond_unit_boundaries_do_not_change_that_unit(candidate):
    reference = 'x25y'
    result = assess(reference, candidate, [unit(reference, 1, 3)])
    assert result['units'][0]['state'] == 'exact'
    assert len(result['unmatched_candidate_insertions']) == 1


def test_shared_boundary_insertion_affects_two_units_but_is_one_global_edit():
    result = assess('ab', 'aXb', [unit('ab', 0, 1, uid='left'), unit('ab', 1, 2, uid='right')])
    assert [r['state'] for r in result['units']] == ['boundary_extra', 'boundary_extra']
    assert result['global_alignment']['insertions'] == 1
    assert result['counts']['literal_mismatches'] == 2
    assert result['units'][0]['insertion_events'][0]['location'] == 'end_boundary'
    assert result['units'][1]['insertion_events'][0]['location'] == 'start_boundary'


def test_insertion_state_keeps_mixed_substitution_and_deletion_evidence():
    result = assess('ab', 'aXYZ', [unit('ab', 0, 2)])
    row = result['units'][0]
    assert row['state'] == 'boundary_extra'
    assert row['literal_edit_counts']['substitution'] == 1
    assert row['literal_edit_counts']['insertion'] == 2
    assert row['candidate_view_raw_spans'] == [{'start': 0, 'end': 4, 'quote': 'aXYZ'}]


def test_nfc_bom_crlf_and_whitespace_maps_preserve_actual_raw_coordinates():
    reference = '\ufeff  Arti\u0301culo\r\n25-A no '
    article_start = reference.index('Arti')
    article_end = reference.index('\r')
    number_start = reference.index('25-A')
    negation_start = reference.index('no')
    result = assess(reference, 'Artículo 25-A no', [
        unit(reference, article_start, article_end, uid='article', kind='legal_reference_or_ordinal'),
        unit(reference, number_start, number_start + 4, uid='number'),
        unit(reference, negation_start, negation_start + 2, uid='negation', kind='negation')])
    assert [r['state'] for r in result['units']] == ['exact'] * 3
    assert result['units'][0]['candidate_view_raw_spans'] == [{'start': 0, 'end': 8, 'quote': 'Artículo'}]
    mapping = result['normalization_maps']['reference']
    assert mapping['characters'][3]['raw_spans'] == [[6, 8]]
    assert mapping['characters'][8]['raw_spans'] == [[12, 14]]
    assert mapping['removed'][0]['raw_spans'] == [[0, 1]]
    assert result['coordinate_systems']['candidate_native_offsets_available'] is False


def test_candidate_decomposed_characters_and_space_runs_quote_supplied_view():
    reference = 'Artículo 25-A'
    candidate = '\ufeff Arti\u0301culo\r\n\t25-A  '
    result = assess(reference, candidate, [unit(reference, 0, len(reference))])
    assert result['units'][0]['state'] == 'exact'
    spans = result['units'][0]['candidate_view_raw_spans']
    assert spans == [{'start': 2, 'end': len(candidate) - 2, 'quote': candidate[2:-2]}]
    assert result['normalization_maps']['candidate_view']['text'] == reference


def test_noncontiguous_unicode_origins_are_not_flattened_into_false_raw_ranges():
    reference = 'a\u0315\u0300'
    result = assess(reference, 'à\u0315', [unit(reference, 0, 3)])
    assert result['units'][0]['state'] == 'exact'
    assert result['units'][0]['operation_trace'][0]['reference_raw_spans'] == [[0, 1], [2, 3]]
    partial = assess(reference, 'à\u0315', [unit(reference, 2, 3)])
    assert partial['units'][0]['state'] == 'unknown'
    assert partial['units'][0]['unknown_reason'] == 'normalization_crosses_unit_boundary'


def test_reordering_across_another_unit_character_does_not_invent_a_contiguous_span():
    reference = 'q\u0327\u0315\u0300'
    result = assess(reference, 'q\u0327\u0300\u0315', [unit(reference, 1, 3)])
    assert result['units'][0]['state'] == 'unknown'
    assert result['units'][0]['unknown_reason'] == 'normalization_reorders_unit_across_context'


def test_a_collapsed_whitespace_origin_crossing_a_unit_boundary_is_unknown():
    reference = 'a \tb'
    result = assess(reference, 'a b', [unit(reference, 0, 2)])
    assert result['units'][0]['state'] == 'unknown'
    assert result['units'][0]['unknown_reason'] == 'normalization_crosses_unit_boundary'
    assert result['counts']['known_units'] == 0 and result['counts']['unknown'] == 1


def test_unit_reduced_entirely_by_normalization_is_unknown_not_exact():
    result = assess('\ufeff', '', [unit('\ufeff', 0, 1)])
    assert result['units'][0]['state'] == 'unknown'
    assert result['units'][0]['unknown_reason'] == 'unit_has_no_normalized_characters'
    assert result['units'][0]['normalization_removed_reference_spans'] == [[0, 1]]


@pytest.mark.parametrize('candidate', ['“no”', "'no'", '"NO"'])
def test_quotes_case_and_changed_length_are_never_folded_or_repaired(candidate):
    reference = '"no"'
    result = assess(reference, candidate, [unit(reference, 0, 4, kind='negation')])
    assert result['units'][0]['state'] != 'exact'
    for span in result['units'][0]['candidate_view_raw_spans']:
        assert span['quote'] == candidate[span['start']:span['end']]


def test_added_quotes_change_length_and_are_visible_on_both_unit_boundaries():
    result = assess('no', '“no”', [unit('no', 0, 2, kind='negation')])
    row = result['units'][0]
    assert row['state'] == 'boundary_extra'
    assert {item['location'] for item in row['insertion_events']} == {'start_boundary', 'end_boundary'}
    assert row['candidate_view_raw_spans'] == [{'start': 0, 'end': 4, 'quote': '“no”'}]


def test_offsets_count_unicode_codepoints_including_astral_characters_not_bytes():
    result = assess('🙂25', '🙂25', [unit('🙂25', 1, 3)])
    assert result['units'][0]['state'] == 'exact'
    assert result['units'][0]['candidate_view_raw_spans'] == [{'start': 1, 'end': 3, 'quote': '25'}]


def test_missing_candidate_and_observed_empty_text_have_different_denominators():
    units = [unit('25', 0, 2)]
    missing = assess('25', None, units)
    empty = assess('25', '', units)
    assert missing['units'][0]['state'] == 'unknown'
    assert missing['counts']['known_units'] == 0 and missing['counts']['literal_error_rate'] is None
    assert missing['counts']['planned_units'] == empty['counts']['planned_units'] == 1
    assert empty['units'][0]['state'] == 'missing'
    assert empty['counts']['known_units'] == 1 and empty['counts']['literal_error_rate'] == 1


@pytest.mark.parametrize('options,reason', [
    ({'reference_resolved': False}, 'reference_unresolved'),
    ({'candidate_view_resolved': False}, 'candidate_view_unresolved'),
    ({'max_alignment_cells': 1}, 'alignment_cell_limit_exceeded')])
def test_unresolved_source_projection_and_cell_limit_preserve_unknown(options, reason):
    result = assess('25', '25', [unit('25', 0, 2)], **options)
    assert result['units'][0]['state'] == 'unknown'
    assert result['units'][0]['unknown_reason'] == reason
    assert result['global_alignment'] is None
    assert result['counts']['planned_units'] == result['counts']['unknown'] == 1
    assert result['all_critical_units_exact'] is None


def test_unknown_unit_with_known_units_retains_separate_all_known_and_page_flags():
    units = [unit('25', 0, 2), unresolved()]
    result = assess('25', '25', units)
    assert [r['state'] for r in result['units']] == ['exact', 'unknown']
    assert result['counts']['planned_units'] == 2
    assert result['counts']['known_units'] == result['counts']['unknown'] == 1
    assert result['all_known_units_exact'] is True
    assert result['all_critical_units_exact'] is None and result['has_unknowns'] is True
    assert result['counts_by_type']['legal_reference_or_ordinal']['literal_error_rate'] is None
    absent_reference = assess(None, '25', [unresolved()])
    assert absent_reference['units'][0]['unknown_reason'] == 'reference_text_unavailable'


def test_no_units_is_not_a_perfect_page_and_all_type_denominators_are_present():
    result = assess('', '', [])
    assert result['counts']['planned_units'] == 0
    assert result['all_known_units_exact'] is result['all_critical_units_exact'] is None
    assert set(result['counts_by_type']) == set(UNIT_TYPES)
    assert all(v['literal_error_rate'] is None for v in result['counts_by_type'].values())


@pytest.mark.parametrize('field,value', [
    ('raw_char_start', True), ('raw_char_end', 2.0), ('raw_char_end', -1),
    ('raw_char_end', 5), ('quote', '25-B'), ('context_before', 'elsewhere'),
    ('context_after', 'wrong'), ('unit_id', ''), ('block_id', None),
    ('type', 'legal_error'), ('scorable', 1), ('uncertainty', ''),
])
def test_invalid_spans_quotes_ids_types_and_contexts_fail_closed(field, value):
    value_unit = unit('25-A', 0, 4)
    value_unit[field] = value
    with pytest.raises((ValueError, UnicodeError)):
        assess('25-A', '25-A', [value_unit])


def test_wrong_occurrence_context_fails_even_if_quote_and_context_exist_elsewhere():
    reference = '10x 10y'
    value_unit = unit(reference, 4, 6)
    value_unit['context_after'] = 'x'
    with pytest.raises(ValueError, match='context_after'):
        assess(reference, reference, [value_unit])


def test_quote_length_is_validated_even_when_reference_text_is_unavailable():
    value_unit = unit('25', 0, 2)
    value_unit['raw_char_end'] = 3
    with pytest.raises(ValueError, match='quote length'):
        assess(None, '25', [value_unit])


def test_duplicate_ids_untyped_units_and_unlocated_claims_cannot_enter_scoring():
    baseline = unit('25', 0, 2)
    for units in [
        [baseline, copy.deepcopy(baseline)], [dict(baseline, unexpected='value')],
        [dict(unresolved(), quote='25')], [dict(unresolved(), context_before='25')],
        [dict(unresolved(), uncertainty=None)], [dict(baseline, raw_char_start=None)],
        [dict(baseline, raw_char_start=None, raw_char_end=None)],
    ]:
        with pytest.raises(ValueError):
            assess('25', '25', units)


@pytest.mark.parametrize('options', [
    {'reference_resolved': 1}, {'candidate_view_resolved': 0},
    {'max_alignment_cells': True}, {'max_alignment_cells': 9.0},
    {'max_alignment_cells': 0}, {'scope_limit': ''}, {'scope_limit': None}])
def test_limits_and_resolution_require_explicit_valid_types(options):
    with pytest.raises(ValueError):
        assess('25', '25', [unit('25', 0, 2)], **options)


@pytest.mark.parametrize('where', ['reference', 'candidate', 'unit_id', 'context'])
def test_unpaired_surrogate_is_rejected_without_replacing_characters(where):
    reference, candidate = '25', '25'
    units = [unit(reference, 0, 2)]
    if where == 'reference':
        reference = '\ud800'
    elif where == 'candidate':
        candidate = '\ud800'
    elif where == 'unit_id':
        units[0]['unit_id'] = '\ud800'
    else:
        units[0]['context_before'] = '\ud800'
    with pytest.raises(UnicodeError):
        assess(reference, candidate, units)


def test_result_is_deterministic_json_safe_and_does_not_mutate_input():
    units = [unit('no 25', 0, 2, kind='negation'), unit('no 25', 3, 5, uid='n2')]
    original = copy.deepcopy(units)
    first = assess('no 25', 'no 25-B', units)
    second = assess('no 25', 'no 25-B', units)
    assert units == original
    assert json.dumps(first, allow_nan=False, sort_keys=True) == json.dumps(second, allow_nan=False, sort_keys=True)
    assert first['global_alignment']['insertions'] == 2
    assert first['units'][1]['state'] == 'boundary_extra'
    assert first['coordinate_systems']['candidate_native_offsets_available'] is False
