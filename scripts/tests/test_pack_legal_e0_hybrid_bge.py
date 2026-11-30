import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_legal_dev_experiment import BGE_REV
from legal_experiment_core import digest
from pack_legal_e0_hybrid_bge import load_ranks
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_e0_hybrid_bge import convert_pool


def freeze(root, name='freeze.json'):
    atomic_json(root / name, {'files': {str(p.relative_to(root)): sha256(p)
        for p in root.rglob('*') if p.is_file() and p.name != name}})
    return sha256(root / name)


@pytest.fixture
def run(tmp_path):
    source, root = tmp_path / 'source', tmp_path / 'run'
    ps = []
    for text in ('a', 'b'):
        p = {'document_id': 'D', 'source_sha256': 's', 'extraction_sha256': 'e', 'version_id': 's',
             'start': 0, 'end': 1, 'text': text, 'page_start': 1, 'page_end': 1}
        ps.append({'id': 'p-' + digest(p)[:20], **p})
    dataset = {'schema_version': 1, 'snapshot_id': 'S', 'generation_id': 'G', 'passages': ps,
               'cases': [{'id': 'Q1', 'question': 'Q?'}], 'query_inputs': {}}
    dataset['dataset_version'] = 'e0-candidates-' + digest(dataset)
    for folder in (source, root):
        atomic_json(folder / 'dataset.json', dataset)
    atomic_json(source / 'manifest.json', {'run': 'source'})
    rank = {'case_id': 'Q1', 'config_id': 'E0-HYBRID', 'run_hash': digest({'run': 'source'}),
            'ranking': [{'passage_id': p['id'], 'score': s, 'bm25': 1., 'dense': .2}
                        for p, s in zip(ps, [.04, .02], strict=True)]}
    atomic_json(source / 'rankings/E0-HYBRID/Q1.json', rank)
    source_pin = freeze(source)
    pool = convert_pool(rank, 'Q1', rank['run_hash'], [p['id'] for p in ps])
    atomic_json(root / 'pools/Q1.json', pool)
    atomic_json(root / 'preparation.json', {'source_root': str(source), 'source_freeze_sha256': source_pin})
    prep_pin = freeze(root, 'freeze-preparation.json')
    manifest = {k: dataset[k] for k in ('dataset_version', 'snapshot_id', 'generation_id')}
    manifest.update(code={}, config={'config_id': 'BGE', 'model': 'BAAI/bge-reranker-v2-m3', 'revision': BGE_REV,
        'license': 'apache-2.0', 'dtype': 'float16', 'device': 'cuda', 'batch_size': 4, 'max_length': 1024,
        'truncation': 'forbidden; fail if over limit', 'instruction': None, 'prefix': None, 'suffix': None})
    atomic_json(root / 'manifest-rank-BGE.json', manifest)
    atomic_json(root / 'completion.json', {'status': 'Verified', 'run_hash': digest(manifest),
                                         'rankings': 1, 'preparation_pin': prep_pin})
    atomic_json(root / 'rankings/BGE/Q1.json', {'status': 'ok', 'case_id': 'Q1', 'config_id': 'BGE',
        'run_hash': digest(manifest), 'candidate_pool_hash': pool['candidate_pool_hash'],
        'truncated_candidates': 0, 'input_lengths': [2, 3],
        'ranking': [{'passage_id': p['id'], 'score': s} for p, s in zip(ps, [2., 1.], strict=True)]})
    return root, freeze(root)


def test_valid_frozen_run(run):
    root, pin = run
    dataset, ranks = load_ranks(root, pin)
    assert ranks == {'Q1': [p['id'] for p in dataset['passages']]}


@pytest.mark.parametrize('defect', ['pool_order', 'pool_score', 'foreign_config', 'mixed_generation',
                                   'incomplete', 'missing_freeze_member', 'extra_query', 'changed_bytes'])
def test_reissued_outer_receipt_does_not_hide_broken_cross_bindings(run, defect):
    root, pin = run
    if defect in ('pool_order', 'pool_score'):
        path = root / 'pools/Q1.json'
        body = json.loads(path.read_text())
        if defect == 'pool_order':
            body['candidates'].reverse()
        else:
            body['candidates'][0]['rrf'] = .99
        body['candidate_pool_hash'] = digest(body['candidates'])
    elif defect in ('foreign_config', 'mixed_generation'):
        path = root / 'manifest-rank-BGE.json'
        body = json.loads(path.read_text())
        if defect == 'foreign_config':
            body['config']['model'] = 'other-model'
        else:
            body['generation_id'] = 'other-generation'
    elif defect == 'incomplete':
        path = root / 'completion.json'
        body = json.loads(path.read_text())
        body['rankings'] = 2
    elif defect == 'extra_query':
        path, body = root / 'rankings/BGE/Q2.json', {}
    elif defect == 'changed_bytes':
        path, body = root / 'dataset.json', {}
    else:
        path = root / 'freeze.json'
        body = json.loads(path.read_text())
        del body['files']['pools/Q1.json']
    atomic_json(path, body)
    if defect == 'missing_freeze_member':
        pin = sha256(path)
    elif defect != 'changed_bytes':
        pin = freeze(root)
    with pytest.raises(ValueError):
        load_ranks(root, pin)
