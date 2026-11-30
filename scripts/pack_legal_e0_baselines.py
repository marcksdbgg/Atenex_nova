"""Pack frozen BM25/dense/hybrid ranks with the original E0 serialization/budget."""

import argparse
import json
import math
from itertools import pairwise
from pathlib import Path

from build_legal_dev_experiment import QWEN_REV
from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import digest
from pack_legal_e0_structural import (
    FileGenerationStore,
    build_bundle,
    load_active_inventory,
    render,
    validate_flat_records,
    validate_queries,
)
from prepare_legal_corpus import atomic_json, sha256
from run_legal_e0_baseline_retrieval import ARMS


def validated_roots(row, query_id, arm, run_hash, passage_ids):
    ranking = row['ranking']
    ids = [r['passage_id'] for r in ranking]
    if (row['case_id'] != query_id or row['config_id'] != arm or row['run_hash'] != run_hash
            or len(ids) != min(100, len(passage_ids)) or len(set(ids)) != len(ids)
            or not set(ids) <= passage_ids
            or any(type(r['score']) not in (int, float) or not math.isfinite(r['score']) for r in ranking)
            or any(a['score'] < b['score'] for a, b in pairwise(ranking))):
        raise ValueError('Invalid ranking identity, cardinality or descending finite scores')
    return ids


def execute(rank_root, rank_pin, inventory_root, output, budget=3000):
    from transformers import AutoTokenizer

    if output.exists():
        raise FileExistsError('Preserve previous baseline bundles')
    if type(budget) is not int or budget < 1:
        raise ValueError('Positive integer evidence budget required')
    pinned_files(rank_root / 'freeze.json', rank_pin)
    manifest = json.loads((rank_root / 'manifest.json').read_text())
    completion = json.loads((rank_root / 'completion.json').read_text())
    if completion['status'] != 'Verified' or completion['run_hash'] != digest(manifest):
        raise ValueError('Ranking run incomplete or changed')
    for name, expected in completion['files'].items():
        if sha256(rank_root / name) != expected:
            raise ValueError('Ranking completion input changed')
    dataset = json.loads((rank_root / 'dataset.json').read_text())
    if (sha256(rank_root / 'dataset.json') != manifest['dataset_sha256']
            or dataset['dataset_version'] != 'e0-candidates-' + digest({
                k: v for k, v in dataset.items() if k != 'dataset_version'})):
        raise ValueError('Candidate dataset identity changed')
    validate_queries(dataset['cases'])
    inventory = load_active_inventory(FileGenerationStore(inventory_root / 'store'))
    typed = {p.id: p for p in inventory.passages}
    if (dataset['snapshot_id'], dataset['generation_id']) != (inventory.reference.snapshot_id, inventory.reference.id):
        raise ValueError('Candidate and published inventory differ')
    publication = json.loads((inventory_root / 'publication.json').read_text())
    origins_path = inventory_root / 'source-origins.json'
    if sha256(origins_path) != publication['source_origins_sha256']:
        raise ValueError('Source origins changed')
    origins = json.loads(origins_path.read_text())
    if set(origins) != set(typed):
        raise ValueError('Source origin identities differ')
    ids = validate_flat_records(dataset['passages'], typed, origins)
    tokenizer = AutoTokenizer.from_pretrained('Qwen/Qwen3-Reranker-0.6B', revision=QWEN_REV, local_files_only=True)
    count = lambda ps: len(tokenizer.encode(render(ps), add_special_tokens=False))
    expected = {(arm, q['id']) for arm in ARMS for q in dataset['cases']}
    actual = {(p.parent.name, p.stem) for p in (rank_root / 'rankings').glob('*/*.json')}
    if actual != expected or completion['rankings'] != len(expected):
        raise ValueError('Ranking factorial differs')
    inputs = {str(rank_root / 'freeze.json'): rank_pin,
              str(inventory_root / 'publication.json'): sha256(inventory_root / 'publication.json'),
              str(origins_path): sha256(origins_path)}
    counts = {}
    for arm in ARMS:
        counts[arm] = {'bundles': 0, 'passages': 0}
        for query in dataset['cases']:
            path = rank_root / 'rankings' / arm / (query['id'] + '.json')
            roots = validated_roots(json.loads(path.read_text()), query['id'], arm, digest(manifest), ids)
            bundle = build_bundle(query_id=query['id'], snapshot_id=inventory.reference.snapshot_id,
                generation_id=inventory.reference.id, candidates=roots, inventory=typed, relations=(),
                expand=False, count_tokens=count, tokenizer_id='Qwen/Qwen3-Reranker-0.6B@' + QWEN_REV,
                token_budget=budget, max_depth=3, max_nodes=512)
            atomic_json(output / arm / (query['id'] + '.json'), {'query': query, 'arm': arm,
                'bundle': json.loads(bundle.canonical_json()), 'bundle_hash': bundle.content_hash,
                'evidence_rendered': render(bundle.passages), 'ranked_root_ids': roots,
                'structural_attachments': [], 'temporal_treatment_active': False,
                'dates_inferred_from_question': False})
            counts[arm]['bundles'] += 1
            counts[arm]['passages'] += len(bundle.passages)
    atomic_json(output / 'manifest.json', {'status': 'Verified', 'scope': 'Three baseline bundles; no quality result',
        'inputs': inputs, 'rank_root': str(rank_root.resolve()), 'rank_freeze_sha256': rank_pin,
        'totals': counts, 'token_budget': budget, 'max_depth': 3, 'max_nodes': 512,
        'code_sha256': sha256(Path(__file__)), 'generation_executed': False, 'gold_read': False,
        'packing_rule': 'Original E0 greedy whole windows, no truncation/anchors/relations/temporal filter',
        'tokenizer': 'Qwen/Qwen3-Reranker-0.6B@' + QWEN_REV,
        'limits': ['Same full MULTI corpus and E0 serialization/budget.',
                   'New embedding manifest differs from historical dev28; no silent runtime equivalence.',
                   'Known development questions; no answer-quality or superiority result.']})
    print(json.dumps(counts))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('rank-root', 'inventory-root', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--rank-pin', required=True)
    parser.add_argument('--budget', type=int, default=3000)
    args = parser.parse_args()
    execute(args.rank_root, args.rank_pin, args.inventory_root, args.output, args.budget)
