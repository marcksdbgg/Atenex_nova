import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import prepare_legal_e0_response_review as preparer
import render_legal_e0_report as renderer
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256
from test_legal_e0_response_review import fixture  # noqa: F401


@pytest.fixture
def render_inputs(fixture, monkeypatch):  # noqa: F811
    prep, pin, run, catalog, _, _, _, _, _ = fixture
    original_loader = preparer.load_jobs
    monkeypatch.setattr(renderer, 'load_jobs', original_loader)
    snapshot_id = 's-' + catalog.parent.name
    original = catalog.parents[1] / 'snapshots' / snapshot_id / 'inputs/original.pdf'
    original.parent.mkdir(parents=True)
    original.write_bytes(b'source fixture')
    manifest = json.loads((run / 'manifest.json').read_text())
    manifest['configurations'] = list(renderer.ARMS)
    atomic_json(run / 'manifest.json', manifest)
    dataset = json.loads((catalog / 'dataset.json').read_text())
    dataset.update(snapshot_id=snapshot_id, sources=[{'source_path': 'original.pdf', 'source_sha256': sha256(original)}])
    dataset['passages'][0].update(source_sha256=sha256(original), physical_pdf_page_start=1, document_id='D')
    atomic_json(catalog / 'dataset.json', dataset)
    atomic_json(catalog / 'freeze.json', {'files': {'dataset.json': sha256(catalog / 'dataset.json')}})
    envelope = json.loads((prep / 'bundle.json').read_text())
    envelope['bundle']['used_tokens'] = 3
    envelope['bundle']['passages'][0]['version']['source_sha256'] = sha256(original)
    atomic_json(prep / 'bundle.json', envelope)
    for p in run.glob('responses/*/*.json'):
        raw = json.loads(p.read_text()); raw['run_hash'] = digest(manifest)
        atomic_json(p, raw)
    return prep, pin, catalog, sha256(catalog / 'freeze.json'), run


def payload(path):
    return json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', path.read_text(), re.DOTALL).group(1))


def test_full_supplied_context_raw_and_five_arms_preserved(render_inputs, tmp_path):
    out = tmp_path / 'capture.html'
    renderer.render(*render_inputs, out)
    d = payload(out)
    assert d['response_count'] == d['expected_response_count'] == 15
    assert d['reviewed_count'] == 0 and not d['manifest']['development_response_review_complete']
    assert len(d['configurations']) == 5
    for row in d['responses']:
        raw = json.loads((render_inputs[-1] / 'responses' / row['config_id'] / f"q-r{row['repetition']}.json").read_text())
        assert row['raw_response_text'] == raw['raw_response']['response']
        assert row['provided_context'] == '[p] Source text'
    assert 'Contexto completo entregado' in out.read_text()


@pytest.mark.parametrize('defect', ['duplicate', 'wrong_seed', 'source_changed'])
def test_changed_job_or_original_cannot_publish_capture(render_inputs, tmp_path, defect):
    run = render_inputs[-1]
    p = run / 'responses/E0-CURRENT/q-r0.json'
    if defect == 'duplicate':
        (p.parent / 'duplicate.json').write_bytes(p.read_bytes())
    elif defect == 'wrong_seed':
        raw = json.loads(p.read_text()); raw['seed'] = 999
        atomic_json(p, raw)
    else:
        catalog = render_inputs[2]
        snapshot_id = json.loads((catalog / 'dataset.json').read_text())['snapshot_id']
        (catalog.parents[1] / 'snapshots' / snapshot_id / 'inputs/original.pdf').write_bytes(b'changed')
    out = tmp_path / 'capture.html'
    with pytest.raises(ValueError):
        renderer.render(*render_inputs, out)
    assert not out.exists()


def test_missing_output_visible_without_false_complete_claim(render_inputs, tmp_path):
    (render_inputs[-1] / 'responses/E0-CURRENT/q-r0.json').unlink()
    out = tmp_path / 'capture.html'
    renderer.render(*render_inputs, out)
    d = payload(out)
    assert d['response_count'] == 14
    assert d['manifest']['missing_response_keys'] == [['q', 'E0-CURRENT', 0]]
    assert not d['manifest']['development_response_review_complete']


def test_failure_not_repaired_or_removed(render_inputs, tmp_path):
    p = render_inputs[-1] / 'responses/E0-CURRENT/q-r0.json'
    raw = json.loads(p.read_text()); raw['raw_response']['done_reason'] = 'length'
    raw.update(complete_generation=False, technical_complete=False, technical_problems=['generation_not_complete'])
    atomic_json(p, raw)
    out = tmp_path / 'capture.html'; renderer.render(*render_inputs, out)
    d = payload(out)
    assert len(d['responses']) == 15
    assert sum(bool(r['technical_problems']) for r in d['responses']) == 1


@pytest.fixture
def reviewed_inputs(render_inputs):
    run = render_inputs[-1]
    batch = run / 'blind-review-batch-01'
    atomic_json(batch / 'coordinator-decisions-v1.json', {})
    path = run / 'responses/E0-CURRENT/q-r0.json'
    row = {'provenance': {'case_id': 'q', 'config_id': 'E0-CURRENT', 'rep': 0,
            'answerability': 'answerable', 'path': str(path), 'sha256': sha256(path)},
        'required_claims_covered': 1, 'required_claims_total': 1, 'conclusion_correct': True,
        'material_error': None, 'all_material_claims_supported': True, 'overall_supported_correct': None,
        'strict_resolver_sensitivity_primary': False, 'citations': [], 'technical_complete': True,
        'technical_problems': [], 'deployment_success': None, 'reason': 'Unresolved fixture'}
    atomic_json(batch / 'adjudication-v1.json', {'expected_inputs': {},
        'decisions_sha256': sha256(batch / 'coordinator-decisions-v1.json'), 'observed_outputs': [row]})
    atomic_json(batch / 'freeze-adjudication-v1.json', {'files': {n: sha256(batch / n)
        for n in ('adjudication-v1.json', 'coordinator-decisions-v1.json')}})
    return render_inputs


def test_reviewed_unknown_kept_separate_from_unreviewed(reviewed_inputs, tmp_path):
    out = tmp_path / 'capture.html'; renderer.render(*reviewed_inputs, out)
    d = payload(out)
    assert d['reviewed_count'] == 1
    row = next(r for r in d['responses'] if r['review'])
    assert row['review']['overall_supported_correct'] is None
    assert 'Juicio semántico sin resolver' in out.read_text()


def test_review_changed_after_freeze_cannot_publish(reviewed_inputs, tmp_path):
    path = reviewed_inputs[-1] / 'blind-review-batch-01/adjudication-v1.json'
    data = json.loads(path.read_text()); data['observed_outputs'][0]['overall_supported_correct'] = True
    atomic_json(path, data)
    out = tmp_path / 'capture.html'
    with pytest.raises(ValueError, match='Frozen adjudication artifact changed'):
        renderer.render(*reviewed_inputs, out)
    assert not out.exists()
