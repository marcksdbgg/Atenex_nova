"""Independently replay greedy action packing and score development fitting roles."""

import argparse
import json
import statistics
import subprocess
import time
from dataclasses import asdict
from pathlib import Path

from compile_legal_temporal_registry import pinned_files
from evaluate_legal_e0_baselines import validate_reference
from legal_experiment_core import digest
from pack_legal_pilot_baselines import POLICY, code_closure, render, typed_inventory
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_pilot_retrieval import source_windows
from replay_legal_pointwise_actions import DEPTHS, load_inputs, prefix_order
from run_legal_pilot_bm25 import coverage

ROLES = ('train', 'tuning_validation')


def greedy(roots, inventory, count):
    selected = []
    for pid in roots:
        trial = [*selected, inventory[pid]]
        if count(trial) <= POLICY['token_budget']:
            selected = trial
    return selected


def check_record(row, query, roots, selected, dataset, model, depth, count):
    bundle = row['bundle']
    expected = json.loads(json.dumps([asdict(p) for p in selected]))
    if (row['query'] != query or row['arm'] != f'{model}-DEPTH{depth}'
            or type(row['action_depth']) is not int or row['action_depth'] != depth
            or row['pointwise_model'] != model
            or row['fresh_short_action_inference'] is not False
            or row['ranked_root_ids'] != roots or row['bundle_hash'] != digest(bundle)
            or row['structural_attachments'] != [] or row['temporal_treatment_active'] is not False
            or row['dates_inferred_from_question'] is not False
            or bundle['query_id'] != query['id'] or bundle['snapshot_id'] != dataset['snapshot_id']
            or bundle['generation_id'] != dataset['generation_id']
            or digest(bundle['passages']) != digest(expected)
            or bundle['relations'] != [] or bundle['temporal_references'] != []
            or bundle['fact_date'] is not None or bundle['known_at'] is not None
            or type(bundle['token_budget']) is not int or bundle['token_budget'] != POLICY['token_budget']
            or bundle['tokenizer_id'] != POLICY['tokenizer'] + '@' + POLICY['revision']
            or type(bundle['used_tokens']) is not int or bundle['used_tokens'] != count(selected)
            or row['evidence_rendered'] != render(selected)):
        raise ValueError('Action bundle differs from independent source and greedy replay')


def summarize(rows):
    result = {}
    for role in ROLES:
        result[role] = {}
        for depth in DEPTHS:
            all_rows = [r for r in rows if r['role'] == role and r['depth'] == depth]
            eligible = [r for r in all_rows if r['answerability'] == 'answerable']
            result[role][str(depth)] = {'questions': len(all_rows), 'answerable': len(eligible),
                'excluded_nonanswerable': len(all_rows) - len(eligible),
                'complete_cases': sum(r['coverage']['cc'] for r in eligible),
                'cc': statistics.mean(r['coverage']['cc'] for r in eligible) if eligible else None,
                'cei': statistics.mean(r['coverage']['cei'] for r in eligible) if eligible else None}
    return result


def evaluate(actions, actions_pin, reference, reference_pin, split, split_pin, output):
    from transformers import AutoTokenizer

    if output.exists():
        raise FileExistsError('Preserve previous action evaluation')
    files = pinned_files(actions / 'freeze.json', actions_pin)['files']
    if not {'preparation.json', 'freeze-preparation.json', 'completion.json'} <= files.keys():
        raise ValueError('Action headers absent from frozen membership')
    prepared = pinned_files(actions / 'freeze-preparation.json', files['freeze-preparation.json'])['files']
    if any(files.get(n) != h for n, h in prepared.items()):
        raise ValueError('Final action freeze omits prepared membership')
    prep = json.loads((actions / 'preparation.json').read_text())
    done = json.loads((actions / 'completion.json').read_text())
    if (digest(prep['packing_policy']) != digest(POLICY) or digest(prep['depths']) != digest(list(DEPTHS))
            or prep['gold_read'] is not False or prep['inference_executed'] is not False
            or type(prep['questions']) is not int or type(done['bundles']) is not int
            or done['status'] != 'Verified' or done['bundles'] != prep['questions'] * len(DEPTHS)):
        raise ValueError('Action protocol or completion differs')
    dataset, inputs = load_inputs(Path(prep['base']), prep['base_pin'], Path(prep['rank_root']),
                                 prep['rank_pin'], prep['model'])
    if (prep['dataset_sha256'] != sha256(Path(prep['base']) / 'dataset.json')
            or prep['questions'] != len(dataset['cases'])):
        raise ValueError('Action dataset binding differs')
    expected = {f'{prep["model"]}-DEPTH{d}/{q["id"]}.json' for q in dataset['cases'] for d in DEPTHS}
    actual = {p.relative_to(actions).as_posix() for p in actions.glob('*-DEPTH*/*.json')}
    if not expected <= files.keys() or expected != actual:
        raise ValueError('Action bundle factorial differs')
    sf = pinned_files(split / 'freeze.json', split_pin)['files']
    if 'split.json' not in sf or sha256(reference) != reference_pin:
        raise ValueError('Split membership or reference pin differs')
    partition = json.loads((split / 'split.json').read_text())
    if (partition['inputs'].get(str(reference.resolve())) != reference_pin
            or partition['held_out_test_created'] is not False):
        raise ValueError('Split belongs to another reference or test')
    policy_root = Path(prep['routing_policy_root'])
    policy_files = pinned_files(policy_root / 'freeze.json', prep['routing_policy_pin'])['files']
    if 'policy.json' not in policy_files:
        raise ValueError('Routing policy not bound')
    policy = json.loads((policy_root / 'policy.json').read_text())
    if (policy['split']['freeze_sha256'] != split_pin
            or Path(policy['split']['root']).resolve() != split.resolve()):
        raise ValueError('Evaluation split differs from prospective policy')
    gold = json.loads(reference.read_text())
    if (gold['dataset_version'] != 'pilot-development-' + digest({k: v for k, v in gold.items() if k != 'dataset_version'})
            or gold['dataset_role'] != 'development' or gold['held_out_test'] is not False):
        raise ValueError('Reference is not the unchanged known development set')
    cases, units = validate_reference(gold)
    roles = partition['assignments']
    if (set(roles) != set(cases) or not set(roles.values()) <= {*ROLES, 'teacher_validation'}
            or dataset['cases'] != [{'id': c['id'], 'question': c['question']} for c in gold['cases']]):
        raise ValueError('Role or question universe differs')
    docs = {}
    for unit in units.values():
        for span in unit['spans']:
            docs.setdefault(span['source_sha256'], set()).add(span['document_id'])
    fresh = source_windows(gold['sources'], docs, lambda source: subprocess.run(
        ['pdftotext', '-raw', source['source_path'], '-'], capture_output=True, check=True, timeout=60).stdout)
    if fresh != dataset['passages']:
        raise ValueError('Source-only windows differ from original documents')
    inventory = typed_inventory(dataset)
    passages = {p['id']: p for p in fresh}
    tokenizer = AutoTokenizer.from_pretrained(POLICY['tokenizer'], revision=POLICY['revision'], local_files_only=True)
    count = lambda ps: len(tokenizer.encode(render(ps), add_special_tokens=False))
    rows = []
    started = time.perf_counter()
    for q in dataset['cases']:
        cid = q['id']
        if roles[cid] not in ROLES:
            continue  # No teacher outcomes are evaluated for controller fitting/tuning.
        memo = {}
        for depth in DEPTHS:
            roots = prefix_order(inputs[cid]['pool'], inputs[cid]['scores'], depth)
            key = tuple(roots)
            if key not in memo:
                memo[key] = greedy(roots, inventory, count)
            selected = memo[key]
            name = f'{prep["model"]}-DEPTH{depth}/{cid}.json'
            row = json.loads((actions / name).read_text())
            check_record(row, q, roots, selected, dataset, prep['model'], depth, count)
            rows.append({'case_id': cid, 'role': roles[cid], 'answerability': cases[cid]['answerability'],
                'depth': depth, 'coverage': coverage(cases[cid], [passages[p.id] for p in selected], units),
                'used_tokens': row['bundle']['used_tokens'], 'bundle_sha256': files[name]})
        print(json.dumps({'model': prep['model'], 'evaluated_case': cid, 'rows': len(rows)}), flush=True)
    atomic_json(output / 'results.json', {'status': 'Verified', 'model': prep['model'],
        'reference_sha256': reference_pin, 'split_pin': split_pin,
        'action_root': str(actions.resolve()), 'action_pin': actions_pin,
        'policy_pin': prep['routing_policy_pin'], 'rows': rows, 'metrics': summarize(rows),
        'teacher_cases_excluded': sum(r == 'teacher_validation' for r in roles.values()),
        'independent_greedy_replay': True, 'replay_seconds': time.perf_counter() - started,
        'limitations': ['Interval coverage on known development; no answer correctness or promotion.',
            'Teacher role excluded before action coverage computation.',
            'Recorded depths are candidate workload, not observed shorter-action inference time.',
            'Integrity covers source content, ranking, greedy packing and coverage; issue prose is not independently reannotated.']})
    repo = Path(__file__).resolve().parents[1]
    for path in code_closure(Path(__file__).resolve()):
        target = output / 'code' / path.relative_to(repo)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    atomic_json(output / 'freeze.json', {'status': 'Verified', 'files': {
        p.relative_to(output).as_posix(): sha256(p) for p in sorted(output.rglob('*')) if p.is_file()}})
    print(json.dumps({'model': prep['model'], 'freeze': sha256(output / 'freeze.json'), 'metrics': summarize(rows)}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('actions', 'reference', 'split', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('actions-pin', 'reference-pin', 'split-pin'):
        parser.add_argument('--' + name, required=True)
    evaluate(**vars(parser.parse_args()))
