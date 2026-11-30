import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_legal_e0_baseline_retrieval as subject
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256


@pytest.mark.parametrize("value", [[], [[0, 0]], [[float('nan'), 1]], [[True, 1]], [[1]]])
def test_bad_vectors_rejected(value):
    with pytest.raises(ValueError):
        subject.normalized(value, 1, 2)


def test_cosine_normalization_and_ties():
    assert subject.normalized([[3, 4]], 1, 2) == [[.6, .8]]
    result = subject.orders([1, 1, 0], [0, 1, 1])
    assert result['E0-BM25'][0] == [0, 1, 2]
    assert result['E0-DENSE'][0] == [1, 2, 0]
    assert result['E0-HYBRID'][0] == [1, 0, 2]
    assert result['E0-HYBRID'][1][1] == 1 / 62 + 1 / 61


def test_invalid_score_dimension():
    with pytest.raises(ValueError):
        subject.orders([1], [1, 2])
    with pytest.raises(ValueError):
        subject.orders([1], [float('inf')])


def test_cache_bound_to_inputs_model_and_vectors(tmp_path, monkeypatch):
    path = tmp_path / 'cache.json'
    vectors = [[1.0] + [0.0] * 767]
    data = {'run_hash': 'run', 'input_sha256': digest(['question']),
            'model_digest': 'model', 'vectors': vectors, 'vectors_sha256': digest(vectors), 'truncate': False}
    path.write_text(json.dumps(data))
    monkeypatch.setattr(subject, 'request', lambda *args: pytest.fail('cache called network'))
    assert subject.cached_embed(path, ['question'], 'run', {'model_digest': 'model'}) == vectors
    for inputs, run, model in [(['different'], 'run', 'model'), (['question'], 'other', 'model'),
                               (['question'], 'run', 'other')]:
        with pytest.raises(ValueError):
            subject.cached_embed(path, inputs, run, {'model_digest': model})
    data['vectors'][0][0] = 2
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        subject.cached_embed(path, ['question'], 'run', {'model_digest': 'model'})


def test_inference_checks_effective_digest_and_disables_truncation(tmp_path, monkeypatch):
    calls = []
    def api(endpoint, body=None):
        calls.append((endpoint, body))
        return {'embeddings': [[1.0] * 768]} if endpoint == '/api/embed' else {'models': [{'digest': 'wrong'}]}
    monkeypatch.setattr(subject, 'request', api)
    path = tmp_path / 'cache.json'
    with pytest.raises(ValueError, match='Loaded embedding digest'):
        subject.cached_embed(path, ['text'], 'run', {'model_digest': 'model', 'model': 'exact'})
    assert calls[0][1]['truncate'] is False
    assert calls[0][1]['model'] == 'exact'
    assert not path.exists()


def test_cache_hit_does_not_acquire_model(tmp_path, monkeypatch):
    path = tmp_path / 'cache.json'
    vectors = [[1.] * 768]
    path.write_text(json.dumps({'run_hash': 'run', 'input_sha256': digest(['x']), 'model_digest': 'm',
                                'vectors': vectors, 'vectors_sha256': digest(vectors), 'truncate': False}))
    monkeypatch.setattr(subject, 'request', lambda *a: pytest.fail('cache hit called service'))
    ownership = {'acquired': False}
    subject.cached_embed(path, ['x'], 'run', {'model_digest': 'm'}, ownership)
    assert ownership == {'acquired': False}


@pytest.mark.parametrize('truncation', [True, None, 0, 'missing'])
def test_cached_protocol_requires_explicit_false_before_reuse(tmp_path, monkeypatch, truncation):
    path = tmp_path / 'cache.json'
    vectors = [[1.] * 768]
    data = {'run_hash': 'run', 'input_sha256': digest(['x']), 'model_digest': 'm',
            'vectors': vectors, 'vectors_sha256': digest(vectors)}
    if truncation != 'missing':
        data['truncate'] = truncation
    atomic_json(path, data)
    monkeypatch.setattr(subject, 'request', lambda *a: pytest.fail('bad cache called service'))
    ownership = {'acquired': False}
    with pytest.raises(ValueError):
        subject.cached_embed(path, ['x'], 'run', {'model_digest': 'm'}, ownership)
    assert ownership == {'acquired': False}


def test_model_already_resident_is_never_acquired_or_unloaded(tmp_path, monkeypatch):
    calls = []
    def api(endpoint, body=None):
        calls.append(endpoint)
        return {'models': [{'digest': 'm'}]}
    monkeypatch.setattr(subject, 'request', api)
    ownership = {'acquired': False}
    with pytest.raises(RuntimeError, match='Existing resident model'):
        subject.cached_embed(tmp_path / 'missing.json', ['x'], 'run', {'model_digest': 'm'}, ownership)
    assert ownership == {'acquired': False} and calls == ['/api/ps']


def test_new_embedding_acquires_exact_digest(tmp_path, monkeypatch):
    calls = []
    def api(endpoint, body=None):
        calls.append((endpoint, body))
        if endpoint == '/api/embed':
            return {'embeddings': [[1.] * 768]}
        return {'models': [] if len(calls) == 1 else [{'digest': 'm'}]}
    monkeypatch.setattr(subject, 'request', api)
    ownership = {'acquired': False}
    subject.cached_embed(tmp_path / 'new.json', ['x'], 'run', {'model_digest': 'm', 'model': 'exact'}, ownership)
    assert ownership == {'acquired': True}
    assert [x[0] for x in calls] == ['/api/ps', '/api/embed', '/api/ps']


@pytest.fixture
def projected(tmp_path):
    root = tmp_path / 'candidate'
    dataset = {'schema_version': 1, 'snapshot_id': 'S', 'generation_id': 'G',
        'cases': [{'id': 'Q', 'question': 'source?'}], 'query_inputs': 'id/question',
        'passages': [{'id': 'P', 'document_id': 'D', 'text': 'source'}]}
    dataset['dataset_version'] = 'e0-candidates-' + digest(dataset)
    atomic_json(root / 'MULTI/dataset.json', dataset)
    atomic_json(root / 'freeze-ranking-v1.json', {'files': {
        'MULTI/dataset.json': sha256(root / 'MULTI/dataset.json')}})
    preflight = tmp_path / 'preflight.json'
    atomic_json(preflight, {'model': 'fixture', 'model_digest': 'fixture'})
    return root, preflight, tmp_path / 'output'


@pytest.mark.parametrize('defect', ['empty_freeze', 'other_member', 'wrong_hash', 'changed_bytes'])
def test_dataset_membership_rejected_before_model_or_output(projected, monkeypatch, defect):
    root, preflight, output = projected
    freeze = root / 'freeze-ranking-v1.json'
    body = json.loads(freeze.read_text())
    if defect == 'empty_freeze':
        body['files'] = {}
    elif defect == 'other_member':
        atomic_json(root / 'unrelated.json', {})
        body['files'] = {'unrelated.json': sha256(root / 'unrelated.json')}
    elif defect == 'wrong_hash':
        body['files']['MULTI/dataset.json'] = '0' * 64
    else:
        atomic_json(root / 'MULTI/dataset.json', {})
    atomic_json(freeze, body)
    monkeypatch.setattr(subject, 'verify_model', lambda *a: pytest.fail('model touched before guard'))
    monkeypatch.setattr(subject, 'request', lambda *a: pytest.fail('network touched before guard'))
    with pytest.raises(ValueError):
        subject.execute(root, sha256(freeze), preflight, sha256(preflight), output)
    assert not output.exists()


def test_valid_projected_member_still_produces_three_mock_rankings(projected, monkeypatch):
    root, preflight, output = projected
    monkeypatch.setattr(subject, 'verify_model', lambda *a: None)
    monkeypatch.setattr(subject, 'request', lambda *a: pytest.fail('mock run called service'))
    monkeypatch.setattr(subject, 'cached_embed', lambda path, texts, *a: [[1.] + [0.] * 767 for _ in texts])
    subject.execute(root, sha256(root / 'freeze-ranking-v1.json'), preflight, sha256(preflight), output)
    assert json.loads((output / 'completion.json').read_text())['rankings'] == 3
    assert {p.parent.name for p in (output / 'rankings').glob('*/*.json')} == set(subject.ARMS)
