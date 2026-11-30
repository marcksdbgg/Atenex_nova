"""Pack and separately evaluate both complete windowed Jina orders on development."""

import argparse
import json
import statistics
from dataclasses import asdict
from pathlib import Path

from compile_legal_temporal_registry import pinned_files
from evaluate_legal_e0_baselines import validate_reference
from evaluate_legal_pointwise_actions import greedy
from legal_experiment_core import digest
from pack_legal_pilot_baselines import (
    POLICY,
    code_closure,
    pack_one,
    render,
    typed_inventory,
)
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_pilot_jina import SOURCE_PIN, SPLIT_PIN, partition, validate_result
from prepare_legal_pilot_qwen import load_source
from run_legal_pilot_bm25 import coverage

PREPARATION_PIN = '1b9673ef086bdc67e60819748aa037a3e97164caf1605149f3eed61cd979b4d9'
RANK_PINS = {'JINA': '1244ec6f6d5ac87f384c620d4e6a2e433ffcf238efd915448557cfb3c47235ea',
             'JINA-REVERSE': '5841783061001779d89d3efc1364b92c228e398122fcf66378d881224a7c3130'}
REFERENCE_PIN = '8e4f21057e9241fc40383ae5eaeef96c1d3740601315aa52e8ea394fc1ddb3c0'


def read(path):
    return json.loads(path.read_text())


def load(root):
    members = pinned_files(root/'freeze-preparation.json', PREPARATION_PIN)['files']
    if not {'preparation.json', 'dataset.json', 'preflight.json'} <= members.keys():
        raise ValueError('Missing frozen Jina preparation')
    prep = read(root/'preparation.json')
    dataset, pools, source_hash = load_source(Path(prep['source_root']), SOURCE_PIN)
    pinned_files(Path(prep['split_root'])/'freeze.json', SPLIT_PIN)
    split = read(Path(prep['split_root'])/'split.json')
    dataset, pools = partition(dataset, pools, split)
    if (dataset != read(root/'dataset.json') or source_hash != prep['source_run_hash']
            or prep['source_pin'] != SOURCE_PIN or prep['split_pin'] != SPLIT_PIN):
        raise ValueError('Source partition binding differs')
    ranks = {}
    for arm, pin in RANK_PINS.items():
        files = pinned_files(root/f'freeze-{arm}.json', pin)['files']
        expected = {f'rankings/{arm}/{q["id"]}.json' for q in dataset['cases']}
        if (not expected <= files.keys() or files.get('freeze-preparation.json') != PREPARATION_PIN
                or {p.relative_to(root).as_posix() for p in (root/'rankings'/arm).glob('*.json')} != expected):
            raise ValueError('Rank factorial or preparation membership differs')
        config = read(root/f'manifest-rank-{arm}.json')
        if digest(config) != digest(prep['rank_configs'][arm]):
            raise ValueError('Rank configuration differs')
        windows = {w['case_id']: w for w in read(root/'preflight.json')[arm]}
        if len(windows) != len(dataset['cases']) or set(windows) != set(pools):
            raise ValueError('Window universe differs')
        ranks[arm] = {}
        for q in dataset['cases']:
            cid = q['id']
            row = read(root/f'rankings/{arm}/{cid}.json')
            validate_result(row, pools[cid], windows[cid], config, arm, cid)
            ranks[arm][cid] = [r['passage_id'] for r in row['ranking']]
    return dataset, ranks, split


def freeze(output):
    repo = Path(__file__).resolve().parents[1]
    for source in code_closure(Path(__file__)):
        target = output/'code'/source.relative_to(repo)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
    atomic_json(output/'freeze.json', {'files': {p.relative_to(output).as_posix(): sha256(p)
        for p in sorted(output.rglob('*')) if p.is_file()}})


def tokenizer_count():
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(POLICY['tokenizer'], revision=POLICY['revision'], local_files_only=True)
    return lambda ps: len(tokenizer.encode(render(ps), add_special_tokens=False))


def pack(root, output):
    if output.exists():
        raise FileExistsError('Preserve all previous packs')
    dataset, ranks, _ = load(root)
    inventory, count = typed_inventory(dataset), tokenizer_count()
    atomic_json(output/'manifest.json', {'status': 'Implemented', 'rank_root': str(root.resolve()),
        'rank_pins': RANK_PINS, 'policy': POLICY, 'dataset_sha256': sha256(root/'dataset.json'),
        'reference_read': False, 'inference_executed': False, 'rows': len(dataset['cases'])*2,
        'scope': 'Full100 windowed ranks only; not pointwise prefix replay or shorter-depth inference'})
    for arm, queries in ranks.items():
        for q in dataset['cases']:
            atomic_json(output/arm/f'{q["id"]}.json', pack_one(q, arm, queries[q['id']], dataset, inventory, count))
    load(root)
    freeze(output)
    return {'freeze': sha256(output/'freeze.json'), 'bundles': len(dataset['cases'])*2}


def expected_issues(roots, selected):
    """Independent diagnostic replay for this source-only, top100, no-date protocol."""
    if (len(roots) != len(set(roots)) or len(roots) > POLICY['candidate_limit']
            or len(roots) > POLICY['max_nodes']):
        raise ValueError('Root universe exceeds independent diagnostic contract')
    selected_ids = {p.id for p in selected}
    if len(selected_ids) != len(selected) or not selected_ids <= set(roots):
        raise ValueError('Selected universe differs from independent roots')
    issues = [{'kind': 'evidence_budget', 'source_id': rid, 'target_id': rid, 'detail': ''}
              for rid in roots if rid not in selected_ids]
    # No dates, temporal references or certified validity exist in this protocol.
    for passage in selected:
        for axis in ('valid_time', 'recorded_time'):
            issues.append({'kind': axis+'_unknown', 'source_id': passage.id,
                           'target_id': None, 'detail': ''})
    return issues


def check_bundle(row, q, arm, roots, dataset, selected, count):
    bundle = row['bundle']
    if (digest(bundle.get('issues')) != digest(expected_issues(roots, selected))):
        raise ValueError('Pack issues differ from source-only independent diagnostic replay')
    if (row['query'] != q or row['arm'] != arm or row['ranked_root_ids'] != roots
            or row['bundle_hash'] != digest(bundle)
            or digest(bundle['passages']) != digest([asdict(p) for p in selected])
            or bundle['snapshot_id'] != dataset['snapshot_id'] or bundle['generation_id'] != dataset['generation_id']
            or bundle['query_id'] != q['id'] or bundle['relations'] != [] or bundle['temporal_references'] != []
            or bundle['fact_date'] is not None or bundle['known_at'] is not None
            or type(bundle['token_budget']) is not int or bundle['token_budget'] != POLICY['token_budget']
            or type(bundle['used_tokens']) is not int or bundle['used_tokens'] != count(selected)
            or bundle['tokenizer_id'] != POLICY['tokenizer']+'@'+POLICY['revision']
            or row['structural_attachments'] != [] or row['temporal_treatment_active'] is not False
            or row['dates_inferred_from_question'] is not False or row['evidence_rendered'] != render(selected)):
        raise ValueError('Pack differs from source-only independent greedy replay')


def summarize(rows):
    result = {}
    for arm in RANK_PINS:
        result[arm] = {}
        for role in ('train', 'tuning_validation'):
            all_rows = [r for r in rows if r['arm'] == arm and r['role'] == role]
            eligible = [r for r in all_rows if r['answerability'] == 'answerable']
            result[arm][role] = {'questions': len(all_rows), 'answerable': len(eligible),
                'excluded_nonanswerable': len(all_rows)-len(eligible),
                'complete_cases': sum(r['coverage']['cc'] for r in eligible),
                'cc': statistics.mean(r['coverage']['cc'] for r in eligible) if eligible else None,
                'cei': statistics.mean(r['coverage']['cei'] for r in eligible) if eligible else None}
    return result


def evaluate(root, packs, packs_pin, reference, output):
    if output.exists():
        raise FileExistsError('Preserve previous evaluation')
    files = pinned_files(packs/'freeze.json', packs_pin)['files']
    manifest = read(packs/'manifest.json')
    dataset, ranks, split = load(root)
    if (manifest['rank_pins'] != RANK_PINS or Path(manifest['rank_root']).resolve() != root.resolve()
            or manifest['policy'] != POLICY or manifest['dataset_sha256'] != sha256(root/'dataset.json')
            or manifest['reference_read'] is not False or manifest['inference_executed'] is not False
            or type(manifest['rows']) is not int or manifest['rows'] != len(dataset['cases'])*2):
        raise ValueError('Pack protocol differs')
    expected = {f'{arm}/{q["id"]}.json' for arm in ranks for q in dataset['cases']}
    if (not expected <= files.keys()
            or {p.relative_to(packs).as_posix() for arm in ranks for p in (packs/arm).glob('*.json')} != expected):
        raise ValueError('Pack factorial differs')
    if sha256(reference) != REFERENCE_PIN or split['inputs'].get(str(reference.resolve())) != REFERENCE_PIN:
        raise ValueError('Reference and split binding differs')
    cases, units = validate_reference(read(reference))
    if dataset['cases'] != [{'id': c['id'], 'question': c['question']} for c in read(reference)['cases']
                            if split['assignments'][c['id']] != 'teacher_validation']:
        raise ValueError('Reference question partition differs')
    inventory, count = typed_inventory(dataset), tokenizer_count()
    passages, rows = {p['id']: p for p in dataset['passages']}, []
    for arm in ranks:
        for q in dataset['cases']:
            cid = q['id']; roots = ranks[arm][cid]
            selected = greedy(roots, inventory, count)
            name = f'{arm}/{cid}.json'
            row = read(packs/name)
            check_bundle(row, q, arm, roots, dataset, selected, count)
            rows.append({'case_id': cid, 'arm': arm, 'role': split['assignments'][cid],
                'answerability': cases[cid]['answerability'], 'bundle_sha256': files[name],
                'coverage': coverage(cases[cid], [passages[p.id] for p in selected], units)})
    atomic_json(output/'results.json', {'status': 'Verified', 'rows': rows, 'metrics': summarize(rows),
        'pack_pin': packs_pin, 'rank_pins': RANK_PINS, 'reference_pin': REFERENCE_PIN, 'split_pin': SPLIT_PIN,
        'limits': ['Interval coverage of known development only, not answer correctness or held-out test.',
                   'Reversal changes window composition and position, not position alone.',
                   'Whole100 ranks; no lower-depth or online end-to-end cost claim.']})
    freeze(output)
    return {'freeze': sha256(output/'freeze.json'), 'metrics': summarize(rows)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['pack', 'evaluate'])
    for name in ('root', 'output', 'packs', 'reference'):
        parser.add_argument('--'+name, type=Path, required=name in ('root', 'output'))
    parser.add_argument('--packs-pin')
    args = parser.parse_args()
    print(json.dumps(pack(args.root, args.output) if args.stage == 'pack' else
                     evaluate(args.root, args.packs, args.packs_pin, args.reference, args.output)))
