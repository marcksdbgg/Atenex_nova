"""R5 provenance and missing-measurement boundaries; synthetic, no service/model."""
import copy
import math

import legal_neural_response_review_context as context
import pytest
import summarize_legal_neural_generation_costs as costs
from test_summarize_legal_neural_generation_costs import rows


@pytest.fixture(autouse=True)
def independent_registries(monkeypatch):
    for name in ('_CONTINUATION_RUNS', '_PINNED_A_RUNS', '_MULTILAYER_RUNS'):
        monkeypatch.setattr(context, name, set())


def validated_multilayer():
    data = rows('R')
    for index, row in enumerate(data):
        if index < 44:
            kind, states = 'r5_imported_r1_observation', ('measured', 'not_recorded', 'not_recorded')
        elif index == 44:
            kind, states = 'r5_unobserved_r1_intent', ('unknown', 'unknown', 'unknown')
        elif index < 114:
            kind, states = 'r5_imported_r4_observation', ('measured', 'measured', 'measured')
        elif index == 114:
            kind, states = 'r5_unobserved_r4_transport', ('measured', 'measured', 'not_started')
        else:
            kind, states = 'r5_observation', ('measured', 'measured', 'measured')
        row.update(run_hash='synthetic-r5', origin={'kind': kind, 'profile': 'R5_multilayer',
            'measurement_states': dict(zip(('recorded_generation_wall_seconds', 'request_wall_seconds',
                'observation_retention_wall_seconds'), states, strict=True))},
            request_wall_seconds=1.5 if states[1] == 'measured' else None,
            observation_retention_wall_seconds=.1 if states[2] == 'measured' else None,
            response={'answer': 'synthetic', 'claims': []}, technical_problems=[],
            bundle_hash='bundle', prompt_sha256='prompt', expected_prompt_tokens=20,
            rank_config={}, rank_pin='rank', pack_pin='pack')
        if index in (44, 114):
            row.update(raw_response=None, response=None, technical_complete=False,
                technical_problems=['interrupted_response_unobserved' if index == 44
                    else 'interrupted_transport_response_unobserved'],
                wall_seconds=None if index == 44 else .414,
                request_wall_seconds=None if index == 44 else .413,
                cache_state=None if index == 44 else 'resident')
    jobs = [{k: r[k] for k in ('case_id', 'config_id', 'repetition', 'seed', 'role',
        'bundle_hash', 'prompt_sha256', 'expected_prompt_tokens', 'rank_config', 'rank_pin', 'pack_pin')}
        for r in data]
    measurement_fields = {}
    for target, source in [('recorded_generation_wall_seconds', 'wall_seconds'),
            ('request_wall_seconds', 'request_wall_seconds'),
            ('measured_initial_retention_wall_seconds', 'observation_retention_wall_seconds')]:
        values = [r[source] for r in data if r[source] is not None]
        measurement_fields[target] = {'known_count': len(values), 'unknown_count': 756 - len(values),
            'sum_seconds': math.fsum(values)}
    proof = {'family': 'R', 'profile': 'R5_multilayer', 'contract': {**context.profile('R'),
        'module': context.MULTILAYER_MODULE}, 'run_hash': 'synthetic-r5', 'manifest': {'producer': 'synthetic-r5'},
        'jobs': jobs, 'rows': {(r['case_id'], r['config_id'], r['repetition']): r for r in data},
        'counts': {'measurement_fields': measurement_fields, 'planned_outcomes': 756,
            'raw_service_objects_observed': 754, 'unknown_response_slots': 2}}
    proof['multilayer_technical_receipts'] = [
        {'key': [r['case_id'], r['config_id'], r['repetition']], 'row_digest': context.digest(r),
         'job_digest': context.digest(j), 'profile': 'R5_multilayer', 'origin_digest': context.digest(r['origin']),
         'measurement_states': copy.deepcopy(r['origin']['measurement_states']),
         'inspection': [r['response'], [], r['technical_problems']]}
        for r, j in zip(data, jobs, strict=True)]
    proof['_multilayer_receipt'] = context._MultilayerReceipt(proof)
    return data, proof


def test_unknown_transport_retains_measured_helper_without_inventing_raw_or_retention():
    data, proof = validated_multilayer()
    report = costs.summarize('R', data, proof)
    total = report['all_requests']
    assert total['planned_outcomes'] == 756 and total['raw_service_responses_observed'] == 754
    assert total['unobserved_intent_slots'] == 2
    m = total['measurements']
    assert (m['recorded_generation_wall_seconds']['measured'], m['request_wall_seconds']['measured'],
        m['observation_retention_wall_seconds']['measured']) == (755, 711, 710)
    assert m['request_wall_seconds']['sum_measured'] == pytest.approx(1065.413)
    assert m['observation_retention_wall_seconds']['sum_measured'] == pytest.approx(71)
    unknown = report['by_observation_origin']['r5_unobserved_r4_transport']
    assert unknown['raw_service_responses_observed'] == 0
    assert unknown['measurements']['request_wall_seconds']['sum_measured'] == .413
    assert unknown['measurements']['observation_retention_wall_seconds']['sum_measured'] is None
    assert unknown['measurements']['eval_count']['sum_measured'] is None
    assert report['by_observation_origin']['r5_unobserved_r1_intent']['measurements']['request_wall_seconds']['measured'] == 0
    assert not report['request_delivery_or_inference_confirmed_by_journal']


@pytest.mark.parametrize('change', ['none', 'empty', 'json_proof', 'missing_proof', 'strip_origin',
    'unknown_helper_erased', 'unknown_retention_zero', 'unknown_raw', 'unknown_cost', 'wall',
    'counts', 'manifest', 'contract', 'profile', 'job', 'run', 'row_state', 'missing', 'duplicate'])
def test_multilayer_private_context_and_observations_cannot_change(change):
    data, proof = validated_multilayer()
    if change == 'none':
        proof = None
    elif change == 'empty':
        proof = {}
    elif change == 'json_proof':
        proof['_multilayer_receipt'] = {'rows': proof['multilayer_technical_receipts']}
    elif change == 'missing_proof':
        del proof['_multilayer_receipt']
    elif change == 'strip_origin':
        del data[114]['origin']
    elif change in ('unknown_helper_erased', 'unknown_retention_zero', 'unknown_raw', 'unknown_cost', 'wall'):
        field, value = {'unknown_helper_erased': ('request_wall_seconds', None),
            'unknown_retention_zero': ('observation_retention_wall_seconds', 0),
            'unknown_raw': ('raw_response', {}), 'unknown_cost': ('cost_usd', 0),
            'wall': ('wall_seconds', 0)}[change]
        data[114][field] = value
    elif change == 'counts':
        proof['counts']['unknown_response_slots'] = 1
    elif change == 'manifest':
        proof['manifest']['producer'] = 'other'
    elif change == 'contract':
        proof['contract']['module'] = 'continue_legal_rank_responses'
    elif change == 'profile':
        proof['profile'] = 'R4'
    elif change == 'job':
        proof['jobs'][114]['seed'] = 900
    elif change == 'run':
        data[114]['run_hash'] = 'another'
    elif change == 'row_state':
        data[114]['origin']['measurement_states']['observation_retention_wall_seconds'] = 'measured'
    elif change == 'missing':
        data.pop()
    else:
        data.append(copy.deepcopy(data[0]))
    with pytest.raises(ValueError):
        costs.summarize('R', data, proof)


@pytest.mark.parametrize('extra', ['profile', 'origin_digest', 'measurement_states'])
def test_exported_receipt_binds_origin_and_measurement_provenance(extra):
    _, proof = validated_multilayer()
    proof['multilayer_technical_receipts'][114][extra] = 'forged'
    with pytest.raises(ValueError):
        context._MultilayerReceipt(proof)


@pytest.mark.parametrize('given', [None, {}, {'jobs': []}])
def test_stripped_r5_rows_never_reenter_historical_cost_profile_in_fresh_state(given, monkeypatch):
    data, _ = validated_multilayer()
    for r in data:
        r.pop('origin')
    monkeypatch.setattr(context, '_MULTILAYER_RUNS', set())
    old = costs.profile
    monkeypatch.setattr(costs, 'profile', lambda family: {**old(family), 'module': context.MULTILAYER_MODULE})
    with pytest.raises(ValueError):
        costs.summarize('R', data, given)


@pytest.mark.parametrize('problem', ['interrupted_response_unobserved', 'interrupted_transport_response_unobserved'])
def test_both_unknown_origins_keep_legal_quality_unknown(problem):
    row = {'technical_problems': [problem], 'conclusion_correct': None, 'material_error': None,
        'all_material_claims_supported': None, 'overall_supported_correct': None,
        'required_claims_covered': 0, 'citations': [], 'material_errors': [], 'deployment_success': False}
    assert context.primary(row) is None
    row['material_error'] = True
    with pytest.raises(ValueError):
        context.primary(row)


@pytest.mark.parametrize('size_delta', [-1, 1])
def test_r5_isolated_bridge_rejects_wrong_receipt_cardinality(tmp_path, monkeypatch, size_delta):
    data, proof = validated_multilayer()
    monkeypatch.setattr(context, 'profile', lambda family: proof['contract'])
    exported = {**proof, 'design': {}, 'members': {}, 'rows': data}
    receipts = exported['multilayer_technical_receipts']
    receipts.pop() if size_delta == -1 else receipts.append(copy.deepcopy(receipts[-1]))
    monkeypatch.setattr(context, '_export_pinned', lambda *a: exported)
    with pytest.raises(ValueError, match='receipt count'):
        context._load_complete_local('R', tmp_path, 'pp', tmp_path, 'rp')


def test_r5_bridge_and_public_loader_retain_private_profile_without_importing_runner(tmp_path, monkeypatch):
    data, proof = validated_multilayer()
    monkeypatch.setattr(context, 'profile', lambda family: proof['contract'])
    monkeypatch.setattr(context, '_export_pinned', lambda *a: {**proof, 'design': {}, 'members': {}, 'rows': data})
    monkeypatch.setattr(context.importlib, 'import_module', lambda *a: pytest.fail('Editable runner imported'))
    checked = context._load_complete_local('R', tmp_path, 'pp', tmp_path, 'rp')
    monkeypatch.setattr(context, 'approved_runtime', lambda family: (tmp_path, 'runtime'))
    monkeypatch.setattr(context, 'execute_validator', lambda *a: checked)
    loaded = context.load_complete('R', tmp_path, 'pp', tmp_path, 'rp')
    assert costs.summarize('R', data, loaded)['all_requests']['raw_service_responses_observed'] == 754


def test_r5_export_requires_runtime_pin_and_separate_isolated_child(tmp_path, monkeypatch):
    import hashlib
    import json

    entry = tmp_path / 'r5/code/scripts/continue_legal_rank_responses_multilayer.py'
    entry.parent.mkdir(parents=True)
    entry.write_text('''import hashlib,json,os,sys
from pathlib import Path
pin=hashlib.sha256((Path(__file__).parents[2]/'freeze.json').read_bytes()).hexdigest()
print(json.dumps({'manifest':{'runtime_pin':pin},'arguments':sys.argv[1:],
    'isolated':sys.flags.isolated,'no_bytecode':sys.dont_write_bytecode,
    'cuda':os.environ.get('CUDA_VISIBLE_DEVICES')}))
''')
    freeze = entry.parents[2] / 'freeze.json'
    freeze.write_text(json.dumps({'files': {'code/scripts/' + entry.name:
        hashlib.sha256(entry.read_bytes()).hexdigest()}}))
    pin = hashlib.sha256(freeze.read_bytes()).hexdigest()
    original = context.profile
    monkeypatch.setattr(context, 'profile', lambda family: {**original(family), 'module': context.MULTILAYER_MODULE})
    monkeypatch.setattr(context, 'RUNTIME_ROOT', tmp_path)
    monkeypatch.setattr(context, 'APPROVED_RUNTIMES', {'R': ('r5', pin)})
    result = context._export_pinned('R', entry.stem, tmp_path / 'prep', 'pp', tmp_path / 'run', 'rp')
    assert result['isolated'] == 1 and result['no_bytecode'] and result['cuda'] == ''
    assert result['arguments'][-2:] == ['--runtime-pin', pin]
    entry.write_text('raise RuntimeError("Changed child must never execute")')
    with pytest.raises(ValueError, match='member changed'):
        context._export_pinned('R', entry.stem, tmp_path / 'prep', 'pp', tmp_path / 'run', 'rp')
