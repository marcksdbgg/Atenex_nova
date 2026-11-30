"""Generate pinned four-depth response replays, retaining failures and raw outputs."""

import argparse
import json
import time
from pathlib import Path

from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import citation_metrics, digest
from prepare_legal_controller_responses import assemble, bound_freeze, load_design
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_e0_baseline_generation import tokenizers
from prepare_legal_pilot_qwen import code_closure
from run_legal_additional_generation import context_mismatch, inspect_generation_row
from run_legal_dev_experiment import (
    GENERATOR,
    GENERATOR_DIGEST,
    assert_model,
    now,
    request,
)
from run_legal_e0_baseline_generation import validate_row


def load_jobs(preparation, pin):
    files = pinned_files(preparation / 'freeze.json', pin)['files']
    if not {'manifest.json', 'jobs.json'} <= files.keys():
        raise ValueError('Missing frozen replay jobs')
    manifest = json.loads((preparation / 'manifest.json').read_text())
    for name, expected in manifest['code'].items():
        if sha256(Path(__file__).parent / name) != expected:
            raise ValueError('Executing preparation dependency differs')
    for name, expected in manifest['inputs'].items():
        if sha256(Path(name)) != expected:
            raise ValueError('Replay input changed')
    design = load_design(Path(manifest['design_root']), manifest['design_freeze_sha256'])
    split_root, actions = Path(manifest['split_root']), Path(manifest['actions_root'])
    if 'split.json' not in bound_freeze(split_root, design):
        raise ValueError('Role assignments missing')
    action_files = bound_freeze(actions, design)
    split = json.loads((split_root / 'split.json').read_text())
    gen_tok, evidence_tok = tokenizers(design['tokenizer'])
    expected, identity = assemble(design, split, actions, action_files, gen_tok, evidence_tok)
    jobs = json.loads((preparation / 'jobs.json').read_text())
    if (digest(jobs) != digest(expected) or digest(jobs) != manifest['jobs_sha256_canonical']
            or (manifest['snapshot_id'], manifest['generation_id']) != identity
            or manifest['expected_jobs'] != len(jobs)
            or manifest['max_expected_prompt_tokens'] != max(j['expected_prompt_tokens'] for j in jobs)):
        raise ValueError('Jobs differ from reconstructed tuning-only factorial')
    return design, jobs


def validate_saved(row, job, run_hash, options):
    validate_row(row, job, run_hash, options)
    for key in ('action_depth', 'role'):
        if digest(row.get(key)) != digest(job[key]):
            raise ValueError('Saved response action or role differs')


def execute(preparation, pin, output, inspect_only=False, limit=0):
    if type(limit) is not int or limit < 0:
        raise ValueError('Nonnegative integer execution limit required')
    design, jobs = load_jobs(preparation, pin)
    closure = code_closure(Path(__file__))
    for name in ('test_prepare_legal_controller_responses.py', 'test_run_legal_controller_responses.py'):
        closure['tests/' + name] = Path(__file__).parent / 'tests' / name
    manifest = {
        'status': 'Planned', 'scope': design['scope'], 'preparation_root': str(preparation.resolve()),
        'preparation_pin': pin, 'preparation_manifest_sha256': sha256(preparation / 'manifest.json'),
        'generator': GENERATOR, 'generator_digest': GENERATOR_DIGEST,
        'options': design['options'], 'think': False, 'format': 'json', 'expected_jobs': len(jobs),
        'code': {n: sha256(p) for n, p in closure.items()}, 'held_out': False,
        'full_online_latency_measured': False, 'primary_success': None,
    }
    target = output / 'manifest.json'
    if target.exists() and json.loads(target.read_text()) != manifest:
        raise ValueError('Replay identity changed; preserve output directory')
    atomic_json(target, manifest)
    for name, path in closure.items():
        copied = output / 'code' / 'scripts' / name
        if copied.exists() and sha256(copied) != manifest['code'][name]:
            raise ValueError('Captured runner changed')
        copied.parent.mkdir(parents=True, exist_ok=True)
        copied.write_bytes(path.read_bytes())
    run_hash = digest(manifest)
    if inspect_only:
        return {'saved_jobs': 0, 'expected_jobs': len(jobs), 'inference_executed': False}
    if request('/api/ps').get('models'):
        raise RuntimeError('Resident model belongs to other work; queue without eviction')
    executed, owns_model = 0, False
    try:
        for job in jobs:
            path = output / 'responses' / job['config_id'] / f"{job['case_id']}-r{job['repetition']}.json"
            if path.exists():
                validate_saved(json.loads(path.read_text()), job, run_hash, manifest['options'])
                continue
            resident = request('/api/ps').get('models', [])
            if any(m.get('name', m.get('model')) != GENERATOR for m in resident):
                raise RuntimeError('Another resident model appeared; stop replay')
            assert_model(GENERATOR, GENERATOR_DIGEST)
            raw, response, error = None, None, None
            start = time.perf_counter()
            try:
                owns_model = True
                raw = request('/api/generate', {
                    'model': GENERATOR, 'prompt': job['prompt'], 'stream': False, 'think': False,
                    'format': 'json', 'keep_alive': '5m', 'options': {**manifest['options'], 'seed': job['seed']}})
                if not isinstance(raw, dict):
                    raise TypeError('Service response is not an object')
                response = json.loads(raw.get('response', ''))
                if (not isinstance(response, dict) or not isinstance(response.get('answer'), str)
                        or not isinstance(response.get('claims'), list)):
                    raise TypeError('Invalid structured response')
            except Exception as exc:  # noqa: BLE001 - retain unsuccessful physical jobs
                response, error = None, f'{type(exc).__name__}: {exc}'
            row = {k: job[k] for k in ('case_id', 'config_id', 'action_depth', 'role', 'repetition',
                                       'seed', 'bundle_hash', 'prompt_sha256', 'expected_prompt_tokens')}
            row.update(status='ok' if error is None else 'failed', error=error, response=response,
                       raw_response=raw, complete_generation=bool(isinstance(raw, dict)
                       and raw.get('done') is True and raw.get('done_reason') == 'stop'),
                       run_hash=run_hash, generator_id=GENERATOR,
                       wall_seconds=time.perf_counter() - start, finished_at=now(),
                       cache_state='resident' if resident else 'cold_load', cost_usd=None,
                       legal_correctness=None, primary_success=None)
            _, citations, problems = inspect_generation_row(row)
            if context_mismatch(raw, job['expected_prompt_tokens'], manifest['options']):
                problems.append('prompt_token_preflight_mismatch')
            bundle = json.loads(Path(job['bundle_path']).read_text())['bundle']
            row.update(technical_complete=not problems, technical_problems=problems,
                       citation_metrics=citation_metrics(citations, bundle['passages']))
            atomic_json(path, row)
            executed += 1
            print(job['case_id'], job['config_id'], job['repetition'], row['status'], problems, flush=True)
            if 'prompt_token_preflight_mismatch' in problems:
                raise RuntimeError('Preserved context mismatch; stop before another job')
            if limit and executed >= limit:
                break
    finally:
        if owns_model:
            resident = request('/api/ps').get('models', [])
            if resident and all(m.get('name', m.get('model')) == GENERATOR for m in resident):
                request('/api/generate', {'model': GENERATOR, 'keep_alive': 0})
    hashes = {}
    for job in jobs:
        path = output / 'responses' / job['config_id'] / f"{job['case_id']}-r{job['repetition']}.json"
        if path.exists():
            validate_saved(json.loads(path.read_text()), job, run_hash, manifest['options'])
            hashes[path.relative_to(output).as_posix()] = sha256(path)
    receipt = {'status': 'Verified' if len(hashes) == len(jobs) else 'Planned',
               'expected_jobs': len(jobs), 'saved_jobs': len(hashes), 'response_hashes': hashes,
               'manifest_sha256': sha256(target), 'full_online_latency_measured': False}
    completed = output / f'completion-{len(hashes):03}.json'
    if completed.exists() and json.loads(completed.read_text()) != receipt:
        raise ValueError('Existing completion receipt differs')
    atomic_json(completed, receipt)
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preparation', type=Path, required=True)
    parser.add_argument('--preparation-pin', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--inspect-only', action='store_true')
    parser.add_argument('--limit', type=int, default=0)
    args = parser.parse_args()
    result = execute(args.preparation, args.preparation_pin, args.output, args.inspect_only, args.limit)
    print(json.dumps({k: result[k] for k in ('expected_jobs', 'saved_jobs')}))
