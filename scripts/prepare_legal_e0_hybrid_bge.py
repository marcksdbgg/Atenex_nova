"""Freeze and rerank the existing E0 RRF pools, without reading answer labels."""

import argparse
import json
import math
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from build_legal_dev_experiment import BGE_REV
from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256

CODE = ('prepare_legal_e0_hybrid_bge.py', 'run_legal_dev_experiment.py',
        'build_legal_dev_experiment.py', 'compile_legal_temporal_registry.py',
        'legal_experiment_core.py', 'prepare_legal_corpus.py',
        'audit_research_corpus.py', 'reconcile_legal_catalog.py')


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_dataset(dataset):
    if set(dataset) != {'schema_version', 'snapshot_id', 'generation_id', 'cases',
                        'passages', 'query_inputs', 'dataset_version'}:
        raise ValueError('Unexpected candidate dataset fields')
    if dataset['dataset_version'] != 'e0-candidates-' + digest({
            k: v for k, v in dataset.items() if k != 'dataset_version'}):
        raise ValueError('Candidate dataset identity changed')
    cases = dataset['cases']
    if not cases or len({q['id'] for q in cases}) != len(cases):
        raise ValueError('Missing or duplicate queries')
    for q in cases:
        if (set(q) != {'id', 'question'} or any(not isinstance(v, str) or not v.strip()
                for v in q.values()) or any(c in q['id'] for c in '/\\') or q['id'] in {'.', '..'}):
            raise ValueError('Only safe question IDs and question text permitted')
    passages = dataset['passages']
    ids = {p['id'] for p in passages}
    if not passages or len(ids) != len(passages):
        raise ValueError('Missing or duplicate passages')
    fields = {'id', 'document_id', 'source_sha256', 'extraction_sha256', 'version_id',
              'start', 'end', 'text', 'page_start', 'page_end'}
    for p in passages:
        if (set(p) != fields or p['id'] != 'p-' + digest({k: v for k, v in p.items() if k != 'id'})[:20]
                or p['version_id'] != p['source_sha256']):
            raise ValueError('Flat documentary passage identity differs')
    return [p['id'] for p in passages]


def convert_pool(row, query_id, run_hash, ids):
    if not isinstance(ids, (list, tuple)) or len(set(ids)) != len(ids):
        raise ValueError('RRF requires the unique original corpus order')
    positions = {pid: index for index, pid in enumerate(ids)}
    ranking = row['ranking']
    actual = [x['passage_id'] for x in ranking]
    if (row['case_id'] != query_id or row['config_id'] != 'E0-HYBRID'
            or row['run_hash'] != run_hash or len(actual) != min(100, len(ids))
            or len(set(actual)) != len(actual) or not set(actual) <= positions.keys()
            or any(not finite(x[k]) for x in ranking for k in ('score', 'bm25', 'dense'))
            or actual != [x['passage_id'] for x in sorted(ranking, key=lambda x: (-x['score'], positions[x['passage_id']]))]):
        raise ValueError('Frozen RRF identity, scores, membership or ordering differs')
    candidates = [{'passage_id': x['passage_id'], 'rrf': x['score'],
                   'bm25': x['bm25'], 'dense': x['dense']} for x in ranking]
    return {'case_id': query_id, 'run_hash': run_hash,
            'candidate_pool_hash': digest(candidates), 'candidates': candidates}


def prepare(source, pin, output):
    if output.exists():
        raise FileExistsError('Preserve previous preparation')
    frozen = pinned_files(source / 'freeze.json', pin)['files']
    manifest = json.loads((source / 'manifest.json').read_text())
    completion = json.loads((source / 'completion.json').read_text())
    dataset = json.loads((source / 'dataset.json').read_text())
    ids = validate_dataset(dataset)
    required = {'manifest.json', 'completion.json', 'dataset.json'} | {
        'rankings/E0-HYBRID/' + q['id'] + '.json' for q in dataset['cases']}
    if (not required <= set(frozen) or completion['status'] != 'Verified'
            or completion['run_hash'] != digest(manifest)
            or manifest['dataset_sha256'] != sha256(source / 'dataset.json')):
        raise ValueError('Source completion or frozen membership differs')
    for name, checksum in completion['files'].items():
        if frozen.get(name) != checksum:
            raise ValueError('Completion is not bound by source freeze')
    pools = {q['id']: convert_pool(json.loads((source / 'rankings/E0-HYBRID' /
                 (q['id'] + '.json')).read_text()), q['id'], digest(manifest), ids)
             for q in dataset['cases']}
    output.mkdir(parents=True)
    (output / 'dataset.json').write_bytes((source / 'dataset.json').read_bytes())
    for qid, pool in pools.items():
        atomic_json(output / 'pools' / (qid + '.json'), pool)
    for name in CODE:
        target = output / 'code' / name
        target.parent.mkdir(exist_ok=True)
        target.write_bytes((Path(__file__).parent / name).read_bytes())
    atomic_json(output / 'preparation.json', {
        'status': 'Verified', 'source_root': str(source.resolve()), 'source_freeze_sha256': pin,
        'source_run_hash': digest(manifest), 'arm': 'E0-HYBRID-BGE',
        'model': 'BAAI/bge-reranker-v2-m3', 'revision': BGE_REV,
        'config': {'batch_size': 4, 'dtype': 'float16', 'device': 'cuda', 'max_length': 1024},
        'queries': len(pools), 'passages': len(ids), 'gold_read': False,
        'policy': 'Exact RRF top100 order and membership; no filtering, expansion or truncation.',
        'reference_origin_note': 'Legacy rank manifest says agent_reviewed; ranking receives only question text and flat passages.',
        'generation_executed': False, 'quality_evaluated': False})
    files = {str(p.relative_to(output)): sha256(p) for p in output.rglob('*') if p.is_file()}
    atomic_json(output / 'freeze-preparation.json', {'status': 'Verified', 'files': files})
    print(sha256(output / 'freeze-preparation.json'))


def validate_rank(row, pool, qid, run_hash):
    expected = [x['passage_id'] for x in pool['candidates']]
    actual = [x['passage_id'] for x in row['ranking']]
    if (pool['candidate_pool_hash'] != digest(pool['candidates']) or pool['case_id'] != qid
            or row['case_id'] != qid or row['config_id'] != 'BGE' or row['run_hash'] != run_hash
            or row['candidate_pool_hash'] != pool['candidate_pool_hash'] or row['status'] != 'ok'
            or len(actual) != len(expected) or set(actual) != set(expected)
            or len(set(actual)) != len(actual) or row['truncated_candidates'] != 0
            or len(row['input_lengths']) != len(expected)
            or any(type(x) is not int or not 0 < x <= 1024 for x in row['input_lengths'])
            or any(not finite(x['score']) for x in row['ranking'])):
        raise ValueError('BGE output does not cover the frozen candidate pool')
    order = {pid: i for i, pid in enumerate(expected)}
    if actual != [x['passage_id'] for x in sorted(row['ranking'],
                                                key=lambda x: (-x['score'], order[x['passage_id']]))]:
        raise ValueError('BGE score or tie ordering differs')


def execute(root, pin):
    if (root / 'completion.json').exists() or (root / 'rank.log').exists():
        raise FileExistsError('Preserve completed or failed attempts')
    frozen = pinned_files(root / 'freeze-preparation.json', pin)
    dataset = json.loads((root / 'dataset.json').read_text())
    validate_dataset(dataset)
    prep = json.loads((root / 'preparation.json').read_text())
    pinned_files(Path(prep['source_root']) / 'freeze.json', prep['source_freeze_sha256'])
    receipt = {'started_at': datetime.now(UTC).isoformat(), 'preparation_pin': pin,
               'runner_sha256': sha256(Path(__file__)), 'status': 'failed'}
    try:
        with (root / 'rank.log').open('x') as log:
            proc = subprocess.run([sys.executable, str(root / 'code/run_legal_dev_experiment.py'),
                'rank', '--root', str(root), '--config', 'BGE', '--batch-size', '4'],
                stdout=log, stderr=subprocess.STDOUT, check=False)
        receipt['returncode'] = proc.returncode
        if proc.returncode:
            raise RuntimeError('BGE subprocess failed; inspect retained log')
        pinned_files(root / 'freeze-preparation.json', pin)
        rank_manifest = json.loads((root / 'manifest-rank-BGE.json').read_text())
        if (rank_manifest['config']['revision'] != BGE_REV
                or rank_manifest['dataset_version'] != dataset['dataset_version']):
            raise ValueError('Unexpected BGE manifest')
        expected = {q['id'] for q in dataset['cases']}
        if {p.stem for p in (root / 'rankings/BGE').glob('*.json')} != expected:
            raise ValueError('BGE query factorial differs')
        for qid in expected:
            validate_rank(json.loads((root / 'rankings/BGE' / (qid + '.json')).read_text()),
                          json.loads((root / 'pools' / (qid + '.json')).read_text()), qid, digest(rank_manifest))
        receipt.update(status='Verified', rankings=len(expected), run_hash=digest(rank_manifest))
    except Exception as exc:
        receipt['error'] = type(exc).__name__ + ': ' + str(exc)
        raise
    finally:
        receipt['finished_at'] = datetime.now(UTC).isoformat()
        atomic_json(root / 'completion.json', receipt)
    files = dict(frozen['files'])
    for p in [root / 'freeze-preparation.json', root / 'completion.json', root / 'rank.log',
              root / 'manifest-rank-BGE.json', *sorted((root / 'rankings/BGE').glob('*.json'))]:
        files[str(p.relative_to(root))] = sha256(p)
    atomic_json(root / 'freeze.json', {'status': 'Verified', 'files': files})
    print(sha256(root / 'freeze.json'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'rank'))
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--pin', required=True)
    parser.add_argument('--source', type=Path)
    args = parser.parse_args()
    if args.stage == 'prepare':
        if args.source is None:
            parser.error('--source required for preparation')
        prepare(args.source, args.pin, args.root)
    else:
        execute(args.root, args.pin)
