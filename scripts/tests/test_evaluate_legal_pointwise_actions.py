import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluate_legal_pointwise_actions import check_record, greedy, summarize
from legal_experiment_core import digest
from pack_legal_pilot_baselines import pack_one, typed_inventory
from prepare_legal_controller_features import load_base
from test_pack_legal_e0_hybrid_bge import run  # noqa: F401
from test_pack_legal_pilot_baselines import four_arms  # noqa: F401


def record_fixture(base, pin):
    dataset, ranks = load_base(base, pin)
    q = dataset['cases'][0]
    inventory = typed_inventory(dataset)
    roots = [x['passage_id'] for x in ranks[q['id']]['E0-HYBRID']['ranking']]
    count = lambda ps: len(ps) * 1800
    row = {**pack_one(q, 'BGE-DEPTH20', roots, dataset, inventory, count),
           'action_depth': 20, 'pointwise_model': 'BGE', 'fresh_short_action_inference': False}
    selected = greedy(roots, inventory, count)
    return row, q, roots, selected, dataset, count


def test_independent_greedy_and_bundle_hash_agree(four_arms):  # noqa: F811
    row, q, roots, selected, dataset, count = record_fixture(*four_arms[:2])
    assert len(selected) == 1
    check_record(row, q, roots, selected, dataset, 'BGE', 20, count)


@pytest.mark.parametrize('defect', ['text', 'offset', 'version', 'render', 'tokens', 'roots', 'date', 'duplicate',
                                  'float_offset', 'bool_offset', 'float_page', 'bool_page', 'float_budget', 'float_depth'])
def test_reforged_hash_does_not_hide_material_bundle_changes(four_arms, defect):  # noqa: F811
    row, q, roots, selected, dataset, count = record_fixture(*four_arms[:2])
    row = copy.deepcopy(row)
    p = row['bundle']['passages'][0]
    if defect == 'text':
        p['text'] = 'Invented legal exception'
    elif defect == 'offset':
        p['start'] += 1
    elif defect == 'version':
        p['version']['source_sha256'] = 'other'
    elif defect == 'render':
        row['evidence_rendered'] = 'Different model input'
    elif defect == 'tokens':
        row['bundle']['used_tokens'] = 10
    elif defect == 'roots':
        row['ranked_root_ids'] = list(reversed(roots))
    elif defect == 'date':
        row['bundle']['fact_date'] = '2023-11-23'
    elif defect == 'float_offset':
        p['start'] = float(p['start'])
    elif defect == 'bool_offset':
        p['start'] = False
    elif defect == 'float_page':
        p['page_start'] = float(p['page_start'])
    elif defect == 'bool_page':
        p['page_start'] = True
    elif defect == 'float_budget':
        row['bundle']['token_budget'] = 3000.0
    elif defect == 'float_depth':
        row['action_depth'] = 20.0
    else:
        row['bundle']['passages'].append(copy.deepcopy(p))
    row['bundle_hash'] = digest(row['bundle'])
    with pytest.raises(ValueError, match='independent'):
        check_record(row, q, roots, selected, dataset, 'BGE', 20, count)


def test_unknown_evidence_not_converted_to_failure_and_teacher_excluded():
    rows = [
        {'role': 'train', 'depth': 0, 'answerability': 'answerable', 'coverage': {'cc': 1, 'cei': 1}},
        {'role': 'train', 'depth': 0, 'answerability': 'insufficient', 'coverage': {'cc': None, 'cei': None}},
        {'role': 'teacher_validation', 'depth': 0, 'answerability': 'answerable', 'coverage': {'cc': 0, 'cei': 0}},
    ]
    result = summarize(rows)['train']['0']
    assert result == {'questions': 2, 'answerable': 1, 'excluded_nonanswerable': 1,
                      'complete_cases': 1, 'cc': 1, 'cei': 1}
