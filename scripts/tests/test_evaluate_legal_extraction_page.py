"""Cross-component fidelity fixtures: syntax, occurrence maps and unknowns."""

import copy

import pytest
from evaluate_legal_extraction_page import evaluate_extraction_page
from legal_extraction_aggregation import ENGINES, aggregate_extraction_counts


def reference(text='25-A no', *, resolved=True, unit_quote='25-A'):
    units = []
    for quote, kind in [(unit_quote, 'legal_reference_or_ordinal'), ('no', 'negation')]:
        start = text.index(quote)
        end = start + len(quote)
        units.append({'unit_id': f'u{len(units)}', 'type': kind, 'block_id': 'b1',
                      'raw_char_start': start, 'raw_char_end': end, 'quote': quote,
                      'context_before': text[:start], 'context_after': text[end:],
                      'scorable': True, 'uncertainty': None})
    return {'page_id': 'p1', 'source_sha256': '1' * 64, 'canonical_text': text,
            'whole_page_primary_text_eligible': resolved, 'evaluation_critical_units': units}


def evaluate(ref, native, engine='docling', outcome='ok', cells=100_000):
    return evaluate_extraction_page(ref, native, engine=engine, technical_outcome=outcome,
                                    partition='adjustment', stratum='digital_simple',
                                    max_alignment_cells=cells)


def test_markdown_content_and_native_serialization_have_separate_exact_counts_and_maps():
    native = '**25-A** no'
    result = evaluate(reference(), native)
    assert result['content_primary']['character_edits'] == 0
    assert result['native_literal']['character_edits'] == 4
    assert result['native_literal']['character_trace']['alignment']['insertions'] == 4
    unit = result['critical_literal_units']['units'][0]
    assert unit['state'] == 'exact'
    assert unit['candidate_native_raw_spans'] == [{'start': 2, 'end': 6, 'quote': '25-A'}]
    assert result['critical_literal_units']['coordinate_systems']['candidate_native_offsets_available']


@pytest.mark.parametrize('engine', ['poppler', 'tesseract'])
def test_plain_engines_never_receive_markdown_removal_credit(engine):
    result = evaluate(reference(), '**25-A** no', engine=engine)
    assert result['syntax_fixed_by_engine'] == 'plain'
    assert result['content_primary']['character_edits'] == 4
    assert result['critical_literal_units']['units'][0]['state'] == 'boundary_extra'


@pytest.mark.parametrize('native,span', [
    ('25&#45;A no', {'start': 0, 'end': 8, 'quote': '25&#45;A'}),
    ('**25**-**A** no', [{'start': 2, 'end': 4, 'quote': '25'},
                         {'start': 6, 'end': 7, 'quote': '-'},
                         {'start': 9, 'end': 10, 'quote': 'A'}]),
])
def test_entity_or_split_emphasis_keeps_exact_native_origins_without_a_guessed_envelope(native, span):
    result = evaluate(reference(), native)
    assert result['content_primary']['character_edits'] == 0
    actual = result['critical_literal_units']['units'][0]['candidate_native_raw_spans']
    assert actual == (span if isinstance(span, list) else [span])
    for item in actual:
        assert native[item['start']:item['end']] == item['quote']


def test_decomposed_accent_maps_to_both_native_code_points_after_nfc():
    result = evaluate(reference('á no', unit_quote='á'), '**a\u0301** no')
    assert result['content_primary']['character_edits'] == 0
    unit = result['critical_literal_units']['units'][0]
    assert unit['state'] == 'exact'
    assert unit['candidate_native_raw_spans'] == [{'start': 2, 'end': 4, 'quote': 'a\u0301'}]


def test_absent_response_is_not_observed_empty_and_does_not_invent_offsets():
    missing = evaluate(reference(), None, outcome='timeout')
    empty = evaluate(reference(), '', outcome='ok_empty')
    assert missing['content_primary'] is missing['native_literal'] is None
    assert missing['aggregation_record']['serialization_usable'] is False
    assert missing['critical_literal_units']['counts']['unknown'] == 2
    assert not missing['critical_literal_units']['coordinate_systems']['candidate_native_offsets_available']
    assert empty['content_primary']['character_edits'] == 7
    assert empty['content_primary']['cer'] == 1
    assert empty['critical_literal_units']['counts']['missing'] == 2


def test_mixed_comment_projection_fallback_retains_literal_sensitivity_and_unknown_units():
    native = '<!-- meta -->25-A no<!-- end -->'
    result = evaluate(reference(), native)
    assert result['projection']['text'] == native
    assert result['content_primary'] is None and result['native_literal'] is not None
    assert result['aggregation_record']['content_unresolved_reason'] == 'projection_unresolved'
    assert result['critical_literal_units']['counts']['unknown'] == 2


def test_unresolved_whole_page_reference_has_no_text_score_even_when_candidate_matches_partial_text():
    result = evaluate(reference(resolved=False), '25-A no')
    assert result['content_primary'] is result['native_literal'] is None
    assert result['page_plan']['reference_characters'] is None
    assert result['page_plan']['reference_words'] is None
    assert result['critical_literal_units']['counts']['unknown'] == 2


def test_budget_failure_keeps_exact_distances_but_never_fabricates_traceback_or_unit_accuracy():
    result = evaluate(reference(), '25-B no', engine='poppler', cells=1)
    assert result['content_primary']['character_edits'] == 1
    assert result['content_primary']['character_trace']['status'] == 'unresolved_cell_budget'
    assert result['content_primary']['character_trace']['alignment'] is None
    assert result['critical_literal_units']['all_critical_units_exact'] is None
    assert result['critical_literal_units']['counts']['unknown'] == 2


def test_four_engine_records_bind_directly_to_aggregator_and_do_not_mutate_reference():
    ref = reference()
    before = copy.deepcopy(ref)
    results = [evaluate(ref, '**25-A** no', engine=engine) for engine in ENGINES]
    assert ref == before
    summary = aggregate_extraction_counts([results[0]['page_plan']],
                                          [r['aggregation_record'] for r in results])
    assert summary['planned_slots'] == 4
    engines = summary['partitions']['adjustment']['content_primary']['observed_output']['engines']
    assert engines['poppler']['page_micro']['character_edits'] == 4
    assert engines['docling']['page_micro']['character_edits'] == 0


@pytest.mark.parametrize('native,outcome', [(None, 'ok'), ('visible', 'ok_empty'),
                                            ('visible', 'not_run'), ('visible', 'invalid_serialization')])
def test_contradictory_observation_states_fail_before_scoring(native, outcome):
    with pytest.raises(ValueError):
        evaluate(reference(), native, outcome=outcome)


def test_non_utf8_serializable_native_text_is_not_silently_replaced():
    with pytest.raises(UnicodeEncodeError):
        evaluate(reference(), '\ud800')


@pytest.mark.parametrize('field,value', [('page_id', ' p1'), ('partition', 'adjustment '),
                                       ('stratum', ' digital_simple')])
def test_noncanonical_identifiers_fail_before_emitting_an_unusable_aggregation_record(field, value):
    ref = reference()
    arguments = {'engine': 'poppler', 'technical_outcome': 'ok', 'partition': 'adjustment',
                 'stratum': 'digital_simple', 'max_alignment_cells': 100_000}
    if field == 'page_id':
        ref[field] = value
    else:
        arguments[field] = value
    with pytest.raises(ValueError):
        evaluate_extraction_page(ref, '25-A no', **arguments)
