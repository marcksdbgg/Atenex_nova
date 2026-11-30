"""Independent dynamic-programming oracle for the exact edit-distance utility."""

import itertools
import random
import unicodedata

import pytest
from legal_extraction_metrics import (
    aligned_text_error_counts,
    edit_alignment,
    levenshtein_distance,
    normalize_text,
    normalize_with_spans,
    text_error_counts,
)


def dynamic_distance(left, right):
    previous = list(range(len(right) + 1))
    for row, a in enumerate(left, 1):
        current = [row]
        for column, b in enumerate(right, 1):
            current.append(min(previous[column] + 1, current[-1] + 1,
                               previous[column - 1] + (a != b)))
        previous = current
    return previous[-1]


def test_exhaustive_short_sequences_match_independent_dynamic_program():
    words = [''.join(value) for length in range(6)
             for value in itertools.product('ab', repeat=length)]
    for left in words:
        for right in words:
            assert levenshtein_distance(left, right) == dynamic_distance(left, right)


@pytest.mark.parametrize('left,right', [
    ('a' * 129 + 'b', 'a' * 128 + 'cb'),
    ('á🙂12' * 40, 'a🙂21' * 38),
    (['artículo', '25-A', 'no', 'procede'], ['artículo', '25-B', 'procede']),
    ('kitten', 'sitting'), ('ab', 'ba'),
])
def test_long_and_token_sequences_use_exact_unit_edits(left, right):
    assert levenshtein_distance(left, right) == dynamic_distance(left, right)


def test_normalization_preserves_material_text_and_only_canonicalizes_space_and_nfc():
    reference = '  Arti\u0301culo\t25-A\nNO procede: 10 días. '
    assert normalize_text(reference) == 'Artículo 25-A NO procede: 10 días.'
    result = text_error_counts(reference, 'Artículo 25-A NO procede: 10 días.')
    assert result['character_edits'] == result['word_edits'] == 0
    assert text_error_counts(reference, 'Artículo 25-A NO procede: 10 días.', normalized=False)['cer'] > 0


@pytest.mark.parametrize('change', [
    'Artículo 25-A procede: 10 días.',
    'Artículo 25-A NO procede: 15 días.',
    'Artículo 25-B NO procede: 10 días.',
    'Articulo 25-A NO procede: 10 dias.',
    'artículo 25-A no procede: 10 días.',
])
def test_negation_numbers_references_accents_and_case_remain_errors(change):
    result = text_error_counts('Artículo 25-A NO procede: 10 días.', change)
    assert result['character_edits'] > 0 and result['word_edits'] > 0
    assert result['legal_correctness_evaluated'] is False


def test_empty_observed_output_retains_deletions_and_undefined_reference_is_explicit():
    result = text_error_counts('no procede', '')
    assert result['cer'] == result['wer'] == 1
    for output in ('', 'inventado'):
        missing_reference = text_error_counts('', output)
        assert missing_reference['cer'] is None and missing_reference['wer'] is None
    assert text_error_counts('', 'inventado')['character_edits'] == len('inventado')


@pytest.mark.parametrize('reference,hypothesis', [(None, ''), ('', None), (12, 'texto')])
def test_missing_output_or_reference_cannot_silently_become_empty(reference, hypothesis):
    with pytest.raises(TypeError):
        text_error_counts(reference, hypothesis)


def test_non_scalar_unicode_and_implicit_normalization_are_rejected():
    with pytest.raises(UnicodeEncodeError):
        text_error_counts('a', '\ud800')
    with pytest.raises(ValueError):
        text_error_counts('a', 'a', normalized=1)


def test_rates_are_not_clamped_and_compatibility_characters_are_not_repaired():
    result = text_error_counts('1', '123')
    assert result['character_edits'] == 2 and result['cer'] == 2
    assert normalize_text('１ ﬁ −') == '１ ﬁ −'
    assert text_error_counts('1 fi -', '１ ﬁ −')['character_edits'] > 0


def test_only_initial_bom_is_removed_and_line_endings_are_normalized():
    assert normalize_text('\ufeffArtículo\r\n25-A\rNO\tprocede') == 'Artículo 25-A NO procede'
    assert normalize_text('texto\ufeff interior') == 'texto\ufeff interior'
    assert text_error_counts('texto interior', 'texto\ufeff interior')['character_edits'] == 1


@pytest.mark.parametrize('reference,hypothesis', [
    ('', ''), ('', 'ab'), ('ab', ''), ('ab', 'ba'), ('no procede', 'procede'),
    ('25-A 25-A', '25-B 25-A'), ('aa', 'a'), ('a', 'aa'),
])
def test_traceback_reconstructs_both_sequences_and_exact_counts(reference, hypothesis):
    alignment = edit_alignment(reference, hypothesis)
    left, right = [], []
    for item in alignment['operations']:
        operation, i, j = item['operation'], item['reference_index'], item['hypothesis_index']
        if operation != 'insertion':
            left.append(reference[i])
        if operation != 'deletion':
            right.append(hypothesis[j])
        if operation == 'equal':
            assert reference[i] == hypothesis[j]
    assert ''.join(left) == reference and ''.join(right) == hypothesis
    assert alignment['distance'] == dynamic_distance(reference, hypothesis)
    assert alignment['distance'] == sum(alignment[k] for k in ('substitutions', 'deletions', 'insertions'))


def test_ties_prefer_substitution_and_equal_final_diagonal():
    alignment = edit_alignment('ab', 'ba')
    assert alignment['substitutions'] == 2 and alignment['insertions'] == alignment['deletions'] == 0
    repeated = edit_alignment('aa', 'a')['operations']
    assert repeated == [{'operation': 'deletion', 'reference_index': 0, 'hypothesis_index': 0},
                        {'operation': 'equal', 'reference_index': 1, 'hypothesis_index': 0}]


def test_alignment_budget_fails_explicitly_instead_of_approximating():
    with pytest.raises(ValueError, match='budget exceeded'):
        edit_alignment('ab', 'cd', max_cells=8)
    with pytest.raises(ValueError, match='positive integer'):
        edit_alignment('a', 'b', max_cells=True)


def test_aligned_metrics_declare_coordinate_space_and_do_not_invent_raw_offsets():
    result = aligned_text_error_counts('Artículo 25-A NO procede', 'Artículo 25-B procede')
    assert result['character_edits'] == result['character_alignment']['distance']
    assert result['word_edits'] == result['word_alignment']['distance'] == 2
    assert result['raw_offset_mapping_supplied'] is False


def test_normalization_map_keeps_composition_and_reordered_noncontiguous_origins():
    result = normalize_with_spans('a\u0315\u0300')
    assert result['text'] == 'à\u0315'
    assert result['characters'] == [
        {'normalized_index': 0, 'raw_spans': [[0, 1], [2, 3]]},
        {'normalized_index': 1, 'raw_spans': [[1, 2]]}]
    hangul = normalize_with_spans('\u1100\u1161\u11a8')
    assert hangul['text'] == '각' and hangul['characters'][0]['raw_spans'] == [[0, 3]]


def test_normalization_map_retains_occurrence_identity_and_crlf_origins():
    result = normalize_with_spans('\ufeff \t25-A\r\n25-A  ')
    assert result['text'] == '25-A 25-A'
    assert result['characters'][0]['raw_spans'] == [[3, 4]]
    assert result['characters'][4]['raw_spans'] == [[7, 9]]
    assert result['characters'][5]['raw_spans'] == [[9, 10]]
    assert result['removed'][0] == {'kind': 'initial_bom', 'raw_spans': [[0, 1]]}


@pytest.mark.parametrize('text', ['', ' ', '\ufeff', '\u0344', '\u0301\u0315a',
                                      '\u212b', 'a\u0301\u0301', '\u1100\u1161\u11a8\u1102\u1161'])
def test_normalization_map_handles_nonstarters_exclusions_empty_and_shared_origins(text):
    mapped = normalize_with_spans(text)
    assert mapped['text'] == normalize_text(text)
    assert len(mapped['characters']) == len(mapped['text'])


def test_generated_unicode_composition_maps_match_native_normalizer():
    # Independent Python Unicode normalization is the value oracle. Source-span
    # correctness for reordered/composed characters is checked separately above.
    rng = random.Random(20261022)
    alphabet = ['a', 'A', 'e', '\r', '\n', '\t', '\ufeff', '1', '🙂',
                '\u1100', '\u1161', '\u11a8', '\u0344', '\u212b']
    alphabet.extend(chr(i) for i in range(0x300, 0x370) if unicodedata.combining(chr(i)))
    for _ in range(1000):
        text = ''.join(rng.choice(alphabet) for _ in range(rng.randrange(20)))
        assert normalize_with_spans(text)['text'] == normalize_text(text)
