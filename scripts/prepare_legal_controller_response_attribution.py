"""Commit policy-to-physical-response mappings before reading response judgments."""

import argparse
import json
from pathlib import Path

from compile_legal_temporal_registry import pinned_files
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_pilot_qwen import code_closure
from run_legal_controller_responses import load_jobs

ROUTES = {
    'tabular': ('pilot240-tabular-controllers-v1', 'e2a6f9a876004789c49709adaed426831e8ac91522ac0a5a0151435a57809566'),
    'external': ('pilot240-external-controllers-v1', 'b069415085e1885a123cb09a300cd68f8878cb38bbdab80acd9e6a82c60f92a6'),
    'laya': ('pilot240-laya-controllers-v1', '61e05bd646b6940fe0d80bbdeeba37f5f8491930061b26ec6ad6854e56539808'),
    'ft': ('pilot240-laya-ft-controllers-v1', '03b07931b8a2c4a46c315e4f34288345bdfbc2c884f7514c39f87cd5745e8a7c'),
}
SEEDS = (418, 419, 420)
EXPECTED = ({(c, None) for c in ('C-ALWAYS', 'C-RULES', 'C-LAYA-ZS', 'C-LAYA-CAL')}
            | {(c, s) for c in ('C-LOGIT', 'C-TREES', 'C-EXT', 'C-LAYA-FT') for s in SEEDS})


def policies(results):
    collected = []
    for kind in ('tabular', 'external', 'laya', 'ft'):
        result = results[kind]
        if result['teacher_evaluated'] is not False or result['specialist_selection']['model'] != 'BGE':
            raise ValueError('Teacher access or different specialist cannot enter attribution')
        if kind != 'ft':
            for row in result['controllers']:
                if row.get('status', 'evaluated') != 'evaluated':
                    raise ValueError('Unevaluated policy remains outside this finalized attribution')
                collected.append((row['controller'], row.get('seed'), row['rows'], kind))
        else:
            if [s['seed'] for s in result['seeds']] != list(SEEDS):
                raise ValueError('Missing, duplicated or selected FT seed')
            for seed in result['seeds']:
                if seed['status'] != 'evaluated' or seed['training_executed'] is not True:
                    raise ValueError('Unfinished FT seed cannot be attributed as evaluated')
                rows = [c for c in seed['evaluation']['controllers'] if c['controller'] == 'C-LAYA-FT']
                if len(rows) != 1:
                    raise ValueError('Primary calibrated FT policy missing or duplicated')
                collected.append(('C-LAYA-FT', seed['seed'], rows[0]['rows'], kind))
    identities = [(c, s) for c, s, _, _ in collected]
    if len(identities) != len(EXPECTED) or set(identities) != EXPECTED:
        raise ValueError('Fixed controller/seed matrix differs')
    return collected


def assemble(results, assignments, jobs):
    allowed = {q: role for q, role in assignments.items() if role != 'teacher_validation'}
    tuning = {q for q, role in assignments.items() if role == 'tuning_validation'}
    if len(allowed) != 204 or len(tuning) != 36:
        raise ValueError('Frozen development roles differ')
    physical = {(j['case_id'], j['action_depth'], j['repetition']): j for j in jobs}
    if (len(physical) != len(jobs) or set(physical) !=
            {(q, depth, rep) for q in tuning for depth in (0, 20, 50, 100) for rep in range(3)}):
        raise ValueError('Physical response factorial differs')
    for job in jobs:
        if (type(job['action_depth']) is not int or type(job['repetition']) is not int
                or job['role'] != 'tuning_validation' or job['seed'] != 418 + job['repetition']
                or job['config_id'] != f"BGE-DEPTH{job['action_depth']}"):
            raise ValueError('Physical action or generation seed differs')
    output = []
    for controller, train_seed, rows, origin in policies(results):
        mapped = {x['case_id']: x for x in rows}
        if len(mapped) != len(rows) or set(mapped) != set(allowed):
            raise ValueError('Routing result does not cover exactly the non-teacher universe')
        for q, row in mapped.items():
            if (row['role'] != allowed[q] or type(row['depth']) is not int
                    or row['depth'] not in (0, 20, 50, 100)):
                raise ValueError('Routing role or typed depth differs')
        for q in sorted(tuning):
            depth = mapped[q]['depth']
            for rep in range(3):
                job = physical[q, depth, rep]
                output.append({'controller': controller, 'training_seed': train_seed,
                               'case_id': q, 'action_depth': depth, 'generation_repetition': rep,
                               'generation_seed': job['seed'], 'routing_source': origin,
                               'physical_response_relative_path': f"responses/{job['config_id']}/{q}-r{rep}.json",
                               'bundle_hash': job['bundle_hash'], 'prompt_sha256': job['prompt_sha256']})
    return output


def prepare(experiments, preparation, pin, output):
    if output.exists():
        raise FileExistsError('Preserve previous attribution commitment')
    design, jobs = load_jobs(preparation, pin)
    manifest = json.loads((preparation / 'manifest.json').read_text())
    split = json.loads((Path(manifest['split_root']) / 'split.json').read_text())
    results, inputs = {}, {str(preparation / 'freeze.json'): pin}
    for kind, (name, route_pin) in ROUTES.items():
        root = experiments / name
        files = pinned_files(root / 'freeze.json', route_pin)['files']
        if 'results.json' not in files:
            raise ValueError('Routing result is not frozen')
        results[kind] = json.loads((root / 'results.json').read_text())
        inputs[str(root / 'freeze.json')] = route_pin
    rows = assemble(results, split['assignments'], jobs)
    if set(design['controllers']) != {c for c, _ in EXPECTED}:
        raise ValueError('Attribution controller families differ from prospective response design')
    atomic_json(output / 'mappings.json', rows)
    atomic_json(output / 'manifest.json', {
        'status': 'Implemented', 'scope': 'Fixed route attribution; no generated responses or annotations read',
        'inputs': inputs, 'policy_seed_conditions': len(EXPECTED), 'mapped_policy_outputs': len(rows),
        'physical_jobs': len(jobs), 'questions': 36, 'generation_repetitions': 3,
        'training_seed_axis_separate': True, 'physical_outputs_shared_not_independent': True,
        'quality_evaluated': False, 'full_online_latency_measured': False, 'held_out_test': False,
        'policy': 'Primary order and calibrated FT for every seed; no best-seed or best-rotation selection.'})
    closure = code_closure(Path(__file__))
    for test in ('test_prepare_legal_controller_response_attribution.py',
                 'test_prepare_legal_controller_responses.py', 'test_run_legal_controller_responses.py'):
        closure['tests/' + test] = Path(__file__).parent / 'tests' / test
    for name, path in closure.items():
        target = output / 'code/scripts' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    atomic_json(output / 'freeze.json', {'files': {
        p.relative_to(output).as_posix(): sha256(p) for p in sorted(output.rglob('*')) if p.is_file()}})
    return {'mapped_rows': len(rows), 'freeze_sha256': sha256(output / 'freeze.json')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('experiments', 'preparation', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--pin', required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.experiments, args.preparation, args.pin, args.output)))
