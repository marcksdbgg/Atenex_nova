import json
from pathlib import Path

import prepare_legal_neural_response_reviews as review
import pytest
from legal_neural_response_review_context import profile
from prepare_legal_corpus import atomic_json, sha256
from run_legal_dev_experiment import GENERATOR


@pytest.fixture(params=['R', 'A'])
def fixture(tmp_path, monkeypatch, request):
    family = request.param
    import legal_neural_response_review_context as validation
    current = validation.profile
    monkeypatch.setattr(validation, 'profile', lambda selected: {**current(selected),
        'module': 'run_legal_rank_responses' if selected == 'R' else 'run_legal_applicability_responses'})
    prep, run, catalog, controls = [tmp_path / n for n in ('prep', 'run', 'catalog', 'controls')]
    for root in (prep, run, catalog):
        atomic_json(root / 'freeze.json', {'fixture': True})
    passage = {'id': 'p', 'text': 'Source text', 'start': 0, 'end': 11,
               'source_sha256': 's', 'extraction_sha256': 'e'}
    case = {'id': 'q', 'question': 'Question', 'fact_date': None, 'answerability': 'answerable',
        'acceptable_answer': 'Reference', 'required_claims': [{'text': 'Claim', 'evidence_unit_ids': ['u']}],
        'forbidden_claims': [], 'alternative_complete_evidence_sets': [['u']], 'abstention_support_sets': [],
        'additional_context_evidence_unit_ids': [], 'declared_evidence_unit_ids': []}
    data = {'cases': [case], 'passages': [passage], 'evidence': [{'id': 'u::0', 'unit_id': 'u', 'quote': 'Source text'}]}
    atomic_json(catalog / 'dataset.json', data)
    envelope = prep / 'bundle.json'
    atomic_json(envelope, {'query': {'id': 'q', 'question': 'Question'},
        'evidence_rendered': '[p] Source text', 'context_rendered': 'Common unknown\n[p] Source text\nModel warning',
        'bundle': {'passages': [{**passage, 'version': {'source_sha256': 's'}, 'extraction_id': 'e'}]}})
    # Historical R1 fixture remains separate from the currently approved R2 producer.
    contract = {**profile(family), 'module': 'run_legal_rank_responses' if family == 'R'
                else 'run_legal_applicability_responses'}
    arms = contract['arms'][:2]
    jobs, rows, members = [], {}, {}
    for arm in arms:
        for rep in range(3):
            job = {'case_id': 'q', 'config_id': arm, 'repetition': rep, 'seed': 418 + rep,
                'bundle_hash': 'b', 'prompt_sha256': 'prompt', 'expected_prompt_tokens': 100,
                'bundle_path': str(envelope), 'bundle_envelope_sha256': sha256(envelope),
                'role': 'tuning_validation', **{key: 'fixture' for key in contract['metadata']}}
            body = {'answer': 'Synthetic response', 'claims': [], 'insufficiency': None}
            raw = {**job, 'run_hash': 'run', 'status': 'ok', 'generator_id': GENERATOR,
                'response': body, 'raw_response': {'response': json.dumps(body), 'done': True,
                'done_reason': 'stop', 'prompt_eval_count': 104}, 'complete_generation': True,
                'technical_complete': True, 'technical_problems': []}
            name = f'responses/{arm}/q-r{rep}.json'
            atomic_json(run / name, raw)
            jobs.append(job)
            rows['q', arm, rep] = raw
            members[name] = sha256(run / name)
    context = {'jobs': jobs, 'contract': {**contract, 'arms': arms}, 'rows': rows,
               'members': members, 'design': {}, 'run_hash': 'run'}
    monkeypatch.setattr(review, 'load_complete', lambda *args: context)
    monkeypatch.setattr(review, 'load_catalog', lambda *args: (data, {'q': case}, {'p': passage}))
    packet = {'rubric': {}, 'rows': [{'review_id': f'c{i}', 'response': {}} for i in range(5)]}
    key = {f'c{i}': {'kind': 'control'} for i in range(5)}
    for name, value in [('packet.json', packet), ('coordinator-key.json', key)]:
        atomic_json(controls / name, value)
    monkeypatch.setattr(review, 'load_controls', lambda *args: (packet, key))
    monkeypatch.setattr(review, 'capture_code', lambda *args: {})
    return [family, prep, 'prep-pin', run, 'run-pin', catalog, controls, tmp_path / 'out', 0, 1], context


def test_full_supplied_context_and_controls_are_masked(fixture):
    args, context = fixture
    result = review.prepare(*args)
    packet = json.loads((args[7] / 'packet.json').read_text())
    assert result['observed'] == 6 and result['controls'] == 5
    observed = [r for r in packet['rows'] if 'question' in r]
    assert len(observed) == 6 and all(r['fact_date'] is None for r in observed)
    expected = '[p] Source text' if args[0] == 'R' else 'Common unknown\n[p] Source text\nModel warning'
    assert all(r['provided_context'] == expected for r in observed)
    assert all(not {'config_id', 'case_id', 'rep', 'rank_config', 'selector_config'} & r.keys() for r in packet['rows'])
    assert len(context['rows']) == 6


def test_truncated_output_is_kept_in_review(fixture):
    args, context = fixture
    key = next(iter(context['rows']))
    raw = context['rows'][key]
    raw['raw_response']['done_reason'] = 'length'
    raw.update(complete_generation=False, technical_complete=False, technical_problems=['generation_not_complete'])
    name = f'responses/{key[1]}/{key[0]}-r{key[2]}.json'
    atomic_json(args[3] / name, raw)
    context['members'][name] = sha256(args[3] / name)
    review.prepare(*args)
    ledger = json.loads((args[7] / 'technical-ledger.json').read_text())
    assert len(ledger) == 6 and sum(not row['technical_complete'] for row in ledger) == 1


def test_changed_evidence_does_not_enter_review(fixture):
    args, context = fixture
    p = Path(context['jobs'][0]['bundle_path'])
    atomic_json(p, {})
    with pytest.raises(ValueError, match='envelope changed'):
        review.prepare(*args)
    assert not args[7].exists()


def test_changed_response_does_not_enter_review(fixture):
    args, context = fixture
    name = next(iter(context['members']))
    atomic_json(args[3] / name, {})
    with pytest.raises(ValueError, match='Physical response changed'):
        review.prepare(*args)
    assert not args[7].exists()


def test_two_unknown_origins_are_absent_content_and_counted_separately(fixture):
    import legal_neural_response_review_context as validation

    args, checked = fixture
    checked.update(profile='R5_multilayer', manifest={}, counts={})
    checked['contract']['module'] = validation.MULTILAYER_MODULE
    values = list(checked['rows'].values())
    for index, raw in enumerate(values):
        marker = index < 2
        kind = ('r5_unobserved_r1_intent' if index == 0 else
                'r5_unobserved_r4_transport' if index == 1 else 'r5_observation')
        raw['origin'] = {'profile': 'R5_multilayer', 'kind': kind, 'measurement_states': {}}
        if marker:
            raw.update(raw_response=None, response=None, technical_complete=False,
                complete_generation=False, technical_problems=[
                    'interrupted_response_unobserved' if index == 0 else 'interrupted_transport_response_unobserved'])
        name = f'responses/{raw["config_id"]}/{raw["case_id"]}-r{raw["repetition"]}.json'
        atomic_json(args[3] / name, raw)
        checked['members'][name] = sha256(args[3] / name)
    checked['multilayer_technical_receipts'] = [
        {'key': list(key), 'profile': 'R5_multilayer', 'origin_digest': validation.digest(raw['origin']),
         'measurement_states': {}, 'row_digest': validation.digest(raw), 'job_digest': validation.digest(job),
         'inspection': [raw['response'], [], raw['technical_problems']]}
        for (key, raw), job in zip(checked['rows'].items(), checked['jobs'], strict=True)]
    checked['_multilayer_receipt'] = validation._MultilayerReceipt(checked)
    if args[0] == 'A':
        with pytest.raises(ValueError, match='restricted to R'):
            review.prepare(*args)
        return
    result = review.prepare(*args)
    assert result['outcome_slots'] == 6 and result['observed'] == 4
    manifest = json.loads((args[7] / 'preparation-manifest.json').read_text())
    assert manifest['unobserved_intent_slots'] == 2 and manifest['observed'] == 4
    packet = json.loads((args[7] / 'packet.json').read_text())['rows']
    unknown = [r for r in packet if r.get('response_observation_state') == 'unobserved_intent']
    assert len(unknown) == 2 and all(r['response'] is None and r['raw_response_text'] is None for r in unknown)
