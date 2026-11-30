"""Pack offline prefix-reranking actions; candidate work is not measured latency."""

import argparse
import json
import math
import time
from pathlib import Path

from compile_legal_temporal_registry import pinned_files
from pack_legal_e0_hybrid_bge import load_ranks
from pack_legal_pilot_baselines import (
    POLICY,
    code_closure,
    pack_one,
    render,
    typed_inventory,
)
from prepare_legal_controller_features import load_base
from prepare_legal_corpus import atomic_json, sha256

DEPTHS = (0, 20, 50, 100)


def prefix_order(pool, scores, depth):
    if (type(depth) is not int or depth not in DEPTHS or not pool
            or len(set(pool)) != len(pool) or set(scores) != set(pool)
            or any(type(s) not in (int, float) or not math.isfinite(s) for s in scores.values())):
        raise ValueError('Action requires a complete unique pool and finite pointwise scores')
    prefix = pool[:depth]
    # Python stable sort preserves original RRF order for equal scores.
    return sorted(prefix, key=lambda pid: -scores[pid]) + pool[depth:]


def load_inputs(base, base_pin, rank_root, rank_pin, model):
    dataset, base_rows = load_base(base, base_pin)
    if model == 'BGE':
        ranked_dataset, ranks = load_ranks(rank_root, rank_pin)
    elif model == 'QWEN':
        from prepare_legal_pilot_qwen import load_ranked
        ranked_dataset, scored_ranks = load_ranked(rank_root, rank_pin)
        ranks = {cid: [r['passage_id'] for r in rows] for cid, rows in scored_ranks.items()}
    else:
        raise ValueError('Only the two pointwise specialists support this replay')
    if ranked_dataset != dataset or set(ranks) != {q['id'] for q in dataset['cases']}:
        raise ValueError('Pointwise and original retrieval datasets differ')
    files = pinned_files(rank_root / 'freeze.json', rank_pin)['files']
    if 'preparation.json' not in files:
        raise ValueError('Ranker source provenance absent from frozen membership')
    provenance = json.loads((rank_root / 'preparation.json').read_text())
    if (Path(provenance['source_root']).resolve() != base.resolve()
            or provenance['source_freeze_sha256'] != base_pin):
        raise ValueError('Ranker and action replay must use the exact original retrieval source')
    result = {}
    for q in dataset['cases']:
        cid = q['id']
        pool = [r['passage_id'] for r in base_rows[cid]['E0-HYBRID']['ranking']]
        name = f'rankings/{model}/{cid}.json'
        if name not in files:
            raise ValueError('Pointwise score file omitted from frozen membership')
        row = json.loads((rank_root / name).read_text())
        scores = {r['passage_id']: r['score'] for r in row['ranking']}
        if len(scores) != len(row['ranking']) or prefix_order(pool, scores, 100) != ranks[cid]:
            raise ValueError('Pointwise score ordering or pool changed')
        result[cid] = {'pool': pool, 'scores': scores}
    return dataset, result


def execute(base, base_pin, rank_root, rank_pin, model, policy, policy_pin, output):
    from transformers import AutoTokenizer

    if output.exists():
        raise FileExistsError('Preserve previous action replay, including partial attempts')
    pf = pinned_files(policy / 'freeze.json', policy_pin)['files']
    if 'policy.json' not in pf:
        raise ValueError('Routing policy missing from pinned membership')
    routing = json.loads((policy / 'policy.json').read_text())
    depths = [x['reranked_candidates'] for x in routing['actions'].values()]
    if any(type(d) is not int for d in depths) or sorted(depths) != list(DEPTHS):
        raise ValueError('Action depths differ from frozen policy')
    dataset, inputs = load_inputs(base, base_pin, rank_root, rank_pin, model)
    repo = Path(__file__).resolve().parents[1]
    code = {}
    for path in code_closure(Path(__file__).resolve()):
        target = output / 'code' / path.relative_to(repo)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
        code[path.relative_to(repo).as_posix()] = sha256(target)
    preparation = {'status': 'Implemented', 'base': str(base.resolve()), 'base_pin': base_pin,
        'rank_root': str(rank_root.resolve()), 'rank_pin': rank_pin, 'model': model,
        'routing_policy_root': str(policy.resolve()), 'routing_policy_pin': policy_pin,
        'packing_policy': POLICY, 'depths': list(DEPTHS), 'code': code,
        'questions': len(dataset['cases']), 'dataset_sha256': sha256(base / 'dataset.json'),
        'gold_read': False, 'inference_executed': False,
        'scope': 'Offline action evidence replay from already paid full-pool pointwise scores',
        'limits': ['Short-action scores are replayed, not fresh shorter-batch inference.',
                   'Candidate counts describe workload only, not money or latency savings.',
                   'No routing model or specialist selected by this source-only producer.']}
    atomic_json(output / 'preparation.json', preparation)
    atomic_json(output / 'freeze-preparation.json', {'status': 'Verified', 'files': {
        p.relative_to(output).as_posix(): sha256(p) for p in sorted(output.rglob('*')) if p.is_file()}})
    preparation_pin = sha256(output / 'freeze-preparation.json')
    inventory = typed_inventory(dataset)
    tokenizer = AutoTokenizer.from_pretrained(POLICY['tokenizer'], revision=POLICY['revision'], local_files_only=True)
    count = lambda ps: len(tokenizer.encode(render(ps), add_special_tokens=False))
    started = time.perf_counter()
    packed, reused = 0, 0
    for q in dataset['cases']:
        memo = {}
        for depth in DEPTHS:
            roots = prefix_order(inputs[q['id']]['pool'], inputs[q['id']]['scores'], depth)
            key = tuple(roots)
            arm = model + '-DEPTH' + str(depth)
            if key in memo:
                result = {**memo[key], 'arm': arm}
                reused += 1
            else:
                result = pack_one(q, arm, roots, dataset, inventory, count)
                memo[key] = result
                packed += 1
            atomic_json(output / arm / (q['id'] + '.json'), {**result,
                'action_depth': depth, 'pointwise_model': model,
                'fresh_short_action_inference': False})
        print(json.dumps({'model': model, 'case_id': q['id'], 'actions': len(DEPTHS)}), flush=True)
    # Verify original pins and copied code again before publishing completion.
    pinned_files(output / 'freeze-preparation.json', preparation_pin)
    load_inputs(base, base_pin, rank_root, rank_pin, model)
    pinned_files(policy / 'freeze.json', policy_pin)
    for name, expected in code.items():
        if sha256(repo / name) != expected or sha256(output / 'code' / name) != expected:
            raise ValueError('Code changed during action replay')
    atomic_json(output / 'completion.json', {'status': 'Verified', 'bundles': len(dataset['cases']) * len(DEPTHS),
        'fresh_packing_calls': packed, 'identical_order_reuses': reused,
        'packing_seconds': time.perf_counter() - started, 'generation_executed': False,
        'quality_evaluated': False})
    atomic_json(output / 'freeze.json', {'status': 'Verified', 'files': {
        p.relative_to(output).as_posix(): sha256(p) for p in sorted(output.rglob('*')) if p.is_file()}})
    print(json.dumps({'freeze': sha256(output / 'freeze.json')}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('base', 'rank-root', 'policy', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('base-pin', 'rank-pin', 'policy-pin'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--model', choices=('BGE', 'QWEN'), required=True)
    execute(**vars(parser.parse_args()))
