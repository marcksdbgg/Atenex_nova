import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import prepare_legal_e0_baseline_reviews as review
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_e0_baseline_generation import ARMS


@pytest.fixture
def fixture(tmp_path, monkeypatch, request):
    arms = getattr(request, 'param', ARMS)
    prep, run, catalog, controls = [tmp_path / n for n in ('prep', 'run', 'catalog', 'controls')]
    options = {"num_ctx": 8192, "num_predict": 768, "temperature": .2}
    atomic_json(prep / 'manifest.json', {'fixture': True})
    atomic_json(prep / 'freeze.json', {'files': {}})
    prep_pin = sha256(prep / 'freeze.json')
    manifest = {'configurations': list(arms), 'preparation_root': str(prep), 'preparation_freeze_sha256': prep_pin,
                'preparation_manifest_sha256': sha256(prep / 'manifest.json'), 'options': options}
    atomic_json(run / 'manifest.json', manifest)
    reference = tmp_path / 'reference.json'
    atomic_json(reference, {'fixture': True})
    passage = {'id': 'p', 'text': 'Source text', 'start': 0, 'end': 11,
               'source_sha256': 's', 'extraction_sha256': 'e'}
    case = {'id': 'q', 'question': 'Question', 'fact_date': None, 'answerability': 'answerable',
            'acceptable_answer': 'Reference', 'required_claims': [{'text': 'Claim', 'evidence_unit_ids': ['u']}],
            'forbidden_claims': [], 'alternative_complete_evidence_sets': [['u']], 'abstention_support_sets': [],
            'additional_context_evidence_unit_ids': [], 'declared_evidence_unit_ids': []}
    atomic_json(catalog / 'dataset.json', {'reference_path': str(reference), 'reference_sha256': sha256(reference),
        'inventory_generation': 'g', 'inventory_snapshot': 's', 'cases': [case], 'passages': [passage],
        'evidence': [{'id': 'u::span-0', 'unit_id': 'u', 'quote': 'Source text'}]})
    atomic_json(catalog / 'freeze.json', {'files': {'dataset.json': sha256(catalog / 'dataset.json')}, 'source_copies': {}})
    catalog_pin = sha256(catalog / 'freeze.json')
    envelope = prep / 'bundle.json'
    atomic_json(envelope, {'query': {'id': 'q', 'question': 'Question'}, 'evidence_rendered': '[p] Source text',
                          'bundle': {'passages': [{**passage, 'version': {'source_sha256': 's'}, 'extraction_id': 'e'}]}})
    jobs = []
    body = {'answer': 'Fixture response', 'claims': [], 'insufficiency': None}
    for arm in arms:
        for rep in range(3):
            job = {'case_id': 'q', 'config_id': arm, 'repetition': rep, 'seed': 418+rep, 'bundle_hash': 'b',
                   'prompt_sha256': 'prompt', 'expected_prompt_tokens': 100, 'bundle_path': str(envelope)}
            jobs.append(job)
            atomic_json(run / 'responses' / arm / f'q-r{rep}.json', {**job, 'run_hash': digest(manifest),
                'status': 'ok', 'response': body, 'raw_response': {'response': json.dumps(body),
                'done': True, 'done_reason': 'stop', 'prompt_eval_count': 104},
                'complete_generation': True, 'technical_complete': True, 'technical_problems': []})
    monkeypatch.setattr(review, 'load_jobs', lambda *a: ({'configurations': list(arms),
        'generation_id': 'g', 'snapshot_id': 's', 'options': options}, jobs))
    atomic_json(controls / 'packet.json', {'rubric': {}, 'rows': [{'review_id': f'c{i}', 'response': body} for i in range(5)]})
    atomic_json(controls / 'coordinator-key.json', {f'c{i}': {'kind': 'control'} for i in range(5)})
    return prep, prep_pin, run, catalog, catalog_pin, controls, tmp_path / 'out', 0, 1


def test_all_nine_jobs_and_controls_are_blinded_with_full_context(fixture):
    review.prepare(*fixture)
    out = fixture[6]
    packet = json.loads((out / 'packet.json').read_text())
    assert len(packet['rows']) == 14
    observed = [r for r in packet['rows'] if 'question' in r]
    assert len(observed) == 9
    assert all(r['provided_context'] == '[p] Source text' for r in observed)
    assert all('config_id' not in r and 'case_id' not in r and 'rep' not in r for r in packet['rows'])


@pytest.mark.parametrize('fixture', [('E0-HYBRID-BGE',)], indirect=True)
def test_strong_profile_three_outputs_and_five_controls(fixture):
    review.prepare(*fixture)
    packet = json.loads((fixture[6] / 'packet.json').read_text())
    assert len(packet['rows']) == 8
    assert len(json.loads((fixture[6] / 'technical-ledger.json').read_text())) == 3


def test_missing_job_never_silently_removed(fixture):
    (fixture[2] / 'responses/E0-BM25/q-r0.json').unlink()
    with pytest.raises(FileNotFoundError):
        review.prepare(*fixture)
    assert not fixture[6].exists()


def test_truncated_job_stays_in_review(fixture):
    path = fixture[2] / 'responses/E0-BM25/q-r0.json'
    row = json.loads(path.read_text())
    row['raw_response']['done_reason'] = 'length'
    row.update(complete_generation=False, technical_complete=False, technical_problems=['generation_not_complete'])
    atomic_json(path, row)
    review.prepare(*fixture)
    ledger = json.loads((fixture[6] / 'technical-ledger.json').read_text())
    assert len(ledger) == 9
    assert sum(not x['technical_complete'] for x in ledger) == 1


def test_question_mismatch_rejected(fixture):
    path = fixture[0] / 'bundle.json'
    row = json.loads(path.read_text())
    row['query']['question'] = 'Other'
    atomic_json(path, row)
    with pytest.raises(ValueError, match='Reference question'):
        review.prepare(*fixture)


def test_review_text_cannot_differ_from_supplied_evidence(fixture):
    path = fixture[0] / 'bundle.json'
    row = json.loads(path.read_text())
    row['bundle']['passages'][0]['text'] = 'Changed'
    atomic_json(path, row)
    with pytest.raises(ValueError, match='Review passage differs'):
        review.prepare(*fixture)


def test_duplicate_reference_case_cannot_be_silently_collapsed(fixture):
    args = list(fixture)
    path = args[3] / 'dataset.json'
    data = json.loads(path.read_text())
    data['cases'].append(data['cases'][0])
    atomic_json(path, data)
    freeze = args[3] / 'freeze.json'
    data = json.loads(freeze.read_text())
    data['files']['dataset.json'] = sha256(path)
    atomic_json(freeze, data)
    args[4] = sha256(freeze)
    with pytest.raises(ValueError, match='Reference questions'):
        review.prepare(*args)
    assert not args[6].exists()
