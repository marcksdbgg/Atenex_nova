import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluate_legal_pilot_baselines import check_trace, summarize


def row(case, arm, packed, answerability='answerable'):
    return {'case_id': case, 'arm': arm, 'answerability': answerability,
            'top100': {'cc': 1, 'cei': 1.} if answerability == 'answerable' else {'cc': None, 'cei': None},
            'packed': {'cc': packed, 'cei': float(packed)} if packed is not None else {'cc': None, 'cei': None}}


def test_paired_counts_do_not_treat_abstention_as_missing_answer_evidence():
    arms = ['E0-HYBRID', 'E0-HYBRID-BGE']
    rows = [row('gain', arms[0], 0), row('gain', arms[1], 1),
            row('lose', arms[0], 1), row('lose', arms[1], 0),
            row('both', arms[0], 1), row('both', arms[1], 1)]
    rows += [row('ins', a, None, 'insufficient') for a in arms]
    rows += [row('amb', a, None, 'ambiguous') for a in arms]
    metrics, paired = summarize(rows, arms)
    assert metrics[arms[0]]['answerable'] == 3
    assert metrics[arms[0]]['excluded_nonanswerable'] == 2
    assert metrics[arms[0]]['packed']['cc'] == 2 / 3
    assert paired == {'questions': 3, 'gained': 1, 'lost': 1, 'both_complete': 1, 'both_incomplete': 0}
    rows[-1]['answerability'] = 'answerable'
    with pytest.raises(ValueError, match='denominator'):
        # Supply valid numerical fields so the intended identity check is exercised.
        rows[-1].update(top100={'cc': 1, 'cei': 1.}, packed={'cc': 0, 'cei': 0.})
        summarize(rows, arms)


def test_reranking_cannot_change_top100_coverage():
    arms = ['E0-HYBRID', 'E0-HYBRID-BGE']
    rows = [row('q', a, 0) for a in arms]
    rows[1]['top100']['cei'] = .5
    with pytest.raises(ValueError, match='preserve pool'):
        summarize(rows, arms)


@pytest.mark.parametrize('field', ['query', 'arm', 'bundle', 'ranked_root_ids', 'evidence_rendered', 'extra'])
def test_fresh_outer_receipt_cannot_mask_altered_trace(field):
    expected = {'query': {'id': 'q'}, 'arm': 'a', 'bundle': {'passages': []},
                'ranked_root_ids': ['p1'], 'evidence_rendered': 'evidence'}
    altered = copy.deepcopy(expected)
    altered[field] = 'changed'
    check_trace(expected, copy.deepcopy(expected))
    with pytest.raises(ValueError, match='complete source-only replay'):
        check_trace(altered, expected)
