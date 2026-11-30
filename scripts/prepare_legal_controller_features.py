"""Freeze cheap pre-reranking observations without reading labels or reranker outputs."""

import argparse
import json
import math
import re
import statistics
import time
from pathlib import Path

from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import digest
from pack_legal_e0_baselines import validated_roots
from pack_legal_pilot_baselines import code_closure
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_e0_hybrid_bge import validate_dataset
from run_legal_e0_baseline_retrieval import ARMS

SCHEMA = 'legal-controller-observations-v1'
UNKNOWN = ('normative_version_count', 'fact_date_resolved', 'date_ambiguous',
           'pending_reference_count', 'exception_count', 'extraction_quality')


def load_base(root, pin):
    files = pinned_files(root / 'freeze.json', pin)['files']
    headers = {'dataset.json', 'manifest.json', 'completion.json'}
    if not headers <= files.keys():
        raise ValueError('Source headers absent from pinned membership')
    dataset = json.loads((root / 'dataset.json').read_text())
    ids = validate_dataset(dataset)
    manifest = json.loads((root / 'manifest.json').read_text())
    completion = json.loads((root / 'completion.json').read_text())
    expected = {f'rankings/{arm}/{q["id"]}.json' for q in dataset['cases'] for arm in ARMS}
    actual = {p.relative_to(root).as_posix() for p in (root / 'rankings').glob('*/*.json')}
    if (not expected <= files.keys() or actual != expected
            or completion['status'] != 'Verified' or completion['run_hash'] != digest(manifest)
            or completion['rankings'] != len(expected)
            or manifest['dataset_sha256'] != files['dataset.json']
            or not expected.union(headers - {'completion.json'}) <= completion['files'].keys()
            or any(files.get(n) != h for n, h in completion['files'].items())
            or any(files.get('code/' + n) != h for n, h in manifest['code'].items())):
        raise ValueError('Source completion, factorial or code binding differs')
    positions = {pid: i for i, pid in enumerate(ids)}
    rows = {}
    for q in dataset['cases']:
        rows[q['id']] = {}
        for arm in ARMS:
            row = json.loads((root / f'rankings/{arm}/{q["id"]}.json').read_text())
            order = validated_roots(row, q['id'], arm, digest(manifest), set(ids))
            if (order != [x['passage_id'] for x in sorted(row['ranking'],
                    key=lambda x: (-x['score'], positions[x['passage_id']]))]
                    or any(type(x[k]) not in (int, float) or not math.isfinite(x[k])
                           for x in row['ranking'] for k in ('score', 'bm25', 'dense'))):
                raise ValueError('Nonfinite score or wrong source-order tie')
            rows[q['id']][arm] = row
    return dataset, rows


def observe(query, rows, passages):
    if set(query) != {'id', 'question'} or set(rows) != set(ARMS):
        raise ValueError('Only question text and three pre-reranking arms are eligible')
    features = {key: None for key in UNKNOWN}
    features['query_characters'] = len(query['question'])
    features['query_word_count'] = len(re.findall(r'\w+', query['question']))
    # This syntactic count deliberately makes no assertion about the operative fact date.
    features['numeric_date_pattern_count'] = len(re.findall(
        r'\b(?:\d{1,2}[-/]\d{1,2}[-/]\d{4}|\d{4}-\d{2}-\d{2})\b', query['question']))
    for arm in ARMS:
        scores = [x['score'] for x in rows[arm]['ranking']]
        prefix = arm.removeprefix('E0-').lower()
        features[prefix + '_top_score'] = scores[0] if scores else None
        features[prefix + '_top_margin'] = scores[0] - scores[1] if len(scores) > 1 else None
        features[prefix + '_score_std'] = statistics.pstdev(scores) if scores else None
    lexical = [x['passage_id'] for x in rows['E0-BM25']['ranking']]
    dense = [x['passage_id'] for x in rows['E0-DENSE']['ranking']]
    pool = [x['passage_id'] for x in rows['E0-HYBRID']['ranking']]
    for depth in (20, 50, 100):
        a, b = set(lexical[:depth]), set(dense[:depth])
        features[f'lexical_dense_jaccard_{depth}'] = len(a & b) / len(a | b) if a | b else None
    features['candidate_count'] = len(pool)
    features['documentary_source_count'] = len({passages[pid]['source_sha256'] for pid in pool})
    features['candidate_characters'] = sum(len(passages[pid]['text']) for pid in pool)
    features['evidence_tokens_consumed'] = 0
    # Runtime traces are accounting, never a predictive feature or a free-cache estimate.
    observed_wall = {arm: rows[arm].get('wall_seconds_shared_three_arms') for arm in ARMS}
    return {'case_id': query['id'], 'features': features,
            'observation_hash': digest(features),
            'accounting': {'recorded_retrieval_wall_seconds_by_arm': observed_wall,
                'reranker_calls_before_observation': 0,
                'retrieval_cost_usd': None,
                'note': 'Recorded arm timings share work and must not be summed; document embedding and cache preparation remain separately billable.'}}


def prepare(source, pin, output):
    if output.exists():
        raise FileExistsError('Preserve prior controller observations')
    dataset, rows = load_base(source, pin)
    start = time.perf_counter()
    passages = {p['id']: p for p in dataset['passages']}
    observations = [observe(q, rows[q['id']], passages) for q in dataset['cases']]
    seconds = time.perf_counter() - start
    atomic_json(output / 'observations.json', {'schema': SCHEMA, 'rows': observations})
    repo = Path(__file__).resolve().parents[1]
    code = {}
    for path in code_closure(Path(__file__).resolve()):
        target = output / 'code' / path.relative_to(repo)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
        code[path.relative_to(repo).as_posix()] = sha256(target)
    atomic_json(output / 'manifest.json', {'status': 'Verified', 'schema': SCHEMA,
        'source': str(source.resolve()), 'source_pin': pin,
        'dataset_sha256': sha256(source / 'dataset.json'), 'questions': len(observations),
        'code': code, 'feature_seconds': seconds,
        'unknown_features': list(UNKNOWN), 'gold_read': False, 'reranker_outputs_read': False,
        'controller_trained': False, 'routing_evaluated': False, 'held_out_test': False,
        'feature_policy': 'Fixed before controller fitting; identical numeric observations for all controllers.',
        'limitations': ['Known development; no trained routing or quality result.',
            'Documentary hashes count sources, not resolved legal versions.',
            'Date-pattern count is syntax, not a resolved date or ambiguity judgment.',
            'Unobservable legal metadata stays null; downstream imputation must fit train only.',
            'Feature extraction follows paid retrieval; neither embeddings nor pool creation are free.']})
    atomic_json(output / 'freeze.json', {'status': 'Verified', 'files': {
        p.relative_to(output).as_posix(): sha256(p) for p in sorted(output.rglob('*')) if p.is_file()}})
    print(json.dumps({'questions': len(observations), 'freeze': sha256(output / 'freeze.json')}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--pin', required=True)
    prepare(**vars(parser.parse_args()))
