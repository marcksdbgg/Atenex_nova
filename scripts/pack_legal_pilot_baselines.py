"""Pack the four frozen pilot baselines without reading reference annotations."""

import argparse
import ast
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from atenex_nova.legal_evidence.domain.models import InstrumentVersion, LegalPassage
from build_legal_dev_experiment import QWEN_REV
from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import digest
from pack_legal_e0_baselines import validated_roots
from pack_legal_e0_hybrid_bge import load_ranks
from pack_legal_e0_structural import build_bundle, render
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_e0_hybrid_bge import validate_dataset
from run_legal_e0_baseline_retrieval import ARMS

STRONG = 'E0-HYBRID-BGE'
POLICY = {
    'token_budget': 3000, 'tokenizer': 'Qwen/Qwen3-Reranker-0.6B', 'revision': QWEN_REV,
    'render': '[passage_id] fuente=source_sha256 páginas=start-end\ntext; blank line separator',
    'packing': 'Greedy original rank order, whole windows, skip nonfitting windows and continue',
    'candidate_limit': 100, 'max_nodes': 512, 'expand': False,
    'temporal_filter': False, 'gold_read': False,
}


def load_inputs(base, base_pin, strong, strong_pin):
    files = pinned_files(base / 'freeze.json', base_pin)['files']
    required = {'dataset.json', 'manifest.json', 'completion.json'}
    if not required <= files.keys():
        raise ValueError('Base headers absent from pinned freeze')
    dataset = json.loads((base / 'dataset.json').read_text())
    ids = validate_dataset(dataset)
    manifest = json.loads((base / 'manifest.json').read_text())
    completion = json.loads((base / 'completion.json').read_text())
    expected = {f'rankings/{arm}/{q["id"]}.json' for arm in ARMS for q in dataset['cases']}
    actual = {p.relative_to(base).as_posix() for p in (base / 'rankings').glob('*/*.json')}
    if (not expected <= files.keys() or actual != expected
            or completion['status'] != 'Verified' or completion['rankings'] != len(expected)
            or completion['run_hash'] != digest(manifest)
            or manifest['dataset_sha256'] != files['dataset.json']
            or not required.difference({'completion.json'}).union(expected) <= completion['files'].keys()
            or any(files.get(n) != h for n, h in completion['files'].items())
            or any(files.get('code/' + n) != h for n, h in manifest['code'].items())):
        raise ValueError('Incomplete or changed base rank binding')
    strong_dataset, strong_ranks = load_ranks(strong, strong_pin)
    prep = json.loads((strong / 'preparation.json').read_text())
    if (strong_dataset != dataset or Path(prep['source_root']).resolve() != base.resolve()
            or prep['source_freeze_sha256'] != base_pin):
        raise ValueError('Four arms must use the same pinned corpus and RRF run')
    positions = {pid: i for i, pid in enumerate(ids)}
    ranks = {arm: {} for arm in ARMS}
    for arm in ARMS:
        for q in dataset['cases']:
            row = json.loads((base / f'rankings/{arm}/{q["id"]}.json').read_text())
            roots = validated_roots(row, q['id'], arm, digest(manifest), set(ids))
            if roots != [x['passage_id'] for x in sorted(row['ranking'],
                    key=lambda x: (-x['score'], positions[x['passage_id']]))]:
                raise ValueError('Base ties must preserve original corpus order')
            ranks[arm][q['id']] = roots
    ranks[STRONG] = strong_ranks
    return dataset, ranks


def typed_inventory(dataset):
    validate_dataset(dataset)
    # Documentary source identity is explicit; legal instrument and validity are unknown.
    return {p['id']: LegalPassage(p['id'], dataset['snapshot_id'], dataset['generation_id'],
        InstrumentVersion('documentary:' + p['source_sha256'], 'unknown', p['source_sha256'],
                          authority_role='unclassified_documentary_window'),
        p['extraction_sha256'], p['start'], p['end'], p['text'],
        page_start=p['page_start'], page_end=p['page_end']) for p in dataset['passages']}


def pack_one(query, arm, roots, dataset, inventory, count):
    if len(set(roots)) != len(roots) or not set(roots) <= inventory.keys():
        raise ValueError('Missing or repeated ranked passage')
    bundle = build_bundle(query_id=query['id'], snapshot_id=dataset['snapshot_id'],
        generation_id=dataset['generation_id'], candidates=roots, inventory=inventory,
        relations=(), expand=False, count_tokens=count,
        tokenizer_id=POLICY['tokenizer'] + '@' + POLICY['revision'],
        token_budget=POLICY['token_budget'], max_depth=3, max_nodes=POLICY['max_nodes'])
    return {'query': query, 'arm': arm, 'bundle': json.loads(bundle.canonical_json()),
        'bundle_hash': bundle.content_hash, 'evidence_rendered': render(bundle.passages),
        'ranked_root_ids': roots, 'structural_attachments': [],
        'temporal_treatment_active': False, 'dates_inferred_from_question': False}


def code_closure(entry):
    """Copy local script imports plus the small legal module in replayable layout."""
    script_dir = entry.parent
    pending, found = [entry], set()
    while pending:
        path = pending.pop().resolve()
        if path in found:
            continue
        found.add(path)
        for node in ast.walk(ast.parse(path.read_text())):
            modules = [node.module] if isinstance(node, ast.ImportFrom) else (
                [a.name for a in node.names] if isinstance(node, ast.Import) else [])
            for module in modules:
                candidate = script_dir / ((module or '').split('.')[0] + '.py')
                if candidate.is_file():
                    pending.append(candidate)
    found.update((script_dir.parent / 'backend/atenex_nova/legal_evidence').rglob('*.py'))
    backend = script_dir.parent / 'backend/atenex_nova'
    for name in ('__init__.py', 'domain/__init__.py', 'domain/services/__init__.py',
                 'domain/services/quote_anchor.py'):
        path = backend / name
        if not path.is_file():
            raise ValueError('Missing backend source closure: ' + name)
        found.add(path)
    return sorted(found)


def prepare(base, base_pin, strong, strong_pin, output):
    if output.exists():
        raise FileExistsError('Preserve prior pilot packing policy')
    dataset, ranks = load_inputs(base, base_pin, strong, strong_pin)
    typed_inventory(dataset)
    repo = Path(__file__).resolve().parents[1]
    code = {}
    for path in code_closure(Path(__file__).resolve()):
        name = path.relative_to(repo).as_posix()
        target = output / 'code' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
        code[name] = sha256(target)
    manifest = {'status': 'Implemented', 'policy': POLICY, 'base': str(base.resolve()),
        'base_pin': base_pin, 'strong': str(strong.resolve()), 'strong_pin': strong_pin,
        'dataset_sha256': sha256(base / 'dataset.json'), 'questions': len(dataset['cases']),
        'arms': list(ranks), 'code': code, 'held_out_test': False,
        'limitations': ['Known pilot development; no legal quality score.',
            'In-memory typed inventory, not activation in a published store, API or vector database.',
            'Source-hash render differs from historical pilot BM25 document-ID render; compare these four new arms.',
            'No relations, gold anchors, inferred instrument identity or legal validity.']}
    atomic_json(output / 'policy.json', manifest)
    atomic_json(output / 'freeze.json', {'status': 'Verified', 'files': {
        p.relative_to(output).as_posix(): sha256(p) for p in sorted(output.rglob('*')) if p.is_file()}})
    return sha256(output / 'freeze.json')


def execute(preparation, pin, output):
    from transformers import AutoTokenizer

    if output.exists():
        raise FileExistsError('Preserve previous complete or partial packs')
    files = pinned_files(preparation / 'freeze.json', pin)['files']
    if 'policy.json' not in files:
        raise ValueError('Policy missing from pinned preparation')
    manifest = json.loads((preparation / 'policy.json').read_text())
    if manifest['policy'] != POLICY:
        raise ValueError('Packing policy changed')
    repo = Path(__file__).resolve().parents[1]
    current = {p.relative_to(repo).as_posix(): sha256(p) for p in code_closure(Path(__file__).resolve())}
    if current != manifest['code'] or any(files.get('code/' + n) != h for n, h in current.items()):
        raise ValueError('Execution code differs from frozen policy')
    base, strong = Path(manifest['base']), Path(manifest['strong'])
    dataset, ranks = load_inputs(base, manifest['base_pin'], strong, manifest['strong_pin'])
    if (sha256(base / 'dataset.json') != manifest['dataset_sha256']
            or len(dataset['cases']) != manifest['questions'] or list(ranks) != manifest['arms']):
        raise ValueError('Packing dataset or factorial changed')
    inventory = typed_inventory(dataset)
    tokenizer = AutoTokenizer.from_pretrained(POLICY['tokenizer'], revision=POLICY['revision'], local_files_only=True)
    count = lambda ps: len(tokenizer.encode(render(ps), add_special_tokens=False))
    rows, started = 0, time.perf_counter()
    for arm in ranks:
        for q in dataset['cases']:
            row = pack_one(q, arm, ranks[arm][q['id']], dataset, inventory, count)
            atomic_json(output / arm / (q['id'] + '.json'), row)
            rows += 1
        print(json.dumps({'arm': arm, 'completed_total': rows}), flush=True)
    atomic_json(output / 'manifest.json', {'status': 'Verified', 'preparation': str(preparation.resolve()),
        'preparation_pin': pin, 'policy': POLICY, 'dataset_sha256': manifest['dataset_sha256'],
        'arms': list(ranks), 'questions': len(dataset['cases']), 'bundles': rows,
        'packing_seconds': time.perf_counter() - started, 'gold_read': False, 'generation_executed': False})
    atomic_json(output / 'freeze.json', {'status': 'Verified', 'files': {
        p.relative_to(output).as_posix(): sha256(p) for p in sorted(output.rglob('*')) if p.is_file()}})
    return sha256(output / 'freeze.json')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='stage', required=True)
    p = sub.add_parser('prepare')
    for n in ('base', 'strong', 'output'):
        p.add_argument('--' + n, type=Path, required=True)
    for n in ('base-pin', 'strong-pin'):
        p.add_argument('--' + n, required=True)
    p = sub.add_parser('pack')
    for n in ('preparation', 'output'):
        p.add_argument('--' + n, type=Path, required=True)
    p.add_argument('--pin', required=True)
    args = vars(parser.parse_args())
    stage = args.pop('stage')
    print(prepare(**args) if stage == 'prepare' else execute(**args))
