import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from legal_experiment_core import digest
from pack_legal_pilot_baselines import (
    code_closure,
    load_inputs,
    pack_one,
    typed_inventory,
)
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_e0_hybrid_bge import convert_pool
from test_pack_legal_e0_hybrid_bge import freeze, run  # noqa: F401


@pytest.fixture
def four_arms(run):  # noqa: F811
    strong, _ = run
    base = strong.parent / 'source'
    dataset = json.loads((base / 'dataset.json').read_text())
    manifest = {'dataset_sha256': sha256(base / 'dataset.json'), 'code': {}}
    atomic_json(base / 'manifest.json', manifest)
    row = json.loads((base / 'rankings/E0-HYBRID/Q1.json').read_text())
    row['run_hash'] = digest(manifest)
    for arm in ('E0-BM25', 'E0-DENSE', 'E0-HYBRID'):
        atomic_json(base / f'rankings/{arm}/Q1.json', {**row, 'config_id': arm})
    files = {p.relative_to(base).as_posix(): sha256(p) for p in base.rglob('*')
             if p.is_file() and p.name != 'freeze.json'}
    atomic_json(base / 'completion.json', {'status': 'Verified', 'run_hash': digest(manifest),
                                          'rankings': 3, 'files': files})
    base_pin = freeze(base)
    atomic_json(strong / 'preparation.json', {'source_root': str(base), 'source_freeze_sha256': base_pin})
    pool = convert_pool(row, 'Q1', row['run_hash'], [p['id'] for p in dataset['passages']])
    atomic_json(strong / 'pools/Q1.json', pool)
    return base, base_pin, strong, freeze(strong)


def test_four_arms_preserve_same_queries_corpus_and_pool(four_arms):
    dataset, ranks = load_inputs(*four_arms)
    assert len(ranks) == 4
    assert all(rs['Q1'] == [p['id'] for p in dataset['passages']] for rs in ranks.values())


@pytest.mark.parametrize('defect', ['missing_header', 'missing_rank', 'completion_gap',
                                   'completion_count', 'extra_query', 'changed_bytes', 'tie_order'])
def test_new_outer_freeze_does_not_hide_invalid_baselines(four_arms, defect):
    base, pin, strong, strong_pin = four_arms
    if defect.startswith('missing_'):
        path = base / 'freeze.json'
        body = json.loads(path.read_text())
        del body['files']['manifest.json' if defect == 'missing_header' else 'rankings/E0-BM25/Q1.json']
    elif defect.startswith('completion'):
        path = base / 'completion.json'
        body = json.loads(path.read_text())
        if defect == 'completion_gap':
            del body['files']['rankings/E0-BM25/Q1.json']
        else:
            body['rankings'] = 2
    elif defect == 'extra_query':
        path, body = base / 'rankings/E0-BM25/extra.json', {}
    elif defect == 'changed_bytes':
        path, body = base / 'dataset.json', {}
    else:
        path = base / 'rankings/E0-BM25/Q1.json'
        body = json.loads(path.read_text())
        for row in body['ranking']:
            row['score'] = 1.
        body['ranking'].reverse()
    atomic_json(path, body)
    if defect.startswith('missing_'):
        pin = sha256(path)
    elif defect != 'changed_bytes':
        pin = freeze(base)
    if defect == 'tie_order':
        completion = json.loads((base / 'completion.json').read_text())
        completion['files']['rankings/E0-BM25/Q1.json'] = sha256(path)
        atomic_json(base / 'completion.json', completion)
        pin = freeze(base)
        atomic_json(strong / 'preparation.json', {'source_root': str(base), 'source_freeze_sha256': pin})
        strong_pin = freeze(strong)
    with pytest.raises(ValueError, match='ties' if defect == 'tie_order' else None):
        load_inputs(base, pin, strong, strong_pin)


def test_whole_windows_skip_nonfitting_and_keep_unknown_legal_scope(four_arms):
    dataset, _ = load_inputs(*four_arms)
    dataset = copy.deepcopy(dataset)
    passages = []
    for text in ('a' * 2000, 'b' * 2000, 'z'):
        p = {**dataset['passages'][0], 'text': text, 'end': len(text)}
        p.pop('id')
        passages.append({'id': 'p-' + digest(p)[:20], **p})
    dataset['passages'] = passages
    dataset['dataset_version'] = 'e0-candidates-' + digest({k: v for k, v in dataset.items() if k != 'dataset_version'})
    inventory = typed_inventory(dataset)
    result = pack_one(dataset['cases'][0], 'arm', list(inventory), dataset, inventory,
                      lambda ps: sum(len(p.text) for p in ps))
    packed = result['bundle']['passages']
    assert [p['text'] for p in packed] == ['a' * 2000, 'z']
    assert result['bundle']['used_tokens'] == 2001
    assert all(p['version']['instrument_id'] == 'unknown' for p in packed)
    assert result['bundle']['relations'] == []
    assert result['bundle']['fact_date'] is None
    assert {'evidence_budget', 'valid_time_unknown', 'recorded_time_unknown'} <= {
        issue['kind'] for issue in result['bundle']['issues']}
    with pytest.raises(ValueError):
        pack_one(dataset['cases'][0], 'arm', ['missing'], dataset, inventory, lambda ps: 0)


def test_snapshot_cannot_mix_in_memory_inventory(four_arms):
    dataset, ranks = load_inputs(*four_arms)
    inventory = typed_inventory(dataset)
    dataset['generation_id'] = 'other'
    with pytest.raises(ValueError, match='Mixed snapshot'):
        pack_one(dataset['cases'][0], 'arm', ranks['E0-BM25']['Q1'], dataset, inventory, lambda ps: 1)


def test_frozen_code_closure_imports_without_checkout(tmp_path):
    entry = Path(__file__).resolve().parents[1] / 'pack_legal_pilot_baselines.py'
    repo = entry.parents[1]
    for path in code_closure(entry):
        target = tmp_path / path.relative_to(repo)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    env = {k: v for k, v in os.environ.items() if k not in ('PYTHONPATH', 'PYTHONHOME')}
    if env.get('LD_LIBRARY_PATH'):
        env['LD_LIBRARY_PATH'] = os.pathsep.join(str(Path(p).resolve()) for p in env['LD_LIBRARY_PATH'].split(os.pathsep))
    result = subprocess.run([sys.executable, str(tmp_path / 'scripts' / entry.name), '--help'],
                            cwd=tmp_path, env=env, capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
