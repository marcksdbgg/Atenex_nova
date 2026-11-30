"""Hand-computable denominators, document weights and missing-output policies."""

import copy
import random

import pytest
from legal_extraction_aggregation import ENGINES, _interval, aggregate_extraction_counts


def page(pid, doc, chars=10, words=2, *, partition='adjustment', scorable=True):
    return {'page_id': pid, 'document_id': doc, 'partition': partition, 'stratum': 'simple',
            'reference_scorable': scorable, 'reference_characters': chars if scorable else None,
            'reference_words': words if scorable else None}


def rows(pages):
    return [{'page_id': p['page_id'], 'engine': engine, 'technical_outcome': 'ok',
             'serialization_usable': True,
             'content_primary': {'character_edits': 0, 'word_edits': 0} if p['reference_scorable'] else None,
             'native_literal': {'character_edits': 0, 'word_edits': 0} if p['reference_scorable'] else None,
             'content_unresolved_reason': None} for p in pages for engine in ENGINES]


def row_for(records, pid, engine):
    return next(r for r in records if (r['page_id'], r['engine']) == (pid, engine))


def edits(row, chars, words):
    for view in ('content_primary', 'native_literal'):
        row[view] = {'character_edits': chars, 'word_edits': words}


def group(result, policy='observed_output', view='content_primary', partition='adjustment'):
    return result['partitions'][partition][view][policy]


def test_primary_weights_document_ratios_equally_within_document_pages_pooled():
    pages = [page('p1', 'large', 100, 20), page('p2', 'large'), page('p3', 'small')]
    records = rows(pages)
    edits(row_for(records, 'p1', 'poppler'), 50, 10)
    edits(row_for(records, 'p3', 'poppler'), 10, 2)
    result = aggregate_extraction_counts(pages, records)
    arm = group(result)['engines']['poppler']
    assert arm['document_equal']['cer']['mean'] == pytest.approx((50 / 110 + 1) / 2)
    assert arm['document_equal']['wer']['mean'] == pytest.approx((10 / 22 + 1) / 2)
    assert arm['page_micro']['cer'] == .5
    assert arm['page_macro']['cer']['mean'] == .5
    assert arm['document_equal']['cer']['defined_units'] == 2
    assert len(group(result)['paired']) == 6


def test_pair_recomputes_both_documents_on_exactly_the_same_common_pages():
    pages = [page('p1', 'd1'), page('p2', 'd1'), page('p3', 'd2')]
    records = rows(pages)
    edits(row_for(records, 'p1', 'poppler'), 10, 2)
    edits(row_for(records, 'p2', 'tesseract'), 10, 2)
    missing = row_for(records, 'p1', 'tesseract')
    missing.update(technical_outcome='timeout', serialization_usable=False,
                   content_primary=None, native_literal=None)
    result = group(aggregate_extraction_counts(pages, records))
    pair = result['paired'][0]
    assert pair['common_page_ids'] == ['p2', 'p3']
    assert pair['document_differences'][0]['page_ids'] == ['p2']
    assert pair['cer']['document_equal_mean_difference'] == -.5
    # Independent successful-page arm summaries are not the paired estimand.
    assert result['engines']['poppler']['document_equal']['cer']['mean'] == .25
    assert result['engines']['tesseract']['document_equal']['cer']['mean'] == .5
    assert pair['excluded_pages'] == [{'page_id': 'p1', 'first_metric_available': True,
                                       'second_metric_available': False}]


def test_observed_empty_is_distinct_from_failure_policy_empty_and_unattempted_unknown():
    pages = [page('p1', 'd1')]
    records = rows(pages)
    edits(row_for(records, 'p1', 'poppler'), 10, 2)
    row_for(records, 'p1', 'poppler')['technical_outcome'] = 'ok_empty'
    for engine, status in [('tesseract', 'exception'), ('markitdown', 'not_run'),
                           ('docling', 'input_integrity_failure')]:
        row_for(records, 'p1', engine).update(technical_outcome=status, serialization_usable=False,
                                             content_primary=None, native_literal=None)
    result = aggregate_extraction_counts(pages, records)
    observed = group(result)['engines']
    sensitive = group(result, 'failure_aware_empty')['engines']
    assert observed['poppler']['page_micro']['cer'] == 1
    assert observed['poppler']['policy_empty_imputed_pages'] == []
    assert observed['tesseract']['page_micro']['cer'] is None
    assert sensitive['tesseract']['page_micro']['cer'] == 1
    assert sensitive['tesseract']['policy_empty_imputed_pages'] == ['p1']
    assert sensitive['tesseract']['observed_output_metric_pages'] == 0
    for engine in ('markitdown', 'docling'):
        assert sensitive[engine]['page_micro']['cer'] is None
        assert sensitive[engine]['policy_empty_imputed_pages'] == []
    assert sensitive['tesseract']['technical_outcomes']['exception'] == 1


def test_projection_uncertainty_does_not_become_a_runtime_failure_or_empty_text():
    pages = [page('p1', 'd1')]
    records = rows(pages)
    row_for(records, 'p1', 'docling').update(content_primary=None,
                                           content_unresolved_reason='ambiguous_source_map')
    result = aggregate_extraction_counts(pages, records)
    assert group(result, 'failure_aware_empty')['engines']['docling']['metric_pages'] == 0
    assert group(result, 'failure_aware_empty', 'native_literal')['engines']['docling']['metric_pages'] == 1
    assert group(result)['engines']['docling']['technical_outcomes']['ok'] == 1


def test_contradictory_missing_serialization_and_projection_uncertainty_cannot_get_imputed():
    pages = [page('p1', 'd1')]
    records = rows(pages)
    row_for(records, 'p1', 'docling').update(
        technical_outcome='partial', serialization_usable=False,
        content_primary=None, native_literal=None,
        content_unresolved_reason='projection_map_unresolved')
    with pytest.raises(ValueError, match='projection cannot be assessed'):
        aggregate_extraction_counts(pages, records)


def test_unresolved_reference_stays_in_plan_and_never_receives_policy_empty_credit():
    pages = [page('p1', 'd1', scorable=False)]
    records = rows(pages)
    for r in records:
        r.update(technical_outcome='exception', serialization_usable=False)
    result = aggregate_extraction_counts(pages, records)
    assert result['planned_slots'] == 4
    for policy in ('observed_output', 'failure_aware_empty'):
        for arm in group(result, policy)['engines'].values():
            assert arm['planned_pages'] == 1 and arm['metric_pages'] == 0
            assert arm['page_micro']['cer'] is None
            assert arm['excluded'][0]['reason'] == 'reference_unresolved'


def test_zero_length_reference_retains_additions_but_has_no_rate_or_interval():
    pages = [page('p1', 'd1', 0, 0)]
    records = rows(pages)
    edits(row_for(records, 'p1', 'poppler'), 8, 2)
    result = group(aggregate_extraction_counts(pages, records))
    arm = result['engines']['poppler']
    assert arm['page_micro']['character_edits'] == 8 and arm['page_micro']['cer'] is None
    assert arm['document_equal']['cer']['defined_units'] == 0
    assert result['paired'][0]['cer']['documents'] == 0


def test_rates_above_one_are_not_clamped_and_partitions_are_not_combined_for_primary():
    pages = [page('p1', 'd1'), page('p2', 'd2', partition='reserved_engineering')]
    records = rows(pages)
    edits(row_for(records, 'p1', 'poppler'), 30, 6)
    result = aggregate_extraction_counts(pages, records)
    assert group(result)['engines']['poppler']['page_micro']['cer'] == 3
    assert group(result, partition='reserved_engineering')['engines']['poppler']['page_micro']['cer'] == 0
    assert result['combined_descriptive_only']['content_primary']['observed_output']['paired'][0]['cer']['reason'] == 'descriptive_group_only'


def test_fewer_than_five_documents_suppresses_nominal_interval_even_with_many_pages():
    pages = [page(f'p{i}', f'd{i % 4}') for i in range(40)]
    result = group(aggregate_extraction_counts(pages, rows(pages)))['paired'][0]['cer']
    assert result['documents'] == 4
    assert result['interval_95'] is None and result['resamples_executed'] == 0
    assert result['reason'] == 'fewer_than_five_contributing_documents'


def test_bootstrap_matches_an_independent_fixed_seed_document_draw_oracle():
    values = [-.9, -.2, 0, .4, 1.3]
    rng = random.Random(20261022)
    oracle = []
    for _ in range(10_000):
        selected_documents = [values[rng.randrange(5)] for _ in range(5)]
        oracle.append(sum(selected_documents) / 5)
    oracle.sort()
    interval = _interval(values)
    assert interval['interval_95'] == [oracle[250], oracle[9749]]
    assert interval['quantile_indices'] == [250, 9749]
    assert interval == _interval(values)


@pytest.mark.parametrize('mutation', [
    'missing_row', 'duplicate_row', 'foreign_engine', 'boolean_edits',
    'zeroed_empty', 'unscorable_denominator', 'cross_partition_doc', 'usable_not_run',
])
def test_invalid_or_incomplete_matrix_cannot_silently_drop_failure_denominators(mutation):
    pages = [page('p1', 'd1'), page('p2', 'd2')]
    records = rows(pages)
    if mutation == 'missing_row':
        records.pop()
    elif mutation == 'duplicate_row':
        records.append(copy.deepcopy(records[0]))
    elif mutation == 'foreign_engine':
        records[0]['engine'] = 'best_of_all'
    elif mutation == 'boolean_edits':
        records[0]['content_primary']['character_edits'] = True
    elif mutation == 'zeroed_empty':
        records[0]['technical_outcome'] = 'ok_empty'
    elif mutation == 'unscorable_denominator':
        pages[0]['reference_scorable'] = False
    elif mutation == 'cross_partition_doc':
        pages[1].update(document_id='d1', partition='reserved_engineering')
    else:
        records[0]['technical_outcome'] = 'not_run'
    with pytest.raises(ValueError):
        aggregate_extraction_counts(pages, records)
