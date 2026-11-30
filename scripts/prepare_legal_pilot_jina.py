"""Extend the pinned windowed Jina diagnostic to train/tuning pilot pools only."""

import argparse
import copy
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_e0_hybrid_bge import finite, validate_dataset
from prepare_legal_pilot_qwen import code_closure, load_source, runtime_versions
from run_legal_jina_diagnostic import REVISION, windows

SOURCE_PIN = '0dc9095d04818ed8c22fb00ff53c00d83cc22769d9c4e47aa56f0e6063959c9d'
SPLIT_PIN = '3a51059fd84dc815e6539af5f666f8862f43a108b9d19ab7d4838f6cbb0c7223'
SPECIAL = {'query_embed_token': '<|rerank_token|>', 'doc_embed_token': '<|embed_token|>'}


def partition(dataset, pools, split):
    if (split['held_out_test_created'] is not False or split['dataset_role'] != 'development'
            or set(split['assignments']) != {q['id'] for q in dataset['cases']}):
        raise ValueError('Source and development split differ')
    if set(split['assignments'].values()) != {'train', 'tuning_validation', 'teacher_validation'}:
        raise ValueError('Unexpected roles')
    selected = [q for q in dataset['cases'] if split['assignments'][q['id']] != 'teacher_validation']
    result = copy.deepcopy(dataset)
    result['cases'] = selected
    result['dataset_version'] = 'e0-candidates-'+digest({k: v for k, v in result.items() if k != 'dataset_version'})
    validate_dataset(result)
    return result, {q['id']: pools[q['id']] for q in selected}


def tokenize_all(dataset, pools, checkpoint):
    from transformers import AutoTokenizer

    spec = importlib.util.spec_from_file_location('_pinned_jina_preflight', checkpoint/'modeling.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    tokenizer = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True)
    text = {p['id']: p['text'] for p in dataset['passages']}
    results = {}
    for reverse in (False, True):
        rows = []
        for q in dataset['cases']:
            ids = [c['passage_id'] for c in pools[q['id']]['candidates']]
            if reverse:
                ids.reverse()
            documents = [text[pid] for pid in ids]
            if any(t in x for t in SPECIAL.values() for x in [q['question'], *documents]):
                raise ValueError('Source text would be changed by upstream special-token sanitization')
            blocks = windows(q['question'], documents, tokenizer, module.format_docs_prompts_func, SPECIAL, 4096, 10)
            assert [d for b in blocks for d in b] == documents
            counts = [len(tokenizer(module.format_docs_prompts_func(q['question'], b, special_tokens=SPECIAL))['input_ids']) for b in blocks]
            rows.append({'case_id': q['id'], 'candidate_pool_hash': pools[q['id']]['candidate_pool_hash'],
                         'input_order': ids, 'window_sizes': [len(b) for b in blocks], 'window_tokens': counts})
        results['JINA-REVERSE' if reverse else 'JINA'] = rows
    return results


def prepare(args):
    if args.root.exists():
        raise FileExistsError('Preserve existing preparation')
    dataset, pools, source_hash = load_source(args.source, SOURCE_PIN)
    pinned_files(args.split/'freeze.json', SPLIT_PIN)
    split = json.loads((args.split/'split.json').read_text())
    dataset, pools = partition(dataset, pools, split)
    reference = json.loads(args.reference_manifest.read_text())
    if (reference['revision'] != REVISION or args.checkpoint.name != REVISION
            or reference['code_sha256'] != sha256(Path(__file__).parent/'run_legal_jina_diagnostic.py')):
        raise ValueError('Previously exercised producer or revision changed')
    checkpoint_files = {p.name: sha256(p) for p in args.checkpoint.iterdir() if p.is_file()}
    if checkpoint_files != reference['checkpoint_files']:
        raise ValueError('Checkpoint differs from prior pinned diagnostic')
    started = time.perf_counter()
    preflight = tokenize_all(dataset, pools, args.checkpoint)
    closure = code_closure(Path(__file__))
    args.root.mkdir(parents=True)
    atomic_json(args.root/'dataset.json', dataset)
    for cid, pool in pools.items():
        atomic_json(args.root/'pools'/f'{cid}.json', pool)
    for name, path in closure.items():
        target = args.root/'code'/name
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(path.read_bytes())
    for name in ('test_legal_jina_windows.py', 'test_prepare_legal_pilot_jina.py'):
        target = args.root/'tests'/name
        target.parent.mkdir(exist_ok=True)
        target.write_bytes((Path(__file__).parent/'tests'/name).read_bytes())
    atomic_json(args.root/'preflight.json', preflight)
    atomic_json(args.root/'preparation.json', {'status': 'Implemented',
        'scope': 'Windowed Jina ranking on known development train/tuning; no labels or answers sent to ranker',
        'source_root': str(args.source.resolve()), 'source_pin': SOURCE_PIN, 'source_run_hash': source_hash,
        'split_root': str(args.split.resolve()), 'split_pin': SPLIT_PIN,
        'checkpoint': str(args.checkpoint.resolve()), 'checkpoint_files': checkpoint_files,
        'reference_manifest_sha256': sha256(args.reference_manifest),
        'dataset_sha256': sha256(args.root/'dataset.json'), 'preflight_sha256': sha256(args.root/'preflight.json'),
        'code': {n: sha256(p) for n, p in closure.items()}, 'runtime_versions': runtime_versions(),
        'queries': len(pools), 'pairs_per_order': sum(len(p['candidates']) for p in pools.values()),
        'roles': {q['id']: split['assignments'][q['id']] for q in dataset['cases']},
        'rank_configs': {arm: {**reference, 'config_id': arm,
            'dataset_version': dataset['dataset_version'],
            'candidate_order': 'reversed_pool' if arm == 'JINA-REVERSE' else 'pool'}
            for arm in ('JINA', 'JINA-REVERSE')},
        'orders': ['JINA', 'JINA-REVERSE'], 'max_window_tokens': 4096, 'max_documents': 10,
        'truncated': 0, 'preflight_wall_seconds': time.perf_counter()-started,
        'held_out_test': False, 'training_executed': False, 'inference_executed': False,
        'order_sensitivity_note': 'Reversal changes window composition and position; neither isolates position alone.'})
    atomic_json(args.root/'freeze-preparation.json', {'files': {p.relative_to(args.root).as_posix(): sha256(p)
        for p in sorted(args.root.rglob('*')) if p.is_file()}})
    return {'freeze_preparation_sha256': sha256(args.root/'freeze-preparation.json'), 'queries': len(pools)}


def validate_result(row, pool, expected_window, config, config_id, qid):
    expected = expected_window['input_order']
    actual = [r['passage_id'] for r in row['ranking']]
    if (row['case_id'] != qid or row['config_id'] != config_id or row['config_hash'] != digest(config)
            or row['candidate_pool_hash'] != pool['candidate_pool_hash'] or row['status'] != 'ok'
            or len(actual) != len(expected) or set(actual) != set(expected) or len(set(actual)) != len(actual)
            or row['input_order'] != expected or type(row['truncated_passages']) is not int
            or row['truncated_passages'] != 0
            or any(type(n) is not int for n in [*row['window_sizes'], *row['window_tokens']])
            or row['window_sizes'] != expected_window['window_sizes']
            or row['window_tokens'] != expected_window['window_tokens']
            or len(row['window_weights']) != len(row['window_sizes'])
            or any(not finite(w) or not 0 <= w <= 1 for w in row['window_weights'])
            or not finite(row['wall_seconds']) or row['wall_seconds'] < 0
            or type(row['peak_vram_bytes']) is not int or row['peak_vram_bytes'] <= 0
            or any(not finite(r['score']) or not -1.001 <= r['score'] <= 1.001 for r in row['ranking'])):
        raise ValueError('Jina candidate, window, score or runtime identity differs')
    positions = {pid: i for i, pid in enumerate(expected)}
    if actual != [r['passage_id'] for r in sorted(row['ranking'], key=lambda r: (-r['score'], positions[r['passage_id']]))]:
        raise ValueError('Jina ordering differs from scores and stable input-order ties')


def rank(args):
    pinned_files(args.root/'freeze-preparation.json', args.pin)
    prep = json.loads((args.root/'preparation.json').read_text())
    if runtime_versions() != prep['runtime_versions']:
        raise ValueError('Runtime changed')
    dataset, pools, source_hash = load_source(Path(prep['source_root']), SOURCE_PIN)
    pinned_files(Path(prep['split_root'])/'freeze.json', SPLIT_PIN)
    dataset, pools = partition(dataset, pools, json.loads((Path(prep['split_root'])/'split.json').read_text()))
    if (dataset != json.loads((args.root/'dataset.json').read_text()) or source_hash != prep['source_run_hash']
            or any(pool != json.loads((args.root/'pools'/f'{cid}.json').read_text()) for cid, pool in pools.items())
            or {n: sha256(p) for n, p in code_closure(Path(__file__)).items()} != prep['code']):
        raise ValueError('Prepared source or executing code differs')
    checkpoint = Path(prep['checkpoint'])
    if {p.name: sha256(p) for p in checkpoint.iterdir() if p.is_file()} != prep['checkpoint_files']:
        raise ValueError('Checkpoint changed')
    arm = 'JINA-REVERSE' if args.reverse else 'JINA'
    receipt = args.root/f'execution-{arm}.json'
    if receipt.exists() or (args.root/'rankings'/arm).exists():
        raise FileExistsError('Preserve prior run; recovery needs explicit new receipt')
    command = [sys.executable, '-I', '-B', '-c',
               'import sys,runpy;sys.path.insert(0,sys.argv.pop(1));runpy.run_module("run_legal_jina_diagnostic",run_name="__main__")',
               str(args.root/'code'), '--root', str(args.root), '--checkpoint', str(checkpoint)]
    if args.reverse:
        command.append('--reverse')
    started = time.perf_counter()
    env = {'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1', 'TOKENIZERS_PARALLELISM': 'false',
           'OMP_NUM_THREADS': '4', 'OPENBLAS_NUM_THREADS': '1'}
    with (args.root/f'rank-{arm}.log').open('x') as log:
        proc = subprocess.run(command, cwd='/tmp', env={**os.environ, **env}, stdout=log, stderr=subprocess.STDOUT, check=False)
    atomic_json(receipt, {'argv': command, 'environment_overrides': env, 'returncode': proc.returncode,
                         'preparation_pin': args.pin, 'wall_seconds': time.perf_counter()-started})
    if proc.returncode:
        raise RuntimeError('Jina execution failed; preserve outputs and inspect log')
    pinned_files(args.root/'freeze-preparation.json', args.pin)
    config = json.loads((args.root/f'manifest-rank-{arm}.json').read_text())
    if digest(config) != digest(prep['rank_configs'][arm]):
        raise ValueError('Actual manifest must match the complete prospective configuration')
    if (config['revision'] != REVISION or config['code_sha256'] != prep['code']['run_legal_jina_diagnostic.py']
            or config['dataset_version'] != dataset['dataset_version'] or config['checkpoint_files'] != prep['checkpoint_files']
            or config['device'] != 'cuda' or config['dtype'] != 'float16'
            or config['max_window_tokens'] != 4096 or config['max_documents_per_window'] != 10
            or config['truncation'] is not False or config['candidate_order'] != ('reversed_pool' if args.reverse else 'pool')):
        raise ValueError('Actual Jina configuration differs')
    expected = json.loads((args.root/'preflight.json').read_text())[arm]
    if {p.stem for p in (args.root/'rankings'/arm).glob('*.json')} != set(pools):
        raise ValueError('Incomplete query set')
    for window in expected:
        cid = window['case_id']
        validate_result(json.loads((args.root/'rankings'/arm/f'{cid}.json').read_text()), pools[cid], window, config, arm, cid)
    atomic_json(args.root/f'completion-{arm}.json', {'status': 'Verified', 'queries': len(pools),
        'pairs': prep['pairs_per_order'], 'zero_truncation': True, 'legal_quality_evaluated': False,
        'preparation_pin': args.pin, 'manifest_sha256': sha256(args.root/f'manifest-rank-{arm}.json')})
    names = [f'completion-{arm}.json', f'execution-{arm}.json', f'manifest-rank-{arm}.json',
             f'load-{arm}.json', f'rank-{arm}.log', 'freeze-preparation.json']
    names += [p.relative_to(args.root).as_posix() for p in sorted((args.root/'rankings'/arm).glob('*.json'))]
    atomic_json(args.root/f'freeze-{arm}.json', {'files': {n: sha256(args.root/n) for n in names}})
    return {'status': 'Verified', 'arm': arm, 'queries': len(pools), 'freeze': sha256(args.root/f'freeze-{arm}.json')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['prepare', 'rank'])
    parser.add_argument('--root', type=Path, required=True)
    for name in ('source', 'split', 'checkpoint', 'reference-manifest'):
        parser.add_argument('--'+name, type=Path)
    parser.add_argument('--pin')
    parser.add_argument('--reverse', action='store_true')
    args = parser.parse_args()
    print(json.dumps(prepare(args) if args.stage == 'prepare' else rank(args)))
