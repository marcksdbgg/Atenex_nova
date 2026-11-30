"""Freeze source-only pilot RRF pools and locally preflight Qwen reranking.

Preparation never loads weights. The separate rank command launches the frozen
legacy QWEN producer only after checking source membership, code and tokenizer.
"""

import argparse
import ast
import importlib.metadata
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from build_legal_dev_experiment import QWEN_REV
from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_e0_hybrid_bge import convert_pool, finite, validate_dataset
from run_legal_dev_experiment import INSTRUCTION, PREFIX, SUFFIX

MODEL = 'Qwen/Qwen3-Reranker-0.6B'
REVISION = 'e61197ed45024b0ed8a2d74b80b4d909f1255473'
ARM = 'PILOT-HYBRID-QWEN'
BASE_ARMS = ('E0-BM25', 'E0-DENSE', 'E0-HYBRID')
TOKENIZER_FILES = {'config.json', 'tokenizer.json', 'tokenizer_config.json',
                   'vocab.json', 'merges.txt', 'special_tokens_map.json',
                   'added_tokens.json', 'chat_template.jinja'}
OFFLINE = {'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1',
           'TOKENIZERS_PARALLELISM': 'false', 'OMP_NUM_THREADS': '1',
           'OPENBLAS_NUM_THREADS': '1'}


def rank_config():
    if QWEN_REV != REVISION:
        raise ValueError('Producer QWEN revision differs')
    return {'config_id': 'QWEN', 'model': MODEL, 'revision': REVISION,
        'license': 'apache-2.0', 'dtype': 'float16', 'device': 'cuda',
        'batch_size': 4, 'max_length': 1024,
        'truncation': 'forbidden; fail if over limit', 'instruction': INSTRUCTION,
        'prefix': PREFIX, 'suffix': SUFFIX}


def code_closure(entry):
    """All recursive local script imports, including the separate producer."""
    directory = entry.resolve().parent
    pending, found = [entry.resolve(), directory / 'run_legal_dev_experiment.py'], set()
    while pending:
        path = pending.pop()
        if path in found:
            continue
        found.add(path)
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
            modules = [node.module] if isinstance(node, ast.ImportFrom) else (
                [a.name for a in node.names] if isinstance(node, ast.Import) else [])
            for module in modules:
                candidate = directory / ((module or '').split('.')[0] + '.py')
                if candidate.is_file():
                    pending.append(candidate.resolve())
    return {p.name: p for p in sorted(found)}


def load_source(source, pin):
    files = pinned_files(source / 'freeze.json', pin)['files']
    headers = {'dataset.json', 'manifest.json', 'completion.json'}
    if not headers <= files.keys():
        raise ValueError('Source headers missing from frozen membership')
    dataset = json.loads((source / 'dataset.json').read_text())
    ids = validate_dataset(dataset)
    manifest = json.loads((source / 'manifest.json').read_text())
    completion = json.loads((source / 'completion.json').read_text())
    expected = {f'rankings/{arm}/{q["id"]}.json'
                for arm in BASE_ARMS for q in dataset['cases']}
    actual = {p.relative_to(source).as_posix() for p in (source / 'rankings').glob('*/*.json')}
    required = expected | {'dataset.json', 'manifest.json'}
    if (actual != expected or not expected <= files.keys()
            or completion['status'] != 'Verified' or completion['run_hash'] != digest(manifest)
            or completion['rankings'] != len(expected)
            or not required <= completion['files'].keys()
            or any(files.get(n) != h for n, h in completion['files'].items())
            or manifest['dataset_sha256'] != files['dataset.json']
            or manifest['questions'] != len(dataset['cases'])
            or manifest['passages'] != len(ids) or manifest['limit'] != 100
            or manifest['arms'] != list(BASE_ARMS) or manifest['truncate'] is not False
            or manifest['rrf_k'] != 60
            or manifest['ties'] != 'original flat source/offset order'
            or any(files.get('code/' + n) != h for n, h in manifest['code'].items())):
        raise ValueError('Source completion, configuration or frozen membership differs')
    pools = {q['id']: convert_pool(json.loads((source / 'rankings/E0-HYBRID' /
        (q['id'] + '.json')).read_text()), q['id'], digest(manifest), ids)
        for q in dataset['cases']}
    return dataset, pools, digest(manifest)


def tokenizer_assets():
    """Resolve only an existing exact revision; never fetch or load model weights."""
    from huggingface_hub import try_to_load_from_cache

    # The local model snapshot may omit unrelated repository files. Resolving
    # individual tokenizer files is offline and does not demand a full download.
    cached = {n: try_to_load_from_cache(MODEL, n, revision=REVISION) for n in TOKENIZER_FILES}
    files = {n: Path(p) for n, p in cached.items() if isinstance(p, str) and Path(p).is_file()}
    if not {'config.json', 'tokenizer.json', 'tokenizer_config.json',
            'vocab.json', 'merges.txt'} <= files.keys():
        raise ValueError('Exact local QWEN tokenizer assets incomplete')
    return files


def runtime_versions():
    return {name: importlib.metadata.version(name)
            for name in ('transformers', 'tokenizers', 'huggingface-hub', 'torch')}


def preflight(dataset, pools, tokenizer):
    """Same untruncated prefix/body/suffix inputs as the frozen QWEN producer."""
    prefix = tokenizer.encode(PREFIX, add_special_tokens=False)
    suffix = tokenizer.encode(SUFFIX, add_special_tokens=False)
    passages = {p['id']: p['text'] for p in dataset['passages']}
    rows, all_lengths = [], []
    for q in dataset['cases']:
        pool = pools[q['id']]
        ids = [c['passage_id'] for c in pool['candidates']]
        bodies = [f'<Instruct>: {INSTRUCTION}\n<Query>: {q["question"]}\n<Document>: {passages[pid]}'
                  for pid in ids]
        encoded = tokenizer(bodies, add_special_tokens=False, truncation=False)['input_ids']
        lengths = [len(prefix) + len(body) + len(suffix) for body in encoded]
        if (len(lengths) != len(ids) or any(type(n) is not int or not 0 < n <= 1024 for n in lengths)):
            raise ValueError('QWEN input exceeds 1024; no truncation or pool filtering permitted')
        all_lengths.extend(lengths)
        rows.append({'case_id': q['id'], 'candidate_pool_hash': pool['candidate_pool_hash'],
                     'passage_ids': ids, 'input_lengths': lengths})
    return {'status': 'Verified', 'model': MODEL, 'revision': REVISION,
        'template_sha256': digest({'instruction': INSTRUCTION, 'prefix': PREFIX, 'suffix': SUFFIX}),
        'prefix_token_ids': prefix, 'suffix_token_ids': suffix,
        'yes_token_id': tokenizer.convert_tokens_to_ids('yes'),
        'no_token_id': tokenizer.convert_tokens_to_ids('no'),
        'pairs': len(all_lengths), 'minimum': min(all_lengths), 'maximum': max(all_lengths),
        'truncated': 0, 'rows': rows}


def prepare(source, pin, output):
    started, start_clock = datetime.now(UTC).isoformat(), time.perf_counter()
    if output.exists():
        raise FileExistsError('Preserve previous complete or partial preparation')
    rank_config()
    dataset, pools, source_run = load_source(source, pin)
    # All source checks happen before even importing the tokenizer runtime.
    from transformers import AutoTokenizer

    assets = tokenizer_assets()
    asset_hashes = {n: sha256(p) for n, p in assets.items()}
    tokenizer = AutoTokenizer.from_pretrained(str(assets['config.json'].parent),
        local_files_only=True, padding_side='left')
    lengths = preflight(dataset, pools, tokenizer)
    code = code_closure(Path(__file__))
    code_hashes = {n: sha256(p) for n, p in code.items()}
    # Recheck bytes before writing a successful preparation.
    dataset2, pools2, source_run2 = load_source(source, pin)
    if (dataset2 != dataset or pools2 != pools or source_run2 != source_run
            or {n: sha256(p) for n, p in assets.items()} != asset_hashes):
        raise ValueError('Source or tokenizer changed during preparation')
    output.mkdir(parents=True)
    (output / 'dataset.json').write_bytes((source / 'dataset.json').read_bytes())
    for qid, pool in pools.items():
        atomic_json(output / 'pools' / (qid + '.json'), pool)
    for name, path in code.items():
        target = output / 'code' / name
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(path.read_bytes())
    for name, path in assets.items():
        target = output / 'tokenizer' / name
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(path.read_bytes())
    atomic_json(output / 'tokenizer-preflight.json', lengths)
    test = Path(__file__).parent / 'tests/test_prepare_legal_pilot_qwen.py'
    shutil.copyfile(test, output / 'test_prepare_legal_pilot_qwen.py')
    atomic_json(output / 'preparation.json', {
        'status': 'Verified', 'arm': ARM, 'source_root': str(source.resolve()),
        'source_freeze_sha256': pin, 'source_run_hash': source_run,
        'dataset_sha256': sha256(source / 'dataset.json'), 'rank_config': rank_config(),
        'queries': len(pools), 'passages': len(dataset['passages']), 'pairs': lengths['pairs'],
        'code': code_hashes, 'tokenizer_files': asset_hashes, 'runtime_versions': runtime_versions(),
        'gold_read': False, 'held_out': False, 'inference_executed': False,
        'generation_executed': False, 'quality_evaluated': False,
        'reference_origin_note': 'Known pilot development and previously reviewed corpus; no labels, answers or evidence spans supplied to ranker. Legacy producer reference_origin is agent_reviewed.',
        'policy': 'Exact full RRF top100 pools; no filtering, expansion, temporal selection or truncation. Ties retain RRF position.',
        'started_at': started, 'elapsed_seconds': time.perf_counter() - start_clock})
    files = {p.relative_to(output).as_posix(): sha256(p)
             for p in sorted(output.rglob('*')) if p.is_file()}
    for n, h in code_hashes.items():
        if files['code/' + n] != h:
            raise ValueError('Code changed while copying; preserve partial preparation')
    for n, h in asset_hashes.items():
        if files['tokenizer/' + n] != h:
            raise ValueError('Tokenizer changed while copying; preserve partial preparation')
    atomic_json(output / 'freeze-preparation.json', {'status': 'Verified', 'files': files})
    return sha256(output / 'freeze-preparation.json')


def validate_preparation(root, pin):
    frozen = pinned_files(root / 'freeze-preparation.json', pin)
    files = frozen['files']
    if not {'dataset.json', 'preparation.json', 'tokenizer-preflight.json',
            'test_prepare_legal_pilot_qwen.py'} <= files.keys():
        raise ValueError('Preparation headers missing from frozen membership')
    prep = json.loads((root / 'preparation.json').read_text())
    if (prep['status'] != 'Verified' or prep['arm'] != ARM
            or prep['rank_config'] != rank_config() or prep['gold_read'] is not False
            or prep['runtime_versions'] != runtime_versions()):
        raise ValueError('Prepared QWEN configuration or runtime differs')
    dataset, pools, source_run = load_source(Path(prep['source_root']), prep['source_freeze_sha256'])
    expected_pools = {'pools/' + qid + '.json' for qid in pools}
    actual_pools = {p.relative_to(root).as_posix() for p in (root / 'pools').glob('*.json')}
    closure = code_closure(Path(__file__))
    current = {n: sha256(p) for n, p in closure.items()}
    required = expected_pools | {'code/' + n for n in current} | {
        'tokenizer/' + n for n in prep['tokenizer_files']}
    if (not required <= files.keys() or actual_pools != expected_pools
            or prep['code'] != current or any(files.get('code/' + n) != h for n, h in current.items())
            or prep['source_run_hash'] != source_run
            or prep['dataset_sha256'] != files['dataset.json']
            or files['dataset.json'] != sha256(Path(prep['source_root']) / 'dataset.json')
            or prep['queries'] != len(pools) or prep['passages'] != len(dataset['passages'])
            or json.loads((root / 'dataset.json').read_text()) != dataset
            or any(json.loads((root / 'pools' / (qid + '.json')).read_text()) != pool
                   for qid, pool in pools.items())):
        raise ValueError('Preparation code, dataset, source membership or RRF pools differ')
    assets = tokenizer_assets()
    if ({n: sha256(p) for n, p in assets.items()} != prep['tokenizer_files']
            or any(files.get('tokenizer/' + n) != h for n, h in prep['tokenizer_files'].items())):
        raise ValueError('Cached/frozen QWEN tokenizer changed')
    # Recompute every pair on CPU before the producer can import/load a model.
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(root / 'tokenizer'),
        local_files_only=True, padding_side='left')
    lengths = preflight(dataset, pools, tokenizer)
    if (lengths != json.loads((root / 'tokenizer-preflight.json').read_text())
            or lengths['pairs'] != prep['pairs']):
        raise ValueError('QWEN preflight lengths or template changed')
    return frozen, dataset, pools, lengths


def expected_manifest(root, dataset):
    return {'plan_revision': 'AJ-plan-v2', 'experiment_id': root.name,
        'dataset_version': dataset['dataset_version'], 'snapshot_id': dataset['snapshot_id'],
        'generation_id': dataset['generation_id'], 'split': 'development',
        'reference_origin': 'agent_reviewed', 'config': rank_config(),
        'code': {n: sha256(root / 'code' / n)
                 for n in ('run_legal_dev_experiment.py', 'legal_experiment_core.py')}}


def validate_rank(row, pool, qid, run_hash, lengths):
    expected = [c['passage_id'] for c in pool['candidates']]
    ranking = row['ranking']
    actual = [r['passage_id'] for r in ranking]
    if (row['case_id'] != qid or row['config_id'] != 'QWEN' or row['status'] != 'ok'
            or row['run_hash'] != run_hash or pool['case_id'] != qid
            or pool['candidate_pool_hash'] != digest(pool['candidates'])
            or row['candidate_pool_hash'] != pool['candidate_pool_hash']
            or len(actual) != len(expected) or set(actual) != set(expected)
            or len(set(actual)) != len(actual) or type(row['truncated_candidates']) is not int
            or row['truncated_candidates'] != 0 or row['input_lengths'] != lengths
            or any(type(n) is not int or not 0 < n <= 1024 for n in row['input_lengths'])
            or any(not finite(r['score']) or not 0 <= r['score'] <= 1 for r in ranking)):
        raise ValueError('QWEN output identity, complete pool, scores or exact lengths differ')
    order = {pid: i for i, pid in enumerate(expected)}
    if actual != [r['passage_id'] for r in sorted(ranking, key=lambda r: (-r['score'], order[r['passage_id']]))]:
        raise ValueError('QWEN ties must retain original RRF position')


def execute(root, pin):
    if any((root / n).exists() for n in ('completion.json', 'rank.log', 'rankings', 'manifest-rank-QWEN.json')):
        raise FileExistsError('Preserve complete or failed rank attempts; no implicit resume')
    frozen, dataset, pools, lengths = validate_preparation(root, pin)
    receipt = {'started_at': datetime.now(UTC).isoformat(), 'preparation_pin': pin,
               'runner_sha256': sha256(Path(__file__)), 'status': 'failed', 'inference_executed': None}
    start = time.perf_counter()
    try:
        code = root / 'code'
        bootstrap = ('import runpy,sys;sys.path.insert(0,sys.argv.pop(1));'
                     'runpy.run_path(sys.argv.pop(1),run_name="__main__")')
        command = [sys.executable, '-I', '-B', '-c', bootstrap, str(code),
            str(code / 'run_legal_dev_experiment.py'), 'rank', '--root', str(root),
            '--config', 'QWEN', '--batch-size', '4']
        with (root / 'rank.log').open('x') as log:
            proc = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT,
                env={**os.environ, **OFFLINE}, check=False)
        receipt['returncode'] = proc.returncode
        if proc.returncode:
            raise RuntimeError('QWEN subprocess failed; retained log/raw ranking failure is authoritative')
        validate_preparation(root, pin)
        manifest = json.loads((root / 'manifest-rank-QWEN.json').read_text())
        if manifest != expected_manifest(root, dataset):
            raise ValueError('QWEN producer manifest differs from prepared protocol')
        expected = {q['id'] for q in dataset['cases']}
        if {p.stem for p in (root / 'rankings/QWEN').glob('*.json')} != expected:
            raise ValueError('QWEN ranking factorial differs')
        length_rows = {r['case_id']: r['input_lengths'] for r in lengths['rows']}
        for qid in expected:
            validate_rank(json.loads((root / 'rankings/QWEN' / (qid + '.json')).read_text()),
                          pools[qid], qid, digest(manifest), length_rows[qid])
        receipt.update(status='Verified', rankings=len(expected), pairs=lengths['pairs'],
                       run_hash=digest(manifest), inference_executed=True)
    except Exception as exc:
        receipt['error'] = type(exc).__name__ + ': ' + str(exc)
        raise
    finally:
        receipt.update(finished_at=datetime.now(UTC).isoformat(), elapsed_seconds=time.perf_counter() - start)
        atomic_json(root / 'completion.json', receipt)
    files = dict(frozen['files'])
    for p in [root / 'freeze-preparation.json', root / 'completion.json', root / 'rank.log',
              root / 'manifest-rank-QWEN.json', *sorted((root / 'rankings/QWEN').glob('*.json'))]:
        files[p.relative_to(root).as_posix()] = sha256(p)
    atomic_json(root / 'freeze.json', {'status': 'Verified', 'files': files})
    return sha256(root / 'freeze.json')


def load_ranked(root, pin):
    """Return (source-only dataset, {query_id: ordered passage_id/score records}).

    Consumes only a completed, fully pinned run; scores retain the original RRF
    tie order. No model inference is performed by this consumer.
    """
    files = pinned_files(root / 'freeze.json', pin)['files']
    required = {'freeze-preparation.json', 'completion.json', 'rank.log',
                'manifest-rank-QWEN.json'}
    if not required <= files.keys():
        raise ValueError('Final QWEN headers missing from frozen membership')
    frozen, dataset, pools, lengths = validate_preparation(root, files['freeze-preparation.json'])
    if any(files.get(n) != h for n, h in frozen['files'].items()):
        raise ValueError('Final freeze omits or changes prepared members')
    manifest = json.loads((root / 'manifest-rank-QWEN.json').read_text())
    completion = json.loads((root / 'completion.json').read_text())
    expected = {'rankings/QWEN/' + qid + '.json' for qid in pools}
    actual = {p.relative_to(root).as_posix() for p in (root / 'rankings').glob('*/*.json')}
    if (not expected <= files.keys() or actual != expected
            or manifest != expected_manifest(root, dataset)
            or completion['status'] != 'Verified' or completion['run_hash'] != digest(manifest)
            or completion['rankings'] != len(pools) or completion['pairs'] != lengths['pairs']
            or completion['preparation_pin'] != files['freeze-preparation.json']
            or completion['inference_executed'] is not True):
        raise ValueError('Final QWEN completion, protocol or ranking membership differs')
    length_rows = {r['case_id']: r['input_lengths'] for r in lengths['rows']}
    ranked = {}
    for qid, pool in pools.items():
        row = json.loads((root / 'rankings/QWEN' / (qid + '.json')).read_text())
        validate_rank(row, pool, qid, digest(manifest), length_rows[qid])
        ranked[qid] = row['ranking']
    return dataset, ranked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'rank', 'inspect'))
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--pin', required=True)
    parser.add_argument('--source', type=Path)
    args = parser.parse_args()
    if args.stage == 'prepare':
        if args.source is None:
            parser.error('--source required for preparation')
        print(prepare(args.source.resolve(), args.pin, args.root.resolve()))
    elif args.stage == 'rank':
        print(execute(args.root.resolve(), args.pin))
    else:
        _, dataset, pools, lengths = validate_preparation(args.root.resolve(), args.pin)
        print(json.dumps({'status': 'Verified', 'queries': len(dataset['cases']),
            'pools': len(pools), 'pairs': lengths['pairs'], 'minimum': lengths['minimum'],
            'maximum': lengths['maximum'], 'inference_executed': False}))


if __name__ == '__main__':
    main()
