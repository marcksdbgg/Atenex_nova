import copy
import json

import pytest
import summarize_legal_neural_generation_costs as costs


@pytest.fixture(autouse=True)
def explicit_historical_cost_profile(monkeypatch):
    original = costs.profile
    monkeypatch.setattr(costs, 'profile', lambda family: {**original(family),
        'module': 'run_legal_rank_responses' if family == 'R' else 'run_legal_applicability_responses'})


def rows(family):
    return [{'case_id': f'q{q}', 'config_id': arm, 'repetition': rep, 'seed': 418 + rep,
        'role': 'tuning_validation', 'technical_complete': True, 'cache_state': 'resident',
        'wall_seconds': 2., 'cost_usd': None, 'raw_response': {'eval_count': 10}}
        for q in range(36) for arm in costs.profile(family)['arms'] for rep in range(3)]


@pytest.mark.parametrize('family,count', [('R', 756), ('A', 540)])
def test_complete_physical_counts_and_no_duplicate_baseline(family, count):
    result = costs.summarize(family, rows(family))
    assert result['all_requests']['physical_requests'] == count
    assert result['all_requests']['distinct_questions'] == 36
    assert sum(v['physical_requests'] for v in result['by_endpoint'].values()) == count
    assert all(v['physical_requests'] == 108 for v in result['by_endpoint'].values())
    assert result['all_requests']['measurements']['request_wall_seconds']['sum_measured'] == count * 2
    if family == 'A':
        assert result['by_endpoint']['A-OFF']['physical_requests'] == 108
    assert not result['full_online_latency_measured']


def test_failures_and_unknowns_not_removed_or_zero_filled():
    data = rows('R')
    data[0].update(technical_complete=False, raw_response=None, wall_seconds=30., cache_state='cold_load')
    result = costs.summarize('R', data)
    total = result['all_requests']
    assert total['physical_requests'] == 756 and total['technical_failures'] == 1
    assert total['measurements']['eval_count']['unknown'] == 1
    assert total['measurements']['request_wall_seconds']['sum_measured'] == 1540
    assert total['measurements']['reported_cost_usd']['sum_measured'] is None
    assert result['by_model_residency']['cold_load']['technical_failures'] == 1


@pytest.mark.parametrize('field,value', [
    ('wall_seconds', True), ('wall_seconds', None), ('wall_seconds', -1),
    ('wall_seconds', float('nan')), ('wall_seconds', float('inf')),
    ('cost_usd', -3), ('cost_usd', '0'), ('repetition', False), ('seed', False),
    ('seed', 500), ('role', 'teacher_validation'), ('case_id', ''),
    ('config_id', 'A-OFF'), ('cache_state', 'warm_assumed'), ('technical_complete', 1),
])
def test_malformed_measurements_and_identities_rejected(field, value):
    data = rows('R'); data[0][field] = value
    with pytest.raises(ValueError):
        costs.summarize('R', data)


@pytest.mark.parametrize('field,value', [('eval_count', 1.5), ('load_duration', True),
    ('total_duration', -2), ('eval_duration', float('nan'))])
def test_invalid_raw_counter_is_not_silently_missing(field, value):
    data = rows('A'); data[0]['raw_response'][field] = value
    with pytest.raises(ValueError):
        costs.summarize('A', data)


@pytest.mark.parametrize('change', ['duplicate', 'missing', 'question_missing', 'extra_question'])
def test_incomplete_or_extra_factorial_rejected(change):
    data = rows('A')
    if change == 'duplicate':
        data.append(copy.deepcopy(data[0]))
    elif change == 'missing':
        data.pop()
    elif change == 'question_missing':
        data = [r for r in data if r['case_id'] != 'q0']
    else:
        data += [{**r, 'case_id': 'q36'} for r in data if r['case_id'] == 'q0']
    with pytest.raises(ValueError):
        costs.summarize('A', data)


def test_percentile_and_empty_residency_are_explicit():
    result = costs.summarize('R', rows('R'))
    assert result['by_model_residency']['cold_load']['measurements']['eval_count']['sum_measured'] is None
    value = costs.distribution([1, 3, 9, None])
    assert value['p95_measured'] == pytest.approx(8.4)
    assert value['unknown'] == 1


def test_execute_uses_authenticated_loader_and_preserves_runtime_receipt(tmp_path, monkeypatch):
    calls = []
    data = rows('A')

    def load(*args):
        calls.append(args)
        return {'rows': {i: row for i, row in enumerate(data)}, 'run_hash': 'fixture',
            'validation_runtime': {'pin': 'pinned-generation-runtime', 'isolated': True}}

    monkeypatch.setattr(costs, 'load_complete', load)
    monkeypatch.setattr(costs, 'capture_code', lambda *args: {})
    args = ('A', tmp_path / 'prep', 'pp', tmp_path / 'run', 'rp', tmp_path / 'out')
    result = costs.execute(*args)
    assert calls == [args[:-1]]
    assert result['inputs']['generation_validation_runtime']['isolated']
    assert json.loads((args[-1] / 'summary.json').read_text()) == result
    freeze = json.loads((args[-1] / 'freeze.json').read_text())
    assert freeze['files']['summary.json'] == costs.sha256(args[-1] / 'summary.json')
    with pytest.raises(FileExistsError):
        costs.execute(*args)


def test_authentication_failure_produces_no_report(tmp_path, monkeypatch):
    def fail(*args):
        raise ValueError('Frozen run changed')
    monkeypatch.setattr(costs, 'load_complete', fail)
    out = tmp_path / 'out'
    with pytest.raises(ValueError, match='Frozen run changed'):
        costs.execute('R', tmp_path, 'pp', tmp_path, 'rp', out)
    assert not out.exists()
