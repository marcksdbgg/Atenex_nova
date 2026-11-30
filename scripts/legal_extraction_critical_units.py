"""Occurrence-preserving literal unit checks, never legal-error adjudication.

Inputs are a frozen canonical reference, an ALREADY projected candidate view,
and manually established reference units. Offsets returned for the candidate
refer only to that view, not to Markdown/native extraction or PDF coordinates.
No unit detection, semantic repair, file access, models, or approximate matching.
"""

import hashlib
import json

from legal_extraction_metrics import NORMALIZATION, edit_alignment, normalize_with_spans

UNIT_TYPES = (
    'number_date_amount_or_duration',
    'negation',
    'exception_or_limiting_condition',
    'legal_reference_or_ordinal',
)
UNIT_FIELDS = frozenset({
    'unit_id', 'type', 'block_id', 'raw_char_start', 'raw_char_end',
    'quote', 'context_before', 'context_after', 'scorable', 'uncertainty',
})
STATE_RULE = [
    'unknown_if_not_assessable',
    'boundary_extra_if_any_insertion_inside_or_on_either_unit_boundary_even_with_other_edits',
    'missing_if_all_normalized_reference_characters_are_deleted',
    'substituted_if_any_other_reference_character_edit',
    'exact_otherwise',
]


def _text(value, field, *, nullable=False, nonempty=False):
    if value is None and nullable:
        return
    if type(value) is not str:
        raise ValueError(f'{field} must be a Unicode string')
    value.encode('utf-8', 'strict')
    if nonempty and not value.strip():
        raise ValueError(f'{field} must not be empty')


def _validate_units(reference, units):
    if type(units) is not list:
        raise ValueError('reference_units must be a list')
    seen = set()
    for unit in units:
        if type(unit) is not dict or set(unit) != UNIT_FIELDS:
            raise ValueError('Each unit must have exactly the ten contract fields')
        for name in ('unit_id', 'block_id'):
            _text(unit[name], name, nonempty=True)
        if unit['unit_id'] in seen:
            raise ValueError('Duplicate unit_id; occurrence identity must be unique')
        seen.add(unit['unit_id'])
        if type(unit['type']) is not str or unit['type'] not in UNIT_TYPES:
            raise ValueError('Unknown literal unit type')
        if type(unit['scorable']) is not bool:
            raise ValueError('scorable must be an exact boolean')
        _text(unit['uncertainty'], 'uncertainty', nullable=True, nonempty=True)
        if not unit['scorable'] and unit['uncertainty'] is None:
            raise ValueError('An unresolved unit needs an explicit uncertainty')
        start, end = unit['raw_char_start'], unit['raw_char_end']
        if start is None and end is None:
            if unit['scorable'] or unit['quote'] is not None:
                raise ValueError('Unlocated unit must be unscorable with quote=None')
            for name in ('context_before', 'context_after'):
                if unit[name] not in (None, ''):
                    raise ValueError('Unlocated context cannot be verified; keep it None or empty')
            continue
        if type(start) is not int or type(end) is not int or not 0 <= start < end:
            raise ValueError('Unit offsets must be exact integers in a nonempty half-open span')
        _text(unit['quote'], 'quote', nonempty=True)
        if len(unit['quote']) != end - start:
            raise ValueError('Unit quote length differs from the declared raw span')
        for name in ('context_before', 'context_after'):
            _text(unit[name], name)
        if len(unit['context_before']) > start:
            raise ValueError('context_before cannot extend before the reference origin')
        if reference is not None:
            if end > len(reference) or reference[start:end] != unit['quote']:
                raise ValueError('Unit quote/span differs from the canonical reference occurrence')
            before, after = unit['context_before'], unit['context_after']
            if len(before) > start or reference[start - len(before):start] != before:
                raise ValueError('context_before does not immediately precede this occurrence')
            if reference[end:end + len(after)] != after:
                raise ValueError('context_after does not immediately follow this occurrence')


def _merge_spans(spans):
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def _quoted_spans(spans, text):
    return [{'start': start, 'end': end, 'quote': text[start:end]}
            for start, end in _merge_spans(spans)]


def _project_unit(unit, mapping):
    """Map this occurrence through global normalization, never search its value."""
    start, end = unit['raw_char_start'], unit['raw_char_end']
    selected, crossing = [], []
    for char in mapping['characters']:
        origins = char['raw_spans']
        if not any(a < end and start < b for a, b in origins):
            continue
        selected.append(char['normalized_index'])
        if any(a < start or b > end for a, b in origins):
            crossing.append(char)
    removed = _merge_spans([
        [max(start, a), min(end, b)]
        for item in mapping['removed'] for a, b in item['raw_spans']
        if a < end and start < b
    ])
    info = {'normalized_reference_start': None, 'normalized_reference_end': None,
            'normalization_removed_reference_spans': removed,
            'normalization_cross_boundary_characters': crossing}
    if crossing:
        return info, 'normalization_crosses_unit_boundary'
    if not selected:
        return info, 'unit_has_no_normalized_characters'
    if selected != list(range(selected[0], selected[-1] + 1)):
        return info, 'normalization_reorders_unit_across_context'
    info.update(normalized_reference_start=selected[0], normalized_reference_end=selected[-1] + 1)
    return info, None


def _trace_operation(item, reference_map, candidate_map):
    operation, i, j = item['operation'], item['reference_index'], item['hypothesis_index']
    return {
        'operation': operation,
        'normalized_reference_index': i,
        'reference_index_kind': 'boundary' if operation == 'insertion' else 'character',
        'normalized_candidate_view_index': j,
        'candidate_index_kind': 'boundary' if operation == 'deletion' else 'character',
        'reference_raw_spans': [] if operation == 'insertion' else reference_map['characters'][i]['raw_spans'],
        'candidate_view_raw_spans': [] if operation == 'deletion' else candidate_map['characters'][j]['raw_spans'],
    }


def _unit_result(unit, reference_map, candidate_map, alignment, unavailable):
    result = {**unit, 'state': 'unknown', 'unknown_reason': None,
              'normalized_reference_start': None, 'normalized_reference_end': None,
              'normalization_removed_reference_spans': [],
              'normalization_cross_boundary_characters': [],
              'operation_trace': [], 'insertion_events': [],
              'candidate_view_raw_spans': [], 'literal_edit_counts': None}
    if unavailable:
        result['unknown_reason'] = unavailable
        return result
    if not unit['scorable']:
        result['unknown_reason'] = 'unit_reference_unresolved'
        return result
    info, error = _project_unit(unit, reference_map)
    result.update(info)
    if error:
        result['unknown_reason'] = error
        return result
    start, end = info['normalized_reference_start'], info['normalized_reference_end']
    reference_ops, inserted = [], []
    for item in alignment['operations']:
        i = item['reference_index']
        if item['operation'] == 'insertion':
            if start <= i <= end:
                inserted.append(item)
        elif start <= i < end:
            reference_ops.append(item)
    if len(reference_ops) != end - start:
        raise ValueError('Alignment does not account for every unit reference character')
    counts = {kind: sum(op['operation'] == kind for op in reference_ops)
              for kind in ('equal', 'substitution', 'deletion')}
    counts['insertion'] = len(inserted)
    result['literal_edit_counts'] = counts
    if inserted:
        result['state'] = 'boundary_extra'
    elif counts['deletion'] == end - start:
        result['state'] = 'missing'
    elif counts['substitution'] or counts['deletion']:
        result['state'] = 'substituted'
    else:
        result['state'] = 'exact'
    included = {id(item) for item in reference_ops + inserted}
    result['operation_trace'] = [_trace_operation(item, reference_map, candidate_map)
                                 for item in alignment['operations'] if id(item) in included]
    candidate_spans = []
    for item in result['operation_trace']:
        candidate_spans.extend(item['candidate_view_raw_spans'])
    result['candidate_view_raw_spans'] = _quoted_spans(candidate_spans, candidate_map['_raw_text'])
    for item in inserted:
        i, j = item['reference_index'], item['hypothesis_index']
        location = 'start_boundary' if i == start else 'end_boundary' if i == end else 'interior'
        result['insertion_events'].append({
            'location': location, 'normalized_reference_boundary': i,
            'normalized_candidate_view_index': j,
            'candidate_view_raw_spans': _quoted_spans(candidate_map['characters'][j]['raw_spans'],
                                                      candidate_map['_raw_text']),
        })
    return result


def _counts(results):
    counts = {'planned_units': len(results),
              'declared_scorable_units': sum(r['scorable'] for r in results),
              **{s: sum(r['state'] == s for r in results)
                 for s in ('exact', 'missing', 'substituted', 'boundary_extra', 'unknown')}}
    counts['known_units'] = counts['planned_units'] - counts['unknown']
    counts['literal_mismatches'] = counts['known_units'] - counts['exact']
    counts['literal_error_rate'] = (counts['literal_mismatches'] / counts['known_units']
                                    if counts['known_units'] else None)
    return counts


def evaluate_critical_units(reference_text, candidate_view_text, reference_units, *,
                            reference_resolved, max_alignment_cells, scope_limit,
                            candidate_view_resolved=True):
    """Score annotated literal occurrences using one deterministic global alignment.

    Required ``scope_limit`` describes the frozen view/localization's limits;
    ``max_alignment_cells`` is an explicit positive integer memory/work bound.
    Unknown inputs, units, normalization-boundary crossings, or exceeded cell
    budgets remain unknown. Observed empty text is distinct from missing text.

    All ten unit fields are required. Located units need exact quote and immediate
    contexts; unlocated units require null offsets/quote and null/empty contexts.
    A supplied nonempty uncertainty is diagnostic; ``scorable=False`` determines
    the unit's unresolved status. Whole-reference/projection uncertainty gates
    every unit. No partial-region score is silently promoted to whole-page scope.

    ``boundary_extra`` covers ANY insertion inside or on either boundary, even
    when accompanied by substitutions/deletions. S/D/I flags retain those edits.
    Shared-boundary insertions can affect two units; they are not two independent
    global edit events. Candidate raw spans are in the supplied projected VIEW.
    """
    _text(reference_text, 'reference_text', nullable=True)
    _text(candidate_view_text, 'candidate_view_text', nullable=True)
    _text(scope_limit, 'scope_limit', nonempty=True)
    if type(reference_resolved) is not bool or type(candidate_view_resolved) is not bool:
        raise ValueError('Reference and candidate-view resolution flags must be exact booleans')
    if type(max_alignment_cells) is not int or max_alignment_cells < 1:
        raise ValueError('An explicit positive integer max_alignment_cells is required')
    _validate_units(reference_text, reference_units)
    reference_map = normalize_with_spans(reference_text) if reference_text is not None else None
    candidate_map = normalize_with_spans(candidate_view_text) if candidate_view_text is not None else None
    unavailable = ('reference_text_unavailable' if reference_text is None else
                   'reference_unresolved' if not reference_resolved else
                   'candidate_view_text_unavailable' if candidate_view_text is None else
                   'candidate_view_unresolved' if not candidate_view_resolved else None)
    alignment = None
    required_cells = ((len(reference_map['text']) + 1) * (len(candidate_map['text']) + 1)
                      if reference_map is not None and candidate_map is not None else None)
    if unavailable is None:
        if required_cells > max_alignment_cells:
            unavailable = 'alignment_cell_limit_exceeded'
        else:
            alignment = edit_alignment(reference_map['text'], candidate_map['text'],
                                       max_cells=max_alignment_cells)
    # The private raw text is used only to quote view spans, then removed.
    if candidate_map is not None:
        candidate_map['_raw_text'] = candidate_view_text
    results = [_unit_result(unit, reference_map, candidate_map, alignment, unavailable)
               for unit in reference_units]
    totals = _counts(results)
    additions = []
    if alignment is not None:
        for op in alignment['operations']:
            if op['operation'] == 'insertion':
                trace = _trace_operation(op, reference_map, candidate_map)
                trace['candidate_view_quote_spans'] = _quoted_spans(
                    trace['candidate_view_raw_spans'], candidate_view_text)
                additions.append(trace)
    if candidate_map is not None:
        candidate_map.pop('_raw_text')
    result = {
        'schema_version': 1, 'normalization': NORMALIZATION,
        'scope_limit': scope_limit, 'reference_resolved': reference_resolved,
        'candidate_view_resolved': candidate_view_resolved,
        'unit_quote_context_binding_verified': reference_text is not None,
        'reference_text_sha256': hashlib.sha256(reference_text.encode()).hexdigest() if reference_text is not None else None,
        'candidate_view_text_sha256': hashlib.sha256(candidate_view_text.encode()).hexdigest() if candidate_view_text is not None else None,
        'reference_units_sha256': hashlib.sha256(json.dumps(reference_units, ensure_ascii=False,
                                                           allow_nan=False, sort_keys=True,
                                                           separators=(',', ':')).encode()).hexdigest(),
        'coordinate_systems': {
            'reference_raw': 'canonical_reference_unicode_code_points_zero_based_half_open',
            'candidate_view_raw': 'supplied_projected_candidate_view_unicode_code_points_zero_based_half_open',
            'alignment': 'normalized_unicode_character_indices_and_boundaries',
            'candidate_native_offsets_available': False,
            'native_projection_composition': 'Not performed; caller must compose the authenticated projection map separately.',
        },
        'normalization_maps': {'reference': reference_map, 'candidate_view': candidate_map},
        'alignment_status': 'computed' if alignment is not None else 'unknown',
        'alignment_unknown_reason': unavailable,
        'max_alignment_cells': max_alignment_cells, 'required_alignment_cells': required_cells,
        'global_alignment': alignment, 'state_rule': STATE_RULE[:], 'units': results,
        'counts': totals,
        'counts_by_type': {kind: _counts([r for r in results if r['type'] == kind]) for kind in UNIT_TYPES},
        'all_known_units_exact': totals['literal_mismatches'] == 0 if totals['known_units'] else None,
        'all_critical_units_exact': (totals['literal_mismatches'] == 0
                                     if totals['known_units'] and not totals['unknown'] and unavailable is None else None),
        'has_unknowns': bool(totals['unknown']) or unavailable is not None,
        'unmatched_candidate_insertions': additions,
        'added_content_review': 'All insertion occurrences are exposed, without numeric/reference detection or semantic/legal classification.',
        'legal_materiality_evaluated': False,
    }
    return result
