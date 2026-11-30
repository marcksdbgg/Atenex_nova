"""Identical whole-window evidence packing and separate coverage for one R run.

Training seed and epoch remain explicit. No best-seed/checkpoint selection and no
reference labels enter ranking or packing. Coverage is not answer correctness.
"""

import argparse
import statistics
from pathlib import Path

from evaluate_legal_e0_baselines import validate_reference
from evaluate_legal_pointwise_actions import greedy
from legal_experiment_core import digest
from pack_legal_pilot_baselines import POLICY, code_closure, pack_one, typed_inventory
from pack_legal_pilot_jina import REFERENCE_PIN, check_bundle, tokenizer_count
from prepare_legal_corpus import atomic_json, sha256
from run_legal_neural_rank_comparison import SPLIT_PIN, frozen, load_ranked, read
from run_legal_pilot_bm25 import coverage


def freeze(output):
    repo = Path(__file__).resolve().parents[1]
    for source in code_closure(Path(__file__)):
        target = output/'code'/source.relative_to(repo)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
    atomic_json(output/'freeze.json', {'files': {p.relative_to(output).as_posix(): sha256(p)
        for p in sorted(output.rglob('*')) if p.is_file()}})


def load(root, pin):
    dataset, ranked = load_ranked(root, pin)
    config = read(root/'manifest.json')['config']
    ranks = {qid: [x['passage_id'] for x in rows] for qid, rows in ranked.items()}
    if set(ranks) != {q['id'] for q in dataset['cases']}:
        raise ValueError('Ranking and source query universe differ')
    return dataset, ranks, config


def pack(root, rank_pin, output):
    if output.exists():
        raise FileExistsError('Fresh packing output required')
    dataset, ranks, config = load(root, rank_pin)
    inventory, count = typed_inventory(dataset), tokenizer_count()
    atomic_json(output/'manifest.json', {'status': 'Implemented', 'rank_root': str(root.resolve()),
        'rank_pin': rank_pin, 'config': config, 'policy': POLICY, 'dataset_digest': digest(dataset),
        'reference_read': False, 'inference_executed': False, 'rows': len(dataset['cases']),
        'scope': 'Full100 pointwise rank, whole source windows; no added temporal/structural evidence'})
    for q in dataset['cases']:
        atomic_json(output/'bundles'/f'{q["id"]}.json',
                    pack_one(q, config['arm'], ranks[q['id']], dataset, inventory, count))
    if load(root, rank_pin) != (dataset, ranks, config):
        raise ValueError('Ranking changed during packing')
    freeze(output)
    return {'freeze': sha256(output/'freeze.json'), 'bundles': len(dataset['cases'])}


def summarize(rows):
    summary = {}
    for role in ('train', 'tuning_validation'):
        group = [r for r in rows if r['role'] == role]
        eligible = [r for r in group if r['answerability'] == 'answerable']
        summary[role] = {'questions': len(group), 'answerable': len(eligible),
            'excluded_nonanswerable': len(group)-len(eligible),
            'complete_cases': sum(r['coverage']['cc'] for r in eligible),
            'cc': statistics.mean(r['coverage']['cc'] for r in eligible) if eligible else None,
            'cei': statistics.mean(r['coverage']['cei'] for r in eligible) if eligible else None}
    return summary


def validate_manifest(body, root, rank_pin, config, dataset):
    if (Path(body['rank_root']).resolve() != root.resolve() or body['rank_pin'] != rank_pin
            or digest(body['config']) != digest(config) or digest(body['policy']) != digest(POLICY)
            or body['dataset_digest'] != digest(dataset) or body['reference_read'] is not False
            or body['inference_executed'] is not False or type(body['rows']) is not int
            or body['rows'] != len(dataset['cases'])):
        raise ValueError('Pack ranking, endpoint, policy or source identity differs')


def evaluate(root, rank_pin, packs, packs_pin, reference, output):
    if output.exists():
        raise FileExistsError('Fresh coverage output required')
    files = frozen(packs, packs_pin, ('manifest.json',))
    dataset, ranks, config = load(root, rank_pin)
    validate_manifest(read(packs/'manifest.json'), root, rank_pin, config, dataset)
    expected = {f'bundles/{q["id"]}.json' for q in dataset['cases']}
    if (not expected <= files.keys()
            or {p.relative_to(packs).as_posix() for p in (packs/'bundles').glob('*.json')} != expected):
        raise ValueError('Pack factorial or committed membership differs')
    prep = read(Path(read(root/'manifest.json')['preparation'])/'preparation.json')
    split_root = Path(prep['binding']['split_root'])
    frozen(split_root, SPLIT_PIN, ('split.json',))
    split = read(split_root/'split.json')
    if sha256(reference) != REFERENCE_PIN or split['inputs'].get(str(reference.resolve())) != REFERENCE_PIN:
        raise ValueError('Reference and split identity differ')
    ref = read(reference)
    cases, units = validate_reference(ref)
    if dataset['cases'] != [{'id': c['id'], 'question': c['question']} for c in ref['cases']
                            if split['assignments'][c['id']] in {'train', 'tuning_validation'}]:
        raise ValueError('Reference question partition differs')
    inventory, count = typed_inventory(dataset), tokenizer_count()
    passages, rows = {p['id']: p for p in dataset['passages']}, []
    for q in dataset['cases']:
        cid, roots = q['id'], ranks[q['id']]
        selected = greedy(roots, inventory, count)
        name = f'bundles/{cid}.json'
        check_bundle(read(packs/name), q, config['arm'], roots, dataset, selected, count)
        rows.append({'case_id': cid, 'arm': config['arm'], 'role': split['assignments'][cid],
            'answerability': cases[cid]['answerability'], 'bundle_sha256': files[name],
            'coverage': coverage(cases[cid], [passages[p.id] for p in selected], units)})
    atomic_json(output/'results.json', {'status': 'Verified', 'config': config, 'rows': rows,
        'metrics': summarize(rows), 'rank_pin': rank_pin, 'pack_pin': packs_pin,
        'reference_pin': REFERENCE_PIN, 'split_pin': SPLIT_PIN,
        'limits': ['Known development interval coverage only; not answer quality or held-out test.',
                   'Training seeds are paired runs, not independent question samples.',
                   'Epoch8 fixed primary endpoint; others descriptive, no endpoint selection.',
                   'No equal-compute or end-to-end online cost claim.']})
    freeze(output)
    return {'freeze': sha256(output/'freeze.json'), 'metrics': summarize(rows)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['pack', 'evaluate'])
    for name in ('root', 'output', 'packs', 'reference'):
        parser.add_argument('--'+name, type=Path, required=name in ('root', 'output'))
    parser.add_argument('--rank-pin', required=True)
    parser.add_argument('--packs-pin')
    args = parser.parse_args()
    if args.stage == 'pack':
        print(pack(args.root, args.rank_pin, args.output))
    else:
        if args.packs is None or args.reference is None or not args.packs_pin:
            parser.error('evaluate requires packs, packs-pin and reference')
        print(evaluate(args.root, args.rank_pin, args.packs, args.packs_pin, args.reference, args.output))
