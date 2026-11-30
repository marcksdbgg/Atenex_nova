"""Pack frozen RRF+BGE ranks with the same E0 whole-window evidence budget."""

import argparse
import json
from pathlib import Path

from build_legal_dev_experiment import BGE_REV, QWEN_REV
from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import digest
from pack_legal_e0_structural import (
    FileGenerationStore,
    build_bundle,
    load_active_inventory,
    render,
    validate_flat_records,
)
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_e0_hybrid_bge import convert_pool, validate_dataset, validate_rank

ARM = 'E0-HYBRID-BGE'


def load_ranks(root, pin):
    frozen = pinned_files(root / 'freeze.json', pin)['files']
    dataset = json.loads((root / 'dataset.json').read_text())
    validate_dataset(dataset)
    manifest = json.loads((root / 'manifest-rank-BGE.json').read_text())
    completion = json.loads((root / 'completion.json').read_text())
    required = {'dataset.json', 'manifest-rank-BGE.json', 'completion.json', 'preparation.json',
                'freeze-preparation.json'} | {
        folder + '/' + q['id'] + '.json' for folder in ('pools', 'rankings/BGE') for q in dataset['cases']}
    if (not required <= set(frozen) or completion['status'] != 'Verified'
            or completion['run_hash'] != digest(manifest)
            or completion['rankings'] != len(dataset['cases'])
            or completion['preparation_pin'] != sha256(root / 'freeze-preparation.json')):
        raise ValueError('Incomplete or changed strong-baseline ranking')
    expected_config = {'config_id': 'BGE', 'model': 'BAAI/bge-reranker-v2-m3', 'revision': BGE_REV,
        'license': 'apache-2.0', 'dtype': 'float16', 'device': 'cuda', 'batch_size': 4, 'max_length': 1024,
        'truncation': 'forbidden; fail if over limit', 'instruction': None, 'prefix': None, 'suffix': None}
    if (manifest['config'] != expected_config or any(manifest[k] != dataset[k]
            for k in ('dataset_version', 'snapshot_id', 'generation_id'))):
        raise ValueError('Reranker configuration or dataset scope differs')
    for name, checksum in manifest['code'].items():
        if frozen.get('code/' + name) != checksum:
            raise ValueError('Rank manifest code not committed by freeze')
    prep = json.loads((root / 'preparation.json').read_text())
    source = Path(prep['source_root'])
    source_files = pinned_files(source / 'freeze.json', prep['source_freeze_sha256'])['files']
    if source_files['dataset.json'] != sha256(root / 'dataset.json'):
        raise ValueError('Strong baseline must preserve exact source dataset')
    source_manifest = json.loads((source / 'manifest.json').read_text())
    ranks = {}
    for q in dataset['cases']:
        pool = json.loads((root / 'pools' / (q['id'] + '.json')).read_text())
        source_pool = convert_pool(json.loads((source / 'rankings/E0-HYBRID' / (q['id'] + '.json')).read_text()),
                                   q['id'], digest(source_manifest), [p['id'] for p in dataset['passages']])
        if pool != source_pool:
            raise ValueError('RRF pool changed between source and reranking')
        row = json.loads((root / 'rankings/BGE' / (q['id'] + '.json')).read_text())
        validate_rank(row, pool, q['id'], digest(manifest))
        ranks[q['id']] = [x['passage_id'] for x in row['ranking']]
    if {p.stem for p in (root / 'rankings/BGE').glob('*.json')} != set(ranks):
        raise ValueError('Unexpected ranking query')
    return dataset, ranks


def execute(rank_root, pin, inventory_root, output):
    from transformers import AutoTokenizer

    if output.exists():
        raise FileExistsError('Preserve previous strong-baseline bundles')
    dataset, ranks = load_ranks(rank_root, pin)
    inventory = load_active_inventory(FileGenerationStore(inventory_root / 'store'))
    typed = {p.id: p for p in inventory.passages}
    if (dataset['snapshot_id'], dataset['generation_id']) != (inventory.reference.snapshot_id, inventory.reference.id):
        raise ValueError('Strong-baseline inventory generation differs')
    publication = json.loads((inventory_root / 'publication.json').read_text())
    origin_path = inventory_root / 'source-origins.json'
    if publication['source_origins_sha256'] != sha256(origin_path):
        raise ValueError('Changed source origin mapping')
    origins = json.loads(origin_path.read_text())
    if set(origins) != set(typed):
        raise ValueError('Origin identities differ from inventory')
    validate_flat_records(dataset['passages'], typed, origins)
    tokenizer = AutoTokenizer.from_pretrained('Qwen/Qwen3-Reranker-0.6B', revision=QWEN_REV, local_files_only=True)
    count = lambda ps: len(tokenizer.encode(render(ps), add_special_tokens=False))
    for q in dataset['cases']:
        bundle = build_bundle(query_id=q['id'], snapshot_id=inventory.reference.snapshot_id,
            generation_id=inventory.reference.id, candidates=ranks[q['id']], inventory=typed, relations=(),
            expand=False, count_tokens=count, tokenizer_id='Qwen/Qwen3-Reranker-0.6B@' + QWEN_REV,
            token_budget=3000, max_depth=3, max_nodes=512)
        atomic_json(output / ARM / (q['id'] + '.json'), {'query': q, 'arm': ARM,
            'bundle': json.loads(bundle.canonical_json()), 'bundle_hash': bundle.content_hash,
            'evidence_rendered': render(bundle.passages), 'ranked_root_ids': ranks[q['id']],
            'structural_attachments': [], 'temporal_treatment_active': False, 'dates_inferred_from_question': False})
    code_files = [Path(__file__), *(Path(__file__).parent / n for n in (
        'prepare_legal_e0_hybrid_bge.py', 'pack_legal_e0_structural.py', 'prepare_legal_e0_candidates.py',
        'compile_legal_temporal_registry.py', 'build_legal_dev_experiment.py', 'legal_experiment_core.py',
        'prepare_legal_corpus.py', 'audit_research_corpus.py', 'reconcile_legal_catalog.py', 'run_public_legal_bm25.py'))]
    code_files += list((Path(__file__).resolve().parents[1] / 'backend/atenex_nova/legal_evidence').rglob('*.py'))
    for path in code_files:
        path = path.resolve()
        target = output / 'code' / path.relative_to(Path(__file__).resolve().parents[1])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    atomic_json(output / 'manifest.json', {'status': 'Verified', 'arm': ARM, 'bundles': len(ranks),
        'inputs': {str(p): sha256(p) for p in (rank_root / 'freeze.json',
            inventory_root / 'publication.json', origin_path)},
        'rank_root': str(rank_root), 'rank_freeze_sha256': pin,
        'token_budget': 3000, 'tokenizer': 'Qwen/Qwen3-Reranker-0.6B@' + QWEN_REV,
        'packing_rule': 'Original E0 greedy whole windows; no truncation, anchors, relations or temporal filter',
        'gold_read': False, 'generation_executed': False, 'quality_evaluated': False})
    atomic_json(output / 'freeze-v1.json', {'status': 'Verified', 'files': {
        str(p.relative_to(output)): sha256(p) for p in sorted(output.rglob('*')) if p.is_file()}})
    print(sha256(output / 'freeze-v1.json'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('rank-root', 'inventory-root', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--pin', required=True)
    args = parser.parse_args()
    execute(args.rank_root, args.pin, args.inventory_root, args.output)
