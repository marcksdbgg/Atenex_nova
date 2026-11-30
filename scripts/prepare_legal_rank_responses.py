"""Prepare tuning-only response jobs for the fixed seven primary neural R runs.

Training seeds and generation repetitions are distinct axes. No reference answers,
training labels, endpoint selection or model scoring are used here.
"""

import argparse
from pathlib import Path

from evaluate_legal_pointwise_actions import greedy
from legal_experiment_core import digest
from pack_legal_neural_rank_comparison import load, validate_manifest
from pack_legal_pilot_baselines import code_closure, typed_inventory
from pack_legal_pilot_jina import check_bundle, tokenizer_count
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_e0_baseline_generation import tokenizers, validate_envelope
from run_legal_dev_experiment import GENERATOR, GENERATOR_DIGEST, RESPONSE_INSTRUCTION
from run_legal_neural_rank_comparison import SPLIT_PIN, frozen, read

OPTIONS = {'num_ctx': 8192, 'num_predict': 768, 'temperature': .2}
KEYS = [('LAYA-ZS', None, None)] + [
    (arm, seed, 8) for seed in (418, 419, 420) for arm in ('BGE-FT', 'LAYA-FT')]


def config_key(config):
    key = (config['arm'], config['training_seed'], config['epoch'])
    if key not in KEYS or config['primary_endpoint'] is not True:
        raise ValueError('Only fixed zero-shot and all epoch8 primary endpoints are allowed')
    if key[1] is not None and (type(key[1]) is not int or type(key[2]) is not int):
        raise ValueError('Training seed and epoch must be integers')
    return key


def config_name(key):
    return key[0] if key[1] is None else f'{key[0]}-s{key[1]}-e{key[2]}'


def tuning_ids(split):
    assignments = split['assignments']
    if (split.get('held_out_test_created') is not False
            or split.get('dataset_role') != 'development'
            or len(assignments) != 240
            or {role: list(assignments.values()).count(role) for role in set(assignments.values())}
            != {'train': 168, 'tuning_validation': 36, 'teacher_validation': 36}):
        raise ValueError('Unexpected development split')
    return sorted(q for q, role in assignments.items() if role == 'tuning_validation')


def validate_matrix_keys(keys):
    if len(keys) != len(KEYS) or set(keys) != set(KEYS):
        raise ValueError('All six trained primary endpoints and original Laya are required once')


def interleave(prepared, case_ids):
    names = [config_name(k) for k in KEYS]
    if set(prepared) != {(qid, name) for qid in case_ids for name in names}:
        raise ValueError('Incomplete query/model factorial')
    jobs = []
    for index, qid in enumerate(case_ids):
        for repetition in range(3):
            rotation = (index + repetition) % len(names)
            for name in names[rotation:] + names[:rotation]:
                jobs.append({**prepared[qid, name], 'repetition': repetition,
                             'seed': 418 + repetition})
    return jobs


def assemble(matrix, split_root, tokenizer_receipt):
    frozen(split_root, SPLIT_PIN, ('split.json',))
    cases = tuning_ids(read(split_root / 'split.json'))
    if not isinstance(matrix, list) or len(matrix) != 7:
        raise ValueError('Expected seven pinned primary rank/pack sources')
    generator_tokenizer, evidence_tokenizer = tokenizers(tokenizer_receipt)
    count = tokenizer_count()
    prepared, keys, questions, identities = {}, [], {}, set()
    for source in matrix:
        if set(source) != {'rank_root', 'rank_pin', 'pack_root', 'pack_pin'}:
            raise ValueError('Unexpected source fields')
        root, packs = Path(source['rank_root']), Path(source['pack_root'])
        dataset, ranks, config = load(root, source['rank_pin'])
        key = config_key(config)
        if key in keys:
            raise ValueError('Repeated trained seed or zero-shot arm')
        keys.append(key)
        name = config_name(key)
        prep = read(Path(read(root / 'manifest.json')['preparation']) / 'preparation.json')
        if Path(prep['binding']['split_root']).resolve() != split_root.resolve():
            raise ValueError('Ranking split differs from response split')
        members = frozen(packs, source['pack_pin'], ('manifest.json',))
        validate_manifest(read(packs / 'manifest.json'), root, source['rank_pin'], config, dataset)
        expected = {f'bundles/{q["id"]}.json' for q in dataset['cases']}
        if (not expected <= members.keys()
                or {p.relative_to(packs).as_posix() for p in (packs / 'bundles').glob('*.json')} != expected):
            raise ValueError('Packing factorial is incomplete')
        by_id = {q['id']: q for q in dataset['cases']}
        inventory = typed_inventory(dataset)
        for qid in cases:
            query = by_id[qid]
            if qid in questions and query['question'] != questions[qid]:
                raise ValueError('Question differs between models')
            questions[qid] = query['question']
            path = packs / 'bundles' / f'{qid}.json'
            row = read(path)
            selected = greedy(ranks[qid], inventory, count)
            check_bundle(row, query, config['arm'], ranks[qid], dataset, selected, count)
            prompt, tokens, evidence_tokens = validate_envelope(
                row, qid, config['arm'], generator_tokenizer, evidence_tokenizer)
            identities.add((row['bundle']['snapshot_id'], row['bundle']['generation_id']))
            prepared[qid, name] = {
                'case_id': qid, 'role': 'tuning_validation', 'config_id': name,
                'rank_config': config, 'rank_pin': source['rank_pin'], 'pack_pin': source['pack_pin'],
                'bundle_path': str(path.resolve()), 'bundle_envelope_sha256': members[f'bundles/{qid}.json'],
                'bundle_hash': row['bundle_hash'], 'prompt': prompt, 'prompt_sha256': digest(prompt),
                'expected_prompt_tokens': tokens, 'evidence_tokens': evidence_tokens,
            }
    validate_matrix_keys(keys)
    if len(identities) != 1:
        raise ValueError('Mixed source snapshot or generation')
    return interleave(prepared, cases), next(iter(identities))


def capture_code(output, entry, *, write=True):
    repo = entry.resolve().parents[1]
    closure = code_closure(entry)
    for source in closure:
        if not write:
            continue
        target = output / 'code' / source.relative_to(repo)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and sha256(target) != sha256(source):
            raise ValueError('Captured runtime code changed')
        target.write_bytes(source.read_bytes())
    return {p.relative_to(repo).as_posix(): sha256(p) for p in closure}


def prepare(matrix, split_root, tokenizer_receipt, output):
    if output.exists():
        raise FileExistsError('Fresh response preparation required')
    jobs, identity = assemble(matrix, split_root, tokenizer_receipt)
    manifest = {
        'status': 'Planned', 'matrix': matrix, 'split_root': str(split_root.resolve()),
        'split_pin': SPLIT_PIN, 'tokenizer': tokenizer_receipt,
        'snapshot_id': identity[0], 'generation_id': identity[1],
        'expected_questions': 36, 'expected_jobs': 756, 'jobs_digest': digest(jobs),
        'generator': GENERATOR, 'generator_digest': GENERATOR_DIGEST,
        'options': OPTIONS, 'think': False, 'format': 'json', 'instruction': RESPONSE_INSTRUCTION,
        'code': capture_code(output, Path(__file__)),
        'reference_answers_read': False, 'held_out': False, 'generation_executed': False,
        'limits': ['Development tuning responses; no independent test.',
                   'Training seeds and generation repetitions are not independent questions.',
                   'No model, seed or checkpoint selected using response quality.',
                   'Batch replay does not measure full online latency.'],
    }
    if len(jobs) != 756:
        raise ValueError('Unexpected full response factorial')
    atomic_json(output / 'manifest.json', manifest)
    atomic_json(output / 'jobs.json', jobs)
    atomic_json(output / 'freeze.json', {'files': {p.relative_to(output).as_posix(): sha256(p)
        for p in sorted(output.rglob('*')) if p.is_file()}})
    return sha256(output / 'freeze.json')


def load_jobs(preparation, pin):
    members = frozen(preparation, pin, ('manifest.json', 'jobs.json'))
    manifest, jobs = read(preparation / 'manifest.json'), read(preparation / 'jobs.json')
    required = {'generator': GENERATOR, 'generator_digest': GENERATOR_DIGEST,
        'options': OPTIONS, 'think': False, 'format': 'json', 'instruction': RESPONSE_INSTRUCTION,
        'split_pin': SPLIT_PIN, 'expected_questions': 36, 'expected_jobs': 756,
        'reference_answers_read': False, 'held_out': False, 'generation_executed': False}
    if any(digest(manifest.get(k)) != digest(v) for k, v in required.items()):
        raise ValueError('Fixed response protocol differs')
    repo = Path(__file__).resolve().parents[1]
    actual = {p.relative_to(repo).as_posix(): sha256(p) for p in code_closure(Path(__file__))}
    if actual != manifest['code'] or any(members.get('code/' + n) != h for n, h in actual.items()):
        raise ValueError('Preparation runtime differs from committed code')
    expected, identity = assemble(manifest['matrix'], Path(manifest['split_root']), manifest['tokenizer'])
    if (digest(jobs) != digest(expected) or digest(jobs) != manifest['jobs_digest']
            or len(jobs) != 756 or (manifest['snapshot_id'], manifest['generation_id']) != identity):
        raise ValueError('Jobs differ from source-only reconstruction')
    return manifest, jobs


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('matrix', 'split-root', 'tokenizer-receipt', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    print(prepare(read(args.matrix), args.split_root, read(args.tokenizer_receipt), args.output))
