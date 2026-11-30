import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import summarize_legal_controller_generation_costs as costs
from prepare_legal_corpus import atomic_json, sha256


def physical_rows(n=1):
    return [{'case_id': f'q{q}', 'action_depth': depth, 'config_id': f'BGE-DEPTH{depth}',
             'repetition': repetition, 'seed': 418 + repetition, 'role': 'tuning_validation',
             'technical_complete': True, 'cache_state': 'resident', 'wall_seconds': repetition + 1.,
             'cost_usd': None, 'raw_response': {'eval_count': 30, 'eval_duration': 1000000000}}
            for q in range(n) for depth in (0, 20, 50, 100) for repetition in range(3)]


def test_failures_and_missing_counters_remain_in_denominators():
    rows = physical_rows()
    rows[0].update(technical_complete=False, raw_response=None, wall_seconds=30., cache_state='cold_load')
    result = costs.summarize(rows)
    total = result['all_requests']
    assert total['physical_requests'] == 12 and total['technical_failures'] == 1
    assert total['measurements']['request_wall_seconds']['sum_measured'] == 53
    assert total['measurements']['eval_count']['unknown'] == 1
    assert total['measurements']['reported_cost_usd']['mean_measured'] is None
    assert result['by_model_residency']['cold_load']['technical_failures'] == 1
    assert result['by_model_residency']['resident']['physical_requests'] == 11
    assert result['full_online_latency_measured'] is False


def test_percentiles_are_not_sums_of_component_percentiles():
    result = costs.distribution([1, 3, 9, None])
    assert result['p50_measured'] == 3
    assert result['p95_measured'] == pytest.approx(8.4)
    assert result['measured'] == 3 and result['unknown'] == 1
    assert costs.distribution([None])['sum_measured'] is None
    assert costs.distribution([2])['p95_measured'] == 2


@pytest.mark.parametrize('value', [True, -1, float('nan'), float('inf'), '3'])
def test_invalid_wall_measurements_fail(value):
    rows = physical_rows()
    rows[0]['wall_seconds'] = value
    with pytest.raises(ValueError):
        costs.summarize(rows)


@pytest.mark.parametrize('field,value', [('eval_count', 1.5), ('total_duration', True),
                                       ('load_duration', -3), ('eval_duration', float('nan'))])
def test_invalid_service_counters_are_not_silently_missing(field, value):
    rows = physical_rows()
    rows[0]['raw_response'][field] = value
    with pytest.raises(ValueError):
        costs.summarize(rows)


def test_missing_and_duplicated_physical_requests_rejected():
    rows = physical_rows()
    for changed in (rows[:-1], rows + [copy.deepcopy(rows[0])]):
        with pytest.raises(ValueError):
            costs.summarize(changed)


@pytest.mark.parametrize('field,value', [('seed', 999), ('action_depth', False),
                                       ('repetition', False), ('role', 'teacher_validation'),
                                       ('cache_state', 'warm_assumed')])
def test_identity_and_residency_cannot_be_relabelled(field, value):
    rows = physical_rows()
    rows[0][field] = value
    with pytest.raises(ValueError):
        costs.summarize(rows)


@pytest.fixture
def experiment(tmp_path, monkeypatch):
    root = tmp_path / 'run'
    rows = physical_rows(36)
    preparation = tmp_path / 'preparation'
    atomic_json(preparation / 'manifest.json', {'fixture': 'job reconstruction boundary only'})
    design = {'scope': 'synthetic cost fixture',
              'options': {'num_ctx': 8192, 'num_predict': 768, 'temperature': .2}}
    closure = costs.code_closure(Path(costs.runner.__file__))
    for name in ('test_prepare_legal_controller_responses.py', 'test_run_legal_controller_responses.py'):
        closure['tests/' + name] = Path(costs.runner.__file__).parent / 'tests' / name
    manifest = {'status': 'Planned', 'scope': design['scope'],
                'preparation_root': str(preparation.resolve()), 'preparation_pin': 'fixture',
                'preparation_manifest_sha256': sha256(preparation / 'manifest.json'),
                'generator': costs.runner.GENERATOR, 'generator_digest': costs.runner.GENERATOR_DIGEST,
                'code': {n: sha256(p) for n, p in closure.items()}, 'options': design['options'],
                'think': False, 'format': 'json', 'expected_jobs': 432, 'held_out': False,
                'full_online_latency_measured': False, 'primary_success': None}
    atomic_json(root / 'manifest.json', manifest)
    for name, source in closure.items():
        target = root / 'code/scripts' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
    hashes = {}
    body = {'answer': 'Synthetic.', 'claims': [], 'insufficiency': None}
    for row in rows:
        row.update(generator_id=costs.runner.GENERATOR, run_hash=costs.digest(manifest),
                   bundle_hash='bundle', prompt_sha256='prompt', expected_prompt_tokens=100,
                   status='ok', response=body, error=None, complete_generation=True,
                   technical_problems=[])
        row['raw_response'].update(model=costs.runner.GENERATOR, response=json.dumps(body),
                                   done=True, done_reason='stop', prompt_eval_count=104)
        name = f"responses/{row['config_id']}/{row['case_id']}-r{row['repetition']}.json"
        atomic_json(root / name, row)
        hashes[name] = sha256(root / name)
    completion = {'status': 'Verified', 'expected_jobs': 432, 'saved_jobs': 432,
                  'manifest_sha256': sha256(root / 'manifest.json'), 'response_hashes': hashes}
    path = root / 'completion-432.json'
    atomic_json(path, completion)
    monkeypatch.setattr(costs, 'load_jobs', lambda *args: (design, rows))
    # Only job reconstruction is stubbed; invoke the real raw/schema validator.
    checked = []
    actual_validate = costs.validate_saved

    def validate(row, *args):
        actual_validate(row, *args)
        checked.append(row['case_id'])

    monkeypatch.setattr(costs, 'validate_saved', validate)
    return root, path, tmp_path / 'summary.json', checked


def test_complete_receipt_calls_validation_for_every_physical_row(experiment):
    root, path, output, checked = experiment
    result = costs.execute(root, sha256(path), output)
    assert len(checked) == 432
    assert result['all_requests']['distinct_questions'] == 36
    assert result['all_requests']['physical_requests'] == 432
    assert json.loads(output.read_text()) == result
    with pytest.raises(FileExistsError):
        costs.execute(root, sha256(path), output)


def test_changed_response_or_completion_rejected(experiment):
    root, path, output, _ = experiment
    pin = sha256(path)
    first = next((root / 'responses').rglob('*.json'))
    first.write_text('{}')
    with pytest.raises(ValueError, match='response changed'):
        costs.execute(root, pin, output)
    path.write_text('{}')
    with pytest.raises(ValueError, match='receipt changed'):
        costs.execute(root, pin, output)


def test_resigned_partial_receipt_not_accepted(experiment):
    root, path, output, _ = experiment
    receipt = json.loads(path.read_text())
    receipt['response_hashes'].pop(next(iter(receipt['response_hashes'])))
    atomic_json(path, receipt)
    with pytest.raises(ValueError, match='coverage differs'):
        costs.execute(root, sha256(path), output)


@pytest.mark.parametrize('mutation', ['row_generator', 'raw_model', 'manifest_generator',
                                     'cap', 'temperature', 'code', 'preparation_manifest'])
def test_resealed_protocol_mutations_rejected(experiment, mutation):
    root, path, output, _ = experiment
    manifest = json.loads((root/'manifest.json').read_text())
    if mutation == 'manifest_generator':
        manifest.update(generator='other', generator_digest='other')
    elif mutation == 'cap':
        manifest['options']['num_predict'] = 256
    elif mutation == 'temperature':
        manifest['options']['temperature'] = .9
    elif mutation == 'code':
        manifest['code'] = {}
    elif mutation == 'preparation_manifest':
        manifest['preparation_manifest_sha256'] = 'unbound'
    atomic_json(root/'manifest.json', manifest)
    receipt = json.loads(path.read_text())
    receipt['manifest_sha256'] = sha256(root/'manifest.json')
    for i, name in enumerate(receipt['response_hashes']):
        row = json.loads((root/name).read_text())
        row['run_hash'] = costs.digest(manifest)
        if i == 0 and mutation == 'row_generator':
            row['generator_id'] = 'other'
        if i == 0 and mutation == 'raw_model':
            row['raw_response']['model'] = 'other'
        atomic_json(root/name, row)
        receipt['response_hashes'][name] = sha256(root/name)
    atomic_json(path, receipt)
    with pytest.raises(ValueError):
        costs.execute(root, sha256(path), output)
