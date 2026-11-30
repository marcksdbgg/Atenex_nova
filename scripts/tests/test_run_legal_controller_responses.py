import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_legal_controller_responses as runner
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    prepared = tmp_path / 'prepared'
    atomic_json(prepared / 'manifest.json', {'fixture': True})
    bundle = prepared / 'bundle.json'
    atomic_json(bundle, {'bundle': {'passages': []}})
    jobs = [{'case_id': 'tune', 'config_id': f'BGE-DEPTH{depth}', 'action_depth': depth,
             'role': 'tuning_validation', 'repetition': 0, 'seed': 418, 'bundle_hash': 'b',
             'prompt': 'question', 'prompt_sha256': digest('question'), 'expected_prompt_tokens': 286,
             'bundle_path': str(bundle)} for depth in (0, 20)]
    monkeypatch.setattr(runner, 'load_jobs', lambda *a: ({'scope': 'fixture', 'options': {
        'num_ctx': 8192, 'num_predict': 768, 'temperature': .2}}, jobs))
    monkeypatch.setattr(runner, 'assert_model', lambda *a: None)
    raw = {'response': json.dumps({'answer': 'Fixture', 'claims': [], 'insufficiency': None}),
           'done': True, 'done_reason': 'stop', 'prompt_eval_count': 290}
    state = {'outputs': [raw, raw], 'calls': [], 'models': []}

    def request(endpoint, body=None):
        if endpoint == '/api/ps':
            return {'models': state['models']}
        assert endpoint == '/api/generate'
        state['calls'].append(body)
        if body.get('keep_alive') == 0:
            return {}
        return state['outputs'].pop(0)

    monkeypatch.setattr(runner, 'request', request)
    return prepared, tmp_path / 'run', state


def test_resume_preserves_original_outputs_and_completion(runtime):
    prepared, output, state = runtime
    receipt = runner.execute(prepared, 'pin', output)
    assert receipt['saved_jobs'] == 2
    original = (output / 'completion-002.json').read_bytes()
    runner.execute(prepared, 'pin', output)
    assert len(state['calls']) == 2
    assert (output / 'completion-002.json').read_bytes() == original


def test_limit_then_resume_does_not_duplicate_first_job(runtime):
    prepared, output, state = runtime
    assert runner.execute(prepared, 'pin', output, limit=1)['saved_jobs'] == 1
    assert runner.execute(prepared, 'pin', output)['saved_jobs'] == 2
    assert len(state['calls']) == 2
    assert (output / 'completion-001.json').exists()


@pytest.mark.parametrize('raw', [[], {'prompt_eval_count': 0}, {'prompt_eval_count': 8000}])
def test_context_or_service_failure_is_retained_and_blocks_resume(runtime, raw):
    prepared, output, state = runtime
    state['outputs'][0] = raw
    with pytest.raises(RuntimeError, match='context mismatch'):
        runner.execute(prepared, 'pin', output)
    row = json.loads((output / 'responses/BGE-DEPTH0/tune-r0.json').read_text())
    assert row['raw_response'] == raw
    with pytest.raises(ValueError, match='cannot be skipped'):
        runner.execute(prepared, 'pin', output)
    assert len(state['calls']) == 1


def test_length_failure_remains_in_fixed_denominator(runtime):
    prepared, output, state = runtime
    state['outputs'][0] = {**state['outputs'][0], 'done_reason': 'length'}
    assert runner.execute(prepared, 'pin', output)['saved_jobs'] == 2
    row = json.loads((output / 'responses/BGE-DEPTH0/tune-r0.json').read_text())
    assert row['technical_complete'] is False
    assert row['technical_problems'] == ['generation_not_complete']


@pytest.mark.parametrize('key,value', [('role', 'teacher_validation'), ('action_depth', False),
                                       ('technical_complete', False), ('seed', 419)])
def test_saved_metadata_cannot_be_reassigned(runtime, key, value):
    prepared, output, state = runtime
    runner.execute(prepared, 'pin', output)
    path = output / 'responses/BGE-DEPTH0/tune-r0.json'
    row = json.loads(path.read_text())
    row[key] = value
    atomic_json(path, row)
    with pytest.raises(ValueError):
        runner.execute(prepared, 'pin', output)
    assert len(state['calls']) == 2


def test_inspection_has_no_model_calls(runtime):
    prepared, output, state = runtime
    runner.execute(prepared, 'pin', output, inspect_only=True)
    assert state['calls'] == []
    assert not (output / 'responses').exists()


def test_unowned_resident_model_is_not_evicted(runtime):
    prepared, output, state = runtime
    state['models'] = [{'name': 'other'}]
    with pytest.raises(RuntimeError, match='queue without eviction'):
        runner.execute(prepared, 'pin', output)
    assert state['calls'] == []
