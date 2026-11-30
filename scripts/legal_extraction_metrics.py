"""Exact text-error counts; no inference of legal fidelity from lexical agreement.

Candidate engineering utility. A frozen comparison protocol must choose which
representation is scored before any reserved extractor outputs are inspected.
"""

import unicodedata
from array import array

NORMALIZATION = 'NFC_WHITESPACE_v1'


def normalize_text(text):
    """Preserve case, accents, punctuation, numbers, negations and token order."""
    if not isinstance(text, str):
        raise TypeError('Text must be a string; missing extraction is not empty text')
    text.encode('utf-8')
    text = text.removeprefix('\ufeff').replace('\r\n', '\n').replace('\r', '\n')
    return ' '.join(unicodedata.normalize('NFC', text).split())


def _raw_spans(indices):
    """Merge only adjacent source code points, preserving noncontiguous origins."""
    spans = []
    for index in sorted(indices):
        if spans and spans[-1][1] == index:
            spans[-1][1] += 1
        else:
            spans.append([index, index + 1])
    return spans


def normalize_with_spans(text):
    """NFC/whitespace normalization with exact contributing raw code-point spans.

    Decomposition carries provenance, canonical ordering is stable, and canonical
    composition unions only the participating origins. Reordering can therefore
    produce a noncontiguous map; no guessed contiguous substring is substituted.
    All offsets are Unicode code points, never UTF-8 byte offsets.
    """
    expected = normalize_text(text)
    removed, decomposed = [], []
    index = int(text.startswith('\ufeff'))
    if index:
        removed.append({'kind': 'initial_bom', 'raw_spans': [[0, 1]]})
    while index < len(text):
        char, origins = text[index], frozenset({index})
        if char == '\r':
            char = '\n'
            if index + 1 < len(text) and text[index + 1] == '\n':
                origins = frozenset({index, index + 1})
                index += 1
        decomposed.extend((value, origins) for value in unicodedata.normalize('NFD', char))
        index += 1
    ordered, pending = [], []
    for char, origins in decomposed:
        if unicodedata.combining(char):
            pending.append((char, origins))
        else:
            ordered.extend(sorted(pending, key=lambda value: unicodedata.combining(value[0])))
            pending = []
            ordered.append((char, origins))
    ordered.extend(sorted(pending, key=lambda value: unicodedata.combining(value[0])))
    composed, starter, last_class = [], None, 0
    for char, origins in ordered:
        combining = unicodedata.combining(char)
        if starter is not None and (last_class < combining or last_class == 0):
            prior, prior_origins = composed[starter]
            joined = unicodedata.normalize('NFC', prior + char)
            if len(joined) == 1:
                composed[starter] = (joined, prior_origins | origins)
                continue
        if combining == 0:
            starter = len(composed)
        composed.append((char, origins))
        last_class = combining
    output, whitespace = [], frozenset()
    for char, origins in composed:
        if char.isspace():
            whitespace |= origins
            continue
        if whitespace:
            if output:
                output.append((' ', whitespace))
            else:
                removed.append({'kind': 'leading_whitespace', 'raw_spans': _raw_spans(whitespace)})
            whitespace = frozenset()
        output.append((char, origins))
    if whitespace:
        removed.append({'kind': 'trailing_whitespace' if output else 'all_whitespace',
                        'raw_spans': _raw_spans(whitespace)})
    normalized = ''.join(char for char, _ in output)
    if normalized != expected:
        raise ValueError('Provenance normalization differs from native NFC normalization')
    used = frozenset(index for _, origins in output for index in origins)
    omitted = frozenset(i for item in removed for start, end in item['raw_spans'] for i in range(start, end))
    if used & omitted or used | omitted != frozenset(range(len(text))):
        raise ValueError('Normalization source provenance does not partition raw input')
    return {'text': normalized, 'normalization': NORMALIZATION,
            'unicode_database_version': unicodedata.unidata_version,
            'coordinate_system': 'raw_unicode_code_points_zero_based_half_open',
            'characters': [{'normalized_index': i, 'raw_spans': _raw_spans(origins)}
                           for i, (_, origins) in enumerate(output)],
            'removed': removed}


def levenshtein_distance(left, right):
    """Unit-cost insertion/deletion/substitution distance using exact bit vectors.

    Operates on strings or sequences of hashable tokens. Transposition is two
    edits, and no approximate alignment or similarity heuristic is used.
    """
    if len(left) > len(right):
        left, right = right, left
    if not left:
        return len(right)
    masks = {}
    for index, value in enumerate(left):
        masks[value] = masks.get(value, 0) | (1 << index)
    positive, negative, score = ~0, 0, len(left)
    terminal = 1 << (len(left) - 1)
    for value in right:
        equal = masks.get(value, 0)
        vertical = equal | negative
        horizontal = (((equal & positive) + positive) ^ positive) | equal
        plus = negative | ~(horizontal | positive)
        minus = positive & horizontal
        score += bool(plus & terminal) - bool(minus & terminal)
        plus, minus = (plus << 1) | 1, minus << 1
        positive = minus | ~(vertical | plus)
        negative = plus & vertical
    return score


def text_error_counts(reference, hypothesis, *, normalized=True):
    """Return numerators and denominators without pooling pages or hiding misses.

    An empty reference has an undefined rate even if both strings are empty.
    Empty *observed* hypotheses are valid and retain all deletions. Missing or
    failed extractor outputs must remain a separate state in the caller ledger.
    """
    for text in (reference, hypothesis):
        if not isinstance(text, str):
            raise TypeError('Reference and observed hypothesis must be strings')
        text.encode('utf-8')
    if type(normalized) is not bool:
        raise ValueError('Normalization must be explicitly boolean')
    if normalized:
        reference, hypothesis = normalize_text(reference), normalize_text(hypothesis)
    reference_words, hypothesis_words = reference.split(), hypothesis.split()
    characters = levenshtein_distance(reference, hypothesis)
    words = levenshtein_distance(reference_words, hypothesis_words)
    return {
        'normalization': NORMALIZATION if normalized else 'literal_unicode_v1',
        'character_unit': 'unicode_code_point',
        'word_tokenization': 'unicode_whitespace_split_preserving_attached_punctuation',
        'character_edits': characters,
        'reference_characters': len(reference),
        'hypothesis_characters': len(hypothesis),
        'cer': characters / len(reference) if reference else None,
        'word_edits': words,
        'reference_words': len(reference_words),
        'hypothesis_words': len(hypothesis_words),
        'wer': words / len(reference_words) if reference_words else None,
        'legal_correctness_evaluated': False,
    }


def edit_alignment(reference, hypothesis, *, max_cells=25_000_000):
    """Exact global alignment with an explicit, deterministic traceback tie rule.

    Traceback starts at the final cell and prefers equal diagonal, substitution,
    reference deletion, candidate insertion. Insertions use a reference boundary
    index in [0, len(reference)]; deletions use a candidate boundary index.
    The finite cell budget fails explicitly instead of returning an approximation.
    """
    if type(max_cells) is not int or max_cells < 1:
        raise ValueError('A positive integer alignment cell budget is required')
    cells = (len(reference) + 1) * (len(hypothesis) + 1)
    if cells > max_cells:
        raise ValueError('Exact alignment cell budget exceeded; score remains unresolved')
    matrix = [array('I', range(len(hypothesis) + 1))]
    for i, left in enumerate(reference, 1):
        row = array('I', [i])
        previous = matrix[-1]
        for j, right in enumerate(hypothesis, 1):
            row.append(min(previous[j - 1] + (left != right), previous[j] + 1, row[-1] + 1))
        matrix.append(row)
    i, j = len(reference), len(hypothesis)
    counts = {'substitutions': 0, 'deletions': 0, 'insertions': 0}
    operations = []
    while i or j:
        current = matrix[i][j]
        if i and j and reference[i - 1] == hypothesis[j - 1] and current == matrix[i - 1][j - 1]:
            i, j = i - 1, j - 1
            operation = 'equal'
        elif i and j and current == matrix[i - 1][j - 1] + 1:
            i, j = i - 1, j - 1
            operation = 'substitution'
            counts['substitutions'] += 1
        elif i and current == matrix[i - 1][j] + 1:
            i -= 1
            operation = 'deletion'
            counts['deletions'] += 1
        else:
            if not j or current != matrix[i][j - 1] + 1:
                raise ValueError('Exact alignment traceback invariant failed')
            j -= 1
            operation = 'insertion'
            counts['insertions'] += 1
        operations.append({'operation': operation, 'reference_index': i, 'hypothesis_index': j})
    operations.reverse()
    distance = matrix[-1][-1]
    if distance != sum(counts.values()) or distance != levenshtein_distance(reference, hypothesis):
        raise ValueError('Independent exact-distance and traceback counts disagree')
    return {'distance': distance, **counts, 'operations': operations,
            'tie_order': ['equal_diagonal', 'substitution_diagonal', 'reference_deletion', 'candidate_insertion'],
            'traceback_direction': 'end_to_start_then_reverse', 'matrix_cells': cells}


def aligned_text_error_counts(reference, hypothesis, *, normalized=True, max_cells=25_000_000):
    """Add S/D/I and alignments in the declared text view's coordinate space.

    Mapping normalized/projection coordinates back to original extraction bytes
    is a separate required stage, not supplied or silently inferred here.
    """
    result = text_error_counts(reference, hypothesis, normalized=normalized)
    if normalized:
        reference, hypothesis = normalize_text(reference), normalize_text(hypothesis)
    result['character_alignment'] = edit_alignment(reference, hypothesis, max_cells=max_cells)
    result['word_alignment'] = edit_alignment(reference.split(), hypothesis.split(), max_cells=max_cells)
    result['alignment_coordinate_space'] = 'declared_view_code_points_and_whitespace_token_indices'
    result['raw_offset_mapping_supplied'] = False
    return result
