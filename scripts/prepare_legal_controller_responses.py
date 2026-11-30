"""Prepare four-depth response replay jobs without generation or route selection."""

import argparse
import json
from pathlib import Path

from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_e0_baseline_generation import tokenizers, validate_envelope
from prepare_legal_pilot_qwen import code_closure
from run_legal_dev_experiment import GENERATOR, GENERATOR_DIGEST, RESPONSE_INSTRUCTION

DEPTHS = (0, 20, 50, 100)


def load_design(root, pin):
    files = pinned_files(root / 'freeze.json', pin)['files']
    if 'design.json' not in files:
        raise ValueError('Missing response design membership')
    design = json.loads((root / 'design.json').read_text())
    expected = {
        'actions': list(DEPTHS), 'questions': 36, 'repetitions': 3,
        'seeds': [418, 419, 420], 'expected_physical_jobs': 432,
        'generator': GENERATOR, 'generator_digest': GENERATOR_DIGEST,
        'options': {'num_ctx': 8192, 'num_predict': 768, 'temperature': .2},
        'think': False, 'format': 'json', 'evidence_tokens': 3000,
        'response_instruction': RESPONSE_INSTRUCTION, 'specialist': 'BGE selected by frozen policy',
        'generation_executed': False,
    }
    if any(digest(design.get(k)) != digest(v) for k, v in expected.items()):
        raise ValueError('Response design differs from the fixed replay protocol')
    for name, value in design['inputs'].items():
        if sha256(Path(name)) != value:
            raise ValueError('Response design input changed')
    return design


def bound_freeze(root, design):
    path = root / 'freeze.json'
    pin = design['inputs'].get(str(path.resolve()))
    if pin is None:
        raise ValueError('Root is not bound to the response design')
    return pinned_files(path, pin)['files']


def assemble(design, split, actions, action_files, generator_tokenizer, evidence_tokenizer):
    assignments = split['assignments']
    if (len(assignments) != 240
            or set(assignments.values()) != {'train', 'tuning_validation', 'teacher_validation'}
            or {role: list(assignments.values()).count(role) for role in set(assignments.values())}
            != {'train': 168, 'tuning_validation': 36, 'teacher_validation': 36}):
        raise ValueError('Unexpected complete development role allocation')
    case_ids = sorted(q for q, role in assignments.items() if role == 'tuning_validation')
    prepared, questions, identities = {}, {}, set()
    for qid in case_ids:
        for depth in DEPTHS:
            arm = f'BGE-DEPTH{depth}'
            relative = f'{arm}/{qid}.json'
            path = actions / relative
            if relative not in action_files or sha256(path) != action_files[relative]:
                raise ValueError('Selected action bundle lacks frozen membership')
            row = json.loads(path.read_text())
            if type(row.get('action_depth')) is not int or row['action_depth'] != depth:
                raise ValueError('Action depth differs from selected physical job')
            prompt, tokens, count = validate_envelope(
                row, qid, arm, generator_tokenizer, evidence_tokenizer)
            question = row['query']['question']
            if not isinstance(question, str) or not question.strip():
                raise ValueError('Empty response question')
            if qid in questions and questions[qid] != question:
                raise ValueError('Question changed across action depths')
            questions[qid] = question
            bundle = row['bundle']
            identities.add((bundle['snapshot_id'], bundle['generation_id']))
            prepared[qid, depth] = {
                'case_id': qid, 'role': 'tuning_validation', 'action_depth': depth,
                'config_id': arm, 'bundle_path': str(path.resolve()),
                'bundle_envelope_sha256': sha256(path), 'bundle_hash': row['bundle_hash'],
                'prompt': prompt, 'prompt_sha256': digest(prompt),
                'expected_prompt_tokens': tokens, 'evidence_tokens': count,
            }
    if len(identities) != 1:
        raise ValueError('Mixed action snapshot or generation')
    jobs = []
    for index, qid in enumerate(case_ids):
        for repetition in range(3):
            rotation = (index + repetition) % len(DEPTHS)
            for depth in DEPTHS[rotation:] + DEPTHS[:rotation]:
                jobs.append({**prepared[qid, depth], 'repetition': repetition, 'seed': 418 + repetition})
    if len(jobs) != design['expected_physical_jobs']:
        raise ValueError('Physical job factorial differs')
    return jobs, next(iter(identities))


def prepare(design_root, design_pin, split_root, actions, output):
    if output.exists():
        raise FileExistsError('Preserve existing response preparation')
    design = load_design(design_root, design_pin)
    split_files = bound_freeze(split_root, design)
    action_files = bound_freeze(actions, design)
    if 'split.json' not in split_files:
        raise ValueError('Missing frozen role assignments')
    split = json.loads((split_root / 'split.json').read_text())
    generator_tokenizer, evidence_tokenizer = tokenizers(design['tokenizer'])
    jobs, identity = assemble(design, split, actions, action_files, generator_tokenizer, evidence_tokenizer)
    closure = code_closure(Path(__file__))
    test_path = Path(__file__).parent / 'tests/test_prepare_legal_controller_responses.py'
    closure['tests/' + test_path.name] = test_path
    manifest = {
        'status': 'Planned', 'scope': design['scope'], 'design_root': str(design_root.resolve()),
        'design_freeze_sha256': design_pin, 'split_root': str(split_root.resolve()),
        'actions_root': str(actions.resolve()), 'snapshot_id': identity[0], 'generation_id': identity[1],
        'expected_jobs': len(jobs), 'expected_questions': 36, 'jobs_sha256_canonical': digest(jobs),
        'max_expected_prompt_tokens': max(j['expected_prompt_tokens'] for j in jobs),
        'generator': GENERATOR, 'generator_digest': GENERATOR_DIGEST,
        'options': design['options'], 'think': False, 'format': 'json',
        'inputs': {str(p.resolve()): sha256(p) for p in (
            design_root / 'freeze.json', split_root / 'freeze.json', actions / 'freeze.json')},
        'code': {n: sha256(p) for n, p in closure.items()},
        'reference_answers_read': False, 'generation_executed': False, 'held_out': False,
        'routing_results_read': False, 'full_online_latency_measured': False,
    }
    atomic_json(output / 'manifest.json', manifest)
    atomic_json(output / 'jobs.json', jobs)
    for name, path in closure.items():
        target = output / 'code' / 'scripts' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    atomic_json(output / 'freeze.json', {'status': 'Verified', 'files': {
        p.relative_to(output).as_posix(): sha256(p) for p in sorted(output.rglob('*')) if p.is_file()}})
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('design-root', 'split-root', 'actions', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--design-pin', required=True)
    args = parser.parse_args()
    result = prepare(args.design_root, args.design_pin, args.split_root, args.actions, args.output)
    print(json.dumps({'jobs': result['expected_jobs'], 'max_tokens': result['max_expected_prompt_tokens'],
                      'generation_executed': False}))
