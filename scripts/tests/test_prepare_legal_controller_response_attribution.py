import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prepare_legal_controller_response_attribution import EXPECTED, assemble


@pytest.fixture
def inputs():
    assignments = {f'train-{i}': 'train' for i in range(168)}
    assignments.update({f'tuning-{i}': 'tuning_validation' for i in range(36)})
    assignments.update({f'teacher-{i}': 'teacher_validation' for i in range(36)})
    def rows(depth):
        return [{'case_id': q, 'role': role, 'depth': depth}
                for q, role in assignments.items() if role != 'teacher_validation']
    common = {'teacher_evaluated': False, 'specialist_selection': {'model': 'BGE'}}
    results = {kind: {**common, 'controllers': []} for kind in ('tabular', 'external', 'laya')}
    results['ft'] = {**common, 'seeds': []}
    for controller, seed in sorted(EXPECTED, key=str):
        item = {'controller': controller, 'seed': seed, 'rows': rows(100 if controller == 'C-ALWAYS' else 20)}
        if controller == 'C-LAYA-FT':
            results['ft']['seeds'].append({'seed': seed, 'status': 'evaluated', 'training_executed': True,
                                           'evaluation': {'controllers': [item]}})
        else:
            kind = 'external' if controller == 'C-EXT' else 'laya' if controller.startswith('C-LAYA') else 'tabular'
            results[kind]['controllers'].append(item)
    jobs = [{'case_id': q, 'role': 'tuning_validation', 'action_depth': depth, 'repetition': rep,
             'seed': 418+rep, 'config_id': f'BGE-DEPTH{depth}', 'bundle_hash': q+str(depth),
             'prompt_sha256': q+str(depth)} for q, role in assignments.items() if role == 'tuning_validation'
            for depth in (0, 20, 50, 100) for rep in range(3)]
    return results, assignments, jobs


def test_training_seed_axis_is_crossed_with_all_generation_repetitions(inputs):
    output = assemble(*inputs)
    assert len(output) == 16*36*3
    selected = [r for r in output if r['controller'] == 'C-LAYA-FT' and r['case_id'] == 'tuning-0']
    assert {(r['training_seed'], r['generation_seed']) for r in selected} == {
        (train, generation) for train in (418, 419, 420) for generation in (418, 419, 420)}
    assert len({r['physical_response_relative_path'] for r in selected}) == 3
    assert all(r['action_depth'] == 100 for r in output if r['controller'] == 'C-ALWAYS')
    assert all(not r['case_id'].startswith('teacher') for r in output)


@pytest.mark.parametrize('depth', [False, 20.0, 10, None])
def test_invalid_policy_depth_cannot_silently_select_a_response(inputs, depth):
    inputs[0]['tabular']['controllers'][0]['rows'][0]['depth'] = depth
    with pytest.raises(ValueError, match='typed depth'):
        assemble(*inputs)


def test_missing_ft_seed_never_becomes_a_smaller_denominator(inputs):
    inputs[0]['ft']['seeds'].pop()
    with pytest.raises(ValueError, match='FT seed'):
        assemble(*inputs)


def test_duplicate_condition_rejected(inputs):
    inputs[0]['tabular']['controllers'].append(copy.deepcopy(inputs[0]['tabular']['controllers'][0]))
    with pytest.raises(ValueError, match='matrix differs'):
        assemble(*inputs)


def test_teacher_row_in_route_table_rejected(inputs):
    inputs[0]['tabular']['controllers'][0]['rows'][0]['case_id'] = 'teacher-0'
    with pytest.raises(ValueError, match='non-teacher universe'):
        assemble(*inputs)


def test_missing_physical_job_rejected(inputs):
    inputs[2].pop()
    with pytest.raises(ValueError, match='factorial differs'):
        assemble(*inputs)


def test_generation_seed_must_match_its_repetition(inputs):
    inputs[2][0]['seed'] = 419
    with pytest.raises(ValueError, match='generation seed differs'):
        assemble(*inputs)


def test_other_specialist_is_not_joined_to_bge_responses(inputs):
    inputs[0]['external']['specialist_selection'] = {'model': 'QWEN'}
    with pytest.raises(ValueError, match='different specialist'):
        assemble(*inputs)
