"""Synthetic isolation receipts; no model, corpus or API is accessed by these tests."""
import copy

import legal_neural_response_review_context as context
import pytest
import summarize_legal_neural_generation_costs as costs
from test_summarize_legal_neural_generation_costs import rows


@pytest.fixture(autouse=True)
def explicit_historical_r4_profile(monkeypatch):
    current = context.profile
    def historical(family):
        contract = current(family)
        return {**contract, 'module': 'continue_legal_rank_responses'} if family == 'R' else contract
    monkeypatch.setattr(context, 'profile', historical)
    monkeypatch.setattr(costs, 'profile', historical)


def validated_matrix():
    data = rows('R')
    for index, row in enumerate(data):
        row.update(run_hash='synthetic-r2-run', origin={'kind': 'r1_observation' if index < 44 else 'continuation_observation'})
        if index >= 44:
            row.update(request_wall_seconds=1.5, observation_retention_wall_seconds=.1)
    data[44].update(origin={'kind': 'unobserved_interruption'}, technical_complete=False,
                    raw_response=None, response=None, cache_state=None, wall_seconds=None,
                    cost_usd=None, request_wall_seconds=None, observation_retention_wall_seconds=None,
                    technical_problems=['interrupted_response_unobserved'])
    jobs = [{k: row[k] for k in ('case_id', 'config_id', 'repetition', 'seed', 'role')} for row in data]
    body = {'family': 'R', 'contract': {**context.profile('R'), 'module': 'continue_legal_rank_responses'},
            'manifest': {'producer': 'synthetic-r2-run'}, 'run_hash': 'synthetic-r2-run',
            'jobs': jobs, 'rows': {(r['case_id'], r['config_id'], r['repetition']): r for r in data},
            'counts': {'planned_outcomes': 756, 'observed_response_rows': 755,
                       'logged_request_intents': 756, 'unobserved_intent_slots': 1}}
    body['continuation_technical_receipts'] = [
        {'key': [r['case_id'], r['config_id'], r['repetition']],
         'row_digest': context.digest(r), 'job_digest': context.digest(j),
         'inspection': [None, [], ['interrupted_response_unobserved'] if i == 44 else []]}
        for i, (r, j) in enumerate(zip(data, jobs, strict=True))]
    body['_continuation_receipt'] = context._ContinuationReceipt(body)
    return data, body


def test_missing_observation_is_not_response_request_or_zero_cost():
    data, proof = validated_matrix()
    result = costs.summarize('R', data, proof)
    total = result['all_requests']
    assert 'physical_requests' not in total
    assert total['planned_outcomes'] == 756 and total['observed_response_rows'] == 755
    assert total['unobserved_intent_slots'] == 1 and total['technical_failures'] == 1
    assert total['measurements']['recorded_generation_wall_seconds']['unknown'] == 1
    assert total['measurements']['recorded_generation_wall_seconds']['sum_measured'] == 1510
    assert total['measurements']['request_wall_seconds']['unknown'] == 45
    assert total['measurements']['request_wall_seconds']['sum_measured'] == 1066.5
    assert result['by_observation_origin']['r1_observation']['observed_response_rows'] == 44
    assert result['by_observation_origin']['continuation_observation']['observed_response_rows'] == 711
    assert result['by_model_residency']['unknown']['planned_outcomes'] == 1
    assert result['by_model_residency']['unknown']['measurements']['request_wall_seconds']['sum_measured'] is None
    assert result['continuation_accounting']['logged_request_intents'] == 756
    assert not result['request_delivery_or_inference_confirmed_by_journal']


@pytest.mark.parametrize('change', ['no_context', 'json_context', 'remove_origin', 'replace_origin',
    'wall_zero', 'cache_assumed', 'invent_raw', 'invent_cost', 'new_job', 'other_run',
    'counts_changed', 'contract_changed', 'observed_row_changed'])
def test_marker_exception_cannot_be_forged_or_transferred(change):
    data, proof = validated_matrix()
    if change == 'no_context':
        proof = None
    elif change == 'json_context':
        proof['_continuation_receipt'] = {'rows': proof['continuation_technical_receipts']}
    elif change == 'remove_origin':
        del data[44]['origin']
    elif change == 'replace_origin':
        data[44]['origin'] = {'kind': 'continuation_observation'}
    elif change == 'wall_zero':
        data[44]['wall_seconds'] = 0
    elif change == 'cache_assumed':
        data[44]['cache_state'] = 'resident'
    elif change == 'invent_raw':
        data[44]['raw_response'] = {'eval_count': 0}
    elif change == 'invent_cost':
        data[44]['cost_usd'] = 0
    elif change == 'new_job':
        proof['jobs'][44]['seed'] = 999
    elif change == 'other_run':
        data[44]['run_hash'] = 'other'
    elif change == 'counts_changed':
        proof['counts']['observed_response_rows'] = 756
    elif change == 'contract_changed':
        proof['contract']['module'] = 'run_legal_rank_responses'
    else:
        data[0]['wall_seconds'] = 3
    with pytest.raises(ValueError):
        costs.summarize('R', data, proof)


def test_unknown_legal_judgment_coexists_with_failed_delivery():
    row = {'technical_problems': ['interrupted_response_unobserved'], 'conclusion_correct': None,
           'material_error': None, 'all_material_claims_supported': None,
           'overall_supported_correct': None, 'required_claims_covered': 0,
           'required_claims_total': 3, 'citations': [], 'material_errors': [], 'deployment_success': False}
    assert context.primary(row) is None
    row['material_error'] = True
    with pytest.raises(ValueError, match='unknown legal'):
        context.primary(row)


def test_isolated_receipts_require_every_row_and_cannot_be_cross_bound():
    _, proof = validated_matrix()
    for defect in ('missing', 'duplicate', 'changed_row', 'changed_job'):
        body = {k: copy.deepcopy(v) for k, v in proof.items() if not k.startswith('_')}
        if defect == 'missing':
            body['continuation_technical_receipts'].pop()
        elif defect == 'duplicate':
            body['continuation_technical_receipts'].append(body['continuation_technical_receipts'][0])
        else:
            body['continuation_technical_receipts'][0]['row_digest' if defect == 'changed_row' else 'job_digest'] = 'forged'
        with pytest.raises(ValueError):
            context._ContinuationReceipt(body)


def test_removing_origin_and_context_cannot_restore_historical_validation():
    data, proof = validated_matrix()
    job, row = proof['jobs'][0], data[0]
    for field, value in {'bundle_hash': 'b', 'prompt_sha256': 'p', 'expected_prompt_tokens': 100,
                         'rank_config': {}, 'rank_pin': 'r', 'pack_pin': 'p'}.items():
        job[field] = value
        row[field] = value
    proof['continuation_technical_receipts'][0].update(row_digest=context.digest(row), job_digest=context.digest(job))
    proof['_continuation_receipt'] = context._ContinuationReceipt(proof)
    assert context.validate_identity(row, job, proof['run_hash'], 'R', proof) == [None, [], []]
    stripped = {k: v for k, v in row.items() if k != 'origin'}
    with pytest.raises(ValueError, match='changed'):
        context.validate_identity(stripped, job, proof['run_hash'], 'R', proof)
    with pytest.raises(ValueError, match='Authenticated continuation context'):
        context.validate_identity(stripped, job, proof['run_hash'], 'R')


def test_removing_all_origins_and_changing_contract_cannot_bypass_cost_receipt():
    data, proof = validated_matrix()
    for row in data:
        del row['origin']
    proof['contract']['module'] = 'run_legal_rank_responses'
    proof.pop('_continuation_receipt')
    data[44].update(wall_seconds=0, cache_state='resident')
    with pytest.raises(ValueError, match='Authenticated continuation context'):
        costs.summarize('R', data, proof)


def test_r2_export_runs_in_clean_interpreter_from_authenticated_runtime(tmp_path, monkeypatch):
    import hashlib
    import json
    entry = tmp_path / 'r2/code/scripts/continue_legal_rank_responses.py'
    entry.parent.mkdir(parents=True)
    entry.write_text('''import hashlib,json,os,sys
from pathlib import Path
root=Path(__file__).parents[2]
pin=hashlib.sha256((root/'freeze.json').read_bytes()).hexdigest()
print(json.dumps({'manifest': {'runtime_pin':pin}, 'cuda':os.environ.get('CUDA_VISIBLE_DEVICES'),
                  'isolated':sys.flags.isolated,'no_bytecode':sys.dont_write_bytecode,'args':sys.argv[1:]}))
''')
    freeze = entry.parents[2] / 'freeze.json'
    freeze.write_text(json.dumps({'files': {'code/scripts/continue_legal_rank_responses.py':
        hashlib.sha256(entry.read_bytes()).hexdigest()}}))
    pin = hashlib.sha256(freeze.read_bytes()).hexdigest()
    monkeypatch.setattr(context, 'RUNTIME_ROOT', tmp_path)
    monkeypatch.setattr(context, 'APPROVED_RUNTIMES', {'R': ('r2', pin)})
    body = context._export_continuation(tmp_path / 'prep', 'pp', tmp_path / 'run', 'rp')
    assert body['isolated'] == 1 and body['no_bytecode'] is True and body['cuda'] == ''
    assert body['args'] == ['export-local', '--preparation', str(tmp_path / 'prep'),
                           '--pin', 'pp', '--replay', str(tmp_path / 'run'), '--replay-pin', 'rp']
    entry.write_text('raise RuntimeError("must never execute modified code")')
    with pytest.raises(ValueError, match='member changed'):
        context._export_continuation(tmp_path / 'prep', 'pp', tmp_path / 'run', 'rp')


def test_unobserved_packet_binding_preserves_absence_instead_of_text_null():
    from legal_e0_baseline_review_context import bind_reviewed_response
    raw = {'raw_response': None, 'response': None, 'status': 'failed', 'complete_generation': False}
    packet = {'response': None, 'raw_response_text': None, 'response_observation_state': 'unobserved_intent',
              'provided_context': '', 'provided_passage_ids': [], 'provided_passages': {},
              'question': 'Q', 'answerability': 'answerable'}
    envelope = {'evidence_rendered': '', 'query': {'question': 'Q'}}
    review = {'provenance': {'answerability': 'answerable'}}
    # The binder has additional independent prose checks; an empty response has no reviewable claims.
    review.update(required_claims_covered=0, citations=[], conclusion_correct=None,
                  material_error=None, all_material_claims_supported=None)
    bind_reviewed_response(review, raw, packet, envelope, {}, unobserved=True)
    packet['raw_response_text'] = 'null'
    with pytest.raises(ValueError, match='differs from reviewed packet'):
        bind_reviewed_response(review, raw, packet, envelope, {}, unobserved=True)


@pytest.mark.parametrize('rejected', sorted(context.REJECTED_RUNTIME_PINS))
def test_rejected_candidate_cannot_be_dispatched_from_live_reader(tmp_path, monkeypatch, rejected):
    monkeypatch.setattr(context, 'APPROVED_RUNTIMES', {'R': ('rejected', rejected)})
    def forbidden(*args):
        raise AssertionError('Must reject the candidate before launching validation')
    monkeypatch.setattr(context, 'execute_validator', forbidden)
    with pytest.raises(ValueError, match='rejected by independent audit'):
        context.load_complete('R', tmp_path, 'p', tmp_path, 'r')
