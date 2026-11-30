"""Proof-bound A4 consumers, with synthetic values and no service/model access."""
import copy

import legal_neural_response_review_context as context
import pytest
import summarize_legal_neural_generation_costs as costs
from test_summarize_legal_neural_generation_costs import rows


@pytest.fixture(autouse=True)
def isolated_registries(monkeypatch):
    monkeypatch.setattr(context, '_PINNED_A_RUNS', set())
    monkeypatch.setattr(context, '_CONTINUATION_RUNS', set())


def validated_a():
    data = rows('A')
    for row in data:
        row.update(run_hash='synthetic-a4-run', origin={'kind': 'a4_observation'},
                   request_wall_seconds=1.5, observation_retention_wall_seconds=.1)
    jobs = [{k: row[k] for k in ('case_id', 'config_id', 'repetition', 'seed', 'role')}
            for row in data]
    body = {'family': 'A', 'contract': context.profile('A'),
            'manifest': {'producer': 'synthetic-a4-run'}, 'run_hash': 'synthetic-a4-run',
            'jobs': jobs, 'rows': {(r['case_id'], r['config_id'], r['repetition']): r for r in data},
            'counts': {'planned_outcomes': 540, 'observed_response_rows': 540,
                       'logged_request_intents': 540, 'unobserved_intent_slots': 0}}
    body['pinned_technical_receipts'] = [
        {'key': [r['case_id'], r['config_id'], r['repetition']],
         'row_digest': context.digest(r), 'job_digest': context.digest(j),
         'inspection': [None, [], []]} for r, j in zip(data, jobs, strict=True)]
    body['_pinned_a_receipt'] = context._PinnedAReceipt(body)
    return data, body


def test_a4_measurements_keep_direct_intervals_and_one_shared_control():
    data, proof = validated_a()
    result = costs.summarize('A', data, proof)
    total = result['all_requests']
    assert total['planned_outcomes'] == total['observed_response_rows'] == 540
    assert total['unobserved_intent_slots'] == 0
    assert total['measurements']['request_wall_seconds']['sum_measured'] == 810
    assert total['measurements']['recorded_generation_wall_seconds']['sum_measured'] == 1080
    assert total['measurements']['observation_retention_wall_seconds']['sum_measured'] == pytest.approx(54)
    assert total['measurements']['reported_cost_usd']['sum_measured'] is None
    assert result['by_endpoint']['A-OFF']['planned_outcomes'] == 108
    assert set(result['by_observation_origin']) == {'a4_observation'}
    assert set(result['timing_boundaries_by_origin']) == {'a4_observation'}
    assert result['generation_accounting']['logged_request_intents'] == 540
    assert not result['full_online_latency_measured']


@pytest.mark.parametrize('change', ['no_context', 'json_context', 'remove_origin', 'other_origin',
    'wall', 'request', 'retention', 'run', 'job', 'counts', 'manifest', 'contract', 'raw', 'seed'])
def test_a4_measurement_binding_cannot_be_changed_or_stripped(change):
    data, proof = validated_a()
    if change == 'no_context':
        proof = None
    elif change == 'json_context':
        proof['_pinned_a_receipt'] = {'rows': proof['pinned_technical_receipts']}
    elif change == 'remove_origin':
        del data[0]['origin']
    elif change == 'other_origin':
        data[0]['origin'] = {'kind': 'r1_observation'}
    elif change in ('wall', 'request', 'retention'):
        key = {'wall': 'wall_seconds', 'request': 'request_wall_seconds',
               'retention': 'observation_retention_wall_seconds'}[change]
        data[0][key] = 0
    elif change == 'run':
        data[0]['run_hash'] = 'another-run'
    elif change == 'job':
        proof['jobs'][0]['seed'] = 900
    elif change == 'counts':
        proof['counts']['observed_response_rows'] = 539
    elif change == 'manifest':
        proof['manifest']['producer'] = 'other'
    elif change == 'contract':
        proof['contract']['module'] = 'run_legal_applicability_responses'
    elif change == 'raw':
        data[0]['raw_response']['eval_count'] = 0
    else:
        data[0]['seed'] = 420
    with pytest.raises(ValueError):
        costs.summarize('A', data, proof)


@pytest.mark.parametrize('family', ['R', 'A'])
@pytest.mark.parametrize('supplied_context', [None, {}, {'jobs': []}])
def test_current_cost_profile_rejects_missing_provenance_in_fresh_process(family, supplied_context, monkeypatch):
    # Complete ordinary rows remain acceptable only under an explicit historical profile.
    data = rows(family)
    monkeypatch.setattr(context, '_PINNED_A_RUNS', set())
    monkeypatch.setattr(context, '_CONTINUATION_RUNS', set())
    with pytest.raises(ValueError):
        costs.summarize(family, data, supplied_context)


def test_a4_receipts_cannot_be_replaced_by_continuation_receipts():
    data, proof = validated_a()
    proof['_pinned_a_receipt'] = context._ContinuationReceipt({**proof,
        'continuation_technical_receipts': copy.deepcopy(proof['pinned_technical_receipts'])})
    with pytest.raises(ValueError):
        costs.summarize('A', data, proof)


@pytest.mark.parametrize('supplied_context', [None, {}, {'contract': {'module': 'run_legal_applicability_responses'}}])
def test_fresh_a4_identity_helper_rejects_stripped_origin_without_private_receipt(monkeypatch, supplied_context):
    # Reproduce a fresh process: neither a row marker nor the run registry may
    # be needed to enforce the currently selected A4 profile.
    job = {'case_id': 'q', 'config_id': 'A-OFF', 'repetition': 0, 'seed': 418,
           'role': 'tuning_validation', 'bundle_hash': 'b', 'prompt_sha256': 'p',
           'expected_prompt_tokens': 100, 'selector_config': {}, 'selector_pin': 's', 'pack_pin': 'k'}
    row = {**job, 'run_hash': 'never-registered-a4'}
    monkeypatch.setattr(context, '_PINNED_A_RUNS', set())
    monkeypatch.setattr(context, 'inspect_technical', lambda *args: pytest.fail('Historical inspection fallback'))
    with pytest.raises(ValueError, match='Authenticated continuation context'):
        context.validate_identity(row, job, row['run_hash'], 'A', supplied_context)


def test_rejected_a3_is_blocked_before_child_dispatch(tmp_path, monkeypatch):
    monkeypatch.setattr(context, 'APPROVED_RUNTIMES', {'A': ('historical-a3',
        '1ecad90bf948367921b9fe2cd01f034898cc2a8d4231f8ee2e5b868f35ebee7d')})
    monkeypatch.setattr(context, 'execute_validator', lambda *args: pytest.fail('Unexpected child'))
    with pytest.raises(ValueError, match='rejected by independent audit'):
        context.load_complete('A', tmp_path, 'p', tmp_path, 'r')


def test_a4_export_passes_runtime_pin_in_an_isolated_interpreter(tmp_path, monkeypatch):
    import hashlib
    import json
    entry = tmp_path / 'a4/code/scripts/run_legal_applicability_responses_pinned.py'
    entry.parent.mkdir(parents=True)
    entry.write_text('''import hashlib,json,os,sys
from pathlib import Path
pin=hashlib.sha256((Path(__file__).parents[2]/'freeze.json').read_bytes()).hexdigest()
print(json.dumps({'manifest':{'runtime_pin':pin},'args':sys.argv[1:],
                  'isolated':sys.flags.isolated,'no_bytecode':sys.dont_write_bytecode,
                  'cuda':os.environ.get('CUDA_VISIBLE_DEVICES')}))
''')
    freeze = entry.parents[2] / 'freeze.json'
    freeze.write_text(json.dumps({'files': {'code/scripts/' + entry.name:
        hashlib.sha256(entry.read_bytes()).hexdigest()}}))
    pin = hashlib.sha256(freeze.read_bytes()).hexdigest()
    monkeypatch.setattr(context, 'RUNTIME_ROOT', tmp_path)
    monkeypatch.setattr(context, 'APPROVED_RUNTIMES', {'A': ('a4', pin)})
    body = context._export_pinned('A', entry.stem, tmp_path / 'prep', 'pp', tmp_path / 'run', 'rp')
    assert body['isolated'] == 1 and body['no_bytecode'] is True and body['cuda'] == ''
    assert body['args'] == ['export-local', '--preparation', str(tmp_path / 'prep'), '--pin', 'pp',
                           '--replay', str(tmp_path / 'run'), '--replay-pin', 'rp', '--runtime-pin', pin]
    entry.write_text('raise RuntimeError("Changed child must not execute")')
    with pytest.raises(ValueError, match='member changed'):
        context._export_pinned('A', entry.stem, tmp_path / 'prep', 'pp', tmp_path / 'run', 'rp')


def test_a4_loader_uses_export_receipts_without_importing_generation(tmp_path, monkeypatch):
    data, proof = validated_a()
    exported = {**proof, 'design': {'jobs_digest': context.digest(proof['jobs'])},
                'members': {}, 'rows': data}
    monkeypatch.setattr(context, '_export_pinned', lambda *args: exported)
    monkeypatch.setattr(context.importlib, 'import_module', lambda *args: pytest.fail('Local runner import'))
    checked = context._load_complete_local('A', tmp_path, 'pp', tmp_path, 'rp')
    assert len(checked['rows']) == 540 and 'continuation_technical_receipts' not in checked
    monkeypatch.setattr(context, 'approved_runtime', lambda family: (tmp_path, 'runtime'))
    monkeypatch.setattr(context, 'execute_validator', lambda *args: checked)
    result = context.load_complete('A', tmp_path, 'pp', tmp_path, 'rp')
    assert costs.summarize('A', data, result)['all_requests']['planned_outcomes'] == 540


@pytest.mark.parametrize('family', ['R', 'A'])
@pytest.mark.parametrize('change', ['extra', 'missing'])
def test_export_bridge_rejects_inexact_receipt_cardinality(tmp_path, monkeypatch, family, change):
    from test_neural_continuation_consumers import validated_matrix
    data, proof = validated_a() if family == 'A' else validated_matrix()
    monkeypatch.setattr(context, 'profile', lambda selected: proof['contract'])
    field = 'pinned_technical_receipts' if family == 'A' else 'continuation_technical_receipts'
    exported = {**proof, 'design': {}, 'members': {}, 'rows': data}
    monkeypatch.setattr(context, '_export_pinned', lambda *args: exported)
    monkeypatch.setattr(context, '_export_continuation', lambda *args: exported)
    assert len(context._load_complete_local(family, tmp_path, 'pp', tmp_path, 'rp')['rows']) == len(data)
    if change == 'extra':
        exported[field].append(copy.deepcopy(exported[field][0]))
    else:
        exported[field].pop()
    with pytest.raises(ValueError, match='receipt count differs'):
        context._load_complete_local(family, tmp_path, 'pp', tmp_path, 'rp')
