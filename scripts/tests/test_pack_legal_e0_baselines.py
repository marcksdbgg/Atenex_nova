import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pack_legal_e0_baselines import validated_roots


def test_top100_and_original_id_order_retained():
    ranking = [{'passage_id': str(i), 'score': 101 - i} for i in range(100)]
    row = {'case_id': 'q', 'config_id': 'E0-BM25', 'run_hash': 'h', 'ranking': ranking}
    assert validated_roots(row, 'q', 'E0-BM25', 'h', {str(i) for i in range(110)}) == [str(i) for i in range(100)]


@pytest.mark.parametrize('defect', ['duplicate', 'missing', 'foreign', 'ascending', 'nan', 'bool', 'identity'])
def test_changed_rankings_rejected(defect):
    row = {'case_id': 'q', 'config_id': 'arm', 'run_hash': 'h',
           'ranking': [{'passage_id': 'a', 'score': 2}, {'passage_id': 'b', 'score': 1}]}
    row = copy.deepcopy(row)
    if defect == 'duplicate':
        row['ranking'][1]['passage_id'] = 'a'
    elif defect == 'missing':
        row['ranking'].pop()
    elif defect == 'foreign':
        row['ranking'][1]['passage_id'] = 'c'
    elif defect == 'ascending':
        row['ranking'].reverse()
    elif defect == 'nan':
        row['ranking'][0]['score'] = float('nan')
    elif defect == 'bool':
        row['ranking'][0]['score'] = True
    else:
        row['run_hash'] = 'changed'
    with pytest.raises(ValueError):
        validated_roots(row, 'q', 'arm', 'h', {'a', 'b'})
