"""Document-cluster summaries for the fixed AJ01 extraction protocol.

Only precomputed edit counts enter this module. No source text, engine output,
semantic judgment, timing, or engine selection is reconstructed here.
"""

import math
import random
from collections import Counter
from itertools import combinations

ENGINES = ('poppler', 'tesseract', 'markitdown', 'docling')
OUTCOMES = ('ok', 'ok_empty', 'partial', 'timeout', 'exception', 'aborted',
            'not_run', 'invalid_serialization', 'input_integrity_failure')
EMPTY_POLICY_OUTCOMES = frozenset({'partial', 'timeout', 'exception', 'aborted',
                                 'invalid_serialization'})
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 20261022
MIN_INTERVAL_DOCUMENTS = 5
VIEWS = ('content_primary', 'native_literal')
PAGE_FIELDS = frozenset({'page_id', 'document_id', 'partition', 'stratum',
                         'reference_scorable', 'reference_characters', 'reference_words'})
RECORD_FIELDS = frozenset({'page_id', 'engine', 'technical_outcome',
                           'serialization_usable', 'content_primary', 'native_literal',
                           'content_unresolved_reason'})
COUNT_FIELDS = frozenset({'character_edits', 'word_edits'})


def _nonempty(value):
    return type(value) is str and bool(value.strip()) and value == value.strip()


def _integer(value):
    return type(value) is int and value >= 0


def _validate(pages, records):
    if type(pages) is not list or not pages or type(records) is not list:
        raise ValueError('Explicit nonempty page plan and record list required')
    registry, documents = {}, {}
    for page in pages:
        if type(page) is not dict or set(page) != PAGE_FIELDS:
            raise ValueError('Page plan fields differ from the frozen count contract')
        if not all(_nonempty(page[n]) for n in ('page_id', 'document_id', 'partition', 'stratum')):
            raise ValueError('Page, document, partition and stratum IDs must be nonempty')
        if page['page_id'] in registry or type(page['reference_scorable']) is not bool:
            raise ValueError('Duplicate page or nonboolean reference status')
        doc, partition = page['document_id'], page['partition']
        if doc in documents and documents[doc] != partition:
            raise ValueError('One source document cannot cross evaluation partitions')
        documents[doc] = partition
        lengths = [page['reference_characters'], page['reference_words']]
        if page['reference_scorable']:
            if (not all(_integer(n) for n in lengths) or lengths[1] > lengths[0]
                    or (lengths[0] == 0) != (lengths[1] == 0)):
                raise ValueError('Invalid normalized reference denominators')
        elif lengths != [None, None]:
            raise ValueError('Unresolved whole-page reference denominators must remain null')
        registry[page['page_id']] = page
    matrix = {}
    for row in records:
        if type(row) is not dict or set(row) != RECORD_FIELDS:
            raise ValueError('Observation fields differ from the frozen count contract')
        if (not _nonempty(row['page_id']) or not _nonempty(row['engine'])
                or row['page_id'] not in registry or row['engine'] not in ENGINES):
            raise ValueError('Observation outside planned engine/page matrix')
        identity = (row['page_id'], row['engine'])
        if identity in matrix:
            raise ValueError('Duplicate engine/page observation')
        if row['technical_outcome'] not in OUTCOMES or type(row['serialization_usable']) is not bool:
            raise ValueError('Invalid technical outcome or serialization status')
        usable = row['serialization_usable']
        if usable and row['technical_outcome'] in {'not_run', 'input_integrity_failure'}:
            raise ValueError('Unattempted or integrity-failed input cannot be usable')
        if not usable and row['technical_outcome'] in {'ok', 'ok_empty'}:
            raise ValueError('Successful serialization cannot be unavailable')
        reason = row['content_unresolved_reason']
        if reason is not None and not _nonempty(reason):
            raise ValueError('Projection uncertainty needs a nonempty reason or null')
        if reason is not None and not usable:
            raise ValueError('A projection cannot be assessed without a usable serialization')
        page = registry[row['page_id']]
        for view in VIEWS:
            counts = row[view]
            if counts is None:
                if usable and page['reference_scorable'] and (view == 'native_literal' or reason is None):
                    raise ValueError('Usable reference/serialization is missing edit counts or projection reason')
            elif (not usable or not page['reference_scorable'] or type(counts) is not dict
                  or set(counts) != COUNT_FIELDS or not all(_integer(n) for n in counts.values())):
                raise ValueError('Edit counts must bind a usable serialization and scorable reference')
        if row['content_primary'] is not None and reason is not None:
            raise ValueError('Resolved content metrics cannot simultaneously be unresolved')
        if row['technical_outcome'] == 'ok_empty' and page['reference_scorable']:
            expected = {'character_edits': page['reference_characters'], 'word_edits': page['reference_words']}
            if any(row[view] is not None and row[view] != expected for view in VIEWS):
                raise ValueError('Observed empty output must retain all reference deletions')
        matrix[identity] = row
    if set(matrix) != {(pid, engine) for pid in registry for engine in ENGINES}:
        raise ValueError('Incomplete planned matrix; record not_run explicitly rather than dropping rows')
    return registry, matrix


def _selection(page, row, view, policy):
    if not page['reference_scorable']:
        return None, 'reference_unresolved', False
    if row[view] is not None:
        return row[view], None, False
    if (policy == 'failure_aware_empty' and not row['serialization_usable']
            and row['technical_outcome'] in EMPTY_POLICY_OUTCOMES):
        return {'character_edits': page['reference_characters'],
                'word_edits': page['reference_words']}, None, True
    reason = (row['content_unresolved_reason'] if row['serialization_usable']
              else row['technical_outcome'])
    return None, reason, False


def _ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def _mean(values):
    return sum(values) / len(values) if values else None


def _range(values):
    return [min(values), max(values)] if values else None


def _totals(pages, counts):
    chars = sum(p['reference_characters'] for p in pages)
    words = sum(p['reference_words'] for p in pages)
    char_edits = sum(counts[p['page_id']]['character_edits'] for p in pages)
    word_edits = sum(counts[p['page_id']]['word_edits'] for p in pages)
    return {'character_edits': char_edits, 'reference_characters': chars,
            'word_edits': word_edits, 'reference_words': words,
            'cer': _ratio(char_edits, chars), 'wer': _ratio(word_edits, words)}


def _documents(pages, counts):
    return [{
        'document_id': doc,
        'page_ids': [p['page_id'] for p in pages if p['document_id'] == doc],
        **_totals([p for p in pages if p['document_id'] == doc], counts),
    } for doc in sorted({p['document_id'] for p in pages})]


def _arm(pages, matrix, engine, view, policy):
    counts, excluded, imputed, outcomes = {}, [], [], Counter()
    for page in pages:
        row = matrix[page['page_id'], engine]
        outcomes[row['technical_outcome']] += 1
        value, reason, synthetic = _selection(page, row, view, policy)
        if value is None:
            excluded.append({'page_id': page['page_id'], 'document_id': page['document_id'], 'reason': reason})
        else:
            counts[page['page_id']] = value
            if synthetic:
                imputed.append(page['page_id'])
    selected = [p for p in pages if p['page_id'] in counts]
    documents = _documents(selected, counts)
    page_metrics = [{'page_id': p['page_id'], **_totals([p], counts)} for p in selected]
    summary = {
        'planned_pages': len(pages), 'planned_documents': len({p['document_id'] for p in pages}),
        'scorable_reference_pages': sum(p['reference_scorable'] for p in pages),
        'metric_pages': len(selected), 'page_ids': [p['page_id'] for p in selected],
        'observed_output_metric_pages': len(selected) - len(imputed),
        'policy_empty_imputed_pages': imputed, 'excluded': excluded,
        'technical_outcomes': {outcome: outcomes[outcome] for outcome in OUTCOMES},
        'documents': documents, 'page_micro': _totals(selected, counts),
        'page_metrics': page_metrics,
    }
    for target, rows in [('document_equal', documents), ('page_macro', page_metrics)]:
        summary[target] = {}
        for metric in ('cer', 'wer'):
            values = [r[metric] for r in rows if r[metric] is not None]
            summary[target][metric] = {'mean': _mean(values), 'defined_units': len(values),
                                       'range': _range(values)}
    return summary, counts


def _interval(values):
    """Whole-document bootstrap of paired document differences, never pages."""
    if len(values) < MIN_INTERVAL_DOCUMENTS:
        return {'interval_95': None, 'reason': 'fewer_than_five_contributing_documents',
                'documents': len(values), 'resamples_executed': 0, 'document_range': _range(values)}
    rng = random.Random(BOOTSTRAP_SEED)
    size = len(values)
    draws = sorted(sum(values[rng.randrange(size)] for _ in range(size)) / size
                   for _ in range(BOOTSTRAP_RESAMPLES))
    lower = math.floor(.025 * BOOTSTRAP_RESAMPLES)
    upper = math.ceil(.975 * BOOTSTRAP_RESAMPLES) - 1
    return {'interval_95': [draws[lower], draws[upper]], 'reason': None,
            'documents': size, 'resamples_executed': BOOTSTRAP_RESAMPLES,
            'seed': BOOTSTRAP_SEED, 'quantile_indices': [lower, upper],
            'document_range': _range(values), 'resampling_unit': 'whole_source_document'}


def _pair(pages, arms, first, second, *, intervals):
    a, b = arms[first][1], arms[second][1]
    common = [p for p in pages if p['page_id'] in a and p['page_id'] in b]
    da, db = _documents(common, a), _documents(common, b)
    result = {'first_engine': first, 'second_engine': second,
              'direction': 'first_engine_minus_second_engine',
              'common_page_ids': [p['page_id'] for p in common],
              'common_documents': len(da), 'document_differences': [],
              'excluded_pages': [{'page_id': p['page_id'],
                                  'first_metric_available': p['page_id'] in a,
                                  'second_metric_available': p['page_id'] in b}
                                 for p in pages if p not in common]}
    for left, right in zip(da, db, strict=True):
        assert left['document_id'] == right['document_id'] and left['page_ids'] == right['page_ids']
        result['document_differences'].append({
            'document_id': left['document_id'], 'page_ids': left['page_ids'],
            **{metric: left[metric] - right[metric] if left[metric] is not None else None
               for metric in ('cer', 'wer')},
        })
    for metric in ('cer', 'wer'):
        values = [r[metric] for r in result['document_differences'] if r[metric] is not None]
        uncertainty = (_interval(values) if intervals else {
            'interval_95': None, 'reason': 'descriptive_group_only', 'documents': len(values),
            'resamples_executed': 0, 'document_range': _range(values)})
        result[metric] = {'document_equal_mean_difference': _mean(values), **uncertainty}
    return result


def _group(pages, matrix, *, intervals=True):
    result = {}
    for view in VIEWS:
        result[view] = {}
        for policy in ('observed_output', 'failure_aware_empty'):
            arms = {engine: _arm(pages, matrix, engine, view, policy) for engine in ENGINES}
            result[view][policy] = {
                'engines': {engine: value[0] for engine, value in arms.items()},
                'paired': [_pair(pages, arms, first, second, intervals=intervals)
                           for first, second in combinations(ENGINES, 2)],
            }
    return result


def aggregate_extraction_counts(pages, records):
    """Keep partitions separate and make every planned slot/exclusion explicit."""
    registry, matrix = _validate(pages, records)
    ordered = sorted(registry.values(), key=lambda p: p['page_id'])
    partitions = {partition: _group([p for p in ordered if p['partition'] == partition], matrix)
                  for partition in sorted({p['partition'] for p in ordered})}
    return {
        'schema_version': 1, 'scope': 'Engineering extraction edit counts, not legal correctness',
        'planned_pages': len(ordered), 'planned_slots': len(matrix), 'engines': list(ENGINES),
        'primary_estimand': 'Mean of per-document summed-error/summed-reference-length ratios',
        'failure_aware_policy': {'impute_empty_only_when_no_usable_serialization': sorted(EMPTY_POLICY_OUTCOMES),
                                 'not_run_input_integrity_and_unresolved_views': 'unknown, never imputed'},
        'partitions': partitions,
        'combined_descriptive_only': _group(ordered, matrix, intervals=False),
        'strata_descriptive_only': {
            partition: {stratum: _group([p for p in ordered if p['partition'] == partition
                                         and p['stratum'] == stratum], matrix, intervals=False)
                        for stratum in sorted({p['stratum'] for p in ordered if p['partition'] == partition})}
            for partition in partitions},
        'winner_selected': False, 'held_out_legal_test': False,
        'limitations': ['Convenience engineering sample and automated source references.',
                       'Unknowns and operational-empty sensitivity are distinct from observed engine text.',
                       'Bootstrap resamples selected document clusters; no corpus-wide legal inference.'],
    }
