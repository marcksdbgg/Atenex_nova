import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aggregate_legal_neural_response_reviews as module
from baseline_review_fixture_receipts import bind_fixture
from legal_experiment_core import digest
from legal_neural_response_review_context import profile
from prepare_legal_corpus import atomic_json, sha256
from run_legal_dev_experiment import GENERATOR

ARMS = tuple(profile('R')['arms'])
from run_legal_additional_generation import inspect_generation_row


@pytest.fixture
def inputs(tmp_path, monkeypatch, request):
    family = getattr(request, 'param', 'R')
    import legal_neural_response_review_context as validation
    current = validation.profile
    monkeypatch.setattr(validation, 'profile', lambda selected: {**current(selected),
        'module': 'run_legal_rank_responses' if selected == 'R' else 'run_legal_applicability_responses'})
    arms = tuple(profile(family)['arms'])
    prep, catalog, run = (tmp_path / n for n in ('prep', 'catalog', 'run'))
    options = {'num_ctx': 8192, 'num_predict': 768, 'temperature': .2}
    prepared = {'configurations': list(arms), 'options': options, 'generation_id': 'g', 'snapshot_id': 's'}
    atomic_json(prep / 'manifest.json', prepared)
    atomic_json(catalog / 'reference.json', {})
    atomic_json(catalog / 'dataset.json', {'cases': [{'id': 'q', 'answerability': 'answerable', 'required_claims': ['c']}],
        'generation_id': 'g', 'evidence_snapshot_id': 's', 'snapshot_id': 's', 'reference_path': str(catalog / 'reference.json'),
        'reference_sha256': sha256(catalog / 'reference.json'), 'evidence': [], 'sources': [], 'passages': []})
    atomic_json(catalog / 'freeze.json', {'files': {'dataset.json': sha256(catalog / 'dataset.json')}, 'source_copies': {}})
    catalog_pin = sha256(catalog / 'freeze.json')
    atomic_json(prep / 'source-catalog.json', {**json.loads((catalog / 'dataset.json').read_text()), 'parent_catalog_sha256': sha256(catalog / 'dataset.json')})
    manifest = {'preparation_pin': 'pin', 'preparation_manifest_sha256': sha256(prep / 'manifest.json'),
                'preparation_root': str(prep), 'configurations': list(arms), 'options': options,
                'generator': 'g', 'generator_digest': 'digest', 'expected_jobs': 12, 'think': False, 'format': 'json', 'code': {}}
    atomic_json(run / 'manifest.json', manifest)
    batch = run / 'blind-review-batch-01'
    atomic_json(batch / 'coordinator-decisions-v1.json', {})
    jobs, rows = [], []
    atomic_json(prep / 'bundle.json', {'bundle': {'passages': []}, 'query': {'id': 'q', 'question': 'Q'}, 'evidence_rendered': '', 'context_rendered': 'Ámbito desconocido. Advertencia del modelo.' if family == 'A' else ''})
    for arm in arms:
        for rep in range(3):
            job = {'case_id': 'q', 'config_id': arm, 'repetition': rep, 'seed': 418+rep,
                   'bundle_hash': 'b', 'prompt_sha256': 'p', 'expected_prompt_tokens': 100,
                   'bundle_path': str(prep / 'bundle.json'), 'bundle_envelope_sha256': sha256(prep / 'bundle.json'), 'rank_config': {'arm': arm}, 'rank_pin': 'rank', 'pack_pin': 'pack', 'role': 'tuning_validation'}
            if family == 'A':
                job['selector_config'] = job.pop('rank_config')
                job['selector_pin'] = job.pop('rank_pin')
            jobs.append(job)
            # One technical failure remains evaluable and must not become deployment success.
            bad = arm == arms[0] and rep == 0
            body = {'answer': 'r', 'claims': [], 'insufficiency': None}
            raw = {**job, 'run_hash': digest(manifest), 'status': 'ok', 'generator_id': GENERATOR, 'response': body,
                   'raw_response': {'response': json.dumps(body), 'done': True,
                                    'done_reason': 'length' if bad else 'stop', 'prompt_eval_count': 104},
                   'complete_generation': not bad}
            problems = inspect_generation_row(raw)[2]
            raw.update(technical_complete=not problems, technical_problems=problems)
            response = run / f'responses/{arm}/q-r{rep}.json'
            atomic_json(response, raw)
            rows.append({'review_id': f'{arm}-r{rep}', 'provenance': {'kind': 'observed', 'case_id': 'q', 'config_id': arm, 'rep': rep, 'path': str(response),
                                        'sha256': sha256(response), 'answerability': 'answerable', 'response_family': family, 'job_metadata': {k: job[k] for k in profile(family)['metadata']}},
                'conclusion_correct': True, 'material_error': False, 'all_material_claims_supported': True,
                'citations': [], 'required_claims_covered': 1, 'required_claims_total': 1, 'overall_supported_correct': True,
                'technical_complete': not problems, 'technical_problems': problems,
                'deployment_success': not problems, 'strict_resolver_sensitivity_primary': True})
    controls = []
    for i in range(5):
        controls.append({'review_id': f'control-{i}', 'provenance': {'kind': 'control',
                         'fault': None, 'expect_primary': True, 'expect_material_error': False},
                         'conclusion_correct': True, 'material_error': False,
                         'all_material_claims_supported': True, 'required_claims_covered': 1,
                         'required_claims_total': 1, 'citations': [], 'overall_supported_correct': True,
                         'strict_resolver_sensitivity_primary': True})
    atomic_json(batch / 'packet.json', {'rows': [{'review_id': r['review_id'], 'required_claims': ['c'],
        'response': {'claims': []}, 'provided_passage_ids': [], 'cited_passages': {}} for r in rows + controls]})
    atomic_json(batch / 'coordinator-key.json', {r['review_id']: r['provenance'] for r in rows + controls})
    atomic_json(batch / 'adjudication-v1.json', {'response_family': family, 'expected_inputs': {
        'coordinator-key.json': sha256(batch / 'coordinator-key.json'),
        'packet.json': sha256(batch / 'packet.json')},
        'decisions_sha256': sha256(batch / 'coordinator-decisions-v1.json'),
        'controls': controls, 'control_checks': [{'review_id': r['review_id'], 'fault': None, 'pass': True}
                                               for r in controls], 'observed_outputs': rows})
    binding = json.loads((prep / 'bundle.json').read_text())
    if family == 'A':
        binding['evidence_rendered'] = binding['context_rendered']
    bind_fixture(batch, binding, json.loads((catalog / 'dataset.json').read_text()))
    freeze_batch(batch)
    members = {f"responses/{j['config_id']}/q-r{j['repetition']}.json":
               sha256(run / f"responses/{j['config_id']}/q-r{j['repetition']}.json") for j in jobs}
    def context(*_):
        return {'contract': {**profile(family), 'module': 'run_legal_rank_responses'
                if family == 'R' else 'run_legal_applicability_responses'}, 'design': prepared, 'jobs': jobs,
                'run_hash': digest(manifest), 'members': members,
                'rows': {(j['case_id'], j['config_id'], j['repetition']):
                    json.loads((run / f"responses/{j['config_id']}/q-r{j['repetition']}.json").read_text()) for j in jobs}}
    monkeypatch.setattr(module, 'load_complete', context)
    dataset = json.loads((catalog / 'dataset.json').read_text())
    monkeypatch.setattr(module, 'load_catalog', lambda *_: (dataset, {'q': dataset['cases'][0]}, {}))
    return prep, catalog, catalog_pin, run, batch


def execute(inputs, target):
    prep, catalog, _pin, run, _ = inputs
    module.aggregate(json.loads((inputs[-1] / 'adjudication-v1.json').read_text())['response_family'], prep, 'pin', run, 'run-pin', catalog, run, target)


def test_all_seven_endpoints_and_failure_retained_without_invented_ci(inputs, tmp_path):
    target = tmp_path / 'summary.json'
    execute(inputs, target)
    body = json.loads(target.read_text())
    assert body['outputs'] == 21 and len(body['metrics_by_answerability']) == 7
    row = body['metrics_by_answerability'][ARMS[0]]['answerable']
    assert row['outcomes']['deployment_success']['true'] == 2
    assert row['outcomes']['overall_supported_correct']['true'] == 3
    for comparison in body['paired']['comparisons'].values():
        assert comparison['answerable']['confidence_interval'] is None
        assert comparison['answerable']['status'] == 'descriptive_only'


@pytest.mark.parametrize('defect', ['missing', 'duplicate', 'seed', 'primary', 'deployment', 'label'])
def test_corrupt_factorial_identity_or_outcomes_rejected(inputs, tmp_path, defect):
    path = inputs[-1] / 'adjudication-v1.json'
    d = json.loads(path.read_text())
    row = d['observed_outputs'][0]
    if defect == 'missing':
        d['observed_outputs'].pop()
    elif defect == 'duplicate':
        d['observed_outputs'].append(row)
    elif defect == 'seed':
        p = Path(row['provenance']['path'])
        raw = json.loads(p.read_text()); raw['seed'] = 123
        atomic_json(p, raw); row['provenance']['sha256'] = sha256(p)
    elif defect == 'primary':
        row['overall_supported_correct'] = False
    elif defect == 'deployment':
        row['deployment_success'] = True
    else:
        row['provenance']['answerability'] = 'insufficient'
    atomic_json(path, d)
    freeze_batch(inputs[-1])
    with pytest.raises(ValueError):
        execute(inputs, tmp_path / 'summary.json')
    assert not (tmp_path / 'summary.json').exists()


def test_unknown_judgments_not_imputed_or_removed(inputs, tmp_path):
    path = inputs[-1] / 'adjudication-v1.json'
    d = json.loads(path.read_text()); row = d['observed_outputs'][1]
    row.update(material_error=None, overall_supported_correct=None, deployment_success=None, strict_resolver_sensitivity_primary=False)
    atomic_json(path, d)
    freeze_batch(inputs[-1])
    target = tmp_path / 'summary.json'; execute(inputs, target)
    body = json.loads(target.read_text())
    assert body['outputs'] == 21
    pair = next(iter(body['paired']['comparisons'].values()))['answerable']
    assert pair['status'] == 'not_computed' and pair['mean_paired_delta'] is None


def freeze_batch(batch):
    atomic_json(batch / 'freeze-adjudication-v1.json', {'files': {n: sha256(batch / n)
        for n in ('adjudication-v1.json', 'coordinator-decisions-v1.json')}})


def test_changed_frozen_result_is_rejected(inputs, tmp_path):
    path = inputs[-1] / 'adjudication-v1.json'
    data = json.loads(path.read_text()); data['observed_outputs'][0]['material_error'] = True
    atomic_json(path, data)
    with pytest.raises(ValueError, match='Frozen adjudication artifact changed'):
        execute(inputs, tmp_path / 'summary.json')


@pytest.mark.parametrize('defect', ['coverage', 'bool_coverage', 'sensitivity'])
def test_resealed_inconsistent_coverage_and_sensitivity_rejected(inputs, tmp_path, defect):
    path = inputs[-1] / 'adjudication-v1.json'
    data = json.loads(path.read_text()); row = data['observed_outputs'][1]
    if defect == 'sensitivity':
        row['strict_resolver_sensitivity_primary'] = False
    else:
        row['required_claims_covered'] = 999 if defect == 'coverage' else True
        row['overall_supported_correct'] = row['required_claims_covered'] == 1
        row['deployment_success'] = row['overall_supported_correct']
        row['strict_resolver_sensitivity_primary'] = row['overall_supported_correct']
    atomic_json(path, data); freeze_batch(inputs[-1])
    with pytest.raises(ValueError):
        execute(inputs, tmp_path / 'summary.json')
    assert not (tmp_path / 'summary.json').exists()


@pytest.mark.parametrize('defect', ['missing_control', 'duplicate_control', 'phantom_control',
                                   'integer_pass', 'duplicate_review', 'bool_rep', 'row_bool_key_int', 'zero_control_denominator',
                                   'full_without_semantics', 'invented_semantics', 'partial_without_semantics'])
def test_resealed_review_control_and_semantic_inconsistencies_rejected(inputs, tmp_path, defect):
    batch = inputs[-1]
    path = batch / 'adjudication-v1.json'
    data = json.loads(path.read_text())
    row = data['observed_outputs'][1]
    if defect == 'missing_control':
        data['control_checks'].pop()
    elif defect == 'duplicate_control':
        data['control_checks'][1] = data['control_checks'][0]
    elif defect == 'phantom_control':
        data['control_checks'][0]['review_id'] = 'phantom'
    elif defect == 'integer_pass':
        data['control_checks'][0]['pass'] = 1
    elif defect == 'zero_control_denominator':
        data['controls'][0].update(required_claims_covered=0, required_claims_total=0)
    elif defect == 'duplicate_review':
        row['review_id'] = data['observed_outputs'][0]['review_id']
    elif defect in ('bool_rep', 'row_bool_key_int'):
        row = data['observed_outputs'][0]
        key = row['provenance']
        raw_path = Path(key['path'])
        false_path = raw_path.with_name('q-rFalse.json')
        false_path.write_bytes(raw_path.read_bytes())
        key.update(rep=False, path=str(false_path), sha256=sha256(false_path))
        keys_path = batch / 'coordinator-key.json'
        keys = json.loads(keys_path.read_text())
        keys[row['review_id']] = {**key, 'rep': 0} if defect == 'row_bool_key_int' else key
        atomic_json(keys_path, keys)
        data['expected_inputs']['coordinator-key.json'] = sha256(keys_path)
    else:
        row['citations'] = [{'anchor_status': 'exact', 'strict_resolver_anchor_status': 'exact',
                            'support': 'partial' if defect == 'partial_without_semantics' else 'full',
                            'passage_semantic_support': 'invented' if defect == 'invented_semantics' else 'none'}]
    atomic_json(path, data)
    freeze_batch(batch)
    with pytest.raises(ValueError):
        execute(inputs, tmp_path / 'summary.json')
    assert not (tmp_path / 'summary.json').exists()


def reseal_inputs(batch, update_audits=False):
    path = batch / 'adjudication-v1.json'
    data = json.loads(path.read_text())
    if update_audits:
        for name in data['expected_inputs']:
            if name.startswith(('coordinator-audit-', 'coordinates-')):
                audit = json.loads((batch / name).read_text())
                audit['packet_sha256'] = sha256(batch / 'packet.json')
                atomic_json(batch / name, audit)
    data['expected_inputs'] = {n: sha256(batch / n) for n in data['expected_inputs']}
    decisions_path = batch / 'coordinator-decisions-v1.json'
    decisions = json.loads(decisions_path.read_text())
    decisions['expected_inputs'] = data['expected_inputs']
    atomic_json(decisions_path, decisions)
    data['decisions_sha256'] = sha256(decisions_path)
    atomic_json(path, data)
    freeze_batch(batch)


@pytest.mark.parametrize('defect', ['raw_answer', 'packet_answer', 'raw_and_packet_stale_audit',
                                    'packet_context', 'decision_pins', 'reviewer_hash', 'raw_and_packet_fresh_audits'])
def test_resealed_unreviewed_prose_context_or_audit_cannot_receive_success(inputs, tmp_path, defect):
    batch = inputs[-1]
    adjud_path = batch / 'adjudication-v1.json'
    adjud = json.loads(adjud_path.read_text())
    row = adjud['observed_outputs'][1]
    rid = row['review_id']
    packet_path = batch / 'packet.json'
    packet = json.loads(packet_path.read_text())
    source = next(r for r in packet['rows'] if r['review_id'] == rid)
    if defect in ('raw_answer', 'raw_and_packet_stale_audit', 'raw_and_packet_fresh_audits'):
        raw_path = Path(row['provenance']['path'])
        raw = json.loads(raw_path.read_text())
        raw['response']['answer'] = 'Never reviewed prose'
        raw['raw_response']['response'] = json.dumps(raw['response'])
        atomic_json(raw_path, raw)
        row['provenance']['sha256'] = sha256(raw_path)
        key_path = batch / 'coordinator-key.json'
        keys = json.loads(key_path.read_text()); keys[rid]['sha256'] = sha256(raw_path)
        atomic_json(key_path, keys); atomic_json(adjud_path, adjud)
        if defect in ('raw_and_packet_stale_audit', 'raw_and_packet_fresh_audits'):
            source.update(response=raw['response'], raw_response_text=raw['raw_response']['response'])
    elif defect == 'packet_answer':
        source['response']['answer'] = 'Never generated prose'
    elif defect == 'packet_context':
        source['provided_context'] = 'A different context'
    elif defect == 'reviewer_hash':
        p = batch / 'reviewer-a/annotations.json'
        atomic_json(p, {'annotations': ['changed']})
    atomic_json(packet_path, packet)
    reseal_inputs(batch, update_audits=defect not in ('raw_and_packet_stale_audit', 'reviewer_hash'))
    if defect == 'decision_pins':
        p = batch / 'coordinator-decisions-v1.json'
        decisions = json.loads(p.read_text()); decisions['expected_inputs']['packet.json'] = 'wrong'
        atomic_json(p, decisions)
        adjud = json.loads(adjud_path.read_text()); adjud['decisions_sha256'] = sha256(p)
        atomic_json(adjud_path, adjud); freeze_batch(batch)
    with pytest.raises(ValueError):
        execute(inputs, tmp_path / 'forged.json')
    assert not (tmp_path / 'forged.json').exists()


@pytest.mark.parametrize('malformed', [False, True])
def test_readable_raw_citations_remain_reviewable_after_schema_failure(inputs, tmp_path, malformed):
    prep, catalog, _, _run, batch = inputs
    path = batch / 'adjudication-v1.json'
    adjudicated = json.loads(path.read_text()); row = adjudicated['observed_outputs'][1]
    response_path = Path(row['provenance']['path']); raw = json.loads(response_path.read_text())
    body = {'answer': 42 if malformed else 'Readable answer', 'claims': [
        {'text': 'Unsupported claim', 'citations': [{'passage_id': 'absent', 'quote': 'quote'}]}], 'insufficiency': None}
    raw.update(status='failed' if malformed else 'ok', response=None if malformed else body)
    raw['raw_response'].update(response=json.dumps(body), done_reason='stop'); raw['complete_generation'] = True
    problems = inspect_generation_row(raw)[2]
    raw.update(technical_complete=not problems, technical_problems=problems); atomic_json(response_path, raw)
    row['provenance']['sha256'] = sha256(response_path)
    row.update(conclusion_correct=None, material_error=None, all_material_claims_supported=False,
               required_claims_covered=0, overall_supported_correct=False, technical_complete=not problems,
               technical_problems=problems, deployment_success=False, strict_resolver_sensitivity_primary=False,
               citations=[{'claim_text': 'Unsupported claim', 'passage_id': 'absent', 'quote': 'quote',
                           'anchor_status': 'invalid', 'strict_resolver_anchor_status': 'invalid',
                           'support': 'none', 'passage_semantic_support': 'none', 'reason': 'Synthetic absent passage'}])
    key_path = batch / 'coordinator-key.json'; keys = json.loads(key_path.read_text())
    keys[row['review_id']] = row['provenance']; atomic_json(key_path, keys); atomic_json(path, adjudicated)
    bind_fixture(batch, json.loads((prep / 'bundle.json').read_text()), json.loads((catalog / 'dataset.json').read_text()))
    freeze_batch(batch)
    context = module.load_complete()
    context['members'][f"responses/{ARMS[0]}/q-r1.json"] = sha256(response_path)
    target = tmp_path / 'summary.json'; execute(inputs, target)
    summary = json.loads(target.read_text())
    assert summary['outputs'] == 21
    assert summary['metrics_by_answerability'][ARMS[0]]['answerable']['outcomes']['deployment_success']['true'] == 1


@pytest.mark.parametrize('inputs', ['A'], indirect=True)
def test_A_shares_one_physical_control_for_primary_and_secondary(inputs, tmp_path):
    target = tmp_path / 'a-summary.json'
    execute(inputs, target)
    body = json.loads(target.read_text())
    assert body['outputs'] == 15
    assert len(body['metrics_by_answerability']) == 5
    assert body['paired']['A_OFF_reused_as_secondary_control'] is True
    assert len(body['paired']['per_question']) == 1
    assert body['paired']['per_question'][0]['model_or_condition_mean_exact']['A-OFF'] == '2/3'


def paired_rows(family):
    cases = {'q': {'answerability': 'answerable'}, 's': {'answerability': 'insufficient'}}
    return cases, {(cid, arm, rep): {'deployment_success': False}
                   for cid in cases for arm in profile(family)['arms'] for rep in range(3)}


def test_repetitions_then_all_training_seeds_averaged_with_exact_fractions():
    cases, rows = paired_rows('R')
    rows['q', 'BGE-FT-s418-e8', 0]['deployment_success'] = True
    for rep in range(3):
        rows['q', 'BGE-FT-s419-e8', rep]['deployment_success'] = True
    result = module.paired_summary(rows, cases, 'R')
    assert result['per_question'][0]['model_or_condition_mean_exact']['BGE-FT'] == '4/9'
    pair = result['comparisons']['BGE-FT-minus-LAYA-ZS']['answerable']
    assert pair['questions'] == 1 and pair['mean_paired_delta_exact'] == '4/9'
    assert pair['confidence_interval'] is None


@pytest.mark.parametrize('family', ['R', 'A'])
def test_unknown_replication_propagates_without_dropping_the_question(family):
    cases, rows = paired_rows(family)
    arm = profile(family)['arms'][0]
    rows['q', arm, 2]['deployment_success'] = None
    result = module.paired_summary(rows, cases, family)
    comparison = next(iter(result['comparisons'].values()))['answerable']
    assert comparison['questions'] == comparison['unknown_questions'] == 1
    assert comparison['mean_paired_delta'] is None


@pytest.mark.parametrize('defect', ['missing', 'unexpected', 'integer_outcome'])
def test_pairing_rejects_partial_or_non_boolean_results(defect):
    cases, rows = paired_rows('R')
    key = next(iter(rows))
    if defect == 'missing':
        rows.pop(key)
    elif defect == 'unexpected':
        rows['foreign', key[1], key[2]] = rows[key]
    else:
        rows[key]['deployment_success'] = 1
    with pytest.raises(ValueError):
        module.paired_summary(rows, cases, 'R')
