"""Run the fixed primary neural R response matrix and retain every raw outcome."""

import argparse
import json
import os
import time
from pathlib import Path

from legal_controller_review_context import validate_generator
from legal_experiment_core import citation_metrics, digest
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_rank_responses import OPTIONS, capture_code, load_jobs
from run_legal_additional_generation import context_mismatch, inspect_generation_row
from run_legal_dev_experiment import (
    GENERATOR,
    GENERATOR_DIGEST,
    assert_model,
    now,
    request,
)
from run_legal_e0_baseline_generation import validate_row


def validate_saved(row, job, run_hash):
    validate_row(row, job, run_hash, OPTIONS)
    validate_generator(row, GENERATOR)
    for key in ('role', 'rank_config', 'rank_pin', 'pack_pin'):
        if digest(row.get(key)) != digest(job[key]):
            raise ValueError('Saved response training endpoint or provenance differs')


def validate_journal(output, jobs, run_hash):
    expected = {(j['case_id'], j['config_id'], j['repetition']): j for j in jobs}
    if len(expected) != len(jobs):
        raise ValueError('Duplicate response jobs')
    saved = set()
    for key, job in expected.items():
        path = output / 'responses' / job['config_id'] / f"{job['case_id']}-r{job['repetition']}.json"
        if path.exists():
            validate_saved(json.loads(path.read_text()), job, run_hash)
            saved.add(key)
    paths = {f'responses/{config}/{qid}-r{rep}.json' for qid, config, rep in saved}
    if {p.relative_to(output).as_posix() for p in (output / 'responses').glob('*/*.json')} != paths:
        raise ValueError('Unexpected saved response')
    journal = output / 'attempts.jsonl'
    records = [json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
    requested = set()
    for record in records:
        if (not isinstance(record, dict) or set(record) != {'job', 'started_at', 'run_hash'}
                or record['run_hash'] != run_hash or not isinstance(record['started_at'], str)
                or not record['started_at'] or not isinstance(record['job'], dict)
                or set(record['job']) != {'case_id', 'config_id', 'repetition', 'seed'}):
            raise ValueError('Invalid attempt journal provenance')
        raw = record['job']
        key = (raw['case_id'], raw['config_id'], raw['repetition'])
        if (key not in expected or key in requested
                or digest(raw) != digest({k: expected[key][k] for k in raw})):
            raise ValueError('Duplicate, unknown or changed journal job')
        requested.add(key)
    if requested - saved:
        raise RuntimeError('Unresolved prior request: preserve and adjudicate before a new run')
    if requested != saved:
        raise ValueError('Saved response lacks its unique committed request')


def execute(preparation, pin, output, *, inspect_only=False, limit=0):
    if type(limit) is not int or limit < 0:
        raise ValueError('Nonnegative integer limit required')
    prepared, jobs = load_jobs(preparation, pin)
    if inspect_only:
        return {'expected_jobs': len(jobs), 'generation_executed': False}
    code = capture_code(output, Path(__file__), write=False)
    manifest = {'status': 'Planned', 'preparation': str(preparation.resolve()),
        'preparation_pin': pin, 'preparation_manifest_sha256': sha256(preparation / 'manifest.json'),
        'generator': GENERATOR, 'generator_digest': GENERATOR_DIGEST,
        'options': OPTIONS, 'think': False, 'format': 'json', 'code': code,
        'expected_jobs': len(jobs), 'jobs_digest': prepared['jobs_digest'],
        'held_out': False, 'legal_correctness': None, 'full_online_latency_measured': False}
    target = output / 'manifest.json'
    if target.exists() and json.loads(target.read_text()) != manifest:
        raise ValueError('Existing response run has another identity')
    if capture_code(output, Path(__file__)) != code:
        raise ValueError('Runtime changed while capturing code')
    atomic_json(target, manifest)
    run_hash = digest(manifest)
    validate_journal(output, jobs, run_hash)
    if request('/api/ps').get('models'):
        raise RuntimeError('Another resident model exists; queue without eviction')
    executed, owns_model = 0, False
    journal = output / 'attempts.jsonl'
    try:
        with journal.open('a') as attempts:
            for job in jobs:
                path = output / 'responses' / job['config_id'] / f"{job['case_id']}-r{job['repetition']}.json"
                if path.exists():
                    validate_saved(json.loads(path.read_text()), job, run_hash)
                    continue
                resident = request('/api/ps').get('models', [])
                if any(m.get('name', m.get('model')) != GENERATOR for m in resident):
                    raise RuntimeError('Another model became resident')
                assert_model(GENERATOR, GENERATOR_DIGEST)
                request_key = {k: job[k] for k in ('case_id', 'config_id', 'repetition', 'seed')}
                # An interrupted request is never silently repeated; its cost is unknown.
                prior = [json.loads(line) for line in journal.read_text().splitlines()]
                if any(x['job'] == request_key for x in prior):
                    raise RuntimeError('Unresolved prior request: preserve and adjudicate before a new run')
                attempts.write(json.dumps({'job': request_key, 'started_at': now(), 'run_hash': run_hash}) + '\n')
                attempts.flush()
                os.fsync(attempts.fileno())
                raw, response, error = None, None, None
                start = time.perf_counter()
                try:
                    owns_model = True
                    raw = request('/api/generate', {'model': GENERATOR, 'prompt': job['prompt'],
                        'stream': False, 'think': False, 'format': 'json', 'keep_alive': '5m',
                        'options': {**OPTIONS, 'seed': job['seed']}})
                    if not isinstance(raw, dict):
                        raise TypeError('Service response is not an object')
                    response = json.loads(raw.get('response', ''))
                    if (not isinstance(response, dict) or not isinstance(response.get('answer'), str)
                            or not isinstance(response.get('claims'), list)):
                        raise TypeError('Invalid structured response')
                except Exception as exc:  # noqa: BLE001 - persist failed physical jobs
                    response, error = None, f'{type(exc).__name__}: {exc}'
                row = {k: job[k] for k in ('case_id', 'config_id', 'role', 'rank_config', 'rank_pin',
                    'pack_pin', 'repetition', 'seed', 'bundle_hash', 'prompt_sha256', 'expected_prompt_tokens')}
                row.update(status='ok' if error is None else 'failed', error=error, response=response,
                    raw_response=raw, complete_generation=bool(isinstance(raw, dict)
                    and raw.get('done') is True and raw.get('done_reason') == 'stop'),
                    run_hash=run_hash, generator_id=GENERATOR, wall_seconds=time.perf_counter() - start,
                    finished_at=now(), cache_state='resident' if resident else 'cold_load',
                    cost_usd=None, legal_correctness=None, primary_success=None)
                _, citations, problems = inspect_generation_row(row)
                if context_mismatch(raw, job['expected_prompt_tokens'], OPTIONS):
                    # No observed token count (timeout, transport failure) is not a numeric discrepancy.
                    count = raw.get('prompt_eval_count') if isinstance(raw, dict) else None
                    problems.append('prompt_token_preflight_mismatch' if type(count) is int and count > 0
                                    else 'prompt_context_unobservable')
                bundle = json.loads(Path(job['bundle_path']).read_text())['bundle']
                row.update(technical_complete=not problems, technical_problems=problems,
                    citation_metrics=citation_metrics(citations, bundle['passages']))
                atomic_json(path, row)
                executed += 1
                print(job['case_id'], job['config_id'], job['repetition'], row['status'], problems, flush=True)
                if {'prompt_token_preflight_mismatch', 'prompt_context_unobservable'} & set(problems):
                    raise RuntimeError('Preserved context discrepancy; stop before further generation')
                if limit and executed >= limit:
                    break
    finally:
        if owns_model:
            resident = request('/api/ps').get('models', [])
            if resident and all(m.get('name', m.get('model')) == GENERATOR for m in resident):
                request('/api/generate', {'model': GENERATOR, 'keep_alive': 0})
    validate_journal(output, jobs, run_hash)
    hashes = {}
    for job in jobs:
        path = output / 'responses' / job['config_id'] / f"{job['case_id']}-r{job['repetition']}.json"
        if path.exists():
            validate_saved(json.loads(path.read_text()), job, run_hash)
            hashes[path.relative_to(output).as_posix()] = sha256(path)
    actual = {p.relative_to(output).as_posix() for p in (output / 'responses').glob('*/*.json')}
    if actual != hashes.keys():
        raise ValueError('Unexpected saved responses')
    receipt = {'status': 'Verified' if len(hashes) == len(jobs) else 'Planned',
        'saved_jobs': len(hashes), 'expected_jobs': len(jobs), 'response_hashes': hashes,
        'manifest_sha256': sha256(target), 'full_online_latency_measured': False}
    receipt_path = output / f'completion-{len(hashes):03d}.json'
    if receipt_path.exists() and json.loads(receipt_path.read_text()) != receipt:
        raise ValueError('Saved completion differs')
    atomic_json(receipt_path, receipt)
    if len(hashes) == len(jobs):
        freeze = {'files': {p.relative_to(output).as_posix(): sha256(p)
            for p in sorted(output.rglob('*')) if p.is_file() and p.name != 'freeze.json'}}
        if (output / 'freeze.json').exists() and json.loads((output / 'freeze.json').read_text()) != freeze:
            raise ValueError('Completed run changed')
        atomic_json(output / 'freeze.json', freeze)
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preparation', type=Path, required=True)
    parser.add_argument('--pin', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--inspect-only', action='store_true')
    parser.add_argument('--limit', type=int, default=0)
    args = parser.parse_args()
    print(execute(args.preparation, args.pin, args.output, inspect_only=args.inspect_only, limit=args.limit))
