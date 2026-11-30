import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_development_split import GRAPH, partition, prepare


def graphs(groups):
    graph = {'components': groups, 'component_count': len(groups), 'largest_component': max(map(len, groups))}
    return {key: copy.deepcopy(graph) for key in ('mechanical_original', 'operative_adjudicated', GRAPH)}


def test_group_atomicity_permutation_and_no_test_role():
    groups = [['a', 'b', 'c'], ['d', 'e'], ['f'], ['g'], ['h'], ['i'], ['j']]
    cases = [x for g in groups for x in g]
    mapping, ledger, counts = partition(cases, graphs(groups))
    other = partition(list(reversed(cases)), graphs([list(reversed(g)) for g in reversed(groups)]))
    assert (mapping, ledger, counts) == other
    assert set(mapping.values()) == {'train', 'tuning_validation', 'teacher_validation'}
    assert all(len({mapping[c] for c in g}) == 1 for g in groups)
    assert sum(counts.values()) == len(cases)


@pytest.mark.parametrize('defect', ['duplicate', 'missing', 'extra', 'empty', 'count', 'largest', 'prior_bridge'])
def test_malformed_or_nonconservative_groups_rejected(defect):
    cases = list('abcdef')
    data = graphs([[c] for c in cases])
    g = data[GRAPH]
    if defect == 'duplicate':
        g['components'][0].append('b')
    elif defect == 'missing':
        g['components'].pop()
    elif defect == 'extra':
        g['components'][0].append('other')
    elif defect == 'empty':
        g['components'][0] = []
    elif defect == 'count':
        g['component_count'] += 1
    elif defect == 'largest':
        g['largest_component'] += 1
    else:
        mapping, _, _ = partition(cases, data)
        left, right = next((a, b) for a in cases for b in cases if mapping[a] != mapping[b])
        data['mechanical_original'] = graphs([[left, right]] + [[c] for c in cases if c not in (left, right)])[GRAPH]
    with pytest.raises(ValueError):
        partition(cases, data)


@pytest.fixture
def inputs(tmp_path):
    dataset, grouping, freeze = (tmp_path / n for n in ('dataset.json', 'grouping.json', 'freeze.json'))
    atomic_json(dataset, {'held_out_test': False, 'cases': [
        {'id': c, 'split': 'development', 'answerability': 'answerable', 'question': c} for c in 'abcdef']})
    atomic_json(grouping, {'held_out_test_created': False, 'input_sha256': {'dataset': sha256(dataset)},
        'case_count': 6, 'graphs': graphs([[c] for c in 'abcdef'])})
    atomic_json(freeze, {'artifacts': {str(grouping): sha256(grouping)}})
    return dataset, grouping, freeze


def test_frozen_provenance_and_labels_do_not_drive_assignment(inputs, tmp_path):
    dataset, grouping, freeze = inputs
    result = prepare(dataset, sha256(dataset), grouping, freeze, sha256(freeze), tmp_path / 'first')
    d = json.loads(dataset.read_text())
    for c in d['cases']:
        c.update(question='Changed text', answerability='insufficient')
    atomic_json(dataset, d)
    g = json.loads(grouping.read_text())
    g['input_sha256']['dataset'] = sha256(dataset)
    atomic_json(grouping, g)
    atomic_json(freeze, {'artifacts': {str(grouping): sha256(grouping)}})
    other = prepare(dataset, sha256(dataset), grouping, freeze, sha256(freeze), tmp_path / 'second')
    assert result['assignments'] == other['assignments']
    assert result['post_assignment_answerability_counts'] != other['post_assignment_answerability_counts']
    assert result['held_out_test_created'] is False
    f = json.loads((tmp_path / 'first/freeze.json').read_text())
    assert all(sha256(tmp_path / 'first' / n) == h for n, h in f['files'].items())
    env = {k: v for k, v in os.environ.items() if k not in ('PYTHONPATH', 'PYTHONHOME')}
    if env.get('LD_LIBRARY_PATH'):
        env['LD_LIBRARY_PATH'] = os.pathsep.join(str(Path(p).resolve()) for p in env['LD_LIBRARY_PATH'].split(os.pathsep))
    completed = subprocess.run([sys.executable, str(tmp_path / 'first/code/prepare_legal_development_split.py'), '--help'],
                               cwd=tmp_path, env=env, capture_output=True, text=True, check=False)
    assert completed.returncode == 0, completed.stderr


@pytest.mark.parametrize('defect', ['missing_membership', 'dataset_pin', 'grouping_pin', 'changed_grouping', 'not_development'])
def test_unbound_inputs_rejected_without_output(inputs, tmp_path, defect):
    dataset, grouping, freeze = inputs
    dp, gp = sha256(dataset), sha256(freeze)
    if defect == 'missing_membership':
        atomic_json(freeze, {'artifacts': {}})
        gp = sha256(freeze)
    elif defect == 'dataset_pin':
        dp = 'wrong'
    elif defect == 'grouping_pin':
        gp = 'wrong'
    elif defect == 'changed_grouping':
        grouping.write_text('{}')
    else:
        d = json.loads(dataset.read_text())
        d['cases'][0]['split'] = 'test'
        atomic_json(dataset, d)
        dp = sha256(dataset)
        g = json.loads(grouping.read_text())
        g['input_sha256']['dataset'] = dp
        atomic_json(grouping, g)
        atomic_json(freeze, {'artifacts': {str(grouping): sha256(grouping)}})
        gp = sha256(freeze)
    output = tmp_path / 'rejected'
    with pytest.raises(ValueError):
        prepare(dataset, dp, grouping, freeze, gp, output)
    assert not output.exists()
