"""Source-only A packing: common prefix and warning reserve charged in every arm.

Warning-only arms retain exactly the new A-OFF evidence. Reordering is a separate
descriptive condition; no source is explicitly discarded by the selector.
"""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

import prepare_legal_applicability_selector as selector
from evaluate_legal_e0_baselines import validate_reference
from pack_legal_e0_structural import build_bundle, render
from pack_legal_neural_rank_comparison import summarize
from pack_legal_pilot_baselines import POLICY, code_closure, typed_inventory
from pack_legal_pilot_jina import REFERENCE_PIN, expected_issues
from run_legal_pilot_bm25 import coverage

CONDITIONS = {
    'A-OFF': ('A-OFF', 'warning_only'),
    'A-LAYA-10': ('A-LAYA-10', 'warning_only'),
    'A-LAYA-20': ('A-LAYA-20', 'warning_only'),
    'A-LAYA-10-REORDER': ('A-LAYA-10', 'stable_prefix_reorder'),
    'A-LAYA-20-REORDER': ('A-LAYA-20', 'stable_prefix_reorder'),
}
PACK_POLICY = {**POLICY, 'common_prefix_charged': True,
    'warning_reserve_all_arms': 256, 'unused_reserve_refilled': False,
    'common_component': 'common_prefix + two newlines',
    'evidence_component': 'render(passages) + two newlines if nonempty',
    'combined_context_checked': True, 'conditions': CONDITIONS,
    'full_generator_prompt_verified': False}


def tokenizer_count():
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(POLICY['tokenizer'],
        revision=POLICY['revision'], local_files_only=True)
    return lambda text: len(tokenizer.encode(text, add_special_tokens=False))


def evidence_component(passages):
    text = render(passages)
    return text + '\n\n' if text else ''


def greedy(roots, inventory, count, budget):
    selected = []
    for pid in roots:
        proposed = [*selected, inventory[pid]]
        if count(evidence_component(proposed)) <= budget:
            selected = proposed
    return selected


def source_dataset(prepared):
    source = prepared['inputs']['sources']['source']
    root = Path(source['root'])
    selector.frozen(root, source['freeze_sha256'], ('dataset.json',))
    data = selector.read(root / 'dataset.json')
    selector.validate_dataset(data)
    selected = prepared['common_inputs']
    selector.require({q['id']: q['question'] for q in data['cases'] if q['id'] in selected}
        == {qid: c['question']['text'] for qid, c in selected.items()}, 'Packing source questions differ')
    selector.require({p['id']: p for p in data['passages']} == prepared['inputs']['passages'],
                     'Packing source passages differ')
    return data


def pack_one(common, bundles, decisions, condition, dataset, inventory, count, *, allow_synthetic=False):
    selector.require(condition in CONDITIONS, 'Unknown A packing condition')
    arm, mode = CONDITIONS[condition]
    policy = selector.apply_policy(common, decisions, arm, mode=mode)
    roots = policy['ordered_ids']
    selector.require(len(roots) == len(set(roots)) and set(roots) <= inventory.keys(), 'Packing roots')
    prefix = policy['common_prefix'] + '\n\n'
    prefix_tokens = count(prefix)
    selector.require(selector.exact_int(prefix_tokens), 'Common token count')
    budget = 3000 - 256 - prefix_tokens
    selector.require(budget > 0, 'Common prefix exhausts evidence budget')
    passage_count = lambda ps: count(evidence_component(ps))
    bundle = build_bundle(query_id=common['case_id'], snapshot_id=dataset['snapshot_id'],
        generation_id=dataset['generation_id'], candidates=roots, inventory=inventory,
        relations=(), expand=False, count_tokens=passage_count,
        tokenizer_id=POLICY['tokenizer'] + '@' + POLICY['revision'],
        token_budget=budget, max_depth=3, max_nodes=512)
    selected = greedy(roots, inventory, count, budget)
    selector.require(bundle.passages == tuple(selected), 'Independent greedy mismatch')
    selector.require(selector.canonical([asdict(i) for i in bundle.issues])
        == selector.canonical(expected_issues(roots, selected)), 'Independent issue replay mismatch')
    selected_ids = {p.id for p in selected}
    depth = policy['review_depth']
    selector.require([b['panel']['primary']['id'] for b in bundles]
        == common['baseline']['ordered_ids'][:selector.REVIEW_DEPTH], 'Warning bundle prefix differs')
    warnings = None if arm == 'A-OFF' else selector.render_warnings(
        bundles[:depth], selected_ids, count, allow_synthetic=allow_synthetic)
    warning_text = '' if warnings is None else warnings['text']
    evidence = evidence_component(selected)
    context = prefix + evidence + warning_text
    tokens = count(context)
    selector.require(selector.exact_int(tokens) and tokens <= 3000, 'Combined A context over budget')
    return {'schema_version': 1, 'condition': condition, 'arm': arm, 'mode': mode,
        'query': {'id': common['case_id'], 'question': common['question']['text']},
        'role': common['split_role'], 'policy': policy, 'common_prefix_rendered': prefix,
        'common_prefix_tokens': prefix_tokens, 'warning_reserve_tokens': 256,
        'evidence_budget': budget, 'bundle': json.loads(bundle.canonical_json()),
        'bundle_hash': bundle.content_hash, 'evidence_rendered': render(selected),
        'evidence_component': evidence, 'warnings': warnings,
        'context_rendered': context, 'context_tokens': tokens,
        'unused_warning_reserve': 256 - (0 if warnings is None else warnings['tokens']),
        'full_generator_prompt_verified': False, 'explicitly_removed_ids': [],
        'budget_omitted_ids': [pid for pid in roots if pid not in selected_ids]}


def validate_row(row, *args, **kwargs):
    expected = pack_one(*args, **kwargs)
    selector.require(selector.canonical(row) == selector.canonical(expected),
                     'A pack differs from complete source and record replay')
    return expected


def load_source(root, pin):
    from run_legal_applicability_selector import load_run
    result = load_run(root, pin)
    prepared = result['prepared']
    selector.require(selector.sha(Path(selector.__file__)) == prepared['manifest']['code'][
        'scripts/prepare_legal_applicability_selector.py'], 'Packing selector code differs from preparation')
    return result, source_dataset(prepared)


def code_inventory():
    repo = Path(__file__).resolve().parents[1]
    sources = code_closure(Path(__file__))
    sources.append(Path(__file__).parent / 'tests/test_pack_legal_applicability_selector.py')
    return {p.relative_to(repo).as_posix(): selector.sha(p) for p in sources}


def manifest(root, pin, result, dataset):
    return {'schema_version': 1, 'status': 'Implemented', 'selector_root': str(root.resolve()),
        'selector_pin': pin, 'policy': PACK_POLICY, 'dataset_digest': selector.digest(dataset),
        'queries': len(result['prepared']['common_inputs']), 'rows': len(result['prepared']['common_inputs']) * 5,
        'reference_read': False, 'generation_executed': False, 'code': code_inventory()}


def freeze(output):
    repo = Path(__file__).resolve().parents[1]
    for name, expected in code_inventory().items():
        target = output / 'code' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((repo / name).read_bytes())
        selector.require(selector.sha(target) == expected, 'Code changed during capture')
    selector.write(output / 'freeze.json', {'files': {p.relative_to(output).as_posix(): selector.sha(p)
        for p in sorted(output.rglob('*')) if p.is_file()}})
    return selector.sha(output / 'freeze.json')


def rows_for(result, dataset, count):
    inventory = typed_inventory(dataset)
    for qid, common in result['prepared']['common_inputs'].items():
        off = None
        for condition in CONDITIONS:
            row = pack_one(common, result['bundles'][qid], result['decisions'][qid],
                           condition, dataset, inventory, count)
            if condition == 'A-OFF':
                off = row
            elif CONDITIONS[condition][1] == 'warning_only':
                selector.require(row['bundle'] == off['bundle']
                    and row['evidence_rendered'] == off['evidence_rendered'], 'Warning mode changed evidence')
            yield f'bundles/{condition}/{qid}.json', row


def pack(root, pin, output):
    selector.require(not output.exists(), 'Fresh output required')
    result, dataset = load_source(root, pin)
    config = manifest(root, pin, result, dataset)
    selector.write(output / 'manifest.json', config)
    count = tokenizer_count()
    for name, row in rows_for(result, dataset, count):
        selector.write(output / name, row)
    selector.require(manifest(root, pin, *load_source(root, pin)) == config, 'Source/code changed during packing')
    return {'freeze': freeze(output), 'rows': config['rows']}


def load_packs(root, pin):
    files = selector.frozen(root, pin, ('manifest.json',))
    config = selector.read(root / 'manifest.json')
    selector_root = Path(config['selector_root'])
    result, dataset = load_source(selector_root, config['selector_pin'])
    expected = manifest(selector_root, config['selector_pin'], result, dataset)
    selector.require(selector.canonical(config) == selector.canonical(expected), 'Packing manifest differs')
    selector.require(all(files.get('code/' + n) == h for n, h in expected['code'].items()),
                     'Packing code not committed')
    rows = {}
    for name, row in rows_for(result, dataset, tokenizer_count()):
        selector.require(name in files and selector.canonical(selector.read(root / name))
                         == selector.canonical(row), 'Packing row differs from replay')
        rows[name] = row
    selector.require({p.relative_to(root).as_posix() for p in (root / 'bundles').rglob('*.json')}
                     == set(rows), 'Packing factorial differs')
    return result, dataset, rows


def paired_coverage(rows):
    by_key = {(r['condition'], r['case_id']): r for r in rows}
    selector.require(len(by_key) == len(rows), 'Duplicate paired coverage row')
    controls = {cid: r for (condition, cid), r in by_key.items() if condition == 'A-OFF'}
    selector.require(set(by_key) == {(condition, cid) for condition in CONDITIONS for cid in controls},
                     'Paired coverage factorial differs')
    result = {}
    for condition in CONDITIONS:
        result[condition] = {}
        for role in ('train', 'tuning_validation'):
            pairs = []
            for cid, control in controls.items():
                row = by_key[condition, cid]
                selector.require((row['role'], row['answerability'])
                    == (control['role'], control['answerability']), 'Paired role/answerability differs')
                if control['role'] == role and control['answerability'] == 'answerable':
                    pairs.append((control, row))
            result[condition][role] = {'answerable': len(pairs),
                'complete_case_gains': sum(a['coverage']['cc'] == 0 and b['coverage']['cc'] == 1 for a, b in pairs),
                'complete_case_losses': sum(a['coverage']['cc'] == 1 and b['coverage']['cc'] == 0 for a, b in pairs),
                'new_budget_omissions': sum(len(set(b['budget_omitted_ids']) - set(a['budget_omitted_ids'])) for a, b in pairs),
                'explicit_removals': 0, 'indispensable_false_discard_rate': None}
    return result


def evaluate(root, pin, reference, output):
    selector.require(not output.exists(), 'Fresh coverage output required')
    result, dataset, packs = load_packs(root, pin)
    split_source = result['prepared']['inputs']['sources']['split']
    split = selector.read(Path(split_source['root']) / 'split.json')
    selector.require(selector.sha(reference) == REFERENCE_PIN
        and split['inputs'].get(str(reference.resolve())) == REFERENCE_PIN, 'Reference/split mismatch')
    ref = selector.read(reference)
    cases, units = validate_reference(ref)
    selector.require({cid: cases[cid]['question'] for cid in result['prepared']['common_inputs']}
        == result['prepared']['inputs']['questions'], 'Coverage question mismatch')
    passages = {p['id']: p for p in dataset['passages']}
    rows = []
    for name, row in packs.items():
        cid = row['query']['id']
        selected = [passages[p['id']] for p in row['bundle']['passages']]
        rows.append({'case_id': cid, 'condition': row['condition'], 'role': row['role'],
            'answerability': cases[cid]['answerability'], 'bundle_envelope_sha256': selector.sha(root / name),
            'coverage': coverage(cases[cid], selected, units), 'explicit_removals': 0,
            'budget_omitted_ids': row['budget_omitted_ids']})
    selector.write(output / 'results.json', {'status': 'Verified', 'pack_pin': pin,
        'reference_pin': REFERENCE_PIN, 'split_pin': split_source['freeze_sha256'], 'rows': rows,
        'metrics': {condition: summarize([r for r in rows if r['condition'] == condition])
                    for condition in CONDITIONS},
        'paired_against_new_A_OFF': paired_coverage(rows),
        'limits': ['Known development interval coverage; not applicability accuracy or answer quality.',
                   'No explicit removal; budget omission may still lose necessary evidence.',
                   'Warning-only must equal the new common-budget A-OFF, not historical BGE packs.',
                   'No A gold labels, held-out test, confidence calibration or remote judge.']})
    return {'freeze': freeze(output)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['pack', 'inspect', 'evaluate'])
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--pin', required=True)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--reference', type=Path)
    args = parser.parse_args()
    if args.stage == 'inspect':
        print({'rows': len(load_packs(args.root, args.pin)[2])})
    elif args.output is None or args.stage == 'evaluate' and args.reference is None:
        parser.error('output required; evaluate also requires reference')
    elif args.stage == 'pack':
        print(pack(args.root, args.pin, args.output))
    else:
        print(evaluate(args.root, args.pin, args.reference, args.output))
