import json

import legal_neural_response_review_context as context
import pytest
import run_legal_rank_responses as runner
from prepare_legal_corpus import atomic_json, sha256


def seal(root, omitted=None):
    files = {p.relative_to(root).as_posix(): sha256(p) for p in root.rglob('*')
             if p.is_file() and p.name != 'freeze.json' and p.relative_to(root).as_posix() != omitted}
    atomic_json(root / 'freeze.json', {'files': files})
    return sha256(root / 'freeze.json')


@pytest.fixture
def completed(tmp_path, monkeypatch):
    prep, root = tmp_path / 'prep', tmp_path / 'run'
    atomic_json(prep / 'manifest.json', {'fixture': True})
    arm = 'BGE-FT-s418-e8'
    contract = {'module': 'run_legal_rank_responses', 'arms': [arm],
                'metadata': ['rank_config', 'rank_pin', 'pack_pin'], 'jobs': 108}
    monkeypatch.setattr(context, 'profile', lambda family: contract)
    jobs = [{'case_id': f'q{i:02d}', 'config_id': arm, 'repetition': rep, 'seed': 418 + rep,
        'role': 'tuning_validation', 'bundle_hash': 'bundle', 'prompt_sha256': 'prompt',
        'expected_prompt_tokens': 100, 'rank_config': {'arm': 'BGE-FT', 'training_seed': 418, 'epoch': 8},
        'rank_pin': 'rp', 'pack_pin': 'pp'} for i in range(36) for rep in range(3)]
    design = {'jobs_digest': context.digest(jobs)}
    monkeypatch.setattr(runner, 'load_jobs', lambda *args: (design, jobs))
    monkeypatch.setattr(context, 'capture_code', lambda *args, **kwargs: {})
    manifest = {'preparation': str(prep.resolve()), 'preparation_pin': 'prep-pin',
        'preparation_manifest_sha256': sha256(prep / 'manifest.json'),
        'generator': context.GENERATOR, 'generator_digest': context.GENERATOR_DIGEST,
        'options': context.OPTIONS, 'think': False, 'format': 'json', 'expected_jobs': len(jobs),
        'jobs_digest': context.digest(jobs), 'held_out': False, 'legal_correctness': None,
        'full_online_latency_measured': False, 'code': {}}
    atomic_json(root / 'manifest.json', manifest)
    run_hash = context.digest(manifest)
    hashes, attempts = {}, []
    for job in jobs:
        body = {'answer': 'Synthetic fixture', 'claims': [], 'insufficiency': None}
        row = {**job, 'run_hash': run_hash, 'status': 'ok', 'generator_id': context.GENERATOR,
            'response': body, 'raw_response': {'model': context.GENERATOR, 'response': json.dumps(body),
            'done': True, 'done_reason': 'stop', 'prompt_eval_count': 104},
            'complete_generation': True, 'technical_complete': True, 'technical_problems': []}
        name = f'responses/{arm}/{job["case_id"]}-r{job["repetition"]}.json'
        atomic_json(root / name, row)
        hashes[name] = sha256(root / name)
        attempts.append({'job': {k: job[k] for k in ('case_id', 'config_id', 'repetition', 'seed')},
                         'run_hash': run_hash, 'started_at': 'fixture'})
    (root / 'attempts.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in attempts))
    atomic_json(root / 'completion-108.json', {'status': 'Verified', 'saved_jobs': 108, 'expected_jobs': 108,
        'response_hashes': hashes, 'manifest_sha256': sha256(root / 'manifest.json'),
        'full_online_latency_measured': False})
    return prep, root, seal(root)


def test_completed_physical_matrix_has_positive_control(completed):
    prep, root, pin = completed
    result = context._load_complete_local('R', prep, 'prep-pin', root, pin)
    assert len(result['rows']) == 108


@pytest.mark.parametrize('change', ['missing_member', 'completion_count', 'completion_hash',
    'journal_deleted', 'journal_duplicate', 'wrong_model', 'wrong_seed', 'wrong_config', 'extra_output'])
def test_resealed_bad_run_cannot_enter_review(completed, change):
    prep, root, pin = completed
    # Positive baseline is accepted before every mutation.
    context._load_complete_local('R', prep, 'prep-pin', root, pin)
    name = 'responses/BGE-FT-s418-e8/q00-r0.json'
    omitted = name if change == 'missing_member' else None
    if change.startswith('completion_'):
        body = json.loads((root / 'completion-108.json').read_text())
        if change == 'completion_count':
            body['saved_jobs'] = 107
        else:
            body['response_hashes'][name] = 'f' * 64
        atomic_json(root / 'completion-108.json', body)
    elif change.startswith('journal_'):
        p = root / 'attempts.jsonl'
        lines = p.read_text().splitlines()
        p.write_text('' if change == 'journal_deleted' else '\n'.join([*lines, lines[0]]) + '\n')
    elif change == 'extra_output':
        atomic_json(root / 'responses/unknown/q00-r0.json', {})
    elif change != 'missing_member':
        body = json.loads((root / name).read_text())
        if change == 'wrong_model':
            body['raw_response']['model'] = 'another-model'
        elif change == 'wrong_seed':
            body['seed'] = 420
        else:
            body['rank_config']['epoch'] = 4
        atomic_json(root / name, body)
    pin = seal(root, omitted)
    with pytest.raises(ValueError):
        context._load_complete_local('R', prep, 'prep-pin', root, pin)


def test_profiles_keep_all_primary_rank_seeds_and_separate_A_reorder():
    assert context.profile('R')['jobs'] == 756
    assert len(context.profile('R')['arms']) == 7
    assert context.profile('A')['jobs'] == 540
    assert context.profile('A')['arms'].count('A-OFF') == 1
    with pytest.raises(ValueError):
        context.profile('C')
