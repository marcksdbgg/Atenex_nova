import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audit_legal_response_reviews_v2 import policy_statuses, whitespace_candidates


def test_fused_and_spaced_duplicate_are_both_reported():
    text = 'LEYDECONCILIACIÓNLEYN°26872\nLEY DE CONCILIACIÓN LEY N° 26872'
    count = whitespace_candidates(text, 'LEY DE CONCILIACIÓN LEY N°26872')
    assert count == 2
    assert policy_statuses('whitespace_only', count) == {'whitespace_only', 'ambiguous'}


def test_only_whitespace_is_removed():
    assert whitespace_candidates('sólo aplicable', 'solo aplicable') == 0
    assert whitespace_candidates('uno, dos', 'uno. dos') == 0
    assert policy_statuses('invalid', 0) == {'invalid'}


def test_overlapping_candidates_and_empty_quote():
    assert whitespace_candidates('ababa', 'aba') == 2
    assert whitespace_candidates('abc', ' \n') == 0


def test_ambiguity_cannot_be_invented_for_unique_candidate():
    assert policy_statuses('exact', 1) == {'exact'}
    assert policy_statuses('invalid', 1) == {'invalid', 'whitespace_only'}
