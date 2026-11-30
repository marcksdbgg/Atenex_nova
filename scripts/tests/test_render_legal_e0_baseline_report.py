import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import prepare_legal_e0_baseline_reviews as preparer
import render_legal_e0_baseline_report as renderer
from baseline_review_fixture_receipts import bind_fixture
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256
from test_prepare_legal_e0_baseline_reviews import fixture  # noqa: F401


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
    manifest['configurations'] = original_loader(None, None)[0]['configurations']
    atomic_json(run / 'manifest.json', manifest)
    dataset = json.loads((catalog / 'dataset.json').read_text())
    dataset.update(snapshot_id=snapshot_id, sources=[{'document_id': 'D', 'source_path': 'original.pdf', 'source_sha256': sha256(original)}])
    dataset['passages'][0].update(source_sha256=sha256(original), physical_pdf_page_start=1, physical_pdf_page_end=1, document_id='D')
    atomic_json(catalog / 'dataset.json', dataset)
    atomic_json(catalog / 'freeze.json', {'files': {'dataset.json': sha256(catalog / 'dataset.json')}})
    envelope = json.loads((prep / 'bundle.json').read_text())
    atomic_json(prep / 'source-catalog.json', {**dataset, 'parent_catalog_sha256': sha256(catalog / 'dataset.json')})
    envelope['bundle']['used_tokens'] = 3
    envelope['bundle']['passages'][0].update(version={'source_sha256': sha256(original)}, page_start=1, page_end=1)
    atomic_json(prep / 'bundle.json', envelope)
    for p in run.glob('responses/*/*.json'):
        raw = json.loads(p.read_text()); raw['run_hash'] = digest(manifest)
        atomic_json(p, raw)
    return prep, pin, catalog, sha256(catalog / 'freeze.json'), run


def payload(path):
    return json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', path.read_text(), re.DOTALL).group(1))


@pytest.mark.parametrize('fixture', [('E0-HYBRID-BGE',)], indirect=True)
def test_strong_profile_capture_uses_its_own_factorial(render_inputs, tmp_path):
    output = tmp_path / 'strong.html'
    renderer.render(*render_inputs, output)
    data = payload(output)
    assert data['configurations'] == ['E0-HYBRID-BGE']
    assert data['response_count'] == data['expected_response_count'] == 3
    assert data['reviewed_count'] == 0


def test_full_supplied_context_raw_and_three_arms_preserved(render_inputs, tmp_path):
    out = tmp_path / 'capture.html'
    renderer.render(*render_inputs, out)
    d = payload(out)
    assert d['response_count'] == d['expected_response_count'] == 9
    assert d['reviewed_count'] == 0 and not d['manifest']['development_response_review_complete']
    assert len(d['configurations']) == 3
    for row in d['responses']:
        raw = json.loads((render_inputs[-1] / 'responses' / row['config_id'] / f"q-r{row['repetition']}.json").read_text())
        assert row['raw_response_text'] == raw['raw_response']['response']
        assert row['provided_context'] == '[p] Source text'
    assert 'Contexto completo entregado' in out.read_text()


@pytest.mark.parametrize('defect', ['duplicate', 'wrong_seed', 'source_changed'])
def test_changed_job_or_original_cannot_publish_capture(render_inputs, tmp_path, defect):
    run = render_inputs[-1]
    p = run / 'responses/E0-BM25/q-r0.json'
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
    (render_inputs[-1] / 'responses/E0-BM25/q-r0.json').unlink()
    out = tmp_path / 'capture.html'
    renderer.render(*render_inputs, out)
    d = payload(out)
    assert d['response_count'] == 8
    assert d['manifest']['missing_response_keys'] == [['q', 'E0-BM25', 0]]
    assert not d['manifest']['development_response_review_complete']


def test_failure_not_repaired_or_removed(render_inputs, tmp_path):
    p = render_inputs[-1] / 'responses/E0-BM25/q-r0.json'
    raw = json.loads(p.read_text()); raw['raw_response']['done_reason'] = 'length'
    raw.update(complete_generation=False, technical_complete=False, technical_problems=['generation_not_complete'])
    atomic_json(p, raw)
    out = tmp_path / 'capture.html'; renderer.render(*render_inputs, out)
    d = payload(out)
    assert len(d['responses']) == 9
    assert sum(bool(r['technical_problems']) for r in d['responses']) == 1


@pytest.fixture
def reviewed_inputs(render_inputs):
    run = render_inputs[-1]
    batch = run / 'blind-review-batch-01'
    atomic_json(batch / 'coordinator-decisions-v1.json', {})
    path = run / 'responses/E0-BM25/q-r0.json'
    row = {'provenance': {'kind': 'observed', 'case_id': 'q', 'config_id': 'E0-BM25', 'rep': 0,
            'answerability': 'answerable', 'path': str(path), 'sha256': sha256(path)},
        'review_id': 'r', 'required_claims_covered': 1, 'required_claims_total': 1, 'conclusion_correct': True,
        'material_error': None, 'all_material_claims_supported': True, 'overall_supported_correct': None,
        'strict_resolver_sensitivity_primary': False, 'citations': [], 'technical_complete': True,
        'technical_problems': [], 'deployment_success': None, 'reason': 'Unresolved fixture'}
    controls = [{'review_id': f'c{i}', 'provenance': {'kind': 'control', 'fault': None,
        'expect_primary': True, 'expect_material_error': False}, 'required_claims_covered': 1,
        'required_claims_total': 1, 'conclusion_correct': True, 'material_error': False,
        'all_material_claims_supported': True, 'overall_supported_correct': True, 'citations': [],
        'strict_resolver_sensitivity_primary': True} for i in range(5)]
    atomic_json(batch / 'packet.json', {'rows': [{'review_id': r['review_id'], 'required_claims': ['c'],
        'response': {'claims': []}, 'provided_passage_ids': [], 'cited_passages': {}} for r in [row]+controls]})
    atomic_json(batch / 'coordinator-key.json', {r['review_id']: r['provenance'] for r in [row]+controls})
    atomic_json(batch / 'adjudication-v1.json', {'expected_inputs': {n: sha256(batch / n) for n in ('packet.json', 'coordinator-key.json')},
        'decisions_sha256': sha256(batch / 'coordinator-decisions-v1.json'), 'observed_outputs': [row],
        'controls': controls, 'control_checks': [{'review_id': r['review_id'], 'fault': None, 'pass': True} for r in controls]})
    bind_fixture(batch, json.loads((render_inputs[0] / 'bundle.json').read_text()),
                 json.loads((render_inputs[2] / 'dataset.json').read_text()))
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


def test_empty_source_context_remains_empty(render_inputs, tmp_path, monkeypatch):
    prepared, jobs = renderer.load_jobs(None, None)
    empty = tmp_path / 'empty-bundle.json'
    atomic_json(empty, {'query': {'id': 'q', 'question': 'Question'}, 'bundle': {'passages': [], 'used_tokens': 0},
                       'evidence_rendered': ''})
    jobs = [dict(j, bundle_path=str(empty)) if j['config_id'] == 'E0-DENSE' else j for j in jobs]
    monkeypatch.setattr(renderer, 'load_jobs', lambda *_: (prepared, jobs))
    out = tmp_path / 'empty.html'; renderer.render(*render_inputs, out)
    rows = [r for r in payload(out)['responses'] if r['config_id'] == 'E0-DENSE']
    assert len(rows) == 3
    assert all(r['provided_context'] == '' and r['provided_ids'] == [] and r['packed_tokens'] == 0 for r in rows)


def test_derived_catalog_cannot_change_reference_question(render_inputs, tmp_path):
    path = render_inputs[2] / 'dataset.json'
    data = json.loads(path.read_text()); data['cases'][0]['question'] = 'Altered'
    atomic_json(path, data)
    with pytest.raises(ValueError):
        renderer.render(*render_inputs, tmp_path / 'out.html')


def test_resealed_missing_control_rejected(reviewed_inputs, tmp_path):
    batch = reviewed_inputs[-1] / 'blind-review-batch-01'
    path = batch / 'adjudication-v1.json'
    d = json.loads(path.read_text()); d['controls'].pop(); atomic_json(path, d)
    atomic_json(batch / 'freeze-adjudication-v1.json', {'files': {n: sha256(batch / n)
        for n in ('adjudication-v1.json', 'coordinator-decisions-v1.json')}})
    with pytest.raises(ValueError):
        renderer.render(*reviewed_inputs, tmp_path / 'out.html')


def test_resealed_integer_judgment_rejected(reviewed_inputs, tmp_path):
    batch = reviewed_inputs[-1] / 'blind-review-batch-01'
    path = batch / 'adjudication-v1.json'
    data = json.loads(path.read_text())
    data['observed_outputs'][0].update(material_error=0, overall_supported_correct=True,
                                     deployment_success=True, strict_resolver_sensitivity_primary=True)
    atomic_json(path, data)
    atomic_json(batch / 'freeze-adjudication-v1.json', {'files': {n: sha256(batch / n)
        for n in ('adjudication-v1.json', 'coordinator-decisions-v1.json')}})
    with pytest.raises(ValueError, match='Judgment must be bool'):
        renderer.render(*reviewed_inputs, tmp_path / 'out.html')


@pytest.mark.parametrize('quote,status,strict,accepted', [
    ('Source text', 'exact', 'exact', True),
    ('Sourcetext', 'whitespace_only', 'invalid', True),
    ('Nonexistent', 'whitespace_only', 'invalid', False),
    ('Source text', 'exact', 'invalid', False),
    ('Source text', 'invalid', 'exact', False),
])
def test_fresh_source_resolution_preserves_declared_policy(quote, status, strict, accepted):
    from legal_adjudication_integrity import validate_citations_against_response
    citation = {'passage_id': 'p', 'quote': quote}
    body = {'claims': [{'text': 'Claim', 'citations': [citation]}]}
    row = {'citations': [{**citation, 'claim_text': 'Claim', 'anchor_status': status,
                          'strict_resolver_anchor_status': strict}]}
    p = {'text': 'Source text', 'start': 0, 'end': 11, 'physical_pdf_page_start': 1,
         'document_id': 'd', 'source_sha256': 's', 'extraction_sha256': 'e'}
    row['citations'][0].update(document_id='d', source_sha256='s', extraction_sha256='e',
                               source_offsets=[{'start': 0, 'end': 11,
                                                'physical_pdf_page_start': 1, 'physical_pdf_page_end': 1}])
    if accepted:
        validate_citations_against_response(row, body, {'p': p})
    else:
        with pytest.raises(ValueError, match='fresh anchor resolution'):
            validate_citations_against_response(row, body, {'p': p})


@pytest.mark.parametrize('defect', ['offset', 'source', 'page', 'missing_pages', 'missing_coordinates', 'ambiguous'])
def test_source_coordinates_and_unique_anchor_required(defect):
    from legal_adjudication_integrity import validate_citations_against_response
    p = {'text': 'Source text', 'start': 20, 'end': 31, 'physical_pdf_page_start': 7,
         'document_id': 'd', 'source_sha256': 's', 'extraction_sha256': 'e'}
    cite = {'passage_id': 'p', 'quote': 'Source text'}
    checked = {**cite, 'claim_text': 'Claim', 'anchor_status': 'exact', 'strict_resolver_anchor_status': 'exact',
               'document_id': 'd', 'source_sha256': 's', 'extraction_sha256': 'e',
               'source_offsets': [{'start': 20, 'end': 31, 'physical_pdf_page_start': 7, 'physical_pdf_page_end': 7}]}
    body = {'claims': [{'text': 'Claim', 'citations': [cite]}]}
    validate_citations_against_response({'citations': [checked]}, body, {'p': p})
    if defect == 'offset':
        checked['source_offsets'][0]['start'] += 1
    elif defect == 'page':
        checked['source_offsets'][0]['physical_pdf_page_start'] += 1
    elif defect == 'source':
        checked['source_sha256'] = 'wrong'
    elif defect == 'missing_coordinates':
        checked.pop('source_offsets')
    elif defect == 'missing_pages':
        checked['source_offsets'][0].pop('physical_pdf_page_start')
        checked['source_offsets'][0].pop('physical_pdf_page_end')
    else:
        p['text'] += ' Source text'
        p['end'] += 12
    with pytest.raises(ValueError):
        validate_citations_against_response({'citations': [checked]}, body, {'p': p})


@pytest.mark.parametrize('defect', ['quote', 'missing_quote', 'strict_status', 'packet_span'])
def test_reused_control_citations_verified_against_original(tmp_path, monkeypatch, defect):
    import hashlib
    import subprocess
    from types import SimpleNamespace

    from legal_adjudication_integrity import validate_control_citations
    catalog = tmp_path / 'experiments/catalog'
    original = tmp_path / 'snapshots/s/inputs/original.pdf'
    original.parent.mkdir(parents=True)
    original.write_bytes(b'PDF fixture')
    raw = b'Source text'
    monkeypatch.setattr(subprocess, 'run', lambda *args, **kwargs: SimpleNamespace(stdout=raw))
    metadata = {'document_id': 'd', 'source_sha256': sha256(original),
                'extraction_sha256': hashlib.sha256(raw).hexdigest()}
    p = {**metadata, 'id': 'p', 'start': 0, 'end': 11, 'text': raw.decode()}
    cite = {'passage_id': 'p', 'quote': 'Source text'}
    row = {'review_id': 'c', 'overall_supported_correct': True, 'strict_resolver_sensitivity_primary': True,
           'citations': [{**cite, **metadata, 'claim_text': 'Claim', 'anchor_status': 'exact',
                          'strict_resolver_anchor_status': 'exact', 'source_offsets': [
                              {'start': 0, 'end': 11, 'physical_pdf_page_start': 1, 'physical_pdf_page_end': 1}]}]}
    packet = {'rows': [{'review_id': 'c', 'response': {'claims': [{'text': 'Claim', 'citations': [cite]}]},
                        'provided_passage_ids': ['p'], 'cited_passages': {'p': p}}]}
    batch = tmp_path / 'batch'
    atomic_json(batch / 'packet.json', packet)
    dataset = {'snapshot_id': 's', 'sources': [{**metadata, 'source_path': 'original.pdf'}]}
    validate_control_citations({'controls': [row]}, batch, dataset, catalog)
    if defect == 'quote':
        row['citations'][0]['quote'] = 'Invented'
    elif defect == 'missing_quote':
        row['citations'][0].pop('quote')
    elif defect == 'strict_status':
        row['citations'][0]['strict_resolver_anchor_status'] = 'invalid'
    else:
        p['text'] = 'Altered'
        atomic_json(batch / 'packet.json', packet)
    with pytest.raises(ValueError):
        validate_control_citations({'controls': [row]}, batch, dataset, catalog)
