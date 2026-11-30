import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from compare_legal_e0_baseline_profiles import (
    COMMON_FIELDS,
    compare_protocols,
    paired_comparisons,
)


@pytest.mark.parametrize('field', COMMON_FIELDS)
def test_each_shared_protocol_field_must_match(field):
    a = {k: 'same' for k in COMMON_FIELDS}
    b = copy.deepcopy(a)
    a['configurations'] = ['E0-BM25', 'E0-DENSE', 'E0-HYBRID']
    b['configurations'] = ['E0-HYBRID-BGE']
    assert compare_protocols(a, b) == {k: 'same' for k in COMMON_FIELDS}
    b[field] = 'different'
    with pytest.raises(ValueError):
        compare_protocols(a, b)


def test_means_use_questions_and_preserve_unknowns():
    left = {'configurations': ['E0-HYBRID'], 'per_question_deployment_means': [
        {'case_id': 'q1', 'answerability': 'answerable', 'E0-HYBRID': 1 / 3},
        {'case_id': 'q2', 'answerability': 'answerable', 'E0-HYBRID': 0.},
        {'case_id': 'q3', 'answerability': 'insufficient', 'E0-HYBRID': 0.}]}
    right = {'per_question_deployment_means': [
        {'case_id': 'q1', 'answerability': 'answerable', 'E0-HYBRID-BGE': 1.},
        {'case_id': 'q2', 'answerability': 'answerable', 'E0-HYBRID-BGE': 0.},
        {'case_id': 'q3', 'answerability': 'insufficient', 'E0-HYBRID-BGE': 0.}]}
    rows, pairs = paired_comparisons(left, right)
    p = pairs['E0-HYBRID-BGE-minus-E0-HYBRID']
    assert len(rows) == 3 and p['answerable']['questions'] == 2
    assert p['answerable']['mean_paired_delta'] == pytest.approx(1 / 3)
    assert p['insufficient']['mean_paired_delta'] == 0
    right['per_question_deployment_means'][0]['E0-HYBRID-BGE'] = None
    _, pairs = paired_comparisons(left, right)
    assert pairs['E0-HYBRID-BGE-minus-E0-HYBRID']['answerable']['mean_paired_delta'] is None
    assert pairs['E0-HYBRID-BGE-minus-E0-HYBRID']['answerable']['unknown_pairs'] == 1
    right['per_question_deployment_means'][1]['answerability'] = 'insufficient'
    with pytest.raises(ValueError, match='answerability'):
        paired_comparisons(left, right)
    right['per_question_deployment_means'].append(right['per_question_deployment_means'][0])
    with pytest.raises(ValueError, match='Duplicate'):
        paired_comparisons(left, right)
