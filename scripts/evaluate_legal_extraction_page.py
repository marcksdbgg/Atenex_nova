"""Fixed observed-text evaluation and native-offset composition for AJ01.

This pure module does not invoke extractors or persist observations. Its caller
must retain native bytes/logs before supplying the strictly decoded native text.
"""

import hashlib

from legal_extraction_aggregation import OUTCOMES
from legal_extraction_critical_units import evaluate_critical_units
from legal_extraction_markdown_projection import project_content
from legal_extraction_metrics import edit_alignment, normalize_text, text_error_counts

ENGINE_SYNTAX = {'poppler': 'plain', 'tesseract': 'plain',
                 'markitdown': 'markdown', 'docling': 'markdown'}


def _text(value, name):
    if type(value) is not str:
        raise ValueError(name + ' must be a Unicode string')
    value.encode('utf-8', 'strict')


def _native_spans(projected_spans, projection, native):
    """Union exact character origins; never replace gaps by a guessed envelope."""
    indices = set()
    for item in projected_spans:
        start, end = item['start'], item['end']
        if (type(start) is not int or type(end) is not int
                or not 0 <= start < end <= len(projection['text'])
                or projection['text'][start:end] != item['quote']):
            raise ValueError('Critical-unit candidate span differs from projected view')
        for position in range(start, end):
            indices.update(i for a, b in projection['characters'][position]['raw_spans']
                           for i in range(a, b))
    spans = []
    for i in sorted(indices):
        if spans and spans[-1]['end'] == i:
            spans[-1]['end'] += 1
        else:
            spans.append({'start': i, 'end': i + 1})
    return [{**span, 'quote': native[span['start']:span['end']]} for span in spans]


def _trace(left, right, maximum):
    cells = (len(left) + 1) * (len(right) + 1)
    if cells > maximum:
        return {'status': 'unresolved_cell_budget', 'required_cells': cells, 'alignment': None}
    return {'status': 'computed', 'required_cells': cells,
            'alignment': edit_alignment(left, right, max_cells=maximum)}


def _metrics(reference, candidate, maximum, *, shared_character_alignment=None):
    counts = text_error_counts(reference, candidate)
    left, right = normalize_text(reference), normalize_text(candidate)
    char_trace = (_trace(left, right, maximum) if shared_character_alignment is None else {
        'status': 'computed', 'required_cells': (len(left) + 1) * (len(right) + 1),
        'alignment': shared_character_alignment})
    word_trace = _trace(left.split(), right.split(), maximum)
    for metric, trace in [('character_edits', char_trace), ('word_edits', word_trace)]:
        if trace['alignment'] is not None and counts[metric] != trace['alignment']['distance']:
            raise ValueError('Exact distance and fixed traceback disagree')
    return {**counts, 'character_trace': char_trace, 'word_trace': word_trace,
            'trace_limit': 'Distance counts remain exact when an explicit traceback budget is exceeded; S/D/I and unit localization then remain unavailable.'}


def evaluate_extraction_page(reference, native_text, *, engine, technical_outcome,
                             partition, stratum, max_alignment_cells):
    """Evaluate one fixed engine/page observation without replacing failures."""
    if type(reference) is not dict:
        raise ValueError('A bound reference page is required')
    for name in ('page_id', 'source_sha256', 'canonical_text'):
        _text(reference[name], name)
    if (not reference['page_id'].strip() or reference['page_id'] != reference['page_id'].strip()
            or len(reference['source_sha256']) != 64
            or any(c not in '0123456789abcdef' for c in reference['source_sha256'])):
        raise ValueError('Reference page ID and original-source SHA256 are required')
    for value, name in [(partition, 'partition'), (stratum, 'stratum')]:
        _text(value, name)
        if not value.strip() or value != value.strip():
            raise ValueError(name + ' must be nonempty without surrounding whitespace')
    resolved = reference['whole_page_primary_text_eligible']
    if type(resolved) is not bool:
        raise ValueError('Whole-page reference eligibility must be explicitly boolean')
    if (type(engine) is not str or type(technical_outcome) is not str
            or engine not in ENGINE_SYNTAX or technical_outcome not in OUTCOMES):
        raise ValueError('Unknown engine or technical outcome')
    if type(max_alignment_cells) is not int or max_alignment_cells < 1:
        raise ValueError('Explicit positive traceback cell budget required')
    usable = native_text is not None
    if usable:
        _text(native_text, 'native_text')
        if technical_outcome in {'not_run', 'input_integrity_failure', 'invalid_serialization'}:
            raise ValueError('Unavailable or invalid serialization cannot supply usable decoded text')
        if technical_outcome == 'ok_empty' and normalize_text(native_text):
            raise ValueError('An observed empty serialization contains nonempty text')
    elif technical_outcome in {'ok', 'ok_empty'}:
        raise ValueError('Successful native text cannot be absent')
    projection = project_content(native_text, syntax=ENGINE_SYNTAX[engine]) if usable else None
    literal_projection = project_content(native_text, syntax='plain') if usable else None
    critical = evaluate_critical_units(
        reference['canonical_text'], projection['text'] if projection is not None else None,
        reference['evaluation_critical_units'], reference_resolved=resolved,
        candidate_view_resolved=bool(projection and projection['primary_eligible']),
        max_alignment_cells=max_alignment_cells,
        scope_limit='Literal units in one frozen whole-page reference and fixed projected observed view; native Unicode offsets are composed separately. No legal materiality or PDF glyph bounds inferred.',
    )
    if projection is not None:
        for unit in critical['units']:
            unit['candidate_native_raw_spans'] = _native_spans(
                unit['candidate_view_raw_spans'], projection, native_text)
            for event in unit['insertion_events']:
                event['candidate_native_raw_spans'] = _native_spans(
                    event['candidate_view_raw_spans'], projection, native_text)
        for event in critical['unmatched_candidate_insertions']:
            event['candidate_native_raw_spans'] = _native_spans(
                event['candidate_view_quote_spans'], projection, native_text)
        critical['coordinate_systems']['candidate_native_offsets_available'] = True
        critical['coordinate_systems']['candidate_native'] = 'native_unicode_code_points_zero_based_half_open'
        critical['coordinate_systems']['native_projection_composition'] = 'Exact union of contributing fixed-projection character spans; synthetic separators have no native glyph span.'
    primary, literal = None, None
    if usable and resolved:
        literal = _metrics(reference['canonical_text'], native_text, max_alignment_cells)
        if projection['primary_eligible']:
            primary = _metrics(reference['canonical_text'], projection['text'], max_alignment_cells,
                               shared_character_alignment=critical['global_alignment'])
    canonical = normalize_text(reference['canonical_text'])
    page = {'page_id': reference['page_id'], 'document_id': reference['source_sha256'],
            'partition': partition, 'stratum': stratum, 'reference_scorable': resolved,
            'reference_characters': len(canonical) if resolved else None,
            'reference_words': len(canonical.split()) if resolved else None}
    record = {'page_id': reference['page_id'], 'engine': engine,
              'technical_outcome': technical_outcome, 'serialization_usable': usable,
              'content_primary': ({k: primary[k] for k in ('character_edits', 'word_edits')}
                                  if primary is not None else None),
              'native_literal': ({k: literal[k] for k in ('character_edits', 'word_edits')}
                                 if literal is not None else None),
              'content_unresolved_reason': ('projection_unresolved' if projection is not None
                                             and not projection['primary_eligible'] else None)}
    return {'schema_version': 1, 'scope': 'Literal observed-output fidelity, not legal correctness',
            'page_plan': page, 'aggregation_record': record,
            'native_utf8_sha256': hashlib.sha256(native_text.encode()).hexdigest() if usable else None,
            'reference_text_sha256': hashlib.sha256(reference['canonical_text'].encode()).hexdigest(),
            'syntax_fixed_by_engine': ENGINE_SYNTAX[engine],
            'projection': projection, 'native_literal_normalization': literal_projection,
            'content_primary': primary, 'native_literal': literal, 'critical_literal_units': critical,
            'native_observation_retained_by_caller_required': True,
            'structure_and_reading_order_assessment': 'Separate source/output assessment required; flattened text agreement does not certify it.'}
